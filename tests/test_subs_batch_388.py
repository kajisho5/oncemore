"""Subtitle text drawn several cues to an ffmpeg run (DECISIONS §388): the
pictures are the same, byte for byte, as one run a cue (render_rgba), for
cues of every kind of style; a track takes far fewer runs than it has cues;
and a group's command stays short enough for Windows."""

import glob
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import bluray, png4, subtitles, tools
from oncemore.menu import display_width, link_font
from oncemore.project import build_project
from oncemore.scaffold import sample_project
from oncemore.subtitles import Cue


def _font(name):
    found = glob.glob(f"/usr/share/fonts/**/{name}", recursive=True)
    return found[0] if found else None


SANS = _font("DejaVuSans.ttf")
CJK = _font("NotoSansCJK-Regular.ttc")


def _ffmpeg():
    try:
        return tools.find("ffmpeg")
    except Exception:  # pragma: no cover
        return None


# cues of every shape: one line, several, Japanese (with a font that has
# it), a line too wide (drawn smaller), at the top, coloured, and one that
# draws nothing (a space)
def _cues(japanese):
    cues = [Cue(0, 1, ["Hello"]),
            Cue(1, 2, ["Ag first line", "second (with descenders: gjpqy)"]),
            Cue(2, 3, ["one", "two", "three", "four"], position="top"),
            Cue(3, 4, ["W" * 90]),
            Cue(4, 5, [" "]),
            Cue(5, 6, ["Coloured, '\"quotes\"', 50% : ; \\ [x] {y}"], color="#FFFF00"),
            Cue(6, 7, ["Ünïcödé ß ø Æ"], position="bottom")]
    if japanese:
        cues += [Cue(7, 8, ["日本語の字幕です", "二行目、句読点。"]),
                 Cue(8, 9, ["ひらがな カタカナ 漢字"], position="top")]
    return cues


STYLES = [{},
          {"size": 44, "outline_width": 6},
          {"size": 20, "outline_width": 0, "line_spacing": 2.0},
          {"align": "left", "margin": 60},
          {"align": "right", "size": 36, "outline_width": 1}]


@unittest.skipUnless(_ffmpeg() and SANS, "needs ffmpeg with drawtext and DejaVu Sans")
class TestSameBitmaps(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="oncemore-388-")
        self.addCleanup(shutil.rmtree, self.work, True)
        self.disc = build_project(sample_project(), "/virtual/project.oncemore.json",
                                  check_files=False).disc

    def renderer(self, disc, font, **style):
        st = dict(getattr(disc, "subtitle_style", None) or self.disc.subtitle_style)
        st.update(style)
        work = tempfile.mkdtemp(dir=self.work)
        return subtitles.SubtitleRenderer(disc, work, link_font(font, work), display_width(disc), st)

    def check_same(self, r, cues):
        items = [(c, f"c{n:05d}", "bottom") for n, c in enumerate(cues)]
        one = [r.render_rgba(*it) for it in items]
        many = r.render_rgba_many(items)
        self.assertEqual(len(many), len(one))
        for n, (a, b) in enumerate(zip(one, many)):
            self.assertEqual(len(a), len(b))
            self.assertTrue(a == b, f"cue {n} {cues[n].lines!r}: other pixels in a group")
        # (the cues drew something, but the space)
        self.assertEqual([any(a[3::4]) for a in one], [c.lines != [" "] for c in cues])

    def test_styles_dvd(self):
        font = CJK or SANS
        for style in STYLES:
            with self.subTest(style=style):
                self.check_same(self.renderer(self.disc, font, **style), _cues(bool(CJK)))

    def test_pal_and_bluray(self):
        """A PAL frame, and the Blu-ray's HD frame (as bluray_subtitles
        scales the style), in a group."""
        pal = build_project(dict(sample_project(), disc=dict(sample_project()["disc"],
                                                            standard="PAL")),
                            "/virtual/project.oncemore.json", check_files=False).disc
        self.check_same(self.renderer(pal, SANS), _cues(False)[:4])
        hd = bluray.hd_frame(self.disc)
        k = hd.height / self.disc.height
        style = {key: round(self.disc.subtitle_style[key] * k)
                 for key in ("size", "margin", "outline_width")}
        self.check_same(self.renderer(hd, CJK or SANS, **style), _cues(bool(CJK))[:5])

    def test_track_files_and_runs(self):
        """A track's PNGs and spumux XML from stream_xml are what one run
        a cue gives (quantised as before), and the track took no more
        runs than there are workers, not one a cue."""
        r = self.renderer(self.disc, CJK or SANS, size=34, outline_width=4)
        cues = _cues(bool(CJK)) * 4
        real, runs = subprocess.run, []

        def counted(cmd, *a, **kw):
            runs.append(cmd)
            return real(cmd, *a, **kw)
        with mock.patch.object(subtitles.subprocess, "run", counted):
            xml = r.stream_xml(cues, "en", 0)
        self.assertLessEqual(len(runs), min(8, os.cpu_count() or 2))
        self.assertLess(len(runs), len(cues))
        with open(xml, encoding="utf-8") as f:
            spus = re.findall(r'image="([^"]+)" xoffset="(\d+)" yoffset="(\d+)"', f.read())
        want = []
        for n, cue in enumerate(cues):
            canvas, x, y = subtitles.quantise(r.render_rgba(cue, f"old{n:05d}"),
                                              self.disc.width, self.disc.height)
            if canvas is not None:
                want.append((f"sub0_en_{n:05d}.png", x, y, canvas))
        self.assertEqual(len(spus), len(want))
        for (name, x, y), (wname, wx, wy, canvas) in zip(spus, want):
            self.assertEqual((name, int(x), int(y)), (wname, wx, wy))
            with open(os.path.join(r.work, name), "rb") as f:
                got, _ = png4.read_indexed_png(f.read())
            self.assertEqual((got.width, got.height, bytes(got.pixels)),
                             (canvas.width, canvas.height, bytes(canvas.pixels)), name)

    def test_one_failing_run_is_an_error(self):
        r = self.renderer(self.disc, SANS)
        r.ffmpeg = shutil.which("false") or "/bin/false"
        with self.assertRaises(subtitles.ToolFailedError):
            r.render_rgba_many([(Cue(0, 1, ["x"]), "c", "bottom")])


@unittest.skipUnless(_ffmpeg(), "needs ffmpeg")
class TestGroups(unittest.TestCase):
    def renderer(self):
        disc = build_project(sample_project(), "/virtual/project.oncemore.json",
                             check_files=False).disc
        r = subtitles.SubtitleRenderer.__new__(subtitles.SubtitleRenderer)
        r.disc, r.font, r.style = disc, "font.ttf", dict(disc.subtitle_style)
        r.ffmpeg = "ffmpeg"
        return r

    def test_groups_keep_order_and_workers_busy(self):
        r = self.renderer()
        cues = [Cue(n, n + 1, ["x"]) for n in range(100)]
        ns = [n for n in range(100) if n % 7]
        groups = r.text_batches(cues, ns, 4)
        self.assertEqual([n for g in groups for n in g], ns)
        self.assertEqual(len(groups), 4)
        self.assertEqual(r.text_batches(cues, [], 4), [])
        self.assertEqual(r.text_batches(cues, [3], 8), [[3]])

    def test_command_short_enough_for_windows(self):
        """Many tall cues in one track: every group's filter, as
        render_rgba_many writes it, stays under BATCH_CHARS + one cue's,
        well short of 32767 characters."""
        r = self.renderer()
        r.work = tempfile.mkdtemp(prefix="oncemore-388-")
        self.addCleanup(shutil.rmtree, r.work, True)
        r.dw, r.face = 854, None
        cues = [Cue(n, n + 1, ["a line of text"] * 6) for n in range(400)]
        groups = r.text_batches(cues, list(range(400)), 1)
        self.assertGreater(len(groups), 1)
        seen = []

        def fake(cmd, *a, **kw):
            seen.append(sum(len(x) for x in cmd))
            n = int(cmd[cmd.index("-frames:v") + 1])
            return subprocess.CompletedProcess(cmd, 0, b"\0" * (720 * 480 * 4 * n), b"")
        with mock.patch.object(subtitles.subprocess, "run", fake):
            for g in groups:
                r.render_rgba_many([(cues[n], f"s{n:05d}", "bottom") for n in g])
        self.assertTrue(all(s < 30000 for s in seen), max(seen))

    def test_frame_size_bounds_a_group(self):
        """A group's pictures stay within BATCH_BYTES (an HD frame: 16)."""
        r = self.renderer()
        r.disc = bluray.hd_frame(r.disc)
        cues = [Cue(n, n + 1, ["x"]) for n in range(1000)]
        per = subtitles.BATCH_BYTES // (r.disc.width * r.disc.height * 4)
        self.assertEqual(per, 16)
        self.assertEqual(max(len(g) for g in r.text_batches(cues, list(range(1000)), 1)), per)


if __name__ == "__main__":
    unittest.main()
