"""The 4K Blu-ray in the app (2.0): New Project, the disc's settings, Build, one title or several, a menu, the Monitor, the words.

Needs ffmpeg and Playwright (Chromium). What the disc gets is tests/test_2_uhd.py.
"""

import json
import os
import unittest

from . import press_all
from .engine20 import ENGINE, Case, main


class Page(Case):
    def open(self, fmt="uhd"):
        return self.serve(self.open_folder(fmt))

    def open_folder(self, fmt="uhd"):
        d = self.dir = self.folder()
        os.makedirs(os.path.join(d, "media"))
        self.video(os.path.join(d, "media", "a.mp4"), 1, "192x108", "24000/1001")
        self.write(d, {"version": 1, "disc": {"label": "FOURK", "standard": "NTSC", "aspect": "16:9", "format": fmt, "first_play": "title:a"},
                       "titles": [{"id": "a", "source": "media/a.mp4"}, {"id": "b", "name": "Second", "source": "media/a.mp4"}],
                       "menus": [{"id": "m", "buttons": [{"id": "p", "label": "Play", "x": 80, "y": 300, "action": "title:a"}]}]})
        return d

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
            page.wait_for_function("() => document.querySelector('[data-hevc-status]')?.textContent.includes('0 of 2')")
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
            page.wait_for_selector("#uhd-next, #build-error", timeout=600000)     # (a Mac of CI at other work besides)
            self.assertEqual(page.locator("#build-error").count(), 0)
            self.assertIn("お使いのプレーヤーで再生してください", page.inner_text("#uhd-next"))
            self.assertIn("4K ディスクは実験的な機能です", page.inner_text(".result-ok"))
            self.assertTrue(os.path.exists(os.path.join(self.dir, "output", "FOURK_4K.iso")))

    def test_how_long_it_takes(self):
        """Not known before the first 4K title of this computer; then from its speed; nothing to encode when all is there"""
        server = self.serve(self.open_folder())
        speeds = os.path.join(server.config, "uhd_speed.json")
        with self.page(server) as page:
            said = "() => document.querySelector('#buhd-time')?.textContent"
            page.evaluate("() => runCommand('build_uhd')")
            page.wait_for_function(f"{said}.startsWith('This is known after the first')")
            os.makedirs(os.path.dirname(speeds), exist_ok=True)
            with open(speeds, "w") as f:
                json.dump({"x265": {"speed": 0.004, "long": True}, "x265-fast": {"speed": 0.4, "long": True}}, f)
            # (two titles of a second at 23.976: 48 pictures; each change of the project asks again)
            page.select_option("#buhd-target", "BD50")
            page.wait_for_function(f"{said}.startsWith('About 3 hours')")
            page.check("#fast")
            page.wait_for_function(f"{said}.startsWith('About 2 min')")
            page.click("#start")
            page.wait_for_selector("#uhd-next, #build-error", timeout=600000)     # (a Mac of CI at other work besides)
            self.assertEqual(page.locator("#build-error").count(), 0)
            page.wait_for_function(f"{said}.startsWith('Every title is encoded already')")
            # (a short title does not take the place of a long one's speed)
            with open(speeds) as f:
                self.assertEqual(json.load(f)["x265-fast"], {"speed": 0.4, "long": True})
            page.check("#nocache")
            page.wait_for_function(f"{said}.startsWith('About 2 min')")

    def test_what_fits(self):
        """Beside each size what it has for the picture, or that the project is too long for it; after a check a title says its rate, colour and speed"""
        d = self.open_folder()
        self.ffmpeg("-f", "lavfi", "-i", "color=c=gray:s=64x36:r=1:d=50400", "-c:v", "libx264", "-preset", "ultrafast", os.path.join(d, "media", "long.mp4"))
        p = self.read(d)
        p["titles"][1]["source"] = "media/long.mp4"
        self.write(d, p)
        with self.page(self.serve(d)) as page:
            page.evaluate("() => runCommand('build_uhd')")
            page.wait_for_function("() => document.querySelector('#buhd-time')?.textContent.startsWith('The project is too long for this disc')", timeout=60000)
            said = page.eval_on_selector_all("#buhd-target option", "(l) => l.map((o) => o.textContent)")
            self.assertEqual(said[0], "BD-R 25 GB: too long for it")
            rates = [int(x.split(": about ")[1].split(" ")[0]) for x in said[1:]]
            self.assertTrue(6 <= rates[0] <= 8 and 14 <= rates[1] <= 16, said)
            page.select_option("#buhd-target", "BD100")
            page.wait_for_function("() => document.querySelector('#buhd-time').textContent.startsWith('This is known after the first')", timeout=60000)
            page.evaluate("() => runCommand('check')")
            page.wait_for_function("() => S.check?.summary?.budget", timeout=60000)
            page.evaluate("() => select('title', 'a')")
            page.wait_for_selector("#ti-range-gets")
            self.assertEqual(page.inner_text("#ti-range-gets"), f"On the disc: 3840×2160, 23.976p, SDR, about {rates[1]} Mbit/s")

    def test_quick_disc(self):
        """Quick disc's third choice: what is said of it, who can play it, and the 4K image it goes on to make"""
        d = self.dir = self.folder()
        file = self.video(os.path.join(self.folder(), "a.mp4"), 1, "192x108", "24000/1001")
        with self.page(self.serve(d)) as page:
            page.wait_for_selector("#np-quick")
            page.click("#np-quick")
            self.assertFalse(page.is_visible("#qd-uhd"))
            with page.expect_file_chooser() as c:
                page.click("#qd-choose")
            c.value.set_files(file)
            page.check("input[name=qd-mode][value=uhd]")
            self.assertIn("Not every 4K player", page.inner_text("#qd-uhd"))
            page.click("#qd-uhd summary")
            self.assertTrue(page.is_visible("#qd-uhd li"))
            page.click("#qd-go")
            page.wait_for_function("() => S.job && P()?.disc?.format === 'uhd'")
            self.assertEqual(page.evaluate("() => [buildFormat(), buildKind()]"), ["uhd", "iso"])
            page.click("#cancel-job")
            page.click("#job-ask-yes")
            page.wait_for_function("() => S.job.done")
        self.assertEqual(self.read(d)["disc"]["format"], "uhd")

    def test_the_chart(self):
        """The chart of the ways to write a disc has 4K's and AVCHD's, and each end opens Build so"""
        with self.page(self.open("dvd")) as page:
            for leaf, fmt, kind in (("uhd_iso_go", "uhd", "iso"), ("uhd_folder_go", "uhd", "folder"), ("uhd_disc_go", "uhd", "disc"),
                                    ("avchd_go", "avchd", "folder"), ("avchd_disc_go", "avchd", "iso")):
                with self.subTest(leaf):
                    page.evaluate("() => guideBox('chart')")
                    page.click(f"[data-chart={leaf}]")
                    page.wait_for_function(f"() => S.guideLanded?.id === '{leaf}' && S.guideLanded.ok")
                    self.assertEqual(page.evaluate("() => [buildFormat(), buildKind()]"), [fmt, kind])
            page.evaluate("() => guideBox('chart')")
            self.assertIn("4K Blu-ray", page.inner_text("[data-chart=uhd]"))

    def test_a_copied_title(self):
        """A title used as it is has no colour to choose, and says why"""
        with self.page(self.open()) as page:
            page.evaluate("() => { select('title', 'a'); commit((p) => { p.titles[0].transcode = false; }); }")
            page.wait_for_selector("#ti-range:disabled")
            self.assertIn("goes on as it is, with its own colours", page.inner_text("#inspector"))


@unittest.skipUnless(ENGINE and press_all.READY, "needs the Rust engine, playwright and ffmpeg")
class Pressed(press_all.Pressed, unittest.TestCase):
    """What is drawn for AVCHD and 4K does something when it is pressed"""

    def test_build(self):
        self.every("avchd", "uhd")

    def test_a_title_and_a_menu(self):
        self.every("uhdtitle", "uhdmenu")


if __name__ == "__main__":
    main()
