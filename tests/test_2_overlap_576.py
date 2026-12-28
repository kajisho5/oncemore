"""A button with a thumbnail whose text stands beside other buttons (DECISIONS §576): the app says why they overlap and
sets them apart with one press, and says when a text's font has no bold face. Needs ffmpeg, and Playwright for the
page's part."""

import json
import os
import shutil
import unittest

from oncemore import tools

from .engine20 import ROOT, Case, main

LONE = "OncemoreArchivo-Medium.ttf"      # (a font whose family has no bold)
ROW = [
    {"id": "play", "label": "PLAY", "x": 362, "y": 342, "size": 22, "action": "title:t1", "thumbnail": {"x": 352, "y": 100, "w": 292, "h": 196}},
    {"id": "making", "label": "MAKING", "x": 470, "y": 342, "size": 22, "action": "title:t1"},
    {"id": "extra", "label": "EXTRA", "x": 570, "y": 342, "size": 22, "action": "title:t1"},
]


class Overlap(Case):
    def disc(self, buttons=ROW, texts=()):
        d = self.folder()
        self.video(os.path.join(d, "media", "a.mp4"), seconds=4)
        shutil.copy(os.path.join(ROOT, "oncemore", "fonts", LONE), os.path.join(d, "media", LONE))
        self.write(d, {"version": 1, "disc": {"label": "SAMPLE", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:top"},
                       "titles": [{"id": "t1", "name": "Film", "source": "media/a.mp4", "end_action": "menu:top"}],
                       "menus": [{"id": "top", "buttons": json.loads(json.dumps(buttons)), "texts": list(texts)}]})
        return d


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestNoSuchFace(Overlap):
    def test_the_check_says_which_text_has_no_bold(self):
        font = "media/" + LONE
        buttons = [{**ROW[1], "font": font, "bold": True}, {**ROW[2], "font": font}]
        d = self.disc(buttons, [{"text": "SAMPLE", "x": 80, "y": 80, "font": font, "italic": True}])
        server = self.serve(d)
        code, r = server.call("/api/menu_check", "POST", {})
        self.assertEqual(code, 200, r)
        self.assertEqual([(i["path"], i["message"]) for i in r["issues"]], [
            ("menus[0].texts[0]", "menu 'top': the font family 'Oncemore Archivo' has no italic face"),
            ("menus[0].buttons[0]", "menu 'top': the font family 'Oncemore Archivo' has no bold face")])
        # with neither, all is well, and the menu is laid out as it always was
        p = self.read(d)
        del p["menus"][0]["buttons"][0]["bold"], p["menus"][0]["texts"][0]["italic"]
        code, r = server.call("/api/project", "PUT", {"project": p})
        self.assertEqual(code, 200, r)
        code, r = server.call("/api/menu_check", "POST", {})
        self.assertEqual((r["issues"], r["warnings"]), ([], []))


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class TestOnThePage(Overlap):
    def open(self, page):
        page.wait_for_function("() => S.project?.menus?.length === 1")
        page.evaluate("() => { LANG = 'ja'; select('menu', 'top'); renderAll(); }")
        page.locator(".stage .thumb-pv[data-thumb='0'] img").wait_for()

    def test_one_press_sets_them_apart(self):
        d = self.disc()
        with self.page(self.serve(d), "ja-JP") as page:
            self.open(page)
            page.locator(".stage .thumb-pv[data-thumb='0']").click()
            why = page.locator("#both-in-one")
            why.locator("button").wait_for()
            self.assertEqual(why.locator(".hint").inner_text(), "このボタンの範囲は、サムネイルと文字をまとめて囲みます。「MAKING」と「EXTRA」に重なっています。")
            self.assertEqual(page.locator(".stage .overlap").count(), 3)
            # (it stands above the first field)
            self.assertLess(why.bounding_box()["y"], page.locator("#label-body").bounding_box()["y"])
            # another button of the row has no such thing to say: its own area is only its text
            page.locator(".stage .el.button[data-i='1']").click()
            page.wait_for_function("() => S.element?.i === 1 && document.querySelector('#both-in-one') && !document.querySelector('#both-in-one').children.length")
            page.locator(".stage .thumb-pv[data-thumb='0']").click()
            words = page.locator(".stage .el.button[data-i='0']").bounding_box()
            page.get_by_role("button", name="文字のまわりだけにする").click()
            page.wait_for_function("() => S.project.menus[0].buttons[0].highlight_area && S.routing[routingKey(curMenu())]")
            self.assertEqual(page.locator(".stage .overlap").count(), 0)
<<<<<<< HEAD
            self.assertEqual(page.locator("#both-in-one").inner_text(), "")
=======
            self.assertEqual(page.locator("#both-in-one .warn, #both-fix").count(), 0)
>>>>>>> kajisho5/project-thread-xs3ll9
            # an outline around the text, not around the picture
            a = page.evaluate("S.project.menus[0].buttons[0].highlight_area")
            self.assertIs(a["filled"], False)
            shape = page.locator(".stage .hl-area[data-hl='0']").bounding_box()
            for k, size in (("x", "width"), ("y", "height")):
                self.assertLess(shape[k], words[k])
                self.assertGreater(shape[k] + shape[size], words[k] + words[size])
            self.assertLess(a["h"], 60)
            self.assertGreater(a["y"], 300)
            self.saved(page)
            self.cli("validate", d)
            # one step to take back
            page.evaluate("() => undo()")
            page.wait_for_function("() => !S.project.menus[0].buttons[0].highlight_area && document.querySelectorAll('.stage .overlap').length === 3")
            self.assertEqual(page.evaluate("S.project.menus[0].buttons[0].highlight ?? null"), None)
            self.saved(page)
        self.assertEqual(self.read(d)["menus"][0]["buttons"], ROW)

    def test_a_narrow_row(self):
        """The outline keeps clear of buttons that stand close, on a DVD and on a Blu-ray's larger picture."""
        for fmt in ("dvd", "bluray"):
            d = self.disc()
            p = self.read(d)
            p["disc"]["format"] = fmt
            self.write(d, p)
            with self.subTest(fmt), self.page(self.serve(d), "ja-JP") as page:
                self.open(page)
                page.evaluate("""() => { const r = (e) => document.querySelector(e).getBoundingClientRect(), s = r('#stage'), w = r(".stage .el.button[data-i='0']");
                  const x = Math.round((w.right - s.left) * 720 / s.width) + 16;
                  S.element = { kind: 'button', i: 0 }; S.sels = [S.element];
                  commit((p) => { p.menus[0].buttons[1].x = x; }); }""")
                page.get_by_role("button", name="文字のまわりだけにする").click()
                page.wait_for_function("() => S.project.menus[0].buttons[0].highlight_area && S.routing[routingKey(curMenu())]")
                self.assertEqual(page.locator(".stage .overlap").count(), 0)
                a = page.evaluate("S.project.menus[0].buttons[0].highlight_area")
                self.assertEqual(a["x"], 354, a)       # (the side with room has all of its margin)

    def test_a_drawn_shape_begins_around_the_text(self):
        bare = {"id": "bare", "x": 60, "y": 100, "action": "title:t1", "thumbnail": {"x": 60, "y": 100, "w": 160, "h": 107}}
        with self.page(self.serve(self.disc([*ROW, bare])), "ja-JP") as page:
            self.open(page)
            for i, (low, high) in ((0, (300, 60)), (3, (80, 130))):
                page.evaluate(f"() => {{ S.element = {{ kind: 'button', i: {i} }}; S.sels = [S.element]; renderMain(); renderInspector(); }}")
                page.locator("#inspector select[data-k='highlight']").select_option("drawn")
                page.wait_for_function(f"() => S.project.menus[0].buttons[{i}].highlight_area")
                a = page.evaluate(f"S.project.menus[0].buttons[{i}].highlight_area")
                self.assertGreater(a["y"], low, a)
                self.assertLess(a["h"], high, a)
            self.assertGreater(a["h"], 107)       # (one with no text: around its picture, as before)

    def test_the_error_says_how(self):
        says = """(l) => { LANG = l; return ['play', 'extra'].map((b) => errText({ message: 'x', code: 'buttons_overlap', params: { menu: 'top', a: 'making', b } })); }"""
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            with_thumb, without = page.evaluate(says, "ja")
            self.assertEqual(with_thumb, "メニュー「top」のボタン「MAKING」と「PLAY」が重なっています。離してください。\n"
<<<<<<< HEAD
                             "「PLAY」はサムネイルと文字をまとめて囲んでいます。プロパティの「文字のまわりだけにする」で離せます。")
=======
                             "「PLAY」はサムネイルと文字をまとめて囲んでいます。プロパティの「文字のまわりだけにする」か「文字だけ（枠なし）にする」で離せます。")
>>>>>>> kajisho5/project-thread-xs3ll9
            self.assertEqual(without, "メニュー「top」のボタン「MAKING」と「EXTRA」が重なっています。離してください。")
            with_thumb, without = page.evaluate(says, "en")
            self.assertIn("\"Only around its text\" in Properties", with_thumb)
            self.assertNotIn("\n", without)

    def test_no_bold_face_is_said_in_words(self):
        d = self.disc([{**ROW[1], "font": "media/" + LONE, "bold": True}])
        with self.page(self.serve(d), "ja-JP") as page:
            page.wait_for_function("() => S.project?.menus?.length === 1 && S.menuCheck?.issues?.length === 1")
            page.evaluate("() => { LANG = 'ja'; renderAll(); }")
            self.assertEqual(page.evaluate("errText(problemsNow()[0])"),
<<<<<<< HEAD
                             "フォント「Oncemore Archivo」には太字がありません。プロパティの「太字」のチェックを外すか、そのフォントファイルもプロジェクトに追加してください。")
            # what a menu that cannot be drawn says, in the Simulator and in the preview
            self.assertEqual(page.evaluate("errText({ message: \"the font family 'Oncemore Archivo' has no bold italic face\" })"),
                             "フォント「Oncemore Archivo」には太字の斜体がありません。プロパティの「太字」か「斜体」のチェックを外すか、そのフォントファイルもプロジェクトに追加してください。")
            self.assertEqual(page.evaluate("() => { LANG = 'en'; return errText(problemsNow()[0]); }"),
                             'The font "Oncemore Archivo" has no bold face. Untick Bold in Properties, or put that font file in the project too.')
=======
                             "フォント「Oncemore Archivo」には太字がありません。プロパティの「太字」のチェックを外すか、太字のフォントファイルもプロジェクトに追加してください。")
            # what a menu that cannot be drawn says, in the Simulator and in the preview
            self.assertEqual(page.evaluate("errText({ message: \"the font family 'Oncemore Archivo' has no bold italic face\" })"),
                             "フォント「Oncemore Archivo」には太字の斜体がありません。プロパティの「太字」か「斜体」のチェックを外すか、太字の斜体のフォントファイルもプロジェクトに追加してください。")
            self.assertEqual(page.evaluate("() => { LANG = 'en'; return errText(problemsNow()[0]); }"),
                             'The font "Oncemore Archivo" has no bold face. Untick Bold in Properties, or put its bold font file in the project too.')
>>>>>>> kajisho5/project-thread-xs3ll9

    def test_saved_versions_by_their_name(self):
        with self.page(self.serve(self.disc()), "ja-JP") as page:
            self.open(page)
            words = page.evaluate("['cmd_revert_backup', 'no_backups', 'backups_hint', 'confirm_revert', 'seen_revert'].map((k) => I18N.ja[k])")
            self.assertEqual(words[0], "保存済みのバージョンに戻す…")
            self.assertFalse([w for w in words if "版" in w])


if __name__ == "__main__":
    main()
