"""The app's fields for §246–§248: a button's made transition, an object's
key frames, and what a pop-up menu shows."""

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


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(unittest.TestCase):
    def setUp(self):
        from .test_gui import GuiServer
        self.dir = tempfile.mkdtemp(prefix="oncemore-246-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")
        with open(self.path) as f:
            d = json.load(f)
        d["titles"][0]["remote_menu"] = "main"
        with open(self.path, "w") as f:
            json.dump(d, f)

    def menu(self):
        with open(self.path) as f:
            return json.load(f)["menus"][0]

    def until(self, page, test, what):
        for _ in range(300):
            if test(self.menu()):
                return
            page.wait_for_timeout(100)
        raise AssertionError(f"{what}: {self.menu()}")

    def test_fields(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=menu][data-id=main]", timeout=120000)
            # the menu is a title's pop-up menu: all of it over the picture
            page.locator("select[data-k=popup_shows]").select_option("all")
            self.until(page, lambda m: m.get("popup_shows") == "all", "pop-up all")
            page.locator("select[data-k=popup_shows]").select_option("__none__")
            self.until(page, lambda m: "popup_shows" not in m, "pop-up buttons")
            # CHAPTERS: a wipe made here, 1.5 s
            page.locator("#stage .el.button", has_text="CHAPTERS").click()
            page.locator("select[data-k=transition_effect]").select_option("wipeleft")
            self.until(page, lambda m: m["buttons"][1].get("transition_effect") == "wipeleft",
                       "effect")
            page.locator("input[data-k=transition_duration]").fill("1.5")
            page.locator("input[data-k=transition_duration]").dispatch_event("change")
            self.until(page, lambda m: m["buttons"][1].get("transition_duration") == 1.5,
                       "duration")
            page.locator("select[data-k=transition_effect]").select_option("__none__")
            self.until(page, lambda m: "transition_effect" not in m["buttons"][1]
                       and "transition_duration" not in m["buttons"][1], "no effect")
            # the heading: key frames, in from the left and out again
            page.locator("#stage .el.text").first.click()
            page.locator("[data-anim-on]").check()
            page.locator("[data-anim-keys]").check()
            self.until(page, lambda m: "keys" in m["texts"][0].get("animate", {}), "keys on")
            page.locator("[data-anim=keys]").fill("0 -300 0 0\n1 0 0 1\n4 0 0 1\n5 300 0 0")
            page.locator("[data-anim=keys]").dispatch_event("change")
            self.until(page, lambda m: m["texts"][0]["animate"] == {"keys": [
                {"t": 0, "dx": -300, "opacity": 0}, {"t": 1}, {"t": 4},
                {"t": 5, "dx": 300, "opacity": 0}]}, "keys")
            page.locator("[data-anim-keys]").uncheck()
            self.until(page, lambda m: "keys" not in m["texts"][0]["animate"], "keys off")
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
