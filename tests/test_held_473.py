"""An edit the server is still asked about is not said to be saved (DECISIONS §473)."""

import json
import os
import shutil
import tempfile
import unittest

from tests import test_gui
from tests.test_assistant import until
from tests.test_app_285 import make_video

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

# the server's answer to a chapter's new name kept back until the test lets it go
HOLD = """() => { const real = window.api; window.api = (url, o) => url.startsWith("/api/chapter_rename")
  ? new Promise((ok, no) => { window.letGo = () => { real(url, o).then(ok, no); }; }) : real(url, o); }"""


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestHeldEdit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-held-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        os.makedirs(os.path.join(self.dir, "media"))
        make_video(os.path.join(self.dir, "media", "a.mp4"), seconds=20, size="64x36", rate=5, acodec=("-an",))
        self.path = os.path.join(self.dir, "project.oncemore.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "HELD", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
                       "titles": [{"id": "t1", "source": "media/a.mp4", "chapters": [0, 8]}], "menus": []}, f)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)

    def names(self):
        with open(self.path, encoding="utf-8") as f:
            return [c.get("name") if isinstance(c, dict) else None for c in json.load(f)["titles"][0]["chapters"]]

    def renamed(self, p):
        """The page with chapter 2 named and the server not yet answered."""
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project && S.project.titles.length === 1")
        page.evaluate("select('title', 't1')")
        page.evaluate(HOLD)
        page.fill("[data-ch-name='1']", "Middle")
        page.press("[data-ch-name='1']", "Enter")
        until(page, "!!window.letGo")
        return browser, page, errors

    def test_not_said_to_be_saved_and_waited_for(self):
        with sync_playwright() as p:
            browser, page, errors = self.renamed(p)
            self.assertEqual(page.inner_text("#save-state"), "Unsaved")
            self.assertIn("*", page.title())
            # what Build, Check, another project and quitting the Mac app wait for
            page.evaluate("() => { window.flushed = null; window.oncemoreFlush().then((x) => { window.flushed = x; }); }")
            page.evaluate("() => api('/api/state')")                # (time for it to be done, had it not waited)
            self.assertIsNone(page.evaluate("() => window.flushed"))
            page.evaluate("() => { window.letGo(); }")
            until(page, "window.flushed !== null")
            self.assertEqual((page.evaluate("() => window.flushed"), self.names()), (True, [None, "Middle"]))
            self.assertEqual(page.inner_text("#save-state"), "Saved")
            self.assertEqual(errors, [])
            browser.close()

    def test_a_tab_asks_before_it_closes(self):
        with sync_playwright() as p:
            browser, page, errors = self.renamed(p)
            asks = "() => !window.dispatchEvent(new Event('beforeunload', { cancelable: true }))"
            self.assertTrue(page.evaluate(asks))
            page.evaluate("() => { window.letGo(); }")              # (stayed: the name arrives)
            until(page, "S.saveState === 'saved' && !S.held.size")
            self.assertFalse(page.evaluate(asks))
            self.assertEqual(self.names(), [None, "Middle"])
            self.assertEqual(errors, [])
            browser.close()

    def test_a_name_refused_leaves_nothing_waiting(self):
        with sync_playwright() as p:
            browser, page, errors = self.renamed(p)
            page.on("dialog", lambda d: d.accept())
            page.evaluate("""() => { const real = window.api; window.api = (url, o) => url.startsWith("/api/chapter_rename")
              ? Promise.reject(Object.assign(new Error("no"), { data: {} })) : real(url, o); }""")
            page.evaluate("() => { window.letGo(); }")
            until(page, "S.saveState === 'saved' && !S.held.size")
            page.fill("[data-ch-name='0']", "First")
            page.press("[data-ch-name='0']", "Enter")
            until(page, "!S.held.size && document.querySelector(\"[data-ch-name='0']\").value === ''")
            self.assertEqual((page.inner_text("#save-state"), self.names()), ("Saved", [None, "Middle"]))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
