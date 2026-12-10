"""A menu of names: its labels and colours (DECISIONS §159)."""

import copy
import unittest

from oncemore import silencechapters as sc
from oncemore.errors import OncemoreError
from oncemore.project import build_project
from oncemore.scaffold import sample_project

NAMES = [f"Team {i}" for i in range(1, 15)]
RESULT = {"chapters": [i * 10.0 for i in range(14)], "names": NAMES}


def applied(options=None, data=None):
    data = data or sample_project()
    sc.apply(data, "t1", copy.deepcopy(RESULT), options=options)
    return data


def pages(data):
    return [m for m in data["menus"] if sc.is_page(m["id"], "program")]


class TestLook(unittest.TestCase):

    def test_default_unchanged(self):
        first = pages(applied())[0]
        self.assertEqual((first["background_color"], first["highlight_color"],
                          first["select_color"]), ("#101820", "#FFD400", "#FF5A00"))
        self.assertNotIn("text_color", first)
        by = {b["id"]: b["label"] for b in first["buttons"]}
        self.assertEqual((by["act1"], by["act12"], by["playall"], by["prev"], by["next"]),
                         ("01  Team 1", "12  Team 12", "PLAY ALL", "PREV", "NEXT"))
        self.assertEqual(sc.menu("program", "t1", NAMES, "SHOW"),
                         sc.menu("program", "t1", NAMES, "SHOW", options={}))

    def test_options(self):
        data = applied({"playall_label": "すべて再生", "prev_label": "まえ", "next_label": "つぎ",
                        "label_format": "{n}. {name}", "background_color": "#000000",
                        "highlight_color": "#00ff00", "select_color": "#0000FF",
                        "text_color": "#EEEEEE"})
        first, second = pages(data)
        by = {b["id"]: b for b in first["buttons"]}
        self.assertEqual((by["act1"]["label"], by["playall"]["label"], by["prev"]["label"],
                          by["next"]["label"]), ("1. Team 1", "すべて再生", "まえ", "つぎ"))
        self.assertEqual(second["buttons"][0]["label"], "13. Team 13")
        self.assertEqual((first["background_color"], first["highlight_color"],
                          first["select_color"], first["text_color"]),
                         ("#000000", "#00FF00", "#0000FF", "#EEEEEE"))
        # (the button ids stay as made: the list is found again by them)
        self.assertEqual([b["id"] for b in second["buttons"]],
                         ["act13", "act14", "playall", "prev", "next"])
        self.assertEqual(sc.menu_id_for(data, "t1"), "program")
        build_project(data, "/virtual/p.json", check_files=False)

    def test_a_long_label_is_cut_short_of_the_next(self):
        first = pages(applied({"playall_label": "PLAY EVERY ACT FROM THE START NOW",
                               "prev_label": "PREVIOUS PAGE"}))[0]
        by = {b["id"]: b["label"] for b in first["buttons"]}
        self.assertTrue(by["playall"].endswith("..."))
        self.assertTrue(by["prev"].endswith("..."))

    def test_asked_colour_wins_over_the_earlier_page(self):
        data = applied()
        pages(data)[0]["background_color"] = "#222222"      # (a person's own)
        sc.apply(data, "t1", copy.deepcopy(RESULT))
        self.assertEqual(pages(data)[0]["background_color"], "#222222")
        sc.apply(data, "t1", copy.deepcopy(RESULT), options={"background_color": "#333333"})
        self.assertEqual(pages(data)[0]["background_color"], "#333333")

    def test_refused(self):
        for bad in ({"colour": "#FFFFFF"}, {"text_color": "white"}, {"text_color": "#FFF"},
                    {"playall_label": ""}, {"next_label": "x" * 41},
                    {"label_format": "{number}"}, {"label_format": "{0}"},
                    {"label_format": "{n:q}"}, {"label_format": "{"}):
            with self.subTest(bad=bad), self.assertRaises(OncemoreError):
                applied(bad)


if __name__ == "__main__":
    unittest.main()
