//! oncemore.silencechapters: chapters where a recording falls silent, or
//! where a jingle plays, named from a list, with a menu of the names
//! (DECISIONS §144, §413). The Python module's docstring says how. ffmpeg
//! and ffprobe are run through tools' Host; the menu font is the Fonts
//! given (menu.find_font and fontfaces.font: reading a font file is not
//! ported, labels.rs).

use crate::errors::{oncemore, raise, PyErr, Result};
use crate::json::{self, Json};
use crate::labels::{self, Font, Measure};
use crate::py;
use crate::pyfmt::{self, Label};
use crate::pypath;
use crate::pyos;
use crate::tools::{self, Io, Spawn, Tools};
use crate::unicode;

pub const PER_PAGE: i64 = 12;
pub const MAX_NAMES: usize = 99;
pub const BANDS: [i64; 6] = [125, 250, 500, 1000, 2000, 4000];
pub const RATE: i64 = 10;
pub const COARSE: usize = 3;
pub const EDGE: f64 = 1.0;
pub const MAX_ID: usize = 100;
pub const FLOOR: f64 = 1e-6;
pub const QUIET: f64 = -60.0;
pub const BELOW: f64 = 30.0;
pub const MAX_PAGES: i64 = (MAX_NAMES as i64 + 1) / 2;
pub const MAX_ROWS: i64 = 11;
pub const LEFT: i64 = 84;
pub const RIGHT: i64 = 636;
pub const ROWS_TOP: i64 = 106;
pub const ROWS_SPAN: i64 = 270;
pub const THEMED: [&str; 4] = ["background_color", "highlight_color", "select_color", "text_color"];

/// MENU_DEFAULTS, in its order
pub fn menu_defaults() -> Vec<(String, Json)> {
    vec![
        ("playall_label".into(), Json::str("PLAY ALL")),
        ("prev_label".into(), Json::str("PREV")),
        ("next_label".into(), Json::str("NEXT")),
        ("label_format".into(), Json::str("{n:02d}  {name}")),
        ("background_color".into(), Json::str("#101820")),
        ("highlight_color".into(), Json::str("#FFD400")),
        ("select_color".into(), Json::str("#FF5A00")),
        ("text_color".into(), Json::Null),
        ("per_page".into(), Json::Int(PER_PAGE)),
        ("columns".into(), Json::Int(2)),
        ("heading".into(), Json::Null),
        ("heading_size".into(), Json::Int(36)),
    ]
}

fn numbers(k: &str) -> Option<(i64, i64)> {
    match k {
        "per_page" => Some((2, 24)),
        "columns" => Some((1, 3)),
        "heading_size" => Some((2, 48)),
        _ => None,
    }
}

fn default_of(k: &str) -> Json {
    menu_defaults().into_iter().find(|(x, _)| x == k).map(|(_, v)| v).unwrap_or(Json::Null)
}

// -- small helpers ------------------------------------------------------------------

fn err<T>(message: impl Into<String>) -> Result<T> {
    oncemore("OncemoreError", message, vec![])
}

fn err_hint<T>(message: impl Into<String>, hint: impl Into<String>) -> Result<T> {
    oncemore("OncemoreError", message, vec![("hint", Json::Str(hint.into()))])
}

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|s| s.to_string()).collect()
}

fn chars(s: &str) -> Vec<char> {
    s.chars().collect()
}

fn text(c: &[char]) -> String {
    c.iter().collect()
}

fn g(x: f64) -> String {
    py::g_any(x)
}

/// The message of an OncemoreError (before what it carries).
fn message_of(e: &PyErr) -> &str {
    e.message.split("\0\0").next().unwrap_or("")
}

fn obj(v: &Json) -> &[(String, Json)] {
    match v {
        Json::Obj(o) => o,
        _ => &[],
    }
}

fn obj_mut(v: &mut Json) -> &mut Vec<(String, Json)> {
    if !matches!(v, Json::Obj(_)) {
        *v = Json::Obj(vec![]);
    }
    match v {
        Json::Obj(o) => o,
        _ => unreachable!(),
    }
}

fn pop(v: &mut Json, k: &str) {
    if let Json::Obj(o) = v {
        o.retain(|(x, _)| x != k);
    }
}

/// `v or []` of a list
fn list(v: Option<&Json>) -> Vec<Json> {
    match v {
        Some(Json::Arr(a)) => a.clone(),
        _ => vec![],
    }
}

/// d.get(k, "") of a str (TypeError for another kind, as re's would be)
fn sget(d: &Json, k: &str) -> Result<String> {
    match d.get(k) {
        None => Ok(String::new()),
        Some(Json::Str(s)) => Ok(s.clone()),
        Some(other) => raise("TypeError", format!("expected string or bytes-like object, got '{}'", other.class())),
    }
}

fn act_id(s: &str) -> bool {
    s.len() > 3 && s.starts_with("act") && s[3..].bytes().all(|b| b.is_ascii_digit())
}

/// _MADE.fullmatch
fn made_id(s: &str) -> bool {
    act_id(s) || s == "playall" || s == "prev" || s == "next"
}

fn ceil_div(a: i64, b: i64) -> i64 {
    -((-a).div_euclid(b))
}

/// Python's s[:n] of a str by characters (n may be negative)
fn head(s: &str, n: i64) -> String {
    let c = chars(s);
    let len = c.len() as i64;
    let n = if n < 0 { (n + len).max(0) } else { n.min(len) };
    c[..n as usize].iter().collect()
}

// -- running ffmpeg --------------------------------------------------------------

/// What _run gives back.
pub struct Ran {
    pub rc: i64,
    pub out: Vec<u8>,
    pub err: Vec<u8>,
}

fn decode(b: &[u8]) -> String {
    String::from_utf8_lossy(b).replace("\r\n", "\n").replace('\r', "\n")
}

/// _run(cmd, text, timeout): the program run with its output kept;
/// TimeoutExpired when it runs past `timeout` (then stopped)
pub fn run(t: &mut Tools, cmd: &[String], text_mode: bool, timeout: Option<i64>) -> Result<Ran> {
    let mut s = Spawn::new(cmd.to_vec());
    s.stdin = Io::DevNull;
    s.stdout = Io::Pipe;
    s.stderr = Io::Pipe;
    s.text = text_mode;
    s.timeout = timeout.map(Json::Int);
    let r = tools::popen(t.host, &s, None)?;
    let Some(rc) = r.rc else {
        tools::finished()?;
        return Err(tools::timeout_expired(cmd, &Json::Int(timeout.unwrap_or(0))));
    };
    tools::finished()?;
    if text_mode {
        Ok(Ran { rc, out: decode(&r.out).into_bytes(), err: decode(&r.err).into_bytes() })
    } else {
        Ok(Ran { rc, out: r.out, err: r.err })
    }
}

fn prog(t: &mut Tools, name: &str) -> Result<String> {
    match t.find(name) {
        Some(p) => Ok(p),
        None => raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType"),
    }
}

// -- reading ffmpeg's words -------------------------------------------------------

fn ws(c: &[char], mut i: usize) -> usize {
    while i < c.len() && unicode::space(c[i]) {
        i += 1;
    }
    i
}

fn starts(c: &[char], i: usize, lit: &str) -> bool {
    let l: Vec<char> = lit.chars().collect();
    i + l.len() <= c.len() && c[i..i + l.len()] == l[..]
}

/// `-?[0-9.]+(?:[eE][-+]?[0-9]+)?` at i: (the text, its end)
fn num_at(c: &[char], i: usize, exponent: bool) -> Option<(String, usize)> {
    let body = |j: usize| -> usize {
        let mut k = j;
        while k < c.len() && (c[k].is_ascii_digit() || c[k] == '.') {
            k += 1;
        }
        k
    };
    let mut j = i;
    if j < c.len() && c[j] == '-' && body(j + 1) > j + 1 {
        j += 1;
    }
    let e = body(j);
    if e == j {
        return None;
    }
    let mut end = e;
    if exponent && end < c.len() && (c[end] == 'e' || c[end] == 'E') {
        let mut k = end + 1;
        if k < c.len() && (c[k] == '-' || c[k] == '+') {
            k += 1;
        }
        let d = k;
        while k < c.len() && c[k].is_ascii_digit() {
            k += 1;
        }
        if k > d {
            end = k;
        }
    }
    Some((c[i..end].iter().collect(), end))
}

/// `\d+` at i
fn digits_at(c: &[char], i: usize) -> Option<usize> {
    let mut k = i;
    while k < c.len() && unicode::decimal(c[k]).is_some() {
        k += 1;
    }
    (k > i).then_some(k)
}

/// `(\d+):(\d+):(\d+(?:\.\d+)?)` at i
fn hms_at(c: &[char], i: usize) -> Option<([String; 3], usize)> {
    let a = digits_at(c, i)?;
    if a >= c.len() || c[a] != ':' {
        return None;
    }
    let b = digits_at(c, a + 1)?;
    if b >= c.len() || c[b] != ':' {
        return None;
    }
    let mut e = digits_at(c, b + 1)?;
    if e < c.len() && c[e] == '.' {
        if let Some(f) = digits_at(c, e + 1) {
            e = f;
        }
    }
    Some(([text(&c[i..a]), text(&c[a + 1..b]), text(&c[b + 1..e])], e))
}

fn search_start(line: &[char]) -> Option<String> {
    (0..line.len()).find_map(|p| {
        if !starts(line, p, "silence_start:") {
            return None;
        }
        num_at(line, ws(line, p + 14), true).map(|(n, _)| n)
    })
}

fn search_end(line: &[char]) -> Option<String> {
    (0..line.len()).find_map(|p| {
        if !starts(line, p, "silence_end:") {
            return None;
        }
        let (n, e) = num_at(line, ws(line, p + 12), true)?;
        let k = ws(line, e);
        if k >= line.len() || line[k] != '|' {
            return None;
        }
        let k = ws(line, k + 1);
        if !starts(line, k, "silence_duration:") {
            return None;
        }
        num_at(line, ws(line, k + 17), true).map(|_| n)
    })
}

fn findall_time(c: &[char]) -> Vec<[String; 3]> {
    let mut out = vec![];
    let mut p = 0;
    while p < c.len() {
        if starts(c, p, "time=") {
            if let Some((m, e)) = hms_at(c, p + 5) {
                out.push(m);
                p = e;
                continue;
            }
        }
        p += 1;
    }
    out
}

fn search_duration(c: &[char]) -> Option<[String; 3]> {
    (0..c.len()).find_map(|p| {
        if !starts(c, p, "Duration:") {
            return None;
        }
        hms_at(c, ws(c, p + 9)).map(|(m, _)| m)
    })
}

fn search_max_volume(c: &[char]) -> Option<String> {
    (0..c.len()).find_map(|p| {
        if !starts(c, p, "max_volume:") {
            return None;
        }
        let (n, e) = num_at(c, ws(c, p + 11), false)?;
        starts(c, e, " dB").then_some(n)
    })
}

fn int_part(s: &str) -> Result<i64> {
    match py::int_of(s)? {
        Json::Int(v) => Ok(v),
        _ => raise("OverflowError", "int too large to convert to float"),
    }
}

// -- the recording -------------------------------------------------------------------

/// silences(path, seconds, noise, stream): [(start, end)] and the duration
pub fn silences(t: &mut Tools, path: &str, seconds: f64, noise: f64, stream: &Json) -> Result<(Vec<(f64, f64)>, Option<f64>)> {
    if seconds <= 0.0 {
        return raise("ValueError", "the silence lasts more than 0 seconds");
    }
    t.require(&["ffmpeg"], false, false, "auto")?;
    let mut cmd = vec![prog(t, "ffmpeg")?];
    cmd.extend(strs(&[
        "-hide_banner",
        "-nostdin",
        "-i",
        path,
        "-map",
        &format!("0:a:{}", stream.to_str()),
        "-af",
        &format!("silencedetect=noise={}dB:d={}", g(noise), g(seconds)),
        "-f",
        "null",
        "-",
    ]));
    let p = run(t, &cmd, true, Some(7200))?;
    let err = String::from_utf8(p.err).unwrap_or_default();
    if p.rc != 0 {
        check_sound(t, path, stream)?;
        return oncemore(
            "OncemoreError",
            format!("cannot read the sound of {path}"),
            vec![("details", Json::Obj(vec![("output".into(), Json::Str(tools::tail(&err, 25)))]))],
        );
    }
    let ec = chars(&err);
    let m = findall_time(&ec).pop().or_else(|| search_duration(&ec));
    let duration = match m {
        Some(m) => {
            let whole = int_part(&m[0])? * 3600 + int_part(&m[1])? * 60;
            Some(whole as f64 + py::float_of(&m[2])?)
        }
        None => None,
    };
    let mut out = vec![];
    let mut start: Option<f64> = None;
    for line in crate::chapterfile::splitlines(&err) {
        let lc = chars(&line);
        if let Some(s) = search_start(&lc) {
            start = Some(py::max2(0.0, py::float_of(&s)?));
        }
        if let Some(e) = search_end(&lc) {
            if let Some(st) = start {
                out.push((py::round_to(st, 3), py::round_to(py::float_of(&e)?, 3)));
                start = None;
            }
        }
    }
    if let (Some(st), Some(d)) = (start, duration) {
        if d != 0.0 {
            out.push((py::round_to(st, 3), py::round_to(d, 3)));
        }
    }
    Ok((out, duration))
}

/// check_edge(edge, what)
pub fn check_edge(edge: &Json, what: &str) -> Result<f64> {
    let e = match py::float_call(edge) {
        Ok(e) => e,
        Err(x) if x.kind == "TypeError" || x.kind == "ValueError" => {
            return err(format!("the {what} is a number of seconds"));
        }
        Err(x) => return Err(x),
    };
    if !(0.0 <= e && e < f64::INFINITY) {
        return err_hint(
            format!("the {what} {} s is not a number of seconds from 0", g(e)),
            "How close to the start (or the end) of the recording a pause or a jingle starts no act (default 1).",
        );
    }
    Ok(e)
}

/// edges(edge, edge_start, edge_end)
pub fn edges(edge: &Json, edge_start: &Json, edge_end: &Json) -> Result<(f64, f64)> {
    let a = if matches!(edge_start, Json::Null) { check_edge(edge, "edge")? } else { check_edge(edge_start, "start edge")? };
    let b = if matches!(edge_end, Json::Null) { check_edge(edge, "edge")? } else { check_edge(edge_end, "end edge")? };
    Ok((a, b))
}

/// _ends_said(start, end)
pub fn ends_said(start: f64, end: f64) -> String {
    if start == end {
        return if start != EDGE { format!("; within {} s of either end none counts", g(start)) } else { String::new() };
    }
    format!("; within {} s of the start and {} s of the end none counts", g(start), g(end))
}

/// act_starts(found, duration, preroll, edge, edge_end)
pub fn act_starts(found: &[(f64, f64)], duration: Option<f64>, preroll: f64, edge: f64, edge_end: Option<f64>) -> Vec<f64> {
    let edge_end = edge_end.unwrap_or(edge);
    let mut out = vec![0.0];
    for &(s, e) in found {
        if s <= edge || duration.is_some_and(|d| e >= d - edge_end) {
            continue;
        }
        out.push(py::round_to(py::max2(s + (e - s) / 2.0, e - preroll), 3));
    }
    out
}

/// envelope(path, trim, stream, marker)
pub fn envelope(t: &mut Tools, path: &str, trim: bool, stream: &Json, marker: bool) -> Result<Vec<Vec<f64>>> {
    if !(trim || marker) {
        return envelope_of(t, path, stream, false);
    }
    let tmp = t.host.mkdtemp("oncemore-envelope-")?;
    let r = (|| -> Result<Vec<Vec<f64>>> {
        let cut = pypath::join(&tmp, "sound.wav");
        let mut quiet = QUIET;
        if trim {
            let mut cmd = vec![prog(t, "ffmpeg")?];
            cmd.extend(strs(&[
                "-hide_banner",
                "-nostdin",
                "-i",
                path,
                "-map",
                &format!("0:a:{}", stream.to_str()),
                "-af",
                "volumedetect",
                "-f",
                "null",
                "-",
            ]));
            let p = run(t, &cmd, true, Some(600))?;
            if let Some(peak) = search_max_volume(&chars(&String::from_utf8_lossy(&p.err))) {
                quiet = py::max2(QUIET, py::float_of(&peak)? - BELOW);
            }
        }
        let af = if trim {
            format!(
                "aformat=channel_layouts=mono,silenceremove=start_periods=1:start_threshold={q}dB,\
                 areverse,silenceremove=start_periods=1:start_threshold={q}dB,areverse",
                q = g(quiet)
            )
        } else {
            "aformat=channel_layouts=mono".into()
        };
        let mut cmd = vec![prog(t, "ffmpeg")?];
        cmd.extend(strs(&[
            "-v",
            "error",
            "-nostdin",
            "-y",
            "-i",
            path,
            "-map",
            &format!("0:a:{}", stream.to_str()),
            "-af",
            &af,
            "-ar",
            "16000",
            "-c:a",
            "pcm_s16le",
            &cut,
        ]));
        let p = run(t, &cmd, false, Some(600))?;
        if p.rc != 0 || !pyos::isfile(&cut) {
            check_sound(t, path, stream)?;
            return oncemore(
                "OncemoreError",
                format!("cannot read the sound of {path}"),
                vec![(
                    "details",
                    Json::Obj(vec![("output".into(), Json::Str(tools::tail(&String::from_utf8_lossy(&p.err), 25)))]),
                )],
            );
        }
        let frames = py::round_i((pyos::getsize(&cut)? - 44) as f64 / 32000.0 * RATE as f64);
        let env = envelope_of(t, &cut, &Json::Int(0), true)?;
        let n = env.len() as i64;
        let k = if frames < 0 { (frames + n).max(0) } else { frames.min(n) };
        Ok(env[..k as usize].to_vec())
    })();
    pyos::rmtree(&tmp);
    r
}

fn envelope_of(t: &mut Tools, path: &str, stream: &Json, pad: bool) -> Result<Vec<Vec<f64>>> {
    t.require(&["ffmpeg"], false, false, "auto")?;
    let n = BANDS.len();
    let mut graph = vec![format!(
        "[0:a:{}]aformat=channel_layouts=mono,{}aresample=16000,asplit={n}{}",
        stream.to_str(),
        if pad { "apad=pad_dur=3," } else { "" },
        (0..n).map(|i| format!("[s{i}]")).collect::<String>()
    )];
    for (i, f) in BANDS.iter().enumerate() {
        graph.push(format!(
            "[s{i}]bandpass=f={f}:width_type=o:w=1,aeval=val(0)*val(0),lowpass=f={},aresample={RATE},\
             aformat=sample_fmts=flt:sample_rates={RATE}:channel_layouts=mono[e{i}]",
            g(RATE as f64 / 2.0)
        ));
    }
    graph.push(format!("{}amerge=inputs={n}[out]", (0..n).map(|i| format!("[e{i}]")).collect::<String>()));
    let mut cmd = vec![prog(t, "ffmpeg")?];
    cmd.extend(strs(&["-v", "error", "-nostdin", "-i", path, "-vn", "-filter_complex", &graph.join(";"), "-map", "[out]", "-f", "f32le", "-"]));
    let p = run(t, &cmd, false, Some(7200))?;
    if p.rc != 0 {
        check_sound(t, path, stream)?;
        return oncemore(
            "OncemoreError",
            format!("cannot read the sound of {path}"),
            vec![(
                "details",
                Json::Obj(vec![("output".into(), Json::Str(tools::tail(&String::from_utf8_lossy(&p.err), 25)))]),
            )],
        );
    }
    let a: Vec<f64> = p.out.chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]]) as f64).collect();
    let mut out = vec![];
    let mut i = 0;
    while a.len() >= n && i <= a.len() - n {
        out.push(a[i..i + n].iter().map(|&x| 10.0 * (if FLOOR > x { FLOOR } else { x }).log10()).collect());
        i += n;
    }
    Ok(out)
}

/// _Correlator
pub struct Correlator {
    flat: Vec<f64>,
    tpl: Vec<f64>,
    size: usize,
    n: usize,
    norm: f64,
    s1: Vec<f64>,
    s2: Vec<f64>,
    pub frames: i64,
    comp: bool,
}

impl Correlator {
    pub fn new(recording: &[Vec<f64>], marker: &[Vec<f64>], comp: bool) -> Result<Correlator> {
        let n = BANDS.len();
        let sum = |v: &mut dyn Iterator<Item = f64>| labels::py_sum(v, comp);
        let flat: Vec<f64> = recording.iter().flatten().copied().collect();
        let tpl: Vec<f64> = marker.iter().flatten().copied().collect();
        let size = tpl.len();
        if size == 0 {
            return raise("ZeroDivisionError", "division by zero");
        }
        let mean = sum(&mut tpl.iter().copied()) / size as f64;
        let tpl: Vec<f64> = tpl.iter().map(|v| v - mean).collect();
        let norm = sum(&mut tpl.iter().map(|v| v * v)).sqrt();
        let (mut s1, mut s2) = (vec![0.0], vec![0.0]);
        let mut k = 0;
        while k < flat.len() {
            let frame = &flat[k..(k + n).min(flat.len())];
            s1.push(s1.last().unwrap() + sum(&mut frame.iter().copied()));
            s2.push(s2.last().unwrap() + sum(&mut frame.iter().map(|v| v * v)));
            k += n;
        }
        let frames = (flat.len() / n) as i64 - (size / n) as i64 + 1;
        Ok(Correlator { flat, tpl, size, n, norm, s1, s2, frames, comp })
    }

    pub fn at(&self, k: usize) -> Result<f64> {
        let m = self.size / self.n;
        if k + m >= self.s1.len() {
            return raise("IndexError", "list index out of range");
        }
        let s1 = self.s1[k + m] - self.s1[k];
        let var = self.s2[k + m] - self.s2[k] - s1 * s1 / self.size as f64;
        if var <= 1e-12 || self.norm == 0.0 {
            return Ok(0.0);
        }
        let lo = (k * self.n).min(self.flat.len());
        let hi = (k * self.n + self.size).min(self.flat.len());
        let w = &self.flat[lo..hi];
        let dot = labels::py_sum(w.iter().zip(&self.tpl).map(|(a, b)| a * b), self.comp);
        Ok(dot / (var.sqrt() * self.norm))
    }
}

/// _average(env)
pub fn average(env: &[Vec<f64>], comp: bool) -> Vec<Vec<f64>> {
    let n = BANDS.len();
    let mut out = vec![];
    let mut i = 0;
    while env.len() >= COARSE && i <= env.len() - COARSE {
        let part = &env[i..i + COARSE];
        out.push((0..n).map(|b| labels::py_sum(part.iter().map(|f| f[b]), comp) / COARSE as f64).collect());
        i += COARSE;
    }
    out
}

/// correlate(recording, marker, step)
pub fn correlate(recording: &[Vec<f64>], marker: &[Vec<f64>], step: usize, comp: bool) -> Result<Vec<f64>> {
    let c = Correlator::new(recording, marker, comp)?;
    let mut out = vec![];
    let mut k = 0i64;
    while k < c.frames.max(0) {
        out.push(c.at(k as usize)?);
        k += step as i64;
    }
    Ok(out)
}

/// What marker_plays finds: [(start, score)], the marker's length and the
/// recording's duration.
pub type Plays = (Vec<(f64, f64)>, f64, f64);

/// marker_plays(path, marker, match, stream, trim, shown)
pub fn marker_plays(t: &mut Tools, path: &str, marker: &str, match_: f64, stream: &Json, trim: bool, shown: Option<&str>) -> Result<Plays> {
    let comp = t.host.compensated();
    let rec = envelope(t, path, false, stream, false)?;
    let tpl = envelope(t, marker, trim, &Json::Int(0), true)?;
    if (tpl.len() as i64) < RATE {
        return err_hint(
            format!("{}: the marker has less than a second of sound", shown.filter(|s| !s.is_empty()).unwrap_or(marker)),
            "A jingle a second long or more, its first sound at its start.",
        );
    }
    let c = Correlator::new(&rec, &tpl, comp)?;
    let m = tpl.len() as i64;
    let rough = Correlator::new(&average(&rec, comp), &average(&tpl, comp), comp)?;
    let mut scores: Vec<(i64, f64)> = vec![];
    for gi in 0..rough.frames.max(0) {
        if rough.at(gi as usize)? >= match_ - 0.25 {
            let lo = ((gi - 1) * COARSE as i64).max(0);
            let hi = c.frames.min((gi + 2) * COARSE as i64);
            for j in lo..hi {
                if !scores.iter().any(|(k, _)| *k == j) {
                    let s = c.at(j as usize)?;
                    scores.push((j, s));
                }
            }
        }
    }
    let mut keys: Vec<i64> = scores.iter().map(|(k, _)| *k).collect();
    keys.sort();
    let score_of = |j: i64| scores.iter().find(|(k, _)| *k == j).map(|(_, s)| *s);
    let mut plays: Vec<(i64, f64)> = vec![];
    for k in keys {
        let score = score_of(k).unwrap();
        if score < match_ {
            continue;
        }
        let near: Vec<f64> = ((k - m + 1).max(0)..k + m).filter_map(score_of).collect();
        let most = near.iter().copied().fold(None, |a: Option<f64>, x| Some(match a {
            None => x,
            Some(a) => py::max2(a, x),
        }));
        if Some(score) == most && (plays.is_empty() || k - plays.last().unwrap().0 >= m) {
            plays.push((k, score));
        }
    }
    Ok((
        plays.iter().map(|(k, s)| (py::round_to(*k as f64 / RATE as f64, 3), py::round_to(*s, 3))).collect(),
        m as f64 / RATE as f64,
        rec.len() as f64 / RATE as f64,
    ))
}

/// _clock(t)
pub fn clock(t: f64) -> Result<String> {
    let t = py::round(t)?;
    let t = match t {
        Json::Int(v) => v,
        _ => return raise("OverflowError", "int too large"),
    };
    Ok(format!(
        "{}:{}:{}",
        py::floordiv(t, 3600)?,
        pyfmt::format_int(py::floordiv(py::modulo(t, 3600)?, 60)?, "02d")?,
        pyfmt::format_int(py::modulo(t, 60)?, "02d")?
    ))
}

/// cut_marker(path, start, length, folder, stream)
pub fn cut_marker(t: &mut Tools, path: &str, start: f64, length: f64, folder: &str, stream: &Json) -> Result<String> {
    if length < 1.0 {
        return err("the jingle lasts a second or more");
    }
    t.require(&["ffmpeg"], false, false, "auto")?;
    let out = pypath::join(folder, "marker.wav");
    let mut cmd = vec![prog(t, "ffmpeg")?];
    cmd.extend(strs(&[
        "-v",
        "error",
        "-nostdin",
        "-y",
        "-ss",
        &py::fixed(start, 3),
        "-t",
        &py::fixed(length, 3),
        "-i",
        path,
        "-map",
        &format!("0:a:{}", stream.to_str()),
        "-ac",
        "1",
        "-ar",
        "16000",
        &out,
    ]));
    let p = run(t, &cmd, true, Some(600))?;
    if p.rc != 0 || !pyos::isfile(&out) || pyos::getsize(&out)? < 44 + 32000 {
        check_sound(t, path, stream)?;
        return oncemore(
            "OncemoreError",
            format!("less than a second of sound at {} in {}", clock(start)?, pypath::basename(path)),
            vec![
                ("hint", Json::str("Is the time inside the recording, a second or more before its end?")),
                ("details", Json::Obj(vec![("output".into(), Json::Str(tools::tail(&String::from_utf8_lossy(&p.err), 25)))])),
            ],
        );
    }
    Ok(out)
}

fn invisible(c: char) -> bool {
    matches!(c as u32, 0x200B..=0x200D | 0x2060 | 0xFEFF)
}

/// " ".join(s.split())
fn squash(s: &str) -> String {
    s.split(unicode::space).filter(|w| !w.is_empty()).collect::<Vec<_>>().join(" ")
}

/// clean(names)
pub fn clean(names: &[Json]) -> Result<Vec<String>> {
    let out: Vec<String> = names
        .iter()
        .map(|n| squash(&n.to_str().chars().filter(|c| !invisible(*c)).collect::<String>()))
        .collect();
    if out.is_empty() {
        return err("no names");
    }
    if let Some(i) = out.iter().position(|n| n.is_empty()) {
        return err_hint(format!("name {} is empty", i + 1), "Write a name on each line, or take the empty one out.");
    }
    Ok(out)
}

fn first_track(title: &Json) -> Result<Option<Json>> {
    let tracks = title.get("audio_tracks").filter(|t| t.truthy());
    match tracks {
        None => Ok(None),
        Some(Json::Arr(a)) => Ok(Some(a[0].clone())),
        Some(Json::Str(_)) => Ok(Some(Json::Null)),
        Some(Json::Obj(_)) => raise("KeyError", "0"),
        Some(other) => raise("TypeError", format!("'{}' object is not subscriptable", other.class())),
    }
}

/// sound_of(title)
pub fn sound_of(title: &Json) -> Result<Json> {
    let src = match first_track(title)? {
        Some(t @ Json::Obj(_)) => t.get("source").cloned().unwrap_or(Json::Null),
        _ => Json::Null,
    };
    if src.truthy() {
        return Ok(src);
    }
    match title.get("source") {
        Some(s) => Ok(s.clone()),
        None => raise("KeyError", "'source'"),
    }
}

/// stream_of(title)
pub fn stream_of(title: &Json) -> Result<Json> {
    match first_track(title)? {
        Some(t @ Json::Obj(_)) => match t.get("stream").filter(|s| s.truthy()) {
            Some(s) => crate::encode::py_int(s),
            None => Ok(Json::Int(0)),
        },
        _ => Ok(Json::Int(0)),
    }
}

fn check_count(n: usize) -> Result<()> {
    if n > MAX_NAMES {
        return err_hint(
            format!("{n} names: a title holds at most {MAX_NAMES} chapters"),
            "Split the recording into two titles, and the list with it.",
        );
    }
    Ok(())
}

/// check_no_attack(no_attack, names, first_at_play)
pub fn check_no_attack(no_attack: &Json, names: &[String], first_at_play: bool) -> Result<Vec<i64>> {
    let mut marks: Vec<i64> = vec![];
    let low = if first_at_play { 0 } else { 1 };
    let items = match no_attack {
        Json::Arr(a) => a.clone(),
        x if !x.truthy() => vec![],
        Json::Str(s) => s.chars().map(|c| Json::Str(c.to_string())).collect(),
        Json::Obj(o) => o.iter().map(|(k, _)| Json::Str(k.clone())).collect(),
        other => return raise("TypeError", format!("'{}' object is not iterable", other.class())),
    };
    for i in items {
        let ok = match &i {
            Json::Int(v) => *v >= 0 && (*v as usize) < names.len(),
            _ => false,
        };
        if !ok {
            return err_hint(
                format!("\"no attack\" mark {} is not the index of a name", i.repr()),
                format!("A whole number from {low} to {} (0-based: the second name is 1).", names.len() as i64 - 1),
            );
        }
        let v = match i {
            Json::Int(v) => v,
            _ => unreachable!(),
        };
        if v == 0 && !first_at_play {
            return err_hint(
                "the first name cannot be marked \"no attack\"",
                "The first act starts at the recording's start, jingle or none.",
            );
        }
        marks.push(v);
    }
    marks.sort();
    marks.dedup();
    if !marks.is_empty() && marks.len() == names.len() {
        return err_hint("every name is marked \"no attack\"", "At least one act is at a play of the jingle.");
    }
    Ok(marks)
}

/// _check_sound(path, stream)
pub fn check_sound(t: &mut Tools, path: &str, stream: &Json) -> Result<()> {
    t.require(&["ffprobe"], false, false, "auto")?;
    let mut cmd = vec![prog(t, "ffprobe")?];
    cmd.extend(strs(&["-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path]));
    let p = run(t, &cmd, true, Some(600))?;
    if p.rc != 0 {
        return Ok(());
    }
    let count = String::from_utf8_lossy(&p.out).split(unicode::space).filter(|w| !w.is_empty()).count() as i64;
    let le = py::json_cmp(&Json::Int(count), stream) != Some(std::cmp::Ordering::Greater);
    if le {
        let base = pypath::basename(path);
        let msg = if count == 0 {
            format!("{base} has no sound")
        } else {
            let next = match stream {
                Json::Int(s) => (s + 1).to_string(),
                other => py::g_any(other.f() + 1.0),
            };
            format!("{base} has {count} audio stream(s); the title's sound is stream {next}")
        };
        return err_hint(
            msg,
            "Chapters from pauses or a jingle are found in the sound: use the recording with its sound, or give the title its separate sound file.",
        );
    }
    Ok(())
}

/// plan's arguments.
#[derive(Clone, Debug)]
pub struct PlanArgs {
    pub seconds: f64,
    pub noise: f64,
    pub preroll: f64,
    pub marker: Option<String>,
    pub match_: f64,
    pub marker_at: String,
    pub marker_from: Option<Json>,
    pub marker_length: Json,
    pub stream: Json,
    pub cut: Option<String>,
    pub edge: Json,
    pub edge_start: Json,
    pub edge_end: Json,
    pub no_attack: Json,
    pub first_at_play: bool,
}

impl Default for PlanArgs {
    fn default() -> PlanArgs {
        PlanArgs {
            seconds: 5.0,
            noise: -40.0,
            preroll: 1.0,
            marker: None,
            match_: 0.6,
            marker_at: "start".into(),
            marker_from: None,
            marker_length: Json::Float(8.0),
            stream: Json::Int(0),
            cut: None,
            edge: Json::Float(EDGE),
            edge_start: Json::Null,
            edge_end: Json::Null,
            no_attack: Json::Arr(vec![]),
            first_at_play: false,
        }
    }
}

fn f(x: f64) -> Json {
    Json::Float(x)
}

fn said(first: f64, last: f64) -> Vec<(String, Json)> {
    vec![
        ("edge".into(), if first == last { f(first) } else { Json::Null }),
        ("edge_start".into(), f(first)),
        ("edge_end".into(), f(last)),
    ]
}

/// plan(path, names, ...)
pub fn plan(t: &mut Tools, path: &str, names: &[Json], a: &PlanArgs) -> Result<Json> {
    let names = clean(names)?;
    check_count(names.len())?;
    let jingle = a.marker.as_deref().is_some_and(|m| !m.is_empty()) || a.marker_from.is_some();
    if a.first_at_play && !jingle {
        return err_hint(
            "the first name at the first play is only for the jingle ways",
            "Chapters at pauses start at the recording's start.",
        );
    }
    if a.no_attack.truthy() && !jingle {
        return err_hint(
            "\"no attack\" marks are only for the jingle ways",
            "Chapters at pauses count every act: take the marks out, or find the acts by the jingle (--marker).",
        );
    }
    let no_attack = check_no_attack(&a.no_attack, &names, a.first_at_play)?;
    if a.first_at_play && names.len() - no_attack.len() + 1 > MAX_NAMES {
        return err_hint(
            format!(
                "{} names after the part before the first play: a title holds at most {MAX_NAMES} chapters",
                names.len() - no_attack.len()
            ),
            "Split the recording into two titles, and the list with it.",
        );
    }
    let (first, last) = edges(&a.edge, &a.edge_start, &a.edge_end)?;
    let ends = ends_said(first, last);
    if let Some(from) = &a.marker_from {
        let tmp = t.host.mkdtemp("oncemore-marker-")?;
        let r = (|| -> Result<Json> {
            let from_f = py::float_call(from)?;
            let len_f = py::float_call(&a.marker_length)?;
            let marker = cut_marker(t, path, from_f, len_f, &tmp, &a.stream)?;
            let shown = format!("the {} s at {} in {}", g(len_f), clock(from_f)?, pypath::basename(path));
            let inner = PlanArgs {
                marker: Some(marker),
                marker_from: None,
                marker_length: Json::Float(8.0),
                cut: Some(shown),
                edge: Json::Float(EDGE),
                edge_start: f(first),
                edge_end: f(last),
                no_attack: Json::Arr(no_attack.iter().map(|v| Json::Int(*v)).collect()),
                ..a.clone()
            };
            let names: Vec<Json> = names.iter().map(|n| Json::str(n)).collect();
            plan(t, path, &names, &inner)
        })();
        pyos::rmtree(&tmp);
        return r;
    }
    if let Some(marker) = a.marker.as_deref().filter(|m| !m.is_empty()) {
        let (plays, length, duration) = marker_plays(t, path, marker, a.match_, &a.stream, true, a.cut.as_deref())?;
        let mut starts: Vec<f64> = if a.first_at_play { vec![] } else { vec![0.0] };
        let top = if duration != 0.0 { duration } else { f64::INFINITY } - last;
        for (tt, _) in &plays {
            let at = if a.marker_at == "start" { *tt } else { tt + length };
            if first < at && at < top {
                starts.push(py::round_to(tt + if a.marker_at == "end" { length } else { 0.0 }, 3));
            }
        }
        let expected = names.len() - no_attack.len();
        let markers = Json::Arr(
            plays
                .iter()
                .map(|(tt, s)| Json::Obj(vec![("start".into(), f(*tt)), ("score".into(), f(*s))]))
                .collect(),
        );
        if starts.len() != expected {
            let mut parts = vec![];
            for (tt, s) in &plays {
                parts.push(format!("{} ({})", clock(*tt)?, py::fixed(*s, 2)));
            }
            let listed = if parts.is_empty() { "none".to_string() } else { parts.join(", ") };
            let more = starts.len() > expected;
            let msg = format!(
                "{} name(s){}{} but {} part(s) at the plays of the marker (a match of {} or more); plays: {listed}{ends}",
                names.len(),
                if !no_attack.is_empty() { format!(", {} marked no attack ({expected} expected)", no_attack.len()) } else { String::new() },
                if a.first_at_play { ", the first at the first play" } else { "" },
                starts.len(),
                g(a.match_)
            );
            let hint = format!(
                "{}{}",
                if more { "Fewer parts: a higher --match (e.g. 0.8)." } else { "More parts: a lower --match (e.g. 0.45)." },
                if a.first_at_play {
                    " Or put right the list (the part before the first play has no name)."
                } else {
                    " Or put right the list (a name for the part before the first play)."
                }
            );
            let mut details = vec![
                ("markers".into(), markers),
                ("parts".into(), Json::Arr(starts.iter().map(|x| f(*x)).collect())),
                ("names".into(), Json::Int(names.len() as i64)),
                ("expected".into(), Json::Int(expected as i64)),
                ("no_attack".into(), Json::Arr(no_attack.iter().map(|v| Json::Int(*v)).collect())),
                ("first_at_play".into(), Json::Bool(a.first_at_play)),
            ];
            details.extend(said(first, last));
            return oncemore("OncemoreError", msg, vec![("hint", Json::Str(hint)), ("details", Json::Obj(details))]);
        }
        let mut out = vec![
            ("chapters".into(), Json::Arr(starts.iter().map(|x| f(*x)).collect())),
            (
                "names".into(),
                Json::Arr(
                    names
                        .iter()
                        .enumerate()
                        .filter(|(i, _)| !no_attack.contains(&(*i as i64)))
                        .map(|(_, n)| Json::str(n))
                        .collect(),
                ),
            ),
            ("duration".into(), f(duration)),
            ("markers".into(), markers),
            (
                "unplaced".into(),
                Json::Arr(
                    no_attack
                        .iter()
                        .map(|i| Json::Obj(vec![("index".into(), Json::Int(*i)), ("name".into(), Json::str(&names[*i as usize]))]))
                        .collect(),
                ),
            ),
            ("head".into(), Json::Bool(a.first_at_play)),
        ];
        out.extend(said(first, last));
        return Ok(Json::Obj(out));
    }
    let (found, duration) = silences(t, path, a.seconds, a.noise, &a.stream)?;
    let starts = act_starts(&found, duration, a.preroll, first, Some(last));
    let sil = Json::Arr(found.iter().map(|(s, e)| Json::Obj(vec![("start".into(), f(*s)), ("end".into(), f(*e))])).collect());
    if starts.len() != names.len() {
        let mut parts = vec![];
        for (s, e) in &found {
            parts.push(format!("{}-{}", clock(*s)?, clock(*e)?));
        }
        let listed = if parts.is_empty() { "none".to_string() } else { parts.join(", ") };
        let more = starts.len() > names.len();
        let msg = format!(
            "{} name(s) but {} part(s) between silences of {} s or more (quieter than {} dB); silences: {listed}{ends}",
            names.len(),
            starts.len(),
            g(a.seconds),
            g(a.noise)
        );
        let hint = format!(
            "{} Or put right the list (a name for the part before the first act).",
            if more {
                "Fewer parts: a longer --silence, or a lower --noise (e.g. -50)."
            } else {
                "More parts: a shorter --silence, or a higher --noise (e.g. -30); with applause or room noise in the pauses and the same music before each act, chapters at that music (--marker)."
            }
        );
        let mut details = vec![
            ("silences".into(), sil),
            ("parts".into(), Json::Arr(starts.iter().map(|x| f(*x)).collect())),
            ("names".into(), Json::Int(names.len() as i64)),
        ];
        details.extend(said(first, last));
        return oncemore("OncemoreError", msg, vec![("hint", Json::Str(hint)), ("details", Json::Obj(details))]);
    }
    let mut out = vec![
        ("chapters".into(), Json::Arr(starts.iter().map(|x| f(*x)).collect())),
        ("names".into(), Json::Arr(names.iter().map(|n| Json::str(n)).collect())),
        ("duration".into(), duration.map_or(Json::Null, f)),
        ("silences".into(), sil),
    ];
    out.extend(said(first, last));
    Ok(Json::Obj(out))
}

// -- the menu of names ----------------------------------------------------------------

/// menu.find_font and fontfaces.font, as label_font asks them.
pub trait Fonts {
    /// menu.find_font(explicit, text): the font file, or an OncemoreError
    fn find_font(&mut self, explicit: &Json, text: &str) -> Result<String>;
    /// fontfaces.font(path); Err of kind "OSError" or "FontError" when it
    /// cannot be read
    fn font(&mut self, path: &str) -> Result<Font>;
}

fn is_oncemore(e: &PyErr) -> bool {
    e.message.contains("\0\0")
}

/// label_font(names, heading, explicit)
pub fn label_font(fonts: &mut dyn Fonts, names: &[String], heading: &str, explicit: &Json) -> Result<Option<Font>> {
    let path = match fonts.find_font(explicit, &format!("{heading}{}0123456789 ./", names.concat())) {
        Ok(p) => p,
        Err(e) if is_oncemore(&e) => {
            match fonts.find_font(explicit, &format!("{heading}0123456789 ./")) {
                Ok(_) => {}
                Err(x) if is_oncemore(&x) => {
                    if message_of(&e).contains("no usable font") {
                        return Ok(None);
                    }
                    return Err(e);
                }
                Err(x) => return Err(x),
            }
            let mut bad = vec![];
            for (i, n) in names.iter().enumerate() {
                match fonts.find_font(explicit, n) {
                    Ok(_) => {}
                    Err(x) if is_oncemore(&x) => bad.push(format!("{} ({n})", i + 1)),
                    Err(x) => return Err(x),
                }
            }
            if bad.is_empty() {
                if message_of(&e).contains("no usable font") {
                    return Ok(None);
                }
                return Err(e);
            }
            return err_hint(
                format!(
                    "name {}{} has a character no menu font draws",
                    bad[..bad.len().min(5)].join(", "),
                    if bad.len() > 5 { " ..." } else { "" }
                ),
                "Take it out of the list (an emoji, for one).",
            );
        }
        Err(e) => return Err(e),
    };
    match fonts.font(&path) {
        Ok(f) => Ok(Some(f)),
        Err(e) if e.kind == "FontError" || e.kind.ends_with("Error") && is_os_error(&e.kind) => Ok(None),
        Err(e) => Err(e),
    }
}

fn is_os_error(kind: &str) -> bool {
    matches!(
        kind,
        "OSError" | "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "NotADirectoryError"
    )
}

/// heading_of(disc)
pub fn heading_of(disc: &Json) -> Result<String> {
    match disc.get("label") {
        None => Ok("PROGRAM".into()),
        Some(Json::Str(s)) => Ok(s.replace('_', " ")),
        Some(other) => raise("AttributeError", format!("'{}' object has no attribute 'replace'", other.class())),
    }
}

/// check_names(data, names, heading)
pub fn check_names(fonts: &mut dyn Fonts, data: &Json, names: &[Json], heading: Option<&str>) -> Result<()> {
    let disc = data.get("disc").filter(|d| d.truthy()).cloned().unwrap_or(Json::Obj(vec![]));
    let names = clean(names)?;
    let h = match heading.filter(|h| !h.is_empty()) {
        Some(h) => h.to_string(),
        None => heading_of(&disc)?,
    };
    label_font(fonts, &names, &h, disc.get("font").unwrap_or(&Json::Null))?;
    Ok(())
}

/// page_ids(menu_id, pages)
pub fn page_ids(menu_id: &str, pages: i64) -> Vec<String> {
    (1..=pages).map(|p| if p == 1 { menu_id.to_string() } else { format!("{menu_id}-{p}") }).collect()
}

/// is_page(mid, menu_id, pages)
pub fn is_page(mid: &str, menu_id: &str, pages: i64) -> bool {
    if mid == menu_id {
        return true;
    }
    let Some(rest) = mid.strip_prefix(menu_id).and_then(|r| r.strip_prefix('-')) else { return false };
    let b = rest.as_bytes();
    let ok = (b.len() == 1 || b.len() == 2) && (b'1'..=b'9').contains(&b[0]) && b[1..].iter().all(|c| c.is_ascii_digit());
    ok && {
        let n: i64 = rest.parse().unwrap();
        2 <= n && n <= pages.max(9)
    }
}

fn color_ok(v: &str) -> bool {
    let b = v.as_bytes();
    b.len() == 7 && b[0] == b'#' && b[1..].iter().all(|c| c.is_ascii_hexdigit())
}

fn upper(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        unicode::push_upper(c, &mut out);
    }
    out
}

/// menu_options(raw)
pub fn menu_options(raw: &Json) -> Result<Vec<(String, Json)>> {
    let mut out: Vec<(String, Json)> = vec![];
    let defaults = menu_defaults();
    let items: Vec<(String, Json)> = if raw.truthy() { obj(raw).to_vec() } else { vec![] };
    for (k, v) in &items {
        if !defaults.iter().any(|(d, _)| d == k) {
            let mut keys: Vec<&str> = defaults.iter().map(|(d, _)| d.as_str()).collect();
            keys.sort();
            return err_hint(format!("menu option {} is not one", py::repr_str(k)), format!("One of {}.", keys.join(", ")));
        }
        let mut v = v.clone();
        if let Some((lo, hi)) = numbers(k) {
            let n = match &v {
                Json::Bool(_) => None,
                other => py::int_of(unicode::strip(&other.to_str())).ok(),
            };
            let n = match n {
                Some(Json::Int(n)) if lo <= n && n <= hi => n,
                Some(Json::Int(_)) | Some(Json::Big(_)) | None | Some(_) => {
                    return err(format!(
                        "menu option {k}: {} is not {}",
                        v.repr(),
                        if k == "columns" { "1, 2 or 3".to_string() } else { format!("a whole number from {lo} to {hi}") }
                    ))
                }
            };
            v = Json::Int(n);
        } else if k.ends_with("_color") {
            match &v {
                Json::Str(s) if color_ok(s) => v = Json::Str(upper(s)),
                _ => {
                    return err_hint(format!("menu option {k}: {} is not a colour", v.repr()), "A colour is #RRGGBB, such as #FFD400.")
                }
            }
        } else if k == "heading" {
            match &v {
                Json::Str(s) if !unicode::strip(s).is_empty() && s.chars().count() <= 60 => v = Json::Str(squash(s)),
                _ => return err(format!("menu option {k}: give 1 to 60 characters")),
            }
        } else {
            match &v {
                Json::Str(s) if !unicode::strip(s).is_empty() && s.chars().count() <= 40 => {
                    if k == "label_format" {
                        if let Err(e) = pyfmt::fill_label_any(s, &[("n", Label::Int(1)), ("name", Label::Str("x".into()))]) {
                            if ["KeyError", "IndexError", "ValueError", "LabelFormatError"].contains(&e.kind.as_str()) {
                                return err_hint(
                                    format!("menu option label_format: {} cannot be filled in ({})", py::repr_str(s), e.message),
                                    "Use {n} for the number (or {n:02d}) and {name} for the name.",
                                );
                            }
                            return Err(e);
                        }
                    }
                }
                _ => return err(format!("menu option {k}: give 1 to 40 characters")),
            }
        }
        json::set(&mut out, k, v);
    }
    let get = |k: &str, d: i64| out.iter().find(|(x, _)| x == k).map_or(d, |(_, v)| v.f() as i64);
    let (per_page, columns) = (get("per_page", PER_PAGE), get("columns", 2));
    if ceil_div(per_page, columns) > MAX_ROWS {
        return err_hint(
            format!("menu option per_page: {per_page} names in {columns} column(s) are more than {MAX_ROWS} rows"),
            "More columns, or fewer names a page.",
        );
    }
    Ok(out)
}

/// grid(per_page, columns, k)
pub fn grid(per_page: i64, columns: i64, k: f64) -> Json {
    let rows = ceil_div(per_page, columns);
    let step = py::min2(46.0, ROWS_SPAN as f64 / rows as f64);
    let mut dy = py::round_i(step * k);
    dy += dy.rem_euclid(2);
    let pitch = (RIGHT - LEFT + 20).div_euclid(columns);
    let share = if rows <= 9 { 0.52 } else { 0.40 };
    let even = py::round_i(step) + py::round_i(step).rem_euclid(2);
    let size = 24.min((step * share + 0.5).trunc() as i64).min(((even - 14) as f64 / 1.1).trunc() as i64);
    Json::Obj(vec![
        ("rows".into(), Json::Int(rows)),
        ("dy".into(), Json::Int(dy)),
        ("size".into(), Json::Int(size)),
        ("pitch".into(), Json::Int(pitch)),
        ("col_w".into(), Json::Int(pitch - 20)),
    ])
}

fn gi(v: &Json, k: &str) -> i64 {
    v.get(k).map_or(0, |x| x.f() as i64)
}

/// _fill(fmt, n, name)
fn fill(fmt: &str, n: i64, name: &str) -> Result<String> {
    match pyfmt::fill_label_any(fmt, &[("n", Label::Int(n)), ("name", Label::Str(name.into()))]) {
        Err(e) if e.kind == "LabelFormatError" => err_hint(
            format!("menu option label_format: {} cannot be filled in for name {n} ({})", py::repr_str(fmt), e.message),
            "Use {n} for the number (or {n:02d}) and {name} for the name.",
        ),
        other => other,
    }
}

fn aspect_ints(aspect: &str) -> Result<(i64, i64)> {
    let parts: Vec<&str> = aspect.split(':').collect();
    let mut nums = vec![];
    for (i, p) in parts.iter().enumerate() {
        if i == 2 {
            return raise("ValueError", "too many values to unpack (expected 2)");
        }
        nums.push(int_part_any(p)?);
    }
    if nums.len() < 2 {
        return raise("ValueError", format!("not enough values to unpack (expected 2, got {})", nums.len()));
    }
    Ok((nums[0], nums[1]))
}

fn int_part_any(s: &str) -> Result<i64> {
    match py::int_of(s)? {
        Json::Int(v) => Ok(v),
        _ => raise("OverflowError", "int too large to convert to float"),
    }
}

/// menu(menu_id, title_id, names, heading, height, aspect, font, options, theme, first)
#[allow(clippy::too_many_arguments)]
pub fn menu(
    menu_id: &str,
    title_id: &Json,
    names: &[String],
    heading: &Json,
    height: i64,
    aspect: &str,
    font: Option<&Font>,
    options: &Json,
    theme: &Json,
    first: i64,
    comp: bool,
) -> Result<Vec<Json>> {
    let mut o = menu_defaults();
    let theme_items: Vec<(String, Json)> = if theme.truthy() { obj(theme).to_vec() } else { vec![] };
    for (k, v) in &theme_items {
        if THEMED.contains(&k.as_str()) {
            json::set(&mut o, k, v.clone());
        }
    }
    let asked = menu_options(options)?;
    for (k, v) in &asked {
        json::set(&mut o, k, v.clone());
    }
    let themed: Vec<(String, Json)> = THEMED
        .iter()
        .filter_map(|k| {
            let v = theme_items.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone())?;
            (v.truthy() && !asked.iter().any(|(x, _)| x == k)).then(|| (k.to_string(), v))
        })
        .collect();
    let get = |k: &str| o.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or(Json::Null);
    let k = height as f64 / 480.0;
    let (a, b) = aspect_ints(aspect)?;
    let squeeze = 720.0 / (height as f64 * a as f64 / b as f64);
    let me = Measure { font, squeeze, compensated: comp };
    let fit = |t: &str, w: f64, size: f64| -> String { text(&me.fit(&chars(t), w, size)) };
    let (per_page, columns) = (get("per_page").f() as i64, get("columns").f() as i64);
    let pages = ceil_div(names.len() as i64, per_page).max(1);
    if pages > MAX_PAGES {
        let least = ceil_div(names.len() as i64, MAX_PAGES);
        return err_hint(
            format!("{} names at {per_page} a page are {pages} pages; a list has at most {MAX_PAGES}", names.len()),
            format!("At least {least} a page."),
        );
    }
    let ids = page_ids(menu_id, pages);
    let lastid = ids.last().unwrap();
    if lastid.chars().count() > MAX_ID {
        return err_hint(
            format!("menu {}: a menu id is at most {MAX_ID} characters", py::repr_str(lastid)),
            format!("A shorter menu id for {pages} pages (--menu-id)."),
        );
    }
    let heading = match get("heading") {
        h if h.truthy() => h,
        _ => heading.clone(),
    };
    let Some(heading) = heading.as_str().map(str::to_string) else {
        // (_fit measures it a character at a time)
        return raise("TypeError", format!("'{}' object is not iterable", heading.class()));
    };
    let hsize = get("heading_size").f() as i64;
    let gr = grid(per_page, columns, k);
    let (dy, size, col_w, rows, pitch) = (gi(&gr, "dy"), gi(&gr, "size"), gi(&gr, "col_w"), gi(&gr, "rows"), gi(&gr, "pitch"));
    let top = py::round_i(ROWS_TOP as f64 * k);
    let nav_y = py::round_i(394.0 * k);
    let (next_x, prev_x) = (RIGHT - 90, RIGHT - 90 - 130);
    let label_format = get("label_format").to_str();
    let mut out = vec![];
    let tid = title_id.to_str();
    for p in 0..pages {
        let hy = py::round_i(48.0 * k);
        let mut texts = vec![Json::Obj(vec![
            (
                "text".into(),
                Json::Str(fit(&heading, (RIGHT - LEFT - if pages > 1 { 90 } else { 0 }) as f64, hsize as f64)),
            ),
            ("x".into(), Json::Int(LEFT)),
            ("y".into(), Json::Int(hy)),
            ("size".into(), Json::Int(hsize)),
        ])];
        let mut buttons = vec![];
        let lo = (p * per_page) as usize;
        let hi = (((p + 1) * per_page) as usize).min(names.len());
        for (slot, name) in names[lo.min(names.len())..hi].iter().enumerate() {
            let i = p * per_page + slot as i64;
            let (col, row) = (slot as i64 / rows, slot as i64 % rows);
            let label = fit(&fill(&label_format, i + 1, name)?, col_w as f64, size as f64);
            buttons.push(Json::Obj(vec![
                ("id".into(), Json::Str(format!("act{}", i + 1))),
                ("label".into(), Json::Str(label)),
                ("x".into(), Json::Int(LEFT + col * pitch)),
                ("y".into(), Json::Int(top + row * dy)),
                ("size".into(), Json::Int(size)),
                ("action".into(), Json::Str(format!("chapter:{tid}:{}", i + first))),
            ]));
        }
        let pw = if pages > 1 { prev_x - 30 - LEFT } else { RIGHT - LEFT };
        buttons.push(Json::Obj(vec![
            ("id".into(), Json::str("playall")),
            ("label".into(), Json::Str(fit(&get("playall_label").to_str(), pw as f64, size as f64))),
            ("x".into(), Json::Int(LEFT)),
            ("y".into(), Json::Int(nav_y)),
            ("size".into(), Json::Int(size)),
            ("action".into(), Json::Str(format!("title:{tid}"))),
        ]));
        if pages > 1 {
            let prev = ids[(p - 1).rem_euclid(pages) as usize].clone();
            buttons.push(Json::Obj(vec![
                ("id".into(), Json::str("prev")),
                ("label".into(), Json::Str(fit(&get("prev_label").to_str(), 100.0, size as f64))),
                ("x".into(), Json::Int(prev_x)),
                ("y".into(), Json::Int(nav_y)),
                ("size".into(), Json::Int(size)),
                ("action".into(), Json::Str(format!("menu:{prev}"))),
            ]));
            buttons.push(Json::Obj(vec![
                ("id".into(), Json::str("next")),
                ("label".into(), Json::Str(fit(&get("next_label").to_str(), 90.0, size as f64))),
                ("x".into(), Json::Int(next_x)),
                ("y".into(), Json::Int(nav_y)),
                ("size".into(), Json::Int(size)),
                ("action".into(), Json::Str(format!("menu:{}", ids[((p + 1) % pages) as usize]))),
            ]));
            let number = format!("{} / {pages}", p + 1);
            let w = me.width(&chars(&number), 20.0).ceil() as i64;
            texts.push(Json::Obj(vec![
                ("text".into(), Json::Str(number)),
                ("x".into(), Json::Int(RIGHT - w)),
                ("y".into(), Json::Int(hy + 8)),
                ("size".into(), Json::Int(20)),
            ]));
        }
        route(&mut buttons, pages > 1, columns, rows)?;
        let mut page = vec![
            ("id".into(), Json::Str(ids[p as usize].clone())),
            ("background_color".into(), get("background_color")),
            ("highlight_color".into(), get("highlight_color")),
            ("select_color".into(), get("select_color")),
            ("texts".into(), Json::Arr(texts)),
            ("buttons".into(), Json::Arr(buttons)),
        ];
        if get("text_color").truthy() {
            page.push(("text_color".into(), get("text_color")));
        }
        if !themed.is_empty() {
            page.push(("theme_colors".into(), Json::Obj(themed.clone())));
        }
        out.push(Json::Obj(page));
    }
    Ok(out)
}

fn same(a: &Json, b: &Json) -> bool {
    let up = |v: &Json| match v {
        Json::Str(s) => Json::Str(upper(s)),
        other => other.clone(),
    };
    json::py_eq(&up(a), &up(b))
}

/// retheme(page, theme, old_theme, asked)
pub fn retheme(page: &mut Json, theme: &Json, old_theme: &Json, asked: &[String]) {
    let empty = Json::Obj(vec![]);
    let theme = if theme.truthy() { theme } else { &empty };
    let rec = match page.get("theme_colors") {
        Some(r @ Json::Obj(_)) => Some(r.clone()),
        _ => None,
    };
    let old = if old_theme.truthy() { old_theme } else { &empty };
    let mut now: Vec<(String, Json)> = vec![];
    for k in THEMED {
        if asked.iter().any(|a| a == k) {
            continue;
        }
        let default = default_of(k);
        let was: Vec<Json> = match &rec {
            Some(r) => vec![r.get(k).cloned().unwrap_or(default.clone())],
            None => {
                let mut w = vec![default.clone()];
                for t in [old, theme] {
                    if let Some(v) = t.get(k).filter(|v| v.truthy()) {
                        w.push(v.clone());
                    }
                }
                w
            }
        };
        let cur = page.get(k).cloned().unwrap_or(Json::Null);
        if !was.iter().any(|w| same(&cur, w)) {
            continue;
        }
        if let Some(v) = theme.get(k).filter(|v| v.truthy()) {
            json::set(obj_mut(page), k, v.clone());
            now.push((k.to_string(), v.clone()));
        } else if matches!(default, Json::Null) {
            pop(page, k);
        } else {
            json::set(obj_mut(page), k, default);
        }
    }
    if !now.is_empty() {
        json::set(obj_mut(page), "theme_colors", Json::Obj(now));
    } else {
        pop(page, "theme_colors");
    }
}

/// retheme_all(data, old_theme)
pub fn retheme_all(data: &mut Json, old_theme: &Json) -> Result<()> {
    let theme = data
        .get("disc")
        .filter(|d| d.truthy())
        .and_then(|d| d.get("theme"))
        .filter(|t| t.truthy())
        .cloned()
        .unwrap_or(Json::Obj(vec![]));
    let titles = list(data.get("titles").filter(|t| t.truthy()));
    if let Some(Json::Arr(menus)) = obj_mut(data).iter_mut().find(|(k, _)| k == "menus").map(|(_, v)| v) {
        for m in menus.iter_mut() {
            let mut any = false;
            for t in &titles {
                if names_of(m, t.get("id").unwrap_or(&Json::Null))? {
                    any = true;
                    break;
                }
            }
            if any {
                retheme(m, &theme, old_theme, &[]);
            }
        }
    }
    Ok(())
}

/// names_of(m, title_id)
pub fn names_of(m: &Json, title_id: &Json) -> Result<bool> {
    let mut acts = vec![];
    for b in list(m.get("buttons").filter(|b| b.truthy())) {
        let id = sget(&b, "id")?;
        if made_id(&id) && id.starts_with("act") {
            acts.push(b);
        }
    }
    let prefix = format!("chapter:{}:", title_id.to_str());
    for b in &acts {
        if !sget(b, "action")?.starts_with(&prefix) {
            return Ok(false);
        }
    }
    Ok(!acts.is_empty())
}

fn is_digit(c: char) -> bool {
    unicode::digit(c)
}

fn kind(c: char) -> Option<&'static str> {
    if is_digit(c) {
        Some("digit")
    } else if unicode::word(c) && c != '_' {
        Some("word")
    } else {
        None
    }
}

/// _apart(label, i, j)
pub fn apart(label: &[char], i: usize, j: usize) -> bool {
    (i == 0 || kind(label[i - 1]).is_none() || kind(label[i - 1]) != kind(label[i]))
        && (j == label.len() || kind(label[j]).is_none() || kind(label[j]) != kind(label[j - 1]))
}

fn standard_height(disc: &Json) -> Result<i64> {
    let s = disc.get("standard").cloned().unwrap_or(Json::str("NTSC"));
    match s.as_str() {
        Some("NTSC") => Ok(480),
        Some("PAL") => Ok(576),
        _ => raise("KeyError", s.repr()),
    }
}

/// relabel(data, title_id, k, old, new): [(menu id, button id, label)]
pub fn relabel(fonts: &mut dyn Fonts, data: &mut Json, title_id: &Json, k: &Json, old: &Json, new: &Json, comp: bool) -> Result<Vec<Json>> {
    let s = |v: &Json| -> String {
        if v.truthy() {
            unicode::strip(&v.to_str()).to_string()
        } else {
            String::new()
        }
    };
    let (old, new) = (s(old), s(new));
    let tid = title_id.to_str();
    let action = format!("chapter:{tid}:{}", k.to_str());
    let menus = list(data.get("menus").filter(|m| m.truthy()));
    if new.is_empty() && !old.is_empty() {
        let mut playing = false;
        for m in &menus {
            if names_of(m, title_id)? {
                for x in list(m.get("buttons").filter(|b| b.truthy())) {
                    if act_id(&sget(&x, "id")?) && x.get("action").and_then(|a| a.as_str()) == Some(action.as_str()) {
                        playing = true;
                    }
                }
            }
        }
        if playing {
            let next = match k {
                Json::Int(v) => (v + 1).to_string(),
                other => py::g_any(other.f() + 1.0),
            };
            return err_hint(
                format!("chapter {next} has a name button; its name cannot be empty"),
                "Give it a name, or write the list of names again.",
            );
        }
    }
    if old.is_empty() || new.is_empty() || old == new {
        return Ok(vec![]);
    }
    let disc = data.get("disc").filter(|d| d.truthy()).cloned().unwrap_or(Json::Obj(vec![]));
    let height = standard_height(&disc)?;
    let aspect = disc.get("aspect").cloned().unwrap_or(Json::str("16:9"));
    let (a, b) = aspect_ints(&aspect.to_str())?;
    let squeeze = 720.0 / (height as f64 * a as f64 / b as f64);
    let mut pages = vec![];
    for (mi, m) in menus.iter().enumerate() {
        if names_of(m, title_id)? {
            pages.push(mi);
        }
    }
    let mut xs: Vec<f64> = vec![];
    for &mi in &pages {
        for x in list(menus[mi].get("buttons").filter(|b| b.truthy())) {
            if act_id(&sget(&x, "id")?) {
                let v = x.get("x").map_or(LEFT as f64, |v| v.f());
                if !xs.contains(&v) {
                    xs.push(v);
                }
            }
        }
    }
    xs.sort_by(|p, q| p.partial_cmp(q).unwrap_or(std::cmp::Ordering::Equal));
    let pitch = if xs.len() >= 2 {
        xs.windows(2).map(|w| w[1] - w[0]).fold(f64::INFINITY, |a, x| py::min2(a, x))
    } else if !xs.is_empty() && xs[0] < LEFT as f64 {
        320.0
    } else {
        gi(&grid(PER_PAGE, 2, 1.0), "pitch") as f64
    };
    let mut font: Option<Font> = None;
    let mut changed = vec![];
    let oc = chars(&old);
    let nc = chars(&new);
    for &mi in &pages {
        let menu_id = menus[mi].get("id").cloned().unwrap_or(Json::Null);
        let buttons = list(menus[mi].get("buttons").filter(|b| b.truthy()));
        for (bi, x) in buttons.iter().enumerate() {
            if !(act_id(&sget(x, "id")?) && x.get("action").and_then(|a| a.as_str()) == Some(action.as_str())) {
                continue;
            }
            let label = chars(&x.get("label").cloned().unwrap_or(Json::str("")).to_str());
            let mut found = None;
            if label.len() >= oc.len() {
                for i in (0..=label.len() - oc.len()).rev() {
                    if label[i..i + oc.len()] == oc[..] && apart(&label, i, i + oc.len()) {
                        found = Some(i);
                        break;
                    }
                }
            }
            let full: Vec<char> = if let Some(i) = found {
                [&label[..i], &nc[..], &label[i + oc.len()..]].concat()
            } else if label.ends_with(&['.', '.', '.']) {
                let cut = &label[..label.len() - 3];
                let at = (0..cut.len()).find(|&i| oc.starts_with(&cut[i..]));
                let Some(at) = at else { continue };
                [&cut[..at], &nc[..]].concat()
            } else {
                continue;
            };
            if font.is_none() {
                font = label_font(fonts, std::slice::from_ref(&new), "", disc.get("font").unwrap_or(&Json::Null))?;
            }
            let size = x.get("size").map_or(24.0, |v| v.f());
            let me = Measure { font: font.as_ref(), squeeze, compensated: comp };
            let lab = text(&me.fit(&full, pitch - 20.0, size));
            // (in place: the project's own button)
            if let Some(Json::Arr(ms)) = obj_mut(data).iter_mut().find(|(k, _)| k == "menus").map(|(_, v)| v) {
                if let Some(Json::Arr(bs)) = obj_mut(&mut ms[mi]).iter_mut().find(|(k, _)| k == "buttons").map(|(_, v)| v) {
                    json::set(obj_mut(&mut bs[bi]), "label", Json::Str(lab.clone()));
                }
            }
            if menus[mi].get("id").is_none() {
                return raise("KeyError", "'id'");
            }
            changed.push(Json::Arr(vec![menu_id.clone(), x.get("id").cloned().unwrap_or(Json::Null), Json::Str(lab)]));
        }
    }
    Ok(changed)
}

/// relabel_pictures(data, title_id, k, old, new): [(menu id, button id, label)]
pub fn relabel_pictures(fonts: &mut dyn Fonts, data: &mut Json, title_id: &Json, k: &Json, old: &str, new: &str, comp: bool) -> Result<Vec<Json>> {
    let bare = |s: &str| -> Vec<char> { s.chars().filter(|&c| !unicode::space(c)).collect() };
    let said = |v: Option<&Json>| v.filter(|v| v.truthy()).map_or(String::new(), |v| v.to_str());
    let was = bare(old);
    let action = format!("chapter:{}:{}", title_id.to_str(), k.to_str());
    let rows: Vec<String> = new
        .split('\n')
        .map(|y| y.split(unicode::space).filter(|w| !w.is_empty()).collect::<Vec<_>>().join(" "))
        .filter(|x| !x.is_empty())
        .take(2)
        .collect();
    if was.is_empty() || rows.is_empty() {
        return Ok(vec![]);
    }
    let disc = data.get("disc").filter(|d| d.truthy()).cloned().unwrap_or(Json::Obj(vec![]));
    let height = standard_height(&disc)?;
    let (a, b) = aspect_ints(&disc.get("aspect").cloned().unwrap_or(Json::str("16:9")).to_str())?;
    let wide = py::round_i(height as f64 * (a as f64 / b as f64) / 2.0) * 2;
    let squeeze = 720.0 / wide as f64;
    let mut font: Option<Option<Font>> = None;
    let mut changed = vec![];
    for (mi, m) in list(data.get("menus").filter(|m| m.truthy())).iter().enumerate() {
        let buttons = list(m.get("buttons").filter(|b| b.truthy()));
        let pictures: Vec<&Json> = buttons.iter().filter(|x| x.get("thumbnail").is_some_and(|t| t.truthy())).collect();
        let two = pictures.iter().any(|y| said(y.get("label")).contains('\n'));
        for (bi, x) in buttons.iter().enumerate() {
            let Some(pic) = x.get("thumbnail").filter(|t| t.truthy()) else { continue };
            let has = bare(&said(x.get("label")));
            let cut = has.len() > 4 && has.ends_with(&['.', '.', '.']) && was.starts_with(&has[..has.len() - 3]);
            if x.get("action").and_then(|a| a.as_str()) != Some(action.as_str()) || !(has == was || cut) {
                continue;
            }
            if font.is_none() {
                font = Some(label_font(fonts, &[rows.join(" ")], "", disc.get("font").unwrap_or(&Json::Null))?);
            }
            let mut xs: Vec<f64> = pictures.iter().map(|y| y.get("x").map_or(LEFT as f64, |v| v.f())).collect();
            xs.sort_by(|p, q| p.partial_cmp(q).unwrap_or(std::cmp::Ordering::Equal));
            xs.dedup();
            let pitch = xs.windows(2).map(|w| w[1] - w[0]).fold(f64::INFINITY, f64::min);
            let width = if pitch.is_finite() && pitch > 12.0 {
                pitch - 12.0
            } else {
                pic.get("w").filter(|w| w.truthy()).map_or(160.0, |w| w.f())
            };
            let me = Measure { font: font.as_ref().and_then(|f| f.as_ref()), squeeze, compensated: comp };
            let lines = if two { 2 } else { rows.len() as i64 };
            let size = x.get("size").map_or(24.0, |v| v.f());
            let lab = text(&me.label_lines(&chars(&rows.join("\n")), width, size, lines));
            if let Some(Json::Arr(ms)) = obj_mut(data).iter_mut().find(|(k, _)| k == "menus").map(|(_, v)| v) {
                if let Some(Json::Arr(bs)) = obj_mut(&mut ms[mi]).iter_mut().find(|(k, _)| k == "buttons").map(|(_, v)| v) {
                    json::set(obj_mut(&mut bs[bi]), "label", Json::Str(lab.clone()));
                }
            }
            changed.push(Json::Arr(vec![Json::Str(sget(m, "id")?), Json::Str(sget(x, "id")?), Json::Str(lab)]));
        }
    }
    Ok(changed)
}

/// _added(old, new)
pub fn added(old: &Json, new: &mut Json) -> Result<()> {
    let mut extra = vec![];
    for b in list(old.get("buttons").filter(|b| b.truthy())) {
        if !made_id(&sget(&b, "id")?) {
            extra.push(b);
        }
    }
    let mut ids: Vec<Json> = list(new.get("buttons")).iter().map(|b| b.get("id").cloned().unwrap_or(Json::Null)).collect();
    ids.extend(extra.iter().map(|b| b.get("id").cloned().unwrap_or(Json::Null)));
    for b in extra.iter_mut() {
        if let Some(Json::Obj(nav)) = b.get("nav").cloned() {
            let kept: Vec<(String, Json)> = nav.into_iter().filter(|(_, v)| ids.iter().any(|i| json::py_eq(i, v))).collect();
            json::set(obj_mut(b), "nav", Json::Obj(kept));
        }
    }
    let mut buttons = list(new.get("buttons"));
    buttons.extend(extra);
    json::set(obj_mut(new), "buttons", Json::Arr(buttons));
    for (k, v) in obj(old).to_vec() {
        if k != "id" && k != "buttons" && k != "texts" {
            json::set(obj_mut(new), &k, v);
        }
    }
    let texts = list(new.get("texts"));
    let hy = if new.get("texts").is_some_and(|t| t.truthy()) {
        Some(texts[0].get("y").cloned().unwrap_or(Json::Null))
    } else {
        None
    };
    let was = match &hy {
        Some(h) => Json::Int(py::round_i(h.f() * 40.0 / 48.0)),
        None => Json::Null,
    };
    let hyj = hy.clone().unwrap_or(Json::Null);
    let pair = |t: &Json, a: &str, b: &str, x: &Json, y: &Json| {
        json::py_eq(t.get(a).unwrap_or(&Json::Null), x) && json::py_eq(t.get(b).unwrap_or(&Json::Null), y)
    };
    let made = |t: &Json| -> bool {
        let n = |v: i64| Json::Int(v);
        pair(t, "x", "size", &n(60), &n(36))
            || pair(t, "x", "size", &n(600), &n(20))
            || pair(t, "x", "size", &n(LEFT), &n(36))
            || pair(t, "x", "y", &n(60), &was)
            || pair(t, "x", "y", &n(LEFT), &hyj)
            || (json::py_eq(t.get("size").unwrap_or(&Json::Null), &n(20))
                && json::py_eq(
                    t.get("y").unwrap_or(&Json::Null),
                    &Json::Float(if hyj.truthy() { hyj.f() } else { 0.0 } + 8.0),
                ))
    };
    let made_keys = ["text", "x", "y", "size"];
    let mut texts = texts;
    for t in list(old.get("texts").filter(|t| t.truthy())) {
        let extra_keys = obj(&t).iter().any(|(k, _)| !made_keys.contains(&k.as_str()));
        if extra_keys || !made(&t) {
            texts.push(t);
        }
    }
    json::set(obj_mut(new), "texts", Json::Arr(texts));
    Ok(())
}

/// _heading_kept(pages, label, k, key)
pub fn heading_kept(pages: &[Json], label: Option<&str>, k: f64, key: &str) -> Json {
    let made_keys = ["text", "x", "y", "size"];
    let places = [(60, py::round_i(40.0 * k)), (LEFT, py::round_i(48.0 * k))];
    let Some(p0) = pages.first() else { return Json::Null };
    for t in list(p0.get("texts").filter(|t| t.truthy())) {
        let Json::Obj(items) = &t else { continue };
        if !items.iter().all(|(k, _)| made_keys.contains(&k.as_str())) {
            continue;
        }
        let at = places.iter().any(|(x, y)| {
            json::py_eq(t.get("x").unwrap_or(&Json::Null), &Json::Int(*x)) && json::py_eq(t.get("y").unwrap_or(&Json::Null), &Json::Int(*y))
        });
        if !at {
            continue;
        }
        let v = t.get(key).cloned().unwrap_or(Json::Null);
        if key == "text" {
            let label = label.unwrap_or("");
            let keep = match &v {
                Json::Str(s) => {
                    !(unicode::strip(s).is_empty()
                        || s == label
                        || (s.ends_with("...") && label.starts_with(labels_rstrip(&s[..s.len() - 3]))))
                }
                _ => false,
            };
            if !keep {
                return Json::Null;
            }
        }
        return v;
    }
    Json::Null
}

fn labels_rstrip(s: &str) -> &str {
    s.trim_end_matches(unicode::space)
}

/// _route(buttons, turns, columns, rows)
pub fn route(buttons: &mut [Json], turns: bool, columns: i64, rows: i64) -> Result<()> {
    let id_of = |b: &Json| b.get("id").and_then(|i| i.as_str()).unwrap_or("").to_string();
    let index = |buttons: &[Json], id: &str| -> Result<usize> {
        buttons.iter().rposition(|b| id_of(b) == id).map_or_else(|| raise("KeyError", py::repr_str(id)), Ok)
    };
    let acts: Vec<usize> = (0..buttons.len()).filter(|&i| id_of(&buttons[i]).starts_with("act")).collect();
    let cols: Vec<Vec<usize>> = (0..columns)
        .map(|c| {
            let lo = ((c * rows) as usize).min(acts.len());
            let hi = (((c + 1) * rows) as usize).min(acts.len());
            acts[lo..hi].to_vec()
        })
        .collect();
    let (foot, under): (Vec<usize>, Vec<(usize, Vec<&str>)>) = if !turns {
        (vec![index(buttons, "playall")?; columns as usize], vec![(0, vec!["playall"])])
    } else if columns == 1 {
        (vec![index(buttons, "playall")?], vec![(0, vec!["playall", "prev", "next"])])
    } else if columns == 2 {
        (
            vec![index(buttons, "playall")?, index(buttons, "next")?],
            vec![(0, vec!["playall"]), (1, vec!["prev", "next"])],
        )
    } else {
        (
            vec![index(buttons, "playall")?, index(buttons, "prev")?, index(buttons, "next")?],
            vec![(0, vec!["playall"]), (1, vec!["prev"]), (2, vec!["next"])],
        )
    };
    for (c, col) in cols.iter().enumerate() {
        for (r, &b) in col.iter().enumerate() {
            let up = if r > 0 { col[r - 1] } else { foot[c] };
            let down = if r + 1 < col.len() { col[r + 1] } else { foot[c] };
            let mut nav = vec![
                ("up".to_string(), Json::Str(id_of(&buttons[up]))),
                ("down".to_string(), Json::Str(id_of(&buttons[down]))),
            ];
            if c > 0 && !cols[c - 1].is_empty() {
                let l = &cols[c - 1];
                nav.push(("left".into(), Json::Str(id_of(&buttons[l[r.min(l.len() - 1)]]))));
            }
            if (c as i64) + 1 < columns && !cols[c + 1].is_empty() {
                let l = &cols[c + 1];
                nav.push(("right".into(), Json::Str(id_of(&buttons[l[r.min(l.len() - 1)]]))));
            }
            json::set(obj_mut(&mut buttons[b]), "nav", Json::Obj(nav));
        }
    }
    for (c, names) in under {
        if !cols[c].is_empty() {
            let nav = Json::Obj(vec![
                ("up".into(), Json::Str(id_of(&buttons[*cols[c].last().unwrap()]))),
                ("down".into(), Json::Str(id_of(&buttons[cols[c][0]]))),
            ]);
            for f in names {
                let i = index(buttons, f)?;
                json::set(obj_mut(&mut buttons[i]), "nav", nav.clone());
            }
        }
    }
    Ok(())
}

/// re.sub(r"-[1-9][0-9]?$", "", mid)
fn page_base(mid: &str) -> String {
    let (body, nl) = match mid.strip_suffix('\n') {
        Some(b) => (b, "\n"),
        None => (mid, ""),
    };
    let cut = |s: &str| -> Option<usize> {
        let b = s.as_bytes();
        let n = b.len();
        if n >= 3 && b[n - 3] == b'-' && (b'1'..=b'9').contains(&b[n - 2]) && b[n - 1].is_ascii_digit() {
            return Some(n - 3);
        }
        if n >= 2 && b[n - 2] == b'-' && (b'1'..=b'9').contains(&b[n - 1]) {
            return Some(n - 2);
        }
        None
    };
    // ($ matches at the very end, and before a newline that ends the text)
    if let Some(k) = cut(mid) {
        return mid[..k].to_string();
    }
    if !nl.is_empty() {
        if let Some(k) = cut(body) {
            return format!("{}{nl}", &body[..k]);
        }
    }
    mid.to_string()
}

/// menu_id_for(data, title_id, pages)
pub fn menu_id_for(data: &Json, title_id: &Json, pages: i64) -> Result<String> {
    let menus = list(data.get("menus").filter(|m| m.truthy()));
    let mut ids = vec![];
    for m in &menus {
        ids.push(sget(m, "id")?);
    }
    for m in &menus {
        let mid = sget(m, "id")?;
        let base = page_base(&mid);
        if names_of(m, title_id)? {
            let first = menus.iter().find(|x| x.get("id").and_then(|i| i.as_str()) == Some(base.as_str()));
            let ok = match first {
                Some(f) => names_of(f, title_id)? && is_page(&mid, &base, MAX_PAGES),
                None => false,
            };
            return Ok(if ok { base } else { mid });
        }
    }
    let room = 40 - format!("-{}", pages.max(9)).chars().count() as i64;
    for n in 1..100 {
        let suffix = if n > 2 { format!("_{}", n - 1) } else { String::new() };
        let cand = if n == 1 {
            "program".to_string()
        } else {
            head(&format!("program_{}", title_id.to_str()), room - suffix.chars().count() as i64) + &suffix
        };
        if !ids.iter().any(|i| is_page(i, &cand, pages)) {
            return Ok(cand);
        }
    }
    err("no free id for the menu of names")
}

fn secs(c: &Json) -> Json {
    let t = c.get("time").cloned().unwrap_or(Json::Null);
    match crate::project::parse_time(&t) {
        Ok(x) => Json::Float(py::round_to(x, 3)),
        Err(e) if e.kind == "TypeError" || e.kind == "ValueError" => t,
        Err(_) => t,
    }
}

fn chapter_dicts(t: &Json) -> Vec<Json> {
    list(t.get("chapters").filter(|c| c.truthy()))
        .into_iter()
        .map(|c| match c {
            Json::Obj(_) => c,
            other => Json::Obj(vec![("time".into(), other)]),
        })
        .collect()
}

/// `chapter:<title_id>:\d+` anywhere in `text`
fn has_chapter_link(text: &str, title_id: &str) -> bool {
    let lit = format!("chapter:{title_id}:");
    let mut from = 0;
    while let Some(i) = text[from..].find(&lit) {
        let at = from + i + lit.len();
        if text[at..].chars().next().is_some_and(|c| unicode::decimal(c).is_some()) {
            return true;
        }
        from += i + 1;
        while !text.is_char_boundary(from) {
            from += 1;
        }
    }
    false
}

/// `<title_id>:\d+(-\d+)?` the whole of `s`
fn is_chapter_item(s: &str, title_id: &str) -> bool {
    let Some(rest) = s.strip_prefix(title_id).and_then(|r| r.strip_prefix(':')) else { return false };
    let c = chars(rest);
    let Some(a) = digits_at(&c, 0) else { return false };
    if a == c.len() {
        return true;
    }
    c[a] == '-' && digits_at(&c, a + 1) == Some(c.len())
}

/// effects(before, after, title_id, menu_id)
pub fn effects(before: &Json, after: &Json, title_id: &Json, menu_id: &Json) -> Result<Vec<Json>> {
    let mut out = vec![];
    let find = |d: &Json| -> Json {
        list(d.get("titles").filter(|t| t.truthy()))
            .into_iter()
            .find(|t| t.get("id").is_some_and(|i| json::py_eq(i, title_id)))
            .unwrap_or(Json::Obj(vec![]))
    };
    let (t0, t1) = (find(before), find(after));
    let mut was = chapter_dicts(&t0);
    let now = chapter_dicts(&t1);
    let key = |cs: &[Json]| -> Vec<(Json, Json)> {
        cs.iter().map(|c| (secs(c), c.get("name").cloned().unwrap_or(Json::Null))).collect()
    };
    let (kw, kn) = (key(&was), key(&now));
    let changed = kw.len() != kn.len() || kw.iter().zip(&kn).any(|(a, b)| !(json::py_eq(&a.0, &b.0) && json::py_eq(&a.1, &b.1)));
    if was.len() == 1 && json::py_eq(&secs(&was[0]), &Json::Int(0)) && !was[0].get("name").is_some_and(|n| n.truthy()) {
        was = vec![];
    }
    let tr = title_id.repr();
    let mr = menu_id.repr();
    if !was.is_empty() && changed {
        let named = was.iter().filter(|c| c.get("name").is_some_and(|n| n.truthy())).count();
        out.push(Json::Obj(vec![
            ("code".into(), Json::str("chapters_replaced")),
            ("count".into(), Json::Int(was.len() as i64)),
            ("named".into(), Json::Int(named as i64)),
            (
                "message".into(),
                Json::Str(format!(
                    "the {} chapter(s) title {tr} has now{} are replaced by these; chapters set by hand go \
                     (a poster frame stays with the chapter it falls in)",
                    was.len(),
                    if named > 0 { format!(" ({named} with a name)") } else { String::new() }
                )),
            ),
        ]));
    }
    let mut own = vec![];
    for m in list(before.get("menus").filter(|m| m.truthy())) {
        if !names_of(&m, title_id)? {
            own.push(m);
        }
    }
    let first = match own.first() {
        Some(m) => match m.get("id") {
            Some(i) => i.clone(),
            None => return raise("KeyError", "'id'"),
        },
        None => Json::Null,
    };
    let disc_of = |d: &Json| d.get("disc").filter(|x| x.truthy()).cloned().unwrap_or(Json::Obj(vec![]));
    let target = Json::Str(format!("menu:{}", menu_id.to_str()));
    let fr = first.repr();
    if first.truthy()
        && !disc_of(before).get("first_play").is_some_and(|x| x.truthy())
        && disc_of(after).get("first_play").is_some_and(|x| json::py_eq(x, &target))
    {
        out.push(Json::Obj(vec![
            ("code".into(), Json::str("first_play")),
            ("menu".into(), menu_id.clone()),
            ("was".into(), first.clone()),
            (
                "message".into(),
                Json::Str(format!("the disc will start on menu {mr}, not on {fr}; to keep it, set the disc's first play")),
            ),
        ]));
    }
    if first.truthy() && !t0.get("end_action").is_some_and(|x| x.truthy()) && t1.get("end_action").is_some_and(|x| json::py_eq(x, &target)) {
        out.push(Json::Obj(vec![
            ("code".into(), Json::str("end_action")),
            ("menu".into(), menu_id.clone()),
            ("was".into(), first.clone()),
            ("message".into(), Json::Str(format!("when title {tr} ends, menu {mr} shows, not {fr}"))),
        ]));
    }
    if !was.is_empty() && changed {
        let tid = match title_id {
            Json::Str(s) => s.clone(),
            other => return raise("TypeError", format!("expected str, got {}", other.class())),
        };
        let mut where_: Vec<Json> = vec![];
        for m in &own {
            for b in list(m.get("buttons").filter(|b| b.truthy())) {
                if has_chapter_link(&json::dumps_with(&b, true, false), &tid) {
                    let mid = match m.get("id") {
                        Some(i) => i.clone(),
                        None => return raise("KeyError", "'id'"),
                    };
                    where_.push(Json::Obj(vec![("menu".into(), mid), ("button".into(), b.get("id").cloned().unwrap_or(Json::Null))]));
                }
            }
        }
        for pl in list(before.get("playlists").filter(|p| p.truthy())) {
            if list(pl.get("items").filter(|i| i.truthy())).iter().any(|x| is_chapter_item(&x.to_str(), &tid)) {
                where_.push(Json::Obj(vec![("playlist".into(), pl.get("id").cloned().unwrap_or(Json::Null))]));
            }
        }
        if !where_.is_empty() {
            let said: Vec<String> = where_
                .iter()
                .map(|w| match w.get("menu") {
                    Some(m) => format!("menu {} button {}", m.repr(), w.get("button").unwrap().repr()),
                    None => format!("playlist {}", w.get("playlist").unwrap().repr()),
                })
                .collect();
            out.push(Json::Obj(vec![
                ("code".into(), Json::str("chapter_links")),
                ("where".into(), Json::Arr(where_)),
                (
                    "message".into(),
                    Json::Str(format!(
                        "these play a chapter of title {tr} by its number, and the chapter at that number is now another act: {}",
                        said.join(", ")
                    )),
                ),
            ]));
        }
    }
    let ours_before = {
        let mut v = vec![];
        for m in list(before.get("menus").filter(|m| m.truthy())) {
            if names_of(&m, title_id)? {
                match m.get("id") {
                    Some(i) => v.push(i.clone()),
                    None => return raise("KeyError", "'id'"),
                }
            }
        }
        v
    };
    if matches!(menu_id, Json::Null) {
        if !ours_before.is_empty() && changed {
            out.push(Json::Obj(vec![
                ("code".into(), Json::str("names_menu_kept")),
                ("pages".into(), Json::Arr(ours_before.clone())),
                (
                    "message".into(),
                    Json::Str(format!(
                        "the menu of names {} is left as it is; its buttons play the chapters by number, now the new acts",
                        ours_before.iter().map(|k| k.repr()).collect::<Vec<_>>().join(", ")
                    )),
                ),
            ]));
        }
        return Ok(out);
    }
    let after_ids: Vec<Json> = {
        let mut v = vec![];
        for m in list(after.get("menus").filter(|m| m.truthy())) {
            match m.get("id") {
                Some(i) => v.push(i.clone()),
                None => return raise("KeyError", "'id'"),
            }
        }
        v
    };
    let mut gone: Vec<Json> = vec![];
    for i in ours_before {
        if !after_ids.iter().any(|a| json::py_eq(a, &i)) && !gone.iter().any(|g| json::py_eq(g, &i)) {
            gone.push(i);
        }
    }
    gone.sort_by(|a, b| py::json_cmp(a, b).unwrap_or(std::cmp::Ordering::Equal));
    if !gone.is_empty() {
        out.push(Json::Obj(vec![
            ("code".into(), Json::str("pages_removed")),
            ("pages".into(), Json::Arr(gone.clone())),
            ("menu".into(), menu_id.clone()),
            (
                "message".into(),
                Json::Str(format!(
                    "page(s) {} of the earlier list go; links to them go to {mr}",
                    gone.iter().map(|k| k.repr()).collect::<Vec<_>>().join(", ")
                )),
            ),
        ]));
    }
    Ok(out)
}

fn lt(a: &Json, b: &Json) -> bool {
    py::json_cmp(a, b) == Some(std::cmp::Ordering::Less)
}

/// _set_chapters(title, result)
pub fn set_chapters(title: &mut Json, result: &Json) -> Result<()> {
    let mut posters: Vec<(f64, Json)> = vec![];
    for c in list(title.get("chapters").filter(|c| c.truthy())) {
        if let Json::Obj(_) = c {
            if let Some(p) = c.get("poster").filter(|p| !matches!(p, Json::Null)) {
                match crate::project::parse_time(p) {
                    Ok(at) => posters.push((at, p.clone())),
                    Err(e) if e.kind == "TypeError" || e.kind == "ValueError" => {}
                    Err(e) => return Err(e),
                }
            }
        }
    }
    let need = |k: &str| -> Result<Vec<Json>> {
        match result.get(k) {
            Some(Json::Arr(a)) => Ok(a.clone()),
            Some(Json::Str(s)) => Ok(s.chars().map(|c| Json::Str(c.to_string())).collect()),
            Some(other) => raise("TypeError", format!("'{}' object is not iterable", other.class())),
            None => raise("KeyError", py::repr_str(k)),
        }
    };
    let (mut st, mut nm) = (need("chapters")?, need("names")?);
    if result.get("head").is_some_and(|h| h.truthy()) {
        st.insert(0, Json::Float(0.0));
        nm.insert(0, Json::Null);
    }
    let mut chapters = vec![];
    for (k, (t, n)) in st.iter().zip(&nm).enumerate() {
        let mut c = vec![("time".to_string(), t.clone())];
        if !matches!(n, Json::Null) {
            c.push(("name".into(), n.clone()));
        }
        let end = st.get(k + 1).cloned().unwrap_or(Json::Float(f64::INFINITY));
        let kept = posters.iter().find(|(at, _)| {
            let a = Json::Float(*at);
            !lt(&a, t) && lt(&a, &end)
        });
        if let Some((_, raw)) = kept {
            c.push(("poster".into(), raw.clone()));
        }
        chapters.push(Json::Obj(c));
    }
    json::set(obj_mut(title), "chapters", Json::Arr(chapters));
    Ok(())
}

/// relink(v): a link to a page gone (whole, or inside a text) to `to`
fn relink(v: &mut Json, gone: &[String], to: &str) {
    match v {
        Json::Str(s) => {
            let c = chars(s);
            // whole: menu:(alt)(:[A-Za-z0-9_-]+)?
            let tail_ok = |rest: &[char]| -> bool {
                rest.is_empty()
                    || (rest[0] == ':' && rest.len() > 1 && rest[1..].iter().all(|x| x.is_ascii_alphanumeric() || *x == '_' || *x == '-'))
            };
            let id_char = |x: char| x.is_ascii_alphanumeric() || x == '_' || x == '-';
            if starts(&c, 0, "menu:") {
                for g in gone {
                    let gc = chars(g);
                    if c.len() >= 5 + gc.len() && c[5..5 + gc.len()] == gc[..] && tail_ok(&c[5 + gc.len()..]) {
                        *s = to.to_string();
                        return;
                    }
                }
            }
            let mut out = String::new();
            let mut p = 0;
            let mut any = false;
            while p < c.len() {
                let mut hit = None;
                if starts(&c, p, "menu:") {
                    for g in gone {
                        let gc = chars(g);
                        let e = p + 5 + gc.len();
                        if e <= c.len() && c[p + 5..e] == gc[..] && (e == c.len() || !id_char(c[e])) {
                            let mut end = e;
                            if e < c.len() && c[e] == ':' {
                                let mut q = e + 1;
                                while q < c.len() && id_char(c[q]) {
                                    q += 1;
                                }
                                if q > e + 1 {
                                    end = q;
                                }
                            }
                            hit = Some(end);
                            break;
                        }
                    }
                }
                match hit {
                    Some(end) => {
                        out.push_str(to);
                        p = end;
                        any = true;
                    }
                    None => {
                        out.push(c[p]);
                        p += 1;
                    }
                }
            }
            if any {
                *s = out;
            }
        }
        Json::Arr(a) => {
            for x in a.iter_mut() {
                relink(x, gone, to);
            }
        }
        Json::Obj(o) => {
            for (_, x) in o.iter_mut() {
                relink(x, gone, to);
            }
        }
        _ => {}
    }
}

/// apply(data, title_id, result, menu_id, heading, options, names_menu)
#[allow(clippy::too_many_arguments)]
pub fn apply(
    fonts: &mut dyn Fonts,
    data: &mut Json,
    title_id: &Json,
    result: &mut Json,
    menu_id: &Json,
    heading: &Json,
    options: &Json,
    names_menu: bool,
    comp: bool,
) -> Result<()> {
    let mut options = menu_options(options)?;
    let names_list = match result.get("names") {
        Some(Json::Arr(a)) => a.clone(),
        Some(other) => return raise("TypeError", format!("'{}' object is not iterable", other.class())),
        None => return raise("KeyError", "'names'"),
    };
    let head = result.get("head").is_some_and(|h| h.truthy());
    check_count(names_list.len() + head as usize)?;
    let titles = list(data.get("titles"));
    let Some(ti) = titles.iter().position(|t| t.get("id").is_some_and(|i| json::py_eq(i, title_id))) else {
        return err(format!("no title {} in the project", title_id.repr()));
    };
    fn title_at(data: &mut Json, ti: usize) -> &mut Json {
        match obj_mut(data).iter_mut().find(|(k, _)| k == "titles").map(|(_, v)| v) {
            Some(Json::Arr(a)) => &mut a[ti],
            _ => unreachable!(),
        }
    }
    if !names_menu {
        set_chapters(title_at(data, ti), result)?;
        json::set(obj_mut(result), "menu_id", Json::Null);
        return Ok(());
    }
    let per_page = options.iter().find(|(k, _)| k == "per_page").map_or(PER_PAGE, |(_, v)| v.f() as i64);
    let pages = ceil_div(names_list.len() as i64, per_page).max(1);
    let menu_id = if menu_id.truthy() { menu_id.to_str() } else { menu_id_for(data, title_id, pages)? };
    if data.get("menus").is_none() {
        json::set(obj_mut(data), "menus", Json::Arr(vec![]));
    }
    let old = list(data.get("menus"));
    let mut ours = vec![];
    for x in &old {
        ours.push(names_of(x, title_id)?);
    }
    for (x, o) in old.iter().zip(&ours) {
        if is_page(&sget(x, "id")?, &menu_id, pages) && !o {
            let id = x.get("id").cloned().unwrap_or(Json::Null);
            return err_hint(
                format!("menu {} is the project's own, not a list of names of {}", id.repr(), title_id.repr()),
                "Choose another menu id.",
            );
        }
    }
    if data.get("disc").is_none() {
        json::set(obj_mut(data), "disc", Json::Obj(vec![]));
    }
    let disc = data.get("disc").cloned().unwrap();
    let height = standard_height(&disc)?;
    let our_pages: Vec<Json> = old.iter().zip(&ours).filter(|(_, o)| **o).map(|(x, _)| x.clone()).collect();
    let k = height as f64 / 480.0;
    let opt = |options: &Vec<(String, Json)>, k: &str| options.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone());
    let heading = if heading.truthy() {
        heading.clone()
    } else if let Some(h) = opt(&options, "heading").filter(|h| h.truthy()) {
        h
    } else {
        let kept = heading_kept(&our_pages, Some(&heading_of(&disc)?), k, "text");
        if kept.truthy() {
            kept
        } else {
            Json::Str(heading_of(&disc)?)
        }
    };
    if opt(&options, "heading_size").is_none() {
        let size = heading_kept(&our_pages, None, k, "size");
        if let Json::Int(s) = size {
            if (2..=48).contains(&s) && s != 36 {
                json::set(&mut options, "heading_size", Json::Int(s));
            }
        }
    }
    let names: Vec<String> = names_list.iter().map(|n| n.to_str()).collect();
    let font = label_font(fonts, &names, &heading.to_str(), disc.get("font").unwrap_or(&Json::Null))?;
    set_chapters(title_at(data, ti), result)?;
    let aspect = disc.get("aspect").cloned().unwrap_or(Json::str("16:9")).to_str();
    let theme = disc.get("theme").cloned().unwrap_or(Json::Null);
    let mut made = menu(
        &menu_id,
        title_id,
        &names,
        &heading,
        height,
        &aspect,
        font.as_ref(),
        &Json::Obj(options.clone()),
        &theme,
        if head { 2 } else { 1 },
        comp,
    )?;
    for m in made.iter_mut() {
        let mid = m.get("id").cloned().unwrap_or(Json::Null);
        if let Some(b) = our_pages.iter().rev().find(|x| x.get("id").is_some_and(|i| json::py_eq(i, &mid))) {
            pop(m, "theme_colors");
            added(b, m)?;
            for key in THEMED {
                if let Some(v) = opt(&options, key) {
                    json::set(obj_mut(m), key, v);
                }
            }
            let asked: Vec<String> = THEMED.iter().filter(|k| opt(&options, k).is_some()).map(|k| k.to_string()).collect();
            retheme(m, &theme, &Json::Null, &asked);
        }
    }
    let at = ours.iter().position(|o| *o).unwrap_or(old.len());
    let made_ids: Vec<Json> = made.iter().map(|m| m.get("id").cloned().unwrap_or(Json::Null)).collect();
    let mut gone: Vec<String> = vec![];
    for x in &our_pages {
        let id = x.get("id").cloned().unwrap_or(Json::Null);
        if !made_ids.iter().any(|m| json::py_eq(m, &id)) {
            let s = id.to_str();
            if !gone.contains(&s) {
                gone.push(s);
            }
        }
    }
    let keep: Vec<Json> = old.iter().zip(&ours).filter(|(_, o)| !**o).map(|(x, _)| x.clone()).collect();
    let at = at.min(keep.len());
    let mut menus = keep[..at].to_vec();
    menus.extend(made);
    menus.extend(keep[at..].iter().cloned());
    json::set(obj_mut(data), "menus", Json::Arr(menus));
    let link = format!("menu:{menu_id}");
    if !gone.is_empty() {
        gone.sort_by_key(|g| std::cmp::Reverse(g.chars().count()));
        relink(data, &gone, &link);
    }
    let t = title_at(data, ti);
    if t.get("end_action").is_none() {
        json::set(obj_mut(t), "end_action", Json::Str(link.clone()));
    }
    if let Some(d) = obj_mut(data).iter_mut().find(|(k, _)| k == "disc").map(|(_, v)| v) {
        if d.get("first_play").is_none() {
            json::set(obj_mut(d), "first_play", Json::Str(link));
        }
    }
    json::set(obj_mut(result), "menu_id", Json::Str(menu_id));
    Ok(())
}

/// The names of a title's chapters as a menu of names lists them, and whether its
/// first chapter is the part before the first act (§455)
pub fn chapter_names(title: &Json) -> (Vec<Json>, bool) {
    let mut names: Vec<String> = list(title.get("chapters"))
        .iter()
        .map(|c| match c.get("name") {
            Some(n) if n.truthy() => squash(&n.to_str()),
            _ => String::new(),
        })
        .collect();
    let head = names.len() > 1 && names[0].is_empty() && names.iter().any(|n| !n.is_empty());
    for (k, n) in names.iter_mut().enumerate() {
        if n.is_empty() {
            *n = format!("Chapter {}", k + 1);
        }
    }
    (names.into_iter().skip(head as usize).map(Json::Str).collect(), head)
}

/// The title's menu of names made again from its chapters as they are now (§455)
pub fn remake(fonts: &mut dyn Fonts, data: &mut Json, title_id: &Json, options: &Json, comp: bool) -> Result<Json> {
    let titles = list(data.get("titles"));
    let Some(ti) = titles.iter().position(|t| t.get("id").is_some_and(|i| json::py_eq(i, title_id))) else {
        return err(format!("no title {} in the project", title_id.repr()));
    };
    let mut any = false;
    for m in list(data.get("menus")) {
        any = any || names_of(&m, title_id)?;
    }
    if !any {
        return err(format!("title {} has no menu of names", title_id.repr()));
    }
    let (names, head) = chapter_names(&titles[ti]);
    if names.is_empty() {
        return err(format!("title {} has no chapters", title_id.repr()));
    }
    let chapters = titles[ti].get("chapters").cloned().unwrap_or(Json::Null);
    let mut result = Json::Obj(vec![
        ("chapters".into(), Json::Arr(vec![Json::Float(0.0); names.len()])),
        ("names".into(), Json::Arr(names)),
        ("head".into(), Json::Bool(head)),
    ]);
    apply(fonts, data, title_id, &mut result, &Json::Null, &Json::Null, options, true, comp)?;
    if let Some(Json::Arr(a)) = obj_mut(data).iter_mut().find(|(k, _)| k == "titles").map(|(_, v)| v) {
        json::set(obj_mut(&mut a[ti]), "chapters", chapters);
    }
    Ok(result.get("menu_id").cloned().unwrap_or(Json::Null))
}
