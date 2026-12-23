"""File > Burn disc image (DECISIONS §186): an image made before, burned
again, one copy after another, without building it again. There is no disc
writer in CI: burn.burn is replaced and records what it was asked."""

import builtins
import io
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import burn, cli, discimage, iso, tools
from oncemore.errors import OncemoreError, ToolFailedError

from .test_disc_name import fake_video_ts
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

COMMAND = burn.command        # (the real one; some tests replace it)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_images(folder):
    """A DVD image (ISO 9660 + UDF 1.02) and a Blu-ray image (UDF 2.50 only)."""
    os.makedirs(folder, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="oncemore-bi-src-")
    try:
        fake_video_ts(os.path.join(tmp, "dvd"))
        iso.make_iso(os.path.join(tmp, "dvd"), os.path.join(folder, "MY_DISC.iso"), "MY_DISC",
                     "builtin")
        os.makedirs(os.path.join(tmp, "bd", "BDMV"))
        with open(os.path.join(tmp, "bd", "BDMV", "index.bdmv"), "wb") as f:
            f.write(b"INDX0200")
        discimage.write_bluray(os.path.join(tmp, "bd"), os.path.join(folder, "MY_DISC_BD.iso"),
                               "MY_DISC")
    finally:
        shutil.rmtree(tmp, True)


class FakeBurner:
    """Stands in for burn.burn: records each call, says the step, and fails
    or waits when told to."""

    def __init__(self):
        self.calls = []
        self.error = None
        self.gate = None

    def __call__(self, iso, rep, device=None, log=None, layer_break="auto"):
        self.calls.append({"iso": iso, "device": device, "layer_break": layer_break})
        rep.step("burn", "Burning the disc")
        if self.gate:
            self.gate.wait(10)
        if self.error:
            raise self.error
        return {"burned": iso, "device": device, "burn_layer_break": None}


class TestImageKind(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-bi-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        make_images(self.dir)

    def test_kinds(self):
        self.assertEqual(burn.image_kind(os.path.join(self.dir, "MY_DISC.iso")), "dvd")
        self.assertEqual(burn.image_kind(os.path.join(self.dir, "MY_DISC_BD.iso")), "bluray")
        # a DVD image without its ISO 9660 part: told by its UDF revision (1.02)
        with open(os.path.join(self.dir, "MY_DISC.iso"), "rb") as f:
            data = bytearray(f.read())
        data[16 * 2048:17 * 2048] = bytes(2048)
        with open(os.path.join(self.dir, "udf.iso"), "wb") as f:
            f.write(data)
        self.assertEqual(burn.image_kind(os.path.join(self.dir, "udf.iso")), "dvd")
        for name, data in (("zero.iso", bytes(8192)), ("short.iso", b"x")):
            with open(os.path.join(self.dir, name), "wb") as f:
                f.write(data)
            self.assertIsNone(burn.image_kind(os.path.join(self.dir, name)), name)
        self.assertIsNone(burn.image_kind(os.path.join(self.dir, "none.iso")))
        info = burn.image_info(os.path.join(self.dir, "MY_DISC_BD.iso"))
        self.assertEqual((info["kind"], info["bytes"]),
                         ("bluray", os.path.getsize(os.path.join(self.dir, "MY_DISC_BD.iso"))))


class TestBurnFailures(unittest.TestCase):
    """Before: an image too big for its kind of disc is refused. After a
    failure: the log stays and a hint is chosen from its words (the burner's
    runner replaced by one that fails with the given output)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-bi-fail-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        make_images(self.dir)
        self.dvd = os.path.join(self.dir, "MY_DISC.iso")
        self.bd = os.path.join(self.dir, "MY_DISC_BD.iso")
        self.rep = mock.Mock()
        p = mock.patch.object(burn, "command", return_value=["burner"])
        p.start()
        self.addCleanup(p.stop)

    def failing(self, output):
        def run(cmd, log=None, what=None, **kw):
            with open(log, "w", encoding="utf-8") as f:
                f.write("$ burner\n" + output)
            raise ToolFailedError("burning the disc failed (exit 1)",
                                  details={"log": log, "output": output[-200:]})
        return mock.patch.object(tools, "run", run)

    def test_hints(self):
        log = os.path.join(self.dir, "burn.log")
        for output, problem in (
                ("Error: no device found", "no_writer"),
                ("hdiutil: burn failed - could not find a burner", "no_writer"),
                ("Please insert a disc. No media in the drive", "no_blank"),
                ("The disc is not blank", "no_blank"),
                ("media is read-only", "no_blank"),
                ("Not enough space on the disc", "too_small"),
                ("Writing track\nVerifying burn...\nThe verification failed", "verify"),
                ("The device is busy", "busy"),
                ("Device in use by another process", "busy"),
                ("something nobody expected (code 0x80020022)", "other")):
            with self.failing(output), self.assertRaises(ToolFailedError) as cm:
                burn.burn(self.dvd, self.rep, log=log, layer_break=None)
            e = cm.exception
            self.assertEqual(e.details["problem"], problem, output)
            self.assertEqual(e.details["log"], log)                      # (the raw log stays)
            self.assertEqual(e.details["output"], output[-200:])
            self.assertEqual(e.message, "burning the disc failed (exit 1)")
            self.assertTrue(e.hint, output)
            with open(log, encoding="utf-8") as f:
                self.assertIn(output, f.read())
        self.assertIn(log, e.hint)                                       # (other: says where)
        self.assertIn("lower speed", e.hint)
        # no log file (the command line's `oncemore burn`): the output is read
        with mock.patch.object(
                tools, "run", side_effect=ToolFailedError("failed", details={"output": "No disc"})), \
                self.assertRaises(ToolFailedError) as cm:
            burn.burn(self.dvd, self.rep, layer_break=None)
        self.assertEqual(cm.exception.details["problem"], "no_blank")

    def test_verification_stays_on(self):
        # (hdiutil checks the disc after writing unless told -noverifyburn)
        with mock.patch.object(tools, "is_macos", return_value=True), \
                mock.patch.object(tools, "find", return_value="/usr/bin/hdiutil"):
            cmd = COMMAND(self.dvd, "/dev/disk9")
        self.assertEqual(cmd, ["/usr/bin/hdiutil", "burn", self.dvd, "-forceclose",
                               "-device", "/dev/disk9"])

    def grow(self, path, size):
        with open(path, "r+b") as f:
            f.truncate(size)                     # (sparse: nothing is written)

    def test_too_big_refused(self):
        from oncemore.bluray import CAPACITY as BD
        from oncemore.project import CAPACITY as DVD
        self.grow(self.dvd, DVD["DVD9"] + 2048)
        with mock.patch.object(tools, "run") as run, self.assertRaises(OncemoreError) as cm:
            burn.burn(self.dvd, self.rep)
        run.assert_not_called()
        self.assertEqual(cm.exception.message,
                         "MY_DISC.iso is 8.5 GB, more than a dual-layer DVD (DVD9) holds (8.5 GB)")
        self.assertEqual(cm.exception.details["problem"], "too_big")
        self.grow(self.bd, BD["BD50"] + 10**9)
        with mock.patch.object(tools, "run") as run, self.assertRaises(OncemoreError) as cm:
            burn.burn(self.bd, self.rep)
        self.assertIn("51.1 GB, more than a dual-layer Blu-ray (BD50) holds (50.1 GB)",
                      cm.exception.message)
        # over one layer: burned, with a warning that it needs a dual-layer blank
        self.grow(self.bd, BD["BD25"] + 2048)
        with mock.patch.object(tools, "run") as run:
            burn.burn(self.bd, self.rep, layer_break=None)
        run.assert_called_once()
        self.assertIn("dual-layer blank (BD50)", self.rep.warn.call_args[0][0])
        with open(self.dvd, "r+b") as f:
            f.truncate(DVD["DVD5"] + 2048)
        self.rep.reset_mock()
        with mock.patch.object(tools, "run"):
            burn.burn(self.dvd, self.rep, layer_break=None)
        self.assertIn("(DVD9)", self.rep.warn.call_args[0][0])


class TestBurnImageApi(unittest.TestCase):
    def setUp(self):
        # (no project in the folder: burning an image needs none)
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-bi-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.out = os.path.join(self.dir, "output")
        make_images(self.out)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.burner = FakeBurner()
        patcher = mock.patch.object(burn, "burn", self.burner)
        patcher.start()
        self.addCleanup(patcher.stop)

    def finish(self, job):
        for _ in range(200):
            code, r = self.s.call(f"/api/jobs/{job}")
            if r["done"]:
                return r
            time.sleep(0.05)
        self.fail("the burn did not finish")

    def burn_image(self, path, **body):
        return self.s.call("/api/burn_image", "POST", dict(body, path=path))

    def test_burn_the_same_image_again(self):
        code, r = self.burn_image("output/MY_DISC.iso", device="/dev/sr1")
        self.assertEqual(code, 200, r)
        self.assertEqual((r["kind"], r["path"]), ("dvd", os.path.join(self.out, "MY_DISC.iso")))
        done = self.finish(r["job"])
        self.assertTrue(done["ok"], done)
        self.assertEqual(done["kind"], "burn_image")
        self.assertEqual(done["events"][0]["step"], "burn")
        self.assertEqual(done["events"][-1]["burned"], os.path.join(self.out, "MY_DISC.iso"))
        # another copy: the same image, nothing built
        code, r = self.burn_image("output/MY_DISC.iso", device="/dev/sr1")
        self.assertTrue(self.finish(r["job"])["ok"])
        self.assertEqual(self.burner.calls, 2 * [{"iso": os.path.join(self.out, "MY_DISC.iso"),
                                                  "device": "/dev/sr1", "layer_break": "auto"}])
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".work")))
        # a Blu-ray image: no layer break looked for (as the build's BD burn)
        code, r = self.burn_image("output/MY_DISC_BD.iso")
        self.assertEqual(r["kind"], "bluray")
        self.finish(r["job"])
        self.assertEqual(self.burner.calls[-1]["layer_break"], None)
        self.assertEqual(self.burner.calls[-1]["device"], None)

    def test_image_outside_the_project_from_the_chooser(self):
        other = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-bi-other-"))
        self.addCleanup(shutil.rmtree, other, True)
        shutil.copy(os.path.join(self.out, "MY_DISC.iso"), os.path.join(other, "Copy.ISO"))
        code, r = self.s.call("/api/dirs?" + "path=" + other + "&files=iso")
        self.assertEqual(code, 200, r)
        self.assertEqual([f["name"] for f in r["files"]], ["Copy.ISO"])
        code, r = self.burn_image(os.path.join(other, "Copy.ISO"))
        self.assertEqual(code, 200, r)
        self.assertTrue(self.finish(r["job"])["ok"])
        self.assertEqual(self.burner.calls[-1]["iso"], os.path.join(other, "Copy.ISO"))

    def test_chooser_lists_images(self):
        with open(os.path.join(self.out, "notes.txt"), "w") as f:
            f.write("x")
        os.makedirs(os.path.join(self.out, "MY_DISC"))
        code, r = self.s.call("/api/dirs?path=" + self.out + "&files=iso")
        self.assertEqual([f["name"] for f in r["files"]], ["MY_DISC.iso", "MY_DISC_BD.iso"])
        self.assertEqual([d["name"] for d in r["dirs"]], ["MY_DISC"])
        self.assertEqual(r["files"][0]["bytes"], os.path.getsize(os.path.join(self.out, "MY_DISC.iso")))
        # the folder chooser of File > Open is as it was
        code, r = self.s.call("/api/dirs?path=" + self.out)
        self.assertNotIn("files", r)
        self.assertEqual(self.s.call("/api/dirs?path=" + self.out + "&files=all")[0], 400)
        code, r = self.s.call("/api/disc_image?path=output/MY_DISC_BD.iso")
        self.assertEqual((code, r["kind"]), (200, "bluray"))

    def test_refused(self):
        with open(os.path.join(self.out, "notes.txt"), "w") as f:
            f.write("x")
        os.makedirs(os.path.join(self.out, "folder.iso"))
        for path, status in (("output/notes.txt", 400), ("output/none.iso", 404),
                             ("output/folder.iso", 404), ("../elsewhere.iso", 403),
                             (os.path.join(self.out, "notes.txt"), 400), ("", 400), (None, 400),
                             (7, 400)):
            code, r = self.burn_image(path)
            self.assertEqual(code, status, (path, r))
            self.assertEqual(self.s.call("/api/disc_image?" + f"path={path or ''}")[0],
                             status if isinstance(path, str) else 400, path)
        self.assertEqual(self.burn_image("output/MY_DISC.iso", device=3)[0], 400)
        self.assertEqual(self.burner.calls, [])

    def test_burner_errors_pass_through(self):
        self.burner.error = OncemoreError("no DVD writer found (looked for /dev/dvd, /dev/sr0)",
                                          hint="Connect a DVD writer, or name its device.")
        code, r = self.burn_image("output/MY_DISC.iso")
        done = self.finish(r["job"])
        self.assertFalse(done["ok"])
        err = done["events"][-1]
        self.assertEqual(err["event"], "error")
        self.assertIn("no DVD writer found", err["message"])
        self.assertEqual(err["hint"], "Connect a DVD writer, or name its device.")

    def test_too_big_refused_before_the_job(self):
        from oncemore.project import CAPACITY
        with open(os.path.join(self.out, "MY_DISC.iso"), "r+b") as f:
            f.truncate(CAPACITY["DVD9"] + 2048)
        code, r = self.burn_image("output/MY_DISC.iso")
        self.assertEqual(code, 422, r)
        self.assertEqual(r["problem"], "too_big")
        self.assertIn("DVD9", r["error"])
        self.assertEqual(self.burner.calls, [])

    def test_one_at_a_time_and_named_in_state(self):
        self.burner.gate = threading.Event()
        code, r = self.burn_image("output/MY_DISC.iso")
        job = r["job"]
        code, st = self.s.call("/api/state")
        self.assertEqual(st["job"], {"id": job, "kind": "burn_image",
                                     "path": os.path.join(self.out, "MY_DISC.iso")})
        code, r = self.burn_image("output/MY_DISC.iso")
        self.assertEqual(code, 422)
        self.assertIn("already running", r["error"])
        self.burner.gate.set()
        self.finish(job)


class TestBurnCopiesCli(unittest.TestCase):
    """`oncemore burn --copies N`: N discs, waiting for a blank one between."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-bi-cli-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.iso = os.path.join(self.dir, "x.iso")
        with open(self.iso, "wb") as f:
            f.write(bytes(2048))
        self.burner = FakeBurner()
        for p in (mock.patch.object(burn, "burn", self.burner),
                  mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO())):
            p.start()
            self.addCleanup(p.stop)

    def run_cli(self, answers, *args, tty=True):
        with mock.patch("sys.stdin.isatty", return_value=tty), \
                mock.patch.object(builtins, "input", side_effect=list(answers)):
            return cli.main(["burn", self.iso, *args])

    def test_copies(self):
        self.assertEqual(self.run_cli(["", ""], "--copies", "3"), 0)
        self.assertEqual(len(self.burner.calls), 3)
        self.assertIn("Insert a blank disc", __import__("sys").stderr.getvalue())

    def test_stop_early(self):
        self.assertEqual(self.run_cli(["q"], "--copies", "5"), 0)
        self.assertEqual(len(self.burner.calls), 1)

    def test_needs_a_terminal(self):
        self.assertNotEqual(self.run_cli([], "--copies", "2", tty=False), 0)
        self.assertEqual(self.burner.calls, [])
        self.assertEqual(self.run_cli([], tty=False), 0)              # (one copy: as before)
        self.assertEqual(len(self.burner.calls), 1)
        with self.assertRaises(SystemExit):
            self.run_cli([], "--copies", "0")


class TestBurnImageStrings(unittest.TestCase):
    STATIC = os.path.join(ROOT, "oncemore", "gui", "static")

    def read(self, name):
        with open(os.path.join(self.STATIC, name), encoding="utf-8") as f:
            return f.read()

    def test_menu_item_and_strings(self):
        js = self.read("app.js")
        start = js.index("const I18N = {")
        en, ja = js[start:js.index("\n};", start)].split("\n  ja: {")
        self.assertIn('cmd_burn_image: "Burn disc image…"', en)
        self.assertIn('cmd_burn_image: "ディスクイメージを書き込む…"', ja)
        self.assertIn('bi_another: "Burn another copy"', en)
        self.assertIn('bi_another: "もう 1 枚書き込む"', ja)
        file_menu = js[js.index('["m_file", ['):js.index('["m_edit", [')]
        self.assertIn('"burn_image"', file_menu)
        self.assertRegex(js, r"\n  burn_image: \{ run: ")

    def test_manual_says_how(self):
        for name, heading in (("manual-en.md", "## Checking and building {#build}"),
                              ("manual-ja.md", "## チェックとビルド {#build}")):
            md = self.read(name)
            part = md[md.index(heading):md.index("\n## ", md.index(heading) + 1)]
            self.assertIn("hdiutil burn", part, name)
            self.assertRegex(part, r"Burn a finished disc|完成したディスクを書き込む", name)      # (its name since 2.0; §497)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestBurnImageApp(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-bi-app-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        make_images(os.path.join(self.dir, "output"))
        self.burner = FakeBurner()
        patcher = mock.patch.object(burn, "burn", self.burner)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_menu_dialog_and_another_copy(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors, said = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("dialog", lambda d: (said.append(d.message), d.accept()))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
            page.click("#menubar > button:has-text('File')")
            page.click(".popup button:has-text('Burn disc image…')")
            # the chooser opens on output/ and lists the images there
            page.locator("#fb-list [data-iso='MY_DISC.iso']").wait_for()
            self.assertEqual(page.input_value("#fb-path"), os.path.join(self.dir, "output"))
            self.assertTrue(page.is_disabled("#fb-ok"))
            page.click("#fb-list [data-iso='MY_DISC_BD.iso']")
            page.locator("#bi-info", has_text="Blu-ray").wait_for()
            page.click("#fb-list [data-iso='MY_DISC.iso']")
            page.locator("#bi-info", has_text="DVD-Video").wait_for()
            page.click("#fb-ok")
            page.locator("#bi-path", has_text="MY_DISC.iso").wait_for()
            page.fill("#bi-device", "/dev/sr7")
            page.click("#bi-go:has-text('Burn')")
            page.locator("#bi-state", has_text="1 copy burned").wait_for()
            # another copy: after a blank disc is in
            page.click("#bi-go:has-text('Burn another copy')")
            page.locator("#bi-state", has_text="2 copies burned").wait_for()
            self.assertEqual(len(said), 1)
            self.assertIn("Insert a blank disc", said[0])
            iso_path = os.path.join(self.dir, "output", "MY_DISC.iso")
            self.assertEqual(self.burner.calls, 2 * [{"iso": iso_path, "device": "/dev/sr7",
                                                      "layer_break": "auto"}])
            # a failure on the third: said with its hint, the copies done still
            # counted, and Try again with a new blank disc
            self.burner.error = OncemoreError("burning the disc failed (exit 1)",
                                              hint="(the English hint)",
                                              details={"problem": "no_blank", "output": "no media"})
            page.click("#bi-go")
            page.locator("#bi-error", has_text="burning the disc failed").wait_for()
            page.locator("#bi-hint", has_text="no blank disc in the writer").wait_for()
            self.assertEqual(page.inner_text("#bi-state"), "✓ 2 copies burned")
            self.burner.error = None
            page.click("#bi-go:has-text('Try again')")
            page.locator("#bi-state", has_text="3 copies burned").wait_for()
            self.assertEqual(page.locator("#bi-error").count(), 0)
            self.assertEqual(len(said), 3)            # (each copy after the first)
            self.assertEqual(len(self.burner.calls), 4)
            # in Japanese
            page.keyboard.press("Escape")
            page.evaluate("window.oncemoreCommand('language')")
            page.click("#menubar > button:has-text('ファイル')")
            page.locator(".popup button:has-text('ディスクイメージを書き込む…')").wait_for()
            self.assertEqual(errors, [])
            browser.close()

    def test_another_dialog_stays_while_it_burns(self):
        """A dialog opened while a disc is burned is not drawn over by the burn's, which comes back when it is asked for."""
        from .test_gui import TestGuiBrowser
        self.burner.gate = threading.Event()
        self.addCleanup(self.burner.gate.set)
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
            page.evaluate("(path) => api('/api/disc_image?' + new URLSearchParams({ path })).then((i) => burnImageRun(i))",
                          os.path.join(self.dir, "output", "MY_DISC.iso"))
            page.click("#bi-go")
            page.locator("#bi-state", has_text="Burning").wait_for()
            page.keyboard.press("Escape")
            page.wait_for_selector("#modal", state="hidden")
            page.evaluate("runCommand('preferences')")
            head = page.inner_text("#modal-body h2")
            for _ in range(2):            # (what the burn says is asked for on and on)
                with page.expect_response(lambda r: "/api/jobs/" in r.url):
                    pass
            page.evaluate("() => new Promise((done) => requestAnimationFrame(() => setTimeout(done)))")
            self.assertEqual(page.inner_text("#modal-body h2"), head)
            page.keyboard.press("Escape")
            page.evaluate("runCommand('burn_image')")
            page.locator("#bi-state", has_text="Burning").wait_for()
            self.burner.gate.set()
            page.locator("#bi-state", has_text="1 copy burned").wait_for()
            self.assertEqual((errors, len(self.burner.calls)), ([], 1))
            browser.close()


if __name__ == "__main__":
    unittest.main()
