"""Chapters from names: how close to either end of the recording a pause or
a jingle starts no act (DECISIONS §162)."""

import unittest
from unittest import mock

from oncemore import silencechapters as sc
from oncemore.errors import OncemoreError

# (a pause 3 s in, two in the middle, and one 2 s before the end of 60 s)
FOUND = [(3.0, 8.0), (20.0, 26.0), (40.0, 46.0), (55.0, 58.0)]


def planned(names, **kw):
    with mock.patch.object(sc, "silences", return_value=(FOUND, 60.0)):
        return sc.plan("/r.mp4", names, **kw)


class TestEdge(unittest.TestCase):

    def test_default_unchanged(self):
        r = planned(["A", "B", "C", "D", "E"])
        self.assertEqual(r["chapters"], [0.0, 7.0, 25.0, 45.0, 57.0])
        self.assertEqual(r["edge"], 1.0)
        self.assertEqual(sc.act_starts(FOUND, 60.0), sc.act_starts(FOUND, 60.0, edge=1.0))

    def test_wider(self):
        # (5 s: the pause 3 s in and the one 2 s before the end count no more)
        r = planned(["A", "B", "C"], edge=5)
        self.assertEqual((r["chapters"], r["edge"]), ([0.0, 25.0, 45.0], 5.0))
        r = planned(["A", "B", "C", "D", "E"], edge=0)
        self.assertEqual(r["chapters"], [0.0, 7.0, 25.0, 45.0, 57.0])

    def test_said_in_a_mismatch(self):
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B"], edge=5)
        self.assertIn("within 5 s of either end none counts", cm.exception.message)
        self.assertEqual(cm.exception.details["edge"], 5.0)
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B"])
        self.assertNotIn("either end", cm.exception.message)

    def test_markers(self):
        plays = [(0.5, 0.9), (2.5, 0.9), (30.0, 0.9), (59.5, 0.9)]
        with mock.patch.object(sc, "marker_plays", return_value=(plays, 4.0, 60.0)):
            self.assertEqual(sc.plan("/r.mp4", ["A", "B", "C"], marker="/j.wav")["chapters"],
                             [0.0, 2.5, 30.0])
            r = sc.plan("/r.mp4", ["A", "B"], marker="/j.wav", edge=3)
            self.assertEqual((r["chapters"], r["edge"]), ([0.0, 30.0], 3.0))

    def test_refused(self):
        # (no longest since §316; 900 s since §180, 30 before)
        for bad in (-1, float("inf"), float("nan"), "x", None):
            with self.subTest(bad=bad), self.assertRaises(OncemoreError):
                planned(["A"], edge=bad)


if __name__ == "__main__":
    unittest.main()
