"""Input the Rust port's step 4 found that stopped oncemore with Python's own
errors, or read the wrong thing without a word (DECISIONS §405): each is now
an oncemore error that says what is wrong.

* namelist: a CSV of byte order marks only; workbooks with a relationship
  without Target, a number format without numFmtId, an empty shared-string
  cell, a cell reference without letters, a negative shared-string index or
  active tab, a damaged part (bad CRC, broken deflate);
* usertemplates (and the encode presets, styles and project templates that
  use the same ids): an id with a last newline;
* chapterfile: broken UTF-16;
* encodepresets.get: a damaged file, a file that holds no object;
* layerbreak.iso_chapters: an image with no VIDEO_TS.IFO;
* request.dvd_chapters: title number 0, damaged tables;
* png4: bit depths over 8, negative places, colours with signs.
"""

import json
import os
import shutil
import struct
import tempfile
import unittest
import zipfile
from unittest import mock

from oncemore import (chapterfile, encodepresets, layerbreak, namelist, png4,
                      projecttemplates, usertemplates, userstyles)
from oncemore import request as requestmod
from oncemore.errors import OncemoreError

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
BROKEN = "cannot read it as an Excel workbook"


def tmpdir(test):
    d = tempfile.mkdtemp(prefix="oncemore-405-")
    test.addCleanup(shutil.rmtree, d, True)
    return d


def cell(ref, text):
    r = f' r="{ref}"' if ref else ""
    return f'<c{r} t="inlineStr"><is><t>{text}</t></is></c>'


def sheet(*rows):
    body = "".join(f'<row r="{n}">{"".join(cs)}</row>' for n, cs in enumerate(rows, 1))
    return f'<worksheet xmlns="{NS}"><sheetData>{body}</sheetData></worksheet>'


def workbook(path, sheets=None, active=None, rels=None, shared=None, styles=None,
             compression=zipfile.ZIP_DEFLATED):
    """A small .xlsx: `sheets` [(name, sheet xml)], the first by default a
    list of two names under チーム名."""
    sheets = sheets or [("Sheet1", sheet([cell("A1", "チーム名")], [cell("A2", "桜組")],
                                         [cell("A3", "キッズ")]))]
    view = f'<bookViews><workbookView activeTab="{active}"/></bookViews>' if active is not None else ""
    entries = "".join(f'<sheet name="{n}" sheetId="{k}" r:id="rId{k}"/>'
                      for k, (n, _) in enumerate(sheets, 1))
    parts = {
        "xl/workbook.xml": f'<workbook xmlns="{NS}" xmlns:r="{REL}">{view}'
                           f'<sheets>{entries}</sheets></workbook>',
        "xl/_rels/workbook.xml.rels": rels or (
            f'<Relationships xmlns="{PKG}">' + "".join(
                f'<Relationship Id="rId{k}" Target="worksheets/sheet{k}.xml"/>'
                for k in range(1, len(sheets) + 1)) + "</Relationships>"),
    }
    for k, (_, xml) in enumerate(sheets, 1):
        parts[f"xl/worksheets/sheet{k}.xml"] = xml
    if shared is not None:
        parts["xl/sharedStrings.xml"] = f'<sst xmlns="{NS}">' + "".join(
            f"<si><t>{s}</t></si>" for s in shared) + "</sst>"
    if styles is not None:
        parts["xl/styles.xml"] = styles
    with zipfile.ZipFile(path, "w", compression) as z:
        for n, b in parts.items():
            z.writestr(n, b.encode())
    return path


def spoil(path, part, byte):
    """The first byte of `part`'s stored data in the zip set to `byte`."""
    with zipfile.ZipFile(path) as z:
        info = z.getinfo(part)
    with open(path, "r+b") as f:
        f.seek(info.header_offset + 26)
        n, m = struct.unpack("<HH", f.read(4))
        f.seek(info.header_offset + 30 + n + m)
        old = f.read(1)
        f.seek(-1, 1)
        f.write(bytes([byte if old != bytes([byte]) else byte ^ 1]))


class TestNameList(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir(self)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def broken(self, p):
        with self.assertRaisesRegex(OncemoreError, BROKEN) as cm:
            namelist.read(p)
        self.assertIsNotNone(cm.exception.hint)

    def test_the_builder_reads(self):
        self.assertEqual(namelist.read(workbook(self.path("ok.xlsx"))), ["桜組", "キッズ"])

    def test_csv_of_byte_order_marks_only(self):
        for raw in (b"\xef\xbb\xbf\xef\xbb\xbf", b"\xef\xbb\xbf\xef\xbb\xbf\xef\xbb\xbf\n"):
            p = self.path("boms.csv")
            with open(p, "wb") as f:
                f.write(raw)
            with self.assertRaisesRegex(OncemoreError, "no names found"):
                namelist.read(p)

    def test_relationship_without_target(self):
        p = workbook(self.path("rel.xlsx"),
                     rels=f'<Relationships xmlns="{PKG}"><Relationship Id="rId1"/></Relationships>')
        self.broken(p)

    def test_number_format_without_id(self):
        styles = (f'<styleSheet xmlns="{NS}"><numFmts><numFmt formatCode="yyyy"/></numFmts>'
                  '<cellXfs><xf numFmtId="0"/></cellXfs></styleSheet>')
        self.broken(workbook(self.path("fmt.xlsx"), styles=styles))

    def test_empty_shared_string_cell(self):
        xml = sheet([cell("A1", "チーム名")], ['<c r="A2" t="s"><v/></c>'])
        self.broken(workbook(self.path("v.xlsx"), sheets=[("S", xml)], shared=["桜組"]))

    def test_reference_without_letters(self):
        xml = sheet([cell("A1", "チーム名")], [cell("1A", "桜組")])
        self.broken(workbook(self.path("ref.xlsx"), sheets=[("S", xml)]))

    def test_negative_shared_string_index(self):
        # (-1 took the last shared string, 桜組, without a word)
        xml = sheet([cell("A1", "チーム名")], ['<c r="A2" t="s"><v>-1</v></c>'])
        self.broken(workbook(self.path("neg.xlsx"), sheets=[("S", xml)], shared=["x", "桜組"]))
        # a shared string past the table was refused already, and still is
        xml = sheet([cell("A1", "チーム名")], ['<c r="A2" t="s"><v>2</v></c>'])
        self.broken(workbook(self.path("past.xlsx"), sheets=[("S", xml)], shared=["x", "桜組"]))

    def test_negative_active_tab(self):
        a = ("A", sheet([cell("A1", "チーム名")], [cell("A2", "A組")]))
        b = ("B", sheet([cell("A1", "チーム名")], [cell("A2", "B組")]))
        # (-1 opened the last sheet)
        p = workbook(self.path("tab.xlsx"), sheets=[a, b], active=-1)
        self.broken(p)
        self.assertIsNone(namelist.sheet_name(p))
        # the tab in range, and one past the sheets (the first shown), as before
        self.assertEqual(namelist.read(workbook(self.path("t1.xlsx"), sheets=[a, b], active=1)),
                         ["B組"])
        self.assertEqual(namelist.read(workbook(self.path("t5.xlsx"), sheets=[a, b], active=5)),
                         ["A組"])

    def test_bad_crc(self):
        p = workbook(self.path("crc.xlsx"), compression=zipfile.ZIP_STORED)
        spoil(p, "xl/worksheets/sheet1.xml", ord("X"))
        self.broken(p)
        p = workbook(self.path("crc2.xlsx"), compression=zipfile.ZIP_STORED)
        spoil(p, "xl/workbook.xml", ord("X"))
        self.broken(p)
        self.assertIsNone(namelist.sheet_name(p))

    def test_broken_deflate(self):
        # (block type 3 does not exist: zlib.error)
        p = workbook(self.path("z.xlsx"))
        spoil(p, "xl/worksheets/sheet1.xml", 0xFF)
        self.broken(p)
        p = workbook(self.path("z2.xlsx"))
        spoil(p, "xl/workbook.xml", 0xFF)
        self.broken(p)
        self.assertIsNone(namelist.sheet_name(p))


class TestIds(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir(self)
        env = mock.patch.dict(os.environ, {"ONCEMORE_TEMPLATES": os.path.join(self.tmp, "t"),
                                           "ONCEMORE_ENCODE_PRESETS": os.path.join(self.tmp, "p")})
        env.start()
        self.addCleanup(env.stop)

    def test_a_last_newline_is_no_id(self):
        for bad in ("abc\n", "abc\r\n", "abc\n\n"):
            with self.assertRaises(ValueError):
                usertemplates._folder(bad)
            with self.assertRaises(ValueError):
                encodepresets._path(bad)
            with self.assertRaises(ValueError):
                userstyles._folder(bad)
            self.assertIsNone(projecttemplates._ID_RE.match(bad))
        self.assertTrue(usertemplates._folder("abc").endswith("abc"))
        self.assertTrue(encodepresets._path("abc").endswith("abc.json"))

    def test_a_preset_file_with_a_newline_is_not_listed(self):
        lib = encodepresets.library()
        os.makedirs(lib)
        doc = encodepresets.document("x", {})
        with open(os.path.join(lib, "abc\n.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f)
        self.assertEqual(encodepresets.list_presets(), [])


class TestChapterFile(unittest.TestCase):
    def test_broken_utf16(self):
        for raw in (b"\xff\xfe\x00\xd8", b"\xfe\xff\xdc\x00", b"\xff\xfeA"):
            with self.assertRaisesRegex(OncemoreError, "not UTF-8, UTF-16 or Shift_JIS") as cm:
                chapterfile.decode(raw)
            self.assertEqual(cm.exception.code, "chapter_file_text")
        self.assertEqual(chapterfile.decode("00:00 A".encode("utf-16")), "00:00 A")


class TestEncodePresets(unittest.TestCase):
    def setUp(self):
        self.lib = tmpdir(self)
        env = mock.patch.dict(os.environ, {"ONCEMORE_ENCODE_PRESETS": self.lib})
        env.start()
        self.addCleanup(env.stop)

    def write(self, text):
        with open(os.path.join(self.lib, "p.json"), "wb") as f:
            f.write(text)

    def test_damaged_file(self):
        for text in (b"{", b"\xff\xfe{}", b""):
            self.write(text)
            with self.assertRaisesRegex(ValueError, "^the encode preset p is damaged") as cm:
                encodepresets.get("p")
            self.assertNotIsInstance(cm.exception, json.JSONDecodeError)
            self.assertNotIsInstance(cm.exception, UnicodeDecodeError)

    def test_no_object(self):
        for text in (b"[1]", b"3", b'"x"', b"null"):
            self.write(text)
            with self.assertRaisesRegex(ValueError, "^the encode preset p is damaged"):
                encodepresets.get("p")
        self.write(b'{"name": "N", "settings": "x"}')
        with self.assertRaisesRegex(ValueError, "^the encode preset p is damaged"):
            encodepresets.get("p")

    def test_good_and_missing(self):
        self.write(json.dumps(encodepresets.document("N", {"scan": "progressive"})).encode())
        self.assertEqual(encodepresets.get("p")["name"], "N")
        with self.assertRaises(FileNotFoundError):
            encodepresets.get("q")


# -- a small DVD image: ISO 9660 with VIDEO_TS and its IFO files ---------------

SECTOR = 2048


def _record(name, lba, size, is_dir=False):
    ident = name.encode() if isinstance(name, str) else name
    n = 33 + len(ident) + (len(ident) + 1) % 2
    r = bytearray(n)
    r[0] = n
    r[2:10] = struct.pack("<I", lba) + struct.pack(">I", lba)
    r[10:18] = struct.pack("<I", size) + struct.pack(">I", size)
    r[25] = 2 if is_dir else 0
    r[32] = len(ident)
    r[33:33 + len(ident)] = ident
    return bytes(r)


def vmg(titles):
    """VIDEO_TS.IFO: `titles` [(chapters, vts, title in the vts)]."""
    ifo = bytearray(2 * SECTOR)
    ifo[:12] = b"DVDVIDEO-VMG"
    struct.pack_into(">I", ifo, 0xC4, 1)
    tt = SECTOR
    struct.pack_into(">HHI", ifo, tt, len(titles), 0, 8 + 12 * len(titles) - 1)
    for k, (ch, vts, ttn) in enumerate(titles):
        o = tt + 8 + 12 * k
        struct.pack_into(">BBHHBBI", ifo, o, 0, 1, ch, 0, vts, ttn, 0)
    return bytes(ifo)


def vts(chapters):
    """VTS_NN_0.IFO with a part of title table: a title a count of
    chapters (each in program chain 1, its program n)."""
    ifo = bytearray(2 * SECTOR)
    ifo[:12] = b"DVDVIDEO-VTS"
    struct.pack_into(">I", ifo, 0xC8, 1)
    ptt = SECTOR
    n = len(chapters)
    offsets, at = [], 8 + 4 * n
    for c in chapters:
        offsets.append(at)
        at += 4 * c
    struct.pack_into(">HHI", ifo, ptt, n, 0, at - 1)
    for k, o in enumerate(offsets):
        struct.pack_into(">I", ifo, ptt + 8 + 4 * k, o)
        for j in range(chapters[k]):
            struct.pack_into(">HH", ifo, ptt + o + 4 * j, 1, j + 1)
    return bytes(ifo)


def iso(path, files, sizes=None):
    """An image with VIDEO_TS holding `files` {name: bytes}; `sizes` gives
    the size a file's record says, where it differs."""
    sizes = sizes or {}
    first = 20
    layout, at = {}, first
    for name, data in files.items():
        layout[name] = at
        at += max(1, -(-len(data) // SECTOR))
    img = bytearray(at * SECTOR)
    pvd = bytearray(SECTOR)
    pvd[:6] = b"\x01CD001"
    pvd[156:190] = _record(b"\x00", 18, SECTOR, True)
    img[16 * SECTOR:17 * SECTOR] = pvd
    root = _record(b"\x00", 18, SECTOR, True) + _record(b"\x01", 18, SECTOR, True) + \
        _record("VIDEO_TS", 19, SECTOR, True)
    img[18 * SECTOR:18 * SECTOR + len(root)] = root
    d = _record(b"\x00", 19, SECTOR, True) + _record(b"\x01", 18, SECTOR, True) + b"".join(
        _record(n + ";1", layout[n], sizes.get(n, len(b))) for n, b in files.items())
    img[19 * SECTOR:19 * SECTOR + len(d)] = d
    for n, b in files.items():
        img[layout[n] * SECTOR:layout[n] * SECTOR + len(b)] = b
    with open(path, "wb") as f:
        f.write(img)
    return path


class TestDvdChapters(unittest.TestCase):
    def setUp(self):
        self.tmp = tmpdir(self)

    def image(self, files, sizes=None):
        return iso(os.path.join(self.tmp, "d.iso"), files, sizes)

    def test_the_builder_reads(self):
        p = self.image({"VIDEO_TS.IFO": vmg([(2, 1, 1), (3, 1, 2)]), "VTS_01_0.IFO": vts([2, 3])})
        self.assertEqual(requestmod.dvd_chapters(p), [2, 3])

    def test_title_number_zero(self):
        # (0 read the titleset's last title: 3 chapters, as VIDEO_TS.IFO says)
        p = self.image({"VIDEO_TS.IFO": vmg([(3, 1, 0)]), "VTS_01_0.IFO": vts([2, 3])})
        with self.assertRaisesRegex(OncemoreError, r"title 1 is title 0 of VTS_01_0.IFO, "
                                                   r"which has 2 \(numbered from 1\)"):
            requestmod.dvd_chapters(p)

    def test_title_number_past_the_table(self):
        p = self.image({"VIDEO_TS.IFO": vmg([(3, 1, 3)]), "VTS_01_0.IFO": vts([2, 3])})
        with self.assertRaisesRegex(OncemoreError, "title 1 is title 3 of VTS_01_0.IFO, which has 2"):
            requestmod.dvd_chapters(p)

    def test_no_titleset_ifo(self):
        p = self.image({"VIDEO_TS.IFO": vmg([(2, 2, 1)]), "VTS_01_0.IFO": vts([2])})
        with self.assertRaisesRegex(OncemoreError, "title 1 is in titleset 2, and there is no "
                                                   "VIDEO_TS/VTS_02_0.IFO"):
            requestmod.dvd_chapters(p)

    def test_image_shorter_than_its_directory(self):
        # (the records say more than the image holds: struct.error)
        p = self.image({"VIDEO_TS.IFO": vmg([(2, 1, 1)]), "VTS_01_0.IFO": vts([2])},
                       sizes={"VTS_01_0.IFO": 40 * SECTOR})
        with open(p, "r+b") as f:
            f.truncate(os.path.getsize(p) - SECTOR - 16)
        with self.assertRaisesRegex(OncemoreError, "is damaged"):
            requestmod.dvd_chapters(p)


class TestLayerBreak(unittest.TestCase):
    def test_image_without_video_ts_ifo(self):
        tmp = tmpdir(self)
        p = iso(os.path.join(tmp, "d.iso"), {"VTS_01_0.IFO": vts([2])})
        with self.assertRaisesRegex(OncemoreError, "has no VIDEO_TS.IFO in its VIDEO_TS folder"):
            layerbreak.iso_chapters(p)


class TestPng4(unittest.TestCase):
    def test_bit_depth_over_8(self):
        c = png4.Canvas(4, 2)
        for depth in (16, 3, 32):
            with self.assertRaisesRegex(ValueError, "bit depth must be 1, 2, 4 or 8"):
                png4.encode_indexed_png(c, [(0, 0, 0)], bit_depth=depth)
        # a PNG that says 16 bits a pixel (palette PNGs have 1, 2, 4 or 8)
        data = bytearray(png4.encode_indexed_png(c, [(0, 0, 0)], bit_depth=8))
        body = struct.pack(">IIBBBBB", 4, 2, 16, 3, 0, 0, 0)
        import zlib
        data[8:8 + 25] = struct.pack(">I", 13) + b"IHDR" + body + \
            struct.pack(">I", zlib.crc32(b"IHDR" + body) & 0xFFFFFFFF)
        with self.assertRaisesRegex(ValueError, "bit depth 16"):
            png4.read_indexed_png(bytes(data))

    def test_get_outside(self):
        c = png4.Canvas(3, 2)
        c.fill_rect(2, 1, 3, 2, 1)
        self.assertEqual(c.get(2, 1), 1)
        for x, y in ((-1, 1), (2, -1), (-1, -1), (3, 0), (0, 2)):
            with self.assertRaisesRegex(IndexError, "outside the 3x2 canvas"):
                c.get(x, y)

    def test_colour_with_signs(self):
        for bad in ("#-1-2-3", "#+1+2+3", "#1_2_3_", "#٠٠٠٠٠٠", "# 1 2 3", "#ffff-1"):
            with self.assertRaisesRegex(ValueError, "invalid colour"):
                png4.parse_color(bad)
        self.assertEqual(png4.parse_color("#FFfF0080"), (255, 255, 0, 128))
        self.assertEqual(png4.parse_color("#102030"), (16, 32, 48, 255))


if __name__ == "__main__":
    unittest.main()
