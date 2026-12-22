"""A button's thumbnail on the menu's stage (DECISIONS §483): pressed, dragged and resized like the
button it is, its scene and its words chosen by a double-click, and a button of only a picture."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests import test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

BUTTONS = [
    {"id": "play", "label": "PLAY", "x": 420, "y": 60, "action": "title:t1"},
    {"id": "thumb", "label": "BUTTON", "x": 110, "y": 210, "action": "title:t1", "thumbnail": {"x": 90, "y": 90, "w": 160, "h": 107}},
    {"id": "bare", "x": 400, "y": 200, "action": "title:t1", "thumbnail": {"x": 400, "y": 200, "w": 160, "h": 60, "time": 4}},
]


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestThumbnailOnTheStage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-thumb-"))
        os.makedirs(os.path.join(cls.folder, "media"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=25:d=20", "-f", "lavfi", "-i", "sine=440:duration=20",
                        "-c:v", "mpeg4", "-g", "25", "-c:a", "aac", os.path.join(cls.folder, "media", "one.mp4")], check=True)
        cls.file = os.path.join(cls.folder, "project.oncemore.json")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def setUp(self):
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
                       "titles": [{"id": "t1", "name": "Main film", "source": "media/one.mp4", "end_action": "menu:main"}],
                       "menus": [{"id": "main", "buttons": BUTTONS}]}, f)
        self.server = test_gui.GuiServer(self.folder)
        self.addCleanup(self.server.close)
        self.p = sync_playwright().start()
        self.addCleanup(self.p.stop)
        browser = test_gui.TestGuiBrowser.launch(self, self.p)
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(self.page, "S.project && S.project.menus.length === 1")
        # (no snapping: a drag moves by just what the mouse did)
        self.page.evaluate("() => { LANG = 'ja'; S.snap = false; S.snapGuides = false; select('menu', 'main'); renderAll(); }")
        self.page.locator(".stage .thumb-pv[data-thumb='1'] img").wait_for()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def button(self, i):
        return self.page.evaluate(f"S.project.menus[0].buttons[{i}]")

    def middle(self, sel):
        b = self.page.locator(sel).bounding_box()
        return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

    def drag(self, sel, dx, dy):
        """Drag it by that much of the menu's 720-wide grid."""
        k = self.page.evaluate("() => { const r = document.querySelector('#stage').getBoundingClientRect(); return [r.width / 720, r.height / 480]; }")
        x, y = self.middle(sel)
        m = self.page.mouse
        m.move(x, y)
        m.down()
        m.move(x + dx * k[0], y + dy * k[1], steps=6)
        m.up()

    def near(self, got, want, by=2):
        for k, v in want.items():
            self.assertAlmostEqual(got[k], v, delta=by, msg=f"{k}: {got}")

    def test_pressed_and_dragged_with_its_words(self):
        pic = ".stage .thumb-pv[data-thumb='1']"
        self.page.mouse.click(*self.middle(pic))
        self.assertEqual(self.page.evaluate("S.element"), {"kind": "button", "i": 1})
        self.drag(pic, 70, 40)
        until(self.page, "S.project.menus[0].buttons[1].x !== 110")
        b = self.button(1)
        self.near(b["thumbnail"], {"x": 160, "y": 130, "w": 160, "h": 107})
        self.near(b, {"x": 180, "y": 250})
        # its words, dragged, take it with them too
        self.drag(".stage .el.button[data-i='1']", -30, 10)
        until(self.page, "S.project.menus[0].buttons[1].x < 170")
        b = self.button(1)
        self.near(b["thumbnail"], {"x": 130, "y": 140})
        self.near(b, {"x": 150, "y": 260})
        # it stops at the picture's edge, words and picture as far apart as they were
        self.drag(pic, -400, 0)
        until(self.page, "S.project.menus[0].buttons[1].thumbnail.x === 0")
        self.near(self.button(1), {"x": 20})

    def test_apart(self):
        pic = ".stage .thumb-pv[data-thumb='1']"
        self.page.mouse.click(*self.middle(pic))
        self.page.locator("#th-apart").check()
        self.drag(pic, 40, 0)
        until(self.page, "S.project.menus[0].buttons[1].thumbnail.x !== 90")
        self.near(self.button(1)["thumbnail"], {"x": 130, "y": 90})
        self.near(self.button(1), {"x": 110, "y": 210}, 0)

    def test_a_corner_resizes_it(self):
        self.page.mouse.click(*self.middle(".stage .thumb-pv[data-thumb='1']"))
        self.drag(".stage .rz.thumb .rz-h[data-h='se']", 60, 40)
        until(self.page, "S.project.menus[0].buttons[1].thumbnail.w !== 160")
        th = self.button(1)["thumbnail"]
        self.near(th, {"x": 90, "y": 90, "w": 220, "h": 147}, 3)
        self.near(self.button(1), {"x": 110, "y": 210}, 0)

    def test_its_scene_and_its_words(self):
        self.page.mouse.dblclick(*self.middle(".stage .thumb-pv[data-thumb='1']"))
        self.page.locator("#ch-edit").wait_for()
        self.assertEqual(self.page.input_value("#ch-edit-text"), "BUTTON")
        self.page.fill("#ch-edit-time", "00:00:12.000")
        self.page.locator("#ch-edit-time").dispatch_event("change")
        self.page.fill("#ch-edit-text", "")
        self.page.click("#ch-edit-ok")
        until(self.page, "!('label' in S.project.menus[0].buttons[1])")
        self.assertEqual(self.button(1)["thumbnail"]["time"], 12)

    def test_a_button_of_only_a_picture(self):
        pic = ".stage .thumb-pv[data-thumb='2']"
        self.page.mouse.click(*self.middle(pic))
        self.assertEqual(self.page.evaluate("S.element"), {"kind": "button", "i": 2})
        # the handles are the picture's: none stand where words would
        self.page.locator(".stage .rz.thumb").wait_for()
        self.assertEqual(self.page.locator(".stage .rz:not(.thumb)").count(), 0)
        self.assertFalse(self.page.locator(".stage .el.button[data-i='2']").is_visible())
        # it is called what it is, not by its id
        self.assertEqual(self.page.locator("#layers .layer-row[data-lk=button][data-li='2'] .nm").inner_text(), "サムネイル")
        self.drag(pic, 20, 50)
        until(self.page, "S.project.menus[0].buttons[2].thumbnail.x !== 400")
        self.near(self.button(2)["thumbnail"], {"x": 420, "y": 250})
        self.near(self.button(2), {"x": 420, "y": 250})
        # aligned with another by what is seen of it: its picture
        self.page.evaluate("() => { S.sels = [{ kind: 'button', i: 1 }, { kind: 'button', i: 2 }]; S.element = S.sels[1]; renderMain(); renderInspector(); S.stageOps.align('left'); }")
        until(self.page, "S.project.menus[0].buttons[2].thumbnail.x < 200")
        self.near(self.button(2)["thumbnail"], {"x": 90}, 1)
        self.near(self.button(1)["thumbnail"], {"x": 90}, 1)

    def test_no_black_beside_it(self):
        # 160 x 60: the disc's whole picture stands in the middle, black either side
        self.page.mouse.click(*self.middle(".stage .thumb-pv[data-thumb='2']"))
        self.page.locator("#th-bars").wait_for()
        self.page.click("#th-fit")
        until(self.page, "S.project.menus[0].buttons[2].thumbnail.w === 90")
        self.near(self.button(2)["thumbnail"], {"x": 435, "y": 200, "w": 90, "h": 60}, 0)
        self.assertEqual(self.page.locator("#th-bars").count(), 0)
        # a new one starts with the picture's own shape
        self.page.mouse.click(*self.middle(".stage .el.button[data-i='0']"))
        self.page.locator("#th-on").check()
        until(self.page, "!!S.project.menus[0].buttons[0].thumbnail")
        th = self.button(0)["thumbnail"]
        self.assertEqual((th["w"], th["h"]), (144, 96))
        self.assertEqual(self.page.locator("#th-bars").count(), 0)


if __name__ == "__main__":
    unittest.main()
