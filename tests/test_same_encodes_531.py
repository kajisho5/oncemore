"""An update keeps every encoded video (DECISIONS §531): what the cache keeps is named after a number raised by hand, not after the program,
and what 1.6.33 to 1.6.35 kept is used again."""
import os
import subprocess
import sys
import unittest

from .engine20 import Case, ROOT

sys.path.insert(0, os.path.join(ROOT, "tools"))
import recipe  # noqa: E402

# the engine of 1.6 (kept in the tree as the reference of the Rust one), with the signature the releases had
AS_1_6_35 = ("import sys; from oncemore import build, cli; build._code_signature = lambda: '902373393aaf704a'; sys.exit(cli.main(sys.argv[1:]))")
NAMED = ("-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709")


class TestLookedAt(unittest.TestCase):
    def test_the_modules_are_as_they_were_looked_at(self):
        noted = recipe.noted()
        self.assertEqual(noted["recipe"], recipe.recipe(), "RECIPE was raised: python tools/recipe.py --engine <oncemore-core> --record")
        self.assertEqual(noted["text"], recipe.text(), "a module that encodes was changed since it was last tried whether it still encodes the "
                                                       "same: python tools/recipe.py --engine <oncemore-core>")
        self.assertTrue(noted["titles"])


class TestAnUpdate(Case):
    def test_what_1_6_35_kept_is_used_again(self):
        for fmt in ("dvd", "bluray"):
            with self.subTest(format=fmt):
                d = self.folder({"version": 1, "disc": {"label": "KEPT", "format": fmt, "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
                                 "menus": [], "titles": [{"id": "t1", "source": "media/a.mp4"},
                                                         {"id": "t2", "source": "media/b.mp4", "subtitles": [{"file": "media/s.srt", "lang": "en"}]}]})
                self.video(os.path.join(d, "media", "a.mp4"), rate="30000/1001", extra=NAMED)
                self.video(os.path.join(d, "media", "b.mp4"), rate="24000/1001", extra=NAMED)
                with open(os.path.join(d, "media", "s.srt"), "w", encoding="utf-8") as f:
                    f.write("1\n00:00:00,500 --> 00:00:01,500\nHello\n")
                r = subprocess.run([sys.executable, "-c", AS_1_6_35, "build", d, "-o", os.path.join(d, "old"), "--fast"], cwd=ROOT,
                                   env={**os.environ, **self.home(), "PYTHONPATH": ROOT}, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn("Encoding title 't2'", r.stdout + r.stderr)
                if fmt == "bluray":
                    old = os.path.join(d, "old", "BDMV", "STREAM", "00001.m2ts")
                    with open(old, "rb") as f:
                        opening = f.read(512 * 1024)
                said = self.cli("transcode", d, "--fast").stdout
                self.assertNotIn("Encoding title", said)
                said = self.cli("build", d, "-o", os.path.join(d, "new"), "--fast").stdout
                self.assertNotIn("Encoding title", said)
                if fmt == "bluray":
                    # An updated title must leave the original hard link alone (§597).
                    with open(old, "rb") as f:
                        self.assertEqual(f.read(len(opening)), opening)
                    streams = self.probe(os.path.join(d, "new", "BDMV", "STREAM", "00001.m2ts"))["streams"]
                    video, audio = (next(s for s in streams if s["codec_type"] == kind) for kind in ("video", "audio"))
                    self.assertEqual(audio["start_pts"], video["start_pts"])


if __name__ == "__main__":
    unittest.main()
