"""Choose what carries across a join or a group of menu links (§594)."""
import os
import unittest

from oncemore import tools
from .test_2_overlap_576 import Overlap


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class Choices(Overlap):
    def test_mixed_effects_and_durations(self):
        buttons = [
            dict(id="play", x=40, y=130, size=22, label="PLAY", action="title:t1", override="stop",
                 transition_effect="wipeleft", transition_duration=1.3),
            dict(id="more", x=210, y=130, size=22, label="MORE", action="playall"),
            dict(id="end", x=370, y=130, size=22, label="END", action="stop"),
            dict(id="movie", x=530, y=130, size=22, label="MOVIE", action="title:t1", transition="media/a.mp4")]
        with self.page(self.serve(self.disc(buttons)), size=(1280, 720)) as pg:
            pg.evaluate("select('menu','top')")
            for i in range(4):
                pg.click(f'#stage [data-kind=button][data-i="{i}"]', modifiers=["Shift"] if i else [])
            self.assertEqual(pg.locator("#ms-effect").count(), 1)
            self.assertEqual(pg.input_value("#ms-effect"), "")
            self.assertIn("END", pg.inner_text("#ms-skip"))
            self.assertIn("MOVIE", pg.inner_text("#ms-skip"))
            pg.fill("#ms-seconds", "2.4")
            pg.press("#ms-seconds", "Tab")
            self.assertEqual(pg.evaluate("curMenu().buttons"), [dict(buttons[0], transition_duration=2.4), *buttons[1:]])
            pg.select_option("#ms-effect", "wiperight")
            changed = [dict(buttons[0], transition_effect="wiperight", transition_duration=2.4),
                       dict(buttons[1], transition_effect="wiperight"), *buttons[2:]]
            self.assertEqual(pg.evaluate("curMenu().buttons"), changed)
            # Tab commits before the inspector is drawn again (§511). Wait
            # for both durations to be represented in the new field.
            pg.wait_for_function("() => document.querySelector('#ms-seconds')?.placeholder === t('multi_mixed')")
            self.assertEqual(pg.input_value("#ms-seconds"), "")
            pg.fill("#ms-seconds", "1.7")
            pg.press("#ms-seconds", "Tab")
            self.assertEqual(pg.evaluate("curMenu().buttons"), [
                dict(changed[0], transition_duration=1.7), dict(changed[1], transition_duration=1.7), *buttons[2:]])
            pg.select_option("#ms-effect", "__none__")
            self.assertEqual(pg.evaluate("curMenu().buttons"), [
                {k: v for k, v in buttons[0].items() if not k.startswith("transition")}, *buttons[1:]])

    def test_fade_waits_on_last_clip(self):
        d = self.disc()
        for f in ("b.mp4", "c.mp4"):
            self.video(os.path.join(d, "media", f), seconds=3)
        p = self.read(d)
        title = p["titles"][0]
        a = dict(source=title.pop("source"), transition="fade", transition_duration=1.2)
        b, c = dict(source="media/b.mp4"), dict(source="media/c.mp4")
        title["clips"] = [a, b]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title','t1')")
            pg.click("tr[data-clip='0'] [data-join-sample]")
            pg.wait_for_function("() => document.querySelector('#pl-movie')?.src.includes('#t=')")
            self.assertIn("00:00:02.", pg.inner_text("#pl-progress"))
            self.assertIn("00:00:05.", pg.inner_text("#pl-progress"))
            pg.keyboard.press("Escape")
            pg.click("tr[data-clip='0'] [data-cmv='1']")
            self.assertEqual(pg.evaluate("curTitle().clips"), [b, a])
            self.assertEqual(pg.locator("#clip-waiting").count(), 1)
            self.assertIn("1.2", pg.inner_text("#clip-waiting"))
            pg.click('.meta-line [data-seen="clips"]')
            self.assertTrue(pg.evaluate("document.activeElement.matches('.clips input[data-cf=in]')"))
            pg.click("tr[data-clip='1'] [data-cmv='-1']")
            self.assertEqual(pg.evaluate("curTitle().clips"), [a, b])
            self.assertEqual(pg.locator("#clip-waiting").count(), 0)
            pg.click("tr[data-clip='0'] [data-cmv='1']")
            pg.select_option("#clip-add", c["source"])
            pg.keyboard.press("Escape")
            self.assertEqual(pg.evaluate("curTitle().clips"), [b, a])
            pg.select_option("#clip-add", c["source"])
            pg.click("#join-cut")
            self.assertEqual(pg.evaluate("curTitle().clips"), [b, dict(source=a["source"]), c])
            pg.evaluate("undo()")
            pg.select_option("#clip-add", c["source"])
            pg.click("#join-keep")
            self.assertEqual(pg.evaluate("curTitle().clips"), [b, a, c])
            pg.evaluate("undo()")
            pg.click("#clip-clear")
            self.assertEqual(pg.evaluate("curTitle().clips"), [b, dict(source=a["source"])])

    def test_replace_one_song(self):
        d = self.disc()
        for name, seconds in [("long", 6), ("short", 2)]:
            self.ffmpeg("-f", "lavfi", "-i", f"sine=duration={seconds}", os.path.join(d, "media", name + ".wav"))
        first = dict(file="media/long.wav", volume_db=-8, duck_db=9, start=1, to=4)
        second = dict(file="media/long.wav", start=2)
        p = self.read(d)
        p["titles"][0]["audio"] = dict(music=[first])
        p["titles"].append(dict(id="t2", name="More", source="media/a.mp4", audio=dict(music=[second])))
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title','t1')")
            pg.locator('.snd[data-snd="music:0"]').first.click(button="right")
            pg.locator(".popup button").filter(has_text="Replace asset").first.click()
            self.assertTrue(pg.is_checked('[data-use="0"]'))
            self.assertFalse(pg.is_checked('[data-use="1"]'))
            self.assertIn("00:00:01", pg.inner_text("#ra-list"))
            pg.select_option("#ra-to", "media/short.wav")
            self.assertEqual(pg.locator("#ra-impact").count(), 1)
            pg.wait_for_function("() => document.querySelector('#ra-impact').textContent.includes('00:00:02')")
            self.assertIn("Film", pg.inner_text("#ra-impact"))
            self.assertNotIn("More", pg.inner_text("#ra-impact"))
            pg.check("#ra-all")
            self.assertTrue(pg.is_checked('[data-use="1"]'))
            pg.uncheck('[data-use="1"]')
            pg.click("#ra-ok")
            pg.wait_for_function("() => document.querySelector('#modal').hidden")
            songs = "P().titles.map(t => t.audio.music[0])"
            self.assertEqual(pg.evaluate(songs), [dict(first, file="media/short.wav"), second])
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate(songs), [first, second])
