"""Thumbnails that are black, and a chapter menu made ordinary menus before its
chapters were changed (DECISIONS §465)."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests import test_assistant, test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def make_project(folder):
    """A show of three parts of 20 s: the first starts bright, the second is
    black for 6 s, the third is black all through."""
    media = os.path.join(folder, "media")
    os.makedirs(media, exist_ok=True)
    dark = "drawbox=c=black:t=fill:enable='between(t,20,26)+gte(t,40)'"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=orange:s=160x90:r=25:d=60", "-vf", dark,
                    "-c:v", "mpeg4", "-g", "25", os.path.join(media, "show.mp4")], check=True)
    chapters = [{"time": 0, "name": "One"}, {"time": 20, "name": "Two"}, {"time": 40, "name": "Three"}]
    with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
        json.dump({"version": 1, "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:menu1"},
                   "titles": [{"id": "t1", "name": "The Show", "source": "media/show.mp4", "end_action": "menu:menu1",
                               "remote_menu": "chapters_t1", "chapters": chapters, "auto_chapter_menu": True}],
                   "menus": [{"id": "menu1", "buttons": [{"id": "play", "label": "PLAY", "x": 120, "y": 300, "action": "title:t1"},
                                                         {"id": "ch", "label": "CHAPTERS", "x": 120, "y": 350, "action": "menu:chapters_t1"}]}]}, f)


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestDark(unittest.TestCase):
    open = test_assistant.TestAssistant.open

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-dark-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        make_project(self.dir)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)

    def test_black_pictures_are_said_and_bright_ones_chosen(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.locator("#assistant [data-fix$=':brighten']").first.wait_for()
            self.assertIn("チャプター 2, 3 は、メニューの画像が真っ黒です", page.inner_text("#assistant .as-line"))
            page.locator("#assistant [data-fix$=':brighten']").first.click()
            until(page, "chapterEntries(S.project.titles[0])[1].poster != null")
            posters = page.evaluate("chapterEntries(S.project.titles[0]).map((c) => c.poster)")
            # the first bright picture of the second; the third has none, and is not asked again
            self.assertIsNone(posters[0])
            self.assertTrue(26 <= posters[1] < 34, posters)
            self.assertIsNone(posters[2])
            until(page, "S.dark?.of === shotsKey(autoShots()) && !S.assistBusy")
            self.assertEqual(page.evaluate("S.dark.list.map((x) => x.i)"), [2])
            self.assertEqual(page.locator("#assistant [data-fix$=':brighten']").count(), 0)
            # one step
            page.evaluate("undo()")
            self.assertEqual(page.evaluate("chapterEntries(S.project.titles[0]).map((c) => c.poster)"), [None, None, None])
            self.assertEqual(errors, [])
            browser.close()

    def test_left_as_it_is_until_it_changes(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.locator("#assistant [data-fix$=':leave']").first.click()
            page.locator("#assistant [data-fix$=':leave']").wait_for(state="detached")
            page.evaluate("S.dark = null; S.darkAsked = null; renderAssist()")
            until(page, "S.dark?.list.length === 2")
            self.assertEqual(page.locator("#assistant [data-fix$=':leave']").count(), 0)
            # another time after the chapter's start: other pictures, told anew
            page.evaluate("commit((p) => { p.disc.thumbnail_offset = 2; })")
            page.locator("#assistant [data-fix$=':leave']").first.wait_for()
            self.assertEqual(errors, [])
            browser.close()

    def test_next_bright_picture_in_the_editor(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("editChapterLabel('t1', 1, document.body)")
            page.click("#ch-edit-bright")
            until(page, "document.querySelector('#ch-edit-at').value >= 26")
            page.click("#ch-edit-ok")
            until(page, "chapterEntries(S.project.titles[0])[1].poster >= 26")
            page.evaluate("editChapterLabel('t1', 2, document.body)")
            if os.environ.get("SHOT"):
                page.screenshot(path=os.environ["SHOT"])
            page.click("#ch-edit-bright")
            until(page, "document.querySelector('#ch-edit-bright').textContent === t('pic_bright_none')")
            self.assertEqual(errors, [])
            browser.close()

    def test_a_menu_made_before_the_chapters_changed(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.on("dialog", lambda d: d.accept())
            page.evaluate("convertChapterMenu('t1')")
            until(page, "S.project.menus.length === 2")
            self.assertEqual(page.evaluate("staleButtons()"), [])
            # (as a project from before 1.6.27: the chapters changed, the menu not)
            page.evaluate("""() => { S.project.titles[0].chapters[1] = { time: "0:20", name: "Two, renamed", poster: "0:28" }; commit(() => {}); }""")
            until(page, "staleButtons().length === 1")
            page.locator("#assistant [data-fix$=':refresh']").wait_for()
            if os.environ.get("SHOT"):
                page.screenshot(path=os.environ["SHOT"])
            page.locator("#assistant [data-fix$=':refresh']").click()
            until(page, "!staleButtons().length")
            b = page.evaluate("S.project.menus[1].buttons.find((b) => b.action === 'chapter:t1:2')")
            self.assertEqual("".join(b["label"].split()), "Two,renamed")
            self.assertEqual(b["thumbnail"]["time"], 28)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
