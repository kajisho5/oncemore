"""The Project panel drawn again in place (DECISIONS §393): when the
durations come in, a row that stays keeps its element, so the one found a
moment before (by a test, or under a person's pointer) is still in the page."""

import os
import shutil
import tempfile
import unittest

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class TestSaid(unittest.TestCase):
    def test_said(self):
        js = _read("oncemore/gui/static/app.js")
        self.assertIn("function morphInto(", js)
        self.assertIn("morphInto(sb, `", js)
        self.assertIn("`tests/test_sidebar_393.py`", _read("docs/DECISIONS.md"))


@unittest.skipUnless(PLAYWRIGHT, "needs playwright")
class TestApp(unittest.TestCase):
    def setUp(self):
        from .test_gui import GuiServer
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-393-sb-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def test_rows_kept(self):
        from .test_gui import TestGuiBrowser
        with sync_playwright() as p:
            browser = TestGuiBrowser.launch(self, p)
            page = browser.new_page(viewport={"width": 900, "height": 700}, locale="en-US")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(f"{self.s.base}/#token={self.s.app.token}")
            page.locator(".nav-item[data-view=title][data-id=t1] .name").wait_for(timeout=120000)
            got = page.evaluate("""() => {
              const q = (s) => document.querySelector(s);
              const row = '.nav-item[data-view=title][data-id=t1]';
              const name = q(row + ' .name'), item = q(row), media = q('.media-item[data-media]');
              const src = P().titles.find((x) => x.id === 't1').source;
              S.probes[src] = { ...(S.probes[src] || {}), duration: 3723 };
              renderSidebar();
              return { name: name.isConnected && name === q(row + ' .name'),
                       item: item === q(row), media: !media || media.isConnected,
                       len: q(row + ' .c-len').textContent, active: q(row).classList.contains('active') };
            }""")
            self.assertTrue(got["name"], got)
            self.assertTrue(got["item"], got)
            self.assertTrue(got["media"], got)
            # (and it shows the new duration)
            self.assertIn("1:02:03", got["len"])
            # choosing a row still works on the kept elements
            page.click(".nav-item[data-view=title][data-id=t2]")
            page.locator(".nav-item.active[data-view=title][data-id=t2]").wait_for(timeout=5000)
            self.assertFalse(page.evaluate("() => document.querySelector("
                                           "'.nav-item[data-view=title][data-id=t1]')"
                                           ".classList.contains('active')"))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
