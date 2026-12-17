"""Transcode now for a Blu-ray (DECISIONS §234): a Blu-ray project's titles
are made ahead of the build as the build makes them (subtitles and the
pop-up menu drawn the same way), their status is known without drawing
them, and the build takes them from the encode cache."""

import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import build, report
from oncemore.project import build_project
from oncemore.tools import has_drawtext

from .helpers import have, json_lines


def ffmpeg_has_x264():
    if not have("ffmpeg", "ffprobe"):
        return False
    out = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True,
                         text=True).stdout
    return "libx264" in out


def steps(rep_out):
    return [e["message"] for e in json_lines(rep_out.getvalue()) if e["event"] == "step"]


@unittest.skipUnless(ffmpeg_has_x264(), "needs ffmpeg with libx264 and ffprobe")
class TestBlurayTranscodeNow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not has_drawtext():
            raise unittest.SkipTest("ffmpeg without drawtext")
        cls.tmp = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-bdtx-"))
        d = cls.tmp
        for name, seconds, tone in (("a.mp4", 3, 440), ("b.mp4", 2, 660)):
            subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y",
                            "-f", "lavfi", "-i",
                            f"testsrc2=size=640x360:rate=30000/1001:duration={seconds}",
                            "-f", "lavfi", "-i",
                            f"sine=frequency={tone}:sample_rate=48000:duration={seconds}",
                            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest",
                            os.path.join(d, name)], check=True)
        with open(os.path.join(d, "one.srt"), "w") as f:
            f.write("1\n00:00:00,500 --> 00:00:02,500\nHello\n")
        cls.data = {
            "version": 1,
            "disc": {"label": "BD_TX", "standard": "NTSC", "aspect": "16:9", "format": "bluray",
                     "first_play": "menu:main"},
            "titles": [{"id": "one", "source": "a.mp4", "remote_menu": "pop",
                        "subtitles": [{"file": "one.srt", "lang": "en"}]},
                       {"id": "two", "source": "b.mp4"}],
            "menus": [
                {"id": "main", "buttons": [
                    {"id": "play", "label": "PLAY", "x": 100, "y": 150, "action": "title:one"}]},
                {"id": "pop", "background_color": "#203040", "buttons": [
                    {"id": "two", "label": "SECOND", "x": 100, "y": 380, "action": "title:two"}]}],
        }

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        env = {"ONCEMORE_CONFIG": os.path.join(self.tmp, "config")}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("ONCEMORE_CACHE", None)
        os.environ.pop("ONCEMORE_CACHE_LIMIT", None)
        shutil.rmtree(os.path.join(self.tmp, ".oncemore-cache"), ignore_errors=True)

    def project(self, data=None):
        path = os.path.join(self.tmp, "project.oncemore.json")
        with open(path, "w") as f:
            json.dump(data or self.data, f)
        return build_project(data or self.data, path)

    def reporter(self):
        out = io.StringIO()
        return report.Reporter(json_mode=True, out=out, err=io.StringIO()), out

    def test_transcode_then_build_reuses(self):
        p = self.project()
        self.assertEqual(build.encode_status(p, fast=True), {"one": False, "two": False})
        rep, out = self.reporter()
        res = build.transcode(p, rep, None, fast=True)
        self.assertEqual(res["titles"], {"one": "transcoded", "two": "transcoded"})
        # Blu-ray streams in the cache, not a DVD's program stream
        store = build.encode_cache_dir(p)
        entries = [n for n in os.listdir(store) if n.endswith(".mpg")]
        self.assertEqual(len(entries), 2, entries)
        for n in entries:
            with open(os.path.join(store, n), "rb") as f:
                head = f.read(192 * 2)
            self.assertEqual((head[4], head[196]), (0x47, 0x47), n)     # (BDAV: 192-byte packets)
        # transcoded, said without drawing the subtitles or the pop-up menu
        p = self.project()
        with mock.patch.object(build, "bluray_subtitles", side_effect=AssertionError), \
                mock.patch.object(build.bdmenu, "popup_stream", side_effect=AssertionError):
            self.assertEqual(build.encode_status(p, fast=True), {"one": True, "two": True})
        # again: nothing to do
        rep, out = self.reporter()
        self.assertEqual(build.transcode(self.project(), rep, ["one"], fast=True)["titles"],
                         {"one": "cached"})
        # the build takes both from the cache
        rep, out = self.reporter()
        bd = os.path.join(self.tmp, "out")
        build.build_bluray(self.project(), bd, rep, fast=True)
        said = steps(out)
        self.assertIn("Title 'one' unchanged (cached)", said)
        self.assertIn("Title 'two' unchanged (cached)", said)
        self.assertFalse([s for s in said if s.startswith("Encoding title")], said)

    def test_status_follows_the_subtitles(self):
        rep, _ = self.reporter()
        build.transcode(self.project(), rep, ["one", "two"], fast=True)
        data = json.loads(json.dumps(self.data))
        data["titles"][0]["subtitles"][0]["position"] = "top"
        self.assertEqual(build.encode_status(self.project(data), fast=True),
                         {"one": False, "two": True})
        # back as it was: transcoded again, without encoding anything
        self.assertEqual(build.encode_status(self.project(), fast=True),
                         {"one": True, "two": True})

    def test_unknown_title(self):
        rep, _ = self.reporter()
        with self.assertRaises(build.OncemoreError):
            build.transcode(self.project(), rep, ["nope"], fast=True)


class TestAppOffersIt(unittest.TestCase):
    """The app's Transcode commands and the transcoded marks are a Blu-ray
    project's too (they were left out for one)."""

    def test_app(self):
        path = os.path.join(os.path.dirname(build.__file__), "gui", "static", "app.js")
        with open(path, encoding="utf-8") as f:
            js = f.read()
        status = js[js.index("function refreshEncodeStatus()"):js.index("async function transcode(ids)")]
        self.assertNotIn("isBD()", status)
        for cmd in ("transcode_all: {", "transcode_title: {"):
            line = js[js.index(cmd):].split("\n", 1)[0]
            self.assertNotIn("isBD()", line, cmd)
        menu = js[js.index('label: t("cmd_transcode_title")'):].split("\n", 1)[0]
        self.assertNotIn("isBD()", menu)


if __name__ == "__main__":
    unittest.main()
