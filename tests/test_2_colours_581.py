"""The colours and the thickness of a menu's buttons, chosen and not chosen, each for their frames and for their letters;
and a colour pasted as text (DECISIONS §581). Discs are made and played: needs ffmpeg, libdvdnav and libbluray, and
Playwright for the page's part."""

import ctypes
import json
import os
import re
import subprocess
import unittest

from oncemore import tools

from . import bluray_sim, dvdnav_sim
from .engine20 import main
from .test_2_overlap_576 import ROW, Overlap

CLUT_CHANGE = 10       # (libdvdnav's DVDNAV_SPU_CLUT_CHANGE)
LIBDVDNAV, LIBBLURAY = dvdnav_sim.load_library(), bluray_sim.load_library()
WHITE, YELLOW, BLUE, RED = "#FFFFFF", "#FFD400", "#3060FF", "#FF2000"
# (the last one further off: letters are wider on a Mac, whose fonts are others, and a thick frame reached the next)
FRAMES = [{**ROW[0], "highlight": "text_frame"}, {**ROW[1], "highlight": "frame"}, {**ROW[2], "highlight": "frame", "x": 600}]
# what is asked for: the letters alone change; both change, each in its own colour; thicker chosen, and thinner
LOOKS = {
    "letters": {"normal_color": WHITE, "highlight_color": WHITE, "highlight_text_color": YELLOW},
    "both": {"normal_color": WHITE, "highlight_color": BLUE, "highlight_text_color": YELLOW, "select_color": RED},
    "thicker": {"normal_color": WHITE, "highlight_color": BLUE, "highlight_width": 5, "normal_width": 1},
    "thinner": {"normal_color": WHITE, "highlight_color": BLUE, "highlight_text_color": YELLOW, "highlight_width": 1, "normal_width": 5},
}


def like(rgb):
    """The colour of this test's a pixel is meant to be."""
    return min((WHITE, YELLOW, BLUE, RED), key=lambda c: sum((int(c[i:i + 2], 16) - v) ** 2 for i, v in zip((1, 3, 5), rgb)))


def box(dots):
    return (min(x for x, _ in dots), min(y for _, y in dots), max(x for x, _ in dots), max(y for _, y in dots))


class Dvd(dvdnav_sim.DvdSim):
    """A DVD played to its menu, with what the menu's subpicture shows."""

    clut, vob = None, b""

    def step(self):
        e = super().step()
        if e == dvdnav_sim.EV_BLOCK_OK:
            self.vob += self.buf.raw[:2048]
        elif e == CLUT_CHANGE:
            self.clut = [int.from_bytes(self.buf.raw[i:i + 4], "little") for i in range(0, 64, 4)]
        return e

    def unit(self):
        out = b""
        for o in range(0, len(self.vob), 2048):
            p = self.vob[o:o + 2048]
            i = 14 + (p[13] & 7)
            while i + 6 < 2048 and p[i:i + 3] == b"\0\0\1":
                n = int.from_bytes(p[i + 4:i + 6], "big")
                if p[i + 3] == 0xBD:
                    b = p[i + 6:i + 6 + n]
                    h = 3 + b[2]
                    if 0x20 <= b[h] < 0x40:
                        out += b[h + 1:]
                i += 6 + n
        return out[:int.from_bytes(out[:2], "big")]

    def colour(self, k):
        y, cr, cb = 1.164 * ((self.clut[k] >> 16 & 255) - 16), (self.clut[k] >> 8 & 255) - 128, (self.clut[k] & 255) - 128
        return like([max(0, min(255, v)) for v in (y + 1.596 * cr, y - .392 * cb - .813 * cr, y + 2.017 * cb)])

    def lights(self, button, mode=None):
        """{(x, y): its colour} in the button's area: as no button is chosen, or in the highlight's mode (0 chosen, 1 pressed)"""
        s, runs = self.unit(), {}
        i, colours, there = int.from_bytes(s[2:4], "big") + 4, 0, 0
        while s[i] != 0xFF:
            c, i = s[i], i + 1
            if c == 3:
                colours = int.from_bytes(s[i:i + 2], "big")
            elif c == 4:
                there = int.from_bytes(s[i:i + 2], "big")
            elif c == 5:
                n = int.from_bytes(s[i:i + 6], "big")
                x0, x1, y0, y1 = (n >> k & 0xFFF for k in (36, 24, 12, 0))
            elif c == 6:
                starts = int.from_bytes(s[i:i + 2], "big"), int.from_bytes(s[i + 2:i + 4], "big")
            i += {3: 2, 4: 2, 5: 6, 6: 4}.get(c, 0)
        for f, at in enumerate(starts):
            n = at * 2
            for y in range(y0 + f, y1 + 1, 2):
                x = x0
                while x <= x1:
                    v = 0
                    for least in (4, 16, 64, 0):        # (a run is 1 to 4 half bytes long)
                        v, n = v << 4 | (s[n >> 1] >> 4 if n % 2 == 0 else s[n >> 1] & 15), n + 1
                        if v >= least:
                            break
                    long = v >> 2 or x1 + 1 - x
                    runs.setdefault(y, []).append((x, long, v & 3))
                    x += long
                n += n % 2
        a = dvdnav_sim.HighlightArea()
        self.lib.dvdnav_get_highlight_area(self.lib.dvdnav_get_current_nav_pci(self.h), button, mode or 0, ctypes.byref(a))
        if mode is not None:
            colours, there = a.palette >> 16, a.palette & 0xFFFF
        return {(x, y): self.colour(colours >> 4 * c & 15) for y in range(a.sy, a.ey + 1) for at, long, c in runs.get(y, ())
                if there >> 4 * c & 15 for x in range(max(at, a.sx), min(at + long, a.ex + 1))}


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestTheDisc(Overlap):
    def built(self, look, fmt):
        d = self.disc(FRAMES)
        p = self.read(d)
        p["disc"]["format"] = fmt
        p["menus"][0].update(look, background_color="#000000", duration=1)
        self.write(d, p)
        out = self.folder()
        self.cli("build", d, "-o", out)
        return out

    def looks_right(self, name, idle, chosen, pressed):
        """`idle`, `chosen`, `pressed`: what is lit of a button, {(x, y): colour}"""
        look = LOOKS[name]
        of = lambda dots, c: {at for at, v in dots.items() if v == c}      # noqa: E731
        self.assertEqual(set(idle.values()), {WHITE}, name)
        frame, words = of(chosen, look["highlight_color"]), of(chosen, YELLOW)
        self.assertEqual(set(chosen.values()), {look["highlight_color"], *([YELLOW] if "highlight_text_color" in look else [])}, name)
        out, inside = box(idle), box(frame)
        if name in ("letters", "both"):
            self.assertEqual(frame, set(idle), name)                # (the frame is where it was, to the pixel)
        elif name == "thicker":
            self.assertTrue(inside[0] < out[0] and inside[1] < out[1] and inside[2] > out[2] and inside[3] > out[3], (out, inside))
        else:
            self.assertTrue(inside[0] > out[0] and inside[1] > out[1] and inside[2] < out[2] and inside[3] < out[3], (out, inside))
        if words:
            a, b = box(words), inside
            self.assertTrue(b[0] < a[0] and b[1] < a[1] and a[2] < b[2] and a[3] < b[3], (name, a, b))
        if name == "letters":                                       # (pressed, the frame stays too)
            self.assertEqual(of(pressed, WHITE), frame)
            self.assertEqual(len(pressed), len(chosen))
        else:
            self.assertEqual(set(pressed), set(chosen))

    @unittest.skipUnless(LIBDVDNAV, "needs libdvdnav")
    def test_a_dvd(self):
        for name, look in LOOKS.items():
            with self.subTest(name), Dvd(self.built(look, "dvd"), LIBDVDNAV) as d:
                d.wait_menu()
                d.vob = b""
                d.skip_stills = False
                d.run_until(lambda e: e == dvdnav_sim.EV_STILL_FRAME or len(d.unit()) > 4 and d.vob.count(b"\0\0\1\xba") > 200)
                for b in (1, 2, 3):
                    self.looks_right(name, d.lights(b), d.lights(b, 0), d.lights(b, 1))

    @unittest.skipUnless(LIBDVDNAV, "needs libdvdnav")
    def test_normal_visibility_by_button(self):
        for hidden in ({2}, {1, 2, 3}):
            look = dict(LOOKS["both"], buttons=[dict(b, hide_normal=k in hidden) for k, b in enumerate(FRAMES, 1)])
            with self.subTest(hidden), Dvd(self.built(look, "dvd"), LIBDVDNAV) as d:
                d.wait_menu()
                d.vob = b""
                d.skip_stills = False
                d.run_until(lambda e: e == dvdnav_sim.EV_STILL_FRAME or len(d.unit()) > 4 and d.vob.count(b"\0\0\1\xba") > 200)
                for b in (1, 2, 3):
                    self.assertEqual(set(d.lights(b).values()), set() if b in hidden else {WHITE})
                    self.assertEqual(set(d.lights(b, 0).values()), {BLUE, YELLOW})
                    self.assertEqual(set(d.lights(b, 1).values()), {RED})

    @unittest.skipUnless(LIBBLURAY, "needs libbluray")
    def test_a_blu_ray(self):
        class Player(bluray_sim.Player):
            def _overlay(self, h, ov):
                super()._overlay(h, ov)
                o = ov.contents if ov else None
                if o is None or o.plane != bluray_sim.OVERLAY_IG or o.cmd != bluray_sim.OVERLAY_DRAW or not o.img:
                    return
                at, i, dots = 0, 0, {}
                while at < o.w * o.h:
                    e, i = o.img[i], i + 1
                    c = o.palette[e.color]
                    if c.T > 100:
                        y, cr, cb = 1.164 * (c.Y - 16), c.Cr - 128, c.Cb - 128
                        v = like([max(0, min(255, q)) for q in (y + 1.793 * cr, y - .213 * cb - .533 * cr, y + 2.112 * cb)])
                        dots.update({(o.x + n % o.w, o.y + n // o.w): v for n in range(at, at + e.len)})
                    at += e.len
                self.__dict__.setdefault("drawn", {}).setdefault(min((o.x // 300, 2)), []).append(dots)

        for name, look in ((k, LOOKS[k]) for k in ("letters", "thinner")):
            with self.subTest(name), Player(LIBBLURAY, self.built(look, "bluray")) as d:
                d.until(lambda: d.lit is not None)
                d.press("right", reads=20)
                seen = [v for drawn in d.drawn.values() for v in drawn if v]
                on = [v for v in seen if YELLOW in v.values()]
                off = [v for v in seen if set(v.values()) == {WHITE}]
                self.assertTrue(on and off, name)
                pairs = 0
                for v in on:
                    # (the same button not chosen: the picture whose middle is the same)
                    mid = lambda q: [(box(q)[k] + box(q)[k + 2]) // 2 for k in (0, 1)]      # noqa: E731
                    for w in off:
                        if all(abs(a - b) < 3 for a, b in zip(mid(v), mid(w))):
                            self.looks_right(name, w, v, v)
                            pairs += 1
                            break
                self.assertGreater(pairs, 0, name)


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestWhatIsSaid(Overlap):
    def test_a_menu_without_them_is_as_before(self):
        """The new settings left out, or as they would be: the same picture in every state."""
        d = self.disc(FRAMES)
        p = self.read(d)
        p["menus"][0].update(normal_color=WHITE, highlight_color=YELLOW, highlight_width=3)
        same = json.loads(json.dumps(p))
        same["menus"][0].update(normal_width=3, highlight_text_color=None)
        server = self.serve(d)
        for state in ("normal", "highlight", "select"):
            one, two = (server.call("/api/preview", "POST", {"project": q, "menu": "top", "state": state, "button": "play"}) for q in (p, same))
            self.assertEqual((one[0], one[1]["image"]), (200, two[1]["image"]), state)

    def test_from_the_disc_and_from_a_chapter_menu(self):
        """The theme gives them to every menu that has none of its own; `null` is a menu's own word for none."""
        d = self.disc(FRAMES)
        p = self.read(d)
        p["disc"]["theme"] = {"highlight_text_color": BLUE, "normal_width": 1, "highlight_width": 4}
        p["menus"][0]["normal_color"] = WHITE
        server = self.serve(d)

        def picture(q, state):
            code, r = server.call("/api/preview", "POST", {"project": q, "menu": "top", "state": state, "button": "play"})
            self.assertEqual(code, 200, r)
            return r["image"]
        own = json.loads(json.dumps(p))
        own["menus"][0].update(own["disc"].pop("theme"))
        none = json.loads(json.dumps(p))
        none["menus"][0]["highlight_text_color"] = None
        for state in ("normal", "highlight"):
            self.assertEqual(picture(p, state), picture(own, state), state)
        self.assertNotEqual(picture(p, "highlight"), picture(none, "highlight"))
        for key, bad in (("highlight_text_color", "yellow"), ("normal_width", 0), ("normal_width", 577)):
            q = json.loads(json.dumps(p))
            q["menus"][0][key] = bad
            self.write(d, q)
            r = self.cli("validate", d, ok=False)
            self.assertIn(f"menus[0].{key}", r.stdout + r.stderr)


PASTED = {
    "#3060FF": "#3060FF", "3060ff": "#3060FF", "#36f": "#3366FF", "＃３０６０ＦＦ": "#3060FF", "  #3060ff ": "#3060FF",
    "255, 212, 0": "#FFD400", "rgb(255 212 0)": "#FFD400", "R255 G212 B0": "#FFD400", "２５５，２１２，０": "#FFD400",
    "0, 17, 100, 0": "#FFD400", "C0 M17 Y100 K0": "#FFD400", "cmyk(0%, 17%, 100%, 0%)": "#FFD400",
    "#3060FF80": "#3060FF80", "rgba(48, 96, 255, 0.5)": "#3060FF80",
}


class TestOnThePage(Overlap):
    def open(self, page, **look):
        page.wait_for_function("() => S.project?.menus?.length === 1")
        page.evaluate("(look) => { LANG = 'ja'; Object.assign(P().menus[0], look); select('menu', 'top'); renderAll(); }", look)
        page.locator(".stage .thumb-pv img").wait_for()

    def menu(self, page):
        return page.evaluate("S.project.menus[0]")

    def test_the_letters_alone(self):
        """A frame that stays white, letters that turn yellow: a tick and a press, each one step of Undo."""
        with self.page(self.serve(self.disc(FRAMES))) as page:
            self.open(page, normal_color=WHITE, highlight_color=YELLOW)
            panel = page.locator("#inspector")
            panel.get_by_role("checkbox", name="選択中の文字の色").check()
            page.wait_for_function("(c) => S.project.menus[0].highlight_text_color === c", arg=YELLOW)
            panel.get_by_role("button", name="枠の色は変えない").click()
            page.wait_for_function("(c) => S.project.menus[0].highlight_color === c", arg=WHITE)
            self.assertEqual(panel.get_by_role("button", name="枠の色は変えない").count(), 0)
            # the stage shows it as the engine draws it
            look = page.evaluate("""() => { const m = P().menus[0], l = menuLit(m), b = m.buttons[1];
                return [lookIn(m, b, l, true), lookIn(m, b, l, false)].map((x) => [x.frame || null, x.letters || null]); }""")
            self.assertEqual(look, [[WHITE, YELLOW], [WHITE, None]])
            page.evaluate("undo()")
            page.wait_for_function("(c) => S.project.menus[0].highlight_color === c", arg=YELLOW)
            self.assertEqual(self.menu(page)["highlight_text_color"], YELLOW)
            page.evaluate("undo()")
            page.wait_for_function("() => !S.project.menus[0].highlight_text_color")

    def test_the_thickness_by_state(self):
        with self.page(self.serve(self.disc(FRAMES))) as page:
            self.open(page, normal_color=WHITE)
            for label, key, v in (("選択中の枠の太さ（px）", "highlight_width", 5), ("非選択時の枠の太さ（px）", "normal_width", 1)):
                field = page.locator("#inspector .field", has_text=re.compile("^" + re.escape(label))).locator("input[type=number]")
                field.fill(str(v))
                field.press("Tab")
                page.wait_for_function("([k, v]) => S.project.menus[0][k] === v", arg=[key, v])
            self.assertEqual(page.evaluate("(() => { const l = menuLit(P().menus[0]); return [l.wide, l.idle]; })()"), [5, 1])

    def test_pasted(self):
        with self.page(self.serve(self.disc(FRAMES))) as page:
            self.open(page, normal_color=WHITE, highlight_color="#112233")
            text = page.locator("#inspector").get_by_label("選択中の枠の色（番号）", exact=True)
            for words, colour in PASTED.items():
                with self.subTest(words):
                    page.evaluate("() => { P().menus[0].highlight_color = '#112233'; renderInspector(); }")
                    text.click()
                    text.fill(words)
                    self.assertEqual(text.input_value(), words)
                    text.press("Enter")
                    page.wait_for_function("(c) => S.project.menus[0].highlight_color === c", arg=colour)
                    self.assertEqual(text.input_value(), colour)
            text.focus()
            values = page.locator("#project-rgb option").evaluate_all("list => list.map(x => x.value)")
            self.assertIn(WHITE, values)
            self.assertIn(list(PASTED.values())[-1][:7], values)
            # what is no colour changes nothing, and says what to write
            for words in ("きいろ", "300, 0, 0", "0, 17, 101, 0", "#12345"):
                with self.subTest(words):
                    text.fill(words)
                    text.press("Enter")
                    page.locator("#inspector .clr-bad").wait_for()
                    self.assertIn("#FFD400", page.locator("#inspector .clr-bad").inner_text())
                    self.assertEqual(self.menu(page)["highlight_color"], list(PASTED.values())[-1])

    def test_every_colour_has_its_number(self):
        """Wherever a colour is chosen: a menu, a button, a text, a rectangle, the disc's theme and subtitles, a thumbnail's border."""
        texts, shapes = [{"text": "SAMPLE", "x": 80, "y": 80, "outline": "#000000", "shadow": "#000000"}], [{"x": 20, "y": 20, "w": 60, "h": 60, "color": BLUE, "border": {"color": WHITE}}]
        buttons = [{**FRAMES[0], "thumbnail": {**ROW[0]["thumbnail"], "border": {"color": WHITE}}}, *FRAMES[1:]]
        with self.page(self.serve(self.disc(buttons, texts))) as page:
            self.open(page, shapes=shapes)
            for what in ("select('menu', 'top')", "S.element = { kind: 'button', i: 0 }", "S.element = { kind: 'text', i: 0 }", "S.element = { kind: 'shape', i: 0 }", "select('disc')", "select('title', 't1')"):
                with self.subTest(what):
                    page.evaluate("(w) => { select('menu', 'top'); S.element = null; eval(w); renderAll(); }", what)
                    page.wait_for_timeout(100)
                    self.assertEqual(page.evaluate("""() => [...document.querySelectorAll('input[type=color]')].filter((c) => {
                        const x = c.closest('.clr, [data-theme-colour]')?.querySelector('input:not([type=color]):not([type=range])'); return !x || !/^(#[0-9A-F]{6}([0-9A-F]{2})?)?$/i.test(x.value); }).map((c) => c.outerHTML.slice(0, 160))"""), [])
            self.assertGreater(page.evaluate("(() => { select('disc'); renderAll(); return document.querySelectorAll('input[type=color]').length; })()"), 5)


if __name__ == "__main__":
    main()
