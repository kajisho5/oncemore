"""A DVD's picture copied as it is keeps every key frame as a place to go to (DECISIONS §541)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ENGINE = os.environ.get("ONCEMORE_TEST_ENGINE") or os.environ.get("ONCEMORE_RUST_BIN")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def nav_packs(folder):
    """How many navigation packs the first title has: the places a chapter can stand at."""
    with open(os.path.join(folder, "VIDEO_TS", "VTS_01_1.VOB"), "rb") as f:
        b = f.read()
    return sum(b[i + 14:i + 18] == b"\0\0\1\xbb" and b[i + 38:i + 42] == b"\0\0\1\xbf" for i in range(0, len(b), 2048))


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestCopied(unittest.TestCase):
    def test_every_key_frame_can_be_gone_to(self):
        with tempfile.TemporaryDirectory(prefix="oncemore-copied-") as d:
            # (quiet pictures, several of them in a packet; a key frame every half second)
            made = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=navy:s=720x480:r=30000/1001:d=8",
                    "-c:v", "mpeg2video", "-b:v", "3M", "-maxrate", "8M", "-bufsize", "1835k", "-g", "15", "-bf", "2",
                    "-pix_fmt", "yuv420p", "-aspect", "16:9"]
            subprocess.run(made + ["-f", "vob", os.path.join(d, "a.mpg")], check=True)
            subprocess.run(made + ["-f", "mpeg2video", os.path.join(d, "b.m2v")], check=True)
            engines = {"python": [sys.executable, "-m", "oncemore"]}
            if ENGINE:
                engines["rust"] = [ENGINE, "cli"]
            for source in ("a.mpg", "b.m2v"):
                for name, run in engines.items():
                    with self.subTest(source=source, engine=name):
                        p = os.path.join(d, f"{name}-{source}")
                        os.mkdir(p)
                        shutil.copy(os.path.join(d, source), p)
                        with open(os.path.join(p, "project.oncemore.json"), "w", encoding="utf-8") as f:
                            json.dump({"version": 1, "disc": {"label": "C", "standard": "NTSC", "aspect": "16:9"},
                                       "titles": [{"id": "t", "source": source, "transcode": False,
                                                   "chapters": [0, 1, 2, 3, 4, 5, 6, 7]}]}, f)
                        out = os.path.join(p, "out")
                        r = subprocess.run(run + ["build", p, "-o", out], cwd=ROOT, capture_output=True, text=True)
                        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                        self.assertGreaterEqual(nav_packs(out), 15)


if __name__ == "__main__":
    unittest.main()
