"""A title's start and end are found (DECISIONS §486): from its Properties, which say what is kept,
from the Timeline menu and from what one wants to do, the fields under the picture come into view."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests import test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

# whether the field is where it can be seen: inside the Monitor's own frame, and the one to type in
SEEN = """(sel) => { const f = document.querySelector(sel), box = document.querySelector('#main'); if (!f || document.activeElement !== f) return false;
  const a = f.getBoundingClientRect(), b = box.getBoundingClientRect(); return a.top >= b.top && a.bottom <= b.bottom && document.elementFromPoint(a.x + a.width / 2, a.y + a.height / 2) === f; }"""


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestTheWayToStartAndEnd(unittest.TestCase):
    def test_from_every_way(self):
        folder = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-trim-"))
        self.addCleanup(shutil.rmtree, folder, True)
        os.makedirs(os.path.join(folder, "media"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=640x360:r=25:d=20", "-f", "lavfi", "-i", "sine=440:duration=20",
                        "-c:v", "mpeg4", "-g", "25", "-c:a", "aac", os.path.join(folder, "media", "one.mp4")], check=True)
        with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
                       "titles": [{"id": "t1", "source": "media/one.mp4"}, {"id": "t2", "clips": [{"source": "media/one.mp4"}, {"source": "media/one.mp4", "in": 5}]}]}, f)
        server = test_gui.GuiServer(folder)
        self.addCleanup(server.close)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{server.base}/#token={server.app.token}")
            until(page, "S.project && S.project.titles.length === 2")
            page.evaluate("() => { LANG = 'ja'; renderAll(); select('title', 't1'); }")
            page.locator("#trim-in").wait_for()
            self.assertFalse(page.evaluate(SEEN, "#trim-in"))          # (below what the Monitor shows, in a window like this)
            self.assertEqual(page.inner_text("#ti-trim-goto"), "すべて使う：設定へ…")
            page.click("#ti-trim-goto")
            page.wait_for_function(SEEN, arg="#trim-in")
            page.fill("#trim-out", "00:00:12.000")
            page.press("#trim-out", "Enter")
            page.locator("#ti-trim-goto", has_text="00:00:00.000〜00:00:12.000：設定へ…").wait_for()
            # the Timeline menu, and what one wants to do
            for way in ("runCommand('trim')", "guideGo('cut_ends', GUIDE.find((g) => g.id === 'cut_ends').go)"):
                page.evaluate("() => { document.activeElement.blur(); document.querySelector('#main').scrollTop = 0; }")
                page.evaluate(f"() => {{ {way}; }}")
                page.wait_for_function(SEEN, arg="#trim-in")
            # a title of clips has them clip by clip, at the playhead
            page.evaluate("() => select('title', 't2')")
            page.locator("#ti-trim-goto", has_text="クリップごと：設定へ…").click()
            page.wait_for_function(SEEN, arg="#trim-in-here")
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
