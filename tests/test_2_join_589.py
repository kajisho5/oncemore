"""The joined file follows its preview down to the time of every frame (§589)."""
import json
import shutil
import subprocess
import time
import unittest
from pathlib import Path

from .test_2_sound_page import Pages


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg and ffprobe")
class Joined(Pages):
    def test_order_and_fixed_rate(self):
        d = self.folder()
        p = dict(version=1, disc=dict(label="JOIN", standard="NTSC", aspect="16:9", first_play="title:t1"),
                 titles=[dict(id="t1", source="media/film.mp4")], menus=[])
        self.video(str(Path(d, "media", "film.mp4")), seconds=3, rate="24000/1001")
        self.video(str(Path(d, "media", "second.mp4")), seconds=3, rate="60000/1001")
        p["titles"].append(dict(id="t2", source="media/second.mp4", name="Second"))
        p["disc"]["web"] = dict(height=480)
        self.write(d, p)
        server = self.serve(d)
        with self.page(server) as pg:
            self.title(pg)
            pg.wait_for_function("() => S.probes['media/film.mp4']?.height && S.probes['media/second.mp4']?.height")
            pg.click("[data-lt=build]")
            pg.select_option("#bformat", "mp4")
            pg.check('input[name=mp4kind][value=joined]')
            self.assertIn("854 × 480 · 23.976 fps", pg.inner_text("#join-plan"))
            self.assertIn("Second", pg.inner_text("#join-plan"))
            pg.select_option("#join-size", "720")
            pg.select_option("#join-rate", "25")
            self.assertIn("1280 × 720 · 25 fps", pg.inner_text("#join-plan"))
            self.assertNotEqual(pg.evaluate("t('join_hint')"), pg.evaluate("t('join_fixed_hint')"))
            self.assertIn(pg.evaluate("t('join_fixed_hint')"), pg.inner_text("#join-plan"))
            opts = pg.evaluate("shareChoices('mp4')")
            self.assertEqual((opts["join_height"], opts["join_rate"]), (720, "25"))
            pg.evaluate("S.mp4Joined = false")
            self.assertIsNone(pg.evaluate("shareChoices('mp4')"))
        for choices, height, rate in [({}, 480, 24000/1001), (opts, 720, 25)]:
            code, job = server.call("/api/queue", "POST", dict(format="mp4", joined=True, choices=choices, fast=True))
            self.assertEqual(code, 200, job)
            deadline = time.monotonic() + 120
            while True:
                last = server.call("/api/queue")[1]["queue"][-1]
                if last["state"] not in ("running", "waiting"):
                    break
                self.assertLess(time.monotonic(), deadline, last)
                time.sleep(.2)
            self.assertEqual(last["state"], "done", last)
            data = json.loads(subprocess.check_output([
                "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                "frame=width,height,pts_time:chapter=start_time", "-of", "json", last["output"]]))
            self.assertEqual(len(data["chapters"]), 2)
            self.assertAlmostEqual(float(data["chapters"][1]["start_time"]), 3, delta=.1)
            self.assertAlmostEqual(len(data["frames"])/rate, 6, delta=.15)
            for i, frame in enumerate(data["frames"]):
                self.assertEqual((frame["width"], frame["height"]), (854 if height == 480 else 1280, height))
                self.assertAlmostEqual(float(frame["pts_time"]), i/rate, delta=.0001)
        self.assertEqual(self.read(d), p)
