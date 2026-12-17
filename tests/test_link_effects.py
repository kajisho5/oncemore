"""Link transitions oncemore makes itself (`transition_effect`, DECISIONS
§246): a menu's picture going into the next menu's (or into black), made
before the build and then played like a link transition video."""

import glob
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import graph, settings, tools
from oncemore.errors import ProjectError
from oncemore.project import build_project

from .helpers import json_lines, run_cli
from .test_e2e import LIBDVDNAV, SKIP_REASON, TOOLS_OK
from .test_bluray import LIBBLURAY, ffmpeg_has_x264

try:
    from . import dvdnav_sim
except Exception:  # pragma: no cover
    dvdnav_sim = None
try:
    from . import bluray_sim
except Exception:  # pragma: no cover
    bluray_sim = None


def project_data(**back):
    return {
        "version": 1,
        "disc": {"label": "LINK_FX", "standard": "NTSC", "aspect": "16:9",
                 "first_play": "menu:main"},
        "titles": [{"id": "one", "source": "a.mp4", "end_action": "menu:main"}],
        "menus": [
            {"id": "main", "background_color": "#0000FF", "buttons": [
                {"id": "sub", "label": "SUB", "x": 100, "y": 150, "action": "menu:sub",
                 "transition_effect": "wipeleft"}]},
            {"id": "sub", "background_color": "#FF0000", "buttons": [
                dict({"id": "play", "label": "PLAY", "x": 100, "y": 150, "action": "title:one",
                      "transition_effect": "fadeblack", "transition_duration": 0.5}, **back)]}],
    }


def make(d, **back):
    subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30000/1001:duration=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest",
                    os.path.join(d, "a.mp4")], check=True)
    with open(os.path.join(d, "project.oncemore.json"), "w") as f:
        json.dump(project_data(**back), f)


class TestModel(unittest.TestCase):
    def load(self, d):
        return build_project(d, "/x/project.oncemore.json", check_files=False)

    def test_loaded(self):
        p = self.load(project_data())
        b = p.menus[1].buttons[0]
        self.assertEqual((b.transition_effect, b.transition_duration, b.transition),
                         ("fadeblack", 0.5, None))
        self.assertEqual(p.menus[0].buttons[0].transition_duration, 1.0)
        self.assertEqual(len(p.link_effects), 2)
        self.assertEqual(p.link_transitions, [])        # (none made yet)
        # the flowchart names the effect
        edges = graph.build(p)["edges"]
        self.assertIn("wipeleft", [e.get("transition") for e in edges])

    def test_refused(self):
        for back, why in (({"transition": "x.mp4"}, "not both"),
                          ({"action": "stop"}, "needs a link")):
            with self.assertRaises(ProjectError) as e:
                self.load(project_data(**back))
            self.assertIn(why, str(e.exception.issues))
        with self.assertRaises(ProjectError):
            self.load(project_data(transition_effect="swirl"))       # (not one of ours)


@unittest.skipUnless(TOOLS_OK, SKIP_REASON)
class TestOnADvd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not tools.has_drawtext():
            raise unittest.SkipTest("ffmpeg without drawtext")
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-linkfx-")
        make(cls.tmp)
        cls.out = os.path.join(cls.tmp, "dvd")
        cls.rc, cls.stdout, cls.stderr = run_cli("--json", "build", cls.tmp, "-o", cls.out,
                                                 "--fast")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)

    def test_made_once_and_encoded(self):
        steps = [e.get("message", "") for e in json_lines(self.stdout) if e["event"] == "step"]
        self.assertEqual(len([m for m in steps if m.startswith("Making transition")]), 2)
        self.assertEqual(len([m for m in steps if m.startswith("Encoding transition")]), 2)
        made = glob.glob(os.path.join(settings.cache_dir(self.tmp), "linkfx", "*.mkv"))
        self.assertEqual(len(made), 2)

    def test_the_wipe_goes_from_one_menu_to_the_other(self):
        made = {}
        for path in glob.glob(os.path.join(settings.cache_dir(self.tmp), "linkfx", "*.mkv")):
            info = json.loads(subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json",
                 path], check=True, capture_output=True).stdout)
            made[round(float(info["format"]["duration"]), 1)] = path

        def rgb(path, t, x):
            return subprocess.run(
                ["ffmpeg", "-v", "error", "-ss", str(t), "-i", path, "-frames:v", "1", "-vf",
                 f"crop=1:1:{x}:400,format=rgb24", "-f", "rawvideo", "-"],
                check=True, capture_output=True).stdout
        wipe = made[1.0]
        first, mid_left, mid_right, last = (rgb(wipe, 0, 400), rgb(wipe, 0.5, 50),
                                            rgb(wipe, 0.5, 800), rgb(wipe, 0.95, 400))
        self.assertGreater(first[2], 200)                  # blue: the main menu
        self.assertGreater(last[0], 200)                   # red: the sub menu
        # half way the sub menu has come in from the right, wiping to the left
        self.assertNotEqual(mid_left[0] > 200, mid_right[0] > 200)
        black = rgb(made[0.5], 0.35, 400)                  # into black for the title
        self.assertLess(max(black), 40)

    @unittest.skipUnless(LIBDVDNAV, "libdvdnav not installed")
    def test_buttons_play_their_transition(self):
        MAIN, SUB, TO_SUB, TO_ONE = 1, 2, 3, 4                # menu PGCs
        with dvdnav_sim.DvdSim(self.out, LIBDVDNAV) as d:
            self.assertEqual(d.wait_menu(), MAIN)
            n = len(d.cells)
            d.activate(1)
            self.assertEqual(d.wait_menu(), SUB)
            self.assertEqual(d.cells[n:], [("vtsm", TO_SUB, 1), ("vtsm", SUB, 1)])
            n = len(d.cells)
            d.activate(1)
            seen, menu = d.trace_until_menu()
            self.assertEqual((seen, menu), ([(1, 1)], MAIN))
            self.assertEqual(d.cells[n], ("vtsm", TO_ONE, 1))

    def test_again_from_the_cache(self):
        rc, stdout, stderr = run_cli("--json", "build", self.tmp, "-o",
                                     os.path.join(self.tmp, "dvd2"), "--fast")
        self.assertEqual(rc, 0, stderr + stdout)
        steps = [e.get("message", "") for e in json_lines(stdout) if e["event"] == "step"]
        self.assertFalse([m for m in steps if m.startswith("Making transition")])
        self.assertTrue([m for m in steps if m == "Menu 'main' unchanged (cached)"], steps)


@unittest.skipUnless(ffmpeg_has_x264() and LIBBLURAY, "needs ffmpeg with libx264 and libbluray")
class TestOnABluray(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not tools.has_drawtext():
            raise unittest.SkipTest("ffmpeg without drawtext")
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-bdlinkfx-")
        make(cls.tmp)
        cls.out = os.path.join(cls.tmp, "bd")
        cls.rc, cls.stdout, cls.stderr = run_cli("--json", "build", cls.tmp, "-o", cls.out,
                                                 "--format", "bluray", "--fast")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_plays_through_the_transitions(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        with bluray_sim.Disc(LIBBLURAY, self.out) as disc:
            # titles: one, main, sub, then the two transitions
            self.assertEqual(disc.info()["titles"], 5)
            lengths = sorted(round(disc.playlist(n)["duration"], 1) for n in (4, 5))
            self.assertEqual(lengths, [0.5, 1.0])
            events = [e for e in disc.play(keys=("enter", "enter"))
                      if e[0] in ("title", "key") and e[1] != 0xFFFF]
        self.assertEqual(events[:6], [("title", 2), ("key", "enter"), ("title", 4), ("title", 3),
                                      ("key", "enter"), ("title", 5)])


if __name__ == "__main__":
    unittest.main()
