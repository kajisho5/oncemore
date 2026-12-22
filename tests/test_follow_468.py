"""Links follow the pages of a chapter menu, and the small editor stays off what
it edits (DECISIONS §468)."""
import json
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


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestFollow(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-follow-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        make_project(self.dir)
        path = os.path.join(self.dir, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        # (a page for each of the three chapters)
        data["titles"][0]["auto_chapter_menu"] = {"chapters_per_page": 1}
        data["menus"][0]["buttons"] += [{"id": "last", "label": "LAST", "x": 120, "y": 400, "action": "menu:chapters_t1_3"},
                                        {"id": "sc", "label": "SCRIPT", "x": 320, "y": 400, "action": "commands:go"}]
        data["scripts"] = {"go": "play menu:chapters_t1_2"}
        data["flowchart"] = {"positions": {"menu:chapters_t1_3": [900, 40], "menu:chapters_t1_2": [600, 40]}}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)

    def open(self, p, size=(1500, 900)):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": size[0], "height": size[1]}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project && S.project.titles.length === 1")
        return browser, page, errors

    def test_links_follow_the_pages(self):
        links = """() => ({ last: P().menus[0].buttons.find((b) => b.id === 'last').action, script: P().scripts.go,
                            ch: P().menus[0].buttons.find((b) => b.id === 'ch').action, at: P().flowchart.positions })"""
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            was = page.evaluate(links)
            page.evaluate("commit((p) => { p.titles[0].auto_chapter_menu.chapters_per_page = 2; })")
            self.assertEqual(page.evaluate(links), {"last": "menu:chapters_t1_2", "script": "play menu:chapters_t1_2",
                                                    "ch": "menu:chapters_t1", "at": {"menu:chapters_t1_2": [600, 40]}})
            page.get_by_text("fewer pages now").first.wait_for()
            page.evaluate("undo()")
            self.assertEqual(page.evaluate(links), was)
            # (fewer chapters: the same)
            page.evaluate("commit((p) => { p.titles[0].chapters.length = 1; })")
            now = page.evaluate(links)
            self.assertEqual((now["last"], now["script"]), ("menu:chapters_t1", "play menu:chapters_t1"))
            page.evaluate("undo()")
            # (a title renamed takes its pages along, as before)
            page.evaluate("commit((p) => { renameRefs(p, 'title', 't1', 'show'); p.titles[0].id = 'show'; })")
            self.assertEqual(page.evaluate(links)["last"], "menu:chapters_show_3")
            self.assertEqual(errors, [])
            browser.close()

    def test_the_editor_is_off_what_it_edits(self):
        with sync_playwright() as p:
            for size in ((1500, 900), (900, 600)):
                browser, page, errors = self.open(p, size)
                page.evaluate("""() => { const d = document.createElement('div'); d.id = 'spot';
                  d.style.cssText = 'position:fixed;left:380px;top:250px;width:120px;height:80px'; document.body.appendChild(d);
                  editChapterLabel('t1', 1, d); }""")
                page.locator("#ch-edit").wait_for()
                a, b = page.locator("#ch-edit").bounding_box(), page.locator("#spot").bounding_box()
                apart = (a["x"] >= b["x"] + b["width"] or a["x"] + a["width"] <= b["x"]
                         or a["y"] >= b["y"] + b["height"] or a["y"] + a["height"] <= b["y"])
                self.assertTrue(apart, (size, a, b))
                self.assertGreaterEqual(a["y"], 0)
                self.assertLessEqual(a["x"] + a["width"], size[0])
                self.assertEqual(errors, [])
                browser.close()


if __name__ == "__main__":
    unittest.main()
