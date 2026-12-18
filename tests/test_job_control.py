"""Pause / Resume, Lower priority and Encoder threads for a job (DECISIONS
§236): a paused job's programs are stopped and continued, its clock (time
gone by, the estimate of the time left, the programs' time limits) leaves
the pause out, a burn is never paused, lowered priority reaches the job's
programs, and ffmpeg gets the thread limit; the app's buttons and
Preferences."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import encode, settings, tools
from oncemore.errors import Cancelled

from . import test_gui
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

LINUX = sys.platform.startswith("linux")


def state(pid):
    """A process's state letter (Linux: R, S, T for stopped ...)."""
    with open(f"/proc/{pid}/stat") as f:
        return f.read().rsplit(")", 1)[1].split()[0]


def wait_for(fn, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.05)
    raise AssertionError("condition not met in time")


class TestToken(unittest.TestCase):
    def run_in_job(self, tok, cmd, **kw):
        out = {}

        def go():
            try:
                with tools.cancellable(tok):
                    out["p"] = tools.run(cmd, **kw)
            except BaseException as e:   # noqa: BLE001
                out["error"] = e
        th = threading.Thread(target=go, daemon=True)
        th.start()
        return th, out

    @unittest.skipUnless(LINUX, "reads /proc")
    def test_pause_stops_and_resume_continues(self):
        tok = tools.CancelToken()
        th, out = self.run_in_job(tok, [sys.executable, "-c", "import time; time.sleep(1.5)"])
        proc = wait_for(lambda: next(iter(tok._procs), None))
        self.assertTrue(tok.pause())
        self.assertTrue(tok.paused)
        wait_for(lambda: state(proc.pid) == "T")
        start = tok.clock()
        time.sleep(0.5)
        self.assertAlmostEqual(tok.clock(), start, delta=0.05)     # (the clock stands still)
        tok.resume()
        wait_for(lambda: state(proc.pid) != "T")
        th.join(10)
        self.assertNotIn("error", out)

    def test_time_limit_leaves_the_pause_out(self):
        # (a program's time limit counts the job's clock: paused longer than
        # its limit, it is not stopped)
        tok = tools.CancelToken()
        tok.pause()
        th, out = self.run_in_job(tok, [sys.executable, "-c", "import time; time.sleep(0.3)"],
                                  timeout=1.0)
        time.sleep(1.5)          # (paused: it has not even started)
        self.assertNotIn("p", out)
        tok.resume()
        th.join(10)
        self.assertNotIn("error", out)
        # started, then paused for longer than its limit
        tok = tools.CancelToken()
        th, out = self.run_in_job(tok, [sys.executable, "-c", "import time; time.sleep(0.6)"],
                                  timeout=1.5, log=os.path.join(tempfile.mkdtemp(), "x.log"))
        wait_for(lambda: tok._procs)
        tok.pause()
        time.sleep(2.0)
        tok.resume()
        th.join(10)
        self.assertNotIn("error", out)

    def test_cancel_while_paused(self):
        tok = tools.CancelToken()
        th, out = self.run_in_job(tok, [sys.executable, "-c", "import time; time.sleep(30)"])
        wait_for(lambda: tok._procs)
        tok.pause()
        tok.cancel()
        th.join(10)
        self.assertFalse(th.is_alive())
        self.assertIsInstance(out.get("error"), Cancelled)

    def test_a_burn_is_never_paused(self):
        tok = tools.CancelToken()
        with tok.unpausable():
            self.assertFalse(tok.pausable)
            self.assertFalse(tok.pause())
            self.assertFalse(tok.paused)
        self.assertTrue(tok.pause())

    def test_burn_waits_for_a_pause_to_end(self):
        tok = tools.CancelToken()
        tok.pause()
        entered = threading.Event()

        def go():
            with tok.unpausable():
                entered.set()
        threading.Thread(target=go, daemon=True).start()
        self.assertFalse(entered.wait(0.7))
        tok.resume()
        self.assertTrue(entered.wait(5))

    @unittest.skipUnless(hasattr(os, "getpriority"), "no niceness here")
    def test_lower_priority(self):
        tok = tools.CancelToken(low=True)
        th, out = self.run_in_job(tok, [sys.executable, "-c", "import time; time.sleep(1)"])
        proc = wait_for(lambda: next(iter(tok._procs), None))
        self.assertGreaterEqual(os.getpriority(os.PRIO_PROCESS, proc.pid), tools.CancelToken.LOW_NICE)
        th.join(10)
        # turned on during a job: the program running now too
        tok = tools.CancelToken()
        th, out = self.run_in_job(tok, [sys.executable, "-c", "import time; time.sleep(1)"])
        proc = wait_for(lambda: next(iter(tok._procs), None))
        base = os.getpriority(os.PRIO_PROCESS, proc.pid)
        self.assertLess(base, tools.CancelToken.LOW_NICE)
        tok.set_low(True)
        self.assertEqual(os.getpriority(os.PRIO_PROCESS, proc.pid), tools.CancelToken.LOW_NICE)
        th.join(10)
        # a burn keeps its priority
        tok = tools.CancelToken(low=True)
        with tok.unpausable(), tools.cancellable(tok):
            p = tools.popen([sys.executable, "-c", "pass"])
            prio = os.getpriority(os.PRIO_PROCESS, p.pid)
            p.wait()
        self.assertLess(prio, tools.CancelToken.LOW_NICE)


class TestThreads(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-threads-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        patch = mock.patch.dict(os.environ, {"ONCEMORE_CONFIG": self.dir})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("ONCEMORE_THREADS", None)

    def test_args(self):
        args = ["-i", "a.mp4", "-f", "lavfi", "-i", "sine", "-c:v", "libx264", "out.mpg"]
        self.assertEqual(encode.thread_args(args, 0), args)
        self.assertEqual(encode.thread_args(args, 2), [
            "-filter_threads", "2", "-filter_complex_threads", "2",
            "-threads", "2", "-i", "a.mp4", "-f", "lavfi", "-threads", "2", "-i", "sine",
            "-c:v", "libx264", "-threads", "2", "out.mpg"])

    def test_setting(self):
        self.assertEqual(settings.encoder_threads(), 0)
        settings.set_encoder_threads(3)
        self.assertEqual(settings.encoder_threads(), 3)
        with mock.patch.dict(os.environ, {"ONCEMORE_THREADS": "5"}):
            self.assertEqual(settings.encoder_threads(), 5)
        for bad in (-1, 2.5, True, "4"):   # (65 is taken since §316)
            with self.assertRaises(ValueError):
                settings.set_encoder_threads(bad)
        settings.set_encoder_threads(0)
        self.assertNotIn("encoder_threads", settings.load())
        self.assertFalse(settings.low_priority())
        settings.set_low_priority(True)
        self.assertTrue(settings.low_priority())
        settings.set_low_priority(False)
        self.assertNotIn("low_priority", settings.load())

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_run_ffmpeg_takes_the_limit(self):
        log = os.path.join(self.dir, "x.log")
        out = os.path.join(self.dir, "x.wav")
        settings.set_encoder_threads(2)
        encode.run_ffmpeg(["-f", "lavfi", "-i", "sine=duration=0.2", out], 0.2, log)
        with open(log) as f:
            first = f.readline()
        self.assertIn("-threads 2 -i sine=duration=0.2", first)
        self.assertIn(f"-threads 2 {out}", first)
        # none set: the command as before
        settings.set_encoder_threads(0)
        encode.run_ffmpeg(["-f", "lavfi", "-i", "sine=duration=0.2", out], 0.2, log)
        with open(log) as f:
            self.assertNotIn(" -threads ", f.readline())


class TestApi(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-jobctl-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def job(self, kind="transcode"):
        go = threading.Event()

        def work(project, rep):
            rep.step("encode", "encoding", item="t1")
            tools.run([sys.executable, "-c", "import time; time.sleep(30)"])
            return {}
        job = self.s.app.start_job(kind, work, project=kind != "burn_image")
        wait_for(lambda: job.token._procs)
        self.addCleanup(lambda: (job.token.cancel(), job.thread.join(10)))
        return job, go

    def test_pause_and_resume(self):
        job, _ = self.job()
        code, r = self.s.call("/api/job/pause", "POST", {"pause": True})
        self.assertEqual((code, r["paused"]), (200, True), r)
        _, j = self.s.call(f"/api/jobs/{job.id}")
        self.assertTrue(j["paused"])
        self.assertTrue(j["pausable"])
        first = j["elapsed"]
        time.sleep(1.2)
        _, j = self.s.call(f"/api/jobs/{job.id}")
        self.assertAlmostEqual(j["elapsed"], first, delta=0.15)   # (paused: not counted)
        code, r = self.s.call("/api/job/pause", "POST", {"pause": False})
        self.assertEqual((code, r["paused"]), (200, False))
        _, j = self.s.call(f"/api/jobs/{job.id}")
        self.assertFalse(j["paused"])

    def test_burn_refused(self):
        job, _ = self.job("burn_image")
        code, r = self.s.call("/api/job/pause", "POST", {"pause": True})
        self.assertEqual(code, 422, r)
        self.assertEqual(r["code"], "pause_burn")
        self.assertFalse(job.token.paused)
        _, j = self.s.call(f"/api/jobs/{job.id}")
        self.assertFalse(j["pausable"])

    def test_nothing_running(self):
        self.assertEqual(self.s.call("/api/job/pause", "POST", {"pause": True})[0], 422)

    def test_settings(self):
        _, r = self.s.call("/api/settings")
        self.assertEqual((r["encoder_threads"], r["low_priority"]), (0, False))
        job, _ = self.job()
        code, r = self.s.call("/api/settings", "PUT", {"encoder_threads": 4, "low_priority": True})
        self.assertEqual(code, 200, r)
        self.assertEqual((r["encoder_threads"], r["low_priority"]), (4, True))
        self.assertTrue(job.token.low)                 # (the job running too)
        self.assertEqual(self.s.call("/api/settings", "PUT", {"encoder_threads": -1})[0], 400)   # (99 is taken since §316)


@unittest.skipUnless(PLAYWRIGHT, "needs Playwright")
class TestJobControlBrowser(unittest.TestCase):
    launch = test_gui.TestGuiBrowser.launch
    poll = test_gui.TestGuiBrowser.poll

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-jobctl-ui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)

    def test_pause_button_and_preferences(self):
        self.s.call("/api/new", "POST", {"label": "pause", "sample": True})

        def work(project, rep):
            rep.step("encode", "encoding", item="t1")
            tools.run([sys.executable, "-c", "import time; time.sleep(60)"])
            return {"titles": {}}
        job = self.s.app.start_job("transcode", work)
        try:
            with sync_playwright() as p:
                browser = self.launch(p)
                page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("dialog", lambda d: d.accept())
                page.goto(f"{self.s.base}/#token={self.s.app.token}")
                page.locator("#st-pause", has_text="Pause").click(timeout=30000)
                page.locator("#st-pause", has_text="Resume").wait_for(timeout=10000)
                self.assertTrue(job.token.paused)
                page.locator("#st-transcode", has_text="Paused").wait_for(timeout=10000)
                page.click("#st-pause")
                page.locator("#st-pause", has_text="Pause").wait_for(timeout=10000)
                self.assertFalse(job.token.paused)
                # Preferences: the thread limit and lower priority
                page.evaluate("window.oncemoreCommand('preferences')")
                page.locator("#pref-low").wait_for()
                page.fill("#pref-threads", "2")
                with page.expect_response("**/api/settings"):
                    page.locator("#pref-threads").dispatch_event("change")
                with page.expect_response("**/api/settings"):
                    page.locator("#pref-low").click()
                # (the server saves the setting, then lowers the running job:
                # wait for both, not only the saved file)
                self.poll(lambda: settings.encoder_threads() == 2 and settings.low_priority()
                          and job.token.low)
                self.assertTrue(job.token.low)
                self.assertEqual(errors, [])
                browser.close()
        finally:
            job.token.cancel()
            job.thread.join(10)

    def test_burn_says_it_cannot_be_paused(self):
        self.s.call("/api/new", "POST", {"label": "burnhint", "sample": True})
        with sync_playwright() as p:
            browser = self.launch(p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item").first.wait_for(timeout=120000)
            page.evaluate("window.oncemoreCommand('win_build')")
            page.locator("#sidebar #start").wait_for()
            page.check("#sidebar input[name=kind][value=disc]")
            page.locator("#burn-no-pause", has_text="cannot be paused").wait_for(timeout=10000)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
