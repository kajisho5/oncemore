"""AVCHD in the app (2.0): the Build panel's format, how the picture moves for the disc and for one title or several.

Needs ffmpeg and Playwright (Chromium). What the card gets is tests/test_2_avchd.py.
"""

import os
from pathlib import Path
import unittest

from .engine20 import Case, main


class Page(Case):
    def open(self, transcode=None):
        d = self.folder()
        os.makedirs(os.path.join(d, "media"))
        self.video(os.path.join(d, "media", "fast.mp4"), 1, "192x108", "60000/1001", video=("-c:v", "libx264", "-pix_fmt", "yuv420p"))
        self.dir = d
        self.write(d, {"version": 1, "disc": {"label": "CARD", "standard": "NTSC", "aspect": "16:9", "format": "bluray", "first_play": "title:a",
                                              "bluray": {"end_black": 0}},
                       "titles": [{"id": "a", "source": "media/fast.mp4"}, {"id": "b", "name": "Second", "source": "media/fast.mp4", "transcode": False},
                                  {"id": "c", "source": "media/fast.mp4"}]})
        return self.serve(d)

    def kept(self, page):
        self.saved(page)
        return self.read(self.dir)

    @staticmethod
    def build(page):
        page.evaluate("() => runCommand('build')")
        page.wait_for_selector("#bformat")

    def test_a_card(self):
        """Format, Motion and where it goes; one Undo for the setting; the card made, and what to do with it."""
        for lang in ("en", "ja"):
            with self.subTest(lang), self.page(self.open(), lang) as page:
                self.build(page)
                page.select_option("#bformat", "avchd")
                self.assertEqual(page.evaluate("document.querySelector('[name=avto]:checked').value"), "folder")
                self.assertEqual(page.locator("#bavchd-note").count(), 0)
                self.assertIn("59.94", page.text_content("#bavchd-motion"))
                page.select_option("#bavchd-motion", "progressive")
                self.assertIn("AVCHD 2.0", page.inner_text("#bavchd-note"))
                self.assertEqual(self.kept(page)["disc"]["avchd"], {"video": "progressive"})
                page.evaluate("runCommand('undo')")
                page.wait_for_function("() => document.querySelector('#bavchd-motion').value === 'usual' && !document.querySelector('#bavchd-note')")
                self.assertNotIn("avchd", self.kept(page)["disc"])
                if lang == "ja":
                    continue
                page.check("#fast")
                page.click("#start")
                page.wait_for_selector("#av-next", timeout=90000)
                self.assertIn("PRIVATE", page.inner_text("#av-next"))
                self.assertTrue(os.path.isdir(os.path.join(self.dir, "output", "CARD_AVCHD", "PRIVATE", "AVCHD", "BDMV")), os.listdir(self.dir))

    def test_computer_files_beside_the_card(self):
        d = self.folder()
        self.video(os.path.join(d, "media", "a.mp4"), 1)
        files = ["media/notes.txt", "extras"]
        Path(d, "media", "notes.txt").write_text("programme", encoding="utf-8")
        Path(d, "extras").mkdir()
        Path(d, "extras", "cover.txt").write_text("cover", encoding="utf-8")
        old = Path(d, "output", "CARD_AVCHD.files")
        old.mkdir(parents=True)
        (old / "notes.txt").write_text("previous", encoding="utf-8")
        self.write(d, {"version": 1, "disc": {"label": "CARD", "standard": "NTSC", "aspect": "16:9",
                                              "first_play": "title:a", "rom_files": files},
                       "titles": [{"id": "a", "source": "media/a.mp4"}], "menus": []})
        with self.page(self.serve(d), lang="ja-JP") as page:
            self.build(page)
            page.select_option("#bformat", "avchd")
            self.assertFalse(page.is_checked("#av-files"))
            self.assertIsNone(page.evaluate("shareChoices('avchd')"))
            self.assertIn("資料 2 件", page.evaluate("sharePanel('avchd', true)"))
            for name in files:
                self.assertIn(name, page.evaluate("sharePanel('avchd', true)"))
            page.check("#av-files")
            self.assertEqual(page.evaluate("shareChoices('avchd')"), {"avchd_files": files})
            self.assertIsNone(page.evaluate("shareChoices('dvd')"))
            page.check("#fast")
            page.click("#start")
            page.wait_for_selector("#av-files-saved", timeout=90000)
            self.assertIn("CARD_AVCHD.files-2", page.inner_text("#av-files-saved"))
        output = Path(d, "output", "CARD_AVCHD")
        self.assertTrue((output / "PRIVATE" / "AVCHD" / "BDMV").is_dir())
        self.assertFalse(list(output.rglob("*.txt")))
        extra = Path(d, "output", "CARD_AVCHD.files-2")
        self.assertEqual((old / "notes.txt").read_text(encoding="utf-8"), "previous")
        self.assertEqual((extra / "notes.txt").read_text(encoding="utf-8"), "programme")
        self.assertEqual((extra / "extras" / "cover.txt").read_text(encoding="utf-8"), "cover")
        self.assertEqual(self.read(d)["disc"]["rom_files"], files)

    def test_one_title(self):
        """A title's own answer, greyed with the reason before AVCHD is chosen; used for others with one Undo."""
        with self.page(self.open()) as page:
            page.evaluate("select('title', 'a')")
            page.wait_for_selector("#ti-avchd")
            self.assertTrue(page.is_disabled("#ti-avchd"))
            self.assertIn("AVCHD", page.get_attribute("#ti-avchd", "title"))
            self.build(page)
            page.select_option("#bformat", "avchd")
            page.evaluate("select('title', 'a')")
            page.wait_for_function("() => document.querySelector('#ti-avchd')?.disabled === false")
            page.select_option("#ti-avchd", "progressive")
            self.assertEqual(self.kept(page)["titles"][0]["avchd_video"], "progressive")
            page.click("#ti-avchd-others")
            page.check("#others-all")
            page.click("#others-use")
            p = self.kept(page)
            self.assertEqual([t.get("avchd_video") for t in p["titles"]], ["progressive"] * 3)
            # (a recording that goes on as it is stays so)
            self.assertIs(p["titles"][1]["transcode"], False)
            page.evaluate("runCommand('undo')")
            page.wait_for_function("() => P().titles.filter((x) => x.avchd_video).length === 1")
            page.select_option("#ti-avchd", "__none__")
            self.assertNotIn("avchd_video", self.kept(page)["titles"][0])

    def test_ways_in(self):
        """The menu's command and both pages of the guide open the panel with AVCHD chosen."""
        with self.page(self.open()) as page:
            page.evaluate("runCommand('build_avchd')")
            page.wait_for_function("() => document.querySelector('#bformat')?.value === 'avchd'")
            for way in ("guideGo('x', GUIDE.find((g) => g.id === 'avchd_card_now').go)",
                        "guideBox('chart').then(() => document.querySelector('[data-chart=avchd_go]').click())"):
                page.evaluate("S.buildFormat = null; S.guideLanded = null; select('disc')")
                page.evaluate(way)
                page.wait_for_function("() => S.guideLanded?.ok && document.querySelector('#bformat')?.value === 'avchd'")


if __name__ == "__main__":
    main()
