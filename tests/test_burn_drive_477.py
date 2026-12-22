"""The writer chosen in the app is one hdiutil finds, and a burn that failed
is done again without building again (DECISIONS §477)."""

import os
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import burn, tools
from oncemore.errors import ToolFailedError
from oncemore.report import Reporter
from tests import test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

# as hdiutil writes it: "%@ %@ via %@ (%@)", then the I/O Registry path of the
# writer (seen in hdiutil itself on macOS 15.8, and the first line in a log)
ONE = ("PIONEER BD-RW   BDR-UD03 via USB (DRDeviceSupportLevelUnsupported)\n"
       "\tIOService:/AppleARMPE/arm-io/usb-drd1@2280000/BDR-UD03@01100000/IOBDServices\n")
TWO = ONE + ("HL-DT-ST DVDRW  GP60NB60 via USB (DRDeviceSupportLevelAppleSupported)\n"
             "IOService:/AppleARMPE/arm-io/usb-drd2@4280000/GP60NB60@02100000/IODVDServices\n")
PATHS = [x.strip() for x in TWO.splitlines() if "IOService" in x]
# what hdiutil says when -device names no writer it knows (macOS 15.8.3)
REFUSED = "hdiutil: burn: no CD/DVD drives present\nhdiutil: burn failed - Operation not supported by device\n"


class TestTheWriter(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-drive-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.iso = os.path.join(self.dir, "MY_DISC_BD.iso")
        with open(self.iso, "wb") as f:
            f.write(b"\0" * 4096)

    def test_the_list(self):
        self.assertEqual(burn.parse_hdiutil_list(TWO), [
            {"device": PATHS[0], "name": "PIONEER BD-RW BDR-UD03 (USB)"},
            {"device": PATHS[1], "name": "HL-DT-ST DVDRW GP60NB60 (USB)"}])
        self.assertEqual(burn.parse_hdiutil_list(""), [])

    def cmd(self, listed, device):
        """The command a burn on a Mac with these writers runs."""
        ran = []
        with mock.patch.object(tools, "is_macos", return_value=True), \
                mock.patch.object(burn, "drives", return_value=burn.parse_hdiutil_list(listed)), \
                mock.patch.object(tools, "find", return_value="/usr/bin/hdiutil"), \
                mock.patch.object(tools, "run", side_effect=lambda cmd, **kw: ran.append(cmd)):
            burn.burn(self.iso, Reporter(), device=device, speed=4)
        return ran[0]

    def test_the_writer_is_named_by_its_path(self):
        base = ["/usr/bin/hdiutil", "burn", self.iso, "-forceclose", "-speed", "4"]
        said = ONE.splitlines()[0]
        # (the only writer: hdiutil uses it by itself, whatever its list says)
        for device in (None, said, PATHS[0], "PIONEER BD-RW BDR-UD03 (USB)"):
            self.assertEqual(self.cmd(ONE, device), base, device)
        # (one of two: by the path hdiutil looks it up by, never by a name)
        self.assertEqual(self.cmd(TWO, "HL-DT-ST DVDRW GP60NB60 (USB)"), base + ["-device", PATHS[1]])
        self.assertEqual(self.cmd(TWO, PATHS[0]), base + ["-device", PATHS[0]])
        self.assertEqual(self.cmd(TWO, said), base)
        # (a path typed by hand is given as it is)
        self.assertEqual(self.cmd("", "IOService:/x"), base + ["-device", "IOService:/x"])

    def test_no_writer_is_said(self):
        self.assertEqual(burn.failure_hint(REFUSED)[0], "no_writer")
        self.assertEqual(burn.failure_hint("no media in drive")[0], "no_blank")

    def test_the_error_names_the_image(self):
        with mock.patch.object(tools, "is_macos", return_value=False), \
                mock.patch.object(tools, "find", return_value="/usr/bin/growisofs"), \
                mock.patch.object(tools, "run", side_effect=ToolFailedError("x", details={"output": REFUSED})), \
                self.assertRaises(ToolFailedError) as cm:
            burn.burn(self.iso, Reporter(), device="/dev/sr0")
        self.assertEqual((cm.exception.details["image"], cm.exception.details["problem"]), (self.iso, "no_writer"))


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestBurnAgain(unittest.TestCase):
    def test_the_image_is_burned_again_without_a_build(self):
        # (a Mac's temporary folder is a link, and the app gives the place itself)
        folder = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-again-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        server = test_gui.GuiServer(folder)
        self.addCleanup(server.close)
        server.call("/api/new", "POST", {"sample": True})
        iso = os.path.join(folder, "output", "MY_DISC.iso")
        os.makedirs(os.path.dirname(iso), exist_ok=True)
        with open(iso, "wb") as f:
            f.write(b"\0" * 4096)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            page.goto(f"{server.base}/#token={server.app.token}")
            until(page, "S.project && S.project.menus.length > 0")
            page.evaluate("""(iso) => { S.buildKind = "disc"; S.job = { id: "x", done: true, ok: false };
              S.jobEvents = [{ event: "step", step: "burn", message: "Burning the disc" },
                { event: "error", message: "burning the disc failed", code: "burn_failed", problem: "no_writer", image: iso }];
              select("build"); }""", iso)
            page.locator("#burn-again").wait_for()
            self.assertIn("ドライブが見つかりません", page.inner_text("#build-error-hint"))
            page.click("#burn-again")
            until(page, "S.burnImage && !document.querySelector('#modal').hidden")
            self.assertEqual(page.evaluate("S.burnImage.info.path"), iso)
            browser.close()


if __name__ == "__main__":
    unittest.main()
