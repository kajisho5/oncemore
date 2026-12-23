"""The app: menus made from a design (DECISIONS §494)."""

import json
import os
import unittest

from .test_2_menus_designs import DESIGNS, Designed, titles

PLAY = {"id": "b", "label": "Play", "x": 100, "y": 440, "size": 20, "action": "title:t1"}


class Sheet(Designed):
    def film(self, d):
        self.scenes(os.path.join(d, "media", "a.mp4"), ("testsrc2", 3), ("mandelbrot=start_scale=0.3:end_scale=0.29", 3))

    def opened(self, pg):
        """The sheet, by the menu bar's own command, with every card drawn."""
        pg.evaluate("runCommand('design_menus')")
        self.drawn(pg)

    def drawn(self, pg, n=len(DESIGNS)):
        pg.wait_for_function("(n) => document.querySelectorAll('#dz-cards [data-design]').length === n && [...document.querySelectorAll('#modal img')].every((i) => i.complete && i.naturalWidth)", arg=n)

    def test_the_cards_are_what_is_made_and_one_undo_takes_it_back(self):
        d = self.made(titles(2, "Act {i}"))
        with self.page(self.serve(d)) as pg:
            self.opened(pg)
            pg.locator("#dz-heading").fill("Spring evening")
            pg.wait_for_function("() => document.querySelectorAll('#dz-cards .dz-stage').length === %d && [...document.querySelectorAll('#dz-cards .dz-stage')].every((x) => x.textContent.toLowerCase().includes('evening'))" % len(DESIGNS))
            pg.locator("[data-design=vow]").click()
            card = pg.locator("[data-design=vow] .dz-stage").inner_text().split()
            pg.wait_for_function("() => !document.querySelector('#dz-go').disabled")
            pg.locator("#dz-go").click()
            pg.locator("#stage").wait_for()
            self.saved(pg)
            p = self.read(d)
            self.assertEqual(p["menus"][0]["design"]["id"], "vow")
            self.assertIn("Spring", " ".join(t["text"] for t in p["menus"][0]["texts"]))
            self.assertEqual(sorted(card), sorted(" ".join([t["text"] for t in p["menus"][0]["texts"]] + [b["label"] for b in p["menus"][0]["buttons"]]).split()))
            for m in p["menus"]:
                for f in [m.get("background")] + [i["file"] for i in m.get("images", [])]:
                    self.assertTrue(not f or os.path.isfile(os.path.join(d, f)), f)
            pg.keyboard.press("Escape")
            pg.evaluate("undo()")
            self.saved(pg)
            self.assertEqual(self.read(d).get("menus"), [])

    def test_a_picture_is_chosen_left_out_and_dragged_to_its_place(self):
        d = self.made(titles(2, "Act {i}"))
        with self.page(self.serve(d)) as pg:
            self.opened(pg)
            pg.locator("#dz-strip[data-found=all]").wait_for()
            self.drawn(pg)
            self.assertGreaterEqual(pg.locator("#dz-strip [data-still]").count(), 2)
            pg.locator("[data-design=postcards]").click()
            src = "(q) => document.querySelector(q)?.src || ''"
            places = "() => [...document.querySelectorAll('#dz-view .el.image img, #dz-view .el.image')].filter((x) => x.src).map((x) => new URL(x.src).searchParams.get('key') + new URL(x.src).searchParams.get('time'))"
            before = pg.evaluate(places)
            self.assertGreaterEqual(len(before), 2, pg.locator("#dz-view").inner_html()[:600])
            pg.locator("#dz-view .el.image").nth(1).drag_to(pg.locator("#dz-view .el.image").nth(0))
            pg.wait_for_function(f"([a, b]) => {{ const n = ({places})(); return n[0] === b && n[1] === a; }}", arg=before[:2])
            n = pg.locator("#dz-strip [data-still]").count()
            pg.locator("#dz-strip .dz-pic").nth(0).hover()
            pg.locator("#dz-strip [data-still-out]").nth(0).click()
            pg.wait_for_function("(n) => document.querySelectorAll('#dz-strip [data-still]').length === n - 1", arg=n)
            self.assertTrue(pg.evaluate(src, "#dz-strip img"))

    def test_the_arrows_and_return_make_the_menus(self):
        d = self.made(titles(1, "Film"))
        with self.page(self.serve(d), lang="ja-JP") as pg:
            self.opened(pg)
            self.assertEqual(pg.locator("#dz-heading").input_value(), "Film")
            pg.locator("#dz-cards [tabindex='0']").focus()
            first = pg.evaluate("document.querySelector('#dz-cards .on').dataset.design")
            pg.keyboard.press("ArrowRight")
            pg.wait_for_function("(x) => document.activeElement.dataset.design && document.activeElement.dataset.design !== x && document.activeElement.classList.contains('on')", arg=first)
            second = pg.evaluate("document.activeElement.dataset.design")
            pg.wait_for_function("() => !document.querySelector('#dz-go').disabled")
            pg.keyboard.press("Enter")
            pg.locator("#stage").wait_for()
            self.saved(pg)
            self.assertEqual(self.read(d)["menus"][0]["design"]["id"], second)

    def test_the_bar_changes_the_design_the_colour_and_adds_a_title(self):
        d = self.made(titles(2, "Act {i}"))
        self.cli("design", "make", d, "--design", "programme", "--heading", "Spring")
        p = self.read(d)
        p["titles"] = titles(3, "Act {i}")
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.locator(".nav-item[data-view=menu]").first.click()
            pg.locator("#db-add").click()
            pg.wait_for_function("() => !document.querySelector('#db-left') && P().menus.some((m) => m.buttons.some((b) => b.action === 'title:t3'))")
            pg.locator("#db-change").click()
            self.drawn(pg)
            pg.locator("[data-design=night]").click()
            pg.wait_for_function("() => curMenu()?.design?.id === 'night' && document.querySelector('.design-bar')")
            pg.evaluate("(() => { const i = document.querySelector('[data-db=accent]'); i.value = '#00ff00'; i.dispatchEvent(new Event('change', { bubbles: true })); })()")
            pg.wait_for_function("() => curMenu().highlight_color === '#00FF00'")
            pg.locator("#db-pictures").click()
            was = pg.evaluate("curMenu().design.pictures[0].time")
            pg.locator("#dz-strip [data-still]").nth(1).click()
            pg.wait_for_function("(t) => curMenu().design.pictures[0].time !== t", arg=was)
            self.saved(pg)
            self.assertEqual(self.read(d)["menus"][0]["design"]["id"], "night")

    def test_a_disc_of_another_shape_offers_to_fit_the_design(self):
        d = self.made(titles(2, "Act {i}"))
        self.cli("design", "make", d, "--design", "programme", "--heading", "Spring")
        was = self.read(d)["menus"][0]
        self.assertEqual(was["design"]["shape"], "NTSC 16:9")
        p = self.read(d)
        p["disc"].update(standard="PAL", aspect="4:3")
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.locator(".nav-item[data-view=menu]").first.click()
            pg.locator("#db-fit").click()
            pg.wait_for_function("() => curMenu().design.shape === 'PAL 4:3' && !document.querySelector('#db-shape')")
            self.saved(pg)
        now = self.read(d)["menus"][0]
        # (the same line of the picture: 576 lines have it a fifth lower)
        self.assertAlmostEqual(now["buttons"][0]["y"], was["buttons"][0]["y"] * 1.2, delta=2)
        self.assertEqual([b["action"] for b in now["buttons"]], [b["action"] for b in was["buttons"]])

    def test_a_scene_is_chosen_from_the_film(self):
        d = self.made(titles(1, "Film"))
        with self.page(self.serve(d)) as pg:
            self.opened(pg)
            pg.locator("#dz-scene").click()
            pg.locator("#ch-edit-time").fill("0:04.5")
            pg.locator("#ch-edit-time").press("Tab")
            pg.locator("#ch-edit-ok").click()
            pg.wait_for_function("() => new URL(document.querySelector('#dz-strip img').src).searchParams.get('time') === '4.5'")
            pg.wait_for_function("() => !document.querySelector('#dz-go').disabled && [...document.querySelectorAll('#dz-view img')].some((i) => i.src.includes('time=4.5'))")

    def test_quick_disc_makes_a_designed_menu(self):
        d = self.made(titles(1, "Film"))
        with self.page(self.serve(d)) as pg:
            pg.evaluate("quickDesign('any')")
            pg.wait_for_function("() => P().menus?.[0]?.design")
            self.saved(pg)
            self.assertIn(self.read(d)["menus"][0]["design"]["id"], DESIGNS)
            self.assertTrue(json.dumps(self.read(d)).count("media/stills/") > 0)

    def test_without_a_title_it_says_what_to_do_first(self):
        d = self.made([])
        with self.page(self.serve(d)) as pg:
            pg.evaluate("addMenu()")
            pg.locator("#nm-design").wait_for()
            self.assertTrue(pg.locator("#nm-design").is_disabled())
            self.assertIn("title first", pg.locator("#nm-design").get_attribute("title"))


if __name__ == "__main__":
    unittest.main()
