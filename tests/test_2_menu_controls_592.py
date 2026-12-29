"""Editing a point or one script branch, hearing a menu loop and checking its clock (§592)."""
import shutil
import unittest
from pathlib import Path

from .test_2_sound import fetch, tone
from .test_2_sound_page import Pages


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Controls(Pages):
    def test_point_drag(self):
        d, p = self.show()
        self.ffmpeg("-f", "lavfi", "-i", "color=red:s=320x180", "-frames:v", "1", Path(d, "media", "red.png"))
        p["menus"] = [dict(id="top", images=[dict(file="media/red.png", x=120, y=80, w=180, h=100,
                            animate=dict(duration=2, scale=.55))],
                           buttons=[dict(id="a", label="Start", x=180, y=320, action="title:t1")])]
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            picture = '#stage .el[data-kind="image"]'
            pg.click(picture)
            self.assertIn("55%", pg.inner_text("[data-animate]"))
            pg.check("[data-anim-keys]")
            pg.click("[data-add-key]")
            pg.fill('[data-point="2"][data-col="3"]', "0.6")
            # A resize redraws the menu while the point still owns the drag.
            old_stage = pg.locator("#stage").element_handle()
            pg.set_viewport_size({"width": 1320, "height": 840})
            old_stage.wait_for_element_state("hidden")
            self.assertEqual(pg.locator(picture).evaluate("el => el.style.opacity"), "0.6")
            self.drag(pg, picture, 35, 20)
            x, y = [int(pg.input_value(f'[data-point="2"][data-col="{j}"]')) for j in (1, 2)]
            self.assertGreater(x, 0)
            self.assertGreater(y, 0)
            self.assertEqual(pg.evaluate("curMenu().images[0].animate.keys.length"), 2)
            pg.click("[data-save-keys]")
            image = pg.evaluate("curMenu().images[0]")
            self.assertEqual([image["x"], image["y"]], [120, 80])
            self.assertEqual(image["animate"]["keys"][1], dict(t=1, dx=x, dy=y, opacity=.6))
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("curMenu().images[0].animate.keys.length"), 2)

    def test_script_branch(self):
        d, p = self.show()
        line = "# play title:missing;\nif (audio_language == 'ja') play title:missing;\nelse play title:missing;"
        p["scripts"] = {"where": line}
        p["titles"][0].update(name="Depart", end_action="commands:where")
        self.write(d, p)
        with self.page(self.serve(d), size=(1280, 720)) as pg:
            pg.click("#st-issues")
            link = pg.locator('#modal-body .path[data-path*="script"]').first
            self.assertIn("where", link.inner_text())
            self.assertNotIn("( (", link.inner_text())
            link.click()
            rows = pg.locator(".script-fix")
            rows.nth(1).wait_for()
            self.assertEqual(rows.count(), 2)
            rows.nth(1).locator("button").click()
            self.assertEqual(pg.evaluate("document.activeElement.selectionStart"), line.rindex("title:missing"))
            rows.nth(1).locator("select").select_option("title:t1")
            wanted = line.rsplit("title:missing", 1)[0] + "title:t1;"
            self.assertEqual(pg.evaluate("P().scripts.where"), wanted)
            self.assertEqual(pg.input_value("[data-stext]"), wanted)
            pg.evaluate("undo()")
            self.assertEqual(pg.evaluate("P().scripts.where"), line)

    def test_music_and_loop_clock(self):
        d, p = self.show()
        self.ffmpeg("-f", "lavfi", "-i", "sine=f=330:d=2:r=48000", "-f", "lavfi", "-i", "sine=f=660:d=2:r=48000",
                    "-f", "lavfi", "-i", "sine=f=880:d=2:r=48000", "-filter_complex",
                    "[0:a][1:a][2:a]concat=n=3:v=0:a=1", "-ac", 2, Path(d, "media", "music.wav"))
        p["disc"]["first_play"] = "menu:top"
        p["menus"] = [dict(id="top", audio="media/music.wav", audio_start=2, audio_gain_db=-6, loop=2,
                           loop_point=0, fade_in=1, fade_out=.5, end_action="title:t1",
                           buttons=[dict(id="a", label="Play", x=160, y=280, action="title:t1")])]
        self.write(d, p)
        server = self.serve(d)
        with self.page(server) as pg:
            pg.evaluate("select('menu','top')")
            last = pg.locator("#menu-listen button").last
            last.wait_for()
            self.assertIn("4 s", pg.inner_text("#menu-listen"))
            self.assertIn("1 s", pg.inner_text("#menu-listen"))
            for i in (0, 1):
                with pg.expect_response("**/api/menu_sound") as response:
                    pg.locator("#menu-listen button").nth(i).click()
                self.assertEqual(response.value.status, 200)
                dest = Path(self.folder(), "part.wav")
                dest.write_bytes(response.value.body())
                sound = self.hear(str(dest))
                self.assertEqual(len(sound), (4 if i else 3) * 48000)
                if not i:
                    self.assertAlmostEqual(tone(sound, 660, 1.1, 1.6), -27.07, delta=.25)
                    self.assertLess(tone(sound, 660, .1, .2), -40)
                else:
                    self.assertAlmostEqual(tone(sound, 880, .2, 1.2), -27.07, delta=.25)
                    self.assertLess(tone(sound, 880, 1.85, 1.95), -38)
                    self.assertAlmostEqual(tone(sound, 660, 2.1, 2.7), -27.07, delta=.25)
                    self.assertAlmostEqual(tone(sound, 880, 3.1, 3.4), -27.07, delta=.25)
            self.assertEqual(pg.evaluate("""async () => {
                const m = await menuInterval(curMenu());
                return [m.duration, m.point, m.total];
            }"""), [4, 1, 7])
            pg.evaluate("select('disc')")
            self.assertTrue(pg.evaluate("!S.menuListen"))
        self.assertEqual(self.read(d), p)
        for path in ("media/film.mp4", "../other.wav"):
            self.assertIn(fetch(server, "/api/menu_sound", dict(path=path, duration=5))[0], (400, 403, 404))
