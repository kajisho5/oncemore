"""The end of a title: the black after it on a Blu-ray, for the players that
cut the end of what they have read (DECISIONS §488), and the build that stops
when what was encoded ends before the title does (§489)."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from oncemore import avchd, bluray, build, encode
from oncemore.errors import OncemoreError, ProjectError
from oncemore.project import load_project
from tests import test_gui
from tests.helpers import have
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except (ImportError, OSError):
    LIBBLURAY = None

SECONDS = 4


def ffmpeg(*args, cwd=None):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, cwd=cwd)


class Told:
    """A reporter that keeps its warnings."""

    def __init__(self):
        self.warned = []

    def warn(self, message, *_):
        self.warned.append(message)

    def __getattr__(self, name):
        return lambda *a, **k: None


def project(folder, titles, fmt="bluray", menus=True, **bd):
    disc = {"label": "END", "standard": "NTSC", "aspect": "16:9", "format": fmt}
    if bd:
        disc["bluray"] = bd
    data = {"version": 1, "disc": disc, "titles": titles}
    if menus:
        data["menus"] = [{"id": "m", "buttons": [
            {"id": f"b{k}", "label": t["id"], "action": f"title:{t['id']}", "x": 100, "y": 200 + 80 * k}
            for k, t in enumerate(titles)]}]
    path = os.path.join(folder, "project.oncemore.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return load_project(path)


def box(kind, size):
    return size.to_bytes(4, "big") + kind


class TestWhichTitles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-end-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        open(os.path.join(self.tmp, "a.mp4"), "wb").close()

    def of(self, ends, **bd):
        return project(self.tmp, [{"id": f"t{k}", "source": "a.mp4", **({"end_action": e} if e else {})}
                                  for k, e in enumerate(ends)], **bd)

    def test_the_ones_a_menu_or_a_stop_follows(self):
        p = self.of(["menu:m", "title:t0", "stop", None])
        # (t1 goes on to t0: black there would be a gap in what plays on)
        self.assertEqual(list(bluray.black_titles(p)), ["t0", "t2", "t3"])
        self.assertEqual(bluray.black_titles(self.of(["menu:m"], end_black=0)), {})
        self.assertEqual(bluray.black_bytes(self.of(["menu:m"], end_black=0)), 0)

    def test_its_bytes_are_in_the_plan(self):
        """As much data as a Blu-ray lets pass: twice the 17 MB a player was
        seen to cut; once for the titles that are alike."""
        one = bluray.black_bytes(self.of(["menu:m"]))
        self.assertGreater(one, 2 * 17_400_000)
        self.assertLess(one, 45_000_000)
        self.assertEqual(bluray.black_bytes(self.of(["menu:m", "stop"])), one)
        self.assertGreater(bluray.black_bytes(self.of(["menu:m"], end_black=20)), 2 * one)

    def test_whole_seconds_from_none(self):
        for n in (0, 1, 60):
            self.assertEqual(self.of(["menu:m"], end_black=n).disc.bluray_end_black, n)
        self.assertEqual(self.of(["menu:m"]).disc.bluray_end_black, 8)
        for bad in (-1, 2.5, "5", None):
            with self.assertRaises(ProjectError) as e:
                self.of(["menu:m"], end_black=bad)
            self.assertIn("disc.bluray.end_black", [i["path"] for i in e.exception.issues])

    def test_an_avchd_card_has_its_own_most(self):
        p = self.of(["menu:m"])
        cap = avchd.video_cap(p)
        self.assertLessEqual(bluray.black_bps(1, cap) + bluray.MENU_AUDIO_BPS, cap)
        self.assertGreater(bluray.black_bps(1, cap), 15_000_000)


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestTheDisc(unittest.TestCase):
    """Two titles back to the menu and one that goes on to the first."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-end-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=1280x720:r=30000/1001:d={SECONDS}", "-f", "lavfi", "-i",
               f"sine=440:d={SECONDS}", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest",
               os.path.join(cls.tmp, "a.mp4"))
        cls.p = project(cls.tmp, [{"id": "t1", "source": "a.mp4", "chapters": [0, 2], "end_action": "menu:m"},
                                  {"id": "t2", "source": "a.mp4", "end_action": "title:t1"},
                                  {"id": "t3", "source": "a.mp4", "end_action": "menu:m"}], end_black=2)
        cls.out = os.path.join(cls.tmp, "out")
        cls.result = build.build_bluray(cls.p, cls.out, Told(), fast=True)
        cls.streams = os.path.join(cls.out, "BDMV", "STREAM")

    def items(self, n):
        """The clips playlist n names, in order."""
        with open(os.path.join(self.out, "BDMV", "PLAYLIST", f"{n:05d}.mpls"), "rb") as f:
            return [m.decode() for m in re.findall(rb"(\d{5})M2TS", f.read())]

    def test_one_black_clip_for_both(self):
        first, second, third = (self.items(k) for k in (1, 2, 3))
        self.assertEqual([len(first), len(second), len(third)], [2, 1, 2])
        self.assertEqual(first[1], third[1])
        self.assertNotIn(first[1], (first[0], second[0], third[0]))

    def test_it_is_black_and_silent_and_full(self):
        path = os.path.join(self.streams, self.items(1)[1] + ".m2ts")
        # (36 Mbit/s for two seconds: what a player reads ahead and may drop)
        self.assertGreater(os.path.getsize(path), 0.9 * 2 * 36_000_000 / 8)
        self.assertLessEqual(os.path.getsize(path), bluray.black_bytes(self.p))
        r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-vf", "signalstats,metadata=print", "-af",
                            "volumedetect", "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
        most = [int(x) for x in re.findall(r"signalstats\.YMAX=(\d+)", r)]
        self.assertGreater(len(most), 55)
        self.assertLessEqual(max(most), 18)                 # (16 is black: one or two steps, which no screen shows)
        # (silence: -91.0 dB is what it says for zeros; a newer ffmpeg decodes AC-3's to one step of 16 bits, -90.3)
        self.assertLessEqual(float(re.search(r"max_volume: (\S+) dB", r)[1]), -90.0)

    def test_it_is_the_same_each_time(self):
        """Two builds of a project are the same disc: x264 with several
        threads made another file of it each time."""
        made = []
        for k in range(3):
            path = os.path.join(self.tmp, f"again{k}.m2ts")
            bluray.encode_black((30000, 1001), 1, self.p.disc, path, self.tmp)
            with open(path, "rb") as f:
                made.append(f.read())
        self.assertTrue(made[0] == made[1] == made[2])

    @unittest.skipUnless(LIBBLURAY, "libbluray not installed")
    def test_a_player_reads_it_as_the_title_s_last_part(self):
        with bluray_sim.Disc(LIBBLURAY, self.out) as disc:
            one, two = disc.playlist(1), disc.playlist(2)
            events = disc.play(keys=["enter"])
        self.assertAlmostEqual(one["duration"], SECONDS + 2, delta=0.1)
        self.assertAlmostEqual(two["duration"], SECONDS, delta=0.1)
        self.assertEqual([round(c) for c in one["chapters"]], [0, 2])           # (none of the black's)
        self.assertNotIn("error", [k for k, _ in events])


@unittest.skipUnless(sync_playwright, "needs playwright")
class TestTheSetting(unittest.TestCase):
    def test_in_the_disc_s_properties(self):
        folder = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-end-"))
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "project.oncemore.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "X", "standard": "NTSC", "aspect": "16:9", "format": "bluray"},
                       "titles": [], "menus": []}, f)
        server = test_gui.GuiServer(folder)
        self.addCleanup(server.close)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{server.base}/#token={server.app.token}")
            until(page, "S.project")
            page.evaluate("() => { LANG = 'ja'; renderAll(); }")
            page.click(".nav-item[data-view=disc]")
            field = page.locator("#inspector [data-k='bluray.end_black']")
            field.wait_for()
            self.assertEqual((field.input_value(), field.get_attribute("placeholder")), ("", "8"))
            of = page.locator("#inspector label", has=page.locator("[data-k='bluray.end_black']"))
            self.assertIn("動画の最後に足す黒い画面", of.inner_text())     # (not タイトル, which reads as a name)
            # (8 is the default and leaves no key; 0 is none at all)
            for typed, kept in (("0", 0), ("12", 12), ("8", None), ("-3", 0), ("", None)):
                field.fill(typed)
                field.press("Tab")
                until(page, f"(S.project.disc.bluray?.end_black ?? null) === {json.dumps(kept)}")
            browser.close()
        self.assertEqual(errors, [])


class TestAFileThatIsCutOff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-end-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def lacks(self, data):
        path = os.path.join(self.tmp, "x")
        with open(path, "wb") as f:
            f.write(data)
        return encode.cut_off(path)

    def test_what_a_file_says_of_its_length(self):
        head = box(b"ftyp", 16) + bytes(8)
        self.assertEqual(self.lacks(head + box(b"mdat", 1000) + bytes(992)), 0)
        self.assertEqual(self.lacks(head + box(b"mdat", 1000) + bytes(300)), 692)
        # (a 64-bit length; one that means "to the end")
        self.assertEqual(self.lacks(head + box(b"mdat", 1) + (5 * 10**9).to_bytes(8, "big")), 5 * 10**9 - 16)
        self.assertEqual(self.lacks(head + box(b"mdat", 0) + bytes(300)), 0)
        # (a camera's own data at the end is no box, whatever length its bytes make)
        self.assertEqual(self.lacks(head + box(b"mdat", 16) + bytes(8) + b"\x7fcam\x01\x02\x03\x04" * 4), 0)
        ebml = b"\x1a\x45\xdf\xa3\x84" + bytes(4) + b"\x18\x53\x80\x67"
        self.assertEqual(self.lacks(ebml + b"\x01" + (600).to_bytes(7, "big") + bytes(500)), 100)
        self.assertEqual(self.lacks(ebml + b"\x01" + (500).to_bytes(7, "big") + bytes(500)), 0)
        self.assertEqual(self.lacks(ebml + b"\x01" + b"\xff" * 7 + bytes(500)), 0)      # (written as it played)
        for data in (b"", b"\x1a\x45", bytes(100), b"\x47" + bytes(187)):
            self.assertEqual(self.lacks(data), 0)
        self.assertEqual(encode.cut_off(self.tmp), 0)
        self.assertEqual(encode.cut_off(os.path.join(self.tmp, "none")), 0)


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestTheGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-end-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30000/1001:d=6", "-f", "lavfi", "-i", "sine=440:d=6",
               "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", "-movflags", "+faststart",
               "whole.mp4", cwd=cls.tmp)
        ffmpeg("-i", "whole.mp4", "-c", "copy", "whole.mkv", cwd=cls.tmp)
        for name in ("mp4", "mkv"):
            with open(os.path.join(cls.tmp, f"whole.{name}"), "rb") as f:
                data = f.read()
            with open(os.path.join(cls.tmp, f"cut.{name}"), "wb") as f:
                f.write(data[:len(data) * 7 // 10])
        # a sound that goes on after its picture, and a last picture that stays
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=3", "-f", "lavfi", "-i", "sine=440:d=5", "-c:v",
               "libx264", "-preset", "ultrafast", "-c:a", "aac", "sound.mp4", cwd=cls.tmp)
        ffmpeg("-i", "sound.mp4", "-vf", "select='lt(n,40)+eq(n,80)'", "-fps_mode", "vfr", "-c:v", "libx264",
               "-preset", "ultrafast", "-c:a", "copy", "held.mp4", cwd=cls.tmp)

    def build(self, title, fmt):
        p = project(self.tmp, [{"id": "t1", "name": "Show", **title}], fmt, menus=False,
                    **({"end_black": 0} if fmt == "bluray" else {}))
        told = Told()
        out = os.path.join(self.tmp, f"out-{fmt}")
        try:
            (build.build_bluray if fmt == "bluray" else build.build)(p, out, told, fast=True, cache=False)
        except OncemoreError as e:
            return e, told.warned
        return None, told.warned

    def test_a_file_cut_off_stops_the_build(self):
        for name, fmt in (("cut.mp4", "dvd"), ("cut.mkv", "dvd"), ("cut.mp4", "bluray")):
            with self.subTest(name=name, fmt=fmt):
                e, warned = self.build({"source": name}, fmt)
                self.assertEqual(e.code, "source_cut_off")
                self.assertEqual((e.params["title"], e.params["file"], e.params["end"][:8]),
                                 ("Show", name, "00:00:06"))
                self.assertRegex(e.params["at"], r"^00:00:04\.[0-3]$")
                # (Check project says it before)
                self.assertTrue(any(f"{name} is cut off" in w for w in warned), warned)
        # what is asked of it is there: the build goes on, with the warning
        e, warned = self.build({"clips": [{"source": "cut.mp4", "in": 0, "out": 3}]}, "dvd")
        self.assertIsNone(e)
        self.assertTrue(any("cut off" in w for w in warned), warned)

    def test_other_files_build(self):
        for name in ("whole.mp4", "whole.mkv", "sound.mp4", "held.mp4"):
            with self.subTest(name=name):
                self.assertEqual(self.build({"source": name}, "dvd"), (None, []))

    def test_an_end_lost_on_the_way(self):
        """A whole file of which ffmpeg made less than it has."""
        p = project(self.tmp, [{"id": "t1", "name": "Show", "source": "whole.mp4"}], "dvd", menus=False)
        ffmpeg("-i", "whole.mp4", "-t", "4", "-target", "ntsc-dvd", "short.mpg", cwd=self.tmp)
        info = encode.probe(os.path.join(self.tmp, "whole.mp4"))
        with self.assertRaises(OncemoreError) as e:
            encode.check_end(p.titles[0], info, os.path.join(self.tmp, "short.mpg"))
        self.assertEqual(e.exception.code, "title_cut_short")
        self.assertEqual(e.exception.params, {"title": "Show", "at": "00:00:04.0", "end": "00:00:06.0"})


if __name__ == "__main__":
    unittest.main()
