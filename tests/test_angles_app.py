"""A title's angles in the rest of the app (DECISIONS §403): the angle:<n>
action of menu and title buttons, the simulator's Angle key, the flowchart,
the Blu-ray (no angles) and the web version (an MP4 each, the player's
Angle key)."""

import json
import os
import shutil
import tempfile
import unittest

from oncemore import author, bdmenu, bluray, graph, schemalite, videots
from oncemore.project import build_project, parse_action
from oncemore.scaffold import sample_project
from oncemore.simulate import Simulator

from .helpers import have, run_cli

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def data():
    """The sample: title B with a second angle; the main menu with a button
    that picks angle 2 (before title B's button, the last)."""
    d = sample_project()
    d["titles"][1]["angles"] = ["media/sample_c.mp4"]
    d["menus"][0]["buttons"].insert(2, {"id": "cam2", "label": "CAMERA 2", "x": 470,
                                        "y": 220, "action": "angle:2"})
    return d


def project(d=None):
    return build_project(d or data(), "/virtual/project.oncemore.json", check_files=False)


class TestAction(unittest.TestCase):
    def test_parsed(self):
        self.assertEqual(parse_action("angle:2"), ("angle", None, 2))

    def test_schema(self):
        schema_path = os.path.join(os.path.dirname(__file__), "..", "oncemore",
                                   "project.schema.json")
        with open(schema_path) as f:
            schema = json.load(f)
        d = data()
        d["titles"][1]["buttons"] = [{"id": "c1", "x": 40, "y": 40, "width": 100, "height": 40,
                                      "start": 0, "action": "angle:1"}]
        self.assertEqual(schemalite.validate(d, schema), [])
        for bad in ("angle:0", "angle:10", "angle:off"):
            d["menus"][0]["buttons"][2]["action"] = bad
            self.assertTrue(schemalite.validate(d, schema), bad)

    def test_hint_for_an_angle_no_title_has(self):
        p = project()
        self.assertFalse([w for w in p.warnings if "angles" in w])
        d = data()
        d["menus"][0]["buttons"][2]["action"] = "angle:3"
        p = project(d)
        self.assertTrue(any("no title has 3 angles (the most is 2)" in w for w in p.warnings),
                        p.warnings)

    def test_commands(self):
        p = project()
        m = p.menu("main")
        cmd = author.menu_button_command(p, m, m.buttons[2])
        self.assertIn("angle = 2;", cmd)
        # (a remembered menu does not take it as its last button: it stays)
        self.assertEqual(author.button_command(p, "angle:2", m), "angle = 2;")
        self.assertEqual(author.title_button_command(p, p.titles[1], "angle:1"), "angle = 1;")
        # vtskit compiles it, in a menu and in a title
        disc = videots.disc_of(p)
        disc.compile(cmd, "vtsm", 1)
        disc.compile("angle = 1;", "vts", p.titles[1].titleset)


class TestSimulator(unittest.TestCase):
    def test_angle_key(self):
        p = project()
        sim = Simulator(p)
        s = sim.start()
        self.assertEqual(s["angle"], 1)
        sim.press(s, "angle")                       # (in a menu: nothing)
        self.assertEqual((s["domain"], s["angle"], s["log"]), ("menu", 1, ["no angles here"]))
        sim.press(s, "4")                           # SAMPLE TITLE B
        self.assertEqual((s["title"], sim.angle(s, p.titles[1])), ("t2", 1))
        sim.press(s, "angle")
        self.assertEqual((s["angle"], s["log"]), (2, ["angle 2 of 2"]))
        sim.press(s, "angle")                       # round to the first
        self.assertEqual(s["angle"], 1)
        sim.press(s, "angle")
        # a title without angles plays its first; the register stays
        sim.press(s, "menu")
        sim.press(s, "1")                           # play all: title A first
        self.assertEqual((s["title"], sim.angle(s, p.titles[0]), s["angle"]), ("t1", 1, 2))
        sim.press(s, "angle")
        self.assertEqual((s["log"], s["angle"]), (["no angles here"], 2))

    def test_angle_button(self):
        p = project()
        p.menus[0].remember_button = True
        sim = Simulator(p)
        s = sim.start()
        sim.press(s, "3")                           # CAMERA 2: stays on the menu
        self.assertEqual((s["domain"], s["menu"], s["angle"]), ("menu", "main", 2))
        self.assertEqual(s["log"][-1], "angle 2")
        self.assertNotIn("main", s["remember"])
        sim.press(s, "4")
        self.assertEqual((s["title"], sim.angle(s, p.titles[1])), ("t2", 2))

    def test_script_sets_it(self):
        d = data()
        d["scripts"] = {"cam": "angle = 2; play title:t2;"}
        d["menus"][0]["buttons"][2]["action"] = "commands:cam"
        p = project(d)
        sim = Simulator(p)
        s = sim.start()
        sim.press(s, "3")
        self.assertEqual((s["title"], sim.angle(s, p.titles[1])), ("t2", 2))


class TestGraph(unittest.TestCase):
    def test_title_node_and_button(self):
        g = graph.build(project())
        nodes = {n["id"]: n for n in g["nodes"]}
        self.assertEqual((nodes["title:t1"]["angles"], nodes["title:t2"]["angles"]), (1, 2))
        # an angle button stays on its menu: no arrow
        self.assertFalse([e for e in g["edges"] if e["label"] == "cam2"])

    def test_a_menu_of_angle_buttons_is_stuck(self):
        d = data()
        d["menus"].append({"id": "cams", "buttons": [
            {"id": "a1", "label": "ONE", "x": 100, "y": 100, "action": "angle:1"},
            {"id": "a2", "label": "TWO", "x": 100, "y": 160, "action": "angle:2"}]})
        d["menus"][0]["buttons"][2]["action"] = "menu:cams"
        notes = graph.check(project(d), codes=True)
        self.assertIn(("nav_menu_stuck", "menu:cams"), [(n["code"], n["path"]) for n in notes])


class TestBluray(unittest.TestCase):
    def test_left_out_with_a_word(self):
        p = project()
        warn = bdmenu.unsupported(p)
        self.assertTrue(any("'cam2': angle:2 picks an angle" in w for w in warn), warn)
        prog = bluray.program(p)
        prog.check()                     # (bdmvkit takes it)
        b = prog.menus[0].buttons[2]
        self.assertEqual((b.id, b.action), ("cam2", "menu:main:cam2"))
        bluray.Nav(p)


class TestCli(unittest.TestCase):
    def test_simulate(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-angles-cli-")
        self.addCleanup(shutil.rmtree, tmp, True)
        path = os.path.join(tmp, "project.oncemore.json")
        with open(path, "w") as f:
            json.dump(data(), f)
        rc, out, err = run_cli("simulate", path, "--simple-layout", "--keys", "3,4,angle,angle")
        self.assertEqual(rc, 0, err)
        self.assertIn("title 2, chapter 1, angle 2 of 2", out)
        self.assertIn("angle  title 2, chapter 1, angle 1 of 2", out)


BUILD_OK = False
if have("ffmpeg", "ffprobe"):
    from .test_web import BUILD_OK


@unittest.skipUnless(BUILD_OK, "needs ffmpeg with drawtext and libx264")
class TestWeb(unittest.TestCase):
    """The sample for the web with title B's second angle: an MP4 each, and
    the player's Angle key and angle button."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-web-angles-")
        rc, _, err = run_cli("init", "s", cwd=cls.tmp)
        assert rc == 0, err
        cls.dir = os.path.join(cls.tmp, "s")
        shutil.copy(os.path.join(cls.dir, "media", "sample_a.mp4"),
                    os.path.join(cls.dir, "media", "sample_c.mp4"))
        path = os.path.join(cls.dir, "project.oncemore.json")
        with open(path) as f:
            d = json.load(f)
        d["titles"][1]["angles"] = ["media/sample_c.mp4"]
        d["menus"][0]["buttons"].insert(2, {"id": "cam2", "label": "CAMERA 2", "x": 470,
                                            "y": 220, "action": "angle:2"})
        with open(path, "w") as f:
            json.dump(d, f)
        cls.out = os.path.join(cls.tmp, "web")
        cls.rc, cls.stdout, cls.stderr = run_cli("build", cls.dir, "-o", cls.out, "--format",
                                                 "web", "--fast")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_files(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "titles", "t2.angle2.mp4")))
        with open(os.path.join(self.out, "disc.js")) as f:
            disc = json.loads(f.read().split("=", 1)[1].rstrip().rstrip(";"))
        self.assertEqual(disc["titles"]["t2"]["angles"], ["titles/t2.mp4", "titles/t2.angle2.mp4"])
        self.assertNotIn("angles", disc["titles"]["t1"])
        self.assertNotIn("left out here", self.stdout + self.stderr)

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_player(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)
        with sync_playwright() as p:
            from .test_gui import TestGuiBrowser
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1000, "height": 700})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("file://" + os.path.join(self.out, "index.html"))
            page.wait_for_function("window.oncemorePlayer && window.oncemorePlayer.state.domain === 'menu'")
            src = "document.getElementById('title').getAttribute('src')"
            self.assertTrue(page.locator("#angle-key").is_hidden())
            # title B from the start: angle 1; the Angle key (A) and button go on to the next
            page.evaluate("window.oncemorePlayer.press('number:4')")
            self.assertEqual(page.evaluate(src), "titles/t2.mp4")
            self.assertTrue(page.locator("#angle-key").is_visible())
            page.locator("#screen").focus()
            page.keyboard.press("a")
            self.assertEqual(page.evaluate(src), "titles/t2.angle2.mp4")
            self.assertEqual(page.evaluate("window.oncemorePlayer.state.angle"), 2)
            page.click("#angle-key")
            self.assertEqual(page.evaluate(src), "titles/t2.mp4")
            # title A has none: the key says so; the angle button picks angle 2 for title B
            page.evaluate("window.oncemorePlayer.press('menu')")
            page.evaluate("window.oncemorePlayer.press('number:1')")
            self.assertTrue(page.locator("#angle-key").is_hidden())
            page.evaluate("window.oncemorePlayer.press('angle')")
            self.assertIn("no angles here", page.evaluate("window.oncemorePlayer.state.log"))
            page.evaluate("window.oncemorePlayer.press('menu')")
            page.evaluate("window.oncemorePlayer.press('number:3')")
            self.assertEqual(page.evaluate("window.oncemorePlayer.state.domain"), "menu")
            page.evaluate("window.oncemorePlayer.press('number:4')")
            self.assertEqual(page.evaluate(src), "titles/t2.angle2.mp4")
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
