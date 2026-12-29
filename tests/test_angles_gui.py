"""A title's angles in the app's editor: Properties > Angles adds, picks,
orders and removes the videos that are angles 2 and on (the source is
angle 1); a title of joined clips has none."""

import json
import os
import shutil
import tempfile
import unittest

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAnglesEditor(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-angles-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        # Angles cover the full source. The original sample B lasts only half as long.
        shutil.copy(os.path.join(self.dir, "media", "sample_a.mp4"),
                    os.path.join(self.dir, "media", "sample_b.mp4"))
        # a third video, so two angles can differ
        shutil.copy(os.path.join(self.dir, "media", "sample_b.mp4"),
                    os.path.join(self.dir, "media", "sample_c.mp4"))

    def title(self, i=0):
        with open(os.path.join(self.dir, "project.oncemore.json")) as f:
            return json.load(f)["titles"][i]

    def test_angles(self):
        with sync_playwright() as p:
            from .test_gui import TestGuiBrowser
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
            page.locator("#add-angle").wait_for()

            def until(test, what):
                for _ in range(300):
                    t = self.title()
                    if test(t):
                        return t
                    page.wait_for_timeout(100)
                raise AssertionError(f"{what}: {self.title().get('angles')}")
            # the first free video becomes angle 2
            page.click("#add-angle")
            until(lambda t: t.get("angles") == ["media/sample_b.mp4"], "one angle")
            page.click("#add-angle")
            until(lambda t: t.get("angles") == ["media/sample_b.mp4", "media/sample_c.mp4"],
                  "two angles")
            # the source is not offered as an angle
            opts = page.locator("[data-angle='0'] select option").all_inner_texts()
            self.assertNotIn("sample_a.mp4", opts)
            # pick other videos, move one up, remove them
            page.select_option("[data-angle='0'] select", "media/sample_c.mp4")
            until(lambda t: t["angles"][0] == "media/sample_c.mp4", "picked")
            page.select_option("[data-angle='1'] select", "media/sample_b.mp4")
            until(lambda t: t["angles"] == ["media/sample_c.mp4", "media/sample_b.mp4"], "picked")
            page.click("[data-angle-up='1']")
            until(lambda t: t["angles"] == ["media/sample_b.mp4", "media/sample_c.mp4"], "moved")
            page.click("[data-del-angle='1']")
            until(lambda t: t.get("angles") == ["media/sample_b.mp4"], "removed")
            page.click("[data-del-angle='0']")
            until(lambda t: "angles" not in t, "none left")
            browser.close()
        self.assertEqual(errors, [])

    def test_clips_have_none(self):
        with open(os.path.join(self.dir, "project.oncemore.json")) as f:
            data = json.load(f)
        t = data["titles"][0]
        t["clips"] = [{"source": t.pop("source")}, {"source": "media/sample_b.mp4"}]
        self.s.call("/api/project", "PUT", {"project": data})
        with sync_playwright() as p:
            from .test_gui import TestGuiBrowser
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
            page.locator("#inspector h3", has_text="Angles").wait_for()
            self.assertEqual(page.locator("#add-angle").count(), 0)
            self.assertIn("single video file", page.inner_text("#inspector"))
            browser.close()


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAnglesInTheApp(unittest.TestCase):
    """Title B with a second angle (DECISIONS §403): its angle on the
    timeline, the angles on the flowchart, the angle:<n> link of a button,
    and the Project Preview's Angle key and angle button."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-angles-app-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        shutil.copy(os.path.join(self.dir, "media", "sample_a.mp4"),
                    os.path.join(self.dir, "media", "sample_c.mp4"))
        data = self.project()
        data["titles"][1]["angles"] = ["media/sample_c.mp4"]
        data["menus"][0]["buttons"].insert(2, {"id": "cam2", "label": "CAMERA 2", "x": 470,
                                               "y": 220, "action": "angle:2"})
        self.s.call("/api/project", "PUT", {"project": data})

    def project(self):
        with open(os.path.join(self.dir, "project.oncemore.json")) as f:
            return json.load(f)

    def open(self, p):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        return browser, page

    def test_timeline_and_flowchart(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            page.click(".nav-item[data-view=title][data-id=t2]", timeout=120000)
            lane = page.locator("#tl .tl-row", has=page.locator(".tl-lane.angle"))
            lane.wait_for(timeout=60000)
            self.assertIn("Angle 2", lane.locator(".tl-label").inner_text())
            self.assertIn("sample_c.mp4", lane.locator(".vname").inner_text())
            self.assertIn("sample_c.mp4", lane.locator("img").first.get_attribute("src"))
            # a press on its picture puts the playhead there, as on the first angle's (§485)
            b = lane.locator(".tl-lane.angle").bounding_box()
            page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            page.wait_for_function("Math.abs(S.playhead.t2 - S.tl.dur / 2) < 0.2")
            # title A has none
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.locator("#tl .tl-lane.video").first.wait_for()
            page.wait_for_timeout(300)
            self.assertEqual(page.locator("#tl .tl-lane.angle").count(), 0)
            # the flowchart: title B's box says it has 2 angles
            page.click(".nav-item[data-view=flow]")
            node = page.locator("#flow g.node[data-node='title:t2'] text.ns")
            node.wait_for(timeout=60000)
            self.assertIn("2 angles", node.text_content())
            self.assertNotIn("angles", page.locator(
                "#flow g.node[data-node='title:t1'] text.ns").text_content())
            browser.close()
        self.assertEqual(self.errors, [])

    def test_button_link(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            page.click(".nav-item[data-view=menu][data-id=main]", timeout=120000)
            page.locator(".stage .el.button").nth(0).click()
            sel = "#inspector select[data-k=action]"
            page.locator(sel).wait_for()
            opts = page.eval_on_selector_all(sel + " option", "os => os.map(o => [o.value, o.textContent])")
            self.assertIn(["angle:1", "Angle 1"], opts)
            self.assertIn(["angle:2", "Angle 2"], opts)
            self.assertNotIn("angle:3", [v for v, _ in opts])
            page.select_option(sel, "angle:2")
            for _ in range(100):
                if self.project()["menus"][0]["buttons"][0]["action"] == "angle:2":
                    break
                page.wait_for_timeout(50)
            self.assertEqual(self.project()["menus"][0]["buttons"][0]["action"], "angle:2")
            browser.close()
        self.assertEqual(self.errors, [])

    def test_preview(self):
        with sync_playwright() as p:
            browser, page = self.open(p)
            page.click(".nav-item[data-view=menu][data-id=main]", timeout=120000)
            page.locator("#stage").focus()
            page.keyboard.press("Shift+Space")
            status = page.locator("#sim-status")
            status.filter(has_text="main").wait_for(timeout=120000)
            scr = page.locator("#sim-screen")
            # title B from the main menu: angle 1 of 2, its source's picture
            scr.press("4")
            status.filter(has_text="Angle 1 of 2").wait_for(timeout=120000)
            self.assertIn("sample_b.mp4", page.locator("#sim-screen img.base").get_attribute("src"))
            # the Angle key (A, or the remote's ANGLE): the next angle, its picture
            scr.press("a")
            status.filter(has_text="Angle 2 of 2").wait_for(timeout=120000)
            self.assertIn("Angle 2 of 2", page.locator("#sim-screen .sim-osd").inner_text())
            self.assertIn("sample_c.mp4", page.locator("#sim-screen img.base").get_attribute("src"))
            page.click("#sim-angle")
            status.filter(has_text="Angle 1 of 2").wait_for(timeout=120000)
            # and the words that say it, there and back (§485)
            for n in (2, 1):
                page.click("#sim-status .sim-angle-now")
                status.filter(has_text=f"Angle {n} of 2").wait_for(timeout=120000)
            # the menu's CAMERA 2 button picks angle 2 and stays; title B plays it
            scr.press("Insert")
            status.filter(has_text="main").wait_for(timeout=120000)
            scr.press("3")
            page.locator("#sim-log", has_text="Angle 2").wait_for(timeout=120000)
            self.assertIn("main", status.inner_text())
            scr.press("4")
            status.filter(has_text="Angle 2 of 2").wait_for(timeout=120000)
            # a title without angles: the key says there are none
            scr.press("Insert")
            status.filter(has_text="main").wait_for(timeout=120000)
            scr.press("1")
            status.filter(has_text="Sample Title A").wait_for(timeout=120000)
            self.assertEqual(page.locator("#sim-status .sim-angle-now").count(), 0)
            scr.press("a")
            page.locator("#sim-log", has_text="No angles here").wait_for(timeout=120000)
            # the chapter that plays opens in its title, at its start (§485)
            scr.press("n")
            page.locator("#sim-chapter", has_text="2").wait_for(timeout=120000)
            page.click("#sim-chapter")
            page.wait_for_function("S.sel.view === 'title' && S.sel.id === 't1' && S.playhead.t1 === chapterEntries(curTitle())[1].time")
            browser.close()
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
