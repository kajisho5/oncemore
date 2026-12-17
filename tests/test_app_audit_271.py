"""Audit #253 items 52, 55, 56 and 57 (DECISIONS §271-§274): a still clip's
trim is said, a subtitle file that cannot be written is said, typing in
place works where "plaintext-only" is refused, and a menu's loop point and
fade-in and a slideshow's seconds are kept in their ranges."""

import json
import os
import shutil
import tempfile
import unittest

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class TestThumbnailOffsetComment(unittest.TestCase):
    def test_comment_says_120(self):
        # §274 (item 54): the comment says what the clamp does; its comment
        # said 10. Since §310 it is 0 s or more (the code keeps it in the
        # first half of the chapter)
        path = os.path.join(os.path.dirname(__file__), "..", "oncemore", "gui", "static", "app.js")
        with open(path, encoding="utf-8") as f:
            src = f.read()
        at = src.index('if (key === "thumbnail_offset") { const v = clampSay(val, 0, undefined,')
        self.assertIn("0 s or more", src[at - 120:at])
        self.assertNotIn("0 to 10 s", src[at - 120:at])


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAppAudit271(unittest.TestCase):
    def setUp(self):
        from .test_gui import GuiServer
        self.dir = tempfile.mkdtemp(prefix="oncemore-271-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def open(self, p, view, init=None):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        if init:
            page.add_init_script(init)
        errors, said = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (said.append(d.message), d.accept()))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors, said

    def until(self, page, test, what):
        for _ in range(300):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_still_clip_trim_is_said(self):
        # §271: the start or end set at the playhead on a still clip was
        # refused without a word
        d = self.project()
        t = d["titles"][0]
        for k in ("source", "chapters", "auto_chapter_menu", "in", "out"):
            t.pop(k, None)
        t["clips"] = [{"source": "media/menu_bg.png", "duration": 5}]
        self.put(d)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            r = page.evaluate("""() => {
                clipJoinNow = () => ({ clips: [{ start: 0, duration: 5 }], starts: [0] });
                return setTrim(curTitle(), "in", 1);
            }""")
            self.assertFalse(r)
            self.until(page, lambda: said, "nothing said for a still clip")
            self.assertIn("still picture", said[0])
            self.assertNotIn("in", self.project()["titles"][0]["clips"][0])
            browser.close()
        self.assertEqual(errors, [])

    def test_convert_to_srt_failure_is_said(self):
        # §272: Convert to .srt, its file not written: said, the track as it was
        with open(os.path.join(self.dir, "media", "words.srt"), "w", encoding="utf-8") as f:
            f.write("1\n00:00:01,000 --> 00:00:02,000\nHello\n\n")
        d = self.project()
        d["titles"][0]["subtitles"] = [{"file": "media/words.srt", "offset": "00:00:01"}]
        self.put(d)
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#sub-convert", timeout=60000)
            page.evaluate("""() => { const real = window.api; window.api = async (url, o) => {
                if (url.startsWith('/api/subtitles') && o && o.method === 'PUT') throw new Error('disk full');
                return real(url, o); }; }""")
            page.click("#sub-convert")
            self.until(page, lambda: said, "nothing said when the file was not written")
            self.assertIn("disk full", said[0])
            page.wait_for_timeout(300)
            self.assertEqual(self.project()["titles"][0]["subtitles"],
                             [{"file": "media/words.srt", "offset": "00:00:01"}])
            self.assertFalse(os.path.exists(os.path.join(self.dir, "media", "words.srt.srt")))
            browser.close()
        self.assertEqual(errors, [])

    def test_typing_in_place_without_plaintext_only(self):
        # §273: an engine that refuses contentEditable "plaintext-only"
        # (as older ones do, with a SyntaxError) still types in place
        refuse = """(() => {
            const d = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'contentEditable');
            Object.defineProperty(HTMLElement.prototype, 'contentEditable', { configurable: true,
                get: d.get, set(v) { if (v === 'plaintext-only') throw new DOMException(
                    "The value provided ('plaintext-only') is not one of 'true', 'false', or 'inherit'.",
                    'SyntaxError'); d.set.call(this, v); } });
        })();"""
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=menu][data-id=main]",
                                                    init=refuse)
            page.locator(".stage .el.text[data-i='0']").dblclick()
            page.locator(".stage .el.text.editing").wait_for(timeout=10000)
            page.keyboard.type("HELLO")
            page.keyboard.press("Escape")
            self.until(page, lambda: self.project()["menus"][0]["texts"][0]["text"] == "HELLO",
                       "text not typed")
            browser.close()
        self.assertEqual(errors, [])

    def fill(self, page, sel, value):
        page.locator(sel).fill(value)
        page.locator(sel).dispatch_event("change")

    def test_menu_fade_in_and_loop_point_in_range(self):
        # §274: as the fade-out: a fade-in 0 to 10 s, a loop point from 0
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            menu = lambda: self.project()["menus"][0]
            self.fill(page, "input[data-k=fade_in]", "15")
            # (no 10 s ceiling since §317: the build checks it against the length)
            self.until(page, lambda: menu().get("fade_in") == 15, f"fade-in 15: {menu()}")
            self.fill(page, "input[data-k=fade_in]", "-2")
            self.until(page, lambda: "fade_in" not in menu(), f"fade-in -2: {menu()}")
            self.fill(page, "input[data-k=loop_point]", "2.5")
            self.until(page, lambda: menu().get("loop_point") == 2.5, f"loop point: {menu()}")
            self.fill(page, "input[data-k=loop_point]", "-3")
            self.until(page, lambda: "loop_point" not in menu(), f"loop point -3: {menu()}")
            browser.close()
        self.assertEqual(errors, [])

    def test_slideshow_seconds_in_range(self):
        # §274: a picture's seconds 0.5 to 600, the transition 0.1 to 5 s
        d = self.project()
        d["titles"].append({"id": "ss", "name": "Pictures", "slideshow": {"slides": [
            {"image": "media/menu_bg.png"}, {"image": "media/menu_bg.png"}]}})
        self.put(d)
        sh = lambda: next(t for t in self.project()["titles"] if t["id"] == "ss")["slideshow"]
        with sync_playwright() as p:
            browser, page, errors, said = self.open(p, ".nav-item[data-view=title][data-id=ss]")
            first = "[data-slide='0'] [data-f=duration]"
            self.fill(page, first, "900")
            # (no 600 s or 5 s ceilings since §317)
            self.until(page, lambda: sh()["slides"][0].get("duration") == 900, f"900 s: {sh()}")
            self.fill(page, first, "-1")
            self.until(page, lambda: sh()["slides"][0].get("duration") == 0.5, f"-1 s: {sh()}")
            self.fill(page, first, "5")
            self.until(page, lambda: "duration" not in sh()["slides"][0], f"5 s: {sh()}")
            self.fill(page, "#ss-td", "9")
            self.until(page, lambda: sh().get("transition_duration") == 9, f"td 9: {sh()}")
            self.fill(page, "#ss-td", "-4")
            self.until(page, lambda: sh().get("transition_duration") == 0.1, f"td -4: {sh()}")
            self.fill(page, "#ss-td", "1")
            self.until(page, lambda: "transition_duration" not in sh(), f"td 1: {sh()}")
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
