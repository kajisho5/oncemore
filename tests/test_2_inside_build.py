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
import shutil
import signal
import subprocess
import sys
import unittest
from unittest import mock

from .standins import Outside, runs, until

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


if __name__ == "__main__":
    unittest.main()
