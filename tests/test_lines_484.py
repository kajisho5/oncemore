"""The colours and the lines of a menu's buttons (DECISIONS §484): the stage shows them as the disc
does, a button's words have a line of their own, and the text tool says what it does."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from oncemore import project as project_module
from oncemore.menu import MenuBuilder

from tests import test_gui
from tests.test_assistant import until
from tests.test_typeset import ink

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

STATIC = os.path.join(os.path.dirname(project_module.__file__), "gui", "static")


def one_menu(**menu):
    return {"version": 1, "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
            "titles": [{"id": "t1", "name": "Main film", "source": "media/one.mp4", "end_action": "menu:main"}], "menus": [{"id": "main", **menu}]}


class TestOnTheDisc(unittest.TestCase):
    """A button's own line, drawn into the picture; and lit, not doubled, by its highlight."""

    def shapes(self, button):
        data = one_menu(buttons=[{"id": "b", "label": "PLAY", "x": 100, "y": 200, "action": "title:t1", **button}])
        p = project_module.build_project(data, "/virtual/project.oncemore.json", check_files=False)
        work = tempfile.mkdtemp(prefix="oncemore-lines-")
        self.addCleanup(shutil.rmtree, work, True)
        builder = MenuBuilder(p, work)
        return [s[0] for s in builder.layout(p.menus[0])[0].shape if isinstance(s, tuple)]

    def test_one_line(self):
        self.assertIn("fill", self.shapes({}))                  # (the highlight's own line)
        self.assertNotIn("fill", self.shapes({"underline": True}))
        # struck through is not underlined: the highlight's line stays
        self.assertIn("fill", self.shapes({"strikethrough": True}))

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_drawn(self):
        from tests.test_cli import run_cli
        folder = tempfile.mkdtemp(prefix="oncemore-lines-")
        self.addCleanup(shutil.rmtree, folder, True)
        os.makedirs(os.path.join(folder, "media"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=2", "-c:v", "mpeg4", os.path.join(folder, "media", "one.mp4")], check=True)

        def bars(**button):
            with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
                json.dump(one_menu(buttons=[{"id": "b", "label": "PLAY", "x": 100, "y": 200, "size": 40, "action": "title:t1", **button}]), f)
            png = os.path.join(folder, "m.png")
            rc, out, err = run_cli("preview-menu", folder, "-o", png, "--state", "normal")
            self.assertEqual(rc, 0, err + out)
            at = ink(png, 854, 480)
            xs = [x for x in range(100, 400) if any(at(x, y) for y in range(190, 270))]
            return [y for y in range(190, 270) if all(at(x, y) for x in range(min(xs) + 2, max(xs) - 2))]
        self.assertEqual(bars(), [])
        self.assertTrue(bars(underline=True))
        self.assertTrue(bars(strikethrough=True))
        self.assertLess(max(bars(strikethrough=True)), min(bars(underline=True)))


class TestConversions(unittest.TestCase):
    """A text made a button, and a button a text, leave out what the other does not take: the
    project could not be opened again."""

    def test_the_lists_are_the_schemas(self):
        with open(os.path.join(STATIC, "app.js"), encoding="utf-8") as f:
            js = f.read()
        with open(os.path.join(os.path.dirname(project_module.__file__), "project.schema.json"), encoding="utf-8") as f:
            defs = json.load(f)["$defs"]
        named = {n: set(re.findall(r'"(\w+)"', re.search(rf"const {n} = \[(.*?)\];", js, re.S).group(1))) for n in ("BUTTON_ONLY", "TEXT_ONLY")}
        button, text = set(defs["button"]["properties"]), set(defs["text"]["properties"])
        # (a width is in both, and is another thing in each: a picture's, a box of words')
        self.assertEqual(named["BUTTON_ONLY"], (button - text) | {"width"})
        self.assertEqual(named["TEXT_ONLY"], (text - button) | {"width"})


BUTTONS = [
    {"id": "one", "label": "PLAY", "x": 60, "y": 60, "action": "title:t1"},
    {"id": "two", "label": "MENU", "x": 60, "y": 130, "action": "title:t1"},
    {"id": "own", "label": "MAKING", "x": 60, "y": 200, "action": "title:t1", "underline": True, "color": "#66DDFF"},
    {"id": "framed", "label": "BONUS", "x": 60, "y": 270, "action": "title:t1", "highlight": "frame"},
    {"id": "drawn", "label": "AREA", "x": 400, "y": 60, "action": "title:t1", "highlight_area": {"x": 560, "y": 60, "w": 40, "h": 40}},
]


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestOnTheStage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-lines-"))
        os.makedirs(os.path.join(cls.folder, "media"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=20", "-c:v", "mpeg4", "-g", "25",
                        os.path.join(cls.folder, "media", "one.mp4")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def open(self, titles=None, **menu):
        data = one_menu(**{"buttons": BUTTONS, **menu})
        if titles:
            data["titles"][0].update(titles)
        with open(os.path.join(self.folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        server = test_gui.GuiServer(self.folder)
        self.addCleanup(server.close)
        p = sync_playwright().start()
        self.addCleanup(p.stop)
        browser = test_gui.TestGuiBrowser.launch(self, p)
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(f"{server.base}/#token={server.app.token}")
        until(self.page, "S.project && S.project.menus.length === 1")
        self.page.evaluate("() => { LANG = 'ja'; S.snap = false; select('menu', 'main'); renderAll(); }")
        self.page.locator(".stage .el.button").first.wait_for()

    def tearDown(self):
        self.assertEqual(getattr(self, "errors", []), [])

    def look(self, i):
        return self.page.evaluate("""(i) => { const e = document.querySelector(`.stage .el.button[data-i="${i}"]`), c = getComputedStyle(e), a = getComputedStyle(e, "::after");
          // (2.0 draws the line under the letters by itself, where the disc has it; §494)
          const line = a.content !== "none" && e.matches(".lined") && a.height !== "0px" && a.backgroundColor;
          return { color: c.color, line: line ? "underline" : c.textDecorationLine, lineColor: line || c.textDecorationColor, frame: a.content === "none" || line ? "" : a.borderTopColor }; }""", i)

    def press(self, sel):
        b = self.page.locator(sel).bounding_box()
        self.page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)

    def test_the_colours_of_the_buttons_not_chosen(self):
        self.open(normal_color="#33FF66", highlight_color="#FFD400")
        gold, green = "rgb(255, 212, 0)", "rgb(51, 255, 102)"
        self.assertEqual(self.look(0), {"color": gold, "line": "underline", "lineColor": gold, "frame": ""})
        self.assertEqual(self.look(1), {"color": green, "line": "underline", "lineColor": green, "frame": ""})
        self.assertEqual(self.look(2)["color"], green)                       # (over its own blue)
        # a frame round it leaves the words as they are
        self.assertEqual(self.look(3), {"color": "rgb(255, 255, 255)", "line": "none", "lineColor": "rgb(255, 255, 255)", "frame": green})
        # taken off: the others are plain again, but for the line one has of its own
        self.press(".stage .el.button[data-i='1']")
        self.page.locator("[data-cs-on=normal_color]").uncheck()
        until(self.page, "!('normal_color' in S.project.menus[0])")
        self.assertEqual((self.look(1)["color"], self.look(1)["line"]), ("rgb(255, 255, 255)", "none"))
        self.assertEqual((self.look(2)["color"], self.look(2)["line"]), ("rgb(102, 221, 255)", "underline"))

    def test_a_colour_picked_is_seen(self):
        # the box was empty: a colour picked in it came out at 40%, and on the stage not at all
        self.open()
        self.press(".stage .el.button[data-i='1']")
        self.page.locator("[data-cs=normal_color]").evaluate("(e) => { e.value = '#f7ea00'; e.dispatchEvent(new Event('change', { bubbles: true })); }")
        until(self.page, "S.project.menus[0].normal_color === '#F7EA00'")
        self.assertEqual(self.look(1)["color"], "rgb(247, 234, 0)")

    def test_said_when_the_chosen_one_cannot_be_told(self):
        self.open(normal_color="#F7EA00", highlight_color="#FFE900")
        self.press(".stage .el.button[data-i='1']")
        said = self.page.locator("#btn-colours .cs-same")
        said.wait_for()
        self.assertIn("PLAY", said.inner_text())
        self.page.locator("[data-cs-on=normal_color]").uncheck()
        until(self.page, "!document.querySelector('#btn-colours .cs-same')")
        # the heading says whose colours they are
        self.assertIn("全ボタン共通", self.page.locator("#btn-colours h3").inner_text())

    def test_a_line_under_a_buttons_words(self):
        self.open()
        self.press(".stage .el.button[data-i='1']")
        self.page.locator("#inspector input[data-k=underline]").check()
        until(self.page, "S.project.menus[0].buttons[1].underline === true")
        self.assertEqual(self.look(1)["line"], "underline")
        self.page.locator("#inspector input[data-k=underline]").uncheck()
        until(self.page, "!('underline' in S.project.menus[0].buttons[1])")

    def test_the_text_tool(self):
        self.open()
        self.press(".stage .el.button[data-i='1']")
        self.page.click("[data-tool=text]")
        # chosen or not, the stage says what a click does now
        self.assertIn("クリック", self.page.locator(".stage .tool-tip").inner_text())
        # on words that are there: they are typed over, in place
        self.press(".stage .el.button[data-i='1']")
        until(self.page, "document.activeElement?.closest?.('.stage .el.button[data-i=\"1\"]') && S.tool === 'select'")
        self.page.keyboard.type("LIST")
        self.page.keyboard.press("Escape")
        until(self.page, "S.project.menus[0].buttons[1].label === 'LIST'")
        # Esc puts it down
        self.page.click("[data-tool=text]")
        self.page.locator(".stage .tool-tip").wait_for()
        self.page.keyboard.press("Escape")
        until(self.page, "S.tool === 'select' && !document.querySelector('.stage .tool-tip')")
        # on an empty place: a text, with its line among its properties
        self.page.click("[data-tool=text]")
        r = self.page.locator("#stage").bounding_box()
        self.page.mouse.click(r["x"] + r["width"] * 0.6, r["y"] + r["height"] * 0.8)
        until(self.page, "S.project.menus[0].texts?.length === 1")
        self.page.locator("#inspector input[data-k=underline]").wait_for()

    def test_a_drawn_highlight_is_grabbed(self):
        self.open()
        r = self.page.locator(".stage .hl-area").bounding_box()
        k = self.page.evaluate("document.querySelector('#stage').getBoundingClientRect().width / 720")
        m = self.page.mouse
        m.move(r["x"] + r["width"] / 2, r["y"] + r["height"] / 2)
        m.down()
        m.move(r["x"] + r["width"] / 2 + 50 * k, r["y"] + r["height"] / 2, steps=5)
        # the shape by itself, from the first drag on and while it is dragged too (§91, §511): its button is chosen
        moved = self.page.evaluate("[document.querySelector('.stage .hl-area').offsetLeft, document.querySelector('.stage .el.button[data-i=\"4\"]').offsetLeft]")
        m.up()
        until(self.page, "S.project.menus[0].buttons[4].highlight_area.x !== 560")
        b = self.page.evaluate("S.project.menus[0].buttons[4]")
        self.assertAlmostEqual(b["highlight_area"]["x"], 610, delta=2)
        self.assertEqual(b["x"], 400)
        self.assertAlmostEqual(moved[0], 610 * k, delta=3)
        self.assertAlmostEqual(moved[1], 400 * k, delta=3)
        self.assertEqual(self.page.evaluate("S.element"), {"kind": "button", "i": 4})

    def test_the_disc_picture_starts_where_the_disc_does(self):
        self.open(default_button="two")
        self.page.click("#exact")
        until(self.page, "!!S.preview")
        self.assertEqual(self.page.evaluate("S.preview.button"), "two")

    def test_text_and_button_and_back(self):
        full = {"text": "WORDS", "x": 100, "y": 300, "align": "center", "line_spacing": 4, "width": 200, "underline": True, "animate": {"duration": 1, "dx": 20}}
        self.open(texts=[full], background_color="#202020")
        self.press(".stage .el.text")
        self.page.evaluate("convertElement()")
        until(self.page, "S.project.menus[0].buttons.length === 6")
        made = self.page.evaluate("S.project")
        project_module.build_project(made, "/virtual/project.oncemore.json", check_files=False)
        self.assertTrue(made["menus"][0]["buttons"][5]["underline"])
        self.page.evaluate("() => { const b = S.project.menus[0].buttons[5]; b.highlight = 'shape'; S.element = { kind: 'button', i: 5 }; S.sels = [S.element]; convertElement(); }")
        until(self.page, "S.project.menus[0].buttons.length === 5")
        made = self.page.evaluate("S.project")
        project_module.build_project(made, "/virtual/project.oncemore.json", check_files=False)
        self.assertEqual(made["menus"][0]["texts"][0]["text"], "WORDS")

    def test_undo_beside_the_words_that_name_it(self):
        self.open()
        self.page.locator("#layers .layer-row[data-lk=button][data-li='1']").hover()
        self.page.locator("#layers .layer-row[data-lk=button][data-li='1'] [data-ldel]").click()
        until(self.page, "S.project.menus[0].buttons.length === 4")
        self.page.click("#st-undo")
        until(self.page, "S.project.menus[0].buttons.length === 5")
        self.assertEqual(self.page.locator("#st-undo").count(), 0)

    def test_a_chapter_row_opens_its_title(self):
        # the chapters listed in the left panel, with a menu open: a row did nothing
        self.open(titles={"chapters": [{"time": 0, "name": "A"}, {"time": 8, "name": "B"}]})
        self.page.evaluate("() => { S.lastTitle = 't1'; S.leftTab = 'timelines'; renderSidebar(); }")
        self.page.locator(".crow").nth(1).click()
        until(self.page, "S.sel.view === 'title' && S.playhead.t1 === 8")

    def test_the_menus_name_with_an_object_chosen(self):
        self.open()
        self.press(".stage .el.button[data-i='1']")
        self.page.locator(".proj-preview [data-seen=menuid]").click()
        until(self.page, "document.activeElement?.id === 'menu-id'")


if __name__ == "__main__":
    unittest.main()
