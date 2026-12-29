"""Output-only choices in Build, Check and the queue (§589)."""

import subprocess
import time
from pathlib import Path

from .test_2_sound import tone
from .test_2_sound_page import Pages


class Outputs(Pages):
    def queued(self, server, fmt, choices):
        code, reply = server.call("/api/queue", "POST", dict(format=fmt, kind="folder", choices=choices, fast=True))
        self.assertEqual(code, 200, reply)
        deadline = time.monotonic() + 120
        while True:
            item = server.call("/api/queue")[1]["queue"][-1]
            if item["state"] not in ("waiting", "running"):
                self.assertEqual(item["state"], "done", item)
                return Path(item["output"])
            self.assertLess(time.monotonic(), deadline, item)
            time.sleep(.2)

    def test_mp4_picture_and_original_audio(self):
        d, p = self.show(2, title=dict(angles=["media/other.mp4"], web_quality=19))
        self.ffmpeg("-f", "lavfi", "-i", "color=c=red:s=320x180:r=30000/1001:d=3", "-f", "lavfi", "-i",
                    "sine=frequency=880:duration=3", "-c:v", "libx264", "-c:a", "aac", str(Path(d, "media", "other.mp4")))
        server = self.serve(d)
        with self.page(server) as pg:
            self.title(pg)
            pg.click("[data-lt=build]")
            pg.select_option("#bformat", "mp4")
            pg.select_option('[data-share-angle="t1"]', "1")
            self.assertIn("CRF 19 (title setting)", pg.inner_text("#share-panel"))
            self.assertIn("only angle 2", pg.inner_text("#share-panel"))
            pg.select_option("#bformat", "web")
            self.assertIsNone(pg.evaluate("shareChoices('web')"))
            pg.select_option("#bformat", "mp4")
            pg.click("#share-current")
            choices = pg.evaluate("shareChoices('mp4')")
            self.assertEqual(choices["titles"], ["t1"])
            self.assertEqual(choices["angles"]["t1"]["index"], 1)
        out = self.queued(server, "mp4", choices) / "t1.mp4"
        pixel = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(out), "-vf", "scale=1:1", "-frames:v", "1",
                                         "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
        self.assertGreater(pixel[0], 200)
        self.assertLess(max(pixel[1:]), 35)
        sound = self.hear(str(out))
        self.assertGreater(tone(sound, 300, .3, 1.4), -35)
        self.assertLess(tone(sound, 880, .3, 1.4), -35)
        self.assertAlmostEqual(float(self.probe(str(out))["format"]["duration"]), 2, delta=.15)
        self.assertEqual(self.read(d)["titles"], p["titles"])
        choices["angles"]["t1"]["files"] = ["media/old.mp4"]
        code, reply = server.call("/api/validate", "POST", dict(format="mp4", choices=choices))
        self.assertNotEqual(code, 200, reply)
        self.assertIn("angles changed", str(reply))

    def test_card_without_dvd_buttons_or_dts(self):
        button = dict(id="go", start=0, x=64, y=100, width=240, height=64, action="title:t1")
        d, p = self.show(2, title=dict(buttons=[button]), audio=dict(codec="dts", channels=2))
        server = self.serve(d)
        with self.page(server) as pg:
            self.title(pg)
            pg.click("[data-lt=build]")
            pg.select_option("#bformat", "avchd")
            self.assertEqual(len(pg.evaluate("formatConflicts()")), 2)
            pg.check("[data-omit-buttons]")
            pg.select_option("#inspector [data-convert-dts]", "lpcm")
            self.assertEqual(pg.evaluate("formatConflicts()"), [])
            self.assertTrue(pg.is_visible("#output-pending"))
            pcm = pg.evaluate("shareChoices('avchd')")
            pg.select_option("#bformat", "bluray")
            self.assertEqual(len(pg.evaluate("formatConflicts()")), 1)
            pg.select_option("#bformat", "avchd")
            pg.select_option("#inspector [data-convert-dts]", "ac3")
            choices = pg.evaluate("shareChoices('avchd')")
            self.assertIsNone(pg.evaluate("shareChoices('dvd')"))
        for selected in [pcm, choices]:
            code, reply = server.call("/api/validate", "POST", dict(format="avchd", choices=selected))
            self.assertEqual(code, 200, reply)
        card = self.queued(server, "avchd", choices)
        movie = next((card / "PRIVATE" / "AVCHD" / "BDMV" / "STREAM").glob("*.MTS"))
        self.assertIn("ac3", [s["codec_name"] for s in self.probe(str(movie))["streams"]])
        self.assertEqual(self.read(d)["titles"], p["titles"])
