"""A release on the Rust engine carries the source it was built from (§438)."""
import os
import re
import subprocess
import tarfile
import tempfile
import unittest

from tools import source_archive

ROOT = source_archive.ROOT


def text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class SourceArchive(unittest.TestCase):
    def test_archive_holds_the_engine_and_the_libraries(self):
        with tempfile.TemporaryDirectory() as d:
            path = source_archive.write(d)
            self.assertRegex(os.path.basename(path), r"^oncemore-[\d.]+-source\.tar\.gz$")
            with tarfile.open(path) as tar:
                names = {n.split("/", 1)[1] for n in tar.getnames() if "/" in n}
        listed = subprocess.run(["git", "ls-tree", "-r", "--name-only", "HEAD", "rust"],
                                cwd=ROOT, check=True, capture_output=True, text=True).stdout.split()
        self.assertEqual([n for n in listed if n not in names], [])

    def test_every_crate_linked_is_in_the_archive(self):
        # no crate from a registry, and each path dependency is a library
        # whose files the archive is checked for
        self.assertNotIn("source =", text("rust", "Cargo.lock"))
        paths = re.findall(r'path = "vendor/(\w+)/rust"', text("rust", "Cargo.toml"))
        self.assertEqual(sorted(paths), sorted(source_archive.LIBRARIES))

    def test_an_archive_without_a_library_is_refused(self):
        real = source_archive.needed
        source_archive.needed = lambda: real() + ["rust/vendor/none/COPYING"]
        self.addCleanup(setattr, source_archive, "needed", real)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(SystemExit):
                source_archive.write(d)
            self.assertEqual(os.listdir(d), [])

    def test_the_release_attaches_it_and_the_app_points_to_it(self):
        yml = text(".github", "workflows", "release.yml")
        self.assertIn("tools/source_archive.py -o dist/engine-source", yml)
        self.assertEqual(yml.count("name: engine-source"), 2)   # up and down
        self.assertIn("dist/sources/*", yml)
        build = text("macos", "build_app.sh")
        for lib in source_archive.LIBRARIES:
            self.assertRegex(build, rf"for lib in [^;]*\b{lib}\b")
        self.assertIn("Credits.html", build)
        credits = text("macos", "Credits.html")
        self.assertIn("releases/tag/v@VERSION@", credits)
        self.assertIn("docs/REBUILDING.md", credits)
        for readme in ("README.md", "README.ja.md"):
            self.assertIn("oncemore-<version>-source.tar.gz", text(readme))
            self.assertIn("docs/REBUILDING.md", text(readme))


if __name__ == "__main__":
    unittest.main()
