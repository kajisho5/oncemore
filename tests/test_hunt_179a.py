"""The round-7 bug hunt on 1.6.18 (DECISIONS §374-§377): the status bar's
menu check runs one at a time and only the newest (§374); the app's Check
takes the Build panel's format for the limits (§375); a problem with
disc.chapter_menu is said there, once (§376); disc.audio's loudness is not
said of every title without sound, and a build request holds a Blu-ray to
999 chapters, not 99 (§377)."""

import copy
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import bdmenu, bluray, build, request as requestmod, tools
from oncemore import project as P
from oncemore.errors import ProjectError

from .test_defaults_338 import BASE
from .test_gui import MEDIA_TOOLS, GuiServer
from .test_media_basics import Media, ff
from .test_request import EXAMPLE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class _Sample(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-179a-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        with open(os.path.join(self.dir, "project.oncemore.json"), encoding="utf-8") as f:
            self.data = json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)
        return r


@unittest.skipUnless(MEDIA_TOOLS, "needs ffmpeg with drawtext")
class TestOneMenuCheckAtATime(_Sample):               # §374 (H1)
    def slow_check(self):
        """A build.menu_checks that runs until it is released or stopped,
        as one of a menu of 99 chapters does for half a minute."""
        self.started, self.release, self.calls = threading.Event(), threading.Event(), []
        self.addCleanup(self.release.set)       # (never left running)

        def slow(p, font):
            self.calls.append(p.menus[0].texts[0].text)
            self.started.set()
            while not self.release.wait(0.05):
                tools.check_cancelled()
            return [], ["checked " + p.menus[0].texts[0].text]
        return mock.patch.object(build, "menu_checks", slow)

    def edited(self, text):
        data = copy.deepcopy(self.data)
        data["menus"][0]["texts"][0]["text"] = text
        return data

    def test_a_newer_check_stops_the_one_running(self):
        app, got = self.s.app, {}

        def ask(name, data):
            got[name] = app.menu_check(data)
        with self.slow_check():
            first = threading.Thread(target=ask, args=("first", self.edited("one")), daemon=True)
            first.start()
            self.assertTrue(self.started.wait(30))
            self.started.clear()
            second = threading.Thread(target=ask, args=("second", self.edited("two")),
                                      daemon=True)
            t0 = time.monotonic()
            second.start()
            # the first answers at once that it is no longer wanted ...
            first.join(10)
            if first.is_alive():
                self.release.set()
                first.join(10)
                second.join(10)
                self.fail("the older check ran on, the newer waiting behind it")
            self.assertLess(time.monotonic() - t0, 10)
            self.assertTrue(got["first"].get("stale"), got["first"])
            # ... and the newer runs, alone
            self.assertTrue(self.started.wait(30))
            self.release.set()
            second.join(30)
        self.assertEqual(self.calls, ["one", "two"])
        self.assertEqual(got["second"]["warnings"], ["checked two"])
        self.assertFalse(got["second"].get("stale"))

    def test_a_check_of_a_revision_saved_over_is_not_started(self):
        with self.slow_check():
            self.release.set()
            r = self.s.app.menu_check(self.edited("one"), rev="0" * 20)
            self.assertTrue(r.get("stale"), r)
            self.assertEqual(self.calls, [])
            r = self.s.app.menu_check(self.edited("one"), rev=self.s.app.rev())
            self.assertEqual(r["warnings"], ["checked one"])

    def test_an_edit_the_menus_do_not_draw_is_not_checked_again(self):
        with self.slow_check():
            self.release.set()
            for label in ("ONE", "TWO", "THREE"):
                data = self.edited("same")
                data["disc"]["label"] = label
                data["disc"]["video_bitrate"] = 5000000 + len(label)
                self.assertEqual(self.s.app.menu_check(data)["warnings"], ["checked same"])
        self.assertEqual(self.calls, ["same"])

    def test_the_page_drops_a_stale_answer(self):
        with open(os.path.join(ROOT, "oncemore", "gui", "static", "app.js"), encoding="utf-8") as f:
            js = f.read()
        body = js[js.index("function menuCheckLater()"):js.index("function renderStatus()")]
        self.assertRegex(body, r"if \(r\.stale \|\|")


@unittest.skipUnless(MEDIA_TOOLS, "needs ffmpeg with drawtext")
class TestCheckTakesTheBuildFormat(_Sample):           # §375 (M4)
    def many_chapters(self, fmt):
        data = copy.deepcopy(self.data)
        data["disc"]["format"] = fmt
        data["titles"][0]["chapters"] = [round(k * 0.2, 1) for k in range(110)]
        self.put(data)

    def test_a_dvd_project_checked_as_a_bluray(self):
        self.many_chapters("dvd")
        code, r = self.s.call("/api/validate", "POST", {"format": "bluray"})
        self.assertEqual(code, 200, r)
        self.assertTrue(r["valid"])
        code, r = self.s.call("/api/validate", "POST", {"format": "dvd"})
        self.assertEqual(code, 422, r)
        self.assertIn("too_many_chapters", [i.get("code") for i in r["issues"]])

    def test_a_bluray_project_checked_as_a_dvd(self):
        self.many_chapters("bluray")
        code, r = self.s.call("/api/validate", "POST", {"format": "dvd"})
        self.assertEqual(code, 422, r)
        self.assertIn("too_many_chapters", [i.get("code") for i in r["issues"]])
        code, r = self.s.call("/api/validate", "POST", {})       # (its own format)
        self.assertEqual(code, 200, r)


class TestDiscChapterMenuSaidThere(unittest.TestCase):  # §376 (M8)
    def issues(self, change):
        data = copy.deepcopy(BASE)
        data["titles"] = data["titles"][:2]
        data["titles"][1]["auto_chapter_menu"] = True
        change(data)
        d = tempfile.mkdtemp(prefix="oncemore-179a-")
        self.addCleanup(shutil.rmtree, d, True)
        with self.assertRaises(ProjectError) as e:
            P.build_project(data, os.path.join(d, "project.oncemore.json"), check_files=True)
        return [(i["path"], i["message"]) for i in e.exception.issues
                if "chapter_menu" in i["path"]]

    def test_a_missing_file_once_under_the_disc(self):
        got = self.issues(lambda d: d["disc"].__setitem__("chapter_menu", {
            "background": "media/missing_bg.png"}))
        self.assertEqual(got, [("disc.chapter_menu.background",
                                "file not found: media/missing_bg.png")])

    def test_a_titles_own_file_under_the_title(self):
        def change(d):
            d["disc"]["chapter_menu"] = {"background": "media/missing_bg.png"}
            d["titles"][1]["auto_chapter_menu"] = {"background": "media/own.png"}
        self.assertEqual(self.issues(change), [
            ("disc.chapter_menu.background", "file not found: media/missing_bg.png"),
            ("titles[1].auto_chapter_menu.background", "file not found: media/own.png")])

    def test_a_layout_that_does_not_fit_once_under_the_disc(self):
        got = self.issues(lambda d: d["disc"].__setitem__("chapter_menu", {"label_size": 300}))
        self.assertEqual([p for p, _ in got], ["disc.chapter_menu"], got)
        # the title's own size: said of the title
        def change(d):
            d["titles"][1]["auto_chapter_menu"] = {"label_size": 300}
        got = self.issues(change)
        self.assertEqual([p for p, _ in got], ["titles[1].auto_chapter_menu"], got)


class TestDiscLoudnessOnSilentTitles(Media):          # §377 (L1)
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ff("-f", "lavfi", "-i", "color=gray:s=320x180:r=25:d=2", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", os.path.join(cls.dir, "media", "silent.mp4"))

    def notes(self, audio=None, disc=None):
        title = {"source": "media/silent.mp4", **({"audio": audio} if audio else {})}
        _, plan = build.inspect(self.project(title, disc=disc))
        return [w for w in plan["warnings"] if "no sound" in w]

    def test_the_discs_loudness_is_not_said_of_a_silent_title(self):
        self.assertEqual(self.notes(disc={"audio": {"codec": "ac3", "loudness": -16}}), [])

    def test_the_titles_own_still_is_and_in_good_english(self):
        disc = {"audio": {"loudness": -16}}
        self.assertEqual(self.notes({"loudness": -20}, disc),
                         ["titles[0].audio: the title has no sound, so loudness does nothing"])
        self.assertEqual(self.notes({"delay_ms": 300, "gain_db": 2}, disc),
                         ["titles[0].audio: the title has no sound, so delay_ms, gain_db "
                          "do nothing"])


class TestBluRayStillMenusEstimated(Media):              # §377 (suspected item 4)
    def budget(self, menu):
        d = {"version": 1, "disc": {"label": "T", "standard": "PAL", "aspect": "16:9",
                                    "format": "bluray", "first_play": "menu:main"},
             "titles": [{"id": "t1", "source": "media/flash.mp4"}],
             "menus": [dict({"id": "main", "buttons": [
                 {"id": "a", "label": "PLAY", "x": 100, "y": 100, "action": "title:t1"}]},
                 **menu)]}
        p = P.build_project(d, os.path.join(self.dir, "project.oncemore.json"))
        _, plan = build.inspect(p, bd=True)
        per_second = (plan["max_bps"] + bluray.MENU_AUDIO_BPS) / 8 * (1 + bluray.DISC_SAFETY)
        return plan["budget"]["menus"] / per_second

    def test_a_still_menu_is_its_one_second_clip(self):
        # (encoded as bdmenu.STILL_SECONDS, its picture held, whatever its time-out)
        self.assertAlmostEqual(self.budget({"duration": 30}), bdmenu.STILL_SECONDS, places=2)
        self.assertAlmostEqual(self.budget({}), bdmenu.STILL_SECONDS, places=2)
        # a menu that moves is counted whole
        self.assertAlmostEqual(self.budget({"duration": 30, "fade_in": 1}), 30, places=2)


class TestRequestChaptersFollowTheFormat(unittest.TestCase):   # §377 (L4)
    def load(self, fmt, n):
        with open(EXAMPLE, encoding="utf-8") as f:
            r = json.load(f)
        r["format"] = fmt
        r["titles"] = [dict(r["titles"][0], chapters=[{"time": k * 2, "name": f"S{k}"}
                                                      for k in range(n)])]
        d = tempfile.mkdtemp(prefix="oncemore-179a-")
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "request.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(r, f)
        return requestmod.load(path, check_files=False)

    def test_a_bluray_takes_999(self):
        for n in (150, 999):
            _, project, _, _ = self.load("bluray", n)
            self.assertEqual(len(project.titles[0].chapters), n)

    def test_a_dvd_is_held_to_99_by_the_project_check(self):
        self.load("dvd", 99)
        with self.assertRaises(ProjectError) as e:
            self.load("dvd", 150)
        self.assertEqual(e.exception.issues[0]["code"], "too_many_chapters")
        self.assertTrue(re.search(r"a DVD title has at most 99", e.exception.issues[0]["message"]))

    def test_the_schema_says_it(self):
        with open(os.path.join(ROOT, "oncemore", "build-request.schema.json"),
                  encoding="utf-8") as f:
            ch = json.load(f)["properties"]["titles"]["items"]["properties"]["chapters"]
        self.assertEqual(ch["maxItems"], 999)
        self.assertIn("DVD title 99", ch["description"])


if __name__ == "__main__":
    unittest.main()
