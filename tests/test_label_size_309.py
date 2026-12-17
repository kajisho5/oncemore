"""§309: chapter-menu labels down to size 2, drawn for real.

The schema's floor was 6 (§228), the number the person asked for, not a
limit of the format. At size 1 the letters draw no pixel and the build
stops ("label ... is empty"), so the floor is 2: these tests draw labels
of 2 with the real ffmpeg and fonts, and check that 1 is refused before a
build starts."""
import json
import os
import shutil
import tempfile
import unittest

from oncemore import project as P
from oncemore.errors import ProjectError
from tests.test_e2e import run_cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is needed")
class TestSmallLabels(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-label2-")
        rc, _, err = run_cli("init", "small", cwd=cls.tmp)
        assert rc == 0, err
        cls.path = os.path.join(cls.tmp, "small", "project.oncemore.json")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def project(self, size):
        with open(self.path) as f:
            data = json.load(f)
        cm = data["titles"][0].setdefault("auto_chapter_menu", {"id": "chapters", "back": "menu:main"})
        cm["label_size"] = size
        with open(self.path, "w") as f:
            json.dump(data, f)
        return P.load_project(self.path), cm["id"]

    def test_two_is_drawn(self):
        from oncemore import menu as menu_mod
        project, mid = self.project(2)
        menu = project.menu(mid)
        labelled = [b for b in menu.buttons if b.thumb and b.label]
        self.assertTrue(labelled)
        self.assertEqual({b.size for b in labelled}, {2})
        mb = menu_mod.MenuBuilder(project, os.path.join(self.tmp, "work"))
        for b in labelled:
            self.assertIsNotNone(mb.measure(menu.id, b).bbox(), b.id)

    def test_one_is_refused(self):
        with self.assertRaises(ProjectError):
            self.project(1)


class TestSchemas(unittest.TestCase):
    def test_floor(self):
        for rel in ("schema/project.schema.json", "oncemore/project.schema.json"):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                props = json.load(f)["$defs"]["chapter_menu"]["properties"]
            self.assertEqual(props["label_size"]["minimum"], 2, rel)


if __name__ == "__main__":
    unittest.main()
