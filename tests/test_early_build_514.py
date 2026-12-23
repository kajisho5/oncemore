"""Making the disc, as people tried it by hand (DECISIONS §514): what is chosen
is what is burned, a burn's words reach the person, and what a build or a check
found leads to its place, in the page's language and by the names shown."""
import base64
import json
import os
import shutil
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
