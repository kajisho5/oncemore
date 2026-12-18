"""A title's generated chapter menu made ordinary menus (#233, DECISIONS §368):
the menus the build reads from them are the generated ones, links still go
to the same pages, the title's auto_chapter_menu is off, the project stays
valid; the command, the MCP tool, the preview and the simulator agree; and
the app's *Convert to ordinary menus…* asks first and is undone in one."""

import copy
import dataclasses
import json
import os
import shutil
import tempfile
import unittest

from oncemore.project import build_project

from .helpers import have, json_lines, read_rgba_png, run_cli

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def project(cm, menus=True):
    """Two titles, the first with chapter menu `cm`; a main menu (unless
    `menus` is false) linking to it, and to its second page if it has one."""
    base = (cm.get("id") if isinstance(cm, dict) else None) or "chapters_t1"
    d = {"version": 1,
         "disc": {"label": "SPORTS", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:main"},
         "titles": [{"id": "t1", "name": "Sports Day", "source": "a.mp4",
                     "chapters": ["0", {"time": "8", "poster": "11"},
                                  {"time": "16", "name": "Relay of the third year, final heat"},
                                  "24", "32"],
                     "end_action": f"menu:{base}", "remote_menu": base,
                     "auto_chapter_menu": cm},
                    {"id": "t2", "name": "B", "source": "b.mp4", "end_action": "menu:main"}],
         "menus": [{"id": "main", "return_to": base,
                    "buttons": [{"id": "ch", "label": "CHAPTERS", "x": 100, "y": 200,
                                 "action": f"menu:{base}"}]}]}
    if isinstance(cm, dict) and cm.get("chapters_per_page", 6) == 2:
        d["menus"][0]["buttons"].append({"id": "p2", "label": "PAGE 2", "x": 100, "y": 260,
                                         "action": f"menu:{base}_2:ch3"})
    if not menus:
        d["menus"] = []
        del d["disc"]["first_play"]
        for t in d["titles"]:
            t.pop("end_action")
            t.pop("remote_menu", None)
    return d


LOOK = {"id": "chapters", "back": "menu:main", "chapters_per_page": 2,
        "thumbnail_offset": 2.5, "thumbnail_mask": "rounded", "label_align": "center",
        "heading_align": "center", "highlight_color": "#00FF00", "text_color": "#ABCDEF",
        "label_size": 24, "still": True}


def menus_of(p, ids):
    return {mid: dataclasses.asdict(p.menu(mid)) for mid in ids}


class TestConvert(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-368-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def convert(self, data, tid="t1"):
        from oncemore.convertmenu import convert
        return convert(data, tid, self.path)

    def same_as_generated(self, data, theme=None):
        if theme:
            data["disc"]["theme"] = theme
        before = build_project(copy.deepcopy(data), self.path, check_files=False)
        new, report = self.convert(data)
        after = build_project(copy.deepcopy(new), self.path, check_files=False)
        a, b = menus_of(before, report["menus"]), menus_of(after, report["menus"])
        for mid in report["menus"]:
            self.assertTrue(a[mid].pop("generated"))
            self.assertFalse(b[mid].pop("generated"))
            self.assertEqual(a[mid], b[mid], mid)
        return before, new, report

    def test_the_menus_are_the_generated_ones(self):
        before, new, report = self.same_as_generated(project(dict(LOOK)))
        self.assertEqual(report["menus"], ["chapters", "chapters_2", "chapters_3"])
        # one menu a page, after the project's own, in the order of the pages
        self.assertEqual([m["id"] for m in new["menus"]],
                         ["main", "chapters", "chapters_2", "chapters_3"])
        page1, page2 = new["menus"][1], new["menus"][2]
        self.assertEqual(page1["texts"][0]["text"], "Sports Day  (1/3)")
        self.assertEqual([b["id"] for b in page2["buttons"]], ["ch3", "ch4", "back", "prev", "next"])
        b = {x["id"]: x for x in page2["buttons"]}
        self.assertEqual(b["ch3"]["action"], "chapter:t1:3")
        self.assertEqual(b["ch3"]["thumbnail"]["mask"], "rounded")
        self.assertEqual(b["ch3"]["thumbnail"]["offset"], 2.5)       # (its own, not the disc's)
        self.assertEqual(b["back"]["action"], "menu:main")
        self.assertEqual(b["prev"]["action"], "menu:chapters")
        self.assertEqual(b["next"]["action"], "menu:chapters_3")
        self.assertEqual(b["prev"]["nav"], {"left": "back", "right": "next"})
        self.assertEqual(page1["highlight_color"], "#00FF00")
        self.assertTrue(page1["still"])
        # chapter 2's poster frame is its own time
        self.assertEqual(page1["buttons"][1]["thumbnail"]["time"], 11.0)
        # the title's chapter menu is off; the project is valid, files and all
        self.assertNotIn("auto_chapter_menu", new["titles"][0])
        self.assertFalse(any(m.generated for m in
                             build_project(copy.deepcopy(new), self.path, check_files=False).menus))

    def test_two_line_labels_and_even_frames(self):
        cm = {"id": "chapters", "back": "menu:main", "chapters_per_page": 3,
              "label_format": "The chapter that has a rather long name {n}"}
        before, new, _ = self.same_as_generated(project(cm))
        labels = [b["label"] for b in new["menus"][1]["buttons"] if b["id"].startswith("ch")]
        self.assertTrue(all("\n" in x for x in labels), labels)
        self.assertTrue(new["menus"][1]["even_frames"])

    def test_theme_and_defaults(self):
        # a theme keeps applying; a chapter menu's own background colour stays
        _, new, _ = self.same_as_generated(project({"id": "chapters"}),
                                           theme={"highlight_color": "#112233"})
        self.assertNotIn("highlight_color", new["menus"][1])
        self.assertEqual(new["menus"][1]["background_color"], "#101820")
        _, new, _ = self.same_as_generated(project(True),
                                           theme={"background_color": "#223344"})
        self.assertNotIn("background_color", new["menus"][1])
        self.assertEqual(new["menus"][1]["id"], "chapters_t1")

    def test_links_still_go_to_the_pages(self):
        data = project(dict(LOOK))
        data["scripts"] = {"s": "play menu:chapters_2;"}
        data["menus"][0]["buttons"][0]["action"] = "commands:s"
        new, _ = self.convert(data)
        p = build_project(copy.deepcopy(new), self.path, check_files=False)
        t1 = p.title("t1")
        self.assertEqual((t1.end_action, t1.remote_menu), ("menu:chapters", "chapters"))
        self.assertEqual(p.menu("main").return_to, "chapters")
        self.assertEqual([b.action for b in p.menu("main").buttons],
                         ["commands:s", "menu:chapters_2:ch3"])
        self.assertIn("ch3", [b.id for b in p.menu("chapters_2").buttons])

    def test_a_project_without_menus_plays_as_before(self):
        data = project({"id": "chapters"}, menus=False)
        before = build_project(copy.deepcopy(data), self.path, check_files=False)
        self.assertEqual(before.disc.first_play, "title:t1")
        new, report = self.convert(data)
        self.assertEqual(report["kept"], ["disc.first_play", "titles.t1.end_action",
                                          "titles.t2.end_action"])
        after = build_project(copy.deepcopy(new), self.path, check_files=False)
        self.assertEqual(after.disc.first_play, "title:t1")
        self.assertEqual([t.end_action for t in after.titles], ["stop", "stop"])
        # (no BACK: the generated menu had nowhere to go back to either)
        self.assertNotIn("back", [b.id for b in after.menu("chapters").buttons])

    def test_refused(self):
        from oncemore.errors import OncemoreError
        data = project(dict(LOOK))
        with self.assertRaises(OncemoreError) as e:
            self.convert(data, "t2")
        self.assertEqual(e.exception.code, "no_chapter_menu")
        with self.assertRaises(OncemoreError) as e:
            self.convert(data, "nope")
        self.assertEqual(e.exception.code, "no_title")
        self.assertIn("auto_chapter_menu", data["titles"][0])        # (not changed)

    def test_a_page_too_long_for_a_menu_id_refused(self):
        # (a chapter menu named after a long title can be
        # linked to (§379), but its pages cannot be menus of their own (an
        # id has 100 characters, §310): refused with a reason, not as an
        # invalid project; release 1.6.19, §386)
        from oncemore.errors import OncemoreError
        tid = "t" * 90                  # (chapters_<90> is 99 characters, its page 2 101)
        data = json.loads(json.dumps(project({"chapters_per_page": 2}))
                          .replace("chapters_t1", f"chapters_{tid}")
                          .replace('"chapter:t1', f'"chapter:{tid}')
                          .replace('"id": "t1"', f'"id": "{tid}"'))
        build_project(copy.deepcopy(data), self.path, check_files=False)
        with self.assertRaises(OncemoreError) as e:
            self.convert(data, tid)
        self.assertEqual(e.exception.code, "convert_id_long")
        self.assertEqual(e.exception.params["menu"], f"chapters_{tid}_2")
        self.assertIn("auto_chapter_menu", data["titles"][0])        # (not changed)
        # (a title of 88 characters converts: chapters_<88>_3 is 99)
        tid = "t" * 88
        data = json.loads(json.dumps(project({"chapters_per_page": 2}))
                          .replace("chapters_t1", f"chapters_{tid}")
                          .replace('"chapter:t1', f'"chapter:{tid}')
                          .replace('"id": "t1"', f'"id": "{tid}"'))
        new, report = self.convert(data, tid)
        self.assertEqual(report["menus"][-1], f"chapters_{tid}_3")
        build_project(new, self.path, check_files=False)
        # and every error code the app says has its words in both languages
        with open(os.path.join(ROOT, "oncemore", "gui", "static", "app.js"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("err_convert_id_long:"), 2)

    def test_a_picture_label_of_ones_own(self):
        # two lines on a button with a thumbnail, one on any other (§355)
        data = project({"id": "chapters"})
        data["menus"][0]["buttons"] += [
            {"id": "pic", "label": "  One\r\n\ttwo \nthree ", "x": 300, "y": 100,
             "action": "chapter:t1:2", "thumbnail": {"x": 300, "y": 120, "w": 100, "h": 60,
                                                     "offset": 3}},
            {"id": "txt", "label": "One\ntwo", "x": 300, "y": 300, "action": "title:t2"}]
        p = build_project(data, self.path, check_files=False)
        b = {x.id: x for x in p.menu("main").buttons}
        self.assertEqual(b["pic"].label, "One\ntwo three")
        self.assertEqual(b["txt"].label, "One two")
        self.assertEqual((b["pic"].thumb.time, b["pic"].thumb.offset, b["pic"].thumb.chapter),
                         (11.0, 3.0, 1))

    def test_schema_copies_agree(self):
        with open(os.path.join(ROOT, "schema", "project.schema.json"), "rb") as a, \
                open(os.path.join(ROOT, "oncemore", "project.schema.json"), "rb") as b:
            one = a.read()
            self.assertEqual(one, b.read())
        d = json.loads(one)["$defs"]
        self.assertIn("even_frames", d["menu"]["properties"])
        self.assertIn("offset", d["button"]["properties"]["thumbnail"]["properties"])


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestOnTheSample(unittest.TestCase):
    """The sample project (`oncemore init`), its chapter menu two to a page:
    converted by the command, previewed and pressed."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="oncemore-368-sample-")
        cls.before = os.path.join(cls.dir, "before")
        rc, out, err = run_cli("init", cls.before)
        assert rc == 0, err
        path = os.path.join(cls.before, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d["titles"][0]["auto_chapter_menu"]["chapters_per_page"] = 2
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
        cls.after = os.path.join(cls.dir, "after")
        shutil.copytree(cls.before, cls.after)
        cls.rc, cls.out, cls.err = run_cli("convert-chapter-menu", cls.after, "--title", "t1",
                                           "--json")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, True)

    def converted(self):
        """The `after` project is the converted one (else the checks below
        would compare the sample with itself)."""
        with open(os.path.join(self.after, "project.oncemore.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.assertNotIn("auto_chapter_menu", d["titles"][0], self.err)

    def test_the_command(self):
        self.assertEqual(self.rc, 0, self.err)
        res = json_lines(self.out)[-1]
        self.assertEqual(res["menus"], ["chapters", "chapters_2"])
        with open(os.path.join(self.after, "project.oncemore.json"), encoding="utf-8") as f:
            d = json.load(f)
        self.assertNotIn("auto_chapter_menu", d["titles"][0])
        self.assertEqual([m["id"] for m in d["menus"]], ["main", "chapters", "chapters_2"])
        rc, _, err = run_cli("validate", self.after, "--no-media")
        self.assertEqual(rc, 0, err)
        # a second time: nothing to convert
        rc, out, _ = run_cli("convert-chapter-menu", self.after, "--title", "t1", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("has no chapter menu", json_lines(out)[-1]["message"])

    def test_the_mcp_tool(self):
        from oncemore import mcp
        from .test_mcp import MODERN
        d = os.path.join(self.dir, "mcp")
        shutil.copytree(self.before, d)
        server = mcp.Server([self.dir])
        r = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                           "params": {"name": "convert_chapter_menu",
                                      "arguments": {"folder": d, "title": "t1"},
                                      "_meta": MODERN}})["result"]
        self.assertFalse(r["isError"], r)
        self.assertEqual(r["structuredContent"]["menus"], ["chapters", "chapters_2"])

    def test_the_preview_is_the_same(self):
        self.converted()
        for mid in ("chapters", "chapters_2"):
            pics = []
            for d in (self.before, self.after):
                out = os.path.join(self.dir, f"{os.path.basename(d)}-{mid}.png")
                rc, _, err = run_cli("preview-menu", d, "--menu", mid, "-o", out)
                self.assertEqual(rc, 0, err)
                pics.append(read_rgba_png(out))
            (w, h, a), (w2, h2, b) = pics
            self.assertEqual((w, h), (w2, h2))
            worst = max(abs(x - y) for p, q in zip(a, b) for x, y in zip(p, q))
            differ = sum(p != q for p, q in zip(a, b))
            # (measured: 0, the same picture byte for byte)
            self.assertLessEqual(worst, 2, mid)
            self.assertLessEqual(differ, w * h // 1000, mid)

    def walk(self, folder):
        """Where each key of each button of the chapter menu's pages goes."""
        from oncemore.menu import MenuBuilder
        from oncemore.project import load_project
        from oncemore.simulate import Simulator
        p = load_project(folder, check_files=False)
        work = tempfile.mkdtemp(prefix="oncemore-368-sim-")
        try:
            mb = MenuBuilder(p, work)
            layouts = {m.id: [{"id": g.id, "rect": g.rect, "nav": g.nav, "auto": g.auto,
                               "action": g.action} for g in mb.layout(m)] for m in p.menus}
        finally:
            shutil.rmtree(work, True)
        sim = Simulator(p, layouts)
        out = {}
        for mid in ("chapters", "chapters_2"):
            for b in p.menu(mid).buttons:
                for key in ("enter", "up", "down", "left", "right"):
                    s = sim.start()
                    sim.press(s, "select:ch")
                    sim.press(s, "enter")
                    if mid == "chapters_2":
                        sim.press(s, "select:next")
                        sim.press(s, "enter")
                    self.assertEqual(sim.view(s)[:2], ("menu", mid))
                    sim.press(s, f"select:{b.id}")
                    sim.press(s, key)
                    out[(mid, b.id, key)] = tuple(sim.view(s))
        return out

    def test_the_buttons_go_where_they_went(self):
        self.converted()
        before, after = self.walk(self.before), self.walk(self.after)
        self.assertEqual(before, after)
        self.assertEqual(after[("chapters", "ch2", "enter")], ("title", 1, 2))
        self.assertEqual(after[("chapters_2", "ch3", "enter")], ("title", 1, 3))
        self.assertEqual(after[("chapters", "next", "enter")][:2], ("menu", "chapters_2"))
        self.assertEqual(after[("chapters_2", "prev", "enter")][:2], ("menu", "chapters"))
        self.assertEqual(after[("chapters", "back", "enter")][:2], ("menu", "main"))


@unittest.skipUnless(PLAYWRIGHT and have("ffmpeg", "ffprobe"), "needs playwright and ffmpeg")
class TestConvertInTheApp(unittest.TestCase):
    def setUp(self):
        from .test_gui import GuiServer
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-368-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def until(self, page, test, what):
        for _ in range(150):
            try:
                if test(self.project()):
                    return
            except (KeyError, IndexError, TypeError, ValueError):
                pass
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_convert_button(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors, asked = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
            # asked first; No leaves the project as it is
            page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
            page.click("#cm-convert")
            page.wait_for_timeout(500)
            self.assertIn("no longer follow the chapters", asked[0])
            self.assertIn("auto_chapter_menu", self.project()["titles"][0])
            page.once("dialog", lambda d: d.accept())
            page.click("#cm-convert")
            self.until(page, lambda pr: "auto_chapter_menu" not in pr["titles"][0]
                       and [m["id"] for m in pr["menus"]] == ["main", "chapters"], "converted")
            # the first new menu is selected, an ordinary one: its buttons are elements
            page.wait_for_function("() => S.sel.view === 'menu' && S.sel.id === 'chapters'")
            self.assertEqual(page.locator(".stage .el.button").count(), 4)
            page.evaluate("undo()")
            self.until(page, lambda pr: "auto_chapter_menu" in pr["titles"][0]
                       and [m["id"] for m in pr["menus"]] == ["main"], "undone")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
