"""A Blu-ray pop-up menu with all of its menu: texts, pictures and shapes
outside the buttons come too (`popup_shows: "all"`, DECISIONS §248)."""

import json
import os
import shutil
import struct
import subprocess
import tempfile
import unittest

from oncemore import bdmenu, png4
from oncemore.project import build_project

from .helpers import run_cli
from .test_bluray import LIBBLURAY, ffmpeg_has_x264

try:
    from . import bluray_sim
except Exception:  # pragma: no cover
    bluray_sim = None


def segments(data):
    out = []
    while data:
        kind, size = data[10], struct.unpack(">H", data[11:13])[0]
        out.append((kind, data[13:13 + size]))
        data = data[13 + size:]
    return out


def button_count(ics):
    """The number of buttons of the pop-up composition's one page (one
    button in each overlap group)."""
    # (video descriptor 5, composition descriptor 3, sequence 1, length 3,
    # stream model 1, (pop-up: no time-out fields) 10, user time-out 3,
    # pages 1, page id / version 2, UO mask 8, in / out effects 2 + 2,
    # frame rate 1, default selected 2, default activated 2, palette 1)
    return ics[5 + 3 + 1 + 3 + 1 + 10 + 3 + 1 + 2 + 8 + 4 + 1 + 2 + 2 + 1]


class TestDecorations(unittest.TestCase):
    def test_pieces_outside_the_buttons(self):
        W, H = 20, 10
        look = bytearray(W * H * 4)

        def dot(x, y):
            look[(y * W + x) * 4:(y * W + x) * 4 + 4] = bytes((255, 255, 255, 255))
        for x in range(2, 6):
            dot(x, 1)                        # a text above the button
        dot(15, 5)                           # a picture beside it
        for x in range(8, 12):
            dot(x, 5)                        # (inside the button: the button's own)
        rects = [(7, 4, 12, 6)]
        pieces = bdmenu.decorations(bytes(look), rects, W, H)
        self.assertEqual(sorted(pieces), [(2, 1, 5, 1), (15, 5, 15, 5)])
        for x0, y0, x1, y1 in pieces:
            for bx0, by0, bx1, by1 in rects:
                self.assertTrue(x1 < bx0 or x0 > bx1 or y1 < by0 or y0 > by1)
        self.assertEqual(bdmenu.decorations(bytes(W * H * 4), rects, W, H), [])

    def test_more_buttons_only_with_all(self):
        b = type("B", (), {"id": "b"})

        def menu(shows):
            return type("M", (), {"id": "m", "buttons": [b], "highlight_color": "#FF0000",
                                  "select_color": "#00FF00", "normal_color": None,
                                  "default_button": None, "button_offset": 0,
                                  "popup_shows": shows})
        canvas = png4.Canvas(1280, 720)
        canvas.fill_rect(600, 600, 699, 639, 1)
        geom = type("G", (), {"id": "b", "rect": (600, 600, 699, 639), "nav": {}, "auto": False})
        look = bytearray(1280 * 720 * 4)
        for x in range(100, 300):
            for y in range(50, 80):
                look[(y * 1280 + x) * 4:(y * 1280 + x) * 4 + 4] = bytes((200, 200, 200, 255))
        for x in range(600, 700):
            look[(610 * 1280 + x) * 4:(610 * 1280 + x) * 4 + 4] = bytes((255, 255, 255, 255))
        buttons = bdmenu.ig_stream(menu("buttons"), [geom], canvas, lambda _: [], 1,
                                   look=bytes(look))
        everything = bdmenu.ig_stream(menu("all"), [geom], canvas, lambda _: [], 1,
                                      look=bytes(look))
        self.assertEqual(button_count(segments(buttons)[0][1]), 1)
        self.assertEqual(button_count(segments(everything)[0][1]), 2)

    def test_project_key(self):
        def menu(**extra):
            return {"version": 1,
                    "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9"},
                    "titles": [{"id": "t", "source": "a.mp4", "remote_menu": "pop"}],
                    "menus": [dict({"id": "pop", "buttons": [
                        {"id": "b", "label": "B", "x": 10, "y": 10, "action": "title:t"}]},
                        **extra)]}
        def shows(d):
            return build_project(d, "/x/p.json", check_files=False).menus[0].popup_shows
        self.assertEqual(shows(menu()), "buttons")
        self.assertEqual(shows(menu(popup_shows="all")), "all")


@unittest.skipUnless(ffmpeg_has_x264() and LIBBLURAY, "needs ffmpeg with libx264 and libbluray")
class TestPopupAllOnTheDisc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from oncemore.tools import has_drawtext
        if not has_drawtext():
            raise unittest.SkipTest("ffmpeg without drawtext")
        cls.tmp = d = tempfile.mkdtemp(prefix="oncemore-popupall-")
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30000/1001:duration=6",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=6",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest",
                        os.path.join(d, "a.mp4")], check=True)
        cls.out = {}
        for shows in ("buttons", "all"):
            menu = {"id": "pop", "background_color": "#203040",
                    "texts": [{"text": "SCENES", "x": 300, "y": 60, "size": 40,
                               "color": "#FFFF00"}],
                    "shapes": [{"x": 80, "y": 360, "w": 560, "h": 8, "color": "#00FFFF"}],
                    "buttons": [{"id": "one", "label": "START", "x": 100, "y": 400,
                                 "action": "chapter:one:1"}]}
            if shows == "all":
                menu["popup_shows"] = "all"
            with open(os.path.join(d, "project.oncemore.json"), "w") as f:
                json.dump({"version": 1,
                           "disc": {"label": "BD_POPALL", "standard": "NTSC", "aspect": "16:9",
                                    "first_play": "title:one"},
                           "titles": [{"id": "one", "source": "a.mp4", "remote_menu": "pop"}],
                           "menus": [menu]}, f)
            out = os.path.join(d, f"out-{shows}")
            rc, stdout, stderr = run_cli("build", d, "-o", out, "--format", "bluray", "--fast")
            if rc:
                raise AssertionError(stderr + stdout)
            cls.out[shows] = out

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def drawn(self, shows):
        with bluray_sim.Disc(LIBBLURAY, self.out[shows]) as disc:
            disc.info()
            events = disc.play(keys=("live:popup",))
        return [d for e in events if e[0] == "menu" for d in e[1] if d[0] == "draw"]

    def test_text_and_shape_come_with_the_buttons(self):
        # the heading (y 60 of 480 -> about 135 of 1080) and the line
        # (y 360 -> 810) drawn with the pop-up; the button (y 400 -> 900) too
        tops = sorted(d[2] for d in self.drawn("all"))
        self.assertTrue(any(100 < y < 180 for y in tops), tops)
        self.assertTrue(any(800 <= y < 830 for y in tops), tops)
        self.assertTrue(any(880 < y < 940 for y in tops), tops)

    def test_buttons_only_by_default(self):
        tops = sorted(d[2] for d in self.drawn("buttons"))
        self.assertTrue(tops)
        self.assertFalse(any(y < 800 for y in tops), tops)

    def test_the_button_still_works(self):
        with bluray_sim.Disc(LIBBLURAY, self.out["all"]) as disc:
            disc.info()
            events = disc.play(keys=("live:popup", "live:down", "live:enter"))
        keys = [e for e in events if e[0] in ("title", "key", "chapter")]
        self.assertIn(("key", "live:enter"), keys)
        after = keys[keys.index(("key", "live:enter")) + 1:]
        # (the arrow key stays on START; Enter plays chapter 1 again)
        self.assertTrue(any(e[0] in ("title", "chapter") for e in after), keys)


if __name__ == "__main__":
    unittest.main()
