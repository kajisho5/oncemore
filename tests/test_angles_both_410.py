"""1.6.26 (DECISIONS §410): the app's angles (§403) and the Blu-ray's
(§404) together. One project, a title with an angle and a menu with an
`angle:2` button, builds a DVD and a Blu-ray: the DVD's button sets the
angle (libdvdnav), the Blu-ray carries the angle as a clip of its own
(libbluray) and its angle button stays where it is with a warning, since
bdmvkit 0.12.0 has no navigation command that changes angle."""

import inspect
import json
import os
import shutil
import tempfile
import unittest

from oncemore import bdmenu, bluray
from oncemore._vendor.bdmvkit import hdmv
from oncemore._vendor.bdmvkit import program as bd_program
from oncemore._vendor.bdmvkit.errors import BdmvError
from oncemore.project import build_project

from .helpers import ROOT, have, json_lines, run_cli
from .test_bd_angles import make_video

try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except Exception:  # pragma: no cover
    LIBBLURAY = None

try:
    from . import dvdnav_sim
    LIBDVDNAV = dvdnav_sim.load_library()
except Exception:  # pragma: no cover
    LIBDVDNAV = None


def data(fmt):
    return {"version": 1,
            "disc": {"label": "ANGLES", "standard": "NTSC", "aspect": "16:9", "format": fmt,
                     "first_play": "menu:main"},
            "titles": [{"id": "one", "source": "a.mp4", "chapters": [0, 2],
                        "angles": ["b.mp4"]}],
            "menus": [{"id": "main", "buttons": [
                {"id": "cam2", "label": "CAMERA 2", "x": 100, "y": 100, "action": "angle:2"},
                {"id": "play", "label": "PLAY", "x": 100, "y": 200, "action": "title:one"}]}]}


class TestBdmvkitHasNoAngleCommand(unittest.TestCase):
    """Why a Blu-ray's angle button does nothing: bdmvkit 0.12.0 writes
    angles but takes no action that changes one. When a later bdmvkit takes
    one, these fail, and the button can be made to work."""

    def test_no_angle_action(self):
        self.assertEqual(bd_program.parse_action("angle:2"), ("angle", "2", None))
        prog = bluray.program(build_project(data("bluray"), "/virtual/project.oncemore.json",
                                            check_files=False))
        prog.menus[0].buttons[0].action = "angle:2"
        with self.assertRaisesRegex(BdmvError, "'angle:2' leads nowhere"):
            prog.check()

    def test_set_stream_without_angle(self):
        self.assertEqual(list(inspect.signature(hdmv.set_streams).parameters),
                         ["audio", "subtitle"])
        self.assertFalse([n for n in dir(hdmv) if "angle" in n.lower()])

    def test_the_warning_says_why(self):
        p = build_project(data("bluray"), "/virtual/project.oncemore.json", check_files=False)
        warn = [w for w in bdmenu.unsupported(p) if "angle" in w]
        self.assertEqual(len(warn), 1, warn)
        self.assertIn("no command that changes angle", warn[0])
        self.assertIn("the remote's Angle key", warn[0])
        self.assertNotIn("has none of", warn[0])     # (a Blu-ray has angles now, §404)

    def test_said_alike_in_the_docs(self):
        for name, said in (("README.md", "bdmvkit 0.12.0 has no navigation command that changes angle"),
                           ("README.ja.md", "bdmvkit 0.12.0 にはアングルを変えるナビゲーションコマンドがない"),
                           (os.path.join("oncemore", "gui", "static", "manual-en.md"),
                            "On a Blu-ray such a\n  button does nothing"),
                           (os.path.join("oncemore", "gui", "static", "manual-ja.md"),
                            "Blu-ray ではこのボタンは何もしません")):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                text = f.read()
            self.assertIn(said, text, name)
            self.assertNotIn("Blu-ray has no angles", text, name)
            self.assertNotIn("Blu-ray にはアングルがない", text, name)


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestBothFormats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from oncemore.tools import has_drawtext
        if not has_drawtext():
            raise unittest.SkipTest("ffmpeg without drawtext")
        cls.tmp = d = tempfile.mkdtemp(prefix="oncemore-angles-410-")
        make_video(os.path.join(d, "a.mp4"), 4, "testsrc2", 440)
        make_video(os.path.join(d, "b.mp4"), 4, "smptebars", 660)
        cls.built = {}
        for fmt in ("dvd", "bluray"):
            with open(os.path.join(d, "project.oncemore.json"), "w") as f:
                json.dump(data(fmt), f)
            out = os.path.join(d, f"out-{fmt}")
            cls.built[fmt] = (out,) + run_cli("--json", "build", d, "-o", out, "--format", fmt,
                                              "--fast")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def result(self, fmt):
        out, rc, stdout, stderr = self.built[fmt]
        self.assertEqual(rc, 0, stderr + stdout)
        warns = [e["message"] for e in json_lines(stdout) if e.get("level") == "warn"]
        return out, warns

    def test_dvd(self):
        out, warns = self.result("dvd")
        self.assertEqual(warns, [])
        self.assertTrue(os.path.isfile(os.path.join(out, "VIDEO_TS", "VTS_01_0.IFO")))

    @unittest.skipUnless(LIBDVDNAV, "libdvdnav not installed")
    def test_dvd_angle_button(self):
        out, _ = self.result("dvd")
        with dvdnav_sim.DvdSim(out, LIBDVDNAV) as d:
            self.assertEqual(d.num_angles(1), 2)
            d.wait_menu()
            d.activate(1)                                        # CAMERA 2
            d.activate(2)                                        # PLAY
            self.assertEqual(d.wait_title(), (1, 1))
            self.assertEqual(d.angle(), (2, 2))

    def test_blu_ray(self):
        out, warns = self.result("bluray")
        streams = sorted(os.listdir(os.path.join(out, "BDMV", "STREAM")))
        self.assertEqual(len(streams), 4, streams)     # the title, its angle, the menu, the black (§488)
        said = [w for w in warns if "angle" in w]
        self.assertEqual(len(said), 1, warns)
        self.assertIn("'cam2': angle:2 picks an angle", said[0])
        self.assertNotIn("left out", " ".join(warns))

    @unittest.skipUnless(LIBBLURAY, "libbluray not installed")
    def test_blu_ray_angles(self):
        out, _ = self.result("bluray")
        with bluray_sim.Disc(LIBBLURAY, out) as disc:
            disc.info()
            self.assertEqual(disc.angles(1), 2)


if __name__ == "__main__":
    unittest.main()
