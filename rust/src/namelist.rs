//! oncemore.namelist: a list of names, one a row, from an Excel workbook
//! (.xlsx) or a CSV file, and the workbook template people fill in
//! (DECISIONS §144, §155). The workbook is read through zip.rs and xml.rs,
//! a CSV as Python's csv module reads it, a heading through NFKC
//! (codecs.rs); the template is written byte for byte as Python's zipfile
//! writes it.

use crate::codecs;
use crate::errors::{raise, value_error, PyErr, Result};
use crate::regex::Regex;
use crate::unicode;
use crate::xml::{self, Element};
use crate::zip::{self, Archive};

pub const HEADINGS: [&str; 13] = [
    "チーム名",
    "チーム",
    "団体名",
    "グループ名",
    "出演者",
    "出演者名",
    "演目",
    "演目名",
    "曲名",
    "名前",
    "name",
    "team",
    "title",
];
const M: &str = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
const R: &str = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const REL: &str = "http://schemas.openxmlformats.org/package/2006/relationships";
pub const TEMPLATE_ROWS: i64 = 40;

/// OncemoreError(message, hint=...)
fn oncemore<T>(message: String, hint: Option<&str>) -> Result<T> {
    Err(PyErr {
        kind: "OncemoreError".into(),
        message: encode_hint(&message, hint),
    })
}

/// (the hint travels in the message after a NUL; the driver splits it off)
fn encode_hint(message: &str, hint: Option<&str>) -> String {
    match hint {
        Some(h) => format!("{message}\0{h}"),
        None => message.to_string(),
    }
}

/// A cell: its text, or a date Excel shows (its serial number and where).
#[derive(Clone, Debug)]
pub enum Cell {
    Str(String),
    Date(String, String),
}

impl Cell {
    fn text(&self) -> &str {
        match self {
            Cell::Str(s) | Cell::Date(s, _) => s,
        }
    }
}

/// read(path, shown)
pub fn read(path: &str, shown: Option<&str>) -> Result<Vec<String>> {
    match read_(path) {
        Err(mut e) if e.kind == "OncemoreError" => {
            if let Some(s) = shown.filter(|s| !s.is_empty()) {
                let (m, h) = match e.message.split_once('\0') {
                    Some((m, h)) => (m.to_string(), Some(h.to_string())),
                    None => (e.message.clone(), None),
                };
                e.message = encode_hint(&m.replace(path, s), h.as_deref());
            }
            Err(e)
        }
        r => r,
    }
}

fn split_ws(s: &str) -> Vec<&str> {
    s.split(unicode::space).filter(|x| !x.is_empty()).collect()
}

fn joined(s: &str) -> String {
    split_ws(s).join(" ")
}

fn lower(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        unicode::push_lower(c, &mut out);
    }
    out
}

fn read_(path: &str) -> Result<Vec<String>> {
    if !std::fs::metadata(path).is_ok_and(|m| m.is_file()) {
        return oncemore(format!("{path}: file not found"), None);
    }
    let ext = lower(&crate::pypath::splitext(path).1);
    let rows = if ext == ".xlsx" || ext == ".xlsm" {
        match xlsx_rows(path) {
            Ok(r) => r,
            // (a part whose data is damaged, by its CRC or its deflate, too:
            // BadZipFile and zlib.error, which zip.rs raises as "error"; §405)
            Err(e)
                if matches!(
                    e.kind.as_str(),
                    "KeyError"
                        | "StopIteration"
                        | "IndexError"
                        | "ValueError"
                        | "ParseError"
                        | "UnicodeDecodeError"
                        | "BadZipFile"
                        | "error"
                ) =>
            {
                return oncemore(
                    format!("{path}: cannot read it as an Excel workbook"),
                    Some("Open it in Excel and save it again as an Excel Workbook (.xlsx), or as CSV."),
                )
            }
            Err(e) => return Err(e),
        }
    } else if ext == ".csv" || ext == ".txt" {
        csv_rows(path)?
    } else {
        return oncemore(
            format!("{path}: a name list is an .xlsx or .csv file"),
            Some("In Excel, File > Save As > Excel Workbook (.xlsx) or CSV; in Numbers or Google Sheets, export it as Excel or CSV."),
        );
    };
    let names = names(&rows)?;
    if names.is_empty() {
        return oncemore(
            format!("{path}: no names found"),
            Some("Write one name a row under a heading \"チーム名\"."),
        );
    }
    Ok(names)
}

/// _names(rows)
pub fn names(rows: &[Vec<Cell>]) -> Result<Vec<String>> {
    let picked = picked(rows);
    let dates: Vec<&str> = picked
        .iter()
        .filter_map(|c| match c {
            Cell::Date(_, r) => Some(r.as_str()),
            _ => None,
        })
        .collect();
    if !dates.is_empty() {
        return oncemore(
            format!("{}: a date or a time in Excel, not the name typed", dates[..dates.len().min(5)].join(", ")),
            Some("Excel turns 3-1 or 10:30 into a date or a time. Format the column as Text (文字列) and type those names again."),
        );
    }
    Ok(picked.iter().map(|c| joined(c.text())).collect())
}

/// _heading(cell)
pub fn heading(cell: &str) -> String {
    let h = lower(&codecs::nfkc(&joined(cell)));
    let chars: Vec<char> = h.chars().collect();
    // re.sub(r"\s*(\(.*\)|:)$", "", h): from the first place the rest is
    // spaces then ":" or "(...)" to the end (h has no line ends)
    let mut cut = chars.len();
    for i in 0..chars.len() {
        let mut j = i;
        while j < chars.len() && unicode::space(chars[j]) {
            j += 1;
        }
        let rest = &chars[j..];
        if rest == [':'] || (rest.len() >= 2 && rest[0] == '(' && rest[rest.len() - 1] == ')') {
            cut = i;
            break;
        }
    }
    let s: String = chars[..cut].iter().collect();
    unicode::strip(&s).to_string()
}

fn exact(cell: &str) -> String {
    lower(&codecs::nfkc(&joined(cell)))
}

fn blank(c: &Cell) -> bool {
    split_ws(c.text()).is_empty()
}

/// _picked(rows)
pub fn picked(rows: &[Vec<Cell>]) -> Vec<Cell> {
    for h in HEADINGS {
        for (i, row) in rows.iter().take(5).enumerate() {
            for (j, cell) in row.iter().enumerate() {
                let above = rows[..i].iter().any(|r| j < r.len() && !blank(&r[j]));
                let v = if above {
                    exact(cell.text())
                } else {
                    heading(cell.text())
                };
                if v == h {
                    return rows[i + 1..]
                        .iter()
                        .filter(|r| j < r.len() && !blank(&r[j]))
                        .map(|r| r[j].clone())
                        .collect();
                }
            }
        }
    }
    rows.iter()
        .filter(|r| !r.is_empty() && !blank(&r[0]))
        .map(|r| r[0].clone())
        .collect()
}

/// str.splitlines()
fn splitlines(s: &str) -> Vec<String> {
    let mut out = vec![];
    let mut cur = String::new();
    let chars: Vec<char> = s.chars().collect();
    let mut i = 0;
    while i < chars.len() {
        let c = chars[i];
        if matches!(
            c,
            '\n' | '\r' | '\x0b' | '\x0c' | '\x1c' | '\x1d' | '\x1e' | '\u{85}' | '\u{2028}' | '\u{2029}'
        ) {
            out.push(std::mem::take(&mut cur));
            if c == '\r' && chars.get(i + 1) == Some(&'\n') {
                i += 1;
            }
        } else {
            cur.push(c);
        }
        i += 1;
    }
    if !cur.is_empty() {
        out.push(cur);
    }
    out
}

fn csv_rows(path: &str) -> Result<Vec<Vec<Cell>>> {
    let raw = std::fs::read(path).or_else(|e| raise("OSError", e.to_string()))?;
    let text = if raw.starts_with(b"\xff\xfe") || raw.starts_with(b"\xfe\xff") {
        codecs::utf16_any(&raw)
    } else {
        codecs::utf8_sig(&raw).or_else(|| codecs::cp932(&raw))
    };
    let Some(text) = text else {
        return oncemore(format!("{path}: not UTF-8 or Shift_JIS text"), None);
    };
    // (byte order marks at the start are no text; §405)
    let text = text.trim_start_matches('\u{feff}');
    let first = if unicode::strip(text).is_empty() {
        String::new()
    } else {
        match splitlines(text).into_iter().next() {
            Some(l) => l,
            None => return raise("IndexError", "list index out of range"),
        }
    };
    let delim = if first.contains('\t') && !first.contains(',') {
        '\t'
    } else {
        ','
    };
    match csv(text, delim) {
        Ok(rows) => Ok(rows
            .into_iter()
            .map(|r| r.into_iter().map(Cell::Str).collect())
            .collect()),
        Err(e) => oncemore(format!("{path}: cannot read it as CSV ({e})"), None),
    }
}

/// io.StringIO(text, newline="")'s lines: each with its line end.
fn lines(text: &str) -> Vec<Vec<char>> {
    let chars: Vec<char> = text.chars().collect();
    let mut out = vec![];
    let mut cur = vec![];
    let mut i = 0;
    while i < chars.len() {
        let c = chars[i];
        cur.push(c);
        if c == '\n' || c == '\r' {
            if c == '\r' && chars.get(i + 1) == Some(&'\n') {
                cur.push('\n');
                i += 1;
            }
            out.push(std::mem::take(&mut cur));
        }
        i += 1;
    }
    if !cur.is_empty() {
        out.push(cur);
    }
    out
}

/// csv.reader(io.StringIO(text, newline=""), delimiter=d) as a list: the
/// rows, or csv.Error's message.
pub fn csv(text: &str, delim: char) -> std::result::Result<Vec<Vec<String>>, String> {
    let mut rows = vec![];
    csv_lines(text, delim, &mut rows)?;
    Ok(rows.into_iter().map(|(r, _)| r).collect())
}

/// csv.reader's rows as it yields them, each with its line_num (the lines
/// read so far); Err: the csv.Error it raises after those rows (batch.py,
/// step 7b).
pub fn csv_lines(text: &str, delim: char, rows: &mut Vec<(Vec<String>, usize)>) -> std::result::Result<(), String> {
    #[derive(PartialEq, Clone, Copy)]
    enum S {
        StartRecord,
        StartField,
        InField,
        InQuoted,
        QuoteInQuoted,
        EatCrnl,
    }
    const LIMIT: usize = 131_072;
    let all = lines(text);
    let mut li = 0;
    loop {
        let mut fields: Vec<String> = vec![];
        let mut field = String::new();
        let mut flen = 0usize;
        let mut state = S::StartRecord;
        let mut got_line = false;
        loop {
            if li >= all.len() {
                break;
            }
            got_line = true;
            let line = &all[li];
            li += 1;
            // each character, then the end of the line (None)
            for c in line.iter().map(|&c| Some(c)).chain(std::iter::once(None)) {
                let nl = matches!(c, Some('\n') | Some('\r'));
                let add =
                    |field: &mut String, flen: &mut usize, ch: char| -> std::result::Result<(), String> {
                        if *flen >= LIMIT {
                            return Err(format!("field larger than field limit ({LIMIT})"));
                        }
                        field.push(ch);
                        *flen += 1;
                        Ok(())
                    };
                let save = |fields: &mut Vec<String>, field: &mut String, flen: &mut usize| {
                    fields.push(std::mem::take(field));
                    *flen = 0;
                };
                if state == S::StartRecord {
                    if c.is_none() {
                        continue;
                    }
                    if nl {
                        state = S::EatCrnl;
                        continue;
                    }
                    state = S::StartField;
                }
                match state {
                    S::StartField => {
                        if nl || c.is_none() {
                            save(&mut fields, &mut field, &mut flen);
                            state = if c.is_none() { S::StartRecord } else { S::EatCrnl };
                        } else if c == Some('"') {
                            state = S::InQuoted;
                        } else if c == Some(delim) {
                            save(&mut fields, &mut field, &mut flen);
                        } else {
                            add(&mut field, &mut flen, c.unwrap())?;
                            state = S::InField;
                        }
                    }
                    S::InField => {
                        if nl || c.is_none() {
                            save(&mut fields, &mut field, &mut flen);
                            state = if c.is_none() { S::StartRecord } else { S::EatCrnl };
                        } else if c == Some(delim) {
                            save(&mut fields, &mut field, &mut flen);
                            state = S::StartField;
                        } else {
                            add(&mut field, &mut flen, c.unwrap())?;
                        }
                    }
                    S::InQuoted => {
                        if c.is_none() {
                        } else if c == Some('"') {
                            state = S::QuoteInQuoted;
                        } else {
                            add(&mut field, &mut flen, c.unwrap())?;
                        }
                    }
                    S::QuoteInQuoted => {
                        if c == Some('"') {
                            add(&mut field, &mut flen, '"')?;
                            state = S::InQuoted;
                        } else if c == Some(delim) {
                            save(&mut fields, &mut field, &mut flen);
                            state = S::StartField;
                        } else if nl || c.is_none() {
                            save(&mut fields, &mut field, &mut flen);
                            state = if c.is_none() { S::StartRecord } else { S::EatCrnl };
                        } else {
                            add(&mut field, &mut flen, c.unwrap())?;
                            state = S::InField;
                        }
                    }
                    S::EatCrnl => {
                        if nl {
                        } else if c.is_none() {
                            state = S::StartRecord;
                        } else {
                            return Err("new-line character seen in unquoted field - do you need to open the file with newline=''?".into());
                        }
                    }
                    S::StartRecord => {}
                }
            }
            if state == S::StartRecord {
                break;
            }
        }
        if !got_line {
            break;
        }
        if state != S::StartRecord {
            // the input ended inside a record
            if flen != 0 || state == S::InQuoted {
                fields.push(field);
            }
            if fields.is_empty() {
                break;
            }
            rows.push((fields, li));
            break;
        }
        rows.push((fields, li));
    }
    Ok(())
}

// -- the workbook ------------------------------------------------------------------------

fn m(local: &str) -> String {
    format!("{{{M}}}{local}")
}

/// re.sub(r"_x([0-9A-Fa-f]{4})_", chr(...), text)
fn unescape(text: &str) -> Result<String> {
    let c: Vec<char> = text.chars().collect();
    let mut out = String::new();
    let mut i = 0;
    while i < c.len() {
        if c[i] == '_'
            && i + 6 < c.len()
            && c[i + 1] == 'x'
            && c[i + 2..i + 6].iter().all(|x| x.is_ascii_hexdigit())
            && c[i + 6] == '_'
        {
            let v = u32::from_str_radix(&c[i + 2..i + 6].iter().collect::<String>(), 16).unwrap();
            match char::from_u32(v) {
                Some(ch) => out.push(ch),
                None => return value_error(format!("a cell has a damaged character (_x{v:04X}_)")),
            }
            i += 7;
            continue;
        }
        out.push(c[i]);
        i += 1;
    }
    Ok(out)
}

/// _text(el)
fn text(el: &Element) -> Result<String> {
    let (t, r) = (m("t"), m("r"));
    let mut s = String::new();
    for x in el.findall(&[&t]).into_iter().chain(el.findall(&[&r, &t])) {
        s.push_str(x.text.as_deref().unwrap_or(""));
    }
    unescape(&s)
}

fn parse(data: &[u8]) -> Result<Element> {
    match xml::from_bytes(data) {
        Ok(Ok(e)) => Ok(e),
        Ok(Err(m)) => raise("ParseError", m),
        // (a DOCTYPE, which Excel never writes, or broken UTF-16: no workbook; DECISIONS §537)
        Err(e) if e.kind == "NotPorted" => raise("ParseError", e.message),
        Err(e) => Err(e),
    }
}

/// int(s) as Python reads a str
fn int_of(s: &str) -> Result<i64> {
    match crate::py::int_of(s)? {
        crate::json::Json::Int(i) => Ok(i),
        _ => value_error(format!("a number is too large: {}...", s.chars().take(20).collect::<String>())),
    }
}

/// _sheet_of(wb)
fn sheet_of(wb: &Element) -> Result<Option<&Element>> {
    let (sheets_t, sheet_t) = (m("sheets"), m("sheet"));
    let sheets = wb.findall(&[&sheets_t, &sheet_t]);
    let shown: Vec<&Element> = sheets
        .iter()
        .copied()
        .filter(|x| !matches!(x.get("state"), Some("hidden") | Some("veryHidden")))
        .collect();
    let view = wb.find(&[&m("bookViews"), &m("workbookView")]);
    let active = match view {
        None => None,
        Some(v) => {
            let tab = v.get("activeTab").filter(|s| !s.is_empty()).unwrap_or("0");
            match crate::py::int_of(tab) {
                Ok(t) if t.to_str().starts_with('-') => {
                    // (a tab is counted from 0: -1 took the last sheet; §405)
                    return value_error(format!("the active tab is {}", t.to_str()));
                }
                Ok(crate::json::Json::Int(k)) if (k as usize) < sheets.len() => Some(sheets[k as usize]),
                Ok(_) => None,
                Err(e) if e.kind == "ValueError" => None,
                Err(e) => return Err(e),
            }
        }
    };
    Ok(match active {
        Some(a) if shown.iter().any(|s| std::ptr::eq(*s, a)) => Some(a),
        _ => shown.first().copied(),
    })
}

/// sheet_name(path)
pub fn sheet_name(path: &str) -> Result<Option<String>> {
    let Ok(data) = std::fs::read(path) else {
        return Ok(None);
    };
    let z = match Archive::open(data) {
        Ok(z) => z,
        Err(e) if e.kind == "BadZipFile" => return Ok(None),
        Err(e) => return Err(e),
    };
    let wb = match z.read("xl/workbook.xml") {
        Ok(b) => b,
        Err(e) if matches!(e.kind.as_str(), "KeyError" | "ValueError" | "BadZipFile" | "OSError" | "error") => {
            return Ok(None)
        }
        Err(e) => return Err(e),
    };
    let wb = match parse(&wb) {
        Ok(w) => w,
        Err(e) if e.kind == "ParseError" => return Ok(None),
        Err(e) => return Err(e),
    };
    match sheet_of(&wb) {
        Ok(s) => Ok(s.and_then(|s| s.get("name")).map(str::to_string)),
        Err(e) if e.kind == "ValueError" => Ok(None),
        Err(e) => Err(e),
    }
}

const DATE_IDS: [i64; 31] = [
    14, 15, 16, 17, 18, 19, 20, 21, 22, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 45, 46, 47, 50, 51, 52, 53,
    54, 55, 56, 57, 58,
];

/// re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code)
fn strip_quoted(code: &str) -> String {
    let c: Vec<char> = code.chars().collect();
    let mut out = String::new();
    let mut i = 0;
    while i < c.len() {
        let close = |open: char, close: char| -> Option<usize> {
            if c[i] != open {
                return None;
            }
            (i + 1..c.len()).find(|&k| c[k] == close)
        };
        if let Some(k) = close('"', '"').or_else(|| close('[', ']')) {
            i = k + 1;
            continue;
        }
        if c[i] == '\\' && i + 1 < c.len() && c[i + 1] != '\n' {
            i += 2;
            continue;
        }
        out.push(c[i]);
        i += 1;
    }
    out
}

/// _date_styles(xml)
fn date_styles(data: &[u8]) -> Result<Vec<usize>> {
    let root = parse(data)?;
    let mut custom: Vec<(i64, bool)> = vec![];
    for f in root.findall(&[&m("numFmts"), &m("numFmt")]) {
        let code = strip_quoted(f.get("formatCode").unwrap_or(""));
        let id = int_of(f.get("numFmtId").unwrap_or(""))?;
        let dated = code.chars().any(|c| "ymdhsYMDHS".contains(c));
        match custom.iter_mut().find(|(k, _)| *k == id) {
            Some(e) => e.1 = dated,
            None => custom.push((id, dated)),
        }
    }
    let mut out = vec![];
    for (i, xf) in root.findall(&[&m("cellXfs"), &m("xf")]).into_iter().enumerate() {
        let n = int_of(xf.get("numFmtId").filter(|s| !s.is_empty()).unwrap_or("0"))?;
        let dated = custom
            .iter()
            .find(|(k, _)| *k == n)
            .map_or(DATE_IDS.contains(&n), |e| e.1);
        if dated {
            out.push(i);
        }
    }
    Ok(out)
}

/// _col(ref)
fn col(r: &str) -> Result<i64> {
    let letters: String = r.chars().take_while(|c| c.is_ascii_uppercase()).collect();
    if letters.is_empty() {
        // (a reference without its letters, "1A": a broken workbook; §405)
        return value_error(format!("cell reference {} has no column", crate::py::repr_str(r)));
    }
    if letters.len() > 6 {
        return value_error(format!("cell {r} is past the last column of a workbook (XFD)"));
    }
    let mut n = 0i64;
    for c in letters.chars() {
        n = n * 26 + (c as i64 - 64);
    }
    Ok(n - 1)
}

/// _letters(col)
pub fn letters(col: i64) -> String {
    let mut out = String::new();
    let mut col = col + 1;
    while col > 0 {
        let r = (col - 1) % 26;
        col = (col - 1) / 26;
        out.insert(0, (65 + r as u8) as char);
    }
    out
}

fn xlsx_rows(path: &str) -> Result<Vec<Vec<Cell>>> {
    let data = std::fs::read(path).or_else(|e| raise("OSError", e.to_string()))?;
    let z = match Archive::open(data) {
        Ok(z) => z,
        Err(e) if e.kind == "BadZipFile" => {
            return oncemore(format!("{path}: not an Excel workbook (.xlsx)"), None)
        }
        Err(e) => return Err(e),
    };
    let names = z.names();
    let mut shared = vec![];
    if names.contains(&"xl/sharedStrings.xml") {
        let root = parse(&z.read("xl/sharedStrings.xml")?)?;
        for si in root.findall(&[&m("si")]) {
            shared.push(text(si)?);
        }
    }
    let wb = parse(&z.read("xl/workbook.xml")?)?;
    let Some(sheet) = sheet_of(&wb)? else {
        return oncemore(format!("{path}: the workbook has no sheet"), None);
    };
    let rid = sheet.get(&format!("{{{R}}}id"));
    let rels = parse(&z.read("xl/_rels/workbook.xml.rels")?)?;
    let rel_t = format!("{{{REL}}}Relationship");
    let Some(rel) = rels.findall(&[&rel_t]).into_iter().find(|r| r.get("Id") == rid) else {
        return raise("StopIteration", "");
    };
    let Some(target) = rel.get("Target").filter(|t| !t.is_empty()) else {
        return raise(
            "KeyError",
            format!("'relationship {} has no target'", rid.unwrap_or("None")),
        );
    };
    let target = target.trim_start_matches('/');
    let part = if target.starts_with("xl/") {
        target.to_string()
    } else {
        format!("xl/{target}")
    };
    let root = parse(&z.read(&part)?)?;
    let dated = if names.contains(&"xl/styles.xml") {
        date_styles(&z.read("xl/styles.xml")?)?
    } else {
        vec![]
    };
    let row_t = m("row");
    let int_re = Regex::new(r"-?\d+\.0").unwrap();
    let mut rows = vec![];
    for (n, row) in root.iter().into_iter().filter(|e| e.tag == row_t).enumerate() {
        let line = row
            .get("r")
            .filter(|s| !s.is_empty())
            .map_or_else(|| (n + 1).to_string(), str::to_string);
        if matches!(row.get("hidden"), Some("1") | Some("true")) {
            continue;
        }
        let mut cells: Vec<(i64, Cell)> = vec![];
        for (k, c) in row.findall(&[&m("c")]).into_iter().enumerate() {
            let kind = c.get("t");
            let v = c.find(&[&m("v")]);
            let mut value = if kind == Some("s") && v.is_some() {
                // (an empty <v/>, or an index out of the table, negative
                // included, is a broken workbook; §405)
                let t = v.unwrap().text.clone().unwrap_or_default();
                let n = shared.len() as i64;
                match crate::py::int_of(&t)? {
                    crate::json::Json::Int(i) if (0..n).contains(&i) => Cell::Str(shared[i as usize].clone()),
                    i => return raise("IndexError", format!("shared string {} of {n}", i.to_str())),
                }
            } else if kind == Some("inlineStr") {
                match c.find(&[&m("is")]) {
                    Some(is) => Cell::Str(text(is)?),
                    None => Cell::Str(String::new()),
                }
            } else if let Some(v) = v {
                let mut s = v.text.clone().unwrap_or_default();
                if int_re.fullmatch(&s) {
                    s.truncate(s.len() - 2);
                }
                let mut cell = Cell::Str(s.clone());
                if matches!(kind, None | Some("n")) {
                    if let Some(st) = c.get("s").filter(|x| !x.is_empty()) {
                        let i = int_of(st)?;
                        if i >= 0 && dated.contains(&(i as usize)) {
                            cell = Cell::Date(s, String::new());
                        }
                    }
                }
                cell
            } else {
                Cell::Str(String::new())
            };
            let r = c.get("r").filter(|s| !s.is_empty());
            let column = match r {
                Some(r) => col(r)?,
                None => cells.iter().map(|x| x.0).max().map_or(k as i64, |m| m + 1),
            };
            if let Cell::Date(s, _) = &value {
                let at = r.map_or_else(|| letters(column) + &line, str::to_string);
                value = Cell::Date(s.clone(), at);
            }
            match cells.iter_mut().find(|x| x.0 == column) {
                Some(e) => e.1 = value,
                None => cells.push((column, value)),
            }
        }
        if let Some(max) = cells.iter().map(|x| x.0).max() {
            if max >= 16_384 {
                return value_error("a cell is past the last column of a workbook (XFD)");
            }
            rows.push(
                (0..=max)
                    .map(|k| {
                        cells
                            .iter()
                            .find(|x| x.0 == k)
                            .map_or(Cell::Str(String::new()), |x| x.1.clone())
                    })
                    .collect(),
            );
        }
    }
    Ok(rows)
}

// -- the template ------------------------------------------------------------------------

fn esc(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
}

enum V<'a> {
    Int(i64),
    Str(&'a str),
}

fn sheet(rows: &[Vec<V>], widths: &[i64]) -> String {
    let cols: String = widths
        .iter()
        .enumerate()
        .map(|(i, w)| {
            format!(
                "<col min=\"{0}\" max=\"{0}\" width=\"{w}\" customWidth=\"1\"/>",
                i + 1
            )
        })
        .collect();
    let mut body = String::new();
    for (r, row) in rows.iter().enumerate() {
        let r = r + 1;
        let mut cells = String::new();
        for (c, value) in row.iter().enumerate() {
            let rf = format!("{}{r}", (65 + c as u8) as char);
            match value {
                V::Int(v) => cells.push_str(&format!("<c r=\"{rf}\"><v>{v}</v></c>")),
                V::Str(s) if !s.is_empty() => {
                    let style = if r == 1 { " s=\"1\"" } else { "" };
                    cells.push_str(&format!(
                        "<c r=\"{rf}\" t=\"inlineStr\"{style}><is><t>{}</t></is></c>",
                        esc(s)
                    ));
                }
                _ => {}
            }
        }
        body.push_str(&format!("<row r=\"{r}\">{cells}</row>"));
    }
    format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?><worksheet xmlns=\"{M}\"><sheetViews><sheetView workbookViewId=\"0\"><pane ySplit=\"1\" topLeftCell=\"A2\" activePane=\"bottomLeft\" state=\"frozen\"/></sheetView></sheetViews><cols>{cols}</cols><sheetData>{body}</sheetData></worksheet>"
    )
}

pub const HELP_LINES: [&str; 16] = [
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
];

/// The bytes write_template writes.
pub fn template() -> Vec<u8> {
    let mut teams = vec![vec![V::Str("No."), V::Str("チーム名")]];
    for n in 1..=TEMPLATE_ROWS {
        teams.push(vec![V::Int(n), V::Str("")]);
    }
    let help: Vec<Vec<V>> = HELP_LINES.iter().map(|l| vec![V::Str(l)]).collect();
    let parts: Vec<(&str, String)> = vec![
        ("[Content_Types].xml", concat!(
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
            "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\">",
            "<Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/>",
            "<Default Extension=\"xml\" ContentType=\"application/xml\"/>",
            "<Override PartName=\"/xl/workbook.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml\"/>",
            "<Override PartName=\"/xl/styles.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml\"/>",
            "<Override PartName=\"/xl/worksheets/sheet1.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/>",
            "<Override PartName=\"/xl/worksheets/sheet2.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml\"/>",
            "</Types>").to_string()),
        ("_rels/.rels", format!(concat!(
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
            "<Relationships xmlns=\"{}\">",
            "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"xl/workbook.xml\"/>",
            "</Relationships>"), REL)),
        ("xl/workbook.xml", format!(concat!(
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
            "<workbook xmlns=\"{}\" xmlns:r=\"{}\"><sheets>",
            "<sheet name=\"チーム名\" sheetId=\"1\" r:id=\"rId1\"/>",
            "<sheet name=\"使い方\" sheetId=\"2\" r:id=\"rId2\"/>",
            "</sheets></workbook>"), M, R)),
        ("xl/_rels/workbook.xml.rels", format!(concat!(
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
            "<Relationships xmlns=\"{}\">",
            "<Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"worksheets/sheet1.xml\"/>",
            "<Relationship Id=\"rId2\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet\" Target=\"worksheets/sheet2.xml\"/>",
            "<Relationship Id=\"rId3\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles\" Target=\"styles.xml\"/>",
            "</Relationships>"), REL)),
        ("xl/styles.xml", format!(concat!(
            "<?xml version=\"1.0\" encoding=\"UTF-8\" standalone=\"yes\"?>",
            "<styleSheet xmlns=\"{}\">",
            "<fonts count=\"2\"><font><sz val=\"11\"/><name val=\"Calibri\"/></font>",
            "<font><b/><sz val=\"11\"/><name val=\"Calibri\"/></font></fonts>",
            "<fills count=\"2\"><fill><patternFill patternType=\"none\"/></fill>",
            "<fill><patternFill patternType=\"gray125\"/></fill></fills>",
            "<borders count=\"1\"><border><left/><right/><top/><bottom/><diagonal/></border></borders>",
            "<cellStyleXfs count=\"1\"><xf numFmtId=\"0\" fontId=\"0\" fillId=\"0\" borderId=\"0\"/></cellStyleXfs>",
            "<cellXfs count=\"2\"><xf numFmtId=\"0\" fontId=\"0\" fillId=\"0\" borderId=\"0\" xfId=\"0\"/>",
            "<xf numFmtId=\"0\" fontId=\"1\" fillId=\"0\" borderId=\"0\" xfId=\"0\" applyFont=\"1\"/></cellXfs>",
            "</styleSheet>"), M)),
        ("xl/worksheets/sheet1.xml", sheet(&teams, &[6, 40])),
        ("xl/worksheets/sheet2.xml", sheet(&help, &[100])),
    ];
    let parts: Vec<(&str, Vec<u8>)> = parts.into_iter().map(|(n, t)| (n, t.into_bytes())).collect();
    zip::write(&parts, [2026, 1, 1, 0, 0, 0], 0o644)
}

/// write_template(path)
pub fn write_template(path: &str) -> Result<String> {
    let abs = crate::pypath::abspath(path);
    let dir = crate::pypath::dirname(&abs);
    // (the OSError as Python words it: its class, errno and file; §417)
    crate::pyos::makedirs(&dir, true)?;
    let book = template();
    if crate::pyos::exists(path) && std::fs::read(path).map_err(|e| crate::pypath::os_error(&e, path))? != book {
        // (a list filled in, or another file: §517)
        return crate::errors::oncemore(
            "OncemoreError",
            format!("{path} is there already, and is not an empty list of names"),
            vec![
                ("hint", crate::json::Json::str("Give the new list another name, then try again.")),
                ("code", crate::json::Json::str("file_there")),
                ("params", crate::json::Json::Obj(vec![("path".into(), crate::json::Json::str(path))])),
            ],
        );
    }
    crate::pyos::write(path, &book)?;
    Ok(path.to_string())
}
