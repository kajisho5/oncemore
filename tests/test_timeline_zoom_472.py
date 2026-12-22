"""The timeline zoomed around the playhead, which is never lost (DECISIONS §472)."""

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

WHERE = """() => {
  const left = (q) => document.querySelector(q).getBoundingClientRect().left, box = document.querySelector("#tl").getBoundingClientRect();
  return { zoom: S.tl.zoom, bar: left("#tl-playhead") + .5, chapter: left("[data-tlch='1']"), start: left("#tl-ruler"), from: box.left + S.tl.x0, to: box.right };
}"""


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestTimelineZoom(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-tlzoom-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        os.makedirs(os.path.join(self.dir, "media"))
        make_video(os.path.join(self.dir, "media", "long.mp4"), seconds=1200, size="64x36", rate=2, acodec=("-an",))
        data = {"version": 1, "disc": {"label": "ZOOM", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
                "titles": [{"id": "t1", "source": "media/long.mp4", "chapters": [0, 900]}], "menus": []}
        with open(os.path.join(self.dir, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)

    def open(self, p):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport={"width": 1500, "height": 950}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, "S.project && S.project.titles.length === 1")
        page.evaluate("select('title', 't1')")
        page.wait_for_selector("#tl-in")
        until(page, "S.titleSeek && S.tl?.fps")
        return browser, page, errors

    def zoom(self, page, press, to):
        press()
        until(page, f"S.tl.zoom === {to} && document.querySelector('#tl-playhead')")

    def test_the_playhead_stays_where_it_is(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # on its time: at the start of the ruler, and on a chapter's mark
            at = page.evaluate(WHERE)
            self.assertAlmostEqual(at["bar"], at["start"], delta=1)
            page.evaluate("S.titleSeek(900)")
            at = page.evaluate(WHERE)
            self.assertAlmostEqual(at["bar"], at["chapter"], delta=1)
            # in and out, by the buttons and by the keys
            for press, to in [(lambda: page.click("#tl-in"), 2), (lambda: page.click("#tl-in"), 4), (lambda: page.click("#tl-in"), 8),
                              (lambda: (page.locator("#tl-ruler").evaluate("(e) => document.activeElement?.blur()"), page.keyboard.press("NumpadAdd")), 16),
                              (lambda: page.keyboard.press("NumpadSubtract"), 8), (lambda: page.click("#tl-out"), 4)]:
                self.zoom(page, press, to)
                now = page.evaluate(WHERE)
                self.assertAlmostEqual(now["bar"], at["bar"], delta=1.5, msg=f"{to}x")
                self.assertAlmostEqual(now["bar"], now["chapter"], delta=1, msg=f"{to}x")
            # scrolled away from: a zoom brings it to the middle
            page.evaluate("document.querySelector('#tl').scrollLeft = 0")
            self.zoom(page, lambda: page.click("#tl-in"), 8)
            now = page.evaluate(WHERE)
            self.assertAlmostEqual(now["bar"], (now["from"] + now["to"]) / 2, delta=20)
            # an edit leaves the timeline where it was scrolled to
            page.evaluate("document.querySelector('#tl').scrollLeft = 300")
            page.evaluate("commit((p) => { p.titles[0].chapters.push(1000); })")
            until(page, "document.querySelectorAll('[data-tlch]').length === 3")
            self.assertEqual(page.evaluate("document.querySelector('#tl').scrollLeft"), 300)
            self.assertEqual(errors, [])
            browser.close()

    def test_a_jump_is_followed(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("S.tlZoom = 16; renderTimeline()")
            until(page, "S.tl.zoom === 16")
            for how in ("S.titleSeek(1000)", "S.titleSeek(3)", "jumpChapter(1)", "S.playhead.t1 = 0, S.titleSeek(1199)"):
                page.evaluate(how)
                now = page.evaluate(WHERE)
                self.assertTrue(now["from"] - 1 <= now["bar"] <= now["to"] + 1, (how, now))
            # playing: a page on as it runs out of view; scrolled away from, left alone
            page.evaluate("S.titleSeek(100)")
            page.evaluate("tlPlayhead(140, 'play')")
            now = page.evaluate(WHERE)
            self.assertTrue(now["from"] <= now["bar"] <= now["to"], now)
            page.evaluate("document.querySelector('#tl').scrollLeft = 9000")
            page.evaluate("tlPlayhead(141, 'play')")
            self.assertEqual(page.evaluate("document.querySelector('#tl').scrollLeft"), 9000)
            self.assertEqual(errors, [])
            browser.close()

    def test_the_empty_part_of_a_track_moves_the_playhead(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            lane = page.locator("#tl .lane-chapter .tl-lane").bounding_box()
            pps = page.evaluate("S.tl.pps")
            page.mouse.click(lane["x"] + 840 * pps, lane["y"] + lane["height"] / 2)
            until(page, "Math.abs(S.playhead.t1 - 840) < 2")
            box = page.locator("#tl").bounding_box()
            low = page.evaluate("Math.max(...[...document.querySelectorAll('#tl .tl-row')].map((e) => e.getBoundingClientRect().bottom))")
            self.assertGreater(box["y"] + box["height"] - low, 12)
            page.mouse.click(lane["x"] + 372 * pps, low + 8)
            until(page, "Math.abs(S.playhead.t1 - 372) < 2")
            # (left of the tracks, under their names: nothing)
            page.mouse.click(box["x"] + 20, low + 8)
            until(page, "Math.abs(S.playhead.t1 - 372) < 2")
            self.assertEqual(errors, [])
            browser.close()

    def test_pictures_and_marks_to_the_end(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("S.tlZoom = 1e9; S.playhead.t1 = 1190; renderTimeline()")
            until(page, "S.tl.zoom > 64")                 # (100 pixels a second)
            self.assertAlmostEqual(page.evaluate("S.tl.pps"), 100, delta=1)
            self.assertEqual(page.get_attribute("#tl-in", "title"), "This is as far in as it goes.")
            self.assertTrue(page.is_disabled("#tl-in"))
            seen = """() => { const b = document.querySelector("#tl").getBoundingClientRect(), l = b.left + S.tl.x0;
              const on = (q) => [...document.querySelectorAll(q)].map((e) => e.getBoundingClientRect()).filter((r) => r.right > l && r.left < b.right);
              const pics = on(".tl-pics img"); return { left: Math.min(...pics.map((r) => r.left)) - l, right: Math.min(b.right, document.querySelector("#tl-ruler").getBoundingClientRect().right) - Math.max(...pics.map((r) => r.right)), ticks: on("#tl-ticks .tick").length }; }"""
            for left in (1e9, 60000, 0):
                page.evaluate("(x) => { document.querySelector('#tl').scrollLeft = x; }", left)
                until(page, f"(() => {{ const s = ({seen})(); return s.left <= 0 && s.right <= 1 && s.ticks > 4; }})()")
            self.assertLess(page.evaluate("document.querySelectorAll('.tl-pics img').length"), 202)
            page.evaluate("S.tlZoom = 1; renderTimeline()")
            until(page, "S.tl.zoom === 1")
            self.assertTrue(page.is_disabled("#tl-out"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
