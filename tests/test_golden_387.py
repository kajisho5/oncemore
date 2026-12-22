"""The reference-output harness, tools/golden.py (DECISIONS §387).

The library fixtures run without ffmpeg and are compared with the manifest
on every computer. The builds' bytes depend on ffmpeg, so the sample
project is built twice as a DVD and twice as a Blu-ray and the two builds
must agree everywhere; with an ffmpeg the manifest has an answer for
(Ubuntu 24.04's, as on CI, and the Mac's once CI's file is merged) they
must also match it. TestOtherComputers covers how such an answer is added.
"""

import concurrent.futures
import copy
import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from unittest import mock

from tests.helpers import ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import golden  # noqa: E402

from oncemore import png4  # noqa: E402


def _recompress(data, level):
    """The same PNG with its pixel data compressed again at `level`, every
    row filtered with Sub (other bytes, same pixels)."""
    pos, chunks, idat = 8, [], b""
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IDAT":
            idat += body
        else:
            chunks.append((kind, body))
    w, h, depth, ctype = struct.unpack(">IIBB", chunks[0][1][:10])
    stride = (w * depth + 7) // 8
    raw = zlib.decompress(idat)
    rows = b""
    for y in range(h):
        line = raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)]
        sub = bytes([line[0]]) + bytes((line[i] - line[i - 1]) & 255 for i in range(1, stride))
        rows += b"\x01" + sub
    body = zlib.compress(rows, level)
    out = b"\x89PNG\r\n\x1a\n"
    for kind, b in chunks[:-1] + [(b"IDAT", body)] + chunks[-1:]:
        out += struct.pack(">I", len(b)) + kind + b + struct.pack(">I", zlib.crc32(kind + b))
    return out


class TestPieces(unittest.TestCase):
    def test_png_compared_by_pixels(self):
        c = png4.Canvas(64, 32)
        c.fill_rect(4, 4, 40, 20, 1)
        pal = [(0, 0, 0, 0), (255, 255, 255, 255)]
        a = png4.encode_indexed_png(c, pal)
        b = _recompress(a, 1)
        self.assertNotEqual(a, b)
        self.assertEqual(golden.png_pixels(a), golden.png_pixels(b))
        c.fill_rect(50, 25, 51, 26, 1)              # one pixel more
        self.assertNotEqual(golden.png_pixels(a), golden.png_pixels(png4.encode_indexed_png(c, pal)))

    def test_paths_and_random_names_replaced(self):
        places = {"/w/build": "<BUILD>", "/w": "<WORK>", "/tmp": "<TEMP>"}
        self.assertEqual(
            golden.normalise("/w/build/.work/a.mpg /w/project /tmp/oncemore-pipe-ab_c1234/t1.m2ts "
                             "/tmp/tmpq9z_x8k7/x /w/builder", places),
            "<BUILD>/.work/a.mpg <WORK>/project <TEMP>/oncemore-pipe-<RANDOM>/t1.m2ts "
            "<TEMP>/tmp<RANDOM>/x <WORK>/builder")

    def test_compare_names_the_file_and_the_command(self):
        want = {"files": {"disc/VIDEO_TS/VTS_01_0.IFO": "a" * 64, "image.iso": "b" * 64},
                "pixels": {"work/menus/main.base.png": "c" * 64},
                "argv": ['["ffmpeg", "-i", "x"]']}
        self.assertEqual(golden.compare("f", want, copy.deepcopy(want)), [])
        got = copy.deepcopy(want)
        got["files"]["disc/VIDEO_TS/VTS_01_0.IFO"] = "d" * 64
        del got["files"]["image.iso"]
        got["pixels"]["work/menus/main.base.png"] = "e" * 64
        got["argv"] = ['["ffmpeg", "-i", "y"]']
        text = "\n".join(golden.compare("f", want, got))
        self.assertIn("files disc/VIDEO_TS/VTS_01_0.IFO", text)
        self.assertIn("files image.iso: missing", text)
        self.assertIn("pixels work/menus/main.base.png", text)
        self.assertIn('-["ffmpeg", "-i", "x"]', text)
        self.assertIn('+["ffmpeg", "-i", "y"]', text)


class TestFixedVersion(unittest.TestCase):
    """The test disc's menu shows oncemore's version; the harness fixes it,
    so that a release does not change the reference outputs (§391)."""

    def test_child_fixes_the_test_discs_version(self):
        from oncemore import cli, discimage, testdisc
        seen = []
        saved = (testdisc.__version__, discimage.write_dvd, discimage.write_bluray)
        try:
            with mock.patch.object(cli, "main", lambda argv: seen.append(testdisc.__version__) or 0):
                self.assertEqual(golden._child(["testdisc"]), 0)
        finally:
            testdisc.__version__, discimage.write_dvd, discimage.write_bluray = saved
        self.assertEqual(seen, [golden.FIXED_VERSION])
        self.assertNotEqual(golden.FIXED_VERSION, saved[0])


class TestLibraryFixtures(unittest.TestCase):
    """No ffmpeg: the same bytes on every computer."""

    def test_library_outputs_match_the_manifest(self):
        manifest = golden.load_manifest()
        names = [n for n, fx in golden.FIXTURES.items() if fx["kind"] == "library"]
        self.assertGreaterEqual(len(names), 6)
        with tempfile.TemporaryDirectory() as d:
            for n in names:
                want = manifest["library"][n]
                got = golden.run_library(n, os.path.join(d, n))
                self.assertEqual(golden.compare(n, want, got), [], n)

    def test_check_exits_1_and_says_what_differs(self):
        manifest = golden.load_manifest()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "manifest.json")
            golden.save_manifest(copy.deepcopy(manifest), path)
            cmd = [sys.executable, os.path.join(ROOT, "tools", "golden.py"), "check",
                   "--only", "lib-vtskit-spu", "lib-png4", "--manifest", path]
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            self.assertIn("2 of 2 fixtures match", p.stdout)
            manifest["library"]["lib-vtskit-spu"]["files"]["buttons.spu"] = "0" * 64
            golden.save_manifest(manifest, path)
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
            self.assertIn("lib-vtskit-spu: files buttons.spu", p.stdout)


    def test_check_counts_a_fixture_once_whatever_its_lines(self):
        # (the commands of one fixture differ: several lines, one fixture)
        names = ["a", "b", "c"]
        args = mock.Mock(manifest="m", jobs=1, strict=False)
        lines = {"a": [], "b": ["b: the ffmpeg / ffprobe commands differ:", "    - x", "    + y"],
                 "c": []}
        out = []
        with mock.patch.object(golden, "ffmpeg_key", return_value="k"), \
             mock.patch.object(golden, "load_manifest", return_value={}), \
             mock.patch.object(golden, "run_fixtures", return_value={n: {} for n in names}), \
             mock.patch.object(golden, "reference", return_value={}), \
             mock.patch.object(golden, "compare", side_effect=lambda n, w, g: lines[n]), \
             mock.patch("builtins.print", side_effect=lambda *a, **k: out.append(" ".join(map(str, a)))):
            self.assertEqual(golden.cmd_check(args, names, "root"), 1)
        self.assertIn("2 of 3 fixtures match (ffmpeg: k)", out)


class TestBuilds(unittest.TestCase):
    """The sample project as a DVD and as a Blu-ray, each built twice."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        names = ("sample-dvd", "sample-bluray")
        jobs = [(n, k) for n in names for k in ("first", "second")]
        with concurrent.futures.ThreadPoolExecutor(4) as ex:
            futs = {j: ex.submit(golden.run_build, j[0], os.path.join(cls.tmp.name, j[1], j[0]))
                    for j in jobs}
            cls.res = {j: f.result() for j, f in futs.items()}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_two_builds_are_the_same(self):
        for n in ("sample-dvd", "sample-bluray"):
            self.assertEqual(golden.compare(n, self.res[(n, "first")], self.res[(n, "second")]), [], n)

    def test_what_is_recorded(self):
        dvd = self.res[("sample-dvd", "first")]
        for f in ("disc/VIDEO_TS/VIDEO_TS.IFO", "disc/VIDEO_TS/VIDEO_TS.BUP",
                  "disc/VIDEO_TS/VTS_01_0.IFO", "disc/VIDEO_TS/VTS_01_1.VOB", "image.iso",
                  "work/titles/t1.mpg", "work/menus/main.mpg", "work/navigation.xml"):
            self.assertIn(f, dvd["files"])
        self.assertIn("work/menus/main.highlight.png", dvd["pixels"])
        bd = self.res[("sample-bluray", "first")]
        for f in ("disc/BDMV/index.bdmv", "disc/BDMV/MovieObject.bdmv",
                  "disc/BDMV/PLAYLIST/00001.mpls", "disc/BDMV/CLIPINF/00001.clpi",
                  "disc/BDMV/STREAM/00001.m2ts", "work/menus/main.ig.sup", "image.iso"):
            self.assertIn(f, bd["files"])
        for r in (dvd, bd):
            argv = [json.loads(a) for a in r["argv"]]
            self.assertTrue(any(a[0] == "ffmpeg" and "-i" in a for a in argv))
            self.assertTrue(any(a[0] == "ffprobe" for a in argv))
            text = "\n".join(r["argv"])
            self.assertNotIn(self.tmp.name, text)
            self.assertNotIn(os.path.realpath(self.tmp.name), text)
            self.assertIn("<PROJECT>/media/sample_a.mp4", text)
            self.assertIn("<BUILD>/.work/", text)

    def test_the_iso_date_is_fixed(self):
        # the primary volume descriptor (sector 16): creation date at 813
        iso = os.path.join(self.tmp.name, "first", "sample-dvd", "disc.iso")
        with open(iso, "rb") as f:
            f.seek(16 * 2048)
            pvd = f.read(2048)
        self.assertEqual(pvd[1:6], b"CD001")
        self.assertEqual(pvd[813:827], b"20000101000000")

    def test_matches_the_manifest_for_this_ffmpeg(self):
        # (on Ubuntu 24.04's ffmpeg, which CI uses, the manifest has an
        # answer; with another ffmpeg the test above is what holds)
        key = golden.ffmpeg_key()
        ref = golden.load_manifest().get("builds", {}).get(key)
        if ref is None:
            return
        for n in ("sample-dvd", "sample-bluray"):
            self.assertEqual(golden.compare(n, ref["fixtures"][n], self.res[(n, "first")]), [], n)


class TestOtherComputers(unittest.TestCase):
    """record --builds-only --out on another computer (CI's Mac), merge here.
    The builds are faked: what is tested is the file and the merge."""

    # a computer no manifest holds: the real Mac's answers are in the
    # manifest (§390), and the merge must leave them alone like the rest
    KEY = "0.0 TestOS fake64"

    @staticmethod
    def fake_build(name, work):
        return {"files": {"disc/VIDEO_TS/VIDEO_TS.IFO": name[:1] * 64, "image.iso": "9" * 64},
                "pixels": {"work/menus/main.base.png": "8" * 64},
                "argv": [json.dumps(["ffmpeg", "-i", f"<PROJECT>/{name}"])]}

    def record(self, out, *only):
        built = []

        def build(name, work):
            built.append(name)
            return self.fake_build(name, work)
        with mock.patch.object(golden, "run_build", build), \
                mock.patch.object(golden, "ffmpeg_key", lambda *a: self.KEY), \
                mock.patch("sys.stdout"):
            rc = golden.main(["record", "--builds-only", "--out", out]
                             + (["--only", *only] if only else []))
        self.assertEqual(rc, 0)
        return built

    def merge(self, path, manifest):
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            return golden.main(["merge", path, "--manifest", manifest])

    def test_record_builds_only_writes_this_computers_answers(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "mac.json")
            before = golden.load_manifest()
            built = self.record(out)
            self.assertEqual(sorted(built), sorted(n for n, fx in golden.FIXTURES.items()
                                                   if fx["kind"] == "build"))
            with open(out) as f:
                data = json.load(f)
            self.assertEqual(data["format"], golden.BUILDS_FORMAT)
            self.assertEqual(list(data["builds"]), [self.KEY])
            self.assertEqual(set(data["builds"][self.KEY]["fixtures"]), set(built))
            self.assertNotIn("library", data)
            self.assertEqual(golden.load_manifest(), before)     # the manifest is left alone

    def test_merge_adds_the_answers_and_keeps_the_rest(self):
        with tempfile.TemporaryDirectory() as d:
            out, manifest = os.path.join(d, "mac.json"), os.path.join(d, "manifest.json")
            golden.save_manifest(golden.load_manifest(), manifest)
            before = golden.load_manifest(manifest)
            self.record(out, "sample-dvd", "sample-bluray")
            self.assertEqual(self.merge(out, manifest), 0)
            after = golden.load_manifest(manifest)
            self.assertEqual(after["library"], before["library"])
            for key in before["builds"]:
                self.assertEqual(after["builds"][key], before["builds"][key])
            mac = after["builds"][self.KEY]
            self.assertEqual(mac["ffmpeg"], self.KEY)
            self.assertEqual(mac["fixtures"]["sample-dvd"], self.fake_build("sample-dvd", None))
            # check then compares a build on that computer with it
            self.assertEqual(golden.compare("sample-dvd", golden.reference(after, "sample-dvd", self.KEY),
                                            self.fake_build("sample-dvd", None)), [])
            # merged again: replaced, not doubled
            self.assertEqual(self.merge(out, manifest), 0)
            self.assertEqual(golden.load_manifest(manifest), after)

    def test_merge_refuses_what_is_not_an_answer(self):
        with tempfile.TemporaryDirectory() as d:
            out, manifest = os.path.join(d, "mac.json"), os.path.join(d, "manifest.json")
            golden.save_manifest(golden.load_manifest(), manifest)
            before = golden.load_manifest(manifest)
            self.record(out, "sample-dvd")
            with open(out) as f:
                good = json.load(f)
            other_date = copy.deepcopy(good)
            other_date["fixed_date"] = "2024-01-01T00:00:00+00:00"
            other_threads = copy.deepcopy(good)
            other_threads["threads"] = 4
            library = copy.deepcopy(good)
            library["builds"][self.KEY]["fixtures"]["lib-png4"] = {"pixels": {}}
            empty_files = copy.deepcopy(good)
            empty_files["builds"][self.KEY]["fixtures"]["sample-dvd"]["files"] = {}
            bad = [other_date, other_threads, library, empty_files, golden.load_manifest(manifest)]
            for k, data in enumerate(bad):
                path = os.path.join(d, f"bad{k}.json")
                with open(path, "w") as f:
                    json.dump(data, f)
                self.assertEqual(self.merge(path, manifest), 2, k)
                self.assertEqual(golden.load_manifest(manifest), before, k)

    def test_ci_records_the_macs_answer(self):
        with open(os.path.join(ROOT, ".github", "workflows", "ci.yml")) as f:
            ci = f.read()
        mac = ci[ci.index("\n  macos:"):ci.index("\n  macos-app:")]
        self.assertIn("python tools/golden.py record --builds-only --out golden-builds-macos.json", mac)
        self.assertIn("actions/upload-artifact@v6", mac)
        self.assertIn("path: golden-builds-macos.json", mac)
        self.assertLess(mac.index("python tools/test_part.py"), mac.index("tools/golden.py record"))


if __name__ == "__main__":
    unittest.main()
