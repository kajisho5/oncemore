"""The check of a disc's menus draws all their letters with one ffmpeg, and
says what it said before (DECISIONS §481)."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import build, menu, project

HAS = shutil.which("ffmpeg") and shutil.which("ffprobe")


@unittest.skipUnless(HAS, "needs ffmpeg")
class TestCheckTogether(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-481-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        size = {"x": 120, "size": 24}
        menus = [
            {"id": "main", "texts": [{"text": "Recital", "x": 120, "y": 60, "size": 40},
                                     {"text": "past the right edge", "x": 600, "y": 100, "size": 30},
                                     {"text": "nearly all past the edge", "x": 715, "y": 130, "size": 30}],
             "buttons": [{"id": "a", "label": "Play", "y": 160, "action": "title:t1", **size},
                         {"id": "b", "label": "二曲目", "y": 220, "action": "menu:more", **size},
                         {"id": "c", "label": "Turned", "y": 290, "rotate": 20, "action": "title:t1", **size},
                         {"id": "d", "label": "Low", "y": 440, "action": "title:t1", **size}]},
            {"id": "more", "buttons": [
                {"id": f"m{k}", "label": f"Player {k}", "y": 80 + 40 * k, "action": "title:t1", **size}
                for k in range(8)]}]
        self.path = os.path.join(self.dir, "project.oncemore.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "T", "standard": "NTSC", "aspect": "4:3",
                                               "first_play": "menu:main"},
                       "titles": [{"id": "t1", "source": "t1.mp4"}], "menus": menus}, f)

    def check(self, together=True):
        """(issues, warnings, the programs started that draw)"""
        p = project.load_project(self.path, check_files=False)
        real, drawn = subprocess.run, []

        def run(cmd, *a, **k):
            if "rawvideo" in cmd:
                drawn.append(cmd)
            return real(cmd, *a, **k)

        with mock.patch.object(subprocess, "run", run):
            if together:
                return (*build.menu_checks(p, menu.find_font()), drawn)
            with mock.patch.object(menu.MenuBuilder, "glyphs_together", lambda self, items: None):
                return (*build.menu_checks(p, menu.find_font()), drawn)

    def test_the_letters_of_every_menu_with_one_program(self):
        issues, warnings, few = self.check()
        apart = self.check(together=False)
        self.assertEqual((issues, warnings), apart[:2])
        self.assertEqual(len(warnings), 3, warnings)
        # (3 texts and 11 labels, each as it stands and from the corner, and the turned
        # one; the other program turns that one's frame)
        self.assertEqual(["concat=n=29" in " ".join(c) for c in few], [True, False])
        self.assertGreater(len(apart[2]), 20)

    def test_a_blu_ray_s_pictures_a_few_at_a_time(self):
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        data["disc"].update({"format": "bluray", "aspect": "16:9"})
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        p = project.load_project(self.path, check_files=False)
        drawn = []
        with mock.patch.object(menu.MenuBuilder, "_draw_together", lambda self, todo: drawn.append(len(todo))):
            menu.MenuBuilder(p, self.dir).glyphs_together(
                [(f"n{k}", f"Name {k}", p.menus[0].buttons[0]) for k in range(30)])
        self.assertEqual(sum(drawn), 30)
        self.assertLessEqual(max(drawn) * p.disc.width * p.disc.height, 24 << 20)


if __name__ == "__main__":
    unittest.main()
