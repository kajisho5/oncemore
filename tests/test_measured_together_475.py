"""The labels of a menu are measured by one ffmpeg, not one each, and come out
the same (DECISIONS §475)."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import menu, project

HAS = shutil.which("ffmpeg") and shutil.which("ffprobe")


@unittest.skipUnless(HAS, "needs ffmpeg")
class TestMeasuredTogether(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-475-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        labels = [("Opening", {}), ("二曲目", {"highlight": "underline"}), ("Two\nlines", {}),
                  ("Spaced", {"letter_spacing": 4}), ("Turned", {"rotate": 20}),
                  ("Framed", {"highlight": "frame"})]
        self.path = os.path.join(self.dir, "project.oncemore.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "T", "standard": "NTSC", "aspect": "4:3",
                                               "first_play": "menu:m"},
                       "titles": [{"id": "t1", "source": "t1.mp4"}],
                       "menus": [{"id": "m", "buttons": [
                           {"id": f"b{k}", "label": text, "x": 80, "y": 40 + 65 * k, "size": 24,
                            "action": "title:t1", **more}
                           for k, (text, more) in enumerate(labels)]}]}, f)

    def layout(self, together=True):
        """(the buttons' areas and shapes, the programs started that draw)"""
        p = project.load_project(self.path, check_files=False)
        real, drawn = subprocess.run, []

        def run(cmd, *a, **k):
            if "rawvideo" in cmd:
                drawn.append(cmd)
            return real(cmd, *a, **k)

        work = tempfile.mkdtemp(dir=self.dir)
        one_by_one = mock.patch.object(menu.MenuBuilder, "_measure_together", lambda self, m: None)
        with mock.patch.object(subprocess, "run", run):
            if not together:
                one_by_one.start()
                self.addCleanup(one_by_one.stop)
            geoms = menu.MenuBuilder(p, work).layout(p.menu("m"), [])
        return [(g.id, g.rect, g.nav, [getattr(s, "runs", s) for s in g.shape]) for g in geoms], drawn

    def test_one_program_and_the_same_masks(self):
        together, few = self.layout()
        apart, many = self.layout(together=False)
        self.assertEqual(together, apart)
        self.assertEqual(sum("-filter_complex" in c and "concat=n=6" in c[c.index("-filter_complex") + 1]
                             for c in few), 1)
        # (what is left is the same either way: the spaced label's lines, the turned one's frame)
        self.assertEqual(len(many) - len(few), 6 - 1)

    def test_a_label_off_the_menu_is_said_as_before(self):
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        data["menus"][0]["buttons"][1]["label"] = " "
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        said = []
        for together in (True, False):
            with self.assertRaises(project.ProjectError) as e:
                self.layout(together)
            said.append(str(e.exception))
        self.assertEqual(said[0], said[1])
        self.assertIn("b1", said[0])


if __name__ == "__main__":
    unittest.main()
