"""A DVD too full for one disc made into two projects (DECISIONS §305):
the cut (splitdisc.plan, on small projects with a made-up size), the
command `oncemore split-disc`, and the app's Split into two discs."""

import copy
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from oncemore import encode, splitdisc
from oncemore.errors import OncemoreError
from oncemore.project import load_project

from .helpers import have

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def project(titles, menus=None, **more):
    d = {"version": 1, "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9",
                                "target": "DVD5"},
         "titles": titles, "menus": menus or []}
    d.update(more)
    return d


def title(tid, **more):
    return dict({"id": tid, "source": f"media/{tid}.mp4"}, **more)


def button(bid, action, **more):
    return dict({"id": bid, "label": bid, "x": 100, "y": 100, "action": action}, **more)


def fits_under(cap, seconds):
    """A half fits when its titles last at most `cap` seconds."""
    def fits(half, side):
        total = 0.0
        for t in half["titles"]:
            a = float(t.get("in", 0))
            b = float(t["out"]) if "out" in t else seconds[t["id"]]
            total += b - a
        return total <= cap
    return fits


class TestPlan(unittest.TestCase):
    def test_cut_between_titles_most_even_and_links(self):
        data = project(
            [title("a", chapters=[0, 60]), title("b", end_action="title:c"),
             title("c", auto_chapter_menu=True), title("d")],
            [{"id": "main", "buttons": [
                button("pa", "title:a"), button("pc", "chapter:c:1"),
                button("sc", "menu:chapters_c"), button("all", "playall"),
                button("th", "title:d", thumbnail={"x": 0, "y": 0, "w": 80, "h": 45})]}])
        before = copy.deepcopy(data)
        seconds = {"a": 100, "b": 100, "c": 100, "d": 100}
        cut, (one, two), notes = splitdisc.plan(data, seconds, {"c": ["chapters_c"]},
                                                fits_under(250, seconds))
        self.assertEqual(data, before)                     # (the project is not touched)
        self.assertEqual(cut, ("title", 2))
        self.assertEqual([t["id"] for t in one["titles"]], ["a", "b"])
        self.assertEqual([t["id"] for t in two["titles"]], ["c", "d"])
        self.assertEqual((one["disc"]["label"], two["disc"]["label"]), ("SHOW_1", "SHOW_2"))
        acts = lambda d: {b["id"]: b["action"] for b in d["menus"][0]["buttons"]}  # noqa: E731
        self.assertEqual(acts(one), {"pa": "title:a", "pc": "menu:continued",
                                     "sc": "menu:continued", "all": "playall",
                                     "th": "menu:continued"})
        self.assertEqual(acts(two), {"pa": "menu:continued", "pc": "chapter:c:1",
                                     "sc": "menu:chapters_c", "all": "playall",
                                     "th": "title:d"})
        # a chain into the other disc ends on the notice
        self.assertEqual(one["titles"][1]["end_action"], "menu:continued")
        # the thumbnail of a title on the other disc is left out, and said
        self.assertNotIn("thumbnail", one["menus"][0]["buttons"][4])
        self.assertIn("thumbnail", two["menus"][0]["buttons"][4])
        self.assertTrue(any("'th'" in n for n in notes))
        n1, n2 = one["menus"][-1], two["menus"][-1]
        self.assertEqual((n1["id"], n1["texts"][0]["text"]), ("continued", "Continued on Disc 2"))
        self.assertEqual(n2["texts"][0]["text"], "Continued from Disc 1")
        self.assertEqual(n1["buttons"][0]["action"], "menu:main")
        self.assertEqual(len(one["menus"]), 2)

    def test_no_notice_when_nothing_crosses(self):
        data = project([title("a"), title("b")],
                       [{"id": "main", "buttons": [button("all", "playall")]}])
        _, (one, two), _ = splitdisc.plan(data, {"a": 10, "b": 10}, {},
                                          fits_under(10, {"a": 10, "b": 10}))
        self.assertEqual([m["id"] for m in one["menus"]], ["main"])
        self.assertEqual([m["id"] for m in two["menus"]], ["main"])

    def test_texts_of_ones_own(self):
        data = project([title("a"), title("b")],
                       [{"id": "main", "buttons": [button("x", "title:b")]}])
        _, (one, _), _ = splitdisc.plan(data, {"a": 10, "b": 10}, {},
                                        fits_under(10, {"a": 10, "b": 10}),
                                        texts={"next": "Disc 2 に続きます", "back": "戻る"})
        self.assertEqual(one["menus"][-1]["texts"][0]["text"], "Disc 2 に続きます")
        self.assertEqual(one["menus"][-1]["buttons"][0]["label"], "戻る")

    def test_cut_at_a_chapter_when_one_title_is_too_big(self):
        data = project([title("m", chapters=[0, {"time": 600, "name": "Two"}, 1000, 1400],
                              **{"in": 100})],
                       [{"id": "main", "buttons": [
                           button("p", "title:m"), button("c2", "chapter:m:2"),
                           button("c4", "chapter:m:4")]}])
        seconds = {"m": 2000}                          # (100 to 2100 of the recording)
        cut, (one, two), _ = splitdisc.plan(data, seconds, {}, fits_under(1300, seconds))
        self.assertEqual(cut, ("chapter", 0, 1000.0))
        m1, m2 = one["titles"][0], two["titles"][0]
        self.assertEqual((m1["in"], m1["out"]), (100, 1000.0))
        self.assertEqual(m2["in"], 1000.0)
        self.assertEqual(m1["chapters"], [0, {"time": 600, "name": "Two"}])
        self.assertEqual(m2["chapters"], [1000, 1400])
        # the first part ends on the notice; chapters are counted on each disc
        self.assertEqual(m1["end_action"], "menu:continued")
        acts = lambda d: {b["id"]: b["action"] for b in d["menus"][0]["buttons"]}  # noqa: E731
        self.assertEqual(acts(one), {"p": "title:m", "c2": "chapter:m:2",
                                     "c4": "menu:continued"})
        self.assertEqual(acts(two), {"p": "title:m", "c2": "menu:continued",
                                     "c4": "chapter:m:2"})

    def test_titles_first_then_chapters(self):
        data = project([title("a", chapters=[0, 50]), title("b")])
        cut, _, _ = splitdisc.plan(data, {"a": 100, "b": 100}, {},
                                   fits_under(150, {"a": 100, "b": 100}))
        self.assertEqual(cut, ("title", 1))

    def test_a_title_that_cannot_be_trimmed_is_not_cut(self):
        data = project([title("m", chapters=[0, 50], angles=["media/x.mp4"])])
        with self.assertRaises(OncemoreError) as e:
            splitdisc.plan(data, {"m": 100}, {}, fits_under(60, {"m": 100}))
        self.assertEqual(e.exception.code, "split_no_cut")

    def test_playlist_across_the_cut_is_refused(self):
        data = project([title("a"), title("b")],
                       playlists=[{"id": "best", "items": ["a", "b"]}])
        with self.assertRaises(OncemoreError) as e:
            splitdisc.plan(data, {"a": 10, "b": 10}, {}, fits_under(10, {"a": 10, "b": 10}))
        self.assertEqual(e.exception.code, "split_no_cut")
        # a cut elsewhere is taken, and the playlist goes with its titles
        data = project([title("a"), title("b"), title("c")],
                       [{"id": "main", "buttons": [button("x", "playlist:best")]}],
                       playlists=[{"id": "best", "items": ["a", "b"]}])
        s = {"a": 10, "b": 10, "c": 10}
        cut, (one, two), _ = splitdisc.plan(data, s, {}, fits_under(20, s))
        self.assertEqual(cut, ("title", 2))
        self.assertEqual([p["id"] for p in one["playlists"]], ["best"])
        self.assertNotIn("playlists", two)
        self.assertEqual(two["menus"][0]["buttons"][0]["action"], "menu:continued")

    def test_refused_when_not_safe(self):
        s = {"a": 10, "b": 10}
        for data, code in ((project([title("a"), title("b")], scripts={"x": "jump title 1;"}),
                            "split_scripts"),
                           (dict(project([title("a"), title("b")]),
                                 disc={"label": "X", "standard": "NTSC", "aspect": "16:9",
                                       "format": "bluray"}), "split_not_dvd"),
                           (project([title("a"), {"id": "b"}]), "split_empty")):
            with self.assertRaises(OncemoreError) as e:
                splitdisc.plan(data, s, {}, fits_under(10, s))
            self.assertEqual(e.exception.code, code)

    def test_no_cut_fits(self):
        s = {"a": 10, "b": 10, "c": 10}
        with self.assertRaises(OncemoreError) as e:
            splitdisc.plan(project([title("a"), title("b"), title("c")]), s, {},
                           fits_under(12, s))
        self.assertEqual(e.exception.code, "split_no_fit")

    def test_disc_without_menus(self):
        _, (one, two), _ = splitdisc.plan(
            project([title("a", end_action="title:b"), title("b")]), {"a": 10, "b": 10}, {},
            fits_under(10, {"a": 10, "b": 10}))
        # the notice is added, but the disc still starts with its title
        self.assertEqual(one["disc"]["first_play"], "title:a")
        self.assertEqual(one["menus"][0]["buttons"][0]["action"], "stop")
        self.assertEqual(two["menus"], [])

    def test_paths_rebased(self):
        data = project([title("a")], [{"id": "main", "background": "media/bg.png",
                                       "buttons": [button("x", "title:a")]}])
        out = splitdisc.rebase(data, {"media/a.mp4", "media/bg.png"}, "/p/show", "/p/show-disc1")
        self.assertEqual(out["titles"][0]["source"], "../show/media/a.mp4")
        self.assertEqual(out["menus"][0]["background"], "../show/media/bg.png")
        self.assertEqual(out["menus"][0]["buttons"][0]["label"], "x")


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestCommand(unittest.TestCase):
    """`oncemore split-disc`, the recordings said to be 30 minutes long (at
    8 Mbit/s two fit on a DVD-5, three do not)."""

    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="oncemore-split-")
        media = os.path.join(cls.root, "show", "media")
        os.makedirs(media)
        for n in (1, 2, 3):
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                            "testsrc=size=320x240:rate=30000/1001:duration=1", "-f", "lavfi",
                            "-i", "sine=duration=1", "-shortest", "-c:v", "libx264", "-c:a",
                            "aac", os.path.join(media, f"t{n}.mp4")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, True)

    def setUp(self):
        for n in (1, 2):
            shutil.rmtree(os.path.join(self.root, f"show-disc{n}"), True)
        self.path = os.path.join(self.root, "show", "project.oncemore.json")
        self.data = project(
            [title("t1", video_bitrate="8M"), title("t2", video_bitrate="8M"),
             title("t3", video_bitrate="8M", auto_chapter_menu=True)],
            [{"id": "main", "buttons": [button("a", "title:t1"), button("b", "title:t3"),
                                        button("c", "menu:chapters_t3")]}])
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f)

    def cli(self, *args, minutes=30):
        from oncemore import cli
        real = encode.probe

        def probe(p):
            info = dict(real(p))
            info["duration"] = minutes * 60.0
            return info
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(encode, "probe", probe), redirect_stdout(out), \
                redirect_stderr(err):
            rc = cli.main(list(args) + ["--json"])
        lines = [json.loads(x) for x in out.getvalue().splitlines() if x.strip()]
        last = lines[-1] if lines else {}
        return rc, last, last.get("message", "") + err.getvalue()

    def test_split_disc(self):
        rc, res, err = self.cli("split-disc", os.path.join(self.root, "show"))
        self.assertEqual(rc, 0, err)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), self.data)           # unchanged
        # (as even either way: the first cut is taken)
        self.assertEqual(res["cut"], {"kind": "title", "after": "t1"})
        d1, d2 = res["discs"]
        self.assertEqual((d1["titles"], d2["titles"]), (["t1"], ["t2", "t3"]))
        for d in (d1, d2):
            self.assertLessEqual(d["estimated_bytes"], d["capacity_bytes"])
            self.assertEqual(os.path.dirname(d["folder"]), self.root)
            p = load_project(d["project"])                 # (its recordings are found)
            self.assertTrue(all(os.path.isfile(t.source) for t in p.titles))
        one = load_project(d1["project"])
        self.assertEqual([b.action for b in one.menu("main").buttons],
                         ["title:t1", "menu:continued", "menu:continued"])
        two = load_project(d2["project"])
        self.assertEqual([b.action for b in two.menu("main").buttons],
                         ["menu:continued", "title:t3", "menu:chapters_t3"])
        # a second time: the folders are there, nothing is overwritten
        rc, res, err = self.cli("split-disc", os.path.join(self.root, "show"))
        self.assertEqual(rc, 1)
        self.assertIn("already exists", err)

    def test_fits_is_not_split(self):
        rc, _, err = self.cli("split-disc", self.path, minutes=10)
        self.assertEqual(rc, 1)
        self.assertIn("fits on one disc", err)
        self.assertFalse(os.path.exists(os.path.join(self.root, "show-disc1")))
        rc, res, err = self.cli("split-disc", self.path, "--even-if-fits", minutes=10)
        self.assertEqual(rc, 0, err)


@unittest.skipUnless(PLAYWRIGHT and have("ffmpeg", "ffprobe"), "needs playwright and ffmpeg")
class TestApp(unittest.TestCase):
    def test_check_offers_split(self):
        from .test_gui import GuiServer, TestGuiBrowser
        root = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-split-app-"))
        self.addCleanup(shutil.rmtree, root, True)
        folder = os.path.join(root, "show")
        os.makedirs(folder)
        s = GuiServer(folder)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        path = os.path.join(folder, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for t in data["titles"]:
            t["video_bitrate"] = "8M"
        s.call("/api/project", "PUT", {"project": data})
        with open(path, encoding="utf-8") as f:
            saved = f.read()
        real = encode.probe

        def probe(p):
            info = dict(real(p))
            info["duration"] = 3000.0
            return info
        with mock.patch.object(encode, "probe", probe), sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            page.wait_for_selector(".nav-item", timeout=120000)
            page.evaluate("runCheck()")
            # the check says the disc is too full (not "0 problems") and offers the split
            page.wait_for_selector("#split-disc", timeout=120000)
            self.assertIn("入る量", page.inner_text("#modal-body h2"))
            page.click("#split-disc")
            page.click("#split-go")
            page.wait_for_selector(".split-discs", timeout=120000)
            text = page.inner_text("#modal-body")
            self.assertIn("2 枚のディスクに分けました", text)
            for n in (1, 2):
                self.assertIn(os.path.join(root, f"show-disc{n}"), text)
            # (the titles by the names the person gave them, not by the file's own; §510)
            for t in data["titles"]:
                self.assertIn(t["name"], text)
                self.assertNotRegex(text, rf"\b{t['id']}\b")
            with open(os.path.join(root, "show-disc1", "project.oncemore.json"),
                      encoding="utf-8") as f:
                one = json.load(f)
            # (the notice in the app's language)
            notice = [m for m in one["menus"] if m["id"] == "continued"]
            self.assertEqual(notice[0]["texts"][0]["text"], "Disc 2 に続きます")
            # Open disc 2: the app goes on with it
            page.click(".split-open[data-i='1']")
            page.wait_for_function("() => S.dir && S.dir.endsWith('show-disc2')",
                                   timeout=60000)
            self.assertEqual(errors, [])
            browser.close()
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), saved)                  # the project is as it was
