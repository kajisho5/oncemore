"""A button shown as chosen by its text alone, whose thumbnail is not in its area; a frame round the one chosen on what
is made new; a thumbnail and its text moved each by itself (DECISIONS §577). Needs ffmpeg, and Playwright for the page's
part."""

import json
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

    def test_without_a_thumbnail_the_same_as_its_shape(self):
        plain = [{k: v for k, v in ROW[0].items() if k != "thumbnail"}, *ROW[1:]]
        (_, text), (_, shape) = (self.areas([{**plain[0], "highlight": k}, *plain[1:]]) for k in ("text", "shape"))
        self.assertEqual(text, shape)

    def test_not_for_a_picture(self):
        d = self.disc([{**ROW[1], "highlight": "text", "image": "media/x.png"}])
        self.ffmpeg("-f", "lavfi", "-i", "color=red:s=80x40", "-frames:v", "1", d + "/media/x.png")
        r = self.cli("validate", d, ok=False)
        self.assertIn('menus[0].buttons[0].highlight: "text" is for text buttons', r.stdout + r.stderr)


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
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight_area && S.routing[routingKey(curMenu())]")
            self.assertEqual(page.locator("#both-in-one .hint").inner_text(), "選んだときは、文字のまわりに枠が出ます。")
            self.assertEqual(page.locator("#both-in-one button").all_inner_texts(), ["文字だけ（枠なし）にする"])
            page.locator("#both-in-one button").click()
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight")
            self.frameless(page)

    def test_from_the_list(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.locator(PIC).click()
            self.assertEqual(page.locator(f"{KIND} option").all_inner_texts(), ["周りに枠", "文字だけ（枠なし）", "下線", "描いた図形"])
            page.locator(KIND).select_option(label="文字だけ（枠なし）")
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight")
            self.frameless(page)
            # another kind takes the picture in again, and the notice says so with both ways out
            page.locator(KIND).select_option(label="周りに枠")
            page.locator("#both-fix").wait_for()
            self.assertEqual(page.locator("#both-in-one button").all_inner_texts(), ["文字のまわりだけにする", "文字だけ（枠なし）にする"])
            # one with no thumbnail keeps what older versions read, and gets the other as it is given one
            page.locator(".stage .el.button[data-i='1']").click()
            page.wait_for_function("() => S.element?.i === 1")
            page.locator(KIND).select_option(label="文字だけ（枠なし）")
            page.wait_for_function("() => S.project.menus[0].buttons[1].highlight === 'shape'")
            page.locator("#th-on").check()
            page.wait_for_function("() => S.project.menus[0].buttons[1].highlight === 'text'")
            self.assertEqual(page.locator(f"{KIND} option:checked").inner_text(), "文字だけ（枠なし）")

    def test_a_picture_alone_has_a_frame(self):
        bare = {"id": "bare", "x": 60, "y": 100, "action": "title:t1", "thumbnail": {"x": 60, "y": 100, "w": 160, "h": 107}}
        with self.page(self.serve(self.disc([*ROW, bare])), "ja-JP") as page:
            self.open(page)
            page.locator(".stage .thumb-pv[data-thumb='3']").click()
            page.wait_for_function("() => S.element?.i === 3")
            self.assertEqual(page.locator(f"{KIND} option").all_inner_texts(), ["周りに枠", "描いた図形"])
            self.assertEqual(page.locator(f"{KIND} option:checked").inner_text(), "周りに枠")


class TestNewOnes(OnThePage):
    def test_a_frame_round_the_one_chosen(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            # a button put on a menu made before: a frame, and those beside it as they were
            page.evaluate("() => addMenuButton()")
            page.wait_for_function("() => S.project.menus[0].buttons.length === 4")
            self.assertEqual(self.b(page, 3)["highlight"], "frame")
            self.assertEqual(page.evaluate("S.project.menus[0].buttons.slice(0, 3)"), ROW)
            self.assertEqual(page.locator(f"{KIND} option:checked").inner_text(), "周りに枠")
            # a new menu says it for all of its buttons
            page.evaluate("() => addBlankMenu('second')")
            page.wait_for_function("() => S.project.menus.length === 2 && S.sel.id === 'second'")
            page.evaluate("() => addMenuButton()")
            page.wait_for_function("() => S.project.menus[1].buttons.length === 2")
            m = page.evaluate("S.project.menus[1]")
            self.assertEqual(m["highlight_style"], "frame")
            self.assertNotIn("normal_color", m)                  # (nothing on those not chosen)
            self.assertFalse([b for b in m["buttons"] if "highlight" in b])
            page.locator(".stage .el.button.framed").wait_for()
            self.assertEqual(page.locator(".stage .el.button.framed").count(), 1)
            # the disc's theme says how: it is left to it
            page.evaluate("() => { commit((p) => { p.disc.theme = { highlight_style: 'underline' }; }); addBlankMenu('third'); }")
            page.wait_for_function("() => S.project.menus.length === 3")
            self.assertNotIn("highlight_style", page.evaluate("S.project.menus[2]"))

    def test_from_a_template(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            page.evaluate("() => { S.rightTab = 'library'; renderLibrary(); }")
            page.locator("#library [data-tpl='classic']").evaluate("(e) => e.click()")
            page.wait_for_function("() => S.project.menus.length === 2")
            self.assertEqual(page.evaluate("S.project.menus[1].highlight_style"), "frame")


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
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight_area")
            a = self.b(page)["highlight_area"]
            self.drag(page, WORDS, 0, 50)
            page.wait_for_function("() => S.project.menus[0].buttons[0].y !== 342")
            b = self.b(page)
            self.assertEqual((b["highlight_area"]["y"] - a["y"], b["thumbnail"]["y"]), (b["y"] - 342, 100))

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
