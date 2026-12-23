"""Audit issue #253, items 68-74 (DECISIONS §279): preferences changed just
before the page goes are not lost, a poster-frame drag the system takes back
leaves nothing behind, Shift / Ctrl-click takes a layer out of the selection,
the routing cache keeps a few menus only, Render slideshows waits for the
project to be saved, the scene dialog says when its settings changed and drops
an answer for older settings, and the Burn disc image dialog opened again
while a burn runs keeps its count of copies and says nothing false about the
image."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import burn

from .test_burn_image import make_images
from . import pagekeys
from .test_burn_options import Burner
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class TestBurnRunInState(unittest.TestCase):
    """A burn says how many copies its writer burned before it and how many
    are wanted; /api/state hands that back for the page opened again."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-279-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        make_images(os.path.join(self.dir, "output"))
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.burner = Burner()
        patcher = mock.patch.object(burn, "burn", self.burner)
        patcher.start()
        self.addCleanup(patcher.stop)

    def finish(self, job):
        for _ in range(200):
            if self.s.call(f"/api/jobs/{job}")[1]["done"]:
                return
            time.sleep(0.05)
        self.fail("the burn did not finish")

    def test_copies_and_target_kept(self):
        self.burner.gates = {"/dev/sr1": threading.Event()}
        code, r = self.s.call("/api/burn_image", "POST", {"path": "output/MY_DISC.iso", "device": "/dev/sr1",
                                                          "copies": 2, "target": 5, "wait_blank": True})
        self.assertEqual(code, 200, r)
        st = self.s.call("/api/state")[1]
        self.assertEqual(st["jobs"], [{"id": r["job"], "kind": "burn_image", "device": "/dev/sr1",
                                       "path": os.path.join(self.dir, "output", "MY_DISC.iso"),
                                       "copies": 2, "target": 5}])
        self.burner.gates["/dev/sr1"].set()
        self.finish(r["job"])

    def test_nothing_said_nothing_added(self):
        self.burner.gates = {None: threading.Event()}
        code, r = self.s.call("/api/burn_image", "POST", {"path": "output/MY_DISC.iso"})
        st = self.s.call("/api/state")[1]
        self.assertEqual(st["jobs"], [{"id": r["job"], "kind": "burn_image",
                                       "path": os.path.join(self.dir, "output", "MY_DISC.iso")}])
        self.burner.gates[None].set()
        self.finish(r["job"])

    def test_refused(self):
        for body in ({"copies": -1}, {"copies": "2"}, {"target": 1.5}, {"copies": True}, {"target": 10 ** 7}):
            code, r = self.s.call("/api/burn_image", "POST", dict(body, path="output/MY_DISC.iso"))
            self.assertEqual(code, 400, (body, r))
        self.assertEqual(self.burner.calls, [])


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp279(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-279-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def open(self, p, view, locale="en-US"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def wait(self, page, test, what, n=100):
        for _ in range(n):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    # item 68
    def test_prefs_not_lost(self):
        self.s.call("/api/prefs", "POST", {"theme": "dark"})
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            # the page goes before the preference is sent: it goes as the page does
            page.evaluate("store.set('theme', 'light')")
            page.goto("about:blank")
            self.wait(page, lambda: self.s.call("/api/prefs")[1].get("theme") == "light",
                      "not sent as the page went")
            # one the server did not take: the browser's stays, and is sent at the next start
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
            page.evaluate("""() => { const real = window.api; window.api = async (url, o) => {
                if (url === '/api/prefs' && o && o.method === 'POST') throw new Error('no'); return real(url, o); }; }""")
            page.evaluate("store.set('theme', 'dark')")
            page.wait_for_timeout(600)
            self.assertEqual(self.s.call("/api/prefs")[1]["theme"], "light")
            # (the answer to one sent before does not count for this one, however late it comes)
            page.evaluate("prefTaken({ theme: 'light' })")
            self.assertEqual(page.evaluate("prefUnsent()"), ["theme"])
            page.evaluate("window.removeEventListener('pagehide', prefFlush)")
            page.reload()
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
            self.assertEqual(page.evaluate("store.get('theme')"), "dark")
            self.wait(page, lambda: self.s.call("/api/prefs")[1].get("theme") == "dark",
                      "not sent at the next start")
            self.assertEqual(errors, [])
            browser.close()

    # item 69
    def test_poster_drag_taken_back(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            mk = page.locator("#p-timeline .tl-chapter[data-tlch='1']")
            mk.wait_for(timeout=60000)
            b = mk.bounding_box()
            page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            mod = pagekeys.mod(page)
            page.keyboard.down(mod)
            page.keyboard.down("Alt")
            page.mouse.down()
            page.mouse.move(b["x"] + 40, b["y"] + b["height"] / 2, steps=4)
            self.assertEqual(page.locator(".tl-poster-drag").count(), 1)
            page.evaluate("""() => document.querySelector("#p-timeline .tl-chapter[data-tlch='1']")
                .dispatchEvent(new PointerEvent('pointercancel', {pointerId: 1, bubbles: true}))""")
            self.assertEqual(page.locator(".tl-poster-drag").count(), 0)
            page.mouse.up()
            page.keyboard.up("Alt")
            page.keyboard.up(mod)
            page.wait_for_timeout(1000)
            ch = self.project()["titles"][0]["chapters"][1]
            self.assertFalse(isinstance(ch, dict) and ch.get("poster") is not None, ch)
            self.assertEqual(errors, [])
            browser.close()

    # item 70
    def test_layer_row_modifier_click_takes_out(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            rows = page.locator("#layers .layer-row[data-lk=button]")
            rows.nth(2).wait_for(timeout=60000)
            sels = lambda: sorted(x["i"] for x in page.evaluate("S.sels"))
            mod = pagekeys.mod(page)
            rows.nth(0).click()
            rows.nth(1).click(modifiers=["Shift"])
            rows.nth(2).click(modifiers=[mod])
            self.assertEqual(sels(), [0, 1, 2])
            rows.nth(1).click(modifiers=["Shift"])
            self.assertEqual(sels(), [0, 2])
            page.locator("#layers .layer-row.selected[data-li='1']").wait_for(state="detached")
            rows.nth(0).click(modifiers=[mod])
            rows.nth(2).click(modifiers=[mod])
            self.assertEqual(sels(), [])
            self.assertIsNone(page.evaluate("S.element"))
            self.assertEqual(errors, [])
            browser.close()

    # item 71
    def test_routing_cache_bounded(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            page.locator(".stage .el.button").first.wait_for(timeout=60000)
            page.evaluate("""async () => {
                for (let i = 0; i < 14; i++) {
                  commit((p) => { p.menus[0].buttons[0].x = 100 + i; }); renderMain();
                  await new Promise((r) => setTimeout(r, 800));
                }
                await new Promise((r) => setTimeout(r, 1500)); }""")
            n = page.evaluate("Object.keys(S.routing).length")
            self.assertGreater(n, 0)
            self.assertLessEqual(n, 8)
            # the menu as it is now is among them
            self.assertTrue(page.evaluate(
                "Object.keys(S.routing).some((k) => JSON.parse(k)[0].buttons[0].x === 113)"))
            self.assertEqual(errors, [])
            browser.close()

    # item 72
    def test_render_slideshows_waits_for_the_save(self):
        data = self.project()
        data["titles"].append({"id": "ss", "name": "Slides", "slideshow": {"slides": [{"image": "media/menu_bg.png"}]}})
        self.assertEqual(self.s.call("/api/project", "PUT", {"project": data})[0], 200)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            said = []
            page.on("dialog", lambda d: (said.append(d.message), d.accept()))
            page.evaluate("""() => { window.slideCalls = 0; const real = window.api; window.api = async (url, o) => {
                if (url === '/api/project' && o && o.method === 'PUT') throw new Error('the disk is full');
                if (url === '/api/slideshow' || url === '/api/slideshows') { window.slideCalls++; return {}; }
                return real(url, o); }; }""")
            page.evaluate("commit((p) => { p.disc.label = 'CHANGED'; })")
            page.evaluate("renderSlideshows()")
            self.wait(page, lambda: said, "nothing said")
            page.wait_for_timeout(300)
            self.assertIn("the disk is full", said[0])
            self.assertEqual(page.evaluate("window.slideCalls"), 0)
            self.assertFalse(page.evaluate("S.rendering || S.transcoding"))
            self.assertEqual(errors, [])
            browser.close()

    # item 73
    def test_scene_dialog_settings_changed(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.locator("#p-timeline .tl-chapter[data-tlch='1']").wait_for(timeout=60000)
            page.evaluate("""() => { const real = window.api; window.api = async (url, o) =>
                url === '/api/scenes' ? new Promise((r) => setTimeout(() => r({times: [3, 5]}), 700)) : real(url, o); }""")
            page.evaluate("chaptersAtScenes()")
            # a change while it looks: what comes back is for the old settings
            page.click("#sc-find")
            page.fill("#sc-gap", "20")
            page.locator("#sc-gap").dispatch_event("change")
            page.wait_for_timeout(1200)
            self.assertTrue(page.is_disabled("#sc-ok"))
            self.assertIn("changed", page.inner_text("#sc-preview"))
            # found, then a setting changed: said, not just the hint again
            page.click("#sc-find")
            page.locator("#sc-preview", has_text="2 scene changes found").wait_for()
            self.assertFalse(page.is_disabled("#sc-ok"))
            page.select_option("#sc-level", "high")
            self.assertTrue(page.is_disabled("#sc-ok"))
            self.assertEqual(page.inner_text("#sc-preview"),
                             "The settings changed: press Find again.")
            self.assertEqual(errors, [])
            browser.close()


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestBurnReconnect(unittest.TestCase):
    """item 74: the Burn disc image dialog opened again (the page reloaded)
    while a burn runs."""

    wait = TestApp279.wait

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-279-bi-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        make_images(os.path.join(self.dir, "output"))
        self.burner = Burner()
        patcher = mock.patch.object(burn, "burn", self.burner)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_copies_kept_and_no_made_up_size(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors, said = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("dialog", lambda d: (said.append(d.message), d.accept()))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
            page.evaluate("burnImageRun({path: %s, bytes: 2048, kind: 'dvd'})"
                          % json.dumps(os.path.join(self.dir, "output", "MY_DISC.iso")))
            page.fill("#bi-device", "/dev/sr1")
            page.click("#bi-go")
            page.locator("#bi-state", has_text="1 copy burned").wait_for()
            page.click("#bi-go")
            page.locator("#bi-state", has_text="2 copies burned").wait_for()
            # the third, Burn the next copy by itself, up to 2 more: reloaded while it burns
            self.burner.gates = {"/dev/sr1": threading.Event()}
            page.check("#bi-auto")
            for typed, counts in (("-5", "1"), ("2", "2")):
                page.fill("#bi-copies", typed)
                page.locator("#bi-copies").dispatch_event("change")
                self.assertEqual(page.input_value("#bi-copies"), counts)        # (the number that counts is the one shown; §515)
            page.click("#bi-go")
            self.wait(page, lambda: self.s.call("/api/state")[1]["jobs"], "the third not started")
            page.reload()
            page.locator("#bi-path", has_text="MY_DISC.iso").wait_for(timeout=120000)
            self.assertIn("DVD-Video", page.inner_text("#bi-kind"))
            # (its dialog is drawn anew every moment, and Cancel keeps the focus; §515)
            page.evaluate("() => { const b = $('#cancel-job'); b.focus(); b.first = true; }")
            page.wait_for_function("() => $('#cancel-job') && !$('#cancel-job').first")
            self.assertEqual(page.evaluate("document.activeElement.id"), "cancel-job")
            self.burner.gates["/dev/sr1"].set()
            # the count goes on from 2, and the copy after it starts by itself
            page.locator("#bi-state", has_text="4 copies burned").wait_for(timeout=30000)
            self.assertEqual(len(self.burner.calls), 4)
            self.assertEqual(self.burner.calls[-1].get("wait_blank"), burn.WAIT_BLANK)
            # an image that cannot be read when the page comes back: no size made up
            self.burner.gates = {"/dev/sr1": threading.Event()}
            page.uncheck("#bi-auto")
            page.click("#bi-go")
            page.evaluate("""() => { const real = window.api; window.api = async (url, o) =>
                url.startsWith('/api/disc_image') ? Promise.reject(new Error('gone')) : real(url, o); }""")
            self.wait(page, lambda: self.s.call("/api/state")[1]["jobs"], "the fifth not started")
            st = self.s.call("/api/state")[1]
            page.keyboard.press("Escape")
            page.evaluate("(j) => { S.burnImage = null; S.runningJobs = j; resumeJob(j[0]); }", st["jobs"])
            page.locator("#bi-path", has_text="MY_DISC.iso").wait_for()
            self.assertEqual(page.inner_text("#bi-kind"), "Disc image")
            self.burner.gates["/dev/sr1"].set()
            page.locator("#bi-state", has_text="5 copies burned").wait_for(timeout=30000)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
