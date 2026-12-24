"""A file's name from a USB stick has its letters and their marks apart; the words made of it are whole (DECISIONS §546)."""
import json
import os
import shutil
import tempfile
import unicodedata
import unittest
import urllib.parse

from oncemore import subtitles
from oncemore.menu import MenuBuilder
from oncemore.project import build_project, whole
from tests import test_gui
from tests.helpers import have, read_rgba_png
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

DANCE = "ダンス パート1 Café"
APART = unicodedata.normalize("NFD", DANCE)
OWN = "\ufa1b"                  # (福 as some write their name: NFC would make it the other)


class Words(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-546-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def test_whole(self):
        self.assertNotEqual(APART, DANCE)
        self.assertEqual(whole(APART), DANCE)
        self.assertEqual(whole(OWN + "田"), OWN + "田")
        self.assertNotEqual(unicodedata.normalize("NFC", OWN), OWN)
        self.assertEqual(whole(unicodedata.normalize("NFD", "한국")), "한국")
        self.assertEqual(whole("plain"), "plain")

    def project(self, words):
        return {"version": 1, "disc": {"label": words, "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"},
                "titles": [{"id": "t1", "name": words, "source": "a.mp4", "chapters": [{"time": "00:00:00", "name": words}]}],
                "menus": [{"id": "m", "background_color": "#203040", "texts": [{"text": words, "x": 80, "y": 60, "size": 40}],
                           "buttons": [{"id": "b", "label": words, "x": 80, "y": 200, "size": 40, "action": "title:t1"}]}]}

    @unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
    def test_a_menu_is_drawn_the_same(self):
        drawn = []
        for k, words in enumerate((DANCE, APART)):
            d = os.path.join(self.dir, str(k))
            os.makedirs(d)
            p = build_project(self.project(words), os.path.join(d, "project.oncemore.json"), check_files=False)
            self.assertEqual((p.menus[0].buttons[0].label, p.menus[0].texts[0].text), (DANCE, DANCE))
            drawn.append(read_rgba_png(MenuBuilder(p, d).render_base(p.menus[0])))
        self.assertEqual(drawn[0], drawn[1])

    def test_subtitles(self):
        path = os.path.join(self.dir, "a.srt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"1\n00:00:01,000 --> 00:00:02,000\n{APART}\n")
        self.assertEqual([c.lines for c in subtitles.load_subtitles(path)], [[DANCE]])

    def test_an_imported_file(self):
        s = test_gui.GuiServer(os.path.join(self.dir, "p"))
        self.addCleanup(s.close)
        status, r = s.call("/api/upload?name=" + urllib.parse.quote(APART + ".srt"), "POST", raw=b"1\n00:00:01,000 --> 00:00:02,000\nx\n")
        self.assertEqual((status, r["path"]), (200, f"media/{DANCE}.srt"))

    @unittest.skipUnless(sync_playwright and have("ffmpeg"), "needs playwright and ffmpeg")
    def test_a_video_that_is_there_already(self):
        """Found under the name the disk gives it, and called by the whole one."""
        d = os.path.join(self.dir, "p")
        os.makedirs(os.path.join(d, "media"))
        file = f"media/{APART}.mp4"
        test_gui.subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=1:r=10", os.path.join(d, file)], check=True)
        with open(os.path.join(d, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "A", "standard": "NTSC", "aspect": "16:9"}, "titles": [], "menus": []}, f)
        s = test_gui.GuiServer(d)
        self.addCleanup(s.close)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page()
            page.goto(f"{s.base}/#token={s.app.token}")
            until(page, "S.project && S.media?.length === 1")
            page.evaluate("commit((p) => { addTitleFrom(p, S.media[0].path); })")
            until(page, "P().titles.length === 1")
            name, source = page.evaluate("[P().titles[0].name, P().titles[0].source]")
            self.assertEqual(name, DANCE)
            self.assertTrue(os.path.isfile(os.path.join(d, source)))
            browser.close()


if __name__ == "__main__":
    unittest.main()
