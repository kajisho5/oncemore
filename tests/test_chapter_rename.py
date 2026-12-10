"""A chapter's name changed by hand reaches its name button (DECISIONS §167)."""

import copy
import unittest

from oncemore import silencechapters as sc
from oncemore.errors import OncemoreError
from oncemore.scaffold import sample_project


def project(names, **options):
    data = sample_project()
    data["titles"].append({"id": "show", "name": "Recital", "source": "media/recital.mp4"})
    sc.apply(data, "show", {"chapters": [8.0 * i for i in range(len(names))], "names": names},
             options=options or None)
    return data


def label(data, act, menu="program"):
    m = next(m for m in data["menus"] if m["id"] == menu)
    return next(b["label"] for b in m["buttons"] if b["id"] == act)


class TestRelabel(unittest.TestCase):

    def test_the_button_takes_the_new_name(self):
        data = project(["Kids", "Jazz", "Hip hop"])
        self.assertEqual(label(data, "act2"), "02  Jazz")
        changed = sc.relabel(data, "show", 2, "Jazz", "Jazz Juniors")
        self.assertEqual(changed, [("program", "act2", "02  Jazz Juniors")])
        self.assertEqual(label(data, "act2"), "02  Jazz Juniors")
        self.assertEqual(label(data, "act1"), "01  Kids")

    def test_the_number_is_not_taken_for_the_name(self):
        data = project(["1", "2"])
        sc.relabel(data, "show", 1, "1", "Opening")
        self.assertEqual(label(data, "act1"), "01  Opening")

    def test_a_long_name_cut_to_its_column(self):
        long = "MOMOIRO DANCE WORKSHOP JUNIOR TEAM"
        data = project(["Kids", long, "Jazz"])
        self.assertTrue(label(data, "act2").endswith("..."))
        sc.relabel(data, "show", 2, long, "Momo")
        self.assertEqual(label(data, "act2"), "02  Momo")
        sc.relabel(data, "show", 2, "Momo", long)
        self.assertEqual(label(data, "act2"), project(["Kids", long, "Jazz"])
                         ["menus"][-1]["buttons"][1]["label"])

    def test_on_a_later_page_and_in_its_format(self):
        names = [f"Team {i}" for i in range(1, 15)]
        data = project(names, label_format="{name} ({n})")
        sc.relabel(data, "show", 13, "Team 13", "Guests")
        self.assertEqual(label(data, "act13", "program-2"), "Guests (13)")

    def test_left_as_it_is(self):
        data = project(["Kids", "Jazz"])
        before = copy.deepcopy(data)
        # a label a person wrote; the same name; another title; no name
        next(b for b in data["menus"][-1]["buttons"] if b["id"] == "act1")["label"] = "Our kids"
        before["menus"][-1]["buttons"][0]["label"] = "Our kids"
        self.assertEqual(sc.relabel(data, "show", 1, "Kids", "Tots"), [])
        self.assertEqual(sc.relabel(data, "show", 2, "Jazz", "Jazz"), [])
        self.assertEqual(sc.relabel(data, "other", 2, "Jazz", "Swing"), [])
        self.assertEqual(data, before)

    def test_a_name_button_keeps_a_name(self):
        # (emptied, the button kept "Jazz" and the next rename found nothing
        # to replace; DECISIONS §171)
        data = project(["Kids", "Jazz"])
        before = copy.deepcopy(data)
        with self.assertRaises(OncemoreError) as cm:
            sc.relabel(data, "show", 2, "Jazz", "  ")
        self.assertIn("cannot be empty", cm.exception.message)
        self.assertEqual(data, before)
        self.assertEqual(sc.relabel(data, "other", 2, "Jazz", ""), [])

    def test_a_word_a_person_wrote_is_not_cut_into(self):
        data = project(["B", "Jazz"])
        b = next(b for b in data["menus"][-1]["buttons"] if b["id"] == "act1")
        b["label"] = "Bravo!"
        self.assertEqual(sc.relabel(data, "show", 1, "B", "Ballet"), [])
        self.assertEqual(b["label"], "Bravo!")
        b["label"] = "01  B!"
        sc.relabel(data, "show", 1, "B", "Ballet")
        self.assertEqual(b["label"], "01  Ballet!")

    def test_a_name_right_after_its_number(self):
        data = project(["さくら", "もも"], label_format="{n}{name}")
        self.assertEqual(label(data, "act1"), "1さくら")
        sc.relabel(data, "show", 1, "さくら", "ひまわり")
        self.assertEqual(label(data, "act1"), "1ひまわり")

    def test_follows_the_chapter_not_the_number(self):
        # (a chapter added before it by hand: act2 now plays chapter 3)
        data = project(["Kids", "Jazz"])
        b = next(b for b in data["menus"][-1]["buttons"] if b["id"] == "act2")
        b["action"] = "chapter:show:3"
        self.assertEqual(sc.relabel(data, "show", 2, "Jazz", "Swing"), [])
        sc.relabel(data, "show", 3, "Jazz", "Swing")
        self.assertEqual(b["label"], "02  Swing")


if __name__ == "__main__":
    unittest.main()
