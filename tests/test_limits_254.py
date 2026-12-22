"""The format's limits at input time (DECISIONS §254): the app's Add buttons
stop at the number the check stops at (the schema's maxItems, served as
/api/state's "limits"), are disabled there and say the limit."""

import json
import os
import shutil
import tempfile
import unittest

from oncemore import project as projectmod
from oncemore import schemalite
from oncemore.project import input_limits, load_schema
from oncemore.scaffold import sample_project

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class TestLimits(unittest.TestCase):
    def test_from_the_schema(self):
        lim = input_limits()
        self.assertEqual(set(lim), {"dvd", "bluray"})
        want = {"titles": 99, "menus": 99, "playlists": 99, "audio_tracks": 8, "subtitles": 32,
                "angles": 8, "chapters": 99, "title_buttons": 99, "menu_buttons": 36}
        self.assertEqual(lim["dvd"], want)
        self.assertEqual(lim["dvd"]["menu_buttons"], projectmod.MAX_BUTTONS)
        # one more than the limit is what the check refuses, one fewer is not:
        # the schema allows a Blu-ray's 32 sound tracks, and the project check
        # holds a DVD to 8 (§252), the number its Add button stops at
        from tests.test_audio_track_limit import codes, project
        for n, bad in ((8, False), (9, True)):
            self.assertEqual("too_many_audio_tracks" in codes(project("dvd", n)), bad, n)
        self.assertEqual(lim["dvd"]["audio_tracks"], projectmod.audio_track_limit("dvd"))
        schema = load_schema()
        for n, bad in ((32, False), (33, True)):
            d = sample_project()
            d["titles"][0]["audio_tracks"] = [{} for _ in range(n)]
            errs = [m for path, m in schemalite.validate(d, schema) if "audio_tracks" in path]
            self.assertEqual(bool(errs), bad, errs)

    def test_state_says_them(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-254-")
        self.addCleanup(shutil.rmtree, tmp, True)
        s = GuiServer(tmp)
        self.addCleanup(s.close)
        code, r = s.call("/api/state")
        self.assertEqual(code, 200, r)
        self.assertEqual(r["limits"], input_limits())


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAddButtonsStop(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-254-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        with open(os.path.join(self.dir, "media", "a.srt"), "w", encoding="utf-8") as f:
            f.write("1\n00:00:01,000 --> 00:00:02,000\nHi\n")
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def open(self, p, view):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def state(self, page, sel):
        # (waited for: a part of the page drawn when its answer has come; §460)
        return page.locator(sel).evaluate("(b) => [b.disabled, b.dataset.limit || '', b.title]")

    def test_title_at_its_limits(self):
        d = self.project()
        t = d["titles"][0]
        t["audio_tracks"] = [{} for _ in range(8)]
        t["subtitles"] = [{"file": "media/a.srt"} for _ in range(32)]
        t["chapters"] = [round(k * 0.2, 1) for k in range(99)]
        self.put(d)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#add-track")
            for sel, key, n in (("#add-track", "audio_tracks", 8), ("#add-sub", "subtitles", 32),
                                ("#add-ch", "chapters", 99)):
                disabled, limit, title = self.state(page, sel)
                self.assertTrue(disabled, sel)
                self.assertEqual(limit, key, sel)
                self.assertIn(f"at most {n}", title, sel)
            self.assertEqual(page.locator("[data-limit-note=audio_tracks]").count(), 1)
            self.assertIn("at most 8", page.inner_text("[data-limit-note=audio_tracks]"))
            # the chapter key (*) does nothing past the limit either
            page.click("#timeline", position={"x": 5, "y": 5})
            page.keyboard.press("*")
            page.wait_for_timeout(300)
            self.assertEqual(len(self.project()["titles"][0]["chapters"]), 99)
            self.assertEqual(errors, [])
            browser.close()

    def test_below_the_limits_and_in_japanese(self):
        d = self.project()
        d["titles"][0]["audio_tracks"] = [{} for _ in range(7)]
        self.put(d)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#add-track")
            self.assertEqual(self.state(page, "#add-track")[:2], [False, ""])
            page.click("#add-track")
            page.wait_for_selector("#add-track[data-limit=audio_tracks]")
            for _ in range(100):                          # (the save follows a moment later)
                if len(self.project()["titles"][0]["audio_tracks"]) == 8:
                    break
                page.wait_for_timeout(100)
            self.assertEqual(len(self.project()["titles"][0]["audio_tracks"]), 8)
            page.evaluate("() => { LANG = 'ja'; }")
            self.assertIn("8 個まで", page.evaluate("() => limitText('audio_tracks')"))
            self.assertEqual(errors, [])
            browser.close()

    def test_menu_buttons(self):
        d = self.project()
        m = d["menus"][0]
        m["buttons"] = [dict(m["buttons"][0], id=f"b{k}", y=10 + k * 12) for k in range(36)]
        self.put(d)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            page.wait_for_selector("#add-btn")
            disabled, limit, title = self.state(page, "#add-btn")
            self.assertEqual((disabled, limit), (True, "menu_buttons"))
            self.assertIn("at most 36", title)
            # the command (Insert > Button) says it and adds nothing
            said = []
            page.on("dialog", lambda dlg: said.append(dlg.message))
            page.evaluate("() => addMenuButton()")
            for _ in range(100):
                if said:
                    break
                page.wait_for_timeout(100)
            self.assertTrue(any("at most 36" in x for x in said), said)
            self.assertEqual(len(self.project()["menus"][0]["buttons"]), 36)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
