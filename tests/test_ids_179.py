"""Round-7 bug hunt, ids and links (DECISIONS §378-§381): the Flowchart's
places take every id a project can have (§378); a chapter menu named after a
title of up to 100 characters, with its pages, can be linked to everywhere
(§379); renaming a title takes the links to its chapter menus and the
buttons over a title with it, and a delete stops them (§380); Import from
template carries disc.audio, disc.chapter_menu and a title's web_quality,
keeps clear of every page a chapter menu can have and keeps a renamed id's
100 characters (§381)."""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import navscript, schemalite
from oncemore import projecttemplates as PT
from oncemore.project import PROJECT_FILENAME, build_project, load_schema

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LONG = "A" * 100                         # the longest id (§310)
CM = f"chapters_{LONG}"                  # its chapter menu: 109 characters


def write(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def basic():
    with open(os.path.join(ROOT, "examples", "basic", "project.oncemore.json"), encoding="utf-8") as f:
        return json.load(f)


def long_project():
    """A title of 100 characters with a chapter menu of two pages, linked to
    from a button, the disc's start and Title key, the Menu key, a script
    and the Flowchart."""
    d = {"version": 1,
         "disc": {"label": "LONG", "standard": "NTSC", "aspect": "16:9",
                  "first_play": f"menu:{CM}", "title_key": f"menu:{CM}_2"},
         "titles": [{"id": LONG, "source": "media/a.mp4", "chapters": [0, 10, 20, 30, 40, 50, 60],
                     "remote_menu": CM, "end_action": "commands:go",
                     "auto_chapter_menu": {"back": "menu:main", "return_to": "main"}}],
         "scripts": {"go": f"play menu:{CM}_2;"},
         "menus": [{"id": "main", "return_to": f"{CM}_2",
                    "buttons": [{"id": "ch", "label": "CHAPTERS", "x": 80, "y": 200,
                                 "action": f"menu:{CM}"},
                                {"id": "ch2", "label": "MORE", "x": 80, "y": 260,
                                 "action": f"menu:{CM}_2"}]}],
         "flowchart": {"positions": {f"title:{LONG}": [1, 2], f"menu:{CM}": [3, 4],
                                     f"menu:{CM}_2": [5, 6], "menu:main": [7, 8]}}}
    return d


class TestLongIds(unittest.TestCase):
    def test_positions_take_every_id(self):
        """§378: a title of 61 to 100 characters, and the chapter menus named
        after it, keep their places in the Flowchart."""
        schema = load_schema()
        d = basic()
        d["flowchart"] = {"positions": {f"title:{LONG}": [1, 2], f"playlist:{LONG}": [1, 2],
                                        f"menu:{LONG}": [1, 2], f"menu:{CM}_999": [1, 2]}}
        self.assertEqual(schemalite.validate(d, schema), [])
        for bad in (f"title:{LONG}A", f"menu:{CM}_9999", "chapter:t1:2"):
            d["flowchart"] = {"positions": {bad: [1, 2]}}
            self.assertNotEqual(schemalite.validate(d, schema), [], bad)

    def test_long_chapter_menu_can_be_linked_to(self):
        """§379: chapters_<100 characters> and its pages are named by every
        link, the Menu key and a menu's Return, and the project checks."""
        d = long_project()
        self.assertEqual(schemalite.validate(d, load_schema()), [])
        tmp = tempfile.mkdtemp(prefix="oncemore-179-")
        self.addCleanup(shutil.rmtree, tmp, True)
        p = build_project(d, os.path.join(tmp, PROJECT_FILENAME), check_files=False)
        self.assertEqual([m.id for m in p.menus if m.id.startswith("chapters_")], [CM, f"{CM}_2"])
        # an id's own limit stays 100 (§310)
        d["menus"][0]["id"] = LONG + "A"
        self.assertNotEqual(schemalite.validate(d, load_schema()), [])

    def test_script_plays_a_long_chapter_menu(self):
        navscript.parse(f"play menu:{CM}_999;")
        navscript.parse(f"play menu:{CM}:c1;")
        with self.assertRaises(navscript.ScriptError):
            navscript.parse(f"play menu:{CM}_9999;")


class TestTemplateImport(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-179t-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"ONCEMORE_TEMPLATES": os.path.join(self.tmp, "lib")})
        env.start()
        self.addCleanup(env.stop)
        self.a = os.path.join(self.tmp, "a")
        self.c = os.path.join(self.tmp, "c")
        for folder in (self.a, self.c):
            write(os.path.join(folder, "media", "t1.mp4"))
        write(os.path.join(self.a, "media", "cmbg.png"), b"chapter menus' background")

    def project(self, **disc):
        return {"version": 1,
                "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9", **disc},
                "titles": [{"id": "t1", "source": "media/t1.mp4", "chapters": [0, 10, 20],
                            "auto_chapter_menu": True}],
                "menus": [{"id": "main", "buttons": [{"id": "p", "label": "P", "x": 1, "y": 1,
                                                     "action": "title:t1"}]}]}

    def test_audio_chapter_menu_and_web_quality_carried(self):
        """§381 (M7): the keys §338 added come with the disc's and the
        titles' settings, a file of the chapter menus' look with them, and
        the report names them."""
        a = self.project(audio={"codec": "lpcm", "loudness": -23},
                         chapter_menu={"chapters_per_page": 8, "background": "media/cmbg.png"})
        a["titles"][0]["web_quality"] = 18
        tid = PT.save(a, "Look", self.a)
        out, rep = PT.import_parts(tid, self.project(), self.c, menus=False, disc=True, titles=True)
        self.assertEqual(out["disc"]["audio"], {"codec": "lpcm", "loudness": -23})
        self.assertEqual(out["disc"]["chapter_menu"],
                         {"chapters_per_page": 8, "background": "media/cmbg.png"})
        with open(os.path.join(self.c, "media", "cmbg.png"), "rb") as f:
            self.assertEqual(f.read(), b"chapter menus' background")
        self.assertEqual(out["titles"][0]["web_quality"], 18)
        self.assertIn("audio", rep["disc"])
        self.assertIn("chapter_menu", rep["disc"])
        self.assertEqual(rep["titles"], ["t1"])
        build_project(out, os.path.join(self.c, PROJECT_FILENAME), check_files=True)

    def test_every_page_of_a_chapter_menu_reserved(self):
        """§381: a Blu-ray chapter menu can have up to 999 pages; a menu of
        the template named like a later one is renamed, not merged."""
        taken = PT.taken_menu_ids(self.project())
        self.assertIn("chapters_t1_120", taken)
        self.assertIn("chapters_t1_999", taken)
        a = self.project()
        a["menus"].append({"id": "chapters_t1_120", "buttons": [
            {"id": "p", "label": "P", "x": 1, "y": 1, "action": "title:t1"}]})
        tid = PT.save(a, "Pages", self.a)
        out, rep = PT.import_parts(tid, self.project(), self.c)
        self.assertEqual(rep["renamed"].get("chapters_t1_120"), "chapters_t1_120-2")

    def test_renamed_id_keeps_its_length(self):
        """§381: an id of 100 characters the project has already is renamed
        to 100 characters, not cut to 40."""
        self.assertEqual(PT._free_id(LONG, {LONG}), LONG[:98] + "-2")
        self.assertEqual(PT._free_id("main", {"main", "main-2"}), "main-3")
        from oncemore import clipboard
        self.assertEqual(clipboard._free(LONG, {LONG}), LONG[:98] + "-2")
        self.assertEqual(clipboard._free("B" * 60, set()), "B" * 60)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestRenameAndDelete(unittest.TestCase):
    """§380 (M3): in the app, the links that name a title's chapter menus
    follow the title's new id; the buttons over a title follow a rename and
    stop with a delete, as a menu's do; a script's play of what is deleted
    plays stop; the question before a delete names them."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-180-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        path = os.path.join(self.dir, PROJECT_FILENAME)
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        t2 = d["titles"][1]
        t2["chapters"] = [0, 4, 8, 12, 16, 20, 24]            # (two chapter-menu pages)
        t2["auto_chapter_menu"] = True
        t2["remote_menu"] = "chapters_t2_2"
        d["titles"][0]["buttons"] = [
            {"id": "go", "start": 0, "x": 10, "y": 10, "width": 40, "height": 40, "action": "title:t2"},
            {"id": "cm", "start": 0, "x": 60, "y": 10, "width": 40, "height": 40,
             "action": "menu:chapters_t2_2"},
            {"id": "home", "start": 0, "x": 110, "y": 10, "width": 40, "height": 40,
             "action": "menu:main"}]
        main = d["menus"][0]
        main["buttons"].append({"id": "cm", "label": "SCENES", "x": 120, "y": 400,
                                "action": "menu:chapters_t2"})
        main["return_to"] = "chapters_t2"
        d["scripts"] = {"s": "play menu:chapters_t2_2;"}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)

    def test_rename_and_delete(self):
        with sync_playwright() as p:
            from .test_gui import TestGuiBrowser
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
            got = page.evaluate("""() => {
                const p = JSON.parse(JSON.stringify(P()));
                renameRefs(p, "title", "t2", "t3"); p.titles[1].id = "t3";
                renameRefs(p, "menu", "main", "home"); p.menus[0].id = "home";
                const main = p.menus[0];
                return { menu: main.buttons.find((b) => b.id === "cm").action, ret: main.return_to,
                         title: p.titles[0].buttons.map((b) => b.action), key: p.titles[1].remote_menu,
                         script: p.scripts.s }; }""")
            self.assertEqual(got, {"menu": "menu:chapters_t3", "ret": "chapters_t3",
                                   "title": ["title:t3", "menu:chapters_t3_2", "menu:home"],
                                   "key": "chapters_t3_2", "script": "play menu:chapters_t3_2;"})
            # delete: the buttons over a title and the script stop, and are named first
            got = page.evaluate("""() => {
                const gone = new Set(["title:t2", ...generatedMenus().filter((g) => g.title === "t2").map((g) => `menu:${g.id}`)]);
                const change = (p) => { p.titles = p.titles.filter((y) => y.id !== "t2"); dropRefs(p, gone, "t2"); };
                const fx = linkEffects(change), p = JSON.parse(JSON.stringify(P()));
                change(p);
                return { title: p.titles[0].buttons.map((b) => b.action), script: p.scripts.s,
                         key: p.titles.find((x) => x.id === "t2") ? "kept" : "gone", fx: fx.links }; }""")
            self.assertEqual(got["title"], ["stop", "stop", "menu:main"])
            self.assertEqual(got["script"], "play stop;")
            self.assertIn("button “go” over title “Sample Title A”", got["fx"])
            self.assertIn("button “cm” over title “Sample Title A”", got["fx"])
            self.assertIn("script “s”", got["fx"])
            # a link to a button of a menu deleted stops too
            got = page.evaluate("""() => {
                const p = { disc: {}, titles: [{ id: "t1", end_action: "menu:x:b", buttons: [{ id: "b", action: "menu:x:b" }] }], menus: [] };
                dropRefs(p, new Set(["menu:x"]), null);
                return [p.titles[0].end_action, p.titles[0].buttons[0].action]; }""")
            self.assertEqual(got, ["stop", "stop"])
            # and in Properties: the title's ID changed, the project is valid
            page.click(".nav-item[data-view=title][data-id=t2]")
            inp = page.locator("#ti-id")
            inp.wait_for()
            inp.fill("t2renamed")
            inp.dispatch_event("change")
            path = os.path.join(self.dir, PROJECT_FILENAME)
            for _ in range(100):
                with open(path, encoding="utf-8") as f:
                    d = json.load(f)
                if d["titles"][1]["id"] == "t2renamed":
                    break
                page.wait_for_timeout(100)
            self.assertEqual(d["titles"][1]["id"], "t2renamed")
            self.assertEqual(d["menus"][0]["buttons"][-1]["action"], "menu:chapters_t2renamed")
            self.assertEqual(d["titles"][0]["buttons"][1]["action"], "menu:chapters_t2renamed_2")
            build_project(d, path, check_files=False)
            self.assertEqual(errors, [])
            browser.close()

    def test_converted_menus_stay_on_rename(self):
        # (a chapter menu converted to ordinary menus (§368) keeps the ids
        # chapters_t2, chapters_t2_2: they are menus of their own now, so a
        # rename of t2 leaves them, their links and their Flowchart places
        # alone; release 1.6.19, §386)
        from oncemore.convertmenu import convert_file
        path = os.path.join(self.dir, PROJECT_FILENAME)
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d["flowchart"] = {"positions": {"menu:chapters_t2": [300, 40], "title:t2": [300, 200]}}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        report = convert_file(self.dir, "t2")
        self.assertEqual(report["menus"], ["chapters_t2", "chapters_t2_2"])
        with sync_playwright() as p:
            from .test_gui import TestGuiBrowser
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
            got = page.evaluate("""() => {
                const p = JSON.parse(JSON.stringify(P()));
                renameRefs(p, "title", "t2", "t3"); p.titles[1].id = "t3";
                return { menu: p.menus[0].buttons.find((b) => b.id === "cm").action,
                         ret: p.menus[0].return_to, title: p.titles[0].buttons.map((b) => b.action),
                         key: p.titles[1].remote_menu, script: p.scripts.s,
                         places: Object.keys(p.flowchart.positions).sort(),
                         chapters: p.menus.find((m) => m.id === "chapters_t2_2").buttons[0].action }; }""")
            self.assertEqual(got, {"menu": "menu:chapters_t2", "ret": "chapters_t2",
                                   "title": ["title:t3", "menu:chapters_t2_2", "menu:main"],
                                   "key": "chapters_t2_2", "script": "play menu:chapters_t2_2;",
                                   "places": ["menu:chapters_t2", "title:t3"],
                                   "chapters": "chapter:t3:7"})
            # in Properties: the title's ID changed, the project is valid
            page.click(".nav-item[data-view=title][data-id=t2]")
            inp = page.locator("#ti-id")
            inp.wait_for()
            inp.fill("t2renamed")
            inp.dispatch_event("change")
            for _ in range(100):
                with open(path, encoding="utf-8") as f:
                    d = json.load(f)
                if d["titles"][1]["id"] == "t2renamed":
                    break
                page.wait_for_timeout(100)
            self.assertEqual(d["titles"][1]["id"], "t2renamed")
            self.assertEqual(d["menus"][0]["buttons"][-1]["action"], "menu:chapters_t2")
            self.assertEqual(d["titles"][0]["buttons"][1]["action"], "menu:chapters_t2_2")
            self.assertIn("chapters_t2_2", [m["id"] for m in d["menus"]])
            build_project(d, path, check_files=False)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
