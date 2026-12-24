"""The lines of a menu's buttons are the same in the app, on a DVD and on a Blu-ray (DECISIONS §532)."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from oncemore import bdmenu, png4
from oncemore.fontfaces import Font
from oncemore.menu import MenuBuilder
from oncemore.project import build_project
from tests import test_gui
from tests.helpers import have, read_rgba_png

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oncemore", "gui", "static")
BUTTONS = [("thumb", "PLAY", 42), ("title", "MENU", 42), ("small", "MAIKING", 26), ("big", "日本語", 63)]


@unittest.skipUnless(sync_playwright and have("ffmpeg"), "needs playwright and ffmpeg")
class TestOwnLine(unittest.TestCase):
    def test_the_stage_draws_the_line_the_disc_has(self):
        folder = tempfile.mkdtemp(prefix="oncemore-line-")
        self.addCleanup(shutil.rmtree, folder, True)
        data = {"version": 1, "disc": {"label": "A", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"},
                "titles": [{"id": "t1", "name": "One", "source": "a.mp4"}],
                "menus": [{"id": "m", "normal_color": "#FFF200", "background_color": "#406080", "texts": [
                    {"text": "Words", "x": 400, "y": 300, "size": 38, "underline": True}], "buttons": [
                    {"id": i, "label": words, "x": 80, "y": 60 + 100 * k, "size": size, "color": "#FFF200",
                     "outline": "#000000", "underline": i != "title", "action": "title:t1"}
                    for k, (i, words, size) in enumerate(BUTTONS)]}]}
        with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)
        project = build_project(data, os.path.join(folder, "project.oncemore.json"), check_files=False)
        menu = project.menus[0]
        builder = MenuBuilder(project, tempfile.mkdtemp(dir=folder))

        def disc(el, words):
            """How far below the letters' foot the disc's line is, and how thick (pixels of the menu)."""
            name = builder._textfile("words.txt", words)
            foot = builder._line_metrics(builder.font_for(el), el.size, words, 0)[0]
            y, h = map(int, re.search(r"y=(\d+):w=\d+:h=(\d+)", builder._lines(name, 0, 0, el.size, el.color, el)).groups())
            return y - foot, h
        want = {b.label: disc(b, b.label) for b in menu.buttons if b.underline}
        want[menu.texts[0].text] = disc(menu.texts[0], menu.texts[0].text)
        want["MENU"] = (3, menu.highlight_width)            # (the highlight's line)

        server = test_gui.GuiServer(folder)
        self.addCleanup(server.close)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            page = browser.new_page(viewport={"width": 1600, "height": 1000}, bypass_csp=True)
            page.goto(f"{server.base}/#token={server.app.token}")
            page.wait_for_function("() => typeof S !== 'undefined' && S.project")
            page.evaluate("select('menu', 'm')")
            page.locator("#stage .words").first.wait_for()
            have_ = page.evaluate("""() => {
                const stage = document.querySelector('#stage'), scale = stage.clientHeight / 480, out = {};
                for (const el of stage.querySelectorAll('.words')) {
                    // (2.0 draws the highlight's line itself, §494)
                    const s = getComputedStyle(el), own = el.matches('.lined:not(.ruled)') ? ['--ul-t', '--ul-h'].map((k) => s.getPropertyValue(k)) : [s.textUnderlineOffset, s.textDecorationThickness];
                    out[el.textContent.trim()] = own.map((v) => Math.round(parseFloat(v) / scale * 10) / 10);
                }
                return out;
            }""")
            # the letters' outline is theirs alone, no edge of the line: on a copy of the words behind them; while they
            # are typed, when the copy would be behind the times, on the words themselves
            edges = """() => [...document.querySelectorAll('#stage .words')].map((el) => {
                const at = el.querySelector(':scope > .set') || el;
                const edge = (of, n = el) => getComputedStyle(n, of).textShadow !== 'none', copy = getComputedStyle(at, '::before').content;
                return [el.textContent.trim(), edge(), ['none', '""'].includes(copy) ? null : [JSON.parse(copy), edge('::before', at)]];
            })"""
            shown = page.evaluate(edges)
            drawn = page.evaluate("[...document.querySelectorAll('#stage .words')].filter((el) => el.matches('.lined:not(.ruled)')).map((el) => el.textContent.trim())")
            # (and that copy's outline is where the words' own would be: above the line nothing changes without it)
            stage, shots = page.locator("#stage"), []
            for style in (".stage .el.words { text-decoration-line: none !important; }",
                          ".stage .el.words.ruled { text-shadow: var(--edge, none) !important; } .stage .el.words > .set::before { text-shadow: none !important; }"):
                page.add_style_tag(content=style)
                # (until it is drawn: a busy Mac had not finished, and two pictures of one state differed)
                last = None
                for _ in range(60):
                    now = stage.screenshot(path=os.path.join(folder, f"{len(shots)}.png"))
                    if now == last:
                        break
                    last = now
                    page.wait_for_timeout(250)
                shots.append(now)
            copy, own = (read_rgba_png(os.path.join(folder, f"{k}.png"))[2] for k in range(2))
            page.locator("#stage .words", has_text="MENU").dblclick()
            page.locator("#stage .words.editing").wait_for()
            typed = next(x for x in page.evaluate(edges) if x[0] == "MENU")
            browser.close()
        self.assertEqual({k: tuple(v) for k, v in have_.items()}, want)
        self.assertEqual(drawn, ["MENU"] if os.environ.get("ONCEMORE_TEST_ENGINE") else [])
        self.assertEqual(shown, [["Words", False, ["Words", False]]] +
                         [[b.label, True, None] if b.label in drawn else [b.label, False, [b.label, True]] for b in menu.buttons])
        self.assertEqual(sum(a != b for a, b in zip(copy, own)), 0)
        self.assertEqual(typed, ["MENU", True, None])
        # (at a usual size the two kinds of line are one)
        self.assertEqual(want["PLAY"], want["MENU"])


@unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
@unittest.skipUnless(have("ffmpeg"), "needs ffmpeg")
class TestLineHeight(unittest.TestCase):
    """The page puts lines as far apart as drawtext does, for every way a font has of saying it (DECISIONS §545)."""

    def font(self, folder, **words):
        """One of the app's fonts, its tables' fields set: {"OS/2": {62: 0x80}} ..."""
        with open(os.path.join(STATIC, "..", "..", "fonts", "ZenKakuGothicNew-Medium.ttf"), "rb") as f:
            data = bytearray(f.read())
        at = {bytes(data[k:k + 4]).decode(): int.from_bytes(data[k + 8:k + 12], "big")
              for k in range(12, 12 + 16 * int.from_bytes(data[4:6], "big"), 16)}
        for table, fields in words.items():
            for offset, value in fields.items():
                k = at[table.replace("OS2", "OS/2")] + offset
                data[k:k + 2] = (value & 0xFFFF).to_bytes(2, "big")
        path = os.path.join(folder, "f%d.ttf" % len(os.listdir(folder)))
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_lines_are_as_far_apart_as_drawtext_puts_them(self):
        folder = tempfile.mkdtemp(prefix="oncemore-line-")
        self.addCleanup(shutil.rmtree, folder, True)
        typo = {68: 1100, 70: -300, 72: 400}
        for name, path in {"hhea": self.font(folder, OS2={62: 0, **typo}),
                           "typo asked for": self.font(folder, OS2={62: 0x80, **typo}),
                           "hhea empty": self.font(folder, OS2={62: 0, **typo}, hhea={4: 0, 6: 0, 8: 0})}.items():
            w, h, size = 400, 600, 100
            raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=black:s={w}x{h}:r=1:d=1", "-vf",
                                  f"drawtext=fontfile='{path}':text='H\nH':expansion=none:fontsize={size}:fontcolor=white:x=20:y=20",
                                  "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
            rows = [y for y in range(h) if max(raw[y * w:(y + 1) * w]) > 60]
            tops = [y for y in rows if y - 1 not in rows]
            self.assertEqual(len(tops), 2, name)
            self.assertAlmostEqual(Font(path).line_height() * size, tops[1] - tops[0], delta=1.5, msg=name)


class TestTheBlurayFrame(unittest.TestCase):
    def test_lines_and_frames_grow_with_the_frame(self):
        """On a Blu-ray a highlight's lines are as thick for its picture, and as far from what they mark, as on a DVD."""
        folder = tempfile.mkdtemp(prefix="oncemore-line-")
        self.addCleanup(shutil.rmtree, folder, True)

        def button(i, y, **more):
            return {"id": i, "label": "PLAY", "x": 60, "y": y, "size": 40, "action": "title:t1", **more}
        for width in (3, 1, 8):
            for frame, grown in (("1080", 1080 / 480), ("720", 720 / 480)):
                data = {"version": 1, "disc": {"label": "A", "format": "bluray", "standard": "NTSC", "aspect": "16:9",
                                               "bluray": {"video": frame}, "first_play": "menu:m"},
                        "titles": [{"id": "t1", "name": "One", "source": "a.mp4"}],
                        "menus": [{"id": "m", "highlight_width": width, "buttons": [
                            button("line", 40), button("frame", 140, highlight="frame"),
                            button("turned", 260, highlight="frame", rotate=20),
                            button("thumb", 300, x=400, thumbnail={"x": 400, "y": 150, "w": 160, "h": 90}),
                            button("ring", 420, highlight="drawn",
                                   highlight_area={"x": 400, "y": 380, "w": 200, "h": 60, "form": "ellipse", "filled": False})]}]}
                p = build_project(data, os.path.join(folder, "project.oncemore.json"), check_files=False)
                with self.subTest(width=width, frame=frame):
                    small, large = [self.lines(q, folder) for q in (p, bdmenu.hd_project(p, None))]
                    self.assertEqual(small["thick"], width)
                    for k in small:
                        self.assertAlmostEqual(large[k], small[k] * grown, delta=1.01, msg=k)

    @staticmethod
    def lines(project, folder):
        """How thick the lines are, and how far off: under letters, round letters, round a picture (pixels of the frame)."""
        m = project.menus[0]
        builder = MenuBuilder(project, tempfile.mkdtemp(dir=folder))
        g = {b.id: b for b in builder.layout(m)}
        ink = {b.id: builder.measure(m.id, b).bbox() for b in m.buttons}
        under, around = g["line"].shape[1][1], g["frame"].shape[0][1]
        picture = next(s[1] for s in g["thumb"].shape if not isinstance(s, png4.Mask))
        t = next(b for b in m.buttons if b.id == "thumb").thumb
        ring, area = g["ring"].shape[0], next(b for b in m.buttons if b.id == "ring").area
        x, half = area.x + area.w // 2, area.y + area.h // 2
        return {"thick": under[3] - under[1], "stroke": g["frame"].stroke, "ring": sum(x0 <= x < x1 for y, x0, x1 in ring.runs if y < half),
                "under": under[1] - ink["line"][3], "around": ink["frame"][1] - around[1], "picture": t.y - picture[1]}


if __name__ == "__main__":
    unittest.main()
