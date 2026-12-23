"""The title's picture in the app (DECISIONS §492): the panel, the crop in the Monitor, black bars, the dropper.

Needs ffmpeg and Playwright (Chromium). What the disc gets is tests/test_2_picture.py.
"""

import os
import unittest

from .test_2_picture import CARD, Picture, near

LEVEL = 40                      # (a colour of the card, seen through a JPEG and the screen)


class Pages(Picture):
    def open(self, titles, media=None, **disc):
        d = self.folder()
        os.makedirs(os.path.join(d, "media"))
        for name, make in (media or {"card.mp4": lambda p: self.card(p)}).items():
            make(os.path.join(d, "media", name))
        disc = dict({"first_play": f"title:{titles[0]['id']}"}, **disc)
        self.write(d, self.show(titles, **disc))
        self.dir = d
        return self.serve(d)

    @staticmethod
    def title(page, i=0):
        page.evaluate("(i) => select('title', P().titles[i].id)", i)
        page.wait_for_function("() => document.querySelector('#frame')?.complete && document.querySelector('#frame').naturalWidth > 0 && S.tl?.id === S.sel.id")

    @staticmethod
    def shown(page):
        """Wait until the Monitor's picture is that of the project as it is now."""
        page.wait_for_function("""() => { const i = document.querySelector('#frame'), ti = curTitle();
            return i?.complete && i.naturalWidth > 0 && !i.style.filter && i.getAttribute('src') === monitorUrl(ti, ti.source || clipJoinNow(ti)?.path, S.playhead[ti.id] || 0); }""")

    def seen(self, page, fx, fy):
        """The colour on the screen at a place of the Monitor's frame."""
        return self.spot(page, ".viewer", fx, fy)

    def spot(self, page, where, fx, fy):
        import io                                       # (the screenshot is a PNG; ffmpeg reads it)
        import subprocess
        from oncemore import tools
        r = page.evaluate("(w) => { const r = document.querySelector(w).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; }", where)
        png = page.screenshot(clip={"x": r[0] + r[2] * fx - 3, "y": r[1] + r[3] * fy - 3, "width": 6, "height": 6})
        raw = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", "-", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             input=io.BytesIO(png).getvalue(), capture_output=True, check=True).stdout
        return tuple(sum(raw[k::3]) / (len(raw) // 3) for k in range(3))

    def name(self, colour):
        got = [k for k, v in CARD.items() if near(colour, v, LEVEL)]
        return got[0] if got else colour

    def quarters(self, page):
        return [self.name(self.seen(page, x, y)) for x, y in ((.25, .2), (.75, .2), (.25, .7), (.75, .7))]

    def drag(self, page, where, dx, dy, steps=6):
        """Take what is at the middle of `where` and drag it by a part of the Monitor's frame."""
        b, v = page.locator(where).bounding_box(), page.locator(".viewer").bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + dx * v["width"], y + dy * v["height"], steps=steps)
        page.mouse.up()


class Panel(Pages):
    TWO = [{"id": "t1", "source": "media/card.mp4"}, {"id": "t2", "name": "Second", "source": "media/card.mp4", "transcode": False},
           {"id": "t3", "source": "media/card.mp4", "adjust": {"crop": {"x": 0, "y": 0, "w": .5, "h": .5}}}]

    def test_turn_flip_and_colour(self):
        s = self.open(self.TWO)
        with self.page(s) as page:
            self.title(page)
            page.click("#pic-adjust")
            self.assertTrue(page.evaluate("document.activeElement.dataset.lookRange === 'brightness'"))
            page.click('[data-look-do="fx"]')
            self.shown(page)
            self.assertEqual(self.quarters(page), ["tr", "tl", "br", "bl"])
            # a mirror after a quarter turn is that of what is seen: the picture mirrored again as it lies
            page.click('[data-look-do="fx"]')
            page.click('[data-look-do="right"]')
            page.click('[data-look-do="fx"]')
            self.shown(page)
            across = [self.name(self.seen(page, x, y)) for x, y in ((.45, .2), (.55, .2), (.45, .7), (.55, .7))]
            self.assertEqual(across, ["tl", "bl", "tr", "br"])
            page.click("#look-reset")
            self.assertEqual(page.evaluate("P().titles[0]"), {"id": "t1", "source": "media/card.mp4"})
            self.assertTrue(page.evaluate("document.querySelector('#look-reset').disabled"))
            # a slider: seen while it moves, nothing saved until it is let go, then one change
            undo = page.evaluate("S.undo.length")
            n = page.locator('[data-look-range="brightness"]')
            n.evaluate("(r) => { r.value = 20; r.dispatchEvent(new Event('input', { bubbles: true })); }")
            page.wait_for_function("() => document.querySelector('#frame').style.filter && document.querySelector('#frame').complete")
            live = self.seen(page, .25, .2)
            self.assertIsNone(page.evaluate("P().titles[0].adjust ?? null"))
            n.evaluate("(r) => r.dispatchEvent(new Event('change', { bubbles: true }))")
            self.shown(page)
            exact = self.seen(page, .25, .2)
            self.assertEqual(page.evaluate("[P().titles[0].adjust.brightness, S.undo.length]"), [.2, undo + 1])
            self.assertGreater(exact[1], CARD["tl"][1] + 30)
            self.assertTrue(near(live, exact, 12), (live, exact))
            # the number beside it, and one undo a change
            page.fill('[data-look-num="warmth"]', "50")
            page.locator('[data-look-num="warmth"]').press("Tab")
            self.assertEqual(page.evaluate("P().titles[0].adjust"), {"brightness": .2, "warmth": .5})
            page.evaluate("runCommand('undo')")
            self.assertEqual(page.evaluate("P().titles[0].adjust"), {"brightness": .2})
            self.saved(page)
            self.assertEqual(self.read(self.dir)["titles"][0]["adjust"], {"brightness": .2})

    def test_a_copied_title_asks_once(self):
        s = self.open(self.TWO)
        with self.page(s) as page:
            self.title(page, 1)
            before = page.evaluate("[JSON.stringify(P()), S.undo.length]")
            page.click('[data-look-do="right"]')
            page.click("#pic-leave")
            self.assertEqual(page.evaluate("[JSON.stringify(P()), S.undo.length]"), before)
            page.click('[data-look-do="right"]')
            page.click("#pic-encode")
            self.assertEqual(page.evaluate("P().titles[1]"), {"id": "t2", "name": "Second", "source": "media/card.mp4", "transcode": "auto", "rotate": 90})
            page.click('[data-look-do="right"]')
            self.assertTrue(page.evaluate("document.querySelector('#modal').hidden"))
            self.assertTrue(page.evaluate("document.querySelector('#ti-enc [value=false]').disabled"))       # (not back to a copy while it is changed)
            page.evaluate("runCommand('undo'); runCommand('undo')")
            self.assertEqual(page.evaluate("JSON.stringify(P())"), before[0])

    def test_other_titles(self):
        s = self.open(self.TWO)
        with self.page(s) as page:
            self.title(page)
            page.evaluate("commit((p) => Object.assign(p.titles[0], { adjust: { brightness: .1, crop: { x: 0, y: 0, w: 1, h: .5 } }, rotate: 180 }))")
            page.click("#look-others")
            self.assertTrue(page.evaluate("document.querySelector('#others-use').disabled"))
            page.click("#others-all")
            undo = page.evaluate("S.undo.length")
            page.click("#others-use")
            got = page.evaluate("P().titles.slice(1)")
            self.assertEqual(got, [{"id": "t2", "name": "Second", "source": "media/card.mp4", "transcode": "auto", "adjust": {"brightness": .1}},
                                   {"id": "t3", "source": "media/card.mp4", "adjust": {"brightness": .1, "crop": {"x": 0, "y": 0, "w": .5, "h": .5}}}])
            self.assertEqual(page.evaluate("S.undo.length"), undo + 1)

    def test_a_clip_alone(self):
        s = self.open([{"id": "t1", "flip": "horizontal", "clips": [{"source": "media/card.mp4"}, {"source": "media/card.mp4"}]}])
        with self.page(s) as page:
            self.title(page)
            page.locator(".tl-clip.clip").nth(1).click(button="right")
            page.locator(".popup button").first.click()
            self.assertTrue(page.evaluate("document.querySelector('[name=pic-scope][value=clip]').checked"))
            self.shown(page)
            self.assertEqual(self.quarters(page), ["tr", "tl", "br", "bl"])
            page.click('[data-look-do="fx"]')
            self.assertEqual(page.evaluate("P().titles[0].clips"), [{"source": "media/card.mp4"}, {"source": "media/card.mp4", "flip": "none"}])
            self.shown(page)
            self.assertEqual(self.quarters(page), ["tl", "tr", "bl", "br"])
            page.evaluate("S.titleSeek(0.2)")
            self.shown(page)
            self.assertEqual(self.quarters(page), ["tr", "tl", "br", "bl"])

    def test_playing_looks_like_the_frame(self):
        s = self.open([{"id": "t1", "source": "media/card.webm", "rotate": 180, "adjust": {"crop": {"x": 0, "y": 0, "w": 1, "h": .5}, "saturation": 0}}],
                      {"card.webm": lambda p: self.card(p, seconds=4, args=["-c:v", "libvpx-vp9", "-b:v", "1M", "-an"])})
        with self.page(s) as page:
            self.title(page)
            self.shown(page)
            still = [self.seen(page, x, y) for x, y in ((.25, .5), (.75, .5), (.5, .1))]
            page.click("#play")
            page.wait_for_function("() => { const v = document.querySelector('#player'); return !v.hidden && v.currentTime > 0.3 && v.style.transform; }")
            page.evaluate("document.querySelector('#player').playbackRate = 0.1")
            moving = [self.seen(page, x, y) for x, y in ((.25, .5), (.75, .5), (.5, .1))]
            for a, b in zip(still, moving):
                # (WebKit's grey of a colour is a little off ffmpeg's: green is lighter, red darker)
                self.assertTrue(near(a, b, 16 if page.context.browser.browser_type.name == "chromium" else 24), (still, moving))


class Crop(Pages):
    def film(self, path):
        """A wide film between black bars, with a dark start."""
        self.card(path, 640, 480, seconds=4, vf="drawbox=x=0:y=0:w=640:h=60:color=black:t=fill,drawbox=x=0:y=420:w=640:h=60:color=black:t=fill,"
                                                "drawbox=x=0:y=0:w=640:h=480:color=black:t=fill:enable='lt(t,1)'")

    def test_the_frame(self):
        s = self.open([{"id": "t1", "source": "media/card.mp4", "flip": "horizontal"}])
        with self.page(s) as page:
            self.title(page)
            page.click("#pic-crop")
            self.shown(page)
            before = page.evaluate("JSON.stringify(P())")
            # (nothing to compare with while the whole picture is shown: greyed, and it says why; §536)
            self.assertTrue(page.is_disabled("#look-compare"))
            self.assertIn("End the crop first", page.get_attribute("#look-compare", "title"))
            self.drag(page, '#crop-frame [data-h="se"]', -.5, -.3)
            b = page.evaluate("S.crop.box")
            self.assertAlmostEqual(b["w"], b["h"], 5)                           # (the screen's shape kept)
            self.assertEqual((b["x"], b["y"]), (0, 0))
            self.assertLess(b["w"], .75)
            page.uncheck("#crop-keep")
            self.drag(page, '#crop-frame [data-h="e"]', .5 - b["w"], 0)
            self.drag(page, '#crop-frame [data-h="s"]', 0, .5 - b["h"])
            self.assertEqual(page.evaluate("JSON.stringify(P())"), before)      # (nothing before its button)
            page.keyboard.press("Enter")
            c = page.evaluate("P().titles[0].adjust.crop")
            # (seen upper left; mirrored, the recording's upper right)
            for k, want in (("x", .5), ("y", 0), ("w", .5), ("h", .5)):
                self.assertAlmostEqual(c[k], want, 1)
            self.shown(page)
            self.assertEqual(self.name(self.seen(page, .5, .5)), "tr")
            page.click("#pic-crop")
            self.drag(page, "#crop-frame", .2, .2)
            page.keyboard.press("Escape")
            self.assertEqual(page.evaluate("P().titles[0].adjust.crop"), c)
            self.assertIsNone(page.evaluate("S.crop"))

    def test_black_bars(self):
        s = self.open([{"id": "t1", "source": "media/film.mp4"}, {"id": "t2", "source": "media/card.mp4"}],
                      {"film.mp4": self.film, "card.mp4": lambda p: self.card(p)})
        with self.page(s) as page:
            self.title(page)
            page.click("#pic-crop")
            page.click("#crop-bars")
            page.wait_for_function("() => /top 60, bottom 60/.test(document.querySelector('#crop-say').textContent)")
            self.assertEqual(page.evaluate("P().titles[0].adjust ?? null"), None)
            page.click("#crop-ok")
            self.assertEqual(page.evaluate("P().titles[0].adjust.crop"), {"x": 0, "y": .125, "w": 1, "h": .75})
            self.title(page, 1)
            page.click("#pic-crop")
            page.click("#crop-bars")
            page.wait_for_function("() => /No black bars found/.test(document.querySelector('#crop-say').textContent)")

    def test_a_logo_in_a_bar_is_kept(self):
        s = self.open([{"id": "t1", "source": "media/logo.mp4"}, {"id": "t2", "source": "media/black.mp4"}], {
            "logo.mp4": lambda p: self.card(p, 640, 480, seconds=3, vf="drawbox=x=0:y=0:w=640:h=60:color=black:t=fill,drawbox=x=0:y=420:w=640:h=60:color=black:t=fill,"
                                                                       "drawbox=x=540:y=20:w=80:h=20:color=white:t=fill"),
            "black.mp4": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=black:s=320x240:d=2:r=25", "-pix_fmt", "yuv420p", p)})
        _, r = s.call("/api/black_bars?path=media/logo.mp4")
        self.assertTrue(r["found"])
        self.assertLessEqual(r["crop"]["y"], 20 / 480)
        self.assertAlmostEqual(r["crop"]["y"] + r["crop"]["h"], 420 / 480, 2)
        self.assertEqual(s.call("/api/black_bars?path=media/black.mp4")[1]["found"], False)
        self.assertEqual(s.call("/api/black_bars?path=media/none.mp4")[0], 404)

    def test_the_dropper(self):
        grey = {"tl": (150, 112, 139), "tr": (20, 20, 20), "bl": (255, 255, 255), "br": (90, 90, 90)}
        s = self.open([{"id": "t1", "source": "media/card.mp4"}], {"card.mp4": lambda p: self.card(p, colors=grey)})
        with self.page(s) as page:
            self.title(page)
            page.click("#look-white")
            v = page.locator(".viewer").bounding_box()
            page.mouse.click(v["x"] + v["width"] * .75, v["y"] + v["height"] * .25)
            page.wait_for_function("() => /brighter/.test(document.querySelector('#drop-layer').textContent)")
            self.assertIsNone(page.evaluate("P().titles[0].adjust ?? null"))
            page.mouse.click(v["x"] + v["width"] * .25, v["y"] + v["height"] * .25)
            page.wait_for_function("() => P().titles[0].adjust")
            self.shown(page)
            c = self.seen(page, .25, .25)
            self.assertLess(max(c) - min(c), 9, c)
            self.assertIsNone(page.evaluate("S.drop"))


class WithPython(Pages):
    def test_nothing_of_it_is_drawn(self):
        """With the 1.6 server the page has none of it."""
        s = self.open([{"id": "t1", "source": "media/card.mp4"}])
        with self.page(s) as page:
            self.title(page)
            page.evaluate("S.engine = undefined; renderAll()")
            self.assertEqual(page.evaluate("[document.querySelectorAll('.pic-bar, #look-panel, .play-box').length, menuItems(['adjust_picture', 'crop_picture']).length]"), [0, 0])


if __name__ == "__main__":
    unittest.main()
