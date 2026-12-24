"""docs/DESIGN.md, the design system in words, names what the app and the site have: a part that went from the app and
stayed in the document would be built after by the next person (DECISIONS §568)."""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*names):
    out = []
    for name in names:
        for path in sorted(glob.glob(os.path.join(ROOT, *name.split("/")))):
            with open(path, encoding="utf-8") as f:
                out.append(f.read())
    return "\n".join(out)


class TestDesignDocument(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.said = read("docs/DESIGN.md")
        cls.css = read("oncemore/gui/static/*.css", "site/*.css", "site/index.html")
        cls.page = read("oncemore/gui/static/app.js", "oncemore/gui/static/index.html")

    def named(self, pattern, least):
        found = sorted(set(re.findall(pattern, self.said)))
        self.assertGreater(len(found), least)
        return found

    def test_every_variable_is_defined(self):
        # (a name that ends in a dash stands for a family: --primary-*)
        self.assertEqual([v for v in self.named(r"`(--[a-z0-9-]+)", 60) if not re.search(re.escape(v) + r"[a-z0-9-]*:", self.css)], [])

    def test_every_class_is_in_the_app(self):
        self.assertEqual([c for c in self.named(r"`\.([a-z][a-z0-9-]+)", 50)
                          if not re.search(r"\." + re.escape(c) + r"\b", self.css) and not re.search(r"\b" + re.escape(c) + r"\b", self.page)], [])

    def test_every_file_and_test_is_there(self):
        self.assertEqual([f for f in self.named(r"`((?:oncemore|site|tools|macos|docs|tests)/[\w./-]+)`", 3)
                          if not os.path.exists(os.path.join(ROOT, *f.rstrip("/").split("/")))], [])
        tests = read("tests/*.py")
        self.assertEqual([t for t in self.named(r"`(test_[a-z_0-9]+)`", 1) if f"def {t}(" not in tests], [])


if __name__ == "__main__":
    unittest.main()
