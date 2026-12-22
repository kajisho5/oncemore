"""Build says what the disc starts with, before it is made (DECISIONS §482)."""
import copy
import json
import os
import shutil
import tempfile
import unittest

from oncemore import project
from tests import test_gui
from tests.test_assistant import until
from tests.test_seen_469 import make_project

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestFirstShown(unittest.TestCase):
    def test_build_names_it_and_leads_to_it(self):
        folder = tempfile.mkdtemp(prefix="oncemore-first-")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        make_project(folder)
        file = os.path.join(folder, "project.oncemore.json")
        with open(file, encoding="utf-8") as f:
            data = json.load(f)
        server = test_gui.GuiServer(folder)
        self.addCleanup(server.close)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1500, "height": 1000}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{server.base}/#token={server.app.token}")
            until(page, "S.project && S.project.titles.length === 3")
            # what it says is what the engine takes: chosen, or not
            for first, menus, words in (("menu:main", True, "Menu: main"), ("title:t2", True, "Title: Joined"),
                                        ("playlist:best", True, "Playlist: Highlights reel"),
                                        (None, True, "Menu: main"), (None, False, "Title: Concert")):
                d = copy.deepcopy(data)
                d["disc"].pop("first_play")
                if first:
                    d["disc"]["first_play"] = first
                if not menus:
                    d["menus"] = []
                    for x in d["titles"] + d["playlists"]:
                        x["end_action"] = "stop"
                    d["titles"][0].pop("auto_chapter_menu")
                taken = project.build_project(copy.deepcopy(d), file).disc.first_play
                page.evaluate("(d) => { S.project = d; S.buildFormat = null; select('build'); }", d)
                until(page, "document.querySelector('#build-first')")
                self.assertEqual(page.evaluate("firstLink()"), taken)
                self.assertEqual(page.locator("#build-first").inner_text(), words)
            # a press opens the setting, and the line follows it
            page.evaluate("(d) => { S.project = d; renderAll(); select('build'); }", data)
            page.click("#build-first")
            until(page, "document.activeElement?.dataset.k === 'first_play'")
            page.select_option("#inspector select[data-k=first_play]", "title:t2")
            until(page, "S.project.disc.first_play === 'title:t2'")
            page.evaluate("select('build')")
            until(page, "document.querySelector('#build-first')?.textContent === 'Title: Joined'")
            # a Blu-ray and the web version start the same way; an MP4 has no start
            for fmt, there in (("bluray", 1), ("web", 1), ("mp4", 0)):
                page.select_option("#bformat", fmt)
                until(page, f"buildFormat() === '{fmt}'")
                self.assertEqual(page.locator("#build-first").count(), there, fmt)
            page.evaluate("() => { LANG = 'ja'; S.buildFormat = 'dvd'; renderAll(); select('build'); }")
            until(page, "document.querySelector('#build-first')?.textContent === 'タイトル：Joined'")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
