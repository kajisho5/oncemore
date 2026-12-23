"""A DVD read back as sources (DECISIONS §240): the titles of a VIDEO_TS
folder or a DVD image, with their chapters, as titles of a project; a
picture a DVD takes as it is is used without encoding, so the disc made
again has the same picture and sound; the command, the app's dialog and
its File menu."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import build, cli, discimage, discread, report, tools
from oncemore.errors import OncemoreError
from oncemore.project import build_project, load_project
from oncemore.scaffold import sample_project

from .helpers import have
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

TOOLS_OK = have("ffmpeg", "ffprobe") and tools.has_drawtext()


def quiet():
    return report.Reporter(out=io.StringIO(), err=io.StringIO())


def streams_md5(vob):
    """The MD5 of the video, and of the sound, packets of a VOB."""
    out = []
    for sel in ("0:v", "0:a"):
        p = subprocess.run(["ffmpeg", "-v", "error", "-i", vob, "-map", sel, "-c", "copy",
                            "-f", "md5", "-"], capture_output=True, text=True, check=True)
        out.append(p.stdout.strip())
    return out


@unittest.skipUnless(TOOLS_OK, "needs ffmpeg (drawtext) and ffprobe")
class TestImportDisc(unittest.TestCase):
    """A disc built by oncemore: two titles in one title set, chapters at
    frames 0, 120 and 285 of the first (4.004 and 9.509 s at 29.97)."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="oncemore-240-")
        for n, dur in (("a", 14), ("b", 8)):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"testsrc2=s=1280x720:r=30000/1001:d={dur}", "-f", "lavfi", "-i",
                            f"sine=d={dur}", "-c:v", "libx264", "-preset", "ultrafast",
                            "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                            os.path.join(cls.dir, f"{n}.mp4")], check=True)
        d = sample_project()
        d["titles"] = [{"id": "t1", "name": "One", "source": "a.mp4", "chapters": [0, 4, 9.5],
                        "end_action": "menu:main"},
                       {"id": "t2", "name": "Two", "source": "b.mp4", "chapters": [0, 3],
                        "end_action": "menu:main"}]
        m = d["menus"][0]
        m.pop("background", None)
        m["background_color"] = "#203040"
        m["buttons"] = [{"id": "a", "label": "ONE", "x": 120, "y": 220, "action": "title:t1"},
                        {"id": "b", "label": "TWO", "x": 120, "y": 280, "action": "title:t2"}]
        d["menus"] = [m]
        path = os.path.join(cls.dir, "project.oncemore.json")
        with open(path, "w") as f:
            json.dump(d, f)
        cls.disc = os.path.join(cls.dir, "disc")
        build.build(build_project(d, path), cls.disc, quiet(), fast=True, cache=False)
        cls.vts = os.path.join(cls.disc, "VIDEO_TS")
        cls.iso = os.path.join(cls.dir, "disc.iso")
        discimage.write_dvd(cls.disc, cls.iso, "SCHOOL_SHOW")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="oncemore-240-w-")
        self.addCleanup(shutil.rmtree, self.work, True)

    def test_titles_and_chapters(self):
        for where in (self.disc, self.vts, self.iso):
            with self.subTest(where=os.path.basename(where)):
                ts = discread.read_disc(where)
                self.assertEqual([t["number"] for t in ts], [1, 2])
                self.assertEqual(ts[0]["chapters"], [0.0, 4.004, 9.509])
                self.assertEqual(ts[1]["chapters"], [0.0, 3.003])
                # each title's length from its cells: 14 s and 8 s of NTSC
                # (420 and 240 frames), or a frame more where the disc's title
                # runs to its sound's last AC-3 frame and that ends later
                # (ffmpeg 9's encode of the test's AAC: 8.032 s, so 241 frames)
                self.assertIn(ts[0]["duration"], (14.014, 14.047))
                self.assertIn(ts[1]["duration"], (8.008, 8.041))
                self.assertEqual({(t["standard"], t["aspect"], t["vts"]) for t in ts},
                                 {("NTSC", "16:9", 1)})
                self.assertEqual(ts[0]["audio"], [{"codec": "ac3", "channels": 2, "lang": None}])
        self.assertEqual(discread.disc_label(self.iso), "SCHOOL_SHOW")
        self.assertEqual(discread.disc_label(self.vts), "disc")

    def test_copies_are_the_titles(self):
        ts = discread.read_disc(self.iso)
        parts = []
        for t in ts:
            dest = os.path.join(self.work, f"{t['number']}.vob")
            discread.copy_title(self.iso, t, dest)
            self.assertEqual(os.path.getsize(dest), t["bytes"])
            with open(dest, "rb") as f:
                parts.append(f.read())
        with open(os.path.join(self.vts, "VTS_01_1.VOB"), "rb") as f:
            self.assertEqual(b"".join(parts), f.read())

    def test_chapters_agree_with_dvdauthor(self):
        """dvdauthor's IFOs for the same titles and chapters read the same
        (its output observed, never its source)."""
        if not have("dvdauthor"):
            self.skipTest("needs dvdauthor")
        ts = discread.read_disc(self.vts)
        vobs = []
        for t in ts:
            vobs.append(os.path.join(self.work, f"{t['number']}.vob"))
            discread.copy_title(self.vts, t, vobs[-1])
        out = os.path.join(self.work, "da")
        xml = os.path.join(self.work, "da.xml")
        with open(xml, "w") as f:
            f.write(f'<dvdauthor dest="{out}"><vmgm/><titleset><titles>'
                    + "".join(f'<pgc><vob file="{v}" chapters="'
                              + ",".join(f"{c:.3f}" for c in t["chapters"]) + '"/></pgc>'
                              for v, t in zip(vobs, ts))
                    + "</titles></titleset></dvdauthor>")
        subprocess.run(["dvdauthor", "-x", xml], capture_output=True, check=True,
                       env=dict(os.environ, VIDEO_FORMAT="NTSC"))
        theirs = discread.read_disc(out)
        self.assertEqual([t["chapters"] for t in theirs], [t["chapters"] for t in ts])

    def test_made_again_without_encoding(self):
        proj = os.path.join(self.work, "again")
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(cli.main(["import-disc", self.iso, proj, "--json"]), 0)
        res = [json.loads(x) for x in buf.getvalue().splitlines() if x.strip()][-1]
        self.assertEqual([t["id"] for t in res["titles"]], ["t1", "t2"])
        self.assertFalse(any("encoded" in t for t in res["titles"]))
        with open(os.path.join(proj, "project.oncemore.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["disc"]["label"], "SCHOOL_SHOW")
        self.assertEqual(data["disc"]["first_play"], "title:t1")
        t1 = data["titles"][0]
        self.assertEqual(t1["source"], "media/SCHOOL_SHOW/title-01.vob")
        self.assertEqual(t1["chapters"], [0.0, 4.004, 9.509])
        self.assertIs(t1["transcode"], False)
        self.assertEqual(t1["audio"], {"codec": "ac3", "passthrough": True})
        self.assertEqual(t1["end_action"], "title:t2")
        project = load_project(proj)
        out = os.path.join(self.work, "out")
        build.build(project, out, quiet(), fast=True, cache=False)
        again = os.path.join(out, "VIDEO_TS")
        self.assertEqual(streams_md5(os.path.join(again, "VTS_01_1.VOB")),
                         streams_md5(os.path.join(self.vts, "VTS_01_1.VOB")))
        self.assertEqual([t["chapters"] for t in discread.read_disc(again)],
                         [[0.0, 4.004, 9.509], [0.0, 3.003]])

    def test_into_a_project_of_another_standard(self):
        """An NTSC disc into a PAL project: encoded, and why."""
        data = {"version": 1, "disc": {"label": "PAL_DISC", "standard": "PAL", "aspect": "16:9",
                                       "target": "DVD5", "first_play": "menu:x"},
                "titles": [{"id": "t1", "name": "Old", "source": "old.mp4", "chapters": [0]}],
                "menus": []}
        out, rep = discread.import_titles(self.vts, data, self.work, [1])
        self.assertEqual([t["id"] for t in out["titles"]], ["t1", "disc_t1"])
        new = out["titles"][1]
        self.assertNotIn("transcode", new)
        self.assertEqual(out["disc"]["first_play"], "menu:x")
        self.assertTrue(any("frame" in why for why in rep["titles"][0]["encoded"]),
                        rep["titles"][0])
        self.assertTrue(os.path.isfile(os.path.join(self.work, new["source"])))
        self.assertEqual(data["titles"][0]["id"], "t1")      # (the dict given is not changed)
        self.assertEqual(len(data["titles"]), 1)

    def test_not_a_disc(self):
        with self.assertRaises(OncemoreError) as e:
            discread.read_disc(self.work)
        self.assertEqual(e.exception.code, "disc_no_video_ts")
        with self.assertRaises(OncemoreError) as e:
            discread.import_titles(self.vts, {}, self.work, [3])
        self.assertEqual(e.exception.code, "disc_no_title")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(["import-disc", os.path.join(self.work, "none"),
                                       self.work, "--json"]), 1)

    def test_list(self):
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            self.assertEqual(cli.main(["import-disc", self.disc, "--list", "--json"]), 0)
        res = [json.loads(x) for x in buf.getvalue().splitlines() if x.strip()][-1]
        self.assertEqual([len(t["chapters"]) for t in res["titles"]], [3, 2])

    def test_app(self):
        s = GuiServer(self.work)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        code, r = s.call("/api/disc_titles?path=" + self.iso)
        self.assertEqual(code, 200, r)
        self.assertEqual([t["chapters"] for t in r["titles"]], [[0.0, 4.004, 9.509],
                                                                [0.0, 3.003]])
        self.assertEqual(s.call("/api/disc_titles?path=" + self.work)[0], 422)
        self.assertEqual(s.call("/api/disc_titles?path=relative/VIDEO_TS")[0], 400)
        code, r = s.call("/api/import_disc", "POST", {"path": self.vts, "titles": [1]})
        self.assertEqual(code, 200, r)
        new = [t for t in r["project"]["titles"] if t["id"] == "disc_t1"]
        self.assertEqual(len(new), 1, r["project"]["titles"])
        self.assertEqual(new[0]["source"], "media/disc/title-01.vob")
        self.assertIn("media/disc/title-01.vob", [m["path"] for m in r["media"]])
        self.assertEqual(s.call("/api/import_disc", "POST",
                                {"path": self.vts, "titles": "1"})[0], 400)

    @unittest.skipUnless(PLAYWRIGHT, "needs playwright")
    def test_app_dialog(self):
        """File > Import from disc: the disc's titles listed as a folder is
        chosen, the ticked ones added as one undo step; in Japanese."""
        from .test_gui import TestGuiBrowser
        s = GuiServer(self.work)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            page.wait_for_function("() => !!(window.oncemoreMenuSpec && S.project)",
                                   timeout=120000)
            spec = page.evaluate("() => window.oncemoreMenuSpec()")
            imports = [x for x in spec[0]["items"] if x != "-" and x.get("id") == "import_disc"]
            self.assertEqual([(x["label"], x["disabled"]) for x in imports],
                             [("ディスクから読み込む…", False)])
            page.evaluate("() => runCommand('import_disc')")
            page.fill("#fb-path", self.disc)
            page.press("#fb-path", "Enter")
            page.wait_for_selector("#dk-titles input[data-n='2']", timeout=60000)
            # (2.0 says more of each title: its picture too)
            line = ("タイトル 1 00:00:14 · チャプター 3 個 · MPEG-2 480i 59.94 · AC-3" if page.evaluate("is2()")
                    else "タイトル 1：00:00:14、チャプター 3 個、ac3")
            self.assertIn(line, page.inner_text("#dk-titles"))
            page.uncheck("#dk-titles input[data-n='1']")
            page.check("#dk-titles input[data-n='2']")          # (2.0 does not tick a title this short)
            page.click("#fb-ok")
            page.wait_for_function(
                "() => S.project.titles.some((x) => x.id === 'disc_t2')", timeout=60000)
            got = page.evaluate("() => S.project.titles.map((x) => [x.id, x.source, x.chapters])")
            self.assertEqual(got[-1], ["disc_t2", "media/disc/title-02.vob", [0, 3.003]])
            self.assertNotIn("disc_t1", [x[0] for x in got])
            self.assertIn("そのまま使います", page.inner_text("#modal-body"))
            # one undo step takes it out again
            page.evaluate("() => runCommand('undo')")
            self.assertFalse(page.evaluate(
                "() => S.project.titles.some((x) => x.id === 'disc_t2')"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
