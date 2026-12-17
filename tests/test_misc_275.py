"""Audit #253 items 59-66 (DECISIONS §275): a slideshow's fade goes with its
last music; a playlist's + Item with no title; Photoshop files dropped one
after another; a layer's ▲/▼ on a menu with pages; Show in Finder for an
output folder beside the project."""

import json
import os
import shutil
import tempfile
import unittest
import wave

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


@unittest.skipUnless(PLAYWRIGHT, "needs Playwright")
class TestAudit275(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-275-")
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

    def wait(self, page, test, what):
        for _ in range(100):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_fade_goes_with_the_last_music(self):
        w = wave.open(os.path.join(self.dir, "media", "song.wav"), "wb")
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes(b"\0\0" * 48000); w.close()
        data = self.project()
        data["titles"].append({"id": "ss", "name": "Show", "slideshow": {
            "slides": [{"image": "media/menu_bg.png"}], "audio": "media/song.wav",
            "audio_fade": 5, "fit_to_audio": True}})
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=ss]")
            page.click("[data-rmmusic='0']")
            show = lambda: self.project()["titles"][-1]["slideshow"]          # noqa: E731
            self.wait(page, lambda: "audio" not in show(), "music not removed")
            self.assertEqual(show(), {"slides": [{"image": "media/menu_bg.png"}]})
            # (the field greyed out is empty, not a 5 that cannot be changed)
            page.wait_for_selector("#ss-afade:disabled")
            self.assertEqual(page.input_value("#ss-afade"), "")
            self.assertEqual(errors, [])
            browser.close()

    def test_playlist_item_with_no_title(self):
        data = self.project()
        data["titles"] = []
        for m in data["menus"]:
            m["buttons"] = []
        data["disc"].pop("first_play", None)
        data["playlists"] = [{"id": "pl", "items": ["t1"]}]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=playlist][data-id=pl]")
            page.wait_for_selector("#add-item")
            self.assertTrue(page.is_disabled("#add-item"))
            page.locator("#add-item").dispatch_event("click")
            page.wait_for_timeout(500)
            self.assertEqual(self.project()["playlists"], [{"id": "pl", "items": ["t1"]}])
            self.assertEqual(errors, [])
            browser.close()

    def test_photoshop_files_dropped_one_after_another(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            # (the conversion itself is tested elsewhere: here, which files reach it)
            page.evaluate("""() => { window.__psd = []; window.mediaAction = (k, p) => window.__psd.push([k, p]);
              const drop = (name, altKey) => { const dt = new DataTransfer();
                dt.items.add(new File([new Uint8Array(4000)], name));
                window.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, cancelable: true, altKey})); };
              drop('a.psd'); drop('b.psd'); drop('c.psd', true); }""")
            self.wait(page, lambda: len(page.evaluate("() => window.__psd")) >= 2
                      and page.evaluate("() => Object.keys(S.uploads).length") == 0,
                      "the dropped files were not all uploaded")
            self.assertEqual(sorted(page.evaluate("() => window.__psd")),
                             [["psd", "media/a.psd"], ["psd", "media/b.psd"]])
            self.assertEqual(page.evaluate("() => [...S.psdAfterUpload]"), [])
            self.assertEqual(errors, [])
            browser.close()

    def test_layer_order_on_a_menu_with_pages(self):
        data = self.project()
        menu = data["menus"][0]
        menu["pages"] = 2
        menu["buttons"][1]["page"] = 2           # "ch" on page 2: page 1 shows play, b
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            row = ".layer-row[data-lk=button][data-li='%d'] [data-lmove='%d']"
            page.wait_for_selector(row % (0, 1), state="attached")
            # (page 1's first button has none before it on its page, its last none after)
            self.assertTrue(page.locator(row % (0, -1)).is_disabled())
            self.assertFalse(page.locator(row % (0, 1)).is_disabled())
            self.assertFalse(page.locator(row % (2, -1)).is_disabled())
            self.assertTrue(page.locator(row % (2, 1)).is_disabled())
            page.locator(row % (0, 1)).dispatch_event("click")
            ids = lambda: [b["id"] for b in self.project()["menus"][0]["buttons"]]  # noqa: E731
            self.wait(page, lambda: ids() != ["play", "ch", "b"], "▼ did nothing")
            self.assertEqual(ids(), ["ch", "b", "play"])
            self.assertEqual(page.locator(".layer-row[data-lk=button] .nm").all_inner_texts(),
                             ["SAMPLE TITLE B · every page", "PLAY ALL · every page"])
            self.assertEqual(errors, [])
            browser.close()

    def test_show_in_finder_beside_the_project(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            got = page.evaluate("""() => { const was = S.dir; S.dir = '/Users/a/Videos/my-disc';
              const r = ['/Users/a/Videos/my-disc-out/x.iso', '/Users/a/Videos/my-disc/output/x.iso',
                         '/Volumes/Out/x.iso'].map(relPath);
              S.dir = was; return r; }""")
            self.assertEqual(got, ["/Users/a/Videos/my-disc-out/x.iso", "output/x.iso",
                                   "/Volumes/Out/x.iso"])
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
