"""A menu colour's exact alpha and independent resets for menus and subtitles (§586)."""
import os
import unittest

from oncemore import tools
from .test_2_overlap_576 import Overlap


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class ColourPrecision(Overlap):
    def server(self):
        d = self.disc([dict(id="one", label="PLAY", x=100, y=140, action="title:t1", highlight="frame"),
                       dict(id="two", label="BACK", x=400, y=220, action="menu:more")])
        p = self.read(d)
        p["menus"][0].update(normal_color="#FFFFFF66", highlight_color="#12345681", select_color="#12345601")
        p["menus"].append(dict(id="more", buttons=[dict(id="back", label="BACK", x=160, y=160, action="menu:top")],
                               normal_color="#FF669977"))
        p["titles"][0]["subtitles"] = []
        for name, ink in [("one", "#11AABB"), ("two", "#DD2233")]:
            file = "media/" + name + ".srt"
            with open(os.path.join(d, file), "w", encoding="utf8") as f:
                f.write("1\n00:00:01,000 --> 00:00:02,000\nHello\n")
            p["titles"][0]["subtitles"].append(dict(file=file, color=ink))
        self.write(d, p)
        return self.serve(d)

    def test_rgb_only_preserves_the_alpha_byte(self):
        with self.page(self.server()) as pg:
            pg.evaluate("select('menu', 'top')")
            for key, byte in [("normal_color", "66"), ("highlight_color", "81"), ("select_color", "01")]:
                field = pg.locator(f'[data-cs="{key}"] + .clr-text')
                self.assertEqual(field.input_value()[-2:], byte)
                field.click()
                field.fill("#AABB22")
                self.assertEqual(field.input_value(), "#AABB22")
                field.press("Enter")
                self.assertEqual(pg.evaluate("curMenu()." + key), "#AABB22" + byte)
                self.assertEqual(field.input_value(), "#AABB22" + byte)
            pg.evaluate("colourSetBox()")
            field = pg.locator('#modal [data-cs="normal_color"] + .clr-text')
            for value, expected in [("#11335581", "#11335581"), ("#DDEEFF", "#DDEEFF81")]:
                field.click()
                field.fill(value)
                self.assertEqual(field.input_value(), value)
                field.press("Enter")
                self.assertEqual(pg.evaluate("curMenu().normal_color"), expected)
                self.assertEqual(field.input_value(), expected)
            pg.press('#modal [data-cs-a="normal_color"]', 'ArrowRight')
            self.assertEqual(pg.evaluate("curMenu().normal_color"), "#DDEEFF85")
            pg.click('#cs-ok')
            self.assertEqual(pg.evaluate("curMenu().normal_color"), "#DDEEFF85")

    def test_normal_colour_by_menu(self):
        with self.page(self.server()) as pg:
            toggle = '[data-cs-on="normal_color"]'
            for mid in ["top", "more"]:
                pg.evaluate("id => select('menu', id)", mid)
                pg.uncheck(toggle)
                self.assertNotIn("normal_color", pg.evaluate("curMenu()"))
            for mid, expected in [("top", "#FFFFFF66"), ("more", "#FF669977")]:
                pg.evaluate("id => select('menu', id)", mid)
                pg.check(toggle)
                self.assertEqual(pg.evaluate("curMenu().normal_color"), expected)
            pg.click('[data-reset-normal-ink]')
            pg.locator('[data-cs="normal_color"] + .clr-text').click()
            pg.fill('[data-cs="normal_color"] + .clr-text', '#AABBCC')
            self.assertEqual(pg.locator('[data-cs="normal_color"] + .clr-text').input_value(), '#AABBCC')
            pg.press('[data-cs="normal_color"] + .clr-text', 'Enter')
            self.assertEqual(pg.evaluate("P().menus.map(m => m.normal_color)"), ["#FFFFFF66", "#AABBCC66"])

    def test_track_colour_by_track(self):
        with self.page(self.server(), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("select('title', 't1')")
            toggles = pg.locator('[data-sub] [data-k=has_color]')
            for i in range(2):
                toggles.nth(i).uncheck()
                self.assertNotIn("color", pg.evaluate(f"curTitle().subtitles[{i}]"))
            for i in range(2):
                toggles.nth(i).check()
            colours = "curTitle().subtitles.map(s => s.color)"
            self.assertEqual(pg.evaluate(colours), ["#11AABB", "#DD2233"])
            pg.click('[data-sub="0"] [data-reset-track-ink]')
            self.assertEqual(pg.evaluate(colours), ["#FFFF00", "#DD2233"])

    def test_preview_fits_and_follows_the_colour(self):
        with self.page(self.server(), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("select('menu', 'top')")
            pg.locator('#stage [data-kind=button]').first.click()
            pg.click('[data-sp="select"]')
            ready = "() => !S.previewBusy && document.querySelector('#stage .exact')?.naturalWidth > 0"
            pg.wait_for_function(ready)
            pg.evaluate("window.beforeInk = S.preview.image")
            field = pg.locator('[data-cs="select_color"] + .clr-text')
            field.click()
            field.fill("#0066CCDD")
            self.assertEqual(field.input_value(), "#0066CCDD")
            field.press("Enter")
            pg.wait_for_function(ready)
            self.assertTrue(pg.evaluate("S.preview.image !== window.beforeInk && S.spView === 'select'"))
            self.assertTrue(pg.evaluate("""() => {
                const box = document.querySelector('#main').getBoundingClientRect();
                return ['#stage', '[data-sp=select]'].every(sel => {
                    const r = document.querySelector(sel).getBoundingClientRect();
                    return r.top >= box.top && r.bottom <= box.bottom;
                });
            }"""))
            self.assertFalse(pg.locator("#stage .rz").first.is_visible())

    def test_right_click_and_personal_opacity(self):
        with self.page(self.server(), lang="ja-JP") as pg:
            pg.evaluate("""() => {
              const b = P().menus[0].buttons[0];
              b.highlight = 'frame';
              b.state_colors = {normal_text:'#12345681'};
              select('menu','top');
            }""")
            pg.locator('#stage [data-kind=button]').first.click(button="right")
            pg.locator(".popup button").filter(has_text="このボタンの3状態").click()
            field = pg.locator('[data-ink=normal_text] .clr-text')
            self.assertEqual(field.input_value(), "#12345681")
            field.click()
            field.fill("#FFAA88")
            self.assertEqual(field.input_value(), "#FFAA88")
            field.press("Enter")
            pg.click('#ink-apply')
            self.assertEqual(pg.evaluate("curMenu().buttons[0].state_colors.normal_text"), "#FFAA8881")
            pg.evaluate("colourSetBox()")
            bad = pg.locator('#modal [data-cs=normal_color] + .clr-text')
            bad.click()
            bad.fill("#invalid")
            self.assertEqual(bad.input_value(), "#invalid")
            bad.press("Enter")
            pg.click("#cs-ok")
            self.assertTrue(pg.locator("#modal .clr-bad").is_visible())
            self.assertEqual(pg.evaluate("curMenu().normal_color"), "#FFFFFF66")
