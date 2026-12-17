"""Chapters from names: "no attack" marks, acts the jingle does not play
before, so a correct detection finds fewer parts than names (Task 22)."""

import unittest
from unittest import mock

from oncemore import silencechapters as sc
from oncemore.errors import OncemoreError

# (three plays of a 4 s jingle in a 60 s recording: with the recording's
# start, four parts)
PLAYS = [(10.0, 0.9), (30.0, 0.9), (50.0, 0.9)]


def planned(names, **kw):
    with mock.patch.object(sc, "marker_plays", return_value=(PLAYS, 4.0, 60.0)):
        return sc.plan("/r.mp4", names, marker="/j.wav", **kw)


class TestNoAttack(unittest.TestCase):

    def test_marks_reduce_the_count(self):
        # (five names, one marked: four parts expected; the unmarked names
        # pair with the parts in order, the marked one comes back unplaced)
        r = planned(["A", "B", "C", "D", "E"], no_attack=[3])
        self.assertEqual(r["chapters"], [0.0, 10.0, 30.0, 50.0])
        self.assertEqual(r["names"], ["A", "B", "C", "E"])
        self.assertEqual(r["unplaced"], [{"index": 3, "name": "D"}])

    def test_no_marks_unchanged(self):
        r = planned(["A", "B", "C", "D"])
        self.assertEqual(r["names"], ["A", "B", "C", "D"])
        self.assertEqual(r["unplaced"], [])

    def test_doubles_and_order(self):
        # (marks given twice and out of order: once each, in list order)
        r = planned(["A", "B", "C", "D", "E", "F"], no_attack=[4, 2, 4])
        self.assertEqual(r["names"], ["A", "B", "D", "F"])
        self.assertEqual(r["unplaced"], [{"index": 2, "name": "C"},
                                         {"index": 4, "name": "E"}])

    def test_mismatch_says_the_expected_count(self):
        # (six names, one marked: five expected, four found; the error's
        # data carries both counts, so the GUI can say the true numbers)
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B", "C", "D", "E", "F"], no_attack=[2])
        d = cm.exception.details
        self.assertEqual((d["expected"], d["names"], d["no_attack"]), (5, 6, [2]))
        self.assertEqual(len(d["parts"]), 4)
        self.assertIn("5 expected", cm.exception.message)

    def test_first_name_refused(self):
        # (the first name IS the recording start: it cannot be marked)
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B", "C"], no_attack=[0])
        self.assertIn("first name", cm.exception.message)

    def test_out_of_range_refused(self):
        for bad in (-1, 3, "1", 1.5, True, None):
            with self.subTest(bad=bad), self.assertRaises(OncemoreError):
                planned(["A", "B", "C"], no_attack=[bad])

    def test_silence_mode_refuses_marks(self):
        # (the silence way counts every act: marks are the jingle ways' only)
        with mock.patch.object(sc, "silences", return_value=([(20.0, 26.0)], 60.0)):
            with self.assertRaises(OncemoreError) as cm:
                sc.plan("/r.mp4", ["A", "B"], no_attack=[1])
        self.assertIn("jingle", cm.exception.message)

    def test_marker_from(self):
        # (the jingle cut from the recording itself: the marks pass through)
        with mock.patch.object(sc, "cut_marker", return_value="/cut.wav"), \
                mock.patch.object(sc, "marker_plays", return_value=(PLAYS, 4.0, 60.0)):
            r = sc.plan("/r.mp4", ["A", "B", "C", "D", "E"], marker_from=5, no_attack=[4])
        self.assertEqual(r["names"], ["A", "B", "C", "D"])
        self.assertEqual(r["unplaced"], [{"index": 4, "name": "E"}])

    def test_check_no_attack(self):
        self.assertEqual(sc.check_no_attack([3, 1, 3], ["A", "B", "C", "D"]), [1, 3])
        self.assertEqual(sc.check_no_attack(None, ["A"]), [])

    # (a server round-trip, as the chapters_plan tests do, would go here;
    # the GUI sends "no_attack" in the body and reads "unplaced" back)


if __name__ == "__main__":
    unittest.main()
