"""A long Blu-ray that uses the whole disc (DECISIONS §501), on real discs made with the Rust engine: a disc of 16 MB
stands for the one of 25 GB."""

import json
import os
import re
import shutil
import sys
import time
import unittest
import unittest.mock

from .engine20 import Case

DISC = 16_000_000
ROOM = DISC * 0.97


class WholeDisc(Case):
    """Two titles, the first with four seconds of noise that take as much as they are given."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.media = cls._media = os.path.join(cls.enterClassContext(_tmp()), "media")
        os.makedirs(cls.media)
        src = "testsrc2=size=1280x720:rate=24000/1001:duration={}"
        sound = "sine=frequency=440:duration={}"
        fast = ("-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", "-c:a", "aac")
        cls.ffmpeg("-f", "lavfi", "-i", src.format(12), "-f", "lavfi", "-i", sound.format(12),
                   "-vf", "noise=alls=70:allf=t:enable='gte(t,8)'", *fast, "-shortest", os.path.join(cls.media, "a.mp4"))
        cls.ffmpeg("-f", "lavfi", "-i", src.format(6), "-f", "lavfi", "-i", sound.format(6), *fast, "-shortest",
                   os.path.join(cls.media, "b.mp4"))
        cls.ffmpeg("-f", "lavfi", "-i", src.format(3), "-f", "lavfi", "-i", sound.format(3), *fast, "-shortest",
                   os.path.join(cls.media, "c.mp4"))

    def project(self, titles="ab", fit="disc", **bluray):
        d = self.folder()
        for x in titles:
            os.link(os.path.join(self.media, f"{x}.mp4"), os.path.join(d, f"{x}.mp4"))
        bd = {"video": "720", "end_black": 0, **({"fit": fit} if fit else {}), **bluray}
        self.write(d, {"version": 1, "disc": {"label": "FIT", "standard": "NTSC", "aspect": "16:9", "format": "bluray", "bluray": bd},
                       "menus": [], "titles": [{"id": x, "source": f"{x}.mp4"} for x in titles]})
        return d

    def tools(self):
        """An ffmpeg that writes down what it is told; the environment for it, and what it was told since the last time."""
        d = self.folder()
        real, log, shim = shutil.which("ffmpeg"), os.path.join(d, "log"), os.path.join(d, "ffmpeg")
        with open(shim, "w", encoding="utf-8") as f:
            f.write(f"#!{sys.executable}\nimport json, os, sys\n"
                    f"open({log!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
                    f"os.execv({real!r}, [{real!r}] + sys.argv[1:])\n")
        os.chmod(shim, 0o755)

        def told():
            got = []
            if os.path.exists(log):
                with open(log, encoding="utf-8") as f:
                    got = [json.loads(line) for line in f]
                os.remove(log)
            return [a for a in got if "libx264" in a]
        return {"ONCEMORE_FFMPEG": shim}, told

    def build(self, d, disc=DISC, **env):
        got = self.events("build", d, "-o", os.path.join(d, "out"), "--format", "bluray",
                          **({"ONCEMORE_TEST_BD_CAPACITY": str(disc)} if disc else {}), **env)
        return got[-1]["result"] if "result" in got[-1] else got[-1], got

    @staticmethod
    def said(events):
        return "\n".join(str(e.get("message", "")) for e in events)

    @staticmethod
    def passes(commands):
        return [(a[a.index("-pass") + 1] if "-pass" in a else "-") for a in commands]

    def rate(self, path, start, end):
        """The picture's Mbit/s between two times of a stream."""
        out = self.probe(path, "-select_streams", "v:0", "-show_entries", "packet=pts_time,size")
        zero = min(float(p["pts_time"]) for p in out["packets"])
        return sum(int(p["size"]) for p in out["packets"] if start <= float(p["pts_time"]) - zero < end) * 8 / (end - start) / 1e6

    @staticmethod
    def stream(d, n=0):
        folder = os.path.join(d, "out", "BDMV", "STREAM")
        return os.path.join(folder, sorted(os.listdir(folder))[n])

    def store(self):
        d = os.path.join(self.home()["ONCEMORE_CACHE"])
        return {f: os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(d) for f in fs}

    # -- it does not fit
    def test_a_second_pass_when_it_does_not_fit(self):
        env, told = self.tools()
        plain = self.project(fit=None)
        self.build(plain, **env)
        self.assertEqual(self.passes(told()), ["-", "-"])
        before = os.path.getsize(self.stream(plain)) + os.path.getsize(self.stream(plain, 1))

        d = self.project()
        result, events = self.build(d, **env)
        commands = told()
        self.assertEqual(self.passes(commands), ["1", "1", "2", "2"], self.said(events))
        self.assertRegex(self.said(events), r"Second pass: 0\.0\d\d GB made to fit 0\.01[56]")
        # (the plan's rate is an average here; the most is the format's)
        self.assertRegex(self.said(events), r"video at most \d+\.\d Mbit/s on average and 40\.0 in the busiest scenes")
        self.assertNotIn("video up to", self.said(events))
        # (the same x264, but for how it is told what to aim at: the limits of the format stay)
        first, second = commands[0], commands[2]
        for a in (first, second):
            self.assertEqual(a[a.index("-maxrate") + 1], "40000000")
        self.assertIn("-crf", first)
        self.assertNotIn("-crf", second)
        sizes = [os.path.getsize(self.stream(d, n)) for n in (0, 1)]
        self.assertLessEqual(sum(sizes), DISC)
        self.assertGreater(sum(sizes), 0.9 * ROOM, (sizes, before))
        self.assertGreater(sum(sizes), before)
        self.assertEqual(result["fit"]["second_pass"], True)
        self.assertAlmostEqual(result["fit"]["bytes"], sum(sizes), delta=100_000)
        # the noise has more than a scene may have on the old way, and the rest of the disc pays for it
        self.assertGreater(self.rate(self.stream(d), 8.2, 11.5), 1.3 * self.rate(self.stream(plain), 8.2, 11.5))
        for n, seconds in ((0, 12), (1, 6)):
            v = self.probe(self.stream(d, n))["streams"][0]
            self.assertEqual((v["codec_name"], v["profile"], v["level"], v["width"]), ("h264", "High", 41, 1280))
            self.assertAlmostEqual(float(v["duration"]), seconds, delta=0.1)
        # and nothing of the first pass is left where it only takes room: its notes are kept, its files not
        names = [f for f in self.store() if ".mpg" in f]
        self.assertTrue([f for f in names if re.fullmatch(r"[0-9a-f]{32}-f\d+\.mpg", f)], names)
        old = {f[:32] for f in names if "-f" in f}
        self.assertEqual([f for f in names if f[:32] in old and "-f" not in f], [])

        # built again, nothing is encoded; the page says that the titles are ready
        _, events = self.build(d, **env)
        self.assertEqual(told(), [])
        self.assertIn("Title 'a' unchanged (cached)", self.said(events))
        # one title more: the others need only their second pass again, and only because there is less room for them
        with_c = self.read(d)
        os.link(os.path.join(self.media, "c.mp4"), os.path.join(d, "c.mp4"))
        with_c["titles"].append({"id": "c", "source": "c.mp4"})
        self.write(d, with_c)
        self.build(d, disc=int(DISC * 1.05), **env)
        got = self.passes(told())
        self.assertEqual(got.count("1"), 1, got)
        self.assertLessEqual(sum(os.path.getsize(self.stream(d, n)) for n in range(3)), DISC * 1.05)
        # its notes gone, a title is measured again and the disc is made all the same
        for r, _, fs in os.walk(self.home()["ONCEMORE_CACHE"]):
            for f in fs:
                if f.endswith(".mbtree"):
                    os.remove(os.path.join(r, f))
        self.build(d, disc=int(DISC * 0.85), **env)
        self.assertEqual(sorted(self.passes(told())), ["1"] * 3 + ["2"] * 3)

    def test_the_cache_never_holds_more_than_the_disc(self):
        """The first pass of a title that is already too much is not written on; its second pass is all the same made."""
        env, told = self.tools()
        d = self.project("ab")
        self.cli("transcode", d, ONCEMORE_TEST_BD_CAPACITY=str(DISC), **env)
        self.assertEqual(self.passes(told()), ["1", "1"])
        held = sum(n for f, n in self.store().items() if f.endswith(".mpg"))
        self.assertLessEqual(held, ROOM)
        # what was transcoded ahead is used: the build makes only the second pass
        self.build(d, **env)
        self.assertEqual(self.passes(told()), ["2", "2"])
        self.assertLessEqual(sum(os.path.getsize(self.stream(d, n)) for n in (0, 1)), DISC)
        # and on a disc with room for all, what was not kept is encoded, once
        self.build(d, disc=None, **env)
        self.assertEqual(self.passes(told()).count("2"), 0)

    def test_the_room_for_the_notes_goes_by_the_titles_own_pictures(self):
        """Film on a disc of 29.97 pictures a second has 23.976 to take notes of, not 29.97."""
        def needed(fit):
            d = self.project(fit=fit)
            r = self.cli("build", d, "-o", os.path.join(d, "out"), "--format", "bluray", "--json", ok=False,
                         ONCEMORE_TEST_BD_CAPACITY=str(DISC), ONCEMORE_TEST_FREE_SPACE="1000")
            return next(e["needed"] for e in map(json.loads, r.stdout.splitlines()) if e.get("problem") == "no_space")
        # (what one picture takes: bdfit::NOTES)
        self.assertAlmostEqual((needed("disc") - needed(None)) / (2 * 120 * 68 + 200), 18 * 24000 / 1001, delta=2)

    # -- it fits
    def test_one_pass_when_it_fits(self):
        env, told = self.tools()
        d = self.project("bc")
        result, events = self.build(d, **env)
        self.assertEqual(self.passes(told()), ["1", "1"], self.said(events))
        self.assertIn("Everything fits: no second pass", self.said(events))
        self.assertEqual(result["fit"]["second_pass"], False)

    def test_a_short_disc_is_made_as_before(self):
        """Room for the full rate throughout, a fast build, a card: the same commands with the setting and without."""
        env, told = self.tools()
        for name, args, disc in (("short", (), None), ("fast", ("--fast",), DISC), ("card", ("--avchd",), None)):
            with self.subTest(name):
                got = []
                for fit in ("disc", None):
                    d = self.project("c", fit=fit)
                    fmt = ("avchd",) if name == "card" else ("bluray",)
                    self.cli("build", d, "-o", os.path.join(d, "out"), "--format", *fmt, *[a for a in args if a != "--avchd"], "--no-cache",
                             **({"ONCEMORE_TEST_BD_CAPACITY": str(disc)} if disc else {}), **env)
                    got.append([[x.replace(os.path.realpath(d), "D").replace(d, "D") for x in a] for a in told()])
                self.assertEqual(self.passes(got[0]), ["-"])
                self.assertEqual([_no_folders(a) for a in got[0]], [_no_folders(a) for a in got[1]])

    def test_1_6_says_that_it_needs_2_0(self):
        project = self.read(self.project())
        self.python_refuses(project, "disc.bluray.fit")


class Cache(Case):
    """One size and one limit for everything that is kept to be used again (§501)."""

    def test_the_notes_and_the_other_folders_count(self):
        d = self.folder()
        self.video(os.path.join(d, "a.mp4"), seconds=1)
        self.write(d, {"version": 1, "disc": {"label": "C", "standard": "NTSC", "aspect": "16:9"}, "menus": [],
                       "titles": [{"id": "a", "source": "a.mp4"}]})
        self.cli("transcode", d)
        cache = json.loads(self.cli("cache", d, "--json").stdout.splitlines()[-1])
        store = cache["cache"]
        self.assertEqual(os.path.basename(store), "encode")
        key = "0123456789abcdef" * 2
        now = time.time()

        def file(name, mb, hours):
            path = os.path.normpath(os.path.join(store, name))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.truncate(mb * 1_000_000)          # (no room is taken)
            os.utime(path, (now - hours * 3600,) * 2)
            return path
        notes = [file(f"{key}{x}", 40, 10) for x in (".fit", "-0.log", "-0.log.mbtree")]
        sound, still = file("../sound/m/x.wav", 700, 3), file("../stills/y.png", 600, 2)
        tries = [file(f"../tried/{i:02}.json", 1, 1 + i / 100) for i in range(25)]
        fresh = file("../overlays/z.png", 940, 0)
        files = [os.path.join(r, f) for r, _, fs in os.walk(os.path.dirname(store)) for f in fs]
        size = sum(os.path.getsize(f) for f in files if not f.endswith(".ref"))
        shown = json.loads(self.cli("cache", d, "--json").stdout.splitlines()[-1])
        self.assertEqual((shown["bytes"], shown["entries"]), (size, 1))
        with unittest.mock.patch.dict(os.environ, self.home()):
            app = self.serve(d).call("/api/settings")[1]
        self.assertEqual(app["encode_cache_bytes"], size)

        # a job ends: what was used longest ago goes until the limit is kept, but nothing just used
        os.remove(os.path.join(store, [f for f in os.listdir(store) if f.endswith(".mpg")][0]))
        self.cli("transcode", d, ONCEMORE_CACHE_LIMIT="1")
        self.assertEqual([os.path.exists(f) for f in (*notes, sound, still, fresh)], [False] * 5 + [True])
        # (of the tries never more than twenty)
        self.assertEqual([os.path.exists(f) for f in tries], [True] * 20 + [False] * 5)
        self.cli("clean", d)
        self.assertFalse(os.path.exists(os.path.dirname(store)))


def _no_folders(args):
    return [re.sub(r"/\S*?/(?=[^/]*$)", "", a) for a in args]


def _tmp():
    import tempfile
    return tempfile.TemporaryDirectory(prefix="oncemore-fit-")


if __name__ == "__main__":
    unittest.main()
