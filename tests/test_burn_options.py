"""Burning options from audit #253 section 1 (DECISIONS §230-§233): the
read-back hdiutil does said to the person, a test write, several writers at
once, a start at a time of day and the copies after the first started by
themselves. There is no disc writer in CI: the burner (tools.run, or
burn.burn) is replaced."""

import builtins
import datetime
import io
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import burn, cli, later, tools
from oncemore.errors import Cancelled, OncemoreError, ToolFailedError

from .test_burn_image import make_images
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class Burner:
    """Stands in for burn.burn and takes its new options: records each
    call, says the step, can wait, fail, or say it was checked."""

    def __init__(self):
        self.calls = []
        self.lock = threading.Lock()
        self.error = None
        self.gates = {}           # device -> Event to wait for
        self.verified = False

    def __call__(self, iso, rep, device=None, log=None, layer_break="auto", **kw):
        with self.lock:
            self.calls.append(dict({"iso": iso, "device": device, "log": log}, **kw))
        rep.step("burn", "Burning the disc")
        gate = self.gates.get(device)
        if gate is not None:
            for _ in range(200):
                if gate.wait(0.05):
                    break
                rep.progress("burn", 0.5)      # (a stopped job ends here)
        if self.error:
            raise self.error
        out = {"burned": iso, "device": device, "burn_layer_break": None}
        if kw.get("test"):
            out["test"] = True
        elif self.verified:
            out["verified"] = True
        return out


class Base(unittest.TestCase):
    def setUp(self):
        tools.reset_cache()
        self.addCleanup(tools.reset_cache)
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-bo-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        make_images(self.tmp)
        self.dvd = os.path.join(self.tmp, "MY_DISC.iso")
        self.rep = mock.Mock()

    def mac(self):
        return (mock.patch.object(tools, "is_macos", return_value=True),
                mock.patch.object(tools, "find", return_value="/usr/bin/hdiutil"))


# -- §230: the read-back hdiutil does, said ---------------------------------------
class TestReadBack(Base):
    def test_a_mac_burn_says_it_was_read_back(self):
        a, b = self.mac()
        with a, b, mock.patch.object(tools, "run") as run:
            res = burn.burn(self.dvd, self.rep, layer_break=None)
        self.assertNotIn("-noverifyburn", run.call_args[0][0])
        self.assertTrue(res["verified"])
        # growisofs does not check: nothing is said
        with mock.patch.object(tools, "is_macos", return_value=False), \
                mock.patch.object(tools, "find", return_value="/usr/bin/growisofs"), \
                mock.patch.object(tools, "run"):
            res = burn.burn(self.dvd, self.rep, device="/dev/sr0", layer_break=None)
        self.assertNotIn("verified", res)
        self.assertTrue(burn.verifies(["/usr/bin/hdiutil", "burn", "x.iso"]))
        self.assertFalse(burn.verifies(["/usr/bin/hdiutil", "burn", "x.iso", "-noverifyburn"]))

    def test_the_command_line_says_it(self):
        out = io.StringIO()
        with mock.patch.object(burn, "burn", return_value={"burned": self.dvd, "verified": True}), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(cli.main(["burn", self.dvd]), 0)
        self.assertIn("read the whole disc back and it matches the image", out.getvalue())

    def test_documented(self):
        for text in (read("README.md"), read("oncemore", "gui", "static", "manual-en.md")):
            self.assertIn("-noverifyburn", text)
        self.assertIn("読み返し", read("README.ja.md"))
        self.assertIn("読み返し", read("oncemore", "gui", "static", "manual-ja.md"))


# -- §231: a test write ---------------------------------------------------------------
class TestTestWrite(Base):
    def test_command(self):
        a, b = self.mac()
        with a, b:
            self.assertEqual(burn.command("/d/x.iso", "D", test=True),
                             ["/usr/bin/hdiutil", "burn", "/d/x.iso", "-forceclose", "-testburn",
                              "-noverifyburn", "-device", "D"])
            # (without it: as before)
            self.assertEqual(burn.command("/d/x.iso"),
                             ["/usr/bin/hdiutil", "burn", "/d/x.iso", "-forceclose"])
        with mock.patch.object(tools, "is_macos", return_value=False), \
                self.assertRaises(OncemoreError) as cm:
            burn.command("/d/x.iso", "/dev/sr0", test=True)
        self.assertEqual(cm.exception.code, "burn_test_mac")

    def test_burn_and_command_line(self):
        a, b = self.mac()
        with a, b, mock.patch.object(tools, "run") as run:
            res = burn.burn(self.dvd, self.rep, layer_break=None, test=True)
        self.assertIn("-testburn", run.call_args[0][0])
        self.assertEqual((res.get("test"), res.get("verified")), (True, None))
        burner, out = Burner(), io.StringIO()
        with mock.patch.object(burn, "burn", burner), mock.patch("sys.stdout", out), \
                mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(cli.main(["burn", self.dvd, "--test"]), 0)
            self.assertNotEqual(cli.main(["burn", self.dvd, "--test", "--copies", "2"]), 0)
        self.assertEqual([c.get("test") for c in burner.calls], [True])
        self.assertIn("nothing was written", out.getvalue())


# -- §232: several writers at once ---------------------------------------------------
class TestSeveralWriters(Base):
    def test_burn_many_runs_them_together(self):
        barrier = threading.Barrier(2, timeout=5)
        seen = []

        def one(iso, rep, device=None, log=None, item=None, **kw):
            barrier.wait()                    # (both running at once, or this fails)
            seen.append((device, item, log))
            if device == "B":
                raise ToolFailedError("burning the disc failed", hint="h",
                                      details={"problem": "no_blank"})
            return {"burned": iso, "device": device, "verified": True}
        with mock.patch.object(burn, "burn", one):
            with self.assertRaises(OncemoreError) as cm:
                burn.burn_many(self.dvd, self.rep, ["A", "B"], log="/o/burn.log")
            self.assertIn("1 of 2 writers: B: burning the disc failed", cm.exception.message)
            self.assertEqual([(w["device"], w["ok"]) for w in cm.exception.details["writers"]],
                             [("A", True), ("B", False)])
            self.assertEqual(sorted(seen), [("A", "A", "/o/burn-1.log"), ("B", "B", "/o/burn-2.log")])
            barrier.reset()
            seen.clear()
            res = burn.burn_many(self.dvd, self.rep, ["A", "C"])
            self.assertTrue(res["verified"])
            with self.assertRaises(OncemoreError):
                burn.burn_many(self.dvd, self.rep, ["A", "A"])

    def test_command_line(self):
        with mock.patch.object(burn, "burn_many", return_value={"burned": self.dvd, "writers": []}) \
                as many, mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(cli.main(["burn", self.dvd, "--device", "A", "--device", "B"]), 0)
        self.assertEqual(many.call_args[0][2], ["A", "B"])


class ApiBase(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-bo-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        make_images(os.path.join(self.dir, "output"))
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.burner = Burner()
        p = mock.patch.object(burn, "burn", self.burner)
        p.start()
        self.addCleanup(p.stop)

    def burn_image(self, **body):
        return self.s.call("/api/burn_image", "POST", dict(body, path="output/MY_DISC.iso"))

    def finish(self, job):
        for _ in range(200):
            r = self.s.call(f"/api/jobs/{job}")[1]
            if r["done"]:
                return r
            time.sleep(0.05)
        self.fail("the job did not finish")


class TestSeveralWritersApi(ApiBase):
    def test_two_writers_each_its_own_job(self):
        self.burner.gates = {"/dev/sr1": threading.Event(), "/dev/sr2": threading.Event()}
        code, a = self.burn_image(device="/dev/sr1")
        self.assertEqual(code, 200, a)
        code, b = self.burn_image(device="/dev/sr2")
        self.assertEqual(code, 200, b)
        # the same writer again, a writer not named, a build: refused
        self.assertEqual(self.burn_image(device="/dev/sr1")[0], 422)
        self.assertEqual(self.burn_image()[0], 422)
        self.assertEqual(self.s.call("/api/build", "POST", {"kind": "iso"})[0], 422)
        st = self.s.call("/api/state")[1]
        self.assertEqual([(j["id"], j["device"]) for j in st["jobs"]],
                         [(a["job"], "/dev/sr1"), (b["job"], "/dev/sr2")])
        # one stopped, the other goes on
        code, r = self.s.call("/api/job/cancel", "POST", {"job": b["job"]})
        self.assertEqual((code, r["job"]), (200, b["job"]))
        done = self.finish(b["job"])
        self.assertTrue(done["cancelled"])
        self.assertFalse(self.s.call(f"/api/jobs/{a['job']}")[1]["done"])
        self.burner.gates["/dev/sr1"].set()
        self.assertTrue(self.finish(a["job"])["ok"])
        self.assertEqual([os.path.basename(c["log"]) for c in self.burner.calls],
                         ["burn-dev_sr1.log", "burn-dev_sr2.log"])

    def test_one_writer_as_before(self):
        code, r = self.burn_image()
        self.finish(r["job"])
        # (no new option passed when none is asked: burn.burn is called as before)
        self.assertEqual(self.burner.calls[-1], {"iso": os.path.join(self.dir, "output", "MY_DISC.iso"),
                                                 "device": None,
                                                 "log": os.path.join(self.dir, "output", "burn.log")})
        code, r = self.burn_image(test=True, wait_blank=True)
        self.finish(r["job"])
        self.assertEqual((self.burner.calls[-1]["test"], self.burner.calls[-1]["wait_blank"]),
                         (True, burn.WAIT_BLANK))


# -- §233: a start at a time, the next copy by itself --------------------------------------
class TestLater(unittest.TestCase):
    def test_parse_at(self):
        now = datetime.datetime(2026, 12, 17, 21, 0, 30)
        self.assertEqual(later.parse_at("22:30", now), datetime.datetime(2026, 12, 17, 22, 30))
        self.assertEqual(later.parse_at("7:05", now), datetime.datetime(2026, 12, 18, 7, 5))
        self.assertEqual(later.parse_at("21:00", now), datetime.datetime(2026, 12, 18, 21, 0))
        self.assertIsNone(later.parse_at("", now))
        for bad in ("24:00", "9", "9:7", "noon"):
            with self.assertRaises(OncemoreError) as cm:
                later.parse_at(bad, now)
            self.assertEqual(cm.exception.code, "start_at")

    def test_wait_until_and_cancel(self):
        clock = [1000.0]
        rep = mock.Mock()
        later.wait_until(datetime.datetime.fromtimestamp(1010), rep, clock=lambda: clock[0],
                         sleep=lambda s: clock.__setitem__(0, clock[0] + s))
        self.assertGreaterEqual(clock[0], 1010)
        rep.step.assert_called_once()
        self.assertEqual(rep.step.call_args[0][0], "wait")
        token = tools.CancelToken()
        token.cancel()
        with tools.cancellable(token), self.assertRaises(Cancelled):
            later.pause(60, sleep=lambda s: None)


class TestNextCopyByItself(Base):
    def run_fails(self, n):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            if len(calls) <= n:
                raise ToolFailedError("failed", details={"output": "no media in the drive"})
        return run, calls

    def test_waits_for_a_blank_disc(self):
        run, calls = self.run_fails(3)
        a, b = self.mac()
        with a, b, mock.patch.object(tools, "run", run), \
                mock.patch.object(later, "pause") as pause:
            res = burn.burn(self.dvd, self.rep, layer_break=None, wait_blank=600)
        self.assertEqual(len(calls), 4)
        self.assertEqual(pause.call_count, 3)
        self.assertEqual(res["burned"], self.dvd)
        steps = [c[0][0] for c in self.rep.step.call_args_list]
        self.assertEqual(steps, ["burn", "wait_disc"])
        # without it: the first failure is said, as before
        run, calls = self.run_fails(1)
        with a, b, mock.patch.object(tools, "run", run), self.assertRaises(ToolFailedError):
            burn.burn(self.dvd, self.rep, layer_break=None)
        self.assertEqual(len(calls), 1)

    def test_command_line_auto(self):
        burner = Burner()
        with mock.patch.object(burn, "burn", burner), mock.patch("sys.stdin.isatty", return_value=False), \
                mock.patch.object(builtins, "input", side_effect=AssertionError("asked")), \
                mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(cli.main(["burn", self.dvd, "--copies", "3", "--auto"]), 0)
            self.assertNotEqual(cli.main(["burn", self.dvd, "--auto"]), 0)
            self.assertNotEqual(cli.main(["burn", self.dvd, "--at", "25:00"]), 0)
        self.assertEqual([c.get("wait_blank") for c in burner.calls], [None, burn.WAIT_BLANK,
                                                                       burn.WAIT_BLANK])

    def test_command_line_at(self):
        burner = Burner()
        with mock.patch.object(burn, "burn", burner), \
                mock.patch.object(later, "wait_until") as wait, \
                mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(cli.main(["burn", self.dvd, "--at", "23:15"]), 0)
        self.assertEqual(wait.call_args[0][0].strftime("%H:%M"), "23:15")
        self.assertEqual(len(burner.calls), 1)


class TestStartAtApi(ApiBase):
    def test_burn_waits_then_burns(self):
        waited = []
        with mock.patch.object(later, "pause", side_effect=lambda s, **k: waited.append(s)):
            code, r = self.burn_image(at="23:59")
            self.assertEqual(code, 200, r)
            done = self.finish(r["job"])
        self.assertTrue(done["ok"])
        self.assertEqual(done["events"][0]["step"], "wait")
        self.assertEqual(done["events"][0]["item"], "23:59")
        self.assertEqual(len(waited), 1)
        self.assertEqual(len(self.burner.calls), 1)
        code, r = self.burn_image(at="later")
        self.assertEqual((code, r.get("code")), (422, "start_at"))
        self.assertEqual(self.s.call("/api/build", "POST", {"kind": "iso", "at": "99:00"})[0], 422)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestBurnOptionsApp(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-bo-app-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        make_images(os.path.join(self.dir, "output"))
        self.burner = Burner()
        self.burner.verified = True
        for p in (mock.patch.object(burn, "burn", self.burner),
                  mock.patch.object(burn, "drives", return_value=[
                      {"device": "/dev/sr1", "name": "Writer One"},
                      {"device": "/dev/sr2", "name": "Writer Two"}])):
            p.start()
            self.addCleanup(p.stop)

    def test_dialog(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 1000}, locale="en-US")
            errors, said = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("dialog", lambda d: (said.append(d.message), d.accept()))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
            page.click("#menubar > button:has-text('File')")
            page.click(".popup button:has-text('Burn disc image…')")
            page.locator("#fb-list [data-iso='MY_DISC.iso']").click()
            page.locator("#bi-info", has_text="DVD-Video").wait_for()
            page.click("#fb-ok")
            # §230: a burn the writer read back says so
            page.click("#bi-go")
            page.locator("#bi-state", has_text="1 copy burned").wait_for()
            page.locator("#bi-verified", has_text="read the whole disc back").wait_for()
            # §231: a test write: said, not counted
            page.check("#bi-test")
            page.locator("#bi-test-hint", has_text="DVD-R").wait_for()
            page.click("#bi-go")
            page.locator("#bi-tested", has_text="the disc is still blank").wait_for()
            self.assertEqual(page.inner_text("#bi-state"), "✓ 1 copy burned")
            self.assertEqual(self.burner.calls[-1]["test"], True)
            page.uncheck("#bi-test")
            # §233: the next copies by themselves (no OK between them)
            page.check("#bi-auto")
            page.fill("#bi-copies", "3")
            page.locator("#bi-copies").dispatch_event("change")
            n = len(said)
            page.click("#bi-go")
            page.locator("#bi-state", has_text="4 copies burned").wait_for()
            self.assertEqual(len(said), n + 1)          # (only before the first of them)
            self.assertEqual([c.get("wait_blank") for c in self.burner.calls[-3:]],
                             [None, burn.WAIT_BLANK, burn.WAIT_BLANK])
            page.uncheck("#bi-auto")
            # §232: two writers, each its own lane and Cancel
            page.locator("#bi-device-pick option", has_text="Writer Two").wait_for(state="attached")
            page.select_option("#bi-device-pick", "/dev/sr1")
            page.check(".bi-also[value='/dev/sr2']")
            self.burner.gates = {"/dev/sr1": threading.Event(), "/dev/sr2": threading.Event()}
            page.click("#bi-go")
            page.locator(".bi-lane[data-lane='1'] .bi-cancel").wait_for()
            self.assertEqual(page.locator(".bi-lane").count(), 2)
            page.click(".bi-lane[data-lane='1'] .bi-cancel")
            page.click("#job-ask-yes")        # (Cancel asks in the page, §293)
            page.locator(".bi-lane[data-lane='1'] .result-err").wait_for()
            self.assertEqual(page.locator(".bi-lane[data-lane='0'] .bi-cancel").count(), 1)
            self.burner.gates["/dev/sr1"].set()
            page.locator(".bi-lane[data-lane='0'] .bi-lane-state", has_text="1 copy burned").wait_for()
            self.assertEqual(sorted(c["device"] for c in self.burner.calls[-2:]),
                             ["/dev/sr1", "/dev/sr2"])
            page.keyboard.press("Escape")
            self.assertEqual(errors, [])
            browser.close()


class TestStrings(unittest.TestCase):
    def test_i18n(self):
        js = read("oncemore", "gui", "static", "app.js")
        start = js.index("const I18N = {")
        en, ja = js[start:js.index("\n};", start)].split("\n  ja: {")
        for key in ("bi_verified", "bi_test", "bi_test_done", "bi_also", "bi_auto", "bi_copies",
                    "start_at", "start_at_hint", "step_wait", "step_wait_disc", "err_start_at"):
            self.assertIn(f"\n    {key}: ", en.replace(", " + key + ":", "\n    " + key + ":"), key)
            self.assertIn(f"\n    {key}: ", ja.replace(", " + key + ":", "\n    " + key + ":"), key)
        self.assertIn('id="build-at"', js)
        self.assertIn("at: S.buildAt || undefined", js)


if __name__ == "__main__":
    unittest.main()
