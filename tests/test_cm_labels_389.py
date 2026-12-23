"""A chapter menu without labels (DECISIONS §389): `labels: false` leaves
the chapter names out from under the thumbnails, the pictures take their
room, and the frame round the selected picture shows the selection, on the
DVD, the Blu-ray, a converted menu and in the app."""

import copy
import dataclasses
import json
import os
import shutil
import tempfile
import unittest

from oncemore import bdmenu, tools
from oncemore import menu as menu_mod
from oncemore import project as P
from oncemore.errors import ProjectError
from oncemore.scaffold import sample_project

from .helpers import have, json_lines, read_rgba_png, run_cli

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDER = have("ffmpeg", "ffprobe") and tools.has_drawtext()


def chaptered(n=6, disc_cm=None, **spec):
    d = sample_project()
    t = d["titles"][0]
    t["chapters"] = [{"time": float(60 * i), "name": f"Act {i + 1}"} for i in range(n)]
    t["auto_chapter_menu"] = dict({"id": "chapters", "back": "menu:main"}, **spec)
    if disc_cm is not None:
        d["disc"]["chapter_menu"] = disc_cm
    return d


def build(data, folder="/virtual"):
    return P.build_project(data, os.path.join(folder, "project.oncemore.json"),
                           check_files=False)


def pictures(m):
    return [b for b in m.buttons if b.thumb]


class TestGrid(unittest.TestCase):
    def test_the_pictures_take_the_labels_room(self):
        # (4 to 6 and 9 to 12 a page are as high as the rows let them be)
        for n in (4, 5, 6, 9, 10, 11, 12):
            on = P.chapter_grid(n, 720, 480)
            off = P.chapter_grid(n, 720, 480, labels=False)
            self.assertGreater(off["thumb_h"], on["thumb_h"], n)
            self.assertGreater(off["thumb_w"], on["thumb_w"], n)
            self.assertEqual(off["row_y"], on["row_y"], n)
        self.assertEqual(P.chapter_grid(6, 720, 480, labels=False)["thumb_h"], 112)
        # (one to three, seven and eight a page are as wide as they can be already)
        for n in (1, 2, 3, 7, 8):
            self.assertEqual(P.chapter_grid(n, 720, 480, labels=False)["thumb_w"],
                             P.chapter_grid(n, 720, 480)["thumb_w"])


class TestProject(unittest.TestCase):
    def test_labels_off(self):
        m = build(chaptered(labels=False)).menu("chapters")
        self.assertEqual([b.label for b in pictures(m)], [""] * 6)
        self.assertEqual({(b.thumb.w, b.thumb.h) for b in pictures(m)}, {(168, 112)})
        self.assertTrue(all(b.highlight == "frame" for b in pictures(m)))
        self.assertFalse(m.even_frames)
        # (on, as before: labels and smaller pictures)
        m = build(chaptered()).menu("chapters")
        self.assertEqual(pictures(m)[0].label, "Act 1")
        self.assertEqual({(b.thumb.w, b.thumb.h) for b in pictures(m)}, {(141, 94)})

    def test_from_the_disc_and_over_it(self):
        m = build(chaptered(disc_cm={"labels": False})).menu("chapters")
        self.assertEqual(pictures(m)[0].label, "")
        m = build(chaptered(disc_cm={"labels": False}, labels=True)).menu("chapters")
        self.assertEqual(pictures(m)[0].label, "Act 1")

    def test_no_frame_still_shows_the_selection(self):
        p = build(chaptered(labels=False, label_frame="none"))
        self.assertTrue(all(b.highlight == "frame" for b in pictures(p.menu("chapters"))))
        self.assertTrue(any("titles[0].auto_chapter_menu.label_frame" in w
                            and "the frame round the picture shows it" in w
                            for w in p.warnings), p.warnings)
        p = build(chaptered(disc_cm={"label_frame": "none"}, labels=False))
        self.assertTrue(any(w.startswith("disc.chapter_menu.label_frame") for w in p.warnings),
                        p.warnings)
        self.assertFalse(build(chaptered(labels=False)).warnings)

    def test_schema(self):
        with self.assertRaises(ProjectError):
            build(chaptered(labels="no"))
        texts = []
        for rel in ("schema/project.schema.json", "oncemore/project.schema.json"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                texts.append(f.read())
            prop = json.loads(texts[-1])["$defs"]["chapter_menu"]["properties"]["labels"]
            self.assertEqual((prop["type"], prop["default"]), ("boolean", True))
            self.assertIn("§389", prop["description"])
        self.assertEqual(texts[0], texts[1])


def frame_of(b, pic):
    t = b.thumb
    return ("frame", (t.x - pic, t.y - pic, t.x + t.w + pic, t.y + t.h + pic))


@unittest.skipUnless(RENDER, "needs ffmpeg with drawtext")
class TestHighlights(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-389-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def check(self, p, menu_id="chapters", grown=1):
        """grown: how much larger than a DVD's the frame is that the menu is drawn on."""
        m = p.menu(menu_id)
        geoms = menu_mod.MenuBuilder(p, self.dir).layout(m)
        for g, b in zip(geoms, m.buttons):
            if b.thumb:
                # (the frame round the picture alone: no letters, no label frame)
                self.assertEqual((g.stroke, g.shape), (round(3 * grown), [frame_of(b, round(4 * grown))]), b.id)
                f = g.shape[0][1]
                self.assertTrue(g.rect[0] < f[0] and g.rect[1] < f[1]
                                and g.rect[2] > f[2] and g.rect[3] > f[3], (g.rect, f))
        return m, geoms

    def test_dvd(self):
        self.check(build(chaptered(labels=False), self.dir))
        self.check(build(chaptered(labels=False, label_frame="none"), self.dir))
        self.check(build(chaptered(n=12, chapters_per_page=12, labels=False), self.dir))

    def test_blu_ray(self):
        p = bdmenu.hd_project(build(chaptered(labels=False), self.dir), lambda path: {})
        m, geoms = self.check(p, grown=1080 / 480)            # (§532)
        self.assertEqual(p.disc.width, 1920)
        self.assertGreater(pictures(m)[0].thumb.w, 400)

    def test_turned_picture_button_of_ones_own(self):
        # (an ordinary menu's picture button with no label: its frame stays
        # where the picture is; it stopped the build as "label is empty")
        d = sample_project()
        d["menus"][0]["buttons"] = [{"id": "pic", "x": 100, "y": 100, "action": "chapter:t1:1",
                                     "rotate": 10, "thumbnail": {"x": 100, "y": 100, "w": 160,
                                                                 "h": 90}}]
        self.check(build(d, self.dir), d["menus"][0]["id"])


@unittest.skipUnless(RENDER, "needs ffmpeg with drawtext")
class TestBuiltDvd(unittest.TestCase):
    """The sample disc built with its chapter menu four a page, no labels."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-389-dvd-")
        rc, _, err = run_cli("init", "s", cwd=cls.tmp)
        assert rc == 0, err
        cls.path = os.path.join(cls.tmp, "s", "project.oncemore.json")
        with open(cls.path, encoding="utf-8") as f:
            data = json.load(f)
        data["titles"][0]["auto_chapter_menu"].update(labels=False, chapters_per_page=4)
        with open(cls.path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        cls.project = P.load_project(os.path.join(cls.tmp, "s"), check_files=False)
        cls.rc, cls.out, cls.err = run_cli("--json", "iso", cls.path, "-o",
                                           os.path.join(cls.tmp, "s.iso"), "--fast",
                                           "--keep-work", cwd=cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def work(self, name):
        self.assertEqual(self.rc, 0, self.err + self.out)
        return os.path.join(json_lines(self.out)[-1]["build_dir"], ".work", "menus", name)

    def test_button_rectangles(self):
        with open(self.work("chapters.buttons.json"), encoding="utf-8") as f:
            rects = {b["id"]: b["rect"] for b in json.load(f)["buttons"]}
        m = self.project.menu("chapters")
        self.assertEqual(sorted(rects), ["back", "ch1", "ch2", "ch3"])
        for b in pictures(m):
            t = b.thumb
            self.assertEqual((t.w, t.h), (189, 126))      # (labelled: 141 x 94)
            # (the picture's frame, 4 out, and 4 more round it, on even lines)
            self.assertEqual(rects[b.id], [t.x - 8, t.y - 8 - (t.y - 8) % 2, t.x + t.w + 8,
                                           t.y + t.h + 8 + (t.y + t.h + 8) % 2])
        # (no label was drawn)
        self.assertFalse(os.path.exists(self.work("chapters.ch1.label.txt")))

    def test_no_label_pixels(self):
        w, h, px = read_rgba_png(self.work("chapters.base.png"))
        m = self.project.menu("chapters")
        for b in pictures(m):
            t = b.thumb
            # (under each picture, where its label was, down to the next row
            # or BACK: the dark background (#101820, dithered), no letters)
            for y in range(t.y + t.h + 2, t.y + t.h + 20):
                row = px[y * w + t.x:y * w + t.x + t.w]
                self.assertLess(max(max(p[:3]) for p in row), 64, (b.id, y))
        # (the picture itself is bright: the check sees what is drawn)
        t = pictures(m)[0].thumb
        self.assertGreater(max(max(p[:3]) for p in px[(t.y + 50) * w + t.x:
                                                     (t.y + 50) * w + t.x + t.w]), 64)

    def test_highlight_only_the_frames(self):
        from oncemore import png4
        with open(self.work("chapters.highlight.png"), "rb") as f:
            got = png4.read_indexed_png(f.read())
        m = self.project.menu("chapters")
        frames = [b.thumb for b in pictures(m)]
        canvas = got[0]
        w = canvas.width
        lit = [(i % w, i // w) for i, v in enumerate(canvas.pixels) if v]
        self.assertTrue(lit)
        for x, y in lit:
            if y >= 370:                    # (BACK's frame)
                continue
            self.assertTrue(any(t.x - 4 <= x <= t.x + t.w + 4 and t.y - 4 <= y <= t.y + t.h + 4
                                and not (t.x + 1 < x < t.x + t.w - 1
                                         and t.y + 1 < y < t.y + t.h - 1)
                                for t in frames), (x, y))


class TestConvert(unittest.TestCase):
    def test_buttons_with_no_text(self):
        from oncemore.convertmenu import convert
        d = chaptered(labels=False)
        path = "/virtual/project.oncemore.json"
        before = build(copy.deepcopy(d))
        new, report = convert(d, "t1", path)
        page = next(m for m in new["menus"] if m["id"] == "chapters")
        for b in page["buttons"]:
            if "thumbnail" in b:
                self.assertNotIn("label", b)
                self.assertEqual(b["highlight"], "frame")
        after = build(copy.deepcopy(new))
        a = dataclasses.asdict(before.menu("chapters"))
        b = dataclasses.asdict(after.menu("chapters"))
        self.assertTrue(a.pop("generated"))
        self.assertFalse(b.pop("generated"))
        self.assertEqual(a, b)

    @unittest.skipUnless(RENDER, "needs ffmpeg with drawtext")
    def test_lit_the_same(self):
        from oncemore.convertmenu import convert
        d = tempfile.mkdtemp(prefix="oncemore-389-cv-")
        self.addCleanup(shutil.rmtree, d, True)
        data = chaptered(labels=False)
        new, _ = convert(copy.deepcopy(data), "t1", os.path.join(d, "project.oncemore.json"))
        shapes = []
        for x in (data, new):
            p = build(copy.deepcopy(x), d)
            shapes.append([(g.rect, g.shape) for g in
                           menu_mod.MenuBuilder(p, d).layout(p.menu("chapters"))])
        self.assertEqual(shapes[0], shapes[1])


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class TestDocs(unittest.TestCase):
    def test_said(self):
        self.assertIn("## 389. ", _read("docs/DECISIONS.md"))
        for rel in ("README.md", "README.ja.md"):
            self.assertIn("`labels: false`", _read(rel), rel)
            self.assertIn("§389", _read(rel), rel)
        self.assertIn("**Labels under the\n  pictures**", _read("oncemore/gui/static/manual-en.md"))
        self.assertIn("**サムネイルの下にラベルを付ける**", _read("oncemore/gui/static/manual-ja.md"))
        js = _read("oncemore/gui/static/app.js")
        self.assertEqual(js.count("cm_labels: "), 2)
        self.assertEqual(js.count("cm_labels_hint: "), 2)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(unittest.TestCase):
    def setUp(self):
        from .test_gui import GuiServer
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-389-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def until(self, page, test, what):
        for _ in range(150):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def open(self, p, locale="ja-JP"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
        page.wait_for_selector("#cm-labels")
        return browser, page, errors

    # (label_frame is in "how the selected chapter is shown" since §393:
    # its frames' choices, which need labels)
    LABEL_FIELDS = ("[data-cm=label_format]", "[data-cmn=label_size]",
                    "[data-cms=label_align]", "#cm-selection option[value=even]",
                    "#cm-selection option[value=fit]", "#cm-selection option[value=none]")

    @staticmethod
    def disabled(page, sel):
        """Disabled as the browser has it (CSS :disabled): Playwright 1.56,
        CI's, does not count an <option>'s disabled attribute in is_disabled."""
        return page.eval_on_selector(sel, "e => e.matches(':disabled')")

    def test_the_box(self):
        cm = lambda: self.project()["titles"][0].get("auto_chapter_menu")
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            self.assertIn("サムネイルの下にラベルを付ける", page.inner_text("#cm-settings"))
            self.assertTrue(page.is_checked("#cm-labels"))
            for sel in self.LABEL_FIELDS:
                self.assertFalse(self.disabled(page, sel), sel)
            page.uncheck("#cm-labels")
            self.until(page, lambda: isinstance(cm(), dict) and cm().get("labels") is False,
                       "labels: false not kept")
            page.wait_for_selector("#cm-labels:not(:checked)")
            for sel in self.LABEL_FIELDS:
                self.assertTrue(self.disabled(page, sel), sel)
            # (the other settings stay open)
            self.assertFalse(page.is_disabled("[data-cmn=chapters_per_page]"))
            page.check("#cm-labels")
            self.until(page, lambda: "labels" not in cm(), "ticked is no key")
            page.wait_for_selector("#cm-labels:checked")
            self.assertFalse(page.is_disabled("[data-cmn=label_size]"))
            self.assertEqual(errors, [])
            browser.close()

    def test_over_the_discs(self):
        data = self.project()
        data["disc"]["chapter_menu"] = {"labels": False}
        self.s.call("/api/project", "PUT", {"project": data})
        cm = lambda: self.project()["titles"][0].get("auto_chapter_menu")
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "en-US")
            self.assertIn("Labels under the pictures", page.inner_text("#cm-settings"))
            self.assertFalse(page.is_checked("#cm-labels"))
            self.assertTrue(page.is_disabled("[data-cmn=label_size]"))
            page.check("#cm-labels")
            self.until(page, lambda: isinstance(cm(), dict) and cm().get("labels") is True,
                       "labels: true over the disc's not kept")
            page.wait_for_selector("#cm-labels:checked")
            page.uncheck("#cm-labels")
            self.until(page, lambda: not isinstance(cm(), dict) or "labels" not in cm(),
                       "the disc's again: no key")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
