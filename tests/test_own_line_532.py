"""The line of a button's own words (Properties > Underline) is drawn on the stage where the disc has it (DECISIONS §532)."""

import json
import os
import re
import shutil
import tempfile
import unittest

from oncemore.menu import MenuBuilder
from oncemore.project import build_project
from tests import test_gui
from tests.helpers import have

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

BUTTONS = [("thumb", "PLAY", 42), ("title", "MENU", 42), ("small", "MAIKING", 26), ("big", "日本語", 63)]


@unittest.skipUnless(sync_playwright and have("ffmpeg"), "needs playwright and ffmpeg")
class TestOwnLine(unittest.TestCase):
    def test_the_stage_draws_the_line_the_disc_has(self):
        folder = tempfile.mkdtemp(prefix="oncemore-line-")
        self.addCleanup(shutil.rmtree, folder, True)
        data = {"version": 1, "disc": {"label": "A", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"},
                "titles": [{"id": "t1", "name": "One", "source": "a.mp4"}],
                "menus": [{"id": "m", "normal_color": "#FFF200", "texts": [
                    {"text": "Words", "x": 400, "y": 300, "size": 38, "underline": True}], "buttons": [
                    {"id": i, "label": words, "x": 80, "y": 60 + 100 * k, "size": size, "color": "#FFF200",
                     "outline": "#000000", "underline": i != "title", "action": "title:t1"}
                    for k, (i, words, size) in enumerate(BUTTONS)]}]}
        with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        project = build_project(data, os.path.join(folder, "project.oncemore.json"), check_files=False)
        menu = project.menus[0]
        builder = MenuBuilder(project, tempfile.mkdtemp(dir=folder))

        def disc(el, words):
            """How far below the letters' foot the disc's line is, and how thick (pixels of the menu)."""
            name = builder._textfile("words.txt", words)
            foot = builder._line_metrics(builder.font_for(el), el.size, words, 0)[0]
            y, h = map(int, re.search(r"y=(\d+):w=\d+:h=(\d+)", builder._lines(name, 0, 0, el.size, el.color, el)).groups())
            return y - foot, h
        want = {b.label: disc(b, b.label) for b in menu.buttons if b.underline}
        want[menu.texts[0].text] = disc(menu.texts[0], menu.texts[0].text)
        want["MENU"] = (3, menu.highlight_width)            # (the highlight's line)

        server = test_gui.GuiServer(folder)
        self.addCleanup(server.close)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1600, "height": 1000}, bypass_csp=True)
            page.goto(f"{server.base}/#token={server.app.token}")
            page.wait_for_function("typeof S !== 'undefined' && S.project")
            page.evaluate("select('menu', 'm')")
            page.locator("#stage .words").first.wait_for()
            have_ = page.evaluate("""() => {
                const stage = document.querySelector('#stage'), scale = stage.clientHeight / 480, out = {};
                for (const el of stage.querySelectorAll('.words')) {
                    const s = getComputedStyle(el);
                    out[el.textContent.trim()] = [s.textUnderlineOffset, s.textDecorationThickness].map((v) => Math.round(parseFloat(v) / scale * 10) / 10);
                }
                return out;
            }""")
            browser.close()
        self.assertEqual({k: tuple(v) for k, v in have_.items()}, want)
        # (at a usual size the two kinds of line are one)
        self.assertEqual(want["PLAY"], want["MENU"])


if __name__ == "__main__":
    unittest.main()
