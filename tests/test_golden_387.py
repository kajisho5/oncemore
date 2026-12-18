"""The reference-output harness, tools/golden.py (DECISIONS §387).

The library fixtures run without ffmpeg and are compared with the manifest
on every computer. The builds' bytes depend on ffmpeg, so the sample
project is built twice as a DVD and twice as a Blu-ray and the two builds
must agree everywhere; with the ffmpeg the manifest was recorded with
(Ubuntu 24.04's, as on CI) they must also match it.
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


if __name__ == "__main__":
    unittest.main()
