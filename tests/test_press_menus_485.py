"""What is seen in the app does something when it is pressed (DECISIONS §485): a menu and all that can
be on it, each thing drawn pressed with a real mouse (tests/press_all.py)."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import project as project_module

from tests import press_all, test_gui

# what a project can say that puts nothing of its own on the screen to press: it changes how a thing
# in the sample looks or behaves, or is a field of the properties, which are pressed as they are
NOTHING_NEW = {
    "button": "audio auto_activate bold color flip font hidden italic kerning letter_spacing nav outline outline_width override rotate shadow "
              "shadow_offset strikethrough subtitle transition transition_duration transition_effect",
    "text": "align animate bold color flip font height hidden italic kerning letter_spacing line_spacing outline outline_width page shadow shadow_offset strikethrough",
    "shape": "flip hidden page rotate", "picture": "adjust animate flip hidden page role rotate",
    "menu": "background_adjust button_offset buttons_at_loop default_button dynamic_range even_frames fade_in fade_out font_size highlight_color highlight_style "
            "highlight_width loop loop_point normal_color page_looks popup_shows prohibit psd remember_button return_to select_color still text_color theme_colors",
    "title": "adjust angle_looks aspect audio avchd_video background_color button_colors captions dynamic_range fade fit flip overlays picture prohibit rotate scan tone_map transcode video_bitrate web_quality",
    "playlist": "order", "slideshow": "advance audio_fade background_color fit fit_to_audio manual_seconds pan_zoom",
}
# (a 4K disc's and an AVCHD's own settings are pressed in tests/test_2_uhd_page.py)
# (but for these in 2.0, where press_all.more puts them in the sample)
IN_2 = {"title": {"adjust", "angle_looks", "audio", "avchd_video", "dynamic_range", "fade", "flip", "overlays", "rotate", "transcode"}}


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestTheSample(unittest.TestCase):
    """The sample shows everything a project can say: the one before had no thumbnail, and that a
    thumbnail could not be grabbed was not found."""

    def test_the_sample_shows_everything(self):
        with open(os.path.join(os.path.dirname(project_module.__file__), "project.schema.json"), encoding="utf-8") as f:
            defs = json.load(f)["$defs"]
        folder = tempfile.mkdtemp(prefix="oncemore-sample-")
        self.addCleanup(shutil.rmtree, folder, True)
        # (as 1.6 knows it, and with what 2.0 has besides: the engine that knows that is asked where it is named; §491)
        d = press_all.make(os.path.join(folder, "dvd"), two=False)
        project_module.build_project(d, os.path.join(folder, "dvd", "project.oncemore.json"), check_files=True)
        d = press_all.make(os.path.join(folder, "two"), two=True)
        if test_gui.ENGINE:
            r = subprocess.run([test_gui.ENGINE, "cli", "validate", os.path.join(folder, "two")], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        def each(of, key):
            return [x for o in of for x in o.get(key, [])]
        have = {"menu": d["menus"], "title": d["titles"], "playlist": d["playlists"], "slideshow": [t["slideshow"] for t in d["titles"] if "slideshow" in t],
                "button": each(d["menus"], "buttons"), "text": each(d["menus"], "texts"), "shape": each(d["menus"], "shapes"), "picture": each(d["menus"], "images")}
        for kind, of in have.items():
            shown, not_new = {k for o in of for k in o}, set(NOTHING_NEW.get(kind, "").split()) - IN_2.get(kind, set())
            self.assertEqual(set(defs[kind]["properties"]) - shown - not_new, set(),
                             f"{kind}: put it in the sample (tests/press_all.py), or say in NOTHING_NEW that it shows nothing new to press")
            self.assertEqual(shown & not_new, set(), kind)


@unittest.skipUnless(press_all.READY, "needs playwright and ffmpeg")
class TestMenusPressed(press_all.Pressed, unittest.TestCase):
    def test_menu(self):
        self.every("main", "routing", "text", "shape")

    def test_pictures(self):
        self.every("thumb", "image", "button")

    def test_highlights_and_several(self):
        self.every("drawn", "bare", "many")

    def test_an_object_is_what_is_drawn_of_it(self):
        """Each thing drawn of an object on the menu's stage chooses that object when it is pressed,
        and moves it when it is dragged: its words, its picture, its thumbnail, its drawn highlight."""
        with press_all.sync_playwright() as p:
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
                # (a picture on its way has no height: nothing is seen of it, and nothing is there to press)
                page.wait_for_function("() => [...document.querySelectorAll('#stage img')].every((i) => i.complete && i.naturalHeight)")
                # (a drawn highlight is dragged by itself: its own place; §511. So is a thumbnail; §577)
                at = "(o) => { const m = S.project.menus[0], n = { button: m.buttons, text: m.texts, shape: m.shapes, image: m.images }[o.kind][o.i], e = o.sel.startsWith('.hl-area') ? n.highlight_area : o.sel.startsWith('.thumb-pv') ? n.thumbnail : n; return [e.x, e.y]; }"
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

    def test_what_is_held_stays_in_the_hand(self):
        """An answer of the app that comes in while the mouse is held down waits until it is let go:
        what it drew anew took the thing from under the mouse, and the drag or the click with it."""
        ask = """() => { window.__came = 0; api("/api/state").then(() => { window.__came = 1; renderAll(); }); }"""
        # (the app has answered, and the page has had the time of two pictures to draw what came)
        there = """() => new Promise((ok) => { const look = () => (window.__waits ? setTimeout(look, 20) : requestAnimationFrame(() => requestAnimationFrame(() => ok(window.__came)))); look(); })"""
        held = (("a button on the menu", "main", '#stage .el[data-kind="button"][data-i="0"]', (30, 20), "S.project.menus[0].buttons[0].x"),
                ("the corner of a thumbnail", "thumb", '.rz.thumb .rz-h[data-h="se"]', (30, 20), "S.project.menus[0].buttons[2].thumbnail.w"),
                ("a colour's slider", "button", '#inspector input[type="range"]:not(.off)', (25, 0), "JSON.stringify(S.project)"),
                ("a chapter in the timeline", "t1", '#tl .tl-chapter[data-tlch="1"]', (40, 0), "JSON.stringify(S.project.titles[0].chapters)"),
                ("a click half done", "main", '#tools [data-tool="text"]', None, "S.tool"))
        with press_all.sync_playwright() as p:
            browser, q = self.presser(p)
            page = q.page
            for name, view, sel, by, now in held:
                with self.subTest(name):
                    q.fresh(press_all.VIEWS[view], 500, True)
                    page.evaluate("() => { S.snap = false; S.snapGuides = false; }")
                    it = page.locator(sel).first
                    it.scroll_into_view_if_needed()
                    b, was = it.bounding_box(), page.evaluate(now)
                    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
                    page.mouse.move(x, y)
                    page.mouse.down()
                    page.evaluate(ask)
                    self.assertEqual(page.evaluate(there), 0, "it came in while the mouse was held")
                    if by:
                        page.mouse.move(x + by[0], y + by[1], steps=4)
                    page.mouse.up()
                    self.assertNotEqual(page.evaluate(now), was)
                    page.wait_for_function("() => window.__came === 1")          # (and it is not lost)
            # a field's own list or caret may keep the letting go to itself: nothing waits for that one,
            # nor when the window is left with the button down
            q.fresh(press_all.VIEWS["main"], 500, True)
            page.locator("#search").hover()
            page.mouse.down()
            page.evaluate(ask)
            page.wait_for_function("() => window.__came === 1")
            page.mouse.up()
            page.locator('#stage .el[data-kind="button"][data-i="0"]').hover()
            page.mouse.down()
            page.evaluate(ask)
            self.assertEqual(page.evaluate(there), 0)
            page.evaluate("() => { window.dispatchEvent(new Event('blur')); }")
            page.wait_for_function("() => window.__came === 1")
            page.mouse.up()
            self.assertEqual(self.errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
