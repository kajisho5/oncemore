"""A list of names, one a row, from an Excel workbook (.xlsx) or a CSV file,
and the workbook template people fill in (DECISIONS §144).

The names are the column headed "チーム名" (or チーム, 団体名, グループ名,
出演者, 出演者名, 演目, 演目名, 曲名, 名前, Name, Team or Title) of the first
sheet, read down from the row below the heading; empty cells are skipped. Without such a heading, the first column is read from
the first row. Standard library only: an .xlsx file is a zip of XML parts
(the sheet, and the strings it shares).
"""

import csv
import io
import os
import re
import unicodedata
import zipfile
import zlib
from xml.etree import ElementTree

from .errors import OncemoreError

HEADINGS = ("チーム名", "チーム", "団体名", "グループ名", "出演者", "出演者名", "演目", "演目名",
            "曲名", "名前", "name", "team", "title")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships"}
TEMPLATE_ROWS = 40


def read(path, shown=None):
    """The names in `path` (.xlsx or .csv), in order; messages name the file
    `shown` (the name the person gave a copy read from elsewhere)."""
    try:
        return _read(path)
    except OncemoreError as e:
        if shown:
            e.args = (str(e.args[0]).replace(path, shown),) + e.args[1:]
            if hasattr(e, "message"):
                e.message = str(e.message).replace(path, shown)
        raise


def _read(path):
    if not os.path.isfile(path):
        raise OncemoreError(f"{path}: file not found")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        try:
            rows = _xlsx_rows(path)
        except OncemoreError:
            raise
        except (KeyError, StopIteration, IndexError, ValueError, ElementTree.ParseError,
                zipfile.BadZipFile, zlib.error):
            # (a part missing or broken: another zip named .xlsx, a damaged file;
            # a part whose data is damaged, by its CRC or its deflate, too: §405)
            raise OncemoreError(f"{path}: cannot read it as an Excel workbook",
                                hint="Open it in Excel and save it again as an Excel Workbook "
                                     "(.xlsx), or as CSV.")
    elif ext in (".csv", ".txt"):
        rows = _csv_rows(path)
    else:
        raise OncemoreError(f"{path}: a name list is an .xlsx or .csv file",
                            hint="In Excel, File > Save As > Excel Workbook (.xlsx) or CSV; "
                                 "in Numbers or Google Sheets, export it as Excel or CSV.")
    names = _names(rows)
    if not names:
        raise OncemoreError(f"{path}: no names found",
                            hint="Write one name a row under a heading \"チーム名\".")
    return names


class _Date(str):
    """A cell Excel holds as a date or a time (a class "3-1" typed into a
    cell becomes March 1st, "10:30" a time): its serial number, and where."""
    ref = ""


def _names(rows):
    picked = _picked(rows)
    dates = [c.ref for c in picked if isinstance(c, _Date)]
    if dates:
        raise OncemoreError(
            f"{', '.join(dates[:5])}: a date or a time in Excel, not the name typed",
            hint="Excel turns 3-1 or 10:30 into a date or a time. Format the column as "
                 "Text (文字列) and type those names again.")
    # (a cell on one line: a line break in it, Alt+Enter in Excel, is a space)
    return [" ".join(str(c).split()) for c in picked]


def _heading(cell):
    """A cell as a heading: full-width or half-width letters alike
    (ＮＡＭＥ, ﾁｰﾑ名), without a note after it (チーム名（出演順）, Team:)."""
    h = unicodedata.normalize("NFKC", " ".join(str(cell).split())).lower()
    return re.sub(r"\s*(\(.*\)|:)$", "", h).strip()


def _picked(rows):
    def blank(c):
        return not str(c).split()
    # a heading near the top, in the order of HEADINGS: チーム名 before 曲名
    # when the sheet has both
    def exact(cell):
        return unicodedata.normalize("NFKC", " ".join(str(cell).split())).lower()
    for heading in HEADINGS:
        for i, row in enumerate(rows[:5]):
            for j, cell in enumerate(row):
                # (under a name in its column, only the heading itself is
                # one: a team "チーム（赤）" second in a list without a heading
                # took the names above it away; DECISIONS §155)
                above = any(j < len(r) and not blank(r[j]) for r in rows[:i])
                if (exact(cell) if above else _heading(cell)) == heading:
                    return [r[j] for r in rows[i + 1:] if j < len(r) and not blank(r[j])]
    return [r[0] for r in rows if r and not blank(r[0])]


def _csv_rows(path):
    with open(path, "rb") as f:
        raw = f.read()
    # Excel on a Japanese Windows writes CSV in Shift_JIS (cp932)
    # (Excel's "Unicode text" is UTF-16 with a byte order mark)
    encs = ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp932")
    for enc in encs:
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise OncemoreError(f"{path}: not UTF-8 or Shift_JIS text")
    # (byte order marks at the start are no text: a file of nothing but
    # them has no first line, and no names; §405)
    text = text.lstrip("\ufeff")
    # tab-separated (a .txt from Excel) when the first line has tabs and no commas
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = "\t" if "\t" in first and "," not in first else ","
    try:
        # (newline="": line ends of any kind, a classic Mac's CR included)
        return list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except csv.Error as e:
        raise OncemoreError(f"{path}: cannot read it as CSV ({e})")


# the number formats Excel shows as a date or a time: built in (14-22,
# 45-47, and those of the Japanese Excel, 27-36 and 50-58) or written with
# y, m, d, h or s outside quotes and brackets
_DATE_IDS = set(range(14, 23)) | set(range(27, 37)) | {45, 46, 47} | set(range(50, 59))


class _Tree(ElementTree.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError("a DOCTYPE in the workbook")


def _xml(data):
    """A part of the workbook. Excel writes no DOCTYPE; one could name
    entities that grow without end, so it is no workbook (§537)."""
    return ElementTree.fromstring(data, ElementTree.XMLParser(target=_Tree()))


def _date_styles(xml):
    """Indexes of the cell styles (<c s="...">) that show a date or a time."""
    root = _xml(xml)
    custom = {}
    for f in root.findall("m:numFmts/m:numFmt", NS):
        code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", f.get("formatCode") or "")
        custom[int(f.get("numFmtId") or "")] = re.search(r"[ymdhsYMDHS]", code) is not None
    out = set()
    for i, xf in enumerate(root.findall("m:cellXfs/m:xf", NS)):
        n = int(xf.get("numFmtId") or 0)
        if custom.get(n, n in _DATE_IDS):
            out.add(i)
    return out


def _col(ref):
    """0-based column of a cell reference such as "B12"."""
    m = re.match(r"[A-Z]+", ref)
    if m is None:
        # (a reference without its letters, "1A": a broken workbook; §405)
        raise ValueError(f"cell reference {ref!r} has no column")
    n = 0
    for ch in m.group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _text(el):
    """The text of a string item (<si> or <is>): its <t>, or the <t> of each
    run <r>. Not the readings (<rPh>) Excel keeps with Japanese typed through
    an input method, which are <t> too: "桜組" is not "桜組サクラグミ"."""
    m = f"{{{NS['m']}}}"
    text = "".join(t.text or "" for t in el.findall(f"{m}t") + el.findall(f"{m}r/{m}t"))
    # (Excel writes a control character as _xHHHH_: _x000D_ a carriage return)
    return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda g: chr(int(g.group(1), 16)), text)


def _sheet_of(wb):
    """The sheet read: the one Excel opens on (the workbook's active tab:
    a notes sheet first and the list second was read from the notes;
    DECISIONS §155), else the first shown (a hidden one holds workings)."""
    sheets = wb.findall("m:sheets/m:sheet", NS)
    shown = [x for x in sheets if x.get("state") not in ("hidden", "veryHidden")]
    view = wb.find("m:bookViews/m:workbookView", NS)
    try:
        tab = int(view.get("activeTab") or 0) if view is not None else None
    except ValueError:
        tab = None
    if tab is not None and tab < 0:
        # (a tab is counted from 0: -1 took the last sheet; §405)
        raise ValueError(f"the active tab is {tab}")
    active = sheets[tab] if tab is not None and tab < len(sheets) else None
    return active if active in shown else (shown[0] if shown else None)


def sheet_name(path):
    """The name of the sheet a workbook's names are read from, or None (a
    CSV, or no workbook)."""
    try:
        with zipfile.ZipFile(path) as z:
            sheet = _sheet_of(_xml(_part(z, "xl/workbook.xml")))
    except (OSError, KeyError, ValueError, zipfile.BadZipFile, zlib.error,
            ElementTree.ParseError):
        return None
    return sheet.get("name") if sheet is not None else None


# (a workbook unpacks part by part into memory: one of a few kilobytes may hold
# gigabytes. A sheet of names takes a few megabytes at the most; §553)
LARGEST_PART = 256 << 20


def _part(z, name):
    if z.getinfo(name).file_size > LARGEST_PART:
        raise ValueError(f"{name}: larger than {LARGEST_PART} bytes")
    return z.read(name)


def _xlsx_rows(path):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise OncemoreError(f"{path}: not an Excel workbook (.xlsx)")
    with z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = _xml(_part(z, "xl/sharedStrings.xml"))
            shared = [_text(si) for si in root.findall("m:si", NS)]
        wb = _xml(_part(z, "xl/workbook.xml"))
        sheet = _sheet_of(wb)
        if sheet is None:
            raise OncemoreError(f"{path}: the workbook has no sheet")
        rid = sheet.get(f"{{{NS['r']}}}id")
        rels = _xml(_part(z, "xl/_rels/workbook.xml.rels"))
        target = next(r.get("Target") for r in rels.findall("rel:Relationship", NS)
                      if r.get("Id") == rid)
        if not target:
            raise KeyError(f"relationship {rid} has no target")      # (§405)
        target = target.lstrip("/")
        part = target if target.startswith("xl/") else "xl/" + target
        root = _xml(_part(z, part))
        dated = _date_styles(_part(z, "xl/styles.xml")) if "xl/styles.xml" in names else set()
    rows = []
    for n, row in enumerate(root.iter(f"{{{NS['m']}}}row"), 1):
        line = row.get("r") or str(n)
        if row.get("hidden") in ("1", "true"):
            continue                    # (a row hidden in Excel: a team that withdrew)
        cells = {}
        for k, c in enumerate(row.findall("m:c", NS)):
            kind, v = c.get("t"), c.find("m:v", NS)
            if kind == "s" and v is not None:
                # (an empty <v/>, or an index out of the table, negative
                # included, is a broken workbook: -1 took the last; §405)
                i = int(v.text or "")
                if not 0 <= i < len(shared):
                    raise IndexError(f"shared string {i} of {len(shared)}")
                value = shared[i]
            elif kind == "inlineStr":
                value = _text(c.find("m:is", NS)) if c.find("m:is", NS) is not None else ""
            elif v is not None:
                value = v.text or ""
                if re.fullmatch(r"-?\d+\.0", value):
                    value = value[:-2]
                if kind in (None, "n") and c.get("s") and int(c.get("s")) in dated:
                    value = _Date(value)
            else:
                value = ""
            # (a cell may leave out its reference: then it is the next column)
            ref = c.get("r")
            col = _col(ref) if ref else (max(cells) + 1 if cells else k)
            if isinstance(value, _Date):
                value.ref = ref or _letters(col) + line
            cells[col] = value
        if cells:
            rows.append([cells.get(k, "") for k in range(max(cells) + 1)])
    return rows


# -- the template --------------------------------------------------------------

def _letters(col):
    """The letters of 0-based column `col`: 0 is A, 26 is AA."""
    out = ""
    col += 1
    while col:
        col, r = divmod(col - 1, 26)
        out = chr(65 + r) + out
    return out


def _esc(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _sheet(rows, widths):
    cols = "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
                   for i, w in enumerate(widths, 1))
    body = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, value in enumerate(row):
            ref = f"{chr(65 + c)}{r}"
            if isinstance(value, int):
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            elif value:
                style = ' s="1"' if r == 1 else ""
                cells.append(f'<c r="{ref}" t="inlineStr"{style}><is><t>{_esc(value)}</t></is></c>')
        body.append(f'<row r="{r}">{"".join(cells)}</row>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<worksheet xmlns="{NS["m"]}"><sheetViews><sheetView workbookViewId="0">'
            '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
            f'</sheetView></sheetViews><cols>{cols}</cols><sheetData>{"".join(body)}'
            '</sheetData></worksheet>')


HELP_LINES = [
    "使い方 / How to use",
    "",
    "1. 「チーム名」シートの B 列に、出演順にチーム名を 1 行に 1 つ書きます。",
    "   ボタンに表示される名前です。空の行は無視されます。",
    "2. 開演前の司会など、最初のチームより前の部分もチャプターにしたいときは、",
    "   その名前（例：オープニング）を先頭の行に書きます。",
    "3. 保存して、次のコマンドを実行します：",
    "   oncemore chapters <プロジェクト> --names このファイル.xlsx",
    "   （区切りの位置を確認してから --write を付けて書き込みます）",
    "",
    "1. On the sheet \"チーム名\", write the teams in column B, one a row, in the order they perform.",
    "   They are the buttons' labels. Empty rows are skipped.",
    "2. If the recording before the first team (an MC, an opening) should be a chapter too,",
    "   write its name on the first row.",
    "3. Save, then run: oncemore chapters <project> --names this-file.xlsx",
    "   (check where it cuts, then run it again with --write).",
]


def write_template(path):
    """Write the workbook people fill in: a sheet "チーム名" (No. and team
    name, a row a team) and a sheet "使い方" saying what to do."""
    teams = [["No.", "チーム名"]] + [[n, ""] for n in range(1, TEMPLATE_ROWS + 1)]
    help_rows = [[line] for line in HELP_LINES]
    parts = {
        "[Content_Types].xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>',
        "_rels/.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{NS["rel"]}">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>',
        "xl/workbook.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<workbook xmlns="{NS["m"]}" xmlns:r="{NS["r"]}"><sheets>'
            '<sheet name="チーム名" sheetId="1" r:id="rId1"/>'
            '<sheet name="使い方" sheetId="2" r:id="rId2"/>'
            '</sheets></workbook>',
        "xl/_rels/workbook.xml.rels":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{NS["rel"]}">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            '</Relationships>',
        # (style 1: the heading row in bold)
        "xl/styles.xml":
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<styleSheet xmlns="{NS["m"]}">'
            '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
            '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill>'
            '<fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
            '</styleSheet>',
        "xl/worksheets/sheet1.xml": _sheet(teams, [6, 40]),
        "xl/worksheets/sheet2.xml": _sheet(help_rows, [100]),
    }
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    # (a fixed date in each entry: the same bytes every time, so the copy in
    # examples/recital can be checked against this)
    book = io.BytesIO()
    with zipfile.ZipFile(book, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, text.encode("utf-8"))
    if os.path.exists(path):
        with open(path, "rb") as f:
            if f.read() != book.getvalue():     # (a list filled in, or another file: §517)
                raise OncemoreError(f"{path} is there already, and is not an empty list of names",
                                    hint="Give the new list another name, then try again.",
                                    code="file_there", params={"path": path})
    with open(path, "wb") as f:
        f.write(book.getvalue())
    return path
