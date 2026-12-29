"""Builds, asked of the Rust engine from outside (DECISIONS §518): what a build that fails, is stopped or was cut off
leaves behind, the encode cache, two builds of one image, and the queue.

The tests of 1.x replace build.build, iso.make_iso, tools.require or buildqueue.build_output in the Python package. Here
the build is the engine's own, of recordings of one second, and a program of the test's own stands before ffmpeg (or is
the image's writer): it waits, or fails with half a file written, where the test wants it.
"""

import contextlib
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import unittest
from unittest import mock

from .standins import DRIVES, MAC, Burning, Outside, no_disc, runs, until

# the ways to build: the command, in the project's folder
WAYS = {"the image of a DVD": ["iso", ".", "-o", "output/MY.iso", "--fast"],
        "the image of a Blu-ray": ["iso", ".", "-o", "output/MY.iso", "--format", "bluray", "--fast"],
        "the folder of a DVD": ["build", ".", "-o", "output/folder", "--fast"],
        "the folder of a Blu-ray": ["build", ".", "-o", "output/folder", "--format", "bluray", "--fast"],
        "the web version": ["build", ".", "-o", "output/web", "--format", "web", "--fast"],
        "MP4 files": ["export-mp4", ".", "-o", "output/mp4", "--fast"]}
IMAGES = [w for w in WAYS if "image" in w]
B_FAILS = "if encodes and title == 'b':\n    fails('b.mp4: no such luck')"
B_WAITS = "if encodes and title == 'b':\n    hold('b')"
# xorriso, writing an image: half of it, and then what the test wants
WRITES_HALF = "out = args[args.index('-o') + 1]\nwith open(out, 'wb') as f:\n    f.write(b'half')\n"


def tree(folder):
    """The files there and what each holds (short: its bytes, else its size and their sum), and the hidden folders."""
    out = {}
    for top, dirs, files in os.walk(folder):
        out.update({os.path.relpath(os.path.join(top, n), folder): "a folder" for n in dirs if n.startswith(".")})
        for n in files:
            with open(os.path.join(top, n), "rb") as f:
                b = f.read()
            out[os.path.relpath(os.path.join(top, n), folder)] = b if len(b) < 100 else (len(b), hashlib.sha256(b).hexdigest())
    return out


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def dead_pid():
    """The process id of a program that has ended."""
    p = subprocess.Popen([sys.executable, "-c", ""])
    p.wait()
    return p.pid


class Building(Outside):
    """A project of two titles (a, b), with an image made before in its output folder."""

    def setUp(self):
        super().setUp()
        self.encoder()
        self.dir = self.show()
        self.out = os.path.join(self.dir, "output")
        self.iso = os.path.join(self.out, "MY.iso")
        self.temp = os.path.join(self.folder(), "tmp")          # (the engine's temporary files, and nothing else)
        os.makedirs(self.temp)
        self.back()
        self.before = tree(self.dir)

    def back(self):
        """All as at first: the image made before in the output folder, no temporary file, nothing encoded, no gate."""
        for d in (self.out, self.temp):
            shutil.rmtree(d, True)
            os.makedirs(d)
        shutil.rmtree(self.home()["ONCEMORE_CACHE"], True)
        with open(self.iso, "wb") as f:
            f.write(b"GOOD")
        self.programs.close("a")
        self.programs.close("b")

    def build(self, way, *more, ok=True, **env):
        """The command: how it ended, and its last line of JSON."""
        r = self.cli(*WAYS[way], *more, "--json", ok=ok, cwd=self.dir, TMPDIR=self.temp, **env)
        return r.returncode, [json.loads(x) for x in r.stdout.splitlines() if x.startswith("{")][-1]

    def assertNothingLeft(self, *logs):
        """All as it was before the build, the image too; of the temporary files only these logs."""
        self.assertEqual(tree(self.dir), self.before)
        self.assertEqual([os.path.join(self.temp, n) for n in tree(self.temp)], list(logs))

    def assertDoneOnce(self, way):
        """Built again, now to its end: title a is there already from the build before (in a disc; not in files to share)."""
        self.encoder()
        self.programs.forget("ffmpeg")
        self.build(way)
        self.assertEqual(self.encoded(), ["b"] if "DVD" in way or "Blu-ray" in way else ["a", "b"])

    @contextlib.contextmanager
    def running(self, *args, **env):
        """A command at work, as at a terminal."""
        p = subprocess.Popen([self.engine, "cli", *args], cwd=self.dir, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, env=dict(os.environ, **self.home(), TMPDIR=self.temp, **env))
        try:
            yield p
        finally:
            p.kill()
            p.wait()
            p.stdout.close()

    def app(self, **env):
        """The app's server on the project."""
        with mock.patch.dict(os.environ, {**self.home(), "TMPDIR": self.temp, **env}):
            return self.serve(self.dir)

    def start(self, server, **asked):
        """POST /api/build: the job's id."""
        code, r = server.call("/api/build", "POST", {"fast": True, **asked})
        self.assertEqual(code, 200, r)
        return r["job"]


class TestWhatIsLeft(Building):
    """Nothing half made is left, what was there before is there still, and what was finished is not done again."""

    def test_a_title_fails(self):
        for way in WAYS:
            with self.subTest(way):
                self.back()
                self.encoder(B_FAILS)
                code, said = self.build(way, ok=False)
                self.assertEqual((code, said["event"], said["ok"]), (4, "error", False), said)
                self.assertRegex(said["message"], r"^ffmpeg \(title b( for the web)?\) failed \(exit 1\)$")
                # (the log the error names is kept, outside of what is removed)
                self.assertNothingLeft(said["log"])
                self.assertIn("b.mp4: no such luck", text(said["log"]))
                self.assertDoneOnce(way)

    def test_a_title_fails_and_the_work_is_kept(self):
        """--keep-work: the folder is there to look into, as it is after a build that went well."""
        self.encoder(B_FAILS)
        for way in IMAGES:
            with self.subTest(way):
                self.back()
                code, said = self.build(way, "--keep-work", ok=False)
                self.assertEqual(code, 4, said)
                work = os.path.join(self.out, ".MY.oncemore-build", ".work")
                self.assertTrue([n for n in os.listdir(os.path.join(work, "titles")) if n.startswith("a.")])
                self.assertEqual(os.path.dirname(said["log"]), os.path.join(work, "logs"))
                self.assertIn("b.mp4: no such luck", text(said["log"]))
                self.assertEqual(tree(self.out)["MY.iso"], b"GOOD")

    def test_the_chapters_of_an_mp4_fail(self):
        """The last step of MP4 files writes beside the finished ones: no half of a file stays there."""
        self.encoder("if '-map_chapters' in args and made.endswith('b.mp4.part.mp4'):\n    fails('b.ffmeta: no such luck')")
        code, said = self.build("MP4 files", ok=False)
        self.assertEqual((code, said["message"]), (4, "ffmpeg (chapters of title b) failed (exit 1)"))
        self.assertEqual(sorted(tree(self.out)), ["MY.iso", "mp4/a.mp4"])
        self.assertIn("b.ffmeta: no such luck", text(said["log"]))
        self.encoder("if '-map_chapters' in args and made.endswith('b.mp4.part.mp4'):\n"
                     "    open(made, 'wb').close()\n    hold('b')")
        with self.running(*WAYS["MP4 files"]) as p:
            self.programs.at("b")
            p.send_signal(signal.SIGINT)
            said = p.communicate(timeout=600)[0]
            self.assertEqual(p.returncode, 130, said)
        self.assertEqual(sorted(tree(self.out)), ["MY.iso", "mp4/a.mp4"])

    def test_the_image_writer_fails(self):
        self.programs.put("xorriso", WRITES_HALF + "err('xorriso : FATAL : no more room')\nsys.exit(5)")
        code, said = self.build("the image of a DVD", "--iso-tool", "xorriso", ok=False)
        self.assertEqual((code, len(self.programs.calls("xorriso", ".part.iso"))), (4, 1), said)
        self.assertIn("failed (exit 5)", said["message"])
        self.assertIn("no more room", said["output"])
        self.assertNothingLeft()
        self.programs.forget("ffmpeg")
        self.build("the image of a DVD")
        self.assertEqual(self.encoded(), [])                    # (both titles are there already)

    def test_what_a_crash_left(self):
        """A build cut off (a crash, no current) left its folder and half an image: gone before the next one begins."""
        self.encoder("if encodes and title == 'a':\n    hold('a')")
        for way in IMAGES:
            with self.subTest(way):
                self.back()
                work, part = os.path.join(self.out, ".MY.oncemore-build"), os.path.join(self.out, ".MY.part.iso")
                old = os.path.join(work, "disc", "VIDEO_TS", "OLD.VOB")
                os.makedirs(os.path.dirname(old))
                for p in (old, part):
                    with open(p, "wb") as f:
                        f.write(b"cut off")
                with self.running(*WAYS[way]) as p:
                    self.programs.at("a")
                    self.assertEqual((os.path.exists(old), os.path.exists(part)), (False, False))
                    self.programs.go("a")
                    said = p.communicate(timeout=600)[0]
                    self.assertEqual(p.returncode, 0, said)
                self.assertEqual(sorted(tree(self.out)), ["MY.iso"])
                with open(self.iso, "rb") as f:
                    self.assertNotIn(b"OLD.VOB", f.read())

    def test_ctrl_c(self):
        """Stopped at a terminal, while a title is encoded and while the image is written."""
        for way in WAYS:
            with self.subTest(way):
                self.back()
                self.encoder(B_WAITS)
                with self.running(*WAYS[way]) as p:
                    self.programs.at("b")
                    p.send_signal(signal.SIGINT)
                    said = p.communicate(timeout=600)[0]
                    self.assertEqual(p.returncode, 130, said)
                self.assertFalse(runs(self.programs.pid("ffmpeg", "b.mp4")))
                self.assertNothingLeft()
                self.assertDoneOnce(way)
        self.back()
        self.programs.put("xorriso", WRITES_HALF + "hold('image')")
        with self.running(*WAYS["the image of a DVD"], "--iso-tool", "xorriso") as p:
            self.programs.at("image")
            p.send_signal(signal.SIGINT)
            said = p.communicate(timeout=600)[0]
            self.assertEqual(p.returncode, 130, said)
        self.assertFalse(runs(self.programs.pid("xorriso")))
        self.assertNothingLeft()

    def test_cancel(self):
        """The same in the app: what it answers, and what is left."""
        server = self.app()
        for asked in ({"kind": "iso"}, {"kind": "iso", "format": "bluray"}, {"kind": "folder"}, {"format": "web"}, {"format": "mp4"}):
            with self.subTest(asked):
                self.back()
                self.encoder(B_WAITS)
                job = self.start(server, **asked)
                self.programs.at("b")
                r = self.job(server, job)
                self.assertEqual((r["done"], r["cancelling"]), (False, False), r)
                self.assertGreaterEqual(r["elapsed"], 0)
                self.assertEqual(server.call("/api/job/cancel", "POST", {}), (200, {"job": job, "cancelling": True}))
                r = self.ended(server, job)
                self.assertEqual((r["ok"], r["cancelled"]), (False, True), r)
                last = r["events"][-1]
                self.assertEqual((last["event"], last["message"], last["cancelled"]), ("error", "Stopped", True))
                self.assertFalse(runs(self.programs.pid("ffmpeg", "b.mp4")))
                self.assertNothingLeft()
                # nothing runs: there is nothing to stop
                code, r = server.call("/api/job/cancel", "POST", {})
                self.assertEqual((code, "nothing is running" in r["error"]), (422, True), r)
                # and the next build does not do again what was done
                self.encoder()
                self.programs.forget("ffmpeg")
                self.assertTrue(self.ended(server, self.start(server, **asked))["ok"])
                self.assertEqual(self.encoded(), ["b"] if "kind" in asked else ["a", "b"])


class TestAnAssistant(Building):
    def test_no_program_reads_what_it_asks(self):
        """A program begun for an assistant's build is not given the engine's input: ffmpeg took the next request from it (§509)."""
        own = "with open(os.path.join(here, 'input'), 'a') as f:\n    f.write(f'{name} {os.fstat(0).st_rdev == os.stat(os.devnull).st_rdev}\\n')\nreal()"
        for name in ("ffmpeg", "ffprobe"):
            self.programs.put(name, own)
        p = subprocess.Popen([self.engine, "cli", "mcp", "--root", self.dir], text=True, env=dict(os.environ, **self.home(), TMPDIR=self.temp),
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)

        def ask(method, **params):
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
            p.stdin.flush()
            return json.loads(p.stdout.readline())["result"]

        ask("initialize", protocolVersion="2024-11-05", capabilities={}, clientInfo={"name": "t", "version": "1"})
        job = ask("tools/call", name="build", arguments={"folder": self.dir, "fast": True})["structuredContent"]["job"]
        done = until(lambda: next((r for r in [ask("tools/call", name="build_status", arguments={"folder": self.dir, "job": job})
                                               ["structuredContent"]] if r.get("done")), None))
        self.assertTrue(done["ok"], done)
        p.stdin.close()
        with open(os.path.join(self.programs.dir, "input"), encoding="utf-8") as f:
            self.assertEqual({line.strip() for line in f}, {"ffmpeg True", "ffprobe True"})


class TestOneBuildOfAnImage(Building):
    """A second build of the same image stops before it removes anything the first one is using (§201)."""

    LOCK = ".MY.oncemore-lock"

    def test_the_second_build(self):
        self.encoder(B_WAITS)
        with self.running(*WAYS["the image of a DVD"]) as first:
            self.programs.at("b")
            self.assertEqual(text(os.path.join(self.out, self.LOCK)), str(first.pid))
            before = tree(self.out)
            self.assertTrue([n for n in before if n.startswith(".MY.oncemore-build/.work/titles/a.")])
            for way in IMAGES:
                code, said = self.build(way, ok=False)
                self.assertEqual((code, said["message"]), (1, "MY is being built already (another window or command line)"))
            server = self.app()
            r = self.ended(server, self.start(server, kind="iso"))
            self.assertEqual((r["ok"], r["events"][-1]["code"]), (False, "image_busy"), r)
            self.assertEqual(tree(self.out), before)
            self.programs.go("b")
            said = first.communicate(timeout=600)[0]
            self.assertEqual(first.returncode, 0, said)
        self.assertEqual(sorted(tree(self.out)), ["MY.iso"])
        self.assertGreater(os.path.getsize(self.iso), 1 << 16)

    def test_a_mark_of_a_program_that_is_gone(self):
        self.encoder(B_WAITS)
        for way in IMAGES:
            with self.subTest(way):
                self.back()
                with open(os.path.join(self.out, self.LOCK), "w", encoding="utf-8") as f:
                    f.write(str(dead_pid()))
                with self.running(*WAYS[way]) as p:
                    self.programs.at("b")
                    self.assertEqual(text(os.path.join(self.out, self.LOCK)), str(p.pid))
                    self.programs.go("b")
                    said = p.communicate(timeout=600)[0]
                    self.assertEqual(p.returncode, 0, said)
                self.assertEqual(sorted(tree(self.out)), ["MY.iso"])     # (the mark given up)


class TestCache(Building):
    """The encode cache is kept to its limit by the last job to end, which leaves what it used (§198, §206)."""

    GB = 10 ** 9

    def setUp(self):
        super().setUp()
        self.cli("transcode", ".", "--fast", cwd=self.dir)
        found = [top for top, _, files in os.walk(self.home()["ONCEMORE_CACHE"]) if [f for f in files if f.endswith(".mpg")]]
        self.assertEqual(len(found), 1)
        self.store, self.marks_dir = found[0], os.path.join(found[0], ".running")
        self.titles = self.kept()
        self.assertEqual(len(self.titles), 2)
        # two others of 0.6 GB each (holes: they take no room on the disk), used last a long time ago; a and b longer still
        for n, age in (("0", 3000), ("1", 2000)):
            with open(os.path.join(self.store, n * 32 + ".mpg"), "wb") as f:
                f.truncate(6 * self.GB // 10)
            self.aged(n * 32 + ".mpg", age)
        for n in self.titles:
            self.aged(n, 9000)

    def kept(self):
        return sorted(n for n in os.listdir(self.store) if n.endswith(".mpg"))

    def aged(self, name, seconds):
        path = os.path.join(self.store, name)
        t = os.stat(path).st_mtime - seconds
        os.utime(path, (t, t))

    def marks(self):
        return os.listdir(self.marks_dir) if os.path.isdir(self.marks_dir) else []

    def mark(self, name):
        os.makedirs(self.marks_dir, exist_ok=True)
        with open(os.path.join(self.marks_dir, name), "w", encoding="utf-8"):
            pass

    def transcode(self):
        """The titles, encoded already: a job that uses them, with a limit of 1 GB."""
        self.cli("transcode", ".", "--fast", cwd=self.dir, ONCEMORE_CACHE_LIMIT="1")

    def test_kept_to_its_limit(self):
        # b is encoded otherwise now: a job that uses a, and makes another
        project = self.read(self.dir)
        project["titles"][1]["video_bitrate"] = "3000k"
        self.write(self.dir, project)
        self.encoder("if encodes:\n    hold('b')")
        with self.running("transcode", ".", "--fast", ONCEMORE_CACHE_LIMIT="1") as p:
            self.programs.at("b")
            # (nothing is removed while a job runs, which has its mark there)
            self.assertEqual((len(self.kept()), len(self.marks())), (4, 1))
            self.assertTrue(self.marks()[0].startswith(f"{p.pid}-"), self.marks())
            self.programs.go("b")
            said = p.communicate(timeout=600)[0]
            self.assertEqual(p.returncode, 0, said)
        left = self.kept()
        # the longest unused are gone until it is under the limit, never what the job used: a stays, though it is the oldest
        self.assertEqual((len(left), "0" * 32 + ".mpg" in left, "1" * 32 + ".mpg" in left, self.marks()), (3, False, True, []), said)
        self.assertEqual(len(set(left) & set(self.titles)), 1)
        self.assertIn("Encode cache: removed 2 entries used longest ago (0.6 GB) to keep it under 1 GB", said)

    def test_not_while_another_job_runs(self):
        other = f"{os.getpid()}-1-999999"                                   # (this test is alive)
        self.mark(other)
        self.transcode()
        self.assertEqual((len(self.kept()), self.marks()), (4, [other]))
        # a mark that a program left behind which is gone does not count, and is taken away
        os.remove(os.path.join(self.marks_dir, other))
        self.mark(f"{dead_pid()}-1-1")
        self.transcode()
        self.assertEqual((self.kept(), self.marks()), (sorted([*self.titles, "1" * 32 + ".mpg"]), []))

    def test_a_mark_with_this_process_s_own_number(self):
        """The number of a process that is gone can come again, and be the app's own: such a mark does not count (§206)."""
        server = self.app(ONCEMORE_CACHE_LIMIT="1")
        self.mark(f"{server.engine.proc.pid}-1-999999")
        code, r = server.call("/api/transcode", "POST", {"fast": True})
        self.assertEqual(code, 200, r)
        self.assertTrue(self.ended(server, r["job"])["ok"])
        self.assertEqual((self.kept(), self.marks()), (sorted([*self.titles, "1" * 32 + ".mpg"]), []))


class Queued(Outside):
    """Three projects of one title each (a, b, c), of the discs A, B and C: ffmpeg waits at each until the test lets it go."""

    def setUp(self):
        super().setUp()
        self.encoder("if encodes:\n    hold(title)")
        self.dirs = {n: self.show(n, label=n.upper()) for n in "abc"}
        self.server = self.serve(self.dirs["a"])

    def ask(self, what="", status=200, **asked):
        """POST /api/queue…: the queue as it is then (or what is said of a refusal)."""
        code, r = self.server.call("/api/queue" + what, "POST", asked)
        self.assertEqual(code, status, r)
        return r["queue"] if status == 200 else r

    def queue(self):
        return self.server.call("/api/queue")[1]["queue"]

    def states(self):
        return [(e["name"], e["state"]) for e in self.queue()]

    def comes(self, *states):
        """Wait until the queue stands so."""
        until(lambda: self.states() == list(states))


class TestQueue(Queued):
    """Builds of several projects, one after another (§237)."""

    def test_one_after_another(self):
        self.ask(kind="iso", format="dvd", fast=True)                       # (the project that is open; at once)
        self.programs.at("a")
        self.ask(path=self.dirs["b"])
        q = self.ask(path=self.dirs["c"], kind="folder")
        self.assertEqual([(e["name"], e["state"], e["dir"], e["kind"], e["format"], e["fast"]) for e in q],
                         [("A", "running", self.dirs["a"], "iso", "dvd", True), ("B", "waiting", self.dirs["b"], "iso", "dvd", False),
                          ("C", "waiting", self.dirs["c"], "folder", "dvd", False)])
        self.assertEqual((q[0]["step"]["step"], q[0]["step"]["item"]), ("encode", "a"))
        a, b, c = (e["id"] for e in q)
        # the job that runs is the queue's, and says so to a page that is opened again; nothing else starts while it runs
        job = self.server.call("/api/state")[1]["job"]
        self.assertEqual((job["kind"], job["queue"]), ("iso", a))
        for what in ("build", "transcode"):
            code, r = self.server.call("/api/" + what, "POST", {"kind": "iso"})
            self.assertEqual((code, r["code"]), (422, "busy"))
        # the one that runs is neither moved nor taken out; C comes before B
        self.assertEqual(self.ask("_move", 422, id=a, step=1)["code"], "queue_not_waiting")
        self.assertEqual(self.ask("_remove", 422, id=a)["code"], "queue_running")
        self.assertEqual([e["name"] for e in self.ask("_move", id=c, step=-1)], ["A", "C", "B"])
        self.programs.go("a")
        self.programs.at("c")
        self.assertEqual(self.states(), [("A", "done"), ("C", "running"), ("B", "waiting")])
        self.assertEqual([e["name"] for e in self.ask("_remove", id=b)], ["A", "C"])
        self.programs.go("c")
        self.comes(("A", "done"), ("C", "done"))
        made = [e["output"] for e in self.queue()]
        self.assertEqual(made, [os.path.join(self.dirs["a"], "output", "A.iso"), os.path.join(self.dirs["c"], "output", "C", "VIDEO_TS")])
        self.assertTrue(all(map(os.path.exists, made)))
        # (B was never begun; a fast build has one pass, the other two)
        self.assertEqual(self.encoded(), ["a", "c"])
        self.assertEqual([["-pass" in x for x in self.programs.calls("ffmpeg", f"media/{t}.mp4") if "-progress" in x] for t in "ac"],
                         [[False], [True, True]])
        self.assertIsNone(self.server.call("/api/state")[1]["job"])
        self.assertEqual(self.ask("_clear"), [])

    def test_a_build_that_fails_or_is_stopped(self):
        """The next one begins all the same."""
        self.encoder("if encodes and title == 'a':\n    fails('a.mp4: no such luck')\nif encodes:\n    hold(title)")
        self.ask(path=self.dirs["b"])
        self.programs.at("b")
        self.ask(path=self.folder({"disc": {"label": "BROKEN"}}))           # (no titles: no project)
        self.ask(path=self.dirs["a"])
        b = self.ask(path=self.dirs["c"])[0]["id"]
        self.ask("_cancel", id=b)
        self.programs.at("c")
        self.assertEqual(self.states(), [("B", "cancelled"), ("BROKEN", "failed"), ("A", "failed"), ("C", "running")])
        self.assertFalse(runs(self.programs.pid("ffmpeg", "media/b.mp4")))
        _, broken, a, _ = self.queue()
        self.assertEqual((broken["code"], a["code"]), ("schema_invalid", "tool_failed"))
        self.assertIn("title a", a["error"])
        self.assertEqual(self.ask("_cancel", 422, id=b)["code"], "queue_not_running")
        self.programs.go("c")
        self.comes(("B", "cancelled"), ("BROKEN", "failed"), ("A", "failed"), ("C", "done"))
        self.assertEqual([os.path.exists(os.path.join(self.dirs[n], "output", n.upper() + ".iso")) for n in "abc"], [False, False, True])

    def test_refused(self):
        self.assertEqual(self.ask("", 422, kind="disc")["code"], "queue_burn")
        self.assertEqual(self.ask("", 422, path=self.folder())["code"], "queue_no_project")
        self.ask("", 400, kind="dvd")
        self.ask("", 400, format="vhs")
        for what in ("_move", "_remove", "_cancel"):
            self.assertEqual(self.ask(what, 422, id="nope", step=1)["code"], "queue_gone")
        self.assertEqual((self.queue(), self.programs.calls("ffmpeg")), ([], []))

    def test_changed_sound_in_a_waiting_job(self):
        self.ask(format="web", fast=True)
        self.programs.at("a")
        folder = self.dirs["b"]
        path = os.path.join(folder, "project.oncemore.json")
        shutil.copyfile(os.path.join(folder, "media", "b.mp4"), os.path.join(folder, "media", "other.mp4"))
        with open(path, encoding="utf-8") as f:
            p = json.load(f)
        tracks = [{"source": "media/b.mp4"}, {"source": "media/other.mp4"}]
        p["titles"][0]["audio_tracks"] = tracks
        with open(path, "w", encoding="utf-8") as f:
            json.dump(p, f)
        self.ask(path=folder, format="mp4", fast=True, choices={"audio": {"b": 1}})
        tracks.reverse()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(p, f)
        self.programs.go("a")
        self.comes(("A", "done"), ("B", "failed"))
        self.assertIn("audio tracks changed", self.queue()[-1]["error"])

    def test_web_and_mp4_are_folders(self):
        self.ask(format="web", kind="iso", fast=True)
        self.programs.at("a")
        q = self.ask(path=self.dirs["b"], format="mp4", fast=True)
        self.assertEqual([(e["format"], e["kind"]) for e in q], [("web", "folder"), ("mp4", "folder")])
        self.programs.go("a")
        self.programs.go("b")
        self.comes(("A", "done"), ("B", "done"))
        self.assertEqual([os.path.relpath(e["output"], e["dir"]) for e in self.queue()],
                         ["output/A_web/index.html", "output/B_mp4"])

    def test_after_a_build_that_was_started(self):
        """Start, while builds are added: the first of them begins when that build ends."""
        code, r = self.server.call("/api/build", "POST", {"kind": "iso", "fast": True})
        self.assertEqual(code, 200, r)
        self.programs.at("a")
        self.assertEqual([e["state"] for e in self.ask(path=self.dirs["b"])], ["waiting"])
        self.assertEqual(self.programs.calls("ffmpeg", "media/b.mp4"), [])
        self.programs.go("a")
        self.programs.at("b")
        self.assertEqual((self.states(), self.job(self.server, r["job"])["ok"]), ([("B", "running")], True))


# the app's window beside the page: what the page tells it
WINDOW = """window.told = []; window.webkit = { messageHandlers: { oncemoreNotify: { postMessage: (m) => window.told.push(JSON.parse(m)) } } };"""


class TestQueuePage(Queued):
    def test_mp4_duplicate_and_remove_from_summary(self):
        with self.page(self.server) as page:
            page.evaluate("oncemoreCommand('win_build')")
            page.select_option("#bformat", "mp4")
            page.click("#queue-add")
            page.locator("#queue-box .q-running").wait_for()
            self.assertIn("1 running", page.inner_text("#queue-view"))
            replies = []
            page.once("dialog", lambda d: replies.append(d.message))
            page.click("#queue-add")
            page.wait_for_function("() => document.querySelector('#queue-add') && !document.querySelector('#queue-add').disabled")
            self.assertTrue(replies and "MP4" in replies[0], replies)
            page.locator("#queue-box .q-waiting").wait_for()
            page.click("#queue-undo")
            page.locator("#queue-box .q-waiting").wait_for(state="detached")
            self.assertEqual(len(self.queue()), 1)
            page.select_option("#bformat", "web")
            page.click("#queue-add")
            page.locator("#queue-box .q-waiting").wait_for()
            self.assertIn("1 waiting", page.inner_text("#queue-view"))
            page.click("#queue-undo")
            page.locator("#queue-box .q-waiting").wait_for(state="detached")
            self.assertEqual(self.states(), [("A", "running")])
            self.programs.go("a")
            page.locator("#queue-box .q-done").wait_for()

    def test_the_queue_in_the_build_panel(self):
        with self.page(self.server) as page:
            page.evaluate(WINDOW)
            page.add_init_script(WINDOW)
            page.evaluate("oncemoreCommand('win_build')")
            page.locator("#queue-box", has_text="Nothing waits").wait_for()
            page.check("#sidebar input[name=kind][value=disc]")             # (a burn cannot wait: someone has to change the disc)
            self.assertTrue(page.is_disabled("#queue-add"))
            page.check("#sidebar input[name=kind][value=iso]")
            page.click("#queue-add")
            page.locator("#queue-box .q-running", has_text="A").wait_for()
            self.assertEqual(page.evaluate("oncemoreBusy()"), "Building the projects in the queue")
            page.click("#queue-other")
            page.fill("#fb-path", self.dirs["b"])
            page.locator("#fb-path").dispatch_event("change")
            page.click("#fb-ok")
            page.locator("#queue-box .q-waiting", has_text="B").wait_for()
            # the page opened again: the queue is there, and A is no build that was started here
            self.programs.at("a")
            page.reload()
            page.wait_for_function("() => typeof S === 'object' && S.project && window.oncemoreCommand")
            page.evaluate("oncemoreCommand('win_build')")
            page.locator("#queue-box .q-waiting", has_text="B").wait_for()
            self.assertEqual((page.locator("#queue-box .q-running").count(), page.evaluate("S.job")), (1, None))
            self.programs.go("a")
            page.locator("#queue-box .q-done", has_text="A").wait_for()
            self.programs.go("b")
            page.locator("#queue-box .q-done", has_text="B").wait_for()
            page.wait_for_function("() => oncemoreBusy() === null")
            # the end of each is told once, however often the queue is read
            page.evaluate("loadQueue()")
            self.assertEqual(page.evaluate("told"), [{"title": "A build in the queue is done", "body": n} for n in "AB"])
            page.click("#queue-clear")
            page.locator("#queue-box", has_text="Nothing waits").wait_for()
            self.assertEqual(self.queue(), [])


class TestBuildPage(Building, Burning):
    """The Build panel: a build that goes on, is stopped or fails, and the disc written from it."""

    def setUp(self):
        super().setUp()
        self.server = self.app()

    @contextlib.contextmanager
    def panel(self, lang="en-US"):
        with self.page(self.server, lang) as page:
            if not MAC:
                # (Linux finds its writers in /sys, where a test can put none)
                page.route("**/api/drives", lambda route: route.fulfill(json={"drives": [{"device": d, "name": d} for d in DRIVES]}))
            page.click("[data-lt=build]")
            page.evaluate("S.buildFast = true")
            yield page

    def test_a_build_that_is_stopped(self):
        """The time gone by and what is left of it; Cancel asks first."""
        # (the time left is said once two readings of the progress are there)
        self.encoder("if encodes and title == 'a':\n    say('out_time_us=60000\\nprogress=continue')\n    time.sleep(1)\n"
                     "    hold('a', lambda: say('out_time_us=120000\\nprogress=continue'))")
        with self.panel() as page:
            page.click("#start")
            page.locator("#job-times", has_text=re.compile(r"^\d+:\d\d elapsed · (about \d+ min|less than a minute) left$")).wait_for()
            pid = self.programs.pid("ffmpeg", "media/a.mp4")
            page.click("#cancel-job")
            page.locator(".job-ask-text", has_text="Titles already encoded are kept").wait_for()
            page.click("#job-ask-no")
            self.assertTrue(runs(pid) and page.is_enabled("#cancel-job"))
            page.click("#cancel-job")
            page.click("#job-ask-yes")
            page.locator(".result-err h2", has_text="Stopped").wait_for()
            self.assertEqual((page.locator("#cancel-job").count(), page.locator("#start").is_enabled(), runs(pid)), (0, True, False))
        self.assertEqual(tree(self.out), {"MY.iso": b"GOOD"})

    def test_why_it_failed(self):
        """A full disk, and a writer without a blank disc: said as what they are, with what to do, in the page's language."""
        for lang, full, room, failed, blank in (
                ("en-US", "The disk is full", "Make room on the disk", "Burning failed", "Insert a new blank disc"),
                ("ja-JP", "ディスクの空きがありません", "ディスクの空きを作って", "書き込みに失敗しました", "新しい空のディスク")):
            with self.subTest(lang), self.panel(lang) as page:
                self.back()
                self.encoder("if encodes and title == 'b':\n    fails('b.mpg: No space left on device')")
                page.click("#start")
                page.locator("#build-error", has_text=full).wait_for()
                self.assertIn(room, page.inner_text("#build-error-hint"))
                self.assertEqual(tree(self.out), {"MY.iso": b"GOOD"})
                # to a disc: the image is made, and then there is no blank disc
                self.encoder()
                self.writes(no_disc())
                page.check("input[name=kind][value=disc]")
                page.locator(f"#recorder-pick option[value='{DRIVES[1]}']").wait_for(state="attached")
                page.select_option("#recorder-pick", DRIVES[1])
                page.click("#start")
                page.locator("#build-error-head", has_text=failed).wait_for()
                self.assertIn(blank, page.inner_text("#build-error-hint"))
                self.assertEqual(self.burns()[-1], (self.iso, DRIVES[1], None, False))
                # only the writing is done again, from the button beside it
                self.programs.forget("ffmpeg")
                self.writes("burned()")
                page.click("#burn-again")
                page.click("#bi-go")
                page.locator("#bi-state", has_text="✓").wait_for()
                self.assertEqual((self.burns()[-2:], self.encoded()), (2 * [(self.iso, DRIVES[1], None, False)], []))


if __name__ == "__main__":
    unittest.main()
