"""A list of names says what else it changes before it is written
(DECISIONS §176): the chapters a title has are replaced (set by hand or
not), the disc starts on the menu of names when nothing else was set, the
title ends on it, buttons and playlists that play a chapter by its number
now play another act, and pages of an earlier, longer list go. The CLI says
it before --write; the app before OK, and when the dialog opens."""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import silencechapters as sc
from oncemore import tools
from oncemore.scaffold import sample_project

from .helpers import have, run_cli

FFMPEG = have("ffmpeg", "ffprobe") and tools.has_drawtext()

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def plan(names, step=36.0):
    return {"chapters": [i * step for i in range(len(names))], "names": list(names),
            "edge": sc.EDGE}


def project():
    return {"version": 1,
            "disc": {"label": "RECITAL", "standard": "NTSC", "aspect": "16:9", "target": "DVD5"},
            "titles": [{"id": "show", "name": "Recital", "source": "media/recital.mp4",
                        "chapters": [{"time": "00:00:00", "name": "Opening"}, "00:00:30"]}],
            "menus": [{"id": "main", "buttons": [
                {"id": "play", "label": "PLAY", "x": 100, "y": 200, "action": "title:show"},
                {"id": "op", "label": "TEAM 1", "x": 100, "y": 300, "action": "chapter:show:2"}]}],
            "playlists": [{"id": "best", "items": ["show:3", "show"]}]}


def effects(before, result, menu_id=None):
    after = sc.apply(copy.deepcopy(before), "show", result, menu_id)
    return {e["code"]: e for e in sc.effects(before, after, "show", result["menu_id"])}


class TestEffects(unittest.TestCase):
    def test_everything_said(self):
        fx = effects(project(), plan(["Opening", "Team 1", "Team 2"]))
        self.assertEqual(set(fx), {"chapters_replaced", "first_play", "end_action",
                                   "chapter_links"})
        self.assertEqual((fx["chapters_replaced"]["count"], fx["chapters_replaced"]["named"]),
                         (2, 1))
        self.assertIn("chapters set by hand go", fx["chapters_replaced"]["message"])
        self.assertEqual((fx["first_play"]["menu"], fx["first_play"]["was"]), ("program", "main"))
        self.assertEqual((fx["end_action"]["menu"], fx["end_action"]["was"]), ("program", "main"))
        self.assertEqual(fx["chapter_links"]["where"],
                         [{"menu": "main", "button": "op"}, {"playlist": "best"}])
        self.assertIn("menu 'main' button 'op'", fx["chapter_links"]["message"])

    def test_nothing_to_say(self):
        # a title without chapters (one at the start alone), a disc that
        # starts somewhere, a title that ends somewhere: nothing else changes
        data = project()
        data["titles"][0]["chapters"] = ["00:00:00"]
        data["titles"][0]["end_action"] = "menu:main"
        data["disc"]["first_play"] = "menu:main"
        data["menus"][0]["buttons"].pop()
        self.assertEqual(effects(data, plan(["A", "B"])), {})
        data["titles"][0].pop("chapters")
        self.assertEqual(effects(data, plan(["A", "B"])), {})

    def test_the_same_list_again(self):
        data = project()
        data["disc"]["first_play"] = "menu:main"
        sc.apply(data, "show", plan(["A", "B", "C"]))
        self.assertNotIn("chapters_replaced", effects(data, plan(["A", "B", "C"])))
        fx = effects(data, plan(["A", "B", "X"]))
        self.assertEqual(fx["chapters_replaced"]["count"], 3)

    def test_pages_of_a_longer_list(self):
        data = project()
        sc.apply(data, "show", plan([f"Team {i}" for i in range(30)], 10.0))
        self.assertIn("program-2", [m["id"] for m in data["menus"]])
        fx = effects(data, plan(["A", "B", "C"]))
        self.assertEqual(fx["pages_removed"]["pages"], ["program-2", "program-3"])
        self.assertNotIn("first_play", fx)      # (set by the first list)

    def test_a_project_without_menus(self):
        data = project()
        data["menus"] = []
        data.pop("playlists")
        self.assertEqual(set(effects(data, plan(["A", "B"]))), {"chapters_replaced"})


@unittest.skipUnless(FFMPEG, "needs ffmpeg (drawtext) and ffprobe")
class TestSaid(unittest.TestCase):
    """The CLI before and after --write, the app's plan, and its dialog."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-fx-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        os.makedirs(os.path.join(self.dir, "media"))
        # (three acts apart by 6 s of silence)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:r=30000/1001:d=40", "-f", "lavfi", "-i",
                        "aevalsrc='0.3*sin(2*PI*440*t)*(lt(t,10)+gt(t,16)*lt(t,26)+gt(t,32))'"
                        ":s=48000:d=40", "-c:v", "mpeg4", "-c:a", "aac", "-shortest",
                        os.path.join(self.dir, "media", "recital.mp4")], check=True)
        self.path = os.path.join(self.dir, "project.oncemore.json")
        self.save(project())
        self.names = os.path.join(self.dir, "names.txt")
        with open(self.names, "w", encoding="utf-8") as f:
            f.write("Opening\nTeam 1\nTeam 2\n")

    def save(self, data):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def load(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_cli(self):
        rc, out, err = run_cli("chapters", self.dir, "--names", self.names)
        self.assertEqual(rc, 0, err + out)
        self.assertIn("note: the 2 chapter(s) title 'show' has now (1 with a name) are replaced",
                      out)
        self.assertIn("note: the disc will start on menu 'program', not on 'main'", out)
        self.assertIn("note: when title 'show' ends, menu 'program' shows, not 'main'", out)
        self.assertIn("menu 'main' button 'op', playlist 'best'", out)
        self.assertLess(out.index("note:"), out.index("Not written"))
        self.assertEqual(self.load(), project())                # (nothing written)
        rc, out, err = run_cli("--json", "chapters", self.dir, "--names", self.names, "--write")
        self.assertEqual(rc, 0, err + out)
        res = [json.loads(x) for x in out.splitlines() if '"result"' in x or '"effects"' in x][-1]
        res = res.get("result", res)
        self.assertEqual([e["code"] for e in res["effects"]],
                         ["chapters_replaced", "first_play", "end_action", "chapter_links"])
        self.assertEqual(self.load()["disc"]["first_play"], "menu:program")

    def test_app(self):
        from .test_gui import GuiServer
        s = GuiServer(self.dir)
        self.addCleanup(s.close)
        code, r = s.call("/api/chapters_plan", "POST",
                         {"project": self.load(), "title": "show",
                          "names": ["Opening", "Team 1", "Team 2"]})
        self.assertEqual(code, 200, r)
        self.assertEqual([e["code"] for e in r["effects"]],
                         ["chapters_replaced", "first_play", "end_action", "chapter_links"])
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
            page.wait_for_selector("#nl-has-chapters")
            self.assertIn("チャプターが 2 個あります", page.inner_text("#nl-has-chapters"))
            self.assertIn("手で打ったチャプターと名前は消えます", page.inner_text("#nl-has-chapters"))
            page.fill("#nl-names", "Opening\nTeam 1\nTeam 2")
            page.click("#nl-find")
            page.wait_for_selector("#nl-effects", timeout=120000)
            said = page.inner_text("#nl-effects")
            for text in ("今あるチャプター 2 個（名前も）が置き換わります",
                         "ディスクは「main」ではなく、名前のメニュー「program」から始まります",
                         "「main」から始めたいときは",
                         "このタイトルが終わると、「main」ではなく名前のメニュー「program」が出ます",
                         "メニュー「main」のボタン「op」、プレイリスト「best」"):
                self.assertIn(text, said)
            self.assertFalse(page.is_disabled("#nl-ok"))
            # OK keeps a poster frame set by hand (DECISIONS §179)
            page.evaluate("closeModal()")
            page.evaluate("commit((p) => { p.titles[0].chapters = [{time: '00:00:00', poster: '00:00:03'}, '00:00:30']; })")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.fill("#nl-names", "Opening\nTeam 1\nTeam 2")
            page.click("#nl-find")
            page.wait_for_selector("#nl-ok:not([disabled])", timeout=120000)
            page.click("#nl-ok")
            chs = page.evaluate("P().titles[0].chapters")
            self.assertEqual(chs[0], {"time": "00:00:00", "name": "Opening", "poster": "00:00:03.000"})
            self.assertTrue(all("poster" not in c for c in chs[1:] if isinstance(c, dict)))
            # a title without chapters: nothing said when the dialog opens
            page.evaluate("closeModal()")
            page.evaluate("commit((p) => { p.titles[0].chapters = ['00:00:00']; })")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            page.wait_for_selector("#nl-names")
            self.assertEqual(page.locator("#nl-has-chapters").count(), 0)
            self.assertEqual(errors, [])
            browser.close()


class TestPostersKept(unittest.TestCase):
    """A poster frame chosen by hand stays with the chapter it falls in when
    a list is written again (DECISIONS §179)."""

    def test_kept_where_it_falls(self):
        data = project()
        data["titles"][0]["chapters"] = [
            {"time": "00:00:00", "poster": "00:00:05"}, {"time": 30, "poster": 50},
            {"time": 60, "poster": 70.5}, {"time": 80, "poster": "00:01:30"}]
        sc.apply(data, "show", plan(["A", "B", "C"]))       # (0, 36, 72)
        got = data["titles"][0]["chapters"]
        self.assertEqual([c.get("poster") for c in got], ["00:00:05", 50, "00:01:30"])
        self.assertEqual([c["name"] for c in got], ["A", "B", "C"])
        # (two in one chapter: the first; 70.5 fell in B with 50)
        from oncemore.project import build_project
        p = build_project(dict(data, menus=data["menus"]), "/v/project.oncemore.json",
                          check_files=False)
        self.assertEqual(p.titles[0].chapter_posters, [5.0, 50.0, 90.0])

    def test_none_chosen(self):
        data = project()
        sc.apply(data, "show", plan(["A", "B"]))
        self.assertTrue(all("poster" not in c for c in data["titles"][0]["chapters"]))


class TestSampleUntouched(unittest.TestCase):
    def test_sample_title_with_chapters(self):
        # the sample's title has chapters 0, 8, 16 without names
        data = sample_project()
        data["disc"].pop("first_play")
        after = sc.apply(copy.deepcopy(data), "t1", plan(["A", "B"]))
        codes = [e["code"] for e in sc.effects(data, after, "t1", "program")]
        self.assertEqual(codes, ["chapters_replaced", "first_play"])


if __name__ == "__main__":
    unittest.main()
