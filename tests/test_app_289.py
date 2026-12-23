"""Audit issue #253, items 78, 81, 86 and 88 (DECISIONS §289): the scene
dialog's Find can be stopped, the player's Restart is not behind the keys
waiting and a slow key says so, the exact preview says how long it has taken
and can be stopped, and the check's dialog can be cancelled. What the server
was doing for them stops too (POST /api/stop with the request's stop_id)."""

import os
import shutil
import stat
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import encode, scenes, tools
from oncemore.errors import Cancelled
from oncemore.menu import MenuBuilder

from .test_audit_263 import STUB
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


def sleeper(directory):
    """A program that takes ffmpeg's place and never ends by itself."""
    path = os.path.join(directory, "ffmpeg-sleeps")
    with open(path, "w") as f:
        f.write(f"#!{sys.executable}\nimport time\ntime.sleep(60)\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


class TestServerStops(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-289-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def stopped(self, path, body, started):
        """Ask `path` with a stop_id in a thread, stop it once `started`, and
        return its answer and the seconds the stop took."""
        got = {}
        th = threading.Thread(target=lambda: got.update(r=self.s.call(
            path, "POST", dict(body, stop_id="x1"))))
        th.start()
        self.assertTrue(started.wait(30))
        t0 = time.monotonic()
        code, r = self.s.call("/api/stop", "POST", {"stop_id": "x1"})
        self.assertEqual((code, r), (200, {"cancelled": True}))
        th.join(30)
        self.assertFalse(th.is_alive())
        self.assertEqual(self.s.app.plans, {})
        return got["r"], time.monotonic() - t0

    def test_detect_is_cancellable(self):
        fake = sleeper(self.dir)
        token = tools.CancelToken()
        threading.Timer(0.5, token.cancel).start()
        t0 = time.monotonic()
        with mock.patch.object(tools, "find", lambda name: fake), \
                mock.patch.object(tools, "require", lambda *a, **k: None), \
                tools.cancellable(token), self.assertRaises(Cancelled):
            scenes.detect(os.path.join(self.dir, "media", "sample_a.mp4"))
        self.assertLess(time.monotonic() - t0, 10)

    def test_scenes_stopped(self):
        fake, started = sleeper(self.dir), threading.Event()
        real_popen = tools.popen

        def popen(cmd, **kw):
            p = real_popen(cmd, **kw)
            started.set()
            return p
        with mock.patch.object(tools, "find", lambda name: fake), \
                mock.patch.object(tools, "require", lambda *a, **k: None), \
                mock.patch.object(tools, "popen", popen):
            (code, r), took = self.stopped("/api/scenes", {"path": "media/sample_a.mp4"}, started)
        self.assertEqual(code, 422, r)
        self.assertLess(took, 10)

    def test_preview_stopped(self):
        started = threading.Event()

        def slow(*a, **k):
            started.set()
            tools.run(SLEEP)
            raise AssertionError("not stopped")
        with mock.patch.object(MenuBuilder, "preview", slow):
            (code, r), took = self.stopped("/api/preview", {"menu": "main"}, started)
        self.assertEqual(code, 422, r)
        self.assertLess(took, 10)

    def test_check_stopped(self):
        started, read = threading.Event(), []
        real = encode.probe

        def probe(path):
            read.append(path)
            started.set()
            time.sleep(1.5)
            return real(path)
        with mock.patch.object(encode, "probe", probe):
            (code, r), _ = self.stopped("/api/validate", {}, started)
        self.assertEqual(code, 422, r)
        self.assertEqual(len(read), 1)             # (the second recording not read)

    def test_stop_before_the_request(self):
        """Cancel pressed at once: the stop reaches the server before the
        request it stops (each is answered on its own thread). It is kept a
        while, and the request starts stopped: no program run (§385).
        Before, it found nothing and the request ran to its end."""
        ran = []
        with mock.patch.object(tools, "popen", lambda cmd, **kw: ran.append(cmd)):
            self.assertEqual(self.s.call("/api/stop", "POST", {"stop_id": "early"}),
                             (200, {"cancelled": False}))
            code, r = self.s.call("/api/scenes", "POST", {"path": "media/sample_a.mp4", "stop_id": "early"})
            self.assertEqual(code, 422, r)
            self.assertEqual(ran, [])
            self.assertEqual(self.s.app.plans, {})
            self.assertEqual(self.s.app.early_stops, {})
            # (kept once: the same stop_id asked again is not stopped by it)
            with mock.patch.object(scenes, "detect", lambda *a, **k: [1.0]):
                self.assertEqual(self.s.call("/api/scenes", "POST", {"path": "media/sample_a.mp4", "stop_id": "early"}),
                                 (200, {"times": [1.0]}))
        # (the check too: stopped before the project is read)
        self.s.call("/api/stop", "POST", {"stop_id": "early2"})
        with mock.patch("oncemore.gui.server.build_project", side_effect=AssertionError("read")):
            code, r = self.s.call("/api/validate", "POST", {"stop_id": "early2"})
        self.assertEqual(code, 422, r)
        # (an old one is let go)
        self.s.call("/api/stop", "POST", {"stop_id": "old"})
        self.s.app.early_stops["old"] -= 120
        self.s.call("/api/stop", "POST", {"stop_id": "new"})
        self.assertEqual(set(self.s.app.early_stops), {"new"})

    def test_nothing_to_stop(self):
        self.assertEqual(self.s.call("/api/stop", "POST", {"stop_id": "none"}),
                         (200, {"cancelled": False}))
        self.assertEqual(self.s.call("/api/stop", "POST", {}), (200, {"cancelled": False}))


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
class TestApp289(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-289-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def open(self, p):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
        # (every /api/stop asked, with its stop_id)
        page.evaluate("""() => { window.__stops = []; const real = window.api; window.api = (path, o) => {
            if (path === '/api/stop') window.__stops.push(o.body.stop_id); return real(path, o); }; }""")
        return browser, page, errors

    def stub(self, page, stubs):
        page.evaluate(STUB, stubs)

    # item 78
    def test_scene_find_stops(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.locator("#scrub").wait_for()
            self.stub(page, {"/api/scenes": {"delay": 1500, "answer": {"times": [3]}}})
            page.evaluate("""() => { const real = window.api; window.api = (path, o) => {
                if (path === '/api/scenes') window.__asked = o.body.stop_id; return real(path, o); }; }""")
            page.evaluate("chaptersAtScenes()")
            page.click("#sc-find")
            self.assertEqual(page.inner_text("#sc-find"), "Stop")
            asked = page.evaluate("window.__asked")
            self.assertTrue(asked)
            page.click("#sc-find")
            self.assertEqual(page.evaluate("window.__stops"), [asked])
            self.assertEqual(page.inner_text("#sc-find"), "Find")
            self.assertIn("Stopped", page.inner_text("#sc-preview"))
            page.wait_for_timeout(1800)                # (its answer is dropped)
            self.assertTrue(page.is_disabled("#sc-ok"))
            # the dialog closed while it looks: stopped too
            page.click("#sc-find")
            asked = page.evaluate("window.__asked")
            page.keyboard.press("Escape")
            self.assertEqual(page.evaluate("window.__stops")[-1], asked)
            self.assertEqual(errors, [])
            browser.close()

    # item 81
    def test_player_key_busy_and_restart_first(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("() => select('sim')")
            page.locator("#sim-restart").wait_for()
            page.wait_for_function("() => S.sim && !document.querySelector('#sim-busy')", timeout=60000)
            page.evaluate("""() => { window.__sim = []; const real = window.api; window.api = (path, o) => {
                if (path !== '/api/sim') return real(path, o);
                window.__sim.push(o.body.key || 'insert');
                return (o.body.key ? new Promise((r) => { window.__answer = r; }) : Promise.resolve()).then(() => real(path, o)); }; }""")
            page.click("#remote [data-key='down']")
            page.locator("#sim-busy", has_text="Pressing").wait_for()
            # three more keys wait behind it; Restart does not
            for k in ("down", "up", "down"):
                page.click(f"#remote [data-key='{k}']")
            page.click("#sim-restart")
            page.wait_for_function("() => window.__sim.includes('insert')")
            self.assertEqual(page.evaluate("window.__sim"), ["down", "insert"])
            page.evaluate("window.__answer()")             # (the first key's answer comes only now, however long the clicks took)
            page.wait_for_timeout(2000)
            self.assertEqual(page.evaluate("window.__sim"), ["down", "insert"])
            self.assertEqual(page.evaluate("S.sim.state.domain"), "menu")
            self.assertEqual(page.locator("#sim-busy").count(), 0)
            self.assertEqual(errors, [])
            browser.close()

    # item 86
    def test_exact_preview_says_and_stops(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("() => select('menu', 'main')")
            page.locator("#stage").wait_for()
            self.stub(page, {"/api/preview": {"delay": 2500, "answer": {"image": "data:,"}}})
            page.click("#exact")
            page.locator("#exact", has_text="Stop rendering (1 s)").wait_for(timeout=2000)
            page.click("#exact")
            self.assertEqual(page.inner_text("#exact"), "Show as on the disc")   # (§328)
            self.assertEqual(len(page.evaluate("window.__stops")), 1)
            page.wait_for_timeout(2000)
            self.assertIsNone(page.evaluate("S.preview"))
            self.assertEqual(page.locator(".stage img.exact").count(), 0)
            # going to another view stops it as well
            page.click("#exact")
            page.evaluate("() => select('title', 't1')")
            page.wait_for_function("() => window.__stops.length >= 2")
            page.wait_for_timeout(800)
            self.assertEqual(len(page.evaluate("window.__stops")), 2)
            self.assertEqual(errors, [])
            browser.close()

    # item 88
    def test_check_can_be_cancelled(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            self.stub(page, {"/api/validate": {"delay": 1200, "answer": {"summary": {}}}})
            page.evaluate("() => { runCheck(); }")
            page.locator("#check-cancel").wait_for()
            page.click("#check-cancel")
            self.assertTrue(page.locator("#modal").is_hidden())
            self.assertEqual(len(page.evaluate("window.__stops")), 1)
            page.wait_for_timeout(1500)               # (its answer opens nothing)
            self.assertTrue(page.locator("#modal").is_hidden())
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
