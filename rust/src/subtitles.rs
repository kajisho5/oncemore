//! subtitles.TIMECODE and timecode_seconds: a time written as a timecode
//! of the disc's standard (hh;mm;ss;ff drop frame, hh:mm:ss:ff, or with
//! milliseconds after "." or ",").

use crate::errors::{value_error, Result};
use crate::py;
use crate::unicode;

/// The groups of subtitles.TIMECODE in `s` (already stripped):
/// (h, sep, m, sep, s, last sep, f), digits as Python's \d reads them.
pub fn timecode(s: &str) -> Option<(Vec<char>, char, Vec<char>, char, Vec<char>, char, Vec<char>)> {
    let c: Vec<char> = s.chars().collect();
    let mut i = 0;
    let digits = |i: &mut usize, lo: usize, hi: usize| -> Option<Vec<char>> {
        let st = *i;
        while *i < c.len() && *i - st < hi && unicode::decimal(c[*i]).is_some() {
            *i += 1;
        }
        if *i - st < lo {
            None
        } else {
            Some(c[st..*i].to_vec())
        }
    };
    let sep = |i: &mut usize, set: &str| -> Option<char> {
        let x = *c.get(*i)?;
        if set.contains(x) {
            *i += 1;
            Some(x)
        } else {
            None
        }
    };
    let h = digits(&mut i, 1, 2)?;
    let s1 = sep(&mut i, ":;")?;
    let m = digits(&mut i, 1, 2)?;
    let s2 = sep(&mut i, ":;")?;
    let sec = digits(&mut i, 1, 2)?;
    let s3 = sep(&mut i, ":;.,")?;
    let f = digits(&mut i, 1, 3)?;
    if i != c.len() {
        return None;
    }
    Some((h, s1, m, s2, sec, s3, f))
}

fn value(d: &[char]) -> i64 {
    d.iter()
        .fold(0, |a, &c| a * 10 + unicode::decimal(c).unwrap() as i64)
}

/// timecode_seconds(tc, standard): seconds from a timecode.
pub fn timecode_seconds(tc: &str, standard: &str) -> Result<f64> {
    let Some((h, s1, m, s2, s, last, f)) = timecode(crate::unicode::strip(tc)) else {
        return value_error(format!(
            "{} is not a timecode (hh;mm;ss;ff or hh:mm:ss:ff)",
            py::repr_str(tc)
        ));
    };
    let (h, mi, s) = (value(&h), value(&m), value(&s));
    if mi > 59 || s > 59 {
        return value_error(format!("{}: minutes and seconds go to 59", py::repr_str(tc)));
    }
    if last == '.' || last == ',' {
        let mut f = f.clone();
        while f.len() < 3 {
            f.push('0');
        }
        return Ok((h * 3600 + mi * 60 + s) as f64 + value(&f) as f64 / 1000.0);
    }
    let f = value(&f);
    let drop = s1 == ';' || s2 == ';' || last == ';';
    let base = if drop || standard == "NTSC" { 30 } else { 25 };
    if f >= base {
        return value_error(format!("{}: frame {f} of {base}", py::repr_str(tc)));
    }
    let mut frames = (h * 3600 + mi * 60 + s) * base + f;
    if drop {
        let minutes = h * 60 + mi;
        frames -= 2 * (minutes - minutes / 10);
    }
    Ok(if base == 30 {
        (frames * 1001) as f64 / 30000.0
    } else {
        frames as f64 / 25.0
    })
}

// -- step 10a: the rest of subtitles.py (DECISIONS §435) ---------------------------------
//
// The loaders (SubRip, WebVTT, ASS / SSA, text and image scripts), where a
// cue's lines go (cue_layout, unfit), the renderer (drawtext through
// ffmpeg, a picture's colours reduced), the spumux XML of a stream and the
// mux into the title through the vtskit crate, copied from subtitles.py.

use std::collections::HashMap;

use crate::errors::{oncemore, raise, PyErr};
use crate::json::Json;
use crate::regex::{group, Regex};
use crate::{png4, pyos};

/// A Cue: start and end (seconds), its lines, and the rest as the
/// dataclass has them (None: not given).
#[derive(Clone, Debug, PartialEq)]
pub struct Cue {
    pub start: f64,
    pub end: f64,
    pub lines: Vec<String>,
    pub position: Option<String>,
    pub color: Option<String>,
    pub style_color: Option<String>,
    pub image: Option<String>,
    pub area: Option<[i64; 4]>,
}

impl Cue {
    pub fn new(start: f64, end: f64, lines: Vec<String>) -> Cue {
        Cue { start, end, lines, position: None, color: None, style_color: None, image: None, area: None }
    }

    /// dataclasses.asdict(cue), as the build hands cues around
    pub fn json(&self) -> Json {
        let o = |v: &Option<String>| v.as_deref().map_or(Json::Null, Json::str);
        Json::Obj(vec![
            ("start".into(), Json::Float(self.start)),
            ("end".into(), Json::Float(self.end)),
            ("lines".into(), Json::Arr(self.lines.iter().map(|l| Json::str(l)).collect())),
            ("position".into(), o(&self.position)),
            ("color".into(), o(&self.color)),
            ("style_color".into(), o(&self.style_color)),
            ("image".into(), o(&self.image)),
            ("area".into(), self.area.map_or(Json::Null, |a| Json::Arr(a.iter().map(|x| Json::Int(*x)).collect()))),
        ])
    }

    pub fn from_json(v: &Json) -> Cue {
        let o = |k: &str| v.get(k).and_then(Json::as_str).map(str::to_string);
        Cue {
            start: v.get("start").map_or(0.0, Json::f),
            end: v.get("end").map_or(0.0, Json::f),
            lines: v.get("lines").and_then(Json::as_arr).map_or(vec![], |a| a.iter().map(Json::to_str).collect()),
            position: o("position"),
            color: o("color"),
            style_color: o("style_color"),
            image: o("image"),
            area: v.get("area").and_then(Json::as_arr).filter(|a| a.len() == 4).map(|a| {
                [a[0].f() as i64, a[1].f() as i64, a[2].f() as i64, a[3].f() as i64]
            }),
        }
    }
}

struct Res {
    time: Regex,
    tag: Regex,
    an: Regex,
    ass_color: Regex,
    font_color: Regex,
    braces: Regex,
    blank: Regex,
    vtt_time: Regex,
    vtt_line: Regex,
    ass_blocks: Regex,
    ass_break: Regex,
    tc: Regex,
    script_line: Regex,
    display_area: Regex,
    directory: Regex,
    fab_line: Regex,
    image_file: Regex,
    spu_tag: Regex,
    attr: Regex,
}

fn res() -> &'static Res {
    static R: std::sync::OnceLock<Res> = std::sync::OnceLock::new();
    R.get_or_init(|| {
        let n = |p: &str| Regex::new(p).expect("a subtitles pattern");
        let i = |p: &str| Regex::icase(p).expect("a subtitles pattern");
        Res {
            time: n(r"(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})"),
            tag: n(r"</?[a-zA-Z][^>]*>|\{\\[^}]*\}"),
            an: n(r"\\an?(\d)"),
            ass_color: n(r"\\1?c&H([0-9A-Fa-f]{2,8})&?"),
            font_color: i(r#"<font[^>]*color\s*=\s*"?#?([0-9A-Fa-f]{6})"?"#),
            braces: n(r"\{([^}]*)\}"),
            blank: n(r"\n\s*\n"),
            vtt_time: n(r"(?<![\d:])\d{1,2}:\d{2}\.\d{3}"),
            vtt_line: n(r"\bline:(-?\d+(?:\.\d+)?)(%?)"),
            ass_blocks: n(r"\{[^}]*\}"),
            ass_break: n(r"\\[Nn]"),
            tc: n(r"^(\d{1,2})([:;])(\d{1,2})([:;])(\d{1,2})([:;.,])(\d{1,3})$"),
            script_line: n(r"^\s*(\d+)[ \t]+(\S+)[ \t]+(\S+)(?:[ \t]+(.*))?$"),
            display_area: i(r"^display_area\s*\(\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*\)$"),
            directory: i(r"^directory[ \t]+(.+)$"),
            fab_line: n(r"^(.+?)[ \t]+(\S+)[ \t]+(\S+)[ \t]+(\d+)[ \t]+(\d+)[ \t]+(\d+)[ \t]+(\d+)$"),
            image_file: i(r"\.(png|bmp|tiff?|jpe?g|webp|gif|tga)$"),
            spu_tag: n(r"<spu\b([^>]*)/>"),
            attr: n(r#"(\w+)="([^"]*)""#),
        }
    })
}

fn chars(s: &str) -> Vec<char> {
    s.chars().collect()
}

/// pattern.match(text) with its groups as text
fn matched(r: &Regex, text: &str) -> Option<Vec<Option<String>>> {
    let s = chars(text);
    let c = r.captures_at(&s, 0)?;
    Some((0..c.len()).map(|g| group(&s, &c, g)).collect())
}

fn searched(r: &Regex, text: &str) -> Option<Vec<Option<String>>> {
    let s = chars(text);
    let c = r.search_from(&s, 0)?;
    Some((0..c.len()).map(|g| group(&s, &c, g)).collect())
}

/// int(text) of digits re's \d took (any script)
fn int_of(text: &str) -> Result<i64> {
    let t = py::int_text(text)?;
    t.parse::<i64>().or_else(|_| value_error(format!("{t}: too large")))
}

fn lower(s: &str) -> String {
    s.to_lowercase()
}

/// _style_of(text): (position, colour) from a cue's override tags
fn style_of(text: &str) -> Result<(Option<String>, Option<String>)> {
    let r = res();
    let (mut pos, mut color) = (None, None);
    for block in r.braces.findall(text) {
        if let Some(m) = searched(&r.an, &block) {
            let n = int_of(m[1].as_deref().unwrap_or(""))?;
            let top = if block.contains("an") { (7..=9).contains(&n) } else { n >= 5 };
            pos = Some(if top { "top" } else { "bottom" }.to_string());
        }
        if let Some(m) = searched(&r.ass_color, &block) {
            let g: Vec<char> = m[1].clone().unwrap_or_default().chars().collect();
            let tail: String = g[g.len().saturating_sub(6)..].iter().collect();
            let bgr = format!("{tail:0>6}");
            let b: Vec<char> = bgr.chars().collect();
            let rgb: String = [&b[4..6], &b[2..4], &b[0..2]].concat().into_iter().collect();
            color = Some(format!("#{}", rgb.to_uppercase()));
        }
    }
    if let Some(m) = searched(&r.font_color, text) {
        color = Some(format!("#{}", m[1].clone().unwrap_or_default().to_uppercase()));
    }
    Ok((pos, color))
}

/// _t(m): seconds of a _TIME match's groups
fn t_of(g: &[Option<String>]) -> Result<f64> {
    let v = |k: usize| int_of(g[k].as_deref().unwrap_or(""));
    let ms = format!("{:0<3}", g[4].clone().unwrap_or_default());
    // (ljust counts characters: a digit of another script is one)
    let ms = if ms.chars().count() < 3 {
        let mut m = g[4].clone().unwrap_or_default();
        while m.chars().count() < 3 {
            m.push('0');
        }
        m
    } else {
        let mut m = g[4].clone().unwrap_or_default();
        while m.chars().count() < 3 {
            m.push('0');
        }
        if m.is_empty() {
            ms
        } else {
            m
        }
    };
    let whole = v(1)? * 3600 + v(2)? * 60 + v(3)?;
    Ok(whole as f64 + int_of(&ms)? as f64 / 1000.0)
}

/// parse_srt(text, vtt)
pub fn parse_srt(text: &str, vtt: bool) -> Result<Vec<Cue>> {
    let r = res();
    let mut text = text.trim_start_matches('\u{feff}').replace("\r\n", "\n").replace('\r', "\n");
    if vtt {
        text = r.vtt_time.sub(&text, &mut |c, s| format!("00:{}", group(s, c, 0).unwrap_or_default()));
    }
    let mut cues = vec![];
    for block in r.blank.split(unicode::strip(&text)) {
        let lines: Vec<&str> = block.split('\n').collect();
        let Some(idx) = lines.iter().position(|l| l.contains("-->")) else {
            continue;
        };
        let times = r.time.findall_groups(lines[idx]);
        if times.len() < 2 {
            return value_error(format!("bad SRT timing line: {}", py::repr_str(lines[idx])));
        }
        let as_groups = |t: &Vec<String>| -> Vec<Option<String>> {
            let mut g = vec![None];
            g.extend(t.iter().cloned().map(Some));
            g
        };
        let start = t_of(&as_groups(&times[0]))?;
        let end = t_of(&as_groups(&times[1]))?;
        let raw_body = &lines[idx + 1..];
        let (mut pos, color) = style_of(&raw_body.join("\n"))?;
        if pos.is_none() && vtt {
            if let Some(m) = searched(&r.vtt_line, lines[idx]) {
                let v = py::float_of(m[1].as_deref().unwrap_or(""))?;
                let pct = m[2].as_deref().is_some_and(|p| !p.is_empty());
                let top = if pct { (0.0..50.0).contains(&v) } else { (0.0..6.0).contains(&v) };
                pos = Some(if top { "top" } else { "bottom" }.to_string());
            }
        }
        let body: Vec<String> = raw_body
            .iter()
            .map(|l| unicode::strip(&r.tag.sub(l, &mut |_, _| String::new())).to_string())
            .filter(|l| !l.is_empty())
            .collect();
        if !body.is_empty() && end > start {
            let mut c = Cue::new(start, end, body);
            c.position = pos;
            c.color = color;
            cues.push(c);
        }
    }
    Ok(tidy(cues))
}

/// _tidy(cues): sorted, those that start together joined to one image with
/// the lines of both (§512), other overlaps clipped, the too short dropped
fn tidy(mut cues: Vec<Cue>) -> Vec<Cue> {
    cues.sort_by(|a, b| a.start.partial_cmp(&b.start).unwrap_or(std::cmp::Ordering::Equal));
    let mut out: Vec<Cue> = vec![];
    for b in cues {
        match out.last_mut() {
            Some(a) if !a.lines.is_empty() && !b.lines.is_empty() && a.end > b.start && b.start - a.start < 0.04 => {
                // (a script may write the same words twice, one over the other)
                let more: Vec<String> = b.lines.into_iter().filter(|l| !a.lines.contains(l)).collect();
                a.lines.extend(more);
                a.end = if b.end > a.end { b.end } else { a.end };
                // (what they agree on)
                for (x, y) in
                    [(&mut a.position, b.position), (&mut a.color, b.color), (&mut a.style_color, b.style_color)]
                {
                    if *x != y {
                        *x = None;
                    }
                }
            }
            _ => out.push(b),
        }
    }
    for k in 1..out.len() {
        if out[k - 1].end > out[k].start {
            out[k - 1].end = out[k].start;
        }
    }
    out.into_iter().filter(|c| c.end - c.start >= 0.04).collect()
}

/// parse_vtt(text)
pub fn parse_vtt(text: &str) -> Result<Vec<Cue>> {
    if !text.trim_start_matches('\u{feff}').starts_with("WEBVTT") {
        return value_error("not a WebVTT file (no WEBVTT header)");
    }
    let t = text.replace("\r\n", "\n").replace('\r', "\n");
    let keep: Vec<String> = res().blank.split(&t).into_iter().filter(|b| b.contains("-->")).collect();
    parse_srt(&keep.join("\n\n"), true)
}

/// str.split(",", most)
fn split_most(s: &str, most: usize) -> Vec<&str> {
    s.splitn(most + 1, ',').collect()
}

/// str.partition(":")
fn partition(s: &str) -> (&str, &str) {
    match s.find(':') {
        Some(i) => (&s[..i], &s[i + 1..]),
        None => (s, ""),
    }
}

fn zip_dict<'a>(keys: &'a [String], vals: Vec<&'a str>) -> Vec<(String, String)> {
    let mut d: Vec<(String, String)> = vec![];
    for (k, v) in keys.iter().zip(vals) {
        let v = unicode::strip(v).to_string();
        match d.iter_mut().find(|(x, _)| x == k) {
            Some(e) => e.1 = v,
            None => d.push((k.clone(), v)),
        }
    }
    d
}

fn dget<'a>(d: &'a [(String, String)], k: &str) -> Option<&'a str> {
    d.iter().find(|(x, _)| x == k).map(|(_, v)| v.as_str())
}

/// parse_ass(text)
pub fn parse_ass(text: &str) -> Result<Vec<Cue>> {
    let r = res();
    let text = text.trim_start_matches('\u{feff}').replace("\r\n", "\n").replace('\r', "\n");
    let mut styles: Vec<(String, (Option<String>, Option<String>))> = vec![];
    let (mut fmt, mut sfmt): (Option<Vec<String>>, Option<Vec<String>>) = (None, None);
    let mut cues = vec![];
    let mut section = String::new();
    for line in text.split('\n') {
        let line = unicode::strip(line);
        if line.starts_with('[') {
            section = lower(line);
            continue;
        }
        let (key, val) = partition(line);
        let list = |val: &str| val.split(',').map(|x| lower(unicode::strip(x))).collect::<Vec<_>>();
        if section.contains("styles") && key == "Format" {
            sfmt = Some(list(val));
        } else if section.contains("styles") && key == "Style" && sfmt.as_ref().is_some_and(|f| !f.is_empty()) {
            let sf = sfmt.as_ref().unwrap();
            let f = zip_dict(sf, split_most(val, sf.len() - 1));
            let a = dget(&f, "alignment").unwrap_or("2");
            let align = if a.is_empty() { 2 } else { int_of(a)? };
            let colour = dget(&f, "primarycolour").unwrap_or("").to_string();
            let c = if colour.starts_with("&H") { style_of(&format!("{{\\c{colour}&}}"))?.1 } else { None };
            let name = dget(&f, "name").unwrap_or("").to_string();
            let v = (if (7..=9).contains(&align) { Some("top".to_string()) } else { None }, c);
            match styles.iter_mut().find(|(k, _)| *k == name) {
                Some(e) => e.1 = v,
                None => styles.push((name, v)),
            }
        } else if section.contains("events") && key == "Format" {
            fmt = Some(list(val));
        } else if section.contains("events") && key == "Dialogue" && fmt.as_ref().is_some_and(|f| !f.is_empty()) {
            let ff = fmt.as_ref().unwrap();
            let f = zip_dict(ff, split_most(val, ff.len() - 1));
            let bad = || {
                let head: String = line.chars().take(60).collect();
                value_error(format!("bad ASS dialogue line: {}", py::repr_str(&head)))
            };
            let time = |k: &str| -> Option<Vec<Option<String>>> {
                let v = dget(&f, k)?;
                matched(&r.time, &(v.replace('.', ",") + "0"))
            };
            let (Some(a), Some(b)) = (time("start"), time("end")) else {
                return bad();
            };
            let (start, end) = (t_of(&a)?, t_of(&b)?);
            let raw = dget(&f, "text").unwrap_or("");
            let (spos, scol) = styles
                .iter()
                .find(|(k, _)| k == dget(&f, "style").unwrap_or(""))
                .map(|(_, v)| v.clone())
                .unwrap_or((None, None));
            let (pos, color) = style_of(raw)?;
            let body = r.ass_blocks.sub(raw, &mut |_, _| String::new()).replace("\\h", " ");
            let body: Vec<String> = r
                .ass_break
                .split(&body)
                .iter()
                .filter(|l| !unicode::strip(l).is_empty())
                .map(|l| unicode::strip(l).to_string())
                .collect();
            if !body.is_empty() && end > start {
                let mut c = Cue::new(start, end, body);
                c.position = pos.or(spos);
                c.color = color;
                c.style_color = scol;
                cues.push(c);
            }
        }
    }
    if fmt.is_none() {
        return value_error("no [Events] Format line: not an ASS / SSA script");
    }
    Ok(tidy(cues))
}

fn area_of(n: usize, g: &[Option<String>]) -> Result<[i64; 4]> {
    let v = |k: usize| int_of(g[k].as_deref().unwrap_or(""));
    let a = [v(1)?, v(2)?, v(3)?, v(4)?];
    if a[2] <= a[0] || a[3] <= a[1] {
        return value_error(format!("line {n}: the area's right and bottom must be past its left and top"));
    }
    Ok(a)
}

/// _picture(name, folders, n)
fn picture_in(name: &str, folders: &[String], n: usize) -> Result<String> {
    for folder in folders {
        let path = crate::build::normpath(&crate::build::join(folder, name));
        if pyos::isfile(&path) {
            return Ok(path);
        }
    }
    value_error(format!("subtitle {n}: picture {} not found next to the script", py::repr_str(name)))
}

fn tc_ok(s: &str) -> bool {
    matched(&res().tc, s).is_some()
}

fn line_err<T>(n: usize, e: PyErr) -> Result<T> {
    if e.kind == "ValueError" {
        return value_error(format!("line {n}: {}", e.message));
    }
    Err(e)
}

/// parse_text_script(text, standard, base)
pub fn parse_text_script(text: &str, standard: &str, base: Option<&str>) -> Result<Vec<Cue>> {
    let r = res();
    let mut cues: Vec<Cue> = vec![];
    let mut cur: Option<usize> = None;
    let mut area = None;
    let mut folders: Vec<String> = base.map(|b| vec![b.to_string()]).unwrap_or_default();
    for (n, raw) in crate::chapterfile::splitlines(text).iter().enumerate() {
        let n = n + 1;
        let line = unicode::strip(raw);
        if cur.is_none() {
            if let Some(h) = matched(&r.display_area, line) {
                area = Some(area_of(n, &h)?);
                continue;
            }
            if let Some(h) = matched(&r.directory, line) {
                let folder = unicode::strip(h[1].as_deref().unwrap_or("")).to_string();
                if let Some(b) = base {
                    if pyos::isdir(&folder) {
                        folders = vec![folder, b.to_string()];
                    }
                }
                continue;
            }
        }
        let m = matched(&r.script_line, line);
        if let Some(m) = m.filter(|m| tc_ok(m[2].as_deref().unwrap_or("")) && tc_ok(m[3].as_deref().unwrap_or(""))) {
            let start = timecode_seconds(m[2].as_deref().unwrap(), standard).or_else(|e| line_err(n, e))?;
            let end = timecode_seconds(m[3].as_deref().unwrap(), standard).or_else(|e| line_err(n, e))?;
            if end <= start {
                return value_error(format!("line {n}: subtitle {} ends before it starts", m[1].as_deref().unwrap_or("")));
            }
            let first = m[4].as_deref().map(unicode::strip).filter(|t| !t.is_empty());
            cues.push(Cue::new(start, end, first.map(|t| vec![t.to_string()]).unwrap_or_default()));
            cur = Some(cues.len() - 1);
        } else if !line.is_empty() && cur.is_some() {
            cues[cur.unwrap()].lines.push(line.to_string());
        } else if !line.is_empty() {
            let head: String = line.chars().take(40).collect();
            return value_error(format!("line {n}: expected \"number start end text\", got {}", py::repr_str(&head)));
        }
    }
    if cues.is_empty() {
        return value_error("no subtitles (lines of number, start and end timecode, text)");
    }
    if base.is_some() {
        for (n, c) in cues.iter_mut().enumerate() {
            if c.lines.len() == 1 && r.image_file.search(&c.lines[0]) {
                c.image = Some(picture_in(&c.lines[0], &folders, n + 1)?);
                c.lines = vec![];
                c.area = area;
            }
        }
    }
    Ok(tidy(cues.into_iter().filter(|c| !c.lines.is_empty() || c.image.is_some()).collect()))
}

/// is_fab_script(text)
pub fn is_fab_script(text: &str) -> bool {
    let r = res();
    let first = crate::chapterfile::splitlines(text)
        .iter()
        .map(|l| unicode::strip(l).to_string())
        .find(|l| !l.is_empty())
        .unwrap_or_default();
    match matched(&r.fab_line, &first) {
        Some(m) => {
            r.image_file.search(m[1].as_deref().unwrap_or(""))
                && tc_ok(m[2].as_deref().unwrap_or(""))
                && tc_ok(m[3].as_deref().unwrap_or(""))
        }
        None => false,
    }
}

/// parse_fab_script(text, standard, base)
pub fn parse_fab_script(text: &str, standard: &str, base: &str) -> Result<Vec<Cue>> {
    let r = res();
    let mut cues: Vec<Cue> = vec![];
    for (n, raw) in crate::chapterfile::splitlines(text).iter().enumerate() {
        let n = n + 1;
        let line = unicode::strip(raw);
        if line.is_empty() {
            continue;
        }
        let m = matched(&r.fab_line, line)
            .filter(|m| tc_ok(m[2].as_deref().unwrap_or("")) && tc_ok(m[3].as_deref().unwrap_or("")));
        let Some(m) = m else {
            let head: String = line.chars().take(40).collect();
            return value_error(format!(
                "line {n}: expected \"picture start end left top right bottom\", got {}",
                py::repr_str(&head)
            ));
        };
        let start = timecode_seconds(m[2].as_deref().unwrap(), standard).or_else(|e| line_err(n, e))?;
        let end = timecode_seconds(m[3].as_deref().unwrap(), standard).or_else(|e| line_err(n, e))?;
        let name = m[1].clone().unwrap_or_default();
        if end <= start {
            return value_error(format!("line {n}: {name} ends before it starts"));
        }
        let image = picture_in(&name, &[base.to_string()], cues.len() + 1)?;
        let g: Vec<Option<String>> = vec![None, m[4].clone(), m[5].clone(), m[6].clone(), m[7].clone()];
        let area = area_of(n, &g)?;
        let mut c = Cue::new(start, end, vec![]);
        c.image = Some(image);
        c.area = Some(area);
        cues.push(c);
    }
    if cues.is_empty() {
        return value_error("no subtitles");
    }
    Ok(tidy(cues))
}

/// _encodings(raw): the encodings to try, in order
fn encodings(raw: &[u8]) -> Vec<&'static str> {
    if matches!(raw.get(..2), Some([0xff, 0xfe]) | Some([0xfe, 0xff])) {
        return vec!["utf-16"];
    }
    if raw.len() >= 4 {
        let half = (raw.len() / 2) as f64;
        let odd = raw.iter().skip(1).step_by(2).filter(|b| **b == 0).count() as f64;
        let even = raw.iter().step_by(2).filter(|b| **b == 0).count() as f64;
        if odd > half * 0.4 && even == 0.0 {
            return vec!["utf-16-le"];
        }
        if even > half * 0.4 && odd == 0.0 {
            return vec!["utf-16-be"];
        }
    }
    vec!["utf-8-sig", "cp932", "latin-1"]
}

fn decode(raw: &[u8], enc: &str) -> Option<String> {
    match enc {
        "utf-16" => crate::codecs::utf16_bom(raw).ok(),
        "utf-16-le" => crate::codecs::utf16_plain(raw, true),
        "utf-16-be" => crate::codecs::utf16_plain(raw, false),
        "utf-8-sig" => crate::codecs::utf8_sig(raw),
        "cp932" => crate::codecs::cp932(raw),
        _ => Some(crate::codecs::latin1(raw)),
    }
}

/// seconds_timecode(t, standard): the timecode of a moment
pub fn seconds_timecode(t: f64, standard: &str) -> String {
    let (n, d, sep) = if standard == "NTSC" { (py::round_i(t * 30000.0 / 1001.0), 30, ';') } else { (py::round_i(t * 25.0), 25, ':') };
    let mut frames = n;
    if standard == "NTSC" {
        // (drop frame: 17982 frames per ten minutes, 1798 in each but the
        // first minute)
        let (tens, rest) = (frames.div_euclid(17982), frames.rem_euclid(17982));
        frames += 18 * tens + if rest > 1 { 2 * (rest - 2).div_euclid(1798) } else { 0 };
    }
    let (f, s) = (frames.rem_euclid(d), frames.div_euclid(d));
    format!(
        "{:02}{sep}{:02}{sep}{:02}{sep}{f:02}",
        s.div_euclid(3600),
        s.div_euclid(60).rem_euclid(60),
        s.rem_euclid(60)
    )
}

/// to_srt(cues): SubRip text
pub fn to_srt(cues: &[Cue]) -> String {
    let ts = |t: f64| {
        let ms = py::round_i(t * 1000.0);
        let (h, rem) = (ms.div_euclid(3_600_000), ms.rem_euclid(3_600_000));
        let (m, rem) = (rem / 60_000, rem % 60_000);
        format!("{h:02}:{m:02}:{:02},{:03}", rem / 1000, rem % 1000)
    };
    let mut out = vec![];
    // (an image script's pictures have no text for SubRip)
    for (n, c) in cues.iter().filter(|c| !c.lines.is_empty()).enumerate() {
        let mut lines = c.lines.clone();
        if c.position.as_deref() == Some("top") {
            lines[0] = format!("{{\\an8}}{}", lines[0]);
        }
        if let Some(color) = c.color.as_deref().filter(|x| !x.is_empty()) {
            lines = lines.iter().map(|l| format!("<font color=\"{color}\">{l}</font>")).collect();
        }
        out.push(format!("{}\n{} --> {}\n{}\n", n + 1, ts(c.start), ts(c.end), lines.join("\n")));
    }
    out.join("\n")
}

/// to_text_script(cues, standard)
pub fn to_text_script(cues: &[Cue], standard: &str) -> String {
    let base = |p: &str| crate::pypath::basename(p);
    if !cues.is_empty() && cues.iter().all(|c| c.image.as_deref().is_some_and(|i| !i.is_empty()) && c.area.is_some()) {
        return cues
            .iter()
            .map(|c| {
                let area: Vec<String> = c.area.unwrap().iter().map(|v| format!("{v:03}")).collect();
                format!(
                    "{}\t{}\t{}\t{}\n",
                    base(c.image.as_deref().unwrap()),
                    seconds_timecode(c.start, standard),
                    seconds_timecode(c.end, standard),
                    area.join(" ")
                )
            })
            .collect();
    }
    let mut out = vec![];
    for (n, c) in cues.iter().enumerate() {
        // (a picture: its file name, as an image script has it)
        let mut lines = match c.image.as_deref().filter(|i| !i.is_empty()) {
            Some(i) => vec![base(i)],
            None if c.lines.is_empty() => vec![String::new()],
            None => c.lines.clone(),
        };
        let rest = lines.split_off(1);
        out.push(format!("{}\t{}\t{}\t{}", n + 1, seconds_timecode(c.start, standard), seconds_timecode(c.end, standard), lines[0]));
        out.extend(rest);
    }
    out.join("\n") + "\n"
}

/// A signed offset belongs to a subtitle track alone. A negative value
/// delays all its cues, leaving the source file's timeline unchanged.
pub fn offset_seconds(value: &Json, standard: &str) -> Result<f64> {
    if let Some(s) = value.as_str() {
        let s = crate::unicode::strip(s);
        if timecode(s).is_some() {
            return timecode_seconds(s, standard);
        }
        if let Some(delay) = s.strip_prefix('-') {
            if !delay.is_empty() && delay.chars().all(|c| c.is_ascii_digit() || c == '.') {
                return crate::project::parse_time(&Json::str(delay)).map(|v| -v);
            }
        }
    } else if matches!(value, Json::Int(_) | Json::Float(_)) && value.f() < 0.0 {
        return Ok(value.f());
    }
    crate::project::parse_time(value)
}

/// shifted(cues, offset): the cues `offset` seconds earlier
pub fn shifted(cues: Vec<Cue>, offset: f64) -> Vec<Cue> {
    if offset == 0.0 {
        return cues;
    }
    let keep = cues.into_iter().filter(|c| c.end - offset > 0.0);
    keep.map(|mut c| {
        c.start = py::max2(0.0, c.start - offset);
        c.end -= offset;
        c
    })
    .collect()
}

/// backwards(path): the start times of the cues (SRT, WebVTT, ASS) that end before or as they start: no reader shows them,
/// and nothing said so (§517). None for a file that cannot be read, which load_subtitles says.
pub fn backwards(path: &str) -> Vec<f64> {
    let ext = lower(&crate::pypath::splitext(path).1);
    let Ok(data) = std::fs::read(path) else { return vec![] };
    let r = res();
    for enc in if ext == ".txt" { vec![] } else { encodings(&data) } {
        let Some(mut text) = decode(&data, enc) else { continue };
        if ext == ".vtt" {
            text = r.vtt_time.sub(&text, &mut |c, s| format!("00:{}", group(s, c, 0).unwrap_or_default()));
        }
        let (mut out, mut fmt): (Vec<f64>, Option<Vec<String>>) = (vec![], None);
        for line in text.replace("\r\n", "\n").replace('\r', "\n").split('\n') {
            let mut times: Vec<Option<f64>> = vec![];
            if ext == ".ass" || ext == ".ssa" {
                let line = unicode::strip(line);
                let (key, val) = line.split_once(':').unwrap_or((line, ""));
                if key == "Format" {
                    fmt = Some(val.split(',').map(|x| lower(unicode::strip(x))).collect());
                } else if let ("Dialogue", Some(ff)) = (key, fmt.as_ref().filter(|f| !f.is_empty())) {
                    let f = zip_dict(ff, split_most(val, ff.len() - 1));
                    for k in ["start", "end"] {
                        let t = matched(&r.time, &(dget(&f, k).unwrap_or("").replace('.', ",") + "0"));
                        times.push(t.and_then(|t| t_of(&t).ok()));
                    }
                }
            } else if line.contains("-->") {
                for t in r.time.findall_groups(line).iter().take(2) {
                    let g: Vec<Option<String>> = std::iter::once(None).chain(t.iter().cloned().map(Some)).collect();
                    times.push(t_of(&g).ok());
                }
            }
            if let [Some(a), Some(b)] = times[..] {
                if b <= a {
                    out.push(a);
                }
            }
        }
        return out;
    }
    vec![]
}

/// load_subtitles(path, standard): the cues of a subtitle file
pub fn load_subtitles(path: &str, standard: &str) -> Result<Vec<Cue>> {
    let ext = lower(&crate::pypath::splitext(path).1);
    let data = {
        use std::io::Read;
        let mut f = crate::pypath::open_rb(path)?;
        let mut d = vec![];
        f.read_to_end(&mut d).map_err(|e| crate::pypath::os_error(&e, path))?;
        d
    };
    let base = crate::build::dirname(&crate::pypath::abspath(path));
    for enc in encodings(&data) {
        let Some(text) = decode(&data, enc) else { continue };
        let parsed = match ext.as_str() {
            ".vtt" => parse_vtt(&text),
            ".ass" | ".ssa" => parse_ass(&text),
            ".txt" => {
                if is_fab_script(&text) {
                    parse_fab_script(&text, standard, &base)
                } else {
                    parse_text_script(&text, standard, Some(&base))
                }
            }
            _ => parse_srt(&text, false),
        };
        return match parsed {
            Err(e) if e.kind == "ValueError" => oncemore("ProjectError", format!("{path}: {}", e.message), vec![]),
            r => r.map(|mut cues| {
                cues.iter_mut().flat_map(|c| &mut c.lines).for_each(|x| *x = unicode::whole(x));
                cues
            }),
        };
    }
    oncemore("ProjectError", format!("{path}: cannot decode subtitle file"), vec![])
}

// -- where the lines go ------------------------------------------------------------------

/// A number as Python keeps it: an int or a float.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum N {
    I(i64),
    F(f64),
}

impl N {
    pub fn of(v: &Json) -> N {
        match v {
            Json::Int(i) => N::I(*i),
            Json::Bool(b) => N::I(*b as i64),
            other => N::F(other.f()),
        }
    }
    pub fn f(self) -> f64 {
        match self {
            N::I(i) => i as f64,
            N::F(x) => x,
        }
    }
    fn op(self, o: N, i: fn(i64, i64) -> i64, f: fn(f64, f64) -> f64) -> N {
        match (self, o) {
            (N::I(a), N::I(b)) => N::I(i(a, b)),
            _ => N::F(f(self.f(), o.f())),
        }
    }
    pub fn add(self, o: N) -> N {
        self.op(o, |a, b| a + b, |a, b| a + b)
    }
    pub fn sub(self, o: N) -> N {
        self.op(o, |a, b| a - b, |a, b| a - b)
    }
    pub fn mul(self, o: N) -> N {
        self.op(o, |a, b| a * b, |a, b| a * b)
    }
    /// int(x)
    pub fn int(self) -> i64 {
        match self {
            N::I(i) => i,
            N::F(x) => x.trunc() as i64,
        }
    }
    /// str(x)
    pub fn text(self) -> String {
        match self {
            N::I(i) => i.to_string(),
            N::F(x) => py::float_repr(x),
        }
    }
    pub fn json(self) -> Json {
        match self {
            N::I(i) => Json::Int(i),
            N::F(x) => Json::Float(x),
        }
    }
    fn lt(self, o: N) -> bool {
        match (self, o) {
            (N::I(a), N::I(b)) => a < b,
            _ => self.f() < o.f(),
        }
    }
    /// max(a, b) as Python picks: b only when b > a
    fn max(self, o: N) -> N {
        if self.lt(o) {
            o
        } else {
            self
        }
    }
    /// min(a, b): b only when b < a
    fn min(self, o: N) -> N {
        if o.lt(self) {
            o
        } else {
            self
        }
    }
}

fn need<'a>(style: &'a Json, k: &str) -> Result<&'a Json> {
    match style.get(k) {
        Some(v) => Ok(v),
        None => crate::errors::key_error(&Json::str(k)),
    }
}

/// cue_layout(lines, style, H, dw, face, position): (size, the top of each line)
pub fn cue_layout(lines: &[String], style: &Json, h: i64, dw: i64, face: Option<&crate::fontfaces::Font>, position: &str)
    -> Result<(N, Vec<N>)> {
    let mut size = N::of(need(style, "size")?);
    let ow = style.get("outline_width").map_or(N::I(0), N::of);
    let spacing = style.get("line_spacing").map_or(N::F(1.25), N::of);
    let margin = N::of(need(style, "margin")?);
    let (asc, desc) = match face {
        Some(f) => f.extent()?,
        None => (1.0, 0.3),
    };
    let n = lines.len();
    let side = matches!(style.get("align").and_then(Json::as_str), Some("left" | "right"));
    let limit = N::I(dw).sub(N::I(2).mul(ow)).sub(if side { margin } else { N::I(0) });
    let over = ow.add(N::I(2));
    let hh = N::I(h);
    loop {
        let gap = N::I(size.mul(spacing).int());
        let bx = N::I(((asc + desc) * size.f()).ceil() as i64);
        let (tops, mut fits): (Vec<N>, bool);
        if position == "top" {
            let first = margin.max(over);
            tops = (0..n).map(|i| first.add(N::I(i as i64).mul(gap))).collect();
            let Some(last) = tops.last() else {
                return raise("IndexError", "list index out of range");
            };
            fits = !hh.lt(last.add(bx).add(ow));
        } else {
            let last = hh.sub(margin).sub(N::I(size.mul(N::F(1.25)).int())).min(hh.sub(ow).sub(bx));
            tops = (0..n).map(|i| last.sub(N::I((n - 1 - i) as i64).mul(gap))).collect();
            let Some(first) = tops.first() else {
                return raise("IndexError", "list index out of range");
            };
            fits = !first.sub(over).lt(N::I(0));
        }
        if fits {
            if let Some(f) = face {
                for line in lines {
                    if limit.lt(N::F(f.offsets(line, size.f(), 0.0, true)?.1)) {
                        fits = false;
                        break;
                    }
                }
            }
        }
        if fits || !N::I(8).lt(size) {
            return Ok((size, tops));
        }
        size = size.sub(N::I(2));
    }
}

/// unfit(cues, style, H, dw, face, position): the indexes of the text cues drawn smaller
pub fn unfit(cues: &[Cue], style: &Json, h: i64, dw: i64, face: Option<&crate::fontfaces::Font>, position: &str)
    -> Result<Vec<usize>> {
    let size = N::of(need(style, "size")?);
    let mut out = vec![];
    for (k, c) in cues.iter().enumerate() {
        if c.lines.is_empty() || c.image.is_some() {
            continue;
        }
        let pos = c.position.as_deref().unwrap_or(position);
        if cue_layout(&c.lines, style, h, dw, face, pos)?.0.lt(size) {
            out.push(k);
        }
    }
    Ok(out)
}

// -- the renderer -------------------------------------------------------------------------

/// cues drawn in one ffmpeg run: at most this many bytes of pictures, and
/// its filter about this long (§388)
pub const BATCH_BYTES: usize = 128 * 1024 * 1024;
pub const BATCH_CHARS: usize = 20000;

/// The disc the renderer draws for.
#[derive(Clone, Debug)]
pub struct SubDisc {
    pub width: i64,
    pub height: i64,
    pub standard: String,
}

/// A colour (r, g, b, a).
pub type Rgba = [i64; 4];

/// One cue drawn: (canvas, x, y) and an image script's own palette.
pub type Drawn = (Option<png4::Canvas>, i64, i64, Option<Vec<Rgba>>);

/// Runs a program as subprocess.run(cmd, cwd=..., capture_output=True,
/// timeout=...): (exit status, stdout, stderr).
pub trait Runner: Sync {
    fn run(&self, cmd: &[String], cwd: Option<&str>, timeout: f64) -> Result<(i64, Vec<u8>, Vec<u8>)>;
}

/// The computer's own programs (tools::ProcessHost).
pub struct RealRunner {
    pub bundled: String,
}

impl Runner for RealRunner {
    fn run(&self, cmd: &[String], cwd: Option<&str>, timeout: f64) -> Result<(i64, Vec<u8>, Vec<u8>)> {
        use crate::tools::Host;
        if cmd.is_empty() || cmd[0].is_empty() {
            return raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType");
        }
        let mut host = crate::tools::ProcessHost::new(&self.bundled);
        let mut s = crate::tools::Spawn::new(cmd.to_vec());
        s.cwd = cwd.map(str::to_string);
        s.alone = true;
        s.timeout = Some(Json::Float(timeout));
        let r = host.spawn(&s, None)?;
        match r.rc {
            Some(rc) => Ok((rc, r.out, r.err)),
            None => Err(crate::tools::timeout_expired(cmd, &Json::Float(timeout))),
        }
    }
}

/// SubtitleRenderer: cues drawn for one disc with one font (relative to `work`).
pub struct Renderer<'r> {
    pub disc: SubDisc,
    pub work: String,
    pub font: String,
    pub dw: i64,
    pub style: Json,
    /// tools.find("ffmpeg"), tools.find("ffprobe") ("" for none)
    pub ffmpeg: String,
    pub ffprobe: String,
    /// every visible subpicture colour drawn, in no order
    pub colours: Vec<Rgba>,
    pub face: Option<crate::fontfaces::Font>,
    pub runner: &'r dyn Runner,
    pub workers: usize,
    pub py312: bool,
}

fn failed_tool<T>(message: String, stderr: &[u8]) -> Result<T> {
    let text = String::from_utf8_lossy(stderr).into_owned();
    oncemore(
        "ToolFailedError",
        message,
        vec![("details", Json::Obj(vec![("output".into(), Json::Str(crate::tools::tail(&text, 25)))]))],
    )
}

impl<'r> Renderer<'r> {
    #[allow(clippy::too_many_arguments)]
    pub fn new(disc: SubDisc, work: &str, font_name: &str, dw: i64, style: Json, ffmpeg: Option<String>,
               ffprobe: Option<String>, runner: &'r dyn Runner, py312: bool) -> Renderer<'r> {
        let face = crate::fontfaces::Font::open(&crate::build::join(work, font_name)).ok();
        let cpus = std::thread::available_parallelism().map_or(2, |n| n.get());
        Renderer {
            disc,
            work: work.into(),
            font: font_name.into(),
            dw,
            style,
            ffmpeg: ffmpeg.unwrap_or_default(),
            ffprobe: ffprobe.unwrap_or_default(),
            colours: vec![],
            face,
            runner,
            workers: cpus.min(8),
            py312,
        }
    }

    /// _filter(cue, base, position): the drawtext chain of a cue (its
    /// lines written to text files beside it)
    fn filter(&self, cue: &Cue, base: &str, position: &str) -> Result<String> {
        let st = &self.style;
        let margin = N::of(need(st, "margin")?).text();
        let x = match st.get("align").and_then(Json::as_str) {
            Some("left") => margin,
            Some("right") => format!("w-text_w-{margin}"),
            _ => "(w-text_w)/2".into(),
        };
        let h = self.disc.height;
        let pos = cue.position.as_deref().unwrap_or(position);
        let (size, tops) = cue_layout(&cue.lines, st, h, self.dw, self.face.as_ref(), pos)?;
        let mut parts = vec![];
        for (i, line) in cue.lines.iter().enumerate() {
            let tf = format!("{base}.l{i}.txt");
            pyos::write(&crate::build::join(&self.work, &tf), line.as_bytes())?;
            parts.push(format!(
                "drawtext=fontfile={}:textfile={tf}:expansion=none:fontsize={}:fontcolor=white:borderw={}:bordercolor=black:x={x}:y={}",
                self.font,
                size.text(),
                N::of(need(st, "outline_width")?).text(),
                tops[i].text()
            ));
        }
        parts.push(format!("scale={}:{h}:flags=lanczos,format=rgba", self.disc.width));
        Ok(parts.join(","))
    }

    /// render_rgba_many's command (the filters written first): (cmd, timeout)
    fn many_cmd(&self, items: &[(&Cue, String, String)]) -> Result<(Vec<String>, f64)> {
        let h = self.disc.height;
        let mut chains = vec![];
        for (k, (cue, base, position)) in items.iter().enumerate() {
            chains.push(format!(
                "color=c=black@0.0:s={}x{h}:r=1:d=1,format=rgba,{}[c{k}]",
                self.dw,
                self.filter(cue, base, position)?
            ));
        }
        let labels: String = (0..items.len()).map(|k| format!("[c{k}]")).collect();
        chains.push(format!("{labels}concat=n={}:v=1:a=0[out]", items.len()));
        let graph = chains.join(";");
        let cmd: Vec<String> = [
            self.ffmpeg.as_str(), "-hide_banner", "-nostdin", "-v", "error", "-filter_complex", &graph, "-map", "[out]",
            "-fps_mode", "passthrough", "-frames:v", &items.len().to_string(), "-f", "rawvideo", "-pix_fmt", "rgba",
            "pipe:1",
        ]
        .iter()
        .map(|x| x.to_string())
        .collect();
        Ok((cmd, 300.0 + 10.0 * items.len() as f64))
    }

    /// render_rgba_many's run of its command: each cue's RGBA bytes
    pub fn many_run(&self, cmd: &[String], timeout: f64, n: usize) -> Result<Vec<Vec<u8>>> {
        crate::tools::check_cancelled()?;
        let size = (self.disc.width * self.disc.height * 4) as usize;
        let (rc, out, err) = self.runner.run(cmd, Some(&self.work), timeout)?;
        if rc != 0 || out.len() < size * n {
            return failed_tool("ffmpeg could not render a subtitle".into(), &err);
        }
        Ok((0..n).map(|k| out[k * size..(k + 1) * size].to_vec()).collect())
    }

    /// text_batches(cues, ns, workers)
    pub fn text_batches(&self, cues: &[Cue], ns: &[usize], workers: usize) -> Vec<Vec<usize>> {
        if ns.is_empty() {
            return vec![];
        }
        let per_bytes = BATCH_BYTES / (self.disc.width * self.disc.height * 4) as usize;
        let per = 1.max(per_bytes.min(ns.len().div_ceil(1.max(workers))));
        let (mut groups, mut cur, mut chars) = (vec![], vec![], 0usize);
        let font_len = self.font.chars().count();
        for &n in ns {
            let k = 120 + cues[n].lines.len() * (180 + font_len);
            if !cur.is_empty() && (cur.len() >= per || chars + k > BATCH_CHARS) {
                groups.push(std::mem::take(&mut cur));
                chars = 0;
            }
            cur.push(n);
            chars += k;
        }
        groups.push(cur);
        groups
    }

    /// draw_all(cues, base, position, ...): each cue drawn (text in groups,
    /// pictures one by one), side by side in `workers` threads
    fn draw_all(&self, cues: &[Cue], base: &str, position: &str) -> Result<Vec<Drawn>> {
        let (w, h) = (self.disc.width, self.disc.height);
        enum Job {
            Pic(usize),
            Text(Vec<usize>),
        }
        let mut jobs: Vec<Job> = cues.iter().enumerate().filter(|(_, c)| c.image.is_some()).map(|(n, _)| Job::Pic(n)).collect();
        let texts: Vec<usize> = cues.iter().enumerate().filter(|(_, c)| c.image.is_none()).map(|(n, _)| n).collect();
        jobs.extend(self.text_batches(cues, &texts, self.workers).into_iter().map(Job::Text));
        // (the filters are written here, in order; the runs go side by side)
        let mut prepared: Vec<Option<(Vec<usize>, Vec<String>, f64)>> = vec![];
        let mut done: Vec<Option<Result<Vec<(usize, Drawn)>>>> = vec![];
        for job in &jobs {
            match job {
                Job::Pic(n) => {
                    prepared.push(None);
                    done.push(Some(self.render_picture(&cues[*n], position).map(|d| vec![(*n, d)])));
                }
                Job::Text(ns) => {
                    let items: Vec<(&Cue, String, String)> =
                        ns.iter().map(|&n| (&cues[n], format!("{base}_{n:05}"), position.to_string())).collect();
                    match self.many_cmd(&items) {
                        Ok((cmd, t)) => {
                            prepared.push(Some((ns.clone(), cmd, t)));
                            done.push(None);
                        }
                        Err(e) => {
                            prepared.push(None);
                            done.push(Some(Err(e)));
                        }
                    }
                }
            }
        }
        let runner = self.runner;
        let (dw_, work, size) = (w, self.work.clone(), (w * h * 4) as usize);
        let _ = dw_;
        let token = crate::tools::current_token();
        let next = std::sync::atomic::AtomicUsize::new(0);
        let results: Vec<std::sync::Mutex<Option<Result<Vec<(usize, Drawn)>>>>> =
            done.into_iter().map(std::sync::Mutex::new).collect();
        std::thread::scope(|sc| {
            for _ in 0..self.workers.max(1).min(jobs.len().max(1)) {
                let token = token.clone();
                let (prepared, results, next, work) = (&prepared, &results, &next, &work);
                sc.spawn(move || {
                    crate::tools::cancellable(token, || loop {
                        let k = next.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
                        if k >= prepared.len() {
                            break;
                        }
                        let Some((ns, cmd, t)) = &prepared[k] else { continue };
                        let r = (|| -> Result<Vec<(usize, Drawn)>> {
                            crate::tools::check_cancelled()?;
                            let (rc, out, err) = runner.run(cmd, Some(work), *t)?;
                            if rc != 0 || out.len() < size * ns.len() {
                                return failed_tool("ffmpeg could not render a subtitle".into(), &err);
                            }
                            Ok(ns.iter().enumerate().map(|(k, &n)| {
                                let (c, x, y) = quantise(&out[k * size..(k + 1) * size], w, h);
                                (n, (c, x, y, None))
                            }).collect())
                        })();
                        *results[k].lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some(r);
                    })
                });
            }
        });
        let mut out: Vec<Option<Drawn>> = vec![None; cues.len()];
        for r in results {
            for (n, d) in r.into_inner().unwrap().unwrap_or(Ok(vec![]))? {
                out[n] = Some(d);
            }
        }
        Ok(out.into_iter().map(|d| d.unwrap_or((None, 0, 0, None))).collect())
    }

    /// draw_all(cues, base, position, text, picture, workers) as the
    /// Blu-ray subtitles call it: `text(n, rgba)` for a text cue (drawn in
    /// groups), `picture(n, cue)` for an image script's picture, side by
    /// side in `workers` threads; the first failure in the jobs' order is
    /// raised (step 10b, §436)
    pub fn draw_each<T: Send>(
        &self,
        cues: &[Cue],
        base: &str,
        position: &str,
        text: &(dyn Fn(usize, &[u8]) -> Result<T> + Sync),
        picture: &dyn Fn(usize, &Cue) -> Result<T>,
    ) -> Result<Vec<Option<T>>> {
        // (the pictures read here, one by one, before the text runs that go
        // side by side; the jobs keep Python's order for the first failure)
        enum Job<T> {
            Pic(Mutex<Option<Result<T>>>, usize),
            Text(Vec<usize>, Result<(Vec<String>, f64)>),
        }
        use std::sync::Mutex;
        let mut jobs: Vec<Job<T>> = vec![];
        for (n, c) in cues.iter().enumerate() {
            if c.image.is_some() {
                jobs.push(Job::Pic(Mutex::new(Some(picture(n, c))), n));
            }
        }
        let texts: Vec<usize> = cues.iter().enumerate().filter(|(_, c)| c.image.is_none()).map(|(n, _)| n).collect();
        for ns in self.text_batches(cues, &texts, self.workers) {
            let items: Vec<(&Cue, String, String)> =
                ns.iter().map(|&n| (&cues[n], format!("{base}_{n:05}"), position.to_string())).collect();
            let cmd = self.many_cmd(&items);
            jobs.push(Job::Text(ns, cmd));
        }
        let size = (self.disc.width * self.disc.height * 4) as usize;
        let token = crate::tools::current_token();
        let next = std::sync::atomic::AtomicUsize::new(0);
        let results: Vec<std::sync::Mutex<Option<Result<Vec<(usize, T)>>>>> =
            jobs.iter().map(|_| std::sync::Mutex::new(None)).collect();
        let (runner, work) = (self.runner, self.work.clone());
        std::thread::scope(|sc| {
            for _ in 0..self.workers.max(1).min(jobs.len().max(1)) {
                let token = token.clone();
                let (jobs, results, next, work) = (&jobs, &results, &next, &work);
                sc.spawn(move || {
                    crate::tools::cancellable(token, || loop {
                        let k = next.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
                        if k >= jobs.len() {
                            break;
                        }
                        let r = match &jobs[k] {
                            Job::Pic(r, n) => match r.lock().unwrap_or_else(std::sync::PoisonError::into_inner).take() {
                                Some(r) => r.map(|v| vec![(*n, v)]),
                                None => Ok(vec![]),
                            },
                            Job::Text(ns, cmd) => (|| -> Result<Vec<(usize, T)>> {
                                let (cmd, t) = match cmd {
                                    Ok(c) => c,
                                    Err(e) => return Err(e.clone()),
                                };
                                crate::tools::check_cancelled()?;
                                let (rc, out, err) = runner.run(cmd, Some(work), *t)?;
                                if rc != 0 || out.len() < size * ns.len() {
                                    return failed_tool("ffmpeg could not render a subtitle".into(), &err);
                                }
                                ns.iter().enumerate().map(|(k, &n)| Ok((n, text(n, &out[k * size..(k + 1) * size])?))).collect()
                            })(),
                        };
                        *results[k].lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Some(r);
                    })
                });
            }
        });
        let mut out: Vec<Option<T>> = (0..cues.len()).map(|_| None).collect();
        for r in results {
            for (n, d) in r.into_inner().unwrap().unwrap_or(Ok(vec![]))? {
                out[n] = Some(d);
            }
        }
        Ok(out)
    }

    /// render_picture(cue, base, position): an image script's picture in
    /// its own colours, at most three besides transparent
    pub fn render_picture(&self, cue: &Cue, position: &str) -> Result<Drawn> {
        let (w, h) = (self.disc.width, self.disc.height);
        let rgba = self.image_rgba(cue, position)?;
        let Some((idx, cw, ch, x, y, colours)) = reduce_colours(&rgba, w, h, 3, true, None) else {
            return Ok((None, 0, 0, None));
        };
        let canvas = png4::Canvas { width: cw, height: ch, pixels: idx };
        let mut pal = vec![[0, 0, 0, 0]];
        pal.extend(colours.iter().cloned());
        while pal.len() < 4 {
            pal.push([0, 0, 0, 0]);
        }
        Ok((Some(canvas), x, y, Some(pal)))
    }

    /// read_picture(path): (width, height, RGBA bytes)
    pub fn read_picture(&self, path: &str) -> Result<(i64, i64, Vec<u8>)> {
        let not = || oncemore("ProjectError", format!("{path}: not a picture ffmpeg can read"), vec![]);
        let cmd: Vec<String> = [&self.ffprobe as &str, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height", "-of", "json", path]
            .iter()
            .map(|x| x.to_string())
            .collect();
        let (_, out, _) = self.runner.run(&cmd, None, 120.0)?;
        let text = String::from_utf8_lossy(&out).into_owned();
        let Ok(v) = crate::json::parse(&text) else { return not() };
        let Some(st) = v.get("streams").and_then(Json::as_arr).and_then(|a| a.first()).cloned() else {
            return not();
        };
        let dim = |k: &str| -> Option<i64> {
            match st.get(k)? {
                Json::Int(i) => Some(*i),
                Json::Float(f) => Some(f.trunc() as i64),
                Json::Str(s) => py::int_text(s).ok()?.parse().ok(),
                Json::Bool(b) => Some(*b as i64),
                _ => None,
            }
        };
        let (Some(pw), Some(ph)) = (dim("width"), dim("height")) else { return not() };
        let cmd: Vec<String> = [&self.ffmpeg as &str, "-hide_banner", "-nostdin", "-v", "error", "-i", path, "-frames:v",
                                "1", "-f", "rawvideo", "-pix_fmt", "rgba", "pipe:1"]
            .iter()
            .map(|x| x.to_string())
            .collect();
        let (rc, out, _) = self.runner.run(&cmd, None, 300.0)?;
        let need = (pw * ph * 4).max(0) as usize;
        if rc != 0 || out.len() < need {
            return not();
        }
        Ok((pw, ph, out[..need].to_vec()))
    }

    /// image_rgba(cue, position): the picture on a transparent frame
    pub fn image_rgba(&self, cue: &Cue, position: &str) -> Result<Vec<u8>> {
        crate::tools::check_cancelled()?;
        let (fw_, fh_) = (self.disc.width, self.disc.height);
        let image = cue.image.clone().unwrap_or_default();
        let (pw, ph, rgba) = self.read_picture(&image)?;
        let opaque = rgba.iter().skip(3).step_by(4).all(|a| *a == 255);
        let mut chain = vec!["format=rgba".to_string()];
        if opaque && rgba.len() >= 3 {
            chain.push(format!("colorkey=0x{:02x}{:02x}{:02x}:0.01:0", rgba[0], rgba[1], rgba[2]));
        }
        let (w, h) = (fw_, fh_);
        if let Some([left, top, right, bottom]) = cue.area {
            let (fw, fh) = if right > 720 || bottom > 576 {
                (1920, 1080)
            } else {
                (720, if self.disc.standard == "PAL" { 576 } else { 480 })
            };
            let r = |v: f64| py::round_i(v);
            let x = (w - 2).min(r(left as f64 * w as f64 / fw as f64));
            let y = (h - 2).min(r(top as f64 * h as f64 / fh as f64));
            let aw = 2.max((w - x).min(r((right - left) as f64 * w as f64 / fw as f64)));
            let ah = 2.max((h - y).min(r((bottom - top) as f64 * h as f64 / fh as f64)));
            chain.push(format!("scale={aw}:{ah}:flags=bicubic"));
            chain.push(format!("pad={w}:{h}:{x}:{y}:color=black@0.0"));
        } else if [480, 576, 720, 1080].contains(&ph) && pw >= ph {
            chain.push(format!("scale={w}:{h}:flags=bicubic"));
        } else {
            let sw0 = 2.max(py::round_i(pw as f64 * w as f64 / self.dw as f64));
            let k = py::min2(py::min2(1.0, (w - 8) as f64 / sw0 as f64), (h - 8) as f64 / ph as f64);
            let (sw, sh) = (2.max(py::round_i(sw0 as f64 * k)), 2.max(py::round_i(ph as f64 * k)));
            let margin = N::of(need(&self.style, "margin")?);
            let top = cue.position.as_deref().unwrap_or(position) == "top";
            let y = if top { margin.min(N::I(h - sh)) } else { N::I(0).max(N::I(h).sub(margin).sub(N::I(sh))) };
            chain.push(format!("scale={sw}:{sh}:flags=bicubic"));
            chain.push(format!("pad={w}:{h}:{}:{}:color=black@0.0", (w - sw).div_euclid(2), y.text()));
        }
        let cmd: Vec<String> = [&self.ffmpeg as &str, "-hide_banner", "-nostdin", "-v", "error", "-i", &image, "-vf",
                                &chain.join(","), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "pipe:1"]
            .iter()
            .map(|x| x.to_string())
            .collect();
        let (rc, out, err) = self.runner.run(&cmd, None, 300.0)?;
        let size = (w * h * 4) as usize;
        if rc != 0 || out.len() < size {
            return failed_tool(format!("ffmpeg could not read {}", crate::pypath::basename(&image)), &err);
        }
        Ok(out[..size].to_vec())
    }

    /// stream_xml(cues, lang, index, position, color, forced): every cue
    /// drawn and the spumux XML of the stream written; its path
    pub fn stream_xml(&mut self, cues: &[Cue], lang: &str, index: i64, position: &str, color: Option<&str>, forced: bool)
        -> Result<String> {
        let base = format!("sub{index}_{lang}");
        let results = self.draw_all(cues, &base, position)?;
        let st = self.style.clone();
        let palette = |fill: &str| -> Result<Vec<Rgba>> {
            let outline = need(&st, "outline")?.to_str();
            Ok(vec![[0, 0, 0, 0], png4::parse_color(fill)?, png4::parse_color(&outline)?, mix(fill, &outline)?])
        };
        let mut lines = vec![format!("<subpictures format=\"{}\">", self.disc.standard), "  <stream>".to_string()];
        for (n, cue) in cues.iter().enumerate() {
            let (canvas, x, y, own) = &results[n];
            let Some(canvas) = canvas else { continue };
            let name = format!("{base}_{n:05}.png");
            let colours = match own {
                Some(p) => p.clone(),
                None => {
                    let fill = cue
                        .color
                        .as_deref()
                        .or(color)
                        .or(cue.style_color.as_deref())
                        .map(str::to_string)
                        .unwrap_or_else(|| st.get("color").map(Json::to_str).unwrap_or_default());
                    if cue.color.is_none() && color.is_none() && cue.style_color.is_none() && st.get("color").is_none() {
                        return crate::errors::key_error(&Json::str("color"));
                    }
                    palette(&fill)?
                }
            };
            for c in &colours {
                if c[3] != 0 && !self.colours.contains(c) {
                    self.colours.push(*c);
                }
            }
            let pal: Vec<Vec<i64>> = colours.iter().map(|c| c.to_vec()).collect();
            let png = png4::encode(canvas, &pal, None, self.py312)?;
            pyos::write(&crate::build::join(&self.work, &name), &png)?;
            lines.push(format!(
                "    <spu start=\"{}\" end=\"{}\" image={} xoffset=\"{x}\" yoffset=\"{y}\"{}/>",
                ts(cue.start),
                ts(cue.end),
                quoteattr(&name),
                if forced { " force=\"yes\"" } else { "" }
            ));
        }
        lines.extend(["  </stream>".to_string(), "</subpictures>".to_string(), String::new()]);
        let path = crate::build::join(&self.work, &format!("{base}.spumux.xml"));
        pyos::write(&path, lines.join("\n").as_bytes())?;
        Ok(path)
    }
}

/// xml.sax.saxutils.quoteattr(data)
pub fn quoteattr(data: &str) -> String {
    let d = data.replace('&', "&amp;").replace('>', "&gt;").replace('<', "&lt;");
    let d = d.replace('\n', "&#10;").replace('\r', "&#13;").replace('\t', "&#9;");
    if d.contains('"') {
        if d.contains('\'') {
            format!("\"{}\"", d.replace('"', "&quot;"))
        } else {
            format!("'{d}'")
        }
    } else {
        format!("\"{d}\"")
    }
}

/// Python's divmod of two floats
fn fdivmod(x: f64, y: f64) -> (f64, f64) {
    let mut m = x % y;
    let mut div = (x - m) / y;
    if m != 0.0 {
        if (y < 0.0) != (m < 0.0) {
            m += y;
            div -= 1.0;
        }
    } else {
        m = 0.0f64.copysign(y);
    }
    let fl = if div != 0.0 {
        let mut f = div.floor();
        if div - f > 0.5 {
            f += 1.0;
        }
        f
    } else {
        0.0f64.copysign(x / y)
    };
    (fl, m)
}

/// _ts(t): h:mm:ss.mmm
pub fn ts(t: f64) -> String {
    let (h, rem) = fdivmod(t, 3600.0);
    let (m, s) = fdivmod(rem, 60.0);
    format!("{}:{:02}:{:0>6}", h.trunc() as i64, m.trunc() as i64, py::fixed(s, 3))
}

fn mix(a: &str, b: &str) -> Result<Rgba> {
    let (ca, cb) = (png4::parse_color(a)?, png4::parse_color(b)?);
    Ok([(ca[0] + cb[0]).div_euclid(2), (ca[1] + cb[1]).div_euclid(2), (ca[2] + cb[2]).div_euclid(2), 255])
}

/// The crop of the visible pixels (`vis`): (x0, y0, w, h) of reduce_colours
/// and quantise, or None.
fn crop(vis: &[u8], w: i64, h: i64) -> Option<(i64, i64, i64, i64)> {
    let first = vis.iter().position(|v| *v == 1)? as i64;
    let last = vis.iter().rposition(|v| *v == 1)? as i64;
    let (mut y0, y1) = (first / w, last / w);
    let (mut x0, mut x1) = (w, -1i64);
    for yy in y0..=y1 {
        let row = &vis[(yy * w) as usize..((yy + 1) * w) as usize];
        if let Some(a) = row.iter().position(|v| *v == 1) {
            let b = row.iter().rposition(|v| *v == 1).unwrap();
            x0 = x0.min(a as i64);
            x1 = x1.max(b as i64);
        }
    }
    x0 -= x0 % 2;
    y0 -= y0 % 2;
    let (cw, ch) = (x1 - x0 + 1, y1 - y0 + 1);
    Some((x0, y0, (cw + cw % 2).min(w - x0), (ch + ch % 2).min(h - y0)))
}

/// reduce_colours(rgba, W, H, most, even, alpha_steps): (index bytes, w,
/// h, x, y, colours), None when nothing shows
#[allow(clippy::type_complexity)]
pub fn reduce_colours(rgba: &[u8], w: i64, h: i64, most: usize, even: bool, alpha_steps: Option<i64>)
    -> Option<(Vec<u8>, i64, i64, i64, i64, Vec<Rgba>)> {
    let alpha: Vec<u8> = rgba.iter().skip(3).step_by(4).copied().collect();
    let edge = if alpha_steps.is_none() { 96 } else { 16 };
    let vis: Vec<u8> = alpha.iter().map(|a| u8::from(*a >= edge)).collect();
    let first = vis.iter().position(|v| *v == 1)? as i64;
    let last = vis.iter().rposition(|v| *v == 1).unwrap() as i64;
    let (mut y0, y1) = (first / w, last / w);
    let (mut x0, mut x1) = (w, -1i64);
    for yy in y0..=y1 {
        let row = &vis[(yy * w) as usize..((yy + 1) * w) as usize];
        if let Some(a) = row.iter().position(|v| *v == 1) {
            let b = row.iter().rposition(|v| *v == 1).unwrap();
            x0 = x0.min(a as i64);
            x1 = x1.max(b as i64);
        }
    }
    if even {
        x0 -= x0 % 2;
        y0 -= y0 % 2;
    }
    let (mut cw, mut ch) = (x1 - x0 + 1, y1 - y0 + 1);
    if even {
        cw = (cw + cw % 2).min(w - x0);
        ch = (ch + ch % 2).min(h - y0);
    }
    let mut pixels: Vec<Option<Rgba>> = vec![];
    for yy in y0..y0 + ch {
        for xx in x0..x0 + cw {
            let i = (yy * w + xx) as usize;
            if vis[i] == 0 {
                pixels.push(None);
                continue;
            }
            let j = 4 * i;
            let a = match alpha_steps {
                None => 255,
                Some(st) => {
                    let q = py::round_i(alpha[i] as f64 * (st - 1) as f64 / 255.0);
                    255.min(py::round_i(q as f64 * 255.0 / (st - 1) as f64))
                }
            };
            pixels.push(Some([rgba[j] as i64, rgba[j + 1] as i64, rgba[j + 2] as i64, a]));
        }
    }
    // Counter.most_common: by count, the first seen first among equals
    let mut counts: Vec<(Rgba, usize)> = vec![];
    let mut at: HashMap<Rgba, usize> = HashMap::new();
    for p in pixels.iter().flatten() {
        match at.get(p) {
            Some(&k) => counts[k].1 += 1,
            None => {
                at.insert(*p, counts.len());
                counts.push((*p, 1));
            }
        }
    }
    let mut order: Vec<usize> = (0..counts.len()).collect();
    order.sort_by(|a, b| counts[*b].1.cmp(&counts[*a].1));
    let keep: Vec<Rgba> = order.iter().take(most).map(|k| counts[*k].0).collect();
    let mut index: HashMap<Rgba, u8> = keep.iter().enumerate().map(|(k, c)| (*c, k as u8 + 1)).collect();
    let mut idx = Vec::with_capacity(pixels.len());
    for p in &pixels {
        let Some(c) = p else {
            idx.push(0);
            continue;
        };
        if let Some(k) = index.get(c) {
            idx.push(*k);
            continue;
        }
        let dist = |k: usize| -> i64 { (0..4).map(|q| (c[q] - keep[k][q]).pow(2)).sum() };
        let mut best = 0;
        for k in 1..keep.len() {
            if dist(k) < dist(best) {
                best = k;
            }
        }
        index.insert(*c, best as u8 + 1);
        idx.push(best as u8 + 1);
    }
    Some((idx, cw, ch, x0, y0, keep))
}

/// quantise(rgba, W, H): the 2-bit canvas cropped to what shows, and its place
pub fn quantise(rgba: &[u8], w: i64, h: i64) -> (Option<png4::Canvas>, i64, i64) {
    let vis: Vec<u8> = rgba.iter().skip(3).step_by(4).map(|a| u8::from(*a >= 96)).collect();
    let Some((x0, y0, cw, ch)) = crop(&vis, w, h) else {
        return (None, 0, 0);
    };
    let mut px = vec![0u8; (cw * ch) as usize];
    for yy in 0..ch {
        let base = (y0 + yy) * w + x0;
        for xx in 0..cw {
            let i = (base + xx) as usize;
            if vis[i] == 0 {
                continue;
            }
            let j = 4 * i;
            let lum = (rgba[j] as i64 * 299 + rgba[j + 1] as i64 * 587 + rgba[j + 2] as i64 * 114) / 1000;
            px[(yy * cw + xx) as usize] = if lum >= 170 { 1 } else if lum <= 85 { 2 } else { 3 };
        }
    }
    (Some(png4::Canvas { width: cw, height: ch, pixels: px }), x0, y0)
}

// -- the mux ------------------------------------------------------------------------------

fn vt<T>(r: vtskit::errors::Result<T>) -> Result<T> {
    crate::videots::vt(r)
}

/// _seconds(ts): seconds of h:mm:ss.mmm
fn seconds_of(t: &str) -> Result<f64> {
    let p: Vec<&str> = t.split(':').collect();
    if p.len() != 3 {
        return value_error(format!(
            "{} values to unpack (expected 3)",
            if p.len() > 3 { "too many" } else { "not enough" }
        ));
    }
    Ok((int_of(p[0])? * 3600 + int_of(p[1])? * 60) as f64 + py::float_of(p[2])?)
}

/// _short_pad(size): a unit that leaves its last pack 1 to 5 bytes short
pub fn short_pad(size: usize) -> bool {
    let sector = vtskit::ps::SECTOR as i64;
    let (first, rest) = (sector - 14 - 6 - 8 - 1, sector - 14 - 6 - 3 - 1);
    let size = size as i64;
    let left = if size <= first {
        first - size
    } else {
        let r = (size - first) % rest;
        if r != 0 { rest - r } else { 0 }
    };
    0 < left && left < 6
}

/// _encodable(cue, H): the cue as vtskit can put it in the stream
fn encodable(mut cue: vtskit::subtitles::Cue, h: i64) -> Result<vtskit::subtitles::Cue> {
    for _ in 0..16 {
        let size = match vtskit::subtitles::unit(&cue) {
            Ok(u) => u.len(),
            Err(e) => {
                let at = ts(cue.start.f());
                let m = crate::videots::vt::<()>(Err(e)).unwrap_err();
                let msg = m.message.split('\0').next().unwrap_or("").to_string();
                return oncemore(
                    "OncemoreError",
                    format!("the subtitle at {at} cannot be encoded: {msg}"),
                    vec![
                        ("hint", Json::str("Make the subtitles smaller (subtitle_style.size) or the cue shorter.")),
                        ("code", Json::str("subtitle_too_big")),
                        ("params", Json::Obj(vec![("at".into(), Json::Str(at))])),
                    ],
                );
            }
        };
        if !short_pad(size) {
            return Ok(cue);
        }
        let p = &cue.picture;
        let blank = vec![0u8; p.width as usize];
        let mut px = p.pixels.clone();
        if cue.y + p.height < h {
            px.extend(blank);
        } else {
            let mut b = blank;
            b.extend(px);
            px = b;
            cue.y -= 1;
        }
        cue.picture = vt(vtskit::spu::Overlay::new(p.width, p.height + 1, px))?;
    }
    Ok(cue)
}

/// mux_streams(title_mpg, stream_xmls, work, standard): (the muxed .mpg,
/// the title's subpicture palette as [Y, Cr, Cb] in order of first use)
pub fn mux_streams(title_mpg: &str, stream_xmls: &[String], standard: &str) -> Result<(String, Vec<[i64; 3]>)> {
    let r = res();
    let mut palette: Vec<(i64, i64, i64)> = vec![];
    let mut streams: Vec<(i64, Vec<vtskit::subtitles::Cue>)> = vec![];
    for (i, xml) in stream_xmls.iter().enumerate() {
        let text = std::fs::read(xml).map_err(|e| crate::pypath::os_error(&e, xml))?;
        let text = match String::from_utf8(text) {
            Ok(t) => t,
            Err(_) => return raise("UnicodeDecodeError", format!("'utf-8' codec can't decode the file {xml}")),
        };
        let s = chars(&text);
        let mut cues = vec![];
        for m in r.spu_tag.find_iter(&s) {
            let inner = group(&s, &m, 1).unwrap_or_default();
            let mut attrs: Vec<(String, String)> = vec![];
            for kv in r.attr.findall_groups(&inner) {
                match attrs.iter_mut().find(|(k, _)| *k == kv[0]) {
                    Some(e) => e.1 = kv[1].clone(),
                    None => attrs.push((kv[0].clone(), kv[1].clone())),
                }
            }
            let a = |k: &str| -> Result<String> {
                match attrs.iter().find(|(x, _)| x == k) {
                    Some((_, v)) => Ok(v.clone()),
                    None => crate::errors::key_error(&Json::str(k)),
                }
            };
            let png = crate::build::join(&crate::build::dirname(xml), &a("image")?);
            let data = std::fs::read(&png).map_err(|e| crate::pypath::os_error(&e, &png))?;
            let (canvas, colours) = png4::read(&data)?;
            let (mut codes, mut contrasts) = (vec![0i64; 4], vec![0i64; 4]);
            for (k, c) in colours.iter().take(4).enumerate() {
                if c[3] != 0 {
                    let rgb = (c[0] as i64, c[1] as i64, c[2] as i64);
                    let e = match palette.iter().position(|x| *x == rgb) {
                        Some(e) => e,
                        None => {
                            palette.push(rgb);
                            palette.len() - 1
                        }
                    };
                    codes[k] = e as i64;
                    contrasts[k] = (c[3] >> 4) as i64;
                }
            }
            let picture = vt(vtskit::spu::Overlay::new(canvas.width, canvas.height, canvas.pixels.clone()))?;
            let mut cue = vtskit::subtitles::Cue::new(
                vtskit::py::Num::Float(seconds_of(&a("start")?)?),
                vtskit::py::Num::Float(seconds_of(&a("end")?)?),
                picture,
                int_of(&a("xoffset")?)?,
                int_of(&a("yoffset")?)?,
            );
            cue.colours = codes;
            cue.contrasts = contrasts;
            cue.forced = attrs.iter().any(|(k, v)| k == "force" && v == "yes");
            cues.push(cue);
        }
        streams.push((i as i64, cues));
    }
    if palette.len() > 16 {
        return oncemore(
            "ProjectError",
            "media check failed",
            vec![(
                "issues",
                Json::Arr(vec![Json::Obj(vec![
                    ("path".into(), Json::str("titles")),
                    (
                        "message".into(),
                        Json::Str(format!("the subtitles use {} subpicture colours (a DVD title has 16)", palette.len())),
                    ),
                ])]),
            )],
        );
    }
    let h = if standard == "PAL" { 576 } else { 480 };
    let mut ready = vec![];
    for (i, cues) in streams {
        ready.push((i, cues.into_iter().map(|c| encodable(c, h)).collect::<Result<Vec<_>>>()?));
    }
    let out = crate::pypath::splitext(title_mpg).0 + ".subs.mpg";
    let data = vt(vtskit::mapped::read(title_mpg))?;
    let f = std::fs::File::create(&out).map_err(|e| crate::pypath::os_error(&e, &out))?;
    let mut w = std::io::BufWriter::new(f);
    vt(vtskit::subtitles::mux(&data, &ready, vtskit::py::Num::Float(vtskit::subtitles::LEAD),
                              &mut vtskit::subtitles::Out::File(&mut w, &out)))?;
    std::io::Write::flush(&mut w).map_err(|e| crate::pypath::os_error(&e, &out))?;
    let mut pal = vec![];
    for (r_, g, b) in palette {
        let y = crate::videots::ycc(&format!("#{r_:02X}{g:02X}{b:02X}"))?;
        pal.push([y[0], y[1], y[2]]);
    }
    Ok((out, pal))
}

#[cfg(test)]
mod port_tests {
    use super::*;

    #[test]
    fn reads_subrip_and_ass() {
        let c = parse_srt("1\n00:00:01,000 --> 00:00:02,5\n{\\an8}<i>Hi</i>\n\n2\n00:00:02,000 --> 00:00:03,000\nyo\n", false).unwrap();
        assert_eq!(c.len(), 2);
        assert_eq!(c[0].position.as_deref(), Some("top"));
        assert_eq!(c[0].end, 2.0);
        assert_eq!(c[0].lines, vec!["Hi"]);
        let a = parse_ass("[Events]\nFormat: Layer, Start, End, Style, Text\nDialogue: 0,0:00:01.00,0:00:02.00,Default,{\\c&H0000FF&}a\\Nb\n").unwrap();
        assert_eq!(a[0].lines, vec!["a", "b"]);
        assert_eq!(a[0].color.as_deref(), Some("#FF0000"));
        assert_eq!(ts(3725.5), "1:02:05.500");
        assert_eq!(quoteattr("a\"b"), "'a\"b'");
        assert!(short_pad(2015) && !short_pad(2019));
    }
}
