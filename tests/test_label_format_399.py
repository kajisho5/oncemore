"""label_format: a field of n (and {name} in a menu of names) as it is or
with an ordinary format spec; reaching into it, a spec that does not suit
it and widths no label could show are said, never a crash (DECISIONS §399)."""

import copy
import unittest

from oncemore import project as P
from oncemore import silencechapters as sc
from oncemore.errors import OncemoreError, ProjectError
from oncemore.scaffold import sample_project


def build(data):
    return P.build_project(data, "/virtual/project.oncemore.json", check_files=False)


def chaptered(fmt, n=3, **spec):
    data = sample_project()
    t = data["titles"][0]
    t["chapters"] = [f"00:00:{i * 2:02d}" for i in range(n)]
    t["auto_chapter_menu"] = dict({"id": "chapters", "back": "menu:main",
                                   "label_format": fmt}, **spec)
    return data


def labels(p):
    return [b.label for b in p.menu("chapters").buttons if b.id.startswith("ch")]


class TestChapterMenu(unittest.TestCase):

    def test_refused_as_a_problem(self):
        for fmt, n in (("{n[0]}", 3), ("{n.foo}", 3), ("{n.bit_length}", 3),
                       ("Chapter {n.real}", 3), ("{foo} {n[0]}", 3), ("{n:{n.real}}", 3),
                       ("{n:q}", 3), ("{n!x}", 3), ("{n:99999}", 3),
                       ("{n:.99999999f}", 3), ("{n:{n}{n}}", 20)):
            with self.subTest(fmt=fmt), self.assertRaises(ProjectError) as cm:
                build(chaptered(fmt, n))
            paths = [i["path"] for i in cm.exception.issues]
            self.assertIn("titles[0].auto_chapter_menu.label_format", paths)

    def test_said_where_the_disc_gives_it(self):
        data = chaptered("Chapter {n}")
        del data["titles"][0]["auto_chapter_menu"]["label_format"]
        data["disc"]["chapter_menu"] = {"label_format": "{n.bit_length}"}
        with self.assertRaises(ProjectError) as cm:
            build(data)
        self.assertIn("disc.chapter_menu.label_format",
                      [i["path"] for i in cm.exception.issues])

    def test_memory_is_not_asked_for(self):
        with self.assertRaises(P.LabelFormatError):
            P._chapter_label("{n:{n}{n}}", 1234567)

    def test_kept(self):
        for fmt, want in (("Chapter {n}", "Chapter 3"), ("{n:02d}", "03"),
                          ("{n:>4}", "   3"), ("{n!r}", "3"), ("{n:{n}}", "  3"),
                          ("Chapter {}", "Chapter {}"), ("{foo} {n}", "{foo} 3"),
                          ("{{n}} {n}", "{n} 3"), ("Chapter {n} {", "Chapter 3 {")):
            with self.subTest(fmt=fmt):
                self.assertEqual(P._chapter_label(fmt, 3), want)
        p = build(chaptered("Scene {n:02d}"))
        self.assertEqual(labels(p)[:3], ["Scene 01", "Scene 02", "Scene 03"])
        # (a width up to the bound is a label's own business: drawn, cut short)
        self.assertEqual(len(P._chapter_label("{n:{n}}", P.LABEL_FIELD_MAX)),
                         P.LABEL_FIELD_MAX)
        build(chaptered("{n:{n}}", 20))


class TestNamesMenu(unittest.TestCase):
    RESULT = {"chapters": [i * 10.0 for i in range(24)],
              "names": [f"Team {i}" for i in range(1, 25)]}

    def apply(self, fmt):
        data = sample_project()
        sc.apply(data, "t1", copy.deepcopy(self.RESULT), options={"label_format": fmt})
        return data

    def test_refused(self):
        for fmt in ("{n[0]}", "{n.foo}", "{n.bit_length}", "{name.upper}", "{name[0]}",
                    "{n:99999}", "{n:{n}{n}}"):
            with self.subTest(fmt=fmt), self.assertRaises(OncemoreError) as cm:
                self.apply(fmt)
            self.assertIn("label_format", cm.exception.message)

    def test_kept(self):
        data = self.apply("{n:>3}. {name:.4}")
        labels = [b["label"] for m in data["menus"] for b in m.get("buttons", [])
                  if b["id"] == "act1"]
        self.assertTrue(labels and labels[0].startswith("  1. Team"), labels)


if __name__ == "__main__":
    unittest.main()
