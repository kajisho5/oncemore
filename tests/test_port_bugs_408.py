"""The Python faults the Rust port's step 5 found (DECISIONS §406), fixed
(§408): damaged fonts are FontError, a font changed on disk is read again,
split-disc's notice is told from a menu whose id starts with its own, and
png_bytes refuses a negative size."""

import os
import shutil
import struct
import tempfile
import unittest
from unittest import mock

from oncemore import fontfaces, psd, splitdisc
from oncemore.fontcheck import FontError


# -- a small TrueType font, made here -------------------------------------------

def _head(upem, mac_style):
    h = bytearray(54)
    struct.pack_into(">I", h, 0, 0x00010000)
    struct.pack_into(">H", h, 18, upem)
    struct.pack_into(">H", h, 44, mac_style)
    return bytes(h)


def _hhea(n_metrics):
    h = bytearray(36)
    struct.pack_into(">I", h, 0, 0x00010000)
    struct.pack_into(">hhh", h, 4, 800, -200, 0)
    struct.pack_into(">H", h, 34, n_metrics)
    return bytes(h)


def _cmap():
    """Format 4: "A" is glyph 1, "V" glyph 2."""
    ends, starts, deltas = [65, 86, 0xFFFF], [65, 86, 0xFFFF], [-64, -84, 1]
    seg2 = 2 * len(ends)
    body = struct.pack(">HHHHHHH", 4, 16 + 4 * seg2, 0, seg2, 4, 1, 0)
    body += struct.pack(f">{len(ends)}H", *ends) + b"\0\0"
    body += struct.pack(f">{len(starts)}H", *starts)
    body += struct.pack(f">{len(deltas)}h", *deltas)
    body += struct.pack(f">{len(ends)}H", *[0] * len(ends))
    return struct.pack(">HHHHI", 0, 1, 3, 1, 12) + body


def _kern(pairs):
    sub = struct.pack(">HHHHHHH", 0, 14 + 6 * len(pairs), 1, len(pairs), 0, 0, 0)
    sub += b"".join(struct.pack(">HHh", a, b, v) for a, b, v in pairs)
    return struct.pack(">HH", 0, 1) + sub


def _name(family):
    raw = family.encode("utf-16-be")
    return struct.pack(">HHH", 0, 1, 18) + struct.pack(">6H", 3, 1, 0x409, 1, len(raw), 0) + raw


def make_font(upem=1000, bold=False, italic=False, family="OncemoreFam408", n_metrics=3,
              kern=((1, 2, -80),), past_end=()):
    """A TrueType font's bytes; the tables named in `past_end` say they are
    past the end of the file (a damaged table)."""
    tables = {b"head": _head(upem, (1 if bold else 0) | (2 if italic else 0)),
              b"hhea": _hhea(n_metrics),
              b"hmtx": struct.pack(">HhHhHh", 500, 0, 600, 0, 700, 0),
              b"cmap": _cmap(), b"name": _name(family)}
    if kern:
        tables[b"kern"] = _kern(kern)
    tags = sorted(tables)
    at = 12 + 16 * len(tags)
    head = struct.pack(">IHHHH", 0x00010000, len(tags), 0, 0, 0)
    body = b""
    for tag in tags:
        data = tables[tag]
        off = 0x7FFFFFF0 if tag in past_end else at + len(body)
        head += struct.pack(">4sIII", tag, 0, off, len(data))
        body += data + b"\0" * (-len(data) % 4)
    return head + body


def write(path, data, ns=None):
    with open(path, "wb") as f:
        f.write(data)
    if ns is not None:
        os.utime(path, ns=(ns, ns))
    return path


class FontCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="oncemore-408-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        fontfaces.font.cache_clear()
        fontfaces.faces.cache_clear()
        self.addCleanup(fontfaces.font.cache_clear)
        self.addCleanup(fontfaces.faces.cache_clear)
        # (fc-list is not asked: only the font's own folder)
        patcher = mock.patch("oncemore.fontfaces.shutil.which", lambda name: None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def path(self, name):
        return os.path.join(self.tmp, name)


class TestDamagedFonts(FontCase):
    def test_the_made_font_reads(self):
        f = fontfaces.Font(write(self.path("Fam.ttf"), make_font()))
        self.assertEqual(f.family, "OncemoreFam408")
        self.assertEqual((f.glyph("A"), f.glyph("V"), f.glyph("x")), (1, 2, 0))
        self.assertEqual((f.advance(1), f.advance(2), f.advance(9)), (600, 700, 700))
        self.assertEqual(f.kern(1, 2), -80)

    def test_collection_header_cut_short(self):
        for data in (b"ttcf", b"ttcf\x00\x01\x00\x00", b"ttcf" + b"\0" * 11):
            p = write(self.path("Short.ttc"), data)
            with self.assertRaises(FontError):
                fontfaces.Font(p)

    def test_cut_short_collection_beside_a_menu_font(self):
        regular = write(self.path("Fam-Regular.ttf"), make_font())
        bold = write(self.path("Fam-Bold.ttf"), make_font(bold=True))
        write(self.path("Broken.ttc"), b"ttcf\x00\x01")
        self.assertEqual(fontfaces.faces(regular), {(False, False): regular, (True, False): bold})
        self.assertEqual(fontfaces.face(regular, bold=True), bold)
        self.assertIsNone(fontfaces.face(regular, italic=True))

    def test_no_horizontal_metrics_count(self):
        f = fontfaces.Font(write(self.path("Zero.ttf"), make_font(n_metrics=0)))
        with self.assertRaises(FontError) as e:
            f.advance(1)
        self.assertIn("damaged font: Zero.ttf", str(e.exception))
        with self.assertRaises(FontError):
            f.offsets("AV", 40)

    def test_damaged_cmap(self):
        f = fontfaces.Font(write(self.path("Cmap.ttf"), make_font(past_end=(b"cmap",))))
        with self.assertRaises(FontError) as e:
            f.glyph("A")
        self.assertIn("damaged font: Cmap.ttf", str(e.exception))

    def test_damaged_hmtx(self):
        f = fontfaces.Font(write(self.path("Hmtx.ttf"), make_font(past_end=(b"hmtx",))))
        with self.assertRaises(FontError):
            f.advance(1)
        with self.assertRaises(FontError):
            f.cut_widths("AV", 40)

    def test_damaged_kern(self):
        data = bytearray(make_font())
        # (the kern subtable says it holds 500 pairs; the file holds one)
        at = data.index(_kern(((1, 2, -80),)))
        struct.pack_into(">H", data, at + 4 + 6, 500)
        f = fontfaces.Font(write(self.path("Kern.ttf"), bytes(data)))
        with self.assertRaises(FontError) as e:
            f.kern(1, 2)
        self.assertIn("damaged font: Kern.ttf", str(e.exception))


class TestChangedFontFiles(FontCase):
    def test_font_read_again_when_changed(self):
        p = write(self.path("Fam.ttf"), make_font(upem=1000), ns=1_700_000_000_000_000_000)
        self.assertEqual(fontfaces.font(p).upem, 1000)
        self.assertIs(fontfaces.font(p), fontfaces.font(p))       # (read once)
        # (the same size, another time)
        write(p, make_font(upem=2048), ns=1_700_000_001_000_000_000)
        self.assertEqual(fontfaces.font(p).upem, 2048)
        # (the same time, another size)
        write(p, make_font(upem=512, kern=()), ns=1_700_000_001_000_000_000)
        self.assertEqual(fontfaces.font(p).upem, 512)

    def test_faces_found_again_when_changed(self):
        folder = self.path("fam")
        os.mkdir(folder)
        regular = write(os.path.join(folder, "A-Regular.ttf"), make_font(),
                        ns=1_700_000_000_000_000_000)
        other = write(os.path.join(folder, "B-Other.ttf"), make_font(family="Another"),
                      ns=1_700_000_000_000_000_000)
        os.utime(folder, ns=(1_700_000_000_000_000_000,) * 2)
        self.assertEqual(fontfaces.faces(regular), {(False, False): regular})
        # (a file of the folder becomes the family's bold face)
        write(other, make_font(bold=True), ns=1_700_000_002_000_000_000)
        os.utime(folder, ns=(1_700_000_000_000_000_000,) * 2)
        self.assertEqual(fontfaces.faces(regular), {(False, False): regular, (True, False): other})
        # (a file added to the folder)
        italic = write(os.path.join(folder, "C-Italic.ttf"), make_font(italic=True),
                       ns=1_700_000_000_000_000_000)
        os.utime(folder, ns=(1_700_000_003_000_000_000,) * 2)
        self.assertEqual(fontfaces.faces(regular), {(False, False): regular, (True, False): other,
                                                    (False, True): italic})
        # (and nothing changed: found once)
        self.assertIs(fontfaces.faces(regular), fontfaces.faces(regular))


# -- split-disc -------------------------------------------------------------------

def _project():
    return {"version": 1,
            "disc": {"label": "SHOW", "standard": "NTSC", "aspect": "16:9", "target": "DVD5",
                     "first_play": "menu:continuedX", "title_key": "menu:continuedX"},
            "titles": [{"id": "a", "source": "media/a.mp4"},
                       {"id": "b", "source": "media/b.mp4"}],
            "menus": [{"id": "main", "buttons": [
                          {"id": "pa", "label": "pa", "x": 100, "y": 100, "action": "title:a"}]},
                      {"id": "continuedX", "buttons": [
                          {"id": "go", "label": "go", "x": 100, "y": 100,
                           "action": "menu:main"}]}]}


def _fits(half, side):
    return len(half["titles"]) <= 1


class TestSplitNoticeId(unittest.TestCase):
    def test_own_menu_starting_with_the_notice_id(self):
        cut, halves, notes = splitdisc.plan(_project(), {"a": 100, "b": 100}, {}, _fits)
        self.assertEqual(cut, ("title", 1))
        for d in halves:
            self.assertEqual(d["disc"]["first_play"], "menu:continuedX")
            self.assertEqual(d["disc"]["title_key"], "menu:continuedX")
            self.assertEqual([m["id"] for m in d["menus"]][:2], ["main", "continuedX"])
        # (the second disc's main menu opens the notice for title a; the
        # first's goes nowhere off the disc)
        self.assertEqual([m["id"] for m in halves[1]["menus"]], ["main", "continuedX", "continued"])
        self.assertEqual(len(halves[0]["menus"]), 2)
        self.assertFalse([n for n in notes if "first_play" in n], notes)

    def test_the_notice_itself_still_moves_the_first_play(self):
        data = _project()
        data["disc"]["first_play"] = "title:b"
        data["disc"]["title_key"] = "title:b"
        _, (one, two), notes = splitdisc.plan(data, {"a": 100, "b": 100}, {}, _fits)
        self.assertEqual(one["disc"]["first_play"], "menu:main")
        self.assertNotIn("title_key", one["disc"])
        self.assertEqual(two["disc"]["first_play"], "title:b")
        self.assertEqual(two["disc"]["title_key"], "title:b")
        self.assertTrue([n for n in notes if "first_play" in n])


# -- psd.png_bytes ------------------------------------------------------------------

class TestPngBytes(unittest.TestCase):
    def test_negative_size(self):
        for w, h in ((-1, -1), (-2, -3), (-1, 0), (2 ** 32, 0)):
            with self.subTest(size=(w, h)):
                n = max(w * h, 0)
                with self.assertRaises(ValueError) as e:
                    psd.png_bytes(w, h, b"\0" * (4 * n))
                self.assertNotIsInstance(e.exception, struct.error)

    def test_a_good_size_still_writes(self):
        png = psd.png_bytes(2, 1, b"\xff\0\0\xff" * 2)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(struct.unpack(">II", png[16:24]), (2, 1))
        self.assertEqual(psd.png_bytes(0, 0, b"")[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
