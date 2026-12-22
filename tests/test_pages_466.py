"""A button's text on lines, a chapter's name after its button's, and one look
on all pages of a menu (DECISIONS §466)."""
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
class TestPages(unittest.TestCase):
    def open(self, p):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": 1500, "height": 900}, locale="ja-JP")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        page.locator("#menu-id, #inspector h2").first.wait_for()
        until(page, "S.project && S.project.menus.length === 3")
        return browser, page, errors

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-pages-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        make_project(self.dir)
        path = os.path.join(self.dir, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["titles"][0].update(auto_chapter_menu=False, remote_menu="names")
        data["menus"][0]["buttons"][1]["action"] = "menu:names"
        # a menu of names on two pages, the first turned to from the disc's menu
        data["menus"] += [
            {"id": "names", "background_color": "#102030", "buttons": [
                {"id": "act1", "label": "1. One", "x": 80, "y": 100, "action": "chapter:t1:1"},
                {"id": "act2", "label": "2. Two", "x": 80, "y": 150, "action": "chapter:t1:2"},
                {"id": "next", "label": "NEXT", "x": 80, "y": 400, "action": "menu:names-2"}]},
            {"id": "names-2", "text_color": "#FFFF00", "buttons": [
                {"id": "act3", "label": "3. Three", "x": 80, "y": 100, "action": "chapter:t1:3"},
                {"id": "prev", "label": "PREV", "x": 80, "y": 400, "action": "menu:names"}]}]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)

    def pick(self, page, menu, i):
        page.evaluate("([m, i]) => { select('menu', m); S.element = { kind: 'button', i }; S.sels = [S.element]; renderAll(); }", [menu, i])
        page.locator("#label-body").wait_for()

    def test_a_line_break_in_a_button_s_text(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            self.pick(page, "menu1", 0)
            page.fill("#label-body", "PLAY\nALL")
            page.press("#label-body", "Tab")
            until(page, "S.project.menus[0].buttons[0].label === 'PLAY\\nALL'")
            # another word in it keeps the break
            self.pick(page, "menu1", 0)
            self.assertEqual(page.input_value("#label-body"), "PLAY\nALL")
            page.fill("#label-body", "PLAY\nIT")
            page.press("#label-body", "Tab")
            until(page, "S.project.menus[0].buttons[0].label === 'PLAY\\nIT'")
            # on the menu: Shift+Enter starts a line, Enter ends
            page.evaluate("commit((p) => { p.menus[0].buttons[0].label = 'PLAY'; }); S.element = null; S.sels = []; renderAll()")
            page.locator(".stage .el.button[data-i='1']").dblclick(position={"x": 6, "y": 8})
            page.keyboard.type("ALL")
            page.keyboard.press("Shift+Enter")
            page.keyboard.type("CHAPTERS")
            page.keyboard.press("Enter")
            until(page, "S.project.menus[0].buttons[1].label === 'ALL\\nCHAPTERS'")
            self.assertEqual(errors, [])
            browser.close()

    def test_the_chapter_s_name_follows_when_asked(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            self.pick(page, "names", 1)
            self.assertEqual(page.locator("#name-offer").count(), 0)
            page.fill("#label-body", "2. Second")
            page.press("#label-body", "Tab")
            page.locator("#name-offer-do").click()
            until(page, "chapterEntries(S.project.titles[0])[1].name === 'Second'")
            self.assertEqual(page.evaluate("S.project.menus[1].buttons[1].label"), "2. Second")
            self.assertEqual(page.locator("#name-offer").count(), 0)
            # a button that says something else than the chapter: nothing is asked
            page.evaluate("commit((p) => { p.menus[1].buttons[0].label = 'START'; })")
            self.pick(page, "names", 0)
            page.fill("#label-body", "BEGIN")
            page.press("#label-body", "Tab")
            until(page, "S.project.menus[1].buttons[0].label === 'BEGIN'")
            self.assertEqual(page.locator("#name-offer").count(), 0)
            self.assertEqual(errors, [])
            browser.close()

    def test_one_look_on_all_pages(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('menu', 'names')")
            page.locator("#pages-look-do").click()
            until(page, "S.project.menus[2].background_color === '#102030'")
            m = page.evaluate("S.project.menus[2]")
            self.assertNotIn("text_color", m)
            self.assertEqual([b["label"] for b in m["buttons"]], ["3. Three", "PREV"])
            self.assertEqual(page.locator("#pages-look").count(), 0)
            page.evaluate("undo()")
            self.assertEqual(page.evaluate("S.project.menus[2].text_color"), "#FFFF00")
            # a menu of one page: nothing is said
            page.evaluate("select('menu', 'menu1')")
            page.locator("#menu-id").wait_for()
            self.assertEqual(page.locator("#pages-look").count(), 0)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
