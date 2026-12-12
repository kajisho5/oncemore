"""The seventh bug check (DECISIONS §210): the app from the keyboard and in a
narrow window (the menus, focus after a dialog, the Project panel's list,
the New project dialog, the cache field of Preferences, the names in a
narrow Project panel), and a playlist copied to another project, with the
titles it plays."""

import json
import os
import shutil
import tempfile
import unittest

from oncemore import clipboard

from .test_edit_168 import payload, two_projects
from .test_gui import GuiServer, MEDIA_TOOLS, _chromium

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def with_playlist(src):
    src = json.loads(json.dumps(src))
    src["titles"].append({"id": "t2", "name": "Encore", "source": "media/show.mp4",
                          "end_action": "title:t1"})
    pl = {"id": "show", "name": "The show", "items": ["t1", "t2:1"], "order": "shuffle",
          "end_action": "playlist:show"}
    src["playlists"] = [pl]
    return src, pl


class TestPastePlaylist(unittest.TestCase):
    def test_playlist_comes_with_its_titles(self):
        a, b, src, dst = two_projects(self)
        src, pl = with_playlist(src)
        dst = dict(dst, playlists=[{"id": "show", "items": ["t1"]}])
        p = dict(payload(a, "playlist", [pl]), titles=src["titles"])
        out, rep = clipboard.paste(p, dst, b)
        # the titles it plays are pasted as titles are (t1 is this project's: t1-2)
        self.assertEqual([t["id"] for t in out["titles"]], ["t1", "t1-2", "t2"])
        self.assertEqual(rep["titles"], ["t1-2", "t2"])
        self.assertTrue(os.path.islink(os.path.join(b, "media", "show.mp4")))
        # the end of the encore follows its title's new id
        self.assertEqual(out["titles"][2]["end_action"], "title:t1-2")
        # the playlist: a new id, its items and its end following
        new = out["playlists"][-1]
        self.assertEqual(rep["added"], ["show-2"])
        self.assertEqual(new, {"id": "show-2", "name": "The show", "items": ["t1-2", "t2:1"],
                               "order": "shuffle", "end_action": "playlist:show-2"})
        self.assertEqual(out["playlists"][0], {"id": "show", "items": ["t1"]})

    def test_end_this_project_lacks_is_taken_away(self):
        a, b, src, dst = two_projects(self)
        src, pl = with_playlist(src)
        pl = dict(pl, end_action="menu:extras", items=["t1", "gone"])
        out, rep = clipboard.paste(dict(payload(a, "playlist", [pl]), titles=src["titles"][:1]),
                                   dst, b, write=False)
        new = out["playlists"][-1]
        self.assertEqual(new["items"], ["t1-2"])        # (a title not copied is left out)
        self.assertNotIn("end_action", new)
        self.assertEqual(rep["unlinked"], [{"playlist": "show", "key": "end_action",
                                            "value": "menu:extras"}])

    def test_titles_must_be_objects(self):
        a, b, src, dst = two_projects(self)
        with self.assertRaises(Exception):
            clipboard.paste(dict(payload(a, "playlist", [{"id": "x", "items": ["t1"]}]),
                                 titles=["t1"]), dst, b)


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
@unittest.skipUnless(MEDIA_TOOLS, "needs ffmpeg")
class TestKeyboardAndNarrow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception:
            exe = _chromium()
            if not exe:
                cls.pw.stop()
                raise unittest.SkipTest("no Chromium for Playwright")
            cls.browser = cls.pw.chromium.launch(executable_path=exe)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def open(self, width=900, height=700, sample=True):
        d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-h170-"))
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        page = self.browser.new_page(viewport={"width": width, "height": height},
                                     device_scale_factor=1, locale="en-US")
        self.addCleanup(page.close)
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("dialog", lambda dl: dl.accept())
        page.goto(f"{s.base}/#token={s.app.token}")
        page.locator("#np-label").wait_for()
        if sample:
            page.click("#np-sample")
            page.locator(".nav-item[data-view=title][data-id=t2]").wait_for(timeout=120000)
        return s, page

    def item(self, page):
        return page.evaluate("() => document.activeElement.closest('.popup') &&"
                             " document.activeElement.querySelector('.lbl').textContent")

    def label(self, loc):
        return loc.locator(".lbl").inner_text()

    def focused(self, page):
        return page.evaluate("() => { const a = document.activeElement;"
                             " return a ? (a.id || a.textContent.trim()) : null; }")

    def test_new_project_dialog_takes_focus(self):
        s, page = self.open(sample=False)
        self.assertEqual(self.focused(page), "np-label")

    def test_menu_bar_from_the_keyboard(self):
        s, page = self.open()
        page.focus("#menubar > button:has-text('Help')")
        page.keyboard.press("Enter")
        items = page.locator(".popup button:not(:disabled)")
        self.assertEqual(self.item(page), self.label(items.first))
        page.keyboard.press("ArrowDown")
        self.assertEqual(self.item(page), self.label(items.nth(1)))
        page.keyboard.press("ArrowUp")
        page.keyboard.press("ArrowUp")         # (round to the last)
        self.assertEqual(self.item(page), self.label(items.last))
        # → the next menu of the bar; Esc closes it and gives focus back to the bar
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.locator("#menubar > button.open").inner_text(), "File")
        page.keyboard.press("Escape")
        self.assertEqual(page.locator(".popup").count(), 0)
        self.assertEqual(self.focused(page), "File")
        # ↓ on the bar opens it; Enter on an item runs it, and its dialog
        # gives focus back to the bar when Esc closes it
        page.focus("#menubar > button:has-text('Help')")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")       # Keyboard shortcuts…
        page.keyboard.press("Enter")
        page.locator("#modal:not([hidden])").wait_for()
        page.keyboard.press("Escape")
        self.assertTrue(page.locator("#modal").is_hidden())
        self.assertEqual(self.focused(page), "Help")
        self.assertEqual(self.errors, [])

    def test_submenu_from_the_keyboard(self):
        s, page = self.open()
        page.focus("#menubar > button:has-text('File')")
        page.keyboard.press("Enter")
        sub = page.locator(".popup button.has-sub:not(:disabled)").first
        sub.focus()
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.locator(".popup.sub").count(), 1)
        self.assertTrue(page.evaluate("() => !!document.activeElement.closest('.popup.sub')"))
        page.keyboard.press("ArrowLeft")
        self.assertEqual(page.locator(".popup.sub").count(), 0)
        self.assertTrue(page.evaluate("() => document.activeElement.classList.contains('has-sub')"))

    def test_dialog_gives_focus_back(self):
        s, page = self.open()
        page.focus("#left-tabs button:has-text('Menus')")
        page.keyboard.press("Shift+Slash")             # ? : the shortcuts
        page.locator("#modal:not([hidden])").wait_for()
        self.assertTrue(page.evaluate("() => document.querySelector('#modal').contains(document.activeElement)"))
        page.keyboard.press("Escape")
        self.assertEqual(self.focused(page), "Menus")

    def test_project_list_from_the_keyboard(self):
        s, page = self.open()
        page.focus("#left-tabs button:has-text('Project')")
        page.keyboard.press("ArrowDown")
        page.locator(".nav-item.active[data-view=title][data-id=t1]").wait_for(timeout=5000)
        page.keyboard.press("ArrowDown")
        page.locator(".nav-item.active[data-view=title][data-id=t2]").wait_for(timeout=5000)

    def test_preferences_cache_row_fits(self):
        s, page = self.open(1280, 720)
        page.evaluate("() => runCommand('preferences')")
        page.locator("#pref-cache-limit-def").wait_for()
        card = page.locator("#modal .modal-card").bounding_box()
        for sel in ("#pref-cache-limit", "#pref-cache-limit-def"):
            box = page.locator(sel).bounding_box()
            self.assertLessEqual(box["x"] + box["width"], card["x"] + card["width"] - 10, sel)
        self.assertLessEqual(page.evaluate("() => { const c = document.querySelector('#modal .modal-card');"
                                           " return c.scrollWidth - c.clientWidth; }"), 0)

    def test_names_in_a_narrow_project_panel(self):
        s, page = self.open(900, 700)
        name = page.locator(".nav-item[data-view=title][data-id=t1] .name")
        name.wait_for()
        self.assertGreaterEqual(name.bounding_box()["width"], 100)
        self.assertEqual(page.locator(".prow.phead .c-type").first.is_visible(), False)
        # a wide window keeps the Type column
        s, page = self.open(1400, 900)
        self.assertTrue(page.locator(".prow.phead .c-type").first.is_visible())

    def test_playlist_copied_for_another_project(self):
        s, page = self.open()
        page.evaluate("() => runCommand('new_playlist')")
        page.locator(".nav-item[data-view=playlist]").first.wait_for()
        page.locator(".nav-item[data-view=playlist]").first.click()
        page.evaluate("() => copySelection('event')")
        pl = json.loads(page.evaluate("() => S.clipText"))
        self.assertEqual(pl["kind"], "playlist")
        ids = {str(x).split(":")[0] for x in pl["items"][0]["items"]}
        self.assertEqual({t["id"] for t in pl["titles"]}, ids)


if __name__ == "__main__":
    unittest.main()
