"""The app's letters: the Mac's own typeface in both skins, large enough to read (DECISIONS §463)."""
import os
import re
import shutil
import unittest

from tests import test_assistant
from tests.test_assistant import sync_playwright, until

STATIC = os.path.join(os.path.dirname(__file__), "..", "oncemore", "gui", "static")


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


class TestType(unittest.TestCase):
    def test_the_mac_s_own_typeface(self):
        """San Francisco and Hiragino in every skin; no skin names another system's."""
        faces = re.findall(r"--font-ui: *([^;]+);", read("tokens.css"))
        self.assertTrue(faces)
        for face in faces:
            self.assertTrue(face.startswith("-apple-system"), face)
            self.assertIn("Hiragino Sans", face)

    def test_sizes(self):
        modern, classic = read("tokens.css").split(':root[data-skin="classic"] {')
        size = lambda css: {k: int(v) for k, v in re.findall(r"--fs-(\w+): *(\d+)px", css)}
        m, c = size(modern), size(classic)
        self.assertEqual([m[k] for k in ("2xs", "xs", "sm", "md", "lg", "xl")], [11, 12, 13, 14, 15, 18])
        self.assertEqual(set(c), set(m))
        self.assertGreaterEqual(min(c.values()), 10)
        # a small size is a token's (max(12px, var(--fs-sm)) keeps the classic skin's), never a number alone
        self.assertEqual(re.findall(r"font-size: *(?:[0-9]|1[0-3])px[^;}]*", read("app.css")), [])


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestShown(unittest.TestCase):
    setUp = test_assistant.TestAssistant.setUp
    open = test_assistant.TestAssistant.open

    def test_the_timeline_s_times_are_whole(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("select('title', S.project.titles[1].id)")
            page.locator(".tl-tcs .tc-amber").first.wait_for()
            for skin in ("modern", "classic"):
                page.evaluate("(k) => { store.set('skin', k); applyTheme(); renderAll(); }", skin)
                until(page, "document.querySelectorAll('.tl-tcs .tc-amber').length === 2")
                out = page.evaluate("""() => { const box = document.querySelector('.tl-tcs').getBoundingClientRect();
                  return [...document.querySelectorAll('.tl-tcs .tc-amber')].map((b) => b.getBoundingClientRect().right <= box.right); }""")
                self.assertEqual(out, [True, True], skin)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
