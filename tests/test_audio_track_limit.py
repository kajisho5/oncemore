"""How many sound tracks a title may have (DECISIONS §252): 8 on a DVD and
an AVCHD card, 32 on a Blu-ray once the vendored bdmvkit reads a clip's
program map table over several packets (0.11.0); with an older bdmvkit a
Blu-ray keeps 8."""

import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import build
from oncemore import project as P
from oncemore.errors import ProjectError
from oncemore.scaffold import sample_project

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")


def project(fmt, tracks, action=None):
    d = sample_project()
    d["disc"]["format"] = fmt
    d["titles"][0]["audio_tracks"] = [{"lang": "en"} for _ in range(tracks)]
    if action:
        d["menus"][0]["buttons"][0]["action"] = action
    return d


def codes(data):
    try:
        P.build_project(data, "/virtual/project.oncemore.json", check_files=False)
    except ProjectError as e:
        return {i.get("code") or i["message"] for i in e.issues}
    return set()


class TestLimits(unittest.TestCase):
    def test_the_vendored_library_decides_the_blu_ray(self):
        try:
            from oncemore._vendor.bdmvkit.formats import MAX_AUDIO_TRACKS
        except ImportError:
            MAX_AUDIO_TRACKS = 8          # (bdmvkit before 0.11.0)
        self.assertEqual(P.audio_track_limit("bluray"), MAX_AUDIO_TRACKS)
        self.assertEqual([P.audio_track_limit(f) for f in ("dvd", "avchd", "web")], [8, 8, 8])

    def test_dvd_takes_8(self):
        self.assertEqual(codes(project("dvd", 8)), set())
        self.assertEqual(codes(project("dvd", 9)), {"too_many_audio_tracks"})
        # (an audio:9 button on a DVD: there is no such track)
        self.assertIn("no_audio_stream", codes(project("dvd", 8, action="audio:9")))

    @mock.patch.object(P, "BD_AUDIO_TRACKS", 32)
    def test_blu_ray_takes_32(self):
        self.assertEqual(codes(project("bluray", 32, action="audio:32")), set())
        p = P.build_project(project("bluray", 32), "/virtual/project.oncemore.json",
                            check_files=False)
        self.assertEqual(len(p.titles[0].audio_tracks), 32)
        self.assertEqual(codes(project("bluray", 33)), {"must have at most 32 items"})
        self.assertTrue(codes(project("bluray", 32, action="audio:33")))   # (the schema)

    @mock.patch.object(P, "BD_AUDIO_TRACKS", 32)
    def test_a_button_switches_to_track_32(self):
        d = project("bluray", 32)
        d["menus"][0]["buttons"][0]["audio"] = 32
        self.assertEqual(codes(d), set())
        d["menus"][0]["buttons"][0]["audio"] = 33
        self.assertTrue(codes(d))


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestBuiltAs(unittest.TestCase):
    """A Blu-ray project with more than 8 tracks, built as a DVD or for an
    AVCHD card, is stopped before anything is encoded."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-tracks-")
        os.makedirs(os.path.join(cls.tmp, "media"))
        subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=size=320x240:rate=25:duration=1", "-f", "lavfi", "-i",
                        "sine=d=1:r=48000", "-shortest",
                        os.path.join(cls.tmp, "media", "v.mp4")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def issues(self, **kw):
        d = {"version": 1, "disc": {"label": "X", "standard": "PAL", "aspect": "16:9",
                                    "format": "bluray", "first_play": "title:a"},
             "titles": [{"id": "a", "source": "media/v.mp4",
                         "audio_tracks": [{} for _ in range(12)]}]}
        p = P.build_project(d, os.path.join(self.tmp, "project.oncemore.json"))
        try:
            build.inspect(p, prepare=False, **kw)
        except ProjectError as e:
            return {i["path"]: i["message"] for i in e.issues}
        return {}

    @mock.patch.object(P, "BD_AUDIO_TRACKS", 32)
    def test_dvd_and_avchd_refuse_more_than_8(self):
        self.assertNotIn("titles[0].audio_tracks", self.issues(bd=True))
        self.assertIn("a DVD title has at most 8", self.issues()["titles[0].audio_tracks"])
        self.assertIn("an AVCHD title has at most 8",
                      self.issues(bd=True, avchd=True)["titles[0].audio_tracks"])


if __name__ == "__main__":
    unittest.main()
