"""§310: limits that had no reason, freed or set where things stop working.

Text sizes 2 to 576 (the PAL frame; at 1 no pixel draws, §309); the
chapter menu's sizes and margin with no ceiling but the fit check; an
outline 1 to 150 (ffmpeg's drawtext crashes at about 430 px, and a
Blu-ray draws it 2.25 times as wide), a shadow 0 to 720, letter and line
spacing to the frame either way; boxes, image buttons and thumbnails from
1 px; a highlight to 576; no ceiling on the thumbnail offset (the code
keeps it in the first half of the chapter), on a chapter's name, a page
number's text, a script's length or the count of shapes, pictures and
ROM files; an animation's start and length to 1800 s, its scale from
0.0001; key frames 2 to 98 (99 made ffmpeg's expression too deep to
parse, so the old 100 built nothing); ids up to 100 characters. The app
takes what the project takes and says what it changes."""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import menu as menu_mod
from oncemore import navscript
from oncemore import silencechapters as sc
from oncemore.errors import ProjectError
from oncemore.project import build_project
from oncemore.scaffold import sample_project

from .helpers import have

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def schema(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def sample():
    d = sample_project()
    return d


def build(d):
    return build_project(d, "/v/project.oncemore.json", check_files=False)


class TestSchemas(unittest.TestCase):
    def test_both_copies(self):
        a = schema("schema/project.schema.json")
        self.assertEqual(a, schema("oncemore/project.schema.json"))
        defs = a["$defs"]
        for el in ("text", "button"):
            props = defs[el]["properties"]
            self.assertEqual((props["size"]["minimum"], props["size"]["maximum"]), (2, 576), el)
            self.assertEqual(props["outline_width"]["maximum"], 150, el)
            self.assertEqual((props["shadow_offset"]["minimum"], props["shadow_offset"]["maximum"]),
                             (0, 720), el)
            self.assertEqual((props["letter_spacing"]["minimum"], props["letter_spacing"]["maximum"]),
                             (-720, 720), el)
        t = defs["text"]["properties"]
        self.assertEqual((t["line_spacing"]["minimum"], t["line_spacing"]["maximum"]), (-576, 576))
        self.assertEqual((t["width"]["minimum"], t["height"]["minimum"]), (1, 1))
        b = defs["button"]["properties"]
        self.assertEqual(b["width"]["minimum"], 1)
        self.assertEqual((b["thumbnail"]["properties"]["w"]["minimum"],
                          b["thumbnail"]["properties"]["h"]["minimum"]), (1, 1))
        m = defs["menu"]["properties"]
        self.assertEqual((m["font_size"]["minimum"], m["font_size"]["maximum"]), (2, 576))
        self.assertEqual(m["highlight_width"]["maximum"], 576)
        self.assertNotIn("maxItems", m["shapes"])
        self.assertNotIn("maxItems", m["images"])
        theme = defs["disc"]["properties"]["theme"]["properties"]
        self.assertEqual((theme["font_size"]["minimum"], theme["font_size"]["maximum"]), (2, 576))
        self.assertEqual(theme["highlight_width"]["maximum"], 576)
        disc = defs["disc"]["properties"]
        self.assertNotIn("maximum", disc["thumbnail_offset"])
        self.assertNotIn("maxItems", disc["rom_files"])
        self.assertNotIn("maxLength", a["properties"]["scripts"]["additionalProperties"])
        cm = defs["chapter_menu"]["properties"]
        for k in ("label_size", "nav_size", "heading_size"):
            self.assertEqual(cm[k]["minimum"], 2, k)
            self.assertNotIn("maximum", cm[k], k)
        self.assertNotIn("maximum", cm["margin"])
        self.assertNotIn("maximum", cm["thumbnail_offset"])
        self.assertNotIn("maxLength", cm["page_format"])
        name = defs["title"]["properties"]["chapters"]["items"]["anyOf"]
        self.assertFalse([x for x in json.dumps(name).split(",") if "maxLength" in x])
        an = defs["animate"]["properties"]
        self.assertEqual((an["start"]["maximum"], an["duration"]["maximum"]), (1800, 1800))
        self.assertEqual(an["scale"]["minimum"], 0.0001)
        self.assertEqual(an["keys"]["maxItems"], 98)
        self.assertEqual(defs["id"]["pattern"], "^[A-Za-z0-9_-]{1,100}$")
        self.assertNotIn("{1,40}", json.dumps(a))
        for rel in ("schema/build-request.schema.json", "oncemore/build-request.schema.json"):
            self.assertNotIn('"maxLength": 120', json.dumps(schema(rel), indent=1).replace("\n", ""), rel)


class TestProject(unittest.TestCase):
    def test_text_sizes(self):
        d = sample()
        m = d["menus"][0]
        m["texts"][0]["size"] = 576
        m["buttons"][0].update(size=2, outline="#000000", outline_width=150,
                               shadow="#000000", shadow_offset=0, letter_spacing=-720)
        m["font_size"] = 2
        d["disc"]["theme"] = {"font_size": 576, "highlight_width": 576}
        p = build(d)
        self.assertEqual(p.menu("main").texts[0].size, 576)
        self.assertEqual(p.menu("main").buttons[0].shadow_offset, 0)
        for bad in ({"size": 1}, {"size": 577}, {"outline_width": 151}, {"shadow_offset": 721}):
            d2 = copy.deepcopy(d)
            d2["menus"][0]["buttons"][0].update(bad)
            with self.subTest(bad=bad), self.assertRaises(ProjectError):
                build(d2)

    def test_chapter_menu_sizes(self):
        d = sample()
        d["titles"][0]["auto_chapter_menu"].update(nav_size=2, heading_size=2, label_size=2,
                                                   page_format=" page {p} of {pages}" * 10)
        d["titles"][0]["chapters"] = [{"time": 0, "name": "a long name " * 50}, {"time": 8}]
        build(d)
        for key, big in (("nav_size", 200), ("heading_size", 300), ("label_size", 200),
                         ("margin", 400)):
            d2 = copy.deepcopy(d)
            d2["titles"][0]["auto_chapter_menu"][key] = big
            with self.subTest(key=key), self.assertRaises(ProjectError) as cm:
                build(d2)
            self.assertIn("do not fit", str(cm.exception.issues))

    def test_long_chapter_name(self):
        d = sample()
        d["titles"][0]["chapters"] = [{"time": 0, "name": "あ" * 500}, {"time": 8}]
        p = build(d)
        self.assertEqual(p.titles[0].chapter_names[0], "あ" * 500)
        sc.check_names(d, ["A", "x" * 1000])

    def test_thumbnail_offset(self):
        d = sample()
        d["disc"]["thumbnail_offset"] = 500
        p = build(d)
        th = [b.thumb for b in p.menu("chapters").buttons if b.thumb]
        self.assertTrue(th)
        # (never past half the chapter: chapters at 0, 8 and 16 s)
        self.assertEqual(th[0].time, 4.0)

    def test_ids_of_100(self):
        d = json.loads(json.dumps(sample()).replace('"main"', '"' + "m" * 100 + '"')
                       .replace("menu:main", "menu:" + "m" * 100))
        build(d)
        bad = json.loads(json.dumps(d).replace("m" * 100, "m" * 101))
        with self.assertRaises(ProjectError):
            build(bad)
        self.assertTrue(navscript._ACTION.fullmatch("menu:" + "m" * 100))

    def test_key_frames(self):
        d = sample()
        keys = [{"t": i * 0.1, "dx": i % 3} for i in range(98)]
        d["menus"][0]["texts"][0]["animate"] = {"keys": keys}
        build(d)
        d["menus"][0]["texts"][0]["animate"] = {"keys": keys + [{"t": 20}]}
        with self.assertRaises(ProjectError):
            build(d)

    def test_counts(self):
        d = sample()
        m = d["menus"][0]
        m["shapes"] = [{"x": i, "y": 0, "w": 1, "h": 1, "color": "#FFFFFF"} for i in range(200)]
        d["disc"]["rom_files"] = [f"f{i}" for i in range(150)]
        d["scripts"] = {"s": "$a = 1;\n" * 1000 + "play menu:main;"}
        an = {"start": 1500, "duration": 1200, "dy": 40, "scale": 0.0001}
        m.setdefault("images", []).append({"file": "media/menu_bg.png", "x": 0, "y": 0, "w": 10,
                                           "h": 10, "animate": an})
        build(d)

    def test_bluray_shadow_under_the_letters(self):
        from oncemore import bdmenu
        d = sample()
        d["menus"][0]["texts"][0].update(shadow="#000000", shadow_offset=0)
        p = build(d)
        import inspect
        src = inspect.getsource(bdmenu)
        self.assertIn("if el.shadow_offset else 0", src)
        self.assertEqual(p.menu("main").texts[0].shadow_offset, 0)


@unittest.skipUnless(have("ffmpeg"), "ffmpeg is needed")
class TestKeyFrameDepth(unittest.TestCase):
    """98 key frames make an expression ffmpeg parses; 99 do not."""

    def run_keys(self, n):
        keys = [(i * 0.5, (i % 5) * 10, 0, 1.0) for i in range(n)]
        expr = menu_mod._keyed(keys, 1)
        p = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=black:s=64x48:d=0.4:r=5", "-f", "lavfi", "-i",
                            "color=c=red:s=4x4:d=0.4:r=5", "-filter_complex",
                            f"[0][1]overlay=x='{expr}':y=0", "-f", "null", "-"],
                           capture_output=True, timeout=120)
        return p.returncode == 0 and not p.stderr.strip()

    def test_depth(self):
        self.assertTrue(self.run_keys(98))
        self.assertFalse(self.run_keys(99))


@unittest.skipUnless(PLAYWRIGHT and have("ffmpeg"), "playwright and ffmpeg are needed")
class TestApp(unittest.TestCase):
    def setUp(self):
        from .test_gui import GuiServer
        self.dir = tempfile.mkdtemp(prefix="oncemore-310-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def open(self, p, view):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def until(self, page, test, what):
        for _ in range(300):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def fill(self, page, sel, value):
        page.locator(sel).fill(value)
        page.locator(sel).dispatch_event("change")

    def test_element_fields(self):
        text = lambda: self.project()["menus"][0]["texts"][0]
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            page.locator(".stage .el.text[data-i='0']").click()
            page.wait_for_selector("#inspector input[data-k=size]")
            # a size the project takes is kept; one past it is brought in and said
            self.fill(page, "#inspector input[data-k=size]", "300")
            self.until(page, lambda: text().get("size") == 300, f"size 300: {text()}")
            self.fill(page, "#inspector input[data-k=size]", "1000")
            self.until(page, lambda: text().get("size") == 576, f"size 1000: {text()}")
            self.assertIn("576", page.text_content("#st-range"))
            self.fill(page, "#inspector input[data-k=line_spacing]", "-400")
            self.until(page, lambda: text().get("line_spacing") == -400, f"spacing: {text()}")
            self.fill(page, "#inspector input[data-k=x]", "5000")
            self.until(page, lambda: text().get("x") == 719, f"x: {text()}")
            # outline 40, shadow 0, tracking 500
            page.check("#st-outline")
            self.fill(page, "#st-outline-w", "40")
            self.until(page, lambda: text().get("outline_width") == 40, f"outline: {text()}")
            page.check("#st-shadow")
            self.fill(page, "#st-shadow-o", "0")
            self.until(page, lambda: text().get("shadow_offset") == 0, f"shadow: {text()}")
            self.fill(page, "#st-tracking", "500")
            self.until(page, lambda: text().get("letter_spacing") == 500, f"tracking: {text()}")
            browser.close()
        self.assertEqual(errors, [])
        # (what was saved is a project the check takes)
        build_project(self.project(), self.path, check_files=False)

    def test_drop_shadow_dialog(self):
        text = lambda: self.project()["menus"][0]["texts"][0]
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            page.locator(".stage .el.text[data-i='0']").click()
            page.evaluate("() => dropShadowBox()")
            page.check("#ds-outline-on")
            page.fill("#ds-outline_width", "20")
            page.check("#ds-shadow-on")
            page.fill("#ds-shadow_offset", "0")
            page.click("#ds-ok")
            # (20 was saved before and then refused by the schema's 10)
            self.until(page, lambda: text().get("outline_width") == 20, f"outline: {text()}")
            self.assertEqual(text().get("shadow_offset"), 0)
            page.evaluate("() => dropShadowBox()")
            page.fill("#ds-outline_width", "999")
            page.click("#ds-ok")
            self.until(page, lambda: text().get("outline_width") == 150, f"outline: {text()}")
            self.assertIn("150", page.text_content("#st-range"))
            browser.close()
        self.assertEqual(errors, [])

    def test_menu_and_chapter_fields(self):
        menu = lambda: self.project()["menus"][0]
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            self.fill(page, "#inspector input[data-cs-w=highlight_width]", "30")
            self.until(page, lambda: menu().get("highlight_width") == 30, f"hw: {menu()}")
            self.fill(page, "#inspector input[data-k=font_size]", "2")
            self.until(page, lambda: menu().get("font_size") == 2, f"font: {menu()}")
            # three buttons: 96 at most, said
            self.fill(page, "#inspector input[data-k=button_offset]", "98")
            self.until(page, lambda: menu().get("button_offset") == 96, f"offset: {menu()}")
            self.assertIn("96", page.text_content("#st-range"))
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=60000)
            page.wait_for_selector("[data-cmn=nav_size]")
            self.assertIsNone(page.get_attribute("[data-cmn=nav_size]", "max"))
            self.assertIsNone(page.get_attribute("[data-cmp=page_format]", "maxlength"))
            self.assertIsNone(page.locator(".ch-name").first.get_attribute("maxlength"))
            self.fill(page, "[data-cmn=heading_size]", "70")
            cm = lambda: self.project()["titles"][0]["auto_chapter_menu"]
            self.until(page, lambda: cm().get("heading_size") == 70, f"heading: {cm()}")
            self.fill(page, "[data-cmn=nav_size]", "1")
            self.until(page, lambda: cm().get("nav_size") == 2, f"nav: {cm()}")
            self.fill(page, "[data-cmf=thumbnail_offset]", "300")
            self.until(page, lambda: cm().get("thumbnail_offset") == 300, f"offset: {cm()}")
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
