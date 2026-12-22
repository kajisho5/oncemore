"""Every greyed command says why, and Build has the size of the DVD (DECISIONS §467)."""
import os
import shutil
import tempfile
import unittest

from tests import test_gui
from tests.test_assistant import until
from tests.test_dark_465 import make_project

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

# the greyed commands that say nothing, or a key without words
SILENT = """() => Object.keys(COMMANDS).map((id) => cmdItem(id)).filter((it) => it.disabled)
  .map((it) => [it.id, cmdWhy(it)]).filter(([, w]) => !w || /^why_|^gd_/.test(w)).map(([id]) => id)"""


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestWhy(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-why-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        make_project(self.dir)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)

    def open(self, p):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": 1500, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project && S.project.titles.length === 1")
        return browser, page, errors

    def test_every_greyed_command_says_why(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # (a timeline just chosen: its buttons are not there yet)
            page.evaluate("select('disc')")
            self.assertEqual(page.evaluate("() => { S.sel = { view: 'title', id: 't1' }; return (" + SILENT + ")(); }"), [])
            self.assertEqual(page.evaluate("() => cmdWhy(cmdItem('add_chapter'))"), "The recording is still being read.")
            for state in ("select('disc')", "select('title', 't1')", "select('menu', 'menu1')", "select('build')", "select('flow')",
                          "select('menu', 'menu1'); S.element = { kind: 'button', i: 0 }; S.sels = [S.element]; renderAll()",
                          "select('menu', 'menu1'); S.sels = [{ kind: 'button', i: 0 }, { kind: 'button', i: 1 }]; S.element = S.sels[0]; renderAll()",
                          "S.transcoding = true; select('title', 't1')", "S.transcoding = false; select('disc'); S.project = null"):
                page.evaluate(f"() => {{ {state} }}")
                self.assertEqual(page.evaluate(SILENT), [], state)
            self.assertEqual(errors, [])
            browser.close()

    def test_what_is_said(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('menu', 'menu1')")
            why = page.evaluate("() => Object.fromEntries(['undo', 'delete_page', 'trim_start', 'distribute_h'].map((id) => [id, cmdWhy(cmdItem(id))]))")
            self.assertEqual(why, {"undo": "There is nothing to undo.", "delete_page": "This menu has one page.",
                                   "trim_start": "Open a timeline first (the Timelines tab).",
                                   "distribute_h": "Select three or more objects on the menu first (Shift-click)."})
            # (in the menu itself)
            page.locator("#menubar button", has_text="Edit").first.click()
            page.locator(".popup button[disabled][title='There is nothing to undo.']").wait_for()
            self.assertEqual(errors, [])
            browser.close()

    def test_the_size_of_the_dvd_in_build(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('build')")
            page.select_option("#dvdsize", "DVD9")
            until(page, "S.project.disc.target === 'DVD9'")
            page.evaluate("commit((p) => { p.disc.layer_break = 't1:2'; })")
            page.select_option("#dvdsize", "DVD5")
            until(page, "S.project.disc.target === 'DVD5'")
            self.assertIsNone(page.evaluate("S.project.disc.layer_break ?? null"))
            page.select_option("#bformat", "bluray")
            page.locator("#bdsize").wait_for()
            self.assertEqual(page.locator("#dvdsize").count(), 0)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
