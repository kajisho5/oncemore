"""Chapters from a list of names: the limits that were fixed (DECISIONS
§180). The start and the end of the recording skipped apart, up to 900 s;
up to 50 pages and any number of names a page the grid holds; chapter
names of any length (up to 120 before §310, a longer one refused);
the pages' heading as an option, kept when the list is written again; the
preroll from the app and MCP."""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import silencechapters as sc
from oncemore import tools
from oncemore.errors import OncemoreError
from oncemore.project import build_project

from .helpers import have, run_cli

FFMPEG = have("ffmpeg", "ffprobe") and tools.has_drawtext()

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

# (an hour: announcements and a pause in the first ten minutes, three acts,
# applause and a pause in the last minute)
FOUND = [(30.0, 40.0), (200.0, 210.0), (620.0, 630.0), (1500.0, 1510.0), (3000.0, 3010.0),
         (3570.0, 3580.0)]
HEADING = "第12回 発表会 プログラム"


def planned(names, found=FOUND, duration=3600.0, **kw):
    with mock.patch.object(sc, "silences", return_value=(found, duration)):
        return sc.plan("/r.mp4", names, **kw)


def names(n):
    return [f"Team {i + 1}" for i in range(n)]


def project():
    return {"version": 1,
            "disc": {"label": "RECITAL", "standard": "NTSC", "aspect": "16:9", "target": "DVD5"},
            "titles": [{"id": "show", "name": "Recital", "source": "media/recital.mp4"}],
            "menus": []}


def result(n):
    return {"chapters": [i * 10.0 for i in range(n)], "names": names(n)}


class TestEdges(unittest.TestCase):

    def test_apart(self):
        r = planned(["Opening", "A", "B", "C"], edge_start=600, edge_end=60)
        self.assertEqual(r["chapters"], [0.0, 629.0, 1509.0, 3009.0])
        self.assertEqual((r["edge_start"], r["edge_end"], r["edge"]), (600.0, 60.0, None))
        # (one of them given: the other is --edge's)
        r = planned(["Opening", "A", "B", "C", "D"], edge_start=600)
        self.assertEqual(r["chapters"], [0.0, 629.0, 1509.0, 3009.0, 3579.0])
        self.assertEqual((r["edge_start"], r["edge_end"]), (600.0, 1.0))

    def test_edge_both_up_to_900(self):
        r = planned(["Opening", "A"], edge=900)
        self.assertEqual((r["chapters"], r["edge"]), ([0.0, 1509.0], 900.0))
        self.assertEqual(sc.edges(5), (5.0, 5.0))
        # (no ceiling since §316: 901 is taken, below 0 is not)
        self.assertEqual(sc.edges(901), (901.0, 901.0))
        for bad in ({"edge_start": -0.5}, {"edge_end": -1}, {"edge": -2}, {"edge_start": "x"}):
            with self.subTest(bad=bad), self.assertRaises(OncemoreError) as cm:
                planned(["A"], **bad)
            self.assertRegex(cm.exception.message, r"^the (start |end )?edge ")

    def test_default_unchanged(self):
        r = planned(names(7))
        self.assertEqual(r["chapters"], [0.0, 39.0, 209.0, 629.0, 1509.0, 3009.0, 3579.0])
        self.assertEqual((r["edge"], r["edge_start"], r["edge_end"]), (1.0, 1.0, 1.0))

    def test_said_in_a_mismatch(self):
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B"], edge_start=600, edge_end=60)
        self.assertIn("within 600 s of the start and 60 s of the end none counts",
                      cm.exception.message)
        self.assertEqual((cm.exception.details["edge_start"], cm.exception.details["edge_end"]),
                         (600.0, 60.0))
        with self.assertRaises(OncemoreError) as cm:
            planned(["A", "B"], edge_start=5, edge_end=5)
        self.assertIn("within 5 s of either end none counts", cm.exception.message)

    def test_markers(self):
        plays = [(100.0, 0.9), (500.0, 0.9), (1500.0, 0.9), (3590.0, 0.9)]
        with mock.patch.object(sc, "marker_plays", return_value=(plays, 4.0, 3600.0)):
            r = sc.plan("/r.mp4", ["Opening", "A"], marker="/j.wav", edge_start=600,
                        edge_end=30)
        self.assertEqual(r["chapters"], [0.0, 1500.0])


class TestPages(unittest.TestCase):

    def test_99_names_at_2_a_page(self):
        d = project()
        sc.apply(d, "show", result(99), options={"per_page": 2, "columns": 1})
        ids = [m["id"] for m in d["menus"]]
        self.assertEqual(ids, ["program"] + [f"program-{p}" for p in range(2, 51)])
        # (NEXT on the last goes round to the first, PREV on the first to the last)
        nxt = {b["id"]: b["action"] for b in d["menus"][-1]["buttons"]}
        self.assertEqual(nxt["next"], "menu:program")
        self.assertEqual({b["id"]: b["action"] for b in d["menus"][0]["buttons"]}["prev"],
                         "menu:program-50")
        build_project(d, "/v/project.oncemore.json", check_files=False)
        # 75 names at 8 a page: 10 pages
        d = project()
        sc.apply(d, "show", result(75), options={"per_page": 8})
        self.assertEqual(len(d["menus"]), 10)
        self.assertEqual(d["menus"][-1]["texts"][-1]["text"], "10 / 10")

    def test_is_page(self):
        self.assertTrue(sc.is_page("program-9", "program"))
        self.assertFalse(sc.is_page("program-10", "program"))
        self.assertTrue(sc.is_page("program-10", "program", 50))
        self.assertTrue(sc.is_page("program-50", "program", 50))
        for other in ("program-2025", "program-05", "program-1", "program-51", "program-x"):
            with self.subTest(other=other):
                self.assertFalse(sc.is_page(other, "program", 50))

    def test_a_menu_of_ones_own_named_like_a_page(self):
        own = {"id": "program-12", "buttons": [
            {"id": "b", "label": "X", "x": 60, "y": 60, "action": "title:show"}]}
        d = project()
        d["menus"] = [copy.deepcopy(own)]
        sc.apply(d, "show", result(20))         # (two pages: program-12 is not one)
        self.assertEqual([m["id"] for m in d["menus"]], ["program-12", "program", "program-2"])
        self.assertEqual(d["menus"][0], own)
        d = project()
        d["menus"] = [copy.deepcopy(own)]
        with self.assertRaises(OncemoreError) as cm:
            sc.apply(d, "show", result(30), "program", options={"per_page": 2})
        self.assertIn("'program-12' is the project's own", cm.exception.message)
        # (and the menu the list makes is chosen clear of it)
        d = project()
        d["menus"] = [copy.deepcopy(own)]
        r = result(30)
        sc.apply(d, "show", r, options={"per_page": 2})
        self.assertEqual(r["menu_id"], "program_show")

    def test_long_title_ids(self):
        d = project()
        d["menus"] = [{"id": "program", "buttons": []}]
        d["titles"][0]["id"] = "t" * 40
        r = dict(result(99), names=names(99))
        r["chapters"] = [i * 10.0 for i in range(99)]
        sc.apply(d, "t" * 40, r, options={"per_page": 2})
        self.assertEqual(len(r["menu_id"]), 37)
        self.assertTrue(all(len(m["id"]) <= 40 for m in d["menus"]))
        # (a menu id is 100 at most since §310, 40 before; a made one stays as made)
        sc.menu("p" * 38, "show", names(30), "S", options={"per_page": 2})
        with self.assertRaises(OncemoreError) as cm:
            sc.menu("p" * 98, "show", names(30), "S", options={"per_page": 2})
        self.assertIn("at most 100 characters", cm.exception.message)

    def test_written_again_shorter(self):
        d = project()
        sc.apply(d, "show", result(40), options={"per_page": 2})
        d["titles"][0]["end_action"] = "menu:program-17"
        sc.apply(d, "show", result(40))         # (12 a page: 4 pages)
        self.assertEqual([m["id"] for m in d["menus"]],
                         ["program", "program-2", "program-3", "program-4"])
        self.assertEqual(d["titles"][0]["end_action"], "menu:program")

    def test_odd_names_a_page(self):
        self.assertEqual(sc.menu_options({"per_page": 9, "columns": 3}),
                         {"per_page": 9, "columns": 3})
        pages = sc.menu("p", "show", names(20), "S", options={"per_page": 9, "columns": 3})
        self.assertEqual(len(pages), 3)
        first = [b for b in pages[0]["buttons"] if b["id"].startswith("act")]
        self.assertEqual(len(first), 9)
        self.assertEqual(len({b["x"] for b in first}), 3)
        self.assertEqual(len({b["y"] for b in first}), 3)
        self.assertEqual(sc.menu_options({"per_page": "7"}), {"per_page": 7})
        for bad in ({"per_page": 23}, {"per_page": 1}, {"per_page": 25}):
            with self.subTest(bad=bad), self.assertRaises(OncemoreError):
                sc.menu_options(bad)


class TestLongNames(unittest.TestCase):

    def test_up_to_120(self):
        # (§310: a name of any length is kept; 121 was refused before)
        long = "あ" * 120
        d = project()
        sc.check_names(d, ["A", long])
        sc.apply(d, "show", {"chapters": [0.0, 10.0], "names": ["A", long]})
        self.assertEqual(d["titles"][0]["chapters"][1]["name"], long)
        build_project(d, "/v/project.oncemore.json", check_files=False)
        d["titles"][0]["chapters"][1]["name"] += "い"
        build_project(d, "/v/project.oncemore.json", check_files=False)

    def test_longer_kept(self):
        # (§310: refused by its number before, past 120 characters)
        sc.check_names(project(), ["A", "B", "x" * 121])
        d = project()
        sc.apply(d, "show", {"chapters": [0.0], "names": ["y" * 500]})
        self.assertEqual(d["titles"][0]["chapters"][0]["name"], "y" * 500)


class TestHeading(unittest.TestCase):

    def test_option(self):
        pages = sc.menu("p", "show", names(3), "RECITAL",
                        options={"heading": HEADING, "heading_size": 28})
        self.assertEqual(pages[0]["texts"][0], {"text": HEADING, "x": sc.LEFT, "y": 48, "size": 28})
        self.assertEqual(sc.menu("p", "show", names(3), "RECITAL")[0]["texts"][0],
                         {"text": "RECITAL", "x": sc.LEFT, "y": 48, "size": 36})
        for bad in ({"heading": ""}, {"heading": "x" * 61}, {"heading_size": 50},
                    {"heading_size": 1}, {"heading": 3}):
            with self.subTest(bad=bad), self.assertRaises(OncemoreError):
                sc.menu_options(bad)

    def test_japanese_drawn(self):
        from oncemore import menu as menu_module
        try:
            menu_module.find_font(None, HEADING)
        except OncemoreError:
            self.skipTest("no font with Japanese")
        font = sc.label_font(names(3), HEADING)
        self.assertIsNotNone(font)
        d = project()
        sc.apply(d, "show", result(3), options={"heading": HEADING})
        self.assertEqual(d["menus"][0]["texts"][0]["text"], HEADING)
        build_project(d, "/v/project.oncemore.json", check_files=False)

    def test_kept_when_written_again(self):
        d = project()
        sc.apply(d, "show", result(30), options={"heading": HEADING, "heading_size": 30})
        self.assertEqual([m["texts"][0]["text"] for m in d["menus"]], [HEADING] * 3)
        sc.apply(d, "show", result(30))
        self.assertEqual([(m["texts"][0]["text"], m["texts"][0]["size"]) for m in d["menus"]],
                         [(HEADING, 30)] * 3)
        self.assertEqual(len(d["menus"][0]["texts"]), 2)        # (no second heading)
        # a heading edited by hand on the first page
        d["menus"][0]["texts"][0]["text"] = "春の発表会"
        sc.apply(d, "show", result(30))
        self.assertEqual([m["texts"][0]["text"] for m in d["menus"]], ["春の発表会"] * 3)
        self.assertEqual(len(d["menus"][0]["texts"]), 2)
        # given again: the option wins
        sc.apply(d, "show", result(30), options={"heading": "PROGRAM", "heading_size": 36})
        self.assertEqual([(m["texts"][0]["text"], m["texts"][0]["size"]) for m in d["menus"]],
                         [("PROGRAM", 36)] * 3)

    def test_label_heading_as_before(self):
        d = project()
        sc.apply(d, "show", result(3))
        before = copy.deepcopy(d)
        sc.apply(d, "show", result(3))
        self.assertEqual(d, before)
        # (inside the title-safe area since §197: x 60, y 40 before)
        self.assertEqual(d["menus"][0]["texts"], [{"text": "RECITAL", "x": sc.LEFT, "y": 48,
                                                   "size": 36}])


class TestChaptersOnly(unittest.TestCase):
    """The chapters and their names only, for a chapter menu made from the
    names (auto_chapter_menu) under a top menu of one's own."""

    def own(self):
        d = project()
        d["titles"][0]["auto_chapter_menu"] = True
        d["titles"][0]["chapters"] = [{"time": 0, "poster": 5}, 30]
        d["menus"] = [{"id": "main", "buttons": [
            {"id": "play", "label": "PLAY", "x": 100, "y": 200, "action": "title:show"}]}]
        return d

    def test_no_menu(self):
        d, r = self.own(), result(3)
        before = copy.deepcopy(d)
        sc.apply(d, "show", r, names_menu=False)
        self.assertIsNone(r["menu_id"])
        self.assertEqual(d["titles"][0]["chapters"], [
            {"time": 0.0, "name": "Team 1", "poster": 5}, {"time": 10.0, "name": "Team 2"},
            {"time": 20.0, "name": "Team 3"}])
        self.assertEqual(d["menus"], before["menus"])
        self.assertNotIn("first_play", d["disc"])
        self.assertNotIn("end_action", d["titles"][0])
        codes = [e["code"] for e in sc.effects(before, d, "show", None)]
        self.assertEqual(codes, ["chapters_replaced"])
        # (a name over 120 characters was refused here; taken since §310)
        d2 = self.own()
        sc.apply(d2, "show", {"chapters": [0.0], "names": ["n" * 121]}, names_menu=False)
        self.assertEqual(d2["titles"][0]["chapters"][0]["name"], "n" * 121)

    def test_a_menu_of_names_already(self):
        d = self.own()
        sc.apply(d, "show", result(3))
        before = copy.deepcopy(d)
        r = dict(result(3), names=["X", "Y", "Z"])
        sc.apply(d, "show", r, names_menu=False)
        self.assertEqual(d["menus"], before["menus"])
        fx = {e["code"]: e for e in sc.effects(before, d, "show", None)}
        self.assertEqual(fx["names_menu_kept"]["pages"], ["program"])
        self.assertIn("left as it is", fx["names_menu_kept"]["message"])
        self.assertNotIn("first_play", fx)
        self.assertNotIn("pages_removed", fx)


def _recording(folder):
    # (60 s: an announcement, a pause 3-9 s, then acts apart by 6 s of silence)
    os.makedirs(os.path.join(folder, "media"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=s=320x180:r=30000/1001:d=60", "-f", "lavfi", "-i",
                    "aevalsrc='0.3*sin(2*PI*440*t)*(lt(t,3)+gt(t,9)*lt(t,20)"
                    "+gt(t,26)*lt(t,40)+gt(t,46))':s=48000:d=60",
                    "-c:v", "mpeg4", "-c:a", "aac", "-shortest",
                    os.path.join(folder, "media", "recital.mp4")], check=True)


@unittest.skipUnless(FFMPEG, "needs ffmpeg (drawtext) and ffprobe")
class TestFromTheRecording(unittest.TestCase):
    """The CLI, the app's plan and its dialog, on a recording ffmpeg makes."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-fixed-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        _recording(self.dir)
        self.path = os.path.join(self.dir, "project.oncemore.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(project(), f)

    def load(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_cli(self):
        listed = os.path.join(self.dir, "names.txt")
        with open(listed, "w", encoding="utf-8") as f:
            f.write("Opening\nTeam 1\nTeam 2\n")
        rc, out, err = run_cli("chapters", self.dir, "--names", listed, "--edge-start", "15",
                               "--preroll", "2", "--menu-option", f"heading={HEADING}",
                               "--write")
        self.assertEqual(rc, 0, err + out)
        self.assertIn("(none within 15 s of the start or 1 s of the end)", out)
        chs = self.load()["titles"][0]["chapters"]
        self.assertEqual([c["name"] for c in chs], ["Opening", "Team 1", "Team 2"])
        for got, want in zip([c["time"] for c in chs], [0.0, 24.0, 44.0]):
            self.assertAlmostEqual(got, want, delta=0.3)
        self.assertEqual(self.load()["menus"][0]["texts"][0]["text"], HEADING)
        # (a name of any length is taken since §310; 121 characters was
        # refused before the recording was read)
        with open(listed, "w", encoding="utf-8") as f:
            f.write("Opening\n" + "z" * 121 + "\n")
        rc, out, err = run_cli("chapters", self.dir, "--names", listed)
        self.assertNotIn("longer than 120", err + out)

    def test_chapters_only(self):
        data = self.load()
        data["titles"][0]["auto_chapter_menu"] = True
        data["menus"] = [{"id": "main", "buttons": [
            {"id": "play", "label": "PLAY", "x": 100, "y": 200, "action": "title:show"}]}]
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        listed = os.path.join(self.dir, "names.txt")
        with open(listed, "w", encoding="utf-8") as f:
            f.write("Opening\nTeam 1\nTeam 2\n")
        rc, out, err = run_cli("chapters", self.dir, "--names", listed, "--edge-start", "15",
                               "--no-menu", "--write")
        self.assertEqual(rc, 0, err + out)
        self.assertIn("chapters only, no menu of names", out)
        got = self.load()
        self.assertEqual([c["name"] for c in got["titles"][0]["chapters"]],
                         ["Opening", "Team 1", "Team 2"])
        self.assertEqual(got["menus"], data["menus"])
        self.assertNotIn("first_play", got["disc"])
        self.assertNotIn("end_action", got["titles"][0])
        # the app's plan
        from .test_gui import GuiServer
        s = GuiServer(self.dir)
        self.addCleanup(s.close)
        code, r = s.call("/api/chapters_plan", "POST", {
            "project": data, "title": "show", "names": ["Opening", "Team 1", "Team 2"],
            "edge_start": 15, "no_menu": True})
        self.assertEqual(code, 200, r)
        self.assertEqual((r["menu_id"], r["menu"], r["menus"], r["first_play"]),
                         (None, None, [], None))
        self.assertEqual(r["project"]["menus"], data["menus"])
        if not PLAYWRIGHT:
            return
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.evaluate("commit((p) => { p.titles[0].chapters = ['00:00:00']; })")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-no-menu")
            # (a title with its own chapter menu and no list yet: ticked)
            self.assertTrue(page.is_checked("#nl-no-menu"))
            self.assertIn("名前のメニューを作らない", page.inner_text(".modal, body"))
            page.fill("#nl-names", "Opening\nTeam 1\nTeam 2")
            page.fill("#nl-edge-start", "15")
            page.click("#nl-find")
            page.wait_for_selector("#nl-ok:not([disabled])", timeout=120000)
            self.assertIn("名前のメニューは作りません", page.inner_text("#nl-preview"))
            page.click("#nl-ok")
            self.assertEqual(page.evaluate("P().menus.map((m) => m.id)"), ["main"])
            self.assertEqual([c.get("name") for c in page.evaluate("P().titles[0].chapters")
                              if isinstance(c, dict)], ["Opening", "Team 1", "Team 2"])
            self.assertIsNone(page.evaluate("P().disc.first_play ?? null"))
            # with a list's menu already: not ticked, and kept when ticked
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-no-menu")
            page.uncheck("#nl-no-menu")
            page.fill("#nl-names", "Opening\nTeam 1\nTeam 2")
            page.click("#nl-find")
            page.wait_for_selector("#nl-ok:not([disabled])", timeout=120000)
            page.click("#nl-ok")
            self.assertEqual(page.evaluate("P().menus.map((m) => m.id)"), ["main", "program"])
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-no-menu")
            self.assertFalse(page.is_checked("#nl-no-menu"))
            page.check("#nl-no-menu")
            page.fill("#nl-names", "A\nB\nC")
            page.click("#nl-find")
            page.wait_for_selector("#nl-effects", timeout=120000)
            self.assertIn("名前のメニュー「program」は残ります",
                          page.inner_text("#nl-effects"))
            page.click("#nl-ok")
            self.assertEqual(page.evaluate("P().menus.map((m) => m.id)"), ["main", "program"])
            self.assertEqual(errors, [])
            browser.close()

    def test_mcp(self):
        from oncemore import mcp
        server = mcp.Server([self.dir])

        def call(**args):
            r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "chapters_from_names", "arguments": args,
                "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                          "io.modelcontextprotocol/clientCapabilities": {}}}})
            return r["result"]
        r = call(folder=self.dir, names=["Opening", "Team 1", "Team 2"], edge_start=15,
                 preroll=2, menu={"heading": HEADING})
        self.assertFalse(r["isError"], r)
        out = r["structuredContent"]
        for got, want in zip(out["chapters"], [0.0, 24.0, 44.0]):
            self.assertAlmostEqual(got, want, delta=0.3)
        self.assertEqual((out["edge_start"], out["edge_end"]), (15.0, 1.0))
        self.assertTrue(call(folder=self.dir, names=["A"], preroll=11)["isError"])
        r = call(folder=self.dir, names=["Opening", "Team 1", "Team 2"], edge_start=15,
                 no_menu=True, write=True)
        self.assertFalse(r["isError"], r)
        self.assertIsNone(r["structuredContent"]["menu_id"])
        self.assertEqual(self.load()["menus"], [])
        props = [t for t in server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list",
                                           "params": {"_meta": {
                                               "io.modelcontextprotocol/protocolVersion":
                                               "2026-07-28",
                                               "io.modelcontextprotocol/clientCapabilities": {}}}}
                                          )["result"]["tools"]
                 if t["name"] == "chapters_from_names"][0]["inputSchema"]["properties"]
        self.assertTrue({"preroll", "edge_start", "edge_end"} <= set(props))

    def said(self, page, text):
        for _ in range(1200):
            if text in page.inner_text("#nl-preview"):
                return
            page.wait_for_timeout(100)
        self.fail(page.inner_text("#nl-preview"))

    def test_app(self):
        from .test_gui import GuiServer
        s = GuiServer(self.dir)
        self.addCleanup(s.close)
        body = {"project": self.load(), "title": "show", "names": ["Opening", "Team 1", "Team 2"],
                "edge_start": 15, "preroll": 2, "menu_options": {"heading": HEADING}}
        code, r = s.call("/api/chapters_plan", "POST", body)
        self.assertEqual(code, 200, r)
        for got, want in zip([c["time"] for c in r["chapters"]], [0.0, 24.0, 44.0]):
            self.assertAlmostEqual(got, want, delta=0.3)
        self.assertEqual((r["edge_start"], r["edge_end"], r["edge"]), (15.0, 1.0, None))
        self.assertEqual(r["menu"]["texts"][0]["text"], HEADING)
        code, r = s.call("/api/chapters_plan", "POST", dict(body, preroll=-1))
        self.assertNotEqual(code, 200)   # (no 10 s ceiling since §316; below 0 is refused)
        self.assertIn("a number of seconds from 0", json.dumps(r))
        # (the pages of a list of 50 pages, and only those)
        data = self.load()
        data["menus"] = [{"id": "program-12", "buttons": [
            {"id": "b", "label": "X", "x": 60, "y": 60, "action": "title:show"}]}]
        code, r = s.call("/api/chapters_plan", "POST", dict(body, project=data, edge_start=1,
                                                             edge_end=30, names=["A", "B", "C"]))
        self.assertEqual(code, 200, r)
        self.assertEqual([m["id"] for m in r["menus"]], ["program"])
        if not PLAYWRIGHT:
            return
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            page.click(".nav-item[data-view=title][data-id=show]", timeout=120000)
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-preroll")
            self.assertEqual(page.input_value("#nl-preroll"), "1")
            self.assertEqual(page.input_value("#nl-edge-start"), "1")
            self.assertEqual(page.input_value("#nl-edge-end"), "1")
            self.assertIn("9", page.eval_on_selector_all("[data-nl=per_page] option",
                                                         "os => os.map((o) => o.value)"))
            # a name over 120 characters: taken since §310 (refused by its
            # number before); the recording is looked at
            page.fill("#nl-names", "Opening\n" + "z" * 121)
            page.click("#nl-find")
            self.said(page, "名前は 2 個")
            self.assertNotIn("120 文字", page.inner_text("#nl-preview"))
            # the ends apart, said in a mismatch
            page.fill("#nl-names", "Opening\nTeam 1\nTeam 2\nTeam 3")
            page.fill("#nl-edge-end", "30")
            page.click("#nl-find")
            self.said(page, "秒以内")
            self.assertIn("始まりから 1 秒以内と、終わりから 30 秒以内は数えていません",
                          page.inner_text("#nl-preview"))
            # the start skipped and the preroll, as the CLI's
            page.fill("#nl-names", "Opening\nTeam 1\nTeam 2")
            page.fill("#nl-edge-start", "15")
            page.fill("#nl-edge-end", "1")
            page.fill("#nl-preroll", "2")
            page.evaluate("document.querySelector('#nl-look').open = true")
            page.fill("[data-nl=heading]", HEADING)
            page.fill("[data-nl=heading_size]", "30")
            page.click("#nl-find")
            page.wait_for_selector("#nl-ok:not([disabled])", timeout=120000)
            last = page.evaluate("S.nlLast")
            self.assertEqual((last["preroll"], last["edge_start"], last["edge_end"]), (2, 15, 1))
            self.assertEqual(last["menu"], {"heading": HEADING, "heading_size": 30})
            page.click("#nl-ok")
            chs = page.evaluate("P().titles[0].chapters")
            for got, want in zip([c["time"] if isinstance(c, dict) else c for c in chs],
                                 ["00:00:00", 24.0, 44.0]):
                if isinstance(want, float):
                    from oncemore.project import parse_time
                    self.assertAlmostEqual(parse_time(got), want, delta=0.3)
            self.assertEqual(page.evaluate("P().menus[0].texts[0]"),
                             {"text": HEADING, "x": sc.LEFT, "y": 48, "size": 30})
            # opened again: the settings as last used; after a reload, the
            # heading read back from the list written
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-preroll")
            self.assertEqual(page.input_value("#nl-preroll"), "2")
            self.assertEqual(page.input_value("#nl-edge-start"), "15")
            page.evaluate("closeModal()")
            page.evaluate("S.nlLast = null")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-look")
            self.assertEqual(page.evaluate("nlMenuOptions()"),
                             {"heading": HEADING, "heading_size": 30})
            page.evaluate("closeModal()")
            # the chapter name field takes any length (120 before §310)
            self.assertIsNone(page.get_attribute("[data-ch-name='1']", "maxlength"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
