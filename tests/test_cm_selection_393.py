"""How the selected chapter is shown (DECISIONS §393): `selection: "line"`
draws a line under the selected picture and no frame, with labels or
without, on the DVD, the Blu-ray, a converted menu and in the app; left
out, the menus are as before."""

import copy
import dataclasses
import json
import os
import shutil
import tempfile
import unittest

from oncemore import bdmenu, png4, tools
from oncemore import menu as menu_mod
from oncemore import project as P
from oncemore.errors import ProjectError

from .helpers import have, json_lines, run_cli
from .test_cm_labels_389 import build, chaptered, pictures

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RENDER = have("ffmpeg", "ffprobe") and tools.has_drawtext()


def line_of(b):
    t = b.thumb
    return (t.x, t.y + t.h + 2, t.w, P.LINE_H)


class TestProject(unittest.TestCase):
    def test_line(self):
        for labels in (True, False):
            p = build(chaptered(labels=labels, selection="line"))
            m = p.menu("chapters")
            for b in pictures(m):
                self.assertEqual(b.highlight, "drawn", labels)
                a = b.area
                self.assertEqual((a.x, a.y, a.w, a.h), line_of(b), labels)
                self.assertEqual((a.form, a.filled), ("rectangle", True))
            self.assertFalse(m.even_frames)
            self.assertFalse(p.warnings)
        # (with labels the line is in the 8 between the picture and its label)
        m = build(chaptered(selection="line")).menu("chapters")
        b = pictures(m)[0]
        self.assertEqual(b.label, "Act 1")
        self.assertLessEqual(b.area.y + b.area.h, b.y)
        # (the grid is the same as with frames)
        f = build(chaptered()).menu("chapters")
        self.assertEqual([(x.thumb.x, x.thumb.y, x.thumb.w, x.thumb.h, x.x, x.y)
                          for x in pictures(m)],
                         [(x.thumb.x, x.thumb.y, x.thumb.w, x.thumb.h, x.x, x.y)
                          for x in pictures(f)])

    def test_line_over_label_frame(self):
        m = build(chaptered(selection="line", label_frame="even")).menu("chapters")
        self.assertTrue(all(b.highlight == "drawn" for b in pictures(m)))
        self.assertFalse(m.even_frames)
        # (no frame and no label is no warning when the line shows it)
        p = build(chaptered(labels=False, label_frame="none", selection="line"))
        self.assertFalse(p.warnings)

    def test_from_the_disc_and_over_it(self):
        m = build(chaptered(disc_cm={"selection": "line"})).menu("chapters")
        self.assertEqual(pictures(m)[0].highlight, "drawn")
        m = build(chaptered(disc_cm={"selection": "line"}, selection="frame")).menu("chapters")
        self.assertEqual(pictures(m)[0].highlight, "frame")

    def test_old_projects_unchanged(self):
        for spec in ({}, {"labels": False}, {"label_frame": "none"}, {"label_frame": "even"}):
            before = dataclasses.asdict(build(chaptered(**spec)).menu("chapters"))
            framed = dataclasses.asdict(build(chaptered(selection="frame", **spec))
                                        .menu("chapters"))
            self.assertEqual(before, framed, spec)
            self.assertTrue(all(b["area"] is None for b in before["buttons"]), spec)

    def test_the_warning_names_the_line(self):
        p = build(chaptered(labels=False, label_frame="none"))
        self.assertTrue(any("\"selection\": \"line\"" in w for w in p.warnings), p.warnings)

    def test_schema(self):
        with self.assertRaises(ProjectError):
            build(chaptered(selection="none"))
        texts = []
        for rel in ("schema/project.schema.json", "oncemore/project.schema.json"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                texts.append(f.read())
            prop = json.loads(texts[-1])["$defs"]["chapter_menu"]["properties"]["selection"]
            self.assertEqual(prop["enum"], ["frame", "line"])
            self.assertIn("§393", prop["description"])
        self.assertEqual(texts[0], texts[1])


@unittest.skipUnless(RENDER, "needs ffmpeg with drawtext")
class TestHighlights(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-393-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def check(self, p, scale=1.0):
        m = p.menu("chapters")
        geoms = menu_mod.MenuBuilder(p, self.dir).layout(m)
        for g, b in zip(geoms, m.buttons):
            if b.thumb:
                # (the line alone: no frame round the picture, no letters)
                a = b.area
                self.assertEqual(g.shape, [("fill", (a.x, a.y, a.x + a.w, a.y + a.h))], b.id)
                t = b.thumb
                self.assertEqual((a.x, a.w), (t.x, t.w))
                self.assertGreaterEqual(a.h, round(P.LINE_H * scale))
                self.assertGreater(a.y, t.y + t.h)
        return m, geoms

    def test_dvd(self):
        for labels in (True, False):
            self.check(build(chaptered(labels=labels, selection="line"), self.dir))
        self.check(build(chaptered(n=12, chapters_per_page=12, labels=False,
                                   selection="line"), self.dir))

    def test_blu_ray(self):
        for labels in (True, False):
            p = bdmenu.hd_project(build(chaptered(labels=labels, selection="line"), self.dir),
                                  lambda path: {})
            self.assertEqual(p.disc.width, 1920)
            self.check(p, 1080 / 480)


@unittest.skipUnless(RENDER, "needs ffmpeg with drawtext")
class TestBuiltDvd(unittest.TestCase):
    """The sample disc built with its chapter menu four a page, no labels,
    the line under the selected picture."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-393-dvd-")
        rc, _, err = run_cli("init", "s", cwd=cls.tmp)
        assert rc == 0, err
        cls.path = os.path.join(cls.tmp, "s", "project.oncemore.json")
        with open(cls.path, encoding="utf-8") as f:
            data = json.load(f)
        data["titles"][0]["auto_chapter_menu"].update(labels=False, chapters_per_page=4,
                                                      selection="line")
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

    def test_highlight_only_the_lines(self):
        with open(self.work("chapters.highlight.png"), "rb") as f:
            canvas = png4.read_indexed_png(f.read())[0]
        m = self.project.menu("chapters")
        w = canvas.width
        lit = {(i % w, i // w) for i, v in enumerate(canvas.pixels) if v}
        lines = set()
        for b in pictures(m):
            x, y, lw, lh = line_of(b)
            lines |= {(xx, yy) for xx in range(x, x + lw) for yy in range(y, y + lh)}
        # (every pixel of every line is lit, and nothing round the pictures)
        self.assertLessEqual(lines, lit)
        for x, y in lit - lines:
            self.assertGreaterEqual(y, 370, (x, y))          # (BACK's frame)
        with open(self.work("chapters.buttons.json"), encoding="utf-8") as f:
            rects = {b["id"]: b["rect"] for b in json.load(f)["buttons"]}
        for b in pictures(m):
            x, y, lw, lh = line_of(b)
            r = rects[b.id]
            self.assertTrue(r[0] <= x and r[1] <= y and r[2] >= x + lw - 1
                            and r[3] >= y + lh - 1, (b.id, r))


class TestConvert(unittest.TestCase):
    def test_the_line_kept(self):
        from oncemore.convertmenu import convert
        for labels in (True, False):
            d = chaptered(labels=labels, selection="line")
            before = build(copy.deepcopy(d))
            new, _ = convert(d, "t1", "/virtual/project.oncemore.json")
            page = next(m for m in new["menus"] if m["id"] == "chapters")
            for b in page["buttons"]:
                if "thumbnail" in b:
                    self.assertEqual(b["highlight"], "drawn")
                    self.assertEqual(set(b["highlight_area"]), {"x", "y", "w", "h"})
            a = dataclasses.asdict(before.menu("chapters"))
            b = dataclasses.asdict(build(copy.deepcopy(new)).menu("chapters"))
            self.assertTrue(a.pop("generated"))
            self.assertFalse(b.pop("generated"))
            self.assertEqual(a, b, labels)


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class TestDocs(unittest.TestCase):
    def test_said(self):
        self.assertIn("## 393. ", _read("docs/DECISIONS.md"))
        for rel in ("README.md", "README.ja.md"):
            self.assertIn("`selection: \"line\"`", _read(rel), rel)
            self.assertIn("§393", _read(rel), rel)
        self.assertIn("**How the selected chapter is shown**",
                      _read("oncemore/gui/static/manual-en.md"))
        self.assertIn("**選んでいるチャプターの示し方**", _read("oncemore/gui/static/manual-ja.md"))
        js = _read("oncemore/gui/static/app.js")
        for key in ("cm_selection", "cm_sel_auto", "cm_sel_picture", "cm_sel_even", "cm_sel_fit",
                    "cm_sel_letters", "cm_sel_line", "cm_sel_needs_labels", "cm_sel_hint",
                    "cm_sel_off_hint", "cm_sel_line_hint", "cm_sel_kept"):
            self.assertEqual(js.count(f"{key}: "), 2, key)
        self.assertNotIn("cm_label_frame", js)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(unittest.TestCase):
    def setUp(self):
        from .test_gui import GuiServer
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-393-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def cm(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)["titles"][0].get("auto_chapter_menu")

    def until(self, page, test, what):
        for _ in range(150):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def open(self, p, locale):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
        page.wait_for_selector("#cm-selection")
        return browser, page, errors

    @staticmethod
    def disabled(page, sel):
        """Disabled as the browser has it (CSS :disabled): Playwright 1.56,
        CI's, does not count an <option>'s disabled attribute in is_disabled."""
        return page.eval_on_selector(sel, "e => e.matches(':disabled')")

    def test_with_labels(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "en-US")
            self.assertIn("How the selected chapter is shown", page.inner_text("#cm-settings"))
            self.assertEqual(page.input_value("#cm-selection"), "auto")
            self.assertFalse(self.disabled(page, "#cm-selection option[value=none]"))
            page.select_option("#cm-selection", "line")
            self.until(page, lambda: isinstance(self.cm(), dict)
                       and self.cm().get("selection") == "line", "selection: line not kept")
            page.wait_for_selector("#cm-selection-hint")
            self.until(page, lambda: "A line as wide as the picture"
                       in page.inner_text("#cm-selection-hint"), "the line's hint")
            page.select_option("#cm-selection", "fit")
            self.until(page, lambda: isinstance(self.cm(), dict)
                       and self.cm().get("label_frame") == "fit"
                       and "selection" not in self.cm(), "frames again: no selection key")
            page.select_option("#cm-selection", "auto")
            self.until(page, lambda: not isinstance(self.cm(), dict)
                       or "label_frame" not in self.cm(), "automatic is no key")
            self.assertEqual(errors, [])
            browser.close()

    def test_without_labels(self):
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        data["titles"][0]["auto_chapter_menu"] = {"labels": False, "label_frame": "none"}
        self.s.call("/api/project", "PUT", {"project": data})
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "ja-JP")
            # (not greyed: the picture's frame or the line, the rest saying why)
            self.assertFalse(page.is_disabled("#cm-selection"))
            self.assertEqual(page.input_value("#cm-selection"), "auto")
            # (its text: WebKit gives a list that is closed no inner text; §506)
            text = page.text_content("#cm-selection")
            self.assertIn("サムネイルを枠線で囲む", text)
            self.assertIn("（ラベルが必要）", text)
            for v in ("even", "fit", "none"):
                self.assertTrue(self.disabled(page, f"#cm-selection option[value={v}]"), v)
            self.assertFalse(self.disabled(page, "#cm-selection option[value=line]"))
            self.assertIn("ラベルがないので", page.inner_text("#cm-selection-hint"))
            self.assertTrue(page.is_visible("#cm-selection-kept"))
            page.select_option("#cm-selection", "line")
            self.until(page, lambda: self.cm().get("selection") == "line",
                       "selection: line not kept")
            # (the label's frame is kept for when the labels are back)
            self.assertEqual(self.cm().get("label_frame"), "none")
            page.select_option("#cm-selection", "auto")
            self.until(page, lambda: "selection" not in self.cm(), "the frame again: no key")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
