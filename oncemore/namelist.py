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
import zipfile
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
    if ext == ".xlsx":
        rows = _xlsx_rows(path)
    elif ext in (".csv", ".txt"):
        rows = _csv_rows(path)
    else:
        raise OncemoreError(f"{path}: a name list is an .xlsx or .csv file",
                            hint="In Excel, File > Save As > Excel Workbook (.xlsx) or CSV.")
    names = _names(rows)
    if not names:
        raise OncemoreError(f"{path}: no names found",
                            hint="Write one name a row under a heading \"チーム名\".")
    return names


def _names(rows):
    # (a cell on one line: a line break in it, Alt+Enter in Excel, is a space)
    rows = [[" ".join(str(c).split()) for c in r] for r in rows]
    # a heading near the top, in the order of HEADINGS: チーム名 before 曲名
    # when the sheet has both
    for heading in HEADINGS:
        for i, row in enumerate(rows[:5]):
            for j, cell in enumerate(row):
                if cell.lower() == heading:
                    return [r[j] for r in rows[i + 1:] if j < len(r) and r[j]]
    return [r[0] for r in rows if r and r[0]]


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
    # tab-separated (a .txt from Excel) when the first line has tabs and no commas
    first = text.lstrip("\ufeff").splitlines()[0] if text.strip() else ""
    delimiter = "\t" if "\t" in first and "," not in first else ","
    try:
        # (newline="": line ends of any kind, a classic Mac's CR included)
        return list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except csv.Error as e:
        raise OncemoreError(f"{path}: cannot read it as CSV ({e})")


def _col(ref):
    """0-based column of a cell reference such as "B12"."""
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _text(el):
    """The text of a string item (<si> or <is>): its <t>, or the <t> of each
    run <r>. Not the readings (<rPh>) Excel keeps with Japanese typed through
    an input method, which are <t> too: "桜組" is not "桜組サクラグミ"."""
    m = f"{{{NS['m']}}}"
    return "".join(t.text or "" for t in el.findall(f"{m}t") + el.findall(f"{m}r/{m}t"))


def _xlsx_rows(path):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise OncemoreError(f"{path}: not an Excel workbook (.xlsx)")
    with z:
        names = set(z.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            root = ElementTree.fromstring(z.read("xl/sharedStrings.xml"))
            shared = [_text(si) for si in root.findall("m:si", NS)]
        # the first sheet, through the workbook's relationships
        wb = ElementTree.fromstring(z.read("xl/workbook.xml"))
        # the first sheet shown (a hidden one holds workings, not the list)
        sheet = next((x for x in wb.findall("m:sheets/m:sheet", NS)
                      if x.get("state") not in ("hidden", "veryHidden")), None)
        if sheet is None:
            raise OncemoreError(f"{path}: the workbook has no sheet")
        rid = sheet.get(f"{{{NS['r']}}}id")
        rels = ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        target = next(r.get("Target") for r in rels.findall("rel:Relationship", NS)
                      if r.get("Id") == rid)
        target = target.lstrip("/")
        part = target if target.startswith("xl/") else "xl/" + target
        root = ElementTree.fromstring(z.read(part))
    rows = []
    for row in root.iter(f"{{{NS['m']}}}row"):
        cells = {}
        for k, c in enumerate(row.findall("m:c", NS)):
            kind, v = c.get("t"), c.find("m:v", NS)
            if kind == "s" and v is not None:
                value = shared[int(v.text)]
            elif kind == "inlineStr":
                value = _text(c.find("m:is", NS)) if c.find("m:is", NS) is not None else ""
            elif v is not None:
                value = v.text or ""
                if re.fullmatch(r"-?\d+\.0", value):
                    value = value[:-2]
            else:
                value = ""
            # (a cell may leave out its reference: then it is the next column)
            ref = c.get("r")
            cells[_col(ref) if ref else (max(cells) + 1 if cells else k)] = value
        if cells:
            rows.append([cells.get(k, "") for k in range(max(cells) + 1)])
    return rows


# -- the template --------------------------------------------------------------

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
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, text.encode("utf-8"))
    return path
