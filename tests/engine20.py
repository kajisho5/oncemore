"""What the tests of 2.0's own things share: the Rust engine, started as the Mac app starts it (DECISIONS §491).

A test file of 2.0 is tests/test_2_<what>.py, and its classes come from `Case`. It runs where an engine is named:

    python tools/test_part.py --engine rust/target/release/oncemore-core tests.test_2_<what>
    ONCEMORE_RUST_BIN=rust/target/debug/oncemore-core python -m unittest tests.test_2_<what>

and is skipped elsewhere. With --engine nothing of these files may be skipped, so CI runs every one of them; a class
that needs no page (Playwright) runs on a Mac too.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from oncemore import tools
from oncemore.errors import ProjectError
from oncemore.project import PROJECT_FILENAME, build_project

from . import test_gui

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - optional dev dependency
    sync_playwright = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.environ.get("ONCEMORE_TEST_ENGINE") or os.environ.get("ONCEMORE_RUST_BIN")

# ONCEMORE_TEST_SLOW=700: every answer of the engine reaches the page up to that many milliseconds late, each by
# another time, so they also come in another order: what a busy CI machine does (§460)
LATE = """(ms) => { const ask = window.fetch;
  window.fetch = async (...a) => { const r = await ask(...a);
    if (String(a[0]).includes("/api/")) await new Promise((ok) => setTimeout(ok, Math.random() * ms));
    return r; }; }"""

# what WebKit reports of a request the page left behind as it was opened anew: no error of the page's
LEFT = "due to access control checks."


@unittest.skipUnless(ENGINE, "needs the Rust engine (ONCEMORE_TEST_ENGINE or ONCEMORE_RUST_BIN)")
class Case(unittest.TestCase):
    engine = os.path.abspath(ENGINE) if ENGINE else None

    # -- folders and projects
    def folder(self, project=None):
        """A folder of its own (its real path), with `project` written in it if given."""
        d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-2-"))
        self.addCleanup(shutil.rmtree, d, True)
        if project is not None:
            self.write(d, project)
        return d

    @staticmethod
    def write(folder, project):
        with open(os.path.join(folder, PROJECT_FILENAME), "w", encoding="utf-8") as f:
            json.dump(project, f, ensure_ascii=False, indent=2)

    @staticmethod
    def read(folder):
        with open(os.path.join(folder, PROJECT_FILENAME), encoding="utf-8") as f:
            return json.load(f)

    # -- media
    @staticmethod
    def ffmpeg(*args):
        """Run ffmpeg quietly; its standard output."""
        r = subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-v", "error", "-y", *map(str, args)],
                           stdin=subprocess.DEVNULL, capture_output=True)
        if r.returncode:
            raise AssertionError(f"ffmpeg {' '.join(map(str, args))}\n{r.stderr.decode('utf-8', 'replace')}")
        return r.stdout

    def video(self, path, seconds=2, size="320x180", rate=25, picture="testsrc", sound="sine=frequency=440",
              video=("-c:v", "libx264", "-pix_fmt", "yuv420p"), audio=("-c:a", "aac"), extra=()):
        """A recording made by ffmpeg's own sources; `sound=None` for a silent one without a track."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        src = ["-f", "lavfi", "-i", f"{picture}=size={size}:rate={rate}:duration={seconds}"]
        if sound:
            src += ["-f", "lavfi", "-i", f"{sound}:duration={seconds}"]
        self.ffmpeg(*src, *video, *(audio if sound else ("-an",)), *extra, "-shortest", path)
        return path

    @staticmethod
    def probe(path, *entries):
        """ffprobe's answer as JSON (all streams and the format)."""
        out = subprocess.run([tools.find("ffprobe"), "-v", "error", "-of", "json", "-show_streams", "-show_format", *entries, path],
                             stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout
        return json.loads(out)

    # -- the command line
    def home(self):
        """A config, cache and home folder of this test's own."""
        if not hasattr(self, "_home"):
            self._home = self.folder()
        return {"HOME": self._home, "ONCEMORE_CONFIG": os.path.join(self._home, "config"),
                "ONCEMORE_CACHE": os.path.join(self._home, "cache"),
                "ONCEMORE_TEMPLATES": os.path.join(self._home, "library", "templates"), "ONCEMORE_UPDATE_AT_START": "0"}

    def cli(self, *args, ok=True, cwd=None, timeout=600, **env):
        """`oncemore <args>` with the Rust engine. `ok`: it must end well (None: either way)."""
        r = subprocess.run([self.engine, "cli", *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, cwd=cwd, timeout=timeout, env=dict(os.environ, **self.home(), **env))
        if ok is not None:
            self.assertEqual(r.returncode == 0, ok, f"oncemore {' '.join(map(str, args))}: {r.returncode}\n{r.stdout}\n{r.stderr}")
        return r

    def events(self, *args, **more):
        """The JSON lines a command prints with --json."""
        return [json.loads(line) for line in self.cli(*args, "--json", **more).stdout.splitlines() if line.startswith("{")]

    # -- the Python engine
    def python_refuses(self, project, *where):
        """The Python engine says of the project that it needs 2.0, and names the places."""
        with self.assertRaises(ProjectError) as e:
            build_project(project, "project.oncemore.json", check_files=False)
        self.assertEqual(e.exception.code, "needs_2_0", e.exception)
        self.assertEqual([i["path"] for i in e.exception.issues], list(where))

    # -- the app
    def serve(self, folder):
        """The app's server on the folder: test_gui.GuiServer on the Rust engine (`.call(path, method, body)`)."""
        server = test_gui.GuiServer(folder, self.engine)
        self.addCleanup(server.close)
        return server

    @contextlib.contextmanager
    def page(self, server, lang="en-US", size=(1400, 900), **context):
        """The app's page in a browser. An error in it fails the test; its questions are answered yes."""
        if sync_playwright is None:
            self.skipTest("needs Playwright")
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": size[0], "height": size[1]}, locale=lang, **context)
            errors = []
            page.on("pageerror", lambda e: LEFT in str(e) or errors.append(str(e)))
            page.on("dialog", lambda d: d.accept())
            late = float(os.environ.get("ONCEMORE_TEST_SLOW") or 0)
            if late:
                page.add_init_script(f"({LATE})({late})")
            page.goto(f"{server.base}/#token={server.app.token}")
            page.wait_for_function("() => typeof S === 'object' && S.engine === 'rust'")
            try:
                yield page
            finally:
                browser.close()
            self.assertEqual(errors, [])

    @staticmethod
    def saved(page):
        """Wait until what was changed is in the project file."""
        page.wait_for_function("() => S.saveState === 'saved' && !S.saveTimer")


def main():
    if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
        os.environ["ONCEMORE_RUST_BIN"] = sys.argv.pop(1)
    unittest.main()
