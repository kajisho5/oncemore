"""The app, fifth round of checks: a chapter's name refused in the app's
language; the names dialog reading the look of the list already written;
the disc's label never emptied; the scene dialog's messages and its gap of
0; the menu editor showing the disc's thumbnail offset and theme; Properties
labels whole on hover; Enter and Esc left to a Japanese input method; the
disc's numbers kept in their range."""

import json
import os
import re
import shutil
import tempfile
import unittest
from urllib.parse import parse_qs, urlparse

from oncemore import silencechapters as sc

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAppRound5(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-r5-gui-")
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

    def open(self, p, view, locale="en-US"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: str(e).endswith("due to access control checks.")      # (WebKit: a request left behind)
                or errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def saved(self, page):
        from .test_gui import TestGuiBrowser
        TestGuiBrowser.wait_saved(self, page)

    def until(self, page, test, what):
        for _ in range(100):
            d = self.project()
            if test(d):
                return d
            page.wait_for_timeout(100)
        raise AssertionError(f"{what}: {self.project()['disc']}")

    def test_chapter_rename_refused_in_japanese(self):
        # the server's refusal of a chapter's new name said in Japanese
        # (the glyph and the empty name), the name typed taken back
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]", "ja-JP")
            said = []
            page.on("dialog", lambda d: (said.append(d.message), d.accept()))
            page.wait_for_selector("[data-ch-name='1']")
            for msg, ja in (("name B \U0001F483 has a character no menu font draws",
                             "メニューに描けない文字"),
                            ("chapter 2 has a name button; its name cannot be empty",
                             "チャプター 2 には名前のボタンがあるため")):
                page.evaluate("""(msg) => { window.api = async (url, o) => {
                    const e = new Error(msg); e.data = {error: msg, hint: 'Take it out.'};
                    e.status = 422; throw e; }; }""", msg)
                before = page.input_value("[data-ch-name='1']")
                page.fill("[data-ch-name='1']", "x")
                page.press("[data-ch-name='1']", "Tab")
                for _ in range(50):
                    if len(said) and said[-1]:
                        break
                    page.wait_for_timeout(100)
                self.assertIn(ja, said[-1])
                self.assertNotIn("cannot", said[-1])
                self.assertEqual(page.input_value("[data-ch-name='1']"), before)
            self.assertEqual(len(said), 2)
            self.assertEqual(errors, [])
            browser.close()

    def test_names_dialog_reads_the_list_written(self):
        # after a reload (no settings in the dialog) the look of the list
        # already written is in the dialog, and sent again as it is
        cases = [
            ({"playall_label": "ALL", "prev_label": "BACK", "next_label": "MORE",
              "label_format": "No.{n} {name}", "highlight_color": "#00FF00",
              "background_color": "#203040", "text_color": "#EEEEEE",
              "per_page": 2, "columns": 1}, 6),
            ({"label_format": "{n:03d}. {name}", "per_page": 6, "columns": 3}, 5),
            ({"per_page": 8}, 7),           # (two columns: the default, not sent)
            ({}, 3),
        ]
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            for options, n in cases:
                data = self.project()
                data["menus"] = [m for m in data["menus"] if not sc.names_of(m, "t1")]
                sc.apply(data, "t1", {"chapters": [i * 3.0 for i in range(n)],
                                      "names": [f"Act {chr(65 + i)}" for i in range(n)]},
                         options=options)
                self.put(data)
                page.reload()
                page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
                page.wait_for_selector("#scrub")
                page.evaluate("window.oncemoreCommand('chapters_list')")
                page.wait_for_selector("#nl-look")
                self.assertEqual(page.evaluate("nlMenuOptions()"), options, options)
                if "playall_label" in options:
                    self.assertEqual(page.input_value("[data-nl=playall_label]"), "ALL")
                    self.assertTrue(page.is_checked("[data-nlc=highlight_color]"))
                    self.assertFalse(page.is_checked("[data-nlc=select_color]"))
                page.evaluate("closeModal()")
            self.assertEqual(errors, [])
            browser.close()

    def test_disc_label_cleared(self):
        # an emptied label stays as it was: the project stays valid
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=disc]")
            page.fill("#inspector [data-k=label]", "NEW_NAME")
            page.press("#inspector [data-k=label]", "Tab")
            self.until(page, lambda d: d["disc"].get("label") == "NEW_NAME", "renamed")
            page.fill("#inspector [data-k=label]", "  ")
            page.press("#inspector [data-k=label]", "Tab")
            self.saved(page)
            page.wait_for_timeout(500)
            self.assertEqual(self.project()["disc"].get("label"), "NEW_NAME")
            self.assertEqual(page.input_value("#inspector [data-k=label]"), "NEW_NAME")
            self.assertEqual(errors, [])
            browser.close()

    def test_disc_numbers_clamped(self):
        # a number typed out of range is brought into it, as the chapter
        # menu's are, not emptied
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=disc]")
            # (§310: an offset of any length, a size 2 to 576)
            for key, typed, want in (("thumbnail_offset", "500", 500), ("thumbnail_offset", "-3", 0),
                                     ("theme.font_size", "1000", 576), ("theme.font_size", "1", 2), ("theme.menu_duration", "0.2", 1),
                                     ("theme.menu_duration", "9999", 1800), ("thumbnail_offset", "2.5", 2.5)):
                sel = f"#inspector [data-k='{key}']"
                page.fill(sel, typed)
                page.press(sel, "Tab")

                def got(d, key=key):
                    o = d["disc"]
                    for k in key.split("."):
                        o = (o or {}).get(k)
                    return o
                self.until(page, lambda d, want=want, got=got: got(d) == want, f"{key} {typed}")
                self.assertEqual(page.input_value(sel), str(want))
            self.assertEqual(errors, [])
            browser.close()

    def test_scene_dialog_messages(self):
        # the server's refusals in Japanese, its hint kept; a gap of 0 is
        # sent (and refused), only an empty one is 10 s
        sent = []
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]", "ja-JP")
            page.on("request", lambda r: sent.append(json.loads(r.post_data))
                    if r.url.split("?")[0].endswith("/api/scenes") else None)
            page.wait_for_selector("#scrub")
            page.evaluate("window.oncemoreCommand('chapters_scenes')")
            page.fill("#sc-gap", "0")
            page.click("#sc-find")
            page.wait_for_selector("#sc-preview:has-text('最小間隔')")
            self.assertIn("最小間隔 0 秒", page.inner_text("#sc-preview"))
            self.assertEqual(sent[-1]["min_gap"], 0)
            page.fill("#sc-gap", "")
            page.fill("#sc-threshold", "0.01")
            page.click("#sc-find")
            page.wait_for_selector("#sc-preview:has-text('しきい値')")
            self.assertIn("高は 0.2", page.inner_text("#sc-preview"))
            self.assertEqual(sent[-1]["min_gap"], 10)
            self.assertEqual(page.evaluate("scError({message: 'not found: media/x.mp4', data: {}})"),
                             "ファイルがありません：media/x.mp4")
            self.assertEqual(page.evaluate(
                "scError({message: 'something else', data: {hint: 'Do this.'}})"),
                "something else Do this.")
            self.assertEqual(errors, [])
            browser.close()

    def _thumb_menu(self, offset):
        data = self.project()
        data["disc"]["thumbnail_offset"] = offset
        main = data["menus"][0]
        main["buttons"].append({"id": "th2", "label": "", "x": 400, "y": 200, "action": "chapter:t1:2",
                                "thumbnail": {"x": 400, "y": 200, "w": 160, "h": 90}})
        main["buttons"].append({"id": "th3", "label": "", "x": 400, "y": 320, "action": "chapter:t1:3",
                                "thumbnail": {"x": 400, "y": 320, "w": 160, "h": 90}})
        self.put(data)

    def test_menu_thumbnail_offset(self):
        # the frame the menu editor shows is the disc's: the thumbnail
        # offset after the chapter's start, no later than half way to the
        # next chapter (chapters at 0, 8 and 16 s)
        self._thumb_menu(3)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            page.wait_for_selector(".thumb-pv img")

            def times():
                return sorted(float(parse_qs(urlparse(s).query)["t"][0]) for s in page.eval_on_selector_all(
                    ".thumb-pv img", "els => els.map((e) => e.getAttribute('src'))"))
            self.assertEqual(times(), [11.0, 19.0])
            data = self.project()
            data["disc"]["thumbnail_offset"] = 10
            self.put(data)
            page.reload()
            page.click(".nav-item[data-view=menu][data-id=main]", timeout=120000)
            page.wait_for_selector(".thumb-pv img")
            self.assertEqual(times(), [12.0, 26.0])         # (half way to 16; the last: 10 s)
            self.assertEqual(errors, [])
            browser.close()

    def test_menu_theme(self):
        # the disc's theme in the menu editor: colours, size, the
        # inspector's fields; the menu's own value over it
        data = self.project()
        data["disc"]["theme"] = {"text_color": "#00FF00", "font_size": 40, "highlight_color": "#FF00FF",
                                 "background_color": "#112233", "menu_duration": 12}
        main = data["menus"][0]
        del main["highlight_color"]
        main.pop("background", None)
        main["buttons"][2]["color"] = "#0000FF"
        self.put(data)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]")
            page.wait_for_selector("#stage .el.button")
            colours = page.eval_on_selector_all(
                "#stage .el.button", "els => els.map((e) => getComputedStyle(e).color)")
            self.assertEqual(colours, ["rgb(255, 0, 255)", "rgb(0, 255, 0)", "rgb(0, 0, 255)"])
            self.assertIn("rgba(17,34,51", page.get_attribute("#stage", "style").replace(" ", ""))
            sizes = page.eval_on_selector_all(
                "#stage .el.button, #stage .el.text", "els => els.map((e) => parseFloat(getComputedStyle(e).fontSize))")
            # (the heading its own 56, first; the buttons 40)
            self.assertAlmostEqual(sizes[-1] / sizes[0], 40 / 56, places=2)
            self.assertEqual(page.get_attribute("#inspector [data-k=font_size]", "placeholder"), "40")
            self.assertEqual(page.input_value("#inspector [data-k=text_color]"), "#00ff00")
            self.assertEqual(page.input_value("#inspector [data-k=background_color]"), "#112233")
            self.assertEqual(page.get_attribute("#inspector [data-k=duration]", "placeholder"), "12")
            self.assertEqual(page.input_value("#inspector [data-cs=highlight_color]"), "#ff00ff")
            self.assertEqual(errors, [])
            browser.close()

    def test_field_labels_whole_on_hover(self):
        # a label cut short in Properties carries its whole text as a tooltip
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=disc]", "ja-JP")
            page.wait_for_selector("#inspector [data-k=thumbnail_offset]")
            page.wait_for_timeout(200)
            spans = page.eval_on_selector_all(
                "#inspector label.field > span:first-child",
                "els => els.filter((e) => e.textContent.trim()).map((e) => [e.textContent.trim(), e.title])")
            self.assertTrue(spans)
            self.assertEqual([s for s in spans if s[0] != s[1]], [])
            page.click(".nav-item[data-view=title][data-id=t1]")
            page.wait_for_selector("#cm-on")
            page.wait_for_timeout(200)
            spans = page.eval_on_selector_all(
                "#inspector label.field > span:first-child",
                "els => els.filter((e) => e.textContent.trim()).map((e) => [e.textContent.trim(), e.title])")
            self.assertTrue(spans)
            self.assertEqual([s for s in spans if s[0] != s[1]], [])
            self.assertEqual(errors, [])
            browser.close()

    def test_enter_and_esc_while_composing(self):
        # Enter (or Esc) that a Japanese input method takes to choose its
        # words does not end typing a label in place, nor close a dialog
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=main]", "ja-JP")
            node = "#stage .el.button[data-i='0']"
            page.wait_for_selector(node)
            page.dblclick(node)
            page.wait_for_selector(node + "[contenteditable=plaintext-only]")
            for init in ("{key: 'Enter', isComposing: true}", "{key: 'Enter', keyCode: 229}",
                         "{key: 'Escape', isComposing: true}"):
                page.evaluate(f"""() => document.querySelector("{node}").dispatchEvent(
                    new KeyboardEvent('keydown', {{...{init}, bubbles: true, cancelable: true}}))""")
                self.assertEqual(page.get_attribute(node, "contenteditable"), "plaintext-only", init)
            page.keyboard.press("Enter")
            page.wait_for_selector(node + ":not([contenteditable=plaintext-only])")
            # a dialog: Esc composing leaves it open; Esc closes it
            page.evaluate("window.oncemoreCommand('preferences')")
            page.wait_for_selector("#modal:not([hidden])")
            page.evaluate("""() => document.activeElement.dispatchEvent(
                new KeyboardEvent('keydown', {key: 'Escape', isComposing: true, bubbles: true}))""")
            self.assertTrue(page.is_visible("#modal"))
            page.keyboard.press("Escape")
            page.wait_for_selector("#modal", state="hidden")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
