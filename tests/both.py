"""What the tests share that ask both engines the same, each command as a person gives it (DECISIONS §517)."""

import contextlib
import functools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from oncemore.project import PROJECT_FILENAME
from tests.engine20 import ENGINE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def both(test):
    """The test, with each engine."""
    @functools.wraps(test)
    def run(self):
        for engine in ENGINES:
            with self.subTest(engine):
                self.fresh(engine)
                test(self)
    return run


ENGINES = {"python": [sys.executable, "-m", "oncemore"], **({"rust": [os.path.abspath(ENGINE), "cli"]} if ENGINE else {})}


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Engines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kept = tempfile.mkdtemp(prefix="oncemore-517-kept-")
        cls.addClassCleanup(shutil.rmtree, cls.kept, True)
        cls.video = os.path.join(cls.kept, "one.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=2", "-f", "lavfi", "-i", "sine=440:duration=2",
                        "-c:v", "mpeg4", "-c:a", "aac", "-shortest", cls.video], check=True)

    def fresh(self, engine):
        """A project of its own, and the engine its commands are given to."""
        self.engine, self.top = engine, os.path.realpath(tempfile.mkdtemp(prefix="oncemore-517-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.dir = os.path.join(self.top, "show")
        os.makedirs(os.path.join(self.dir, "media"))
        shutil.copy(self.video, os.path.join(self.dir, "media", "t1.mp4"))
        self.file = os.path.join(self.dir, PROJECT_FILENAME)
        self.put({"version": 1, "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
                  "titles": [{"id": "t1", "name": "One", "source": "media/t1.mp4", "end_action": "stop"}]})

    def put(self, project, path=None):
        with open(path or self.file, "w", encoding="utf-8") as f:
            json.dump(project, f)

    def read(self):
        with open(self.file, encoding="utf-8") as f:
            return json.load(f)

    def run_(self, *args, **more):
        return subprocess.run([*ENGINES[self.engine], *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, text=True, cwd=ROOT,
                              timeout=300, env=dict(os.environ, HOME=self.top), **more)

    def refused(self, says, *args):
        """The command is refused in words, before anything is made or changed."""
        was = self.state()
        r = self.run_(*args)
        self.assertNotEqual(r.returncode, 0, (args, r.stdout))
        self.assertIn(says, r.stderr)
        self.assertNotIn("Traceback", r.stderr + r.stdout)
        self.assertEqual(self.state(), was)
        return r

    def state(self):
        """Every file there is, and what is in it."""
        out = {}
        for base, _, names in os.walk(self.top):
            for n in names:
                with contextlib.suppress(OSError), open(os.path.join(base, n), "rb") as f:
                    out[os.path.relpath(os.path.join(base, n), self.top)] = f.read()
        return out
