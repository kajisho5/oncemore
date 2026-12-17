"""Limits that no format set, freed (DECISIONS §314-§317): the subtitles'
look, the picture quality, the burn speed, the sound, the app's own
settings, fades and lengths, contrast, and Blu-ray menus past 1800 s. Each
value is taken up to what the format, ffmpeg or the picture can do, and
refused past it."""

import copy
import json
import os
import shutil
import tempfile
import unittest

from oncemore import burn, menu, scenes, settings, silencechapters, subtitles, tools
from oncemore import build as B
from oncemore import schemalite
from oncemore.errors import OncemoreError, ProjectError
from oncemore.project import build_project
from oncemore.scaffold import sample_project

from .helpers import ROOT, have, json_lines, run_cli
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright  # noqa: F401
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

FFMPEG = have("ffmpeg", "ffprobe") and tools.has_drawtext()


def project(d):
    return build_project(d, "/virtual/project.oncemore.json", check_files=False)


def refused(test, d, code=None):
    with test.assertRaises(ProjectError) as cm:
        project(d)
    if code:
        test.assertIn(code, [i.get("code") for i in cm.exception.issues], cm.exception.issues)
    return cm.exception.issues


def request_schema():
    with open(os.path.join(ROOT, "oncemore", "build-request.schema.json"), encoding="utf-8") as f:
        return json.load(f)


class TestSubtitleStyle(unittest.TestCase):
    """§314"""

    def style(self, **kw):
        d = sample_project()
        d["disc"]["subtitle_style"] = kw
        return d

    def test_taken(self):
        for kw in ({"size": 2}, {"size": 576}, {"outline_width": 40}, {"outline_width": 576},
                   {"margin": 479}, {"line_spacing": 0.05}, {"line_spacing": 10}):
            self.assertEqual(project(self.style(**kw)).disc.subtitle_style[next(iter(kw))],
                             next(iter(kw.values())), kw)

    def test_refused(self):
        for kw in ({"size": 1}, {"size": 577}, {"outline_width": 577}, {"margin": 576},
                   {"line_spacing": 0}):
            refused(self, self.style(**kw))
        # (on NTSC a margin of 480 puts the lines off the picture)
        refused(self, self.style(margin=480), "subtitle_margin")
        d = self.style(margin=480)
        d["disc"]["standard"] = "PAL"
        self.assertEqual(project(d).disc.subtitle_style["margin"], 480)

    @unittest.skipUnless(FFMPEG and os.path.exists("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
                         "needs ffmpeg with drawtext and DejaVu Sans")
    def test_size_2_draws(self):
        from oncemore.menu import display_width
        p = project(self.style(size=2))
        work = tempfile.mkdtemp(prefix="oncemore-314-")
        self.addCleanup(shutil.rmtree, work, True)
        shutil.copy("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", os.path.join(work, "S.ttf"))
        r = subtitles.SubtitleRenderer(p.disc, work, "S.ttf", display_width(p.disc),
                                       p.disc.subtitle_style)
        canvas, x, y = r.render(subtitles.Cue(start=1.0, end=2.0, lines=["Agy"]), "c")
        self.assertIsNotNone(canvas)


class TestQualityAndSpeed(unittest.TestCase):
    """§315"""

    def test_quality(self):
        for key in ("bluray", "web"):
            for q in (1, 51):
                d = sample_project()
                d["disc"][key] = {"quality": q}
                p = project(d)
                self.assertEqual(getattr(p.disc, f"{key}_quality"), q)
            for q in (0, 52):
                d = sample_project()
                d["disc"][key] = {"quality": q}
                refused(self, d)

    def test_burn_speed(self):
        self.assertEqual(burn.check_speed(24), 24)
        self.assertEqual(burn.check_speed("48x"), 48)
        for bad in (0, -1, "fast"):
            with self.assertRaises(OncemoreError):
                burn.check_speed(bad)
        d = sample_project()
        d["disc"]["burn_speed"] = 24
        self.assertEqual(project(d).disc.burn_speed, 24)
        d["disc"]["burn_speed"] = 0
        refused(self, d)


class TestSound(unittest.TestCase):
    """§316"""

    def test_ranges(self):
        for audio in ({"loudness": -70}, {"loudness": -5}, {"gain_db": 144}, {"gain_db": -144},
                      {"delay_ms": 100000}, {"delay_ms": -100000}):
            d = sample_project()
            d["titles"][0]["audio"].update(audio)
            project(d)
        for audio in ({"loudness": -71}, {"loudness": -4}, {"gain_db": 145}):
            d = sample_project()
            d["titles"][0]["audio"].update(audio)
            refused(self, d)
        d = sample_project()
        d["titles"][0]["audio_tracks"] = [{"stream": 40}]
        self.assertEqual(project(d).titles[0].audio_tracks[0].stream, 40)

    def test_delay_out_of_the_title_is_said(self):
        p = project(dict(sample_project()))
        t = p.titles[0]
        t.audio_delay = 70000
        probe = lambda path: {"audio_streams": 1, "duration": 60.0}   # noqa: E731
        codes = {}
        out = B._sound_notes(t, "titles[0]", probe, codes, 60.0)
        self.assertEqual([codes[w]["code"] for w in out], ["sound_shifted_out"])
        t.audio_delay = 500
        self.assertEqual(B._sound_notes(t, "titles[0]", probe, {}, 60.0), [])


class TestAppSettingsAndTools(unittest.TestCase):
    """§316: the app's own settings and the chapter tools."""

    def setUp(self):
        self.config = tempfile.mkdtemp(prefix="oncemore-316-")
        self.addCleanup(shutil.rmtree, self.config, True)
        was = os.environ.get("ONCEMORE_CONFIG")
        os.environ["ONCEMORE_CONFIG"] = self.config
        self.addCleanup(lambda: os.environ.__setitem__("ONCEMORE_CONFIG", was) if was
                        else os.environ.pop("ONCEMORE_CONFIG", None))
        for k in ("ONCEMORE_THREADS", "ONCEMORE_CACHE_LIMIT"):
            if k in os.environ:
                self.addCleanup(os.environ.__setitem__, k, os.environ.pop(k))

    def test_threads_and_cache(self):
        settings.set_encoder_threads(200)
        self.assertEqual(settings.encoder_threads(), 200)
        settings.set_cache_limit(250000)
        self.assertEqual(settings.cache_limit_gb(), 250000)
        for bad in (float("inf"), -1, 0.5):
            with self.assertRaises(ValueError):
                settings.set_cache_limit(bad)
        with self.assertRaises(ValueError):
            settings.set_encoder_threads(-1)

    def test_tools(self):
        self.assertEqual(scenes.settings("medium", None, 600)[1], 600)
        with self.assertRaises(OncemoreError):
            scenes.settings("medium", None, 0.5)
        self.assertEqual(silencechapters.check_edge(2000), 2000)
        with self.assertRaises(OncemoreError):
            silencechapters.check_edge(-1)
        self.assertEqual(silencechapters.menu_options({"heading_size": 2})["heading_size"], 2)
        for bad in (1, 49):
            with self.assertRaises(OncemoreError):
                silencechapters.menu_options({"heading_size": bad})

    def test_copies(self):
        from oncemore import cli
        self.assertEqual(cli._copies_arg("1500"), 1500)

    def test_request_label_as_a_project(self):
        req = {"schema": "oncemore/build-request@1", "label": "A" * 40,
               "titles": [{"source": "a.mp4"}]}
        self.assertEqual([m for _, m in schemalite.validate(req, request_schema())
                          if "label" in _], [])


class TestFadesAndLengths(unittest.TestCase):
    """§317"""

    def test_clips_and_menus(self):
        d = sample_project()
        t = d["titles"][1]
        t.pop("source")
        t["clips"] = [{"source": "media/sample_b.mp4", "transition": "fade",
                       "transition_duration": 6}, {"source": "media/still.png",
                                                   "duration": 7200}]
        d["menus"][0].update(fade_in=20, fade_out=15, duration=60)
        p = project(d)
        self.assertEqual(p.titles[1].clips[0].transition_duration, 6)
        self.assertEqual(p.titles[1].clips[1].hold, 7200)
        self.assertEqual((p.menus[0].fade_in, p.menus[0].fade_out), (20, 15))

    def slideshow(self, **kw):
        d = sample_project()
        d["titles"][1] = {"id": "t2", "name": "S", "slideshow": dict(
            {"slides": [{"image": "a.jpg", "duration": 900}, {"image": "b.jpg", "duration": 900}]},
            **kw)}
        return d

    def test_slideshow(self):
        p = project(self.slideshow(transition_duration=8, pan_zoom={"amount": 9}, audio_fade=30,
                                   audio=[f"m{i}.m4a" for i in range(150)]))
        show = p.titles[1].slideshow
        self.assertEqual((show.transition_duration, show.pan_zoom["amount"], show.audio_fade),
                         (8, 9, 30))
        self.assertEqual(len(show.music), 150)
        project(self.slideshow(advance="manual", transition="none", manual_seconds=20))
        refused(self, self.slideshow(pan_zoom={"amount": 9.5}))
        refused(self, self.slideshow(transition_duration=900))    # (every slide longer)

    def test_contrast(self):
        for c in (-2, 1000):
            d = sample_project()
            d["menus"][0]["background_adjust"] = {"contrast": c}
            self.assertEqual(project(d).menus[0].background_adjust.contrast, c)
        d["menus"][0]["background_adjust"] = {"contrast": 1001}
        refused(self, d)
        d["menus"][0]["background_adjust"] = {"contrast": -2}
        self.assertIn("contrast=-2.000",
                      menu.adjust_filter(project(d).menus[0].background_adjust))

    def test_menu_length_taken_from_music(self):
        m = project(sample_project()).menus[0]
        m.duration, m.audio = None, "x.m4a"
        probe = lambda path: {"duration": 4000.0}   # noqa: E731
        self.assertEqual(menu.menu_seconds(m, probe), 1800.0)
        self.assertEqual(menu.menu_seconds(m, probe, None), 4000.0)

    def test_menu_over_1800_in_the_project(self):
        d = sample_project()
        d["menus"][0]["duration"] = 3000
        d["disc"].setdefault("theme", {})["menu_duration"] = 2400
        d["titles"][0]["auto_chapter_menu"]["duration"] = 2500
        p = project(d)
        self.assertEqual(p.menus[0].duration, 3000)


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestMenuLengthBuild(unittest.TestCase):
    """§317: a menu over 1800 s is refused for a DVD, taken for a Blu-ray."""

    def test_validate(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-317-")
        self.addCleanup(shutil.rmtree, tmp, True)
        rc, _, err = run_cli("init", "s", cwd=tmp)
        self.assertEqual(rc, 0, err)
        path = os.path.join(tmp, "s", "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d["menus"][0]["duration"] = 2000
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        rc, out, _ = run_cli("--json", "validate", os.path.join(tmp, "s"))
        self.assertNotEqual(rc, 0)
        self.assertIn("dvd_menu_too_long", out)
        rc, out, _ = run_cli("--json", "validate", os.path.join(tmp, "s"), "--format", "bluray")
        self.assertNotIn("dvd_menu_too_long", out)
        self.assertEqual(rc, 0, out[-2000:])


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAppFields(unittest.TestCase):
    """The app takes what the schema takes, and says its ranges."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-314-gui-")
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
            if test(self.project()):
                return
            page.wait_for_timeout(100)
        raise AssertionError(f"{what}: {json.dumps(self.project())[:1500]}")

    def fill(self, page, sel, value):
        page.fill(sel, value)
        page.press(sel, "Tab")

    def test_fields(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=disc]", timeout=120000)
            size = "#inspector [data-k='subtitle_style.size']"
            page.locator(size).wait_for()
            self.assertIn("2 to 576", page.inner_text("#inspector"))
            self.fill(page, size, "2")
            self.until(page, lambda d: d["disc"].get("subtitle_style", {}).get("size") == 2, "size")
            self.fill(page, size, "900")     # (the hint's end)
            self.until(page, lambda d: d["disc"]["subtitle_style"]["size"] == 576, "size 576")
            self.fill(page, "#inspector [data-k='subtitle_style.margin']", "1000")
            self.until(page, lambda d: d["disc"]["subtitle_style"].get("margin") == 479, "margin")
            self.fill(page, "#inspector [data-k='subtitle_style.line_spacing']", "0.5")
            self.until(page, lambda d: d["disc"]["subtitle_style"].get("line_spacing") == 0.5,
                       "pitch")
            page.select_option("#inspector [data-k=video_bitrate]", "1M")
            self.until(page, lambda d: d["disc"].get("video_bitrate") == "1M", "1M")
            page.select_option("#inspector [data-k=burn_speed]", "24")
            self.until(page, lambda d: d["disc"].get("burn_speed") == 24, "speed")
            page.select_option("#inspector [data-k=format]", "bluray")
            q = "#inspector [data-k='bluray.quality']"
            page.locator(q).wait_for()
            self.fill(page, q, "40")
            self.until(page, lambda d: d["disc"].get("bluray", {}).get("quality") == 40, "quality")
            # a Blu-ray menu longer than 1800 s
            page.click(".nav-item[data-view=menu][data-id=main]")
            dur = "#inspector [data-k=duration]"
            page.locator(dur).wait_for()
            self.fill(page, dur, "3000")
            self.until(page, lambda d: d["menus"][0].get("duration") == 3000, "menu 3000")
            self.fill(page, "#inspector [data-k=fade_in]", "20")
            self.until(page, lambda d: d["menus"][0].get("fade_in") == 20, "fade in")
            # the title's sound
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.locator("#ti-loud-n").wait_for()
            self.fill(page, "#ti-loud-n", "-40")
            self.until(page, lambda d: d["titles"][0]["audio"].get("loudness") == -40, "loud")
            self.fill(page, "#ti-gain", "30")
            self.until(page, lambda d: d["titles"][0]["audio"].get("gain_db") == 30, "gain")
            self.fill(page, "#ti-loud-n", "")
            self.until(page, lambda d: "loudness" not in d["titles"][0]["audio"], "loud off")
            self.assertTrue(self.s.app.check(self.project())["valid"], self.s.app.check(self.project()))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
