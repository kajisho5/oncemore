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
            page.evaluate("commit((p) => { p.disc.label = 'OTHER'; p.menus.pop(); }); undo()")
            self.assertRegex(note(), "メニュー「.*」、ディスクの設定")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
