"""The questions and answers of the manuals (DECISIONS §442): the same ones in
both languages, links that lead somewhere, and the app's own words."""
import json
import os
import re
import unittest

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "oncemore", "gui", "static")
MANUALS = {"en": "manual-en.md", "ja": "manual-ja.md"}


def read(name):
    with open(os.path.join(STATIC, name), encoding="utf-8") as f:
        return f.read()


def faq(lang):
    """[(group id, [(question, answer)])] of a manual."""
    text = read(MANUALS[lang])
    part = re.search(r"^## [^\n]*\{#faq\}\n(.*?)^## [^\n]*\{#trouble\}", text, re.S | re.M).group(1)
    pieces = re.split(r"^### [^\n]*\{#([\w-]+)\}\n", part, flags=re.M)[1:]
    out = []
    for gid, body in zip(pieces[::2], pieces[1::2]):
        blocks = [" ".join(b.split()) for b in re.split(r"\n\s*\n", body) if b.strip()]
        out.append((gid, list(zip(blocks[::2], blocks[1::2])), len(blocks)))
    return out


def labels(lang):
    """The app's words in a language, each also without a "(...)" at its end."""
    js = read("app.js")
    block = re.search(rf"^  {lang}: \{{\n(.*?)^  \}}", js, re.S | re.M).group(1)
    words = {json.loads(f'"{x}"') for x in re.findall(r'\b\w+: "((?:[^"\\]|\\.)*)"', block)}
    return words | {re.split(r"\s*[（(]", w)[0] for w in words}


class Faq(unittest.TestCase):
    def test_same_questions_in_both_languages(self):
        en, ja = faq("en"), faq("ja")
        self.assertEqual([(g, len(q)) for g, q, _ in en], [(g, len(q)) for g, q, _ in ja])
        self.assertGreater(sum(len(q) for _, q, _ in en), 50)
        for (_, qe, _), (_, qj, _) in zip(en, ja):
            for (a, x), (b, y) in zip(qe, qj):
                # (the same answer leads to the same sections)
                self.assertEqual(re.findall(r"\(#([\w-]+)\)", x), re.findall(r"\(#([\w-]+)\)", y), (a, b))

    def test_each_question_has_one_answer(self):
        for lang, end in (("en", r"[?.]"), ("ja", r"[？。]")):
            for gid, pairs, n in faq(lang):
                self.assertEqual(n, 2 * len(pairs), (lang, gid))
                for q, a in pairs:
                    self.assertRegex(q, rf"^\*\*[^*]+{end}\*\*$", (lang, gid))
                    self.assertFalse(a.startswith("**") and a.endswith("**"), (lang, a))

    def test_why_the_main_film_starts(self):
        """Asked by a user whose disc was right (§478): a player without menus."""
        for lang, word in (("en", "longest video"), ("ja", "いちばん長い映像")):
            answers = [x for g, pairs, _ in faq(lang) if g == "faq-player" for _, x in pairs if word in x]
            self.assertEqual(len(answers), 1, lang)
            self.assertEqual(re.findall(r"\(#([\w-]+)\)", answers[0]), ["flowchart", "preview"])

    def test_links_of_the_whole_manual(self):
        ids = {}
        for lang, name in MANUALS.items():
            text = read(name)
            found = re.findall(r"^###? .*\{#([\w-]+)\}$", text, re.M)
            self.assertEqual(len(found), len(set(found)), name)
            for link in re.findall(r"\]\(#([^)]*)\)", text):
                self.assertIn(link, found, name)
            ids[lang] = found
        self.assertEqual(ids["en"], ids["ja"])

    def test_answers_use_the_apps_own_words(self):
        for lang in MANUALS:
            words = labels(lang)
            for gid, pairs, _ in faq(lang):
                for q, a in pairs:
                    for bold in re.findall(r"\*\*([^*]+)\*\*", a):
                        for part in bold.split(" > "):
                            # (a word with a number in it is said with one: "Only page 2")
                            self.assertIn(part if part in words else re.sub(r"\d+", "{n}", part),
                                          words, (lang, gid, q))

    def test_only_what_the_help_can_draw(self):
        # (helpSections in app.js has no lists in lists: an indented "* " is
        # text of the item above)
        for name in MANUALS.values():
            self.assertEqual(re.findall(r"^[ \t]+(?:\*|\d+\.) .*", read(name), re.M), [], name)

    def test_names_the_menus_the_app_makes(self):
        for lang in MANUALS:
            text = " ".join(q + a for _, pairs, _ in faq(lang) for q, a in pairs)
            for name in ("`program`", "`scenes`", "`menu1`", "`.oncemore-cache`", "`removed"):
                self.assertIn(name, text, lang)

    def test_what_was_stale(self):
        en, ja = (" ".join(read(n).split()) for n in MANUALS.values())
        for gone in ("shifts the buttons after it", "-2000 to 2000", "adds -20 to 20 dB",
                     "one font and size for the whole disc"):
            self.assertNotIn(gone, en)
        for gone in ("後ろのボタンがずれる", "-2000〜2000", "-20〜20 dB", "1 つのフォントとサイズ"):
            self.assertNotIn(gone, ja)


if __name__ == "__main__":
    unittest.main()
