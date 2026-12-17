"""What a first-time user still missed after 1.6.6 (DECISIONS §199): the
Project Preview says what it prepares; the burn dialog lists the drives; the
empty project names the real menus; one word for one thing in Japanese; the
chapter menu reached from the title; names instead of ids; a light "what
next"; English left in Japanese; the Mac app waits for the page's save."""

import json
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import burn

from .test_gui import GuiServer
from .test_mac_basics import read, swift_func

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def i18n(lang):
    """{key: text} of one language block of app.js."""
    js = read("oncemore", "gui", "static", "app.js")
    start = js.index("const I18N = {")
    body = js[start:js.index("\n};", start)]
    en, ja = body.split("\n  ja: {")
    text = en if lang == "en" else ja
    return dict(re.findall(r'(?:^|[{,\s])([a-z][a-z0-9_]*):\s*"((?:[^"\\]|\\.)*)"', text, re.M))


class TestDrives(unittest.TestCase):
    LIST = ("IOService:/AppleARMPE/arm-io@10F00000/USB/BDXL@1/IODVDServices\n"
            "\tVendor: PIONEER\n\tProduct: BD-RW   BDR-XD07\n\tRevision: 1.00\n"
            "\n"
            "IOService:/AppleARMPE/usb-drd1@2280000/DVD@2/IODVDServices\n"
            "\tProduct: DVDRW  GP60NB60\n")

    def test_hdiutil_list(self):
        self.assertEqual(burn.parse_hdiutil_list(self.LIST), [
            {"device": "IOService:/AppleARMPE/arm-io@10F00000/USB/BDXL@1/IODVDServices",
             "name": "PIONEER BD-RW   BDR-XD07"},
            {"device": "IOService:/AppleARMPE/usb-drd1@2280000/DVD@2/IODVDServices",
             "name": "DVDRW  GP60NB60"}])
        self.assertEqual(burn.parse_hdiutil_list(""), [])
        # (a device with nothing under it is shown by its path)
        self.assertEqual(burn.parse_hdiutil_list("IOService:/x\n"), [{"device": "IOService:/x", "name": "IOService:/x"}])

    def test_macos_asks_hdiutil(self):
        asked = []
        with mock.patch.object(burn.tools, "is_macos", return_value=True):
            got = burn.drives(run=lambda cmd: asked.append(cmd) or self.LIST)
            self.assertEqual(len(got), 2)
            self.assertEqual(asked[0][1:], ["burn", "-list"])
            # a failing program: no list (the free text stays)
            self.assertEqual(burn.drives(run=lambda cmd: (_ for _ in ()).throw(OSError("no"))), [])

    def test_linux_reads_sys_block(self):
        sysfs = tempfile.mkdtemp(prefix="oncemore-sys-")
        self.addCleanup(shutil.rmtree, sysfs, True)
        for name, vendor, model in (("sr1", "ASUS", "DRW-24D5MT"), ("sr0", "HL-DT-ST", "BD-RE  WH16NS40"),
                                    ("sda", "ATA", "disk")):
            os.makedirs(os.path.join(sysfs, name, "device"))
            for part, text in (("vendor", vendor), ("model", model)):
                with open(os.path.join(sysfs, name, "device", part), "w") as f:
                    f.write(text + "   \n")
        with mock.patch.object(burn.tools, "is_macos", return_value=False), \
                mock.patch.object(burn.sys, "platform", "linux"):
            self.assertEqual(burn.drives(sysfs=sysfs), [
                {"device": "/dev/sr0", "name": "HL-DT-ST BD-RE  WH16NS40 (/dev/sr0)"},
                {"device": "/dev/sr1", "name": "ASUS DRW-24D5MT (/dev/sr1)"}])
            empty = tempfile.mkdtemp(prefix="oncemore-sys-")
            self.addCleanup(shutil.rmtree, empty, True)
            with mock.patch.object(burn.os.path, "exists", side_effect=lambda p: p == "/dev/dvd"):
                self.assertEqual(burn.drives(sysfs=empty), [{"device": "/dev/dvd", "name": "/dev/dvd"}])

    def test_the_api(self):
        d = tempfile.mkdtemp(prefix="oncemore-drv-")
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        with mock.patch.object(burn, "drives", return_value=[{"device": "/dev/sr0", "name": "X"}]):
            code, r = s.call("/api/drives")
        self.assertEqual((code, r), (200, {"drives": [{"device": "/dev/sr0", "name": "X"}]}))


class TestGlossary(unittest.TestCase):
    """One word for one thing (the Japanese UI), and no panel that is not there."""

    def test_japanese_terms(self):
        ja = i18n("ja")
        text = "\n".join(ja.values())
        for word, use in (("デュレーション", "長さ"), ("ビデオ", "動画"), ("焼き", "書き込み"),
                          ("最初の再生", "ディスク挿入時の再生"), ("再生後の動作", "再生終了後"),
                          ("決定の色", "決定時の色"), ("シミュレータ", "プロジェクトプレビュー"),
                          ("「素材」", "the Project panel"), ("素材に追加", "プロジェクトに読み込む"),
                          ("ファイル > 読み込み）", "ファイル › 読み込み › ファイルを読み込む…")):
            self.assertNotIn(word, text, f"{word}: say {use}")
        self.assertEqual(ja["col_duration"], ja["col_length"])
        self.assertEqual(ja["nl_sel"], ja["select_color"])

    def test_no_media_panel_in_english(self):
        text = "\n".join(i18n("en").values())
        self.assertIsNone(re.search(r"\b(into|to|in) Media\b", text))


class TestMacFlush(unittest.TestCase):
    """The wrapper waits for window.oncemoreFlush() (§192) before the page goes."""

    def setUp(self):
        self.s = read("macos", "Oncemore", "main.swift")

    def test_flush_before_quit_close_and_open(self):
        s = self.s
        flush = swift_func(s, "func flushPage(quit: Bool")
        self.assertIn('callAsyncJavaScript("return window.oncemoreFlush ? await window.oncemoreFlush() : true"', flush)
        self.assertIn("in: .page", flush)
        self.assertIn('web.url?.host == "127.0.0.1"', flush)       # (only the app's own page)
        # a short wait: no answer counts as not saved
        self.assertIn("asyncAfter(deadline: .now() + AppDelegate.flushSeconds) { finish(false) }", flush)
        self.assertIn("static let flushSeconds = 4.0", s)
        self.assertIn("guard !answered else { return }", flush)
        self.assertIn("(value as? Bool) ?? false", flush)
        self.assertIn("self.askUnsaved(quit: quit, then)", flush)
        leave = swift_func(s, "func confirmLeave(quit: Bool")
        self.assertIn("self.flushPage(quit: quit, then)", leave)
        for sig in ("func applicationShouldTerminate(_ sender: NSApplication)",
                    "func windowShouldClose(_ sender: NSWindow) -> Bool"):
            self.assertIn("confirmLeave(quit: true)", swift_func(s, sig), sig)
        self.assertIn("if leaving ||", swift_func(s, "func applicationShouldTerminate(_ sender: NSApplication)"))

    def test_not_saved_asks_keep_or_go(self):
        ask = swift_func(self.s, "func askUnsaved(quit: Bool")
        # keep the window first: the default button (Return)
        self.assertLess(ask.index('"ウインドウに残る" : "Keep Window Open"'), ask.index('"Quit Anyway"'))
        self.assertIn('"保存せずに終了"', ask)
        self.assertIn('"Open Anyway"', ask)
        self.assertIn("hasDestructiveAction = true", ask)
        self.assertIn("then(resp == .alertSecondButtonReturn)", ask)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp167(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-167-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def sample(self):
        self.s.call("/api/new", "POST", {"sample": True})

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def open(self, p, wait, locale="ja-JP"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.wait_for_selector(wait, timeout=120000)
        return browser, page, errors

    def until(self, page, js, what=None):
        """Wait for a condition the page states (page.wait_for_function's
        polling evaluates strings, which the page's CSP refuses)."""
        for _ in range(600):
            if page.evaluate(f"() => !!({js})"):
                return
            page.wait_for_timeout(100)
        raise AssertionError(what or js)

    def test_empty_project_names_the_real_menus(self):
        self.s.call("/api/new", "POST", {})
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "#empty-hint")
            hint = page.inner_text("#empty-hint")
            menus = page.evaluate("() => [t('m_file'), t('m_import_as'), t('cmd_import_files'), t('properties'), t('add_as_title')]")
            self.assertEqual(menus, ["ファイル", "読み込み", "ファイルを読み込む…", "プロパティ", "タイトルとして追加"])
            self.assertIn("ファイル › 読み込み › ファイルを読み込む…", hint)
            self.assertIn("プロパティの「タイトルとして追加」", hint)
            self.assertNotIn("素材", hint)
            # each name is the menu bar's own
            page.click("#menubar > button:has-text('ファイル')")
            self.assertTrue(page.locator(".popup :text('読み込み')").first.is_visible())
            self.assertEqual(errors, [])
            browser.close()

    def test_next_step_chapters_check_build(self):
        self.sample()
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "#next-step")
            # t2 has no chapters yet: chapters first, with the commands' own names
            step = page.locator("#next-step")
            self.assertIn("「Sample Title B」のチャプター", step.inner_text())
            self.assertIn("名前のリストからチャプターを追加…", step.inner_text())
            page.click("#next-step [data-next=chapters_interval]")
            self.until(page, "S.sel.view === 'title' && S.sel.id === 't2'")
            page.wait_for_selector("#modal:not([hidden])")
            page.evaluate("closeModal()")
            page.click(".nav-item[data-view=disc]")
            page.click("#next-step [data-next=skip]")
            self.assertIn("チェック", page.inner_text("#next-step"))
            page.click("#next-step [data-next=check]")
            page.wait_for_selector("#check-build", timeout=120000)
            self.assertIn("次はビルドです", page.inner_text("#modal"))
            self.assertIn("次はビルドです", page.inner_text("#next-step"))
            page.click("#check-build")
            self.until(page, "S.leftTab === 'build'")
            # an edit after the check: check again
            page.evaluate("commit((p) => { p.disc.label = 'CHANGED'; })")
            page.evaluate("S.leftTab = 'project'; renderSidebar()")
            self.assertIn("チェックします", page.inner_text("#next-step"))
            page.click("#next-step [data-next=hide]")
            self.assertEqual(page.locator("#next-step").count(), 0)
            self.assertEqual(errors, [])
            browser.close()

    def test_preview_says_what_it_prepares_and_names(self):
        self.sample()
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            # the menu's picture held back: the screen says what it does
            page.evaluate("""() => { const real = window.api; window.releaseMenu = null;
                window.api = (url, o) => url === '/api/sim_menu'
                  ? new Promise((ok) => { window.releaseMenu = () => real(url, o).then(ok); }) : real(url, o); }""")
            page.evaluate("window.oncemoreCommand('ws_sim')")
            self.until(page, "document.querySelector('#sim-busy-text')?.textContent.includes('メニュー「main」を描いています')")
            self.assertEqual(page.get_attribute("#sim-screen", "aria-busy"), "true")
            self.until(page, "document.querySelector('#sim-busy-time').textContent.includes('秒')")
            self.until(page, "!!window.releaseMenu")
            page.evaluate("window.releaseMenu()")
            page.wait_for_selector("#sim-busy", state="detached", timeout=120000)
            self.assertIsNone(page.get_attribute("#sim-screen", "aria-busy"))
            status = page.inner_text("#sim-status")
            self.assertIn("ディスク挿入時 → メニュー：main", status)
            self.assertNotIn("first play", status)
            # a button's tooltip by its label and where it goes, in words
            titles = page.eval_on_selector_all("#sim-screen .hit", "els => els.map((e) => e.title)")
            self.assertIn("CHAPTERS → メニュー：チャプター（Sample Title A）", titles)
            self.assertNotIn("SIMULATOR", page.inner_text("#pv-body").upper())
            self.assertEqual(errors, [])
            browser.close()

    def test_names_not_ids(self):
        self.sample()
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            # the chapter menu the app makes: called after its title, the id a tooltip
            row = page.locator(".nav-item[data-view=menu][data-id=chapters]")
            self.assertEqual(row.locator(".c-name").inner_text().strip(), "チャプター（Sample Title A）")
            self.assertEqual(row.get_attribute("title"), "chapters")
            self.assertEqual(page.evaluate("linkName('title:t2')"), "▶ Sample Title B")
            self.assertEqual(page.evaluate("actionLabel('chapter:t1:2')"), "Sample Title A › チャプター 2")
            self.assertEqual(page.evaluate("simLogText('button ch -> menu:chapters')"),
                             "ボタン ch → メニュー：チャプター（Sample Title A）")
            # build steps: the title's name, the engine's words (with the id) on hover
            page.evaluate("""() => { S.job = {id: 'x', done: true}; S.jobEvents = [
                {event: 'step', step: 'encode', item: 't1', message: "Encoding title 't1'"},
                {event: 'step', step: 'menu', item: 'chapters', message: "Rendering menu 'chapters'"}];
                select('build'); }""")
            steps = page.locator("ul.steps .label span[title]").all_inner_texts()
            self.assertEqual(steps, ["タイトル「Sample Title A」をエンコード", "メニュー「チャプター（Sample Title A）」を作成"])
            # the flowchart's arrows: names and Japanese, no ids
            page.evaluate("S.job = null; window.oncemoreCommand('ws_flow')")
            page.wait_for_selector("#flow svg", timeout=120000)
            tips = page.eval_on_selector_all("#flow path.edge title", "els => els.map((e) => e.textContent)")
            self.assertTrue(tips)
            self.assertTrue(any("メニューキー" in x for x in tips), tips)
            for x in tips:
                self.assertIsNone(re.search(r"\b(menu|title):|Menu key|play all|\bch \d", x), x)
            self.assertEqual(errors, [])
            browser.close()

    def test_chapter_menu_from_the_title(self):
        self.sample()
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t2]")
            page.click(".nav-item[data-view=title][data-id=t2]")
            self.assertEqual(page.inner_text("#ti-cm-goto"), "オフ：設定へ…")
            page.click("#ti-cm-goto")
            self.until(page, "document.activeElement && document.activeElement.id === 'cm-on'")
            page.click(".nav-item[data-view=title][data-id=t1]")
            self.assertEqual(page.inner_text("#ti-cm-goto"), "オン：設定へ…")
            page.click("#ti-cm-open")
            self.until(page, "S.sel.view === 'menu' && S.sel.id === 'chapters'")
            self.assertEqual(errors, [])
            browser.close()

    def test_drive_list_with_free_text(self):
        self.sample()
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.evaluate("""() => { const real = window.api; window.api = (url, o) => url === '/api/drives'
                ? Promise.resolve({drives: [{device: '/dev/sr0', name: 'HL-DT-ST BD-RE (/dev/sr0)'}, {device: '/dev/sr1', name: 'ASUS DRW (/dev/sr1)'}]})
                : real(url, o); }""")
            page.evaluate("S.buildKind = 'disc'; select('build')")
            self.until(page, "document.querySelectorAll('#recorder-pick option').length === 4")
            opts = page.locator("#recorder-pick option").all_inner_texts()
            self.assertEqual(opts, ["最初のドライブ", "HL-DT-ST BD-RE (/dev/sr0)", "ASUS DRW (/dev/sr1)", "その他（デバイス名を入力）…"])
            page.select_option("#recorder-pick", "/dev/sr1")
            self.assertEqual(page.evaluate("S.recorder"), "/dev/sr1")
            self.assertEqual(page.input_value("#recorder"), "/dev/sr1")
            # a device typed by hand: the list says Other (the field is
            # there once Other is chosen; §324)
            self.assertTrue(page.is_hidden("#recorder"))
            page.select_option("#recorder-pick", "__other__")
            page.fill("#recorder", "/dev/sg3")
            page.dispatch_event("#recorder", "change")
            self.assertEqual(page.evaluate("S.recorder"), "/dev/sg3")
            self.assertEqual(page.input_value("#recorder-pick"), "__other__")
            # the burn dialog has the same field, and the typed device stays
            page.evaluate("burnImageRun({path: 'output/x.iso', kind: 'dvd', bytes: 1000})")
            page.wait_for_selector("#bi-device-pick")
            self.assertEqual(page.input_value("#bi-device"), "/dev/sg3")
            self.assertEqual(page.input_value("#bi-device-pick"), "__other__")
            page.select_option("#bi-device-pick", "/dev/sr0")
            self.assertEqual(page.evaluate("S.recorder"), "/dev/sr0")
            self.assertEqual(errors, [])
            browser.close()

    def test_no_english_left_in_japanese(self):
        self.sample()
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            page.click(".nav-item[data-view=title][data-id=t1]")
            labels = page.locator("#inspector label.field > span:first-child").all_inner_texts()
            self.assertIn("BACK ボタンのリンク先", labels)
            self.assertNotIn("BACK →", " ".join(labels))
            page.click(".nav-item[data-view=disc]")
            self.assertNotIn("builtin", page.inner_text("#inspector"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
