"""An editor's 29.97p on a Blu-ray without being encoded again: what happens
when a picture inside it is unlike the first, when it comes faster than a
level allows, when it is too big for the disc, and what the title's
properties say of the file (DECISIONS §478). The disc itself is
tests/test_bdcopy.py's."""

import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from oncemore import bluray, h264disc, tools
from oncemore.errors import ProjectError
from tests import test_gui
from tests.helpers import run_cli
from tests.test_assistant import until
from tests.test_bdcopy import X264, frames, make

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

NTSC = (30000, 1001)


def ffmpeg(*args):
    subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-v", "error", "-y", *args], check=True)


def project(folder, titles, **disc):
    with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
        json.dump({"version": 1, "titles": titles,
                   "disc": {"label": "COPY", "standard": "NTSC", "aspect": "16:9", "format": "bluray",
                            "first_play": f"title:{titles[0]['id']}", **disc}}, f)


class TestThePlan(unittest.TestCase):
    def test_a_copy_too_big_says_what_to_do(self):
        full = 25_025_314_816
        with self.assertRaises(ProjectError) as e:
            bluray.plan([(3.5 * 3600, 2_304_000, 20e6)], full, 600)
        self.assertEqual((e.exception.code, e.exception.params), ("not_fit_copy", {"size": "35.1", "disc": "25.0"}))
        # (nothing left for the menus beside it)
        with self.assertRaises(ProjectError) as e:
            bluray.plan([(3.5 * 3600, 2_304_000, 13e6)], full, 600)
        self.assertEqual(e.exception.code, "not_fit_copy")
        with self.assertRaises(ProjectError) as e:
            bluray.plan([(3.5 * 3600, 25_000_000)], full)
        self.assertEqual(e.exception.code, "not_fit_full")

    def test_the_rates_the_help_gives_fit(self):
        """Each length of the help's list, with 24-bit sound and ten minutes of menus."""
        here = os.path.dirname(bluray.__file__)
        for name, unit in (("manual-ja.md", "時間"), ("manual-en.md", "hour")):
            with open(os.path.join(here, "gui", "static", name), encoding="utf-8") as f:
                part = f.read().split("{#bd-copy}")[1].split("\n### ")[0]
            given = [line for line in part.splitlines() if "Kb/s" in line and unit in line]
            self.assertEqual(len(given), 4, name)
            for line, hours in zip(given, (2, 3, 3.5, 4)):
                rate = int(line.rsplit(" Kb/s", 1)[0].split()[-1].split("：")[-1]) * 1000
                bluray.plan([(hours * 3600, 2_304_000, rate)], 25_025_314_816, 600)


@unittest.skipUnless(X264, "needs ffmpeg with libx264 and its H.264 bitstream filters")
class TestTheStream(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-copy-")
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        make(os.path.join(cls.tmp, "whole.mp4"), "30000/1001", "keyint=30:bframes=2")

    def at(self, name):
        return os.path.join(self.tmp, name)

    def test_a_picture_unlike_the_first(self):
        """Its end says a level no Blu-ray has: seen only as it is copied (the
        check reads no more than the start), and the title is encoded instead."""
        for name, level, seconds in (("a", "4.1", 12), ("b", "5.1", 1)):
            ffmpeg("-f", "lavfi", "-i", f"color=gray:size=1920x1080:rate=30000/1001:duration={seconds}", "-c:v",
                   "libx264", "-preset", "superfast", "-profile:v", "high", "-level", level, "-pix_fmt", "yuv420p",
                   "-x264-params", "keyint=30:bframes=0", self.at(name + ".h264"))
        with open(self.at("ab.h264"), "wb") as out:
            for name in ("a", "b"):
                with open(self.at(name + ".h264"), "rb") as f:
                    out.write(f.read())
        ffmpeg("-r", "30000/1001", "-i", self.at("ab.h264"), "-c", "copy", self.at("ab.ts"))
        folder = self.at("two")
        os.makedirs(folder)
        shutil.copy(self.at("ab.ts"), folder)
        project(folder, [{"id": "t1", "source": "ab.ts", "transcode": False}])
        rc, out, err = run_cli("build", folder, "-o", self.at("two-out"), "--fast")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("picture copied", out + err)
        self.assertIn("title 't1': its picture cannot be used as it is (level 5.1); it is encoded", out + err)
        stream = os.path.join(self.at("two-out"), "BDMV", "STREAM", "00001.m2ts")
        self.assertEqual(len(frames(stream)), 390)
        self.assertIs(bluray.coded_for_fields(stream), True)

    def copied(self, rates, buffer=500_000):
        """(the levels tried, what was warned) of the file copied when a level
        reads this fast into a buffer of this many bits."""
        title = mock.Mock(id="t1", video_mode="progressive")
        disc = mock.Mock(bluray_video="1080", fps=NTSC, standard="NTSC")
        levels, warned, made = [], [], h264disc.Pictures
        raw = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", self.at("whole.mp4"), "-map", "0:v", "-c",
                              "copy", "-bsf:v", bluray.COPY_BSF, "-streamid", "0:4113", *bluray.m2ts_args("-")],
                             capture_output=True, check=True).stdout

        def pictures(fps, fields, level=41):
            levels.append(level)
            return made(fps, fields, level)
        with mock.patch.object(h264disc, "RATES", rates), mock.patch.object(h264disc, "CPB", buffer), \
                mock.patch.object(h264disc, "Pictures", pictures):
            bluray.copy_pictures(title, {"video_bit_rate": 1_000_000}, disc,
                                 lambda through: through(io.BytesIO(raw), io.BytesIO()), warned.append)
        return levels, warned

    def test_the_level_follows_the_rate(self):
        self.assertEqual(self.copied({40: 24_000_000, 41: 40_000_000}, 30_000_000), ([40], []))
        # (too fast for level 4.0 somewhere: said to be 4.1)
        self.assertEqual(self.copied({40: 3_000_000, 41: 40_000_000}), ([40, 41], []))
        levels, warned = self.copied({40: 3_000_000, 41: 3_000_000})
        self.assertEqual(levels, [40, 41])
        self.assertRegex(warned[0], r"^title 't1': the copied picture has \d+ picture\(s\) bigger than a player reads")


@unittest.skipUnless(X264 and sync_playwright, "needs ffmpeg with libx264 and playwright")
class TestTheProperties(unittest.TestCase):
    """Under the tick: whether this file goes on as it is, before anything is built."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="oncemore-copy-")
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)
        os.makedirs(os.path.join(cls.dir, "media"))
        make(os.path.join(cls.dir, "media", "good.mp4"), "30000/1001", "keyint=30")
        make(os.path.join(cls.dir, "media", "long.mp4"), "30000/1001", "keyint=75")
        make(os.path.join(cls.dir, "media", "smooth.mp4"), "60000/1001", "keyint=30")
        project(cls.dir, [{"id": n, "source": f"media/{n}.mp4"} for n in ("good", "long", "smooth")])
        cls.server = test_gui.GuiServer(cls.dir)
        cls.addClassCleanup(cls.server.close)

    def test_it_says_so_at_once(self):
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1500, "height": 1000}, locale="ja-JP")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.server.base}/#token={self.server.app.token}")
            until(page, "S.project && S.project.titles.length === 3")

            # (2.0 has a choice of three where 1.6 has a tick; §502)
            box = "#ti-enc-said" if test_gui.ENGINE else "#ti-copy-said"

            def said(title, has):
                page.evaluate("(id) => { select('title', id); }", title)
                until(page, f"document.querySelector('{box}')?.textContent.includes(" + json.dumps(has) + ")")
                return page.locator(box).inner_text()
            self.assertIn("再エンコードせずに入れられます", said("good", "Mbit/s"))
            page.select_option("#ti-enc", "false") if test_gui.ENGINE else page.check("#ti-copy")
            self.assertIn("再エンコードせずにそのまま入ります", said("good", "そのまま入ります"))
            self.assertIn("キーフレームの間隔が 75 フレーム", said("long", "理由"))
            self.assertIn("フレームレートが 29.970 ではなく 59.940", said("smooth", "理由"))
            # what to export is one press away
            page.click("[data-copy-how]")
            until(page, "document.querySelector('#help-bd-copy')")
            self.assertIn("12000 Kb/s", page.locator("#modal-body").inner_text())
            page.evaluate("closeModal()")
            page.evaluate("() => { LANG = 'en'; renderAll(); }")
            self.assertIn("a group of pictures is 75 frames long", said("long", "encoded"))
            # a DVD's has the DVD's words, and asks nothing (2.0: asks for the DVD)
            page.evaluate("() => { commit((p) => { p.disc.format = 'dvd'; }); renderAll(); }")
            if test_gui.ENGINE:
                self.assertIn("the video is h264, not MPEG-2", said("long", "MPEG-2"))
            else:
                self.assertEqual(page.locator("#ti-copy-said").count(), 0)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
