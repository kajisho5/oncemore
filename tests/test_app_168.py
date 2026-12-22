"""Five things left over from the names dialog and the timeline (DECISIONS
§204): a chapter mark taken by its label, with the mouse or a finger; the
recording's reading stopped when the dialog closes; where the Excel template
was saved, said in the dialog; a preview of the menu's look; and a disc
theme reaching the pages of names written before."""

import copy
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from oncemore import project as P
from oncemore import projecttemplates, silencechapters as sc, tools
from oncemore.errors import Cancelled
from oncemore.scaffold import sample_project

from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

SLEEP = [sys.executable, "-c", "import time; time.sleep(30)"]


def names_project(theme=None):
    d = sample_project()
    if theme is not None:
        d["disc"]["theme"] = theme
    return d


def page_of(d, mid="program"):
    return next(m for m in d["menus"] if m["id"] == mid)


class TestThemeReachesNames(unittest.TestCase):
    """The colours a page of names took from the theme are recorded, and a
    theme changed later reaches them; not a colour set by hand."""

    RESULT = {"chapters": [0.0, 10.0], "names": ["A", "B"]}

    def test_no_theme_as_before(self):
        d = names_project()
        sc.apply(d, "t1", dict(self.RESULT))
        self.assertNotIn("theme_colors", page_of(d))

    def test_recorded(self):
        d = names_project({"highlight_color": "#00FF00", "text_color": "#EEEEEE"})
        sc.apply(d, "t1", dict(self.RESULT), options={"text_color": "#123456"})
        m = page_of(d)
        # (an option is the person's, not the theme's)
        self.assertEqual(m["theme_colors"], {"highlight_color": "#00FF00"})
        self.assertEqual(m["text_color"], "#123456")
        P.build_project(d, "/virtual/p.json", check_files=False)      # (the schema takes it)

    def test_written_again_after_the_theme_changed(self):
        d = names_project({"highlight_color": "#00FF00", "select_color": "#0000FF"})
        sc.apply(d, "t1", dict(self.RESULT))
        page_of(d)["select_color"] = "#ABCDEF"              # (set by hand)
        d["disc"]["theme"] = {"highlight_color": "#FF00FF", "background_color": "#202020"}
        sc.apply(d, "t1", dict(self.RESULT))
        m = page_of(d)
        self.assertEqual((m["highlight_color"], m["select_color"], m["background_color"]),
                         ("#FF00FF", "#ABCDEF", "#202020"))
        self.assertEqual(m["theme_colors"], {"highlight_color": "#FF00FF",
                                             "background_color": "#202020"})
        # the theme gone: the built-in colours, not the person's
        del d["disc"]["theme"]
        sc.apply(d, "t1", dict(self.RESULT))
        m = page_of(d)
        self.assertEqual((m["highlight_color"], m["select_color"], m["background_color"]),
                         ("#FFD400", "#ABCDEF", "#101820"))
        self.assertNotIn("theme_colors", m)

    def test_a_page_written_before_with_no_theme(self):
        # (written by 1.6.7 or before, no record: its built-in colours are
        # the theme it had, none)
        d = names_project()
        sc.apply(d, "t1", dict(self.RESULT))
        page_of(d)["select_color"] = "#ABCDEF"
        d["disc"]["theme"] = {"highlight_color": "#00FF00", "select_color": "#0000FF",
                              "text_color": "#EEEEEE"}
        sc.apply(d, "t1", dict(self.RESULT))
        m = page_of(d)
        self.assertEqual((m["highlight_color"], m["select_color"], m.get("text_color")),
                         ("#00FF00", "#ABCDEF", "#EEEEEE"))

    def test_retheme_all_and_a_template_bringing_a_theme(self):
        d = names_project({"highlight_color": "#00FF00"})
        sc.apply(d, "t1", dict(self.RESULT))
        old = copy.deepcopy(d["disc"]["theme"])
        d["disc"]["theme"] = {"highlight_color": "#0000FF"}
        sc.retheme_all(d, old)
        self.assertEqual(page_of(d)["highlight_color"], "#0000FF")
        # a project template's disc settings, its theme among them
        work = tempfile.mkdtemp(prefix="oncemore-168-tpl-")
        self.addCleanup(shutil.rmtree, work, True)
        lib = os.path.join(work, "lib")
        with mock.patch.dict(os.environ, {"ONCEMORE_CONFIG": lib}):
            tpl = names_project({"highlight_color": "#FF0000"})
            tid = projecttemplates.save(tpl, "Red", work)
            out, report = projecttemplates.import_parts(tid, d, work, menus=False, disc=True,
                                                        write=False)
        self.assertIn("theme", report["disc"])
        self.assertEqual(page_of(out)["highlight_color"], "#FF0000")


class TestReadingStopped(unittest.TestCase):
    """The reading of a recording for the names dialog stops when asked."""

    def test_run_is_cancellable(self):
        token = tools.CancelToken()
        threading.Timer(0.5, token.cancel).start()
        t0 = time.monotonic()
        with tools.cancellable(token), self.assertRaises(Cancelled):
            sc._run(SLEEP, timeout=60)
        self.assertLess(time.monotonic() - t0, 10)
        # (no token: as subprocess.run)
        p = sc._run([sys.executable, "-c", "print('x')"], text=True)
        self.assertEqual((p.returncode, p.stdout.strip()), (0, "x"))

    def test_the_api(self):
        d = tempfile.mkdtemp(prefix="oncemore-168-plan-")
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        s.call("/api/new", "POST", {"sample": True})
        started = threading.Event()

        def slow(*a, **k):
            started.set()
            sc._run(SLEEP, timeout=60)
            raise AssertionError("not stopped")
        got = {}
        with mock.patch.object(sc, "plan", slow):
            th = threading.Thread(target=lambda: got.update(r=s.call(
                "/api/chapters_plan", "POST", {"title": "t1", "names": ["A", "B"], "plan": "p1"})))
            th.start()
            self.assertTrue(started.wait(30))
            t0 = time.monotonic()
            code, r = s.call("/api/chapters_plan_cancel", "POST", {"plan": "p1"})
            self.assertEqual((code, r), (200, {"cancelled": True}))
            th.join(30)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertEqual(got["r"][0], 422)
        self.assertEqual(s.app.plans, {})
        # (nothing to stop: no error)
        self.assertEqual(s.call("/api/chapters_plan_cancel", "POST", {"plan": "p1"}),
                         (200, {"cancelled": False}))


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
class TestApp168(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-168-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.path = os.path.join(self.dir, "project.oncemore.json")
        self.s.call("/api/new", "POST", {"sample": True})

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def put(self, data):
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def open(self, p, wait, touch=False):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        ctx = browser.new_context(viewport={"width": 1400, "height": 900}, locale="ja-JP",
                                  has_touch=touch)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.wait_for_selector(wait, timeout=120000)
        return browser, page, errors

    def until(self, page, js, what=None):
        for _ in range(600):
            if page.evaluate(f"() => !!({js})"):
                return
            page.wait_for_timeout(100)
        raise AssertionError(what or js)

    def poll(self, fn, what):
        for _ in range(300):
            if fn():
                return
            time.sleep(0.1)
        raise AssertionError(what)

    def chapter(self, k):
        c = self.project()["titles"][0]["chapters"][k]
        c = c["time"] if isinstance(c, dict) else c
        return sum(float(x) * 60 ** i for i, x in enumerate(reversed(str(c).split(":"))))

    def names_dialog(self, page):
        page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
        page.wait_for_selector("#scrub")
        page.evaluate("window.oncemoreCommand('chapters_list')")
        page.wait_for_selector("#nl-names")

    def test_chapter_mark_taken_by_its_label(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]",
                                              touch=True)
            page.click(".nav-item[data-view=title][data-id=t1]")
            label = "#p-timeline .tl-chapter[data-tlch='1'] span"
            page.locator(label).wait_for(timeout=60000)
            pps = page.evaluate("S.tl.pps")
            was = self.chapter(1)
            # the mouse, on the label well to the right of the line
            b = page.locator(label).bounding_box()
            x, y = b["x"] + b["width"] - 3, b["y"] + b["height"] / 2
            line = page.locator("#p-timeline .tl-chapter[data-tlch='1']").bounding_box()["x"]
            self.assertGreater(x - line, 6)
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + 2 * pps, y, steps=6)
            page.mouse.up()
            self.poll(lambda: abs(self.chapter(1) - was) > 0.5, "moved by its label")
            self.assertAlmostEqual(self.chapter(1), was + 2, delta=0.2)   # (no jump)
            # a finger, a few pixels beside the line (Chromium alone lets a test have
            # one, and a Mac has no touch screen; §506)
            if browser.browser_type.name == "chromium":
                was = self.chapter(1)
                page.locator(label).wait_for()
                line = page.locator("#p-timeline .tl-chapter[data-tlch='1']").bounding_box()
                x, y = line["x"] + line["width"] / 2 + 4, line["y"] + line["height"] - 4
                cdp = page.context.new_cdp_session(page)
                cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
                for k in range(1, 7):
                    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x - k * pps / 6, "y": y}]})
                cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                self.poll(lambda: abs(self.chapter(1) - was) > 0.5, "moved by a finger")
                self.assertAlmostEqual(self.chapter(1), was - 1, delta=0.2)
            # a click on the label: the playhead to the chapter, nothing moved
            was = self.chapter(1)
            page.locator(label).click()
            self.until(page, f"Math.abs((S.playhead.t1 || 0) - {was}) < 0.05", "seek")
            self.assertAlmostEqual(self.chapter(1), was, delta=1e-6)
            self.assertEqual(errors, [])
            browser.close()

    def test_closing_the_dialog_stops_the_reading(self):
        started, stopped = threading.Event(), threading.Event()

        def slow(*a, **k):
            started.set()
            try:
                sc._run(SLEEP, timeout=60)
            except Cancelled:
                stopped.set()
                raise
            return {"chapters": [0.0, 5.0], "names": ["A", "B"], "silences": [],
                    "edge": 1, "edge_start": 1, "edge_end": 1}
        with sync_playwright() as p, mock.patch.object(sc, "plan", slow):
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            self.names_dialog(page)
            page.select_option("#nl-by", "silence")
            page.fill("#nl-names", "A\nB")
            page.click("#nl-find")
            self.assertTrue(started.wait(30))
            page.keyboard.press("Escape")
            self.assertTrue(page.is_hidden("#modal"))
            self.assertTrue(stopped.wait(15), "the reading went on")
            browser.close()

        # a result that comes after the dialog closed is dropped
        def late(*a, **k):
            time.sleep(1.5)
            return {"chapters": [0.0, 5.0], "names": ["A", "B"], "silences": [],
                    "edge": 1, "edge_start": 1, "edge_end": 1}
        with sync_playwright() as p, mock.patch.object(sc, "plan", late):
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            self.names_dialog(page)
            page.select_option("#nl-by", "silence")
            page.fill("#nl-names", "A\nB")
            page.click("#nl-find")
            page.keyboard.press("Escape")
            page.wait_for_timeout(3000)
            self.assertTrue(page.is_disabled("#nl-ok"))
            self.assertEqual(page.locator("#nl-preview pre").count(), 0)     # (no chapters shown)
            self.assertEqual(errors, [])
            browser.close()

    def test_template_saved_said_in_the_dialog(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            self.names_dialog(page)
            page.click("#nl-template")
            page.wait_for_selector("#nl-saved-path", timeout=60000)
            path = page.inner_text("#nl-saved-path")
            self.assertTrue(os.path.isfile(os.path.join(self.dir, path)), path)
            self.assertIn("プロジェクトのフォルダーに保存しました", page.inner_text("#nl-saved"))
            # the dialog stays, and the hint stays as the names are typed
            page.fill("#nl-names", "A\nB")
            self.assertTrue(page.locator("#nl-saved-path").is_visible())
            self.assertEqual(errors, [])
            browser.close()

    def test_look_preview(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=title][data-id=t1]")
            asked = []
            page.on("request", lambda r: asked.append(r.post_data_json)
                    if r.url.endswith("/api/names_menu_preview") else None)
            self.names_dialog(page)
            page.click("#nl-look summary")
            self.until(page, "document.getElementById('nl-look-msg').textContent", "no names said")
            page.locator("#nl-names").press_sequentially("Kids\nJazz\nTap", delay=20)
            self.until(page, "(document.getElementById('nl-look-img').src || '').startsWith('data:image/png')",
                       "a preview")
            # (one request for the typing, not one a key)
            self.assertLessEqual(len(asked), 2)
            self.assertEqual(asked[-1]["names"], ["Kids", "Jazz", "Tap"])
            first = page.get_attribute("#nl-look-img", "src")
            page.fill('[data-nl="highlight_color"]', "#00ff00")
            page.fill('[data-nl="playall_label"]', "ALL")
            self.until(page, f"document.getElementById('nl-look-img').src !== {json.dumps(first)}",
                       "a new preview")
            self.assertEqual(asked[-1]["menu_options"],
                             {"highlight_color": "#00FF00", "playall_label": "ALL"})
            self.assertEqual(asked[-1]["title"], "t1")
            self.assertEqual(errors, [])
            browser.close()

    def test_theme_reaches_pages_written_before(self):
        d = self.project()
        d["disc"]["theme"] = {"highlight_color": "#00FF00"}
        sc.apply(d, "t1", {"chapters": [0.0, 8.0], "names": ["A", "B"]})
        page_of(d)["select_color"] = "#ABCDEF"              # (by hand)
        self.put(d)
        with sync_playwright() as p:
            browser, page, errors = self.open(p, ".nav-item[data-view=disc]")
            page.click(".nav-item[data-view=disc]")
            inp = page.locator('[data-k="theme.highlight_color"]')
            inp.fill("#0000ff")
            inp.dispatch_event("change")
            page.locator('[data-k="theme.select_color"]').fill("#112233")
            page.locator('[data-k="theme.select_color"]').dispatch_event("change")
            self.poll(lambda: page_of(self.project()).get("highlight_color") == "#0000FF",
                      "the theme reached the page")
            m = page_of(self.project())
            self.assertEqual(m["select_color"], "#ABCDEF")
            self.assertEqual(m["theme_colors"], {"highlight_color": "#0000FF"})
            # and written again from the dialog, the page keeps the theme's
            self.assertEqual(page.evaluate("nlLookOf(P().titles[0])"), {"select_color": "#ABCDEF"})
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
