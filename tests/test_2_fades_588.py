"""What is repeated, what is cleared and what cannot fade (§588)."""
import shutil
import unittest

from .test_2_sound_page import Pages


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Fades(Pages):
    def test_starts_after_the_fade_even_from_zero(self):
        d, p = self.show()
        p["menus"] = [dict(id="top", buttons=[dict(id="a", label="Film", x=180, y=250, action="title:t1")])]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu', 'top')")

            def set_field(key, value):
                field = pg.locator(f'#inspector [data-k="{key}"]')
                field.fill(str(value))
                field.press("Tab")

            set_field("fade_in", 2)
            self.assertIn("2 s", pg.inner_text("#loop-effective"))
            pg.click("#loop-match")
            self.assertEqual(pg.evaluate("curMenu().loop_point"), 2)
            self.assertFalse(pg.locator("#loop-effective").count())
            set_field("loop_point", 3)
            self.assertFalse(pg.locator("#loop-effective").count())
            set_field("loop_point", 1)
            pg.click("#loop-shorten")
            self.assertEqual(pg.evaluate("curMenu().fade_in"), 1)
            self.assertFalse(pg.locator("#loop-effective").count())
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curMenu().fade_in"), 2)
            set_field("loop_point", 0)
            pg.check("#btn-at-loop")
            pg.click("#loop-shorten")
            self.assertFalse(pg.evaluate("curMenu().fade_in || curMenu().buttons_at_loop"))
            pg.evaluate("undo()")
            self.assertTrue(pg.evaluate("curMenu().buttons_at_loop"))

    def test_compare_and_copy_with_constraints(self):
        d, p = self.show(title=dict(fade={"in": 2, "what": "sound"}))
        for k, a in enumerate([{}, {"passthrough": True}], 2):
            p["titles"].append(dict(id=f"t{k}", source="media/film.mp4", audio=a, fade=dict(out=3, what="picture")))
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            self.title(pg)
            pg.click("#snd-fade-all")
            self.assertIn("Remove", pg.inner_text("[data-fade-note=t2]"))
            self.assertIn("cannot be applied", pg.inner_text("[data-fade-note=t3]"))
            pg.check("#others-all")
            pg.uncheck('[data-detail="fades"][value="out"]')
            self.assertNotIn("Remove", pg.inner_text("[data-fade-note=t2]"))
            pg.click("#others-use")
            self.assertEqual(pg.evaluate("P().titles[1].fade"), {"in": 2, "out": 3, "what": "sound"})
            self.assertEqual(pg.evaluate("P().titles[2].fade"), {"out": 3, "what": "picture"})

    def test_a_trim_shows_which_layer_would_be_lost(self):
        logo = dict(text="Opening", x=60, y=60, start=0, end=.5)
        later = dict(text="Ending", x=60, y=60, start=6, end=7)
        with self.page(self.open(seconds=8, overlays=[logo, later])) as pg:
            self.title(pg)
            pg.evaluate("window.notes = []; window.confirm = s => { notes.push(s); return false; }")

            def trim(key, value):
                pg.fill("#trim-" + key, str(value))
                pg.press("#trim-" + key, "Tab")

            trim("in", .5)
            self.assertIn("Opening", pg.evaluate("notes.at(-1)"))
            self.assertIn("00:00:01.500", pg.evaluate("notes.at(-1)"))
            self.assertNotIn("in", pg.evaluate("curTitle()"))
            pg.evaluate("window.confirm = () => true")
            trim("in", 1)
            self.assertEqual(pg.evaluate("curTitle().overlays"), [dict(logo, end=2), later])
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curTitle().overlays"), [logo, later])
            self.assertNotIn("in", pg.evaluate("curTitle()"))
            trim("out", 5)
            self.assertEqual(pg.evaluate("curTitle().overlays"), [logo, dict(later, start=4)])
            pg.evaluate("window.alert = s => notes.push(s); gotoPath('titles[0].overlays[1].start')")
            pg.fill('[data-over-time="start"]', '5')
            pg.press('[data-over-time="start"]', 'Tab')
            self.assertIn('one frame', pg.evaluate("notes.at(-1)"))
            self.assertEqual(pg.evaluate("curTitle().overlays[1].start"), 4)

    def test_rename_lists_matching_buttons_and_estimates_room(self):
        d, p = self.show(title={"name": "Act"})
        p["menus"] = [dict(id="top", buttons=[
            dict(id="b", label="Act", x=630, y=210, action="title:t1"),
            dict(id="custom", label="Play", x=50, y=310, action="title:t1")])]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            self.title(pg)
            pg.evaluate("window.confirm = s => {window.asked=s; return true;}")
            name = "A very long first act"
            pg.fill('#inspector [data-k=name]', name)
            pg.press('#inspector [data-k=name]', 'Tab')
            self.assertIn('top · b', pg.evaluate("window.asked"))
            self.assertIn('right edge', pg.evaluate("window.asked"))
            self.assertEqual(pg.evaluate("P().menus[0].buttons.map(b => b.label)"), [name, "Play"])
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("P().menus[0].buttons"), p["menus"][0]["buttons"])
            self.assertEqual(pg.evaluate("curTitle().name"), "Act")
