"""The names of the cache's entries (DECISIONS §504, §531): an encode is kept under a name with the recipe's number in it, and the number is
looked at when one of the modules that make it changed, so that a fault put right in one of them does not leave its old pictures in people's
caches."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import recipe  # noqa: E402

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rust", "src")

# what they call that makes no picture: words, numbers, files and programs; what of it counts is in the name itself, as a file's or a setting's value
NO_PICTURE = {"errors", "json", "pyjson", "py", "pyos", "pypath", "unicode", "regex", "codecs", "sha256", "zip", "zlib", "contract", "settings", "model",
              "tools", "labels", "chapterfile", "fontcheck"}
# modules of which one function is used, and that function makes none
ONLY = {"build": {"is_image"}, "slideshow": {"py_sum"}, "buildflow": {"file_sig"}, "clirun": {"font_candidates"}, "gui": {"sys"}, "videots": {"menu_seconds"}}


def calls(module):
    """{the modules of the crate it uses: the names it uses of each}"""
    with open(os.path.join(SRC, module + ".rs"), encoding="utf-8") as f:
        text = f.read().split("#[cfg(test)]")[0]
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))
    got = {}
    for name, what in re.findall(r"\bcrate::(\w+)(?:::(\w+))?", text):
        got.setdefault(name, set()).add(what)
    for several in re.findall(r"\buse crate::\{(.*?)\};", text, re.S):
        for name in re.findall(r"(?:^|,)\s*(\w+)", re.sub(r"\{.*?\}", "", several)):
            got.setdefault(name, set())
    for name in got:
        got[name].update(re.findall(r"(?<![\w:])" + name + r"::(\w+)", text))
        got[name].discard("")
    return got


class Names(unittest.TestCase):
    def test_what_makes_a_picture_is_in_the_name(self):
        listed = recipe.MODULES
        self.assertEqual(len(listed), len(set(listed)))
        self.assertLessEqual({"encode", "menu", "bluray", "bdmenu", "uhd", "bdkind", "look", "titleoverlay"}, set(listed))
        for module in listed:
            for name, what in calls(module).items():
                if name in listed or name in NO_PICTURE:
                    continue
                with self.subTest(module=module, calls=name):
                    self.assertIn(name, ONLY, f"{module}.rs uses {name}.rs ({', '.join(sorted(what))}), which MODULES in tools/recipe.py does not list")
                    self.assertLessEqual(what, ONLY[name], f"{module}.rs uses more of {name}.rs, which MODULES in tools/recipe.py does not list")


if __name__ == "__main__":
    unittest.main()
