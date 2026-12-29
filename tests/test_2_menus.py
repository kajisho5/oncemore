"""Menus made from the footage: what the engine draws and says (DECISIONS §494)."""

import os
import shutil
import sys
import unittest

from oncemore import tools

from .pagekeys import mod
from .engine20 import Case


def font_file(name):
    """DejaVu's, or on a Mac, which has none of them, the like of it that every Mac has."""
    path = f"/usr/share/fonts/truetype/dejavu/{name}.ttf"
    mac = {"DejaVuSans": "Arial", "DejaVuSerif-Bold": "Times New Roman Bold", "DejaVuSansMono": "Courier New"}
    return path if os.path.isfile(path) else f"/System/Library/Fonts/Supplemental/{mac[name]}.ttf"


FONT = font_file("DejaVuSans")


class Drawn(Case):
    """The help of the tests that look at the picture a menu is."""

    def project(self, menu, disc=None, **more):
        d = self.folder()
        self.media(d)
        self.write(d, {"version": 1, "disc": {"label": "T", "standard": "NTSC", "aspect": "16:9", "font": FONT, **(disc or {})},
                       "titles": [{"id": "t1", "name": "Film", "source": "media/a.mp4", "chapters": [0]}],
                       "menus": [{"id": "top", "buttons": [{"id": "b", "label": "Play", "x": 100, "y": 440, "size": 20, "action": "title:t1"}], **menu}],
                       **more})
        return d

    def media(self, d):
        self.video(os.path.join(d, "media", "a.mp4"))
        self.ffmpeg("-f", "lavfi", "-i", "color=white:size=854x480", "-frames:v", "1", os.path.join(d, "media", "white.png"))
        # (left half black, right half white: a blur makes the middle grey)
        self.ffmpeg("-f", "lavfi", "-i", "color=black:size=854x480,drawbox=x=427:y=0:w=427:h=480:color=white:t=fill", "-frames:v", "1",
                    os.path.join(d, "media", "half.png"))

    def picture(self, d, menu="top", *args):
        """(pixel(x, y), width, height) of the menu as the disc has it: x and y on the 720-wide grid."""
        out = os.path.join(d, "out.png")
        self.cli("preview-menu", d, "--menu", menu, "-o", out, *args)
        i = self.probe(out)["streams"][0]
        w, h = i["width"], i["height"]
        raw = self.ffmpeg("-i", out, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1")

        def pixel(x, y):
            k = (min(h - 1, round(y * h / 480)) * w + min(w - 1, round(x * w / 720))) * 3
            return tuple(raw[k:k + 3])
        return pixel, w, h

    def near(self, got, want, by=6):
        self.assertTrue(all(abs(a - b) <= by for a, b in zip(got, want)), f"{got} is not {want}")


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class Fades(Drawn):
    def test_a_shape_fades_to_one_side(self):
        for to, whole, half, gone in (("right", (20, 240), (360, 240), (715, 240)), ("left", (700, 240), (360, 240), (4, 240)),
                                      ("up", (360, 470), (360, 240), (360, 3)), ("down", (360, 8), (360, 240), (360, 476))):
            d = self.project({"background_color": "#FFFFFF", "shapes": [{"x": 0, "y": 0, "w": 720, "h": 480, "color": "#0000FF", "fade": {"to": to}}]})
            px, _, _ = self.picture(d)
            self.near(px(*whole), (0, 0, 255), 12)
            self.near(px(*half), (128, 128, 255), 12)
            self.near(px(*gone), (255, 255, 255), 6)

    def test_hold_keeps_a_part_whole(self):
        d = self.project({"background_color": "#FFFFFF", "shapes": [{"x": 0, "y": 0, "w": 720, "h": 480, "color": "#000000", "fade": {"to": "right", "hold": 0.6}}]})
        px, _, _ = self.picture(d)
        self.near(px(420, 200), (0, 0, 0))
        self.near(px(715, 200), (255, 255, 255))

    def test_the_order_of_shapes_stays(self):
        """A plain shape over a faded one covers it, and one under it does not."""
        box = {"x": 100, "y": 100, "w": 200, "h": 100, "color": "#FF0000"}
        veil = {"x": 0, "y": 0, "w": 720, "h": 480, "color": "#000000", "fade": {"to": "right", "hold": 0.9}}
        for shapes, want in (([veil, box], (255, 0, 0)), ([box, veil], (0, 0, 0))):
            px, _, _ = self.picture(self.project({"background_color": "#FFFFFF", "shapes": shapes}))
            self.near(px(200, 150), want, 10)

    def test_a_blur_is_as_wide_on_a_bluray(self):
        """The grey between black and white is the same part of the picture on both discs."""
        d = self.project({"background": "media/half.png", "background_adjust": {"blur": 24}, "duration": 1}, {"format": "bluray"})
        dvd = self.picture(d)[0]
        self.near(dvd(360, 200), (128,) * 3, 12)
        self.near(dvd(100, 200), (0,) * 3)
        self.cli("build", d, "-o", os.path.join(d, "out"))
        streams = os.path.join(d, "out", "BDMV", "STREAM")
        found = []
        for name in sorted(os.listdir(streams)):
            raw = self.ffmpeg("-i", os.path.join(streams, name), "-map", "0:v:0", "-vf", "scale=1920:1080", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1")
            line = raw[450 * 1920:451 * 1920]
            if line and line[267] < 8 and line[1600] > 247:
                found.append(line)
        self.assertEqual(len(found), 1, "the menu's stream")
        at = (320, 335, 350, 370, 385, 400)
        self.near([found[0][round(x * 1920 / 720)] for x in at], [dvd(x, 200)[0] for x in at], 14)
        self.assertTrue(10 < dvd(335, 200)[0] < 110)

    def test_the_edges_of_a_picture_go_out(self):
        pic = {"file": "media/white.png", "x": 200, "y": 100, "w": 400, "h": 200}
        d = self.project({"background_color": "#000000", "images": [{**pic, "adjust": {"fade": {"left": 0.5}}}]})
        px, _, _ = self.picture(d)
        self.near(px(203, 200), (0,) * 3, 8)
        self.near(px(300, 200), (128,) * 3, 14)
        self.near(px(590, 110), (255,) * 3, 6)

    def test_the_edges_of_a_background_go_out_into_its_colour(self):
        d = self.project({"background_color": "#0000FF", "background": "media/white.png", "background_adjust": {"fade": {"right": 0.4, "down": 0.2}}})
        px, _, _ = self.picture(d)
        self.near(px(100, 100), (255,) * 3)
        self.near(px(717, 100), (0, 0, 255), 12)
        self.near(px(100, 478), (0, 0, 255), 12)

    def test_a_moving_menu_has_them_too(self):
        """The menu's own video on the disc: the veil is in its first and its last picture."""
        d = self.project({"background_video": "media/a.mp4", "duration": 1, "background_adjust": {"fade": {"right": 0.1}},
                          "shapes": [{"x": 0, "y": 0, "w": 400, "h": 480, "color": "#0000FF", "fade": {"to": "right", "hold": 0.8}}]})
        self.cli("build", d, "-o", os.path.join(d, "out"))
        vob = os.path.join(d, "out", "VIDEO_TS", "VTS_01_0.VOB")
        if not os.path.isfile(vob):
            vob = os.path.join(d, "out", "VIDEO_TS", "VIDEO_TS.VOB")
        for sel in ("eq(n,0)", "eq(n,20)"):
            raw = self.ffmpeg("-i", vob, "-map", "0:v:0", "-vf", f"select='{sel}',scale=72:48", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1")
            k = (20 * 72 + 12) * 3
            self.near(raw[k:k + 3], (0, 0, 255), 24)

    def test_one_page_has_its_own(self):
        """page_looks[].background_adjust: one page's picture is blurred, the other's is not."""
        d = self.project({"background": "media/half.png", "pages": 2, "page_looks": [None, {"background_adjust": {"blur": 40}}]})
        self.near(self.picture(d)[0](345, 200), (0,) * 3)
        self.assertGreater(self.picture(d, "top~2")[0](345, 200)[0], 40)


class ChapterMenus(Drawn):
    CM = {"font": "media/fonts/two.ttf", "heading_font": "media/fonts/one.ttf", "background": "media/half.png", "background_adjust": {"blur": 30}}

    def made(self, spec, **more):
        d = self.project({}, {"chapter_menu": spec})
        os.makedirs(os.path.join(d, "media", "fonts"))
        for name, src in (("one", "DejaVuSerif-Bold"), ("two", "DejaVuSansMono")):
            with open(font_file(src), "rb") as f, open(os.path.join(d, "media", "fonts", name + ".ttf"), "wb") as g:
                g.write(f.read())
        p = self.read(d)
        p["titles"][0].update({"chapters": [0, 0.5, 1], "auto_chapter_menu": True}, **more)
        self.write(d, p)
        return d

    def test_its_fonts_and_its_blur(self):
        plain = self.picture(self.made({"background": "media/half.png"}), "chapters_t1")[0]
        d = self.made(self.CM)
        px = self.picture(d, "chapters_t1")[0]
        row = [px(x, y) for y in range(40, 70) for x in range(60, 200)]
        self.assertNotEqual(row, [plain(x, y) for y in range(40, 70) for x in range(60, 200)], "the heading is in the same font")
        self.near(plain(345, 25), (0,) * 3)
        self.assertGreater(px(345, 25)[0], 40)

    def test_made_ordinary_menus_they_stay_as_they_were(self):
        d = self.made(self.CM)
        was = self.picture(d, "chapters_t1")[0]
        self.cli("convert-chapter-menu", d, "--title", "t1")
        m = next(x for x in self.read(d)["menus"] if x["id"] == "chapters_t1")
        self.assertEqual(m["background_adjust"], {"blur": 30})
        self.assertEqual(m["texts"][0]["font"], "media/fonts/one.ttf")
        self.assertEqual({b["font"] for b in m["buttons"]}, {"media/fonts/two.ttf"})
        now = self.picture(d, "chapters_t1")[0]
        self.assertEqual([was(x, y) for y in range(0, 480, 4) for x in range(0, 720, 4)], [now(x, y) for y in range(0, 480, 4) for x in range(0, 720, 4)])


class OldEngine(Case):
    def test_python_refuses_each_new_key(self):
        look = {"blur": 3}
        b = {"id": "b", "label": "x", "x": 9, "y": 9, "action": "title:t1"}
        for where, menu, disc in (
                ("menus[0].shapes[0].fade", {"shapes": [{"x": 0, "y": 0, "w": 9, "h": 9, "fade": {"to": "up"}}]}, {}),
                ("menus[0].shapes[0].role", {"shapes": [{"x": 0, "y": 0, "w": 9, "h": 9, "role": "veil"}]}, {}),
                ("menus[0].background_adjust.blur", {"background_adjust": look}, {}),
                ("menus[0].background_adjust.fade", {"background_adjust": {"fade": {"up": 1}}}, {}),
                ("menus[0].page_looks[0].background_adjust", {"page_looks": [{"background_adjust": look}]}, {}),
                ("menus[0].design", {"design": {"id": "programme"}}, {}),
                ("menus[0].texts[0].role", {"texts": [{"text": "a", "x": 9, "y": 9, "role": "heading"}]}, {}),
                ("menus[0].buttons[0].role", {"buttons": [{**b, "role": "item"}]}, {}),
                ("disc.chapter_menu.font", {}, {"font": "a.ttf"}),
                ("disc.chapter_menu.heading_font", {}, {"heading_font": "a.ttf"}),
                ("disc.chapter_menu.background_adjust", {}, {"background_adjust": look})):
            self.python_refuses({"version": 1, "disc": {"label": "T", "standard": "NTSC", "aspect": "16:9", **({"chapter_menu": disc} if disc else {})},
                                 "titles": [{"id": "t1", "source": "a.mp4"}], "menus": [{"id": "m", "buttons": [b], **menu}]}, where)


class Stage(Drawn):
    """The stage of the app shows what the disc draws, and what is new on it can be taken hold of."""
    FONTS = ("DejaVuSans", "DejaVuSerif-Bold", "DejaVuSansMono")

    def opened(self, menu, disc=None):
        d = self.project(menu, disc)
        os.makedirs(os.path.join(d, "media", "fonts"))
        for f in self.FONTS:
            shutil.copyfile(font_file(f), os.path.join(d, "media", "fonts", f + ".ttf"))
        return d, self.serve(d)

    def stage(self, pg):
        pg.locator(".nav-item[data-view=menu][data-id=top]").first.click()
        pg.locator("#stage").wait_for()
        # (the menu is drawn again when the list of designs comes, and for each font)
        pg.evaluate("async () => { await designsInfo().catch(() => {}); await Promise.all(fontWaits.values()); }")
        # (how far apart a font's lines are is asked of the engine, and the menu is drawn again on the answer)
        pg.wait_for_function("() => [...pitchAsked].every((k) => fontFaceCache.get(k)?.line)")
        pg.evaluate("() => new Promise((done) => setTimeout(done))")
        pg.wait_for_function("() => document.fonts.status === 'loaded' && [...document.querySelectorAll('#stage img')].every((i) => i.complete)")

    def test_the_words_stand_where_the_disc_draws_them(self):
        words = ["Play the film", "Ace\nxylo jump", "caneron", "TOP"]
        fonts = [f"media/fonts/{f}.ttf" for f in self.FONTS]
        at = [(60, 60), (380, 60), (60, 230), (380, 230)]
        d, server = self.opened({"background_color": "#000000", "buttons": [{"id": "b", "label": "x", "x": 20, "y": 450, "size": 12, "action": "title:t1"}], "texts": [
            {"text": w, "x": x, "y": y, "size": 60 if i % 2 else 34, "font": fonts[i % 3], "color": "#FFFFFF"} for i, (w, (x, y)) in enumerate(zip(words, at))]})
        disc = self.picture(d)[0]
        with self.page(server) as pg:
            self.stage(pg)
            # Keep guides hidden if a late response replaces the stage during capture.
            pg.evaluate("document.styleSheets[0].insertRule('.stage .safe, .stage .uline { display: none !important; }')")
            shot = os.path.join(d, "stage.png")
            # Its bounds stay the same even when its DOM node changes.
            clip = pg.evaluate("""() => {
                const {x, y, width, height} = document.querySelector('#stage').getBoundingClientRect();
                return {x, y, width, height};
            }""")
            pg.screenshot(path=shot, clip=clip)
            w = self.probe(shot)["streams"][0]
            raw = self.ffmpeg("-i", shot, "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1")
            page = lambda x, y: raw[min(w["height"] - 1, round(y * w["height"] / 480)) * w["width"] + min(w["width"] - 1, round(x * w["width"] / 720))]
            for i, (x, y) in enumerate(at):
                rows = lambda px: [r for r in range(y - 20, min(480, y + 150)) if max(px(c, r) for c in range(x, min(720, x + 300))) > 110]
                a, b = rows(lambda c, r: disc(c, r)[0]), rows(page)
                # (a pixel of this stage is 1.35 of the disc's, and WebKit puts a font's ascent on whole ones)
                self.assertLessEqual(abs(a[0] - b[0]), 2 if sys.platform == "darwin" else 1, f"{words[i]!r}: the top is at {b[0]} on the page, at {a[0]} on the disc")
                self.assertLessEqual(abs(a[-1] - b[-1]), 2, f"{words[i]!r}: the last row is at {b[-1]} on the page, at {a[-1]} on the disc")
                self.assertAlmostEqual(a[0], y, delta=1)

    def test_the_line_under_the_chosen_button_is_where_the_disc_has_it(self):
        words = {"b": "Play all", "c": "Chapters"}         # (a letter that goes below the line, and none)
        for first in words:
            d, server = self.opened({"background_color": "#500F14", "text_color": "#FFFFFF", "highlight_color": "#FFD27A", "highlight_style": "underline", "highlight_width": 1, "default_button": first,
                                     "buttons": [{"id": i, "label": w, "x": x, "y": 200, "size": 30, "letter_spacing": 2, "font": "media/fonts/DejaVuSerif-Bold.ttf", "action": "title:t1"}
                                                 for (i, w), x in zip(words.items(), (90, 400))]})
            disc = self.picture(d, "top", "--button", first)[0]
            with self.page(server, size=(2400, 1100)) as pg:         # (all of the stage is in its frame)
                self.stage(pg)
                # (half as large again as a line of the disc: a pixel of the page is less than one)
                pg.evaluate("document.styleSheets[0].insertRule('.stage .safe, .stage .uline { display: none !important; }'); S.menuZoom = 1.5; renderMain()")
                self.assertEqual(pg.evaluate("document.querySelector('#stage').clientWidth"), 1281)
                shot = os.path.join(d, "stage.png")
                # (by its place: a late answer draws the stage anew, the same)
                pg.screenshot(path=shot, clip=pg.evaluate("(() => { const b = document.querySelector('#stage').getBoundingClientRect(); return { x: b.x, y: b.y, width: b.width, height: b.height }; })()"))
                w = self.probe(shot)["streams"][0]
                raw = self.ffmpeg("-i", shot, "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1")

                def page(x, y):
                    k = (y * w["width"] + min(w["width"] - 1, round(x * w["width"] / 720))) * 3
                    return tuple(raw[k:k + 3])
                gold = lambda c: abs(c[0] - 255) < 40 and abs(c[1] - 210) < 40 and abs(c[2] - 122) < 40
                x0 = 90 if first == "b" else 400

                # At 1.5x a one-pixel line can sit between two sampled rows.
                # Find it on the original grid before converting to disc coordinates.
                def line(px, scale=1):
                    rows = [r for r in range(round(202 * scale), round(260 * scale)) if sum(gold(px(c, r)) for c in range(x0, x0 + 220)) > 90]
                    across = [c for c in range(x0 - 10, x0 + 260) if rows and gold(px(c, rows[-1]))]
                    return (round(rows[0] / scale), round(rows[-1] / scale), across[0], across[-1]) if across else None
                on_disc, on_page = line(disc), line(page, w["height"] / 480)
                self.assertTrue(on_disc, f"{words[first]}: the line has the button's colour on the disc's picture")
                self.assertTrue(on_page, f"{words[first]}: the line is on the page")
                for a, b in zip(on_disc, on_page):
                    self.assertLessEqual(abs(a - b), 1, f"{words[first]}: {on_disc} on the disc, {on_page} on the page")

    def test_a_shape_fades_by_its_arrow_and_its_grip(self):
        d, server = self.opened({"shapes": [{"x": 100, "y": 100, "w": 400, "h": 200, "color": "#0000FF"}]})
        with self.page(server) as pg:
            self.stage(pg)
            pg.locator("#stage .el.shape").click(position={"x": 30, "y": 30})
            pg.locator("[data-fade=right]").click()
            pg.locator(".fade-grip.v").wait_for()
            box, shape = pg.locator(".fade-grip.v").bounding_box(), pg.locator("#stage .el.shape").bounding_box()
            y = shape["y"] + shape["height"] / 2
            pg.mouse.move(box["x"], y)
            pg.mouse.down()
            pg.mouse.move(box["x"] + shape["width"] / 2, y, steps=4)
            pg.mouse.up()
            self.saved(pg)
            self.assertEqual(self.read(d)["menus"][0]["shapes"][0]["fade"], {"to": "right", "hold": 0.5})
            pg.keyboard.press(mod(pg) + "+z")
            self.saved(pg)
            self.assertEqual(self.read(d)["menus"][0]["shapes"][0]["fade"], {"to": "right"})
            pg.locator("[data-fade='']").click()
            self.saved(pg)
            self.assertNotIn("fade", self.read(d)["menus"][0]["shapes"][0])

    def test_adjusted_picture_and_background_can_be_retried(self):
        d, server = self.opened({"background": "media/half.png", "images": [
            {"file": "media/half.png", "x": 100, "y": 60, "w": 400, "h": 200}]})
        with self.page(server) as pg:
            self.stage(pg)
            for target, control in [("img.bg", "#bg-adjust"), (".el.image img", "#inspector")]:
                if target.startswith("."):
                    pg.click("#stage .el.image")
                picture = pg.locator("#stage " + target)
                original = picture.get_attribute("src")
                pg.route("**/api/adjusted?**", lambda r: r.fulfill(content_type="image/png", body=b"broken")
                         if "b=0.01" in r.request.url and ("w=960" if target == "img.bg" else "w=720") in r.request.url
                         else r.continue_())
                pg.press(control + " [data-adj=brightness]", "ArrowRight")
                again = pg.locator(".picture-retry button")
                again.wait_for()
                self.assertEqual(picture.get_attribute("src"), original)
                self.assertTrue(picture.evaluate("async i => { await i.decode(); return i.naturalWidth > 0; }"))
                pg.unroute("**/api/adjusted?**")
                again.click()
                again.wait_for(state="detached")
                self.assertIn("b=0.01", picture.get_attribute("src"))
                self.assertTrue(picture.evaluate("async i => { await i.decode(); return i.naturalWidth > 0; }"))
            self.saved(pg)
            menu = self.read(d)["menus"][0]
            self.assertEqual(menu["background_adjust"], {"brightness": .01})
            self.assertEqual(menu["images"][0]["adjust"], {"brightness": .01})
            pg.reload()
            self.stage(pg)
            for target in ("img.bg", ".el.image img"):
                picture = pg.locator("#stage " + target)
                self.assertIn("b=0.01", picture.get_attribute("src"))
                self.assertGreater(picture.evaluate("i => i.naturalWidth"), 0)

    def test_a_picture_is_blurred_and_its_edges_go_out(self):
        d, server = self.opened({"images": [{"file": "media/half.png", "x": 100, "y": 60, "w": 400, "h": 200}]})
        with self.page(server) as pg:
            self.stage(pg)
            pg.locator("#stage .el.image").click()
            pg.locator("[data-soft=blur]").fill("12")
            pg.locator("[data-soft=blur]").press("Tab")
            pg.locator("[data-soft=left]").focus()
            for _ in range(3):
                pg.keyboard.press("ArrowRight")
            pg.wait_for_function("() => document.querySelector('#stage .el.image').style.maskImage.includes('gradient')")
            self.saved(pg)
            a = self.read(d)["menus"][0]["images"][0]["adjust"]
            self.assertEqual(a["blur"], 12)
            self.assertGreater(a["fade"]["left"], 0)
            self.assertIn("bl=", pg.locator("#stage .el.image img").get_attribute("src"))

    def test_a_chapter_menu_is_dressed_for_all_pages_and_for_one(self):
        d, server = self.opened({}, {"chapter_menu": {"chapters_per_page": 2}})
        p = self.read(d)
        p["titles"][0].update({"chapters": [0, 0.4, 0.8, 1.2], "auto_chapter_menu": {"background": "media/half.png"}})
        self.write(d, p)
        with self.page(server) as pg:
            pg.reload()
            pg.locator(".nav-item[data-view=menu][data-id=chapters_t1]").first.click()
            pg.locator("#cm-font").select_option("media/fonts/DejaVuSansMono.ttf")
            pg.locator("#cm-hfont").select_option("media/fonts/DejaVuSerif-Bold.ttf")
            pg.locator(".cm-adjust summary").click()
            pg.locator(".cm-adjust [data-soft=blur]").fill("9")
            pg.locator(".cm-adjust [data-soft=blur]").press("Tab")
            pg.wait_for_function("() => P().titles[0].auto_chapter_menu.background_adjust")
            pg.locator("[name=cm-scope][value=page]").check()
            pg.locator(".cm-adjust [data-soft=blur]").fill("0")
            pg.locator(".cm-adjust [data-soft=blur]").press("Tab")
            self.saved(pg)
            self.assertEqual(self.read(d)["titles"][0]["auto_chapter_menu"], {"background": "media/half.png", "font": "media/fonts/DejaVuSansMono.ttf",
                             "heading_font": "media/fonts/DejaVuSerif-Bold.ttf", "background_adjust": {"blur": 9}, "pages": [{"background_adjust": {}}]})
        self.near(self.picture(d, "chapters_t1")[0](350, 20), (0,) * 3)
        self.assertGreater(self.picture(d, "chapters_t1_2")[0](350, 20)[0], 15)     # (blurred, so not black; 19 with ffmpeg 9)


if __name__ == "__main__":
    unittest.main()
