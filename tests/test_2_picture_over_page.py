"""Text and pictures over a title in the app (DECISIONS §492): added, moved, typed, timed, and seen as the disc has them.

Needs ffmpeg, a font and Playwright (Chromium). What the disc gets is tests/test_2_picture_over.py.
"""

from .pagekeys import mod
from .test_2_picture_page import Pages

BLUE = [{"id": "t1", "name": "Show", "source": "media/blue.mp4"}, {"id": "t2", "name": "Other", "source": "media/blue.mp4", "transcode": False}]
BOX = {"file": "media/red.png", "x": 100, "y": 100, "w": 100, "h": 60, "start": 1, "end": 3}


class Over(Pages):
    def begin(self, **over):
        titles = [dict(BLUE[0], **({"overlays": [dict(BOX, **over)]} if over is not None else {})), BLUE[1]]
        return self.open(titles, {"blue.mp4": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=720x480:d=4:r=25", "-pix_fmt", "yuv420p", p),
                                  "red.png": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=red:s=100x60", "-frames:v", "1", p)})

    @staticmethod
    def at(page, time, n=1):
        """The Monitor at a time, its `n` pictures over it drawn."""
        page.evaluate("(x) => S.titleSeek(x)", time)
        page.wait_for_function("(n) => { const i = [...document.querySelectorAll('#ov-layer .ov-box img')]; return i.length === n && i.every((x) => x.complete && x.naturalWidth > 0); }", arg=n)

    def test_added_typed_moved_and_undone(self):
        s = self.open([BLUE[0]], {"blue.mp4": lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=720x480:d=4:r=25", "-pix_fmt", "yuv420p", p)})
        with self.page(s) as page:
            self.title(page)
            page.click('#pic-bar [data-ov-add="text"]')
            page.wait_for_selector(".ov-type")
            page.keyboard.type("SUMMER")
            page.keyboard.press(mod(page) + "+Enter")
            page.wait_for_function("() => P().titles[0].overlays?.[0].text === 'SUMMER'")
            o = page.evaluate("P().titles[0].overlays[0]")
            self.assertEqual((o["start"], o["end"], o["fade_in"]), (0, 4, .5))
            self.at(page, 2)
            self.drag(page, '.ov-box[data-ov="0"]', .1, -.2)
            page.wait_for_function("(y) => P().titles[0].overlays[0].y < y - 80", arg=o["y"])
            moved = page.evaluate("P().titles[0].overlays[0]")
            self.assertAlmostEqual(moved["x"], o["x"] + 72, delta=8)
            page.keyboard.press("ArrowRight")
            page.wait_for_function("(x) => P().titles[0].overlays[0].x === x + 1", arg=moved["x"])
            page.keyboard.press(mod(page) + "+d")
            page.wait_for_function("() => P().titles[0].overlays.length === 2 && S.piece.i === 1")
            page.keyboard.press("Backspace")
            page.wait_for_function("() => P().titles[0].overlays.length === 1")
            for _ in range(5):                          # (each was one step: deleted, copied, nudged, moved, typed)
                page.keyboard.press(mod(page) + "+z")
            page.wait_for_function("(t) => P().titles[0].overlays?.[0].text === t", arg=o["text"] and page.evaluate("t('ov_new_text')"))

    def test_seen_where_and_when_the_disc_has_it(self):
        s = self.begin()
        with self.page(s) as page:
            self.title(page)
            self.at(page, 2)
            c = self.seen(page, 150 / 720, 130 / 480)
            self.assertGreater(c[0], 180, c)
            self.assertLess(c[2], 80, c)
            self.assertGreater(self.seen(page, 230 / 720, 130 / 480)[2], 180)
            page.evaluate("S.titleSeek(3.5)")
            page.wait_for_function("() => !document.querySelector('#ov-layer .ov-box')")
            self.assertGreater(self.seen(page, 150 / 720, 130 / 480)[2], 180)
            # the simulator shows it over its still too
            page.evaluate("select('sim')")
            page.wait_for_selector("#sim-screen img.base")

    def test_the_timeline_moves_and_fades_it(self):
        s = self.begin()
        with self.page(s) as page:
            self.title(page)
            b = page.locator(".tl-over").bounding_box()
            self.assertAlmostEqual(b["width"] / page.evaluate("S.tl.pps"), 2, 1)
            step = b["width"] / 4                       # (half a second)
            page.mouse.move(b["x"] + b["width"] / 2, b["y"] + 15)
            page.mouse.down()
            page.keyboard.down("Control")
            page.mouse.move(b["x"] + b["width"] / 2 + step, b["y"] + 15, steps=4)
            page.mouse.up()
            page.keyboard.up("Control")
            page.wait_for_function("() => Math.abs(P().titles[0].overlays[0].start - 1.5) < .05 && Math.abs(P().titles[0].overlays[0].end - 3.5) < .05")
            b = page.locator('.tl-over b[data-e="fade_in"]').bounding_box()
            page.mouse.move(b["x"] + 5, b["y"] + 5)
            page.mouse.down()
            page.mouse.move(b["x"] + 5 + step, b["y"] + 5, steps=4)
            page.mouse.up()
            page.wait_for_function("() => Math.abs(P().titles[0].overlays[0].fade_in - .5) < .11")
            self.assertTrue(page.evaluate("!!document.querySelector('#over-panel') && pieceOver() === P().titles[0].overlays[0]"))

    def test_the_rows_words_choose_the_first(self):
        s = self.begin()
        with self.page(s) as page:
            self.title(page)
            page.click(".lane-over .ov-words")
            page.wait_for_selector("#over-panel")
            self.assertEqual(page.evaluate("[S.piece.title, S.piece.lane, S.piece.i]"), ["t1", "overlays", 0])
            page.click(".lane-title .tl-label b")                  # (another row's: the title's Properties come back)
            page.wait_for_selector('#inspector [data-k="source"]')
            self.assertEqual(page.evaluate("[S.piece, document.querySelectorAll('.tl-over.on').length]"), [None, 0])
            page.evaluate("gotoPath('titles[0].overlays[0].x')")   # (a line of the check that is about it)
            page.wait_for_selector("#over-panel")
            page.evaluate("gotoPath('titles[0].adjust.brightness')")
            page.wait_for_selector("#ti-look.flash")
            page.click('.lane-over [data-ov-add="text"]')          # (the button in the row is its own)
            page.wait_for_function("() => P().titles[0].overlays.length === 2")
            page.evaluate("select('title', 't2')")
            self.assertEqual(page.locator(".lane-over").count(), 0)   # (with none of them, the row that adds has their buttons)
            page.click(".lane-add .tl-label")
            self.assertEqual(page.evaluate("[document.activeElement.dataset.ovAdd, (P().titles[1].overlays || []).length]"), ["text", 0])

    def test_the_corner_keeps_the_corner_opposite(self):
        s = self.begin()
        with self.page(s) as page:
            self.title(page)
            self.at(page, 2)
            page.click('.ov-box[data-ov="0"]')
            self.drag(page, '.ov-box [data-h="nw"]', -50 / 720, -30 / 480)
            page.wait_for_function("() => P().titles[0].overlays[0].w > 140")
            o = page.evaluate("P().titles[0].overlays[0]")
            self.assertAlmostEqual(o["x"] + o["w"], 200, delta=2)
            self.assertAlmostEqual(o["y"] + o["h"], 160, delta=2)

    def test_a_copied_title_asks_once_and_others_take_it(self):
        s = self.begin()
        with self.page(s) as page:
            self.title(page)
            self.at(page, 2)
            page.click('.ov-box[data-ov="0"]')
            page.click("#ov-others")
            page.click('[data-other="t2"]')
            page.click("#others-use")
            page.wait_for_function("() => P().titles[1].overlays?.length === 1 && P().titles[1].transcode === 'auto'")
            page.keyboard.press(mod(page) + "+z")
            page.wait_for_function("() => P().titles[1].transcode === false && !P().titles[1].overlays")
            self.title(page, 1)
            page.click('#pic-bar [data-ov-add="text"]')
            page.click("#pic-leave")
            self.assertEqual(page.evaluate("[P().titles[1].overlays ?? null, P().titles[1].transcode]"), [None, False])
            page.click('#pic-bar [data-ov-add="text"]')
            page.click("#pic-encode")
            page.wait_for_function("() => P().titles[1].overlays?.length === 1 && P().titles[1].transcode === 'auto'")

    def test_what_a_tv_may_cut_off_is_said(self):
        s = self.begin(x=2)
        with self.page(s) as page:
            self.title(page)
            self.at(page, 2)
            page.click('.ov-box[data-ov="0"]')
            page.wait_for_function("() => /edge of the picture/.test(document.querySelector('#ov-hints')?.textContent)")
            page.fill('[data-over="x"]', "-500")
            page.press('[data-over="x"]', "Tab")
            page.wait_for_function("() => /outside the picture/.test(document.querySelector('#ov-hints')?.textContent)")

    def test_the_endpoint(self):
        import json
        s = self.begin()
        spec = {"format": "dvd", "standard": "NTSC", "aspect": "16:9", "overlay": BOX}
        from urllib.parse import quote
        ask = lambda **o: s.call("/api/overlay?path=media/blue.mp4&spec=" + quote(json.dumps(dict(spec, overlay=dict(BOX, **o)))))
        self.assertEqual(ask()[0], 200)
        self.assertIn("none.png", str(ask(file="media/none.png")))
        self.assertNotEqual(ask(file="media/none.png")[0], 200)
