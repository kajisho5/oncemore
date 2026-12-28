"""What is laid on a menu at an odd place stands there on the disc as on the stage, and a line of its own goes round a
thumbnail or a rectangle: how thick, in which colour, how large (DECISIONS §579). Needs ffmpeg, and Playwright for the
page's part."""

import os
import subprocess
import unittest

from oncemore import tools

from .engine20 import main
from .test_2_overlap_576 import ROW, Overlap

PLAIN = {"id": "back", "label": "BACK", "x": 60, "y": 420, "size": 20, "action": "title:t1", "highlight": "text"}
PIC = {"x": 300, "y": 100, "w": 200, "h": 112}
PLAY = {"id": "play", "label": "PLAY", "x": 300, "y": 240, "size": 20, "action": "title:t1", "highlight": "text", "thumbnail": PIC}
WHITE = {"color": "#FFFFFF"}


def play(border=None, **k):
    pic = {**PIC, **k}
    return {**PLAY, "thumbnail": {**pic, "border": border} if border else pic}


class Drawn(Overlap):
    def drawn(self, menu, fmt="dvd"):
        """The menu's picture: at(x, y) is the colour there, x and y of the stage's 720 x 480."""
        d = self.disc([PLAIN])
        p = self.read(d)
        p["disc"]["format"] = fmt
        subprocess.run([tools.find("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "color=red:s=100x80:d=1", "-frames:v", "1", d + "/media/red.png"], check=True)
        p["menus"][0].update({"background_color": "#000080", **menu})
        self.write(d, p)
        png = d + "/menu.png"
        self.cli("preview-menu", d, "--menu", "top", "--button", "back", "-o", png)
        w, h = (int(x) for x in subprocess.run([tools.find("ffprobe"), "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", png], capture_output=True, text=True, check=True).stdout.split(","))
        px = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", png, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        self.k = w / 720

        def at(x, y):
            i = (int(y) * w + min(w - 1, int(x))) * 3
            return tuple(px[i:i + 3])
        return at

    def down(self, at, x, y0, y1, on):
        """The rows from y0 to y1 where the colour at column x is `on`."""
        return [y for y in range(y0, y1) if on(at(x * self.k, y))]


def red(c):
    return c[0] > 150 and c[2] < 90


def white(c):
    return min(c) > 170


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestTheDisc(Drawn):
    def test_at_an_odd_place(self):
        """It stood at the even place before: one line up, over what was drawn round it."""
        for y in (100, 101):
            pic, thumb = {"x": 300, "y": y, "w": 100, "h": 80}, play(y=y)
            for what, menu in {"picture": {"images": [{"file": "media/red.png", **pic}]},
                               "picture button": {"buttons": [PLAIN, {"id": "red", "image": "media/red.png", "width": 100, "x": 300, "y": y, "action": "title:t1"}]}}.items():
                with self.subTest(what, y=y):
                    self.assertEqual(self.down(self.drawn(menu), 350, 60, 220, red)[0], y)
            # a thumbnail in front of a rectangle one larger on each side: a line of one on all four
            with self.subTest("thumbnail", y=y):
                at = self.drawn({"shapes": [{"x": 298, "y": y - 1, "w": 204, "h": 114, "color": "#FFFFFF"}], "buttons": [PLAIN, thumb]})
                self.assertEqual([r for r in self.down(at, 303, y - 6, y + 120, white) if not y + 2 < r < y + 110], [y - 1, y + 112])

    def test_as_thick_on_each_side(self):
        for mask in (None, "rounded", "ellipse"):
            for wide in (1, 2, 5):
                for y in (100, 101):
                    with self.subTest(mask=mask, wide=wide, y=y):
                        at = self.drawn({"buttons": [PLAIN, play({**WHITE, "width": wide}, y=y, **({"mask": mask} if mask else {}))]})
                        rows = self.down(at, 400, y - 12, y + 130, white)
                        over = {None: 0}.get(mask, 1)              # (a round line reaches one in over the picture)
                        self.assertEqual([r for r in rows if r < y + 20], list(range(y - wide, y + over)))
                        self.assertEqual([r for r in rows if r > y + 90], list(range(y + 112 - over, y + 112 + wide)))
                        # the sides too, on a picture 854 wide
                        x0, x1 = 300 * self.k, 500 * self.k
                        left = [x for x in range(int(x0) - 14, int(x0) + 14) if white(at(x, y + 56))]
                        right = [x for x in range(int(x1) - 14, int(x1) + 14) if white(at(x, y + 56))]
                        self.assertLessEqual(abs(len(left) - wide - over), 1, left)
                        self.assertLessEqual(abs(len(right) - wide - over), 1, right)

    def test_its_own_size(self):
        at = self.drawn({"buttons": [PLAIN, play({**WHITE, "width": 3, "gap_x": 10, "gap_y": 6})]})
        rows = self.down(at, 400, 60, 260, white)
        self.assertEqual([r for r in rows if r < 110 or r > 205], [91, 92, 93, 218, 219, 220])
        # smaller than the picture: over it
        at = self.drawn({"buttons": [PLAIN, play({**WHITE, "width": 3, "gap_x": -10, "gap_y": -6})]})
        self.assertEqual(self.down(at, 303, 60, 230, white), [])
        self.assertEqual([r for r in self.down(at, 400, 60, 260, white) if r < 112], [103, 104, 105])

    def test_a_rectangle_that_is_a_line(self):
        box = {"x": 100, "y": 101, "w": 200, "h": 100}
        at = self.drawn({"shapes": [{**box, "filled": False, "border": {**WHITE, "width": 3}}]})
        self.assertEqual(self.down(at, 200, 60, 260, white), [101, 102, 103, 198, 199, 200])
        self.assertLess(at(200 * self.k, 150)[0], 40)                       # (the menu is seen through it)
        at = self.drawn({"shapes": [{**box, "color": "#FF0000", "border": {**WHITE, "width": 3}}]})
        self.assertEqual((self.down(at, 200, 60, 260, white), len(self.down(at, 200, 60, 260, red))), ([101, 102, 103, 198, 199, 200], 94))

    def test_no_part_of_the_button(self):
        """However large the line is, the buttons' areas stay as they are and nothing overlaps for it."""
        areas = []
        for border in (None, {**WHITE, "width": 20, "gap_x": 40, "gap_y": 60}):
            for fmt in ("dvd", "bluray"):
                row = [{**ROW[0], "highlight": "text_frame", "thumbnail": {**ROW[0]["thumbnail"], **({"border": border} if border else {})}}, *ROW[1:]]
                d = self.disc(row)
                p = self.read(d)
                p["disc"]["format"] = fmt
                self.write(d, p)
                self.cli("validate", d)
                code, r = self.serve(d).call("/api/routing", "POST", {"project": p, "menu": "top"})
                self.assertEqual(code, 200, r)
                areas.append([b["rect"] for b in r["buttons"]])
        self.assertEqual(areas[:2], areas[2:])


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestOnThePage(Drawn):
    def open(self, page, n=2):
        page.wait_for_function("() => S.project?.menus?.length === 1")
        page.evaluate("() => { LANG = 'ja'; S.snap = false; S.snapGuides = false; select('menu', 'top'); renderAll(); }")
        page.wait_for_function(f"() => document.querySelectorAll('.stage .el.button').length === {n}")

    def thumb(self, page, i=1):
        return page.evaluate("(i) => S.project.menus[0].buttons[i].thumbnail", i)

    def line(self, page, sel=".stage .thumb-line"):
        """Its outer edge on the stage, in the menu's units."""
        return page.evaluate("""(sel) => { const s = document.querySelector('#stage').getBoundingClientRect(), r = document.querySelector(sel).getBoundingClientRect(), k = 480 / s.height, kx = 720 / s.width;
          return [(r.left - s.left) * kx, (r.top - s.top) * k, (r.right - s.left) * kx, (r.bottom - s.top) * k]; }""", sel)

    def near(self, got, want):
        for a, b in zip(got, want):
            self.assertAlmostEqual(a, b, delta=0.6, msg=f"{got} {want}")

    def test_round_a_thumbnail(self):
        d = self.disc([PLAIN, PLAY])
        with self.page(self.serve(d), "ja-JP") as page:
            self.open(page)
            self.assertEqual(page.locator(".stage .thumb-line").count(), 0)
            pic = page.locator(".stage .thumb-pv[data-thumb='1']")
            # the words pressed: what is set for them first; the picture: what is set for it
            page.locator(".stage .el.button[data-i='1']").click()
            self.assertGreater(page.locator("#th-line").bounding_box()["y"], page.locator("#label-body").bounding_box()["y"])
            pic.click()
            page.wait_for_function("() => document.querySelector('#th-line').getBoundingClientRect().top < document.querySelector('#label-body').getBoundingClientRect().top")
            page.locator("#inspector").get_by_label("枠線", exact=True).check()
            page.locator(".stage .thumb-line").wait_for()
            self.assertEqual(self.thumb(page), {**PIC, "border": {"color": "#FFFFFF"}})
            side = 2 * 480 / 540 * 720 / 480 / (16 / 9) * (9 / 8)        # (2 of the height, in the width's units)
            self.near(self.line(page), [300 - side, 98, 500 + side, 214])
            # thicker, larger, in another colour
            for name, v in (("太さ", "4"), ("枠の幅", "220"), ("枠の高さ", "124")):
                f = page.locator("#inspector").get_by_label(name, exact=True)
                f.fill(v)
                f.press("Tab")
            page.wait_for_function("() => S.project.menus[0].buttons[1].thumbnail.border.gap_y === 6")
            # Tab commits first, then redraws after the key event (§511).
            # Change the colour on the redrawn panel and measure that stage.
            page.wait_for_function("() => document.querySelector('#th-line-y')?.defaultValue === '124'")
            page.evaluate("() => { const c = document.querySelector('#th-line-c'); c.value = '#ffd400'; c.dispatchEvent(new Event('change')); }")
            self.assertEqual(self.thumb(page), {**PIC, "border": {"color": "#FFD400", "width": 4, "gap_x": 10, "gap_y": 6}})
            self.near(self.line(page), [290 - 2 * side, 90, 510 + 2 * side, 222])
            # it goes with the picture, and keeps off it as far when the picture is made larger
            page.evaluate("() => commit((p) => Object.assign(p.menus[0].buttons[1].thumbnail, { x: 280, w: 240 }))")
            page.wait_for_function("() => document.querySelector('.stage .thumb-pv').style.width && S.project.menus[0].buttons[1].thumbnail.w === 240")
            self.near(self.line(page), [270 - 2 * side, 90, 530 + 2 * side, 222])
            page.get_by_role("button", name="画像の大きさに合わせる").click()
            page.wait_for_function("() => S.project.menus[0].buttons[1].thumbnail.border.gap_x === undefined")
            self.assertEqual(self.thumb(page)["border"], {"color": "#FFD400", "width": 4})
            # no part of a highlight, and nothing overlaps
            self.assertEqual(page.locator(".stage .overlap, .stage .thumb-pv.lit").count(), 0)
            self.saved(page)
            self.cli("validate", d)
            page.locator("#inspector").get_by_label("枠線", exact=True).uncheck()
            page.wait_for_function("() => !S.project.menus[0].buttons[1].thumbnail.border")
            self.assertEqual(page.locator(".stage .thumb-line").count(), 0)

    def test_several_at_once(self):
        two = [{**PLAY, "id": f"c{i}", "label": f"C{i}", "x": x, "thumbnail": {**PIC, "x": x, "w": 150, "h": 84}} for i, x in ((1, 60), (2, 260), (3, 460))]
        with self.page(self.serve(self.disc(two)), "ja-JP") as page:
            self.open(page, 3)
            for i in range(3):
                page.locator(f".stage .thumb-pv[data-thumb='{i}']").click(modifiers=["Shift"] if i else [])
            page.locator("#ms-line").check()
            page.wait_for_function("() => document.querySelectorAll('.stage .thumb-line').length === 3")
            f = page.locator("#ms-line-w")
            f.fill("3")
            f.press("Tab")
            page.wait_for_function("() => S.project.menus[0].buttons.every((b) => b.thumbnail.border?.width === 3)")
            page.evaluate("() => { undo(); undo(); }")
            page.wait_for_function("() => !S.project.menus[0].buttons.some((b) => b.thumbnail.border)")

    def test_a_rectangle(self):
        d = self.disc([PLAIN])
        p = self.read(d)
        box = {"x": 100, "y": 101, "w": 200, "h": 100, "color": "#FFFFFF"}
        p["menus"][0]["shapes"] = [box]
        self.write(d, p)
        with self.page(self.serve(d), "ja-JP") as page:
            self.open(page, 1)
            page.locator(".stage .el.shape").click()
            shape = lambda: page.evaluate("S.project.menus[0].shapes[0]")   # noqa: E731
            look = lambda: page.evaluate("(({ backgroundColor: b, borderTopWidth: w }) => [b, parseFloat(w) > 0])(getComputedStyle(document.querySelector('.stage .el.shape')))")   # noqa: E731
            self.assertEqual(look(), ["rgb(255, 255, 255)", False])
            # its fill off: a line in the same colour, in its place
            page.locator("#inspector").get_by_label("塗り", exact=True).uncheck()
            page.wait_for_function("() => S.project.menus[0].shapes[0].filled === false")
            self.assertEqual(shape(), {**box, "filled": False, "border": {"color": "#FFFFFF"}})
            self.assertEqual(look(), ["rgba(0, 0, 0, 0)", True])
            f = page.locator("#inspector").get_by_label("太さ", exact=True)
            f.fill("5")
            f.press("Tab")
            page.wait_for_function("() => S.project.menus[0].shapes[0].border.width === 5")
            self.saved(page)
            self.cli("validate", d)
            # never without both: the line off, and it is filled again
            page.locator("#inspector").get_by_label("枠線", exact=True).uncheck()
            page.wait_for_function("() => !S.project.menus[0].shapes[0].border")
            self.assertEqual(shape(), box)


if __name__ == "__main__":
    main()
