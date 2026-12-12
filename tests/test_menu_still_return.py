"""Still menus, the Return key and 16:9 menus' buttons on a DVD (DECISIONS
§213), with vtskit 0.5.0's Menu.still and Menu.up.

The project keys (`still`, `return_to`, on a menu and on a chapter menu),
what oncemore gives vtskit, the encode (a one-second clip for a held menu),
the 16:9 button count said before a build, the simulator's Return key, and a
disc built and played with libdvdnav: a still menu holds with its buttons
working, Return goes to the menu named, a menu without the keys loops as
before.
"""

import dataclasses
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import bdmenu, build, tools, videots
from oncemore.errors import ProjectError
from oncemore.project import build_project
from oncemore.scaffold import sample_project
from oncemore.simulate import Simulator

from .helpers import ROOT, have, run_cli

try:
    from . import dvdnav_sim
    LIBDVDNAV = dvdnav_sim.load_library()
except Exception:  # pragma: no cover
    LIBDVDNAV = None

TOOLS_OK = have("ffmpeg", "ffprobe") and tools.has_drawtext()


def project(data):
    return build_project(data, "/virtual/project.oncemore.json", check_files=False)


def codes(cm):
    return [i.get("code") for i in cm.exception.issues]


class TestProjectKeys(unittest.TestCase):
    def test_defaults_are_off(self):
        p = project(sample_project())
        self.assertEqual([(m.still, m.return_to) for m in p.menus], [(False, None)] * 2)

    def test_still_and_return_to(self):
        d = sample_project()
        d["menus"][0]["still"] = True
        d["titles"][0]["auto_chapter_menu"].update(still=True, return_to="main")
        p = project(d)
        self.assertEqual([(m.id, m.still, m.return_to) for m in p.menus],
                         [("main", True, None), ("chapters", True, "main")])

    def test_still_needs_a_menu_that_does_not_move(self):
        for key, value in (("background_video", "media/v.mp4"), ("audio", "media/a.wav"),
                           ("fade_in", 1), ("fade_out", 1), ("loop_point", 2)):
            d = sample_project()
            d["menus"][0].update({"still": True, key: value})
            with self.assertRaises(ProjectError) as cm:
                project(d)
            self.assertIn("still_moving", codes(cm), key)
        d = sample_project()
        d["menus"][0]["still"] = True
        d["menus"][0]["texts"][0]["animate"] = {"dx": 40}
        with self.assertRaises(ProjectError) as cm:
            project(d)
        self.assertIn("still_moving", codes(cm))

    def test_a_timed_still_holds_at_most_254_s(self):
        d = sample_project()
        d["menus"][0].update(still=True, loop=2, duration=300, end_action="title:t1")
        with self.assertRaises(ProjectError) as cm:
            project(d)
        self.assertIn("still_too_long", codes(cm))
        d["menus"][0]["duration"] = 254
        self.assertTrue(project(d).menus[0].still)
        d["menus"][0]["loop"] = "forever"        # held until the viewer acts: any length
        d["menus"][0]["duration"] = 1800
        self.assertTrue(project(d).menus[0].still)

    def test_return_to_a_menu_that_is_there(self):
        d = sample_project()
        d["menus"][0]["return_to"] = "nowhere"
        with self.assertRaises(ProjectError) as cm:
            project(d)
        self.assertIn("no_menu", codes(cm))
        d["menus"][0]["return_to"] = "chapters"   # a generated menu is one
        self.assertEqual(project(d).menus[0].return_to, "chapters")


class TestWhatVtskitGets(unittest.TestCase):
    def made(self, d):
        p = project(d)
        disc = videots.disc_of(p)
        return p, {m.id: videots._menu(p, disc, m, "m.mpg", [], None, [], "", "jump cell 1;")
                   for m in p.menus}

    def test_nothing_new_when_nothing_is_asked(self):
        _, made = self.made(sample_project())
        self.assertEqual({(m.still, m.up) for m in made.values()}, {(None, 0)})

    def test_still_and_up(self):
        d = sample_project()
        d["menus"][0]["still"] = True
        d["titles"][0]["auto_chapter_menu"]["return_to"] = "main"
        p, made = self.made(d)
        self.assertEqual(made["main"].still, "infinite")
        self.assertEqual(made["chapters"].up, p.menu("main").number)
        d["menus"][0].update(loop=3, duration=7.4, end_action="title:t1")
        self.assertEqual(self.made(d)[1]["main"].still, 7)        # each play, then counted

    def test_pages_go_up_too(self):
        d = sample_project()
        d["menus"][0]["return_to"] = "chapters"
        d["menus"][0]["pages"] = 2
        d["menus"][0]["buttons"][2]["page"] = 2
        d["menus"][0]["buttons"].append({"id": "p1", "label": "MORE", "x": 400, "y": 340,
                                         "action": "page:next", "page": 1})
        p, made = self.made(d)
        self.assertEqual({made[m.id].up for m in p.menus if m.page_of == "main"},
                         {p.menu("chapters").number})

    def test_buttons_a_menu_can_have(self):
        d = sample_project()
        self.assertEqual(videots.menu_buttons_most(project(d)), 18)       # 16:9: wide, letterbox
        d["disc"]["aspect"] = "4:3"
        self.assertEqual(videots.menu_buttons_most(project(d)), 36)

    def test_cache_key_of_a_menu_that_says_nothing_new(self):
        # (a menu without `still` keeps the cache key it had, so a project
        # that sets nothing new encodes nothing again; Return is not in the
        # video)
        p = project(sample_project())
        m = p.menus[0]
        key = build.menu_cache_key(p, m, None)
        self.assertEqual(key, build.menu_cache_key(p, dataclasses.replace(m, return_to="x"), None))
        self.assertNotEqual(key, build.menu_cache_key(p, dataclasses.replace(m, still=True), None))


class TestSimulatorAndBluray(unittest.TestCase):
    def test_return_key(self):
        d = sample_project()
        d["titles"][0]["auto_chapter_menu"]["return_to"] = "main"
        sim = Simulator(project(d))
        s = sim.start()
        sim.press(s, "return")                        # the main menu names none
        self.assertEqual((s["menu"], s["log"][-1]), ("main", "return does nothing here"))
        sim.press(s, "down")
        sim.press(s, "enter")
        self.assertEqual(s["menu"], "chapters")
        sim.press(s, "return")
        self.assertEqual((s["domain"], s["menu"]), ("menu", "main"))

    def test_bluray_says_it_leaves_return_out(self):
        d = sample_project()
        d["menus"][0]["return_to"] = "chapters"
        self.assertEqual(bdmenu.unsupported(project(d)),
                         ["menu 'main': return_to is for a DVD; the Blu-ray leaves it out"])
        self.assertEqual(bdmenu.unsupported(project(sample_project())), [])


class TestSaidEverywhere(unittest.TestCase):
    def test_schema_app_cli_mcp(self):
        for path in ("schema/project.schema.json", "oncemore/project.schema.json"):
            with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                s = json.load(f)["$defs"]
            for kind in ("menu", "chapter_menu"):
                self.assertLessEqual({"still", "return_to"}, set(s[kind]["properties"]), path)
        with open(os.path.join(ROOT, "oncemore/gui/static/app.js"), encoding="utf-8") as f:
            app = f.read()
        self.assertIn('data-k="still"', app)
        self.assertIn('selectHtml("return_to"', app)
        self.assertIn("m.return_to === oldId", app)            # renamed with the menu
        self.assertIn("dead(`menu:${m.return_to}`)", app)      # dropped with it
        for name in ("cli.py", "mcp.py"):
            with open(os.path.join(ROOT, "oncemore", name), encoding="utf-8") as f:
                self.assertIn("timeout, return,", f.read(), name)


def buttons(n):
    return [{"id": f"b{k}", "label": f"T{k}", "x": 60 + 150 * (k % 4), "y": 100 + 50 * (k // 4),
             "action": "title:t2"} for k in range(n)]


def menu_packs(vob):
    """(btn_md, btn_ns) of every navigation pack with buttons in a VOB (the
    PCI's highlight information from byte 0x2D + 0x60), and the subpicture
    sub-streams of its packs."""
    packs, subs = set(), set()
    for at in range(0, len(vob), 2048):
        p = vob[at:at + 2048]
        if p[:4] != b"\0\0\1\xba":
            continue
        if p[38:42] == b"\0\0\1\xbf" and p[44] == 0 and p[0x9E]:
            packs.add((int.from_bytes(p[0x9B:0x9D], "big"), p[0x9E]))
        o = 14 + (p[13] & 7)
        if p[o:o + 4] == b"\0\0\1\xbd":
            s = p[o + 9 + p[o + 8]]
            if 0x20 <= s < 0x40:
                subs.add(s)
    return packs, subs


@unittest.skipUnless(TOOLS_OK and tools.iso_tool()[0] is not None,
                     "needs ffmpeg (drawtext) and an ISO tool")
class TestWideMenuOfManyButtons(unittest.TestCase):
    """A 16:9 menu of 24 buttons, more than two button groups hold: built
    as 1.6.10 built it (one normal group of 24, no letterbox stream), with
    a warning that a 4:3 TV shows its highlights off the buttons."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-wide-")
        rc, _, err = run_cli("init", "n", cwd=cls.tmp)
        assert rc == 0, err
        cls.path = os.path.join(cls.tmp, "n", "project.oncemore.json")
        with open(cls.path) as f:
            cls.data = json.load(f)
        cls.write(24)
        cls.out = os.path.join(cls.tmp, "out")
        cls.rc, cls.stdout, cls.stderr = run_cli("build", cls.path, "-o", cls.out, "--fast",
                                                 cwd=cls.tmp)

    @classmethod
    def write(cls, n, aspect="16:9"):
        d = json.loads(json.dumps(cls.data))
        d["disc"]["aspect"] = aspect
        d["menus"][0]["buttons"] = buttons(n)
        with open(cls.path, "w") as f:
            json.dump(d, f)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def vob(self):
        with open(os.path.join(self.out, "VIDEO_TS", "VTS_01_0.VOB"), "rb") as f:
            return f.read()

    def test_builds_with_one_group_as_before(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        self.assertIn("on a 4:3 TV its highlights will be off", self.stdout + self.stderr)
        packs, subs = menu_packs(self.vob())
        # the 24-button menu: one group of the normal kind (btn_md 0x1000),
        # as vtskit 0.4.2 wrote it for 1.6.10; the chapter menu (4 buttons)
        # gets the wide and letterbox groups (2 groups: types 1 and 2)
        self.assertIn((0x1000, 24), packs)
        self.assertFalse({md for md, n in packs if n == 24} - {0x1000}, packs)
        self.assertIn((0x2120, 4), packs)
        self.assertIn(0x21, subs)                     # (the chapter menu's letterbox stream)

    @unittest.skipUnless(LIBDVDNAV, "libdvdnav not installed")
    def test_plays(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        with dvdnav_sim.DvdSim(os.path.join(self.out, "VIDEO_TS"), LIBDVDNAV) as d:
            self.assertEqual(d.wait_menu(), 1)
            self.assertEqual(d.button_count(), 24)
            d.activate(24)
            d.wait_title()
            self.assertEqual(d.domain(), "title")

    def test_warned_only_past_18_and_on_16_9(self):
        try:
            for n, aspect, warned in ((24, "16:9", True), (18, "16:9", False), (24, "4:3", False)):
                self.write(n, aspect)
                rc, out, err = run_cli("validate", self.path, cwd=self.tmp)
                self.assertEqual(rc, 0, out + err)
                self.assertEqual("on a 4:3 TV its highlights will be off" in out + err, warned,
                                 (n, aspect))
                self.assertNotIn("Traceback", out + err)
        finally:
            self.write(24)


@unittest.skipUnless(TOOLS_OK and tools.iso_tool()[0] is not None,
                     "needs ffmpeg (drawtext) and an ISO tool")
class TestDisc(unittest.TestCase):
    """The sample disc: its main menu held (`still`), its chapter menu
    looping as before and going back to the main menu with Return."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-still-")
        rc, _, err = run_cli("init", "n", cwd=cls.tmp)
        assert rc == 0, err
        path = os.path.join(cls.tmp, "n", "project.oncemore.json")
        with open(path) as f:
            data = json.load(f)
        data["menus"][0]["still"] = True
        data["titles"][0]["auto_chapter_menu"]["return_to"] = "main"
        with open(path, "w") as f:
            json.dump(data, f)
        cls.out = os.path.join(cls.tmp, "out")
        cls.rc, cls.stdout, cls.stderr = run_cli("build", path, "-o", cls.out, "--fast",
                                                 "--keep-work", cwd=cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def length(self, menu):
        out = subprocess.run([tools.find("ffprobe"), "-v", "error", "-show_entries",
                              "format=duration", "-of", "csv=p=0",
                              os.path.join(self.out, ".work", "menus", f"{menu}.mpg")],
                             capture_output=True, text=True, check=True).stdout
        return float(out)

    def test_a_held_menu_is_a_short_clip(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        self.assertLess(self.length("main"), 1.5)
        self.assertGreater(self.length("chapters"), 4.5)           # 5 s, looping as before

    @unittest.skipUnless(LIBDVDNAV, "libdvdnav not installed")
    def test_held_buttons_work_and_return_goes_up(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        with dvdnav_sim.DvdSim(os.path.join(self.out, "VIDEO_TS"), LIBDVDNAV) as d:
            d.skip_stills = False
            self.assertEqual(d.wait_menu(), 1)
            d.run_until(lambda e: e == dvdnav_sim.EV_STILL_FRAME, 200_000)
            self.assertEqual(d.stills[-1], ("vtsm", 1, 1, 255))       # held until the viewer acts
            held = len(d.stills)
            for _ in range(200):                                       # and it does not go on
                d.step()
            self.assertEqual(set(d.stills[held - 1:]), {("vtsm", 1, 1, 255)})
            self.assertEqual(d.button_count(), 3)
            d.activate(2)                                              # CHAPTERS: its buttons work
            self.assertEqual(d.wait_menu(), 2)
            shown = len(d.stills)
            for _ in range(5000):
                d.step()
            self.assertEqual(len(d.stills), shown)                     # the chapter menu loops
            self.assertGreater(d.cells.count(("vtsm", 2, 1)), 1)
            self.assertEqual(d.pgcn(), 2)
            self.assertTrue(d.go_up())                                 # Return: the main menu
            d.run_until(lambda e: e == dvdnav_sim.EV_STILL_FRAME, 200_000)
            self.assertEqual((d.domain(), d.pgcn()), ("vtsm", 1))
            self.assertEqual(d.button_count(), 3)

    @unittest.skipUnless(LIBDVDNAV, "libdvdnav not installed")
    def test_return_does_nothing_where_not_asked(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        with dvdnav_sim.DvdSim(os.path.join(self.out, "VIDEO_TS"), LIBDVDNAV) as d:
            self.assertEqual(d.wait_menu(), 1)
            d.go_up()                                                  # the main menu names none
            for _ in range(2000):
                d.step()
            self.assertEqual((d.domain(), d.pgcn()), ("vtsm", 1))
