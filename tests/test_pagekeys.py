"""Browser tests press the app's shortcut key as the page takes it (DECISIONS §433).

A test that presses Control for an app shortcut, or Control-clicks to add to
a selection, passes off a Mac and fails on one, where the app takes ⌘ and
the browser turns Control-click into a right click. The macOS CI job runs the
browser tests (§424), so such a test is caught here, before it is pushed.
"""

import glob
import os
import re
import unittest

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

HERE = os.path.dirname(os.path.abspath(__file__))

# Control pressed with a key, held, or as a click's only modifier
PRESSED = re.compile(r"""["']Control\+|\(\s*["']Control["']\s*\)|\[\s*["']Control["']\s*\]""")
ON_PURPOSE = "(Control on purpose"


def offending(text):
    """The lines of a test file that press Control for what may be a shortcut."""
    return [line.strip() for line in text.splitlines()
            if PRESSED.search(line) and ON_PURPOSE not in line]


class TestPageKeys(unittest.TestCase):
    def test_browser_tests_ask_the_page(self):
        found = {}
        for path in sorted(glob.glob(os.path.join(HERE, "*.py"))):
            name = os.path.basename(path)
            if name in ("pagekeys.py", "test_pagekeys.py"):
                continue
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if "playwright" not in text:
                continue
            bad = offending(text)
            if bad:
                found[name] = bad
        self.assertEqual(found, {}, "use pagekeys.mod(page) (⌘ on a Mac, Ctrl elsewhere)")

    def test_the_check_finds_them(self):
        self.assertEqual(len(offending('''page.keyboard.press("Control+z")
x.click(modifiers=["Control"])
page.keyboard.down("Control")
page.keyboard.press(f"{mod}+z")
page.keyboard.press("Control+d")   # (Control on purpose: not ⌘ there)''')), 3)

    @unittest.skipUnless(sync_playwright, "needs playwright")
    def test_a_box_is_asked_again_while_the_page_draws(self):
        """What is found may be drawn anew before it is measured; its box is asked again and never None (§562)."""
        from tests import test_gui
        with sync_playwright() as p:
            page = test_gui.TestGuiBrowser.launch(self, p).new_page()
            page.set_content("""<div id="box" style="width: 200px; height: 50px"></div><script>setInterval(() => {
                const b = document.getElementById("box"); b.replaceWith(b.cloneNode(true)); }, 25)</script>""")
            boxes = [page.locator("#box").bounding_box() for _ in range(80)]
            self.assertEqual({b and b["width"] for b in boxes}, {200})


if __name__ == "__main__":
    unittest.main()
