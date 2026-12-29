"""Per-picture choices, selection, timing and the rendered result (§542)."""
import unittest
from pathlib import Path

from oncemore import tools

from .engine20 import Case


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class Choices(Case):
    def project(self, count=2, **options):
        d = self.folder()
        media = Path(d, "media")
        media.mkdir()
        for name in ["red", "blue"]:
            self.ffmpeg("-f", "lavfi", "-i", f"color={name}:s=160x180", "-frames:v", 1, media / (name + ".png"))
        for n in (2, 6):
            self.ffmpeg("-f", "lavfi", "-i", f"sine=duration={n}", media / f"{n}.wav")
        slides = [dict(image="media/red.png") for _ in range(count)]
        slides[0].update(duration=2, fit="fit", pan_zoom=dict(direction="in", amount=0.2), transition="wipeleft", transition_duration=0.3)
        slides[-1]["duration"] = 4
        self.write(d, dict(version=1, disc=dict(label="SHOW", standard="NTSC", aspect="16:9", first_play="title:t1"),
                           titles=[dict(id="t1", slideshow=dict(slides=slides, **options))], menus=[]))
        return d

    def test_preview_only_the_pair(self):
        d = self.project(3, audio="media/6.wav", fit_to_audio=True, audio_fade=0.4, pan_zoom=True)
        with self.page(self.serve(d), lang="ja-JP") as pg:
            pg.evaluate("select('title','t1')")
            pg.locator("[data-zoom-box]").nth(1).click()
            self.assertEqual(pg.input_value("#ss-way"), "out")
            pg.fill("#ss-amount", "25")
            pg.click("#ss-photo", position={"x": 12, "y": 10})
            self.assertLess(float(pg.input_value("#ss-point-x")), 10)
            self.assertEqual(pg.locator("#ss-rect").evaluate("el => el.style.width"), "80%")
            pg.click("#ss-zoom-ok")
            self.saved(pg)
            before = self.read(d)
            slide = before["titles"][0]["slideshow"]["slides"][1]
            self.assertEqual(slide["pan_zoom"]["amount"], .25)
            self.assertEqual(pg.locator("[data-ss-pair]").count(), 2)
            with pg.expect_request("**/api/slideshow", timeout=120000) as req:
                pg.locator("[data-ss-pair]").nth(1).click()
            pair = req.value.post_data_json["project"]["titles"][0]["slideshow"]
            self.assertNotIn("audio", pair)
            self.assertEqual(len(pair["slides"]), 2)
            self.assertEqual(pair["slides"][0]["pan_zoom"]["direction"], "out")
            self.assertAlmostEqual(sum(s["duration"] for s in pair["slides"]), 4.90, places=2)
            pg.wait_for_function("""() => document.querySelector('#ss-pair-video').readyState >= 2 ||
                !document.querySelector('#ss-making').hidden && /error|失敗|できません/i.test(document.querySelector('#ss-making').textContent)""", timeout=180000)
            self.assertTrue(pg.is_visible("#ss-pair-video"), pg.inner_text("#ss-making"))
            self.assertEqual(self.read(d), before)
            pg.keyboard.press("Escape")
            pg.locator("[data-zoom-box]").nth(1).click()
            pg.click("#ss-clear-motion")
            self.saved(pg)
            self.assertNotIn("pan_zoom", self.read(d)["titles"][0]["slideshow"]["slides"][1])

    def test_music_and_manual(self):
        d = self.project(audio="media/6.wav", fit_to_audio=True, audio_fade=0.4)
        with self.page(self.serve(d), lang="ja-JP") as pg:
            pg.evaluate("select('title','t1')")
            self.assertIn("カット", pg.inner_text("#ss-manual-note"))
            pg.select_option("[data-swap-music]", "media/2.wav")
            pg.wait_for_function("() => S.tl.dur === 2")
            ticks = pg.locator("#tl-ruler .tick").all_inner_texts()
            self.assertEqual(ticks[:3], ["00:00", "00:00.5", "00:01"])
            self.assertIn("0.7", pg.locator("[data-fitted]").first.inner_text())
            self.assertIn("1.3", pg.locator("[data-fitted]").last.inner_text())
            pg.click("[data-rmmusic]")
            self.assertFalse(pg.evaluate("curTitle().slideshow.fit_to_audio"))
            self.assertEqual(pg.evaluate("S.tl.dur"), 6)
            pg.select_option("#ss-audio", "media/2.wav")
            self.assertTrue(pg.is_checked("#ss-fitaudio"))
            self.assertEqual(pg.input_value("#ss-afade"), "0.4")
            pg.uncheck("#ss-fitaudio")
            self.assertEqual(pg.evaluate("S.tl.dur"), 6)
            pg.check("#ss-fitaudio")
            self.saved(pg)
            pg.reload()
            pg.wait_for_function("() => typeof P === 'function' && P()?.titles?.length")
            pg.evaluate("select('title','t1')")
            pg.wait_for_function("() => S.tl.dur === 2")
            pg.check("#ss-manual")
            self.assertFalse(pg.evaluate("curTitle().slideshow.audio"))
            pg.uncheck("#ss-manual")
            self.assertTrue(pg.is_checked("#ss-fitaudio"))
            self.assertEqual(pg.evaluate("S.tl.dur"), 2)
            pg.click("#ss-play")
            pg.wait_for_function("() => document.querySelector('#player')?.duration > 0", timeout=180000)
            self.assertAlmostEqual(pg.evaluate("document.querySelector('#player').duration"), 2, delta=0.12)
            self.assertIn("1.3", pg.locator("[data-fitted]").last.inner_text())

    def test_targets_and_reset(self):
        d = self.project(count=4)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title','t1')")
            pg.click('[data-sl-check="1"]')
            pg.click('[data-sl-check="3"]', modifiers=["Shift"])
            self.assertEqual(pg.locator("[data-sl-check]:checked").count(), 3)
            pg.locator("[data-sl-apply]").first.click()
            pg.check("#ss-untouched")
            self.assertIn("2", pg.inner_text("#ss-apply-ok"))
            pg.uncheck("[data-sl-part=transition]")
            pg.click("#ss-apply-ok")
            self.assertEqual(pg.evaluate("curTitle().slideshow.slides.map(s => s.duration)"), [2, 2, 2, 4])
            self.assertFalse(pg.evaluate("curTitle().slideshow.slides[1].transition_duration"))
            self.assertEqual(pg.evaluate("curTitle().slideshow.slides[1].pan_zoom.amount"), 0.2)
            for n in (0, 1, 2):
                pg.check(f'[data-sl-check="{n}"]')
            pg.click("#ss-reset-selected")
            self.assertEqual(pg.evaluate("curTitle().slideshow.slides.map(s => Object.keys(s).length)"), [1, 1, 1, 2])

    def test_image_and_margins(self):
        d = self.project()
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title','t1')")
            before = pg.evaluate("curTitle().slideshow.slides")
            pg.locator("[data-swap-picture]").first.select_option("media/blue.png")
            self.assertEqual(pg.evaluate("curTitle().slideshow.slides"), [dict(before[0], image="media/blue.png"), before[1]])
            self.assertTrue(pg.locator("[data-previous]").first.is_visible())
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curTitle().slideshow.slides"), before)
            rgb = pg.locator("#ss-bg + .clr-text")
            rgb.click()
            rgb.fill("#13579B")
            self.assertIsNone(rgb.get_attribute("list"))
            rgb.press("Enter")
            pg.wait_for_function("() => curTitle().slideshow.background_color === '#13579B'")
            self.assertEqual(pg.locator("[data-slide] img").first.evaluate("i => getComputedStyle(i).backgroundColor"), "rgb(19, 87, 155)")
            rgb.fill("#2468AC")
            rgb.dispatch_event("keyup", {"key": "Enter"})
            pg.wait_for_function("() => curTitle().slideshow.background_color === '#2468AC'")
            pg.select_option("#ss-fit", "fill")
            self.assertEqual(pg.locator("[data-slide] img").last.evaluate("i => getComputedStyle(i).objectFit"), "cover")
            pg.click("#ss-bg-reset")
            self.assertFalse(pg.evaluate("'background_color' in curTitle().slideshow"))

    def test_order(self):
        d = self.project()
        with self.page(self.serve(d)) as pg:
            pg.evaluate("slideshowPickBox(['media/red.png','media/blue.png','media/stills/bg.png'])")
            self.assertEqual(pg.locator("[data-pick][aria-pressed=true]").count(), 2)
            pg.locator("[data-pick-down]").first.click()
            self.assertEqual(pg.locator(".ss-pick-n").first.inner_text(), "2")
            pg.click('[data-pick="2"]')
            pg.click("#ss-pick-ok")
            self.assertEqual(pg.evaluate("P().titles.at(-1).slideshow.slides.map(s => s.image)"),
                             ["media/blue.png", "media/red.png", "media/stills/bg.png"])

    def test_short_song(self):
        d = self.project(count=4, audio="media/2.wav", fit_to_audio=True)
        with self.page(self.serve(d), size=(1280, 720)) as pg:
            pg.evaluate("select('title','t1')")
            pg.wait_for_function("() => S.tl.dur === 4.4")
            self.assertEqual(pg.evaluate("lenOf(curTitle())"), "00:00:04")
            self.assertIn("2.4", pg.inner_text("#ss-overrun"))
            self.assertGreater(pg.locator("[data-swap-music]").bounding_box()["width"], 100)
            self.assertEqual(pg.evaluate("titleParts(curTitle()).map(p => p.lasts)"), [1.1] * 4)
