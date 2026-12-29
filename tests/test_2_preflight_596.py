"""Check a slideshow before rendering it, and reach the controls that failed."""
from pathlib import Path
import shutil
import unittest

from .test_2_sound_page import Pages


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Preflight(Pages):
    def picture(self, d):
        Path(d, "media").mkdir(exist_ok=True)
        self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=640x360", "-frames:v", 1, Path(d, "media", "blue.png"))

    def test_issue_fields(self):
        d, p = self.show(seconds=5)
        self.picture(d)
        p["menus"] = [dict(id="main", buttons=[dict(id="one", image="media/blue.png", x=40, y=50,
                                                      highlight="underline", action="title:t1")])]
        self.write(d, p)
        with self.page(self.serve(d), lang="ja-JP") as pg:
            for height in (720, 900):
                pg.set_viewport_size(dict(width=1280, height=height))
                for key in ("highlight", "image"):
                    pg.click("#st-issues")
                    pg.click(f'#modal-body [data-path="menus[0].buttons[0].{key}"]')
                    pg.wait_for_function("""key => {
                      const el = document.activeElement, r = el.getBoundingClientRect();
                      const panel = document.querySelector('#inspector').getBoundingClientRect();
                      return el.dataset.k === key && r.top >= panel.top && r.bottom <= panel.bottom;
                    }""", arg=key)
            pg.select_option('#inspector [data-k="highlight"]', "frame")
            self.saved(pg)
            pg.wait_for_function("() => !problemsNow().some(x => x.path.endsWith('.highlight'))")

    def test_chapter_grid_preview(self):
        with self.page(self.open(chapters=[0, 3], auto_chapter_menu=dict(chapters_per_page=11, label_size=31))) as pg:
            pg.click("#st-issues")
            pg.click('#modal-body [data-path="titles[0].auto_chapter_menu.label_size"]')
            pg.click('#cm-limit [data-limit="label_size"]')
            self.saved(pg)
            pg.wait_for_function("() => !problemsNow().some(x => x.path.endsWith('.auto_chapter_menu'))")
            pg.click("#cm-check-preview")
            pg.wait_for_function("() => S.sel.view === 'menu' && generatedMenus().some(g => g.id === S.sel.id)")

    def test_estimate_and_full_check(self):
        d = self.folder()
        self.picture(d)
        show = dict(slides=[dict(image="media/blue.png", duration=3)])
        self.write(d, dict(version=1, disc=dict(label="BLUE", standard="NTSC", aspect="16:9", first_play="title:t1"),
                           titles=[dict(id="t1", name="Blue sky", slideshow=show)], menus=[]))
        with self.page(self.serve(d), lang="ja-JP") as pg:
            pg.evaluate("runCommand('check')")
            pg.locator("#check-full").wait_for()
            self.assertIn("Blue sky", pg.inner_text("#modal-body"))
            self.assertIn("概算", pg.inner_text("#modal-body"))
            self.assertFalse(pg.locator("#check-build").count())
            self.assertFalse(pg.evaluate("S.checkedProject === JSON.stringify(S.project)"))
            pg.click("#check-full")
            pg.locator("#check-build").wait_for()
            self.assertTrue(pg.evaluate("S.checkedProject === JSON.stringify(S.project)"))
