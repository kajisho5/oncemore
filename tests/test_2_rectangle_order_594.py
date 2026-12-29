"""A rectangle on either side of a picture, in the app and the export (§511)."""
from pathlib import Path
import shutil
import unittest

from .test_2_sound_page import Pages


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class RectangleOrder(Pages):
    def test_across_pictures(self):
        d, p = self.show(seconds=3)
        self.ffmpeg("-f", "lavfi", "-i", "color=red:s=640x360", "-frames:v", 1, Path(d, "media", "red.png"))
        p["disc"]["first_play"] = "menu:top"
        p["menus"] = [dict(id="top", shapes=[
            dict(x=0, y=50, w=480, h=110, color="#00000080"),
            dict(x=300, y=50, w=100, h=70, color="#0000FF", above_images=True)],
            texts=[dict(x=70, y=78, text="Chapter 01", size=36)],
            images=[dict(file="media/red.png", x=0, y=0, w=720, h=480)],
            buttons=[dict(id="a", label="Play", x=210, y=320, action="title:t1")])]
        self.write(d, p)
        with self.page(self.serve(d), lang="ja-JP", size=(1360, 900)) as pg:
            pg.evaluate("select('menu','top');showRight('layers')")
            row = pg.locator('[data-lk="shape"][data-li="0"]')
            row.locator(".nm").click()
            self.assertIn("最前面へ", pg.inner_text("#inspector"))
            self.assertTrue(row.locator('[data-lmove="1"]').is_disabled())

            def move(command):
                pg.evaluate("command => window.oncemoreCommand(command)", command)
                return pg.evaluate("curMenu().shapes.map(x => [x.x, !!x.above_images])")

            self.assertEqual(move("bring_forward"), [[0, True], [300, True]])
            self.assertEqual(move("bring_front"), [[300, True], [0, True]])
            self.assertEqual(pg.evaluate("S.element.i"), 1)
            self.assertEqual(move("send_back"), [[300, True], [0, False]])
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curMenu().shapes.map(x => x.above_images)"), [True, True])
            self.assertIn("画像の手前の長方形 (2)", pg.inner_text("#layers"))
            self.saved(pg)
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "-o", out)
        # The translucent rectangle darkens both the picture and the blue rectangle.
        for x, channel in ((40, 0), (350, 2)):
            pixel = self.ffmpeg("-i", Path(out, "menus", "top.png"), "-vf", f"scale=720:480,crop=2:2:{x}:100",
                                "-frames:v", 1, "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
            self.assertTrue(100 < pixel[channel] < 155, pixel[:3])
