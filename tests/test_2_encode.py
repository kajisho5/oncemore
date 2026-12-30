"""What encoding does in 2.0 (DECISIONS §498 to §502), on real files with the Rust engine: nothing keeps running when
the engine, the app or a command ends; the free space asked for is what a build takes."""

import contextlib
import json
import os
import re
import signal
import shutil
import subprocess
import sys
import tempfile
import threading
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
        out = subprocess.run(["ps", "-axww", "-o", "pid=,stat=,command="], capture_output=True, text=True, check=True).stdout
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

    def test_a_sound_preview(self):
        """A title is played and paused: its ffmpeg waits for a page that reads no more, and goes with the engine (§493)."""
        d = self.long_project()
        project = self.read(d)
        project["titles"][0]["audio"] = {"delay_ms": 100}
        self.write(d, project)
        p, where = self.engine_on(d)
        self.post(where, "/api/sound_preview", {"project": project, "title": "t1", "from": 0})
        waits = lambda: [c for state, c in self.running(d).values() if state.startswith("S") and "s16le" in c]
        self.assertTrue(until(lambda: all(waits() for _ in range(10)), 60), "nothing waits")
        p.send_signal(signal.SIGTERM)
        self.assertEqual(p.wait(10), 128 + signal.SIGTERM)
        self.nothing_left(d)

    # what the Mac app does (main.swift): the engine's input is a pipe that it holds and never writes to
    APP = """import os, subprocess, sys, time
engine, folder = sys.argv[1:]
p = subprocess.Popen([engine, "gui", folder, "--no-browser", "--lifeline"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
print(p.pid, flush=True)
p.wait()
time.sleep(60)
"""

    def app_on(self, folder):
        env = dict(os.environ, **self.home(), ONCEMORE_GUI_STATIC=os.path.join(ROOT, "oncemore", "gui", "static"))
        app = subprocess.Popen([sys.executable, "-c", self.APP, self.engine, folder], env=env, text=True,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(app.stdout.close)
        self.addCleanup(app.stderr.close)
        self.addCleanup(app.wait)
        self.addCleanup(app.kill)
        # (each writes to a pipe of its own: in one, the number could come into the middle of the address's line)
        engine, where = int(app.stdout.readline()), self.address(app.stderr)
        return app, engine, where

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

                def workers():
                    # The test app deliberately stays alive after wait() and
                    # has the project folder in its arguments too (#490).
                    left = self.running(d)
                    left.pop(app.pid, None)
                    return left

                active = workers()
                self.assertNotIn(app.pid, active)
                self.assertIn(pid, active)
                os.kill(engine, signal.SIGKILL)
                try:
                    os.killpg(engine, signal.SIGTERM)
                except (PermissionError, ProcessLookupError):
                    # The Mac app sends CONT only when TERM reached the group.
                    # A vanished group may already report EPERM at TERM (#457).
                    # Never accept a refused signal to a live encoder.
                    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True)
                    if state.stderr or state.returncode not in (0, 1) or state.stdout.strip()[:1] not in ("", "Z"):
                        raise
                    self.assertFalse(workers())
                else:
                    with contextlib.suppress(PermissionError, ProcessLookupError):
                        os.killpg(engine, signal.SIGCONT)
                left = until(lambda: not workers(), 5) or workers()
                self.assertIs(left, True, left)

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
                      '        process.standardInput = lifeline\n', swift)
        end = swift[swift.index("static func endGroup"):]
        self.assertLess(end.index("kill(-group, SIGTERM)"), end.index("kill(-group, SIGCONT)"))
        over = swift[swift.index("process.terminationHandler = "):]
        self.assertLess(over.index("ServerProcess.endGroup(p.processIdentifier)"), over.index("DispatchQueue.main.async"))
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


class Room(Case):
    """The free space a build asks for, and what it writes (§499)."""

    PROJECT = {"version": 1, "disc": {"label": "ROOM", "standard": "NTSC", "aspect": "16:9"}, "menus": []}

    def asks(self, folder, fmt, free=1000, **env):
        """The bytes that `build` says it needs, on disks with `free` bytes free."""
        r = self.cli("build", folder, "-o", os.path.join(folder, "out"), "--format", fmt, "--fast", "--json", ok=False,
                     ONCEMORE_TEST_FREE_SPACE=str(free), **env)
        said = [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")][-1]
        self.assertEqual(said.get("problem"), "no_space", said)
        return said["needed"], said["message"]

    def two_titles(self):
        d = self.folder()
        for name, seconds in (("a", 4), ("b", 2)):
            self.video(os.path.join(d, f"{name}.mp4"), seconds=seconds, picture="testsrc2", rate=30)
        self.write(d, dict(self.PROJECT, titles=[{"id": x, "source": f"{x}.mp4"} for x in "ab"]))
        return d

    @staticmethod
    def size(*folders):
        """What the files take on the disk: one that is in two folders counts once."""
        got = {}
        for folder in folders:
            for r, _, fs in os.walk(folder):
                for f in fs:
                    st = os.lstat(os.path.join(r, f))
                    got[(st.st_dev, st.st_ino)] = st.st_size
        return sum(got.values())

    def test_a_title_is_counted_once(self):
        for fmt in ("dvd", "bluray"):
            with self.subTest(format=fmt):
                d = self.two_titles()
                first, said = self.asks(d, fmt)
                self.assertIn("the encoded titles and ", said)
                before = self.size(d, self.home()["ONCEMORE_CACHE"])
                self.cli("build", d, "-o", os.path.join(d, "out"), "--format", fmt, "--fast")
                video_ts, stream = (os.path.join(d, "out", *x) for x in (("VIDEO_TS",), ("BDMV", "STREAM")))
                titles = (self.size(video_ts) if fmt == "dvd" else
                          sum(os.path.getsize(os.path.join(stream, f"0000{n}.m2ts")) for n in (1, 2)))
                self.assertGreater(titles, 1e6)
                took = self.size(d, self.home()["ONCEMORE_CACHE"]) - before
                self.assertGreaterEqual(first, took)
                # built once, the titles are there: what they took is not asked for again
                again, said = self.asks(d, fmt)
                self.assertIn("the disc folder needs about" if fmt == "bluray" else "the menus and the disc folder need about", said)
                self.assertGreaterEqual(first - again, 0.95 * titles)
                self.assertLess(again, first)
                old = self.asks(d, fmt, ONCEMORE_AS_1_6="1")[0]
                if fmt == "bluray":                     # (1.6 asked for each title twice, encoded or not)
                    self.assertGreaterEqual(old - again, 2 * titles)
                if fmt == "bluray" and os.path.isdir("/dev/shm") and os.stat("/dev/shm").st_dev != os.stat(d).st_dev:
                    # a cache on another disk cannot be linked from: the titles take their room in the disc folder too
                    far = tempfile.mkdtemp(prefix="oncemore-2-", dir="/dev/shm")
                    self.addCleanup(shutil.rmtree, far, True)
                    home = dict(self.home(), ONCEMORE_CACHE=far)
                    self.home = lambda: home
                    self.cli("build", d, "-o", os.path.join(d, "out"), "--format", fmt, "--fast")
                    needed, said = self.asks(d, fmt)
                    self.assertIn("the menus need", said)       # (in the cache: it is asked first)
                    needed, said = self.asks(d, fmt, free=needed + 1000)
                    self.assertIn("the disc folder needs", said)
                    self.assertGreaterEqual(needed, again + 0.95 * titles)

    def test_the_disk_fills_meanwhile(self):
        """After each title the rest is asked for again: the build stops with the sentence, not in the middle of a file."""
        d = self.two_titles()
        need = self.asks(d, "dvd")[0]
        free = os.path.join(self.folder(), "free")
        with open(free, "w") as f:
            f.write(str(need * 2))
        env = dict(os.environ, **self.home(), ONCEMORE_TEST_FREE_SPACE="@" + free)
        p = subprocess.Popen([self.engine, "cli", "build", d, "-o", os.path.join(d, "out"), "--format", "dvd", "--fast", "--json"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env)
        self.addCleanup(p.stdout.close)
        said = []
        for line in p.stdout:
            said.append(json.loads(line))
            if said[-1].get("step") == "encode" and "'a'" in said[-1].get("message", ""):
                with open(free, "w") as f:
                    f.write("1000")
        self.assertNotEqual(p.wait(), 0)
        self.assertEqual(said[-1].get("problem"), "no_space", said[-1])
        self.assertLess(said[-1]["needed"], need)               # (title a is there already)
        self.assertEqual([x for x in said if "'b'" in x.get("message", "")], [])

    def test_a_copied_title_is_its_size(self):
        """A film whose picture is used as it is, with much sound: the sound is not taken for picture."""
        d = self.folder()
        film = os.path.join(d, "film.mkv")
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=24000/1001:duration=6", "-f", "lavfi", "-i",
                    "anoisesrc=d=6:r=48000:a=0.4", "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-level", "4.1",
                    "-b:v", "6M", "-maxrate", "8M", "-bufsize", "8M", "-x264-params",
                    "bluray-compat=1:keyint=24:open-gop=0:slices=4:aud=1:nal-hrd=vbr", "-pix_fmt", "yuv420p", "-c:a", "pcm_s24le", "-ac", "6", film)
        picture = sum(int(p["size"]) for p in self.probe(film, "-select_streams", "v", "-show_packets")["packets"])
        project = dict(self.PROJECT, titles=[{"id": "film", "source": "film.mkv", "transcode": False}])
        self.write(d, project)
        with_sound = self.asks(d, "bluray")[0]
        # the same film without its sound: the difference is what the disc's own sound takes (AC-3, 640 kbit/s)
        self.ffmpeg("-i", film, "-map", "0:v", "-c", "copy", os.path.join(d, "silent.mkv"))
        project["titles"][0]["source"] = "silent.mkv"
        self.write(d, project)
        silent = self.asks(d, "bluray")[0]
        self.assertGreater(silent, picture)
        self.assertLess(abs(with_sound - silent), 0.15 * picture)
        self.assertGreater(self.asks(d, "bluray", ONCEMORE_AS_1_6="1")[0], silent + 0.9 * picture)

    def test_a_noted_rate_is_checked(self):
        """FLAC in Matroska says nothing of its rate but in the writer's notes; notes that stayed from another file are
        not believed."""
        d = self.folder()
        film = os.path.join(d, "film.mkv")
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=24000/1001:duration=6", "-f", "lavfi", "-i",
                    "anoisesrc=d=6:r=48000:a=0.4", "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-level", "4.1",
                    "-b:v", "6M", "-maxrate", "8M", "-bufsize", "8M", "-x264-params",
                    "bluray-compat=1:keyint=24:open-gop=0:slices=4:aud=1:nal-hrd=vbr", "-pix_fmt", "yuv420p", "-c:a", "flac", "-ac", "6", film)
        packets = self.probe(film, "-show_packets")["packets"]
        rate = {k: sum(int(p["size"]) for p in packets if p["codec_type"] == k) * 8 // 6 for k in ("video", "audio")}
        asked = {}
        for name, times in (("none", None), ("true", 1), ("stale", 3)):
            out = os.path.join(d, name + ".mkv")
            notes = [] if times is None else ["-metadata:s:v:0", f"BPS={rate['video'] * times}", "-metadata:s:a:0",
                                              f"BPS-eng={rate['audio'] * times}"]
            self.ffmpeg("-i", film, "-map", "0", "-c", "copy", *notes, out)
            self.write(d, dict(self.PROJECT, titles=[{"id": "film", "source": name + ".mkv", "transcode": False}]))
            asked[name] = self.asks(d, "bluray")[0]
        self.assertLess(abs(asked["none"] - asked["stale"]), 0.02 * asked["none"])
        # (it is counted in the cache and in the image or folder at most once)
        self.assertGreater(asked["none"] - asked["true"], 0.9 * min(rate["audio"], rate["video"]) * 6 / 8)

    def test_a_blu_ray_title_is_written_once(self):
        """What ffmpeg writes goes through a pipe: no second file with the padding in it beside the title."""
        d = self.two_titles()
        seen, over = set(), threading.Event()

        def look():
            while not over.is_set():
                for r, _, fs in os.walk(os.path.join(d, "out")):
                    seen.update(f for f in fs if ".m2ts" in f and "/BDMV" not in r)
                time.sleep(0.005)
        t = threading.Thread(target=look)
        t.start()
        try:
            self.cli("build", d, "-o", os.path.join(d, "out"), "--format", "bluray", "--fast")
        finally:
            over.set()
            t.join()
        self.assertLessEqual({"a.m2ts", "b.m2ts"}, seen)
        self.assertEqual([f for f in seen if f.endswith(".part")], [])


if __name__ == "__main__":
    unittest.main()
