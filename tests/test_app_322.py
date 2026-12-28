"""The 2026-12-17 usability audit, words and ways (DECISIONS §322-§328):
the way to the disc's thumbnail offset, chapters a page first, why + Angle
and + Track are grey, the Build panel's two checkboxes, the ◉ in the Menus
panel (§322); the names dialog's dropped result and its "No attack" marks
(§323); the drive's device field (§324); the theme's colours (§325); Join
files (§326); the issues button (§327); one word for one thing (§328)."""

import json
import os
import shutil
import tempfile
import unittest

from .test_app_167 import i18n
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


class TestOneWord(unittest.TestCase):
    """§328: one name for each thing, in English and Japanese."""

    def setUp(self):
        self.en, self.ja = i18n("en"), i18n("ja")

    def same(self, keys, en, ja):
        for k in keys:
            self.assertEqual(self.en[k], en, k)
            self.assertEqual(self.ja[k], ja, k)

    def test_when_it_ends(self):
        self.same(("end_action", "menu_end", "playlist_end", "err_f_end_action"), "When it ends", "再生終了後")
        self.assertEqual((self.en["override"], self.ja["override"]), ("When it ends (override)", "再生終了後（上書き）"))

    def test_states(self):
        for lang in (self.en, self.ja):
            self.assertEqual(lang["tbtn_hl"], lang["sp_selected"])
            self.assertEqual(lang["tbtn_sel"], lang["sp_activated"])
            self.assertEqual(lang["nl_hl"], lang["highlight"])
            self.assertEqual(lang["nl_sel"], lang["select_color"])
        self.assertEqual((self.en["highlight"], self.en["select_color"]), ("Frame colour, selected", "Activated colour"))
        self.assertEqual((self.ja["highlight"], self.ja["select_color"]), ("選択中の枠の色", "決定時の色"))

    def test_menu_length(self):
        self.same(("theme_duration", "duration", "cm_duration"), "Menu length (s)", "メニューの長さ（秒）")
        for k in ("theme_duration_hint", "duration_hint", "cm_duration_hint"):
            self.assertIn("5", self.en[k], k)
            self.assertIn("5 秒", self.ja[k], k)

    def test_old_words_gone(self):
        en, ja = "\n".join(self.en.values()), "\n".join(self.ja.values()).replace("非選択時", "")  # (not selected; §581)
        for w in ("end action", "Then (override)", "After the last", "Pressed", "Exact preview",
                  "Untranscoded", "Loop length", "Still menu length", "passthrough or DTS"):
            self.assertNotIn(w, en)
        for w in ("終了時の動作", "終了時アクション", "最後の再生のあと", "最後まで再生したら", "選択時",
                  "正確なプレビュー", "未トランスコード", "ループ長", "静止メニューの長さ", "パススルーまたは"):
            self.assertNotIn(w, ja)

    def test_previews_and_quality(self):
        self.assertEqual(self.ja["cmd_preview"], "ディスクを試す（プロジェクトプレビュー）")
        self.assertEqual(self.ja["cmd_exact_preview"], "メニューをディスクと同じ画で表示")
        self.assertEqual(self.ja["render_play"], "スライドショーを書き出して再生")
        for k in ("bd_quality", "web_quality"):
            self.assertIn("lower is better", self.en[k])
            self.assertIn("小さいほど高画質", self.ja[k])
        self.assertIn("小さいほど", self.ja["sc_threshold"])
        self.assertEqual((self.ja["status_transcoded"], self.ja["status_untranscoded"]), ("変換済み", "ビルド時"))


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp322(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-322-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def open(self, p, view=".nav-item[data-view=title][data-id=t1]", locale="ja-JP"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def test_title_ways_and_reasons(self):
        data = self.project()
        data["disc"]["thumbnail_offset"] = 3
        data["titles"][1].pop("source")
        data["titles"][1]["clips"] = [{"source": "media/sample_a.mp4"}, {"source": "media/sample_b.mp4"}]
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # chapters a page: the first field under the box (§322, #204)
            first = page.evaluate("document.querySelector('#cm-settings label.field input, #cm-settings label.field select').dataset.cmn")
            self.assertEqual(first, "chapters_per_page")
            # the way to the disc's thumbnail offset (#201)
            page.click("#cm-thumb-disc")
            page.locator("#inspector [data-k=thumbnail_offset]").wait_for()
            self.assertEqual(page.evaluate("document.activeElement.dataset.k"), "thumbnail_offset")
            self.assertEqual(page.evaluate("S.sel.view"), "disc")
            # + Angle with no other video says why (#215)
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.evaluate("S.media = S.media.filter((m) => m.path !== 'media/sample_b.mp4'); renderInspector()")
            self.assertTrue(page.is_disabled("#add-angle"))
            self.assertIn("ほかにありません", page.inner_text("#angle-why"))
            # + Track on a title of clips says why
            page.click(".nav-item[data-view=title][data-id=t2]")
            self.assertTrue(page.is_disabled("#add-track"))
            self.assertIn("クリップをつないだタイトル", page.inner_text("#track-why"))
            # the ◉ of first play says what it is (#230)
            page.evaluate("S.leftTab = 'menus'; renderSidebar()")
            page.locator(".fp-mark").wait_for()
            self.assertEqual(page.get_attribute(".fp-mark", "title"), "ディスク挿入時に再生")
            # the Build panel's two checkboxes say what they are for (#219)
            page.evaluate("select('build')")
            self.assertIn("起動し直すとオフ", page.inner_text("#fast-hint"))
            self.assertEqual(errors, [])
            browser.close()

    def test_names_dialog(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("""() => { const o = api; window.api = async (...a) => a[0] === '/api/chapters_plan'
                ? { project: P(), chapters: [{ time: 0, name: 'A' }, { time: 5, name: 'B' }], effects: [] } : o(...a); }""")
            page.evaluate("window.oncemoreCommand('chapters_list')")
            # "No attack": there, greyed, and when it can be used (#231)
            self.assertTrue(page.is_visible("#nl-noattack"))
            self.assertIn("off", page.get_attribute("#nl-noattack", "class"))
            self.assertIn("名前を入れると", page.inner_text("#nl-noattack-why"))
            page.fill("#nl-names", "A\nB")
            self.assertTrue(page.is_disabled("[data-nlmark='1']"))
            page.select_option("#nl-by", "here")
            self.assertTrue(page.is_hidden("#nl-noattack-why"))
            self.assertFalse(page.is_disabled("[data-nlmark='1']"))
            page.select_option("#nl-by", "silence")
            # the thumbnails' offset is said, with the way there (#201)
            self.assertIn("1 秒後", page.inner_text("#nl-thumb"))
            # a change before any Find: nothing to say
            page.fill("#nl-seconds", "6")
            self.assertEqual(page.inner_text("#nl-preview").strip(), "")
            # a change after Find says why the result went (#216)
            page.click("#nl-find")
            page.wait_for_selector("#nl-ok:not([disabled])")
            page.fill("#nl-seconds", "7")
            self.assertEqual(page.inner_text("#nl-preview").strip(), "設定が変わりました。もう一度「検出」を押してください。")
            self.assertTrue(page.is_disabled("#nl-ok"))
            # (the field's change at the click's mousedown moves the dialog's
            # contents: leave the field first)
            page.evaluate("document.activeElement.blur()")
            page.click("#nl-thumb-disc")
            self.assertTrue(page.is_hidden("#modal"))
            self.assertEqual(page.evaluate("document.activeElement.dataset.k"), "thumbnail_offset")
            self.assertEqual(errors, [])
            browser.close()

    def test_drive_field(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("""() => { const real = window.api; window.api = (url, o) => url === '/api/drives'
                ? Promise.resolve({drives: [{device: '/dev/sr0', name: 'A (/dev/sr0)'}]}) : real(url, o); }""")
            page.evaluate("S.buildKind = 'disc'; select('build')")
            page.wait_for_function("document.querySelectorAll('#recorder-pick option').length === 3")
            self.assertTrue(page.is_hidden("#recorder"))                # (#220)
            page.select_option("#recorder-pick", "__other__")
            self.assertTrue(page.is_visible("#recorder"))
            page.fill("#recorder", "/dev/sg9")
            page.dispatch_event("#recorder", "change")
            page.select_option("#recorder-pick", "/dev/sr0")
            self.assertTrue(page.is_hidden("#recorder"))
            self.assertEqual(page.evaluate("S.recorder"), "/dev/sr0")
            self.assertEqual(errors, [])
            browser.close()

    def test_drive_field_typed_while_the_list_comes_in(self):
        # the list of writers redraws the field: typing in it goes on (§367)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("""() => { const real = window.api; window.__drives = null; window.api = (url, o) => url === '/api/drives'
                ? new Promise((r) => { window.__drives = r; }) : real(url, o); }""")
            page.evaluate("S.buildKind = 'disc'; select('build')")
            page.locator("#recorder").wait_for()
            page.focus("#recorder")
            page.keyboard.type("/dev/")
            page.wait_for_function("() => !!window.__drives")
            page.evaluate("window.__drives({drives: []})")
            page.wait_for_function("() => Array.isArray(S.drives)")
            page.keyboard.type("sr9")
            self.assertEqual(page.input_value("#recorder"), "/dev/sr9")
            self.assertEqual(page.evaluate("S.recorder"), "/dev/sr9")
            self.assertEqual(errors, [])
            browser.close()

    def test_theme_colours(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('disc')")
            field = "#inspector [data-k='theme.highlight_color']"
            page.fill(field, "yellow")
            page.dispatch_event(field, "change")                       # (#228)
            bad = "[data-theme-colour=highlight_color] [data-theme-bad]"
            self.assertTrue(page.is_visible(bad))
            page.wait_for_timeout(600)
            self.assertNotIn("highlight_color", self.project()["disc"].get("theme", {}))
            # the picker writes the value
            page.evaluate("""() => { const x = document.querySelector('[data-theme-pick=highlight_color]');
                x.value = '#00ff00'; x.dispatchEvent(new Event('change')); }""")
            for _ in range(50):
                if self.project()["disc"].get("theme", {}).get("highlight_color"):
                    break
                page.wait_for_timeout(100)
            self.assertEqual(self.project()["disc"]["theme"]["highlight_color"], "#00FF00")
            self.assertEqual(errors, [])
            browser.close()

    def test_join_and_issues(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # the greyed command says how to choose (#226)
            self.assertIn("2 つ以上", page.evaluate("cmdWhy({id: 'join_files', disabled: true})"))
            page.evaluate("""() => { S.selectedMedia = 'media/sample_b.mp4';
                S.mediaSels = ['media/sample_a.mp4', 'media/sample_b.mp4']; joinFilesBox(); }""")
            page.wait_for_selector("[data-join-up='1']")
            self.assertTrue(page.is_disabled("[data-join-up='0']"))
            page.fill("#join-name", "both")
            page.click("[data-join-up='1']")
            page.locator(".join-list li").first.filter(has_text="sample_b.mp4").wait_for()
            self.assertEqual(page.input_value("#join-name"), "both")
            page.click("#join-ok")
            page.wait_for_function("(P().titles || []).some((x) => x.name === 'both')")
            clips = page.evaluate("P().titles.find((x) => x.name === 'both').clips.map((c) => c.source)")
            self.assertEqual(clips, ["media/sample_b.mp4", "media/sample_a.mp4"])
            # (saved first: the check that follows a save would put its own answer in place of this one)
            page.wait_for_function("() => S.saveState === 'saved'")
            # the issues: a button, and Replace for each missing file (#229)
            page.evaluate("""() => { const t = P().titles; t[0].source = 'media/gone1.mp4'; t[1].source = 'media/gone2.mp4';
                S.check = { issues: [{ path: 'titles[0].source', error: 'x' }, { path: 'titles[1].source', error: 'y' }] }; renderStatus(); }""")
            self.assertEqual(page.evaluate("document.getElementById('st-issues').tagName"), "BUTTON")
            self.assertIn("問題 2 件を表示", page.inner_text("#st-issues"))
            page.click("#st-issues")
            texts = page.locator("#modal-body [data-replace]").all_inner_texts()
            self.assertEqual(texts, ["gone1.mp4 を置き換え…", "gone2.mp4 を置き換え…"])
            page.click("#modal-body [data-replace='1']")
            self.assertEqual(page.input_value("#ra-from"), "media/gone2.mp4")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
