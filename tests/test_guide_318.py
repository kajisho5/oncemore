"""§318: Help > What do you want to do? (issue #205).

A task picked takes the person to where it is done (a dialog opened, a
setting shown and lit), and a chart for writing out the disc ends in the
Build panel with the format and output chosen or in the Burn disc image
dialog. The entries are one table in app.js; these tests run every one of
them in the app, so a setting or dialog moved or renamed fails here instead
of leaving the help pointing at nothing."""

import os
import re
import shutil
import tempfile
import time
import unittest
from unittest import mock

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "oncemore", "gui", "static")


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


def block(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


def i18n(js):
    body = block(js, "const I18N = {", "\n};")
    en, ja = body.split("\n  ja: {")
    key = re.compile(r"(?:^|[{,\s])([a-z][a-z0-9_]*):\s*\"", re.M)
    return set(key.findall(en)), set(key.findall(ja))


class TestGuideTable(unittest.TestCase):
    """What the table points at exists: commands, labels, help sections."""

    @classmethod
    def setUpClass(cls):
        cls.js = read("app.js")
        cls.table = block(cls.js, "const GUIDE = [", "\n];")
        cls.chart = block(cls.js, "const GUIDE_BUILD =", "// a label without")
        cls.en, cls.ja = i18n(cls.js)
        commands = block(cls.js, "const COMMANDS = {", "\n};")
        cls.commands = set(re.findall(r"^\s+([a-z0-9_]+): [{a-zA-Z]", commands, re.M))

    def test_entries(self):
        ids = re.findall(r'\{ id: "([a-z_]+)", group: "([a-z]+)"', self.table)
        self.assertGreaterEqual(len(ids), 25)
        groups = re.search(r"const GUIDE_GROUPS = \[([^\]]*)\]", self.js).group(1)
        for gid, group in ids:
            self.assertIn(f'"{group}"', groups, gid)
            for keys in (self.en, self.ja):
                self.assertIn("gd_" + gid, keys)
        # the issue's list (#205) is covered
        for need in ("chapters_names", "thumb_disc", "thumb_title", "chapter_menu", "chapters_per_page",
                     "chapters_jingle", "names_look", "write_out", "burn_iso"):
            self.assertIn(need, dict(ids), need)

    def test_commands_and_labels(self):
        text = self.table + self.chart
        cmds = set(re.findall(r'cmd: "([a-z0-9_]+)"', text))
        self.assertTrue(cmds)
        self.assertEqual(cmds - self.commands, set())
        for c in cmds:
            self.assertIn("cmd_" + c, self.en)
        labels = set()
        for where in re.findall(r"where: \[([^\]]*)\]", text):
            labels |= set(re.findall(r'(?<!=== )"([a-z0-9_]+)"', where))
        labels |= set(re.findall(r'label: "([a-z0-9_]+)"', text))
        labels |= {"build_iso", "build_folder", "build_bdmv", "build_disc", "build_bd_disc", "format_dvd",
                   "format_bluray", "bi_copies"}
        self.assertEqual(labels - self.en, set())
        self.assertEqual(labels - self.ja, set())

    def test_help_sections(self):
        anchors = set(re.findall(r'manual: "([a-z-]+)"', self.table + self.chart)) | {"guide"}
        for name in ("manual-en.md", "manual-ja.md"):
            md = read(name)
            for a in anchors:
                self.assertRegex(md, r"\{#" + a + r"\}", (name, a))

    def test_in_the_help_menu_with_a_key(self):
        self.assertIn('["m_help", ["help", "guide", "assistant", "shortcuts"', self.js)
        self.assertIn('guide: { key: "shift+f1"', self.js)
        self.assertEqual(self.js.count('key: "shift+f1"'), 1)


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestGuideInTheApp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-guide-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def open(self, p, locale="en-US"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.dismiss())
        page.on("filechooser", lambda fc: None)
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.locator(".nav-item[data-view=title][data-id=t1]").wait_for(timeout=120000)
        return browser, page, errors

    def guide(self, page, tab=None):
        page.keyboard.press("Escape")
        page.evaluate(f"guideBox({tab!r})" if tab else "guideBox('tasks')")
        page.locator("#guide").wait_for()

    def landed(self, page, gid):
        page.wait_for_function(f"() => S.guideLanded && S.guideLanded.id === {gid!r} && S.guideLanded.ok", timeout=10000)
        # (the burn dialog's folder list, read before the dialog is closed)
        page.wait_for_function("() => !document.querySelector('#fb-list') || document.querySelector('#fb-path').value !== ''")

    def in_view(self, page, selector):
        """The element is shown and inside the visible part of every box that scrolls it."""
        return page.evaluate("""(sel) => {
          const el = document.querySelector(sel);
          if (!el || el.offsetParent === null) return false;
          const r = el.getBoundingClientRect();
          for (let p = el.parentElement; p; p = p.parentElement) {
            const q = p.getBoundingClientRect();
            if (p.scrollHeight > p.clientHeight + 1 && /(auto|scroll)/.test(getComputedStyle(p).overflowY)
                && (r.bottom <= q.top || r.top >= q.bottom)) return false;
          }
          return r.bottom > 0 && r.top < innerHeight;
        }""", selector)

    def lit(self, page, selector):
        return page.evaluate("""(sel) => { const el = document.querySelector(sel);
          return !!el && !!(el.closest('label.field, div.field, .frow') || el).classList.contains('guide-flash'); }""", selector)

    def test_every_entry_lands(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            # Help > What do you want to do?, from the menu bar
            page.click("#menubar > button:has-text('Help')")
            page.click(".popup button:has-text('What do you want to do?')")
            page.locator("#guide").wait_for()
            page.evaluate("GUIDE_LIGHT.ms = 60000")     # (looked at below, however long that takes here; §548)
            ids = page.evaluate("GUIDE.filter((g) => !g.in2 || is2()).map((g) => [g.id, g.go.at || null])")
            self.assertEqual(page.locator("[data-guide]").count(), len(ids))
            for gid, at in ids:
                self.guide(page)
                page.click(f"[data-guide={gid}]")
                self.landed(page, gid)
                if at:
                    self.assertTrue(self.in_view(page, at), (gid, at))
                    self.assertTrue(self.lit(page, at), (gid, at))
            # the key: Shift+F1
            page.keyboard.press("Escape")
            page.locator("#modal").wait_for(state="hidden")
            page.evaluate("select('title', 't2')")     # (the Preview window, left open, covers the list)
            page.keyboard.press("Shift+F1")
            page.locator("#guide").wait_for()
            self.assertEqual(errors, [])
            browser.close()

    def test_the_light_counts_from_when_it_is_seen(self):
        """A Mac busy with drawing the place shows its light for as long as any other (DECISIONS §548)."""
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("""() => {
              const flash = guideFlash;
              // (the work the browser has with the place once it is lit: longer than the light)
              guideFlash = (el, sel) => { flash(el, sel); const t = Date.now(); while (Date.now() - t < GUIDE_LIGHT.ms + 600); window.free = Date.now(); };
            }""")
            self.guide(page)
            gid, at = page.evaluate("GUIDE.filter((g) => (!g.in2 || is2()) && g.go.at).map((g) => [g.id, g.go.at])[0]")
            page.click(f"[data-guide={gid}]")
            self.landed(page, gid)
            page.evaluate("() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(ok, 250))))")
            self.assertTrue(self.lit(page, at), (gid, at))
            page.wait_for_function("() => !document.querySelector('.guide-flash')")
            self.assertGreater(page.evaluate("Date.now() - free"), 2400)
            self.assertEqual(errors, [])
            browser.close()

    def test_lands_once_its_dialog_is_open(self):
        """An entry whose command asks the server before its dialog opens
        (New menu reads the templates) lands once the dialog is open, so
        the guide opened next is not drawn over by it (§367)."""
        from oncemore.gui import server
        real = server.Handler.api_get_templates

        def slow(handler, q):
            time.sleep(1.0)
            return real(handler, q)

        with mock.patch.object(server.Handler, "api_get_templates", slow), sync_playwright() as p:
            browser, page, errors = self.open(p)
            self.guide(page)
            page.click("[data-guide=new_menu]")
            self.landed(page, "new_menu")
            self.assertTrue(page.is_visible(".template-list"))
            self.guide(page)
            page.wait_for_timeout(1500)
            self.assertTrue(page.is_visible("[data-guide=chapter_menu]"))
            self.assertEqual(errors, [])
            browser.close()

    def test_the_places_of_issue_205(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "ja-JP")
            # the thumbnail offset: the disc's Properties, scrolled to and lit
            self.guide(page)
            self.assertIn("サムネイルの位置（秒）", page.inner_text("[data-guide=thumb_disc]"))
            self.assertIn("プロパティ › ディスク", page.inner_text("[data-guide=thumb_disc]"))
            page.click("[data-guide=thumb_disc]")
            self.landed(page, "thumb_disc")
            self.assertEqual(page.evaluate("S.sel.view"), "disc")
            sel = "#inspector input[data-k=thumbnail_offset]"
            self.assertTrue(self.in_view(page, sel))
            self.assertTrue(self.lit(page, sel))
            self.assertEqual(page.evaluate("document.activeElement.dataset.k"), "thumbnail_offset")
            # chapters a page: the title's chapter menu, from the disc view
            self.guide(page)
            page.click("[data-guide=chapters_per_page]")
            self.landed(page, "chapters_per_page")
            self.assertEqual(page.evaluate("S.sel.view"), "title")
            self.assertTrue(self.in_view(page, "[data-cmn=chapters_per_page]"))
            # chapters where a jingle plays: the names dialog, marker mode
            self.guide(page)
            page.click("[data-guide=chapters_jingle]")
            self.landed(page, "chapters_jingle")
            self.assertEqual(page.input_value("#nl-by"), "marker")
            self.assertTrue(page.is_visible("#nl-sound-choose"))
            self.assertTrue(self.lit(page, "#nl-marker"))
            # the look of the names menu: the dialog with its look open
            self.guide(page)
            page.click("[data-guide=names_look]")
            self.landed(page, "names_look")
            self.assertTrue(page.evaluate("document.querySelector('#nl-look').open"))
            # link a button: a button of a menu chosen, its link field focused
            self.guide(page)
            page.click("[data-guide=link_button]")
            self.landed(page, "link_button")
            self.assertEqual(page.evaluate("[S.sel.view, S.element && S.element.kind]"), ["menu", "button"])
            self.assertEqual(page.evaluate("document.activeElement.dataset.k"), "action")
            # the generated chapter menu, opened
            self.guide(page)
            page.click("[data-guide=open_chapter_menu]")
            self.landed(page, "open_chapter_menu")
            self.assertEqual(page.evaluate("S.sel"), {"view": "menu", "id": "chapters"})
            # the search narrows the list
            self.guide(page)
            page.fill("#gd-search", "ジングル")
            self.assertEqual(page.locator("[data-guide]:visible").count(), 1)
            self.assertEqual(errors, [])
            browser.close()

    def test_the_chart(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            self.guide(page)
            page.click("[data-gdtab=chart]")
            page.locator("#gd-chart").wait_for()
            nodes = page.locator("[data-chart]").count()
            self.assertGreaterEqual(nodes, 30)
            # an arrow into every box but the first, drawn where the boxes are
            page.wait_for_function(f"() => document.querySelectorAll('#gd-chart .gd-line').length === {nodes - 1}")
            d = page.get_attribute("#gd-chart .gd-line[data-to=dvd]", "d")
            self.assertRegex(d, r"^M[\d.]+,[\d.]+ C")
            self.assertIn("Build › Blu-ray › Disc image (.iso)", page.inner_text("[data-chart=bluray_iso_go]"))
            # a branch chosen: the others step back
            page.click("[data-chart=dvd]")
            self.assertIn("gd-off", page.get_attribute("[data-chart=bluray]", "class"))
            self.assertNotIn("gd-off", page.get_attribute("[data-chart=dvd_copies_burn]", "class"))
            self.assertNotIn("gd-off", page.get_attribute("[data-chart=out]", "class"))
            # each end: the Build panel with the format and the output chosen
            for leaf, fmt, check in (("bluray_iso_go", "bluray", "input[name=kind][value=iso]"),
                                     ("dvd_folder_go", "dvd", "input[name=kind][value=folder]"),
                                     ("dvd_disc_go", "dvd", "input[name=kind][value=disc]"),
                                     ("mp4_joined_go", "mp4", "input[name=mp4kind][value=joined]"),
                                     ("mp4_titles_go", "mp4", "input[name=mp4kind][value=titles]")):
                self.guide(page, "chart")
                page.click(f"[data-chart={leaf}]")
                self.landed(page, leaf)
                self.assertEqual(page.input_value("#bformat"), fmt, leaf)
                self.assertTrue(page.is_checked(check), leaf)
                self.assertTrue(self.lit(page, check), leaf)
            self.assertTrue(page.is_visible("#recorder-pick") or page.evaluate("S.buildKind") == "disc")
            # several copies of an image: the burn dialog, the next copy by itself
            self.guide(page, "chart")
            page.evaluate("S.burnAuto = false")
            page.click("[data-chart=iso_copies_go]")
            self.landed(page, "iso_copies_go")
            self.assertTrue(page.is_visible("#fb-list"))
            self.assertTrue(page.evaluate("S.burnAuto"))
            self.guide(page, "chart")
            page.click("[data-chart=iso_one_go]")
            self.landed(page, "iso_one_go")
            self.assertFalse(page.evaluate("S.burnAuto"))
            # AVCHD: the help, at its section; from 2.0 the Build panel makes it
            self.guide(page, "chart")
            page.click("[data-chart=avchd_go]")
            self.landed(page, "avchd_go")
            if page.evaluate("is2()"):
                self.assertEqual(page.input_value("#bformat"), "avchd")
                self.assertTrue(page.is_visible("#bavchd-motion"))
            else:
                self.assertTrue(page.is_visible("#help-avchd"))
            # from the task list: the chart
            self.guide(page)
            page.click("[data-guide=write_out]")
            page.locator("#gd-chart").wait_for()
            self.assertEqual(errors, [])
            browser.close()

    def test_the_chart_in_japanese_and_light(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, "ja-JP")
            for theme in ("light", "dark"):
                page.evaluate(f"store.set('theme', {theme!r}); applyTheme()")
                self.guide(page, "chart")
                page.wait_for_function("() => document.querySelectorAll('#gd-chart .gd-line').length > 0")
                self.assertIn("ビルド › Blu-ray › ディスクイメージ（.iso）", page.inner_text("[data-chart=bluray_iso_go]"))
                self.assertIn("ファイル › ディスクイメージを書き込む… › 枚数", page.inner_text("[data-chart=dvd_copies_burn]"))
                stroke = page.evaluate("getComputedStyle(document.querySelector('#gd-chart .gd-line')).stroke")
                self.assertNotIn(stroke, ("none", "", "rgba(0, 0, 0, 0)"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
