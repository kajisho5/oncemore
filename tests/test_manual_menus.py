"""The manuals say which menu is which, and how to delete one (DECISIONS §441)."""
import os
import re
import unittest

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "oncemore", "gui", "static")


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


class NamesOrChapters(unittest.TestCase):
    # the settings the section names, by their keys in app.js (en, ja)
    KEYS = ("first_play", "end_action", "menu_key", "cmd_check")

    def test_section_uses_the_apps_own_words(self):
        js = read("app.js")
        for n, name in enumerate(("manual-en.md", "manual-ja.md")):
            text = read(name)
            part = re.search(r"\{#names-or-chapters\}\n(.*?)\n###? ", text, re.S).group(1)
            flat = " ".join(part.split())
            for key in self.KEYS:
                labels = re.findall(rf'\b{key}: "([^"]*)"', js)
                langs = [x for x in labels if bool(re.search(r"[ぁ-んァ-ヶ一-龠]", x)) == bool(n)]
                self.assertTrue(any(f"**{x}**" in flat for x in langs), (name, key, langs))
            no_menu = re.findall(r'nl_no_menu: "([^"（(]*)', js)[n].strip()
            self.assertIn(f"**{no_menu}**", flat, name)
            self.assertIn("(#names-or-chapters)", text, name)

    def test_label_size_as_the_schema_has_it(self):
        self.assertNotIn("6 to 40", read("manual-en.md"))
        self.assertNotIn("6〜40", read("manual-ja.md"))


if __name__ == "__main__":
    unittest.main()
