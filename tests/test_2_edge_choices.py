"""Independent outline and shadow edits and a subtitle's source values (§581)."""

from pathlib import Path

from .test_2_overlap_576 import Overlap


class Edges(Overlap):
    def sample(self):
        return self.disc([dict(id="play", label="Play", action="title:t1", x=180, y=120, outline="#88002241",
                               shadow="#00000081", shadow_offset=6, outline_width=3)],
                         [dict(text="Text", x=100, y=300, shadow="#FFFFFF22", outline="#123456DD", outline_width=9)])

    def test_shadow_ok_before_change(self):
        d = self.sample()
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu', 'top')")
            pg.evaluate("""() => {
                S.sels = [{kind:'button',i:0}, {kind:'text',i:0}]; S.element=S.sels[0]; dropShadowBox();
            }""")
            pg.locator("#ds-shadow + .clr-text").evaluate("""x => {
                x.value = '#33AA77';
                x.dispatchEvent(new Event('input', {bubbles:true}));
                x.focus();
                document.querySelector('#ds-ok').click();
            }""")
            self.assertEqual(pg.evaluate("curMenu().buttons[0].shadow"), "#33AA7781")
            self.assertEqual(pg.evaluate("curMenu().texts[0].shadow"), "#33AA7722")

    def test_ok_reads_visible_colour_before_input_event(self):
        with self.page(self.serve(self.sample())) as pg:
            pg.evaluate("""() => {
                select('menu', 'top');
                S.sels = [{kind:'button',i:0}, {kind:'text',i:0}]; S.element=S.sels[0]; dropShadowBox();
            }""")
            pg.locator("#ds-shadow + .clr-text").evaluate("""field => {
                field.value = '#33AA77';
                field.focus();
                document.querySelector('#ds-ok').click();
            }""")
            self.assertEqual(pg.evaluate("curMenu().buttons[0].shadow"), "#33AA7781")
            self.assertEqual(pg.evaluate("curMenu().texts[0].shadow"), "#33AA7722")

    def test_mixed_style_edits_only_the_given_property(self):
        d = self.sample()
        before = self.read(d)["menus"][0]
        with self.page(self.serve(d), size=(1280, 720)) as pg:
            pg.evaluate("select('menu', 'top')")
            choose = """() => {
                S.sels = [{kind:'button',i:0}, {kind:'text',i:0}]; S.element=S.sels[0]; dropShadowBox();
            }"""
            pg.evaluate(choose)
            self.assertTrue(pg.is_visible("#edge-mixed"))
            pg.click("#ds-ok")
            self.assertEqual(pg.evaluate("curMenu()"), before)
            pg.evaluate(choose)
            pg.fill("#ds-outline_width", "7")
            pg.click("#ds-ok")
            for part in ["texts", "buttons"]:
                before[part][0]["outline_width"] = 7
            self.assertEqual(pg.evaluate("curMenu()"), before)
            pg.evaluate(choose)
            rgb = pg.locator("#ds-shadow + .clr-text")
            rgb.click()
            rgb.fill("#33AA77")
            self.assertEqual(rgb.input_value(), "#33AA77")
            self.assertIsNone(rgb.get_attribute("list"))
            rgb.press("Enter")
            self.assertEqual(pg.input_value("#ds-shadow"), "#33aa77")
            self.assertEqual(rgb.input_value(), "#33AA7781")
            pg.click("#ds-ok")
            for part in ["texts", "buttons"]:
                row = before[part][0]
                row["shadow"] = "#33AA77" + row["shadow"][-2:]
            self.assertEqual(pg.evaluate("curMenu()"), before)
            self.saved(pg)
        self.assertEqual(self.read(d)["menus"][0], before)

    def test_byte_and_slider_in_properties(self):
        d = self.sample()
        with self.page(self.serve(d), size=(1280, 720)) as pg:
            pg.evaluate("select('menu', 'top')")
            for kind, key in (("button", "buttons"), ("text", "texts")):
                pg.locator(f'.stage .el[data-kind="{kind}"]').first.click()
                old = pg.evaluate(f"curMenu().{key}[0].shadow")
                pg.fill("#st-outline-w", "5")
                pg.press("#st-outline-w", "Tab")
                self.assertEqual(pg.evaluate(f"curMenu().{key}[0].shadow"), old)
                pg.wait_for_function("() => !left && !renderDepth")
                rgb = pg.locator("#st-shadow-c + .clr-text")
                rgb.click()
                rgb.fill("#33119981")
                self.assertEqual(rgb.input_value(), "#33119981")
                self.assertIsNone(rgb.get_attribute("list"))
                rgb.press("Enter")
                self.assertEqual(pg.evaluate(f"curMenu().{key}[0].shadow"), "#33119981")
                self.assertEqual(pg.input_value("#st-shadow-alpha"), "51")
                pg.press(".row:has(> #st-shadow-alpha) > [data-edge-slider]", "ArrowRight")
                self.assertEqual(pg.input_value("#st-shadow-alpha"), "52")
                self.assertEqual(pg.evaluate(f"curMenu().{key}[0].shadow"), "#33119985")
            self.saved(pg)
        for key in ("buttons", "texts"):
            self.assertEqual(self.read(d)["menus"][0][key][0]["shadow"], "#33119985")

    def test_track_inheritance_and_return(self):
        d = self.sample()
        p = self.read(d)
        p["disc"]["subtitle_style"] = dict(outline_width=4, line_spacing=1.2)
        tracks = p["titles"][0]["subtitles"] = []
        for i, lang in enumerate(("ja", "en")):
            file = f"media/{lang}.srt"
            Path(d, file).write_text("1\n00:00:00,500 --> 00:00:02,000\nHi\n", encoding="utf8")
            tracks.append(dict(file=file, lang=lang, style=dict(outline_width=i, line_spacing=1.4)))
        self.write(d, p)
        with self.page(self.serve(d), size=(1280, 720)) as pg:
            pg.evaluate("select('title','t1')")
            pg.click('[data-sub="1"] [data-track-inherit=outline_width]')
            self.assertEqual(pg.evaluate("curTitle().subtitles[1].style"), dict(line_spacing=1.4))
            pg.click('[data-sub="1"] [data-track-disc]')
            self.assertTrue(pg.is_visible("#sub-style-back"))
            pg.fill('[data-k="subtitle_style.outline_width"]', "6")
            pg.press('[data-k="subtitle_style.outline_width"]', "Tab")
            pg.click("#sub-style-back")
            pg.wait_for_selector('[data-sub="1"] [data-k="style.outline_width"]:focus')
            self.assertEqual(pg.get_attribute('[data-sub="1"] [data-k="style.outline_width"]', "placeholder"), "6")
            self.assertEqual(pg.evaluate("curTitle().subtitles[0]"), tracks[0])

    def test_move_between_cues_with_monitor(self):
        d = self.sample()
        p = self.read(d)
        p["titles"][0]["subtitles"] = [dict(file="media/words.srt")]
        Path(d, "media", "words.srt").write_text(
            "1\n00:00:00,500 --> 00:00:01,500\nOne\n\n2\n00:00:02,000 --> 00:00:03,500\nTwo\n", encoding="utf8")
        self.write(d, p)
        with self.page(self.serve(d), size=(1280, 720)) as pg:
            pg.evaluate("select('title','t1')")
            pg.locator(".tl-clip.sub").first.dblclick()
            pg.locator(".cue-dock textarea").first.fill("New\nline")
            pg.wait_for_function("() => $('#sub-now').textContent === 'New\\nline'")
            pg.click('[data-step-cue="1"]')
            pg.wait_for_function("() => $('#sub-now').textContent === 'Two'")
            pg.click('[data-step-cue="-1"]')
            pg.wait_for_function("() => $('#sub-now').textContent === 'New\\nline'")
            self.assertTrue(pg.evaluate("""() => {
              const view = $('#main .viewer').getBoundingClientRect(), main = $('#main').getBoundingClientRect();
              return view.top < main.bottom && view.bottom > main.top && view.right <= $('.cue-dock').getBoundingClientRect().left;
            }"""))
