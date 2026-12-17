"""Key frames on a menu's texts and pictures (`animate.keys`, DECISIONS
§247): an object moves and fades between key frames, in and out again."""

import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import bdmenu, tools
from oncemore.errors import ProjectError
from oncemore.menu import MenuBuilder, _keyed, animated, key_opacity

from .helpers import have
from . import test_menuanimate as base
from .test_menuanimate import data, project

KEYS = [{"t": 0, "dx": -300, "opacity": 0}, {"t": 0.6}, {"t": 1.2},
        {"t": 1.8, "dy": 150, "opacity": 0}]


class TestModel(unittest.TestCase):
    def test_loaded(self):
        p = project(data(images=[{"file": "a.png", "x": 300, "y": 200, "w": 100, "h": 100,
                                   "animate": {"keys": KEYS}}],
                         texts=[{"text": "Hi", "x": 10, "y": 10, "animate": {"keys": KEYS}}]))
        m = p.menus[0]
        a = m.images[0].animate
        self.assertEqual(a.keys, ((0.0, -300, 0, 0.0), (0.6, 0, 0, 1.0), (1.2, 0, 0, 1.0),
                                  (1.8, 0, 150, 0.0)))
        self.assertEqual((a.start, a.end), (0.0, 1.8))
        self.assertEqual(m.texts[0].animate.keys, a.keys)
        self.assertTrue(animated(m))
        # (the loop-point reminder counts to the last key frame)
        self.assertIn("set its loop point to 1.8 s", " ".join(p.warnings))

    def test_refused(self):
        for keys, more, why in (([{"t": 1}, {"t": 1, "dx": 5}], {}, "later than the one"),
                                (KEYS, {"fade": True}, "not with fade")):
            with self.assertRaises(ProjectError) as e:
                project(data(images=[{"file": "a.png", "x": 0, "y": 0, "w": 50, "h": 50,
                                      "animate": {"keys": keys, **more}}]))
            self.assertIn(why, str(e.exception.issues))
        p = project(data(images=[{"file": "a.png", "x": 0, "y": 0, "w": 50, "h": 50,
                                  "animate": {"keys": [{"t": 0}, {"t": 2}]}}]))
        self.assertIsNone(p.menus[0].images[0].animate)
        self.assertIn("neither move nor fade", " ".join(p.warnings))

    def test_expressions(self):
        keys = ((1.0, 10, 0, 0.0), (3.0, 30, 0, 1.0))
        expr = _keyed(keys, 1)
        for t, want in ((0, 10), (1, 10), (2, 20), (3, 30), (9, 30)):
            got = eval(expr.replace("if(", "_if(").replace("lt(", "_lt(")
                       .replace("clip(", "_clip("),
                       {"t": t, "_if": lambda c, a, b: a if c else b,
                        "_lt": lambda a, b: a < b,
                        "_clip": lambda v, lo, hi: max(lo, min(hi, v))})
            self.assertAlmostEqual(got, want)
        self.assertEqual([key_opacity(keys, t) for t in (0, 2, 5)], [0.0, 0.5, 1.0])

    def test_hd_scaled(self):
        p = project(data(images=[{"file": "a.png", "x": 0, "y": 0, "w": 50, "h": 50,
                                  "animate": {"keys": KEYS}}]))
        hd = bdmenu.scale_menu(p.menus[0], p.disc, lambda path: {"width": 50, "height": 50})
        keys = hd.images[0].animate.keys
        self.assertEqual(keys[0][1], round(-300 * 1920 / 720))
        self.assertEqual(keys[-1][2], round(150 * 1080 / 480))


@unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
class TestRenderedKeys(unittest.TestCase):
    setUp = base.TestRendered.setUp
    builder = base.TestRendered.builder
    frames = base.TestRendered.frames

    def test_picture_in_and_out(self):
        mb, m, p = self.builder(data(duration=2.4, images=[{
            "file": self.white, "x": 400, "y": 200, "w": 100, "h": 100,
            "animate": {"keys": KEYS}}]))
        at, count = self.frames(mb, m)
        self.assertGreaterEqual(count, 65)
        self.assertLess(at(0.0, 150, 250), 20)             # far left, and clear
        mid = at(0.3, 300, 250)                            # half way in, half clear
        self.assertGreater(mid, 60)
        self.assertLess(mid, 200)
        self.assertGreater(at(0.9, 450, 250), 230)         # where it is placed
        self.assertLess(at(1.5, 450, 380), 20)
        low = at(1.5, 450, 330)                            # going down, fading out
        self.assertGreater(low, 60)
        self.assertLess(low, 200)
        self.assertLess(at(2.3, 450, 250), 20)             # gone
        self.assertLess(at(2.3, 450, 400), 20)

    @unittest.skipUnless(tools.has_drawtext(), "needs ffmpeg with drawtext")
    def test_text_moves(self):
        from oncemore.menu import find_font
        d = data(texts=[{"text": "████", "x": 300, "y": 300, "size": 60, "color": "#FFFFFF",
                         "animate": {"keys": [{"t": 0, "dy": -200}, {"t": 1},
                                              {"t": 1.5, "opacity": 0.5}]}}])
        p = project(d, os.path.join(self.tmp, "project.oncemore.json"))
        m = p.menus[0]
        m.buttons = []
        mb = MenuBuilder(p, self.tmp, font=find_font(None, "████"))
        at, _ = self.frames(mb, m)
        self.assertGreater(at(0.0, 330, 120), 200)          # starts 200 higher, opaque
        self.assertLess(at(0.0, 330, 320), 20)
        self.assertGreater(at(1.1, 330, 320), 200)          # at its place
        half = at(1.9, 330, 320)                            # then half clear
        self.assertGreater(half, 90)
        self.assertLess(half, 170)


if __name__ == "__main__":
    unittest.main()
