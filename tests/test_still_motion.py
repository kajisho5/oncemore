"""A menu with a video or music that plays once and holds its last picture,
buttons live, instead of looping (`still: true` with motion, DECISIONS §219).

The project keys (a video, music, a fade-in or an animation accepted with
`still`; a loop point, buttons waiting for one, or a fade-out refused), what
vtskit and bdmvkit get (the DVD cell's still time, the Blu-ray play item's
still mode, no loop point), the encode (the whole video, not a one-second
clip), the app's field, and discs built and played: a DVD through libdvdnav
(tests/dvdnav_sim.py) and a Blu-ray through libbluray (tests/bluray_sim.py),
each playing the menu once, holding it, and answering its buttons.
"""

import dataclasses
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import bdmenu, bluray, build, menu as menu_module, tools, videots
from oncemore.errors import ProjectError
from oncemore.project import build_project
from oncemore.scaffold import sample_project

from .helpers import ROOT, have, run_cli

try:
    from . import dvdnav_sim
    LIBDVDNAV = dvdnav_sim.load_library()
except Exception:  # pragma: no cover
    LIBDVDNAV = None
try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except Exception:  # pragma: no cover
    LIBBLURAY = None

TOOLS_OK = have("ffmpeg", "ffprobe") and tools.has_drawtext()


def x264():
    if not have("ffmpeg"):
        return False
    out = subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-encoders"],
                         capture_output=True, text=True).stdout
    return "libx264" in out


def project(data):
    return build_project(data, "/virtual/project.oncemore.json", check_files=False)


def codes(cm):
    return [i.get("code") for i in cm.exception.issues]


class TestProjectKeys(unittest.TestCase):
    def test_motion_is_accepted(self):
        for extra in ({"background_video": "media/v.mp4"}, {"audio": "media/a.wav"},
                      {"background_video": "media/v.mp4", "audio": "media/a.wav",
                       "fade_in": 1}):
            d = sample_project()
            d["menus"][0].update(still=True, **extra)
            m = project(d).menus[0]
            self.assertTrue(m.still, extra)
            self.assertEqual(m.loop_point, 0.0, extra)       # (plays once: no second round)
        d = sample_project()
        d["menus"][0]["still"] = True
        d["menus"][0]["texts"][0]["animate"] = {"dx": 40}
        p = project(d)
        self.assertTrue(p.menus[0].still)
        # (what comes in comes in once: no warning that it comes in again)
        self.assertFalse([w for w in p.warnings if "comes in again" in w], p.warnings)

    def test_chapter_menu_with_a_video(self):
        d = sample_project()
        d["titles"][0]["auto_chapter_menu"].update(still=True, background_video="media/v.mp4")
        self.assertTrue(project(d).menu("chapters").still)

    def test_what_cannot_be_held(self):
        for key, value in (("fade_out", 1), ("loop_point", 2)):
            d = sample_project()
            d["menus"][0].update({"still": True, "background_video": "media/v.mp4", key: value})
            with self.assertRaises(ProjectError) as cm:
                project(d)
            self.assertIn("still_moving", codes(cm), key)
            message = " ".join(i["message"] for i in cm.exception.issues)
            self.assertIn("plays once", message)
            self.assertIn(key, message)
        d = sample_project()
        d["menus"][0].update(still=True, fade_in=1, buttons_at_loop=True,
                             background_video="media/v.mp4")
        with self.assertRaises(ProjectError) as cm:
            project(d)
        self.assertIn("still_moving", codes(cm))
        self.assertIn("fade-out", " ".join(i["message"] for i in cm.exception.issues))

    def test_a_timed_hold_given_its_length(self):
        d = sample_project()
        d["menus"][0].update(still=True, background_video="media/v.mp4", loop=2,
                             duration=300, end_action="title:t1")
        with self.assertRaises(ProjectError) as cm:
            project(d)
        self.assertIn("still_too_long", codes(cm))
        d["menus"][0]["duration"] = 12
        self.assertTrue(project(d).menus[0].still)

    def test_a_timed_hold_from_the_video_is_checked_when_read(self):
        d = sample_project()
        d["menus"][0].update(still=True, background_video="media/v.mp4", loop=2,
                             end_action="title:t1")
        p = project(d)
        long, short = (lambda path: {"duration": 600.0}), (lambda path: {"duration": 8.0})
        issues = build.still_holds(p, long)
        self.assertEqual([i["code"] for i in issues], ["still_too_long"])
        self.assertEqual(build.still_holds(p, short), [])
        d["menus"][0]["loop"] = "forever"                  # held until the viewer acts
        self.assertEqual(build.still_holds(project(d), long), [])


class TestWhatTheLibrariesGet(unittest.TestCase):
    def test_dvd_still_time(self):
        d = sample_project()
        d["menus"][0].update(still=True, background_video="media/v.mp4", fade_in=1)
        p = project(d)
        disc = videots.disc_of(p)
        made = videots._menu(p, disc, p.menus[0], "m.mpg", [], None, [], "", "jump cell 1;")
        self.assertEqual(made.still, "infinite")
        self.assertEqual(made.cells, (0.0,))                 # one cell: no loop point
        d["menus"][0].update(loop=2, duration=7.4, end_action="title:t1")
        self.assertEqual(videots.still_time(project(d).menus[0]), 7)

    def test_dvd_encodes_the_whole_video(self):
        d = sample_project()
        d["menus"][0]["still"] = True
        self.assertTrue(menu_module.held_picture(project(d).menus[0]))
        for extra in ({"background_video": "media/v.mp4"}, {"audio": "media/a.wav"},
                      {"fade_in": 1}):
            d["menus"][0].update(extra)
            self.assertFalse(menu_module.held_picture(project(d).menus[0]), extra)

    def test_bluray_program(self):
        d = sample_project()
        d["menus"][0].update(still=True, background_video="media/v.mp4")
        p = project(d)
        prog = bluray.program(p, menus={"main": {"m2ts": "m.m2ts", "still": True,
                                                 "loop_point": 0, "audio": True}})
        main = next(m for m in prog.menus if m.id == "main")
        self.assertEqual((main.still, main.still_time, main.loop_point), (True, None, 0))

    def test_return_warning_points_to_a_back_button(self):
        d = sample_project()
        d["menus"][0]["return_to"] = "chapters"
        (said,) = bdmenu.unsupported(project(d))
        self.assertIn("return_to is for a DVD", said)
        self.assertIn("back button", said)


class TestSaid(unittest.TestCase):
    def read(self, path):
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return f.read()

    def test_app_field_on_every_disc(self):
        app = self.read("oncemore/gui/static/app.js")
        line = next(x for x in app.splitlines() if 'data-k="still"' in x)
        self.assertNotIn("isBD()", line)                     # a Blu-ray menu holds too
        self.assertIn('menu_still: "Hold the picture",', app)
        self.assertIn('menu_still: "絵を止めて見せる",', app)
        self.assertIn("Plays the menu once, then holds its last picture", app)
        self.assertIn("1 回再生し", app)

    def test_docs(self):
        self.assertIn("## 219.", self.read("docs/DECISIONS.md"))
        for path in ("README.md", "README.ja.md", "oncemore/gui/static/manual-en.md",
                     "oncemore/gui/static/manual-ja.md"):
            self.assertIn("§219", self.read(path), path)
        for path in ("schema/project.schema.json", "oncemore/project.schema.json"):
            s = json.loads(self.read(path))["$defs"]
            for kind in ("menu", "chapter_menu"):
                self.assertIn("plays once", s[kind]["properties"]["still"]["description"],
                              (path, kind))


def make_media(d):
    """a.mp4: the title; v.mp4: a 3 s menu video with sound."""
    for name, seconds in (("a.mp4", 2), ("v.mp4", 3)):
        subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-v", "error", "-y",
                        "-f", "lavfi", "-i",
                        f"testsrc2=size=640x360:rate=30000/1001:duration={seconds}",
                        "-f", "lavfi", "-i",
                        f"sine=frequency=440:sample_rate=48000:duration={seconds}",
                        "-c:v", "mpeg4" if not x264() else "libx264", "-c:a", "aac",
                        "-shortest", os.path.join(d, name)], check=True)


def disc_project(menu_extra):
    return {
        "version": 1,
        "disc": {"label": "STILL_MOTION", "standard": "NTSC", "aspect": "16:9",
                 "first_play": "menu:main"},
        "titles": [{"id": "one", "source": "a.mp4", "end_action": "menu:main"}],
        "menus": [dict({"id": "main", "background_video": "v.mp4", "fade_in": 0.5,
                        "still": True, "buttons": [
                            {"id": "play", "label": "PLAY", "x": 100, "y": 150,
                             "action": "title:one"},
                            {"id": "again", "label": "AGAIN", "x": 100, "y": 220,
                             "action": "menu:main"}]}, **menu_extra)],
    }


@unittest.skipUnless(TOOLS_OK and tools.iso_tool()[0] is not None,
                     "needs ffmpeg (drawtext) and an ISO tool")
class TestDvd(unittest.TestCase):
    """A DVD menu with a 3 s video and its sound, `still`: one cell, the
    whole video, held at its end until the viewer acts."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-stillmotion-")
        make_media(cls.tmp)
        with open(os.path.join(cls.tmp, "project.oncemore.json"), "w") as f:
            json.dump(disc_project({}), f)
        cls.out = os.path.join(cls.tmp, "out")
        cls.rc, cls.stdout, cls.stderr = run_cli("build", cls.tmp, "-o", cls.out, "--fast",
                                                 "--keep-work", cwd=cls.tmp)
        # (and one that times out after two plays)
        cls.timed = os.path.join(cls.tmp, "timed")
        os.makedirs(cls.timed)
        for f in ("a.mp4", "v.mp4"):
            shutil.copy(os.path.join(cls.tmp, f), cls.timed)
        with open(os.path.join(cls.timed, "project.oncemore.json"), "w") as f:
            json.dump(disc_project({"loop": 2, "end_action": "title:one"}), f)
        cls.timed_built = run_cli("build", cls.timed, "-o", os.path.join(cls.timed, "out"),
                                  "--fast", cwd=cls.timed)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)

    def test_the_whole_video_is_encoded(self):
        out = subprocess.run([tools.find("ffprobe"), "-v", "error", "-show_entries",
                              "format=duration", "-of", "csv=p=0",
                              os.path.join(self.out, ".work", "menus", "main.mpg")],
                             capture_output=True, text=True, check=True).stdout
        self.assertGreater(float(out), 2.5)

    def test_timed_hold_is_the_videos_length(self):
        data = disc_project({"loop": 2, "end_action": "title:one"})
        p = build_project(data, os.path.join(self.tmp, "project.oncemore.json"))
        self.assertEqual(videots.still_time(p.menus[0]), 3)

    @unittest.skipUnless(LIBDVDNAV, "libdvdnav not installed")
    def test_plays_once_then_holds_with_its_buttons(self):
        with dvdnav_sim.DvdSim(os.path.join(self.out, "VIDEO_TS"), LIBDVDNAV) as d:
            d.skip_stills = False
            self.assertEqual(d.wait_menu(), 1)
            navs = []
            d.run_until(lambda e: (navs.append(e) if e == dvdnav_sim.EV_NAV_PACKET else None)
                        or e == dvdnav_sim.EV_STILL_FRAME, 200_000)
            # the whole 3 s video went by (every VOBU of the menus' VOB, the
            # first one with wait_menu), then its last picture is held until
            # the viewer acts
            with open(os.path.join(self.out, "VIDEO_TS", "VTS_01_0.VOB"), "rb") as f:
                vob = f.read()
            vobus = sum(1 for at in range(0, len(vob), 2048)
                        if vob[at + 38:at + 42] == b"\0\0\1\xbf" and vob[at + 44] == 0)
            self.assertGreaterEqual(vobus, 4)
            self.assertEqual(len(navs) + 1, vobus)
            self.assertEqual(d.stills[-1], ("vtsm", 1, 1, 255))
            held = len(d.stills)
            for _ in range(500):                               # and it does not go on
                d.step()
            self.assertEqual(set(d.stills[held - 1:]), {("vtsm", 1, 1, 255)})
            self.assertEqual(d.cells.count(("vtsm", 1, 1)), 1)  # played once, not again
            self.assertEqual(d.button_count(), 2)
            d.activate(1)                                      # PLAY: its buttons work
            d.wait_title()
            self.assertEqual(d.domain(), "title")


    @unittest.skipUnless(LIBDVDNAV, "libdvdnav not installed")
    def test_timed_plays_holds_and_goes_on(self):
        rc, out, err = self.timed_built
        self.assertEqual(rc, 0, err + out)
        with dvdnav_sim.DvdSim(os.path.join(self.timed, "out", "VIDEO_TS"), LIBDVDNAV) as d:
            d.wait_title(400_000)
            # played, held 3 s (the video's length), twice; then end_action
            self.assertEqual(d.stills, [("vtsm", 1, 1, 3)] * 2)
            self.assertEqual(d.cells[:3], [("vtsm", 1, 1), ("vtsm", 1, 1), ("title", 1, 1)])


@unittest.skipUnless(TOOLS_OK and x264() and LIBBLURAY, "needs ffmpeg with libx264 and libbluray")
class TestBluray(unittest.TestCase):
    """The same menu on a Blu-ray: its play item held (still mode 2), its
    movie object not playing it again; and one with a loop count, held
    for its length (still mode 1) each play."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-stillmotion-bd-")
        make_media(cls.tmp)
        cls.built = {}
        for name, extra in (("held", {}), ("timed", {"loop": 2, "end_action": "title:one"})):
            d = os.path.join(cls.tmp, name)
            os.makedirs(d)
            for f in ("a.mp4", "v.mp4"):
                shutil.copy(os.path.join(cls.tmp, f), d)
            with open(os.path.join(d, "project.oncemore.json"), "w") as f:
                json.dump(disc_project(extra), f)
            out = os.path.join(d, "out")
            cls.built[name] = (out,) + run_cli("build", d, "-o", out, "--format", "bluray",
                                               "--fast", cwd=d)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def disc(self, name):
        out, rc, stdout, stderr = self.built[name]
        self.assertEqual(rc, 0, stderr + stdout)
        return out

    def menu_item(self, out):
        """still mode, still time and length of the menu's playlist (2: the
        title is 1)."""
        with bluray_sim.Disc(LIBBLURAY, out) as disc:
            disc.lib.bd_get_titles(disc.bd, 0, 0)
            p = disc.lib.bd_get_playlist_info(disc.bd, 2, 0)
            t = p.contents
            got = (t.clips[0].still_mode, t.clips[0].still_time, t.duration / 90000)
            disc.lib.bd_free_title_info(p)
        return got

    def test_held_play_item(self):
        mode, time, length = self.menu_item(self.disc("held"))
        self.assertEqual((mode, time), (2, 0))                 # held until the viewer acts
        self.assertGreater(length, 2.5)                        # the whole video

    def test_timed_play_item(self):
        mode, time, length = self.menu_item(self.disc("timed"))
        self.assertEqual((mode, time), (1, 3))                 # held for its length

    def test_plays_once_then_its_buttons(self):
        with bluray_sim.Disc(LIBBLURAY, self.disc("held")) as disc:
            disc.info()
            events = [e for e in disc.play(keys=("enter",))
                      if e[0] in ("title", "playlist", "key", "end") and e[1] != 0xFFFF]
        # the menu's playlist once, then (the player waiting on its held
        # picture) PLAY, and the title
        self.assertEqual(events[:3], [("title", 2), ("playlist", 2), ("key", "enter")])
        self.assertIn(("playlist", 1), events[3:])


if __name__ == "__main__":
    unittest.main()
