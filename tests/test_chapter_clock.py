"""Chapters of a long NTSC title start where they were put (DECISIONS §190)."""

import types
import unittest

from oncemore import videots
from oncemore.project import chapter_points
from oncemore._vendor.vtskit import titleset

NTSC = (30000, 1001)
PAL = (25, 1)


def vobus(frames, gop, ticks):
    """VOBUs of `gop` frames over `frames` frames, a frame being `ticks` of the 90 kHz clock."""
    return [types.SimpleNamespace(s_ptm=f * ticks) for f in range(0, frames, gop)]


class TestChapterClock(unittest.TestCase):
    def placed(self, fps, ticks, gop, minutes):
        """(where vtskit starts each chapter, where it was put), in VOBUs:
        a chapter every `minutes`, each on a GOP's first frame, for two hours."""
        num, den = fps
        frames = round(7200 * num / den) // gop * gop
        want = list(range(0, frames // gop, round(minutes * 60 * num / den) // gop))
        chapters = [k * gop * den / num for k in want]
        marks = [videots.clock(p, fps) for p in chapter_points(chapters, fps)[1]]
        return titleset.cell_starts(vobus(frames, gop, ticks), ticks, marks), want

    def test_ntsc_two_hours(self):
        got, want = self.placed(NTSC, 3003, 15, 5)
        self.assertEqual(len(want), 25)
        self.assertEqual(got, want)

    def test_pal_two_hours(self):
        got, want = self.placed(PAL, 3600, 12, 5)
        self.assertEqual(got, want)

    def test_times_given_as_they_are_land_late(self):
        """What 1.6.4 did: the recording's seconds, which vtskit reads as 30 frames each."""
        marks = chapter_points([1200.0], NTSC)[1]
        late = titleset.cell_starts(vobus(54000, 15, 3003), 3003, marks)[1]
        right = titleset.cell_starts(vobus(54000, 15, 3003), 3003,
                                     [videots.clock(m, NTSC) for m in marks])[1]
        self.assertGreater(late, right)

    def test_clock(self):
        self.assertAlmostEqual(videots.clock(1001.0, NTSC), 1000.0)
        self.assertEqual(videots.clock(1234.5, PAL), 1234.5)
        self.assertEqual(videots.clock(0.0, NTSC), 0.0)

    def test_the_writer_uses_it(self):
        """Every time videots hands vtskit goes through clock()."""
        import inspect
        src = inspect.getsource(videots.write) if hasattr(videots, "write") else inspect.getsource(videots)
        self.assertIn("clock(p, project.disc.fps) for p in chapter_points", src)
        self.assertIn("clock(m.loop_point, project.disc.fps)", src)


if __name__ == "__main__":
    unittest.main()
