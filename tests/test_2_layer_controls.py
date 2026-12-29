"""The placed picture, not the other use of its file, owns these changes (§492)."""
from .test_2_picture_page import Pages
from .test_2_picture_over_page import BLUE, BOX


class LayerControls(Pages):
    def layers(self, first):
        return self.open([dict(BLUE[0], overlays=[first, dict(BOX, x=430)])], {
            "blue.mp4": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=720x480:d=4:r=25", "-pix_fmt", "yuv420p", p),
            "red.png": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=red:s=100x60", "-frames:v", "1", p),
            "tall.png": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=yellow:s=60x100", "-frames:v", "1", p)})

    def select_layer(self, pg):
        self.title(pg)
        pg.evaluate("S.titleSeek(2)")
        pg.click('.ov-box[data-ov="0"]')
        pg.locator("#over-panel").wait_for()
        self.assertTrue(pg.locator("#over-panel").evaluate("p => p.scrollWidth <= p.clientWidth"))

    def finish_edit(self, pg, field, value):
        field.click()
        field.fill(value)
        self.assertEqual(field.input_value(), value)
        field.press("Tab")
        # Leaving a typed field commits first, then repaints the other
        # controls after focus moves (§511). Check both once that finishes.
        pg.wait_for_function("() => !left && !renderDepth")

    def test_change_one_picture(self):
        first = dict(BOX, w=120, h=75, opacity=.7, fade_in=.5, rotate=20, flip="horizontal",
                     adjust=dict(brightness=.25, crop=dict(x=.123, y=0, w=.8, h=1)))
        with self.page(self.layers(first), lang="ja-JP", size=(1280, 720)) as pg:
            self.select_layer(pg)
            self.assertTrue(pg.locator("#ov-ratio").count())
            pg.check("#ov-ratio")
            self.finish_edit(pg, pg.locator("[data-over=w]"), "192")
            self.assertEqual(pg.evaluate("curTitle().overlays[0].h"), 120)
            self.assertEqual(pg.input_value("[data-over=h]"), "120")
            pg.uncheck("#ov-ratio")
            self.finish_edit(pg, pg.locator("[data-over=h]"), "85")
            before = [dict(first, w=192, h=85), dict(BOX, x=430)]
            self.assertEqual(pg.evaluate("curTitle().overlays"), before)
            pg.select_option("#ov-file", "media/tall.png")
            pg.locator("#ov-swap-apply:enabled").wait_for()
            self.assertEqual(pg.evaluate("curTitle().overlays"), before)
            pg.keyboard.press("Escape")
            self.assertEqual(pg.input_value("#ov-file"), first["file"])
            pg.select_option("#ov-file", "media/tall.png")
            pg.check("#ov-natural")
            pg.click("#ov-swap-apply")
            new = dict(before[0], file="media/tall.png")
            del new["h"]
            self.assertEqual(pg.evaluate("curTitle().overlays"), [new, before[1]])
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curTitle().overlays"), before)

    def test_existing_adjustments_and_flip(self):
        crop = dict(x=.123, y=0, w=.8, h=1)
        first = dict(BOX, flip="horizontal", adjust=dict(brightness=.25, crop=crop))
        with self.page(self.layers(first), size=(1280, 720)) as pg:
            self.select_layer(pg)
            self.assertEqual(pg.locator("#ov-flip").count(), 1)
            self.assertEqual(pg.input_value("#ov-flip"), "horizontal")
            self.assertEqual(pg.input_value("#over-panel [data-adj=brightness]"), "25")
            field = pg.locator("#over-panel [data-adj=brightness] + .adj-percent")
            self.assertEqual(field.input_value(), "25")
            self.finish_edit(pg, field, "-12")
            self.assertEqual(pg.input_value("#over-panel [data-adj=brightness]"), "-12")
            self.assertEqual(pg.evaluate("curTitle().overlays[0].adjust.crop"), crop)
            pg.select_option("#ov-flip", "__none__")
            pg.click("#over-panel [data-adj-default=brightness]")
            self.assertEqual(pg.evaluate("curTitle().overlays[0]"), dict(BOX, adjust=dict(crop=crop)))
            pg.click("#over-panel [data-adj-reset]")
            pg.evaluate("flushSave()")
            self.assertEqual(self.read(self.dir)["titles"][0]["overlays"], [BOX, dict(BOX, x=430)])

    def test_shadow_has_its_own_opacity(self):
        first = dict(text="Two\nlines", x=80, y=125, shadow="#ABCDEF6B", shadow_offset=5,
                     outline="#654321A9", outline_width=3, opacity=.8)
        with self.page(self.layers(first), size=(1280, 720)) as pg:
            self.select_layer(pg)
            self.assertTrue(pg.locator("#ov-shadow-alpha").count())
            self.assertEqual(pg.input_value("#ov-shadow-alpha"), "42")
            self.finish_edit(pg, pg.locator("#ov-shadow-alpha"), "60")
            pg.uncheck("[data-over-on=shadow]")
            pg.check("[data-over-on=shadow]")
            self.assertEqual(pg.evaluate("curTitle().overlays[0]"), dict(first, shadow="#ABCDEF99"))
            self.assertEqual(pg.evaluate("S.playhead[curTitle().id]"), 2)
            alpha = pg.locator("[data-over-alpha] + .adj-percent")
            self.finish_edit(pg, alpha, "35")
            self.assertEqual(pg.input_value("[data-over-alpha]"), "35")
            self.assertEqual(pg.evaluate("curTitle().overlays[0].opacity"), .35)
            self.assertEqual(pg.input_value("#ov-shadow-alpha"), "60")
