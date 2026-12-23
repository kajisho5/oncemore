"""`transcode: "auto"` (DECISIONS §502): a video that is right for the disc goes on as it is, on real files and discs."""

import os
import shutil
import unittest

from oncemore import discread

from . import bluray_sim
from .engine20 import Case

LIBBLURAY = bluray_sim.load_library()
# an editor's Blu-ray video: H.264 High 4.1, a key frame every second
BD = ("-c:v", "libx264", "-preset", "ultrafast", "-profile:v", "high", "-level", "4.1", "-bf", "2", "-g", "24", "-keyint_min", "24",
      "-sc_threshold", "0", "-pix_fmt", "yuv420p", "-c:a", "aac")


class Auto(Case):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = cls.enterClassContext(_tmp())
        make = lambda name, size, seconds, *more, rate="24000/1001": cls.ffmpeg(
            "-f", "lavfi", "-i", f"testsrc2=size={size}:rate={rate}:duration={seconds}", "-f", "lavfi", "-i", f"sine=duration={seconds}",
            *more, "-shortest", os.path.join(cls.media, name))
        make("good.mp4", "1280x720", 4, *BD, "-b:v", "3M", "-maxrate", "3M", "-bufsize", "3M")
        make("fast.mp4", "1280x720", 4, "-vf", "noise=alls=60:allf=t", *BD, "-b:v", "20M", "-minrate", "20M", "-maxrate", "20M", "-bufsize", "10M")
        make("long.mp4", "1280x720", 4, *(x if x != "24" else "240" for x in BD))
        make("dvd.mpg", "720x480", 4, "-target", "ntsc-dvd", "-aspect", "16:9", "-b:v", "3M", rate="30000/1001")

    def project(self, titles, format="bluray", **bluray):
        """`titles`: (file, the title's settings) each"""
        d = self.folder()
        for f in {f for f, _ in titles if f}:
            os.link(os.path.join(self.media, f), os.path.join(d, f))
        disc = {"label": "AUTO", "standard": "NTSC", "aspect": "16:9", "format": format}
        if format == "bluray":
            disc["bluray"] = {"video": "720", "end_black": 0, **bluray}
        self.write(d, {"version": 1, "disc": disc, "menus": [],
                       "titles": [{"id": f"t{i + 1}", **({"source": f} if f else {}), **more} for i, (f, more) in enumerate(titles)]})
        return d

    def told(self, d, **env):
        return self.events("validate", d, **env)[-1]["auto"]

    def settings(self, d, **env):
        return {k: (v["copy"], v.get("why")) for k, v in self.told(d, **env).items()}

    def packets(self, path):
        """The pictures themselves (a Blu-ray's clock is written in the headers beside them)."""
        out = os.path.join(self.folder(), "v.h264")
        self.ffmpeg("-i", path, "-map", "0:v:0", "-c", "copy", "-bsf:v", "h264_mp4toannexb,filter_units=remove_types=6-9", "-f", "h264", out)
        with open(out, "rb") as f:
            return f.read()

    @staticmethod
    def mp4(d):
        return next(os.path.join(a, f) for a, _, fs in os.walk(os.path.join(d, "web")) for f in fs if f.endswith(".mp4"))

    def build(self, d, *args, **env):
        return self.events("build", d, "-o", os.path.join(d, "out"), "--format", self.read(d)["disc"]["format"], *args, **env)[-1]

    def test_the_right_video_goes_on_as_it_is(self):
        d = self.project([("good.mp4", {"transcode": "auto"}), ("long.mp4", {"transcode": "auto"})])
        before = self.read(d)
        got = self.build(d)
        self.assertEqual({k: (v["copy"], v.get("why")) for k, v in got["auto"].items()}, {"t1": (True, None), "t2": (False, "video")})
        self.assertGreater(got["auto"]["t1"]["bps"], 1_000_000)
        self.assertIn("a group of pictures is ", got["auto"]["t2"]["said"][0])
        streams = os.path.join(d, "out", "BDMV", "STREAM")
        self.assertEqual(self.packets(os.path.join(streams, "00001.m2ts")), self.packets(os.path.join(d, "good.mp4")))
        self.assertNotEqual(self.packets(os.path.join(streams, "00002.m2ts")), self.packets(os.path.join(d, "long.mp4")))
        self.assertEqual(self.read(d), before)   # (what was decided is not written in the project)

    def test_it_is_the_disc_of_true_or_false(self):
        """The same key in the cache: what was made of the one is used for the other."""
        d = self.project([("good.mp4", {"transcode": False}), ("long.mp4", {})])
        self.build(d)
        p = self.read(d)
        p["titles"][0]["transcode"] = p["titles"][1]["transcode"] = "auto"
        self.write(d, p)
        shutil.rmtree(os.path.join(d, "out"))
        said = self.events("build", d, "-o", os.path.join(d, "out"), "--format", "bluray")
        self.assertEqual(sum("unchanged (cached)" in str(e.get("message", "")).lower() for e in said), 2, [e.get("message") for e in said])

    def test_every_setting_that_changes_the_picture_encodes_it(self):
        clip = {"clips": [{"source": "good.mp4"}, {"source": "long.mp4"}]}
        cases = [
            ("good.mp4", {}, None), ("good.mp4", {"fit": "fit"}, None),
            ("good.mp4", {"fit": "fill"}, "fill"), ("good.mp4", {"scan": "progressive"}, "scan"),
            ("good.mp4", {"in": "00:00:01"}, "clips"), (None, clip, "clips"),
            # (a title's own rate is a DVD's: a Blu-ray looks past it)
            ("good.mp4", {"video_bitrate": "3M"}, None),
            # what changes only the sound does not
            ("good.mp4", {"audio": {"gain_db": -6, "delay_ms": 100}}, None),
        ]
        d = self.project([("long.mp4", {})] + [(f, {"transcode": "auto", **more}) for f, more, _ in cases])
        got = self.settings(d)
        for i, (_, more, want) in enumerate(cases):
            with self.subTest(more):
                self.assertEqual(got[f"t{i + 2}"], (want is None, want))
        self.assertNotIn("t1", got)

    def test_a_dvd(self):
        d = self.project([("dvd.mpg", {"transcode": "auto"}), ("good.mp4", {"transcode": "auto"}), ("dvd.mpg", {"transcode": "auto", "video_bitrate": "3M"})], "dvd")
        got = self.told(d)
        self.assertEqual({k: (v["copy"], v.get("why")) for k, v in got.items()}, {"t1": (True, None), "t2": (False, "video"), "t3": (False, "bitrate")})
        self.assertEqual(got["t2"]["said"][0], "the video is h264, not MPEG-2")
        # the same project as a Blu-ray: settled for that disc
        p = self.read(d)
        p["disc"].update(format="bluray", bluray={"video": "720"})
        self.write(d, p)
        self.assertEqual(self.settings(d), {"t1": (False, "video"), "t2": (True, None), "t3": (False, "video")})

    def test_the_step_says_that_the_picture_is_copied(self):
        """Of a DVD's title too, in the build and in Transcode now; before, both gave a rate and a number of passes."""
        d = self.project([("dvd.mpg", {"transcode": "auto"}), ("dvd.mpg", {})], "dvd")
        build = ("build", d, "-o", os.path.join(d, "out"))
        for args, copied, encoded in ((("transcode", d), "Transcoding title 't1' (4.0s, picture copied)", " Mbit/s)"),
                                      (("transcode", d), "Title 't1' already transcoded, picture copied", "'t2' already transcoded"),
                                      (build, "Title 't1' unchanged (cached), picture copied", "'t2' unchanged (cached)"),
                                      ((*build, "--no-cache"), "Encoding title 't1' (4.0s, picture copied)", " Mbit/s, 2-pass)")):
            with self.subTest(copied):
                steps = [e["message"] for e in self.events(*args) if e.get("event") == "step" and e.get("step") == "encode"]
                self.assertEqual(steps[0], copied)
                self.assertTrue(steps[1].endswith(encoded), steps)

    def test_the_room_of_the_disc(self):
        """From the lowest rate up, as long as the others keep their rate."""
        titles = [("fast.mp4", {"transcode": "auto"}), ("good.mp4", {"transcode": "auto"}), ("long.mp4", {})]
        d = self.project(titles)
        env = lambda n: {"ONCEMORE_TEST_BD_CAPACITY": str(n)}
        self.assertEqual(self.settings(d), {"t1": (True, None), "t2": (True, None)})
        # (12 s on 14 MB: about 9 Mbit/s each; the fast one would take from the third)
        self.assertEqual(self.settings(d, **env(14_000_000)), {"t1": (False, "room"), "t2": (True, None)})
        # nothing else to take from, and all fits
        d = self.project(titles[:2])
        self.assertEqual(self.settings(d, **env(14_000_000)), {"t1": (True, None), "t2": (True, None)})
        self.assertEqual(self.settings(d, **env(9_000_000)), {"t1": (False, "room"), "t2": (True, None)})

    def test_the_web_has_a_file_of_its_own(self):
        d = self.project([("good.mp4", {"transcode": "auto"})])
        got = self.events("build", d, "-o", os.path.join(d, "web"), "--format", "web")[-1]
        self.assertTrue(got["ok"], got)
        self.assertNotEqual(self.packets(self.mp4(d)), self.packets(os.path.join(d, "good.mp4")))

    def test_avchd_takes_it_too(self):
        d = self.project([("good.mp4", {"transcode": "auto"}), ("long.mp4", {"transcode": "auto"})])
        got = self.events("build", d, "-o", os.path.join(d, "card"), "--format", "avchd")[-1]
        self.assertEqual({k: (v["copy"], v.get("why")) for k, v in got["auto"].items()}, {"t1": (True, None), "t2": (False, "video")})
        stream = next(os.path.join(a, f) for a, _, fs in os.walk(os.path.join(d, "card")) for f in sorted(fs) if f.lower() in ("00001.mts", "00001.m2ts"))
        self.assertEqual(self.packets(stream), self.packets(os.path.join(d, "good.mp4")))

    def test_whole_frames_that_go_on_as_1080i_are_the_persons_choice(self):
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30000/1001:duration=2", *BD[:-2], os.path.join(d, "a.mp4"))
        self.write(d, {"version": 1, "disc": {"label": "AUTO", "standard": "NTSC", "aspect": "16:9", "format": "bluray"},
                       "menus": [], "titles": [{"id": "t1", "source": "a.mp4", "transcode": "auto"}]})
        self.assertEqual(self.settings(d), {"t1": (False, "headers")})

    def test_film_goes_on_a_1080_line_disc_as_it_is(self):
        """The disc's rate is 29.97, which is 1080i, and the title's 23.976, which is not. The picture's size is left out, as in most projects."""
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=24000/1001:duration=2", "-f", "lavfi", "-i", "sine=duration=2",
                    *BD, "-b:v", "5M", "-maxrate", "5M", "-bufsize", "5M", "-shortest", os.path.join(d, "film.mp4"))
        self.write(d, {"version": 1, "disc": {"label": "AUTO", "standard": "NTSC", "aspect": "16:9", "format": "bluray", "bluray": {"end_black": 0}},
                       "menus": [], "titles": [{"id": "t1", "source": "film.mp4", "transcode": "auto"}]})
        got = self.build(d)
        self.assertEqual((got["auto"]["t1"]["copy"], got["auto"]["t1"].get("why")), (True, None))
        stream = os.path.join(d, "out", "BDMV", "STREAM", "00001.m2ts")
        self.assertEqual(self.packets(stream), self.packets(os.path.join(d, "film.mp4")))
        v = next(x for x in self.probe(stream)["streams"] if x["codec_type"] == "video")
        self.assertEqual((v["width"], v["height"], v["r_frame_rate"]), (1920, 1080, "24000/1001"))
        # the title's Properties ask of it alone, and are told the same
        said = self.serve(d).call("/api/copy_check", "POST", {"project": self.read(d), "title": "t1", "auto": True})[1]["check"]
        self.assertEqual((said["copy"], said.get("why")), (True, None))

    def test_chapters_that_move_are_told(self):
        """A copied picture is entered at its own key frames: 2.5 s is none of them. Who sets `false` or `true` is not told."""
        chapters = {"chapters": ["0", "2.5"]}
        d = self.project([("good.mp4", {"transcode": "auto", "name": "One", **chapters}), ("good.mp4", {"transcode": "auto"}), ("long.mp4", {"transcode": "auto", **chapters}),
                          ("good.mp4", {"transcode": False, **chapters})])
        told = lambda: [w for w in self.events("validate", d)[-1]["warnings"] if "chapters start at" in w]
        self.assertEqual(len(told()), 1)
        self.assertIn("1 title(s) go on the disc as they are (One)", told()[0])
        self.assertIn(told()[0], [e.get("message") for e in self.events("build", d, "-o", os.path.join(d, "out"), "--format", "bluray") if e.get("event") == "log"])
        p = self.read(d)
        p["titles"][1].update(chapters)
        self.write(d, p)
        self.assertIn("2 title(s) go on the disc as they are (One, ...)", told()[0])
        for t in p["titles"]:
            t.pop("chapters", None)
        self.write(d, p)
        self.assertEqual(told(), [])

    def moved(self, titles, chapters, format):
        """How far each chapter of the made disc is from where it was set, the first ones left out; what is said of it."""
        d = self.project([(f, {"transcode": t, "chapters": c}) for (f, t), c in zip(titles, chapters)], format)
        said = self.events("build", d, "-o", os.path.join(d, "out"), "--format", format)
        self.assertIn("up to half a second from where they are set", " ".join(str(e.get("message", "")) for e in said))
        if format == "dvd":
            got = [t["chapters"] for t in discread.read_disc(os.path.join(d, "out", "VIDEO_TS"))]
        else:
            with bluray_sim.Disc(LIBBLURAY, os.path.join(d, "out")) as disc:
                got = [disc.playlist(n + 1)["chapters"] for n in range(len(titles))]
        self.assertEqual([len(x) for x in got], [len(x) for x in chapters], got)
        return [[at - float(c) for at, c in zip(x, y)][1:] for x, y in zip(got, chapters)]

    @unittest.skipUnless(LIBBLURAY, "libbluray not installed")
    def test_they_move_by_half_a_second_at_most(self):
        """Read back from the disc: each at the nearest key frame, after it or before it; encoded, it is where it was set."""
        late, early = ["0", "0.55", "1.55", "2.55"], ["0", "1.45", "2.45", "3.45"]
        moved = self.moved([("good.mp4", "auto"), ("good.mp4", "auto"), ("good.mp4", True)], [late, early, late], "bluray")
        for x, low, high in zip(moved, (.4, -.501, -.042), (.501, -.4, .042)):
            self.assertTrue(all(low <= m <= high for m in x), (x, low, high))

    def test_they_move_less_on_a_dvd(self):
        moved = self.moved([("dvd.mpg", "auto")], [["0", "0.85", "1.5", "2.1"]], "dvd")[0]
        self.assertTrue(all(.2 <= abs(m) <= .31 for m in moved), moved)

    def test_the_app_asks_of_one_title(self):
        d = self.project([("good.mp4", {"transcode": "auto"}), ("long.mp4", {}), ("dvd.mpg", {}), (None, {"clips": [{"source": "good.mp4"}]})])
        server = self.serve(d)
        ask = lambda t, **more: server.call("/api/copy_check", "POST", {"project": self.read(d), "title": t, **more})[1]["check"]
        self.assertEqual(ask("t1", auto=True)["copy"], True)
        self.assertEqual({k: ask("t2", auto=True)[k] for k in ("copy", "why")}, {"copy": False, "why": "video"})
        self.assertEqual(ask("t4", auto=True)["why"], "clips")
        self.assertEqual(ask("t1").keys(), {"copy", "why", "bps"})   # (as 1.6 answers)
        p = self.read(d)
        p["disc"] = {"label": "AUTO", "standard": "NTSC", "aspect": "16:9"}
        self.write(d, p)
        self.assertEqual(ask("t3", auto=True)["copy"], True)
        self.assertIsNone(ask("t3"))
        self.assertEqual(server.call("/api/encode_status", "POST", {"dir": d})[1]["plan"]["auto"]["t1"]["why"], "video")

    def test_1_6_says_that_it_needs_2_0(self):
        self.python_refuses(self.read(self.project([("good.mp4", {"transcode": "auto"})])), "titles[0].transcode")


def _tmp():
    import tempfile
    return tempfile.TemporaryDirectory(prefix="oncemore-auto-")


if __name__ == "__main__":
    unittest.main()
