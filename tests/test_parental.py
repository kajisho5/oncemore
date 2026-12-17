"""No parental lock (DECISIONS §242): the public descriptions lay out a
DVD's parental management table but not what its masks mean, so oncemore
writes none and says so in both READMEs; the project has no key for it,
and one given is refused as unknown, not ignored."""

import json
import os
import unittest

from oncemore.errors import ProjectError
from oncemore.project import build_project

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class TestParental(unittest.TestCase):
    def test_readme_says_why(self):
        en = read("README.md").split("## Known limitations")[1]
        self.assertIn("No parental lock", en)
        self.assertIn("VMG_PTL_MAIT", en)
        ja = read("README.ja.md").split("## 既知の制限")[1]
        self.assertIn("ペアレンタルロックなし", ja)
        self.assertIn("VMG_PTL_MAIT", ja)

    def test_no_key_and_refused(self):
        schema = read(os.path.join("schema", "project.schema.json"))
        self.assertNotIn("parental", schema.lower())
        with self.assertRaises(ProjectError) as cm:
            build_project({"version": 1, "disc": {"label": "T", "standard": "NTSC", "aspect": "16:9",
                                                  "parental_level": 4},
                           "titles": [{"id": "t", "source": "a.mp4"}]},
                          "/x/project.oncemore.json", check_files=False)
        self.assertEqual(json.loads(json.dumps(cm.exception.issues))[0]["path"], "disc.parental_level")


if __name__ == "__main__":
    unittest.main()
