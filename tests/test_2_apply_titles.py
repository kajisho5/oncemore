"""Review title changes before applying them (§587)."""
from .test_2_sound_page import Pages


class ApplyTitles(Pages):
    def project(self):
        d, p = self.show(seconds=4, title=dict(prohibit=["pause"], chapters=[0, 2], adjust=dict(brightness=.1),
                  auto_chapter_menu=dict(background_color="#114477", label_format="第{n}章", label_size=59)))
        p["titles"].extend([dict(id="b", name="Second", source="media/film.mp4", prohibit=["stop"],
                                 auto_chapter_menu=dict(background_color="#331133", label_size=20)),
                            dict(id="c", name="Third", source="media/film.mp4", prohibit=["menu"])])
        self.write(d, p)
        return self.serve(d)

    def test_add_remove_replace(self):
        with self.page(self.project()) as pg:
            self.title(pg)
            for mode, expected in (("add", ["pause","stop"]), ("remove", ["stop"]), ("replace", ["pause"])):
                pg.click("#uop-some")
                pg.select_option("#rule-mode", mode)
                pg.check('[data-other="b"]')
                if mode != "add":
                    self.assertIn("Newly allowed", pg.inner_text('[data-copy-note="b"]'))
                pg.click("#others-use")
                self.assertEqual(pg.evaluate("P().titles[1].prohibit"), expected)
                self.assertEqual(pg.evaluate("P().titles[2].prohibit"), ["menu"])

    def test_chapter_settings_and_sample(self):
        with self.page(self.project(), lang="ja-JP") as pg:
            self.title(pg)
            pg.locator("#cm-actual").wait_for(timeout=15000)
            self.assertIn("1 / 2", pg.inner_text("#cm-actual"))
            before = pg.evaluate("curTitle().auto_chapter_menu")
            pg.click("#cm-some")
            pg.check('[data-other="b"]')
            self.assertIn("背景", pg.inner_text('[data-copy-note="b"]'))
            pg.click("#others-use")
            self.assertEqual(pg.evaluate("P().titles[1].auto_chapter_menu"),dict(background_color="#114477", label_size=20))
            self.assertEqual(pg.evaluate("curTitle().auto_chapter_menu"), before)
            pg.click("#cm-some")
            pg.check("[data-part=cm_type]")
            pg.check("#others-all")
            pg.click("#others-use")
            self.assertEqual(pg.evaluate("P().titles[1].auto_chapter_menu.label_size"), 59)
            self.assertIsNone(pg.evaluate("P().disc.chapter_menu"))

    def test_look_leaves_clip_overrides(self):
        with self.page(self.project()) as pg:
            self.title(pg)
            pg.evaluate("""commit(p => {const x=p.titles[1]; x.clips=[{source:x.source,adjust:{brightness:-.15}}];
                  delete x.source; x.adjust={saturation:.8, warmth:.2};})""")
            before = pg.evaluate("P().titles[1]")
            pg.click("#look-others")
            pg.check('[data-other="b"]')
            self.assertIn("default", pg.inner_text('[data-copy-note="b"]'))
            for k in ["saturation","contrast","warmth","tint"]:
                pg.uncheck(f'[data-detail=colour][value={k}]')
            self.assertNotIn("default", pg.inner_text('[data-copy-note="b"]'))
            pg.click("#others-use")
            self.assertEqual(pg.evaluate("P().titles[1].adjust"), dict(brightness=.1, saturation=.8, warmth=.2))
            self.assertEqual(pg.evaluate("P().titles[1].clips"), before["clips"])
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("P().titles[1]"), before)

    def test_pal_lists_the_actual_scan(self):
        with self.page(self.project(), lang="ja-JP") as pg:
            pg.evaluate("commit(p => {p.titles[0].scan='pulldown';p.titles[1].scan='ivtc'})")
            pg.evaluate("select('disc')")
            told = []
            pg.once("dialog", lambda dialog: told.append(dialog.message))
            pg.select_option('[data-k=standard]', "PAL")
            self.assertIn("25 fps", told[0])
            self.assertIn("23.976", told[0])
            self.assertIn("Second", told[0])
            self.assertIsNone(pg.evaluate("P().titles[1].scan"))
            pg.evaluate("commit(p => p.titles[0].scan='ivtc')")
            self.title(pg)
            self.assertIn("25 fps", pg.inner_text('[data-k=scan] option:checked'))
