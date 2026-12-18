"""§354-§357: names, long, on several lines, blank, padded, right to left.

354: a long name was cut to its label one character at a time, each cut
measured again from the start, and each character looked up by scanning
the font's whole cmap (15,286 groups in Noto Sans CJK): validate took
minutes and the app hung. The work is counted here against what the
names are, and the labels are compared with the old way of cutting.
355: a line break or tab in a name, and spaces at its ends, are drawn.
356: a chapter named with spaces only stopped the build.
357: "..." after a right-to-left name shows next to its first word."""
import glob
import os
import shutil
import struct
import tempfile
import types
import unittest

from oncemore import fontfaces
from oncemore import project as P
from oncemore import silencechapters as sc
from oncemore import web
from oncemore.scaffold import sample_project

NOTO_BOLD = next(iter(glob.glob("/usr/share/fonts/**/NotoSansCJK-Bold.ttc", recursive=True)),
                 None)
DEJAVU_BOLD = next(iter(glob.glob("/usr/share/fonts/**/DejaVuSans-Bold.ttf", recursive=True)),
                   None)
FFMPEG = bool(shutil.which("ffmpeg"))

JA = "さくら幼稚園の発表会二〇二六年冬のお遊戯とうた"
EN = "AVATAR Wavy Towers, To Yo-Yo: The Very Long Concert of the Spring Term "


def old_fit(font, text, width, size, squeeze):
    """silencechapters._fit as it was before §354: one character at a time."""
    if font.offsets(text, size)[1] * squeeze <= width:
        return text
    while text and font.offsets(text + "...", size)[1] * squeeze > width:
        text = text[:-1]
    return text.rstrip() + "..."


def old_cut_middle(font, text, at, width, size, squeeze, keep=1):
    """project._cut_middle (one line) as it was before §354."""
    tail = text[at:].strip()
    head = text[:at].rstrip()
    while head and font.offsets(f"{head}...{tail}", size)[1] * squeeze > width:
        head = head[:-1].rstrip()
    return f"{head}...{tail}" if len(head) >= max(1, keep) and tail else None


def project(title, chapters, font=None, buttons=None, texts=None):
    d = sample_project()
    if font:
        d["disc"]["font"] = font
    t = d["titles"][0]
    t["name"] = title
    t["chapters"] = [{"time": i, "name": n} if n is not None else i
                     for i, n in enumerate(chapters)]
    t["auto_chapter_menu"] = {"id": "chapters", "back": f"menu:{d['menus'][0]['id']}"}
    if buttons:
        d["menus"][0]["buttons"][0]["label"] = buttons
    if texts:
        d["menus"][0].setdefault("texts", []).append({"text": texts, "x": 100, "y": 60,
                                                       "align": "center"})
    return d


def build(d):
    P._LABEL_FONTS.clear()
    return P.build_project(d, os.path.join(tempfile.gettempdir(), "x.oncemore.json"),
                           check_files=False)


def chapter_buttons(p):
    return [b for m in p.menus if m.generated for b in m.buttons if b.thumb]


@unittest.skipUnless(NOTO_BOLD, "needs Noto Sans CJK Bold")
class TestLongNames(unittest.TestCase):
    """354: the work grows with the names, not with their square."""

    def counted(self, d):
        """The menus, the glyph() calls and the cmap groups read."""
        fontfaces.font.cache_clear()
        calls = {"glyph": 0, "groups": 0}
        glyph = fontfaces.Font.glyph

        def counting_glyph(font, ch):
            calls["glyph"] += 1
            return glyph(font, ch)

        def unpack_from(fmt, *a):
            if fmt == ">III":              # (a format-12 cmap group)
                calls["groups"] += 1
            return struct.unpack_from(fmt, *a)

        real = fontfaces.struct
        fontfaces.Font.glyph = counting_glyph
        fontfaces.struct = types.SimpleNamespace(unpack_from=unpack_from, error=struct.error)
        try:
            p = build(d)
        finally:
            fontfaces.Font.glyph = glyph
            fontfaces.struct = real
            fontfaces.font.cache_clear()
        return p, calls

    def test_glyph_lookups(self):
        title = (JA * 5)[:100]
        names = [(JA * 6)[:115] + f" {i}" for i in range(3)]
        p, calls = self.counted(project(title, names, NOTO_BOLD))
        labels = [b.label for b in chapter_buttons(p)]
        self.assertTrue(all("..." in x for x in labels), labels)
        # the baseline: every character of every name looked up once
        chars = len(title) + sum(len(n) for n in names)
        distinct = len(set(title + "".join(names) + "...0123456789 /()"))
        # (before §354: 48,652 glyph() calls, 100 for each character, and
        # 7,000 cmap groups read for each)
        self.assertLess(calls["glyph"], 15 * chars, calls)
        self.assertLess(calls["groups"], 20 * distinct, calls)

    def test_many_chapters(self):
        """A recital: 40 characters of title, 99 chapters of 30."""
        names = [(JA * 2)[:28] + f"{i:02d}" for i in range(99)]
        p, calls = self.counted(project((JA * 2)[:40], names, NOTO_BOLD))
        chars = 40 + sum(len(n) for n in names)
        self.assertEqual(len(chapter_buttons(p)), 99)
        self.assertLess(calls["glyph"], 15 * chars, calls)


@unittest.skipUnless(NOTO_BOLD and DEJAVU_BOLD, "needs Noto Sans CJK Bold and DejaVu Sans Bold")
class TestSameLabels(unittest.TestCase):
    """354: the labels are those cutting a character at a time gave."""

    TEXTS = [EN * 2, (JA * 4), "AV" * 40, "To  Yo  Wa   " * 9, "第12回 さくら幼稚園 発表会 ひよこ組" * 3,
             "Café Amélie: Ünïcode — “quotes” and ﬁ ligatures " * 3, "x", "  lead and trail  " * 6]

    def test_fit(self):
        for path in (NOTO_BOLD, DEJAVU_BOLD):
            font = fontfaces.Font(path)
            for text in self.TEXTS:
                for size in (14, 22, 32):
                    for width in (0, 3, 40, 133, 260, 600):
                        for squeeze in (1.0, 720 / 853):
                            self.assertEqual(sc._fit(text, width, size, squeeze, font),
                                             old_fit(font, text, width, size, squeeze),
                                             (path, text, size, width, squeeze))

    def test_cut_middle(self):
        disc = build(project("T", ["a"])).disc
        from oncemore import menu
        squeeze = disc.width / menu.display_width(disc)
        for path in (NOTO_BOLD, DEJAVU_BOLD):
            font = fontfaces.Font(path)
            disc.font = path
            P._LABEL_FONTS[path] = font
            for text in self.TEXTS[:6]:
                for at in (1, 5, len(text) // 2, len(text) - 4):
                    for width in (60, 133, 260):
                        for keep in (1, 4):
                            self.assertEqual(
                                P._cut_middle(text, at, width, 22, disc, keep),
                                old_cut_middle(font, text, at, width, 22, squeeze, keep),
                                (path, text, at, width, keep))
        P._LABEL_FONTS.clear()


class TestOneLine(unittest.TestCase):
    """355, 356: names are one line, without spaces at their ends."""

    def test_breaks_and_tabs(self):
        p = build(project("Line one\nLine two\tTabbed", ["A\r\nB", "  padded  "],
                          buttons="  PLAY\nALL ", texts="First line\nSecond line"))
        t = p.titles[0]
        self.assertEqual(t.name, "Line one Line two Tabbed")
        self.assertEqual(t.chapter_names[:2], ["A B", "padded"])
        main = next(m for m in p.menus if not m.generated)
        self.assertEqual(main.buttons[0].label, "PLAY ALL")
        # (a menu's text is a paragraph: its lines stay)
        self.assertIn("First line\nSecond line", [x.text for x in main.texts])
        heading = [x.text for m in p.menus if m.generated for x in m.texts]
        self.assertTrue(heading and all("\n" not in h and not h.startswith(" ") for h in heading),
                        heading)
        labels = [b.label for b in chapter_buttons(p)]
        self.assertTrue(labels[1].startswith("padded"), labels)

    def test_heading_of_its_own(self):
        d = project("T", ["a", "b"])
        d["titles"][0]["auto_chapter_menu"]["title"] = "  Scenes\nof the day "
        p = build(d)
        heading = [x.text for m in p.menus if m.generated for x in m.texts]
        self.assertTrue(heading[0].startswith("Scenes of the day"), heading)

    def test_blank_chapter_name(self):
        p = build(project("T", ["   ", "\t", "Real"]))
        t = p.titles[0]
        self.assertEqual(t.chapter_names[:3], [None, None, "Real"])
        labels = [b.label for b in chapter_buttons(p)]
        self.assertEqual(labels[:2], ["Chapter 1", "Chapter 2"])
        # the MP4's chapter titles: the default, not a blank
        names = [n for _, _, n in web.title_chapters(t, 10)]
        self.assertEqual(names[:3], ["Chapter 1", "Chapter 2", "Real"])

    def test_blank_title_name(self):
        """A title or playlist named with spaces only has its id for a name,
        as one with no name (§384); before, the joined MP4's chapters were
        titled "", " 2", " 3"."""
        d = project("   \n  ", [None, None, None])
        d["playlists"] = [{"id": "pl", "name": " \t ", "items": ["t1"]}]
        p = build(d)
        t = p.titles[0]
        self.assertEqual(t.name, "t1")
        self.assertEqual(p.playlists[0].name, "pl")
        names = [n for _, _, n in web.title_chapters(t, 10, joined=True)]
        self.assertEqual(names, ["t1", "t1 2", "t1 3"])

    @unittest.skipUnless(FFMPEG, "needs ffmpeg")
    def test_blank_chapter_builds_its_menu(self):
        """Before §356 the menu stopped with "label of button 'ch1' is
        empty", a button the person never made."""
        from oncemore import menu as M
        p = build(project("T", ["   ", "Real"]))
        m = next(m for m in p.menus if m.generated)
        mb = M.MenuBuilder(p, tempfile.mkdtemp(prefix="oncemore-356-"))
        b = next(b for b in m.buttons if b.id == "ch1")
        self.assertIsNotNone(mb.measure(m.id, b).bbox())


class TestRightToLeft(unittest.TestCase):
    """357: "..." where the cut is, on the left of right-to-left text."""

    AR = "مرحبا بالعالم שלום " * 4

    def test_fit(self):
        for font in ([None] + ([fontfaces.Font(DEJAVU_BOLD)] if DEJAVU_BOLD else [])):
            label = sc._fit(self.AR, 120, 22, 1.0, font)
            self.assertTrue(label.startswith("..."), label)
            self.assertTrue(self.AR.startswith(label[3:]), label)
            self.assertLessEqual(sc._width(label, 22, 1.0, font), 120)
            # (left to right, and starting left to right, as before)
            self.assertTrue(sc._fit(EN * 2, 120, 22, 1.0, font).endswith("..."))
            self.assertTrue(sc._fit("Act 1: " + self.AR, 120, 22, 1.0, font).endswith("..."))

    def test_chapter_labels(self):
        p = build(project("T", [self.AR, "שלום " + self.AR]))
        labels = [b.label for b in chapter_buttons(p)][:2]
        for lab in labels:
            self.assertTrue(lab.startswith("..."), labels)
            self.assertFalse(lab.endswith("..."), labels)


if __name__ == "__main__":
    unittest.main()
