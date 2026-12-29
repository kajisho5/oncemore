"""Choices that pause other menu settings, and repairs for older projects (§595)."""
import os
import unittest

from oncemore import tools

from .test_2_overlap_576 import Overlap


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class MenuChoices(Overlap):
    def make(self, button=None, texts=(), **menu):
        d = self.disc([dict(dict(id="go", label="PLAY", action="title:t1", x=30, y=50), **(button or {}))], texts)
        p = self.read(d)
        p["menus"][0].update(menu)
        p["menus"].append(dict(id="other", buttons=[dict(id="back", label="BACK", action="menu:top", x=80, y=80)]))
        self.write(d, p)
        return d

    @staticmethod
    def field(pg, key, val):
        f = pg.locator(f"#inspector [data-k={key}]")
        f.click()
        f.fill(str(val))
        f.press("Tab")
        pg.wait_for_function("() => !left && !renderDepth")

    def test_intro_and_hold(self):
        d = self.make(still=True, loop_point=0, fade_out=0)
        with self.page(self.serve(d), lang="ja-JP") as pg:
            pg.evaluate("gotoPath('menus[0].still')")
            self.assertTrue(pg.is_enabled("#inspector [data-k=loop_point]"))
            pg.click("#hold-clear")
            self.assertFalse(pg.evaluate("'loop_point' in curMenu() || 'fade_out' in curMenu()"))
            pg.uncheck("#inspector [data-k=still]")
            self.field(pg, "loop_point", 1)
            pg.check("#btn-at-loop")
            self.field(pg, "loop_point", 0)
            self.assertIn("復元", pg.inner_text("#intro-paused"))
            self.field(pg, "fade_in", 1)
            self.assertTrue(pg.is_checked("#btn-at-loop"))
            self.field(pg, "fade_out", 2)
            pg.evaluate("window.confirm = msg => { window.question = msg; return false; }")
            pg.click("#inspector [data-k=still]")
            self.assertIn("フェードアウト", pg.evaluate("window.question"))
            self.assertFalse(pg.is_checked("#inspector [data-k=still]"))
            pg.click("#hold-clear")
            self.assertTrue(pg.is_checked("#inspector [data-k=still]"))
            self.assertFalse(pg.evaluate("curMenu().buttons_at_loop || curMenu().fade_out"))
            pg.uncheck("#inspector [data-k=still]")
            self.assertTrue(pg.is_checked("#btn-at-loop"))
            self.assertEqual(pg.evaluate("curMenu().fade_out"), 2)

    def test_repeat_and_destination(self):
        d = self.make(loop=2, end_action="menu:other")
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            for dest in ("menu:other", "stop", "title:t1"):
                pg.select_option("#inspector [data-k=end_action]", dest)
                pg.select_option("#inspector [data-k=loop]", "forever")
                self.assertFalse(pg.evaluate("'end_action' in curMenu()"))
                pg.select_option("#inspector [data-k=loop]", "3")
                self.saved(pg)
                self.assertEqual(self.read(d)["menus"][0]["end_action"], dest)
            pg.select_option("#inspector [data-k=loop]", "forever")
            pg.evaluate("commit(p => {p.titles = []})")
            self.assertIn("Stop", pg.inner_text("#end-paused"))
            pg.select_option("#inspector [data-k=loop]", "1")
            self.assertEqual(pg.evaluate("curMenu().end_action"), "stop")

    def test_background(self):
        d = self.make()
        self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=160x90", "-frames:v", 1, os.path.join(d, "media", "a.png"))
        with self.page(self.serve(d), lang="ja-JP") as pg:
            pg.evaluate("select('menu','top')")
            pg.select_option("#inspector [data-k=background]", "media/a.png")
            pg.select_option("#inspector [data-k=background_video]", "media/a.mp4")
            self.assertIn("a.mp4", pg.inner_text("#effective-bg"))
            pg.click("#swap-bg")
            self.assertIn("a.png", pg.inner_text("#effective-bg"))
            self.assertFalse(pg.evaluate("'background_video' in curMenu()"))
            pg.click("#swap-bg")
            self.assertEqual(pg.evaluate("curMenu().background_video"), "media/a.mp4")
            pg.select_option("#inspector [data-k=background_video]", "__none__")
            self.assertEqual(pg.evaluate("curMenu().background"), "media/a.png")
            pg.click("#swap-bg")
            self.assertEqual(pg.evaluate("curMenu().background_video"), "media/a.mp4")

    def test_link_and_method(self):
        d = self.make(dict(override="menu:other", transition="media/a.mp4", transition_effect="wipeleft", transition_duration=2))
        with self.page(self.serve(d), lang="ja-JP") as pg:
            pg.evaluate("gotoPath('menus[0].buttons[0].transition_effect')")
            self.assertEqual(pg.evaluate("document.activeElement.dataset.k"), "transition")
            pg.click("#keep-made")
            self.assertFalse(pg.evaluate("curMenu().buttons[0].transition"))
            pg.select_option("#inspector [data-k=transition]", "media/a.mp4")
            self.assertFalse(pg.evaluate("curMenu().buttons[0].transition_effect"))
            pg.evaluate("window.confirm = msg => {window.question = msg; return false;}")
            pg.select_option("#inspector [data-k=action]", "stop")
            self.assertIn("a.mp4", pg.evaluate("window.question"))
            self.assertIn("other", pg.evaluate("window.question"))
            self.assertEqual(pg.input_value("#inspector [data-k=action]"), "title:t1")
            pg.select_option("#inspector [data-k=transition]", "__made__")
            self.assertEqual(pg.input_value("#inspector [data-k=transition_effect]"), "wipeleft")
            self.assertEqual(pg.input_value("#inspector [data-k=transition_duration]"), "2")
            pg.select_option("#inspector [data-k=transition]", "__none__")
            self.assertFalse(pg.evaluate("curMenu().buttons[0].transition_effect"))
            pg.evaluate("undo()")
            pg.evaluate("commit(p => {p.menus[0].buttons[0].action='stop'})")
            pg.evaluate("gotoPath('menus[0].buttons[0].override')")
            self.assertEqual(pg.evaluate("document.activeElement.dataset.k"), "action")
            pg.click("#remove-unlinked")
            self.assertEqual(pg.evaluate("Object.keys(curMenu().buttons[0]).filter(k => /override|transition/.test(k))"), [])

    def test_image_width_and_style(self):
        d = self.make(dict(highlight="underline"))
        for name, size in [("a", "640x360"), ("b", "320x180"), ("tall", "80x480")]:
            self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=" + size, "-frames:v", 1, os.path.join(d, "media", name + ".png"))
        with self.page(self.serve(d), lang="ja-JP") as pg:
            pg.evaluate("gotoPath('menus[0].buttons[0].image')")
            image = "#inspector select[data-k=image]"
            pg.evaluate("window.confirm = msg => {window.question = msg; return false;}")
            pg.select_option(image, "media/a.png")
            pg.wait_for_function("() => window.question")
            self.assertIn("下線", pg.evaluate("window.question"))
            self.assertFalse(pg.evaluate("curMenu().buttons[0].image"))
            pg.evaluate("window.confirm = msg => {window.question = msg; return true;}")
            pg.select_option(image, "media/a.png")
            pg.wait_for_function("() => curMenu().buttons[0].image")
            self.assertEqual(pg.evaluate("highlightOf(curMenu().buttons[0])"), "frame")
            for w in (89, 360):
                self.field(pg, "width", w)
                for path in ("media/b.png", "media/a.png"):
                    pg.select_option(image, path)
                    pg.wait_for_function("p => curMenu().buttons[0].image === p", arg=path)
                    self.assertEqual(pg.evaluate("(({width,x,y}) => [width,x,y])(curMenu().buttons[0])"), [w, 30, 50])
            pg.select_option(image, "media/tall.png")
            pg.wait_for_function("() => curMenu().buttons[0].width < 360")
            for width in [360, pg.evaluate("curMenu().buttons[0].width")]:
                self.assertIn(str(width), pg.evaluate("window.question"))
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curMenu().buttons[0].width"), 360)
            pg.evaluate("commit(p => {p.menus[0].buttons[0].highlight='underline'})")
            pg.evaluate("gotoPath('menus[0].buttons[0].highlight')")
            pg.click("#fix-image-hl")
            self.assertEqual(pg.evaluate("highlightOf(curMenu().buttons[0])"), "frame")

    def test_multiline(self):
        d = self.make(texts=[dict(text="One two three\nfour five", size=22, x=30, y=140, width=114)])
        with self.page(self.serve(d)) as pg:
            pg.evaluate("gotoPath('menus[0].texts[0].text')")

            def picture():
                # The app's line pitch arrives separately from document.fonts.
                # Its redraw replaces the node even if the letters look the same.
                pg.evaluate("""async () => {
                    await fontFaces(P().disc.font);
                    await letGo();
                    await Promise.all(fontWaits.values());
                    await document.fonts.ready;
                }""")
                pg.wait_for_function("() => !left && !renderDepth")
                box = pg.locator('#stage .el[data-kind="text"]').first
                box.wait_for(state="visible")
                rect = box.bounding_box()
                self.assertIsNotNone(rect)
                return rect, pg.screenshot(clip=rect)

            before = picture()
            vertical = "#inspector [data-k=vertical]"
            pg.check(vertical)
            self.assertEqual(pg.input_value("#text-box"), "")
            self.field(pg, "height", 130)
            pg.uncheck(vertical)
            self.assertEqual(pg.input_value("#text-box"), "114")
            self.assertEqual(picture(), before)
            self.field(pg, "width", "")
            pg.check(vertical)
            self.assertEqual(pg.input_value("#text-box"), "130")
            pg.uncheck(vertical)
            self.assertEqual(pg.input_value("#text-box"), "")
