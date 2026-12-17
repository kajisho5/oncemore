"""The Mac's hardware encoder for a Blu-ray's titles (DECISIONS §235):
disc.bluray.hardware_encoder, the command it builds, where x264 is used
instead (and the warnings that say so), and the read-back that refuses a
picture that is not Blu-ray video. This Linux ffmpeg has no
h264_videotoolbox: `tools.has_encoder` is stood in for, and the commands are
checked as built."""

import json
import os
import re
import unittest
from unittest import mock

from oncemore import bluray, build, encode, tools
from oncemore.errors import OncemoreError
from oncemore.project import build_project

SCHEMAS = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *p)
           for p in (("schema", "project.schema.json"), ("oncemore", "project.schema.json"))]


def project(bd=None, standard="PAL", title=None):
    data = {"version": 1,
            "disc": {"label": "X", "standard": standard, "aspect": "16:9", "format": "bluray",
                     **({"bluray": bd} if bd else {})},
            "titles": [dict({"id": "one", "source": "a.mp4", "chapters": [0, 1]}, **(title or {}))]}
    return build_project(data, "/x/project.oncemore.json", check_files=False)


INFO = {"has_video": True, "duration": 2.0, "width": 1920, "height": 1080, "sar": 1,
        "fps": 25.0, "codec": "h264", "has_audio": True, "interlaced": False,
        "audio": [{"index": 1, "channels": 2, "sample_rate": 48000, "codec": "aac"}]}


def command(p, have=True, max_bps=20_000_000):
    got = []
    with mock.patch.object(tools, "has_encoder", return_value=have), \
            mock.patch.object(encode, "run_ffmpeg", side_effect=lambda a, *k, **kw: got.append(a)):
        bluray.encode_title(p.titles[0], INFO, p.disc, max_bps, "/tmp/x.m2ts", "/tmp",
                            probes={"/x/a.mp4": INFO})
    return got[0]


def opt(cmd, name):
    return cmd[cmd.index(name) + 1]


class TestSetting(unittest.TestCase):
    def test_default_off(self):
        self.assertFalse(project().disc.bluray_hardware)
        self.assertTrue(project({"hardware_encoder": True}).disc.bluray_hardware)

    def test_schema(self):
        for path in SCHEMAS:
            with open(path) as f:
                bd = json.load(f)["$defs"]["disc"]["properties"]["bluray"]["properties"]
            self.assertEqual(bd["hardware_encoder"]["type"], "boolean", path)
            self.assertIs(bd["hardware_encoder"]["default"], False, path)


class TestCommand(unittest.TestCase):
    def test_x264_unless_asked(self):
        # (a project without the key: x264 as before, even where VideoToolbox is)
        cmd = command(project({"video": "720"}))
        self.assertEqual(opt(cmd, "-c:v"), "libx264")
        self.assertIn("bluray-compat=1", opt(cmd, "-x264-params"))

    def test_hardware_720(self):
        cmd = command(project({"video": "720", "hardware_encoder": True}))
        self.assertEqual(opt(cmd, "-c:v"), "h264_videotoolbox")
        self.assertNotIn("-x264-params", cmd)
        self.assertNotIn("-crf", cmd)
        self.assertNotIn("-preset", cmd)
        self.assertEqual(opt(cmd, "-profile:v"), "high")
        self.assertEqual(opt(cmd, "-level"), "41")
        self.assertEqual(opt(cmd, "-maxrate"), "20000000")
        self.assertEqual(opt(cmd, "-b:v"), "15000000")
        self.assertEqual(opt(cmd, "-bufsize"), str(bluray.VBV_BUFFER))
        self.assertEqual(opt(cmd, "-g"), "50")            # (720p 50: a key frame every second)
        self.assertEqual(opt(cmd, "-bf"), "0")
        self.assertEqual(opt(cmd, "-r"), "50/1")
        self.assertEqual(opt(cmd, "-pix_fmt"), "yuv420p")
        self.assertEqual(opt(cmd, "-force_key_frames"), "1.000000")   # (the chapter)

    def test_missing_encoder_falls_back(self):
        cmd = command(project({"video": "720", "hardware_encoder": True}), have=False)
        self.assertEqual(opt(cmd, "-c:v"), "libx264")

    def test_1080i_uses_x264(self):
        p = project({"hardware_encoder": True})
        self.assertEqual(bluray.hardware_blocked(p.titles[0], p.disc), "interlaced")
        self.assertEqual(opt(command(p), "-c:v"), "libx264")

    def test_film_at_1080_uses_it(self):
        # (23.976 film goes on a 1080 disc as 1080p: build.inspect's video_mode)
        p = project({"hardware_encoder": True}, standard="NTSC")
        p.titles[0].video_mode = "pulldown"
        self.assertIsNone(bluray.hardware_blocked(p.titles[0], p.disc))

    def test_copied_picture(self):
        p = project({"video": "720", "hardware_encoder": True})
        p.titles[0].bd_copy = True
        self.assertEqual(bluray.hardware_blocked(p.titles[0], p.disc), "copy")
        self.assertFalse(bluray.hardware_for(p.titles[0], p.disc))


class TestWarnings(unittest.TestCase):
    def test_missing(self):
        codes = {}
        with mock.patch.object(tools, "has_encoder", return_value=False):
            w = build._hardware_notes(project({"hardware_encoder": True}), codes)
        self.assertEqual(len(w), 1)
        self.assertEqual(codes[w[0]]["code"], "bd_hw_missing")

    def test_interlaced(self):
        codes = {}
        with mock.patch.object(tools, "has_encoder", return_value=True):
            w = build._hardware_notes(project({"hardware_encoder": True}), codes)
            self.assertEqual([codes[x]["code"] for x in w], ["bd_hw_interlaced"])
            self.assertEqual(build._hardware_notes(
                project({"hardware_encoder": True, "video": "720"}), {}), [])

    def test_app_strings(self):
        path = os.path.join(os.path.dirname(SCHEMAS[1]), "gui", "static", "app.js")
        with open(path, encoding="utf-8") as f:
            js = f.read()
        for key in ("warn_bd_hw_missing", "warn_bd_hw_interlaced", "err_bd_hw_bad", "bd_hw",
                    "bd_hw_hint"):
            self.assertEqual(len(re.findall(rf"(?:^|[{{,\s]){key}:\s*\"", js, re.M)), 2, key)
        self.assertIn('data-k="bluray.hardware_encoder"', js)


class TestCacheKey(unittest.TestCase):
    def test_key_only_when_used(self):
        p = project({"video": "720"})
        self.assertEqual(build._bd_hw_key(p, p.titles[0]), {})
        p = project({"video": "720", "hardware_encoder": True})
        with mock.patch.object(tools, "has_encoder", return_value=True):
            self.assertEqual(build._bd_hw_key(p, p.titles[0]), {"encoder": "videotoolbox"})
        with mock.patch.object(tools, "has_encoder", return_value=False):
            self.assertEqual(build._bd_hw_key(p, p.titles[0]), {})


class TestReadBack(unittest.TestCase):
    GOOD = {"codec": "h264", "profile": "High", "level": 41, "pix_fmt": "yuv420p",
            "width": 1280, "height": 720}

    def check(self, info, gop=50, slices=4):
        p = project({"video": "720", "hardware_encoder": True})
        return bluray.check_hardware_output(p.titles[0], "/tmp/x.m2ts", p.disc, 20_000_000,
                                            probe=lambda path: info, gop=gop, slices=slices)

    def test_good(self):
        self.assertEqual(self.check(self.GOOD, slices=1), 1)

    def test_refused(self):
        for change, gop, word in (({"level": 42}, 50, "level"), ({"profile": "Baseline"}, 50, "profile"),
                                  ({"pix_fmt": "yuv422p"}, 50, "4:2:0"), ({}, 120, "group of pictures"),
                                  ({"width": 1920, "height": 1080}, 50, "frame"),
                                  ({"video_bit_rate": 30_000_000}, 50, "Mbit/s")):
            with self.subTest(word=word):
                with self.assertRaises(OncemoreError) as cm:
                    self.check(dict(self.GOOD, **change), gop=gop)
                self.assertEqual(cm.exception.code, "bd_hw_bad")
                self.assertIn(word, cm.exception.message)


if __name__ == "__main__":
    unittest.main()
