"""Multi-angle titles on a Blu-ray (DECISIONS §404): a title's angles are
encoded as the title is and written by bdmvkit 0.12.0 as a multi-angle play
item, each angle a clip of its own (changed with a short break). Checked
before encoding: the angles' number (254 besides the source on a Blu-ray, 8
on a DVD), an angle shorter than the title, and a pop-up menu on a title
with angles. A built disc is read back with libbluray."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import bluray, build
from oncemore import project as P
from oncemore._vendor.bdmvkit import formats as bd_formats
from oncemore._vendor.bdmvkit.m2ts import scan_m2ts
from oncemore.errors import ProjectError
from oncemore.project import build_project, input_limits, load_schema
from oncemore.scaffold import sample_project

from .helpers import ROOT, have, json_lines, run_cli

try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except Exception:  # pragma: no cover
    LIBBLURAY = None


def codes(data):
    try:
        build_project(data, "/virtual/project.oncemore.json", check_files=False)
    except ProjectError as e:
        return {i.get("code") or i["message"] for i in e.issues}
    return set()


def with_angles(fmt, n):
    d = sample_project()
    d["disc"]["format"] = fmt
    d["titles"][0]["angles"] = [f"media/cam{k}.mp4" for k in range(2, n + 2)]
    return d


class TestLimits(unittest.TestCase):
    def test_bdmvkit_writes_angles(self):
        # (the vendored bdmvkit is 0.12.0 or later: its play items carry angles)
        self.assertEqual(bd_formats.MAX_ANGLES, 255)
        self.assertEqual(P.BD_ANGLES, 254)

    def test_the_format_decides(self):
        self.assertEqual([P.angle_limit(f) for f in ("dvd", "bluray", "avchd", "web")],
                         [8, 254, 8, 8])
        lim = input_limits()
        self.assertEqual((lim["dvd"]["angles"], lim["bluray"]["angles"]), (8, 254))
        self.assertEqual(load_schema()["$defs"]["title"]["properties"]["angles"]["maxItems"], 254)

    def test_dvd_takes_8(self):
        self.assertEqual(codes(with_angles("dvd", 8)), set())
        self.assertEqual(codes(with_angles("dvd", 9)), {"too_many_angles"})

    def test_blu_ray_takes_254(self):
        self.assertEqual(codes(with_angles("bluray", 9)), set())
        self.assertEqual(codes(with_angles("bluray", 254)), set())
        self.assertEqual(codes(with_angles("bluray", 255)), {"must have at most 254 items"})
        p = build_project(with_angles("bluray", 254), "/virtual/project.oncemore.json",
                          check_files=False)
        self.assertEqual(len(p.titles[0].angles), 254)

    def test_built_as_a_dvd(self):
        # a Blu-ray project's 9 angles, built with --format dvd
        try:
            build_project(with_angles("bluray", 9), "/virtual/project.oncemore.json",
                          check_files=False, fmt="dvd")
        except ProjectError as e:
            self.assertIn("too_many_angles", {i.get("code") for i in e.issues})
        else:
            self.fail("not refused")

    def test_program_carries_the_angles(self):
        d = with_angles("bluray", 2)
        p = build_project(d, "/virtual/project.oncemore.json", check_files=False)
        prog = bluray.program(p, {"t1": "/x/t1.m2ts"},
                              angles={"t1": ["/x/t1-angle2.m2ts", "/x/t1-angle3.m2ts"]})
        self.assertEqual(prog.titles[0].angles, ["/x/t1-angle2.m2ts", "/x/t1-angle3.m2ts"])
        self.assertEqual(prog.titles[1].angles, [])
        self.assertEqual(bluray.program(p).titles[0].angles, [])


def make_video(path, seconds, pattern, tone):
    subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"{pattern}=size=640x360:rate=30000/1001:duration={seconds}",
                    "-f", "lavfi", "-i", f"sine=frequency={tone}:sample_rate=48000:duration={seconds}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", path],
                   check=True)


def write(directory, data):
    with open(os.path.join(directory, "project.oncemore.json"), "w") as f:
        json.dump(data, f)


def issues(directory, fmt):
    rc, out, err = run_cli("--json", "validate", directory, "--format", fmt)
    found = [i for e in json_lines(out) for i in e.get("issues", [])]
    warns = [w for e in json_lines(out) for w in e.get("warnings", [])]
    return rc, found, warns, out + err


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-bdang-check-")
        for name, seconds in (("a.mp4", 3), ("b.mp4", 3), ("short.mp4", 2)):
            make_video(os.path.join(cls.tmp, name), seconds, "testsrc2", 440)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def project(self, **title):
        return {"version": 1, "disc": {"label": "ANG", "standard": "NTSC", "aspect": "16:9"},
                "titles": [dict({"id": "one", "source": "a.mp4"}, **title)],
                "menus": [{"id": "pop", "buttons": [
                    {"id": "go", "label": "GO", "x": 100, "y": 100, "action": "title:one"}]}]}

    def test_a_pop_up_menu_with_angles(self):
        write(self.tmp, self.project(angles=["b.mp4"], remote_menu="pop"))
        rc, found, _, out = issues(self.tmp, "bluray")
        self.assertNotEqual(rc, 0, out)
        self.assertEqual([i.get("code") for i in found], ["bd_angles_popup"], out)
        self.assertEqual(found[0]["path"], "titles[0].angles")
        self.assertIn("clear the title's Menu-key menu (pop) or its angles", found[0]["message"])
        # a DVD's Menu-key menu is a menu of its own: both are fine
        self.assertEqual(issues(self.tmp, "dvd")[:2], (0, []))
        # without the pop-up menu, the Blu-ray takes the angles
        write(self.tmp, self.project(angles=["b.mp4"]))
        rc, found, warns, out = issues(self.tmp, "bluray")
        self.assertEqual((rc, found), (0, []), out)
        self.assertFalse([w for w in warns if "angle" in w], warns)

    def test_a_shorter_angle(self):
        write(self.tmp, self.project(angles=["short.mp4"]))
        for fmt in ("dvd", "bluray"):
            rc, found, _, out = issues(self.tmp, fmt)
            self.assertNotEqual(rc, 0, out)
            self.assertIn("shorter than the title", " ".join(i["message"] for i in found), fmt)

    def test_avchd_leaves_them_out(self):
        write(self.tmp, self.project(angles=["short.mp4"], remote_menu="pop"))
        rc, found, warns, out = issues(self.tmp, "avchd")
        self.assertEqual((rc, found), (0, []), out)
        self.assertTrue([w for w in warns if "an AVCHD card leaves angles out" in w], warns)

    def test_the_web_version_keeps_them(self):
        # (the web version plays each angle as an MP4 of its own, §403: the
        # Blu-ray's checks are not its own, and nothing is left out; §410)
        write(self.tmp, self.project(angles=["b.mp4"], remote_menu="pop"))
        rc, found, warns, out = issues(self.tmp, "web")
        self.assertEqual((rc, found), (0, []), out)
        self.assertFalse([w for w in warns if "angle" in w], warns)


@unittest.skipUnless(have("ffmpeg", "ffprobe"), "needs ffmpeg")
class TestBuild(unittest.TestCase):
    """A Blu-ray title with two angles of other lengths, chapters and
    subtitles, built and read back."""

    @classmethod
    def setUpClass(cls):
        from oncemore.tools import has_drawtext
        if not has_drawtext():
            raise unittest.SkipTest("ffmpeg without drawtext")
        cls.tmp = d = tempfile.mkdtemp(prefix="oncemore-bdang-")
        for name, seconds, pattern, tone in (("a.mp4", 4, "testsrc2", 440),
                                             ("b.mp4", 4, "smptebars", 660),
                                             ("c.mp4", 4.5, "rgbtestsrc", 880)):
            make_video(os.path.join(d, name), seconds, pattern, tone)
        with open(os.path.join(d, "s.srt"), "w") as f:
            f.write("1\n00:00:00,500 --> 00:00:02,000\nHello\n")
        write(d, {"version": 1,
                  "disc": {"label": "BD_ANGLES", "standard": "NTSC", "aspect": "16:9",
                           "format": "bluray"},
                  "titles": [{"id": "one", "source": "a.mp4", "chapters": [0, 2],
                              "angles": ["b.mp4", "c.mp4"],
                              "subtitles": [{"file": "s.srt", "lang": "en"}]}]})
        cls.out = os.path.join(d, "out")
        cls.rc, cls.stdout, cls.stderr = run_cli("build", d, "-o", cls.out, "--fast")
        cls.again = run_cli("build", d, "-o", os.path.join(d, "out2"), "--fast")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.assertEqual(self.rc, 0, self.stderr + self.stdout)

    def stream(self, name):
        return os.path.join(self.out, "BDMV", "STREAM", f"{name}.m2ts")

    def test_each_angle_a_clip(self):
        names = sorted(os.listdir(os.path.join(self.out, "BDMV", "STREAM")))
        # (the last is the black after the title, which every angle goes on to: §488)
        self.assertEqual(names, ["00001.m2ts", "00002.m2ts", "00003.m2ts", "00004.m2ts"])
        self.assertNotIn("left out", self.stdout + self.stderr)
        scans = [scan_m2ts(self.stream(n)) for n in ("00001", "00002", "00003")]
        # cut to the title's pictures: they start and end together
        self.assertEqual(len({(s.first_pts, s.end_pts) for s in scans}), 1)
        counts = {bluray.picture_count(self.stream(n)) for n in ("00001", "00002", "00003")}
        self.assertEqual(len(counts), 1, counts)
        # the chapter's key frame is in every angle (at 2 s)
        for s in scans:
            self.assertTrue(any(abs(pts - s.first_pts - 2.002 * 90000) < 2 for pts, *_ in s.entries),
                            [pts - s.first_pts for pts, *_ in s.entries])

    def test_every_angle_has_the_sound_and_subtitles(self):
        for n in ("00001", "00002", "00003"):
            out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                  "stream=id,codec_name", "-of", "json", self.stream(n)],
                                 capture_output=True, text=True, check=True)
            streams = {s["id"]: s["codec_name"] for s in json.loads(out.stdout)["streams"]}
            self.assertEqual(streams.get("0x1100"), "ac3", (n, streams))
            self.assertEqual(streams.get("0x1200"), "hdmv_pgs_subtitle", (n, streams))

    def test_angles_cached(self):
        rc, out, err = self.again
        self.assertEqual(rc, 0, err + out)
        for v in ("one", "one-angle2", "one-angle3"):
            self.assertIn(f"Title '{v}' unchanged (cached)", out + err)

    @unittest.skipUnless(LIBBLURAY, "libbluray not installed")
    def test_libbluray_angle_count(self):
        with bluray_sim.Disc(LIBBLURAY, self.out) as disc:
            disc.info()
            self.assertEqual(disc.angles(1), 3)
            pl = disc.playlist(1)
        self.assertEqual(len(pl["chapters"]), 2)
        self.assertEqual(pl["pg"], [(0x90, "eng")])

    @unittest.skipUnless(LIBBLURAY, "libbluray not installed")
    def test_libbluray_plays_each_angle(self):
        with open(self.stream("00001"), "rb") as f:
            first = f.read(6144 * 8)
        for angle, name in ((0, "00001"), (1, "00002"), (2, "00003")):
            with bluray_sim.Disc(LIBBLURAY, self.out) as disc:
                data, current, events, _ = disc.read_angle(1, angle, units=8)
            self.assertEqual(current, angle)
            self.assertIn(angle + 1, events)
            with open(self.stream(name), "rb") as f:
                own = f.read()
            # what is read is that angle's clip (a few packets libbluray may change)
            same = sum(1 for k in range(0, len(data), 192) if data[k + 4:k + 192] in own)
            self.assertGreater(same, 0.9 * len(data) // 192, name)
            if angle:
                self.assertNotEqual(data[:6144], first[:6144])

    @unittest.skipUnless(LIBBLURAY, "libbluray not installed")
    def test_libbluray_changes_angle_half_way(self):
        with bluray_sim.Disc(LIBBLURAY, self.out) as disc:
            data, current, events, before = disc.read_angle(1, 1, units=6, switch_after=400)
        self.assertEqual(current, 1)
        self.assertGreater(before, 90000)                # past the first second
        with open(self.stream("00002"), "rb") as f:
            own = f.read()
        # it goes on in angle 2's clip, from a key frame (an entry point of
        # its map) at the time reached, within a group of pictures of it:
        # the first packet read that is found once in that clip (a program
        # table repeats) is that key frame's
        got = None
        for k in range(0, len(data) - 191, 192):
            i = own.find(data[k + 4:k + 192])
            if i >= 0 and own.rfind(data[k + 4:k + 192]) == i:
                got = (i - 4) // 192
                break
        self.assertIsNotNone(got)
        scan = scan_m2ts(self.stream("00002"))
        times = {spn: pts - scan.first_pts for pts, spn, *_ in scan.entries}
        self.assertIn(got, times)
        self.assertLessEqual(abs(times[got] - before), 90000 * 1.05, (times, before))
        self.assertGreater(times[got], 0)


try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(unittest.TestCase):
    """Properties > Angles in a project made for a Blu-ray: + Angle works,
    the short break is said, and so is a pop-up menu that cannot stay."""

    def test_angles_on_a_blu_ray(self):
        from .test_gui import GuiServer, TestGuiBrowser
        tmp = tempfile.mkdtemp(prefix="oncemore-bdang-gui-")
        self.addCleanup(shutil.rmtree, tmp, True)
        s = GuiServer(tmp)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        # Leave the original too-short sample in the project, offer a full-length angle too.
        shutil.copy(os.path.join(tmp, "media", "sample_a.mp4"), os.path.join(tmp, "media", "sample_c.mp4"))
        path = os.path.join(tmp, "project.oncemore.json")
        with open(path) as f:
            d = json.load(f)
        d["disc"]["format"] = "bluray"
        with open(path, "w") as f:
            json.dump(d, f)

        def title():
            with open(path) as f:
                return json.load(f)["titles"][0]
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
            page.locator("#add-angle").wait_for()
            self.assertFalse(page.locator("#add-angle").is_disabled())
            self.assertIn("changing angle has a short break",
                          page.locator("#inspector").inner_text())
            self.assertEqual(page.locator("#angle-popup").count(), 0)
            page.click("#add-angle")
            for _ in range(300):
                if title().get("angles"):
                    break
                page.wait_for_timeout(100)
            self.assertEqual(title().get("angles", []), ["media/sample_c.mp4"] if page.evaluate("is2()") else ["media/sample_b.mp4"])
            # a Menu-key menu as well: it is said it cannot be
            page.select_option("select[data-k=remote_menu]", d["menus"][0]["id"])
            page.locator("#angle-popup").wait_for()
            self.assertIn("cannot have a pop-up menu", page.locator("#angle-popup").inner_text())
            self.assertEqual(errors, [])
            browser.close()


class TestDocs(unittest.TestCase):
    def test_said_in_both_languages(self):
        for name, said in (("README.md", "On a Blu-ray, changing angle has a short break"),
                           ("README.ja.md", "Blu-ray ではアングルの切り替えに少し途切れがあります"),
                           (os.path.join("oncemore", "gui", "static", "manual-en.md"),
                            "A DVD changes\n  angle without a break, a Blu-ray with a short one"),
                           (os.path.join("oncemore", "gui", "static", "manual-ja.md"),
                            "Blu-ray では切り替えのときに少し途切れます")):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                self.assertIn(said, f.read(), name)


if __name__ == "__main__":
    unittest.main()
