"""Button-specific colours survive a DVD project's Web export (§586)."""
import shutil
import unittest
from pathlib import Path

from .test_2_colours_581 import BLUE, RED, WHITE, YELLOW
from .test_2_overlap_576 import Overlap


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class ButtonInk(Overlap):
    def test_three_states_and_the_neighbour(self):
        d = self.disc([dict(id="play", label="PLAY", x=100, y=190, size=22, highlight="frame", action="title:t1"),
                       dict(id="next", label="NEXT", x=460, y=190, size=22, highlight="frame", action="title:t1")])
        p = self.read(d)
        p["disc"]["format"] = "dvd"
        p["menus"][0].update(normal_color=WHITE, highlight_color=BLUE, select_color="#FF5A00", duration=1)
        self.write(d, p)
        server = self.serve(d)
        with self.page(server) as pg:
            pg.evaluate("select('menu','top')")
            pg.locator('.stage .el[data-kind=button]').first.click()
            self.assertIn("bold", pg.inner_text("#button-type-note"))
            pg.click("#btn-state-ink")
            self.assertIn("DVD", pg.inner_text("#modal-body"))
            pg.select_option("[data-ink=normal_frame] select", "none")
            self.assertTrue(pg.locator("[data-ink=normal_frame] .clr-text").is_hidden())
            inherited = pg.locator("[data-ink=normal_text] .clr-text")
            inherited.click()
            same = inherited.input_value().lower().lstrip("#")
            inherited.fill(same)
            self.assertEqual(inherited.input_value(), same)
            self.assertEqual(pg.input_value("[data-ink=normal_text] select"), "pick")
            pg.click("#ink-close")
            self.assertNotIn("hide_normal", pg.evaluate("curMenu().buttons[0]"))
            self.assertNotIn("state_colors", pg.evaluate("curMenu().buttons[0]"))
            pg.click("#btn-state-ink")
            for key in ("normal_frame", "select_frame"):
                pg.select_option(f"[data-ink={key}] select", "none")
            for key, value in (("normal_text", RED), ("highlight_frame", RED), ("highlight_text", YELLOW), ("select_text", BLUE)):
                field = pg.locator(f"[data-ink={key}] .clr-text")
                field.click()
                field.fill(value)
                self.assertEqual(field.input_value(), value)
                field.press("Enter")
                self.assertEqual(pg.input_value(f"[data-ink={key}] select"), "pick", key)
            pg.click("#ink-apply")
            pg.evaluate("flushSave()")
            self.assertEqual(pg.evaluate("lookIn(curMenu(),curMenu().buttons[0],menuLit(curMenu()),true).frame"), BLUE)
        b, next_button = self.read(d)["menus"][0]["buttons"]
        self.assertTrue(b["hide_normal"])
        self.assertEqual(b["state_colors"], dict(normal_text=RED, highlight_frame=RED, highlight_text=YELLOW,
                                                select_frame="#00000000", select_text=BLUE))
        self.assertEqual(next_button, p["menus"][0]["buttons"][1])
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "-o", out)
        for state, left, right in (("normal", [RED], WHITE), ("highlight", [RED, YELLOW], BLUE), ("select", [BLUE], "#FF5A00")):
            for half, want in enumerate((left, [right])):
                png = Path(out, "menus", "top-" + state + ".png")
                raw = self.ffmpeg("-i", str(png), "-vf", f"crop=iw/2:ih:{half}*iw/2:0", "-f", "rawvideo", "-pix_fmt", "rgba", "-")
                pixels = {rgb[:3] for rgb in zip(*[iter(raw)]*4) if rgb[3] > 128}
                expected = [bytes.fromhex(v[1:]) for v in want]
                self.assertEqual(len(pixels), len(expected), (state, half, pixels))
                for colour in expected:
                    self.assertTrue(any(max(abs(x-y) for x, y in zip(colour, dot)) < 5 for dot in pixels), (state, half, pixels))
        with self.page(server) as pg:
            pg.evaluate("select('menu','top')")
            pg.locator('.stage .el[data-kind=button]').first.click()
            pg.click("#btn-state-ink")
            self.assertEqual(pg.input_value("[data-ink=select_frame] select"), "none")
            pg.click("#ink-clear")
            pg.evaluate("flushSave()")
            self.assertEqual(self.read(d)["menus"][0]["buttons"], p["menus"][0]["buttons"])
