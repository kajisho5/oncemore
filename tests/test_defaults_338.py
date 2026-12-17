"""§338: defaults for what was set item by item, and items for what was
set once (issues #232-#252, the "asymmetric" ones).

The project side: the disc's sound (disc.audio), the disc's chapter-menu
look (disc.chapter_menu), the theme's and a menu's highlight style, a
title's own web quality, a slide's own pan and zoom, and a subtitle
track's own look. A project that sets none of them loads as before."""
import copy
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import build, project as P, slideshow, subtitles, web
from oncemore.errors import ProjectError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BASE = {
    "version": 1,
    "disc": {"label": "D", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
    "titles": [
        {"id": "t1", "source": "media/a.mp4", "chapters": [0, 10, 20, 30, 40, 50, 60, 70],
         "auto_chapter_menu": True},
        {"id": "t2", "source": "media/b.mp4", "chapters": [0, 10, 20],
         "auto_chapter_menu": {"chapters_per_page": 2, "label_size": 18},
         "audio": {"codec": "ac3"}},
        {"id": "t3", "source": "media/c.mp4", "chapters": [0], "audio": {"passthrough": True}},
        {"id": "t4", "source": "media/d.mp4", "chapters": [0], "audio": {"channels": 6}},
        {"id": "t5", "source": "media/e.mp4", "chapters": [0], "audio": {"loudness": None}},
    ],
    "menus": [{"id": "main", "buttons": [
        {"id": "a", "label": "A", "x": 100, "y": 100, "action": "title:t1"},
        {"id": "b", "label": "B", "x": 100, "y": 160, "action": "title:t2", "highlight": "frame"},
        {"id": "c", "image": "media/pic.png", "x": 100, "y": 220, "action": "title:t3"}]}],
}


def load(change=None):
    data = copy.deepcopy(BASE)
    if change:
        change(data)
    d = tempfile.mkdtemp(prefix="oncemore-338-")
    try:
        return P.build_project(data, os.path.join(d, "project.oncemore.json"), check_files=False)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def title(p, tid):
    return next(t for t in p.titles if t.id == tid)


class TestDiscAudio(unittest.TestCase):          # #240
    def test_nothing_set_as_before(self):
        p = load()
        self.assertEqual([t.audio_codec for t in p.titles], ["ac3"] * 5)
        self.assertEqual([t.loudness for t in p.titles], [None] * 5)

    def test_codec_and_loudness_for_titles_that_say_nothing(self):
        p = load(lambda d: d["disc"].__setitem__("audio", {"codec": "lpcm", "loudness": -23}))
        self.assertEqual(title(p, "t1").audio_codec, "lpcm")
        self.assertEqual(title(p, "t1").loudness, -23.0)
        self.assertEqual(title(p, "t2").audio_codec, "ac3")         # its own codec
        self.assertEqual(title(p, "t2").loudness, -23.0)
        self.assertEqual(title(p, "t3").audio_codec, "ac3")         # copied: neither
        self.assertTrue(title(p, "t3").audio_passthrough)
        self.assertIsNone(title(p, "t3").loudness)
        self.assertEqual(title(p, "t4").audio_codec, "ac3")         # 5.1 stays AC-3
        self.assertEqual(title(p, "t4").audio_channels, 6)
        self.assertIsNone(title(p, "t5").loudness)                  # null: as recorded

    def test_schema(self):
        with self.assertRaises(ProjectError):
            load(lambda d: d["disc"].__setitem__("audio", {"codec": "dts"}))
        # (-70 to -5 LUFS, as a title's loudness, §316)
        for bad in (-4, -71):
            with self.assertRaises(ProjectError):
                load(lambda d, bad=bad: d["disc"].__setitem__("audio", {"loudness": bad}))
        for good in (-5, -70):
            p = load(lambda d, good=good: d["disc"].__setitem__("audio", {"loudness": good}))
            self.assertEqual(title(p, "t1").loudness, good)


class TestDiscChapterMenu(unittest.TestCase):    # #235
    def ids(self, p):
        return [m.id for m in p.menus if m.generated]

    def test_disc_look_where_the_title_says_nothing(self):
        before = load()
        self.assertEqual(self.ids(before), ["chapters_t1", "chapters_t1_2", "chapters_t2",
                                            "chapters_t2_2"])
        p = load(lambda d: d["disc"].__setitem__("chapter_menu", {"chapters_per_page": 4,
                                                                  "label_size": 16}))
        # t1: 8 chapters, 4 a page; t2 keeps its own 2 a page and size 18
        self.assertEqual(self.ids(p), ["chapters_t1", "chapters_t1_2", "chapters_t2",
                                       "chapters_t2_2"])
        sizes = {m.id: {b.size for b in m.buttons if b.thumb and b.label} for m in p.menus
                 if m.generated}
        self.assertEqual(sizes["chapters_t1"], {16})
        self.assertEqual(sizes["chapters_t2"], {18})
        self.assertEqual(sum(1 for b in p.menu("chapters_t1").buttons if b.thumb), 4)
        p = load(lambda d: d["disc"].__setitem__("chapter_menu", {"chapters_per_page": 8}))
        self.assertEqual(self.ids(p), ["chapters_t1", "chapters_t2", "chapters_t2_2"])

    def test_a_titles_own_keys_refused(self):
        for k, v in (("id", "x"), ("back", "menu:main"), ("thumbnail_offset", 2)):
            with self.subTest(k=k), self.assertRaises(ProjectError) as e:
                load(lambda d: d["disc"].__setitem__("chapter_menu", {k: v}))
            self.assertIn(f"disc.chapter_menu.{k}", str(e.exception.issues))


class TestHighlightStyle(unittest.TestCase):      # #244
    def styles(self, p):
        return [b.highlight for b in p.menu("main").buttons]

    def test_default(self):
        self.assertEqual(self.styles(load()), ["underline", "frame", "frame"])

    def test_theme_then_menu(self):
        p = load(lambda d: d["disc"].__setitem__("theme", {"highlight_style": "shape"}))
        self.assertEqual(self.styles(p), ["shape", "frame", "shape"])
        p = load(lambda d: d["disc"].__setitem__("theme", {"highlight_style": "underline"}))
        self.assertEqual(self.styles(p), ["underline", "frame", "frame"])   # (a picture: frame)

        def both(d):
            d["disc"]["theme"] = {"highlight_style": "shape"}
            d["menus"][0]["highlight_style"] = "frame"
        self.assertEqual(self.styles(load(both)), ["frame", "frame", "frame"])


class TestTitleWebQuality(unittest.TestCase):    # #252
    def test_loaded(self):
        self.assertIsNone(title(load(), "t1").web_quality)
        p = load(lambda d: d["titles"][0].__setitem__("web_quality", 17))
        self.assertEqual(title(p, "t1").web_quality, 17)
        # (1 to 51, as disc.web.quality, §315)
        for good in (1, 30, 51):
            p = load(lambda d, good=good: d["titles"][0].__setitem__("web_quality", good))
            self.assertEqual(title(p, "t1").web_quality, good)
        for bad in (0, 52):
            with self.assertRaises(ProjectError):
                load(lambda d, bad=bad: d["titles"][0].__setitem__("web_quality", bad))

    def test_crf_used(self):
        p = load(lambda d: d["titles"][0].__setitem__("web_quality", 17))
        seen = []
        info = {"duration": 5.0, "height": 480, "width": 720, "has_audio": True,
                "audio": [{"codec": "aac", "rate": 48000, "channels": 2}], "fps": 29.97}
        with mock.patch.object(web.encode, "run_ffmpeg", lambda args, *a, **k: seen.append(args)):
            for tid in ("t1", "t2"):
                web.encode_title(title(p, tid), info, p.disc, "/tmp/x.mp4", "/tmp",
                                 probes={title(p, tid).source: info})
        crf = [a[a.index("-crf") + 1] for a in seen]
        self.assertEqual(crf, ["17", "21"])


class TestSlidePanZoom(unittest.TestCase):        # #247
    def graph(self, show):
        disc = P.Disc("D", "NTSC", "16:9", "DVD5", "menu:main")
        return slideshow.graph(show, disc)[1]

    def test_own_over_the_slideshows(self):
        s = lambda pz=None: slideshow.Slide("/p.png", 3.0, pan_zoom=pz)  # noqa: E731
        plain = self.graph(slideshow.Slideshow([s(), s()], transition="none", pan_zoom=False))
        self.assertNotIn("zoompan", plain)
        g = self.graph(slideshow.Slideshow([s(), s(True)], transition="none", pan_zoom=False))
        self.assertEqual(g.count("zoompan"), 1)
        self.assertIn("[1:v]", g.split("zoompan")[0].rsplit(";", 1)[-1])
        g = self.graph(slideshow.Slideshow([s(False), s()], transition="none",
                                           pan_zoom={"amount": 0.2}))
        self.assertEqual(g.count("zoompan"), 1)
        # (an own direction keeps the slideshow's amount)
        show = slideshow.Slideshow([s({"direction": "out"})], pan_zoom={"amount": 0.2})
        self.assertEqual(show.pan_zoom_of(0), {"amount": 0.2, "direction": "out"})
        self.assertTrue(show.zoom(0, 90).startswith("1.20-"))

    def test_loaded_and_keyed(self):
        def ss(d):
            d["titles"][0] = {"id": "t1", "slideshow": {"slides": [
                {"image": "media/p.png"}, {"image": "media/q.png", "pan_zoom": {"direction": "in"}}]}}
        p = load(ss)
        show = title(p, "t1").slideshow
        self.assertEqual([x.pan_zoom for x in show.slides], [None, {"direction": "in"}])
        disc = p.disc
        before = slideshow.output_path("/tmp", show, disc)
        show.slides[1].pan_zoom = None
        self.assertNotEqual(before, slideshow.output_path("/tmp", show, disc))
        with self.assertRaises(ProjectError):
            load(lambda d: (ss(d), d["titles"][0]["slideshow"]["slides"][0].__setitem__(
                "pan_zoom", {"direction": "up"})))
        # (a picture's own amount takes what the slideshow's takes, §317)
        for amount in (0.001, 9):
            p = load(lambda d, a=amount: (ss(d), d["titles"][0]["slideshow"]["slides"][0].__setitem__(
                "pan_zoom", {"amount": a})))
            self.assertEqual(title(p, "t1").slideshow.slides[0].pan_zoom, {"amount": amount})
        for amount in (0.0005, 9.5):
            with self.assertRaises(ProjectError):
                load(lambda d, a=amount: (ss(d), d["titles"][0]["slideshow"]["slides"][0].__setitem__(
                    "pan_zoom", {"amount": a})))


class TestSubtitleTrackStyle(unittest.TestCase):  # #234
    def project(self):
        def subs(d):
            d["titles"][0]["subtitles"] = [{"file": "media/a.srt"},
                                           {"file": "media/b.srt", "style": {"size": 60, "align": "left"}}]
        return load(subs)

    def test_merged_over_the_discs(self):
        p = self.project()
        a, b = title(p, "t1").subtitles
        self.assertIsNone(a.style)
        self.assertEqual(build.track_style(p, a), p.disc.subtitle_style)
        st = build.track_style(p, b)
        self.assertEqual((st["size"], st["align"], st["margin"]), (60, "left", p.disc.subtitle_style["margin"]))
        self.assertEqual(build.track_style(p, b, 2.25)["size"], 135)
        with self.assertRaises(ProjectError):
            load(lambda d: d["titles"][0].__setitem__("subtitles", [{"file": "media/a.srt", "style": {"font": "x.ttf"}}]))

    def test_ranges_as_the_discs(self):
        # (a track's look takes what disc.subtitle_style takes, §314: a size
        # 2 to 576, an outline to 576, a margin under the frame's height, a
        # line spacing from 0.01)
        def one(style):
            return lambda d: d["titles"][0].__setitem__("subtitles", [{"file": "media/a.srt", "style": style}])
        for good in ({"size": 2}, {"size": 576}, {"outline_width": 576}, {"margin": 479},
                     {"line_spacing": 0.05}, {"line_spacing": 10}):
            self.assertEqual(title(load(one(good)), "t1").subtitles[0].style, good)
        for bad in ({"size": 1}, {"size": 577}, {"outline_width": 577}, {"margin": 576},
                    {"line_spacing": 0}):
            with self.assertRaises(ProjectError):
                load(one(bad))
        # (a margin of the frame's height puts the lines off the picture)
        with self.assertRaises(ProjectError) as cm:
            load(one({"margin": 480}))
        self.assertIn("subtitle_margin", [i.get("code") for i in cm.exception.issues])

    def test_fit_per_track(self):
        p = self.project()
        cue = subtitles.Cue(1.0, 2.0, ["line"] * 6)      # (too tall at 60, not at 30)
        out = build.subtitle_fit(p, {("t1", 0): [cue], ("t1", 1): [cue]}, None, False)
        self.assertEqual(len(out), 1, out)
        self.assertIn("titles[0].subtitles[1]", out[0])
        self.assertIn("size 60", out[0])


class TestSchemaCopies(unittest.TestCase):
    def test_identical(self):
        with open(os.path.join(ROOT, "schema", "project.schema.json"), encoding="utf-8") as a, \
                open(os.path.join(ROOT, "oncemore", "project.schema.json"), encoding="utf-8") as b:
            self.assertEqual(a.read(), b.read())


if __name__ == "__main__":
    unittest.main()
