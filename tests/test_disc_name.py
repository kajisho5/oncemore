"""A disc label in Japanese: the name a computer shows (DECISIONS §168)."""

import os
import shutil
import tempfile
import unittest

from oncemore import discimage, iso
from oncemore import project as P
from oncemore.project import build_project
from oncemore.scaffold import sample_project


def fake_video_ts(root):
    os.makedirs(os.path.join(root, "VIDEO_TS"))
    with open(os.path.join(root, "VIDEO_TS", "VIDEO_TS.IFO"), "wb") as f:
        f.write(bytes(2048))


class TestDiscName(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-name-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_disc_name(self):
        self.assertEqual(P.disc_name("さくら幼稚園 発表会"), "さくら幼稚園 発表会")
        self.assertEqual(P.disc_name(" Sakura 2026 "), "Sakura 2026")
        self.assertIsNone(P.disc_name("SAMPLE_DISC"))         # (the label already)
        self.assertIsNone(P.disc_name("x" * 33))
        # (an emoji is left out and the rest kept, §361: it was None before)
        self.assertEqual(P.disc_name("発表会 \U0001F483"), "発表会")
        self.assertIsNone(P.disc_name("a\tb"))
        # (the space a Japanese input method types, a no-break space: DECISIONS §171)
        self.assertEqual(P.disc_name("さくら幼稚園\u3000発表会"), "さくら幼稚園 発表会")
        self.assertEqual(P.disc_name("Café\u00a0Noël"), "Café Noël")

    def test_a_name_too_long_is_said(self):
        data = sample_project()
        data["disc"]["label"] = "さくら" * 11
        proj = build_project(data, "/virtual/p.json", check_files=False)
        self.assertIsNone(proj.disc.name)
        self.assertIn("more than 32 characters", " ".join(proj.warnings))
        data["disc"]["label"] = "𠮷田さんの発表会"
        proj = build_project(data, "/virtual/p.json", check_files=False)
        self.assertIn("it has '𠮷'", " ".join(proj.warnings))

    def test_project(self):
        data = sample_project()
        data["disc"]["label"] = "さくら幼稚園 2026"
        proj = build_project(data, "/virtual/p.json", check_files=False)
        self.assertEqual((proj.disc.label, proj.disc.name), ("2026", "さくら幼稚園 2026"))
        self.assertIn("disc.label normalised to '2026'", proj.warnings)
        self.assertIn("a computer shows 'さくら幼稚園 2026'", " ".join(proj.warnings))
        data["disc"]["label"] = "SAMPLE_DISC"
        proj = build_project(data, "/virtual/p.json", check_files=False)
        self.assertIsNone(proj.disc.name)

    def test_dvd_image(self):
        disc = os.path.join(self.tmp, "disc")
        fake_video_ts(disc)
        out = os.path.join(self.tmp, "d.iso")
        info = iso.make_iso(disc, out, "SAKURA_2026", "builtin", udf_name="さくら幼稚園 発表会")
        self.assertEqual(info["volume_names"], {"iso9660": "SAKURA_2026",
                                                "udf_volume": "SAKURA_2026",
                                                "udf_logical": "さくら幼稚園 発表会"})
        self.assertEqual(info["warnings"], [])

    def test_dvd_image_ends_on_an_ecc_block(self):
        # an image ends on a whole 16-sector ECC block (DECISIONS §203)
        disc = os.path.join(self.tmp, "disc")
        fake_video_ts(disc)
        out = os.path.join(self.tmp, "e.iso")
        iso.make_iso(disc, out, "SAKURA_2026", "builtin")
        self.assertEqual(os.path.getsize(out) % (16 * 2048), 0)
        self.assertEqual(discimage.plan_dvd(disc)["total"] * 2048, os.path.getsize(out))

    def test_bluray_image(self):
        bd = os.path.join(self.tmp, "bd")
        os.makedirs(os.path.join(bd, "BDMV"))
        with open(os.path.join(bd, "BDMV", "index.bdmv"), "wb") as f:
            f.write(b"INDX0200")
        out = os.path.join(self.tmp, "b.iso")
        discimage.write_bluray(bd, out, "SAKURA_2026", udf_label="発表会")
        self.assertEqual(discimage.volume_names(out)["udf_logical"], "発表会")


if __name__ == "__main__":
    unittest.main()
