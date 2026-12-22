"""What is seen in the app does something when it is pressed (DECISIONS §485): every view of a
project with everything in it, each thing drawn pressed with a real mouse (tests/press_all.py)."""
import json
import os
import shutil
import tempfile
import unittest

from oncemore import project as project_module

from tests import press_all, test_gui

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

# what a project can say that puts nothing of its own on the screen to press: it changes how a thing
# in the sample looks or behaves, or is a field of the properties, which are pressed as they are
NOTHING_NEW = {
    "button": "audio auto_activate bold color flip font hidden italic kerning letter_spacing nav outline outline_width override rotate shadow "
              "shadow_offset strikethrough subtitle transition transition_duration transition_effect",
    "text": "align animate bold color flip font height hidden italic kerning letter_spacing line_spacing outline outline_width page shadow shadow_offset strikethrough",
    "shape": "flip hidden page rotate", "picture": "adjust animate flip hidden page rotate",
    "menu": "background_adjust background_color button_offset buttons_at_loop default_button even_frames fade_in fade_out font_size highlight_color highlight_style "
            "highlight_width loop loop_point normal_color page_looks popup_shows prohibit psd remember_button return_to select_color still text_color theme_colors",
    "title": "aspect audio background_color button_colors captions fit picture prohibit scan tone_map transcode video_bitrate web_quality",
    "playlist": "order", "slideshow": "advance audio_fade background_color fit fit_to_audio manual_seconds pan_zoom",
}


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestTheSample(unittest.TestCase):
    """The sample shows everything a project can say: the one before had no thumbnail, and that a
    thumbnail could not be grabbed was not found."""

    def test_the_sample_shows_everything(self):
        with open(os.path.join(os.path.dirname(project_module.__file__), "project.schema.json"), encoding="utf-8") as f:
            defs = json.load(f)["$defs"]
        folder = tempfile.mkdtemp(prefix="oncemore-sample-")
        self.addCleanup(shutil.rmtree, folder, True)
        d = press_all.make(os.path.join(folder, "dvd"))
        project_module.build_project(d, os.path.join(folder, "dvd", "project.oncemore.json"), check_files=True)

        def each(of, key):
            return [x for o in of for x in o.get(key, [])]
        have = {"menu": d["menus"], "title": d["titles"], "playlist": d["playlists"], "slideshow": [t["slideshow"] for t in d["titles"] if "slideshow" in t],
                "button": each(d["menus"], "buttons"), "text": each(d["menus"], "texts"), "shape": each(d["menus"], "shapes"), "picture": each(d["menus"], "images")}
        for kind, of in have.items():
            shown, not_new = {k for o in of for k in o}, set(NOTHING_NEW.get(kind, "").split())
            self.assertEqual(set(defs[kind]["properties"]) - shown - not_new, set(),
                             f"{kind}: put it in the sample (tests/press_all.py), or say in NOTHING_NEW that it shows nothing new to press")
            self.assertEqual(shown & not_new, set(), kind)


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestPressed(unittest.TestCase):
    FMT = "dvd"

    @classmethod
    def setUpClass(cls):
        cls.folder = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-press-"))
        press_all.make(cls.folder, cls.FMT)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def presser(self, p):
        server = test_gui.GuiServer(self.folder)
        self.addCleanup(server.close)
        browser = test_gui.TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1500, "height": 1000}, locale="ja-JP")
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        return browser, press_all.Presser(page, server, self.folder)

    def every(self, *views):
        # (with the app's answers late, tools/test_part.py --slow: the first view of each lot; the run without presses all)
        if os.environ.get("ONCEMORE_TEST_SLOW"):
            views = views[:1]
        with sync_playwright() as p:
            browser, q = self.presser(p)
            dead = []
            for view in views:
                found, nothing = q.dead(view)
                self.assertGreater(len(found), 20, view)      # (the view opened, and was looked at)
                dead += [f"{view}: {i['key']} “{i['words']}” ({i['says']}) at {i['x']},{i['y']}" for i in nothing]
            self.assertEqual(dead, [], "\nseen, and nothing happens when pressed:\n" + "\n".join(dead))
            self.assertEqual(self.errors, [])
            browser.close()

    def test_menu(self):
        self.every("main", "routing", "text", "shape")

    def test_menu_objects(self):
        self.every("thumb", "image", "button", "drawn", "bare", "many")

    def test_titles(self):
        self.every("t1", "t2", "t3", "t4")

    def test_the_rest(self):
        self.every("disc", "best", "chmenu", "second", "flow", "sim")

    def test_panels(self):
        self.every("build", "library", "menus", "timelines", "assistant")

    def test_an_object_is_what_is_drawn_of_it(self):
        """Each thing drawn of an object on the menu's stage chooses that object when it is pressed,
        and moves it when it is dragged: its words, its picture, its thumbnail, its drawn highlight."""
        with sync_playwright() as p:
            browser, q = self.presser(p)
            page = q.page
            q.fresh(press_all.VIEWS["main"], 500)
            page.evaluate("() => { S.snap = false; S.snapGuides = false; }")
            parts = page.evaluate("""() => [...document.querySelectorAll("#stage .el, #stage .thumb-pv, #stage .hl-area")].filter((e) => getComputedStyle(e).display !== "none")
              .map((e) => e.dataset.kind ? { sel: `.el[data-kind="${e.dataset.kind}"][data-i="${e.dataset.i}"]`, kind: e.dataset.kind, i: Number(e.dataset.i) }
                : { sel: e.dataset.thumb !== undefined ? `.thumb-pv[data-thumb="${e.dataset.thumb}"]` : `.hl-area[data-hl="${e.dataset.hl}"]`, kind: "button", i: Number(e.dataset.thumb ?? e.dataset.hl) })""")
            self.assertGreaterEqual(len(parts), 15)
            wrong = []
            for o in parts:
                q.fresh(press_all.VIEWS["main"], 60)
                at = "(o) => { const m = S.project.menus[0], e = { button: m.buttons, text: m.texts, shape: m.shapes, image: m.images }[o.kind][o.i]; return [e.x, e.y]; }"
                b, was = page.locator("#stage " + o["sel"]).bounding_box(), page.evaluate(at, o)
                x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
                page.mouse.move(x, y)
                page.mouse.down()
                page.mouse.move(x + 30, y + 20, steps=4)
                page.mouse.up()
                now = page.evaluate(at, o)
                if page.evaluate("S.element") != {"kind": o["kind"], "i": o["i"]}:
                    wrong.append(f"{o['sel']}: not chosen")
                elif now[0] <= was[0] or now[1] <= was[1]:
                    wrong.append(f"{o['sel']}: not moved ({was} to {now})")
            self.assertEqual(wrong, [])
            self.assertEqual(self.errors, [])
            browser.close()


class TestPressedOnABluray(TestPressed):
    FMT = "bluray"

    def test_menu(self):
        self.every("main", "pop")

    def test_menu_objects(self):
        self.every("thumb", "drawn")

    def test_titles(self):
        self.every("t1", "t4")

    def test_the_rest(self):
        self.every("disc", "flow")

    def test_panels(self):
        self.every("build")


if __name__ == "__main__":
    unittest.main()
