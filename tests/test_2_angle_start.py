"""A DVD camera is chosen before play or at a switch point (§403)."""
import os
import unittest

from oncemore import tools

from .test_2_overlap_576 import Overlap


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class AngleStart(Overlap):
    def test_dvd_choice_and_link(self):
        d = self.disc([dict(id="camera", label="CAM2", action="angle:2", x=70, y=120, size=22),
                       dict(id="play", label="PLAY", action="title:t1", x=70, y=230, size=22)])
        self.video(os.path.join(d, "media", "second.mp4"), seconds=4)
        p = self.read(d)
        p["titles"][0]["angles"] = ["media/second.mp4"]
        self.write(d, p)
        with self.page(self.serve(d), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("select('title', 't1')")
            pg.wait_for_selector("#angle-start", state="attached")
            self.assertIn("切り替え点", pg.inner_text("#angle-start"))
            self.assertIn("再生", pg.inner_text("#angle-start"))
            self.assertEqual(pg.locator("[data-angle-link]").count(), 1)
            pg.click("[data-angle-link]")
            pg.wait_for_function("() => document.activeElement.matches('select[data-k=action]')")
            self.assertEqual(pg.evaluate("document.activeElement.value"), "angle:2")
            self.assertEqual(pg.evaluate("curMenu().id"), "top")
            self.assertEqual(pg.evaluate("curMenu().buttons[1].action"), "title:t1")
            pg.evaluate("P().disc.format='bluray'; select('title', 't1')")
            self.assertEqual(pg.locator("#angle-start, [data-angle-link]").count(), 0)
