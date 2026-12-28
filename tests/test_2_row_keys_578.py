"""A row of buttons and the left and right keys (DECISIONS §578): a button put beside BACK and NEXT of a chapter menu comes
into the round the keys go, and a menu made before, whose keys pass one over, is said and put right with one press. Needs
ffmpeg, and Playwright for the page's part."""

import json
import unittest

from oncemore import tools

from .engine20 import main
from .test_2_overlap_576 import Overlap


def ring(*ids):
    return {x: {"left": ids[i - 1], "right": ids[(i + 1) % len(ids)]} for i, x in enumerate(ids)}


def last_page(row, **own):
    """The last page of a chapter menu made into one's own: two chapters, and below them a row (id, words, x), each with
    the keys `own` gives it."""
    pics = [{"id": f"c{n}", "label": f"{n}. Song", "x": x, "y": 200, "size": 18, "action": f"chapter:t1:{n}",
             "thumbnail": {"x": x, "y": 110, "w": 150, "h": 84}} for n, x in ((1, 90), (2, 280))]
    return pics + [{"id": i, "label": words, "x": x, "y": 400, "size": 26, "action": "title:t1", "highlight": "text", **({"nav": own[i]} if i in own else {})} for i, words, x in row]


BACK, PREV, NEXT = ("back", "BACK", 80), ("button5", "PREV", 400), ("next", "NEXT", 540)
PASSED = last_page((BACK, NEXT, PREV), **ring("back", "next"))
JOINED = last_page((BACK, NEXT, PREV), **ring("back", "button5", "next"))


class Row(Overlap):
    def menu(self, buttons, fmt="dvd"):
        d = self.disc(buttons)
        p = self.read(d)
        p["disc"]["format"] = fmt
        p["titles"][0]["chapters"] = [0, 1, 2]
        self.write(d, p)
        return d

    def keys(self, server, d):
        """{button: {key: where it leads}} as the disc has it."""
        code, r = server.call("/api/routing", "POST", {"project": self.read(d), "menu": "top"})
        self.assertEqual(code, 200, r)
        return {b["id"]: b["nav"] for b in r["buttons"]}


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestTheCheck(Row):
    def passed(self, buttons, fmt="dvd"):
        d = self.menu(buttons, fmt)
        code, r = self.serve(d).call("/api/menu_check", "POST", {})
        self.assertEqual((code, r["issues"]), (200, []), r)
        said = [w for w in self.cli("validate", d).stderr.splitlines() if "pass over" in w]
        self.assertEqual(len(said), len(r.get("passed", [])))
        return r.get("passed", []), said

    def test_a_button_the_keys_pass_over(self):
        for fmt in ("dvd", "bluray"):
            with self.subTest(fmt):
                (one,), (said,) = self.passed(PASSED, fmt)
                self.assertEqual(one, {"menu": "top", "button": "button5", "from": "back", "to": "next", "row": ["back", "button5", "next"]})
                self.assertIn("menu 'top': button 'button5': the left and right keys pass over it, from 'back' to 'next'", said)
                self.assertEqual(self.passed(JOINED, fmt), ([], []))

    def test_at_the_end_of_the_row(self):
        """NEXT leads round to BACK, though one stands right of it."""
        (one,), _ = self.passed(last_page((("back", "BACK", 80), ("next", "NEXT", 300), ("more", "MORE", 540)), **ring("back", "next")))
        self.assertEqual((one["button"], one["from"], one["to"], one["row"]), ("more", "next", "back", ["back", "next", "more"]))

    def test_what_is_not_said(self):
        for what, buttons in {
            "no keys of their own": last_page((BACK, PREV, NEXT)),
            "past it one way, to it the other": last_page((BACK, PREV, NEXT), back={"right": "next"}),
            "not in the row": last_page((BACK, NEXT), **ring("back", "next")) + [{"id": "high", "label": "HIGH", "x": 400, "y": 300, "action": "title:t1"}],
            "a key that leads out of the row": last_page((BACK, PREV, NEXT), back={"right": "c1"}, next={"left": "c2"}),
        }.items():
            with self.subTest(what):
                self.assertEqual(self.passed(buttons), ([], []))


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestInTheApp(Row):
    def open(self, page, n=5):
        page.wait_for_function("() => S.project?.menus?.length === 1")
        page.evaluate("() => { LANG = 'ja'; S.snap = false; S.snapGuides = false; select('menu', 'top'); renderAll(); }")
        page.wait_for_function(f"() => document.querySelectorAll('.stage .el.button').length === {n}")

    def nav(self, page):
        return page.evaluate("Object.fromEntries(S.project.menus[0].buttons.filter((b) => b.nav).map((b) => [b.id, b.nav]))")

    def drag(self, page, i, dx, dy, key=None):
        k = page.evaluate("() => { const r = document.querySelector('#stage').getBoundingClientRect(); return [r.width / 720, r.height / 480]; }")
        r, m = page.locator(f".stage .el.button[data-i='{i}']").bounding_box(), page.mouse
        x, y = r["x"] + r["width"] / 2, r["y"] + r["height"] / 2
        if key:
            page.keyboard.down(key)
        m.move(x, y)
        m.down()
        m.move(x + dx * k[0], y + dy * k[1], steps=8)
        m.up()
        if key:
            page.keyboard.up(key)

    def test_a_copy_put_between(self):
        start = last_page((BACK, NEXT), **ring("back", "next"))
        d = self.menu(start)
        server = self.serve(d)
        with self.page(server, "ja-JP") as page:
            self.open(page, 4)
            self.drag(page, 3, -150, 0, "Alt")
            page.wait_for_function("() => S.project.menus[0].buttons.length === 5")
            new = page.evaluate("S.project.menus[0].buttons[4].id")
            self.assertEqual(self.nav(page), ring("back", new, "next"))
            self.saved(page)
            keys = self.keys(server, d)
            self.assertEqual([keys["back"]["right"], keys[new]["right"], keys["next"]["left"], keys[new]["left"]], [new, "next", new, "back"])
            # moved past NEXT, taken out of the row, and back into it
            self.drag(page, 4, 260, 0)
            page.wait_for_function("() => S.project.menus[0].buttons[1 + 1].nav.left === S.project.menus[0].buttons[4].id")
            self.assertEqual(self.nav(page), ring("back", "next", new))
            self.drag(page, 4, -200, -90)
            page.wait_for_function("() => !S.project.menus[0].buttons[4].nav")
            self.assertEqual(self.nav(page), ring("back", "next"))
            # each with the one step that made it
            page.evaluate("() => { undo(); undo(); undo(); }")
            page.wait_for_function("() => S.project.menus[0].buttons.length === 4")
            self.saved(page)
        self.assertEqual(self.read(d)["menus"][0]["buttons"], start)

    def test_one_deleted_leaves_a_round(self):
        with self.page(self.serve(self.menu(JOINED)), "ja-JP") as page:
            self.open(page)
            page.locator(".stage .el.button[data-i='4']").click()
            page.keyboard.press("Delete")
            page.wait_for_function("() => S.project.menus[0].buttons.length === 4")
            self.assertEqual(self.nav(page), ring("back", "next"))

    def test_keys_a_person_set_stay(self):
        own = {**ring("back", "next"), "back": {"left": "next", "right": "c1"}}
        d = self.menu(last_page((BACK, NEXT), **own))
        with self.page(self.serve(d), "ja-JP") as page:
            self.open(page, 4)
            self.drag(page, 3, -150, 0, "Alt")
            page.wait_for_function("() => S.project.menus[0].buttons.length === 5")
            self.assertEqual(self.nav(page), own)

    def test_a_menu_made_before(self):
        d = self.menu(PASSED)
        server = self.serve(d)
        with self.page(server, "ja-JP") as page:
            self.open(page)
            says = page.locator("#assistant .as-text")
            says.filter(has_text="左右の矢印キー").wait_for()
            self.assertIn("「top」では、左右の矢印キーで「PREV」が飛ばされます。「BACK」から「NEXT」に移ります。", says.inner_text())
            self.assertIn("1", page.locator("#st-warnings").inner_text())
            # nothing is changed for having been opened or moved
            self.assertEqual(self.nav(page), ring("back", "next"))
            self.assertEqual(self.keys(server, d)["back"]["right"], "next")
            page.get_by_role("button", name="並び順につなぐ").click()
            page.wait_for_function("() => S.project.menus[0].buttons[4].nav")
            self.assertEqual(self.nav(page), ring("back", "button5", "next"))
            self.assertIn("左右の矢印キーで「PREV」に移れるようになりました。", page.locator("#assistant").inner_text())
            page.wait_for_function("() => !assistProblems(S.nav.notes).some((x) => x.row)")
            self.saved(page)
            keys = self.keys(server, d)
            self.assertEqual([keys[x][k] for x, k in (("back", "right"), ("button5", "right"), ("next", "right"), ("next", "left"), ("button5", "left"))], ["button5", "next", "back", "button5", "back"])
            # one step to take back
            page.locator("#assistant").get_by_role("button", name="取り消す").click()
            page.wait_for_function("() => !S.project.menus[0].buttons[4].nav")
            self.saved(page)
            self.assertEqual(self.read(d)["menus"][0]["buttons"], json.loads(json.dumps(PASSED)))
            # who wants it so says so once
            page.get_by_role("button", name="このままにする").click()
            page.wait_for_function("() => !assistProblems(S.nav.notes).some((x) => x.row)")
            self.assertEqual(self.nav(page), ring("back", "next"))


if __name__ == "__main__":
    main()
