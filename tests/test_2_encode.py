"""What encoding does in 2.0 (DECISIONS §498 to §502), on real files with the Rust engine: nothing keeps running when
the engine, the app or a command ends."""

import json
import os
import re
import signal
import subprocess
import sys
import time
import unittest

from .engine20 import ENGINE, ROOT, Case
from .test_gui import EngineApp


def until(what, seconds=20):
    """The first true answer of `what`, asked again and again; the last answer when the time is over."""
    end = time.monotonic() + seconds
    while True:
        got = what()
        if got or time.monotonic() > end:
            return got
        time.sleep(0.02)


class NothingLeftRunning(Case):
    """A build that takes a while, and each way in which the engine can go (§498)."""

    @classmethod
    def setUpClass(cls):
        if not ENGINE:
            raise unittest.SkipTest("needs the Rust engine")
        super().setUpClass()

    def long_project(self):
        d = self.folder()
        short = self.video(os.path.join(d, "short.mp4"), seconds=5, picture="testsrc2", rate=30)
        long = os.path.join(d, "long.mp4")
        self.ffmpeg("-stream_loop", 239, "-i", short, "-c", "copy", long)
        os.remove(short)
        self.write(d, {"version": 1, "disc": {"label": "LONG", "standard": "NTSC", "aspect": "16:9"}, "menus": [],
                       "titles": [{"id": "t1", "source": "long.mp4"}]})
        return d

    @staticmethod
    def running(folder):
        """The programs whose arguments name the folder: {pid: (state, command)}, without the engine."""
        out = subprocess.run(["ps", "-axww", "-o", "pid=,stat=,command="], capture_output=True, text=True).stdout
        got = {}
        for line in out.splitlines():
            pid, state, command = line.split(None, 2) if len(line.split(None, 2)) == 3 else (None, "Z", "")
            if folder in command and "oncemore-core" not in command.split()[0] and not state.startswith("Z"):
                got[int(pid)] = (state, command)
        return got

    def encoding(self, folder):
        """Wait until the build encodes; the encoder's process id."""
        def ffmpeg():
            return [pid for pid, (_, c) in self.running(folder).items() if "ffmpeg" in c and "-progress" in c]
        got = until(ffmpeg, 60)
        self.assertTrue(got, "no encoder started")
        return got[0]

    @staticmethod
    def files(folder):
        return sorted(os.path.relpath(os.path.join(r, f), folder) for r, _, fs in os.walk(folder) for f in fs)

    def nothing_left(self, folder):
        left = until(lambda: not self.running(folder), 5) or self.running(folder)
        self.assertIs(left, True, left)
        half = [f for f in self.files(folder) + self.files(self.home()["ONCEMORE_CACHE"])
                if re.search(r"\.part|\.mpg$|\.vob$|\.running/", f, re.I)]
        self.assertEqual(half, [])

    def engine_on(self, folder, *more, stdin=None):
        env = dict(os.environ, **self.home(), ONCEMORE_GUI_STATIC=os.path.join(ROOT, "oncemore", "gui", "static"))
        p = subprocess.Popen([self.engine, "gui", folder, "--no-browser", *more], env=env, stdin=stdin or subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.stderr.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p, self.address(p.stderr)

    def address(self, stream):
        for line in stream:
            m = re.search(r"(http://127\.0\.0\.1:\d+)/#token=(\S+)", line)
            if m:
                return m.groups()
        self.fail("the engine stopped")

    @staticmethod
    def post(where, path, body):
        import urllib.request
        req = urllib.request.Request(where[0] + path, json.dumps(body).encode(), {
            "X-Oncemore-Token": where[1], "Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            return json.load(r)

    def build(self, where, folder, paused):
        """A build begun, and paused if wanted; its encoder's process id."""
        job = self.post(where, "/api/build", {})["job"]
        pid = self.encoding(folder)
        if paused:
            self.post(where, "/api/job/pause", {"job": job})
            self.assertTrue(until(lambda: self.running(folder).get(pid, "?")[0].startswith("T")), "not paused")
        return pid

    def test_a_signal(self):
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            for paused in (False, True):
                with self.subTest(sig=sig.name, paused=paused):
                    d = self.long_project()
                    p, where = self.engine_on(d)
                    self.build(where, d, paused)
                    p.send_signal(sig)
                    self.assertEqual(p.wait(10), 128 + sig)
                    self.nothing_left(d)

    def test_a_second_signal_ends_at_once(self):
        d = self.long_project()
        p, where = self.engine_on(d)
        self.build(where, d, False)
        p.send_signal(signal.SIGTERM)
        p.send_signal(signal.SIGINT)
        self.assertIn(p.wait(10), (128 + signal.SIGTERM, 128 + signal.SIGINT))
        left = until(lambda: not self.running(d), 5) or self.running(d)
        self.assertIs(left, True, left)

    # what the Mac app does (main.swift): the engine's input is a pipe that it holds and never writes to
    APP = """import os, subprocess, sys, time
engine, folder = sys.argv[1:]
p = subprocess.Popen([engine, "gui", folder, "--no-browser", "--lifeline"], stdin=subprocess.PIPE, stderr=subprocess.STDOUT)
print("engine", p.pid, flush=True)
p.wait()
time.sleep(60)
"""

    def app_on(self, folder):
        env = dict(os.environ, **self.home(), ONCEMORE_GUI_STATIC=os.path.join(ROOT, "oncemore", "gui", "static"))
        app = subprocess.Popen([sys.executable, "-c", self.APP, self.engine, folder], env=env, text=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        self.addCleanup(app.stdout.close)
        self.addCleanup(app.wait)
        self.addCleanup(app.kill)
        said = ""
        while not said.startswith("engine"):
            said = app.stdout.readline() or self.fail("no engine")
        engine = int(said.split()[1])
        return app, engine, self.address(app.stdout)

    def test_the_app_is_gone(self):
        """The app is killed with -9: the engine sees the end of its input and ends what it runs, paused or not."""
        for paused in (False, True):
            with self.subTest(paused=paused):
                d = self.long_project()
                app, engine, where = self.app_on(d)
                self.build(where, d, paused)
                app.kill()
                app.wait()

                def gone():
                    try:
                        os.kill(engine, 0)
                    except ProcessLookupError:
                        return True
                    with_state = subprocess.run(["ps", "-o", "stat=", "-p", str(engine)], capture_output=True, text=True).stdout
                    return with_state.strip()[:1] in ("", "Z")
                self.assertTrue(until(gone, 8), "the engine goes on without its app")
                self.nothing_left(d)

    def test_the_engine_is_gone(self):
        """The engine is killed with -9: its programs are in its group, which the app ends."""
        for paused in (False, True):
            with self.subTest(paused=paused):
                d = self.long_project()
                app, engine, where = self.app_on(d)
                pid = self.build(where, d, paused)
                self.assertEqual(os.getpgid(engine), engine)
                self.assertEqual(os.getpgid(pid), engine)
                self.assertNotEqual(os.getpgid(app.pid), engine)
                os.kill(engine, signal.SIGKILL)
                os.killpg(engine, signal.SIGTERM)
                os.killpg(engine, signal.SIGCONT)
                left = until(lambda: not self.running(d), 5) or self.running(d)
                self.assertTrue(left is True or not [c for _, c in left.values() if "ffmpeg" in c], left)

    def test_a_command(self):
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            with self.subTest(sig=sig.name):
                d = self.long_project()
                p = subprocess.Popen([self.engine, "cli", "build", d, "-o", os.path.join(d, "out")], env=dict(os.environ, **self.home()),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                self.addCleanup(p.stdout.close)
                self.addCleanup(p.wait)
                self.addCleanup(p.kill)
                pid = self.encoding(d)
                os.kill(pid, signal.SIGSTOP)
                p.send_signal(sig)
                self.assertEqual(p.wait(10), 128 + sig)
                self.assertIn("interrupted", p.stdout.read())
                self.nothing_left(d)

    def test_mcp(self):
        """The one who asked the MCP server is gone (its input ends): the build it began ends too."""
        d = self.long_project()
        p = subprocess.Popen([self.engine, "cli", "mcp", "--root", d], env=dict(os.environ, **self.home()), text=True,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)

        def ask(n, method, params):
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params}) + "\n")
            p.stdin.flush()
            return json.loads(p.stdout.readline())
        ask(1, "initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
        got = ask(2, "tools/call", {"name": "build", "arguments": {"folder": d, "output": "folder"}})
        self.assertFalse(got["result"].get("isError"), got)
        self.encoding(d)
        p.stdin.close()
        self.assertEqual(p.wait(10), 0)
        self.nothing_left(d)

    def test_the_app_holds_the_lifeline(self):
        """main.swift does what APP above does, and what test_the_engine_is_gone does (read: it is built on a Mac only,
        where macos/smoke_test.sh kills the app)."""
        with open(os.path.join(ROOT, "macos", "Oncemore", "main.swift"), encoding="utf-8") as f:
            swift = f.read()
        self.assertIn('process.arguments = ["gui", projectDir.path, "--no-browser", "--lifeline"]\n'
                      '            process.standardInput = lifeline\n', swift)
        end = swift[swift.index("static func endGroup"):]
        self.assertLess(end.index("kill(-group, SIGTERM)"), end.index("kill(-group, SIGCONT)"))
        self.assertIn("if grouped { ServerProcess.endGroup(p.processIdentifier) }", swift)
        self.assertIn("server?.stop(wait: true)", swift)

    def test_every_start_is_known(self):
        """A program is started through children.rs, or it opens a window that is the person's: those are listed here."""
        raw = {}
        for r, _, fs in os.walk(os.path.join(ROOT, "rust", "src")):
            for f in fs:
                if not f.endswith(".rs") or f.startswith("parity"):
                    continue
                with open(os.path.join(r, f), encoding="utf-8") as s:
                    text = s.read()
                n = len(re.findall(r"\.(?:spawn|status|output)\(\)", text))
                if "Command::new" in text and n:
                    raw[os.path.relpath(os.path.join(r, f), os.path.join(ROOT, "rust", "src"))] = n
        self.assertEqual(raw, {"gui/mod.rs": 1,         # the browser
                               "gui/media.rs": 1,       # the Finder, a file's own program
                               "update.rs": 1})         # (an HTTP status, not a program)


if __name__ == "__main__":
    unittest.main()
