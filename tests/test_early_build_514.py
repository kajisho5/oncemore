"""Making the disc, as people tried it by hand (DECISIONS §514): what is chosen
is what is burned, a burn's words reach the person, and what a build or a check
found leads to its place, in the page's language and by the names shown."""
import base64
import json
import os
import shutil
import sys
import tempfile
import unittest
import unittest.mock

from tests import test_gui, test_seen_469
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


class Page(unittest.TestCase):
    """A project of its own for each class, and its page."""
    LANG = "ja-JP"
    SIZE = (1400, 900)

    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.mkdtemp(prefix="oncemore-514-")
        cls.addClassCleanup(shutil.rmtree, cls.top, ignore_errors=True)
        cls.dir = os.path.join(cls.top, "Recital")
        os.makedirs(cls.dir)
        cls.make(cls.dir)
        cls.server = test_gui.GuiServer(cls.dir)
        cls.addClassCleanup(cls.server.close)

    make = staticmethod(test_seen_469.make_project)

    def page(self, p, lang=None):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport=dict(zip(("width", "height"), self.SIZE)), locale=lang or self.LANG)
        self.errors, self.said = [], []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("dialog", lambda d: (self.said.append(d.message), d.accept()))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project?.titles?.length && document.querySelector('#sidebar .nav-item')")
        return page


def drop(page, selector, path):
    """A file dropped from the Finder: the page gets its name and what is in it."""
    with open(path, "rb") as f:
        data = base64.b64encode(f.read()).decode()
    page.evaluate("""([sel, name, b]) => {
      const d = new DataTransfer(), s = atob(b);
      d.items.add(new File([Uint8Array.from(s, (c) => c.charCodeAt(0))], name));
      for (const e of ["dragenter", "dragover", "drop"]) document.querySelector(sel).dispatchEvent(new DragEvent(e, { bubbles: true, cancelable: true, dataTransfer: d }));
    }""", [selector, os.path.basename(path), data])


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestChosenImage(Page):
    """The image burned is the one shown as chosen, and no other."""
    OFF = "document.querySelector('#fb-ok').disabled"
    SAYS = "document.querySelector('#fb-err').textContent"
    CHOSEN = "[...document.querySelectorAll('#fb-list [aria-selected=true]')].map((e) => e.dataset.iso || e.dataset.file).join()"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.out, cls.other = os.path.join(cls.dir, "output"), os.path.join(cls.top, "elsewhere")
        for path, n in ((cls.out + "/one.iso", 5000), (cls.out + "/two.iso", 7000), (cls.other + "/keep.iso", 9000),
                        (cls.other + "/photo.jpg", 100), (cls.other + "/letter.doc", 100)):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(b"x" * n)

    def go(self, page, path):
        page.fill("#fb-path", path)
        page.keyboard.press("Tab")

    def test_nothing_is_chosen_once_another_folder_is_asked_for(self):
        with sync_playwright() as p:
            page = self.page(p)
            for command, one, folder in (("burn_image", "[data-iso='one.iso']", self.out), ("link_files", "[data-file='photo.jpg']", self.other)):
                with self.subTest(command):
                    page.evaluate(f"void runCommand('{command}')")
                    page.locator("#fb-list button").first.wait_for()
                    self.go(page, folder)
                    page.locator("#fb-list " + one).wait_for()
                    # a folder that is not there
                    page.click("#fb-list " + one)
                    until(page, "!" + self.OFF)
                    self.go(page, "/nowhere/x")
                    until(page, self.SAYS)
                    self.assertEqual(page.evaluate(f"[{self.OFF}, {self.CHOSEN}]"), [True, ""])
                    # and the folder above, which is
                    page.click("#fb-list " + one)
                    until(page, "!" + self.OFF)
                    self.assertEqual(page.evaluate(self.SAYS), "")       # (the old refusal is gone)
                    page.click("#fb-up")
                    page.locator("#fb-list " + one).wait_for(state="detached")
                    self.assertTrue(page.evaluate(self.OFF))
                    page.evaluate("closeModal()")
            # a disc's titles: the same
            page.evaluate("""() => { const real = api; window.api = (u, o) => u.startsWith('/api/disc_titles') && !u.includes('nowhere')
              ? Promise.resolve({ path: 'x', label: 'X', titles: [{ number: 1, duration: 5, chapters: [], audio: [] }] }) : real(u, o); }""")
            page.evaluate("void runCommand('import_disc')")
            until(page, "document.querySelector('#fb-ok') && !" + self.OFF)
            self.go(page, "/nowhere/x")
            until(page, self.SAYS)
            self.assertTrue(page.evaluate(self.OFF))
            self.assertEqual(self.errors, [])

    def test_the_answer_to_the_image_chosen_last_counts(self):
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("void runCommand('burn_image')")
            page.locator("#fb-list [data-iso='two.iso']").wait_for()
            held = []
            page.route("**/api/disc_image?*", lambda route: held.append(route))
            page.click("#fb-list [data-iso='one.iso']")
            page.click("#fb-list [data-iso='two.iso']")
            while len(held) < 2:
                page.wait_for_timeout(50)
            held[1].continue_()
            until(page, "!" + self.OFF)
            with page.expect_response("**/api/disc_image?*"):
                held[0].continue_()
            page.unroute("**/api/disc_image?*")
            page.click("#fb-ok")
            page.locator("#bi-path").wait_for()
            self.assertEqual((os.path.basename(page.inner_text("#bi-path")), self.errors), ("two.iso", []))

    def test_a_file_typed_or_dropped(self):
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("void runCommand('burn_image')")
            page.locator("#fb-list [data-iso='one.iso']").wait_for()
            # typed, and no image: what it is, not that it is not there
            self.go(page, self.other + "/photo.jpg")
            until(page, self.SAYS)
            self.assertIn("「photo.jpg」はディスクイメージではありません", page.evaluate(self.SAYS))
            page.click("#fb-list [data-iso='keep.iso']")
            until(page, "!" + self.OFF)
            self.assertEqual(page.evaluate(self.SAYS), "")
            # dropped on the dialog: chosen when its folder is shown
            drop(page, "#modal", self.out + "/one.iso")
            until(page, self.SAYS)
            self.assertEqual(page.evaluate(f"[{self.OFF}, {self.CHOSEN}]"), [True, ""])
            self.go(page, self.out)
            until(page, f"!{self.OFF} && {self.CHOSEN} === 'one.iso' && !{self.SAYS}")
            page.evaluate("closeModal()")
            # dropped on the window: no file of the project, so what it is for is asked
            sent = []
            page.on("request", lambda r: sent.append(r.url) if "/api/upload" in r.url else None)
            drop(page, "body", self.out + "/two.iso")
            page.click("#di-burn")
            until(page, f"document.querySelector('#bi-info') && !{self.OFF} && {self.CHOSEN} === 'two.iso'")
            drop(page, "body", self.other + "/keep.iso")
            until(page, self.SAYS)
            page.evaluate("closeModal()")
            drop(page, "body", self.other + "/keep.iso")
            page.click("#di-import")
            page.locator("#dk-titles").wait_for()
            self.assertEqual((sent, self.said, self.errors), ([], [], []))
            # a recording's own path typed where one is linked
            page.evaluate("void runCommand('link_files')")
            page.locator("#fb-list button").first.wait_for()
            self.go(page, self.other + "/letter.doc")
            until(page, self.SAYS)
            self.assertIn("「letter.doc」", page.evaluate(self.SAYS))
            self.go(page, self.other + "/photo.jpg")
            until(page, f"!{self.OFF} && {self.CHOSEN} === 'photo.jpg'")

    def test_the_folder_of_a_file(self):
        """/api/dirs with a file's own path."""
        code, r = self.server.call("/api/dirs?files=iso&path=" + self.other + "/photo.jpg")
        self.assertEqual((code, os.path.basename(r["path"]), r["named"], [f["name"] for f in r["files"]]), (200, "elsewhere", "photo.jpg", ["keep.iso"]))
        self.assertNotIn("named", self.server.call("/api/dirs?path=" + self.other)[1])
        self.assertEqual(self.server.call("/api/dirs?path=" + self.other + "/none.jpg")[0], 404)


WRITER = r"""#!/bin/sh
# growisofs in the tests: it writes nothing, and says what the file `mode` beside it asks for, where the real one
# says it (its errors on stderr)
here=$(dirname "$0"); mode=$(cat "$here/mode"); echo "$@" >> "$here/calls"
[ "$mode" = second ] && { [ "$(grep -c . "$here/calls")" -eq 2 ] && mode=used || mode=well; }
case "$mode" in
  used) echo ':-( /dev/sr0: media is not blank' >&2; exit 1;;
  unknown) echo ':-( /dev/sr0: media is not recognized as recordable DVD: 10' >&2; exit 1;;
  busy) echo ':-( unable to open64("/dev/sr0"): Device or resource busy' >&2; exit 1;;
  small) echo ':-( /dev/sr0: 2295104 blocks are free, 4000000 to be written!' >&2; exit 1;;
  scratched) echo ':-[ WRITE@LBA=2e0h failed with SK=3h/ASC=0Ch/ACQ=00h]: Input/output error' >&2; exit 5;;
esac
for i in 2 5 9; do echo "  ${i}0000000/100000000 (${i}0.0%) @4.0x, remaining 0:05"; sleep 0.2; done
[ "$mode" = slow ] && while [ "$(cat "$here/mode")" = slow ]; do sleep 0.1; done
exit 0
"""


@unittest.skipIf(sys.platform == "darwin", "a Mac burns with its own program")
@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestBurn(Page):
    """What the disc writer says reaches the person (a writer that says it on stderr, as growisofs does)."""

    @classmethod
    def setUpClass(cls):
        cls.tool = tempfile.mkdtemp(prefix="oncemore-514-writer-")
        cls.addClassCleanup(shutil.rmtree, cls.tool, ignore_errors=True)
        exe = os.path.join(cls.tool, "growisofs")
        with open(exe, "w", encoding="utf-8") as f:
            f.write(WRITER)
        os.chmod(exe, 0o755)
        env = unittest.mock.patch.dict(os.environ, {"PATH": cls.tool + os.pathsep + os.environ["PATH"]})
        env.start()
        cls.addClassCleanup(env.stop)
        cls.writes("well")
        super().setUpClass()
        cls.iso = os.path.join(cls.dir, "output", "one.iso")
        os.makedirs(os.path.dirname(cls.iso))
        with open(cls.iso, "wb") as f:
            f.write(b"x" * 5000)

    @classmethod
    def writes(cls, mode):
        with open(os.path.join(cls.tool, "mode"), "w", encoding="utf-8") as f:
            f.write(mode)
        open(os.path.join(cls.tool, "calls"), "w", encoding="utf-8").close()

    def calls(self):
        with open(os.path.join(self.tool, "calls"), encoding="utf-8") as f:
            return f.read().splitlines()

    def box(self, page):
        page.evaluate("closeModal()")
        page.evaluate("(path) => { S.recorder = '/dev/sr0'; burnImageRun({ path, kind: 'dvd', bytes: 5000 }); }", self.iso)
        page.locator("#bi-go").wait_for()

    def test_why_it_failed_is_said(self):
        want = {"used": "空のディスクが入っていないか", "unknown": "空のディスクが入っていないか", "busy": "ドライブが使用中です",
                "small": "このディスクに入りきりません", "scratched": "速度を落として試してください"}
        with sync_playwright() as p:
            page = self.page(p)
            for mode, says in want.items():
                with self.subTest(mode):
                    self.writes(mode)
                    self.box(page)
                    page.click("#bi-go")
                    until(page, "document.querySelector('#bi-error')")
                    told = page.inner_text("#bi-error")
                    self.assertIn(says, told)
                    self.assertIn(":-", told)                       # (the writer's own words, for who asks for help)
                    self.assertNotIn("burn.log", told)              # (this writer's log has another name, on the line below)
                    self.assertIn("burn-dev_sr0.log", told)
            self.assertEqual(self.errors, [])

    def test_the_next_copy_waits_for_a_blank_disc(self):
        with sync_playwright() as p:
            page = self.page(p)
            self.writes("second")                  # (the disc just written is still in the drive the first time it looks)
            self.box(page)
            page.check("#bi-auto")
            page.fill("#bi-copies", "2")
            page.keyboard.press("Tab")
            page.click("#bi-go")
            until(page, "document.querySelector('.bi-lane-state').innerText.includes('空のディスクを待っています')")
            until(page, "document.querySelector('.bi-lane-state').innerText.includes('2 枚書き込みました')")
            self.assertEqual((len(self.calls()), self.errors), (3, []))


def not_writable():
    """A folder that may not be written here though its mode lets its owner: the system's, and for root a disk that only reads."""
    if os.geteuid():
        return "/usr"
    with open("/proc/mounts", encoding="utf-8") as f:
        mounts = [line.split() for line in f]
    return next((m[1] for m in mounts if "ro" in m[3].split(",") and os.path.isdir(m[1])), None)


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestBuild(Page):
    """What a check and a build say, and where it leads."""

    def start(self, page):
        """Build pressed; the card of how it ended."""
        page.evaluate("S.job = null; S.jobEvents = []; renderSidebar()")
        page.click("#start")
        page.locator(".result-err, .result-ok").wait_for(timeout=600_000)
        return page.inner_text(".result-err, .result-ok")

    def test_a_folder_that_cannot_be_written(self):
        image, folder = os.path.join(self.dir, "letter.iso"), not_writable()
        with open(image, "wb") as f:
            f.write(b"x")
        with sync_playwright() as p:
            page = self.page(p)
            page.click("[data-lt=build]")
            for where, says in ((image, f"「{image}」はフォルダーではなくファイルです。"), (folder, f"{folder} に書き込めません。")):
                for fmt in ("dvd", "web", "mp4"):
                    with self.subTest(where, fmt=fmt):
                        if where is None:
                            self.skipTest("root, and no disk here that only reads")
                        page.fill("#outfolder", where)
                        page.keyboard.press("Tab")
                        page.select_option("#bformat", fmt)
                        told = self.start(page)
                        self.assertIn(says, told)
                        for inside in ("oncemore の中で", "Traceback", ".MYDISC"):
                            self.assertNotIn(inside, told)
            self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
