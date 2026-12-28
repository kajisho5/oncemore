"""Menu settings that were fixed (DECISIONS §181): the chapter menu's
thumbnail offset and length in the app, menus up to 30 minutes, a fade-out
at the end of a menu, where the chapter menu's heading and labels go and
what its page number says, its pictures' shape, and how thick the highlight
is. Nothing set: the menus and encode commands of 1.6.4."""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import bdmenu, encode, png4, pulldown, tools
from oncemore import menu as menu_mod
from oncemore import project as P
from oncemore.errors import OncemoreError, ProjectError
from oncemore.scaffold import sample_project

from .helpers import have
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

RENDER = have("ffmpeg", "ffprobe") and tools.has_drawtext()


def build(data, base="/virtual"):
    return P.build_project(data, os.path.join(base, "project.oncemore.json"), check_files=False)


def chaptered(n=8, **spec):
    data = sample_project()
    t = data["titles"][0]
    t["chapters"] = [f"00:00:{i * 4:02d}" for i in range(n)]
    t["auto_chapter_menu"] = dict({"id": "chapters", "back": "menu:main"}, **spec)
    return data


class TestLength(unittest.TestCase):
    """Up to 1800 s: a 12-minute medley as a menu's music is not cut."""

    def test_accepted(self):
        d = sample_project()
        d["menus"][0]["duration"] = 1800
        d["disc"]["theme"] = {"menu_duration": 1799.5}
        d["titles"][0]["auto_chapter_menu"]["duration"] = 1234.5
        p = build(d)
        self.assertEqual(p.menu("main").duration, 1800.0)
        self.assertEqual(p.menu("chapters").duration, 1234.5)

    def test_refused_above(self):
        # (the 1800 s is a DVD's since §317: a project takes a longer menu,
        # and a DVD build refuses it, tests/test_limits_314.py)
        for where in ("menu", "theme", "chapters"):
            d = sample_project()
            if where == "menu":
                d["menus"][0]["duration"] = 1800.5
            elif where == "theme":
                d["disc"]["theme"] = {"menu_duration": 1801}
            else:
                d["titles"][0]["auto_chapter_menu"]["duration"] = 1801
            with self.subTest(where=where):
                build(d)

    def test_music_length_not_cut_at_600(self):
        m = build(sample_project()).menu("main")
        m.audio = "medley.wav"
        self.assertEqual(menu_mod.menu_seconds(m, lambda path: {"duration": 720.0}), 720.0)
        self.assertEqual(menu_mod.menu_seconds(m, lambda path: {"duration": 4000.0}), 1800.0)
        self.assertEqual(menu_mod.menu_seconds(m, lambda path: {"duration": 4000.0}, None),
                         4000.0)      # (a Blu-ray's: §317)
        self.assertEqual(menu_mod.menu_seconds(m, lambda path: {"duration": 0.2}), 1.0)

    def test_the_menus_file_limit_said_before_the_titles(self):
        # (a DVD keeps every menu in VTS_01_0.VOB, under 1 GiB: a long motion
        # menu reaches it, and is said once encoded, not after the titles)
        from oncemore import build as build_mod
        d = tempfile.mkdtemp(prefix="oncemore-fx-")
        self.addCleanup(shutil.rmtree, d, True)
        small, big = os.path.join(d, "a.mpg"), os.path.join(d, "b.mpg")
        for path, size in ((small, 1 << 20), (big, 1 << 30)):
            with open(path, "wb") as f:
                f.truncate(size)
        p = build(sample_project())
        build_mod.menu_vob_fits(p, {"main": small}, {})
        with self.assertRaises(OncemoreError) as cm:
            build_mod.menu_vob_fits(p, {"main": small, "x": (small, big)}, {})
        self.assertIn("one file of at most", cm.exception.message)


class TestFadeOut(unittest.TestCase):
    def test_project(self):
        d = sample_project()
        self.assertEqual(build(d).menu("main").fade_out, 0.0)
        d["menus"][0]["fade_out"] = 2.5
        self.assertEqual(build(d).menu("main").fade_out, 2.5)
        d["menus"][0]["fade_out"] = "00:03"
        self.assertEqual(build(d).menu("main").fade_out, 3.0)
        for bad in (-1, "soon"):   # (10.5 is taken since §317)
            d["menus"][0]["fade_out"] = bad
            with self.subTest(bad=bad), self.assertRaises(ProjectError):
                build(d)

    def encode_dvd(self, **change):
        d = tempfile.mkdtemp(prefix="oncemore-fx-")
        self.addCleanup(shutil.rmtree, d, True)
        data = sample_project()
        data["menus"][0].update(dict({"duration": 30, "audio": "media/music.wav"}, **change))
        p = build(data, d)
        m = p.menu("main")
        mb = menu_mod.MenuBuilder(p, d)
        calls = []
        with mock.patch.object(encode, "run_ffmpeg", lambda args, *a, **k: calls.append(args)), \
                mock.patch.object(pulldown, "progressive_program_stream", lambda path: 0), \
                mock.patch.object(menu_mod.os, "replace"):
            mb.encode(m, menu_mod.MenuAssets(m.id, os.path.join(mb.work, "main.base.png"),
                                             None, None, []))
        return calls[-1][calls[-1].index("-filter_complex") + 1]

    def test_dvd_command(self):
        # nothing set: the graph of 1.6.4
        self.assertEqual(self.encode_dvd(), (
            "[0:v]scale=out_color_matrix=bt601:out_range=tv,format=yuv420p,setdar=16/9[v];"
            "[1:a:0]aresample=48000,apad[a]"))
        graph = self.encode_dvd(fade_out=4)
        self.assertIn("[0:v]fade=t=out:st=26.000:d=4.000,scale=", graph)
        self.assertIn("aresample=48000,afade=t=out:st=26.000:d=4.000,apad[a]", graph)
        graph = self.encode_dvd(fade_out=2, fade_in=1)
        self.assertIn("fade=t=in:st=0:d=1.000", graph)
        self.assertIn("afade=t=in:st=0:d=1.000,afade=t=out:st=28.000:d=2.000,apad", graph)

    def encode_bd(self, **change):
        d = tempfile.mkdtemp(prefix="oncemore-fx-")
        self.addCleanup(shutil.rmtree, d, True)
        data = sample_project()
        data["disc"]["format"] = "bluray"
        data["menus"][0].update(change)
        p = build(data, d)
        m = p.menu("main")
        calls = []
        B = menu_mod.MenuBuilder
        with mock.patch.object(encode, "run_ffmpeg", lambda args, *a, **k: calls.append(args)), \
                mock.patch.object(B, "layout", lambda self, menu: []), \
                mock.patch.object(B, "highlight_canvas", lambda self, geoms: None), \
                mock.patch.object(B, "render_base", lambda self, menu: "base.png"), \
                mock.patch.object(bdmenu, "ig_stream", lambda *a, **k: b""), \
                mock.patch.object(bdmenu, "patch_ig_stream_type", lambda path: None):
            out = bdmenu.encode_menu(p, m, d, None, None, 20_000_000)
        return out, calls[-1][calls[-1].index("-filter_complex") + 1]

    def test_blu_ray_command(self):
        out, graph = self.encode_bd()
        self.assertTrue(out["still"])                 # (a still picture, as before)
        self.assertNotIn("fade", graph)
        out, graph = self.encode_bd(duration=20, fade_out=3)
        self.assertFalse(out["still"])                # (it changes: a clip of its length)
        self.assertIn("[0:v]fade=t=out:st=17.000:d=3.000,scale=", graph)
        out, graph = self.encode_bd(duration=20, fade_out=3, audio="media/music.wav")
        self.assertIn("aresample=48000,afade=t=out:st=17.000:d=3.000,apad[a]", graph)

    def test_starts_after_the_loop_point(self):
        from oncemore import build as build_mod
        data = sample_project()
        data["menus"][0].update(duration=10, loop_point=8, fade_out=3)
        p = build(data)
        with open(build_mod.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertIn("m.fade_out and menu_seconds(m, probe, longest) - m.fade_out < m.loop_point", src)
        m = p.menu("main")
        self.assertLess(menu_mod.menu_seconds(m, None) - m.fade_out, m.loop_point)


class TestChapterMenuLayout(unittest.TestCase):
    def test_defaults_unchanged(self):
        p = build(chaptered())
        m = p.menu("chapters")
        # (x 54 until 1.6.6; lined up with the first picture inside the
        # title-safe area since §197)
        self.assertEqual((m.texts[0].text, m.texts[0].x), ("Sample Title A  (1/2)", 97))
        for b in m.buttons:
            if b.thumb:
                self.assertEqual(b.x, b.thumb.x)
                self.assertIsNone(b.thumb.mask)

    def test_page_format(self):
        p = build(chaptered(page_format=" – page {p} of {pages}"))
        self.assertEqual([m.texts[0].text for m in p.menus if m.generated],
                         ["Sample Title A – page 1 of 2", "Sample Title A – page 2 of 2"])
        p = build(chaptered(page_format=" {p:02d}"))
        self.assertEqual(p.menu("chapters_2").texts[0].text, "Sample Title A 02")
        # (one page: no number, whatever it says)
        p = build(chaptered(n=3, page_format=" {p}/{pages}"))
        self.assertEqual(p.menu("chapters").texts[0].text, "Sample Title A")
        for bad in ("{n}", "{p", "p}", "{0}", "{pages.x}", "{}"):
            with self.subTest(bad=bad), self.assertRaises(ProjectError):
                build(chaptered(page_format=bad))
        # (over 40 characters was refused here; taken since §310)
        build(chaptered(page_format=" " + "x" * 41 + " {p}"))

    def test_centred(self):
        p = build(chaptered(heading_align="center", label_align="center"))
        m = p.menu("chapters")
        disc = p.disc
        h = m.texts[0]
        w = P._label_width(h.text, h.size, disc)
        # (between the first picture's left and as far from the right: 54
        # until 1.6.6, §197)
        left = P.chapter_grid(6, disc.width, disc.height)["left"]
        self.assertAlmostEqual(h.x, left + (disc.width - 2 * left - w) / 2, delta=1)
        self.assertGreater(h.x, left)
        for b in m.buttons:
            if b.thumb:
                w = P._label_width(b.label, b.size, disc)
                self.assertAlmostEqual(b.x + w / 2, b.thumb.x + b.thumb.w / 2, delta=1)
                self.assertGreater(b.x, b.thumb.x)
        # (a heading wider than the menu is cut to it (§197), so it starts
        # at the margin, give or take what the cut leaves)
        d = chaptered(heading_align="center", title="W" * 80)
        self.assertAlmostEqual(build(d).menu("chapters").texts[0].x, left, delta=4)

    def test_mask(self):
        for mask, want in (("rounded", "rounded"), ("ellipse", "ellipse"), ("rectangle", None)):
            p = build(chaptered(thumbnail_mask=mask))
            self.assertEqual({b.thumb.mask for b in p.menu("chapters").buttons if b.thumb}, {want})
        for bad in ({"heading_align": "right"}, {"label_align": "middle"},
                    {"thumbnail_mask": "heart"}):
            with self.subTest(bad=bad), self.assertRaises(ProjectError):
                build(chaptered(**bad))


class TestHighlightWidth(unittest.TestCase):
    def test_project(self):
        d = sample_project()
        p = build(d)
        self.assertEqual({m.highlight_width for m in p.menus}, {3})
        d["disc"]["theme"] = {"highlight_width": 6}
        p = build(d)
        self.assertEqual({m.highlight_width for m in p.menus}, {6})     # (chapter menus too)
        d["menus"][0]["highlight_width"] = 2
        p = build(d)
        self.assertEqual((p.menu("main").highlight_width, p.menu("chapters").highlight_width),
                         (2, 6))
        for bad in (0, 577, 2.5):     # (13 before §310: 1 to 576 now)
            for where in ("theme", "menu"):
                d = sample_project()
                if where == "theme":
                    d["disc"]["theme"] = {"highlight_width": bad}
                else:
                    d["menus"][0]["highlight_width"] = bad
                with self.subTest(bad=bad, where=where), self.assertRaises(ProjectError):
                    build(d)

    def test_drawn_ellipse_outline(self):
        a = P.HighlightArea(10, 20, 60, 40, "ellipse", False)
        self.assertEqual(menu_mod.MenuBuilder.area_shape(a).runs,
                         menu_mod.MenuBuilder.area_shape(a, 3).runs)
        thin, thick = (sum(r[2] - r[1] for r in menu_mod.MenuBuilder.area_shape(a, w).runs)
                       for w in (1, 8))
        self.assertGreater(thick, 3 * thin)


@unittest.skipUnless(RENDER, "needs ffmpeg with drawtext")
class TestHighlightWidthDrawn(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-fx-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.data = sample_project(aspect="4:3")
        m = self.data["menus"][0]
        m.pop("background", None)
        m["texts"] = []
        m["buttons"] = m["buttons"][:1]                     # "PLAY ALL" at 120, 220

    def geoms(self, width=None, **change):
        m = self.data["menus"][0]
        m["buttons"][0].update(change)
        if width is not None:
            m["highlight_width"] = width
        p = build(self.data, self.dir)
        mb = menu_mod.MenuBuilder(p, self.dir)
        g = mb.layout(p.menus[0])
        return g[0], mb.highlight_canvas(g)

    def test_underline(self):
        g, _ = self.geoms()
        x0, _, x1, y1 = g.shape[0].bbox()
        self.assertEqual(g.shape[1], ("fill", (x0, y1 + 3, x1, y1 + 6)))      # (1.6.4)
        g, _ = self.geoms(7)
        self.assertEqual(g.shape[1], ("fill", (x0, y1 + 3, x1, y1 + 10)))

    def test_text_frame(self):
        g, c = self.geoms(highlight="frame")
        x0, y0, x1, y1 = g.shape[0][1]
        self.assertEqual([c.get(x0 + i, (y0 + y1) // 2) for i in range(5)], [1, 1, 1, 0, 0])
        g6, c = self.geoms(6, highlight="frame")
        self.assertEqual(g6.shape[0][1], (x0 - 3, y0 - 3, x1 + 3, y1 + 3))   # (a pixel clear)
        self.assertEqual([c.get(x0 - 3 + i, (y0 + y1) // 2) for i in range(8)],
                         [1, 1, 1, 1, 1, 1, 0, 0])

    def test_thumbnail_frame(self):
        thumb = {"x": 400, "y": 100, "w": 160, "h": 120}
        g, c = self.geoms(action="title:t1", thumbnail=thumb)
        self.assertIn(("frame", (396, 96, 564, 224)), g.shape)                # (1.6.4)
        self.assertEqual([c.get(x, 160) for x in range(395, 402)], [0, 1, 1, 1, 0, 0, 0])
        rect = g.rect
        g, c = self.geoms(9)
        # (thicker over the picture's edge: the frame and the area stay put)
        self.assertIn(("frame", (396, 96, 564, 224)), g.shape)
        self.assertEqual(g.rect, rect)
        self.assertEqual([c.get(x, 160) for x in range(395, 407)],
                         [0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0])
        g, c = self.geoms(1)
        self.assertIn(("frame", (398, 98, 562, 222)), g.shape)                # (a pixel clear)
        self.assertEqual([c.get(x, 160) for x in range(396, 401)], [0, 0, 1, 0, 0])

    def test_theme(self):
        self.data["disc"]["theme"] = {"highlight_width": 5}
        g, _ = self.geoms()
        x0, _, x1, y1 = g.shape[0].bbox()
        self.assertEqual(g.shape[1], ("fill", (x0, y1 + 3, x1, y1 + 8)))

    def test_blu_ray(self):
        # (the Blu-ray menu's buttons are drawn by the same layout, their lines
        # 2.25 times as thick and as far off, as its letters are as large; §532)
        self.data["menus"][0]["highlight_width"] = 8
        p = bdmenu.hd_project(build(self.data, self.dir), lambda path: {})
        self.assertEqual(p.menus[0].highlight_width, 8)
        mb = menu_mod.MenuBuilder(p, self.dir)
        g = mb.layout(p.menus[0])
        x0, _, x1, y1 = g[0].shape[0].bbox()
        self.assertEqual(g[0].shape[1], ("fill", (x0, y1 + 7, x1, y1 + 7 + 18)))


@unittest.skipUnless(RENDER, "needs ffmpeg with drawtext")
class TestChapterMenuDrawn(unittest.TestCase):
    def test_centred_label_drawn(self):
        d = tempfile.mkdtemp(prefix="oncemore-fx-")
        self.addCleanup(shutil.rmtree, d, True)
        p = build(chaptered(n=3, label_align="center", thumbnail_mask="ellipse"), d)
        m = p.menu("chapters")
        mb = menu_mod.MenuBuilder(p, d)
        geoms = mb.layout(m)
        b = m.buttons[0]
        letters = mb.measure(m.id, b).bbox()
        middle = (letters[0] + letters[2]) / 2
        self.assertAlmostEqual(middle, b.thumb.x + b.thumb.w / 2, delta=4)
        self.assertEqual(len(geoms), len(m.buttons))
        self.assertEqual(b.thumb.mask, "ellipse")


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAppFields(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-fx-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def open(self, p, view, locale="en-US"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def until(self, page, get, want, what):
        for _ in range(100):
            if get(self.project()) == want:
                return
            page.wait_for_timeout(100)
        raise AssertionError(f"{what}: {get(self.project())!r}, not {want!r}")

    def set(self, page, sel, value, select=False):
        if select:
            page.select_option(sel, value)
        else:
            page.fill(sel, value)
            page.press(sel, "Tab")

    def test_chapter_menu_fields(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("[data-cmf=thumbnail_offset]")
            self.assertEqual(page.get_attribute("[data-cmf=thumbnail_offset]", "placeholder"), "1")
            cm = lambda d: d["titles"][0]["auto_chapter_menu"]
            for sel, value, key, want, select in (
                    ("[data-cmf=thumbnail_offset]", "45.5", "thumbnail_offset", 45.5, False),
                    ("[data-cmf=thumbnail_offset]", "500", "thumbnail_offset", 500, False),  # (no ceiling; §310)
                    ("[data-cmf=duration]", "1234.5", "duration", 1234.5, False),
                    ("[data-cmf=duration]", "9999", "duration", 1800, False),
                    ("[data-cms=heading_align]", "center", "heading_align", "center", True),
                    ("[data-cms=label_align]", "center", "label_align", "center", True),
                    ("[data-cms=thumbnail_mask]", "rounded", "thumbnail_mask", "rounded", True),
                    ("[data-cmp=page_format]", " - {p} of {pages}", "page_format",
                     " - {p} of {pages}", False),
                    ("[data-cms=heading_align]", "left", "heading_align", None, True),
                    ("[data-cmf=thumbnail_offset]", "", "thumbnail_offset", None, False)):
                self.set(page, sel, value, select)
                self.until(page, lambda d, key=key: cm(d).get(key), want, f"{key} {value}")
            # (a page number with another {...} is not written)
            self.set(page, "[data-cmp=page_format]", "{n}")
            page.wait_for_timeout(500)
            self.assertEqual(cm(self.project())["page_format"], " - {p} of {pages}")
            self.assertEqual(page.input_value("[data-cmp=page_format]"), " - {p} of {pages}")
            build(self.project(), self.dir)                 # (still a valid project)
            self.assertEqual(errors, [])
            browser.close()

    def test_menu_and_theme_fields(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]", "ja-JP")
            page.wait_for_selector("#inspector [data-k=fade_out]")
            main = lambda d: d["menus"][0]
            self.assertEqual(page.get_attribute("#inspector [data-k=duration]", "step"), "0.1")
            for key, value, want in (("duration", "1500.5", 1500.5), ("duration", "5000", 1800),
                                     ("fade_out", "2.5", 2.5), ("fade_out", "50", 50),
                                     ("fade_out", "0", None), ("highlight_width", "20", 20), ("highlight_width", "1000", 576),
                                     ("highlight_width", "5", 5)):
                self.set(page, f"#inspector [data-k={key}], #inspector [data-cs-w={key}]", value)
                self.until(page, lambda d, key=key: main(d).get(key), want, f"{key} {value}")
            page.click(".nav-item[data-view=disc]")
            page.wait_for_selector("#inspector [data-k='theme.highlight_width']")
            for value, want in (("0", 1), ("7", 7), ("", None)):
                self.set(page, "#inspector [data-k='theme.highlight_width']", value)
                self.until(page, lambda d: (d["disc"].get("theme") or {}).get("highlight_width"),
                           want, f"theme {value}")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
