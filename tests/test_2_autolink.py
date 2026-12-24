"""The flowchart's missing links, made at once (DECISIONS §569; rust/src/autolink.rs, rust/src/gui/autolink.rs,
oncemore/gui/static/app.js, "what is not connected yet")."""

import json
import os
import shutil
import tempfile
import unittest

from oncemore import silencechapters

from .test_dialogs_470 import WIDE, over
from .engine20 import Case

CHAPTERS = [{"time": 0, "name": "幕開け"}, {"time": 1, "name": "ワルツ"}]


def title(id, name, **more):
    return {"id": id, "name": name, "source": "media/a.mp4", **more}


def button(id, label, action, x=80, y=160, **more):
    return {"id": id, "label": label, "x": x, "y": y, "action": action, **more}


def menu(id, heading, *buttons, **more):
    return {"id": id, "texts": [{"text": heading, "x": 80, "y": 50, "size": 40}], "buttons": list(buttons), **more}


def project(titles, menus=(), disc=None, **more):
    p = {"version": 1, "disc": {"label": "RECITAL", "standard": "NTSC", "aspect": "16:9", **(disc or {})}, "titles": titles, **more}
    return {**p, "menus": list(menus)} if menus else p


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class Discs(Case):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.mkdtemp(prefix="oncemore-links-")
        cls.addClassCleanup(shutil.rmtree, cls.media, True)
        cls().video(os.path.join(cls.media, "a.mp4"), seconds=2, size="160x90")

    def disc(self, p):
        d = self.folder(p)
        os.makedirs(os.path.join(d, "media"))
        shutil.copy(os.path.join(self.media, "a.mp4"), os.path.join(d, "media"))
        return d

    def ask(self, server, p, lang="ja", **more):
        code, r = server.call("/api/autolink", "POST", {"project": p, "words": {"lang": lang}, **more})[:2]
        self.assertEqual(code, 200, r)
        return r

    def links(self, p, lang="ja", **more):
        """What is asked of the engine for the project: (the steps, the project with them in it)."""
        self.server = self.serve(self.disc(p))
        r = self.ask(self.server, p, lang)
        made = self.ask(self.server, p, lang, write=True, **more)
        self.made = made
        return r, made["project"]

    def warnings(self, p):
        code, r = self.server.call("/api/graph", "POST", {"project": p})[:2]
        self.assertEqual(code, 200, r)
        return [f"{n['code']} {n['path']}" for n in r["notes"] if n["level"] == "warning"]

    def finished(self, p):
        """Nothing is left to connect, and nothing on the disc is out of reach."""
        self.assertEqual(self.warnings(p), [])
        r = self.ask(self.server, p)
        self.assertEqual((r["steps"], r["left"]), ([], []))

    def rects(self, p, id):
        code, r = self.server.call("/api/preview", "POST", {"project": p, "menu": id})[:2]
        self.assertEqual(code, 200, r)
        return {b["id"]: b["rect"] for b in r["buttons"]}


def of(p, id):
    return next(m for m in p["menus"] if m["id"] == id)


def leads(p, id):
    return [(b["label"], b["action"]) for b in of(p, id)["buttons"]]


class Plans(Discs):
    def test_the_new_buttons_of_a_menu_get_the_titles(self):
        p = project([title("t1", "花のワルツ"), title("t2", "白鳥の湖"), title("t3", "くるみ割り人形")],
                    [menu("main", "発表会", *(button(f"b{i}", "BUTTON", "stop", y=160 + 60 * i) for i in range(3)))])
        r, made = self.links(p)
        self.assertEqual([(s["what"], s["was"], s["label"], s["to"], s["on"]) for s in r["steps"]],
                         [("link", "BUTTON", "花のワルツ", "title:t1", True), ("link", "BUTTON", "白鳥の湖", "title:t2", True),
                          ("link", "BUTTON", "くるみ割り人形", "title:t3", True)])
        self.assertEqual(leads(made, "main"), [("花のワルツ", "title:t1"), ("白鳥の湖", "title:t2"), ("くるみ割り人形", "title:t3")])
        # (they stand where they were put)
        self.assertEqual([(b["x"], b["y"]) for b in of(made, "main")["buttons"]], [(80, 160), (80, 220), (80, 280)])
        self.finished(made)

    def test_a_button_goes_where_its_words_say(self):
        words = [("はじめから再生", "playall"), ("曲を選ぶ", "menu:chapters_t1"), ("メイキング", "title:t2"), ("字幕なし", "subtitle:off"), ("第2部", "title:t3")]
        # (one that is to stop the disc says so, and one that says nothing is left to the person)
        rest = [("終了", "stop"), ("謎", "stop")]
        p = project([title("t1", "発表会_本番", chapters=CHAPTERS, auto_chapter_menu=True, subtitles=[{"file": "media/a.srt", "lang": "ja"}]),
                     title("t2", "2026_メイキング_最終版"), title("t3", "第２部")],
                    [menu("main", "発表会", *(button(f"b{i}", w, "stop", x=80 + 340 * (i // 4), y=130 + 60 * (i % 4)) for i, (w, _) in enumerate(words + rest)))])
        d = self.disc(p)
        with open(os.path.join(d, "media", "a.srt"), "w", encoding="utf-8") as f:
            f.write("1\n00:00:00,000 --> 00:00:01,000\nはじまり\n")
        server = self.serve(d)
        r = self.ask(server, p)
        self.assertEqual([(s["label"], s["to"]) for s in r["steps"] if s["what"] == "link"], words)
        self.assertEqual([(x["what"], x["label"]) for x in r["left"]], [("button", "謎")])
        self.assertEqual(leads(self.ask(server, p, write=True)["project"], "main")[:7], words + rest)

    def test_titles_of_one_name_in_their_order(self):
        # two buttons with one word, and more titles of that name: one each, and the rest after them
        p = project([title(f"t{i}", "ダンス") for i in (1, 2, 3)], [menu("main", "発表会", button("a", "ダンス", "stop"), button("b", "ダンス", "stop", y=220))])
        _, made = self.links(p)
        self.assertEqual(leads(made, "main"), [("ダンス", f"title:t{i}") for i in (1, 2, 3)])

    def test_what_nothing_opens_gets_a_button_in_the_list(self):
        p = project([title("t1", "本編", chapters=CHAPTERS, auto_chapter_menu=True), title("t2", "MAKING"), title("t3", "インタビュー")],
                    [menu("main", "発表会", button("play", "PLAY", "title:t1")), menu("extra", "特典", button("a", "インタビュー", "title:t3"), button("b", "戻る", "stop", y=240))])
        r, made = self.links(p)
        self.assertEqual([(s["what"], s["menu"], s["label"], s["to"]) for s in r["steps"]],
                         [("link", "extra", "戻る", "menu:main"), ("button", "main", "MAKING", "title:t2"), ("button", "main", "特典", "menu:extra"), ("button", "main", "本編のチャプター", "menu:chapters_t1")])
        self.finished(made)
        # one under the other, from the same line, as far apart each time, and none over another
        b = self.rects(made, "main")
        all_ = [b[x["id"]] for x in of(made, "main")["buttons"]]
        self.assertEqual(len(all_), 4)
        self.assertLessEqual(max(r[0] for r in all_) - min(r[0] for r in all_), 6)
        for a, c in zip(all_, all_[1:]):
            self.assertLess(a[3], c[1])
        self.assertLessEqual(all_[-1][3], 480 - 24)
        # the menus' own things are as they were
        self.assertEqual(of(made, "main")["buttons"][0], of(p, "main")["buttons"][0])
        self.assertEqual({k: v for k, v in made.items() if k != "menus"}, {k: v for k, v in p.items() if k != "menus"})

    def test_beside_play_all_the_titles_get_what_is_left(self):
        p = project([title("t1", "第1部"), title("t2", "第2部")],
                    [menu("main", "発表会", button("all", "はじめから再生", "playall"), button("a", "BUTTON", "stop", y=220), button("b", "BUTTON", "stop", y=280))])
        r, made = self.links(p)
        self.assertEqual(leads(made, "main"), [("はじめから再生", "playall"), ("第1部", "title:t1"), ("第2部", "title:t2")])
        self.finished(made)
        # with "Play all" and nothing else a menu is whole
        p["menus"][0]["buttons"] = p["menus"][0]["buttons"][:1]
        self.assertEqual(self.ask(self.server, p)["steps"], [])

    def test_only_what_was_kept_is_made(self):
        p = project([title("t1", "本編"), title("t2", "MAKING"), title("t3", "予告編")], [menu("main", "発表会", button("play", "PLAY", "title:t1"))])
        server = self.serve(self.disc(p))
        steps = self.ask(server, p)["steps"]
        made = self.ask(server, p, on=[steps[1]["id"]], write=True)["project"]
        self.assertEqual(leads(made, "main"), [("PLAY", "title:t1"), ("予告編", "title:t3")])
        self.assertEqual(self.ask(server, p, on=[], write=True)["project"], p)

    def test_a_stop_may_be_meant(self):
        p = project([title("t1", "オープニング", end_action="stop"), title("t2", "本編", end_action="stop")],
                    [menu("main", "発表会", button("play", "PLAY", "title:t2"))], {"first_play": "title:t1"})
        r, made = self.links(p)
        # an opening that stops the disc shows no menu: ticked; one that ends there on purpose, perhaps: offered
        self.assertEqual([(s["from"], s["to"], s["on"], s.get("why")) for s in r["steps"]],
                         [("title:t1", "menu:main", True, None), ("title:t2", "menu:main", False, "stops")])
        self.assertEqual([t["end_action"] for t in made["titles"]], ["menu:main", "stop"])

    def test_without_a_menu_the_titles_follow_one_another(self):
        p = project([title("t1", "第1部"), title("t2", "第2部"), title("t3", "第3部")])
        _, made = self.links(p)
        self.assertEqual([t.get("end_action") for t in made["titles"]], ["title:t2", "title:t3", None])
        self.finished(made)

    def test_a_playlist_comes_back_to_the_menu(self):
        p = project([title("t1", "第1部"), title("t2", "第2部")], [menu("main", "発表会", button("a", "第1部", "title:t1"), button("b", "第2部", "title:t2", y=220))],
                    playlists=[{"id": "all", "name": "昼公演", "items": ["t1", "t2"]}])
        r, made = self.links(p)
        self.assertEqual([(s["what"], s["to"]) for s in r["steps"]], [("button", "playlist:all"), ("end", "menu:main")])
        self.assertEqual(made["playlists"][0]["end_action"], "menu:main")
        self.finished(made)

    def test_a_list_of_names_is_enough(self):
        names = [c["name"] for c in CHAPTERS]
        p = project([title("t1", "本編", chapters=CHAPTERS, auto_chapter_menu=True)], [menu("main", "発表会", button("play", "PLAY", "title:t1"), button("list", "曲を選ぶ", "menu:program", y=220)),
                                                                              *silencechapters.menu("program", "t1", names, "発表会")])
        r, made = self.links(p)
        self.assertEqual([(s["to"], s["on"], s["why"]) for s in r["steps"]], [("menu:chapters_t1", False, "two_lists")])
        self.assertEqual(made, p)

    def test_pages_lead_to_one_another(self):
        p = project([title("t1", "第1部"), title("t2", "第2部")],
                    [menu("main", "発表会", button("a", "第1部", "title:t1", page=1), button("b", "第2部", "title:t2", page=2), pages=2)])
        r, made = self.links(p)
        self.assertEqual([(s["what"], s.get("page", 1), s["label"], s["to"]) for s in r["steps"]], [("turn", 1, "NEXT", "page:next"), ("turn", 2, "BACK", "page:prev")])
        self.finished(made)

    def test_blu_ray_too(self):
        p = project([title("t1", "本編", chapters=CHAPTERS, auto_chapter_menu=True), title("t2", "MAKING")], [menu("main", "発表会", button("play", "PLAY", "title:t1"))], {"format": "bluray"})
        _, made = self.links(p, "en")
        self.assertEqual(leads(made, "main"), [("PLAY", "title:t1"), ("MAKING", "title:t2"), ("本編 CHAPTERS", "menu:chapters_t1")])
        self.finished(made)


class Places(Discs):
    def test_a_long_list_goes_on_to_a_page_more(self):
        p = project([title(f"t{i}", f"{i}曲目 とても長い名前の作品") for i in range(1, 21)], [menu("main", "発表会", button("play", "PLAY", "title:t1"))])
        _, made = self.links(p)
        m = of(made, "main")
        self.assertGreater(m.get("pages", 1), 1)
        self.assertEqual(self.made["no_room"], [])
        self.assertEqual(sorted(b["action"] for b in m["buttons"] if b["action"].startswith("title:")), sorted(f"title:t{i}" for i in range(1, 21)))
        self.finished(made)
        for n in range(1, m["pages"] + 1):
            on = [b for b in m["buttons"] if b.get("page", 1) == n]
            # a page opens on a name, and nothing lies over anything
            self.assertTrue(on[0]["action"].startswith("title:"), on[0])
            r = list(self.rects(made, "main" if n == 1 else f"main~{n}").values())
            self.assertEqual(len(r), len(on))
            for i, a in enumerate(r):
                self.assertTrue(a[0] >= 0 and a[1] >= 0 and a[2] <= 720 and a[3] <= 480, a)
                for b in r[i + 1:]:
                    self.assertFalse(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3], (n, a, b))

    def test_what_stands_far_off_is_not_of_the_list(self):
        # PLAY at the top and a button at the foot: the new ones go on under PLAY, not in rows as far apart as those two
        p = project([title(f"t{i}", n) for i, n in enumerate(["本編", "MAKING", "インタビュー", "予告編"])],
                    [menu("main", "発表会", button("play", "PLAY", "title:t0"), button("odd", "STOP", "stop", y=400))])
        _, made = self.links(p)
        new = of(made, "main")["buttons"][2:]
        self.assertEqual([b["action"] for b in new], ["title:t1", "title:t2", "title:t3"])
        self.assertEqual({b["x"] for b in new}, {80})
        ys = [160] + [b["y"] for b in new]
        self.assertTrue(all(30 < b - a < 70 for a, b in zip(ys, ys[1:])) and ys[-1] < 370, ys)

    def test_long_names_are_read_whole(self):
        names = ["くるみ割り人形より 花のワルツ（全員）と ごあいさつ", "JAZZ初級クラス Sing Sing Sing with a Swing", "2026年度 第35回 発表会 オープニング・プロローグ", "2026年度 第35回 発表会 エンディング・グランドフィナーレ"]
        p = project([title(f"t{i}", n) for i, n in enumerate(names * 3)], [menu("main", "発表会", button("play", "PLAY", "title:t0"))])
        _, made = self.links(p)
        b = of(made, "main")["buttons"]
        self.assertEqual([x["label"] for x in b if x["label"].endswith("…")], [])
        self.assertEqual((of(made, "main")["pages"], self.made["no_room"]), (3, []))
        # the names are as large on every page, and so are NEXT and BACK
        self.assertEqual([len({x.get("size") for x in b[1:] if x["action"].startswith(kind)}) for kind in ("title:", "page:")], [1, 1])
        # (more of them than a menu has pages for: cut rather than left out)
        p = project([title(f"t{i}", f"{n} {i}") for i, n in enumerate(names * 7)], p["menus"])
        _, made = self.links(p)
        self.assertEqual(self.made["no_room"], [])
        self.assertTrue([x for x in of(made, "main")["buttons"] if x["label"].endswith("…")])

    def test_names_no_menu_can_show(self):
        # an emoji, what nobody sees, nothing at all, a line break: the button says what can be drawn of it, or the title's id
        names = ["本編", "🎉 冬の発表会 🩰", "👨\u200d👩\u200d👧", "\u200b", "  ", "特典\n映像"]
        p = project([title(f"t{i}", n) for i, n in enumerate(names)], [menu("main", "発表会", button("play", "PLAY", "title:t0"))])
        _, made = self.links(p)
        self.assertEqual([b["label"] for b in of(made, "main")["buttons"]], ["PLAY", "冬の発表会", "T2", "T3", "T4", "特典 映像"])
        self.finished(made)

    def test_a_font_without_the_letters_is_not_taken(self):
        latin = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "oncemore", "fonts", "BebasNeue-Regular.ttf")
        titles = [title("t1", "本編"), title("t2", "MAKING"), title("t3", "特典映像")]
        _, made = self.links(project(titles, [menu("main", "発表会", button("play", "PLAY", "title:t1", font=latin))]))
        self.assertEqual([(b["label"], b.get("font")) for b in of(made, "main")["buttons"]], [("PLAY", latin), ("MAKING", latin), ("特典映像", None)])
        self.finished(made)
        # nor on a button that is there and gets a title's name
        _, made = self.links(project(titles, [menu("main", "発表会", button("a", "MAKING", "title:t2", font=latin), button("b", "BUTTON", "stop", y=220, font=latin), button("c", "本編", "title:t1", y=280))]))
        self.assertEqual([(b["label"], b.get("font")) for b in of(made, "main")["buttons"]], [("MAKING", latin), ("特典映像", None), ("本編", None)])
        self.finished(made)

    def test_no_more_than_a_menu_holds(self):
        p = project([title(f"t{i}", f"{i}曲目") for i in range(1, 41)], [menu("main", "発表会", button("play", "PLAY", "title:t1"))])
        r, made = self.links(p)
        self.assertLessEqual(len(of(made, "main")["buttons"]), 36)
        there = {b["action"] for b in of(made, "main")["buttons"]}
        # (what found no room is said, and is not half made)
        self.assertEqual({s["to"] for s in r["steps"] if s["id"] in self.made["no_room"]}, {f"title:t{i}" for i in range(1, 41)} - there)
        self.assertGreater(len(self.made["no_room"]), 0)
        # no page is there for its BACK alone
        self.assertEqual({b.get("page") for b in of(made, "main")["buttons"] if b["action"].startswith("title:")}, set(range(1, of(made, "main")["pages"] + 1)))

    def test_new_buttons_have_pictures_where_the_others_have(self):
        at = [(70, 130), (280, 130), (490, 130), (70, 280)]
        p = project([title(f"t{i}", f"{i}曲目") for i in range(1, 7)],
                    [menu("main", "発表会", *(button(f"b{i + 1}", f"{i + 1}曲目", f"title:t{i + 1}", x, y + 100, size=20, thumbnail={"x": x, "y": y, "w": 160, "h": 90}) for i, (x, y) in enumerate(at)))])
        _, made = self.links(p)
        new = of(made, "main")["buttons"][4:]
        self.assertEqual([(b["thumbnail"]["w"], b["thumbnail"]["h"], b["size"]) for b in new], [(160, 90, 20)] * 2)
        self.assertEqual([(b["thumbnail"]["x"], b["thumbnail"]["y"]) for b in new], [(280, 280), (490, 280)])
        self.finished(made)

    def test_the_menu_as_it_will_be(self):
        p = project([title("t1", "本編"), title("t2", "MAKING")], [menu("main", "発表会", button("play", "PLAY", "title:t1"))])
        server = self.serve(self.disc(p))
        r = self.ask(server, p, look="")
        self.assertEqual((r["changed"], r["look"]["menu"]), (["main"], "main"))
        self.assertTrue(r["look"]["image"].startswith("data:image/"))
        step = r["steps"][0]["id"]
        self.assertEqual([x["step"] for x in r["look"]["new"]], [step])
        self.assertIn(r["look"]["new"][0]["id"], [b["id"] for b in r["look"]["buttons"]])
        # looked at, nothing is written; with nothing ticked there is nothing to look at
        self.assertNotIn("project", r)
        self.assertNotIn("look", self.ask(server, p, look="", on=[]))

    def test_a_design_is_set_again_with_them(self):
        p = project([title("t1", "本編", chapters=CHAPTERS), title("t2", "メイキング")])
        d = self.disc(p)
        server = self.server = self.serve(d)
        code, r = server.call("/api/designs_make", "POST", {"project": p, "design": "headline", "words": {"lang": "ja", "heading": "発表会"}, "pictures": [{"title": "t1", "time": 1, "score": 1}]})[:2]
        self.assertEqual(code, 200, r)
        p = r["project"]
        top = p["menus"][0]["id"]
        p["titles"].append(title("t3", "インタビュー", chapters=CHAPTERS, auto_chapter_menu=True))
        steps = self.ask(server, p)["steps"]
        # ("Play all" plays the new title already: a button for it is offered)
        self.assertEqual([(s["menu"], s["to"], s["on"], s.get("why")) for s in steps], [(top, "menu:chapters_t3", True, None), (top, "title:t3", False, "play_all")])
        made = self.ask(server, p, write=True, on=[s["id"] for s in steps])["project"]
        # in the design, not beside it; and the first title's chapters are reached as before
        self.assertTrue(all(b.get("role") for b in of(made, top)["buttons"]))
        self.assertIn(("インタビュー", "title:t3"), leads(made, top))
        self.finished(made)
        # without the title's button its chapters are reached all the same
        self.assertEqual(self.warnings(self.ask(server, p, write=True)["project"]), [])


class Page(Discs):
    DISC = project([title("t1", "本編"), title("t2", "MAKING"), title("t3", "予告編")],
                   [menu("main", "発表会", button("play", "PLAY", "title:t1"), button("odd", "謎", "stop", y=400))])

    def flow(self, page):
        page.evaluate("select('flow')")
        page.locator("#flow-link").filter(has_text="2").wait_for()

    def drawn(self, page, n):
        page.wait_for_function("n => document.querySelectorAll('#al-view [data-of]').length === n && !document.querySelector('#al-view').hasAttribute('aria-busy')", arg=n)

    def test_the_flowchart_connects_what_is_not(self):
        d = self.disc(self.DISC)
        with self.page(self.serve(d), lang="ja-JP") as page:
            self.flow(page)
            page.locator("#flow-link").click()
            self.assertEqual(page.locator(".al-row").count(), 2)
            self.drawn(page, 2)
            # what is unticked is not on the picture, nor in the project
            page.locator(".al-row").filter(has_text="MAKING").click()
            self.drawn(page, 1)
            self.assertEqual(page.locator("#al-go").inner_text(), "つなぐ（1）")
            # (a new button on the picture leads to its line)
            page.locator("#al-view [data-of]").click()
            self.assertIn("予告編", page.evaluate("document.activeElement.closest('.al-row').innerText"))
            before = page.evaluate("JSON.stringify(S.project)")
            page.locator("#al-go").click()
            page.wait_for_function("() => document.querySelector('#modal').hidden")
            self.assertEqual(page.evaluate("S.project.menus[0].buttons.map((b) => b.action)"), ["title:t1", "stop", "title:t3"])
            page.locator("#flow-link").filter(has_text="1").wait_for()
            # one step back undoes it all
            page.locator("#assistant [data-as=undo]").click()
            self.assertEqual(page.evaluate("JSON.stringify(S.project)"), before)
            page.locator("#flow-link").filter(has_text="2").wait_for()

    def test_long_names_keep_clear_of_the_pictures(self):
        names = ["くるみ割り人形より 花のワルツ（全員）と ごあいさつ", "JAZZ初級クラス Sing Sing Sing with a Swing", "2026年度 第35回 発表会 オープニング・プロローグ", "K-POP"]
        p = project([title(f"t{i}", n) for i, n in enumerate(names * 3)], [menu("main", "発表会", button("play", "PLAY", "title:t0"), button("odd", "謎のとても長い名前の付いたボタン", "stop", y=400))])
        with self.page(self.serve(self.disc(p)), lang="ja-JP") as page:
            for size in ((1400, 900), (960, 600)):       # (the second is the app's smallest window)
                page.set_viewport_size({"width": size[0], "height": size[1]})
                page.evaluate("runCommand('auto_link')")
                page.locator("#al-view img").wait_for()
                self.assertGreater(page.locator(".al-row").count(), 10)
                self.assertEqual((over(page, "#modal-body"), page.evaluate(WIDE)), ([], []), size)
                page.locator("#al-no").click()

    def test_what_stands_over_the_chart_is_whole_in_the_smallest_window(self):
        p = project(self.DISC["titles"], [menu("main", "発表会", button("play", "PLAY", "title:t1"), button("next", "NEXT", "page:next", y=400), button("back", "BACK", "page:prev", y=400, page=2), pages=2)])
        with self.page(self.serve(self.disc(p)), size=(960, 600)) as page:
            self.flow(page)
            row = page.evaluate("[...$('#flow-link').parentElement.children].map((x) => [x.textContent.trim(), x.getBoundingClientRect().right <= $('#flow').getBoundingClientRect().right])")
            self.assertEqual(row, [["Connect automatically… (2)", True], ["Reset layout", True], ["Show each page of a menu", True]])

    def test_what_is_left_to_the_person(self):
        with self.page(self.serve(self.disc(self.DISC)), lang="ja-JP") as page:
            self.flow(page)
            page.locator("#flow-link").click()
            page.locator("[data-left]").click()
            page.wait_for_function("() => document.querySelector('#modal').hidden && S.sel.view === 'menu' && S.element?.i === 1")
            self.assertEqual(page.evaluate("document.activeElement.dataset.k"), "action")

    def test_from_the_menu_bar_the_assistant_and_the_chart(self):
        with self.page(self.serve(self.disc(self.DISC))) as page:
            page.evaluate("runCommand('auto_link')")
            page.locator("#al-go").wait_for()
            page.keyboard.press("Escape")
            page.wait_for_function("() => document.querySelector('#modal').hidden")
            page.locator("#assistant [data-as=auto]").click()
            page.locator("#al-go").wait_for()
            page.locator("#al-no").click()
            self.flow(page)
            box = page.locator("#flow").bounding_box()
            page.mouse.click(box["x"] + box["width"] - 12, box["y"] + 12, button="right")
            page.locator(".popup").get_by_text("Connect automatically").click()
            page.locator("#al-go").click()
            page.wait_for_function("() => document.querySelector('#modal').hidden")
            self.assertEqual(page.evaluate("S.undo.length"), 1)

    def test_greyed_when_all_is_connected(self):
        p = json.loads(json.dumps(self.DISC))
        p["menus"][0]["buttons"] = [button("play", "PLAY", "title:t1"), button("b", "MAKING", "title:t2", y=220), button("c", "予告編", "title:t3", y=280)]
        with self.page(self.serve(self.disc(p))) as page:
            page.evaluate("select('flow')")
            page.locator("#flow-link[title='Everything is connected.']").wait_for()
            self.assertTrue(page.locator("#flow-link").is_disabled())
            self.assertEqual(page.locator("#assistant [data-as=auto]").count(), 0)


if __name__ == "__main__":
    unittest.main()
