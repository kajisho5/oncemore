"""Long jobs (DECISIONS §188): a build, transcode or burn can be stopped
(the app's Cancel, Ctrl-C), with its programs and no half-written output
left; the time gone by and an estimate of the time left; a burn's progress
read from the burner's output; the free space checked before a job writes."""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

from oncemore import build, burn, cli, encode, iso, space, tools
from oncemore.errors import Cancelled, OncemoreError
from oncemore.report import Eta, Reporter

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

DEVNULL = open(os.devnull, "w")

# a program that runs long: it writes its process id, then (when given a
# path) a part of a file, and waits
CHILD = ("import os, sys, time\n"
         "open(sys.argv[1], 'w').write(str(os.getpid()))\n"
         "if len(sys.argv) > 2:\n"
         "    f = open(sys.argv[2], 'wb'); f.write(b'half'); f.flush()\n"
         "time.sleep(60)\n")


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # (a zombie not yet reaped counts as gone)
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split()[2] != "Z"
    except OSError:
        return True


def ffmpeg_children():
    """The test ffmpeg programs this process started that still run."""
    out = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat") as f:
                stat = f.read().rsplit(")", 1)[1].split()
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read()
        except OSError:
            continue
        if int(stat[1]) == os.getpid() and stat[0] != "Z" and b"testsrc2=s=1280x720" in cmd:
            out.append(int(pid))
    return out


def wait_for(test, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.05)
    return False


class Child:
    """The long program's command, and its process id once it runs."""

    def __init__(self, folder, out=None):
        self.pidfile = os.path.join(folder, f"pid-{time.monotonic_ns()}")
        self.cmd = [sys.executable, "-c", CHILD, self.pidfile] + ([out] if out else [])

    def read(self):
        try:
            with open(self.pidfile) as f:
                return f.read()
        except OSError:
            return ""

    def pid(self):
        assert wait_for(self.read)
        return int(self.read())


class TestCancelToken(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-jobs-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def cancel_later(self, token, child):
        def go():
            child.pid()
            token.cancel()
        threading.Thread(target=go, daemon=True).start()

    def test_run_is_stopped(self):
        for kw in ({}, {"log": os.path.join(self.dir, "a.log")},
                   {"log": os.path.join(self.dir, "b.log"), "on_output": lambda s: None},
                   {"on_output": lambda s: None}):
            token, child = tools.CancelToken(), Child(self.dir)
            self.cancel_later(token, child)
            t0 = time.monotonic()
            with tools.cancellable(token), self.assertRaises(Cancelled):
                tools.run(child.cmd, **kw)
            self.assertLess(time.monotonic() - t0, 10, kw)
            self.assertTrue(wait_for(lambda: not alive(child.pid())), kw)

    def test_nothing_starts_once_stopped(self):
        token = tools.CancelToken()
        token.cancel()
        child = Child(self.dir)
        with tools.cancellable(token), self.assertRaises(Cancelled):
            tools.run(child.cmd)
        self.assertFalse(os.path.exists(child.pidfile))
        # (outside the job, nothing is stopped)
        tools.run([sys.executable, "-c", "pass"])

    def test_ffmpeg_is_stopped(self):
        if not tools.find("ffmpeg") or not os.path.isdir("/proc"):
            self.skipTest("no ffmpeg")
        token = tools.CancelToken()
        seen = []
        threading.Timer(1.0, token.cancel).start()
        rep = Reporter(json_mode=True, out=DEVNULL)
        with tools.cancellable(token), self.assertRaises(Cancelled):
            encode.run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=s=1280x720:r=25:d=3600",
                               "-c:v", "mpeg2video", "-f", "null", "-"], 3600, os.path.join(self.dir, "logs", "f.log"),
                              on_progress=lambda f: (seen.append(f), rep.progress("encode", f)))
        self.assertTrue(seen)
        self.assertTrue(seen[-1] < 1.0)
        self.assertTrue(wait_for(lambda: not ffmpeg_children()), "ffmpeg still runs")

    def test_carry_takes_the_token_to_workers(self):
        import concurrent.futures
        token = tools.CancelToken()
        token.cancel()
        with tools.cancellable(token), concurrent.futures.ThreadPoolExecutor(2) as pool:
            with self.assertRaises(Cancelled):
                list(pool.map(tools.carry(lambda x: tools.check_cancelled()), [1, 2]))


def fake_project(label="X"):
    return types.SimpleNamespace(disc=types.SimpleNamespace(
        target="DVD5", label=label, name=None, capacity=4_700_000_000))


class ImageBuild:
    """build_iso with its encoding replaced (an encoded title put in the
    cache) and its image written by a program that runs long."""

    def __init__(self, folder):
        self.folder = folder
        self.out = os.path.join(folder, "output")
        self.cache = os.path.join(folder, ".oncemore-cache", "encode")
        os.makedirs(self.out)
        os.makedirs(self.cache)
        self.iso = os.path.join(self.out, "X.iso")
        with open(self.iso, "wb") as f:
            f.write(b"GOOD")                          # (the image made before)
        self.child = None
        self.wrote = []

    def build(self, project, disc_dir, reporter, **kw):
        os.makedirs(os.path.join(disc_dir, "VIDEO_TS"), exist_ok=True)
        with open(os.path.join(self.cache, "t1.mpg"), "wb") as f:
            f.write(b"encoded")                       # (a finished title, cached)
        return {"warnings": []}

    def make_iso(self, disc_dir, out_iso, label, tool, log=None, reporter=None, **kw):
        self.wrote.append(out_iso)
        self.child = Child(self.folder, out_iso)
        tools.run(self.child.cmd, log=log, what="iso")
        raise AssertionError("not stopped")

    def patches(self):
        return [mock.patch.object(build, "build", self.build),
                mock.patch.object(iso, "make_iso", self.make_iso)]

    def check_after(self, test):
        test.assertTrue(wait_for(lambda: not alive(test_pid(self))))
        with open(self.iso, "rb") as f:
            test.assertEqual(f.read(), b"GOOD")       # (the finished image stays)
        test.assertEqual(self.wrote, [build.partial_image(self.iso)])
        test.assertFalse(os.path.exists(self.wrote[0]))           # (the cut-off one is gone)
        test.assertFalse(os.path.exists(os.path.join(self.out, ".X.oncemore-build")))
        test.assertTrue(os.path.isfile(os.path.join(self.cache, "t1.mpg")))   # (cache kept)


def test_pid(b):
    return b.child.pid()


class TestCancelEndpoint(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-jobs-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)

    def finish(self, job, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            code, r = self.s.call(f"/api/jobs/{job}")
            if r["done"]:
                return r
            time.sleep(0.05)
        self.fail("the job did not end")

    def test_cancel_stops_the_image_and_keeps_the_cache(self):
        b = ImageBuild(self.dir)
        for p in b.patches():
            p.start()
            self.addCleanup(p.stop)
        job = self.s.app.start_job(
            "iso", lambda project, rep: build.build_iso(fake_project(), b.iso, rep), project=False)
        assert wait_for(lambda: b.child is not None)
        b.child.pid()
        code, r = self.s.call(f"/api/jobs/{job.id}")
        self.assertIsNone(r["remaining"])
        self.assertGreaterEqual(r["elapsed"], 0)
        self.assertFalse(r["cancelling"])
        t0 = time.monotonic()
        code, r = self.s.call("/api/job/cancel", "POST", {})
        self.assertEqual((code, r), (200, {"job": job.id, "cancelling": True}))
        done = self.finish(job.id)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertFalse(done["ok"])
        self.assertTrue(done["cancelled"])
        err = done["events"][-1]
        self.assertEqual((err["event"], err["message"], err["cancelled"]),
                         ("error", "Stopped", True))
        b.check_after(self)
        # nothing running: nothing to stop
        code, r = self.s.call("/api/job/cancel", "POST", {})
        self.assertEqual(code, 422)
        self.assertIn("nothing is running", r["error"])

    def test_cancelled_burn_says_the_disc_may_be_unusable(self):
        iso_path = os.path.join(self.dir, "x.iso")
        with open(iso_path, "wb") as f:
            f.write(bytes(4096))
        child = Child(self.dir)
        with mock.patch.object(burn, "command", return_value=child.cmd):
            job = self.s.app.start_burn(iso_path)
            child.pid()
            self.assertEqual(self.s.call("/api/job/cancel", "POST", {})[0], 200)
            done = self.finish(job.id)
        self.assertTrue(wait_for(lambda: not alive(child.pid())))
        err = done["events"][-1]
        self.assertTrue(err["cancelled"])
        self.assertEqual(err["problem"], "burn_stopped")
        self.assertIn("the disc may be unusable", err["message"])


class TestCtrlC(unittest.TestCase):
    """Ctrl-C on the command line: the program is stopped and the partial
    output removed (a real SIGINT to this process, as the terminal sends)."""

    def setUp(self):
        if threading.current_thread() is not threading.main_thread():
            self.skipTest("signals reach the main thread only")
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-jobs-cli-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def interrupt_when(self, ready):
        def go():
            if wait_for(ready):
                os.kill(os.getpid(), signal.SIGINT)
        threading.Thread(target=go, daemon=True).start()

    def test_ctrl_c_during_an_image(self):
        b = ImageBuild(self.dir)
        for p in b.patches():
            p.start()
            self.addCleanup(p.stop)
        self.interrupt_when(lambda: b.child is not None and os.path.exists(b.child.pidfile)
                            and os.path.exists(b.wrote[0]))
        with self.assertRaises(KeyboardInterrupt):
            build.build_iso(fake_project(), b.iso, Reporter(json_mode=True,
                                                            out=DEVNULL))
        b.check_after(self)

    def test_ctrl_c_during_a_burn(self):
        iso_path = os.path.join(self.dir, "x.iso")
        with open(iso_path, "wb") as f:
            f.write(bytes(4096))
        child = Child(self.dir)
        self.interrupt_when(lambda: os.path.exists(child.pidfile))
        with mock.patch.object(burn, "command", return_value=child.cmd), \
                mock.patch("sys.stderr", DEVNULL):
            rc = cli.main(["burn", iso_path, "--layer-break", "none"])
        self.assertEqual(rc, 130)
        self.assertTrue(wait_for(lambda: not alive(child.pid())))


class TestEta(unittest.TestCase):
    def test_nothing_until_it_can_be_trusted(self):
        e = Eta()
        e.update(0, 0.0)
        for t, f in ((1, 0.01), (5, 0.03), (10, 0.04)):
            e.update(t, f)
            self.assertIsNone(e.remaining(t), (t, f))
        e.update(12, 0.05)                                 # (5 % done)
        self.assertAlmostEqual(e.remaining(12), 12 * 0.95 / 0.05)
        e2 = Eta()
        e2.update(0, 0.0)
        e2.update(25, 0.02)                                # (20 s gone by)
        self.assertIsNotNone(e2.remaining(25))
        e3 = Eta()
        e3.update(0, 0.0)
        e3.update(30, 0.0)                                 # (no progress at all)
        self.assertIsNone(e3.remaining(30))

    def test_steady_work_is_estimated_right_and_counts_down(self):
        e = Eta()
        e.update(0, 0.0)
        for t in range(10, 1000, 10):                      # (1000 s of work)
            e.update(t, t / 1000)
            if t >= 20:
                self.assertAlmostEqual(e.remaining(t), 1000 - t, delta=1)
                self.assertAlmostEqual(e.remaining(t + 6), 994 - t, delta=1)   # (between)
        e.update(1000, 1.0)
        self.assertEqual(e.remaining(1000), 0)

    def test_a_jump_is_smoothed(self):
        e = Eta()
        e.update(0, 0.0)
        for t in range(10, 210, 10):
            e.update(t, t / 1000)                          # (1000 s of work at first)
        before = e.remaining(200)
        e.update(210, 0.6)                                 # (a sudden leap: 140 s left)
        after = e.remaining(210)
        guess = before - 10
        self.assertLessEqual(abs(after - guess), Eta.MAX_STEP * guess + 1e-6)
        self.assertGreater(after, 500)                     # (not straight to 140)
        # it gets there over the next readings
        for t in range(220, 400, 10):
            e.update(t, 0.6 + (t - 210) / 1000 * 0.6)
        self.assertLess(e.remaining(390), 0.5 * after)

    def test_job_reporter_weights_the_titles(self):
        from oncemore.gui.server import JobReporter
        rep = JobReporter()
        rep.work("encode", {"a": 100.0, "b": 300.0})
        self.assertEqual(rep.events[0], dict(rep.events[0], event="work", step="encode",
                                             items={"a": 100.0, "b": 300.0}))
        rep.eta = Eta()
        for now, ev in ((20, {"event": "progress", "step": "encode", "item": "a", "fraction": 0}),
                        (25, {"event": "progress", "step": "menu", "item": "m", "fraction": 1}),
                        (30, {"event": "progress", "step": "encode", "item": "a",
                              "fraction": 0.5}),
                        (40, {"event": "progress", "step": "encode", "item": "a",
                              "fraction": 1.0})):
            rep._estimate(ev, now)
        self.assertEqual(rep.fractions, {"a": 1.0})
        # a done, b not: a quarter of the work, in 20 s; about 60 s left
        self.assertAlmostEqual(rep.eta.value, 60, delta=1)


class TestBurnProgress(unittest.TestCase):
    def test_parsing(self):
        for text, f in (("PERCENT:12.5\n", 0.125), ("PERCENT:-1.000000\n", None),
                        ("  1234/5678 ( 26.3%) @2.4x, remaining 5:12 RBU 100.0% UBU  99.8%\n",
                         0.263),
                        ("Writing: 45%\r", 0.45), ("100%\n", 1.0), ("Preparing data\n", None),
                        ("speed 250%\n", None), ("", None), ("version 1.2.3%\n", None)):
            self.assertEqual(burn.progress_of(text), f, text)

    def test_burn_reports_the_writer_progress(self):
        d = tempfile.mkdtemp(prefix="oncemore-jobs-burn-")
        self.addCleanup(shutil.rmtree, d, True)
        iso_path = os.path.join(d, "x.iso")
        with open(iso_path, "wb") as f:
            f.write(bytes(4096))
        script = ("import sys, time\n"
                  "for line in ('Preparing\\n', 'PERCENT:10.0\\n', ' 2/4 ( 50.0%) @1x\\r',"
                  " 'PERCENT:90\\n'):\n"
                  "    sys.stdout.write(line); sys.stdout.flush(); time.sleep(0.3)\n")
        rep = mock.Mock()
        log = os.path.join(d, "burn.log")
        with mock.patch.object(burn, "command", return_value=[sys.executable, "-c", script]):
            burn.burn(iso_path, rep, log=log, layer_break=None)
        self.assertEqual([c.args for c in rep.progress.call_args_list],
                         [("burn", 0.1), ("burn", 0.5), ("burn", 0.9)])
        with open(log, encoding="utf-8") as f:
            self.assertIn("PERCENT:90", f.read())          # (all of it in the log)


class TestFreeSpace(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-jobs-space-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def usage(self, free):
        return mock.patch("shutil.disk_usage",
                          return_value=types.SimpleNamespace(total=10**12, used=0, free=free))

    def test_check(self):
        rep = mock.Mock()
        needs = [(os.path.join(self.dir, "output", "new"), 3 * 10**9, "the disc image"),
                 (self.dir, 2 * 10**9, "the encoded titles")]
        with self.usage(4 * 10**9), self.assertRaises(OncemoreError) as cm:
            space.check(needs, rep)
        e = cm.exception
        self.assertIn("5.0 GB", e.message)                 # (needed: both, on the same disk)
        self.assertIn("4.0 GB is free", e.message)
        self.assertEqual((e.details["problem"], e.details["needed"], e.details["free"]),
                         ("no_space", 5 * 10**9, 4 * 10**9))
        with self.usage(5_200_000_000):                    # (under 10 % more: a warning)
            space.check(needs, rep)
        self.assertIn("little free space", rep.warn.call_args[0][0])
        rep.reset_mock()
        with self.usage(6 * 10**9):
            space.check(needs, rep)
        rep.warn.assert_not_called()

    def test_build_refused_before_encoding(self):
        if not (tools.find("ffmpeg") and tools.find("ffprobe")):
            self.skipTest("no ffmpeg")
        s = GuiServer(self.dir)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        with self.usage(1000), mock.patch.object(encode, "encode_title") as enc:
            code, r = s.call("/api/build", "POST", {"kind": "iso"})
            self.assertEqual(code, 200, r)
            for _ in range(600):
                code, j = s.call(f"/api/jobs/{r['job']}")
                if j["done"]:
                    break
                time.sleep(0.1)
        enc.assert_not_called()
        err = j["events"][-1]
        self.assertEqual((err["event"], err["problem"], err["free"]), ("error", "no_space", 1000))
        self.assertIn("not enough free space", err["message"])
        out = os.path.join(self.dir, "output")
        self.assertEqual([n for n in os.listdir(out) if n.endswith(".iso")]
                         if os.path.isdir(out) else [], [])

    def test_upload_refused(self):
        s = GuiServer(self.dir)
        self.addCleanup(s.close)
        with self.usage(10):
            code, r = s.call("/api/upload?name=clip.mp4", "POST", raw=b"x" * 5000)
        self.assertEqual(code, 422, r)
        self.assertEqual(r["problem"], "no_space")
        self.assertEqual((r["needed"], r["free"]), (5000, 10))
        self.assertEqual(os.listdir(os.path.join(self.dir, "media")), [])


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
class TestJobsInTheApp(unittest.TestCase):
    """The Build panel during a job: the time gone by, the estimate, and
    Cancel (asked first) that stops it."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-jobs-app-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def test_cancel_and_estimate(self):
        child = Child(self.dir)

        def work(project, rep):
            # (the program of the job, and 200 s of encoding at this pace)
            proc = tools.popen(child.cmd)
            rep.step("probe", "Checking sources")
            rep.work("encode", {"t1": 60.0})
            rep.step("encode", "Encoding title 't1'", item="t1")
            for k in range(1, 2000):
                rep.progress("encode", k / 2000, item="t1")
                time.sleep(0.1)
            proc.wait()

        with mock.patch.object(Eta, "MIN_SECONDS", 1.0), \
                mock.patch.object(Eta, "MIN_FRACTION", 0.005):
            job = self.s.app.start_job("iso", work, project=False)
            from .test_gui import TestGuiBrowser
            with sync_playwright() as p:
                browser = TestGuiBrowser.launch(self, p)
                page = browser.new_page(viewport={"width": 1400, "height": 900},
                                        locale="en-US")
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                asked = []
                page.on("dialog", lambda d: (asked.append(d.message), d.accept()))
                page.goto(f"{self.s.base}/#token={self.s.app.token}")
                page.click("[data-lt=build]", timeout=120000)
                page.wait_for_selector("#cancel-job")
                page.wait_for_function(
                    "() => document.querySelector('#job-times')?.textContent.includes('min left')",
                    timeout=20000)
                times = page.text_content("#job-times")
                self.assertRegex(times, r"^\d+:\d\d elapsed · about \d+ min left$")
                child.pid()
                page.click("#cancel-job")
                # (Cancel asks in the page, not in the browser's dialog: §293)
                asked.append(page.text_content(".job-ask .job-ask-text"))
                page.click("#job-ask-yes")
                page.wait_for_selector(".result-err h2:has-text('Stopped')", timeout=15000)
                self.assertIn("Titles already encoded are kept", asked[0])
                self.assertIsNone(page.query_selector("#cancel-job"))
                self.assertEqual(errors, [])
                browser.close()
        self.assertTrue(job.cancelled)
        self.assertTrue(wait_for(lambda: not alive(child.pid())))


if __name__ == "__main__":
    unittest.main()


class TestOneBuildOfAnImage(unittest.TestCase):
    """A second build of the same image stops before it removes anything
    the first one is using (DECISIONS §201)."""

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-jobs-lock-"))
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_the_second_build_stops_and_removes_nothing(self):
        b = ImageBuild(self.dir)
        first = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(first.wait)
        self.addCleanup(first.kill)
        work = os.path.join(b.out, ".X.oncemore-build", "disc")
        os.makedirs(work)                             # (the first build's folder)
        with open(os.path.join(b.out, ".X.oncemore-lock"), "w") as f:
            f.write(str(first.pid))
        for p in b.patches():
            p.start()
            self.addCleanup(p.stop)
        for make in (build.build_iso, build.build_bluray_iso):
            with self.assertRaises(OncemoreError) as cm:
                make(fake_project(), b.iso, Reporter(json_mode=True, out=DEVNULL))
            self.assertEqual(cm.exception.code, "image_busy")
            self.assertTrue(os.path.isdir(work))
        self.assertEqual(b.wrote, [])

    def test_a_mark_left_by_a_process_that_is_gone_is_taken_over(self):
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        out = os.path.join(self.dir, "out")
        os.makedirs(out)
        mark = os.path.join(out, ".X.oncemore-lock")
        with open(mark, "w") as f:
            f.write(str(gone.pid))
        seen = []
        with mock.patch.object(build, "_build_iso",
                               lambda *a, **k: seen.append(open(mark).read()) or {"ok": 1}):
            self.assertEqual(build.build_iso(fake_project(), os.path.join(out, "X.iso"),
                                             None), {"ok": 1})
        self.assertEqual(seen, [str(os.getpid())])
        self.assertFalse(os.path.exists(mark))        # (given up when the build ends)
