"""The `oncemore` command is the Rust engine: the archive for Linux, unpacked anywhere and started through a link,
as the Mac app's is (DECISIONS §557)."""
import glob
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import urllib.request

from tests.engine20 import ENGINE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@unittest.skipUnless(ENGINE and shutil.which("ffmpeg"), "needs the Rust engine and ffmpeg")
class Command(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-557-"))
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        subprocess.run(["sh", os.path.join(ROOT, "tools", "linux_package.sh")], check=True, stdout=subprocess.DEVNULL,
                       env=dict(os.environ, ENGINE=os.path.abspath(ENGINE), OUT=os.path.join(cls.dir, "dist")))
        archive, = glob.glob(os.path.join(cls.dir, "dist", "oncemore-linux-*.tar.gz"))
        subprocess.run(["tar", "-xzf", archive, "-C", cls.dir], check=True)
        # (as /usr/local/bin/oncemore is)
        cls.command = os.path.join(cls.dir, "oncemore-link", "oncemore")
        os.makedirs(os.path.dirname(cls.command))
        os.symlink(os.path.join(cls.dir, "oncemore", "bin", "oncemore"), cls.command)
        # (nothing names the page to it; its settings are the test's own)
        cls.env = {k: v for k, v in os.environ.items() if k != "ONCEMORE_GUI_STATIC"}
        cls.env.update(ONCEMORE_CONFIG=os.path.join(cls.dir, "config"), ONCEMORE_UPDATE_AT_START="0")

    def run_it(self, *args):
        r = subprocess.run([self.command, *args], cwd=self.dir, env=self.env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_what_is_in_it(self):
        with open(os.path.join(ROOT, "oncemore", "__init__.py"), encoding="utf-8") as f:
            version = re.search(r'__version__ = "([^"]+)"', f.read())[1]
        self.assertIn(version, self.run_it("--version"))
        for folder, _, names in os.walk(os.path.join(self.dir, "oncemore")):
            self.assertEqual([n for n in names if n.endswith((".py", ".pyc"))], [], folder)

    def test_a_project_and_its_design(self):
        """Its fonts are the ones beside the program, not those of the source tree."""
        d = os.path.join(self.dir, "show")
        self.run_it("init", d)
        for f in glob.glob(os.path.join(self.dir, "oncemore", "Resources", "app", "oncemore", "fonts", "*.ttf")):
            with open(f, "ab") as x:
                x.write(b"of the package")
        self.run_it("design", "make", d, "--design", "curtain")
        fonts = glob.glob(os.path.join(d, "media", "fonts", "*.ttf"))
        self.assertTrue(fonts)
        for f in fonts:
            with open(f, "rb") as x:
                self.assertTrue(x.read().endswith(b"of the package"), f)

    def test_the_page(self):
        d = os.path.join(self.dir, "page")
        os.makedirs(d)
        with open(os.path.join(self.dir, "oncemore", "Resources", "app", "oncemore", "gui", "static", "index.html"), "a", encoding="utf-8") as f:
            f.write("<!-- the package's own -->")
        p = subprocess.Popen([self.command, "gui", d, "--no-browser"], cwd=self.dir, env=self.env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
        try:
            for line in p.stdout:
                m = re.search(r"http://[\d.]+:\d+", line)
                if m:
                    break
            with urllib.request.urlopen(m[0] + "/", timeout=30) as r:
                self.assertIn("the package's own", r.read().decode())
        finally:
            p.terminate()
            p.communicate(timeout=30)


if __name__ == "__main__":
    unittest.main()
