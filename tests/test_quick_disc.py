"""File > Quick disc (DECISIONS §301): recordings dropped or chosen, DVD or
Blu-ray, and the app makes the project, the titles, the chapters, a chapter
menu and a top menu, then builds, by the steps it takes for the same choices
one at a time."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest

from oncemore.gui.server import MEDIA_EXT

from .test_gui import ENGINE, MEDIA_TOOLS, PLAYWRIGHT, GuiServer, _chromium

if PLAYWRIGHT:
    from playwright.sync_api import sync_playwright

APP_JS = os.path.join(os.path.dirname(__file__), "..", "oncemore", "gui", "static", "app.js")


class TestQuickDiscText(unittest.TestCase):
    def test_video_files_are_the_servers(self):
        """The dialog keeps the files the server takes as video (MEDIA_EXT)."""
        with open(APP_JS, encoding="utf-8") as f:
            js = f.read()
        m = re.search(r"const QD_VIDEO = /\\\.\(([a-z0-9|]+)\)\$/i;", js)
        self.assertIsNotNone(m)
        self.assertEqual({"." + x for x in m.group(1).split("|")}, MEDIA_EXT["video"])
        # File > Quick disc, beside New project
        self.assertIn('["m_file", ["new_project", "quick_disc", "open_project",', js)


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
@unittest.skipUnless(MEDIA_TOOLS, "needs ffmpeg/ISO tool")
class TestQuickDiscApp(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-qd-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.dir = os.path.join(self.root, "disc")
        os.makedirs(self.dir)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)

    def clip(self, name, seconds, size="320x180"):
        path = os.path.join(self.root, name)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"testsrc2=s={size}:r=25:d={seconds}", "-f", "lavfi", "-i",
                        f"sine=d={seconds}", "-c:v", "mpeg4", "-c:a", "aac", "-shortest",
                        path], check=True)
        return path

    def project(self, folder=None):
        with open(os.path.join(folder or self.dir, "project.oncemore.json"), encoding="utf-8") as f:
            return json.load(f)

    def open(self, p):
        try:
            browser = p.chromium.launch()
        except Exception:
            exe = _chromium()
            if not exe:
                self.skipTest("no Chromium for Playwright")
            browser = p.chromium.launch(executable_path=exe)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.accept()))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.locator("#np-quick").wait_for()
        return browser, page, errors

    def wait(self, fn, what, timeout=60):
        end = time.time() + timeout
        while not fn():
            if time.time() > end:
                self.fail(what)
            time.sleep(0.2)

    def presets(self, page):
        return page.locator("#qd-preset option").evaluate_all("(o) => o.map((x) => x.value)")

    def test_dropped_on_the_welcome_screen(self):
        """Video files dropped on the New project dialog open Quick disc with
        them; the presets offered are those of the format with a title for
        each file, Basic first."""
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("""() => { const dt = new DataTransfer();
                dt.items.add(new File([new Uint8Array(100)], 'show.mp4'));
                dt.items.add(new File([new Uint8Array(100)], 'notes.txt'));
                window.dispatchEvent(new DragEvent('drop', {dataTransfer: dt, cancelable: true})); }""")
            page.locator("#qd-files", has_text="show.mp4").wait_for()
            self.assertNotIn("notes.txt", page.inner_text("#qd-files"))
            self.wait(lambda: len(self.presets(page)) > 1, "no presets listed")
            self.assertEqual(self.presets(page), ["", "recital-dvd", "concert-hifi-dvd", "home-movies"])
            self.assertFalse(page.locator("#qd-go").is_disabled())
            page.check("input[name=qd-mode][value=bluray]")
            self.assertEqual(self.presets(page), ["", "concert-hifi-bluray"])
            # a second file is added to it (§510): the two-part preset
            page.evaluate("""() => { const dt = new DataTransfer();
                dt.items.add(new File([new Uint8Array(100)], 'b.mts'));
                document.querySelector('#qd-drop').dispatchEvent(new DragEvent('drop', {dataTransfer: dt, cancelable: true})); }""")
            page.locator("#qd-files .qd-file", has_text="b.mts").wait_for()
            self.assertEqual(page.locator("#qd-files .qd-file span").all_inner_texts(), ["show.mp4", "b.mts"])
            self.assertEqual(self.presets(page), ["", "wedding-bluray"])
            # scene changes: no minutes to give
            page.select_option("#qd-ch", "scenes")
            self.assertTrue(page.locator("#qd-n").is_hidden())
            browser.close()
        self.assertFalse(os.path.exists(os.path.join(self.dir, "project.oncemore.json")))
        self.assertEqual(errors, [])

    def test_namesakes_and_an_interrupted_import(self):
        """Same name, different recordings. Never continue with just one after a failure."""
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.click("#np-quick")
            page.evaluate("""() => {
                for (const x of ['A', 'B']) S.qdTake([new File([x], 'same.mp4', { lastModified: 12 })]);
            }""")
            self.assertTrue(page.is_disabled("#qd-go"))
            page.click("[data-qd-duplicate]")
            self.assertEqual(page.locator("#qd-files .qd-file").count(), 2)
            for _ in range(2):
                page.locator("[data-qd-out]").first.click()
            files = [{"name": "旅行.mp4", "mimeType": "video/mp4", "buffer": x} for x in [b"first", b"second"]]
            for f in files:
                with page.expect_file_chooser() as fc:
                    page.click("#qd-choose")
                fc.value.set_files(f)
            page.locator("#qd-files .qd-file").nth(1).wait_for()
            page.route("**/api/upload?*", lambda route: route.abort() if route.request.post_data_buffer == b"second" else route.continue_())
            page.click("#qd-go")
            page.wait_for_selector("#qd-error")
            self.assertIn("旅行.mp4", page.inner_text("#qd-error"))
            self.assertTrue(page.is_visible("#qd-retry"))
            self.assertEqual(self.project()["titles"], [])
            page.unroute("**/api/upload?*")
            paths = page.evaluate("""() => uploadFiles(['left', 'right'].map(x => new File([x], 'take.mp4')))""")
            self.assertEqual(paths, ["media/take.mp4", "media/take-2.mp4"])
            for path, value in zip(paths, [b"left", b"right"]):
                with open(os.path.join(self.dir, path), "rb") as f:
                    self.assertEqual(f.read(), value)
            browser.close()

    def test_japanese_name_from_an_open_project(self):
        self.s.call("/api/new", "POST", {"sample": True})
        with sync_playwright() as p:
            browser, page, errors = self.open_project(p)
            page.evaluate("window.oncemoreCommand('quick_disc')")
            page.fill("#fb-path", self.root)
            page.locator("#fb-path").dispatch_event("change")
            page.fill("#fb-name", "夏の旅行")
            page.click("#fb-ok")
            page.locator("#qd-choose").wait_for()
            self.assertEqual(page.input_value("#qd-label"), "夏の旅行")
            self.assertIn("夏の旅行.iso", page.inner_text("#qd-names"))
            self.assertIn("DVD_VIDEO", page.inner_text("#qd-names"))
            self.assertEqual(errors, [])
            browser.close()

    def test_japanese_name_before_choosing_a_movie(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.fill("#np-label", "春の会 2026")
            page.click("#np-quick")
            self.assertEqual(page.input_value("#qd-label"), "春の会 2026")
            self.assertIn("春の会 2026.iso", page.inner_text("#qd-names"))
            self.assertIn("2026", page.inner_text("#qd-names").replace("春の会 2026.iso", ""))
            self.assertEqual(errors, [])
            browser.close()

    def test_retry_keeps_order_and_does_not_recreate_the_project(self):
        clips = [self.clip(name + ".mp4", seconds) for name, seconds in [("one", 6), ("two", 12)]]
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.fill("#np-label", "MY_DISC")
            page.click("#np-quick")
            self.assertEqual(page.input_value("#qd-label"), "MY_DISC")
            for path in clips:
                with page.expect_file_chooser() as fc:
                    page.click("#qd-choose")
                with open(path, "rb") as f:
                    fc.value.set_files(dict(name="take.mp4", mimeType="video/mp4", buffer=f.read()))
            page.locator("#qd-files .qd-file").nth(1).wait_for()
            self.assertEqual(page.locator(".qd-file small").count(), 2)
            seen = []
            def intercept(route):
                seen.append(route.request.post_data_buffer)
                route.abort() if len(seen) == 2 else route.continue_()
            page.route("**/api/upload?*", intercept)
            page.click("#qd-go")
            page.click("#qd-retry")
            page.wait_for_function("() => P().titles.length === 2")
            self.assertEqual(len(seen), 3)
            self.assertEqual(seen[1], seen[2])
            self.assertEqual(page.evaluate("P().titles.map(x => x.source)"), ["media/take.mp4", "media/take-2.mp4"])
            page.wait_for_selector(".result-ok, .result-err", timeout=600000)
            self.assertEqual(page.locator(".result-ok").count(), 1, page.inner_text("#sidebar"))
            browser.close()
        self.assertEqual(errors, [])

    def test_basic_dvd_built(self):
        """Two recordings, Basic, a chapter every minute: two titles each with
        a chapter menu, a top menu from the Classic template, and the disc
        image built."""
        a, b = self.clip("first.mp4", 65), self.clip("second.mp4", 4)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.click("#np-quick")
            with page.expect_file_chooser() as fc:
                page.click("#qd-choose")
            fc.value.set_files([a, b])
            page.locator("#qd-files .qd-file", has_text="second.mp4").wait_for()
            self.assertEqual(page.locator("#qd-files .qd-file span").all_inner_texts(), ["first.mp4", "second.mp4"])
            page.fill("#qd-n", "1")
            page.evaluate("() => { S.buildFast = true; }")
            page.click("#qd-go")
            page.wait_for_selector(".result-ok, .result-err", timeout=600000)
            self.assertEqual(page.locator(".result-ok").count(), 1, page.inner_text("#sidebar"))
            browser.close()
        self.assertEqual(errors, [])
        data = self.project()
        self.assertEqual(data["disc"]["label"], "MY_DISC")
        self.assertNotIn("format", data["disc"])
        self.assertEqual([(t["source"], t["auto_chapter_menu"]) for t in data["titles"]],
                         [("media/first.mp4", True), ("media/second.mp4", True)])
        self.assertEqual(data["titles"][0]["chapters"], ["00:00:00", "00:01:00.000"])
        self.assertEqual(data["titles"][1]["chapters"], ["00:00:00"])
        actions = {m["id"]: [x["action"] for x in m["buttons"]] for m in data["menus"]}
        if ENGINE:                  # (2.0: the design that suits the pictures best, with a page that lists the chapter menus; §494)
            self.assertEqual(actions, {"top": ["playall", "title:t1", "title:t2", "menu:top_chapters"],
                                       "top_chapters": ["menu:chapters_t1", "menu:chapters_t2", "menu:top"]})
        else:
            self.assertEqual(actions, {"classic1": ["playall", "title:t1", "title:t2", "menu:chapters_t1", "menu:chapters_t2"]})
        self.assertTrue(self.s.app.check(data)["valid"])
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "output", "MY_DISC.iso")))

    def test_preset_from_the_file_menu(self):
        """With a project open, File > Quick disc asks for a new folder first;
        one recording with the Recital preset fills its title, chapters at
        scene changes, and builds with the preset's menus."""
        self.s.call("/api/new", "POST", {"sample": True})
        label = self.project()["disc"]["label"]
        clip = self.clip("show.mp4", 6)
        with sync_playwright() as p:
            browser, page, errors = self.open_project(p)
            page.evaluate("window.oncemoreCommand('quick_disc')")
            page.fill("#fb-path", self.root)
            page.locator("#fb-path").dispatch_event("change")
            page.fill("#fb-name", "recital")
            page.click("#fb-ok")
            page.locator("#qd-choose").wait_for()
            self.assertEqual(page.input_value("#qd-label"), "recital")
            self.assertIn("RECITAL.iso", page.inner_text("#qd-names"))
            with page.expect_file_chooser() as fc:
                page.click("#qd-choose")
            fc.value.set_files([clip])
            self.wait(lambda: "recital-dvd" in self.presets(page), "no preset listed")
            page.select_option("#qd-preset", "recital-dvd")
            page.select_option("#qd-ch", "scenes")
            page.evaluate("() => { S.buildFast = true; }")
            page.click("#qd-go")
            page.wait_for_selector(".result-ok, .result-err", timeout=600000)
            self.assertEqual(page.locator(".result-ok").count(), 1, page.inner_text("#sidebar"))
            browser.close()
        self.assertEqual(errors, [])
        folder = os.path.join(self.root, "recital")
        data = self.project(folder)
        self.assertEqual(data["disc"]["label"], "RECITAL")
        self.assertEqual([(t["id"], t["source"]) for t in data["titles"]], [("show", "media/show.mp4")])
        self.assertEqual(data["titles"][0]["chapters"][0], "00:00:00")
        self.assertEqual([m["id"] for m in data["menus"]], ["top"])       # (the preset's own)
        self.assertTrue(self.s.app.check(data)["valid"])
        self.assertTrue(os.path.isfile(os.path.join(folder, "output", "RECITAL.iso")))
        # the project that was open is left as it was
        self.assertEqual(self.project()["disc"]["label"], label)

    def test_chapters_held_to_the_format(self):
        """A recording of 100.5 minutes with a chapter every minute plans 101
        chapters; a DVD title holds 99, so Quick disc keeps 99, spread over
        the title, and says so before it builds (§382). Before, the plan went
        in whole and the build failed on it."""
        path = os.path.join(self.root, "long.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=32x32:r=1:d=6030", "-c:v", "mpeg4", path], check=True)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # (the dialogs' planning: 99 at most, the first chapter kept)
            pl = page.evaluate("() => chaptersWith([{time: 0, name: '', poster: null}], everyTimes(60, 6030), 6030, 99)")
            self.assertEqual((len(pl["list"]), pl["dropped"]), (99, 2))
            self.assertEqual(pl["list"][0]["time"], 0)
            self.assertEqual(len({c["time"] for c in pl["list"]}), 99)
            page.evaluate("() => { window.startBuild = async () => { window.qdBuilt = true; }; }")
            page.click("#np-quick")
            with page.expect_file_chooser() as fc:
                page.click("#qd-choose")
            fc.value.set_files([path])
            page.locator("#qd-files", has_text="long.mp4").wait_for()
            page.fill("#qd-n", "1")
            page.click("#qd-go")
            page.wait_for_function("() => window.qdBuilt === true", timeout=300000)
            page.evaluate("() => save()")
            browser.close()
        said = [e for e in errors if e.startswith("dialog: ")]
        self.assertEqual(len(said), 1, errors)
        self.assertIn("at most 99 chapters: 2 of the points are left out", said[0])
        self.assertEqual(errors, said)
        chapters = self.project()["titles"][0]["chapters"]
        self.assertEqual(len(chapters), 99)
        self.assertEqual(chapters[0], "00:00:00")
        self.assertTrue(self.s.app.check(self.project())["valid"])

    def open_project(self, p):
        try:
            browser = p.chromium.launch()
        except Exception:
            exe = _chromium()
            if not exe:
                self.skipTest("no Chromium for Playwright")
            browser = p.chromium.launch(executable_path=exe)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
        return browser, page, errors


if __name__ == "__main__":
    unittest.main()
