"""Dialogs, the menu bar, the preferences, the keyboard, the light look and small
windows, as people tried them by hand (DECISIONS §515): what is typed or pressed
counts, what cannot be used says so in its place, and nobody is led away from
what was open."""
import json
import os
import shutil
import tempfile
import unittest

from tests import test_gui, test_seen_469
from tests.pagekeys import mod
from tests.test_2_look import CONTRAST, LOOK
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GONE = "document.querySelector('#modal').hidden"


class Page(unittest.TestCase):
    """A project of its own for each class, and its page, in Japanese."""

    @classmethod
    def setUpClass(cls):
        cls.top = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-515-"))
        cls.addClassCleanup(shutil.rmtree, cls.top, ignore_errors=True)
        cls.dir = os.path.join(cls.top, "Recital")
        os.makedirs(cls.dir)
        cls.make(cls.dir)
        cls.server = test_gui.GuiServer(cls.dir)
        cls.addClassCleanup(cls.server.close)

    make = staticmethod(test_seen_469.make_project)

    def page(self, p, size=(1400, 900), there="S.project?.titles?.length && document.querySelector('#sidebar .nav-item')"):
        browser = test_gui.TestGuiBrowser.launch(None, p)
        page = browser.new_page(viewport=dict(zip(("width", "height"), size)), locale="ja-JP")
        self.errors, self.said = [], []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("dialog", lambda d: (self.said.append(d.message), d.accept()))
        page.goto(f"{self.server.base}/#token={self.server.app.token}")
        until(page, there)
        return page

    def fine(self):
        self.assertEqual((self.errors, self.said), ([], []))

    def command(self, page, js, there="#modal-body > *"):
        page.evaluate("() => { " + js + " }")
        page.locator(there).first.wait_for()


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestFileDialogs(Page):
    def test_a_project_is_chosen_by_a_click_and_opened_by_two(self):
        other = os.path.join(self.top, "Album")                  # (the first row: what lies in it came under the pointer)
        os.makedirs(os.path.join(other, "media"))
        shutil.copy(os.path.join(self.dir, "project.oncemore.json"), other)
        row = "#fb-list [data-dir='Album']"
        with sync_playwright() as p:
            page = self.page(p)
            self.command(page, "runCommand('open_project')", row)
            page.click(row)
            self.assertEqual(page.evaluate("[...document.querySelectorAll('#fb-list [aria-selected=true]')].map((e) => e.dataset.dir).concat($('#fb-path').value)"),
                             ["Album", other])
            page.dblclick(row)
            until(page, f"{GONE} && S.dir === {json.dumps(other)}")
            # with the keyboard: the list has the focus, the arrows go through it, Enter opens what is chosen
            self.command(page, "runCommand('open_project')", row)
            until(page, "document.activeElement.closest('#fb-list')")
            page.keyboard.press("Home")
            self.assertEqual(page.evaluate("document.activeElement.dataset.dir"), "Album")
            page.keyboard.press("End")
            self.assertEqual(page.evaluate("document.activeElement.dataset.dir"), "Recital")
            page.keyboard.press("Space")
            self.assertEqual(page.input_value("#fb-path"), self.dir)
            page.keyboard.press("Enter")
            until(page, f"{GONE} && S.dir === {json.dumps(self.dir)}")
            self.fine()

    def test_a_double_click_goes_one_folder_deep(self):
        base = os.path.join(self.top, "Files")          # (between the two projects above)
        os.makedirs(os.path.join(base, "deep", "A", "B"))
        with sync_playwright() as p:
            page = self.page(p)
            for name in ("link_files", "burn_image"):
                self.command(page, f"runCommand('{name}')", "#fb-path")
                until(page, "$('#fb-path').value")
                page.fill("#fb-path", base)
                page.keyboard.press("Enter")
                page.locator("#fb-list [data-dir=deep]").wait_for()
                box = page.locator("#fb-list [data-dir=deep]").bounding_box()
                page.mouse.move(box["x"] + 40, box["y"] + box["height"] / 2)
                page.mouse.down()
                page.mouse.up()
                page.locator("#fb-list [data-dir=A]").wait_for()      # (what is in it lies under the pointer now)
                page.mouse.down(click_count=2)
                page.mouse.up(click_count=2)
                # (one question more, answered after the one a press would have asked)
                page.evaluate("async (path) => { await api('/api/dirs?' + new URLSearchParams({ path })); await new Promise((r) => setTimeout(r)); }", base)
                self.assertEqual(page.input_value("#fb-path"), os.path.join(base, "deep"), name)
                page.evaluate("closeModal()")
            self.fine()

    def test_a_quick_disc_says_what_it_is(self):
        with sync_playwright() as p:
            page = self.page(p)
            said = {}
            for name in ("new_project", "quick_disc"):
                self.command(page, f"runCommand('{name}')", "#fb-name")
                said[name] = page.evaluate("[$('#modal-body h2').textContent, $('#modal-body .hint').textContent, document.activeElement.id]")
                page.evaluate("closeModal()")
            self.assertEqual(said["quick_disc"][::2], ["クイックディスク", "fb-name"])
            self.assertEqual(said["new_project"][::2], ["新規プロジェクト", "fb-name"])
            self.assertNotEqual(said["quick_disc"][1], said["new_project"][1])
            self.fine()

    def test_files_for_computers_are_ticked_and_a_missing_one_is_said(self):
        os.makedirs(os.path.join(self.dir, "extras"))
        with open(os.path.join(self.dir, "extras", "songs.txt"), "w") as f:
            f.write("x")
        os.makedirs(os.path.join(self.dir, "extras", "VIDEO_TS"))

        def kept():
            with open(os.path.join(self.dir, "project.oncemore.json"), encoding="utf-8") as f:
                return json.load(f)["disc"].get("rom_files")
        with sync_playwright() as p:
            page = self.page(p)
            self.command(page, "runCommand('rom_folder')", "#fb-list [data-rom='extras/']")
            page.fill("#rom-list", "プログラム.pdf")
            page.click("#rom-ok")
            until(page, "$('#fb-err').textContent")
            self.assertIn("プログラム.pdf", page.text_content("#fb-err"))
            self.assertEqual([page.evaluate(GONE), kept()], [False, None])
            # the list goes into a folder, and a tick writes the line
            page.fill("#rom-list", "")
            page.click("#fb-list [data-dir=extras]")
            page.check("#fb-list [data-rom='extras/songs.txt']")
            self.assertEqual(page.input_value("#rom-list"), "extras/songs.txt")
            page.click("#rom-ok")
            until(page, GONE)
            page.evaluate("flushSave()")
            self.assertEqual(kept(), ["extras/songs.txt"])
            # typed in the disc's settings: said under the field, and gone when it is put right
            page.evaluate("select('disc')")
            bad = "$('#rom-files').parentElement.querySelector('.field-err')"
            for typed, says in (("nichts.txt", "nichts.txt"), ("extras/VIDEO_TS", page.evaluate("t('rom_own')")), ("extras/", None)):
                page.fill("#rom-files", typed)
                page.keyboard.press("Tab")
                until(page, f"{bad}?.textContent.includes({json.dumps(says)})" if says else f"!{bad}")
            self.assertEqual(page.input_value("#rom-files"), "extras/")
            self.fine()


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestDialogs(Page):
    def test_a_dialog_begins_in_its_field_and_enter_does_what_its_button_does(self):
        with sync_playwright() as p:
            page = self.page(p)
            until(page, "titleLength(P().titles[0]) > 0")
            for js, field, typed, done in (
                    ("select('title', 't1'); runCommand('rename')", "rn-name", "発表会", f"{GONE} && P().titles[0].name === '発表会'"),
                    ("S.ciLast = { n: 5, unit: 1 }; runCommand('chapters_interval')", "ci-n", "3", f"{GONE} && chaptersOf(P().titles[0]).length > 2"),
                    ("select('menu', 'main'); newGuideBox()", "g-pos", "123", f"{GONE} && curMenu().guides?.horizontal.includes(123)"),
                    ("saveTemplateBox()", None, "メニューの型", "!document.querySelector('#modal-body .primary')"),
                    ("saveProjectTemplateBox()", "ptpl-name", "型", "!document.querySelector('#modal-body .primary')")):
                with self.subTest(js):
                    self.command(page, js)
                    until(page, f"document.activeElement.id === '{field}'" if field else "document.activeElement.matches('#modal-body input')")
                    page.keyboard.type(typed)
                    page.keyboard.press("Enter")
                    until(page, done)
                    page.evaluate("closeModal()")
            # Enter that ends a conversion is the input method's; a disc is burned by its button alone
            self.command(page, "select('title', 't1'); runCommand('rename')")
            page.evaluate("$('#rn-name').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', keyCode: 229, bubbles: true, cancelable: true }))")
            self.assertFalse(page.evaluate(GONE))
            self.command(page, """openModal('<h2>x</h2><input id="copies"><div class="dlg-buttons"><button class="primary" id="bi-go">x</button></div>');
                                  $('#bi-go').onclick = () => (S.burned = true);""", "#copies")
            page.press("#copies", "Enter")
            self.assertFalse(page.evaluate("!!S.burned"))
            self.fine()

    def test_the_preferences_take_what_is_typed_or_say_why_not(self):
        with sync_playwright() as p:
            page = self.page(p)
            self.command(page, "runCommand('preferences')")
            until(page, "$('#pref-cache-limit').value !== ''")
            kept = lambda: page.evaluate("api('/api/settings').then((s) => [s.cache_dir || null, s.cache_limit_gb, s.encoder_threads || 0])")
            before, limit, where = kept(), page.input_value("#pref-cache-limit"), os.path.join(self.top, "cache")
            says = lambda q: f"document.querySelector('{q}').closest('.field').querySelector('.field-err')"
            for q, typed, why, shown in (("#pref-cache", "cache", "cache_path_bad", "cache"), ("#pref-cache-limit", "-5", "cache_limit_bad", limit),
                                         ("#pref-threads", "-3", "enc_threads_bad", "")):
                with self.subTest(q):
                    page.fill(q, typed)
                    page.keyboard.press("Tab")
                    until(page, f"{says(q)}?.textContent === t('{why}')")
                    self.assertEqual(page.input_value(q), shown)
            self.assertEqual(kept(), before)
            # Enter in the folder's field is enough
            for folder in (where, ""):
                page.fill("#pref-cache", folder)
                page.keyboard.press("Enter")
                until(page, "!" + says("#pref-cache"))
                for _ in range(100):
                    if kept()[0] == (folder or None):
                        break
                self.assertEqual(kept()[0], folder or None)
            # so is a preset without a name
            self.command(page, "encodePresetsBox('t1')", "#ep-name")
            page.fill("#ep-name", "")
            page.keyboard.press("Enter")
            until(page, "$('#modal-body .field-err')?.textContent === t('name_empty')")
            self.fine()

    def test_brightness_and_the_classic_skin_in_the_light_look(self):
        ground = "getComputedStyle(document.querySelector('#p-center')).backgroundColor"
        with sync_playwright() as p:
            page = self.page(p)
            plain = {}
            for theme in ("light", "dark"):
                for skin in ("modern", "classic"):
                    page.evaluate(LOOK, [theme, skin])
                    self.command(page, "runCommand('preferences')", "#pref-bright")
                    seen = []
                    for key in ("Home", "End"):
                        page.focus("#pref-bright")
                        page.keyboard.press(key)
                        seen.append(page.evaluate(ground))
                    page.click("#pref-bright-def")
                    plain[theme, skin] = page.evaluate(ground)
                    self.assertEqual(len({*seen, plain[theme, skin]}), 3, (theme, skin, seen))
                    page.evaluate("closeModal()")
                self.assertNotEqual(plain[theme, "modern"], plain[theme, "classic"])
            # what is written on a black plate over the picture, or over the whole page, is read in every look
            page.evaluate("select('title', 't3')")
            page.locator("#ss-hint").wait_for()
            for theme, skin in plain:
                page.evaluate(LOOK, [theme, skin])
                for q in ("#ss-hint", ".viewer .proxy-msg", "#drop-overlay > div"):
                    self.assertGreaterEqual(page.evaluate(CONTRAST, q), 4.5, (theme, skin, q))
            self.fine()


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestPlaces(Page):
    def test_undo_and_the_preview_come_back_to_what_was_open(self):
        with sync_playwright() as p:
            page = self.page(p)
            for view, id in (("title", "t2"), ("menu", "main"), ("playlist", "best")):
                page.evaluate("([v, i]) => { select(v, i); document.activeElement?.blur(); }", [view, id])
                page.keyboard.press(f"{mod(page)}+d")
                until(page, f"S.sel.view === '{view}' && S.sel.id !== '{id}'")
                copy = page.evaluate("S.sel.id")
                page.keyboard.press(f"{mod(page)}+z")
                until(page, f"S.sel.id !== '{copy}'")
                self.assertEqual(page.evaluate("[S.sel.view, S.sel.id]"), [view, id])
            # the preview is a window: moved by its title, sized at its corner, closed by Esc
            page.evaluate("flushSave()")
            page.reload()
            until(page, "S.project?.titles?.length && S.sel?.view === 'menu'")
            page.keyboard.press("Shift+Space")
            until(page, "!$('#pv-window').hidden")
            box = "(() => { const r = $('#pv-window').getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y)]; })()"
            x, y = page.evaluate(box)
            page.mouse.move(x + 60, y + 12)
            page.mouse.down()
            page.mouse.move(x + 20, y + 72, steps=4)
            page.mouse.up()
            self.assertEqual(page.evaluate(f"[...{box}, getComputedStyle($('#pv-window')).resize]"), [x - 40, y + 60, "both"])
            page.keyboard.press("Escape")
            until(page, "$('#pv-window').hidden")
            self.assertEqual(page.evaluate("[S.sel.view, S.sel.id]"), ["menu", "main"])
            self.fine()

    def test_layers_with_the_keyboard_and_their_menu(self):
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate("select('menu', 'main')")
            row = "#layers .layer-row[data-lk]"
            page.locator(row).first.wait_for()
            self.assertEqual(page.locator(row + "[tabindex='0']").count(), 1)
            page.focus(row + "[tabindex='0']")
            chosen = "[S.element?.kind + S.element?.i, document.activeElement.dataset.lk + document.activeElement.dataset.li]"
            for key, want in (("Enter", 0), ("ArrowDown", 1), ("End", -1), ("Home", 0)):
                page.keyboard.press(key)
                r = page.locator(row).nth(want)
                name = r.get_attribute("data-lk") + r.get_attribute("data-li")
                until(page, f"S.element?.kind + S.element?.i === '{name}'")
                self.assertEqual(page.evaluate(chosen), [name, name], key)
            n = page.locator(row).count()
            page.keyboard.press("Delete")
            until(page, f"document.querySelectorAll('{row}').length === {n - 1}")
            # its menu is the one it has on the menu itself; a title's has a new name for it
            for q, want in ((row, "複製"), (".nav-item[data-view=title][data-id=t2]", "名前を変更…")):
                page.locator(q).first.click(button="right")
                page.locator(".popup").wait_for()
                self.assertIn(want, page.evaluate("[...document.querySelectorAll('.popup .lbl')].map((x) => x.textContent)"))
                if want == "名前を変更…":
                    page.locator(".popup button", has_text=want).click()
                    page.locator("#rn-name").wait_for()
                    self.assertEqual(page.input_value("#rn-name"), "Joined")
                page.keyboard.press("Escape")
            self.fine()

    def test_what_a_job_draws_anew_keeps_the_focus(self):
        # (drawn every moment while a build, the queue or a burn runs: Tab came no further than its first button)
        stays = '''(q) => { const was = document.querySelector(q); was.focus(); %s;
                   const now = document.activeElement; return now !== was && now.matches(q); }'''
        with sync_playwright() as p:
            page = self.page(p)
            page.evaluate('''() => { S.job = { id: 'x', done: false, pausable: true }; select('build');
                             S.jobEvents = [{ event: 'step', step: 'encode', item: 't1', message: '' }]; renderSidebar(); }''')
            for draw, places in (("renderBuild($('#sidebar'), true)", ["#pause-job", "#cancel-job"]),
                                 ("renderSidebar()", ["#pause-job", "#cancel-job", "#bformat", "[name=kind][value=folder]"])):
                for q in places:
                    self.assertTrue(page.evaluate(stays % draw, q), (draw, q))
            page.evaluate("() => { $('#cancel-job').focus(); jobAskStop(false); renderBuild($('#sidebar'), true); }")
            page.keyboard.press("Escape")                            # (Go on: Cancel has the focus again)
            until(page, "document.activeElement.id === 'cancel-job'")
            page.evaluate("() => { S.transcoding = { id: 'y', kind: 'transcode', text: 'Concert', pausable: true }; renderStatus(); }")
            for q in ("#st-pause", "#st-cancel", "#st-issues"):
                self.assertTrue(page.evaluate(stays % "renderStatus()", q), q)
            queue = "queueShow(%s)" % json.dumps([{"id": k, "name": f"Disc {k}", "dir": "/x", "format": "dvd", "kind": "iso", "state": s}
                                                 for k, s in enumerate(("running", "waiting", "waiting", "waiting"))])
            for q in ("[data-q-cancel='0']", "[data-q-down='2']", "[data-q-remove='3']", "#queue-other"):
                self.assertTrue(page.evaluate("(q) => { %s; return (%s)(q); }" % (queue, stays % queue), q), q)
            self.fine()

    def test_every_grey_command_says_what_it_waits_for(self):
        grey = "[...document.querySelectorAll('.popup button[disabled]')].map((b) => [b.querySelector('.lbl').textContent, b.title])"
        with sync_playwright() as p:
            page = self.page(p)
            for view, id, there in (("disc", None, "#rom-files"), ("title", "t1", "#play"), ("playlist", "best", "#main [data-item]"),
                                    ("menu", "main", "#stage .el"), ("menu", "chapters_t1", "#stage .ch-spot")):
                page.evaluate("([v, i]) => select(v, i ?? undefined)", [view, id])
                page.locator(there).first.wait_for()
                said = []
                for i in range(page.locator("#menubar button").count()):
                    page.locator("#menubar button").nth(i).click()
                    page.locator(".popup").first.wait_for()
                    said += page.evaluate(grey)
                    page.keyboard.press("Escape")
                self.assertEqual([x for x, why in said if not why], [], (view, id))
                if view == "menu":                                # (one is open)
                    self.assertNotIn(page.evaluate("t('why_no_menu')"), [why for _, why in said], id)
            # with a rectangle chosen, a shadow waits for words, not for fewer things chosen
            page.evaluate("select('menu', 'main')")
            page.evaluate("runCommand('add_rectangle')")
            until(page, "S.element && !['text', 'button'].includes(S.element.kind)")
            self.assertEqual(page.evaluate("cmdWhy(cmdItem('drop_shadow'))"), page.evaluate("t('why_choose_words')"))
            # and the bin under the list says it too
            page.evaluate("select('disc')")
            self.assertEqual(page.evaluate("[$('#trash').disabled, $('#trash').title]"), [True, page.evaluate("t('why_choose_item')")])
            self.fine()

    def test_a_small_window(self):
        inside = """([box, parts]) => { const b = document.querySelector(box).getBoundingClientRect();
          return [...document.querySelectorAll(parts)].filter((e) => e.getBoundingClientRect().right > b.right + 1).map((e) => e.textContent || e.className); }"""
        with sync_playwright() as p:
            page = self.page(p, (960, 572))
            page.evaluate("select('menu', 'main')")
            page.evaluate("select('playlist', 'best')")
            page.locator("#main [data-item='0'] select").first.wait_for()
            for box, parts in (("#main", "#main [data-item] > *"), ("#center-head", "#center-head .tab"), ("#left-tabs", "#left-tabs .tab")):
                self.assertEqual(page.evaluate(inside, [box, parts]), [], parts)
            self.assertGreater(page.locator("#main [data-item='0'] > select").first.bounding_box()["width"], 120)
            self.assertEqual(page.evaluate("[...document.querySelectorAll('#center-head .tab')].filter((x) => x.title !== x.textContent).length"), 0)
            # every menu ends in the window, and its last entry is reached
            for i in range(page.locator("#menubar button").count()):
                page.locator("#menubar button").nth(i).click()
                page.locator(".popup").first.wait_for()
                page.locator(".popup").first.locator("> button").last.scroll_into_view_if_needed()
                self.assertLessEqual(page.evaluate("Math.max(...[...document.querySelectorAll('.popup, .popup > button:last-child')].map((e) => e.getBoundingClientRect().bottom))"), 572, i)
                page.keyboard.press("Escape")
            # a menu that fits its panel is fitted again when the panel's border was moved
            page.set_viewport_size({"width": 1200, "height": 760})
            page.evaluate("select('menu', 'main')")
            page.locator("#stage .el").first.wait_for()
            b = page.locator(".splitter[data-split=left]").bounding_box()
            x, y = b["x"] + b["width"] / 2, b["y"] + 200
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 150, y, steps=6)
            page.mouse.up()
            until(page, "$('#stage').getBoundingClientRect().width <= $('#main').clientWidth")
            self.fine()


@unittest.skipUnless(sync_playwright, "needs playwright")
class TestStartScreen(Page):
    make = staticmethod(lambda folder: None)

    def test_the_menu_bar_works_without_a_project(self):
        with sync_playwright() as p:
            page = self.page(p, there="document.querySelector('#np-label')")
            page.locator("#menubar button").first.click()
            page.locator(".popup").wait_for()
            self.assertEqual(page.evaluate("[...document.querySelectorAll('.popup button[disabled]')].filter((b) => !b.title).map((b) => b.textContent)"), [])
            page.keyboard.press("Escape")
            for key, head in (("o", "プロジェクトを開く"), ("n", "新規プロジェクト")):
                page.evaluate("document.activeElement?.blur()")
                page.keyboard.press(f"{mod(page)}+{key}")
                page.locator("#modal-body h2", has_text=head).wait_for()
                page.keyboard.press("Escape")
                until(page, GONE)
            # what needs a project stays where it is
            page.evaluate("document.activeElement?.blur()")
            for key in (mod(page) + "+s", mod(page) + "+b", "Delete", mod(page) + "+z"):
                page.keyboard.press(key)
            self.assertEqual(page.evaluate(f"[{GONE}, !!document.querySelector('#np-label')]"), [True, True])
            self.fine()

    def test_a_quick_disc_with_chapters_every_0_minutes_says_so(self):
        with sync_playwright() as p:
            page = self.page(p, there="document.querySelector('#np-label')")
            self.command(page, "quickDiscBox()", "#qd-ch")
            for every, n, says in (("interval", "0", True), ("scenes", None, False), ("interval", None, True), ("interval", "3", False)):
                page.select_option("#qd-ch", every)
                if n:
                    page.fill("#qd-n", n)
                    page.keyboard.press("Tab")
                until(page, "$('#modal-body .field-err')?.textContent === t('qd_every_bad')" if says else "!$('#modal-body .field-err')")
            self.fine()


class TestTheMacsMenuBar(unittest.TestCase):
    def test_a_grey_submenu_says_why_there_too(self):
        with open(os.path.join(ROOT, "macos", "Oncemore", "main.swift"), encoding="utf-8") as f:
            text = f.read()
        sub = text[text.index('if let sub = d["sub"]'):]
        self.assertIn("item.toolTip = why", sub[:sub.index("return item")])


if __name__ == "__main__":
    unittest.main()
