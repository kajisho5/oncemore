"""Settings that were fixed (DECISIONS §183): the subtitles' own font, line
pitch and alignment; a slideshow's music up to 99 files; the app's DVD
video bitrate menus from 2 Mbit/s. A project that sets none of them renders
the same subtitle bitmaps as 1.6.4."""

import glob
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import build as B
from oncemore import slideshow, subtitles
from oncemore.errors import OncemoreError, ProjectError
from oncemore.menu import display_width
from oncemore.project import build_project
from oncemore.scaffold import sample_project
from oncemore.subtitles import Cue

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def _font(name):
    found = glob.glob(f"/usr/share/fonts/**/{name}", recursive=True)
    return found[0] if found else None


SANS, SERIF = _font("DejaVuSans.ttf"), _font("DejaVuSerif.ttf")


def _project(data):
    return build_project(data, "/virtual/project.oncemore.json", check_files=False)


def _rgba_box(rgba, W, H):
    """(left, top, right, bottom) of the drawn pixels."""
    xs, ys = [], []
    for y in range(H):
        row = rgba[y * W * 4:(y + 1) * W * 4]
        for x in range(W):
            if row[x * 4 + 3]:
                xs.append(x)
                ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


@unittest.skipUnless(SANS and SERIF, "needs DejaVu Sans and Serif")
class TestRenderer(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="oncemore-subsfx-")
        self.addCleanup(shutil.rmtree, self.work, True)
        self.disc = _project(sample_project()).disc
        self.cue = Cue(0.0, 2.0, ["Ag first line", "second"])

    def renderer(self, font=SANS, **style):
        st = dict(self.disc.subtitle_style)
        st.update(style)
        name = B.link_font(font, self.work)
        return subtitles.SubtitleRenderer(self.disc, self.work, name,
                                          display_width(self.disc), st)

    def render(self, **kw):
        return self.renderer(**kw).render_rgba(self.cue, "c")

    def test_default_filter_is_1_6_4(self):
        """The filter a default style draws with, as 1.6.4 wrote it (NTSC:
        30 px, pitch int(30 * 1.25) = 37, 36 from the bottom, centred)."""
        old = ("drawtext=fontfile=font.ttf:textfile=c.l0.txt:expansion=none:fontsize=30:"
               "fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=370,"
               "drawtext=fontfile=font.ttf:textfile=c.l1.txt:expansion=none:fontsize=30:"
               "fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=407,"
               "scale=720:480:flags=lanczos,format=rgba")
        self.assertEqual(self.renderer()._filter(self.cue, "c"), old)
        # top too: the margin from the top
        self.assertIn("y=36,", self.renderer()._filter(self.cue, "c", "top"))

    def test_default_bitmap_unchanged(self):
        """Byte for byte: the default style's bitmap is the one 1.6.4's
        filter draws, and setting the defaults explicitly changes nothing."""
        r = self.renderer()
        mine = r.render_rgba(self.cue, "c")
        cmd = [r.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
               f"color=c=black@0.0:s={r.dw}x480:r=1:d=1,format=rgba",
               "-vf", ("drawtext=fontfile=font.ttf:textfile=c.l0.txt:expansion=none:fontsize=30:"
                       "fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=370,"
                       "drawtext=fontfile=font.ttf:textfile=c.l1.txt:expansion=none:fontsize=30:"
                       "fontcolor=white:borderw=3:bordercolor=black:x=(w-text_w)/2:y=407,"
                       "scale=720:480:flags=lanczos,format=rgba"),
               "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "pipe:1"]
        ref = subprocess.run(cmd, cwd=self.work, capture_output=True, check=True).stdout
        self.assertEqual(hashlib.sha256(mine).hexdigest(),
                         hashlib.sha256(ref[:720 * 480 * 4]).hexdigest())
        same = self.render(line_spacing=1.25, align="center")
        self.assertEqual(mine, same)

    def test_font_used(self):
        self.assertNotEqual(self.render(font=SANS), self.render(font=SERIF))

    def test_line_pitch(self):
        f = self.renderer(line_spacing=2.0)._filter(self.cue, "c")
        # the last line where the default pitch puts it, 480 - 36 - 37
        # (§197; 480 - 36 - 60 until 1.6.6), the first one pitch (60) higher
        self.assertIn(":y=347,", f)
        self.assertIn(":y=407,", f)
        f = self.renderer(line_spacing=2.0)._filter(self.cue, "c", "top")
        self.assertIn(":y=36,", f)
        self.assertIn(":y=96,", f)
        # drawn: the two lines further apart than with the default pitch
        _, top_wide, _, _ = _rgba_box(self.render(line_spacing=2.0), 720, 480)
        _, top_default, _, _ = _rgba_box(self.render(), 720, 480)
        self.assertLess(top_wide, top_default - 15)

    def test_alignment(self):
        self.assertIn(":x=36:", self.renderer(align="left")._filter(self.cue, "c"))
        self.assertIn(":x=w-text_w-36:", self.renderer(align="right")._filter(self.cue, "c"))
        left = _rgba_box(self.render(align="left"), 720, 480)
        mid = _rgba_box(self.render(), 720, 480)
        right = _rgba_box(self.render(align="right"), 720, 480)
        self.assertLess(left[0], 40)                 # near the left edge (margin, scaled)
        self.assertGreater(right[2], 720 - 40)       # near the right edge
        self.assertLess(left[0], mid[0])
        self.assertGreater(right[2], mid[2])


class TestSchemaAndProject(unittest.TestCase):
    def test_style_values_kept(self):
        d = sample_project()
        d["disc"]["subtitle_style"] = {"line_spacing": 1.5, "align": "left", "font": "media/s.ttf"}
        st = _project(d).disc.subtitle_style
        self.assertEqual((st["line_spacing"], st["align"]), (1.5, "left"))
        self.assertEqual(st["font"], "/virtual/media/s.ttf")
        # none set: the style is the one 1.6.4 had
        self.assertEqual(sorted(_project(sample_project()).disc.subtitle_style),
                         ["color", "margin", "outline", "outline_width", "size"])

    def test_out_of_range_refused(self):
        # (0.01 or more, no ceiling, since §314)
        for bad in ({"line_spacing": 0.005}, {"line_spacing": 0}, {"align": "middle"},
                    {"font": 3}):
            d = sample_project()
            d["disc"]["subtitle_style"] = bad
            with self.assertRaises(ProjectError, msg=bad) as e:
                _project(d)
            self.assertIn("subtitle_style", json.dumps(e.exception.issues), bad)
        for ok in (0.8, 3.0, 1, 0.5, 3.5):
            d = sample_project()
            d["disc"]["subtitle_style"] = {"line_spacing": ok}
            _project(d)

    def test_missing_font_file(self):
        """As disc.font: a file that is not there is an error at the key."""
        tmp = tempfile.mkdtemp(prefix="oncemore-subsfx-")
        self.addCleanup(shutil.rmtree, tmp, True)
        d = sample_project()
        d["disc"]["subtitle_style"] = {"font": "media/nothere.ttf"}
        with self.assertRaises(ProjectError) as e:
            build_project(d, os.path.join(tmp, "project.oncemore.json"))
        paths = [i["path"] for i in e.exception.issues]
        self.assertIn("disc.subtitle_style.font", paths)

    def test_schemas_identical(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "schema", "project.schema.json"), "rb") as a, \
                open(os.path.join(root, "oncemore", "project.schema.json"), "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_slideshow_thirty_songs(self):
        d = sample_project()
        d["titles"] = [{"id": "s", "name": "Show", "slideshow": {
            "slides": [{"image": f"media/p{i}.jpg"} for i in range(3)],
            "audio": [f"media/song{k}.m4a" for k in range(30)]}}]
        d["menus"] = []
        d["disc"]["first_play"] = "title:s"
        show = _project(d).titles[0].slideshow
        self.assertEqual(len(show.music), 30)
        args, chains = slideshow.music_graph(show, 3)
        self.assertEqual(args.count("-i"), 30)
        self.assertIn("concat=n=30:v=0:a=1", chains[-1])
        # §317: no cap on the number of songs; 100 are taken.
        d["titles"][0]["slideshow"]["audio"] = [f"media/song{k}.m4a" for k in range(100)]
        self.assertEqual(len(_project(d).titles[0].slideshow.music), 100)


@unittest.skipUnless(SANS and SERIF, "needs DejaVu Sans and Serif")
class TestPlanFont(unittest.TestCase):
    """inspect(): the subtitles' font is checked against the cues and used
    for DVD and Blu-ray subtitles; the disc font stays the menus'."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-subsfx-plan-")
        media = os.path.join(cls.tmp, "media")
        os.makedirs(media)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x240:r=25:d=2", "-c:v", "mpeg4",
                        os.path.join(media, "v.mp4")], check=True)
        shutil.copy(SANS, os.path.join(media, "Sans.ttf"))
        shutil.copy(SERIF, os.path.join(media, "Serif.ttf"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def project(self, text, style):
        with open(os.path.join(self.tmp, "media", "s.srt"), "w", encoding="utf-8") as f:
            f.write(f"1\n00:00:00,500 --> 00:00:01,500\n{text}\n\n")
        d = {"version": 1, "disc": {"label": "SUBS", "standard": "NTSC", "aspect": "16:9",
                                    "font": "media/Sans.ttf", "subtitle_style": style},
             "titles": [{"id": "t1", "name": "T", "source": "media/v.mp4",
                         "subtitles": [{"file": "media/s.srt", "lang": "en"}]}]}
        return build_project(d, os.path.join(self.tmp, "project.oncemore.json"))

    def test_own_font_planned_and_used(self):
        p = self.project("Hello", {"font": "media/Serif.ttf"})
        _, plan = B.inspect(p, prepare=False)
        self.assertEqual(plan["font"], os.path.join(self.tmp, "media", "Sans.ttf"))
        self.assertEqual(plan["subtitle_font"], os.path.join(self.tmp, "media", "Serif.ttf"))
        # the renderers get it (DVD and Blu-ray)
        seen = []
        real = subtitles.SubtitleRenderer

        class Spy(real):
            def __init__(self, disc, work, font_name, dw, style):
                seen.append(os.path.realpath(os.path.join(work, font_name)))
                raise RuntimeError("stop")
        subtitles.SubtitleRenderer = Spy
        self.addCleanup(setattr, subtitles, "SubtitleRenderer", real)
        work = tempfile.mkdtemp(prefix="w-", dir=self.tmp)
        for call in (lambda: B.add_subtitles(p, p.titles[0], None, plan, work, None),
                     lambda: B.bluray_subtitles(p, p.titles[0], plan, work, None)):
            with self.assertRaises(RuntimeError):
                call()
        mine = os.path.realpath(os.path.join(self.tmp, "media", "Serif.ttf"))
        self.assertEqual(seen, [mine] * 2)

    def test_default_is_the_disc_font(self):
        _, plan = B.inspect(self.project("Hello", {}), prepare=False)
        self.assertEqual(plan["subtitle_font"], plan["font"])

    def test_font_without_the_characters(self):
        with self.assertRaises(OncemoreError) as e:
            B.inspect(self.project("日本語", {"font": "media/Serif.ttf"}), prepare=False)
        self.assertIn("disc.subtitle_style.font", e.exception.message)
        self.assertIn("no glyphs", e.exception.message)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
@unittest.skipUnless(SERIF, "needs DejaVu Serif")
class TestAppFields(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-subsfx-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        shutil.copy(SERIF, os.path.join(self.dir, "media", "Serif.ttf"))
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def wait(self, page, test, what):
        for _ in range(100):
            try:
                if test():
                    return
            except (KeyError, ValueError):
                pass
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_subtitle_fields_and_bitrates(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=disc]", timeout=120000)
            ss = lambda: self.project()["disc"].get("subtitle_style", {})
            # the subtitles' font, from the project's fonts; Auto by default
            sel = "#inspector select[data-k='subtitle_style.font']"
            self.assertEqual(page.input_value(sel), "__none__")
            page.select_option(sel, "media/Serif.ttf")
            self.wait(page, lambda: ss().get("font") == "media/Serif.ttf", "font not saved")
            # the line pitch, from 0.01 with no ceiling (§314)
            pitch = "#inspector input[data-k='subtitle_style.line_spacing']"
            self.assertEqual(page.get_attribute(pitch, "placeholder"), "1.25")
            page.fill(pitch, "5")
            page.locator(pitch).dispatch_event("change")
            self.wait(page, lambda: ss().get("line_spacing") == 5, "pitch not kept at 5")
            page.fill(pitch, "0")
            page.locator(pitch).dispatch_event("change")
            self.wait(page, lambda: ss().get("line_spacing") == 0.01, "pitch not brought to 0.01")
            page.fill(pitch, "1.5")
            page.locator(pitch).dispatch_event("change")
            self.wait(page, lambda: ss().get("line_spacing") == 1.5, "pitch not saved")
            # the alignment; centred is left out
            align = "#inspector select[data-k='subtitle_style.align']"
            self.assertEqual(page.input_value(align), "center")
            page.select_option(align, "right")
            self.wait(page, lambda: ss().get("align") == "right", "align not saved")
            page.select_option(align, "center")
            self.wait(page, lambda: "align" not in ss(), "centre not left out")
            self.assertEqual(ss(), {"font": "media/Serif.ttf", "line_spacing": 1.5})
            self.assertTrue(self.s.app.check(self.project())["valid"])
            # the disc's video bitrate: auto, then 1 to 8 Mbit/s, as the project takes (§316)
            vals = page.eval_on_selector_all(
                "#inspector select[data-k=video_bitrate] option", "os => os.map((o) => o.value)")
            self.assertEqual(vals, ["auto", "1M", "2M", "3M", "4M", "5M", "6M", "7M", "8M"])
            page.select_option("#inspector select[data-k=video_bitrate]", "2M")
            self.wait(page, lambda: self.project()["disc"].get("video_bitrate") == "2M",
                      "disc bitrate not saved")
            # a title's: shared, then 1 to 8 Mbit/s (§316)
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#inspector select[data-k=video_bitrate]")
            vals = page.eval_on_selector_all(
                "#inspector select[data-k=video_bitrate] option", "os => os.map((o) => o.value)")
            self.assertEqual(vals, ["__none__", "1M", "2M", "3M", "4M", "5M", "6M", "7M", "8M"])
            label = page.eval_on_selector(
                "#inspector select[data-k=video_bitrate] option[value='2M']", "o => o.textContent")
            self.assertEqual(label, "2 Mbit/s")
            page.select_option("#inspector select[data-k=video_bitrate]", "2M")
            self.wait(page, lambda: self.project()["titles"][0].get("video_bitrate") == "2M",
                      "title bitrate not saved")
            self.assertTrue(self.s.app.check(self.project())["valid"])
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
