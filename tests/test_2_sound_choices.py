"""Resolve copy conflicts and compare actual destinations before applying sound edits (§582)."""
import shutil
import unittest

from .test_2_sound_page import Pages


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class SoundChoices(Pages):
    def test_copy_and_codec(self):
        original = dict(codec="ac3", channels=6, bitrate="384k", denoise_db=8, gain_db=-3)
        with self.page(self.open(audio=original, fade={"in": 2}), lang="ja-JP") as pg:
            self.title(pg)
            codec = pg.locator('#inspector [data-k="audio.codec"]')
            pg.wait_for_function("() => document.querySelector('#dts-source')?.textContent.includes('AAC')")
            self.assertIn("5.1", pg.inner_text("#pcm-change"))
            pg.evaluate("window.confirm = msg => { window.question=msg; return false; }")
            codec.select_option("dts")
            self.assertIn("8 dB", pg.evaluate("window.question"))
            self.assertEqual(self.audio(pg), original)
            pg.evaluate("window.confirm = () => true")
            codec.select_option("dts")
            self.assertIn("DTS", pg.inner_text("#snd-props"))
            self.assertEqual(pg.evaluate("curTitle().fade"), {"in": 2, "what": "picture"})
            pg.click("#encode-audio")
            self.saved(pg)
            self.assertEqual(self.read(self.dir)["titles"][0]["audio"], original)
            self.assertEqual(pg.evaluate("curTitle().fade"), {"in": 2})
            codec.select_option("lpcm")
            pg.select_option('#inspector [data-k="audio.lpcm_bits"]', "24")
            codec.select_option("ac3")
            codec.select_option("lpcm")
            self.saved(pg)
            self.assertEqual(self.read(self.dir)["titles"][0]["audio"]["lpcm_bits"], 24)
            self.assertNotIn("bitrate", self.audio(pg))

    def test_saved_conflicts(self):
        with self.page(self.open(audio=dict(codec="dts", denoise_db=7), fade={"out": 1}, **{"in": 0}), lang="ja-JP") as pg:
            self.title(pg)
            self.assertIn("DTS", pg.inner_text("#trim-clash"))
            self.assertIn("7 dB", pg.inner_text("#copy-noise"))
            pg.click("#copy-quiet")
            self.assertNotIn("denoise_db", self.audio(pg))
            pg.evaluate("gotoPath('titles[0].fade')")
            self.assertTrue(pg.evaluate("document.activeElement.matches('#fade-picture')"))
            pg.click("#fade-picture")
            self.assertEqual(pg.evaluate("curTitle().fade"), {"out": 1, "what": "picture"})
            pg.click("#trim-clear")
            self.assertFalse(pg.evaluate("'in' in curTitle()"))
            for audio in (dict(codec="dts"), dict(passthrough=True)):
                pg.evaluate("a => commit(p => {p.titles[0].in = 0.5; p.titles[0].audio = a})", audio)
                pg.click("#trim-encode")
                self.assertEqual(pg.evaluate("curTitle().in"), 0.5)
                self.assertFalse(pg.evaluate("sndCopied(curTitle())"))

    def test_apply_what_can_change(self):
        with self.page(self.open(audio=dict(delay_ms=95, gain_db=-2, denoise_db=5), more=3), lang="ja-JP") as pg:
            self.title(pg)
            pg.evaluate("""commit(p => {
              p.titles[1].audio = {gain_db: -8, loudness: -17};
              p.titles[2].audio = {passthrough:true};
              p.titles[3].audio = {codec:'dts'};
            })""")
            pg.click("#snd-noise-all")
            pg.uncheck("[data-part=noise]")
            pg.check("[data-part=delay_ms]")
            pg.check("[data-other=t3]")
            pg.check("[data-other=t4]")
            self.assertTrue(pg.is_disabled("#others-use"))
            pg.check("[data-other=t2]")
            self.assertIn("95", pg.inner_text("[data-audio-note=t2]"))
            self.assertIn("DTS", pg.inner_text("[data-audio-note=t4]"))
            self.assertIn("2", pg.inner_text("#others-count"))
            pg.click("#others-use")
            self.assertEqual(pg.evaluate("P().titles.slice(1).map(x => x.audio)"),
                             [dict(delay_ms=95, gain_db=-8, loudness=-17), dict(passthrough=True), dict(codec="dts")])
            pg.click("#snd-noise-all")
            pg.check("[data-other=t4]")
            pg.check("[data-recode=t4]")
            pg.click("#others-use")
            self.assertEqual(pg.evaluate("P().titles[3].audio"), dict(codec="ac3", denoise_db=5))

    def test_loudness_target(self):
        with self.page(self.open(audio=dict(gain_db=-3), more=1)) as pg:
            self.title(pg)
            pg.evaluate("soundLevelsBox()")
            pg.check("[data-match-level=t1]")
            pg.fill("#lv-target", "-16")
            self.assertIn("-19", pg.inner_text("#lv-plan"))
            pg.click("#lv-some")
            self.assertEqual(self.audio(pg), dict(gain_db=-3, loudness=-16))
            self.assertEqual(pg.evaluate("P().titles[1].audio"), dict(gain_db=-3))
            pg.check("#lv-reset-gain")
            pg.click("#lv-some")
            self.assertEqual(self.audio(pg), dict(loudness=-16))
