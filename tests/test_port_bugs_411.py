"""Input the Rust port's step 6 found that stopped oncemore with Python's own
errors (DECISIONS §411): each is now an oncemore error that says what is
wrong.

* scenes.settings: a sensitivity that is a list (TypeError) and a threshold
  too large for a float (OverflowError);
* bdmenu.scale_menu: an image button without a width whose picture's size
  cannot be read (KeyError: 'width');
* convertmenu.convert: a title that is a list (AttributeError);
* psdmenu.import_psd: a disc standard other than NTSC or PAL (KeyError).
"""

import os
import unittest

from oncemore import bdmenu, convertmenu, psdmenu, scenes
from oncemore.errors import OncemoreError, ProjectError
from oncemore.project import build_project
from oncemore.scaffold import sample_project

PATH = os.path.join("/virtual", "project.oncemore.json")


class TestScenesSettings(unittest.TestCase):
    def test_a_list_as_the_sensitivity(self):
        for value in (["medium"], {"medium": 1}, {"medium"}):
            with self.assertRaises(OncemoreError, msg=value) as cm:
                scenes.settings(sensitivity=value)
            self.assertIn("is not low, medium or high", str(cm.exception))

    def test_a_threshold_too_large_for_a_float(self):
        for kw in ({"threshold": 10 ** 400}, {"threshold": -10 ** 400},
                   {"threshold": 0.3, "min_gap": 10 ** 400}):
            with self.assertRaises(OncemoreError, msg=kw) as cm:
                scenes.settings(**kw)
            self.assertIn("are numbers", str(cm.exception))

    def test_good_values_unchanged(self):
        self.assertEqual(scenes.settings("high"), (scenes.SENSITIVITY["high"], 10.0))
        self.assertEqual(scenes.settings(threshold=0.3, min_gap=5), (0.3, 5.0))


class TestScaleMenu(unittest.TestCase):
    def menu(self):
        d = sample_project()
        d["menus"][0]["buttons"].append({"id": "pic", "image": "media/p.png", "x": 400,
                                         "y": 100, "action": "playall"})
        p = build_project(d, PATH, check_files=False)
        return p.menus[0], p.disc

    def test_a_probe_answer_without_a_width(self):
        menu, disc = self.menu()
        for answer in ({}, {"height": 50}, {"width": 0, "height": 50},
                       {"width": 100}, None):
            with self.assertRaises(ProjectError, msg=answer) as cm:
                bdmenu.scale_menu(menu, disc, lambda path, a=answer: a)
            text = str(cm.exception)
            self.assertIn("p.png", text)
            self.assertIn("'pic'", text)
            self.assertIn("cannot read", text)

    def test_a_readable_picture_still_scales(self):
        menu, disc = self.menu()
        hd = bdmenu.scale_menu(menu, disc, lambda path: {"width": 100, "height": 50})
        self.assertIsNotNone(hd.buttons[-1].width)


class TestConvertMenu(unittest.TestCase):
    def data(self):
        d = sample_project()
        d["titles"][0]["auto_chapter_menu"] = True
        return d

    def test_a_title_given_as_a_list(self):
        d = self.data()
        tid = d["titles"][0]["id"]
        d["titles"].insert(0, ["not", "a", "title"])
        with self.assertRaises(OncemoreError) as cm:
            convertmenu.convert(d, tid, PATH)
        self.assertIn("does not match the project schema", str(cm.exception))
        self.assertEqual(cm.exception.code, "schema_invalid")

    def test_titles_not_a_list(self):
        d = self.data()
        d["titles"] = {"t1": {}}
        with self.assertRaises(OncemoreError) as cm:
            convertmenu.convert(d, "t1", PATH)
        self.assertEqual(cm.exception.code, "schema_invalid")

    def test_a_missing_title_with_an_odd_id_is_still_no_title(self):
        d = self.data()
        d["titles"][0]["id"] = 5
        with self.assertRaises(OncemoreError) as cm:
            convertmenu.convert(d, "nope", PATH)
        self.assertEqual(cm.exception.code, "no_title")


class TestImportPsdStandard(unittest.TestCase):
    def test_a_standard_not_ntsc_or_pal(self):
        for standard in ("SECAM", "ntsc", None, ["NTSC"]):
            d = sample_project()
            d["disc"]["standard"] = standard
            with self.assertRaises(OncemoreError, msg=standard) as cm:
                psdmenu.import_psd("/virtual/none.psd", d, "art", "/virtual/media", "/virtual")
            text = str(cm.exception)
            self.assertIn("NTSC or PAL", text)
            self.assertIn(repr(standard), text)


if __name__ == "__main__":
    unittest.main()
