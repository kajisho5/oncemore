"""A chapter's name that is cut is said, and one thing has one name (DECISIONS §461)."""
import os
import re
import shutil
import unittest

from tests import test_assistant
from tests.test_assistant import sync_playwright, until

STATIC = os.path.join(os.path.dirname(__file__), "..", "oncemore", "gui", "static")


class TestWords(unittest.TestCase):
    def test_one_name_for_one_thing(self):
        with open(os.path.join(STATIC, "app.js"), encoding="utf-8") as f:
            words = re.findall(r'^    [a-z_]+: ".*$', f.read(), re.M)
        said = [w[:120] for w in words if re.search(r'ポスターフレーム|"[^"]*[Pp]oster frame|"保存先"|"Destination"', w)]
        self.assertEqual(said, [])


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestCut(unittest.TestCase):
    setUp = test_assistant.TestAssistant.setUp
    open = test_assistant.TestAssistant.open

    def test_a_name_that_is_cut_is_said(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            gen = page.evaluate("generatedMenus()[0].id")
            page.evaluate("(id) => select('menu', id)", gen)
            page.locator("[data-spot='1']").wait_for()
            self.assertEqual(page.locator("#cm-cut").count(), 0)      # (short names: nothing to say)
            # a name in two lines, as the label breaks it, is whole
            page.evaluate("commit((p) => { p.titles[1].chapters[2].name = 'Two\\nlines'; })")
            until(page, "S.genShown?.buttons.some((b) => b.label === 'Two\\nlines')")
            self.assertEqual(page.locator("#cm-cut").count(), 0)
            page.evaluate("commit((p) => { p.titles[1].chapters[1].name = 'A name that has no end '.repeat(12).trim(); })")
            page.locator("#cm-cut").wait_for()
            self.assertIn("2", re.findall(r"\d+", page.locator("#cm-cut").inner_text()))
            self.assertNotIn("3", re.findall(r"\d+", page.locator("#cm-cut").inner_text()))
            if os.environ.get("SHOT"):
                page.screenshot(path=os.environ["SHOT"])
            page.locator("#cm-cut-size").click()
            until(page, "document.activeElement?.dataset.cmn === 'label_size'")
            # shortened again, it is not said any more
            page.evaluate("commit((p) => { p.titles[1].chapters[1].name = 'Short'; })")
            page.evaluate("(id) => select('menu', id)", gen)
            until(page, "S.genShown?.buttons.some((b) => b.label === 'Short')")
            self.assertEqual(page.locator("#cm-cut").count(), 0)
            self.assertEqual(errors, [])
            browser.close()

    def test_a_chapter_s_own_menu_where_it_is_shown(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            ch = "chapterEntries(S.project.titles[1])"
            n = page.evaluate(ch + ".length")
            # (stripped: WebKit ends a button's text with a line break; §506)
            words = lambda: [w.strip() for w in page.locator(".popup button").all_inner_texts()]
            delete = page.evaluate("t('del_chapter', { n: 2 })")
            page.on("dialog", lambda d: d.dismiss())
            # on the chapter menu's picture
            page.evaluate("select('menu', generatedMenus()[0].id)")
            page.locator("[data-spot='1']").click(button="right")
            self.assertEqual(words()[0], page.evaluate("t('cm_edit_label')"))
            self.assertNotIn(page.evaluate("t('ch_poster_auto')"), words())
            page.locator(".popup button", has_text=delete).click()
            until(page, f"{ch}.length === {n - 1} && {ch}[1].name === '03. Dance 3'")
            page.evaluate("undo()")
            # the first stays, and says why
            page.locator("[data-spot='0']").click(button="right")
            last = page.locator(".popup button").last
            self.assertTrue(last.is_disabled())
            self.assertEqual(last.get_attribute("title"), page.evaluate("t('ch_first_stays')"))
            page.keyboard.press("Escape")
            # in the title: its mark in the timeline, its row in the list
            page.locator("[data-spot='2']").click(button="right")
            page.locator(".popup button", has_text=page.evaluate("t('ch_show_time')")).click()
            self.assertEqual(page.evaluate("[S.sel.view, S.playhead[S.sel.id]]"), ["title", 4])
            page.evaluate("commit((p) => { p.titles[1].chapters[1].poster = 3; })")
            page.locator(".chapter-list li").nth(1).locator(".n").click(button="right")
            page.locator(".popup button", has_text=page.evaluate("t('ch_poster_auto')")).click()
            self.assertIsNone(page.evaluate(ch + "[1].poster"))
            page.locator(".tl-chapter[data-tlch='1']").click(button="right")
            page.locator(".popup button", has_text=delete).click()
            until(page, f"{ch}.length === {n - 1}")
            # the last chapter of the last page of the menu: the page before it is shown
            page.evaluate("commit((p) => { p.titles[1].chapters.length = 9; p.menus.length = 1; p.titles[1].end_action = 'menu:menu1'; })")
            page.evaluate("select('menu', generatedMenus()[1].id)")
            page.locator("[data-spot='8']").click(button="right")
            page.locator(".popup button").last.click()
            until(page, "generatedMenus().length === 1 && S.sel.view === 'menu' && S.sel.id === generatedMenus()[0].id")
            self.assertEqual(errors, [])
            browser.close()

    def test_undo_says_what_it_changed(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            names = page.evaluate("S.project.titles.map((x) => x.name)")
            note = lambda: page.locator("#statusbar").inner_text()
            page.evaluate("commit((p) => { p.titles[1].chapters[0].name = 'X'; }); undo()")
            self.assertIn("取り消しました：タイトル「" + names[1] + "」", note())
            self.assertNotIn(names[0], note())
            page.evaluate("redo()")
            self.assertIn("やり直しました：タイトル「" + names[1] + "」", note())
            self.assertEqual(page.evaluate("chapterEntries(S.project.titles[1])[0].name"), "X")
            page.evaluate("commit((p) => { p.titles.reverse(); }); undo()")
            self.assertIn("並び順", note())
            page.evaluate("commit((p) => { p.disc.label = 'OTHER'; p.menus[0].background_color = '#010203'; }); undo()")
            self.assertRegex(note(), "メニュー「.*」、ディスクの設定")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
