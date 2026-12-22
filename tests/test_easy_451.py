"""Things that were hard to find or to understand in the app (DECISIONS §451)."""
import shutil
import unittest

from tests import test_assistant
from tests.test_assistant import sync_playwright, until


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestEasy(unittest.TestCase):
    setUp = test_assistant.TestAssistant.setUp
    open = test_assistant.TestAssistant.open
    project = test_assistant.TestAssistant.project

    def test_links_and_menus(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # the menu shown is the tab's menu from the start
            self.assertIn(page.evaluate("S.sel.id"), page.locator("[data-ctab=menu]").inner_text())
            # the links in groups, one for each, the menus' buttons last
            page.evaluate("select('menu', 'menu1'); S.element = {kind: 'button', i: 0}; S.sels = [S.element]; renderInspector()")
            groups = page.evaluate("[...document.querySelectorAll('#inspector select[data-k=action] optgroup')].map((g) => g.label)")
            self.assertEqual(len(groups), len(set(groups)))
            self.assertEqual(groups[-1], page.evaluate("t('og_buttons')"))
            self.assertIn(page.evaluate("t('og_auto')"), groups)
            # a new button says that it leads nowhere, and so does the assistant
            self.assertEqual(page.locator("#link-none").count(), 0)
            page.evaluate("addMenuButton()")
            page.locator("#link-none").wait_for()
            self.assertEqual(page.evaluate("assistProblems([]).filter((x) => x.fixes[0] === 'link').length"), 1)
            page.evaluate("ASSIST_FIX.link(assistProblems([]).find((x) => x.fixes[0] === 'link'))")
            self.assertEqual(page.evaluate("document.activeElement.dataset.k"), "action")
            # the arrows' names in the app's language
            self.assertIn(page.evaluate("t('dir_up')"), page.locator("#inspector").inner_text())
            # the disc's settings, a row of the project's list
            page.locator(".proj-table .nav-item[data-view=settings]").click()
            self.assertEqual(page.evaluate("S.sel.view"), "disc")
            self.assertEqual(errors, [])
            browser.close()

    def test_a_chapter_menu_the_app_makes(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            gen = page.evaluate("generatedMenus()[0].id")
            page.evaluate("(id) => select('menu', id)", gen)
            self.assertEqual(page.locator(".auto-menu button").count(), 3)
            page.locator(".auto-menu button").first.click()
            self.assertEqual(page.evaluate("S.sel.view"), "title")
            self.assertEqual(page.evaluate("document.activeElement.id"), "cm-on")
            page.locator(f".proj-table .nav-item[data-id='{gen}']").click(button="right")
            page.locator(".popup").wait_for()
            self.assertIn(page.evaluate("t('cm_convert')"), page.locator(".popup").inner_text())
            page.keyboard.press("Escape")
            page.on("dialog", lambda d: d.accept())
            page.evaluate("(id) => select('menu', id)", gen)
            page.locator(".auto-menu button").nth(2).click()
            self.assertEqual(page.evaluate("generatedMenus().length"), 0)
            # what follows the video: under its name, saying where "automatic" goes
            self.assertIn("menu1", page.locator("#inspector select[data-k=end_action] option").first.inner_text())
            self.assertEqual(errors, [])
            browser.close()

    def test_warnings_in_the_app_s_words(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            until(page, "S.check && S.check.navigation && S.check.navigation.some((n) => n.level === 'warning')")
            page.evaluate("renderStatus()")
            page.locator("#st-warnings").click()
            text = page.locator("#modal-body").inner_text()
            self.assertNotIn("cannot be reached from the start", text)
            page.locator("[data-warn-go]").first.click()
            self.assertTrue(page.locator("#modal").is_hidden())
            self.assertIn(page.evaluate("S.sel.view"), ("menu", "title"))
            self.assertEqual(errors, [])
            browser.close()

    def test_a_thumbnail_chosen_on_the_menu(self):
        chapter = lambda page, i: self.project(page)["titles"][1]["chapters"][i]
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('menu', generatedMenus()[0].id)")
            page.locator("[data-spot='2']").wait_for(timeout=60000)
            page.locator("[data-spot='2']").click()
            until(page, "document.querySelector('#ch-edit-img').naturalWidth > 0")
            # as it is: automatic, one second in; opened and closed, nothing is written
            self.assertEqual(page.locator("#ch-edit-time").inner_text(), "00:00:05.000")
            self.assertTrue(page.locator("#ch-edit-auto").is_disabled())
            page.locator("#ch-edit-ok").click()
            self.assertNotIn("poster", chapter(page, 2))
            # a second back, in the chapter: its start
            page.evaluate("editChapterLabel('t1', 2, document.querySelector('#stage'))")
            page.locator("[data-pic-step='-1']").click()
            page.locator("[data-pic-step='-1']").click()
            page.locator("#ch-edit-ok").click()
            until(page, "!!S.project.titles[1].chapters[2].poster")
            self.assertEqual(chapter(page, 2)["poster"], "00:00:04.000")
            self.assertEqual(chapter(page, 2)["name"], "03. Dance 3")
            page.evaluate("editChapterLabel('t1', 2, document.querySelector('#stage'))")
            page.locator("#ch-edit-auto").click()
            page.locator("#ch-edit-ok").click()
            until(page, "!S.project.titles[1].chapters[2].poster")
            # the button beside the chapter: another place is that frame, the same place automatic
            page.evaluate("select('title', 't1')")
            for at, want in (("00:00:04.400", True), ("00:00:05.200", True), (None, False)):
                if at:
                    page.fill("#tc-input", at)
                    page.press("#tc-input", "Enter")
                page.locator("[data-poster='2']").click()
                self.assertEqual("poster" in chapter(page, 2), want, at)
            self.assertEqual(errors, [])
            browser.close()

    def test_the_preview_plays_the_video(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('sim')")
            # the opening, then on to its menu by itself; the show, by its button
            page.locator("#sim-video").wait_for(timeout=60000)
            self.assertIn(page.evaluate("t('sim_still')"), page.locator("#sim-still").inner_text())
            page.locator("#remote [data-key=play]").click()
            until(page, "S.sim.state.domain === 'menu'")
            page.locator("#sim-screen .hit").first.wait_for(timeout=60000)
            page.locator("#sim-screen .hit").first.click()
            until(page, "S.sim.state.domain === 'title' && !!document.querySelector('#sim-video')")
            self.assertEqual(page.locator("#sim-screen video").count(), 0)
            page.locator("#sim-screen").press("Space")
            # chapter after chapter (2 s each), without a key
            until(page, "S.sim.title.chapter === 2")
            until(page, "document.querySelector('#sim-screen video')?.currentTime > 2.2")
            page.locator("#sim-video").click()
            self.assertTrue(page.evaluate("document.querySelector('#sim-screen video').paused"))
            self.assertEqual(errors, [])
            browser.close()

    def test_a_converted_chapter_menu_follows(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.on("dialog", lambda d: d.accept())
            page.evaluate("convertChapterMenu('t1')")
            until(page, "generatedMenus().length === 0")
            button = lambda: next(b for m in self.project(page)["menus"] for b in m["buttons"] if b.get("thumbnail") and b["action"] == "chapter:t1:3")
            # chosen beside the title: the menu's button shows it; cleared, automatic again
            page.evaluate("select('title', 't1')")
            page.locator("[data-seek='4']").click()
            page.locator("[data-step='1']").first.click()
            page.locator("[data-poster='2']").click()
            self.assertEqual(button()["thumbnail"]["time"], 5)
            page.locator("[data-poster='2']").click()
            self.assertNotIn("time", button()["thumbnail"])
            # chosen on the menu itself, with its name
            page.evaluate("""() => { const m = S.project.menus.find((x) => x.buttons.some((b) => b.thumbnail)); select('menu', m.id);
                S.element = {kind: 'button', i: m.buttons.findIndex((b) => b.action === 'chapter:t1:3')}; S.sels = [S.element]; renderInspector(); }""")
            page.locator("#th-edit").click()
            page.locator("[data-pic-step='-1']").click()
            page.locator("#ch-edit-text").fill("03. Third")
            page.locator("#ch-edit-ok").click()
            until(page, "S.project.titles[1].chapters[2].name === '03. Third'")
            self.assertEqual((button()["thumbnail"]["time"], button()["label"]), (4, "03. Third"))
            # a poster the button does not have yet (chosen before 1.6.27): OK puts it there
            page.evaluate("curMenu().buttons.find((b) => b.action === 'chapter:t1:3').thumbnail.time = 5.5; renderInspector()")
            page.locator("#th-edit").click()
            page.locator("#ch-edit-ok").click()
            until(page, "curMenu().buttons.find((b) => b.action === 'chapter:t1:3').thumbnail.time === 4")
            # the editor's picture is the disc's: the time in the title
            src = page.evaluate("thumbSrc(curMenu().buttons.find((b) => b.action === 'chapter:t1:3'))")
            self.assertIn("t=4.000", src)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
