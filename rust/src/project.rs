//! The pure calculations of oncemore.project: times and frames, the key
//! frames a chapter needs, bit rates, actions, names on one line, the
//! limits of each format, and the layout of a generated chapter menu.
//! (build_project, the project model itself, is not ported yet.)

use crate::errors::{key_error, raise, value_error, Result};
use crate::json::{self, Json};
use crate::py::{self, Num};
use crate::regex::Regex;
use crate::unicode;

pub const DVD_AUDIO_TRACKS: i64 = 8;
/// bdmvkit.formats.MAX_AUDIO_TRACKS (the vendored bdmvkit crate, §415)
pub const BD_AUDIO_TRACKS: i64 = bdmvkit::formats::MAX_AUDIO_TRACKS as i64;
pub const DVD_TITLES: i64 = 99;
pub const DVD_CHAPTERS: i64 = 99;
/// bdmvkit.plan.MAX_TITLES and MAX_CHAPTERS (the crate's)
pub const BD_TITLES: i64 = bdmvkit::plan::MAX_TITLES as i64;
pub const BD_CHAPTERS: i64 = bdmvkit::plan::MAX_CHAPTERS as i64;

pub const BUTTON_PAD: i64 = 12;

/// A title's angles besides its source: a DVD's angle block has 2 to 9
/// cells, so 8 more; a Blu-ray's play item, bdmvkit.formats.MAX_ANGLES
/// (255 with the source) less one (§404).
pub const DVD_ANGLES: i64 = 8;
pub const BD_ANGLES: i64 = bdmvkit::formats::MAX_ANGLES as i64 - 1;

/// angle_limit(fmt): 254 on a Blu-ray, 8 otherwise (an AVCHD card and the
/// web version are checked as a DVD).
pub fn angle_limit(fmt: &str) -> i64 {
    if fmt == "bluray" || fmt == "uhd" {
        BD_ANGLES
    } else {
        DVD_ANGLES
    }
}

pub fn title_limit(fmt: &str) -> i64 {
    if fmt == "bluray" || fmt == "uhd" {
        BD_TITLES
    } else {
        DVD_TITLES
    }
}

pub fn chapter_limit(fmt: &str) -> i64 {
    if fmt == "bluray" || fmt == "uhd" {
        BD_CHAPTERS
    } else {
        DVD_CHAPTERS
    }
}

pub fn audio_track_limit(fmt: &str) -> i64 {
    if fmt == "bluray" || fmt == "uhd" {
        BD_AUDIO_TRACKS
    } else {
        DVD_AUDIO_TRACKS
    }
}

/// a chapter menu's pictures a page -> (columns, rows) (DECISIONS §157)
pub fn chapter_grids(per_page: i64) -> Option<(i64, i64)> {
    Some(match per_page {
        1 => (1, 1),
        2 => (2, 1),
        3 => (3, 1),
        4 => (2, 2),
        5 | 6 => (3, 2),
        7 | 8 => (4, 2),
        9 => (3, 3),
        10..=12 => (4, 3),
        _ => return None,
    })
}

fn time_re() -> &'static Regex {
    static RE: std::sync::OnceLock<Regex> = std::sync::OnceLock::new();
    RE.get_or_init(|| Regex::new(r"([0-9]+:){0,2}[0-9]+(\.[0-9]+)?").unwrap())
}

/// parse_time(value): seconds from a number or "HH:MM:SS[.mmm]" / "MM:SS" / "SS".
pub fn parse_time(value: &Json) -> Result<f64> {
    match value {
        Json::Bool(_) => return value_error("time must be a number or string"),
        Json::Int(_) | Json::Big(_) | Json::Float(_) => {
            if py::json_lt(value, &Json::Int(0)) {
                return value_error("time must not be negative");
            }
            return py::to_float(value);
        }
        _ => {}
    }
    let text = value.to_str();
    let s = unicode::strip(&text);
    if !time_re().fullmatch(s) {
        return value_error(format!("invalid time {}", value.repr()));
    }
    let parts: Vec<f64> = s.split(':').map(|p| p.parse::<f64>().unwrap()).collect();
    let mut secs = 0.0;
    for p in &parts {
        secs = secs * 60.0 + p;
    }
    if parts.len() > 1 && parts[1..].iter().any(|p| *p >= 60.0) {
        return value_error(format!(
            "invalid time {}: minutes/seconds must be < 60",
            value.repr()
        ));
    }
    if !secs.is_finite() {
        // (digits past what a float holds read as infinity: §397)
        return value_error(format!(
            "invalid time {}: too large for a number of seconds (at most about 1.8e308)",
            Json::str(&shown(s, 40)).repr()
        ));
    }
    Ok(secs)
}

/// _shown(text): a value as a message shows it, a long one cut, with its length.
pub fn shown(text: &str, most: usize) -> String {
    let c: Vec<char> = text.chars().collect();
    if c.len() <= most {
        text.to_string()
    } else {
        format!(
            "{}\u{2026} ({} characters)",
            c[..most - 10].iter().collect::<String>(),
            c.len()
        )
    }
}

/// format_time(seconds): "H:MM:SS.mmm". A time near the largest float is
/// infinite in ms: its whole seconds are taken instead (§397); integers of
/// any size are worked out exactly, as Python's are.
pub fn format_time(seconds: &Json) -> Result<String> {
    let ms: String = match seconds {
        Json::Int(i) => (*i as i128 * 1000).to_string(),
        Json::Bool(b) => (*b as i128 * 1000).to_string(),
        Json::Big(t) => {
            // (math.isfinite() of an int converts it to a float)
            let ms = format!("{t}000");
            py::to_float(&Json::int_text(&ms))?;
            ms
        }
        Json::Float(x) => {
            let ms = x * 1000.0;
            if ms.is_finite() {
                py::integral_text(ms.round_ties_even())
            } else {
                match py::float_to_int(*x)? {
                    Json::Int(0) => "0".to_string(),
                    v => format!("{}000", v.to_str()),
                }
            }
        }
        _ => return raise("TypeError", "format_time takes a number"),
    };
    let (h, rem) = py::divmod_text(&ms, 3_600_000);
    let (m, rem) = (rem / 60_000, rem % 60_000);
    let (s, ms) = (rem / 1000, rem % 1000);
    Ok(format!("{h}:{m:02}:{s:02}.{ms:03}"))
}

fn rate(fps: &[Json]) -> Result<f64> {
    let (num, den) = (fps[0].f(), fps[1].f());
    if den == 0.0 {
        return raise(
            "ZeroDivisionError",
            if fps[0].is_int() && fps[1].is_int() {
                "division by zero"
            } else {
                "float division by zero"
            },
        );
    }
    Ok(num / den)
}

/// gop_limits(fps): (max GOP length, min VOBU length) in frames.
pub fn gop_limits(fps: &[Json]) -> Result<(i64, i64)> {
    let rate = rate(fps)?;
    Ok(if rate < 24.5 {
        (14, 10)
    } else if rate > 26.0 {
        (18, 12)
    } else {
        (15, 10)
    })
}

/// keyframe_plan(chapter_frames, fps): the frames that must be I-frames.
pub fn keyframe_plan(chapter_frames: &[i64], fps: &[Json]) -> Result<Vec<i64>> {
    let (gop, minimum) = gop_limits(fps)?;
    let mut keys: Vec<i64> = Vec::new();
    let mut prev = 0;
    for &c in chapter_frames {
        if c <= 0 {
            continue;
        }
        keys.push(c);
        let seg = c - prev;
        let rem = py::modulo(seg, gop)?;
        if rem != 0 && rem < minimum {
            let mut m = 1;
            while gop * m + rem <= seg {
                let total = gop * m + rem;
                let n = -py::floordiv(-total, gop)?;
                if total / n >= minimum {
                    let sizes: Vec<i64> = (0..n)
                        .map(|i| total / n + if i < total % n { 1 } else { 0 })
                        .collect();
                    let mut pos = c;
                    for size in sizes[1..].iter().rev() {
                        pos -= size;
                        keys.push(pos);
                    }
                    break;
                }
                m += 1;
            }
        }
        prev = c;
    }
    keys.sort();
    keys.dedup();
    Ok(keys)
}

/// t * num / den as Python works it out (an int product exact).
fn times_rate(t: &Json, num: &Json, den: &Json) -> f64 {
    let prod = match (t, num) {
        (Json::Int(a), Json::Int(b)) => (*a as i128 * *b as i128) as f64,
        (Json::Bool(a), Json::Int(b)) => (*a as i128 * *b as i128) as f64,
        _ => t.f() * num.f(),
    };
    prod / den.f()
}

/// frame_at(t, fps): the first frame that starts at or after t seconds.
pub fn frame_at(t: &Json, fps: &[Json]) -> Result<Json> {
    if fps[1].f() == 0.0 {
        let ints = (t.is_int() || matches!(t, Json::Bool(_))) && fps[0].is_int() && fps[1].is_int();
        return raise(
            "ZeroDivisionError",
            if ints {
                "division by zero"
            } else {
                "float division by zero"
            },
        );
    }
    let x = times_rate(t, &fps[0], &fps[1]) - 1e-3;
    py::float_to_int(x.ceil())
}

fn frame_at_i(t: &Json, fps: &[Json]) -> Result<i64> {
    match frame_at(t, fps)? {
        Json::Int(i) => Ok(i),
        _ => raise(
            "OverflowError",
            "a frame number this large is not taken by this port",
        ),
    }
}

/// Python's list index (negative from the end).
fn index<T: Clone>(items: &[T], k: i64) -> Result<T> {
    let n = items.len() as i64;
    let i = if k < 0 { k + n } else { k };
    if i < 0 || i >= n {
        return raise("IndexError", "list index out of range");
    }
    Ok(items[i as usize].clone())
}

/// thumb_time(chapters, k, offset, end): when a chapter's thumbnail is grabbed.
pub fn thumb_time(chapters: &[Num], k: i64, offset: Num, end: Option<Num>) -> Result<Num> {
    let start = index(chapters, k)?;
    let nxt = if k + 1 < chapters.len() as i64 {
        index(chapters, k + 1)?
    } else if let Some(e) = end.filter(|e| start.lt(*e)) {
        e
    } else {
        start.add(Num::Float(2.0).mul(Num::Float(1.0).max(offset)))
    };
    let half = Num::Float(nxt.sub(start).f() / 2.0);
    Ok(start.add(offset.min(half)))
}

/// chapter_points(chapters, fps): (key frame times, authoring times).
pub fn chapter_points(chapters: &[Json], fps: &[Json]) -> Result<(Vec<f64>, Vec<f64>)> {
    let frames: Result<Vec<i64>> = chapters.iter().map(|t| frame_at_i(t, fps)).collect();
    let frames = frames?;
    let (num, den) = (&fps[0], &fps[1]);
    let keys = keyframe_plan(&frames, fps)?
        .into_iter()
        .map(|f| times_rate(&Json::Int(f), den, num))
        .collect();
    let marks = frames
        .iter()
        .map(|&f| {
            if f == 0 {
                0.0
            } else {
                (f as f64 + 0.5) * den.f() / num.f()
            }
        })
        .collect();
    Ok((keys, marks))
}

/// parse_bitrate(value): bits/s from 192000, "192k", "5.5M".
pub fn parse_bitrate(value: &Json) -> Result<Json> {
    match value {
        Json::Bool(_) => return value_error("invalid bitrate"),
        Json::Int(_) | Json::Big(_) => return Ok(value.clone()),
        Json::Float(x) => return py::float_to_int(*x),
        _ => {}
    }
    let text = value.to_str();
    let s: Vec<char> = unicode::strip(&text).chars().collect();
    let bad = || value_error(format!("invalid bitrate {}", value.repr()));
    let digits = |from: usize| {
        let mut j = from;
        while j < s.len() && s[j].is_ascii_digit() {
            j += 1;
        }
        j
    };
    let mut i = digits(0);
    if i == 0 {
        return bad();
    }
    if i < s.len() && s[i] == '.' {
        let j = digits(i + 1);
        if j == i + 1 {
            return bad();
        }
        i = j;
    }
    let number: String = s[..i].iter().collect();
    let suffix: String = s[i..].iter().collect();
    let mult = match suffix.as_str() {
        "" => 1.0,
        "k" | "K" => 1000.0,
        "m" | "M" => 1_000_000.0,
        _ => return bad(),
    };
    let bits = number.parse::<f64>().unwrap() * mult;
    if !bits.is_finite() {
        // (digits past what a float holds read as infinity: §397)
        let text: String = s.iter().collect();
        return value_error(format!(
            "invalid bitrate {}: too large (at most about 1.8e308)",
            Json::str(&shown(&text, 40)).repr()
        ));
    }
    py::round(bits)
}

/// str.partition(sep)
fn partition(s: &str, sep: char) -> (&str, &str) {
    match s.split_once(sep) {
        Some((a, b)) => (a, b),
        None => (s, ""),
    }
}

/// parse_action(s): (kind, id, number or button).
pub fn parse_action(s: &str) -> Result<Json> {
    let t = |a: Json, b: Json, c: Json| Json::Arr(vec![a, b, c]);
    if ["stop", "playall", "resume", "lastmenu"].contains(&s) {
        return Ok(t(Json::str(s), Json::Null, Json::Null));
    }
    let (kind, rest) = partition(s, ':');
    if kind == "chapter" {
        let (tid, n) = match rest.rsplit_once(':') {
            Some((a, b)) => (a, b),
            None => ("", rest),
        };
        // (no format has a chapter past 999: more digits are taken as
        // 10000, which every check refuses, before int() (§397))
        let n = if n.chars().count() <= 4 {
            py::int_of(n)?
        } else {
            Json::Int(10_000)
        };
        return Ok(t(Json::str("chapter"), Json::str(tid), n));
    }
    if kind == "angle" {
        return Ok(t(Json::str("angle"), Json::Null, py::int_of(rest)?));
    }
    if kind == "audio" || kind == "subtitle" {
        let n = if rest == "off" {
            Json::Int(0)
        } else {
            py::int_of(rest)?
        };
        return Ok(t(Json::str(kind), Json::Null, n));
    }
    if kind == "menu" {
        let (mid, button) = partition(rest, ':');
        let b = if button.is_empty() {
            Json::Null
        } else {
            Json::str(button)
        };
        return Ok(t(Json::str("menu"), Json::str(mid), b));
    }
    Ok(t(Json::str(kind), Json::str(rest), Json::Null))
}

/// page_id(menu_id, n): page 1 is the menu itself.
pub fn page_id(menu_id: &str, n: &Json) -> String {
    if json::py_eq(n, &Json::Int(1)) {
        menu_id.to_string()
    } else {
        format!("{menu_id}~{}", n.to_str())
    }
}

/// input_limits(schema): {"dvd": {...}, "bluray": {...}} from the schema's maxItems.
pub fn input_limits(schema: &Json) -> Result<Json> {
    let paths: [(&str, &[&str]); 9] = [
        ("titles", &["properties", "titles"]),
        ("menus", &["properties", "menus"]),
        ("playlists", &["properties", "playlists"]),
        ("audio_tracks", &["$defs", "title", "properties", "audio_tracks"]),
        ("subtitles", &["$defs", "title", "properties", "subtitles"]),
        ("angles", &["$defs", "title", "properties", "angles"]),
        ("chapters", &["$defs", "title", "properties", "chapters"]),
        ("title_buttons", &["$defs", "title", "properties", "buttons"]),
        ("menu_buttons", &["$defs", "menu", "properties", "buttons"]),
    ];
    let mut out: Vec<(String, Json)> = Vec::new();
    for (name, path) in paths {
        let mut node = schema;
        for k in path.iter().chain(std::iter::once(&"maxItems")) {
            node = match node {
                Json::Obj(_) => match node.get(k) {
                    Some(n) => n,
                    None => return key_error(&Json::str(k)),
                },
                _ => {
                    return raise(
                        "TypeError",
                        "a schema path through something that is not an object",
                    )
                }
            };
        }
        out.push((name.to_string(), node.clone()));
    }
    let (mut dvd, mut bd) = (out.clone(), out.clone());
    // min(out[name], limit): the schema's own number unless the limit is less
    let lower = |v: &Json, limit: i64| {
        if py::json_lt(&Json::Int(limit), v) {
            Json::Int(limit)
        } else {
            v.clone()
        }
    };
    for (name, limit) in [
        ("audio_tracks", audio_track_limit as fn(&str) -> i64),
        ("angles", angle_limit),
        ("titles", title_limit),
        ("chapters", chapter_limit),
    ] {
        let v = out.iter().find(|(k, _)| k == name).unwrap().1.clone();
        json::set(&mut dvd, name, lower(&v, limit("dvd")));
        json::set(&mut bd, name, lower(&v, limit("bluray")));
    }
    Ok(Json::Obj(vec![
        ("dvd".into(), Json::Obj(dvd)),
        ("bluray".into(), Json::Obj(bd)),
    ]))
}

/// clip_starts: where each clip begins on the title's timeline.
pub fn clip_starts(durations: &[Json]) -> Vec<f64> {
    let mut out = Vec::new();
    let mut t = 0.0;
    for d in durations {
        out.push(py::round_to(t, 6));
        if d.truthy() {
            t += d.f();
        }
    }
    out
}

/// source_at(title, time): (file, time inside it).
pub fn source_at(title: &Json, time: Num) -> Result<Json> {
    let clips = title
        .get("clips")
        .and_then(Json::as_arr)
        .cloned()
        .unwrap_or_default();
    if clips.is_empty() {
        return Ok(Json::Arr(vec![
            title.get("source").cloned().unwrap_or(Json::Null),
            time.json(),
        ]));
    }
    let durations: Vec<Json> = clips
        .iter()
        .map(|c| c.get("duration").cloned().unwrap_or(Json::Null))
        .collect();
    let starts = clip_starts(&durations);
    let limit = time.f() + 1e-6;
    let k = starts
        .iter()
        .enumerate()
        .filter(|(_, s)| **s <= limit)
        .map(|(i, _)| i)
        .max()
        .unwrap_or(0);
    let c = &clips[k];
    let source = c.get("source").cloned().unwrap_or(Json::Null);
    if c.get("still").is_some_and(Json::truthy) {
        return Ok(Json::Arr(vec![source, Json::Float(0.0)]));
    }
    let start = Num::from_json(c.get("start").unwrap_or(&Json::Float(0.0))).unwrap_or(Num::Float(0.0));
    let within = Num::Float(time.f() - starts[k]);
    Ok(Json::Arr(vec![source, start.add(within).json()]))
}

/// A title's button: when it shows (start, end; None: the title's end).
#[derive(Clone, Copy, Debug)]
pub struct Shown {
    pub start: f64,
    pub end: Option<f64>,
}

/// button_times: the times a title's buttons appear or go.
pub fn button_times(buttons: &[Shown]) -> Vec<f64> {
    let mut out: Vec<f64> = Vec::new();
    let mut add = |x: f64| {
        if !out.contains(&x) {
            out.push(x);
        }
    };
    buttons
        .iter()
        .filter(|b| b.start > 0.0)
        .for_each(|b| add(b.start));
    buttons.iter().filter_map(|b| b.end).for_each(&mut add);
    out.sort_by(|a, b| a.partial_cmp(b).unwrap());
    out
}

/// button_stretches: [(start, end)] over which the same buttons show.
pub fn button_stretches(buttons: &[Shown]) -> Vec<(f64, Option<f64>)> {
    let mut edges = vec![0.0];
    for t in button_times(buttons) {
        if !edges.contains(&t) {
            edges.push(t);
        }
    }
    edges.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let mut out = Vec::new();
    for (i, &a) in edges.iter().enumerate() {
        let b = edges.get(i + 1).copied();
        let shown = buttons.iter().any(|x| {
            x.start <= a
                && match (x.end, b) {
                    (None, _) => true,
                    (Some(e), Some(b)) => e >= b,
                    (Some(_), None) => false,
                }
        });
        if shown {
            out.push((a, b));
        }
    }
    out
}

/// one_line(text): line breaks and tabs as spaces, the ends stripped.
pub fn one_line(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut cs = text.chars().peekable();
    while let Some(c) = cs.next() {
        if c == '\r' && cs.peek() == Some(&'\n') {
            cs.next();
            out.push(' ');
        } else if matches!(
            c,
            '\n' | '\r' | '\t' | '\u{b}' | '\u{c}' | '\u{1c}'..='\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}'
        ) {
            out.push(' ');
        } else {
            out.push(c);
        }
    }
    unicode::whole(unicode::strip(&out))
}

/// _picture_label(text): one line, or two.
pub fn picture_label(text: &str) -> String {
    let mut lines: Vec<String> = Vec::new();
    let mut cur = String::new();
    let mut cs = text.chars().peekable();
    while let Some(c) = cs.next() {
        if c == '\r' && cs.peek() == Some(&'\n') {
            cs.next();
            lines.push(std::mem::take(&mut cur));
        } else if matches!(c, '\n' | '\r' | '\u{2028}' | '\u{2029}') {
            lines.push(std::mem::take(&mut cur));
        } else {
            cur.push(c);
        }
    }
    lines.push(cur);
    let lines: Vec<String> = lines
        .iter()
        .map(|x| one_line(x))
        .filter(|x| !x.is_empty())
        .collect();
    if lines.len() > 1 {
        format!("{}\n{}", lines[0], lines[1..].join(" "))
    } else {
        lines.join("\n")
    }
}

/// safe_margin(width): the title-safe area and a button's reach.
pub fn safe_margin(width: Num) -> Result<Json> {
    let r = py::round(width.f() * 0.1)?;
    Ok(match r {
        Json::Int(i) => Json::Int(i + BUTTON_PAD),
        other => other,
    })
}

/// nav_row(height, nav_size, tall): the y of BACK / PREV / NEXT.
pub fn nav_row(height: Num, nav_size: Num, tall: Num) -> Result<i64> {
    let reach = nav_size.mul(Num::Float(1.45).max(tall));
    match py::round(height.f() * 0.9 - reach.f())? {
        Json::Int(i) => Ok(i - 8),
        _ => raise("OverflowError", "a menu this large is not taken by this port"),
    }
}

/// heading_y(height)
pub fn heading_y(height: Num) -> Result<i64> {
    match py::round(height.f() * 0.1)? {
        Json::Int(i) => Ok(i),
        _ => raise("OverflowError", "a menu this large is not taken by this port"),
    }
}

/// math.ceil of an int or a float
fn ceil(x: Num) -> Result<i64> {
    match x {
        Num::Int(i) => Ok(i),
        Num::Float(f) => match py::float_to_int(f.ceil())? {
            Json::Int(i) => Ok(i),
            _ => raise("OverflowError", "too large for this port"),
        },
    }
}

fn floor_f(x: f64) -> Result<i64> {
    match py::float_to_int(x.floor())? {
        Json::Int(i) => Ok(i),
        _ => raise("OverflowError", "too large for this port"),
    }
}

pub struct GridArgs {
    pub per_page: Json,
    pub width: i64,
    pub height: i64,
    pub margin: Option<i64>,
    pub label_size: Num,
    pub heading_size: Num,
    pub nav_size: Num,
    pub lines: i64,
    pub line_pitch: Option<Num>,
    pub tall: Num,
    pub labels: bool,
}

/// chapter_grid(...): where a chapter menu's pictures go, or ValueError.
pub fn chapter_grid(a: &GridArgs) -> Result<Json> {
    let k = a.height as f64 / 480.0;
    let margin = match a.margin {
        Some(m) => m,
        None => match safe_margin(Num::Int(a.width))? {
            Json::Int(i) => i,
            _ => return raise("OverflowError", "too large for this port"),
        },
    };
    let per = match &a.per_page {
        Json::Int(i) => Some(*i),
        Json::Bool(b) => Some(*b as i64),
        Json::Float(f) if f.fract() == 0.0 && f.abs() < 1e6 => Some(*f as i64),
        _ => None,
    };
    let Some((cols, rows)) = per.and_then(chapter_grids) else {
        return key_error(&a.per_page);
    };
    let zero = Num::Int(0);
    let top =
        (heading_y(Num::Int(480))? + 42) as f64 + zero.max(a.heading_size.sub(Num::Int(32))).f() * 1.3 / k;
    let bottom = nav_row(Num::Int(a.height), a.nav_size, a.tall)? as f64 / k + 4.0;
    let pitch = (bottom - top) / rows as f64;
    let mut area = 56.0 * k
        + zero.max(a.label_size.sub(Num::Int(22))).f() * 1.25
        + zero
            .max(Num::Int(
                ceil(a.label_size.mul(a.tall))? - ceil(a.label_size.mul(Num::Float(1.45)))?,
            ))
            .f();
    if !a.labels {
        area = 24.0 * k;
    } else if a.lines > 1 {
        let pitch_or = match a.line_pitch {
            Some(p) if p.f() != 0.0 => p,
            _ => Num::Int(0),
        };
        let step = pitch_or.max(Num::Int(ceil(a.label_size.mul(Num::Float(1.45)))?));
        area += Num::Int(a.lines - 1).mul(step).f();
    }
    let (w, h) = (a.width, a.height);
    let cell = py::floordiv(w - 2 * margin - (cols - 1) * 24, cols)?;
    let wide = py::floordiv(w, cols + 1)?.min(cell);
    let full = py::floordiv(wide * h, w)?;
    let thumb_h = full.min(floor_f(pitch * k - area + 1e-9)?);
    let thumb_w = if thumb_h == full {
        wide
    } else {
        py::floordiv(thumb_h * w, h)?
    };
    if (thumb_h as f64) < 40.0 * k || cell < 1 {
        if !a.labels {
            return value_error(format!(
                "{} chapters a page do not fit with a heading of {} and a margin of {margin}",
                a.per_page.to_str(),
                a.heading_size.text()
            ));
        }
        return value_error(format!(
            "{} chapters a page do not fit with labels of {}, a heading of {} and a margin of {margin}",
            a.per_page.to_str(),
            a.label_size.text(),
            a.heading_size.text()
        ));
    }
    let (xs, label_w) = if cols > 1 {
        let gap = py::floordiv(w - 2 * margin - cols * cell, cols - 1)?;
        let mut xs = Vec::new();
        for c in 0..cols {
            xs.push(margin + c * (cell + gap) + py::floordiv(cell - thumb_w, 2)?);
        }
        (xs, cell - py::floordiv(cell - thumb_w, 2)?)
    } else {
        let x = py::floordiv(w - thumb_w, 2)?;
        (vec![x], w - margin - x)
    };
    let mut row_y = Vec::new();
    for r in 0..rows {
        row_y.push(py::round((top + r as f64 * pitch) * k)?);
    }
    let ints = |v: &[i64]| Json::Arr(v.iter().map(|x| Json::Int(*x)).collect());
    Ok(Json::Obj(vec![
        ("cols".into(), Json::Int(cols)),
        ("rows".into(), Json::Int(rows)),
        ("thumb_w".into(), Json::Int(thumb_w)),
        ("thumb_h".into(), Json::Int(thumb_h)),
        ("xs".into(), ints(&xs)),
        ("row_y".into(), Json::Arr(row_y)),
        ("label_xs".into(), ints(&xs)),
        ("label_w".into(), Json::Int(label_w)),
        ("left".into(), Json::Int(if cols > 1 { xs[0] } else { margin })),
    ]))
}

// -- the project file read (step 4, DECISIONS §402) --------------------------------

pub const PROJECT_FILENAME: &str = "project.oncemore.json";

/// resolve_project_path(path): a folder's project file, made absolute
pub fn resolve_project_path(path: &str) -> String {
    let path = if std::path::Path::new(path).is_dir() {
        crate::pypath::join(path, PROJECT_FILENAME)
    } else {
        path.to_string()
    };
    crate::pypath::abspath(&path)
}

// Older music fields wrote their translation keys. Repair only those two
// fields on read. Opening never writes the file, and a real fade takes priority.
fn music_fades(project: &mut Json) {
    fn field<'a>(value: &'a mut Json, key: &str) -> Option<&'a mut Json> {
        let Json::Obj(items) = value else { return None };
        items.iter_mut().find(|(k, _)| k == key).map(|(_, v)| v)
    }
    let Some(Json::Arr(titles)) = field(project, "titles") else { return };
    for title in titles {
        let Some(Json::Arr(music)) = field(title, "audio").and_then(|v| field(v, "music")) else { continue };
        for clip in music {
            let Json::Obj(items) = clip else { continue };
            for (old, new) in [("snd_fin", "fade_in"), ("snd_fout", "fade_out")] {
                if let Some(i) = items.iter().position(|(k, _)| k == old) {
                    if items.iter().any(|(k, _)| k == new) {
                        items.remove(i);
                    } else {
                        items[i].0 = new.into();
                    }
                }
            }
        }
    }
}

/// read_json(path): the file's JSON, or the ProjectError it is refused
/// with ({"error", "code", "params", "issues"}): not found, not JSON, not
/// UTF-8, not readable (a folder in its place), or an int of more digits
/// than Python reads (§397, §401). `v313`: json's words of Python 3.13.
pub fn read_json(path: &str, v313: bool) -> Result<std::result::Result<Json, Json>> {
    let refused = |msg: String, code: &str, params: Vec<(String, Json)>, issues: Vec<Json>| {
        Ok(Err(Json::Obj(vec![
            ("error".into(), Json::Str(msg)),
            ("code".into(), Json::str(code)),
            ("params".into(), Json::Obj(params)),
            ("issues".into(), Json::Arr(issues)),
        ])))
    };
    let file = || vec![("file".into(), Json::str(path))];
    let p = std::path::Path::new(path);
    if p.is_dir() {
        return refused(
            format!("{path}: cannot be read: Is a directory"),
            "project_unreadable",
            file(),
            vec![],
        );
    }
    let raw = match std::fs::read(p) {
        Ok(r) => r,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
            return refused(
                format!("Project file not found: {path}"),
                "project_not_found",
                file(),
                vec![],
            );
        }
        Err(e) => {
            // (e.strerror: the system's words without the error number)
            let text = e.to_string();
            let words = text.split(" (os error").next().unwrap_or(&text).to_string();
            return refused(
                format!("{path}: cannot be read: {words}"),
                "project_unreadable",
                file(),
                vec![],
            );
        }
    };
    // (open(..., encoding="utf-8"): any line end read as "\n")
    let text = match crate::zip::utf8(&raw) {
        Ok(t) => t.replace("\r\n", "\n").replace('\r', "\n"),
        Err(e) if e.kind == "UnicodeDecodeError" => {
            return refused(
                format!("{path}: not UTF-8 text; a project file is JSON written in UTF-8"),
                "project_not_utf8",
                file(),
                vec![],
            );
        }
        Err(e) => return Err(e),
    };
    // (the mark some editors begin a file with; §517)
    let text = text.strip_prefix('\u{feff}').unwrap_or(&text).to_string();
    match crate::pyjson::loads_long(&text, v313)? {
        Ok((mut v, long)) if long.is_empty() => {
            music_fades(&mut v);
            Ok(Ok(v))
        }
        Ok((_, long)) => refused(
            format!("{path}: does not match the project schema"),
            "schema_invalid",
            vec![],
            long.into_iter()
                .map(|(p, m)| {
                    Json::Obj(vec![
                        ("path".into(), Json::Str(p)),
                        ("message".into(), Json::Str(m)),
                    ])
                })
                .collect(),
        ),
        Err(f) => match f.located(&text) {
            Ok((msg, line, col)) => refused(
                format!("{path}: invalid JSON at line {line} column {col}: {msg}"),
                "bad_json",
                vec![
                    ("line".into(), Json::Int(line as i64)),
                    ("column".into(), Json::Int(col as i64)),
                ],
                vec![],
            ),
            Err(m) => value_error(m),
        },
    }
}
