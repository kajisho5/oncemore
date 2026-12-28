"""Properties of one thing after another of the same kind (DECISIONS §580): the field looked at stays where it was, on
the next page too; another kind of thing begins at the top. Needs ffmpeg, and Playwright."""

import unittest

from oncemore import tools

from .engine20 import main
from .test_2_overlap_576 import ROW, Overlap

PIC, WORDS, MORE = ROW
TEXT = {"text": "SAMPLE", "x": 80, "y": 60, "size": 30}


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestTheSamePlace(Overlap):
    def two_pages(self):
        d = self.disc([PIC, WORDS, MORE], [TEXT])
        p = self.read(d)
        p["menus"].append({**p["menus"][0], "id": "next"})
        self.write(d, p)
        return d

    def open(self, page):
        page.set_viewport_size({"width": 1280, "height": 760})
        page.wait_for_function("() => S.project?.menus?.length === 2")
        page.evaluate("() => { LANG = 'ja'; S.leftTab = 'menus'; select('menu', 'top'); renderAll(); }")
        page.locator(".stage .thumb-pv[data-thumb='0'] img").wait_for()

    def press(self, page, sel):
        page.locator(sel).click()
        page.wait_for_function("() => S.element")
        page.wait_for_timeout(200)       # (what is said once the menu is laid out)

    def menu(self, page, id):
        """Another page, by its name in the panel, as a person does: its own properties lie between."""
        page.evaluate("(id) => select('menu', id)", id)
        page.wait_for_function("(id) => S.sel.id === id && !S.element && document.querySelectorAll('.stage .el.button').length === 3", arg=id)

    def y(self, page, field):
        return page.evaluate("(f) => document.querySelector(`#inspector ${f}`).closest('.field').getBoundingClientRect().top - document.querySelector('#inspector').getBoundingClientRect().top", field)

    def down(self, page):
        return page.evaluate("document.querySelector('#inspector').scrollTop")

    def bring(self, page, field, y=150):
        """Scrolled by hand until the field is `y` below the top."""
        page.evaluate("([f, y]) => { const el = document.querySelector('#inspector'); el.scrollTop += document.querySelector(`#inspector ${f}`).closest('.field').getBoundingClientRect().top - el.getBoundingClientRect().top - y; }", [field, y])
        self.assertAlmostEqual(self.y(page, field), y, delta=2)

    def test_the_same_kind_stays_and_another_begins_at_the_top(self):
        field, making, extra, play, text = "#st-tracking", *(f".stage .el.button[data-i='{i}']" for i in (1, 2, 0)), ".stage .el.text"
        with self.page(self.serve(self.two_pages()), "ja-JP") as page:
            self.open(page)
            self.press(page, making)
            self.assertEqual(self.down(page), 0)
            self.bring(page, field)
            page.locator("#st-tracking").focus()
            # the next button, and one with a picture, which has more to set
            self.press(page, extra)
            self.assertAlmostEqual(self.y(page, field), 150, delta=2)
            self.press(page, play)
            self.assertAlmostEqual(self.y(page, field), 150, delta=2)
            # another page: its own properties from the top, and its button where the last one's were
            self.menu(page, "next")
            self.assertEqual(self.down(page), 0)
            self.press(page, making)
            self.assertAlmostEqual(self.y(page, field), 150, delta=2)
            # pages one after another
            self.menu(page, "top")
            self.bring(page, "[data-k='background']", 40)
            self.menu(page, "next")
            self.assertAlmostEqual(self.y(page, "[data-k='background']"), 40, delta=2)
            # a text is another kind, and so is a button after it
            self.press(page, making)
            self.assertAlmostEqual(self.y(page, field), 150, delta=2)
            self.press(page, text)
            self.assertEqual(self.down(page), 0)
            self.press(page, extra)
            self.assertEqual(self.down(page), 0)

    def test_a_field_that_the_next_one_has_not(self):
        """The one above it that both have stays where it was."""
        with self.page(self.serve(self.two_pages()), "ja-JP") as page:
            self.open(page)
            self.press(page, ".stage .el.button[data-i='0']")
            self.bring(page, "[data-th='w']", 200)
            page.locator("#inspector [data-th='w']").focus()
            y = self.y(page, "#th-on")
            self.press(page, ".stage .el.button[data-i='1']")
            self.assertEqual(page.locator("#inspector [data-th='w']").count(), 0)
            # (where the properties end sooner, as far down as they go)
            if self.at_the_end(page):
                self.assertGreaterEqual(self.y(page, "#th-on"), y - 2)
            else:
                self.assertAlmostEqual(self.y(page, "#th-on"), y, delta=2)

    def at_the_end(self, page):
        return page.evaluate("(() => { const el = document.querySelector('#inspector'); return el.scrollTop + el.clientHeight >= el.scrollHeight - 2; })()")

    def test_a_way_to_a_field_still_leads_there(self):
        with self.page(self.serve(self.two_pages()), "ja-JP") as page:
            self.open(page)
            self.press(page, ".stage .el.button[data-i='1']")
            self.bring(page, "#st-tracking")
            page.evaluate("() => gotoDiscField('label')")
            page.wait_for_function("() => document.activeElement?.dataset.k === 'label' && S.sel.view === 'disc'")
            page.wait_for_function("""() => { const f = document.activeElement.getBoundingClientRect(), e = document.querySelector('#inspector').getBoundingClientRect(); return f.top >= e.top && f.bottom <= e.bottom; }""")


if __name__ == "__main__":
    main()
