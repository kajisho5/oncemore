"""Menu colour sets, inherited text and button style transfers (§586)."""
import unittest

from oncemore import tools
from .test_2_overlap_576 import Overlap


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class MenuColours(Overlap):
    def server(self):
        self.appearance = dict(color="#C0FF00", size=23, outline="#AB2012", outline_width=4, shadow="#010203AA",
                               shadow_offset=8, letter_spacing=3, italic=True, highlight="frame")
        self.buttons = [
            dict(id="one", label="PLAY", x=80, y=140, action="title:t1", **self.appearance),
            dict(id="two", label="MORE", x=340, y=180, action="playall", bold=True),
            dict(id="three", label="END", x=520, y=230, action="stop")]
        d = self.disc(self.buttons)
        p = self.read(d)
        p["menus"][0].update(text_color="#FFFEEE", normal_color="#AABBCC80", highlight_color="#34ABCD")
        self.write(d, p)
        self.dir = d
        return self.serve(d)

    def test_one_undo_for_a_colour_set(self):
        with self.page(self.server()) as pg:
            pg.evaluate("select('menu','top')")
            before = pg.evaluate("curMenu()")
            for close in ("#cs-cancel", "Escape", "#cs-ok"):
                pg.evaluate("colourSetBox()")
                pg.locator('#modal [data-cs="highlight_color"] + .clr-text').click()
                pg.fill('#modal [data-cs="highlight_color"] + .clr-text', "#115599")
                self.assertEqual(pg.locator('#modal [data-cs="highlight_color"] + .clr-text').input_value(), "#115599")
                pg.press('#modal [data-cs="highlight_color"] + .clr-text', "Enter")
                pg.press('#modal [data-cs-a="normal_color"]', "ArrowRight")
                self.assertEqual(pg.evaluate("curMenu().highlight_color"), "#115599")
                self.assertNotEqual(pg.evaluate("curMenu().normal_color"), before["normal_color"])
                if close == "Escape":
                    pg.keyboard.press(close)
                else:
                    pg.click(close)
                if close == "#cs-ok":
                    changed = pg.evaluate("curMenu()")
                    pg.evaluate("undo()")
                self.assertEqual(pg.evaluate("curMenu()"), before)
            pg.evaluate("redo()")
            self.assertEqual(pg.evaluate("curMenu()"), changed)

    def test_colour_source_and_normal_highlight(self):
        with self.page(self.server(), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("select('menu','top')")
            buttons = pg.locator('#stage [data-kind=button]')
            buttons.nth(1).click()
            self.assertEqual(pg.locator("#ink-source").count(), 1)
            self.assertEqual(pg.input_value("#ink-source"), "menu")
            self.assertIn("#AABBCC80", pg.inner_text("#ink-normal"))
            pg.click("#ink-origin")
            self.assertTrue(pg.evaluate("document.activeElement.hasAttribute('data-cs-on')"))
            pg.select_option("#ink-source", "pick")
            self.assertEqual(pg.evaluate("curMenu().buttons[1].color"), "#FFFEEE")
            buttons.first.click(modifiers=["Shift"])
            self.assertEqual(pg.input_value("#ms-ink-source"), "")
            self.assertIn("混在", pg.locator("#ms-ink-source option:checked").text_content())
            pg.select_option("#ms-ink-source", "menu")
            pg.evaluate("flushSave()")
            self.assertTrue(all("color" not in b for b in self.read(self.dir)["menus"][0]["buttons"]))
            pg.reload()
            pg.wait_for_function("() => typeof P === 'function' && P()?.menus?.length")
            pg.evaluate("select('menu','top')")
            pg.evaluate("commit(p => { p.menus[0].text_color = '#112233'; })")
            buttons.first.click()
            self.assertEqual(pg.input_value("#ink-source"), "menu")
            self.assertEqual(pg.input_value('#inspector [data-k=color]'), "#112233")

    def test_paste_appearance_to_two_targets(self):
        with self.page(self.server(), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("select('menu','top')")
            before = pg.evaluate("curMenu()")
            buttons = pg.locator('#stage [data-kind=button]')
            buttons.first.click(button="right")
            copy = pg.locator(".popup button").filter(has_text="スタイルをコピー")
            self.assertEqual(copy.count(), 1)
            copy.click()
            buttons.nth(1).click()
            buttons.nth(2).click(modifiers=["Shift"])
            buttons.nth(1).click(button="right")
            pg.locator(".popup button").filter(has_text="スタイルを貼り付け").click()
            expected = [dict(b, **self.appearance) for b in self.buttons]
            expected[1].pop("bold")
            self.assertEqual(pg.evaluate("curMenu()"), dict(before, buttons=expected))
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curMenu()"), before)


    def test_base_colour_and_a_personal_override(self):
        with self.page(self.server(), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("""() => {
                commit(p => {
                    p.disc.format = 'bluray';
                    p.menus[0].buttons[0].state_colors = {normal_text:'#88CCAA', highlight_text:'#FFEEDD'};
                });
                select('menu','top');
            }""")
            pg.locator('#stage [data-kind=button]').first.click()
            self.assertIn("#88CCAA", pg.inner_text("#ink-normal"))
            pg.click("#ink-origin")
            self.assertEqual(pg.input_value("[data-ink=normal_text] select"), "pick")
            pg.click("#ink-close")
            pg.click("#ink-use-base")
            self.assertEqual(pg.evaluate("curMenu().buttons[0].state_colors"), {"highlight_text": "#FFEEDD"})
            self.assertEqual(pg.evaluate("curMenu().buttons[0].color"), "#C0FF00")
            self.assertEqual(pg.evaluate("curMenu().normal_color"), "#AABBCC80")

    def test_returning_to_a_switched_off_colour(self):
        with self.page(self.server()) as pg:
            pg.evaluate("select('menu','top')")
            pg.evaluate("colourSetBox()")
            pg.uncheck('#modal [data-cs-on="normal_color"]')
            pg.click("#cs-ok")
            self.assertNotIn("normal_color", pg.evaluate("curMenu()"))
            pg.evaluate("colourSetBox()")
            pg.check('#modal [data-cs-on="normal_color"]')
            self.assertEqual(pg.input_value('#modal [data-cs="normal_color"]'), "#aabbcc")
            self.assertEqual(pg.input_value('#modal [data-cs-a="normal_color"]'), "50")
            self.assertEqual(pg.inner_text('#modal [data-cs-p="normal_color"]'), "50%")
            self.assertEqual(pg.evaluate("curMenu().normal_color"), "#AABBCC80")
