"""Web text tracks, from the disc inspector to the exported WebVTT (§79)."""
import json
from pathlib import Path
import shutil
import unittest

from .test_2_sound_page import Pages


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class WebSubtitles(Pages):
    def example(self):
        d, p = self.show(seconds=5)
        for lang, words in [("ja", "夜の海"), ("en", "Night at sea")]:
            Path(d, "media", lang + ".srt").write_text(
                "1\n00:00:00,200 --> 00:00:04,800\n" + words + "\n", encoding="utf-8")
        p["titles"][0]["subtitles"] = [
            dict(file="media/ja.srt", lang="ja", default=True),
            dict(file="media/en.srt", lang="en", position="top", color="#00FFFF",
                 style=dict(align="right", size=36, outline_width=0))]
        p["disc"]["subtitle_style"] = dict(size=48, margin=100, align="left", color="#00FF00",
                                           outline="#FF0000", outline_width=5)
        self.write(d, p)
        return d, p

    def test_web_tracks_keep_individual_placement_and_look(self):
        d, _ = self.example()
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "-o", out)
        data = Path(out, "disc.js").read_text(encoding="utf-8").split("=", 1)[1]
        ja, en = json.loads(data.rstrip().rstrip(";"))["titles"]["t1"]["subtitles"]
        self.assertEqual(ja["look"]["color"], "#00FF00")
        self.assertAlmostEqual(ja["look"]["size"], 48 / 480)
        self.assertEqual(ja["look"]["outline"], "#FF0000")
        self.assertAlmostEqual(ja["look"]["width"], 5 / 480)
        self.assertEqual(en["look"]["color"], "#00FFFF")
        self.assertAlmostEqual(en["look"]["size"], 36 / 480)
        self.assertEqual(en["look"]["width"], 0)
        self.assertIn("00:00:00.200 --> 00:00:04.800 line:66.67% position:11.72% align:left\n夜の海",
                      Path(out, ja["src"]).read_text(encoding="utf-8"))
        self.assertIn("line:0 position:88.28% align:right\nNight at sea", Path(out, en["src"]).read_text(encoding="utf-8"))

    def test_disc_sample_and_before_build(self):
        d, _ = self.example()
        with self.page(self.serve(d), lang="ja-JP", size=(1250, 820)) as pg:
            pg.evaluate("select('disc')")
            sample = pg.locator("#inspector .web-sub-example text")
            self.assertEqual(sample.get_attribute("fill"), "#00FF00")
            self.assertEqual(sample.get_attribute("stroke"), "#FF0000")
            self.assertEqual(sample.get_attribute("text-anchor"), "start")
            pg.select_option('#inspector [data-k="subtitle_style.align"]', "right")
            self.assertEqual(sample.get_attribute("text-anchor"), "end")
            self.assertIn("行間", pg.inner_text("#inspector"))
            self.assertIn("web-sub-example", pg.evaluate("sharePanel('web')"))
            self.assertIn("ブラウザー", pg.evaluate("sharePanel('web', true)"))
            self.assertIn("フォントファイルと行間", pg.evaluate("sharePanel('web', true)"))

    def test_which_forced_track_is_omitted_at_start(self):
        d, p = self.example()
        p["titles"][0]["subtitles"][1]["forced"] = True
        self.write(d, p)
        with self.page(self.serve(d), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("select('title','t1')")
            pg.locator('[data-sub="1"] [data-k=forced]').wait_for()
            warnings = pg.locator("#web-initial")
            self.assertEqual(warnings.count(), 1)
            for text in (warnings.inner_text(), pg.evaluate("shareWarnings('web', true)")):
                self.assertIn("ja.srt", text)
                self.assertIn("en.srt", text)
                self.assertIn("同時には表示されません", text)
            pg.uncheck('[data-sub="0"] [data-k=default]')
            self.assertIn("en.srt", warnings.inner_text())
            self.assertNotIn("同時には表示されません", warnings.inner_text())
            self.assertNotIn("ja.srt", pg.evaluate("shareWarnings('web', true)"))
            self.assertTrue(pg.is_checked('[data-sub="1"] [data-k=forced]'))
            pg.evaluate("undo()")
            pg.evaluate("flushSave()")
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "-o", out)
        data = Path(out, "disc.js").read_text(encoding="utf-8").split("=", 1)[1]
        ja, en = json.loads(data.rstrip().rstrip(";"))["titles"]["t1"]["subtitles"]
        self.assertTrue(ja["default"] and en["forced"])
        self.assertFalse(en["default"] or ja["forced"])
