"""What a walk through the whole app found (DECISIONS §458)."""
import json
import os
import shutil
import unittest

from oncemore import silencechapters, simulate
from oncemore.project import load_project
from tests import test_assistant, test_gui
from tests.test_assistant import sync_playwright, until


def pictured():
    pic = {"y": 40, "w": 150, "h": 84}
    return {"disc": {"standard": "NTSC", "aspect": "16:9"}, "menus": [{"id": "pics", "buttons": [
        {"id": "p1", "label": "01 Open\ning", "x": 60, "y": 130, "size": 20, "action": "chapter:t1:1", "thumbnail": {"x": 60, **pic}},
        {"id": "p2", "label": "02 A long na...", "x": 260, "y": 130, "size": 20, "action": "chapter:t1:2", "thumbnail": {"x": 260, **pic}},
        {"id": "own", "label": "Mine", "x": 460, "y": 130, "size": 20, "action": "chapter:t1:1", "thumbnail": {"x": 460, **pic}}]}]}


class TestLabels(unittest.TestCase):
    def test_a_name_fitted_under_its_picture(self):
        d = pictured()
        got = silencechapters.relabel_pictures(d, "t1", 1, "01 Opening", "02 The opening of the whole evening, long as it is")
        self.assertEqual([x[:2] for x in got], [("pics", "p1")])          # (however broken; not the person's own)
        rows = got[0][2].split("\n")
        self.assertEqual(len(rows) if len(rows) > 1 else 2, 2)
        self.assertTrue(got[0][2].endswith("..."), got)
        got = silencechapters.relabel_pictures(d, "t1", 2, "02 A long name to cut", "03 B")
        self.assertEqual(got, [("pics", "p2", "03 B")])
        self.assertEqual(silencechapters.relabel_pictures(pictured(), "t1", 1, "01 Opening", "01\nOpening")[0][2], "01\nOpening")


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestWalk(unittest.TestCase):
    setUp = test_assistant.TestAssistant.setUp
    open = test_assistant.TestAssistant.open
    project = test_assistant.TestAssistant.project

    def change(self, fn):
        path = os.path.join(self.dir, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        fn(d)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)

    def test_resume_goes_on_where_it_was_left(self):
        self.change(lambda d: d["menus"][0]["buttons"].append({"id": "res", "label": "RESUME", "x": 120, "y": 360, "action": "resume"}))
        sim = simulate.Simulator(load_project(self.dir))
        s = sim.start()
        s = sim.press(sim.press(s, "end"), "enter")
        self.assertEqual(s["title"], "t1")
        s["time"] = 1.25
        s = sim.press(s, "menu")
        self.assertEqual(s["domain"], "menu")
        while s["menu"] != "menu1":
            s = sim.press(s, "title")
        s = sim.press(sim.press(s, "select:res"), "enter")
        self.assertEqual((s["domain"], s["title"], s["time"]), ("title", "t1", 1.25))

    def test_the_preview_is_the_disc(self):
        def two(d):
            d["titles"][0].update(clips=[{"source": "media/open.mp4", "out": 1}, {"source": "media/show.mp4", "in": 3, "out": 4.5}])
            del d["titles"][0]["source"]
            d["menus"][0].update(loop=1, duration=2, end_action="title:open")
        self.change(two)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # a menu open: the disc still starts with what plays first
            page.evaluate("select('menu', 'program')")
            page.keyboard.press("Shift+Space")
            test_assistant.disc_in(page)
            page.locator("#sim-video").wait_for()
            self.assertEqual(page.evaluate("S.sim.state.title"), "open")
            # the clips joined, 1 + 1.5 s, and then the menu, which goes on by itself
            until(page, "document.querySelector('#sim-screen video')?.duration < 3")
            until(page, "S.sim.state.menu === 'menu1' && !!document.querySelector('#sim-idle')?.textContent")
            until(page, "S.sim.state.domain === 'title' && S.sim.state.title === 'open'")
            # from the menu being edited, when asked
            page.locator("#sim-from").click()
            until(page, "S.sim?.state.menu === 'program'")
            page.locator("#sim-restart").click()
            until(page, "S.sim?.state.title === 'open'")
            # over the chapters without a stop: the same video
            page.evaluate("(async () => { const s = structuredClone(S.sim.state); await simCall('select:nope'); })()")
            page.locator("#sim-screen .hit").first.wait_for(timeout=60000)
            page.locator("#sim-screen .hit").first.click()
            until(page, "S.sim.state.title === 't1' && !!document.querySelector('#sim-screen video')")
            page.evaluate("window.v1 = document.querySelector('#sim-screen video')")
            until(page, "S.sim.title.chapter === 2")
            self.assertTrue(page.evaluate("window.v1 === document.querySelector('#sim-screen video') && !v1.paused"))
            # a key from where the video is
            page.locator("#remote [data-key=next]").click()
            until(page, "S.sim.title.chapter === 3")
            self.assertEqual(errors, [])
            browser.close()

    def test_a_converted_chapter_menu_follows(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.on("dialog", lambda d: d.accept())
            page.evaluate("select('title', 't1')")
            page.evaluate("convertChapterMenu('t1')")
            until(page, "generatedMenus().length === 0")
            count = "S.project.menus.flatMap((m) => m.buttons || []).filter((b) => b.thumbnail).length"
            self.assertEqual(page.evaluate(count), 38)
            page.evaluate("select('title', 't1')")
            page.locator("[data-del='4']").click()
            until(page, count + " === 37")
            page.locator("#ch-offer-do").click()
            until(page, "S.project.menus.flatMap((m) => m.buttons || []).some((b) => b.thumbnail && b.label.replace(/\\s/g, '') === '37.Dance38')")
            self.assertEqual(errors, [])
            browser.close()

    def test_a_new_project_asks_for_no_way_through(self):
        self.change(lambda d: d.update(titles=[], menus=[], disc={"label": "NEW", "standard": "NTSC", "aspect": "16:9"}))
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page()
            refused = []
            page.on("response", lambda r: r.status >= 400 and refused.append(r.url.split("?")[0]))
            page.goto(f"{self.server.base}/#token={self.server.app.token}")
            page.locator("#assistant .as-line").wait_for(timeout=60000)
            page.wait_for_timeout(1500)     # (asked half a second after an edit)
            self.assertEqual(refused, [])
            browser.close()

    def test_menus_and_the_assistant(self):
        self.change(lambda d: (d["disc"].pop("first_play"), d["media"] if "media" in d else None))
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # a title nothing plays: by its name, played first
            page.click("[data-as=more]")
            page.locator("[data-fix$=':first']").first.wait_for()
            self.assertIn("Opening", page.locator("#as-panel").inner_text())
            page.locator("[data-fix$=':first']").first.click()
            until(page, "S.project.disc.first_play === 'title:open'")
            self.assertEqual(page.evaluate("S.project.titles[0].end_action"), "menu:menu1")
            # a number of plays: what follows is right under it, and unset is said
            page.evaluate("select('menu', 'menu1')")
            page.locator("#inspector select[data-k=loop]").select_option("2")
            page.locator("#menu-end-unset").wait_for()
            page.locator("#inspector select[data-k=end_action]").select_option("title:open")
            until(page, "!document.querySelector('#menu-end-unset')")
            # the chapter menu's colour, and another item's properties from the top
            page.evaluate("chapterMenuSettings('t1')")
            until(page, "document.activeElement.id === 'cm-on'")
            page.locator("#cm-bgc").fill("#112233")
            until(page, "S.project.titles[1].auto_chapter_menu.background_color === '#112233'")
            page.evaluate("document.querySelector('#inspector').scrollTop = 500; select('menu', 'menu1')")
            self.assertEqual(page.evaluate("document.querySelector('#inspector').scrollTop"), 0)
            self.assertEqual(page.evaluate("[ownNumbers(['1. a', '2. b']), ownNumbers(['a', 'b'])]"), [True, False])
            self.assertEqual(errors, [])
            browser.close()
