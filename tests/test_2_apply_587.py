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
    def test_subtitles_arrive_before_the_title_length(self):
        d = self.disc()
        p = self.read(d)
        Path(d, "media", "words.srt").write_text("1\n00:00:03,000 --> 00:00:04,000\nEnd\n", encoding="utf-8")
        p["titles"][0]["subtitles"] = [dict(file="media/words.srt", lang="en")]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("""() => {
                const request = api, gate = new Promise(resolve => window.releaseLength = resolve);
                S.probes = {};
                window.api = async (path, ...args) => {
                    if (path.startsWith('/api/probe?')) await gate;
                    const result = await request(path, ...args);
                    if (path.startsWith('/api/subtitles?')) document.body.dataset.haveWords = "yes";
                    return result;
                };
                select('title','t1');
            }""")
            pg.click("[data-shift-track]")
            pg.select_option("#shift-dir", "later")
            pg.fill("#shift-by", "0.5")
            pg.locator("body[data-have-words=yes]").wait_for()
            self.assertTrue(pg.is_disabled("#shift-apply"), pg.inner_text("#shift-summary"))
            pg.evaluate("releaseLength()")
            pg.locator("#shift-rows td").first.wait_for()
            self.assertIn("Partly outside", pg.inner_text("#shift-rows"))
            self.assertTrue(pg.is_enabled("#shift-apply"))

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

    def test_a_late_start_cannot_evict_the_new_sound(self):
        d = self.disc()
        p = self.read(d)
        self.ffmpeg("-f", "lavfi", "-i", "sine=frequency=880:duration=4", Path(d, "media", "other.wav"))
        p["titles"][0].update(audio_tracks=[dict(source="media/a.mp4", lang="ja"),
                                            dict(source="media/other.wav", lang="ja")])
        Path(d, "media", "words.srt").write_text("1\n00:00:00,000 --> 00:00:04,000\nHi\n", encoding="utf-8")
        p["titles"][0]["subtitles"] = [dict(file="media/words.srt", lang="en")]
        p["disc"]["first_play"] = "title:t1"
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("""() => {
              const f = window.fetch;
              window.starts = [];
              window.fetch = async (u, o) => {
                if (u === '/api/sound_preview' && o?.method === 'POST') {
                  const {track} = JSON.parse(o.body);
                  if (!track && !window.release) await new Promise(r => window.release = r);
                  window.starts.push(track);
                }
                return f(u, o);
              };
              runCommand('preview');
            }""")
            pg.wait_for_function("() => !!window.release && !document.querySelector('#sim-video').disabled")
            self.assertIn("other.wav", pg.text_content("#sim-audio"))
            pg.select_option("#sim-audio", "2")
            self.assertIn("Audio 2", pg.inner_text("#sim-flags"))
            pg.select_option("#sim-sub", "1")
            self.assertIn("Audio 2 · Subtitles 1", pg.inner_text("#sim-flags"))
            pg.select_option("#sim-sub", "0")
            self.assertIn("Audio 2 · Subtitles off", pg.inner_text("#sim-flags"))
            pg.evaluate("window.release()")
            pg.wait_for_function("() => window.starts.length >= 2")
            self.assertEqual(pg.evaluate("window.starts.slice(0, 2)"), [0, 1])
            pg.wait_for_function("() => [...S.titleSounds][0]?.sound.currentTime > 0.1")
