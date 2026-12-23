"""Programs put in the place of the real ones, so that what the Rust engine does with them is asked from outside
(DECISIONS §518).

The engine finds hdiutil, growisofs, caffeinate, open and xdg-open on PATH, and ffmpeg, ffprobe and xorriso at the paths
in ONCEMORE_FFMPEG, ONCEMORE_FFPROBE and ONCEMORE_XORRISO. `Programs` is a folder, first on PATH, for the test's own: each
writes down how it was called and then does what the test wrote for it, a few lines of Python that may use

    args                 the words it was called with
    say(text), err(text) a line on its standard output, on its standard error
    nth(word)            which call this is, of those with `word` in one of their words (1: the first)
    hold(gate)           wait there until the test opens the gate (`Programs.at`, `Programs.go`): a state, never a time
    hold(gate, doing)    the same, and doing() again and again while it waits
    real()               the real program takes its place, with the same words

`Outside` is a test with such programs, and what it asks of the app's jobs. `encoder(does)` stands before ffmpeg while a
title is encoded. A burn is asked of hdiutil on a Mac and of growisofs on Linux: `Burning` gives a test one program for
both, so that the same tests run on both, and says what was burned in the same form.
"""

import contextlib
import json
import os
import shutil
import sys
import tempfile
import time
from unittest import mock

from oncemore import tools

from .engine20 import Case
from .test_burn_drive_477 import PATHS, TWO

MAC = sys.platform == "darwin"
WRITER = "hdiutil" if MAC else "growisofs"
# two writers, as the program of this system names them
DRIVES = PATHS if MAC else ["/dev/sr8", "/dev/sr9"]

HEAD = """#!{python} -IS
import json, os, sys, time
args, here, name, parent = sys.argv[1:], {here!r}, {name!r}, os.getppid()

def say(text):
    print(text, flush=True)

def err(text):
    print(text, file=sys.stderr, flush=True)

def nth(word=""):
    n = 0
    with open(os.path.join(here, name + ".calls"), encoding="utf-8") as f:
        for c in map(json.loads, f):
            n += any(word in a for a in c["args"] or [""])
            if c["pid"] == os.getpid():
                return n

def hold(gate, doing=lambda: None):
    open(os.path.join(here, gate + ".at"), "w").close()
    while not os.path.exists(os.path.join(here, gate + ".go")):
        doing()
        if os.getppid() != parent or not os.path.isdir(here):       # (the engine or the test is gone)
            os._exit(9)
        time.sleep(0.02)

def real():
    os.execv({real!r}, [{real!r}, *args])

with open(os.path.join(here, name + ".calls"), "a", encoding="utf-8") as f:
    f.write(json.dumps({{"pid": os.getpid(), "args": args, "time": time.time()}}) + "\\n")
"""

# what ffmpeg and ffprobe are at work on: `title`, the recording's name (media/<title>.mp4); `made`, the file they make;
# `encodes`, whether it is ffmpeg encoding that title; fails(text): half a file, the text, and an end as of a failure
WORKS = """
title = next((os.path.basename(a).rsplit(".", 1)[0] for a in args if os.sep + "media" + os.sep in a), None)
made, encodes = args[-1], name == "ffmpeg" and "-progress" in args and title is not None

def fails(text):
    with open(made, "wb") as f:
        f.write(b"half")
    err(text)
    sys.exit(1)
"""

# what a writer's program says while it writes and when it is done, and what it was asked for
WRITES = f"""
if {MAC}:
    if args[:2] == ["burn", "-list"]:
        print(LISTED, end="")
        sys.exit()
    image, device = args[1], args[args.index("-device") + 1] if "-device" in args else None
    n = nth("-forceclose")
else:
    device, image = args[args.index("-Z") + 1].split("=", 1)
    n = nth("-Z")

def progress(f):
    size = os.path.getsize(image)
    say(f"PERCENT:{{f * 100:.1f}}" if {MAC} else
        f"{{int(f * size):>12}}/{{size}} ({{f * 100:4.1f}}%) @4.0x, remaining 0:09 RBU  99.8% UBU  37.5%")

def burned():
    progress(1.0)
    say("hdiutil: burn: completed" if {MAC} else f"{{device}}: closing disc")
"""


def no_disc(when="True"):
    """What a writer without a blank disc in it does (`Burning.writes`)."""
    return f"if {when}:\n    err(':-( no media mounted, exiting...')\n    sys.exit(1)\n"


def until(state, seconds=120):
    """Wait until `state()` is true; what it is then. (The seconds are the end of a test that hangs.)"""
    end = time.monotonic() + seconds
    while True:
        now = state()
        if now:
            return now
        if time.monotonic() > end:
            raise AssertionError(f"never: {state.__doc__ or state}")
        time.sleep(0.02)


def runs(pid):
    """Whether a program is still there."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class Programs:
    """The test's own programs: a folder of them, first on PATH while the test runs."""

    def __init__(self, test):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-bin-"))
        test.addCleanup(shutil.rmtree, self.dir, True)
        self.env = mock.patch.dict(os.environ, {"PATH": self.dir + os.pathsep + os.environ.get("PATH", "")})
        self.env.start()
        test.addCleanup(self.env.stop)

    def put(self, name, does="", asked=True):
        """The program `name` does this from now on. (ffmpeg, ffprobe and xorriso before the engine is started, the first
        time; `asked`: False for a program that is there and that the engine is not told of.)"""
        real = tools.find(name) or ""
        path = os.path.join(self.dir, name)
        if name in ("ffmpeg", "ffprobe", "xorriso") and asked:
            var = "ONCEMORE_" + name.upper()
            real = getattr(self, "real_" + name, None) or (os.path.abspath(real) if real else "")
            setattr(self, "real_" + name, real)
            os.environ[var] = path
        with open(path + ".new", "w", encoding="utf-8") as f:
            f.write(HEAD.format(python=sys.executable, here=self.dir, name=name, real=real) + does + "\n")
        os.chmod(path + ".new", 0o755)
        os.replace(path + ".new", path)
        return path

    def calls(self, name, word=""):
        """How it was called, in order: a list of words for each time (`word`: those with it in one of their words)."""
        return [c["args"] for c in self.told(name) if any(word in a for a in c["args"] or [""])]

    def told(self, name):
        try:
            with open(os.path.join(self.dir, name + ".calls"), encoding="utf-8") as f:
                return [json.loads(line) for line in f if line.endswith("\n")]
        except FileNotFoundError:
            return []

    def forget(self, name):
        """As if it had not been called yet."""
        with contextlib.suppress(FileNotFoundError):
            os.remove(os.path.join(self.dir, name + ".calls"))

    def pid(self, name, word=""):
        """The process id of the last call (with `word` in one of its words)."""
        return [c["pid"] for c in self.told(name) if any(word in a for a in c["args"] or [""])][-1]

    def at(self, gate):
        """Wait until a program is at the gate."""
        until(lambda: os.path.exists(os.path.join(self.dir, gate + ".at")))

    def go(self, gate):
        """Open the gate."""
        with open(os.path.join(self.dir, gate + ".go"), "w", encoding="utf-8"):
            pass

    def close(self, gate):
        """The gate as if nobody had been there yet."""
        for end in (".at", ".go"):
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(self.dir, gate + end))


class Outside(Case):
    """A test that asks the engine with programs of its own beside it."""

    def setUp(self):
        self.programs = Programs(self)

    def encoder(self, does="", probe=""):
        """ffmpeg does this first (WORKS, above), and then what it was called for; `probe`: ffprobe."""
        self.programs.put("ffmpeg", WORKS + does + "\nreal()")
        self.programs.put("ffprobe", WORKS + probe + "\nreal()")

    def encoded(self):
        """The titles ffmpeg was asked to encode, each once, in order."""
        out = []
        for args in self.programs.calls("ffmpeg", "-progress"):
            for a in args:
                name = os.path.splitext(os.path.basename(a))[0]
                if os.sep + "media" + os.sep in a and name not in out:
                    out.append(name)
        return out

    def show(self, *titles, seconds=1, label="MY", **disc):
        """A folder with a project of these titles (a and b), each a recording of its own, media/<title>.mp4."""
        titles = titles or ("a", "b")
        folder = self.folder({"version": 1, "disc": {"label": label, "standard": "NTSC", "aspect": "16:9", **disc},
                              "titles": [{"id": t, "source": f"media/{t}.mp4"} for t in titles]})
        for t in titles:
            self.video(os.path.join(folder, "media", t + ".mp4"), seconds, rate=30)
        return folder

    # -- the app
    def job(self, server, job):
        """What a job said until now (GET /api/jobs/<id>)."""
        code, r = server.call(f"/api/jobs/{job}")
        self.assertEqual(code, 200, r)
        return r

    def ended(self, server, job):
        """Wait for the end of a job: all it said."""
        def over():
            r = self.job(server, job)
            return r["done"] and r
        return until(over)

    def said(self, server, job, **event):
        """Wait until a job has said an event with these values: the event."""
        return until(lambda: next((e for e in self.job(server, job)["events"]
                                   if all(e.get(k) == v for k, v in event.items())), None))


class Burning(Outside):
    """A disc writer that writes nothing, and says what the test tells it to: `writes(does)`."""

    def setUp(self):
        super().setUp()
        self.writes("burned()")

    def writes(self, does, listed=TWO):
        """What the writer does from now on: `n`, which burn this is; `device`, `image`, what it was asked for;
        progress(f), burned(), what its program says. (`listed`: the writers a Mac has.)"""
        self.programs.put(WRITER, f"LISTED = {listed!r}\n" + WRITES + does)

    def burner(self, device=""):
        """The process id of the burn started last (on that writer)."""
        return self.programs.pid(WRITER, device or ("-forceclose" if MAC else "-dvd-compat"))

    def burns(self):
        """What was burned: [(the image, the writer, the speed, whether as a test)]."""
        out = []
        for args in self.programs.calls(WRITER):
            if MAC:
                after = {a: args[i + 1] for i, a in enumerate(args[:-1])}
                if "-list" not in args:
                    out.append((args[1], after.get("-device"), after.get("-speed"), "-testburn" in args))
            else:
                device, image = args[args.index("-Z") + 1].split("=", 1)
                out.append((image, device, next((a[7:] for a in args if a.startswith("-speed=")), None), False))
        return out

    def images(self, folder):
        """A DVD's and a Blu-ray's image in the folder, as small as they can be: (their paths)."""
        from .test_burn_image import make_images
        make_images(folder)
        return tuple(os.path.join(folder, n) for n in ("MY_DISC.iso", "MY_DISC_BD.iso"))

    # -- the app
    def burn(self, server, path, ok=True, **asked):
        """POST /api/burn_image: the job's id. (The images are stand-ins: not tried first, §496.)"""
        code, r = server.call("/api/burn_image", "POST", {"try": False, **asked, "path": path})
        self.assertEqual((code == 200), ok, r)
        return r["job"] if ok else (code, r)
