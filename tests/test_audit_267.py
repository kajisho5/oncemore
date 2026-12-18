"""Audit #253 items 44 to 49 (DECISIONS §267): a chapter's new name goes to
that chapter when another is added while the server answers; times carry
into the minute (no "00:00:60.000"); chapters replaced as a whole leave a
link to a chapter the title did not have for the check; a script's link to
a button the edit took away opens its menu, as the other links do; a
generated chapter menu stays selected when the project is read again."""

import os
import shutil
import tempfile
import unittest

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestAudit267(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-267-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def open(self, p, view):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(view, timeout=120000)
        return browser, page, errors

    def test_fmt_time_carries(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            got = page.evaluate("() => [fmtTime(59.9996), fmtTime(3599.9999), fmtTime(119.9995),"
                                " fmtTime(61.25), fmtTime(59.9996, false)]")
            self.assertEqual(got, ["00:01:00.000", "01:00:00.000", "00:02:00.000",
                                   "00:01:01.250", "00:00:59"])
            self.assertEqual(errors, [])
            browser.close()

    def test_replaced_chapters_keep_a_link_past_the_end(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            got = page.evaluate("""() => {
                const p = JSON.parse(JSON.stringify(S.project));
                p.menus[0].buttons[0].action = "chapter:t1:7";    // (t1 has 3 chapters)
                p.menus[0].buttons[1].action = "chapter:t1:3";    // (16 s)
                replaceChapters(p, "t1", [0, 5, 10, 15, 20].map((time) => ({ time, name: "", poster: null })));
                return [p.menus[0].buttons[0].action, p.menus[0].buttons[1].action];
            }""")
            self.assertEqual(got, ["chapter:t1:7", "chapter:t1:4"])
            self.assertEqual(errors, [])
            browser.close()

    def test_script_link_to_a_deleted_button(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            got = page.evaluate("""() => {
                commit((p) => { p.scripts = { s1: "play menu:main:ch;", s2: "play menu:main:later;",
                                              s3: "play menu:main:play;" }; });
                const before = { ...S.project.scripts };
                commit((p) => { p.menus[0].buttons = p.menus[0].buttons.filter((b) => b.id !== "ch"); });
                return [before, S.project.scripts];
            }""")
            before, after = got
            # (a button not made yet stays named; the edit that only set the scripts kept them)
            self.assertEqual(before, {"s1": "play menu:main:ch;", "s2": "play menu:main:later;",
                                      "s3": "play menu:main:play;"})
            self.assertEqual(after, {"s1": "play menu:main;", "s2": "play menu:main:later;",
                                     "s3": "play menu:main:play;"})
            self.assertEqual(errors, [])
            browser.close()

    def test_generated_menu_stays_selected_on_reload(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=menu][data-id=chapters]")
            self.assertEqual(page.evaluate("() => S.sel.id"), "chapters")
            page.evaluate("() => reloadProject()")
            self.assertEqual(page.evaluate("() => [S.sel.view, S.sel.id]"), ["menu", "chapters"])
            self.assertEqual(errors, [])
            browser.close()

    def test_chapter_rename_while_a_chapter_is_added(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            # the server's answer held until a chapter is added before the renamed one
            # (a failed answer reaches the app as a failed request would)
            page.evaluate("""() => { const real = window.api; window.api = (url, o) =>
                url.startsWith('/api/chapter_rename')
                  ? new Promise((ok, no) => { window.__answer = () => { real(url, o).then(ok, no); }; }) : real(url, o); }""")
            inp = page.locator("[data-ch-name='2']")                   # chapter 3, at 16 s
            inp.fill("Finale")
            inp.evaluate("(e) => e.blur()")                         # (change, as a click elsewhere)
            page.wait_for_function("() => !!window.__answer")
            page.evaluate("""() => commit((p) => {
                const x = p.titles.find((y) => y.id === "t1"), list = chapterEntries(x);
                list.push({ time: 4, name: "", poster: null }); list.sort((a, b) => a.time - b.time);
                setChapters(x, list); relinkChapters(p, "t1", (n) => (n >= 2 ? n + 1 : n));
            })""")
            # (the answer is let go, not awaited by this evaluate: on CI's
            # Playwright 1.56 with Chromium 141 an evaluate awaiting the app's
            # promise through the rename and the redraw it starts failed with
            # the protocol's "Promise was collected", which that Playwright
            # reports as "Execution context was destroyed"; the page never
            # navigated, and the next wait sees the name arrive)
            page.evaluate("() => { window.__answer(); }")
            page.wait_for_function("() => chapterEntries(S.project.titles[0]).some((c) => c.name)")
            got = page.evaluate("() => chapterEntries(S.project.titles[0]).map((c) => [c.time, c.name])")
            self.assertEqual(got, [[0, ""], [4, ""], [8, ""], [16, "Finale"]])
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
