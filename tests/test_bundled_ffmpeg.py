"""The Mac app carries its own ffmpeg and ffprobe (DECISIONS §130, §504): built from
pinned sources, put inside the app, used before any other, tested without
Homebrew, and released with its sources."""

import glob
import os
import re
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import tools

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def fake_program(directory, name):
    path = os.path.join(directory, name)
    with open(path, "w") as f:
        f.write("#!/bin/sh\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


class TestFind(unittest.TestCase):
    def setUp(self):
        tools.reset_cache()
        self.addCleanup(tools.reset_cache)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_next_to_the_package_in_the_app(self):
        # Contents/Resources/app/oncemore/tools.py -> Contents/Resources/ffmpeg
        resources = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(tools.__file__))))
        self.assertEqual(tools._BUNDLED_DIR, os.path.join(resources, "ffmpeg"))

    def test_the_apps_own_comes_first(self):
        own = {n: fake_program(self.tmp.name, n) for n in ("ffmpeg", "ffprobe")}
        env = {k: v for k, v in os.environ.items()
               if k not in ("ONCEMORE_FFMPEG", "ONCEMORE_FFPROBE")}
        with mock.patch.object(tools, "_BUNDLED_DIR", self.tmp.name), \
                mock.patch.dict(os.environ, env, clear=True):
            for name in ("ffmpeg", "ffprobe"):
                self.assertEqual(tools.find(name), own[name])

    def test_a_chosen_program_still_wins(self):
        fake_program(self.tmp.name, "ffmpeg")
        chosen = fake_program(tempfile.mkdtemp(dir=self.tmp.name), "my-ffmpeg")
        with mock.patch.object(tools, "_BUNDLED_DIR", self.tmp.name), \
                mock.patch.dict(os.environ, {"ONCEMORE_FFMPEG": chosen}):
            self.assertEqual(tools.find("ffmpeg"), chosen)

    def test_without_one_the_others_are_used(self):
        with mock.patch.object(tools, "_BUNDLED_DIR", os.path.join(self.tmp.name, "none")):
            found = tools.find("ffmpeg")
        self.assertFalse(found and found.startswith(self.tmp.name))


def words(script, name):
    """The words of the list `name` in the build script."""
    return re.search(rf'^ *{name}="([^"$]*)"', script, re.M).group(1).split()


class TestBuild(unittest.TestCase):
    def test_built_from_pinned_sources(self):
        script = read("macos", "build_ffmpeg.sh")
        sources = [l.split() for l in script.split('SOURCES="', 1)[1].split('"', 1)[0].splitlines()
                   if l.strip()]
        self.assertEqual([re.split("[-_]", s[0])[0] for s in sources],
                         ["ffmpeg", "x264", "x265", "zimg", "freetype", "harfbuzz"])
        for file, sha, url in sources:
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
            self.assertTrue(url.startswith("https://"), url)
        self.assertIn('[ "$got" = "$sum" ]', script)

    def test_each_licence_is_in_the_app(self):
        # every library that is built in leaves its licence, and is named in README.txt
        script = read("macos", "build_ffmpeg.sh")
        readme = script.split('/README.txt" <<EOF', 1)[1].split("\nEOF", 1)[0]
        for name, licence in (("FFmpeg", "FFmpeg-COPYING.GPLv2"), ("x264", "x264-COPYING"),
                              ("x265", "x265-COPYING"), ("zimg", "zimg-COPYING"),
                              ("FreeType", "FreeType-GPLv2.TXT"), ("HarfBuzz", "HarfBuzz-COPYING")):
            self.assertRegex(script, rf'cp "\$B/[^\n]*" "\$L/{re.escape(licence)}"')
            self.assertIn(name, readme)
        page = read("macos", "Credits.html")
        for name in ("x264", "x265", "zimg", "FreeType", "HarfBuzz"):
            self.assertIn(name, page)

    def test_the_macs_encoders_and_4k(self):
        # (DECISIONS §504) --disable-autodetect left VideoToolbox out, so the app's
        # "Mac's hardware encoder" had no encoder; x265 only with 10 bits; the disc's
        # rules are looked for in the log, where x265 says that it dropped them
        script = read("macos", "build_ffmpeg.sh")
        for text in ("--enable-libx265", "--enable-libzimg", "--enable-videotoolbox",
                     "-DHIGH_BIT_DEPTH=ON", "h264_videotoolbox hevc_videotoolbox",
                     "uhd-bd=1", 'grep -i "disabled"', "STL_LIBS=-lc++"):
            self.assertIn(text, script)
        self.assertLessEqual({"libx264", "libx265", "mpeg2video", "ac3"},
                             set(words(script, "ENCODERS")))
        # a wrong name in the list of what must be there ends the build
        self.assertRegex(script, r'echo "ffmpeg has no \$what:\$missing" >&2; exit 1')

    def test_every_filter_the_engine_names_is_looked_for(self):
        """A new filter in the Rust engine has to be in the build's check list, or an
        ffmpeg without it would only be noticed by a person making a disc."""
        script = read("macos", "build_ffmpeg.sh")
        listed = words(script, "FILTERS") + words(read("macos", "build_app.sh"), "FILTERS")
        self.assertEqual(len(listed), len(set(listed)))
        shown = subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-filters"],
                               capture_output=True, text=True, check=True).stdout
        known = {l.split()[1] for l in shown.splitlines() if "->" in l and len(l.split()) > 2}
        self.assertIn("scale", known)
        # words of the engine that are also a filter's name, but mean something else there
        other = {"copy", "field", "join", "noise", "subtitles"}
        used = {}
        for path in glob.glob(os.path.join(ROOT, "rust", "src", "**", "*.rs"), recursive=True):
            with open(path, encoding="utf-8") as f:
                # in a graph: after a quote, a comma, a semicolon or a pad's name; before = or ,
                for name in re.findall(r'(?:["\],;])([a-z][a-z0-9_]{1,})(?==[a-z0-9{\'-]|\[|,[a-z0-9]+=)',
                                       f.read()):
                    if name in known and name not in other:
                        used.setdefault(name, os.path.relpath(path, ROOT))
        self.assertGreater(len(used), 40)
        missing = {n: p for n, p in used.items() if n not in listed}
        self.assertEqual(missing, {}, "put these in FILTERS of macos/build_ffmpeg.sh, or of macos/build_app.sh")

    def test_what_oncemore_needs_and_nothing_from_outside(self):
        script = read("macos", "build_ffmpeg.sh")
        for flag in ("--enable-gpl", "--enable-libx264", "--enable-libfreetype",
                     "--enable-libharfbuzz", "--disable-autodetect", "--disable-network",
                     "--enable-static", "--disable-shared"):
            self.assertIn(flag, script)
        self.assertIn("drawtext", script)
        self.assertIn("libx264", script)
        self.assertIn("otool -L", script)          # only macOS's libraries

    def test_inside_the_app(self):
        app = read("macos", "build_app.sh")
        self.assertIn('"$ROOT/macos/build_ffmpeg.sh"', app)
        self.assertIn('"$APP/Contents/Resources/ffmpeg/"', app)
        self.assertIn("licenses", app)
        self.assertNotIn("only need\n# Homebrew", app)

    def test_tested_without_homebrew(self):
        smoke = read("macos", "smoke_test.sh")
        self.assertIn('export PATH="/usr/bin:/bin:/usr/sbin:/sbin"', smoke)
        self.assertIn('cd "$TMP"', smoke)       # the app's package, not the checkout's
        self.assertNotIn("/opt/homebrew", smoke)
        self.assertIn('"/Contents/Resources/ffmpeg/" + name', smoke)
        self.assertIn("--format bluray", smoke)
        for wf in ("ci.yml", "release.yml"):
            text = read(".github", "workflows", wf)
            self.assertNotIn("brew install ffmpeg-full\n", text.split("macos-app:")[-1]
                             if wf == "ci.yml" else text)
            self.assertIn("hashFiles('macos/build_ffmpeg.sh')", text)

    def test_build_tools_only_without_the_cache(self):
        # (DECISIONS §170) the tools to build ffmpeg come after its cache and
        # only on a miss; meson from PyPI, not Homebrew's, whose Python's
        # links clashed with the runner's and failed the 1.6.1 release
        for wf in ("ci.yml", "release.yml"):
            text = read(".github", "workflows", wf)
            self.assertNotIn("brew install meson", text)
            cache = text.index("id: ffmpeg-cache")
            tools = text.index("name: Tools to build the app's ffmpeg")
            self.assertLess(cache, tools, wf)
            self.assertIn("if: steps.ffmpeg-cache.outputs.cache-hit != 'true'",
                          text[tools:tools + 200])
            # (every job that builds it has what x265 and zimg are built with)
            self.assertEqual(text.count("autoconf automake libtool"),
                             text.count("name: Tools to build the app's ffmpeg"), wf)
            self.assertEqual(text.count("command -v cmake > /dev/null || brew install cmake"),
                             text.count("name: Tools to build the app's ffmpeg"), wf)
            self.assertIn('"$RUNNER_TEMP/meson/bin/pip" install --quiet meson', text)

    def test_released_with_its_sources(self):
        rel = read(".github", "workflows", "release.yml")
        self.assertIn("name: ffmpeg-sources", rel)
        self.assertIn("dist/ffmpeg-arm64/sources/*", rel)
        self.assertRegex(rel, r'gh release create "\$TAG" [^\n]*dist/sources/\*')


class TestDocuments(unittest.TestCase):
    def test_the_mac_app_needs_nothing_installed(self):
        en = read("README.md").split("## The Mac app", 1)[1].split("\n## ", 1)[0]
        ja = read("README.ja.md").split("## Mac アプリ", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("brew install", en)
        self.assertNotIn("brew install", ja)
        self.assertIn("build_ffmpeg.sh", en)
        self.assertIn("build_ffmpeg.sh", ja)
        self.assertIn("Mac app carries its own", read("oncemore", "gui", "static", "manual-en.md"))
        self.assertIn("Mac アプリには同梱", read("oncemore", "gui", "static", "manual-ja.md"))
        self.assertTrue(re.search(r"## 130\. ", read("docs", "DECISIONS.md")))


if __name__ == "__main__":
    unittest.main()
