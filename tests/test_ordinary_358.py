"""Ordinary inputs the extremes audit tried (DECISIONS §358-§363).

* §358: the limits on sound tracks, titles and chapters follow the format the
  project is built as (`--format`, the app's Build format), not only
  disc.format; a Blu-ray takes 999 titles and 999 chapters a title (what the
  vendored bdmvkit allows), built for real and read back with libbluray.
* §359: a character no menu font draws is said where it is; emoji are to be
  taken out.
* §360: the web version's page title is the label as written; `validate
  --format web` gives no bitrate or disc space.
* §361: the disc label keeps its letters: accents become plain letters, an
  emoji is left out of the computer's name and the rest kept.
* §362: an output folder that may not be written in: exit 1, that folder named.
* §363: a chapter object with a wrong key names `time`; `export-mp4 --joined
  -o out/joined` writes joined.mp4; warnings for a title of a moment, a
  black picture and surround mixed to stereo.
"""

import copy
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import build, buildqueue, cli, menu, tools, web
from oncemore import project as P
from oncemore.errors import OncemoreError, ProjectError
from oncemore.scaffold import sample_project

from .helpers import have, run_cli

try:
    from . import bluray_sim
    LIBBLURAY = bluray_sim.load_library()
except Exception:  # pragma: no cover
    LIBBLURAY = None

FFMPEG = have("ffmpeg", "ffprobe")


def problems(data, fmt=None):
    try:
        P.build_project(data, "/virtual/project.oncemore.json", check_files=False, fmt=fmt)
    except ProjectError as e:
        return {i["path"]: i["message"] for i in e.issues}
    return {}


def tracks(fmt, n):
    d = sample_project()
    d["disc"]["format"] = fmt
    d["titles"][0]["audio_tracks"] = [{"lang": "en"} for _ in range(n)]
    return d


def lavfi(path, video="testsrc2=size=320x240:rate=25", seconds=1, audio="sine=r=48000",
          extra=()):
    cmd = ["ffmpeg", "-hide_banner", "-v", "error", "-y"]
    if video:
        cmd += ["-f", "lavfi", "-i", f"{video}:duration={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"{audio}:d={seconds}"]
    subprocess.run(cmd + list(extra) + (["-shortest"] if video and audio else []) + [path],
                   check=True)


def tiny(label="T", fmt="dvd", source="media/v.mp4", **title):
    return {"version": 1,
            "disc": {"label": label, "standard": "PAL", "aspect": "16:9", "format": fmt,
                     "first_play": "title:a"},
            "titles": [dict({"id": "a", "source": source}, **title)]}


class TestLimitsFollowTheFormat(unittest.TestCase):
    """§358."""

    def test_sound_tracks_follow_the_format_built(self):
        self.assertEqual(problems(tracks("dvd", 9))["titles[0].audio_tracks"],
                         "9 audio tracks; a DVD title has at most 8 (a Blu-ray 32)")
        self.assertEqual(problems(tracks("dvd", 9), "bluray"), {})       # (it was refused)
        self.assertIn("an AVCHD title has at most 8",
                      problems(tracks("dvd", 9), "avchd")["titles[0].audio_tracks"])
        self.assertEqual(problems(tracks("bluray", 9)), {})
        self.assertIn("a DVD title has at most 8",
                      problems(tracks("bluray", 9), "dvd")["titles[0].audio_tracks"])
        # (the web version and an MP4 are checked as the project's own disc)
        self.assertTrue(problems(tracks("dvd", 9), "web"))
        self.assertEqual(problems(tracks("bluray", 9), "mp4"), {})

    def test_chapters(self):
        d = tiny()
        d["titles"][0]["chapters"] = [k * 0.1 for k in range(150)]
        self.assertEqual(problems(d)["titles[0].chapters"],
                         "150 chapters; a DVD title has at most 99 (a Blu-ray 999)")
        self.assertEqual(problems(d, "bluray"), {})
        d["disc"]["format"] = "bluray"
        self.assertEqual(problems(d), {})
        self.assertIn("a DVD title has at most 99", problems(d, "dvd")["titles[0].chapters"])
        d["titles"][0]["chapters"] = [k * 0.1 for k in range(999)]
        self.assertEqual(problems(d), {})
        d["titles"][0]["chapters"].append(100.0)
        self.assertEqual(problems(d), {"titles[0].chapters": "must have at most 999 items"})
        # (99 written and the 0 added: 100 on a DVD, part of chapter 99 as before)
        d = sample_project()
        d["titles"][0]["chapters"] = [1 + k * 0.1 for k in range(99)]
        self.assertEqual(problems(d), {})

    def test_titles(self):
        d = sample_project()
        d["menus"], d["disc"]["first_play"] = [], "title:t1"
        d["titles"] = [{"id": f"t{k}", "source": "media/x.mp4"} for k in range(1, 101)]
        self.assertEqual(problems(d)["titles"], "100 titles; a DVD has at most 99 (a Blu-ray 999)")
        self.assertEqual(problems(d, "bluray"), {})
        d["disc"]["format"] = "bluray"
        self.assertEqual(problems(d), {})
        self.assertIn("an AVCHD card has at most 99", problems(d, "avchd")["titles"])
        d["titles"] = d["titles"] * 10
        self.assertEqual(problems(d)["titles"], "must have at most 999 items")

    def test_the_vendored_library_decides_the_blu_ray(self):
        from oncemore._vendor.bdmvkit import plan
        self.assertEqual((P.title_limit("bluray"), P.chapter_limit("bluray")),
                         (plan.MAX_TITLES, plan.MAX_CHAPTERS))
        self.assertEqual([P.title_limit(f) for f in ("dvd", "avchd")], [99, 99])
        lim = P.input_limits()
        self.assertEqual((lim["dvd"]["titles"], lim["dvd"]["chapters"]), (99, 99))
        self.assertEqual((lim["bluray"]["titles"], lim["bluray"]["chapters"]),
                         (plan.MAX_TITLES, plan.MAX_CHAPTERS))

    def test_the_command_and_the_app_pass_the_format(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-358-")
        self.addCleanup(shutil.rmtree, tmp, True)
        from .test_gui import GuiServer
        s = GuiServer(tmp)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})      # (the sample's media)
        d = tracks("dvd", 9)
        with open(os.path.join(tmp, P.PROJECT_FILENAME), "w", encoding="utf-8") as f:
            json.dump(d, f)
        rc, out, err = run_cli("validate", tmp, "--no-media")
        self.assertEqual(rc, 2, err)
        self.assertIn("a DVD title has at most 8", err)
        rc, out, err = run_cli("validate", tmp, "--no-media", "--format", "bluray")
        self.assertEqual(rc, 0, err)
        got = []
        with mock.patch.object(buildqueue, "build_output",
                               lambda project, kind, fmt, rep, **k: got.append(fmt) or {}):
            res = buildqueue.run([tmp], cli.Reporter(json_mode=True), fmt="bluray")
            self.assertEqual((res["failed"], got), (0, ["bluray"]))
            res = buildqueue.run([tmp], cli.Reporter(json_mode=True))
            self.assertEqual(res["failed"], 1)
        with mock.patch.object(buildqueue, "build_output", lambda *a, **k: {}):
            for fmt, ok in (("bluray", True), (None, False)):
                job = s.app.start_build("folder", True, fmt=fmt)
                job.thread.join(120)
                self.assertEqual(job.ok, ok, fmt)


@unittest.skipUnless(FFMPEG and LIBBLURAY, "needs ffmpeg and libbluray")
class TestBluRayBeyond99(unittest.TestCase):
    """§358: a Blu-ray of 150 chapters and one of 100 titles, built and read
    back with libbluray."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-358-bd-")
        os.makedirs(os.path.join(cls.tmp, "media"))
        lavfi(os.path.join(cls.tmp, "media", "v.mp4"), seconds=32)
        lavfi(os.path.join(cls.tmp, "media", "s.mp4"), seconds=0.6)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def build(self, name, data):
        d = os.path.join(self.tmp, name)
        os.makedirs(d)
        data["disc"]["bluray"] = {"video": "720"}
        for t in data["titles"]:
            t["source"] = "../media/" + t["source"]
        with open(os.path.join(d, P.PROJECT_FILENAME), "w", encoding="utf-8") as f:
            json.dump(data, f)
        out = os.path.join(self.tmp, name + "_out")
        rc, _, err = run_cli("build", d, "--fast", "-o", out, timeout=1800)
        self.assertEqual(rc, 0, err)
        return out

    def test_150_chapters(self):
        data = tiny(fmt="bluray", source="v.mp4", chapters=[round(k * 0.2, 1) for k in range(150)])
        out = self.build("ch", data)
        with bluray_sim.Disc(LIBBLURAY, out) as bd:
            p = bd.playlist(1)
        self.assertEqual(len(p["chapters"]), 150)
        self.assertAlmostEqual(p["chapters"][149], 29.8, places=1)

    def test_100_titles(self):
        data = tiny(fmt="bluray", source="s.mp4")
        data["titles"] = [{"id": f"t{k}", "source": "s.mp4"} for k in range(1, 101)]
        data["disc"]["first_play"] = "title:t100"
        out = self.build("ti", data)
        with bluray_sim.Disc(LIBBLURAY, out) as bd:
            self.assertEqual(bd.info()["titles"], 100)
            self.assertTrue(bd.playlist(100))
            events = bd.play()
        self.assertIn(("title", 100), events)
        self.assertIn(("playlist", 100), events)


class TestMissingLettersSaidWhere(unittest.TestCase):
    """§359."""

    def setUp(self):
        try:
            self.font = menu.find_font(text="Ag")
        except OncemoreError:
            self.skipTest("no font")
        if menu._missing(self.font, "\U0001F382") != ["\U0001F382"]:
            self.skipTest("this font draws the emoji")
        patch = mock.patch.object(menu, "_font_candidates", lambda: iter([self.font]))
        patch.start()
        self.addCleanup(patch.stop)

    def error(self, data):
        p = P.build_project(data, "/virtual/project.oncemore.json", check_files=False)
        with self.assertRaises(OncemoreError) as cm:
            menu.disc_font(p)
        return cm.exception

    def test_an_emoji_in_a_title_name(self):
        d = sample_project()
        d["titles"][0]["name"] = "\U0001F382 Party"
        e = self.error(d)
        self.assertEqual(e.message, "the menu font cannot draw emoji: \U0001F382 in titles[0].name "
                                    "(the heading of its chapter menu)")
        self.assertIn("Take the emoji out", e.hint)
        self.assertNotIn("Install", e.hint)
        self.assertEqual(e.code, "menu_emoji")

    def test_in_a_chapter_name_and_a_button(self):
        d = sample_project()
        d["titles"][0]["chapters"] = [{"time": 0, "name": "ok"}, {"time": 1, "name": "Team \U0001F389"}]
        d["menus"][0]["buttons"][0]["label"] = "Play \U0001F382"
        e = self.error(d)
        self.assertIn("titles[0].chapters: the name of chapter 2", e.message)
        self.assertIn(f"menu {d['menus'][0]['id']!r}: button "
                      f"{d['menus'][0]['buttons'][0]['id']!r} ('Play \U0001F382')", e.message)
        self.assertNotIn("titles[0].name", e.message)

    def test_a_letter_no_font_has(self):
        d = sample_project()
        d["menus"][0]["texts"] = [{"text": "x \U0010FFFD", "x": 100, "y": 100}]
        e = self.error(d)
        self.assertTrue(e.message.startswith("no installed font can draw"), e.message)
        self.assertIn(f"in menu {d['menus'][0]['id']!r}: text 'x ", e.message)
        self.assertEqual(e.code, "no_font_draws")


class TestDiscLabel(unittest.TestCase):
    """§361."""

    def test_accents(self):
        self.assertEqual(P.normalize_label("Café"), "CAFE")
        self.assertEqual(P.normalize_label("Cafe\u0301 Ame\u0301lie"), "CAFE_AMELIE")
        self.assertEqual(P.normalize_label("Ærø Łódź"), "AERO_LODZ")
        self.assertEqual(P.normalize_label("SAMPLE_DISC"), "SAMPLE_DISC")

    def test_an_emoji_is_left_out(self):
        self.assertEqual(P.disc_name("発表会 \U0001F382"), "発表会")
        self.assertEqual(P.disc_name("Party \U0001F382 Time"), "Party Time")
        self.assertEqual(P.disc_name("\U0001F468\u200d\U0001F469\u200d\U0001F467 家族"), "家族")
        self.assertIsNone(P.disc_name("\U0001F382"))
        self.assertEqual(P.disc_name("A  B"), "A  B")              # (as before)
        d = sample_project()
        d["disc"]["label"] = "発表会 \U0001F382"
        p = P.build_project(d, "/virtual/p.json", check_files=False)
        self.assertEqual((p.disc.label, p.disc.name), ("DVD_VIDEO", "発表会"))
        self.assertIn("a computer shows '発表会': it has '\U0001F382'", " ".join(p.warnings))


class TestWebVersion(unittest.TestCase):
    """§360."""

    def test_page_title(self):
        d = sample_project()
        d["disc"]["label"] = "さくら幼稚園 発表会 \U0001F382"
        p = P.build_project(d, "/virtual/p.json", check_files=False)
        self.assertEqual(web.disc_title(p.disc), "さくら幼稚園 発表会 \U0001F382")
        self.assertEqual(web.disc_data(p, {t.id: {} for t in p.titles},
                                       {m.id: {} for m in p.menus},
                                       {t.id: [] for t in p.titles})["name"],
                         "さくら幼稚園 発表会 \U0001F382")
        with open(os.path.join(web.PLAYER_DIR, "player.js"), encoding="utf-8") as f:
            self.assertIn("document.title = D.name || D.label", f.read())

    @unittest.skipUnless(FFMPEG, "needs ffmpeg")
    def test_built_and_validated(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-360-")
        self.addCleanup(shutil.rmtree, tmp, True)
        os.makedirs(os.path.join(tmp, "media"))
        lavfi(os.path.join(tmp, "media", "v.mp4"))
        with open(os.path.join(tmp, P.PROJECT_FILENAME), "w", encoding="utf-8") as f:
            json.dump(tiny(label="さくら <発表会>"), f)
        rc, out, err = run_cli("validate", tmp, "--format", "web")
        self.assertEqual(rc, 0, err)
        self.assertIn("web version: 720p H.264 at quality 21, AAC 160k", out)
        for word in ("bitrate", "estimated size", "free", "GiB"):
            self.assertNotIn(word, out)
        rc, out, err = run_cli("validate", tmp)              # (the disc: as before)
        self.assertIn("estimated size", out)
        rc, _, err = run_cli("build", tmp, "--format", "web", "--fast", "-o",
                             os.path.join(tmp, "web"))
        self.assertEqual(rc, 0, err)
        with open(os.path.join(tmp, "web", "index.html"), encoding="utf-8") as f:
            self.assertIn("<title>さくら &lt;発表会&gt;</title>", f.read())


class TestReadOnlyFolder(unittest.TestCase):
    """§362."""

    def test_the_folder_chosen_and_exit_1(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-362-")
        self.addCleanup(shutil.rmtree, tmp, True)
        hidden = os.path.join(tmp, ".x.oncemore-build")
        with mock.patch.object(tools.os, "access", lambda p, m: p != tmp):
            e = tools.os_failure(PermissionError(13, "Permission denied", hidden))
        self.assertEqual(e.message, f"cannot write in {tmp}: the folder is read-only")
        self.assertEqual((e.code, e.exit_code), ("folder_read_only", 1))
        self.assertNotIn(".x.oncemore-build", e.message)
        # (a file that is there and may not be read: as before, but exit 1)
        e = tools.os_failure(PermissionError(13, "Permission denied", tmp))
        self.assertEqual((e.code, e.exit_code), ("file_denied", 1))

    def test_the_command_says_it(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-362-")
        self.addCleanup(shutil.rmtree, tmp, True)
        d = os.path.join(tmp, "proj")
        os.makedirs(d)
        with open(os.path.join(d, P.PROJECT_FILENAME), "w", encoding="utf-8") as f:
            json.dump(sample_project(), f)

        def denied(*a, **k):
            raise PermissionError(13, "Permission denied", os.path.join(tmp, "ro", ".work"))
        os.makedirs(os.path.join(tmp, "ro"))
        with mock.patch.object(cli, "load_project", lambda *a, **k: None), \
                mock.patch.object(build, "build", denied), \
                mock.patch.object(tools.os, "access", lambda p, m: False), \
                mock.patch("sys.stderr"):
            rc = cli.main(["build", d, "--format", "dvd", "-o", os.path.join(tmp, "ro")])
        self.assertEqual(rc, 1)

    @unittest.skipUnless(FFMPEG and (os.geteuid() != 0 or shutil.which("setpriv")),
                         "needs ffmpeg, and setpriv when run as root")
    def test_for_real(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-362-")
        self.addCleanup(shutil.rmtree, tmp, True)
        os.makedirs(os.path.join(tmp, "p", "media"))
        lavfi(os.path.join(tmp, "p", "media", "v.mp4"))
        with open(os.path.join(tmp, "p", P.PROJECT_FILENAME), "w", encoding="utf-8") as f:
            json.dump(tiny(), f)
        ro = os.path.join(tmp, "ro")
        os.makedirs(ro)
        os.chmod(ro, 0o555)
        self.addCleanup(os.chmod, ro, 0o755)
        drop = [] if os.geteuid() != 0 else [
            "setpriv", "--inh-caps=-dac_override,-dac_read_search",
            "--bounding-set=-dac_override,-dac_read_search", "--"]
        env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))))
        for args in (["iso", "-o", os.path.join(ro, "x.iso")],
                     ["build", "-o", os.path.join(ro, "out")],
                     ["export-mp4", "--joined", "-o", os.path.join(ro, "j.mp4")]):
            p = subprocess.run(drop + [os.sys.executable, "-m", "oncemore", args[0],
                                       os.path.join(tmp, "p"), "--fast"] + args[1:],
                               env=env, capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 1, (args, p.stderr))
            self.assertIn(f"cannot write in {ro}: the folder is read-only", p.stderr)
            self.assertNotIn(os.path.join(ro, "."), p.stderr)


class TestSmallerItems(unittest.TestCase):
    """§363."""

    def test_a_chapter_object_names_time(self):
        d = sample_project()
        d["titles"][0]["chapters"] = [{"at": 0, "name": "x"}, 5]
        self.assertEqual(problems(d), {"titles[0].chapters[0]": "missing required property 'time'",
                                       "titles[0].chapters[0].at": "unknown property"})
        # (a value of neither type: both said, as before)
        d["titles"][0]["chapters"] = [True]
        self.assertIn("expected number", problems(d)["titles[0].chapters[0]"])

    def test_joined_gets_mp4(self):
        tmp = tempfile.mkdtemp(prefix="oncemore-363-")
        self.addCleanup(shutil.rmtree, tmp, True)
        seen = []

        class Stop(Exception):
            pass

        def stop(*a, **k):
            raise Stop
        p = P.build_project(sample_project(), os.path.join(tmp, "p.json"), check_files=False)
        with mock.patch.object(tools, "require", lambda *a, **k: None), \
                mock.patch.object(build, "inspect", stop), \
                mock.patch.object(web.os, "makedirs",
                                  lambda path, **k: seen.append(path)):
            for out in ("out/joined", "out/show.mp4", "out/my.show"):
                with self.assertRaises(Stop):
                    web.export_mp4(p, os.path.join(tmp, out), cli.Reporter(json_mode=True),
                                   joined=True)
        works = [os.path.basename(os.path.dirname(x)) for x in seen if x.endswith("logs")]
        self.assertEqual(works, [".joined.mp4.work", ".show.mp4.work", ".my.show.work"])


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestSourceNotes(unittest.TestCase):
    """§363: warned, never refused."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-363-src-")
        m = os.path.join(cls.tmp, "media")
        os.makedirs(m)
        lavfi(os.path.join(m, "f1.mp4"), seconds=0.04)
        lavfi(os.path.join(m, "v.mp4"), seconds=2)
        lavfi(os.path.join(m, "a.wav"), video=None, seconds=2)
        lavfi(os.path.join(m, "s51.mp4"), seconds=2, audio="sine=r=48000",
              extra=["-af", "pan=5.1|c0=c0|c1=c0|c2=c0|c3=c0|c4=c0|c5=c0", "-c:a", "aac"])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def notes(self, source, **title):
        p = P.build_project(tiny(source=f"media/{source}", **title),
                            os.path.join(self.tmp, P.PROJECT_FILENAME))
        _, plan = build.inspect(p, prepare=False)
        codes = plan.get("warning_codes") or {}
        return [codes[w]["code"] for w in plan["warnings"] if w in codes]

    def test_each(self):
        self.assertEqual(self.notes("f1.mp4"), ["title_very_short"])
        self.assertEqual(self.notes("a.wav"), ["sound_only_black"])
        self.assertEqual(self.notes("s51.mp4"), ["surround_to_stereo"])
        self.assertEqual(self.notes("v.mp4"), [])
        # (the person chose: no note)
        self.assertEqual(self.notes("s51.mp4", audio={"channels": 2}), [])
        self.assertEqual(self.notes("s51.mp4", audio={"channels": 6}), [])
        self.assertEqual(self.notes("a.wav", picture="media/f1.mp4")[:1], [])


if __name__ == "__main__":
    unittest.main()
