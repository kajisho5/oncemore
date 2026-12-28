"""A button lit by its text alone, or by a frame round its text as large as the other buttons' frames, whose thumbnail is
not in its area; a frame round every button of a new menu; a thumbnail and its text moved each by itself (DECISIONS
§577). Needs ffmpeg, and Playwright for the page's part."""

import json
import subprocess
import unittest

from oncemore import tools

from .engine20 import main
from .test_2_overlap_576 import ROW, Overlap

NOTICE = "このボタンの範囲は、サムネイルと文字をまとめて囲みます。「MAKING」と「EXTRA」に重なっています。"
KIND = "#inspector select[data-k='highlight']"
PIC, WORDS = ".stage .thumb-pv[data-thumb='0']", ".stage .el.button[data-i='0']"


def lit(kind):
    return [{**ROW[0], "highlight": kind}, *ROW[1:]]


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestTheArea(Overlap):
    def areas(self, buttons, fmt="dvd"):
        d = self.disc(buttons)
        p = self.read(d)
        p["disc"]["format"] = fmt
        self.write(d, p)
        code, r = self.serve(d).call("/api/routing", "POST", {"project": p, "menu": "top"})
        self.assertEqual(code, 200, r)
        w, h = r["storage"]
        return d, {b["id"]: [b["rect"][0] * 720 / w, b["rect"][1] * 480 / h, b["rect"][2] * 720 / w, b["rect"][3] * 480 / h] for b in r["buttons"]}

    def test_text_alone_leaves_the_thumbnail_out(self):
        for fmt in ("dvd", "bluray"):
            with self.subTest(fmt):
                d, a = self.areas(lit("text"), fmt)
                self.assertGreater(a["play"][1], 330)               # (the thumbnail is at 100 to 296)
                self.assertLess(a["play"][2], a["making"][0])
                self.cli("validate", d)
                # as it always was: its letters lit, and the thumbnail in its area
                d, a = self.areas(lit("shape"), fmt)
                self.assertLess(a["play"][1], 101)
                self.assertGreater(a["play"][2], a["extra"][0])
                r = self.cli("validate", d, ok=False)
                self.assertIn("overlap", r.stdout + r.stderr)

    def test_a_frame_round_the_text_leaves_it_out_too(self):
        for fmt in ("dvd", "bluray"):
            with self.subTest(fmt):
                d, a = self.areas(lit("text_frame"), fmt)
                self.assertGreater(a["play"][1], 330)
                self.assertLess(a["play"][2], a["making"][0])
                self.cli("validate", d)
                d, a = self.areas(lit("frame"), fmt)
                self.assertLess(a["play"][1], 101)

    def test_without_a_thumbnail_the_same_as_its_shape(self):
        plain = [{k: v for k, v in ROW[0].items() if k != "thumbnail"}, *ROW[1:]]
        (_, text), (_, shape) = (self.areas([{**plain[0], "highlight": k}, *plain[1:]]) for k in ("text", "shape"))
        self.assertEqual(text, shape)

    def test_as_large_as_the_other_frames(self):
        """The disc's own picture: the frame round the text of a button with a thumbnail and that of one without, drawn
        for the same words, are the same to the pixel, chosen or not; nothing is drawn round the thumbnail."""
        words = [{**ROW[0], "label": "MENU", "highlight": "text_frame"}, {**ROW[1], "label": "MENU", "highlight": "frame"}]
        for fmt in ("dvd", "bluray"):
            d = self.disc(words)
            p = self.read(d)
            p["disc"]["format"] = fmt
            p["menus"][0].update(normal_color="#00FF00", highlight_color="#FF0000", background_color="#000000")
            self.write(d, p)
            for state, red in (("normal", ()), ("highlight", (0,))):
                with self.subTest(fmt, state=state):
                    png = d + "/menu.png"
                    self.cli("preview-menu", d, "--menu", "top", "--button", "play", "--state", state, "-o", png)
                    w, h = (int(x) for x in subprocess.run([tools.find("ffprobe"), "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", png], capture_output=True, text=True, check=True).stdout.split(","))
                    px = subprocess.run([tools.find("ffmpeg"), "-v", "error", "-i", png, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
                    # (left of 460 and right of it; what is seen in the thumbnail is not counted, what is round it is)
                    lit_at = lambda i, c: {(x, y) for y in range(h) for x in range(w * (460 if i else 0) // 720, w * (720 if i else 460) // 720)
                                           if px[(y * w + x) * 3 + c] > 150 and px[(y * w + x) * 3 + 1 - c] < 90
                                           and not (352 * w <= x * 720 <= 644 * w and 100 * h <= y * 480 <= 296 * h)}
                    box = [[f(q[k] for q in lit_at(i, 0 if i in red else 1)) for f in (min, max) for k in (0, 1)] for i in (0, 1)]
                    (ax, ay, bx, by), (cx, cy, dx, dy) = box
                    self.assertGreater(ay, h * 330 // 480)                                  # (none round the thumbnail)
                    self.assertEqual((ay, by, bx - ax), (cy, dy, dx - cx), box)

    def test_not_for_a_picture(self):
        for kind in ("text", "text_frame"):
            d = self.disc([{**ROW[1], "highlight": kind, "image": "media/x.png"}])
            self.ffmpeg("-f", "lavfi", "-i", "color=red:s=80x40", "-frames:v", "1", d + "/media/x.png")
            r = self.cli("validate", d, ok=False)
            self.assertIn(f'menus[0].buttons[0].highlight: "{kind}" is for text buttons', r.stdout + r.stderr)


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class OnThePage(Overlap):
    def open(self, page):
        page.wait_for_function("() => S.project?.menus?.length === 1")
        page.evaluate("() => { LANG = 'ja'; S.snap = false; S.snapGuides = false; select('menu', 'top'); renderAll(); }")
        page.locator(f"{PIC} img").wait_for()

    def b(self, page, i=0):
        return page.evaluate(f"S.project.menus[0].buttons[{i}]")

    def apart(self, page):
        """The areas do not overlap, as the engine lays them out."""
        page.wait_for_function("() => S.routing[routingKey(curMenu())]?.buttons?.length === S.project.menus[0].buttons.length")
        self.assertEqual(page.locator(".stage .overlap").count(), 0)

    def frameless(self, page):
        self.assertEqual(self.b(page).get("highlight"), "text")
        self.assertNotIn("highlight_area", self.b(page))
        self.apart(page)
        # its letters are lit; no frame on them, none on the picture, no drawn one
        self.assertEqual(page.locator(f"{WORDS}.framed, {PIC}.lit, .stage .hl-area").count(), 0)
        self.assertEqual(page.locator(f"{KIND} option:checked").inner_text(), "文字だけ（枠なし）")

    def drag(self, page, sel, dx, dy, key=None):
        k = page.evaluate("() => { const r = document.querySelector('#stage').getBoundingClientRect(); return [r.width / 720, r.height / 480]; }")
        r, m = page.locator(sel).bounding_box(), page.mouse
        x, y = r["x"] + r["width"] / 2, r["y"] + r["height"] / 2
        if key:
            page.keyboard.down(key)
        m.move(x, y)
        m.down()
        m.move(x + dx * k[0], y + dy * k[1], steps=6)
        m.up()
        if key:
            page.keyboard.up(key)

    def at(self, page, i=0):
        b = self.b(page, i)
        return [b["x"], b["y"], b["thumbnail"]["x"], b["thumbnail"]["y"]]


class TestNoFrame(OnThePage):
    def test_one_press_from_the_notice(self):
        d = self.disc()
        with self.page(self.serve(d), "ja-JP") as page:
            self.open(page)
            page.locator(PIC).click()
            page.locator("#both-in-one .hint").wait_for()
            self.assertEqual(page.locator("#both-in-one .hint").inner_text(), NOTICE)
            page.get_by_role("button", name="文字だけ（枠なし）にする").click()
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight")
            self.frameless(page)
            self.assertEqual(page.locator("#both-in-one").inner_text(), "")
            self.saved(page)
            self.cli("validate", d)
            page.evaluate("() => undo()")
            page.wait_for_function("() => document.querySelectorAll('.stage .overlap').length === 3")
            self.saved(page)
        self.assertEqual(self.read(d)["menus"][0]["buttons"], ROW)

    def test_one_press_from_the_frame_round_the_text(self):
        """Who took "only around its text" and wants the frame gone finds it at the same place, and nothing overlaps again."""
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.locator(PIC).click()
            page.get_by_role("button", name="文字のまわりだけにする").click()
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight === 'text_frame' && S.routing[routingKey(curMenu())]")
            self.assertEqual(page.locator("#both-in-one .hint").inner_text(), "枠は、文字のまわりだけに付きます。")
            self.assertEqual(page.locator("#both-in-one button").all_inner_texts(), ["文字だけ（枠なし）にする"])
            page.locator("#both-in-one button").click()
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight === 'text'")
            self.frameless(page)

    def test_an_outline_drawn_before_gets_the_frame_of_the_others(self):
        """What 2.3.1 made of the same button, a drawn outline larger than the frames beside it, stays as it is until
        one of the two is pressed."""
        area = {"x": 354, "y": 336, "w": 76, "h": 34, "filled": False}
        d = self.disc([{**ROW[0], "highlight_area": area}, *({**b, "highlight": "frame"} for b in ROW[1:])])
        with self.page(self.serve(d), "ja-JP") as page:
            self.open(page)
            page.locator(PIC).click()
            self.assertEqual(self.b(page)["highlight_area"], area)
            self.assertEqual(page.locator("#both-in-one .hint").inner_text(),
                             "枠は、描いた図形です。ほかのボタンの枠と大きさをそろえるときは、「文字のまわりだけにする」を押してください。")
            self.assertEqual(page.locator("#both-in-one button").all_inner_texts(), ["文字のまわりだけにする", "文字だけ（枠なし）にする"])
            page.locator("#both-fix").click()
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight === 'text_frame' && S.routing[routingKey(curMenu())]")
            self.assertNotIn("highlight_area", self.b(page))
            self.apart(page)

    def test_from_the_list(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.locator(PIC).click()
            self.assertEqual(page.locator(f"{KIND} option").all_inner_texts(), ["画像と文字に枠", "文字のまわりに枠", "文字だけ（枠なし）", "下線", "描いた図形"])
            page.locator(KIND).select_option(label="文字だけ（枠なし）")
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight")
            self.frameless(page)
            # a kind that takes the picture in again: the notice says so with both ways out
            page.locator(KIND).select_option(label="画像と文字に枠")
            page.locator("#both-fix").wait_for()
            self.assertEqual(page.locator("#both-in-one button").all_inner_texts(), ["文字のまわりだけにする", "文字だけ（枠なし）にする"])
            page.locator(KIND).select_option(label="文字のまわりに枠")
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight === 'text_frame' && S.routing[routingKey(curMenu())]")
            self.apart(page)
            # one with no thumbnail has one frame, and keeps for its text alone what older versions read, until it is given one
            page.locator(".stage .el.button[data-i='1']").click()
            page.wait_for_function("() => S.element?.i === 1")
            self.assertEqual(page.locator(f"{KIND} option").all_inner_texts(), ["周りに枠", "文字だけ（枠なし）", "下線", "描いた図形"])
            page.locator(KIND).select_option(label="文字だけ（枠なし）")
            page.wait_for_function("() => S.project.menus[0].buttons[1].highlight === 'shape'")
            page.locator("#th-on").check()
            page.wait_for_function("() => S.project.menus[0].buttons[1].highlight === 'text'")
            self.assertEqual(page.locator(f"{KIND} option:checked").inner_text(), "文字だけ（枠なし）")

    def test_a_picture_in_place_of_its_text(self):
        """A picture button has neither way: it gets the one that looks the same."""
        for kind, then in (("text", "shape"), ("text_frame", "frame")):
            d = self.disc(lit(kind)[:1])
            self.ffmpeg("-f", "lavfi", "-i", "color=red:s=80x40", "-frames:v", "1", d + "/media/x.png")
            with self.subTest(kind), self.page(self.serve(d), "ja-JP") as page:
                self.open(page)
                page.locator(WORDS).click()
                page.locator("#inspector select[data-k='image']").select_option("media/x.png")
                page.wait_for_function("() => S.project.menus[0].buttons[0].image")
                self.assertEqual(self.b(page).get("highlight"), then)
                self.saved(page)
                self.cli("validate", d)

    def test_three_frames_alike(self):
        """A thumbnail's text and two buttons beside it, in one go for the three: their frames stand at one height, as
        high and as thick, and follow the text when it changes."""
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.evaluate("""() => { commit((p) => { p.menus[0].normal_color = '#FFFFFF'; p.menus[0].buttons.forEach((b, i) => { b.label = ['MENU', 'LIVE', 'EXTRA'][i]; }); });
              S.sels = [0, 1, 2].map((i) => ({ kind: 'button', i })); S.element = S.sels[2]; renderMain(); renderInspector(); }""")
            self.assertEqual(page.locator("#ms-highlight option").all_inner_texts(), ["周りに枠", "文字のまわりに枠", "文字だけ（枠なし）", "下線", "描いた図形"])
            page.locator("#ms-highlight").select_option(label="文字のまわりに枠")
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight && S.routing[routingKey(curMenu())]")
            self.assertEqual([self.b(page, i)["highlight"] for i in range(3)], ["text_frame", "frame", "frame"])
            self.assertEqual(page.locator("#ms-highlight option:checked").inner_text(), "文字のまわりに枠")
            self.apart(page)
            self.assertEqual(page.locator(f"{PIC}.lit").count(), 0)
            look = """() => [...document.querySelectorAll('.stage .el.button.framed')].map((e) => { const r = e.getBoundingClientRect(), a = getComputedStyle(e, '::after');
              return [r.top + parseFloat(a.top), r.bottom - parseFloat(a.bottom), a.borderTopWidth, a.borderLeftWidth, r.left + parseFloat(a.left), r.right - parseFloat(a.right)]; })"""
            three = page.evaluate(look)
            self.assertEqual(len(three), 3)
            for k in range(2):
                self.assertLess(max(q[k] for q in three) - min(q[k] for q in three), 1.5, three)
            self.assertEqual(len({(q[2], q[3]) for q in three}), 1, three)
            page.evaluate("() => commit((p) => { p.menus[0].buttons[0].label = 'ME'; })")
            page.wait_for_function(f"(w) => {{ const q = ({look})()[0]; return q[5] - q[4] < w - 10; }}", arg=three[0][5] - three[0][4])

    def test_a_picture_alone_has_a_frame(self):
        bare = {"id": "bare", "x": 60, "y": 100, "action": "title:t1", "thumbnail": {"x": 60, "y": 100, "w": 160, "h": 107}}
        with self.page(self.serve(self.disc([*ROW, bare])), "ja-JP") as page:
            self.open(page)
            page.locator(".stage .thumb-pv[data-thumb='3']").click()
            page.wait_for_function("() => S.element?.i === 3")
            self.assertEqual(page.locator(f"{KIND} option").all_inner_texts(), ["周りに枠", "描いた図形"])
            self.assertEqual(page.locator(f"{KIND} option:checked").inner_text(), "周りに枠")


class TestNewOnes(OnThePage):
    def test_a_frame_round_each_of_a_new_menu(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.evaluate("() => addBlankMenu('second')")
            page.wait_for_function("() => S.project.menus.length === 2 && S.sel.id === 'second'")
            page.evaluate("() => addMenuButton()")
            page.wait_for_function("() => S.project.menus[1].buttons.length === 2")
            m = page.evaluate("S.project.menus[1]")
            self.assertEqual((m["highlight_style"], m["normal_color"]), ("frame", "#FFFFFF"))
            self.assertFalse([b for b in m["buttons"] if "highlight" in b])
            # one is chosen, the other is not: each has its frame, in its colour
            page.wait_for_function("() => document.querySelectorAll('.stage .el.button.framed').length === 2")
            colours = page.evaluate("[...document.querySelectorAll('.stage .el.button.framed')].map((e) => getComputedStyle(e, '::after').borderTopColor)")
            self.assertEqual(colours, ["rgb(255, 212, 0)", "rgb(255, 255, 255)"])
            # and what to do for no frame while not chosen is said where the kind is, and does it
            self.assertIn("「カラーセット」の「非選択時の枠の色」のチェックを外します。", page.locator("#inspector").inner_text())
            page.locator("#inspector [data-cs-on='normal_color']").uncheck()
            page.wait_for_function("() => document.querySelectorAll('.stage .el.button.framed').length === 1")
            self.assertNotIn("normal_color", page.evaluate("S.project.menus[1]"))
            # the disc's theme says how: it is left to it
            page.evaluate("() => { commit((p) => { p.disc.theme = { highlight_style: 'underline' }; }); addBlankMenu('third'); }")
            page.wait_for_function("() => S.project.menus.length === 3")
            self.assertFalse({"highlight_style", "normal_color"} & set(page.evaluate("S.project.menus[2]")))

    def test_on_a_menu_made_before_as_those_beside_it(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.evaluate("() => addMenuButton()")
            page.wait_for_function("() => S.project.menus[0].buttons.length === 4")
            self.assertNotIn("highlight", self.b(page, 3))
            self.assertEqual(page.evaluate("S.project.menus[0].buttons.slice(0, 3)"), ROW)
            self.assertNotIn("normal_color", page.evaluate("S.project.menus[0]"))
            page.evaluate("() => { commit((p) => { p.menus[0].buttons[3].highlight = 'frame'; }); addMenuButton(); }")
            page.wait_for_function("() => S.project.menus[0].buttons.length === 5")
            self.assertEqual(self.b(page, 4)["highlight"], "frame")

    def test_a_template_keeps_its_look(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.evaluate("() => { S.rightTab = 'library'; renderLibrary(); }")
            page.locator("#library [data-tpl='classic']").evaluate("(e) => e.click()")
            page.wait_for_function("() => S.project.menus.length === 2")
            self.assertFalse({"highlight_style", "normal_color"} & set(page.evaluate("S.project.menus[1]")))


class TestEachByItself(OnThePage):
    def test_dragged(self):
        with self.page(self.serve(self.disc(lit("text"))), "ja-JP") as page:
            self.open(page)
            self.assertEqual(self.at(page), [362, 342, 352, 100])      # (opened: nothing has moved)
            self.drag(page, WORDS, 0, 60)
            page.wait_for_function("() => S.project.menus[0].buttons[0].y !== 342")
            self.assertEqual(self.at(page)[2:], [352, 100])
            self.assertAlmostEqual(self.at(page)[1], 402, delta=2)
            words = self.at(page)[:2]
            self.drag(page, PIC, -80, 0)
            page.wait_for_function("() => S.project.menus[0].buttons[0].thumbnail.x !== 352")
            self.assertEqual(self.at(page)[:2], words)
            self.assertAlmostEqual(self.at(page)[2], 272, delta=2)
            # one step back each
            page.evaluate("() => { undo(); undo(); }")
            self.assertEqual(self.at(page), [362, 342, 352, 100])

    def test_the_frame_round_its_text_goes_with_the_text(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.locator(PIC).click()
            page.get_by_role("button", name="文字のまわりだけにする").click()
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight === 'text_frame'")
            a = page.locator(WORDS).bounding_box()
            self.drag(page, WORDS, 0, 50)
            page.wait_for_function("() => S.project.menus[0].buttons[0].y !== 342")
            self.assertEqual(self.b(page)["thumbnail"]["y"], 100)
            self.assertGreater(page.locator(f"{WORDS}.framed").bounding_box()["y"], a["y"] + 15)
            # (one drawn round it goes with it as well)
            page.evaluate("() => undo()")
            page.locator(KIND).select_option(label="描いた図形")
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight_area")
            a = self.b(page)
            self.drag(page, WORDS, 0, 50)
            page.wait_for_function(f"() => S.project.menus[0].buttons[0].y !== {a['y']}")
            b = self.b(page)
            self.assertEqual((b["highlight_area"]["y"] - a["highlight_area"]["y"], b["thumbnail"]["y"]), (b["y"] - a["y"], 100))

    def test_by_the_keys_and_by_numbers(self):
        with self.page(self.serve(self.disc(lit("text"))), "ja-JP") as page:
            self.open(page)
            page.locator(PIC).click()
            page.wait_for_function("() => document.querySelector('.stage .rz.off:not(.thumb)')")     # (which of the two is moved is seen)
            page.keyboard.press("Shift+ArrowUp")
            self.assertEqual(self.at(page), [362, 342, 352, 90])
            page.locator(WORDS).click()
            page.wait_for_function("() => document.querySelector('.stage .rz.thumb.off')")
            page.keyboard.press("Shift+ArrowDown")
            self.assertEqual(self.at(page), [362, 352, 352, 90])
            page.locator("#inspector input[data-k='x']").fill("380")
            page.locator("#inspector input[data-k='x']").press("Tab")
            page.wait_for_function("() => S.project.menus[0].buttons[0].x === 380")
            self.assertEqual(self.at(page), [380, 352, 352, 90])
            page.locator("#inspector input[data-th='x']").fill("300")
            page.locator("#inspector input[data-th='x']").press("Tab")
            page.wait_for_function("() => S.project.menus[0].buttons[0].thumbnail.x === 300")
            self.assertEqual(self.at(page), [380, 352, 300, 90])
            # aligned alone: the part pressed (to the safe area's left)
            page.locator(PIC).click()
            page.evaluate("() => S.stageOps.align('left')")
            page.wait_for_function("() => S.project.menus[0].buttons[0].thumbnail.x === 36")
            self.assertEqual(self.at(page), [380, 352, 36, 90])

    def test_whole_with_others_and_as_a_copy(self):
        with self.page(self.serve(self.disc(lit("text"))), "ja-JP") as page:
            self.open(page)
            page.evaluate("() => { S.sels = [{ kind: 'button', i: 0 }, { kind: 'button', i: 1 }]; S.element = S.sels[1]; renderMain(); renderInspector(); }")
            self.drag(page, WORDS, 0, 20)
            page.wait_for_function("() => S.project.menus[0].buttons[0].y !== 342")
            x, y, tx, ty = self.at(page)
            self.assertEqual((y - 342, tx), (ty - 100, 352))
            self.assertEqual(self.b(page, 1)["y"], y)
            page.evaluate("() => { S.sels = [{ kind: 'button', i: 0 }]; S.element = S.sels[0]; renderMain(); renderInspector(); }")
            self.drag(page, PIC, -100, 0, key="Alt")
            page.wait_for_function("() => S.project.menus[0].buttons.length === 4")
            c = self.at(page, 3)
            self.assertEqual(self.at(page), [x, y, tx, ty])
            self.assertEqual((c[0] - x, c[1] - y), (c[2] - tx, c[3] - ty))
            self.assertAlmostEqual(c[0] - x, -100, delta=2)

    def test_together_when_asked(self):
        d = self.disc(lit("text"))
        server = self.serve(d)
        with self.page(server, "ja-JP") as page:
            self.open(page)
            page.locator(PIC).click()
            page.get_by_label("画像と文字を一緒に動かす").check()
            self.drag(page, PIC, -40, 20)
            page.wait_for_function("() => S.project.menus[0].buttons[0].thumbnail.x !== 352")
            x, y, tx, ty = self.at(page)
            self.assertEqual((x - 362, y - 342), (tx - 352, ty - 100))
            # (kept: a choice of whoever works here, nothing in the project)
            self.assertIs(page.evaluate("store.get('thumb_together', false)"), True)
            self.saved(page)
        self.assertNotIn("together", json.dumps(self.read(d)))


if __name__ == "__main__":
    main()
