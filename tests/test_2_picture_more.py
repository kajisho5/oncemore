"""A title's look and what is over it, where it meets the rest (DECISIONS §492): angles, an HDR recording, the web version,
a title copied to another project, a project template, and the simulator.

Needs ffmpeg, ffprobe and a font; the page's tests Playwright (Chromium).
"""

import glob
import json
import os
import subprocess

from .pagekeys import mod
from .test_2_picture import CARD, near
from .test_2_picture_over import Over
from .test_2_picture_page import Pages


class Angles(Over):
    def test_each_its_own(self):
        """Angle 2 turned over on top of the title's mirror, angle 3 as the title: on a Blu-ray, a DVD and the web."""
        d = self.folder()
        for n in "abc":
            self.card(os.path.join(d, n + ".mp4"), seconds=2)
        t = {"id": "t1", "source": "a.mp4", "angles": ["b.mp4", "c.mp4"], "flip": "horizontal", "angle_looks": [{"flip": "vertical"}, {}]}
        own, second = ["tr", "tl", "br", "bl"], ["bl", "br", "tl", "tr"]
        self.write(d, self.show([t]))
        self.python_refuses(self.read(d), "titles[0].flip", "titles[0].angle_looks")
        web = os.path.join(d, "web")
        self.cli("build", d, "--fast", "--format", "web", "-o", web)
        got = [self.corners(self.rgb((os.path.join(web, "titles", n), 0))) for n in ("t1.mp4", "t1.angle2.mp4", "t1.angle3.mp4")]
        self.assertEqual(got, [own, second, own])
        # (a DVD has the angles in turns in one stream: a picture of each kind is in it, twice as many of the title's)
        dvd = os.path.join(d, "dvd")
        self.cli("build", d, "--fast", "-o", dvd)
        vob = glob.glob(os.path.join(dvd, "**", "VTS_01_1.VOB"), recursive=True)[0]
        dots = self.ffmpeg("-i", vob, "-map", "0:v:0", "-fps_mode", "passthrough", "-vf", "crop=8:8:176:140,scale=1:1:flags=area,format=rgb24", "-f", "rawvideo", "-")
        seen = [k for i in range(0, len(dots), 3) for k in ("tr", "bl") if near(tuple(dots[i:i + 3]), CARD[k], 20)]
        self.assertGreater(seen.count("tr"), seen.count("bl"))
        self.assertAlmostEqual(seen.count("bl"), 50, delta=8)
        self.write(d, self.show([t], format="bluray"))
        hd = os.path.join(d, "hd")
        self.cli("build", d, "--fast", "-o", hd)
        got = [self.corners(self.rgb((x, 0))) for x in sorted(glob.glob(os.path.join(hd, "**", "STREAM", "*.m2ts"), recursive=True))[:3]]
        self.assertEqual(sorted(got), sorted([own, second, own]))

    def test_a_turn_that_cannot_be(self):
        d = self.folder()
        self.card(os.path.join(d, "a.mp4"))
        self.write(d, self.show([{"id": "t1", "source": "a.mp4", "angles": ["a.mp4"], "angle_looks": [{"rotate": 45}]}]))
        r = self.cli("validate", d, ok=False)
        self.assertIn("titles[0].angle_looks[0].rotate", r.stdout + r.stderr)


class TestDisc(Over):
    def test_it_has_a_title_with_all_of_it(self):
        """`oncemore testdisc`: a title cut out of its black frame, with small letters and a logo that fades (as 1.6 it has none)."""
        for fmt, n in (("dvd", 9), ("bluray", 8)):
            d = self.folder()
            self.cli("testdisc", d, "--format", fmt, "--force")
            p = self.read(d)
            t = p["titles"][-1]
            self.assertEqual((t["id"], len(p["menus"][0]["buttons"])), ("over", n))
            self.assertLess(max(b["y"] for b in p["menus"][0]["buttons"]), 430)
            self.cli("validate", d)
            with open(os.path.join(d, "TEST-CHECKLIST.md"), encoding="utf-8") as f:
                text = f.read()
            self.assertEqual(text.count("TEXT ON VIDEO"), 2)
            self.assertIn({"dvd": "nine buttons", "bluray": "eight buttons"}[fmt], text)
            self.assertIn(f"ボタンが {n} 個", text)
        # (that title alone, built)
        f, = self.disc(d, self.show([{k: v for k, v in t.items() if k != "end_action"}]))
        v = self.rgb(f)
        # (its own picture's colours to the edge; the bars were black)
        self.assertGreater(max(self.at(v, .02, .5)), 100)
        self.assertGreater(max(self.at(v, .5, .03)), 100)
        # (beside the logo's ring, on it, in and out of its time)
        ring = lambda n: self.lums(f, (int(720 * (540 + 8) / 720) // 2 * 2, 60 + 60, 4, 4))[n]
        self.assertAlmostEqual(ring(150), 197, delta=14)
        self.assertNotAlmostEqual(ring(30), ring(150), delta=14)


class Hdr(Over):
    def test_cut_before_its_tones_are_mapped(self):
        """A phone's HDR recording: the part kept has the colours it has uncut."""
        d = self.folder()
        self.ffmpeg("-f", "lavfi", "-i", "color=black:s=640x360:r=25:d=1", "-vf", "format=yuv420p10le,geq=lum='300+X/3':cb=512:cr='512+Y/6',"
                    "setparams=color_primaries=bt2020:color_trc=smpte2084:colorspace=bt2020nc:range=tv", "-c:v", "libx264", "-qp", "8", "-pix_fmt", "yuv420p10le",
                    "-color_trc", "smpte2084", "-color_primaries", "bt2020", "-colorspace", "bt2020nc", "-color_range", "tv",
                    "-bsf:v", "h264_metadata=colour_primaries=9:transfer_characteristics=16:matrix_coefficients=9", "-an", os.path.join(d, "hdr.mp4"))
        whole, part = self.disc(d, self.show([{"id": "t1", "source": "hdr.mp4"}, {"id": "t2", "source": "hdr.mp4", "adjust": {"crop": {"x": .5, "y": .5, "w": .5, "h": .5}}}]))
        a, b = self.rgb(whole), self.rgb(part)
        for x, y in ((.2, .2), (.5, .5), (.8, .3), (.3, .8)):
            self.assertTrue(near(self.at(a, .5 + x / 2, .5 + y / 2), self.at(b, x, y), 4), (x, y, self.at(a, .5 + x / 2, .5 + y / 2), self.at(b, x, y)))
        # (and they are not all one colour)
        self.assertFalse(near(self.at(b, .2, .2), self.at(b, .8, .8), 12))


class Web(Over):
    def test_a_logo_and_its_time(self):
        d = self.folder()
        self.film(d, seconds=2)
        self.logo(d)
        self.write(d, self.show([{"id": "t1", "source": "film.mp4", "overlays": [{"file": "logo.png", "x": 360, "y": 288, "w": 90, "start": .4, "end": 1.2}]}]))
        web = os.path.join(d, "web")
        self.cli("build", d, "--fast", "--format", "web", "-o", web)
        path = os.path.join(web, "titles", "t1.mp4")
        v = self.probe(path)["streams"][0]
        w, h = v["width"], v["height"]
        box = (int(.52 * w) // 2 * 2, int(.52 * h) // 2 * 2, 8, 8)
        self.assertEqual(self.runs(self.lums((path, 0), box), 180), (10, 29, 20))
        self.assertIsNone(self.runs(self.lums((path, 0), (int(.45 * w) // 2 * 2, box[1], 8, 8)), 180))


class Taken(Over):
    """What is over a title goes where the title goes."""
    OVER = [{"file": "media/logo.png", "x": 10, "y": 10, "w": 50}, {"text": "A", "x": 80, "y": 90, "font": "media/letters.ttf"}]

    def project(self):
        d = self.folder()
        os.makedirs(os.path.join(d, "media"))
        self.card(os.path.join(d, "media", "a.mp4"))
        self.logo(os.path.join(d, "media"))
        for f in ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/freefont/FreeSans.ttf", "/Library/Fonts/Arial.ttf",
                  "/System/Library/Fonts/Supplemental/Arial.ttf"]:
            if os.path.isfile(f):
                with open(f, "rb") as a, open(os.path.join(d, "media", "letters.ttf"), "wb") as b:
                    b.write(a.read())
                break
        else:
            self.skipTest("needs a font")
        self.write(d, self.show([{"id": "t1", "source": "media/a.mp4", "overlays": self.OVER, "adjust": {"brightness": .1}}], first_play="title:t1"))
        return d

    def test_with_a_copied_title(self):
        a, b = self.project(), self.folder()
        self.write(b, self.show([]))
        s = self.serve(b)
        code, r = s.call("/api/paste", "POST", {"payload": {"type": "oncemore/clipboard", "version": 1, "kind": "title", "from": a, "items": self.read(a)["titles"], "titles": []},
                                                "project": self.read(b)})
        self.assertEqual(code, 200, r)
        t = r["project"]["titles"][0]
        self.assertEqual((t["overlays"], t["adjust"]), (self.OVER, {"brightness": .1}))
        for f in ("a.mp4", "logo.png", "letters.ttf"):
            with open(os.path.join(a, "media", f), "rb") as x, open(os.path.join(b, "media", f), "rb") as y:
                self.assertEqual(x.read(), y.read(), f)

    def test_with_a_project_template(self):
        a = self.project()
        s = self.serve(a)
        code, r = s.call("/api/save_project_template", "POST", {"name": "House", "project": self.read(a)})
        self.assertEqual(code, 200, r)
        b = os.path.join(self.folder(), "new")
        self.assertEqual(s.call("/api/switch", "POST", {"path": b, "create": True})[0], 200)
        code, r = s.call("/api/new", "POST", {"template": r["id"]})
        self.assertEqual(code, 200, r)
        t = r["project"]["titles"][0]
        self.assertNotIn("source", t)
        self.assertEqual([o.get("text") for o in t["overlays"]], [None, "A"])
        for f in (t["overlays"][0]["file"], t["overlays"][1]["font"]):
            self.assertTrue(os.path.isfile(os.path.join(b, f)), f)

    def test_missing_and_replaced_in_the_app(self):
        a = self.project()
        os.rename(os.path.join(a, "media", "logo.png"), os.path.join(a, "media", "mark.png"))
        s = self.serve(a)
        with self.page(s) as page:
            page.wait_for_function("() => S.media.length > 2")
            self.assertEqual(page.evaluate("missingAssets()"), ["media/logo.png"])
            page.evaluate("replaceAssetBox('media/logo.png')")
            page.wait_for_selector("#ra-ok", state="attached")
            page.evaluate("closeModal(); commit((p) => replaceAssetRefs(p, 'media/logo.png', 'media/mark.png'))")
            self.assertEqual(page.evaluate("[missingAssets(), P().titles[0].overlays[0].file, unusedMedia()]"), [[], "media/mark.png", []])


class InTheApp(Pages):
    BLUE = ("blue.webm", ["-c:v", "libvpx-vp9", "-b:v", "1M"])

    def begin(self, title, **media):
        blue = lambda p: self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=720x480:d=4:r=25", *self.BLUE[1], "-pix_fmt", "yuv420p", p)
        return self.open([dict({"id": "t1", "name": "Show", "source": "media/blue.webm"}, **title)], dict({"blue.webm": blue, "red.png": lambda p: self.ffmpeg(
            "-f", "lavfi", "-i", "color=red:s=100x60", "-frames:v", "1", p)}, **media))

    def test_an_angle_of_its_own(self):
        s = self.begin({"source": "media/card.mp4", "angles": ["media/two.mp4", "media/three.mp4"]}, **{n: lambda p: self.card(p, seconds=2) for n in ("card.mp4", "two.mp4", "three.mp4")})
        with self.page(s) as page:
            self.title(page)
            page.select_option("#pic-angle", "0")
            page.click('[data-look-do="fx"]')
            self.assertEqual(page.evaluate("P().titles[0].angle_looks"), [{"flip": "horizontal"}, {}])
            self.shown(page)
            self.assertEqual(self.quarters(page), ["tr", "tl", "br", "bl"])
            self.assertIn("Angle 2", page.inner_text("#pic-angle-now"))
            # angle 1 alone: the others stay as they were
            page.select_option("#pic-angle", "-1")
            page.click('[data-look-do="fy"]')
            self.assertEqual(page.evaluate("[P().titles[0].flip, P().titles[0].angle_looks]"), ["vertical", [{"flip": "horizontal"}, {"flip": "none"}]])
            # one taken out takes its look with it; one Undo brings both back
            page.click('[data-del-angle="0"]')
            self.assertEqual(page.evaluate("[P().titles[0].angles, P().titles[0].angle_looks]"), [["media/three.mp4"], [{"flip": "none"}]])
            page.evaluate("runCommand('undo')")
            page.click('[data-angle-up="1"]')
            self.assertEqual(page.evaluate("[P().titles[0].angles, P().titles[0].angle_looks]"), [["media/three.mp4", "media/two.mp4"], [{"flip": "none"}, {"flip": "horizontal"}]])
            # the timeline's lane of an angle leads there
            page.locator(".tl-lane.angle").nth(1).click(button="right", position={"x": 60, "y": 10})
            page.locator(".popup button").first.click()
            self.assertEqual(page.evaluate("document.querySelector('#pic-angle').value"), "1")

    def test_a_picture_dropped_where_it_is_let_go(self):
        s = self.begin({})
        with self.page(s) as page:
            self.title(page)
            v = page.locator(".viewer").bounding_box()
            page.locator(".media-item[data-media='media/red.png']").drag_to(page.locator(".viewer"), target_position={"x": v["width"] * .25, "y": v["height"] * .25})
            page.wait_for_function("() => P().titles[0].overlays?.[0].file === 'media/red.png'")
            o = page.evaluate("P().titles[0].overlays[0]")
            self.assertAlmostEqual(o["x"] + o["w"] / 2, 180, delta=8)
            self.assertLess(abs(o["y"] + 30 - 120), 40)

    def test_japanese_is_typed_to_its_end(self):
        """The Return that ends a conversion, and Esc in it, belong to the typing, not to the text."""
        s = self.begin({})
        with self.page(s, lang="ja-JP") as page:
            self.title(page)
            page.click('#pic-bar [data-ov-add="text"]')
            page.wait_for_selector(".ov-type")
            # (only Chromium can be made to convert: elsewhere the keys say that they belong to a conversion)
            c = page.context.new_cdp_session(page) if page.context.browser.browser_type.name == "chromium" else None
            if c:
                c.send("Input.imeSetComposition", {"text": "はっぴょう", "selectionStart": 5, "selectionEnd": 5})
            for key in ("Escape", "Enter"):
                page.evaluate("(key) => document.querySelector('.ov-type').dispatchEvent(new KeyboardEvent('keydown', { key, ctrlKey: true, isComposing: true, bubbles: true }))", key)
                self.assertEqual(page.locator(".ov-type").count(), 1)
            if c:
                c.send("Input.insertText", {"text": "発表会"})
            else:
                page.keyboard.insert_text("発表会")
            page.keyboard.press(mod(page) + "+Enter")
            page.wait_for_function("() => P().titles[0].overlays?.[0].text === '発表会'")

    def test_the_simulator_has_it_still_and_playing(self):
        s = self.begin({"overlays": [{"file": "media/red.png", "x": 100, "y": 100, "w": 100, "h": 60, "end": 2}], "adjust": {"brightness": .4}})
        with self.page(s) as page:
            # (the disc's first title plays by itself as soon as its copy is there: the copy waits until the still was seen)
            held, wait = [], [True]
            page.route("**/api/proxy?**", lambda r: held.append(r) if wait[0] else r.continue_())
            page.evaluate("select('sim')")
            page.wait_for_function("() => { const i = document.querySelector('#sim-screen .ov-still'), b = document.querySelector('#sim-screen img.base'); return i?.complete && i.naturalWidth && b?.complete && b.naturalWidth; }")
            spot = lambda fx, fy: self.spot(page, "#sim-screen", fx, fy)
            c, side = spot(150 / 720, 130 / 480), spot(.6, .5)
            self.assertGreater(c[0], 180, c)
            self.assertGreater(side[0], 60, side)                   # (blue, brighter: its red and green too)
            wait[0] = False
            for x in held:
                x.continue_()
            page.wait_for_function("() => { const v = document.querySelector('#sim-screen video'); return v && v.currentTime > .3 && v.style.filter; }")
            self.assertGreater(spot(150 / 720, 130 / 480)[0], 180)
            self.assertTrue(near(spot(.6, .5), side, 20), (spot(.6, .5), side))
            page.wait_for_function("() => document.querySelector('#sim-screen video')?.currentTime > 2.1")
            page.wait_for_function("() => !document.querySelector('#sim-screen .ov-still')")


class ToldToAssistants(Over):
    def test_the_example_is_a_project_that_checks(self):
        """What the MCP server says of a title's picture is right: its example goes into a project as it stands."""
        d = self.folder()
        self.card(os.path.join(d, "a.mp4"))
        os.makedirs(os.path.join(d, "media"))
        self.logo(os.path.join(d, "media"))
        ask = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}})
        r = subprocess.run([self.engine, "cli", "mcp", "--root", d], input=ask + "\n", capture_output=True, text=True, timeout=60, env=dict(os.environ, **self.home()))
        said = json.loads(r.stdout.splitlines()[0])["result"]["instructions"]
        example = said[said.index('{"overlays"'):said.index(". The title is encoded")]
        self.write(d, self.show([dict({"id": "t1", "source": "a.mp4"}, **json.loads(example))]))
        self.cli("validate", d)
