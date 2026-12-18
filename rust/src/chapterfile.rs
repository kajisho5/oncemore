//! oncemore.chapterfile: chapter lists as files (DECISIONS §249). Ported:
//! the text's form found, the text and OGM forms read, a chapter time kept
//! on its frame, the three forms written, a title's chapter entries, and a
//! file's bytes as UTF-8 or UTF-16 text. Not ported (refused with
//! NotPorted): reading Matroska chapter XML (it goes through Python's XML
//! parser and its messages) and Shift_JIS bytes.

use crate::errors::{raise, Result};
use crate::json::Json;
use crate::project::{frame_at, parse_time};
use crate::py::repr_str;
use crate::unicode;

pub const FORMATS: [&str; 3] = ["text", "ogm", "xml"];

/// decode(raw).
pub fn decode(raw: &[u8]) -> Result<String> {
    if raw.starts_with(b"\xff\xfe") || raw.starts_with(b"\xfe\xff") {
        let le = raw[0] == 0xff;
        // (a lone surrogate, an odd byte at the end: broken UTF-16; §405)
        let broken = || {
            raise(
                "OncemoreError",
                "the chapter file is not UTF-8, UTF-16 or Shift_JIS text",
            )
        };
        if raw.len() % 2 != 0 {
            return broken();
        }
        let units: Vec<u16> = raw[2..]
            .chunks(2)
            .map(|c| {
                if le {
                    u16::from_le_bytes([c[0], c[1]])
                } else {
                    u16::from_be_bytes([c[0], c[1]])
                }
            })
            .collect();
        return String::from_utf16(&units).or_else(|_| broken());
    }
    let body = raw.strip_prefix(b"\xef\xbb\xbf").unwrap_or(raw);
    match std::str::from_utf8(body) {
        Ok(s) => Ok(s.to_string()),
        Err(_) => raise("NotPorted", "Shift_JIS chapter files"),
    }
}

fn ci(chars: &[char], at: usize, word: &str) -> bool {
    word.chars()
        .enumerate()
        .all(|(k, w)| chars.get(at + k).is_some_and(|c| c.to_ascii_uppercase() == w))
}

fn digits(chars: &[char], mut at: usize) -> usize {
    while chars.get(at).is_some_and(|&c| unicode::decimal(c).is_some()) {
        at += 1;
    }
    at
}

/// detect(text).
pub fn detect(text: &str) -> &'static str {
    let head = text.trim_start_matches(['\u{feff}', ' ', '\t', '\r', '\n']);
    if head.starts_with('<') {
        return "xml";
    }
    // re.search(r"^\s*CHAPTER\d+\s*=", text, re.M | re.I)
    let c: Vec<char> = text.chars().collect();
    for p in 0..=c.len() {
        if p > 0 && c[p - 1] != '\n' {
            continue;
        }
        let mut i = p;
        while i < c.len() && unicode::space(c[i]) {
            i += 1;
        }
        if !ci(&c, i, "CHAPTER") {
            continue;
        }
        let j = digits(&c, i + 7);
        if j == i + 7 {
            continue;
        }
        let mut k = j;
        while k < c.len() && unicode::space(c[k]) {
            k += 1;
        }
        if c.get(k) == Some(&'=') {
            return "ogm";
        }
    }
    "text"
}

/// str.splitlines().
pub fn splitlines(text: &str) -> Vec<String> {
    let mut out = vec![];
    let mut cur = String::new();
    let mut it = text.chars().peekable();
    while let Some(c) = it.next() {
        match c {
            '\n' | '\r' | '\u{b}' | '\u{c}' | '\u{1c}' | '\u{1d}' | '\u{1e}' | '\u{85}' | '\u{2028}'
            | '\u{2029}' => {
                if c == '\r' && it.peek() == Some(&'\n') {
                    it.next();
                }
                out.push(std::mem::take(&mut cur));
            }
            _ => cur.push(c),
        }
    }
    if !cur.is_empty() {
        out.push(cur);
    }
    out
}

fn time(s: &str, place: &str) -> Result<f64> {
    let s = unicode::strip(s).replace(',', ".");
    match parse_time(&Json::str(&s)) {
        Ok(t) => Ok(t),
        Err(e) if e.kind == "ValueError" => raise(
            "OncemoreError",
            format!("{place}: {} is not a time (HH:MM:SS.mmm)", repr_str(&s)),
        ),
        Err(e) => Err(e),
    }
}

type Chapters = Vec<(f64, Option<String>)>;

fn named(s: &str) -> Option<String> {
    let s = unicode::strip(s);
    (!s.is_empty()).then(|| s.to_string())
}

fn read_text(text: &str) -> Result<Chapters> {
    let mut out = vec![];
    for (n, line) in splitlines(text).iter().enumerate() {
        let line = unicode::strip(line);
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        let first: String = line.chars().take_while(|&c| !unicode::space(c)).collect();
        let rest = line[first.len()..].trim_start_matches(unicode::space);
        out.push((time(&first, &format!("line {}", n + 1))?, named(rest)));
    }
    Ok(out)
}

fn read_ogm(text: &str) -> Result<Chapters> {
    let mut times: Vec<(u128, f64)> = vec![];
    let mut names: Vec<(u128, Option<String>)> = vec![];
    let set = |v: &mut Vec<(u128, _)>, k: u128, x| match v.iter_mut().find(|(j, _)| *j == k) {
        Some(item) => item.1 = x,
        None => v.push((k, x)),
    };
    for (n, line) in splitlines(text).iter().enumerate() {
        let line = unicode::strip(line);
        if line.is_empty() {
            continue;
        }
        let c: Vec<char> = line.chars().collect();
        let bad = || {
            raise(
                "OncemoreError",
                format!("line {}: not CHAPTERnn= or CHAPTERnnNAME=", n + 1),
            )
        };
        if !ci(&c, 0, "CHAPTER") {
            return bad();
        }
        let j = digits(&c, 7);
        if j == 7 {
            return bad();
        }
        let mut k = j;
        let name = ci(&c, k, "NAME");
        if name {
            k += 4;
        }
        while k < c.len() && unicode::space(c[k]) {
            k += 1;
        }
        if c.get(k) != Some(&'=') {
            return bad();
        }
        let value: String = c[k + 1..].iter().collect();
        let num: String = c[7..j]
            .iter()
            .map(|&d| char::from_digit(unicode::decimal(d).unwrap(), 10).unwrap())
            .collect();
        let Ok(key) = num.parse::<u128>() else {
            return raise("NotPorted", "a chapter number past 128 bits");
        };
        if name {
            set(&mut names, key, named(&value));
        } else {
            let t = time(&value, &format!("line {}", n + 1))?;
            match times.iter_mut().find(|(j, _)| *j == key) {
                Some(item) => item.1 = t,
                None => times.push((key, t)),
            }
        }
    }
    let mut missing: Vec<u128> = names
        .iter()
        .map(|(k, _)| *k)
        .filter(|k| !times.iter().any(|(j, _)| j == k))
        .collect();
    missing.sort();
    if let Some(m) = missing.first() {
        return raise(
            "OncemoreError",
            format!("CHAPTER{m:02}NAME has no CHAPTER{m:02} time"),
        );
    }
    times.sort_by_key(|(k, _)| *k);
    Ok(times
        .into_iter()
        .map(|(k, t)| {
            (
                t,
                names.iter().find(|(j, _)| *j == k).and_then(|(_, n)| n.clone()),
            )
        })
        .collect())
}

/// parse(text, fmt): the chapters in time order, and the form.
pub fn parse(text: &str, fmt: Option<&str>) -> Result<(Chapters, String)> {
    let fmt = match fmt {
        Some(f) if !f.is_empty() => f,
        _ => detect(text),
    };
    let found = match fmt {
        "text" => read_text(text)?,
        "ogm" => read_ogm(text)?,
        "xml" => return raise("NotPorted", "Matroska chapter XML"),
        _ => {
            return raise(
                "OncemoreError",
                format!("unknown chapter file form {} (text, ogm or xml)", repr_str(fmt)),
            )
        }
    };
    let mut found = found;
    found.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
    let mut out: Chapters = vec![];
    for (t, n) in found {
        if let Some(last) = out.last() {
            if (last.0 - t).abs() < 1e-9 {
                continue;
            }
        }
        out.push((t, n));
    }
    if out.is_empty() {
        return raise("OncemoreError", "the chapter file has no chapters");
    }
    if out[0].0 > 0.0 {
        out.insert(0, (0.0, None));
    }
    Ok((out, fmt.to_string()))
}

fn int_of(x: f64) -> Result<i128> {
    if !x.is_finite() {
        return raise(
            if x.is_nan() { "ValueError" } else { "OverflowError" },
            if x.is_nan() {
                "cannot convert float NaN to integer"
            } else {
                "cannot convert float infinity to integer"
            },
        );
    }
    if x.abs() >= 1e36 {
        return raise("NotPorted", "an int past 120 bits");
    }
    Ok(x as i128)
}

/// keep_frame(t, fps).
pub fn keep_frame(t: f64, fps: &[Json]) -> Result<f64> {
    if t <= 0.0 {
        return Ok(0.0);
    }
    let want = frame_at(&Json::Float(t), fps)?;
    let near = int_of((t * 1000.0).round_ties_even())?;
    for ms in [near, int_of((t * 1000.0).floor())?, int_of((t * 1000.0).ceil())?] {
        let at = frame_at(&Json::Float(ms as f64 / 1000.0), fps)?;
        if crate::json::py_eq(&at, &want) {
            return Ok(ms as f64 / 1000.0);
        }
    }
    Ok(near as f64 / 1000.0)
}

/// clock(t, digits).
pub fn clock(t: f64, digits: u32) -> Result<String> {
    let unit = 10i128.pow(digits);
    let n = int_of((t * unit as f64).round_ties_even())?;
    let (s, f) = (n.div_euclid(unit), n.rem_euclid(unit));
    let mut out = format!(
        "{:02}:{:02}:{:02}",
        s.div_euclid(3600),
        s.rem_euclid(3600).div_euclid(60),
        s.rem_euclid(60)
    );
    if digits > 0 {
        out.push_str(&format!(".{:0width$}", f, width = digits as usize));
    }
    Ok(out)
}

fn escape(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;")
}

/// write(chapters, fmt).
pub fn write(chapters: &[(f64, Option<String>)], fmt: &str) -> Result<String> {
    let mut out = String::new();
    match fmt {
        "text" => {
            for (t, n) in chapters {
                out.push_str(&clock(*t, 3)?);
                if let Some(n) = n.as_ref().filter(|n| !n.is_empty()) {
                    out.push(' ');
                    out.push_str(n);
                }
                out.push('\n');
            }
        }
        "ogm" => {
            for (k, (t, n)) in chapters.iter().enumerate() {
                let k = k + 1;
                out.push_str(&format!(
                    "CHAPTER{k:02}={}\nCHAPTER{k:02}NAME={}\n",
                    clock(*t, 3)?,
                    n.as_deref().unwrap_or("")
                ));
            }
        }
        "xml" => {
            out.push_str("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<Chapters>\n  <EditionEntry>\n");
            out.push_str("    <EditionFlagDefault>1</EditionFlagDefault>");
            for (t, n) in chapters {
                out.push_str("\n    <ChapterAtom>\n      <ChapterTimeStart>");
                out.push_str(&clock(*t, 9)?);
                out.push_str("</ChapterTimeStart>");
                if let Some(n) = n.as_ref().filter(|n| !n.is_empty()) {
                    out.push_str("\n      <ChapterDisplay>\n        <ChapterString>");
                    out.push_str(&escape(n));
                    out.push_str("</ChapterString>\n      </ChapterDisplay>");
                }
                out.push_str("\n    </ChapterAtom>");
            }
            out.push_str("\n  </EditionEntry>\n</Chapters>\n");
        }
        _ => {
            return raise(
                "OncemoreError",
                format!("unknown chapter file form {} (text, ogm or xml)", repr_str(fmt)),
            )
        }
    }
    Ok(out)
}

/// entries(chapters, fps).
pub fn entries(chapters: &[(f64, Option<String>)], fps: &[Json]) -> Result<Json> {
    let mut out = vec![];
    for (t, n) in chapters {
        let c = Json::Str(clock(keep_frame(*t, fps)?, 3)?);
        out.push(match n.as_ref().filter(|n| !n.is_empty()) {
            Some(n) => Json::Obj(vec![("time".into(), c), ("name".into(), Json::str(n))]),
            None => c,
        });
    }
    Ok(Json::Arr(out))
}
