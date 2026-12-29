"""See which instance and which subtitle times an edit will change (§587)."""
import shutil
import unittest
from pathlib import Path

from .test_2_picture_page import Pages
from .test_2_picture_over_page import BLUE, BOX
from .test_2_overlap_576 import Overlap


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Copies(Pages):
    def test_choose_a_layer_and_leave_the_other_one_alone(self):
        earlier = dict(BOX, x=200, opacity=.3, start=0, end=1)
        later = dict(BOX, x=460, opacity=.7, start=2, end=3)
        s = self.open([dict(BLUE[0], overlays=[BOX]), dict(BLUE[1], transcode="auto", overlays=[earlier, later])],
                      {"blue.mp4": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=720x480:d=4:r=25", "-pix_fmt", "yuv420p", p),
                       "red.png": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=red:s=100x60", "-frames:v", "1", p)})
        with self.page(s) as pg:
            self.title(pg)
            pg.evaluate("S.titleSeek(2)")
            pg.click('.ov-box[data-ov="0"]')
            pg.click("#ov-others")
            pg.click("#others-all")
            self.assertTrue(pg.is_disabled("#others-use"))
            self.assertIn("00:00:02.000", pg.text_content("[data-ov-match=t2]"))
            pg.select_option("[data-ov-match=t2]", "0")
            pg.uncheck("[data-part=ov_times]")
            pg.uncheck("[data-part=ov_style]")
            pg.click("#others-use")
            updated = [dict(earlier, x=100), later]
            self.assertEqual(pg.evaluate("P().titles[1].overlays"), updated)
            pg.click("#ov-others")
            pg.select_option("[data-ov-match=t2]", "add")
            pg.click("#others-use")
            self.assertEqual(pg.evaluate("P().titles[1].overlays"), updated + [BOX])


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Shift(Overlap):
    def test_compare_then_cancel_or_apply(self):
        d = self.disc()
        p = self.read(d)
        sub = Path(d, "media", "words.srt")
        original = "".join(f"{i}\n00:00:0{i},000 --> 00:00:0{i+1},000\nLine {i}\n\n" for i in (1, 2, 3))
        sub.write_text(original, encoding="utf-8")
        p["titles"][0]["subtitles"] = [dict(file="media/words.srt", lang="en")]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title','t1')")
            pg.click("[data-shift-track]")
            pg.locator("#shift-rows td").first.wait_for()
            pg.fill("#shift-by", "2")
            self.assertIn("Outside the title", pg.inner_text("#shift-rows"))
            pg.click("#shift-cancel")
            self.assertNotIn("offset", pg.evaluate("curTitle().subtitles[0]"))
            pg.click("[data-shift-track]")
            pg.select_option("#shift-dir", "later")
            pg.fill("#shift-by", "0.5")
            rows = pg.locator("#shift-rows")
            rows.locator("td", has_text="00:00:01.500").wait_for()
            self.assertIn("Partly outside", rows.inner_text())
            previous = rows.inner_text()
            pg.fill("#shift-by", "-0.1")
            self.assertTrue(pg.is_disabled("#shift-apply"))
            self.assertTrue(pg.inner_text("#shift-bad"))
            self.assertEqual(previous, rows.inner_text())
            pg.fill("#shift-by", "0.5")
            pg.click("#shift-apply")
            pg.evaluate("flushSave()")
            self.assertEqual(self.read(d)["titles"][0]["subtitles"][0]["offset"], -.5)
            self.assertEqual(sub.read_text(encoding="utf-8"), original)

    def test_follow_only_the_chosen_buttons_when_reordering(self):
        d = self.disc()
        p = self.read(d)
        subs = [dict(file="media/a.srt", lang="ja"),
                dict(file="media/b.srt", lang="en", default=True, offset=.5, style=dict(size=25))]
        for s in subs:
            Path(d, s["file"]).write_text("1\n00:00:01,000 --> 00:00:02,000\nHi\n", encoding="utf-8")
        p["titles"][0]["subtitles"] = subs
        buttons = p["menus"][0]["buttons"]
        buttons[0]["subtitle"] = 2
        buttons[1]["action"] = "subtitle:1"
        buttons[2]["action"] = "subtitle:off"
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title','t1')")
            down = pg.locator('[data-sub="0"] [data-track-step="1"]')
            down.click()
            self.assertEqual(pg.locator('[data-track-link]').count(), 2)
            self.assertTrue(pg.is_checked('[data-track-link="0"]'))
            self.assertFalse(pg.is_checked('[data-track-link="1"]'))
            pg.click('#track-cancel')
            self.assertEqual(pg.evaluate('curTitle().subtitles'), subs)
            down.click()
            pg.click('#track-apply')
            self.assertEqual(pg.evaluate('curTitle().subtitles'), subs[::-1])
            moved = pg.evaluate('P().menus[0].buttons')
            self.assertEqual(moved, [dict(buttons[0], subtitle=1), *buttons[1:]])
            pg.evaluate('undo()')
            self.assertEqual(pg.evaluate('P().menus[0].buttons'), buttons)
            self.assertEqual(pg.evaluate('curTitle().subtitles'), subs)
            down.click()
            pg.uncheck('[data-track-link="0"]')
            pg.check('[data-track-link="1"]')
            pg.click('#track-apply')
            self.assertEqual(pg.evaluate('P().menus[0].buttons'),
                             [buttons[0], dict(buttons[1], action="subtitle:2"), buttons[2]])
