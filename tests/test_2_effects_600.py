"""A light, a soft shadow and colours from top to foot on a menu's text, and a light round the selected button of a
Blu-ray menu (DECISIONS §600). Needs ffmpeg, and Playwright for the page's part."""

import glob
import re
import subprocess
import unittest

from oncemore import tools

from .engine20 import main
from .test_2_overlap_576 import LONE, ROW, Overlap

WORDS = {"text": "SAMPLE", "x": 80, "y": 60, "size": 60, "color": "#FFFFFF"}
GLOW = {"color": "#3FA9FF"}


class Pictures(Overlap):
    def menu(self, fmt="dvd", texts=(WORDS,), buttons=ROW[1:], **menu):
        d = self.disc(buttons, texts)
        p = self.read(d)
        p["disc"]["format"] = fmt
        p["menus"][0].update(background_color="#000000", **menu)
        self.write(d, p)
        return d

    def picture(self, d, *args):
        """(w, h, its pixels) of the menu as the disc shows it."""
        png = d + "/menu.png"
        self.cli("preview-menu", d, "--menu", "top", *args, "-o", png)
        size = subprocess.run([tools.find("ffprobe"), "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", png],
                              capture_output=True, text=True, check=True).stdout.split(",")
        w, h = (int(x) for x in size)
        px = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", png, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        return w, h, px

    def part(self, pic, box):
        """The pixels of a box in the menu's own 720 x 480."""
        w, h, px = pic
        x0, y0, x1, y1 = (box[0] * w // 720, box[1] * h // 480, box[2] * w // 720, box[3] * h // 480)
        return [tuple(px[(y * w + x) * 3:(y * w + x) * 3 + 3]) for y in range(y0, y1) for x in range(x0, x1)]


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestOnTheDisc(Pictures):
    AROUND = (60, 40, 420, 150)

    def test_a_light(self):
        for fmt in ("dvd", "bluray"):
            with self.subTest(fmt):
                plain, lit = (self.picture(self.menu(fmt, [{**WORDS, **more}])) for more in ({}, {"glow": GLOW}))
                was, now = self.part(plain, self.AROUND), self.part(lit, self.AROUND)
                blue = lambda l: [c for c in l if c[2] > c[0] + 40]
                self.assertEqual(len(blue(was)), 0)
                self.assertGreater(len(blue(now)), len(now) // 10)
                # it fades: more than a few levels of it
                self.assertGreater(len({c[2] // 8 for c in blue(now)}), 12)
                # the letters are as white as they were
                self.assertGreaterEqual(sum(min(c) > 220 for c in now), sum(min(c) > 220 for c in was))
                # and all else is as it was
                self.assertEqual(self.part(plain, (0, 240, 720, 480)), self.part(lit, (0, 240, 720, 480)))

    def test_its_size_and_strength(self):
        count = lambda glow: sum(c[2] > c[0] + 40 for c in self.part(self.picture(self.menu(texts=[{**WORDS, "glow": {**GLOW, **glow}}])), self.AROUND))
        usual = count({})
        self.assertGreater(count({"size": 32}), usual * 1.2)
        self.assertLess(count({"strength": 0.2}), usual)

    def test_a_soft_shadow(self):
        look = {"shadow": "#FF0000", "shadow_offset": 0}
        hard, soft = (self.part(self.picture(self.menu(texts=[{**WORDS, **look, **more}])), self.AROUND) for more in ({}, {"shadow_blur": 10}))
        red = lambda l: [c for c in l if c[0] > c[1] + 30]
        self.assertGreater(len(red(soft)), len(red(hard)) * 2)
        # one blurred by nothing is the shadow it always was
        none = self.part(self.picture(self.menu(texts=[{**WORDS, **look, "shadow_blur": 0}])), self.AROUND)
        self.assertEqual(none, hard)

    def test_colours_from_top_to_foot(self):
        for fmt in ("dvd", "bluray"):
            with self.subTest(fmt):
                w, h, px = self.picture(self.menu(fmt, [{**WORDS, "text": "HHHH", "gradient": ["#FF0000", "#0000FF"]}]))
                rows = []
                for y in range(h):
                    on = [px[(y * w + x) * 3:(y * w + x) * 3 + 3] for x in range(80 * w // 720, 300 * w // 720) if y < h // 3]
                    on = [c for c in on if max(c[0], c[2]) > 90]
                    if len(on) > w // 40:
                        rows.append((sum(c[0] for c in on) / len(on), sum(c[2] for c in on) / len(on)))
                self.assertGreater(len(rows), h * 30 // 480)
                (r0, b0), (r1, b1), mid = rows[1], rows[-2], rows[len(rows) // 2]
                self.assertGreater(r0, b0 + 120)
                self.assertGreater(b1, r1 + 120)
                self.assertLess(abs(mid[0] - mid[1]), 90, rows)

    def test_what_has_none_is_as_it_was(self):
        """Texts beside one with an effect are drawn as they are without it."""
        other = {**WORDS, "text": "BESIDE", "y": 220, "outline": "#FF0000", "shadow": "#00FF00B0"}
        a, b = (self.picture(self.menu(texts=[{**WORDS, **more}, other])) for more in ({}, {"glow": GLOW}))
        self.assertEqual(self.part(a, (0, 200, 720, 480)), self.part(b, (0, 200, 720, 480)))

    def test_on_text_that_comes_in(self):
        """A text that moves in and fades in has its light with it, at the end as where nothing moves."""
        still = self.menu(texts=[{**WORDS, "glow": GLOW}])
        d = self.menu(duration=3, texts=[{**WORDS, "glow": GLOW, "animate": {"start": 0.5, "duration": 1, "dy": 60, "fade": True}}])
        self.cli("build", d, "-o", d + "/out", "--fast", "--no-try")
        vob, = glob.glob(d + "/out/VIDEO_TS/VTS_01_0.VOB")
        frame = lambda t: (720, 480, self.ffmpeg("-ss", t, "-i", vob, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"))
        blue = lambda pic: sum(c[2] > c[0] + 40 for c in self.part(pic, self.AROUND))
        self.assertEqual(blue(frame(0.2)), 0)
        self.assertLess(abs(blue(frame(2.5)) - blue(self.picture(still))), blue(self.picture(still)) // 5)

    def test_what_is_refused(self):
        for look, at in (({"glow": {"color": "blue"}}, "glow"), ({"glow": {}}, "glow"), ({"gradient": ["#FFFFFF"]}, "gradient"), ({"gradient": ["#FFFFFF"] * 6}, "gradient"),
                         ({"shadow_blur": -1}, "shadow_blur")):
            with self.subTest(look):
                r = self.cli("validate", self.menu(texts=[{**WORDS, **look}]), ok=False)
                self.assertIn(at, r.stdout + r.stderr)


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestTheSelectedButton(Pictures):
    LOOK = {"highlight_color": "#FF0000", "select_color": "#00FF00", "highlight_glow": 14}
    # The nearest pair limits the glow on the whole menu. The system font on a
    # Mac makes the original overlap example too tight even for the bare frame.
    BUTTONS = [dict(b, x=x, font="media/" + LONE, highlight="frame") for b, x in zip(ROW[1:], (410, 570))]
    LEFT, RIGHT = (375, 310, 545, 400), (550, 310, 700, 400)

    def red(self, d, box, *args):
        return [c for c in self.part(self.picture(d, *args), box) if c[0] > c[1] + 30 and c[0] > c[2] + 30]

    def test_it_shines_on_a_blu_ray(self):
        dim, lit = (self.menu("bluray", (), self.BUTTONS, **{**self.LOOK, "highlight_glow": n}) for n in (0, 14))
        args = ("--button", "making", "--state", "highlight")
        self.assertGreater(len(self.red(lit, self.LEFT, *args)), len(self.red(dim, self.LEFT, *args)) * 2)
        # the one beside it is not lit, whatever the light's reach: it ends before
        self.assertEqual(self.red(lit, self.RIGHT, *args), [])
        wide = self.menu("bluray", (), self.BUTTONS, **dict(self.LOOK, highlight_glow=720))
        self.cli("validate", wide)
        self.assertGreaterEqual(len(self.red(wide, self.LEFT, *args)), len(self.red(lit, self.LEFT, *args)))
        self.assertEqual(self.red(wide, self.RIGHT, *args), [])
        # nor is there any before it is chosen
        self.assertEqual(self.red(lit, self.LEFT, "--button", "making", "--state", "normal"), [])
        self.cli("validate", lit)

    def test_a_dvd_is_as_it_was(self):
        args = ("--button", "making", "--state", "highlight")
        a, b = (self.picture(self.menu("dvd", (), self.BUTTONS, **{**self.LOOK, "highlight_glow": n}), *args) for n in (0, 14))
        self.assertEqual(a, b)

    def test_it_shines_on_the_web(self):
        """The web version of a DVD's project too: a browser has every colour."""
        for n, few in ((0, True), (14, False)):
            d = self.menu("dvd", (), self.BUTTONS, **{**self.LOOK, "highlight_glow": n})
            self.cli("build", d, "-o", d + "/web", "--format", "web", "--fast")
            alpha = self.ffmpeg("-i", d + "/web/menus/top-highlight.png", "-vf", "format=rgba,alphaextract", "-f", "rawvideo", "-pix_fmt", "gray", "-")
            self.assertEqual(len(set(alpha)) < 4, few, sorted(set(alpha)))

    def test_local_frame_glow_does_not_take_the_letter_colour(self):
        buttons = [dict(b, state_colors=dict(highlight_frame=c, highlight_text="#00FF00")) for b, c in zip(self.BUTTONS, ["#FF0000", "#0000FF"])]
        d = self.menu("bluray", (), buttons, highlight_glow=16, highlight_text_color="#FFFFFF", normal_color="#888888", normal_width=1, highlight_width=4)
        self.cli("build", d, "-o", d + "/web", "--format", "web", "--fast")
        px = self.ffmpeg("-i", d + "/web/menus/top-highlight.png", "-f", "rawvideo", "-pix_fmt", "rgba", "-")
        rgba = set(zip(*[px[i::4] for i in range(4)]))
        self.assertIn((0, 255, 0, 255), rgba)
        for rgb in [(255, 0, 0), (0, 0, 255)]:
            self.assertGreater(len({c[3] for c in rgba if c[:3] == rgb}), 4)

    def test_letters_alone(self):
        buttons = [{**b, "highlight": "text"} for b in self.BUTTONS]
        args = ("--button", "making", "--state", "highlight")
        dim, lit = (self.menu("bluray", (), buttons, **{**self.LOOK, "highlight_glow": n}) for n in (0, 14))
        self.assertGreater(len(self.red(lit, self.LEFT, *args)), len(self.red(dim, self.LEFT, *args)) * 2)


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestOnThePage(Pictures):
    def open(self, page, menu=False):
        page.wait_for_function("() => S.project?.menus?.length === 1")
        page.evaluate("""(menu) => { LANG = 'ja'; select('menu', 'top'); if (!menu) { S.element = { kind: 'text', i: 0 }; S.sels = [S.element]; } renderAll(); }""", menu)
        page.locator(".stage .el").first.wait_for()

    def text(self, page, i=0):
        return page.evaluate(f"S.project.menus[0].texts[{i}]")

    def edge(self, page):
        """What is drawn behind the letters of the text on the stage."""
        return page.evaluate("""() => { const e = document.querySelector(".stage .el:not(.button)"), all = [e, ...e.querySelectorAll('*')];
          return all.flatMap((x) => [getComputedStyle(x).textShadow, getComputedStyle(x, '::before').textShadow]).filter((x) => x && x !== 'none').join(' '); }""")

    def test_one_press(self):
        d = self.menu()
        with self.page(self.serve(d), "ja-JP") as page:
            self.open(page)
            looks = page.get_by_role("group", name="ひと押しの見た目").get_by_role("button")
            self.assertEqual([x.split()[-1] for x in looks.all_inner_texts()], ["なし", "ネオン", "影", "金", "銀"])
            on = lambda: page.locator(".fx-looks button[aria-pressed='true'] span").all_inner_texts()
            self.assertEqual(on(), ["なし"])
            looks.filter(has_text="ネオン").click()
            page.wait_for_function("() => S.project.menus[0].texts[0].glow")
            self.assertEqual(self.text(page), {**WORDS, "glow": GLOW})
            self.assertEqual(on(), ["ネオン"])
            self.assertIn("rgba(63, 169, 255", self.edge(page))
            # another in its place, not beside it
            looks.filter(has_text="金").click()
            page.wait_for_function("() => S.project.menus[0].texts[0].gradient")
            now = self.text(page)
            self.assertNotIn("glow", now)
            self.assertEqual((len(now["gradient"]), now["shadow_blur"]), (4, 6))
            self.assertIn("linear-gradient", page.evaluate("""() => [...document.querySelectorAll(".stage .el:not(.button) .set")].map((x) => getComputedStyle(x).backgroundImage).join()"""))
            self.saved(page)
            self.cli("validate", d)
            page.evaluate("() => undo()")
            page.wait_for_function("() => S.project.menus[0].texts[0].glow && !S.project.menus[0].texts[0].gradient")
            looks.filter(has_text="なし").click()
            page.wait_for_function("() => !S.project.menus[0].texts[0].glow")
            self.assertEqual(self.text(page), WORDS)
            self.saved(page)
        self.assertEqual(self.read(d)["menus"][0]["texts"], [WORDS])

    def test_each_by_itself(self):
        with self.page(self.serve(self.menu()), "ja-JP") as page:
            self.open(page)
            put = lambda k, v: (page.locator(f"#inspector [data-fx='{k}']").fill(str(v)), page.locator(f"#inspector [data-fx='{k}']").dispatch_event("change"))
            # the size alone turns the light on, in the colour shown
            put("glow_size", 24)
            page.wait_for_function("() => S.project.menus[0].texts[0].glow?.size === 24")
            self.assertEqual(self.text(page)["glow"], {**GLOW, "size": 24})
            put("strength", 40)
            page.wait_for_function("() => S.project.menus[0].texts[0].glow?.strength === 0.4")
            page.locator("#inspector [data-fx-on='glow']").uncheck()
            page.wait_for_function("() => !S.project.menus[0].texts[0].glow")
            page.locator("#inspector [data-fx-on='gradient']").check()
            page.wait_for_function("() => S.project.menus[0].texts[0].gradient")
            put("ramp1", "#112233")
            page.wait_for_function("() => S.project.menus[0].texts[0].gradient[1] === '#112233'")
            # how soft a shadow is stands beside a shadow only
            self.assertEqual(page.locator("#inspector [data-fx='blur']").count(), 0)
            page.evaluate("() => commit((p) => { p.menus[0].texts[0].shadow = '#000000B0'; })")
            put("blur", 9)
            page.wait_for_function("() => S.project.menus[0].texts[0].shadow_blur === 9")
            self.assertEqual(self.text(page)["shadow"], "#000000B0")

    def test_several_at_once(self):
        with self.page(self.serve(self.menu(texts=[WORDS, {**WORDS, "y": 180}])), "ja-JP") as page:
            self.open(page)
            page.evaluate("() => { S.sels = [{ kind: 'text', i: 0 }, { kind: 'text', i: 1 }]; S.element = S.sels[1]; renderMain(); renderInspector(); }")
            page.get_by_role("button", name="ネオン").click()
            page.wait_for_function("() => S.project.menus[0].texts.every((x) => x.glow)")
            page.evaluate("() => undo()")
            page.wait_for_function("() => S.project.menus[0].texts.every((x) => !x.glow)")

    def test_exact_colour_and_gradient_survive_reopening(self):
        d = self.menu()
        with self.page(self.serve(d), "ja-JP") as page:
            self.open(page)
            page.locator('[data-fx-look="neon"]').click()
            code = page.locator('.clr:has([data-fx="glow"]) .clr-text')
            code.fill("#34567881")
            code.press("Enter")
            page.wait_for_function("() => S.project.menus[0].texts[0].glow.color === '#34567881'")
            pct = page.locator("[data-fx-pct]")
            pct.fill("63")
            pct.press("Tab")
            page.wait_for_function("() => S.project.menus[0].texts[0].glow.strength === 0.63")
            for n in range(3, 6):
                page.locator("[data-fx-add]").click()
                page.wait_for_function("n => S.project.menus[0].texts[0].gradient?.length === n", arg=n)
            self.assertEqual(page.locator("[data-fx-add]").count(), 0)
            page.locator("[data-fx-drop]").click()
            page.wait_for_function("() => S.project.menus[0].texts[0].gradient?.length === 4")
            self.saved(page)
            page.reload()
            self.open(page)
            self.assertEqual(code.input_value(), "#34567881")
            self.assertEqual(pct.input_value(), "63")
            self.assertEqual(page.locator(".fx-stop").count(), 4)
        self.cli("validate", d)

    def test_size_alone_keeps_individual_glow_colours_and_strengths(self):
        a, b = dict(color="#2288FF7F", strength=0.371), dict(color="#FF9900", strength=0.7)
        with self.page(self.serve(self.menu(texts=[dict(WORDS, glow=a), dict(WORDS, y=186, glow=b)]))) as page:
            self.open(page)
            page.evaluate("""() => { S.sels = [{kind: 'text', i: 0}, {kind: 'text', i: 1}];
                S.element = S.sels[1]; renderMain(); renderInspector(); }""")
            size = page.locator('#inspector [data-fx="glow_size"]')
            size.fill("18")
            size.press("Tab")
            page.wait_for_function("() => S.project.menus[0].texts.every(x => x.glow?.size === 18)")
            self.assertEqual([self.text(page, i)["glow"] for i in range(2)], [dict(a, size=18), dict(b, size=18)])

    def test_no_word_of_its_fields_is_broken(self):
        with self.page(self.serve(self.menu(texts=[{**WORDS, "shadow": "#000000", "glow": GLOW}])), "ja-JP") as page:
            self.open(page)
            for lang in ("ja", "en"):
                with self.subTest(lang):
                    page.evaluate("(l) => { LANG = l; renderAll(); }", lang)
                    self.assertEqual(page.evaluate("""() => [...document.querySelectorAll('#inspector label:has([data-fx], [data-fx-on]) > span:first-child, .fx-looks span')].filter((x) => {
                      const r = document.createRange(); r.selectNodeContents(x); const tops = new Set([...r.getClientRects()].filter((q) => q.width > 4).map((q) => Math.round(q.top / 12)));
                      return tops.size > 1 || x.scrollWidth > x.clientWidth + 1; }).map((x) => x.innerText)"""), [])

    def test_the_light_of_the_selected_button(self):
        """Where a DVD's menu asks for it, the page says at once that a DVD cannot show it."""
        for fmt in ("dvd", "bluray"):
            d = self.menu(fmt, (), [{**b, "highlight": "frame"} for b in ROW[1:]], normal_color="#FFFFFF", highlight_text_color="#FEF5CD")
            with self.subTest(fmt), self.page(self.serve(d), "ja-JP") as page:
                self.open(page, menu=True)
                field = page.locator("#inspector [data-k='highlight_glow']")
                field.fill("14")
                field.dispatch_event("change")
                page.wait_for_function("() => S.project.menus[0].highlight_glow === 14")
                self.assertEqual(page.locator("#inspector [data-no-glow]").count(), 1 if fmt == "dvd" else 0)
                shine = page.evaluate("""() => [...document.querySelectorAll('.stage .el.button.framed')].map((x) => getComputedStyle(x, '::after').boxShadow)""")
                self.assertEqual([not re.fullmatch(r"none|(rgba\(0, 0, 0, 0\) 0px 0px 0px 0px( inset)?(, )?)+", x) for x in shine], [fmt != "dvd", False], shine)
                self.saved(page)
                self.cli("validate", d)


if __name__ == "__main__":
    main()
