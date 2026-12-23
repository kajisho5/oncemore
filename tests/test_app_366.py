"""File > Burn disc image closed before its folder list comes (DECISIONS
§366): the list's answer, and the second request it makes when the output
folder is not there, wrote into the closed dialog and threw "Cannot set
properties of null". The answer now finds the dialog gone and does nothing."""

import os
import re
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
class TestBurnDialogClosedEarly(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-366-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def wait(self, page, test, what):
        for _ in range(300):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def run_closed_early(self, page, held, close):
        """Open the dialog with its folder list held back, close it with
        `close`, then let every held answer through; what the page threw."""
        # (not awaited: its answers are held back)
        page.evaluate("window.__burnErr = null; void burnImageBox().catch((e) => { window.__burnErr = String(e); })")
        self.wait(page, lambda: held, "the dialog asked for no folder list")
        self.assertTrue(page.is_visible("#fb-list"))
        close()
        self.wait(page, lambda: not page.is_visible("#fb-list"), "the dialog did not close")
        # (the output folder of a new project is not there: the list asks
        # again for the project's folder, which is held back too)
        for _ in range(30):
            while held:
                held.pop(0).continue_()
            page.wait_for_timeout(200)
        return page.evaluate("window.__burnErr")

    def test_closed_before_the_list_comes(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="en-US")
            errors, held = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=disc]").wait_for(timeout=120000)
            lists = re.compile(r"/api/(reopen_)?dirs\?")
            page.route(lists, lambda route: held.append(route))
            # closed with Esc, and with ✕
            self.assertIsNone(self.run_closed_early(page, held, lambda: page.keyboard.press("Escape")))
            self.assertIsNone(self.run_closed_early(page, held, lambda: page.evaluate("closeModal()")))
            # another dialog opened over it gets nothing of the old one's answer
            def other():
                page.evaluate("openModal('<h2>other</h2><div class=\"hint\" id=\"fb-err\">kept</div>')")
            self.assertIsNone(self.run_closed_early(page, held, other))
            self.assertEqual(page.inner_text("#fb-err"), "kept")
            page.evaluate("closeModal()")
            self.assertEqual(errors, [])
            # left open, the list still comes
            page.unroute(lists)
            page.evaluate("void burnImageBox()")
            self.wait(page, lambda: page.input_value("#fb-path") != "", "the list did not come")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
