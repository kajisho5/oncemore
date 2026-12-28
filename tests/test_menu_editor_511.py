"""The menu editor as people used it (DECISIONS §511), with a real mouse and keyboard: things on the menu
chosen, dragged, pulled, turned, typed into, stacked, pasted and dropped, and the stage beside the disc."""
import base64
import json
import os
import sys
import re
import shutil
import subprocess
import tempfile
import unittest

from tests import pagekeys, test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

READY = bool(sync_playwright and shutil.which("ffmpeg"))
PROJECT = {
    "version": 1, "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
    "titles": [
        {"id": "t1", "name": "Concert", "source": "media/one.mp4", "end_action": "menu:main",
         "chapters": [{"time": 0, "name": "Opening"}, {"time": 4, "name": "Second"}, {"time": 8, "name": "Finale"}]},
        {"id": "t2", "name": "Joined", "clips": [{"source": "media/one.mp4", "out": 5}, {"source": "media/two.mp4", "in": 2}], "end_action": "menu:main"},
        {"id": "t3", "name": "Quiz", "source": "media/two.mp4", "end_action": "menu:main"}],
    "menus": [
        {"id": "main", "background_color": "#101820", "guides": {"horizontal": [], "vertical": [360]},
         "texts": [{"text": "Welcome", "x": 60, "y": 30}, {"text": "Turned", "x": 540, "y": 40, "size": 20, "rotate": 20},
                   {"text": "Boxed words that wrap in it", "x": 40, "y": 370, "size": 18, "width": 150}],
         "shapes": [{"x": 300, "y": 30, "w": 120, "h": 50, "color": "#224466"}],
         "images": [{"file": "media/logo.png", "x": 440, "y": 90, "w": 120, "h": 60}],
         "buttons": [
             {"id": "play", "label": "PLAY", "x": 60, "y": 100, "action": "title:t1"},
             {"id": "list", "label": "SCENES", "x": 60, "y": 160, "action": "menu:second"},
             {"id": "joined", "label": "JOINED", "x": 60, "y": 330, "size": 20, "action": "title:t2", "thumbnail": {"x": 60, "y": 230, "w": 160, "h": 90}},
             {"id": "pic", "image": "media/logo.png", "width": 100, "x": 300, "y": 160, "action": "title:t1", "label": "Pictures"},
             {"id": "best", "label": "BEST", "x": 490, "y": 200, "action": "title:t1", "highlight_area": {"x": 440, "y": 195, "w": 40, "h": 40, "form": "ellipse"}},
             {"id": "bare", "x": 300, "y": 260, "action": "chapter:t1:2", "thumbnail": {"x": 300, "y": 260, "w": 128, "h": 85}},
             {"id": "over", "highlight_image": "media/logo.png", "width": 90, "x": 580, "y": 300, "action": "title:t3"}]},
        {"id": "second", "pages": 2, "buttons": [{"id": "back", "label": "BACK", "x": 60, "y": 400, "action": "menu:main"}]}]}
PLAY, LIST, JOINED, PIC, BEST, BARE, OVER = range(7)

FRESH = """(p) => { closePopups(); closeModal(); closeChapterEdit?.();
  Object.assign(S, { project: JSON.parse(p), undo: [], redo: [], element: null, sels: [], tool: "select", menuZoom: null, preview: null, clip: null,
    pasteNote: null, rangeNote: null, showRouting: false, pages: {}, snap: false, snapGuides: false, thumbPressed: null });
  select("menu", "main"); renderAll(); }"""


def el(kind, i):
    return f"#stage .el[data-kind='{kind}'][data-i='{i}']"


def thumb(i):
    return f"#stage .thumb-pv[data-thumb='{i}']"


AREA = f"#stage .hl-area[data-hl='{BEST}']"
KINDS = {"text": "texts", "shape": "shapes", "image": "images", "button": "buttons"}


def media(folder):
    os.makedirs(os.path.join(folder, "media"))

    def ff(*args):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)
    for name, tone in (("one.mp4", 440), ("two.mp4", 660)):
        ff("-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=12", "-f", "lavfi", "-i", f"sine={tone}:duration=12", "-c:v", "mpeg4", "-g", "25", "-c:a", "aac",
           os.path.join(folder, "media", name))
    for name, colour, size in (("logo.png", "red", "120x60"), ("a.png", "teal", "90x60"), ("b.png", "orange", "60x60")):
        ff("-f", "lavfi", "-i", f"color=c={colour}:s={size}", "-frames:v", "1", os.path.join(folder, "media", name))


@unittest.skipUnless(READY, "needs playwright and ffmpeg")
class TestMenuEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-editor-"))
        cls.folder = os.path.join(cls.top, "project")
        media(cls.folder)
        # (what is dropped comes from elsewhere)
        for name in ("a.png", "b.png"):
            shutil.move(os.path.join(cls.folder, "media", name), os.path.join(cls.top, name))
        with open(os.path.join(cls.folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(PROJECT, f)
        cls.server = test_gui.GuiServer(cls.folder)
        cls.p = sync_playwright().start()

    @classmethod
    def tearDownClass(cls):
        cls.p.stop()
        cls.server.close()
        shutil.rmtree(cls.top, ignore_errors=True)

    def setUp(self):
        self.browser = test_gui.TestGuiBrowser.launch(self, self.p)
        self.addCleanup(self.browser.close)
        self.page = self.browser.new_page(viewport={"width": 1400, "height": 1000}, locale="en-US")
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(self.page, "typeof S === 'object' && S.project && S.project.menus.length === 2")
        self.mod = pagekeys.mod(self.page)
        self.fresh()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    # -- the mouse and the keyboard
    def fresh(self):
        self.page.evaluate(FRESH, json.dumps(PROJECT))
        # (the font's lines and the lengths of the clips are known, and the menu is drawn with them)
        until(self.page, "!!fontFaceCache.get('')?.line && !!clipLayout(S.project.titles[1]) && [...document.querySelectorAll('#stage img')].every((i) => i.complete)")

    def js(self, what, *args):
        return self.page.evaluate(what, *args)

    def o(self, kind, i, menu=0):
        return self.js(f"S.project.menus[{menu}].{KINDS[kind]}[{i}]")

    def note(self):
        return self.js("S.pasteNote || S.rangeNote?.text || S.rangeNote || ''")

    def at(self, x, y):
        """A place of the menu's 720-wide grid on the screen."""
        left, top, kx, ky = self.js("() => { const r = document.querySelector('#stage').getBoundingClientRect(); return [r.left, r.top, r.width / 720, r.height / discH()]; }")
        return left + x * kx, top + y * ky

    def rect(self, sel):
        # (looked for and measured in one go: an answer may draw the menu anew between two)
        self.page.wait_for_selector(sel, state="attached")
        return self.js("(q) => { const r = document.querySelector(q).getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; }", sel)

    def middle(self, sel):
        x, y, w, h = self.rect(sel)
        return x + w / 2, y + h / 2

    def press(self, sel, *keys, **more):
        x, y = self.middle(sel) if isinstance(sel, str) else self.at(*sel)
        for key in keys:
            self.page.keyboard.down(key)
        self.page.mouse.click(x, y, **more)
        for key in keys:
            self.page.keyboard.up(key)

    def drag(self, sel, dx, dy):
        x, y = self.middle(sel)
        x1, y1 = self.at(0, 0)
        x2, y2 = self.at(dx, dy)
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x + x2 - x1, y + y2 - y1, steps=6)
        self.page.mouse.up()

    def moved(self, got, want):
        """Where things are now. (WebKit cuts a part of a pixel off where the mouse is: one step of the disc, no more.)"""
        self.assertEqual(len(got), len(want))
        for a, b in zip(got, want):
            self.assertEqual(len(a), len(b))
            self.assertTrue(all(abs(m - n) <= (1 if sys.platform == "darwin" else 0) for m, n in zip(a, b)), (got, want))

    def field(self, sel, value, leave=True):
        self.page.click(sel)
        self.page.keyboard.press(f"{self.mod}+a")
        self.page.keyboard.press("Delete")
        if value:
            self.page.keyboard.type(value)
        if leave:
            self.page.keyboard.press("Tab")

    def can_be_made(self):
        """Nothing in the project, as it is in the page, stops the disc. (The engine the page runs on is asked: a
        video dropped there has a key of 2.0.)"""
        status, answer = self.server.call("/api/graph", "POST", {"project": self.js("S.project")})
        self.assertEqual(status, 200, answer)

    def place(self, kind, i):
        o = self.o(kind, i)
        return [o["x"], o["y"]]

    # -- chosen, dragged, pulled
    def test_a_rectangle_and_a_picture_together(self):
        self.press(el("shape", 0))
        self.press(el("image", 0), "Shift")
        self.assertEqual(self.js("S.sels.length"), 2)
        self.page.locator(".align-tools").first.wait_for()
        self.drag(el("shape", 0), 40, 30)
        self.moved((self.place("shape", 0), self.place("image", 0)), ([340, 60], [480, 120]))

    def test_what_is_hidden_does_not_hold_the_others(self):
        row = "#layers .layer-row[data-lk=text][data-li='0']"
        self.page.click(f"{row} .eye")
        self.page.click(f"{row} .nm")
        self.press(el("button", LIST), "Shift")
        self.drag(el("button", LIST), 40, 30)
        self.moved((self.place("button", LIST), self.place("text", 0)), ([100, 190], [60, 30]))

    def test_nothing_leaves_the_menu(self):
        for kind, corner, dx, dy in (("shape", "nw", -600, -500), ("shape", "se", 600, 600), ("image", "nw", -900, -700)):
            with self.subTest(kind, corner=corner):
                self.fresh()
                self.press(el(kind, 0))
                self.drag(f"#stage .rz:not(.thumb) .rz-h[data-h='{corner}']", dx, dy)
                o = self.o(kind, 0)
                self.assertGreaterEqual(min(o["x"], o["y"]), 0)
                self.assertLessEqual((o["x"] + o["w"], o["y"] + o["h"]), (720, 480))
                self.assertGreater(o["w"], 300)
                self.can_be_made()
        # a text dragged into the corner can be taken hold of again
        self.fresh()
        self.drag(el("text", 0), 900, 700)
        x, y = self.place("text", 0)
        self.assertLessEqual((x, y), (696, 456))

    def test_numbers_that_cannot_be(self):
        self.press(el("shape", 0))
        for key, typed, kept in (("w", "5000", 720), ("w", "", 720), ("h", "0", 1), ("x", "", 300)):
            self.field(f"#inspector [data-k={key}]", typed)
            self.assertEqual(self.o("shape", 0)[key], kept, (key, typed))
        self.press(AREA)
        for key, typed, kept in (("x", "900", 680), ("x", "500", 500), ("w", "5000", 220), ("y", "-5", 0)):
            self.field(f"#inspector [data-hla={key}]", typed)
            self.assertEqual(self.o("button", BEST)["highlight_area"][key], kept, (key, typed))
        self.press(el("text", 0))
        self.field("#inspector [data-k=x]", "")
        self.assertEqual(self.o("text", 0)["x"], 60)
        self.can_be_made()
        # the same for a button over a title's picture
        self.js("""() => { commit((p) => { p.titles[0].buttons = [{ id: "b1", start: 0, end: 5, x: 260, y: 380, width: 200, height: 60, action: "menu:main" }]; });
          select("title", "t1"); }""")
        for key, typed, kept in (("x", "5000", 520), ("width", "900", 200), ("height", "", 60), ("y", "-5", 0), ("x", "100", 100)):
            self.field(f"[data-tbtn='0'] [data-k={key}]", typed)
            self.assertEqual(self.js("S.project.titles[0].buttons[0]")[key], kept, (key, typed))
        self.can_be_made()

    def test_a_text_box_grows_with_its_words(self):
        self.press(el("text", 2))
        self.drag("#stage .rz:not(.thumb) .rz-h[data-h='se']", 150, 60)
        t = self.o("text", 2)
        self.assertGreater(t["size"], 24)
        # (the box as much wider as the letters are larger: the lines break where they did)
        self.assertAlmostEqual(t["width"] / 150, t["size"] / 18, delta=0.05)

    def test_a_drawn_highlight_moves_by_itself(self):
        at = 440, 195
        for _ in (1, 2):
            self.drag(AREA, 30, 40)
            b = self.o("button", BEST)
            self.assertEqual((b["x"], b["y"]), (490, 200))
            # (each drag may be one step off: the second begins where the first ended)
            self.moved([[b["highlight_area"]["x"] - at[0], b["highlight_area"]["y"] - at[1]]], [[30, 40]])
            at = b["highlight_area"]["x"], b["highlight_area"]["y"]
        self.assertEqual(self.js("S.element"), {"kind": "button", "i": BEST})

    # -- emptied, linked, coloured
    def test_words_that_are_emptied_come_back(self):
        self.press(el("text", 0))
        for typed in ("", "  "):
            self.field("#text-body", typed)
            self.assertEqual(self.o("text", 0)["text"], "Welcome")
            self.assertTrue(self.note())
        self.press(el("button", PLAY))
        self.field("#label-body", "")
        self.assertEqual(self.o("button", PLAY)["label"], "PLAY")
        self.assertIn("PLAY", self.note())
        # typed away on the menu itself: said there as well
        for kind, i, words in (("text", 0, "Welcome"), ("button", PLAY, "PLAY")):
            self.fresh()
            self.press(el(kind, i), click_count=2)
            self.page.locator(".stage .el.editing").wait_for()
            self.page.keyboard.press(f"{self.mod}+a")
            self.page.keyboard.press("Delete")
            self.press((600, 440))
            until(self.page, "!document.querySelector('.stage .el.editing')")
            self.assertEqual(self.page.locator(el(kind, i)).inner_text().strip(), words)
            self.assertTrue(self.note(), kind)
        # a button with a thumbnail can do without words
        self.fresh()
        self.press(el("button", JOINED))
        self.field("#label-body", "")
        self.assertNotIn("label", self.o("button", JOINED))
        self.can_be_made()

    def test_a_button_always_shows_something(self):
        def thumbnail_off():
            self.press(thumb(BARE))
            self.page.uncheck("#th-on")
            return BARE

        def linked_to_a_menu():
            self.press(thumb(BARE))
            self.page.select_option("#inspector [data-k=action]", "menu:second")
            return BARE

        def highlight_picture_off():
            self.press(el("button", OVER))
            self.page.select_option("#inspector [data-k=highlight_image]", "__none__")
            return OVER

        def menu_dropped_on_it():
            self.page.drag_and_drop(".nav-item[data-view=menu][data-id=second]", el("button", JOINED))
            return JOINED
        for how in (thumbnail_off, linked_to_a_menu, highlight_picture_off, menu_dropped_on_it):
            with self.subTest(how.__name__):
                self.fresh()
                i = how()
                b = self.o("button", i)
                self.assertTrue(b.get("label"), b)
                self.assertNotIn("thumbnail", b)
                self.assertTrue(self.note())
                self.can_be_made()

    def test_a_colour_or_a_width_is_seen_at_once(self):
        self.press(el("button", LIST))
        self.page.locator("#st-shadow-c").evaluate("(e) => { e.value = '#ff0000'; e.dispatchEvent(new Event('change', { bubbles: true })); }")
        self.assertTrue(self.o("button", LIST)["shadow"].startswith("#FF0000"))
        self.field("#st-outline-w", "9")
        self.assertEqual((self.o("button", LIST).get("outline"), self.o("button", LIST).get("outline_width")), ("#000000", 9))
        self.assertTrue(self.page.locator("#st-outline").is_checked())

    def test_one_line_beside_the_right_edge(self):
        self.press(el("text", 0))
        self.page.select_option("#inspector [data-k=align]", "right")
        self.page.locator("#inspector .hint", has_text="for a single line, give a box width").wait_for()

    # -- the first press after typing
    def test_a_press_right_after_typing_counts(self):
        # another thing dragged at once
        self.press(el("text", 0))
        self.page.click("#text-body")
        self.page.keyboard.press(f"{self.mod}+ArrowRight")
        self.page.keyboard.type("AB")
        self.drag(el("shape", 0), 60, 40)
        self.assertEqual(self.o("text", 0)["text"], "WelcomeAB")
        self.moved([self.place("shape", 0)], [[360, 70]])
        # a number, then the corner pulled: from the size typed
        self.fresh()
        self.press(el("shape", 0))
        self.field("#inspector [data-k=w]", "100", leave=False)
        self.drag("#stage .rz .rz-h[data-h='se']", 60, 50)
        self.moved([(self.o("shape", 0)["w"], self.o("shape", 0)["h"])], [(160, 100)])
        # words typed on the menu itself, then a drag, or a press on a guide
        self.fresh()
        self.press(el("text", 1), click_count=2)
        self.page.locator(".stage .el.editing").wait_for()
        self.page.keyboard.type("TT")
        self.drag(el("shape", 0), 60, 40)
        self.assertEqual(self.o("text", 1)["text"], "TT")
        self.moved([self.place("shape", 0)], [[360, 70]])
        self.fresh()
        self.press(el("text", 0), click_count=2)
        self.page.locator(".stage .el.editing").wait_for()
        self.page.keyboard.type("Hello")
        self.press((360, 300))
        self.assertEqual(self.o("text", 0)["text"], "Hello")
        self.assertEqual(self.page.locator(".stage .el.editing").count(), 0)

    def test_the_next_field_has_the_keys(self):
        x, y = "#inspector input[data-k=x]", "#inspector input[data-k=y]"
        for how in ("Tab", "mouse"):
            with self.subTest(how):
                self.fresh()
                self.press(el("text", 0))
                at = self.middle(y)
                self.field(x, "77", leave=how == "Tab")
                if how == "mouse":
                    self.page.mouse.click(*at)
                until(self.page, "document.activeElement?.dataset.k === 'y' && !document.querySelector('#inspector input[data-k=x]').matches(':focus')")
                self.assertEqual(self.o("text", 0)["x"], 77)
                # nothing typed here yet: Undo is the project's
                self.page.keyboard.press(f"{self.mod}+z")
                self.assertEqual(self.place("text", 0), [60, 30])
                self.field(x, "77", leave=False)
                if how == "Tab":
                    self.page.keyboard.press("Tab")
                else:
                    self.page.mouse.click(*at)
                until(self.page, "document.activeElement?.dataset.k === 'y'")
                self.page.keyboard.type("5")
                self.page.keyboard.press("Tab")
                self.assertEqual(self.place("text", 0), [77, 5])

    def test_undo_in_the_mac_apps_menu_bar(self):
        """What Edit > Undo runs in the page (main.swift webEdit): the project's step back in a field nothing
        was typed in, the typing's own in one that is being typed in."""
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "macos", "Oncemore", "main.swift"), encoding="utf-8") as f:
            undo = re.search(r'func webEdit\(.*?"""\n(.*?)"""', f.read(), re.S).group(1).replace("\\(what)", "undo").replace("\\(command)", "undo")
        x = "#inspector input[data-k=x]"
        self.press(el("text", 0))
        self.field(x, "77")
        until(self.page, "document.activeElement?.dataset.k === 'y'")
        self.js(undo)
        self.assertEqual(self.place("text", 0), [60, 30])
        self.field(x, "88")
        self.field(x, "99", leave=False)
        self.js(undo)
        self.assertNotEqual(self.page.input_value(x), "99")
        self.assertEqual(self.o("text", 0)["x"], 88)

    def test_what_is_pressed_after_typing_does_what_it_does(self):
        # (all of Properties in sight: typing scrolls to the field that is typed in)
        self.page.set_viewport_size({"width": 1400, "height": 2000})
        eye = f"#layers .layer-row[data-lk=button][data-li='{PLAY}'] .eye"
        for sel, then in (("#inspector input[data-k=underline]", "S.project.menus[0].texts[0].underline === true"),
                          ("#tools [data-tool=text]", "S.tool === 'text'"), (eye, "!document.querySelector(\"#stage .el[data-kind='button'][data-i='0']\")"),
                          ("#add-page", "S.project.menus[0].pages === 2"),
                          ("#inspector select[data-k=align]", "document.activeElement?.dataset.k === 'align'")):
            with self.subTest(sel):
                self.fresh()
                self.press(el("text", 0))
                until(self.page, "!!document.querySelector('#inspector input[data-k=x]')")
                self.field("#inspector input[data-k=x]", "77", leave=False)
                self.press(sel)
                until(self.page, then)
                self.assertEqual(self.o("text", 0)["x"], 77)

    # -- links, the order, turning
    def test_a_title_dropped_on_all_that_is_seen_of_a_button(self):
        for sel, i in ((el("button", PLAY), PLAY), (thumb(JOINED), JOINED), (thumb(BARE), BARE), (AREA, BEST)):
            with self.subTest(sel):
                self.fresh()
                self.page.drag_and_drop(".nav-item[data-view=title][data-id=t3]", sel)
                until(self.page, f"S.project.menus[0].buttons[{i}].action === 'title:t3'")
                self.assertEqual(self.js("S.project.menus[0].buttons.length"), 7)

    def test_the_arrow_of_the_remote_to_a_thumbnail(self):
        self.js("() => { S.showRouting = true; renderMain(); }")
        self.page.wait_for_selector("#stage .route-hit", state="attached")
        x, y, name = self.js("""() => { const s = document.querySelector("#stage").getBoundingClientRect();
          for (const h of document.querySelectorAll('.route-hit[data-hit^="play:"]')) for (let k = 0.1, L = h.getTotalLength(); k < 0.95; k += 0.02) {
            const p = h.getPointAtLength(L * k); if (document.elementFromPoint(s.left + p.x, s.top + p.y) === h) return [s.left + p.x, s.top + p.y, h.dataset.hit]; } }""")
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(*self.middle(thumb(BARE)), steps=8)
        self.page.mouse.up()
        until(self.page, "!!S.project.menus[0].buttons[0].nav")
        self.assertEqual(self.o("button", PLAY)["nav"], {name.split(":")[1]: "bare"})

    def test_in_front_of_its_own_kind_only(self):
        self.drag(el("image", 0), -380, -60)              # (over Welcome, whose words the disc draws in front)
        was = self.js("JSON.stringify(S.project)")
        self.page.keyboard.press(f"{self.mod}+Shift+]")
        self.assertTrue(self.note())
        self.assertEqual(self.js("JSON.stringify(S.project)"), was)

    def test_a_thumbnail_is_not_turned(self):
        for i in (BARE, JOINED):
            with self.subTest(i):
                self.fresh()
                self.page.keyboard.press("r")
                self.drag(thumb(i), 40, 30)
                self.assertNotIn("rotate", self.o("button", i))
                self.assertTrue(self.note())

    # -- pasted, dropped
    def test_each_copy_beside_the_last(self):
        self.press(el("text", 0))
        self.page.keyboard.press(f"{self.mod}+c")
        self.js("select('menu', 'second')")
        self.page.keyboard.press(f"{self.mod}+v")
        self.page.keyboard.press(f"{self.mod}+v")
        until(self.page, "S.project.menus[1].texts?.length === 2")
        self.assertEqual([(x["x"], x["y"]) for x in self.js("S.project.menus[1].texts")], [(72, 42), (84, 54)])

    def test_a_copy_stays_on_the_page_it_was_pasted_on(self):
        self.press(el("text", 0))
        self.page.keyboard.press(f"{self.mod}+c")
        self.js("select('menu', 'second')")
        self.page.click("[data-page='2']")
        self.page.keyboard.press(f"{self.mod}+v")
        until(self.page, "S.project.menus[1].texts?.length === 1")
        self.assertEqual(self.js("S.project.menus[1].texts[0].page"), 2)

    def drop(self, paths, x, y):
        files = []
        for p in paths:
            with open(p, "rb") as f:
                files.append([os.path.basename(p), "image/png" if p.endswith(".png") else "video/mp4", base64.b64encode(f.read()).decode()])
        self.js("""([files, x, y]) => { const d = new DataTransfer();
          for (const [name, type, b] of files) d.items.add(new File([Uint8Array.from(atob(b), (c) => c.charCodeAt(0))], name, { type }));
          for (const e of ["dragenter", "dragover", "drop"]) document.elementFromPoint(x, y).dispatchEvent(new DragEvent(e, { bubbles: true, cancelable: true, dataTransfer: d, clientX: x, clientY: y })); }""",
                [files, *self.at(x, y)])

    def test_all_that_is_dropped_is_there(self):
        self.drop([os.path.join(self.top, n) for n in ("a.png", "b.png")], 600, 420)
        until(self.page, "S.project.menus[0].images.length === 3")
        self.assertEqual(self.js("S.undo.length"), 1)
        for n in ("c", "d"):
            shutil.copy(os.path.join(self.folder, "media", "one.mp4"), os.path.join(self.top, n + ".mp4"))
        self.fresh()
        # (the answer to the first, which knows of one of the two files, comes after the answer to the second)
        self.js("""() => { const send = XMLHttpRequest.prototype.send; let first = null;
          XMLHttpRequest.prototype.send = function (body) {
            const done = this.onload;
            if (first) { this.onload = () => { done(); first.then((late) => late()); }; first.then(() => send.call(this, body)); }
            else { first = new Promise((ok) => { this.onload = () => ok(done); }); send.call(this, body); }
          }; }""")
        self.drop([os.path.join(self.top, n) for n in ("c.mp4", "d.mp4")], 600, 420)
        until(self.page, "S.project.menus[0].buttons.length === 9")
        self.assertTrue(self.js("['c', 'd'].every((n) => S.media.some((m) => m.path === `media/${n}.mp4`))"))
        self.assertEqual(self.js("S.project.titles.length"), 5)
        self.assertEqual(sorted(x["action"] for x in self.js("S.project.menus[0].buttons.slice(7)")), sorted(f"title:{x['id']}" for x in self.js("S.project.titles.slice(3)")))
        self.can_be_made()

    # -- looked at
    def test_the_place_pressed_stays_under_the_zoom_tool(self):
        self.page.keyboard.press("z")
        x, y = self.middle(el("button", OVER))
        where = "([x, y]) => { const r = document.querySelector('#stage').getBoundingClientRect(); return [(x - r.left) / r.width * 720, (y - r.top) / r.height * discH()]; }"
        was = self.js(where, [x, y])
        for n in (1, 2, 3):
            w = self.js("document.querySelector('#stage').offsetWidth")
            self.page.mouse.click(x, y)
            until(self.page, f"document.querySelector('#stage').offsetWidth > {w}")
            now = self.js(where, [x, y])
            self.assertAlmostEqual(now[0], was[0], delta=2)
            # (at first the whole height is seen: there is nothing to scroll by)
            if n > 1:
                self.assertAlmostEqual(now[1], was[1], delta=2)
            was = now
        # a layer that is out of sight is brought in when it is chosen
        self.page.keyboard.press("v")
        self.page.click("#layers .layer-row[data-lk=text][data-li='0'] .nm")
        until(self.page, """(() => { const n = document.querySelector("#stage .el[data-kind='text'][data-i='0']").getBoundingClientRect(), w = document.querySelector(".stage-wrap").getBoundingClientRect(),
          m = document.querySelector("#main").getBoundingClientRect(); return n.left >= w.left - 1 && n.right <= w.right + 1 && n.top >= m.top - 1 && n.bottom <= m.bottom + 1; })()""")

    def test_the_picture_of_joined_videos(self):
        self.page.locator(f"{thumb(JOINED)} img").wait_for()
        self.press(thumb(JOINED), click_count=2)
        self.page.locator("#ch-edit #ch-edit-at").wait_for()

    def test_the_menu_of_a_thumbnail(self):
        self.press(thumb(BARE))
        self.page.keyboard.press("Shift+F10")
        self.assertAlmostEqual(self.rect(".popup")[0], self.rect(thumb(BARE))[0], delta=40)
        self.page.keyboard.press("Escape")
        # what lies under the pointer: the picture, and the thumbnail it lies on
        self.drag(el("image", 0), -330, 170)
        self.press((140, 280), *(["Meta", "Control"] if pagekeys.is_mac(self.page) else pagekeys.CONTROL), button="right")
        words = self.page.locator(".popup button").all_inner_texts()
        self.assertTrue(any("JOINED" in x for x in words) and any("logo.png" in x for x in words), words)

    def test_the_stage_is_the_disc(self):
        """What is in front, and how far the lines stand apart: on the stage and in the disc's picture."""
        self.drag(el("image", 0), -330, 170)             # the picture over the thumbnail
        self.drag(el("button", PIC), -240, -130)         # the picture button over Welcome
        self.press(el("text", 2))
        self.page.locator("#text-body").fill("HH\nHH\nHH")
        self.page.keyboard.press("Tab")
        self.field("#inspector [data-k=size]", "24")
        self.press((600, 440))
        until(self.page, "[...document.querySelectorAll('#stage img')].every((i) => i.complete)")
        front = "([x, y]) => { const n = document.elementFromPoint(x, y).closest('.el, .thumb-pv'); return n.dataset.kind || 'thumbnail'; }"
        self.assertEqual(self.js(front, list(self.at(140, 280))), "thumbnail")
        self.assertEqual(self.js(front, self.middle(el("text", 0))), "text")
        lines = self.js("""() => { const r = document.createRange(), k = document.querySelector("#stage").offsetHeight / discH(), rects = [];
          // (its words alone: the box round them begins where the font of this system has it)
          for (const w = document.createTreeWalker(document.querySelector("#stage .el[data-kind='text'][data-i='2']"), NodeFilter.SHOW_TEXT); w.nextNode();) { r.selectNodeContents(w.currentNode); rects.push(...r.getClientRects()); }
          const y = [...new Set(rects.map((x) => Math.round(x.top * 10) / 10))].sort((a, b) => a - b); return [(y[1] - y[0]) / k, (y[y.length - 1] - y[0]) / (y.length - 1) / k]; }""")
        # the disc's picture of the same menu
        with open(os.path.join(self.folder, "stage.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(self.js("S.project"), f)
        from tests.test_cli import run_cli
        png = os.path.join(self.top, "menu.png")
        rc, out, err = run_cli("preview-menu", os.path.join(self.folder, "stage.oncemore.json"), "-o", png, "--state", "normal")
        self.assertEqual(rc, 0, err + out)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", png, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        wide = len(raw) // 3 // 480

        def pixel(x, y):
            at = (y * wide + round(x * wide / 720)) * 3
            return raw[at:at + 3]
        r, g, b = pixel(140, 280)
        self.assertFalse(r > 200 and g < 60 and b < 60, "the picture lies over the thumbnail on the disc")
        inked = [y for y in range(365, 480) if any(min(pixel(x, y)) > 180 for x in range(40, 90))]
        tops = [y for y in inked if y - 1 not in inked]
        self.assertEqual(len(tops), 3, tops)
        self.assertAlmostEqual(lines[1], (tops[2] - tops[0]) / 2, delta=1)


if __name__ == "__main__":
    unittest.main()
