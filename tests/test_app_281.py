"""Audit issue #253, items 75 and 77 (DECISIONS §281): File > Render >
Slideshows is a job (its progress and Cancel in the status bar, the app free
meanwhile), and a slideshow's Render & play renders through that job and
stops waiting when the title is left."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import slideshow

from .test_gui import MEDIA_TOOLS, GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class SlowRender:
    """slideshow.render that reports progress until it is stopped."""

    def __init__(self):
        self.started = threading.Event()

    def __call__(self, show, disc, out, log, on_progress=None):
        self.started.set()
        for _ in range(600):
            if on_progress:
                on_progress(0.25)      # (a job's Cancel ends it here)
            time.sleep(0.05)
        raise AssertionError("not stopped")


def with_slideshow(s, directory):
    s.call("/api/new", "POST", {"sample": True})
    path = os.path.join(directory, "project.oncemore.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    data["titles"].append({"id": "ss", "name": "Slides", "slideshow": {
        "slides": [{"image": "media/menu_bg.png", "duration": 2},
                   {"image": "media/menu_bg.png", "duration": 2}]}})
    code, r = s.call("/api/project", "PUT", {"project": data})
    assert code == 200, r


class TestSlideshowJob(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-281-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        with_slideshow(self.s, self.dir)

    def finish(self, job):
        for _ in range(1200):
            j = self.s.call(f"/api/jobs/{job}")[1]
            if j["done"]:
                return j
            time.sleep(0.1)
        self.fail("the job did not finish")

    def test_cancel_and_busy(self):
        slow = SlowRender()
        with mock.patch.object(slideshow, "render", slow):
            code, r = self.s.call("/api/slideshows", "POST", {})
            self.assertEqual(code, 200, r)
            self.assertTrue(slow.started.wait(10))
            st = self.s.call("/api/state")[1]
            self.assertEqual([j["kind"] for j in st["jobs"]], ["slideshows"])
            # another job is refused, naming this one
            code, e = self.s.call("/api/slideshows", "POST", {})
            self.assertEqual((code, e.get("code")), (422, "busy_slideshows"), e)
            code, e = self.s.call("/api/transcode", "POST", {})
            self.assertEqual(e.get("code"), "busy_slideshows", e)
            self.assertEqual(self.s.call("/api/job/cancel", "POST", {})[0], 200)
            j = self.finish(r["job"])
        self.assertFalse(j["ok"])
        self.assertTrue(j["cancelled"])
        steps = [e for e in j["events"] if e["event"] == "step"]
        self.assertEqual(steps[0]["item"], "ss")
        self.assertTrue(any(e["event"] == "work" and e["items"] == {"ss": 4.0} for e in j["events"]))
        self.assertTrue(any(e["event"] == "progress" and e.get("item") == "ss" for e in j["events"]))

    def test_refused(self):
        self.assertEqual(self.s.call("/api/slideshows", "POST", {"titles": "ss"})[0], 400)
        code, r = self.s.call("/api/slideshows", "POST", {"titles": ["t1"]})
        j = self.finish(r["job"])
        self.assertFalse(j["ok"])
        self.assertIn("no slideshow title 't1'", j["events"][-1]["message"])

    @unittest.skipUnless(MEDIA_TOOLS, "needs ffmpeg")
    def test_rendered_then_cached(self):
        code, r = self.s.call("/api/slideshows", "POST", {"titles": ["ss"]})
        j = self.finish(r["job"])
        self.assertTrue(j["ok"], j["events"][-3:])
        self.assertEqual(j["events"][-1]["slideshows"], {"ss": "rendered"})
        j = self.finish(self.s.call("/api/slideshows", "POST", {})[1]["job"])
        self.assertEqual(j["events"][-1]["slideshows"], {"ss": "cached"})


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestSlideshowJobInApp(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-281-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        with_slideshow(self.s, self.dir)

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

    # item 75
    def test_render_slideshows_is_a_job(self):
        slow = SlowRender()
        with mock.patch.object(slideshow, "render", slow), sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.evaluate("() => { renderSlideshows(); }")
            # said in the status bar, with its progress and Cancel; no dialog in the way
            page.locator("#st-transcode").filter(has_text="Rendering 1 of 1: Slides").wait_for(timeout=20000)
            page.locator("#st-transcode").filter(has_text="25%").wait_for(timeout=20000)
            self.assertTrue(page.evaluate("document.querySelector('#modal').hidden"))
            self.assertEqual(page.evaluate("window.oncemoreBusy()"), "Rendering slideshows")
            page.click("#st-cancel")
            page.click("#job-ask-yes")        # (Cancel asks in the page, §293)
            page.locator("#st-transcode").wait_for(state="detached", timeout=20000)
            self.assertFalse(self.s.app.busy())
            self.assertIsNone(page.evaluate("window.oncemoreBusy()"))
            self.assertEqual(errors, [])
            browser.close()

    # item 77: Render & play through the job, with its Cancel
    def test_render_and_play_cancel(self):
        slow = SlowRender()
        with mock.patch.object(slideshow, "render", slow), sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=ss]")
            page.click("#ss-play")
            page.locator("#st-cancel").wait_for(timeout=20000)
            page.click("#st-cancel")
            page.click("#job-ask-yes")        # (Cancel asks in the page, §293)
            page.locator("#proxy-msg").filter(has_text="Stopped").wait_for(timeout=20000)
            self.assertFalse(page.is_disabled("#ss-play"))
            self.assertEqual(errors, [])
            browser.close()

    # item 77: the title left while its playback copy is made
    def test_render_and_play_left(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=ss]")
            page.evaluate("""() => { window.proxyCalls = 0; const real = window.api; window.api = async (url, o) => {
                if (url === '/api/slideshows') return { job: 'fake' };
                if (url.startsWith('/api/jobs/fake')) return { done: true, ok: true, events: [], next: 0 };
                if (url === '/api/slideshow') return { path: 'media/menu_bg.png', durations: [] };
                if (url.startsWith('/api/proxy?')) { window.proxyCalls++; return { state: 'running', fraction: 0.1 }; }
                return real(url, o); }; }""")
            page.click("#ss-play")
            page.wait_for_function("() => window.proxyCalls > 0", timeout=20000)
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.wait_for_timeout(700)
            n = page.evaluate("window.proxyCalls")
            page.wait_for_timeout(1500)
            self.assertEqual(page.evaluate("window.proxyCalls"), n)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
