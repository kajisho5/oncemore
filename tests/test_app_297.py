"""Audit issue #253, items 80, 83 and 87 (DECISIONS §297): an edit on a
large project asks the server for nothing it asked before. A redraw of the
Disc panel checks only a navigation script whose text it has not checked
yet, and the transcode status after a save names the saved project instead
of sending the whole project again."""

import json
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


class TestEncodeStatusOfTheSavedProject(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-297-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def status(self, body):
        code, r = self.s.call("/api/encode_status", "POST", body)
        self.assertEqual(code, 200, r)
        return r["titles"]

    def test_saved_project_read_by_the_server(self):
        with open(os.path.join(self.dir, "project.oncemore.json"), encoding="utf-8") as f:
            sent = self.status({"project": json.load(f)})
        self.assertEqual(sorted(sent), ["t1", "t2"])
        self.assertEqual(self.status({}), sent)
        self.assertEqual(self.status({"dir": self.dir}), sent)

    def test_page_of_another_project_gets_none(self):
        # (another window opened another project: this page's titles are not those)
        self.assertIsNone(self.status({"dir": os.path.join(self.dir, "elsewhere")}))


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestNoRepeatedRequests(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-297-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")
        data = self.project()
        data["scripts"] = {"a": "play menu:main;", "b": "if ($g0 == 1) play title:t2; play stop;", "c": "play title:t1;"}
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def wait(self, page, test, what):
        for _ in range(150):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_edits_on_the_disc_panel(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors, sent = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda q: sent.append((q.url.split("?")[0].rsplit("/api/", 1)[-1],
                                                      q.post_data or "")) if "/api/" in q.url else None)
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.click(".nav-item[data-view=disc]", timeout=120000)
            checks = lambda: [b for u, b in sent if u == "script_check"]
            said = lambda: page.eval_on_selector_all("[data-scheck]", "els => els.map((e) => e.textContent)")
            self.wait(page, lambda: all(said()) and len(said()) == 3, "the scripts were not checked")
            first = said()
            self.assertEqual(len(checks()), 3)
            # three edits, each saved and the panel drawn again: no script asked about again
            for n in range(3):
                page.fill('[data-k="label"]', f"DISC_{n}")
                page.press('[data-k="label"]', "Tab")
                self.wait(page, lambda: self.project()["disc"]["label"] == f"DISC_{n}", "the label was not saved")
            statuses = lambda: [json.loads(b) for u, b in sent if u == "encode_status"]
            # (the transcode status follows the save; on a busy machine one is asked while the save still goes)
            self.wait(page, lambda: statuses() and "dir" in statuses()[-1], "no status of the saved project was asked")
            page.wait_for_timeout(1200)
            self.assertEqual(len(checks()), 3, checks())
            self.assertEqual(said(), first)              # (each still says what it was told)
            # the transcode status names the saved project; the project is not sent again
            status = statuses()
            self.assertTrue(status)
            self.assertNotIn("project", status[-1])
            self.assertEqual(status[-1].get("dir"), self.dir)
            # Undo works as before (and asks nothing either)
            page.evaluate("undo()")
            self.wait(page, lambda: self.project()["disc"]["label"] == "DISC_1", "Undo did not go back")
            self.assertEqual(page.input_value('[data-k="label"]'), "DISC_1")
            self.assertEqual(len(checks()), 3)
            # a script's new text is checked, once
            page.fill('.script-row[data-script="c"] [data-stext]', "play title:t2;")
            self.wait(page, lambda: len(checks()) == 4, "a new text was not checked")
            page.wait_for_timeout(600)
            self.assertEqual(len(checks()), 4)
            self.assertEqual(json.loads(checks()[-1]), {"text": "play title:t2;"})
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
