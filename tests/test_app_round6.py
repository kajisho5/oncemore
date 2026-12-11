"""A tester's report (DECISIONS §174): a media file taken out of the project
(moved to removed/, refused while it is used); the play button greyed while
the preview is prepared says so in its tooltip; a title played first that
ends in stop on a disc with menus is warned about (the check and the app)."""

import json
import os
import shutil
import tempfile
import unittest

from oncemore.project import build_project
from oncemore.scaffold import sample_project

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class TestMediaRemoveApi(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-r6-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.bg = os.path.join(self.dir, "media", "menu_bg.png")

    def add(self, rel):
        full = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        shutil.copy(self.bg, full)
        return full

    def listed(self):
        return [m["path"] for m in self.s.call("/api/state")[1]["media"]]

    def remove(self, path):
        return self.s.call("/api/media_remove", "POST", {"path": path})

    def test_unused_file_moved_to_removed(self):
        self.add("media/extra.png")
        self.add("removed/old.png")          # (removed/ is not listed)
        self.add("media/removed/kept.png")   # (only the top one is left out)
        self.assertNotIn("removed/old.png", self.listed())
        self.assertIn("media/removed/kept.png", self.listed())
        code, r = self.remove("media/extra.png")
        self.assertEqual(code, 200, r)
        self.assertEqual(r["to"], "removed/extra.png")
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "removed", "extra.png")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "media", "extra.png")))
        self.assertNotIn("media/extra.png", [m["path"] for m in r["media"]])
        self.assertNotIn("removed/extra.png", self.listed())
        # the same name again: " 2", then " 3", before the extension
        for n in (2, 3):
            self.add("media/extra.png")
            code, r = self.remove("media/extra.png")
            self.assertEqual((code, r["to"]), (200, f"removed/extra {n}.png"), r)

    def test_used_file_refused(self):
        code, r = self.remove("media/menu_bg.png")
        self.assertEqual(code, 400, r)
        self.assertIn("used 1 time", r["error"])
        self.assertTrue(os.path.isfile(self.bg))

    def test_outside_the_media_refused(self):
        self.add("removed/old.png")
        for path in ("../x.png", "/etc/passwd", "project.oncemore.json", "removed/old.png",
                     "media"):
            code, r = self.remove(path)
            self.assertEqual(code, 403, (path, r))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "removed", "old.png")))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "project.oncemore.json")))
        self.assertEqual(self.remove(None)[0], 400)


class TestFirstPlayStops(unittest.TestCase):
    def warned(self, data):
        proj = build_project(data, "/virtual/p.json", check_files=False)
        return [w for w in proj.warnings if w.startswith("disc.first_play")]

    def test_title_first_ending_in_stop(self):
        data = sample_project()
        data["disc"]["first_play"] = "title:t2"
        data["titles"][1]["end_action"] = "stop"
        self.assertEqual(self.warned(data), [
            "disc.first_play: title 't2' ends with stop, so the disc stops after it; "
            "set its end action to a menu (end_action: \"menu:main\")"])
        data["titles"][1]["end_action"] = "menu:main"
        self.assertEqual(self.warned(data), [])
        del data["titles"][1]["end_action"]          # (the first menu, by default)
        self.assertEqual(self.warned(data), [])

    def test_playlist_first_ending_in_stop(self):
        data = sample_project()
        data["playlists"] = [{"id": "pl", "items": ["t1", "t2"]}]
        data["disc"]["first_play"] = "playlist:pl"
        self.assertEqual(len(self.warned(data)), 1)
        data["playlists"][0]["end_action"] = "menu:main"
        self.assertEqual(self.warned(data), [])

    def test_no_menu_no_warning(self):
        data = sample_project()
        data["menus"] = []
        for t in data["titles"]:
            t["end_action"] = "stop"
            t.pop("auto_chapter_menu", None)
        data["disc"]["first_play"] = "title:t1"
        self.assertEqual(self.warned(data), [])


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAppRound6(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-r6-gui-")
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

    def open(self, p, view, locale="ja-JP"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def wait(self, page, test, what):
        for _ in range(100):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_remove_media_from_the_project(self):
        media = os.path.join(self.dir, "media")
        shutil.copy(os.path.join(media, "menu_bg.png"), os.path.join(media, "extra.png"))
        shutil.copy(os.path.join(media, "menu_bg.png"), os.path.join(media, "spare.png"))
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            said = []
            page.on("dialog", lambda d: (said.append((d.type, d.message)), d.accept()))
            # the shortcut menu: Remove from project, said in Japanese
            page.click(".media-item[data-media='media/extra.png']", button="right")
            page.click(".popup button:has-text('プロジェクトから削除')")
            self.wait(page, lambda: not os.path.exists(os.path.join(media, "extra.png")),
                      "extra.png not removed")
            self.assertEqual(said[0][0], "confirm")
            self.assertIn("removed", said[0][1])
            self.assertTrue(os.path.isfile(os.path.join(self.dir, "removed", "extra.png")))
            page.wait_for_selector(".media-item[data-media='media/extra.png']", state="detached")
            # the trash button, enabled for a chosen file
            page.click(".media-item[data-media='media/spare.png']")
            self.assertFalse(page.is_disabled("#trash"))
            self.assertEqual(page.get_attribute("#trash", "title"), "プロジェクトから削除")
            page.click("#trash")
            self.wait(page, lambda: not os.path.exists(os.path.join(media, "spare.png")),
                      "spare.png not removed by the trash button")
            # a file in use, with the Delete key: refused, with the count and the way out
            page.click(".media-item[data-media='media/menu_bg.png']")
            n = len(said)
            page.keyboard.press("Delete")
            self.wait(page, lambda: len(said) > n, "nothing said for a file in use")
            kind, msg = said[-1]
            self.assertEqual(kind, "alert")
            self.assertIn("1 か所", msg)
            self.assertIn("アセットを置き換え", msg)
            self.assertTrue(os.path.isfile(os.path.join(media, "menu_bg.png")))
            # a title is still deleted with the trash button
            page.click(".nav-item[data-view=title][data-id=t2]")
            self.assertEqual(page.get_attribute("#trash", "title"), "削除")
            page.click("#trash")
            self.wait(page, lambda: [t["id"] for t in self.project()["titles"]] == ["t1"],
                      "title t2 not deleted")
            self.assertEqual(errors, [])
            browser.close()

    def test_play_button_says_preparing(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#play")
            page.evaluate("""() => { const real = window.api; window.api = async (url, o) =>
                url.startsWith('/api/proxy') ? {state: 'running', fraction: 0.42} : real(url, o); }""")
            page.click("#play")
            page.wait_for_function("document.querySelector('#play').title.includes('42')")
            self.assertTrue(page.is_disabled("#play"))
            self.assertEqual(page.get_attribute("#play", "title"), "プレビューを準備中… 42%")
            self.assertEqual(errors, [])
            browser.close()

    def test_first_play_title_ending_in_stop(self):
        data = self.project()
        data["titles"][1]["end_action"] = "stop"
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            said = []
            page.on("dialog", lambda d: (said.append(d.message), d.accept()))
            # t1 ends in the menu: nothing said
            page.click(".nav-item[data-view=title][data-id=t1]", button="right")
            page.click(".popup button:has-text('ディスク挿入時に再生')")
            self.wait(page, lambda: self.project()["disc"].get("first_play") == "title:t1",
                      "first play not set to t1")
            self.assertEqual(said, [])
            page.click(".nav-item[data-view=title][data-id=t2]", button="right")
            page.click(".popup button:has-text('ディスク挿入時に再生')")
            self.wait(page, lambda: self.project()["disc"].get("first_play") == "title:t2",
                      "first play not set to t2")
            self.assertEqual(len(said), 1)
            self.assertIn("「再生終了後」が「停止」", said[0])
            self.assertEqual(self.project()["titles"][1]["end_action"], "stop")   # (left as it is)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
