"""The 4K Blu-ray in the app (2.0): New Project, the disc's settings, Build, one title or several, a menu, the Monitor, the words.

Needs ffmpeg and Playwright (Chromium). What the disc gets is tests/test_2_uhd.py.
"""

import os

from .engine20 import Case, main


class Page(Case):
    def open(self, fmt="uhd"):
        d = self.dir = self.folder()
        os.makedirs(os.path.join(d, "media"))
        self.video(os.path.join(d, "media", "a.mp4"), 1, "192x108", "24000/1001")
        self.write(d, {"version": 1, "disc": {"label": "FOURK", "standard": "NTSC", "aspect": "16:9", "format": fmt, "first_play": "title:a"},
                       "titles": [{"id": "a", "source": "media/a.mp4"}, {"id": "b", "name": "Second", "source": "media/a.mp4"}],
                       "menus": [{"id": "m", "buttons": [{"id": "p", "label": "Play", "x": 80, "y": 300, "action": "title:a"}]}]})
        return self.serve(d)

    def kept(self, page):
        self.saved(page)
        return self.read(self.dir)

    def test_new_project(self):
        """The third choice, what is said of it, who can play it, and the project it makes"""
        d = self.dir = self.folder()
        with self.page(self.serve(d), "ja") as page:
            page.wait_for_selector("#np-empty")
            self.assertFalse(page.is_visible("#np-uhd"))
            page.check("input[name=np-mode][value=uhd]")
            self.assertIn("ふつうの Blu-ray のほうが、ずっと多くの機器で再生できます", page.inner_text("#np-uhd"))
            self.assertIn("3840", page.inner_text("#np-tx"))
            page.click("#np-uhd [data-uhd-who]")
            page.wait_for_selector(".uhd-who li")
            self.assertEqual(page.locator(".uhd-who li").count(), 6)
            page.click("#uhd-who-close")
            page.wait_for_function("() => document.querySelector('#modal').hidden")
            page.check("input[name=np-mode][value=uhd]")
            page.click("#np-empty")
            page.wait_for_function("() => P()?.disc?.format === 'uhd'")
            self.assertEqual(self.read(d)["disc"]["format"], "uhd")

    def test_the_settings(self):
        """Build and the disc's settings change the same keys, one Undo each; a default leaves no key"""
        with self.page(self.open("dvd")) as page:
            page.evaluate("() => runCommand('build_uhd')")
            page.wait_for_function("() => document.querySelector('#bformat')?.value === 'uhd'")
            self.assertIn("Not every 4K player", page.inner_text(".uhd-note"))
            page.select_option("#buhd-target", "BD100")
            page.select_option("#buhd-dynamic_range", "hdr10")
            page.check("#buhd-hardware_encoder")
            self.assertEqual(self.kept(page)["disc"]["uhd"], {"target": "BD100", "dynamic_range": "hdr10", "hardware_encoder": True})
            page.evaluate("() => runCommand('undo')")
            page.wait_for_function("() => !document.querySelector('#buhd-hardware_encoder').checked")
            page.select_option("#buhd-target", "BD25")
            page.select_option("#buhd-dynamic_range", "auto")
            self.assertNotIn("uhd", self.kept(page)["disc"])
            page.evaluate("() => select('disc')")
            page.select_option("select[data-k=format]", "uhd")
            page.wait_for_selector("#duhd-quality")
            page.fill("#duhd-quality", "70")
            page.press("#duhd-quality", "Tab")
            page.wait_for_function("() => P().disc.uhd?.quality === 51")
            page.check("#duhd-aacs_folder")
            kept = self.kept(page)["disc"]
            self.assertEqual((kept["format"], kept["uhd"]), ("uhd", {"quality": 51, "aacs_folder": True}))

    def test_a_title_and_a_menu(self):
        """The colour of one title, of the others at once, of a menu; the Monitor says it"""
        with self.page(self.open()) as page:
            page.evaluate("() => select('title', 'a')")
            page.wait_for_selector("#ti-range")
            self.assertEqual(page.inner_text("#mon-range"), "SDR")
            self.assertEqual(page.locator("#ti-tonemap").count(), 0)
            page.select_option("#ti-range", "hdr10")
            page.wait_for_function("() => document.querySelector('#mon-range')?.textContent === 'HDR10'")
            self.assertIn("3840×2160, HDR10", page.inner_text("#ti-range-gets"))
            page.click("#mon-range")
            self.assertEqual(page.evaluate("() => document.activeElement.id"), "ti-range")
            page.click("#ti-range-others")
            page.check("#others-all")
            page.click("#others-use")
            page.wait_for_function("() => P().titles[1].dynamic_range === 'hdr10'")
            page.evaluate("() => runCommand('undo')")
            page.wait_for_function("() => !P().titles[1].dynamic_range")
            page.select_option("#ti-range", "__none__")
            page.evaluate("() => select('menu', 'm')")
            page.wait_for_selector("#menu-range")
            page.select_option("#menu-range", "hdr10")
            p = self.kept(page)
            self.assertEqual((p["menus"][0]["dynamic_range"], "dynamic_range" in p["titles"][0]), ("hdr10", False))

    def test_a_disc_is_made(self):
        """Built in the app: the image, and what to do with it; the check's words in Japanese"""
        with self.page(self.open(), "ja") as page:
            page.evaluate("() => runCommand('build')")
            page.wait_for_selector("#buhd-target")
            page.check("#fast")
            page.click("#start")
            page.wait_for_selector("#uhd-next, #build-error", timeout=240000)
            self.assertEqual(page.locator("#build-error").count(), 0)
            self.assertIn("お使いのプレーヤーで再生してください", page.inner_text("#uhd-next"))
            self.assertIn("4K ディスクは実験的な機能です", page.inner_text(".result-ok"))
            self.assertTrue(os.path.exists(os.path.join(self.dir, "output", "FOURK_4K.iso")))


if __name__ == "__main__":
    main()
