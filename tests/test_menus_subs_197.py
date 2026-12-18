"""Menus and subtitles inside the picture (DECISIONS §197): the generated
chapter menu and the menu of names in title-safe, labels on two lines, a
warning for menu text off the picture, subtitles laid out from the bottom
whatever the pitch, a cue vtskit cannot encode stopped before the call,
the menus' size said by validate, and the subtitle editor's race."""

import glob
import json
import os
import random
import shutil
import subprocess
import tempfile
import time
import unittest

from oncemore import build as B
from oncemore import menu as M
from oncemore import project as P
from oncemore import silencechapters as sc
from oncemore import subtitles, tools
from oncemore.errors import OncemoreError, ProjectError
from oncemore.scaffold import sample_project

from .test_gui import GuiServer, _chromium

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


def _font(name):
    found = glob.glob(f"/usr/share/fonts/**/{name}", recursive=True)
    return found[0] if found else None


SANS = _font("DejaVuSans.ttf")
def _draws(text):
    try:
        M.find_font(None, text)
        return True
    except OncemoreError:
        return False


# (the menu font found, ONCEMORE_FONT's included, draws Japanese)
CJK = _draws("さくら組 ダンス部")
FFMPEG = bool(shutil.which("ffmpeg")) and tools.has_drawtext()

EN = ["Team A dancers", "Blue Stars Junior", "Hip Hop Kids", "Sakura Ballet",
      "Jazz Funk Seniors", "Tap Club", "Cheer Squad Red", "Modern Dance B"]
JA = ["さくら組 ダンス部", "ひよこ組", "キッズヒップホップ", "バレエ初級クラス",
      "ジャズファンク", "タップ部", "チア 赤組", "モダンダンス B"]


def chapter_project(n, per, names=None, standard="NTSC", **spec):
    d = sample_project()
    d["disc"]["standard"] = standard
    t = d["titles"][0]
    t["chapters"] = []
    for i in range(n):
        c = {"time": f"00:00:{i * 2:02d}"}
        if names:
            c["name"] = f"{i + 1:02d} {names[i % len(names)]}"
        t["chapters"].append(c)
    t["auto_chapter_menu"] = dict({"id": "chapters", "back": "menu:main",
                                   "chapters_per_page": per}, **spec)
    return P.build_project(d, "/v/project.oncemore.json", check_files=False)


def outside_safe(project, menus):
    """What of `menus`, laid out as the build lays them out, reaches past
    title-safe: [(menu id, element, rect)]."""
    W, H = project.disc.width, project.disc.height
    sx0, sy0 = round(W * 0.1), round(H * 0.1)        # title-safe: 10 % a side
    sx1, sy1 = W - sx0, H - sy0
    out = []
    for m in menus:
        work = tempfile.mkdtemp(prefix="oncemore-197-")
        try:
            mb = M.MenuBuilder(project, work)
            for g in mb.layout(m, []):
                x0, y0, x1, y1 = g.rect
                if x0 < sx0 or y0 < sy0 or x1 > sx1 or y1 > sy1:
                    out.append((m.id, g.id, g.rect))
            for j, t in enumerate(m.texts):
                box = mb.glyphs(f"{m.id}.text{j}", t.text, t).bbox()
                if box and (box[0] < sx0 or box[1] < sy0 or box[2] > sx1 or box[3] > sy1):
                    out.append((m.id, f"text{j}", box))
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return out


class TestGeneratedMenuSafe(unittest.TestCase):
    """1: the generated chapter menu is laid out in title-safe."""

    def test_every_page_size_in_title_safe(self):
        for standard in ("NTSC", "PAL"):
            for per in (1, 3, 4, 6, 8, 9, 12):
                p = chapter_project(2 * per + 1, per, EN, standard)
                gen = [m for m in p.menus if m.generated]
                self.assertTrue(gen)
                self.assertEqual(outside_safe(p, gen), [], (standard, per))

    def test_default_margin(self):
        p = chapter_project(7, 6)
        self.assertGreaterEqual(min(b.x for b in p.menu("chapters").buttons if b.thumb), 72)
        self.assertEqual(p.warnings, [])

    def test_margin_set_by_hand_is_kept_and_warned(self):
        p = chapter_project(7, 6, margin=40)
        m = p.menu("chapters")
        self.assertLess(min(b.x for b in m.buttons if b.thumb), 72)
        self.assertTrue(any("auto_chapter_menu.margin" in w and "title-safe" in w
                            for w in p.warnings), p.warnings)

    def assert_whole(self, names):
        p = chapter_project(8, 8, names)
        labels = [b.label for b in p.menu("chapters").buttons if b.thumb]
        # (a Japanese name may be broken between any two letters)
        self.assertEqual([lb.replace("\n", "").replace(" ", "") for lb in labels],
                         [f"{i + 1:02d}{n}".replace(" ", "") for i, n in enumerate(names)])
        self.assertTrue(any("\n" in lb for lb in labels))
        self.assertEqual(outside_safe(p, [p.menu("chapters")]), [])

    def test_eight_english_names_whole_on_two_lines(self):
        self.assert_whole(EN)

    @unittest.skipUnless(CJK, "needs a menu font that draws Japanese")
    def test_eight_japanese_names_whole_on_two_lines(self):
        self.assert_whole(JA)

    def test_names_menu_in_title_safe(self):
        d = sample_project()
        d["titles"][0]["chapters"] = [f"00:00:{i:02d}" for i in range(50)]
        for per, columns in ((12, 2), (9, 3), (11, 1), (22, 2), (24, 3)):
            # (two pages, so PREV and NEXT are there too)
            names = [f"Performer number {i + 1}" for i in range(2 * per)]
            # (measured with the menu font, as chapters_from_names does)
            pages = sc.menu("program", "t1", names, "RECITAL",
                            font=sc.label_font(names, "RECITAL"),
                            options={"per_page": per, "columns": columns})
            data = dict(d, menus=d["menus"] + pages)
            proj = P.build_project(data, "/v/project.oncemore.json", check_files=False)
            mine = [m for m in proj.menus if m.id.startswith("program")]
            self.assertTrue(mine)
            self.assertEqual(outside_safe(proj, mine), [], (per, columns))


NOTO_BOLD = next(iter(glob.glob("/usr/share/fonts/**/NotoSansCJK-Bold.ttc", recursive=True)),
                 None)
DEJAVU_BOLD = _font("DejaVuSans-Bold.ttf")


def gap_font(src, dst):
    """A copy of `src` with the vertical metrics of the Mac's Hiragino
    (hhea ascender 880, descender -120, line gap 500 of 1000): drawtext sets
    its lines 1.5 sizes apart though its letters reach 1.0."""
    import struct as st
    d = bytearray(open(src, "rb").read())
    offs = ([st.unpack(">I", d[12 + 4 * i:16 + 4 * i])[0]
             for i in range(st.unpack(">I", d[8:12])[0])] if d[:4] == b"ttcf" else [0])
    for off in offs:
        for i in range(st.unpack(">H", d[off + 4:off + 6])[0]):
            rec = off + 12 + 16 * i
            if d[rec:rec + 4] == b"hhea":
                to = st.unpack(">I", d[rec + 8:rec + 12])[0]
                d[to + 4:to + 10] = st.pack(">hhh", 880, -120, 500)    # (Noto: 1000 an em)
    with open(dst, "wb") as f:
        f.write(d)
    return dst


class TestOtherFonts(unittest.TestCase):
    """1, 2: the layout keeps its gaps with the font a Mac picks: a line gap
    (Hiragino) and wider letters (DejaVu Sans Bold as the wide case)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-197-font-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def pairs(self, p):
        work = tempfile.mkdtemp(dir=self.tmp)
        out = []
        for m in p.menus:
            if m.generated:
                M.MenuBuilder(p, work).layout(m, out)
        return out

    @unittest.skipUnless(NOTO_BOLD and FFMPEG, "needs Noto Sans CJK Bold and ffmpeg")
    def test_line_gap_counted(self):
        font = gap_font(NOTO_BOLD, os.path.join(self.tmp, "gap.ttc"))
        for per in (5, 6, 8):
            d = sample_project()
            d["disc"]["font"] = font
            t = d["titles"][0]
            t["chapters"] = [f"00:00:{i:02d}" for i in range(per)]
            t["auto_chapter_menu"] = {"id": "chapters", "back": "menu:main",
                                      "chapters_per_page": per,
                                      "label_format": "Chapter number {n}"}
            p = P.build_project(d, "/v/project.oncemore.json", check_files=False)
            self.assertEqual(self.pairs(p), [], per)
            self.assertEqual(outside_safe(p, [p.menu("chapters")]), [], per)
        from oncemore import fontfaces
        self.assertAlmostEqual(fontfaces.font(font).line_height(), 1.5)

    @unittest.skipUnless(DEJAVU_BOLD and FFMPEG, "needs DejaVu Sans Bold and ffmpeg")
    def test_wide_letters(self):
        d = sample_project()
        d["disc"]["font"] = DEJAVU_BOLD
        t = d["titles"][0]
        t["chapters"] = [{"time": f"00:00:{i * 2:02d}", "name": f"{i + 1:02d} {n}"}
                         for i, n in enumerate(EN)]
        t["auto_chapter_menu"] = {"id": "chapters", "back": "menu:main", "chapters_per_page": 8}
        p = P.build_project(d, "/v/project.oncemore.json", check_files=False)
        labels = [b.label for b in p.menu("chapters").buttons if b.thumb]
        self.assertEqual([lb.replace("\n", " ") for lb in labels],
                         [f"{i + 1:02d} {n}" for i, n in enumerate(EN)])
        self.assertEqual(self.pairs(p), [])
        self.assertEqual(outside_safe(p, [p.menu("chapters")]), [])

    @unittest.skipUnless(DEJAVU_BOLD and FFMPEG, "needs DejaVu Sans Bold and ffmpeg")
    def test_test_disc_in_title_safe(self):
        from oncemore import testdisc
        for aspect in ("16:9", "4:3"):
            for font in (None, DEJAVU_BOLD):
                d = testdisc.test_project("dvd", "NTSC", aspect)
                if font:
                    d["disc"]["font"] = font
                p = P.build_project(d, "/v/project.oncemore.json", check_files=False)
                self.assertEqual(B.menu_checks(p), ([], []), (aspect, font))


class TestMenuPlacement(unittest.TestCase):
    """2: a menu's text or button past the picture is warned about, and on a
    hand-made menu one outside title-safe too."""

    def project(self, texts=(), buttons=()):
        d = sample_project()
        d["menus"][0]["texts"] += list(texts)
        d["menus"][0]["buttons"] += list(buttons)
        return P.build_project(d, "/v/project.oncemore.json", check_files=False)

    def test_sample_has_no_warning(self):
        issues, warnings = B.menu_checks(self.project())
        self.assertEqual((issues, warnings), ([], []))

    def test_text_off_the_picture(self):
        _, warnings = B.menu_checks(self.project([{"text": "FAR RIGHT", "x": 650, "y": 200,
                                                   "size": 40}]))
        self.assertTrue(any("menu 'main'" in w and "off the picture" in w for w in warnings),
                        warnings)

    def test_button_off_the_picture(self):
        _, warnings = B.menu_checks(self.project(buttons=[{"id": "low", "label": "LOW",
                                                           "x": 300, "y": 470,
                                                           "action": "title:t1"}]))
        self.assertTrue(any("off the picture" in w for w in warnings), warnings)

    def test_outside_title_safe(self):
        _, warnings = B.menu_checks(self.project([{"text": "edge", "x": 20, "y": 200,
                                                   "size": 24}]))
        self.assertTrue(any("title-safe" in w for w in warnings), warnings)
        self.assertFalse(any("off the picture" in w for w in warnings), warnings)


def line_ink(rgba, W, H):
    a = rgba[3::4]
    rows = [y for y in range(H) if any(a[y * W:(y + 1) * W])]
    return (rows[0], rows[-1]) if rows else None


class TestSubtitleLines(unittest.TestCase):
    """3: the last line keeps its place whatever the pitch, and nothing is
    drawn past the picture."""

    def style(self, **kw):
        return dict({"size": 30, "margin": 36, "outline_width": 3, "line_spacing": 1.25,
                     "align": "center"}, **kw)

    def test_last_line_does_not_move_with_the_pitch(self):
        for n in (1, 3):
            lines = ["line"] * n
            lasts = {subtitles.cue_layout(lines, self.style(line_spacing=s), 480, 853)[1][-1]
                     for s in (0.8, 1.25, 3.0)}
            self.assertEqual(len(lasts), 1, (n, lasts))

    def test_tall_cue_is_drawn_smaller(self):
        size, tops = subtitles.cue_layout(["a", "b", "c", "d"],
                                          self.style(size=60, line_spacing=3.0, margin=10),
                                          480, 853)
        self.assertLess(size, 60)
        self.assertGreaterEqual(tops[0], 0)

    @unittest.skipUnless(FFMPEG and SANS, "needs ffmpeg with drawtext and DejaVu Sans")
    def test_ink_stays_on_the_picture(self):
        d = sample_project()
        project = P.build_project(d, "/v/project.oncemore.json", check_files=False)
        work = tempfile.mkdtemp(prefix="oncemore-197-sub-")
        self.addCleanup(shutil.rmtree, work, True)
        shutil.copy(SANS, os.path.join(work, "Sans.ttf"))
        dw = M.display_width(project.disc)
        for kw in ({"size": 60, "line_spacing": 3.0, "margin": 10},
                   {"size": 80, "line_spacing": 0.8, "margin": 0}):
            st = dict(project.disc.subtitle_style, **kw)
            r = subtitles.SubtitleRenderer(project.disc, work, "Sans.ttf", dw, st)
            cue = subtitles.Cue(start=1.0, end=2.0, lines=["Agy first", "Second gy", "Third gy"])
            ink = line_ink(r.render_rgba(cue, "x"), 720, 480)
            self.assertIsNotNone(ink)
            self.assertGreater(ink[0], 0, kw)
            self.assertLess(ink[1], 479, kw)


class TestSubtitleEncodable(unittest.TestCase):
    """4: a unit that would leave a pack 1 to 5 bytes short (vtskit 0.3.1's
    padding packet then has a negative length) is made encodable first."""

    def short_cue(self):
        from oncemore._vendor.vtskit import spu as vspu, subtitles as vsubs
        rnd = random.Random(197)
        for _ in range(5000):
            w, h = rnd.randrange(100, 400), rnd.randrange(20, 80)
            px = bytes(rnd.choice((0, 0, 0, 1, 2, 3)) for _ in range(w * h))
            cue = vsubs.Cue(1.0, 2.0, vspu.Overlay(w, h, px), x=100, y=300)
            if subtitles._short_pad(len(vsubs.unit(cue))):
                return cue
        self.fail("no unit of the short size found")

    def packets(self, cue):
        from oncemore._vendor.vtskit import spu as vspu, subtitles as vsubs
        like = b"\x00\x00\x01\xba\x44\x00\x04\x00\x04\x01\x01\x89\xc3\xf8"
        return vspu.packs(vsubs.unit(cue), 90000, 0x20, 0, like)

    def test_short_unit_is_made_encodable(self):
        cue = self.short_cue()
        # vtskit 0.7.2 packs such a unit too (PES header stuffing; DECISIONS
        # §392); oncemore still adds the line, so its discs stay as they were
        packs, _ = self.packets(cue)
        self.assertTrue(all(len(p) == 2048 for p in packs))
        h = cue.picture.height
        cue = subtitles._encodable(cue, 480)
        self.assertGreater(cue.picture.height, h)
        packs, _ = self.packets(cue)
        self.assertTrue(all(len(p) == 2048 for p in packs))

    def test_too_big_is_a_clear_error(self):
        from oncemore._vendor.vtskit import spu as vspu, subtitles as vsubs
        rnd = random.Random(7)
        px = bytes(rnd.choice((1, 2, 3)) for _ in range(720 * 480))
        cue = vsubs.Cue(1.0, 2.0, vspu.Overlay(720, 480, px))
        with self.assertRaises(OncemoreError) as e:
            subtitles._encodable(cue, 480)
        self.assertEqual(e.exception.code, "subtitle_too_big")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs ffmpeg")
class TestMenusEstimate(unittest.TestCase):
    """5: validate says the menus will not fit before the build encodes them."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="oncemore-197-menus-")
        os.makedirs(os.path.join(cls.tmp, "media"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x240:r=25:d=2", "-c:v", "mpeg4",
                        os.path.join(cls.tmp, "media", "v.mp4")], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def project(self, seconds):
        d = {"version": 1, "disc": {"label": "MENUS", "standard": "NTSC", "aspect": "16:9",
                                    "first_play": "menu:main"},
             "titles": [{"id": "t1", "name": "T", "source": "media/v.mp4",
                         "end_action": "menu:main"}],
             "menus": [{"id": "main", "background_video": "media/v.mp4", "duration": seconds,
                        "buttons": [{"id": "p", "label": "PLAY", "x": 120, "y": 200,
                                     "action": "title:t1"}]}]}
        return P.build_project(d, os.path.join(self.tmp, "project.oncemore.json"))

    def test_long_motion_menu_is_refused_by_validate(self):
        with self.assertRaises(ProjectError) as e:
            B.inspect(self.project(1800), prepare=False)
        codes = [i.get("code") for i in e.exception.issues]
        self.assertIn("menus_too_big", codes)

    def test_short_motion_menu_passes(self):
        B.inspect(self.project(600), prepare=False)


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class TestSubEditorRace(unittest.TestCase):
    """6: editing chapter names on a title with subtitles throws nothing."""

    def test_no_page_error(self):
        d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-197-gui-"))
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        status, _ = s.call("/api/new", "POST", {"sample": True})
        self.assertEqual(status, 200)
        with open(os.path.join(d, "media", "a.srt"), "w", encoding="utf-8") as f:
            f.write("1\n00:00:01,000 --> 00:00:02,000\nhello\n")
        path = os.path.join(d, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["titles"][0]["subtitles"] = [{"file": "media/a.srt"}]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception:
                exe = _chromium()
                if not exe:
                    self.skipTest("no Chromium for Playwright")
                browser = pw.chromium.launch(executable_path=exe)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{s.base}/#token={s.app.token}")
            item = page.locator(".nav-item[data-view=title][data-id=t1]")
            item.wait_for(timeout=60000)
            item.click()
            page.locator("#sub-editor #sub-add").wait_for(timeout=30000)
            for i in range(3):
                page.fill(f"[data-ch-name='{i}']", f"Name {i}")
                page.press(f"[data-ch-name='{i}']", "Tab")
            page.fill("[data-cmn=margin]", "90")
            page.press("[data-cmn=margin]", "Tab")
            time.sleep(2)
            page.locator("#sub-editor #sub-add").wait_for(timeout=30000)
            browser.close()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
