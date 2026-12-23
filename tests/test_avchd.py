"""AVCHD output for an SD card or a USB stick (`build --format avchd`,
DECISIONS §243): the Blu-ray's BDMV as PRIVATE/AVCHD/BDMV with 8.3 names,
the picture capped at AVCHD's 24 Mbit/s, DTS refused, a clip of 4 GiB or
more named for FAT32, and libbluray reading and playing the card's tree."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import avchd, bluray
from oncemore.project import build_project

from .helpers import have, run_cli

try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except Exception:  # pragma: no cover
    LIBBLURAY = None


def project(audio=None):
    return build_project({"version": 1, "disc": {"label": "T", "standard": "NTSC", "aspect": "16:9"},
                          "titles": [{"id": "t", "source": "a.mp4", **({"audio": audio} if audio else {})}]},
                         "/x/project.oncemore.json", check_files=False)


class TestRules(unittest.TestCase):
    def test_names(self):
        self.assertEqual(avchd.name_of("index.bdmv"), "INDEX.BDM")
        self.assertEqual(avchd.name_of("MovieObject.bdmv"), "MOVIEOBJ.BDM")
        self.assertEqual(avchd.name_of("00001.mpls"), "00001.MPL")
        self.assertEqual(avchd.name_of("00002.clpi"), "00002.CPI")
        self.assertEqual(avchd.name_of("00002.m2ts"), "00002.MTS")

    def test_cap(self):
        p = project()
        self.assertEqual(avchd.video_cap(p), int(24_000_000 * 0.9 - p.titles[0].audio_bps))
        # the plan takes the cap below the Blu-ray's 40 Mbit/s
        plan = bluray.plan([(60, 192_000)], float("inf"), max_bps=avchd.video_cap(p))
        self.assertEqual(plan["max_bps"], avchd.video_cap(p))
        self.assertEqual(bluray.plan([(60, 192_000)], float("inf"))["max_bps"], bluray.MAX_VIDEO_BPS)

    def test_dts_refused(self):
        p = project({"codec": "dts"})
        self.assertIn("DTS", avchd.issues(p, {})[0]["message"])
        self.assertEqual(avchd.issues(project(), {}), [])
        # a picture used as it is above the cap
        self.assertEqual(avchd.issues(project(), {"t": 30_000_000})[0]["path"], "titles[0].transcode")

    def test_big_clip_named(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-avchd-big-")
        self.addCleanup(shutil.rmtree, tmp, True)
        bdmv = os.path.join(tmp, "src", "BDMV")
        for sub in ("PLAYLIST", "CLIPINF", "STREAM"):
            os.makedirs(os.path.join(bdmv, sub))
        for name in ("index.bdmv", "MovieObject.bdmv", "PLAYLIST/00001.mpls", "CLIPINF/00001.clpi"):
            open(os.path.join(bdmv, name), "wb").close()
        with open(os.path.join(bdmv, "STREAM", "00001.m2ts"), "wb") as f:
            f.truncate(4 * 2**30)                      # (sparse)
        dest, _, big = avchd.lay_out(bdmv, os.path.join(tmp, "card"))
        self.assertEqual(big, [os.path.join("PRIVATE", "AVCHD", "BDMV", "STREAM", "00001.MTS")])
        self.assertTrue(os.path.isfile(os.path.join(dest, "PLAYLIST", "00001.MPL")))


def make_media(d):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc2=size=640x360:rate=30000/1001:duration=3", "-f", "lavfi", "-i",
                    "sine=f=440:d=3", "-c:v", "mpeg4", "-c:a", "aac", "-shortest",
                    os.path.join(d, "a.mp4")], check=True)
    with open(os.path.join(d, "project.oncemore.json"), "w") as f:
        json.dump({"version": 1, "disc": {"label": "CARD", "standard": "NTSC", "aspect": "16:9"},
                   "titles": [{"id": "t", "source": "a.mp4", "chapters": [0, 1.5]}]}, f)


@unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
class TestBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-avchd-")
        make_media(cls.tmp)
        cls.out = os.path.join(cls.tmp, "card")
        cls.rc, out, err = run_cli("build", cls.tmp, "-o", cls.out, "--format", "avchd", "--fast",
                                   "--json")
        cls.log = out + err

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_tree(self):
        self.assertEqual(self.rc, 0, self.log)
        files = sorted(os.path.relpath(os.path.join(r, f), self.out)
                       for r, _, fs in os.walk(self.out) for f in fs)
        root = os.path.join("PRIVATE", "AVCHD", "BDMV")
        self.assertEqual(files, sorted(os.path.join(root, f) for f in (
            "INDEX.BDM", "MOVIEOBJ.BDM", "PLAYLIST/00001.MPL", "CLIPINF/00001.CPI", "STREAM/00001.MTS",
            "CLIPINF/00002.CPI", "STREAM/00002.MTS",               # (the black after the title, §488)
            "BACKUP/INDEX.BDM", "BACKUP/MOVIEOBJ.BDM", "BACKUP/PLAYLIST/00001.MPL",
            "BACKUP/CLIPINF/00001.CPI", "BACKUP/CLIPINF/00002.CPI")))
        # no folders a Blu-ray has and AVCHD omits, nothing beside PRIVATE
        self.assertEqual(os.listdir(self.out), ["PRIVATE"])
        for omitted in ("JAR", "AUXDATA", "BDJO", "META"):
            self.assertFalse(os.path.exists(os.path.join(self.out, root, omitted)), omitted)

    def test_rate_capped(self):
        rc, out, _ = run_cli("validate", self.tmp, "--format", "avchd", "--json")
        self.assertEqual(rc, 0)
        result = [json.loads(line) for line in out.splitlines() if line.startswith("{")][-1]
        data = result.get("data", result)
        self.assertLessEqual(data["video_bps"], 24_000_000 * 0.9)
        # the clip's own rate under AVCHD's
        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=bit_rate", "-of",
                                "csv=p=0", os.path.join(self.out, "PRIVATE", "AVCHD", "BDMV", "STREAM",
                                                        "00001.MTS")],
                               capture_output=True, text=True, check=True).stdout
        self.assertLess(int(probe.strip()), 24_000_000)

    @unittest.skipUnless(LIBBLURAY, "needs libbluray")
    def test_played_by_libbluray(self):
        with bluray_sim.Disc(LIBBLURAY, os.path.join(self.out, "PRIVATE", "AVCHD")) as d:
            info = d.info()
            pl = d.playlist(1)
            events = d.play()
        self.assertTrue(info["bluray"])
        self.assertEqual(info["hdmv_titles"], 1)
        self.assertEqual(len(pl["chapters"]), 2)
        self.assertNotIn("error", [e[0] for e in events])
        self.assertIn(("title", 1), events)
        self.assertEqual([v for k, v in events if k == "chapter"], [1, 2])


if __name__ == "__main__":
    unittest.main()
