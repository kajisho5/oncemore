"""The DVD checker and Split must agree even below 3 Mbit/s."""
import shutil
import unittest
from pathlib import Path

from .test_2_sound import Sounds


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Quality(Sounds):
    def test_warning_before_splitting(self):
        d, p = self.show(seconds=3, disc={"video_bitrate": "2M"})
        with self.page(self.serve(d)) as pg:
            pg.evaluate("runCommand('check')")
            pg.wait_for_selector("#split-disc", timeout=120000)
            self.assertTrue(pg.is_disabled("#split-disc"))
            self.assertIn("Add a chapter", pg.inner_text("#split-note"))
            pg.keyboard.press("Escape")
            pg.evaluate("commit(p => p.titles[0].chapters = ['0','1'])")
            self.saved(pg)
            pg.evaluate("runCommand('check')")
            pg.wait_for_selector("#split-disc:enabled", timeout=120000)
            self.assertIn("fixed bitrate", pg.inner_text("#split-note"))

    def test_low_and_normal_disc(self):
        d, p = self.show(seconds=3)
        p["titles"].append(dict(p["titles"][0], id="t2"))
        for low in (False, True):
            if low:
                p["disc"]["video_bitrate"] = "2M"
            self.write(d, p)
            copy = Path(self.folder(), "show")
            shutil.copytree(d, copy)
            server = self.serve(str(copy))
            status, result = server.call("/api/split_disc", "POST", {"force": False})
            if low:
                self.assertEqual(status, 200, result)
                self.assertEqual(len(result["discs"]), 2)
            else:
                self.assertNotEqual(status, 200, result)
                self.assertFalse(Path(str(copy) + "-disc1").exists())

    def test_long_show_and_full_disc(self):
        d, p = self.show(seconds=3)
        self.ffmpeg("-f", "lavfi", "-i", "color=red:s=160x90", "-frames:v", 1, Path(d, "media", "red.png"))
        for seconds, rate in ((5400, None), (3000, "8M")):
            p["titles"] = [dict(id=key, slideshow=dict(slides=[dict(image="media/red.png", duration=seconds)]))
                           for key in ("t1", "t2")]
            if rate:
                p["disc"]["video_bitrate"] = rate
            self.write(d, p)
            copy = Path(self.folder(), "show")
            shutil.copytree(d, copy)
            server = self.serve(str(copy))
            status, result = server.call("/api/split_disc", "POST", {"force": False})
            self.assertEqual(status, 200, result)
            self.assertEqual(len(result["discs"]), 2)
