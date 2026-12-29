"""Reach settings on a small display and keep the relevant chapter page (§580)."""
import os
import unittest

from oncemore import tools

from .test_2_overlap_576 import Overlap


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class Reach(Overlap):
    def make(self):
        d = self.disc([dict(id="play", x=40, y=40, label="PLAY", action="title:t1")])
        p = self.read(d)
        p["titles"][0].update(chapters=[0, 1, 2, 3], auto_chapter_menu=dict(id="scenes", chapters_per_page=2,
                               background_video="media/a.mp4", animated_thumbnails=True, thumbnail_offset=0))
        self.ffmpeg("-f", "lavfi", "-i", "color=red:s=160x90", "-frames:v", 1, os.path.join(d, "media", "red.png"))
        self.write(d, p)
        return d

    def test_second_page(self):
        with self.page(self.serve(self.make()), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("select('menu','scenes_2')")
            for v in ("even", "fit", "none", "line"):
                pg.select_option("#cm-selection", v)
                self.assertEqual(pg.input_value("#cm-selection"), v)
                self.assertEqual(pg.evaluate("S.sel.id"), "scenes_2")
            pg.click("#cm-frame-go")
            pg.click("#cm-return")
            self.assertEqual(pg.evaluate("S.sel.id"), "scenes_2")
            pg.select_option("#cm-bg", "media/red.png")
            self.assertFalse(pg.evaluate("P().titles[0].auto_chapter_menu.animated_thumbnails"))
            self.assertIn("red.png", pg.inner_text("#cm-motion-note"))
            pg.select_option("#cm-bgv", "media/a.mp4")
            self.assertTrue(pg.evaluate("P().titles[0].auto_chapter_menu.animated_thumbnails"))
            self.assertIn("a.mp4", pg.inner_text("#cm-motion-note"))
            self.assertNotIn("red.png", pg.inner_text("#cm-motion-note"))
            pg.evaluate("select('disc')")
            self.assertIn("0 s", pg.inner_text("[data-thumb-exception=t1]"))
            pg.click("[data-thumb-inherit=t1]")
            self.assertFalse(pg.evaluate("'thumbnail_offset' in P().titles[0].auto_chapter_menu"))
            self.assertIn("1", pg.inner_text("#cm-time-count"))

    def test_each_state_opens_its_frame(self):
        d = self.make()
        p = self.read(d)
        p["menus"][0]["buttons"][0]["highlight"] = "frame"
        self.write(d, p)
        with self.page(self.serve(d), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("gotoPath('menus[0].buttons[0].action')")
            for state in ("normal", "highlight", "select"):
                pg.click(f'[data-state-jump="{state}"]')
                pg.wait_for_selector(f'[data-ink="{state}_frame"] select:focus')
                pg.click("#ink-close")

    def test_sticky_and_search(self):
        with self.page(self.serve(self.make()), lang="ja-JP", size=(1280, 720)) as pg:
            pg.evaluate("gotoPath('menus[0].buttons[0].action')")
            for target in ("#btn-colours", "#add-angle"):
                if target == "#add-angle":
                    pg.evaluate("select('title','t1')")
                pg.evaluate("document.querySelector('#inspector').scrollTop=10000")
                self.assertTrue(pg.evaluate("""() => {
                  const b=document.querySelector('#inspector nav button'), r=b.getBoundingClientRect();
                  return document.elementFromPoint(r.x+8,r.y+6) === b;
                }"""))
                pg.click(f'nav button[data-jump="{target}"]')
            pg.evaluate("guideBox('tasks')")
            for q, item in [("枠を消す", "button_style"), ("文字の色", "button_ink"), ("非選択", "frame"),
                            ("音量", "level_goal"), ("音ずれ", "sound_delay"), ("クロップ", "picture_bars"),
                            ("エンコード", "as_it_is"), ("アングル", "angle_track"), ("キュー", "export_queue"),
                            ("スクリプト", "nav_script"), ("印刷物", "printed")]:
                pg.fill("#gd-search", q)
                self.assertTrue(pg.is_visible(f"[data-guide={item}]"), q)
            pg.fill("#gd-search", "存在しない用語")
            pg.click("#gd-manual")
            self.assertEqual(pg.input_value("#help-search"), "存在しない用語")

    def test_source_candidates(self):
        d = self.make()
        self.video(os.path.join(d, "media", "short.mp4"), seconds=2)
        self.ffmpeg("-f", "lavfi", "-i", "sine=duration=4", os.path.join(d, "media", "song.wav"))
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('title','t1')")
            pg.wait_for_selector('#angle-reason[aria-busy="false"]')
            self.assertIn("short.mp4 · 2.00 s is 2.00 s too short.", pg.inner_text("#angle-reason"))
            self.assertEqual(pg.inner_text("#add-angle"), "Import files…")
            self.assertIn("short.mp4", pg.get_attribute("#add-angle", "title"))
            self.assertFalse(pg.evaluate("curTitle().angles"))
            with pg.expect_file_chooser() as choose:
                pg.click("#add-angle")
            choose.value.set_files([])
            pg.evaluate("addAudioTrackBox()")
            pg.locator("#at-pick").wait_for()
            self.assertTrue(pg.is_disabled("#at-ok"))
            pg.select_option("#at-src", "media/song.wav")
            pg.click("#at-ok")
            self.assertEqual(pg.evaluate("curTitle().audio_tracks[1].source"), "media/song.wav")

    def test_layer_lock_survives_arrangement(self):
        d = self.make()
        p = self.read(d)
        p["menus"][0].update(images=[dict(file="media/red.png", x=210, y=100, w=150, h=90)],
                             shapes=[dict(x=90, y=320, w=100, h=40, color="#000000")])
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top');showRight('layers')")
            layer = '[data-lk="image"]'
            pg.click(layer + " [data-lock-layer]")
            pg.click(layer + " .nm")
            self.assertIn("padlock", pg.get_attribute(layer, "title"))
            pg.evaluate("selectAllElements(); S.stageOps.align('left')")
            pg.keyboard.press("ArrowRight")
            self.assertTrue(pg.is_visible('#stage [data-kind="image"]'))
            self.saved(pg)
            item = self.read(d)["menus"][0]["images"][0]
            self.assertEqual((item["x"], item["y"], item["locked"]), (210, 100, True))
            pg.click(layer + " [data-lock-layer]")
            self.assertFalse(pg.evaluate("curMenu().images[0].locked"))
