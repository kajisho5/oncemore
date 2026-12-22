"""How loud the titles are, measured and compared before anything is built
(DECISIONS §480)."""

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from oncemore import soundlevels
from oncemore.errors import OncemoreError
from tests import test_gui
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

FFMPEG = shutil.which("ffmpeg")


def video(path, db, seconds=4, sound=True):
    """A test tone this loud (dB below full scale), or no sound at all."""
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=320x240:r=30000/1001:d={seconds}"] +
                   (["-f", "lavfi", "-i", f"sine=1000:r=48000:d={seconds}", "-af", f"volume={db + 18.06}dB",
                     "-c:a", "aac", "-b:a", "192k"] if sound else []) +
                   ["-c:v", "libx264", "-preset", "ultrafast", path], check=True)


@unittest.skipUnless(FFMPEG, "needs ffmpeg")
class TestMeasure(unittest.TestCase):
    def test_a_tone_is_as_loud_as_it_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            at = os.path.join(tmp, "a.mp4")
            video(at, -20)
            r = soundlevels.measure(at)
            # (a sine at -20 dBFS peak in one channel: -23 LUFS and a peak of -20)
            self.assertAlmostEqual(r["loudness"], -23, delta=0.6)
            self.assertAlmostEqual(r["peak"], -20, delta=0.6)
            video(at, 0, sound=False)
            with self.assertRaises(OncemoreError) as e:
                soundlevels.measure(at)
            self.assertEqual(e.exception.code, "no_sound")

    def test_silence_has_no_numbers(self):
        self.assertEqual(soundlevels.read("Summary:\n\n  Integrated loudness:\n    I:         -70.0 LUFS\n"),
                         {"loudness": None, "range": None, "peak": None})


@unittest.skipUnless(FFMPEG and sync_playwright, "needs ffmpeg and playwright")
class TestThePage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.mkdtemp(prefix="oncemore-levels-")
        cls.addClassCleanup(shutil.rmtree, cls.media, ignore_errors=True)
        for name, db in (("quiet", -37), ("usual", -20), ("other", -21)):
            video(os.path.join(cls.media, name + ".mp4"), db)
        video(os.path.join(cls.media, "mute.mp4"), 0, sound=False)

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-levels-"))
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        shutil.copytree(self.media, os.path.join(self.dir, "media"))
        with open(os.path.join(self.dir, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "disc": {"label": "LEVELS", "standard": "NTSC", "aspect": "16:9",
                                                      "first_play": "title:quiet"},
                       "titles": [{"id": n, "source": f"media/{n}.mp4"} for n in ("quiet", "usual", "other", "mute")]}, f)
        self.server = test_gui.GuiServer(self.dir)
        self.addCleanup(self.server.close)
        self.p = sync_playwright().start()
        self.addCleanup(self.p.stop)
        browser = test_gui.TestGuiBrowser.launch(None, self.p)
        self.addCleanup(browser.close)
        self.page = browser.new_page(viewport={"width": 1500, "height": 1000}, locale="ja-JP")
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(self.page, "S.project && S.project.titles.length === 4")

    def test_one_title(self):
        page = self.page
        page.evaluate("select('title', 'quiet')")
        page.click("#ti-level-go")
        until(page, "document.querySelector('#ti-level').textContent.includes('LUFS、')")
        said = page.locator("#ti-level").inner_text()
        self.assertRegex(said, r"ファイルの音：-(39|40)\.\d LUFS")
        self.assertIn("そのままディスクに入ります", said)
        # one press, and what the disc will have is said at once, without measuring again
        page.click("#ti-level-to")
        until(page, "document.querySelector('#ti-level').textContent.includes('ディスクでは：約 -23.0 LUFS')")
        self.assertEqual(page.evaluate("S.project.titles[0].audio"), {"loudness": -23})
        self.assertEqual(page.locator("#ti-level-to").count(), 0)
        page.fill("#ti-gain", "3")
        page.press("#ti-gain", "Tab")
        until(page, "document.querySelector('#ti-level').textContent.includes('約 -20.0 LUFS')")
        page.evaluate("select('title', 'mute')")
        page.click("#ti-level-go")
        until(page, "document.querySelector('#ti-level').textContent.includes('音声がありません')")
        self.assertEqual(self.errors, [])

    def test_all_beside_each_other(self):
        page = self.page
        page.evaluate("select('title', 'quiet')")
        page.evaluate("commit((p) => { p.titles[2].audio = { gain_db: -1, bitrate: '256k' }; })")
        # (the menu's command and the button in the disc's properties open the same)
        page.evaluate("runCommand('compare_levels')")
        until(page, "!!document.querySelector('#lv-table')")
        page.click("#lv-ok")
        page.evaluate("select('disc')")
        page.click("#disc-levels")
        until(page, "[...document.querySelectorAll('#lv-table tr[data-lv]')].every((r) => !r.textContent.includes('…'))")
        rows = {r.get_attribute("data-lv"): r.inner_text() for r in page.locator("#lv-table tr[data-lv]").all()}
        self.assertIn("ほかより小さい", rows["quiet"])
        self.assertNotIn("ほかより", rows["usual"] + rows["other"] + rows["mute"])
        self.assertIn("—", rows["mute"])
        page.click("#lv-to")
        until(page, "S.project.disc.audio?.loudness === -23 && document.querySelector('#lv-to').disabled")
        # (what a title said about it goes, the rest of its sound stays; one Undo takes it all back)
        self.assertEqual(page.evaluate("S.project.titles[2].audio"), {"bitrate": "256k"})
        self.assertIn("だいたい同じ大きさ", page.locator("#lv-said").inner_text())
        page.click("#lv-ok")
        page.evaluate("undo()")
        until(page, "S.project.disc.audio === undefined && S.project.titles[2].audio.gain_db === -1")
        self.assertEqual(self.errors, [])

    def test_stop(self):
        """A measuring stopped, or left, stops the work too."""
        page, app = self.page, self.server.app
        started, stopped = threading.Event(), threading.Event()
        self.addCleanup(stopped.set)

        def slow(path, stream=0):
            from oncemore import tools
            token = tools.current_token()
            started.set()
            while not stopped.wait(0.05):
                if token.cancelled:
                    stopped.set()
            token.check()
        patch = mock.patch.object(soundlevels, "measure", slow)
        patch.start()
        self.addCleanup(patch.stop)
        page.evaluate("select('title', 'usual')")
        page.click("#ti-level-go")
        until(page, "!!document.querySelector('#ti-level-stop')")
        self.assertTrue(started.wait(20))
        page.click("#ti-level-stop")
        self.assertTrue(stopped.wait(20))
        until(page, "!!document.querySelector('#ti-level-go')")
        started.clear(), stopped.clear()
        page.evaluate("soundLevelsBox()")
        self.assertTrue(started.wait(20))
        page.keyboard.press("Escape")
        self.assertTrue(stopped.wait(20))
        self.assertEqual((len(app.levels), self.errors), (0, []))


if __name__ == "__main__":
    unittest.main()
