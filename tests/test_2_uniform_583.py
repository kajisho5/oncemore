"""One frame width for every page and a single divider under a thumbnail (§583)."""
import unittest

from . import dvdnav_sim
from .test_2_colours_581 import BLUE, WHITE, Dvd, LIBDVDNAV
from .test_2_overlap_576 import Overlap


class Uniform(Overlap):
    def project(self):
        buttons = [dict(id="play", x=105, y=208, size=19, label="01. PLAY", highlight="frame", action="title:t1",
                        thumbnail=dict(x=100, y=90, w=170, h=110, border=dict(color="#DDDDDD", width=1))),
                   dict(id="next", x=390, y=210, label="NEXT", highlight="frame", action="title:t1")]
        d = self.disc(buttons)
        p = self.read(d)
        p["disc"]["theme"] = dict(highlight_width=2, normal_width=1)
        p["menus"][0].update(normal_width=2, highlight_width=6, highlight_color=BLUE, normal_color=WHITE, duration=1,
                             shapes=[dict(x=350, y=80, w=80, h=40, border=dict(color=WHITE, width=8))])
        p["titles"][0].update(chapters=[0, 1, 2], auto_chapter_menu=dict(highlight_width=5, normal_width=1))
        return d, p

    def test_effective_width_is_visible(self):
        row = [dict(id=f"b{i}", x=100+i*45, y=120, size=22, label="HI", action="title:t1",
                    highlight="frame") for i in range(2)]
        d = self.disc(row)
        p = self.read(d)
        p["disc"]["theme"] = dict(highlight_width=24)
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            pg.locator("#frame-reduced").wait_for()
            selected = pg.evaluate("S.menuCheck.reduced_widths[0].selected")
            self.assertLess(selected, 24)
            self.assertIn("top · " + str(selected), pg.inner_text("#frame-reduced"))
            self.assertEqual(self.read(d)["disc"]["theme"]["highlight_width"], 24)

    def test_editor_keeps_the_individual_settings(self):
        d, p = self.project()
        self.write(d, p)
        with self.page(self.serve(d)) as pg:
            pg.evaluate("select('menu','top')")
            pg.click('label[for="frame-px"]')
            self.assertTrue(pg.evaluate("document.activeElement.id === 'frame-px'"))
            pg.fill("#frame-px", "4")
            pg.press("#frame-px", "Tab")
            pg.check("#frame-join")
            # Measure the drawn edges, including the text frame's ink offsets.
            edges = pg.evaluate("""() => {
              const box = sel => {
                const el = document.querySelector(sel), r = el.getBoundingClientRect();
                const css = getComputedStyle(el, '::after');
                return [r.left + parseFloat(css.left), r.right - parseFloat(css.right),
                        r.top + parseFloat(css.top), r.bottom - parseFloat(css.bottom) - parseFloat(css.borderBottomWidth)];
              };
              return [box('#stage [data-thumb="0"]'), box('#stage .el[data-kind="button"][data-i="0"]')];
            }""")
            for picture, caption in [(0, 0), (1, 1), (3, 2)]:
                self.assertAlmostEqual(edges[0][picture], edges[1][caption], delta=1)
            self.assertEqual(pg.evaluate("menuLit(curMenu()).wide"), 4)
            self.assertEqual(pg.evaluate("menuLit(curMenu()).idle"), 4)
            self.assertEqual(pg.evaluate("lineWide(curMenu().shapes[0].border)"), 4)
            pg.click('#stage .el[data-kind="button"][data-i="0"]')
            self.assertEqual(pg.input_value("#th-line-w"), "4")
            self.assertTrue(pg.is_disabled("#th-line-w"))
            pg.evaluate("select('title','t1')")
            self.assertTrue(pg.is_checked("#frame-all"))
            pg.evaluate("flushSave()")
            stored = self.read(d)
            self.assertEqual(stored["disc"]["theme"]["uniform_frame_width"], 4)
            self.assertTrue(stored["disc"]["theme"]["align_thumbnail_frames"])
            self.assertEqual(stored["menus"], p["menus"])
            pg.uncheck("#frame-all")
            pg.evaluate("flushSave()")
            self.assertEqual(self.read(d)["disc"]["theme"], p["disc"]["theme"])

    @unittest.skipUnless(LIBDVDNAV, "needs libdvdnav")
    def test_dvd_strokes(self):
        d, p = self.project()
        p["disc"]["theme"].update(uniform_frame_width=4, align_thumbnail_frames=True)
        self.write(d, p)
        out = self.folder()
        self.cli("build", d, "-o", out)
        with Dvd(out, LIBDVDNAV) as dvd:
            dvd.wait_menu()
            dvd.vob = b""
            dvd.skip_stills = False
            dvd.run_until(lambda e: e == dvdnav_sim.EV_STILL_FRAME or len(dvd.unit()) > 4 and dvd.vob.count(b"\0\0\1\xba") > 200)
            for b in (1, 2):
                dots = dvd.lights(b)
                for state in (0, 1):
                    self.assertEqual(set(dvd.lights(b, state)), set(dots))
                x = (min(i for i, _ in dots) + max(i for i, _ in dots)) // 2
                ys = sorted(j for i, j in dots if i == x)
                # top + a single divider + bottom, or top + bottom for text
                self.assertEqual(len(ys), 12 if b == 1 else 8, ys)
                self.assertTrue(all(ys[i+3] == ys[i]+3 for i in range(0, len(ys), 4)), ys)
