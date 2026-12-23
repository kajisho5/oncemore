"""The dialogs of discs opened again (2.0): a finished disc chosen, made into an image and burned."""

import os
import shutil
import unittest
from unittest import mock

from .reopen20 import Discs


class Burn(Discs):
    def start(self):
        """A project with a whole DVD, a broken Blu-ray and an image of no film in its output folder, and a disc in the drive."""
        env, self.burned = self.writer()
        d = self.folder({"version": 1, "disc": {"label": "X"}, "titles": [], "menus": []})
        self.out = os.path.join(d, "output")
        shutil.copytree(self.built("dvd"), os.path.join(self.out, "Holiday"))
        shutil.copytree(self.built("bluray"), os.path.join(self.out, "Half copied"))
        os.remove(os.path.join(self.out, "Half copied", "BDMV", "CLIPINF", "00004.clpi"))
        with open(os.path.join(self.out, "data.iso"), "wb") as f:
            f.write(bytes(300 * 2048))
        volumes = self.folder()
        shutil.copytree(self.built("bluray"), os.path.join(volumes, "IN DRIVE"))
        with mock.patch.dict(os.environ, {**env, "ONCEMORE_TEST_VOLUMES": volumes, "PATH": env["PATH"]}):
            return d, self.serve(d)

    def test_a_folder_is_chosen_made_and_burned(self):
        d, server = self.start()
        with self.page(server) as page:
            page.click("#menubar > button:has-text('File')")
            page.click(".popup button:has-text('Burn a finished disc…')")
            page.locator("#fb-list [data-disc=dvd]", has_text="Holiday").wait_for()
            self.assertIn("IN DRIVE", page.locator("#fb-list [data-disc=bluray]").first.inner_text())
            self.assertTrue(page.is_disabled("#fb-ok"))
            page.click("#fb-list .fb-item:has-text('Half copied')")
            page.locator(".ro-bad", has_text="BDMV/CLIPINF/00004.clpi is missing").wait_for()
            self.assertTrue(page.is_disabled("#fb-ok"))
            self.assertFalse(page.is_visible("#ro-image"))
            page.click("#fb-list .fb-item:has-text('data.iso')")
            page.locator("#bi-info", has_text="✓ Disc image").wait_for()
            page.click("#fb-list .fb-item:has-text('IN DRIVE')")
            page.locator(".ro-ok", has_text="Complete Blu-ray").wait_for()
            page.click("#fb-list .fb-item:has-text('Holiday')")
            page.locator(".ro-ok", has_text="fits a DVD (4.7 GB)").wait_for()
            self.assertEqual(page.input_value("#ro-name"), "Holiday")
            page.fill("#ro-name", "Summer")
            page.click("#ro-image")
            page.locator("h2", has_text="The image is made").wait_for()
            self.assertEqual(sorted(x for x in os.listdir(self.out) if not x.startswith(".")), ["Half copied", "Holiday", "Summer.iso", "data.iso"])
            page.click("#ro-back")
            page.click("#fb-list .fb-item:has-text('Holiday')")
            page.locator(".ro-ok").wait_for()
            page.fill("#ro-name", "Summer")
            page.click("#fb-ok")
            page.fill("#bi-device", "/dev/sr7")
            page.click("#bi-go")
            page.wait_for_function("() => { const L = S.burnImage?.lanes[0]; return L?.job?.done || L?.events.some((e) => e.event === 'error'); }")
            self.assertIn("1 copy burned", page.inner_text("#modal-body"))
            page.locator("#bi-kept", has_text="output/Summer.iso").wait_for()
            with open(os.path.join(self.burned, "sr7.iso"), "rb") as a, open(os.path.join(self.out, "Summer.iso"), "rb") as b:
                self.assertEqual(a.read(), b.read())

    def test_the_words_are_in_japanese(self):
        d, server = self.start()
        with self.page(server, lang="ja-JP") as page:
            page.evaluate("burnFinishedBox()")
            page.click("#fb-list .fb-item:has-text('Half copied')")
            page.locator(".ro-bad", has_text="BDMV/CLIPINF/00004.clpi がありません").wait_for()
            page.click("#fb-list .fb-item:has-text('Holiday')")
            page.locator(".ro-ok", has_text="完全な DVD-Video です").wait_for()
            # every sentence of the engine's part has words in both languages
            import glob
            import re
            here = os.path.join(os.path.dirname(__file__), "..", "rust", "src")
            codes = set()
            for p in glob.glob(os.path.join(here, "reopen", "*.rs")):
                with open(p, encoding="utf-8") as f:
                    codes |= set(re.findall(r'\b(?:said|refuse)\(\s*"([a-z_0-9]+)"', f.read()))
            self.assertGreater(len(codes), 8)
            for lang in ("en", "ja"):
                self.assertEqual(page.evaluate("([c, l]) => c.filter((x) => !I18N[l]['err_' + x])", [sorted(codes), lang]), [])


if __name__ == "__main__":
    unittest.main()
