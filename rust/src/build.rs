//! oncemore.project.build_project: the project's JSON, checked against the
//! schema, made into the model (model.rs) with every default filled in,
//! every path resolved, the menus' pages and the generated chapter menus
//! made, and every problem found said, in Python's words and order.
//!
//! What the build asks of the computer goes through `Host`: whether a file
//! or a folder is there, what "~" is, the menu font the labels are measured
//! with, and where a slideshow is rendered in the cache. The parity driver
//! gives both implementations the same answers (DECISIONS §398).

use std::collections::HashSet;

use crate::errors::{issue, raise, value_error, PyErr, Result};
use crate::json::{self, py_eq, Json};
use crate::labels::{Font, Measure};
use crate::look::Look;
use crate::titleoverlay::{TitleOverlay, What};
use crate::model::*;
use crate::navscript::{self, Stmt};
use crate::project::{
    angle_limit, audio_track_limit, chapter_grid, chapter_limit, format_time, heading_y, nav_row, one_line, page_id,
    parse_bitrate, parse_time, picture_label, safe_margin, thumb_time, title_limit, GridArgs,
    BD_AUDIO_TRACKS, BD_CHAPTERS, BD_TITLES,
};
use crate::py::{self, json_cmp, json_lt, Num};
use crate::{author, pyfmt, schemalite, subtitles, unicode, uops};

/// What a build asks of the computer.
pub trait Host {
    /// os.path.isfile
    fn is_file(&self, path: &str) -> bool;
    /// os.path.exists
    fn exists(&self, path: &str) -> bool;
    /// the font at `path` as labels are measured with it (None: not read), `text` what it draws
    fn font_at(&self, path: &str, text: &[String]) -> Option<Font> {
        crate::clirun::measured(path, text)
    }
    /// what "~" stands for
    fn home(&self) -> String;
    /// the menu font the generated labels are measured with (None: no font read)
    fn font(&self) -> Option<&Font>;
    /// slideshow.output_path(base_dir, show, disc): the rendered slideshow's file
    fn slideshow_path(&self, base: &str, show: &Slideshow, disc: &Disc) -> String;
    /// whether sum() of floats is compensated (Python 3.12 and later)
    fn compensated_sum(&self) -> bool {
        true
    }
    /// open(path, "rb").read(): None when the file is not there
    fn read(&self, path: &str) -> Option<Vec<u8>> {
        std::fs::read(path).ok()
    }
    /// os.path.isdir
    fn is_dir(&self, path: &str) -> bool {
        std::fs::metadata(path).is_ok_and(|m| m.is_dir())
    }
    /// os.stat(path).st_dev (None: OSError)
    fn device(&self, path: &str) -> Option<u64> {
        use std::os::unix::fs::MetadataExt;
        std::fs::metadata(path).ok().map(|m| m.dev())
    }
    /// shutil.disk_usage(path).free (None: OSError)
    fn free_space(&self, path: &str) -> Option<i64> {
        crate::space::free(path)
    }
    /// os.stat(path): (st_size, st_mtime_ns)
    fn stat(&self, path: &str) -> Option<(u64, i64)> {
        use std::os::unix::fs::MetadataExt;
        let m = std::fs::metadata(path).ok()?;
        Some((m.len(), m.mtime() * 1_000_000_000 + m.mtime_nsec()))
    }
}

/// The computer itself: its files, $HOME, no font and no slideshow cache.
pub struct Disk;

impl Host for Disk {
    fn is_file(&self, path: &str) -> bool {
        std::fs::metadata(path).is_ok_and(|m| m.is_file())
    }
    fn exists(&self, path: &str) -> bool {
        std::fs::metadata(path).is_ok()
    }
    fn home(&self) -> String {
        std::env::var("HOME").unwrap_or_else(|_| "/".into())
    }
    fn font(&self) -> Option<&Font> {
        None
    }
    fn slideshow_path(&self, base: &str, _show: &Slideshow, _disc: &Disc) -> String {
        base.to_string()
    }
}

/// The outcome of build_project: the project, or ProjectError's message,
/// code and issues.
pub enum Built {
    Project(Box<Project>),
    Invalid {
        message: String,
        code: String,
        issues: Vec<Json>,
    },
}

// -- paths, as posixpath makes them ------------------------------------------------

pub fn normpath(path: &str) -> String {
    if path.is_empty() {
        return ".".into();
    }
    let initial = if path.starts_with("//") && !path.starts_with("///") {
        2
    } else if path.starts_with('/') {
        1
    } else {
        0
    };
    let mut parts: Vec<&str> = Vec::new();
    for comp in path.split('/') {
        if comp.is_empty() || comp == "." {
            continue;
        }
        if comp != ".." || (initial == 0 && parts.is_empty()) || parts.last() == Some(&"..") {
            parts.push(comp);
        } else if !parts.is_empty() {
            parts.pop();
        }
    }
    let out = format!("{}{}", "/".repeat(initial), parts.join("/"));
    if out.is_empty() {
        ".".into()
    } else {
        out
    }
}

pub fn join(a: &str, b: &str) -> String {
    if b.starts_with('/') || a.is_empty() {
        b.to_string()
    } else if a.ends_with('/') {
        format!("{a}{b}")
    } else {
        format!("{a}/{b}")
    }
}

pub fn dirname(p: &str) -> String {
    let i = p.rfind('/').map(|i| i + 1).unwrap_or(0);
    let head = &p[..i];
    if !head.is_empty() && head.chars().any(|c| c != '/') {
        head.trim_end_matches('/').to_string()
    } else {
        head.to_string()
    }
}

fn basename(p: &str) -> &str {
    match p.rfind('/') {
        Some(i) => &p[i + 1..],
        None => p,
    }
}

/// os.path.splitext(p)[1]
fn extension(p: &str) -> String {
    let c: Vec<char> = p.chars().collect();
    let sep = c.iter().rposition(|&x| x == '/').map(|i| i as i64).unwrap_or(-1);
    let dot = c.iter().rposition(|&x| x == '.').map(|i| i as i64).unwrap_or(-1);
    if dot > sep {
        let mut k = (sep + 1) as usize;
        while (k as i64) < dot {
            if c[k] != '.' {
                return c[dot as usize..].iter().collect();
            }
            k += 1;
        }
    }
    String::new()
}

const IMAGE_EXTS: [&str; 9] = [
    ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".tga",
];

/// project.is_image
pub fn is_image(path: &str) -> bool {
    let e = extension(path).to_lowercase();
    IMAGE_EXTS.contains(&e.as_str())
}

// -- labels and names -----------------------------------------------------------

const LETTERS: [(char, &str); 11] = [
    ('Æ', "AE"),
    ('æ', "ae"),
    ('Ø', "O"),
    ('ø', "o"),
    ('Œ', "OE"),
    ('œ', "oe"),
    ('Ł', "L"),
    ('ł', "l"),
    ('Đ', "D"),
    ('đ', "d"),
    ('ı', "i"),
];

/// project._plain: accented letters as their plain letters.
fn plain(text: &str) -> String {
    let mut nfkd = String::new();
    for c in text.chars() {
        unicode::push_plain(c, &mut nfkd);
    }
    let mut out = String::new();
    for c in nfkd.chars() {
        match LETTERS.iter().find(|(k, _)| *k == c) {
            Some((_, v)) => out.push_str(v),
            None => out.push(c),
        }
    }
    out
}

/// project.normalize_label: the ISO 9660 volume label.
pub fn normalize_label(label: &str) -> String {
    let mut s = String::new();
    for c in plain(label).chars().flat_map(|c| c.to_uppercase()) {
        let ok = c.is_ascii_uppercase() || c.is_ascii_digit() || c == '_';
        let c = if ok { c } else { '_' };
        if c == '_' && s.ends_with('_') {
            continue;
        }
        s.push(c);
    }
    let s = s.trim_matches('_');
    let s = if s.is_empty() { "DVD_VIDEO" } else { s };
    s.chars().take(32).collect()
}

fn printable(s: &str) -> bool {
    s.chars().all(unicode::printable)
}

/// project.disc_name: the name a computer shows, or None.
pub fn disc_name(label: &str) -> Option<String> {
    let mut name: String = label
        .chars()
        .filter(|&c| c as u32 <= 0xFFFF)
        .map(|c| if unicode::zs(c) { ' ' } else { c })
        .collect();
    if name.chars().count() < label.chars().count() {
        let cut: String = name
            .chars()
            .filter(|&c| c != '\u{200d}' && c != '\u{fe0f}')
            .collect();
        let mut out = String::new();
        for c in cut.chars() {
            if c == ' ' && out.ends_with(' ') {
                continue;
            }
            out.push(c);
        }
        // (re.sub(" {2,}", " ") makes a run of spaces one)
        name = out;
    }
    let name = unicode::strip(&name).to_string();
    let n = name.chars().count();
    if (1..=32).contains(&n) && printable(&name) && name != normalize_label(&name) {
        Some(name)
    } else {
        None
    }
}

/// project._chapter_label: label_format with the chapter number.
pub fn chapter_label(fmt: &str, n: i64) -> Result<String> {
    match pyfmt::fill_label(fmt, &[("n", n)]) {
        Ok(s) => Ok(s),
        Err(e) if ["KeyError", "IndexError", "ValueError"].contains(&e.kind.as_str()) => {
            Ok(fmt.replace("{n}", &n.to_string()))
        }
        Err(e) => Err(e),
    }
}

/// project._page_format_ok
pub fn page_format_ok(fmt: &str) -> Result<bool> {
    let caught = |e: &PyErr| ["ValueError", "KeyError", "IndexError", "TypeError"].contains(&e.kind.as_str());
    match pyfmt::parse(fmt) {
        Ok(pieces) => {
            if pieces
                .iter()
                .filter_map(|p| p.field.as_ref())
                .any(|(name, _, _)| name != "p" && name != "pages")
            {
                return Ok(false);
            }
        }
        Err(e) if caught(&e) => return Ok(false),
        Err(e) => return Err(e),
    }
    match pyfmt::format(fmt, &[("p", 1), ("pages", 2)]) {
        Ok(_) => Ok(true),
        Err(e) if caught(&e) => Ok(false),
        Err(e) => Err(e),
    }
}

// -- small helpers on the project's JSON ------------------------------------------

/// v.get(k, default)
fn get_or(v: &Json, k: &str, d: Json) -> Json {
    v.get(k).cloned().unwrap_or(d)
}

/// v.get(k) (None when missing)
fn getn(v: &Json, k: &str) -> Json {
    get_or(v, k, Json::Null)
}

fn has(v: &Json, k: &str) -> bool {
    v.get(k).is_some()
}

fn truthy(v: &Json, k: &str) -> bool {
    v.get(k).is_some_and(Json::truthy)
}

fn items(v: &Json) -> Vec<(String, Json)> {
    match v {
        Json::Obj(o) => o.clone(),
        _ => vec![],
    }
}

fn arr_of(v: Option<&Json>) -> Vec<Json> {
    match v {
        Some(Json::Arr(a)) => a.clone(),
        _ => vec![],
    }
}

fn opt_str(v: &Json) -> Option<String> {
    v.as_str().map(|s| s.to_string())
}

fn str_of(v: &Json) -> String {
    v.as_str().map(|s| s.to_string()).unwrap_or_else(|| v.to_str())
}

fn repr(s: &str) -> String {
    py::repr_str(s)
}

/// float(v)
fn float(v: &Json) -> Result<f64> {
    match v {
        Json::Str(s) => {
            let t = unicode::strip(s);
            match t.parse::<f64>() {
                Ok(x) if !t.is_empty() => Ok(x),
                _ => value_error(format!("could not convert string to float: {}", repr(s))),
            }
        }
        Json::Null | Json::Arr(_) | Json::Obj(_) => raise(
            "TypeError",
            format!(
                "float() argument must be a string or a real number, not '{}'",
                v.class()
            ),
        ),
        other => py::to_float(other),
    }
}

/// int(v)
fn int(v: &Json) -> Result<Json> {
    match v {
        Json::Int(_) | Json::Big(_) => Ok(v.clone()),
        Json::Bool(b) => Ok(Json::Int(*b as i64)),
        Json::Float(x) => py::float_to_int(*x),
        Json::Str(s) => py::int_of(s),
        _ => raise(
            "TypeError",
            format!(
                "int() argument must be a string, a bytes-like object or a real number, not '{}'",
                v.class()
            ),
        ),
    }
}

/// An int the Rust model keeps in 64 bits (Python's has no limit).
fn small(v: &Json) -> Result<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        Json::Bool(b) => Ok(*b as i64),
        _ => raise("NotPorted", format!("{} as a 64-bit int", v.repr())),
    }
}

/// Python's a <= b <= c of numbers.
fn between(lo: i64, v: &Json, hi: i64) -> bool {
    !json_lt(v, &Json::Int(lo)) && !json_lt(&Json::Int(hi), v)
}

fn ge(a: &Json, b: &Json) -> bool {
    matches!(
        json_cmp(a, b),
        Some(std::cmp::Ordering::Greater | std::cmp::Ordering::Equal)
    )
}

/// Python's a + b of two ints.
fn add(a: &Json, b: &Json) -> Result<Json> {
    let big = |v: &Json| -> Result<i128> {
        match v {
            Json::Int(i) => Ok(*i as i128),
            Json::Bool(b) => Ok(*b as i128),
            Json::Big(s) => s
                .parse::<i128>()
                .or_else(|_| raise("NotPorted", "an int past 128 bits")),
            Json::Float(_) => raise("NotPorted", "a float here"),
            _ => raise("TypeError", "unsupported operand type(s) for +"),
        }
    };
    if let (Json::Float(_), _) | (_, Json::Float(_)) = (a, b) {
        return Ok(Json::Float(a.f() + b.f()));
    }
    Ok(int128(big(a)? + big(b)?))
}

/// The format spec "g" of a float (f"{x:g}").
fn fmt_g(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    let body = pyfmt::g(x.abs());
    if x.is_sign_negative() {
        format!("-{body}")
    } else {
        body
    }
}

const PAGE_FORMAT: &str = "  ({p}/{pages})";
const DEFAULT_HIGHLIGHT: &str = "#FFD400";
const DEFAULT_SELECT: &str = "#FF5A00";
const DEFAULT_TEXT: &str = "#FFFFFF";
const DEFAULT_BG: &str = "#101820";
const DEFAULT_FONT_SIZE: i64 = 32;
const CHAPTERS_PER_PAGE: i64 = 6;
const LINE_H: i64 = 4;
const STILL_DEFAULT: f64 = 5.0;
const MANUAL_SECONDS: f64 = 1.0;
const MIN_BUTTON_GAP: f64 = 1.0;
const LPCM_DITHERS: [&str; 4] = ["triangular", "triangular_hp", "shibata", "none"];
const CM_OWN_KEYS: [&str; 6] = ["id", "title", "back", "return_to", "thumbnail_offset", "pages"];
const TRANSITION_ACTIONS: [&str; 5] = ["menu", "title", "chapter", "playlist", "playall"];

/// A chapter menu's settings for page `p` (from 0): its own over the menu's
/// (auto_chapter_menu.pages; §471). A page with a picture of its own does not
/// take the menu's video, which would cover it.
pub fn page_spec(spec: &[(String, Json)], p: usize) -> Vec<(String, Json)> {
    let own = page_own(spec.iter().find(|(k, _)| k == "pages").map(|(_, v)| v), p);
    let mut out: Vec<(String, Json)> = spec.iter().filter(|(k, _)| k != "pages").cloned().collect();
    let has = |k: &str| own.iter().any(|(x, _)| x == k);
    if own.iter().any(|(k, v)| k == "background" && v.truthy()) && !has("background_video") {
        out.retain(|(k, _)| k != "background_video");
    }
    for (k, v) in own {
        json::set(&mut out, &k, v);
    }
    out
}

/// What page `p` has of its own in `pages`
fn page_own(pages: Option<&Json>, p: usize) -> Vec<(String, Json)> {
    match pages {
        Some(Json::Arr(a)) => match a.get(p) {
            Some(Json::Obj(o)) => o.clone(),
            _ => vec![],
        },
        _ => vec![],
    }
}

/// max(len(t.angles) for t in project.titles), 0 without titles
fn most_angles(project: &crate::model::Project) -> i64 {
    project.titles.iter().map(|t| t.angles.len() as i64).max().unwrap_or(0)
}

fn format_name(fmt: &str) -> Result<&'static str> {
    match fmt {
        "dvd" => Ok("a DVD"),
        "bluray" => Ok("a Blu-ray"),
        "uhd" => Ok("a 4K Blu-ray"),
        "avchd" => Ok("an AVCHD"),
        other => raise("KeyError", repr(other)),
    }
}

fn disc_kind(fmt: &str) -> Result<&'static str> {
    match fmt {
        "dvd" => Ok("a DVD"),
        "bluray" => Ok("a Blu-ray"),
        "uhd" => Ok("a 4K Blu-ray"),
        "avchd" => Ok("an AVCHD card"),
        other => raise("KeyError", repr(other)),
    }
}

/// build_project(data, path, check_files, slots, fmt)
pub fn build_project(
    data: &Json,
    path: &str,
    check_files: bool,
    slots: bool,
    fmt: Option<&str>,
    schema: &Json,
    host: &dyn Host,
) -> Result<Built> {
    let base = dirname(&normpath(path));
    let errors = schemalite::validate(data, schema)?;
    if let Json::Arr(e) = &errors {
        if !e.is_empty() {
            let issues = e
                .iter()
                .map(|pm| {
                    let pm = pm.as_arr().unwrap();
                    Json::Obj(vec![
                        ("path".into(), pm[0].clone()),
                        ("message".into(), pm[1].clone()),
                    ])
                })
                .collect();
            return Ok(Built::Invalid {
                message: format!("{path}: does not match the project schema"),
                code: "schema_invalid".into(),
                issues,
            });
        }
    }
    let mut b = Builder {
        data: data.clone(),
        path: path.to_string(),
        base,
        check_files,
        slots,
        fmt: fmt.map(|s| s.to_string()),
        issues: vec![],
        warnings: vec![],
        host,
        theme: vec![],
        disc_audio: vec![],
        disc_cm: vec![],
        disc: None,
        titles: vec![],
        seen: None,
        files: vec![],
    };
    let project = b.build()?;
    if !b.issues.is_empty() {
        return Ok(Built::Invalid {
            message: format!("{path}: invalid project"),
            code: "project_invalid".into(),
            issues: b.issues,
        });
    }
    Ok(Built::Project(Box::new(project)))
}

struct Builder<'h> {
    data: Json,
    path: String,
    base: String,
    check_files: bool,
    slots: bool,
    fmt: Option<String>,
    issues: Vec<Json>,
    warnings: Vec<String>,
    host: &'h dyn Host,
    theme: Vec<(String, Json)>,
    disc_audio: Vec<(String, Json)>,
    disc_cm: Vec<(String, Json)>,
    disc: Option<Disc>,
    titles: Vec<Title>,
    /// the relative paths asked for, as written (splitdisc._paths' Recorder)
    seen: Option<Vec<String>>,
    files: Vec<String>,
}

/// splitdisc._paths' recording builder: every path (as written, a string)
/// the build of `data` asks whether it is there, the build's own errors
/// left aside. Files are not checked.
pub fn recorded_files(data: &Json, path: &str, base: &str, host: &dyn Host) -> Vec<String> {
    let mut b = Builder {
        data: data.clone(),
        path: path.to_string(),
        base: base.to_string(),
        check_files: false,
        slots: false,
        fmt: None,
        issues: vec![],
        warnings: vec![],
        host,
        theme: vec![],
        disc_audio: vec![],
        disc_cm: vec![],
        disc: None,
        titles: vec![],
        seen: Some(vec![]),
        files: vec![],
    };
    let _ = b.build();
    b.seen.take().unwrap_or_default()
}

// -- step 8c (DECISIONS §421) --
/// projecttemplates._made_menus' builder: the ids of every menu the
/// project JSON `data` has once it is read (`_Builder(data, path, base,
/// False, True).build().menus`), its problems left aside; None where the
/// build raises (Python's `except Exception`), a panic of the builder on
/// data the schema would refuse included.
pub fn made_menu_ids(data: &Json, path: &str, base: &str, host: &dyn Host) -> Option<Vec<String>> {
    // (Python's builder takes a title's or menu's id as m["id"]: one without
    // stops it with a KeyError, which the caller takes as no menus)
    for key in ["titles", "menus"] {
        let items = data.get(key).and_then(|m| m.as_arr()).cloned().unwrap_or_default();
        if items.iter().any(|m| matches!(m, Json::Obj(_)) && m.get("id").is_none()) {
            return None;
        }
    }
    let run = || {
        let mut b = Builder {
            data: data.clone(),
            path: path.to_string(),
            base: base.to_string(),
            check_files: false,
            slots: true,
            fmt: None,
            issues: vec![],
            warnings: vec![],
            host,
            theme: vec![],
            disc_audio: vec![],
            disc_cm: vec![],
            disc: None,
            titles: vec![],
            seen: None,
            files: vec![],
        };
        b.build().ok().map(|p| p.menus.iter().map(|m| m.id.clone()).collect::<Vec<_>>())
    };
    let hook = std::panic::take_hook();
    std::panic::set_hook(Box::new(|_| {}));
    let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(run));
    std::panic::set_hook(hook);
    r.ok().flatten()
}

fn kv(k: &str, v: Json) -> (String, Json) {
    (k.to_string(), v)
}

impl Builder<'_> {
    /// parse_bitrate, with a ValueError said as a problem of `at` and
    /// `instead` used in its place, so the rest is still checked (§397).
    fn bitrate(&mut self, at: &str, value: &Json, instead: Json) -> Result<Json> {
        match parse_bitrate(value) {
            Ok(b) => Ok(b),
            Err(e) if e.kind == "ValueError" => {
                self.err(at, &e.message);
                Ok(instead)
            }
            Err(e) => Err(e),
        }
    }

    fn err(&mut self, at: &str, msg: &str) {
        self.err_c(at, msg, Json::Null, vec![]);
    }

    fn err_c(&mut self, at: &str, msg: &str, code: Json, params: Vec<(String, Json)>) {
        let dup = self.issues.iter().any(|x| {
            x.get("path").and_then(Json::as_str) == Some(at)
                && x.get("message").and_then(Json::as_str) == Some(msg)
        });
        if !dup {
            self.issues
                .push(issue(Json::str(at), Json::str(msg), code, params));
        }
    }

    /// 2.0 reopen: a picture subtitle's own keys
    fn picture_subtitle(&mut self, at: &str, sub: &Json) {
        for key in ["palette", "pictures"] {
            if has(sub, key) && !has(sub, "stream") {
                self.code(&format!("{at}.{key}"), &format!("{key} is for a picture subtitle: give its stream too"), "palette_without_stream", vec![]);
            }
        }
    }

    fn code(&mut self, at: &str, msg: &str, code: &str, params: Vec<(String, Json)>) {
        self.err_c(at, msg, Json::str(code), params);
    }

    fn warn_once(&mut self, text: String) {
        if !self.warnings.contains(&text) {
            self.warnings.push(text);
        }
    }

    fn file_kind(&mut self, at: &str, rel: &Json, any: bool) -> Option<String> {
        if let (Some(seen), Json::Str(s)) = (self.seen.as_mut(), rel) {
            if !seen.contains(s) {
                seen.push(s.clone());
            }
        }
        let r = match rel {
            Json::Null => return None,
            Json::Str(s) => s.clone(),
            other => other.to_str(),
        };
        let expanded = if r.starts_with('~') && (r.len() == 1 || r[1..].starts_with('/')) {
            let home = self.host.home();
            let e = format!("{}{}", home.trim_end_matches('/'), &r[1..]);
            if e.is_empty() {
                "/".to_string()
            } else {
                e
            }
        } else {
            r.clone()
        };
        let p = normpath(&join(&self.base, &expanded));
        self.files.push(p.clone());
        let exists = if any {
            self.host.exists(&p)
        } else {
            self.host.is_file(&p)
        };
        if self.check_files && !exists {
            self.code(
                at,
                &format!("file not found: {r}"),
                "file_not_found",
                vec![kv("file", rel.clone())],
            );
        }
        Some(p)
    }

    fn file(&mut self, at: &str, rel: &Json) -> Option<String> {
        self.file_kind(at, rel, false)
    }

    fn built_as(&self) -> String {
        if let Some(f) = self.fmt.as_deref() {
            if ["dvd", "bluray", "avchd", "uhd"].contains(&f) {
                return f.to_string();
            }
        }
        let disc = get_or(&self.data, "disc", Json::Obj(vec![]));
        str_of(&get_or(&disc, "format", Json::str("dvd")))
    }

    fn prohibit(&mut self, at: &str, obj: &Json) -> Vec<String> {
        let names = match obj.get("prohibit") {
            Some(v) if v.truthy() => arr_of(Some(v)),
            _ => vec![],
        };
        for n in &names {
            let ok = n.as_str().is_some_and(|s| uops::NAMES.contains(&s));
            if !ok {
                self.err(
                    &format!("{at}.prohibit"),
                    &format!(
                        "{} is not a remote key oncemore can turn off ({})",
                        n.repr(),
                        uops::NAMES.join(", ")
                    ),
                );
            }
        }
        uops::NAMES
            .iter()
            .filter(|k| names.iter().any(|n| n.as_str() == Some(k)))
            .map(|k| k.to_string())
            .collect()
    }

    fn themed(&self, key: &str) -> Json {
        if let Some((_, v)) = self.theme.iter().find(|(k, _)| k == key) {
            return v.clone();
        }
        match key {
            "highlight_color" => Json::str(DEFAULT_HIGHLIGHT),
            "select_color" => Json::str(DEFAULT_SELECT),
            "text_color" => Json::str(DEFAULT_TEXT),
            "background_color" => Json::str("#000000"),
            "font_size" => Json::Int(DEFAULT_FONT_SIZE),
            "highlight_width" => Json::Int(3),
            _ => Json::Null,
        }
    }

    /// The colour a chosen button's letters take in this menu: its own, else the theme's; null: none (§581)
    fn lit_words(&self, menu: &Json) -> Json {
        get_or(menu, "highlight_text_color", self.themed("highlight_text_color"))
    }

    fn themed_or(&self, key: &str, built_in: Json) -> Json {
        match self.theme.iter().find(|(k, _)| k == key) {
            Some((_, v)) => v.clone(),
            None => built_in,
        }
    }

    fn disc(&self) -> &Disc {
        self.disc.as_ref().unwrap()
    }

    // -- the whole project -------------------------------------------------------

    /// `x`, the project as written, with a link to a button that is hidden (`hidden`: menu:<menu>:<button> of
    /// each) taken as one to its menu, and that said: the button is not on the disc (project.py shown_links; §516)
    fn shown_links(&mut self, x: &Json, hidden: &[String], at: &str, key: &str) -> Json {
        let t = match x {
            Json::Obj(l) => {
                let one = |(k, v): &(String, Json)| {
                    let at = if at.is_empty() { k.clone() } else { format!("{at}.{k}") };
                    (k.clone(), self.shown_links(v, hidden, &at, k))
                };
                return Json::Obj(l.iter().map(one).collect());
            }
            Json::Arr(l) => {
                let one = |(i, v)| self.shown_links(v, hidden, &format!("{at}[{i}]"), key);
                return Json::Arr(l.iter().enumerate().map(one).collect());
            }
            Json::Str(t)
                if ["action", "override", "end_action", "back"].contains(&key) || at.starts_with("scripts.") => t,
            _ => return x.clone(),
        };
        let (b, word) = (t.as_bytes(), |c: u8| c.is_ascii_alphanumeric() || c == b'_');
        let id = |from: usize| from + b[from..].iter().take_while(|&&c| word(c) || c == b'-').count();
        let (mut out, mut i) = (String::new(), 0);
        while let Some(k) = t[i..].find("menu:") {
            let (start, mid) = (i + k, id(i + k + 5));
            let end = if b.get(mid) == Some(&b':') { id(mid + 1) } else { mid };
            let link = &t[start..end];
            if (start == 0 || !word(b[start - 1])) && b.get(end) != Some(&b':') && hidden.iter().any(|h| h == link) {
                self.warn_once(format!(
                    "{at}: button {} of menu {} is hidden, so this opens the menu",
                    repr(&t[mid + 1..end]),
                    repr(&t[start + 5..mid])
                ));
                out.push_str(&t[i..mid]);
                i = end;
            } else {
                out.push_str(&t[i..start + 5]);
                i = start + 5;
            }
        }
        out.push_str(&t[i..]);
        Json::Str(out)
    }

    fn build(&mut self) -> Result<Project> {
        let mut d = self.data.clone();
        let mut hidden = Vec::new();
        for m in arr_of(d.get("menus")) {
            for b in arr_of(m.get("buttons")).iter().filter(|b| truthy(b, "hidden")) {
                hidden.push(format!("menu:{}:{}", str_of(&getn(&m, "id")), str_of(&getn(b, "id"))));
            }
        }
        if !hidden.is_empty() {
            d = self.shown_links(&d, &hidden, "", "");
        }
        let dd = getn(&d, "disc");
        let written_label = unicode::whole(&str_of(&getn(&dd, "label")));
        let label = normalize_label(&written_label);
        let name = disc_name(&written_label);
        if label != written_label {
            self.warnings
                .push(format!("disc.label normalised to {}", repr(&label)));
        }
        let wide: Vec<char> = written_label.chars().filter(|&c| c as u32 > 0xFFFF).collect();
        if let Some(n) = &name {
            self.warnings.push(format!(
                "disc.label {} is the ISO 9660 name and the one players read; a computer shows {}",
                repr(&label),
                repr(n)
            ));
            if !wide.is_empty() {
                let mut seen: Vec<char> = Vec::new();
                for c in &wide {
                    if !seen.contains(c) {
                        seen.push(*c);
                    }
                }
                let list: Vec<String> = seen.iter().map(|c| repr(&c.to_string())).collect();
                self.warnings.push(format!(
                    "disc.label: a computer shows {}: it has {}, which a disc's name cannot hold (an emoji, or a rare kanji such as 𠮷), so that is left out",
                    repr(n),
                    list.join(", ")
                ));
            }
        } else if label != written_label && !written_label.is_ascii() {
            let why = if let Some(w) = wide.first() {
                format!(
                    "it has {}, which a disc's name cannot hold (an emoji, or a rare kanji such as 𠮷)",
                    repr(&w.to_string())
                )
            } else if unicode::strip(&written_label).chars().count() > 32 {
                "it is more than 32 characters".to_string()
            } else {
                "it has a character that is not printed (a tab, a line break)".to_string()
            };
            self.warnings.push(format!(
                "disc.label: a computer shows {}, not the label as written: {why}",
                repr(&label)
            ));
        }
        let vb = get_or(&dd, "video_bitrate", Json::str("auto"));
        let written: Vec<&str> = written_label
            .split(unicode::space)
            .filter(|x| !x.is_empty())
            .collect();
        let written = written.join(" ");
        let bluray = get_or(&dd, "bluray", Json::Obj(vec![]));
        let web = get_or(&dd, "web", Json::Obj(vec![]));
        let rom_files = arr_of(dd.get("rom_files"));
        let mut roms = Vec::new();
        for (j, r) in rom_files.iter().enumerate() {
            roms.push(self.file_kind(&format!("disc.rom_files[{j}]"), r, true));
        }
        let font = if truthy(&dd, "font") {
            self.file("disc.font", &getn(&dd, "font"))
        } else {
            None
        };
        let video_bitrate = if vb == Json::str("auto") {
            Json::Null
        } else {
            self.bitrate("disc.video_bitrate", &vb, Json::Null)?
        };
        let mut disc = Disc {
            label: label.clone(),
            name: name.clone(),
            written: if written.is_empty() { None } else { Some(written) },
            standard: str_of(&getn(&dd, "standard")),
            aspect: str_of(&getn(&dd, "aspect")),
            target: get_or(&dd, "target", Json::str("DVD5")),
            first_play: opt_str(&getn(&dd, "first_play")),
            title_key: opt_str(&getn(&dd, "title_key")),
            rom_files: roms.into_iter().flatten().collect(),
            font,
            video_bitrate,
            bluray_target: get_or(&bluray, "target", Json::str("BD25")),
            bluray_video: get_or(&bluray, "video", Json::str("1080")),
            bluray_quality: int(&get_or(&bluray, "quality", Json::Int(19)))?,
            bluray_hardware: get_or(&bluray, "hardware_encoder", Json::Bool(false)) == Json::Bool(true),
            bluray_end_black: int(&get_or(&bluray, "end_black", Json::Int(8)))?,
            web_height: int(&get_or(&web, "height", Json::Int(720)))?,
            web_quality: int(&get_or(&web, "quality", Json::Int(21)))?,
            web_audio_bitrate: self.bitrate(
                "disc.web.audio_bitrate",
                &get_or(&web, "audio_bitrate", Json::str("160k")),
                Json::Int(160_000),
            )?,
            subtitles_off: truthy(&dd, "subtitles_off"),
            format: get_or(&dd, "format", Json::str("dvd")),
            thumbnail_offset: float(&get_or(&dd, "thumbnail_offset", Json::Float(1.0)))?,
            output_folder: getn(&dd, "output_folder"),
            burn_speed: getn(&dd, "burn_speed"),
            hd: None,
            subtitle_style: Json::Null,
            layer_break: None,
            avchd_video: dd.get("avchd").and_then(|a| a.get("video")).and_then(Json::as_str).unwrap_or("usual").to_string(),
            uhd: None,
            // 2.0 encode
            bluray_fit: bluray.get("fit").and_then(Json::as_str) == Some("disc"),
        };
        if self.built_as() == "uhd" {
            disc.as_uhd(&get_or(&dd, "uhd", Json::Obj(vec![])));
        }
        self.theme = items(&match dd.get("theme") {
            Some(v) if v.truthy() => v.clone(),
            _ => Json::Obj(vec![]),
        });
        self.disc_audio = items(&match dd.get("audio") {
            Some(v) if v.truthy() => v.clone(),
            _ => Json::Obj(vec![]),
        });
        self.disc_cm = items(&match dd.get("chapter_menu") {
            Some(v) if v.truthy() => v.clone(),
            _ => Json::Obj(vec![]),
        });
        for k in CM_OWN_KEYS {
            if self.disc_cm.iter().any(|(x, _)| x == k) {
                self.err(
                    &format!("disc.chapter_menu.{k}"),
                    "is a title's own (give it in the title's auto_chapter_menu)",
                );
                self.disc_cm.retain(|(x, _)| x != k);
            }
        }
        let lb = get_or(&dd, "layer_break", Json::str("auto"));
        if lb != Json::str("auto") {
            let lb = str_of(&lb);
            let (tid, ch) = match lb.rsplit_once(':') {
                Some((a, b)) => (a.to_string(), b.to_string()),
                None => (String::new(), lb.clone()),
            };
            disc.layer_break = Some((tid, py::int_of(&ch)?));
        }
        for (j, r) in disc.rom_files.clone().iter().enumerate() {
            let name = basename(r.trim_end_matches('/')).to_uppercase();
            if name == "VIDEO_TS" || name == "AUDIO_TS" {
                self.err(
                    &format!("disc.rom_files[{j}]"),
                    "VIDEO_TS / AUDIO_TS are made by oncemore",
                );
            }
        }
        let Some((_, height, _)) = standard(&disc.standard) else {
            return raise("KeyError", repr(&disc.standard));
        };
        let k = height as f64 / 480.0;
        let mut style: Vec<(String, Json)> = vec![
            kv("size", py::round(30.0 * k)?),
            kv("color", Json::str("#FFFFFF")),
            kv("outline", Json::str("#000000")),
            kv("outline_width", Json::Int(3)),
            kv("margin", py::round(36.0 * k)?),
        ];
        for (k2, v) in items(&get_or(&dd, "subtitle_style", Json::Obj(vec![]))) {
            json::set(&mut style, &k2, v);
        }
        let font_v = style.iter().find(|(k, _)| k == "font").map(|(_, v)| v.clone());
        if font_v.as_ref().is_some_and(Json::truthy) {
            let f = self.file("disc.subtitle_style.font", font_v.as_ref().unwrap());
            json::set(&mut style, "font", os(&f));
        } else {
            style.retain(|(k, _)| k != "font");
        }
        let margin = style
            .iter()
            .find(|(k, _)| k == "margin")
            .map(|(_, v)| v.clone())
            .unwrap();
        disc.subtitle_style = Json::Obj(style);
        if ge(&margin, &Json::Int(height)) {
            self.code(
                "disc.subtitle_style.margin",
                &format!(
                    "must be less than the frame's height ({height}): the lines would be off the picture"
                ),
                "subtitle_margin",
                vec![kv("h", Json::Int(height))],
            );
        }
        if !matches!(disc.video_bitrate, Json::Null) && !between(1_000_000, &disc.video_bitrate, 8_000_000) {
            self.code(
                "disc.video_bitrate",
                "must be between 1M and 8M",
                "video_bitrate_range",
                vec![],
            );
        }
        if !between(64_000, &disc.web_audio_bitrate, 320_000) {
            self.code(
                "disc.web.audio_bitrate",
                "must be between 64k and 320k",
                "web_audio_bitrate_range",
                vec![],
            );
        }

        self.disc = Some(disc);
        let titles_data = arr_of(d.get("titles"));
        let built = self.built_as();
        let most = title_limit(&built);
        if titles_data.len() as i64 > most {
            let extra = if built == "bluray" || built == "uhd" {
                String::new()
            } else {
                format!(" (a Blu-ray {BD_TITLES})")
            };
            let n = titles_data.len();
            self.code(
                "titles",
                &format!("{n} titles; {} has at most {most}{extra}", disc_kind(&built)?),
                "too_many_titles",
                vec![kv("n", Json::Int(n as i64)), kv("max", Json::Int(most))],
            );
        }
        let mut titles = Vec::new();
        for (i, t) in titles_data.iter().enumerate() {
            let t = self.title(i, t)?;
            titles.push(t);
        }
        let ids: Vec<String> = titles.iter().map(|t| t.id.clone()).collect();
        self.unique(&ids, "titles");
        self.titles = titles.clone();

        let mut menus: Vec<Menu> = Vec::new();
        for (i, m) in arr_of(d.get("menus")).iter().enumerate() {
            let built = self.menu(i, m)?;
            let pages = self.paginate(i, built, m)?;
            menus.extend(pages);
        }
        let user_menu_ids: Vec<String> = menus
            .iter()
            .filter(|m| m.page_of.is_none())
            .map(|m| m.id.clone())
            .collect();

        let mut disc = self.disc.take().unwrap();
        if disc.first_play.is_none() {
            disc.first_play = Some(if let Some(m) = menus.first() {
                format!("menu:{}", m.id)
            } else {
                match titles.first() {
                    Some(t) => format!("title:{}", t.id),
                    None => return raise("IndexError", "list index out of range"),
                }
            });
        }
        let fp = disc.first_play.clone().unwrap();
        let default_menu = if fp.starts_with("menu:") {
            Some(fp.clone())
        } else {
            menus.first().map(|m| format!("menu:{}", m.id))
        };
        self.disc = Some(disc);
        for (i, t) in titles_data.iter().enumerate() {
            if !has(t, "end_action") {
                titles[i].end_action = default_menu.clone().unwrap_or_else(|| "stop".into());
            }
        }
        self.titles = titles.clone();

        for (i, t) in titles_data.iter().enumerate() {
            let spec = getn(t, "auto_chapter_menu");
            if spec.truthy() {
                let own = if spec == Json::Bool(true) {
                    vec![]
                } else {
                    items(&spec)
                };
                let mut merged = self.disc_cm.clone();
                for (k2, v) in &own {
                    json::set(&mut merged, k2, v.clone());
                }
                let own_keys: Vec<String> = own.iter().map(|(k2, _)| k2.clone()).collect();
                let made = self.chapter_menus(i, &titles[i], &Json::Obj(merged), &default_menu, &own_keys)?;
                menus.extend(made);
            }
        }
        // Resolve after expanding regular and chapter pages. Leave the source
        // project untouched. A uniform width must never shrink on just one page.
        let uniform = self.themed("uniform_frame_width");
        if uniform.truthy() {
            for m in &mut menus {
                m.uniform_frames = true;
                m.align_thumbnail_frames = self.themed("align_thumbnail_frames").truthy();
                m.highlight_width = uniform.clone();
                m.normal_width = uniform.clone();
                m.themed_width = false;
                m.themed_normal = false;
                for b in &mut m.buttons {
                    if let Some(line) = b.thumb.as_mut().and_then(|t| t.border.as_mut()) {
                        line.width = uniform.f();
                    }
                }
                for sh in &mut m.shapes {
                    if let Some(line) = &mut sh.border {
                        line.width = uniform.f();
                    }
                }
            }
        }
        let ids: Vec<String> = menus.iter().map(|m| m.id.clone()).collect();
        self.unique(&ids, "menus");
        for m in &menus {
            let ends: Vec<f64> = m
                .images
                .iter()
                .filter_map(|x| x.animate.as_ref())
                .chain(m.texts.iter().filter_map(|x| x.animate.as_ref()))
                .map(|a| a.end())
                .collect();
            if ends.is_empty() {
                continue;
            }
            let mut top = ends[0];
            for &e in &ends[1..] {
                if e > top {
                    top = e;
                }
            }
            if m.page_of.is_none() && !m.still && m.loop_point < top {
                self.warnings.push(format!(
                    "menu {}: what comes in comes in again each time the menu loops; set its loop point to {} s or later to play it once",
                    repr(&m.id),
                    fmt_g(top)
                ));
            }
        }
        if let Some(fid) = fp.strip_prefix("menu:") {
            menus.sort_by_key(|m| if m.id == fid { 0 } else { 1 });
        }
        let mut n = 1;
        for m in menus.iter_mut() {
            m.number = n;
            m.loop_pgc = if m.buttons_at_loop { n + 1 } else { n };
            n = m.loop_pgc + 1;
        }
        // titlesets: (aspect, codec, channels), buttons and subtitles apart
        let disc_aspect = self.disc().aspect.clone();
        let mut groups: Vec<((String, Json, Json), bool, bool)> = Vec::new();
        for t in titles.iter_mut() {
            if t.aspect.as_deref().map_or(true, |a| a.is_empty()) {
                t.aspect = Some(disc_aspect.clone());
            }
            let key = (
                t.aspect.clone().unwrap(),
                t.audio_codec.clone(),
                t.audio_channels.clone(),
            );
            let same = |g: &((String, Json, Json), bool, bool)| {
                g.0 .0 == key.0 && py_eq(&g.0 .1, &key.1) && py_eq(&g.0 .2, &key.2)
            };
            let found = groups.iter().position(|g| {
                same(g) && !(!t.buttons.is_empty() && g.2) && !(!t.subtitles.is_empty() && g.1)
            });
            let n = match found {
                Some(n) => n,
                None => {
                    groups.push((key.clone(), false, false));
                    groups.len() - 1
                }
            };
            groups[n].1 = groups[n].1 || !t.buttons.is_empty();
            groups[n].2 = groups[n].2 || !t.subtitles.is_empty();
            t.titleset = n as i64 + 1;
        }
        let mut offset = 0;
        for ts in 1..=groups.len() as i64 {
            let mut k = 0;
            for t in titles.iter_mut().filter(|t| t.titleset == ts) {
                k += 1;
                t.number = k;
                t.global_number = offset + k;
            }
            offset += k;
        }

        let mut playlists = Vec::new();
        for (i, pl) in arr_of(d.get("playlists")).iter().enumerate() {
            playlists.push(self.playlist(i, pl)?);
        }
        let ids: Vec<String> = playlists.iter().map(|p: &Playlist| p.id.clone()).collect();
        self.unique(&ids, "playlists");
        let mut project = Project {
            path: self.path.clone(),
            base_dir: self.base.clone(),
            disc: self.disc.clone().unwrap(),
            titles,
            menus,
            warnings: vec![],
            playlists,
            scripts: vec![],
            files: std::mem::take(&mut self.files),
        };
        for (sid, text) in items(&get_or(&d, "scripts", Json::Obj(vec![]))) {
            match navscript::parse(&str_of(&text)) {
                Ok(stmts) => project.scripts.push((sid, stmts)),
                Err(e) if e.kind == "ScriptError" => self.err(&format!("scripts.{sid}"), &e.message),
                Err(e) => return Err(e),
            }
        }
        resolve_pages(&mut project)?;
        self.check_refs(&mut project, &user_menu_ids)?;
        project.warnings = self.warnings.clone();
        Ok(project)
    }

    fn unique(&mut self, ids: &[String], at: &str) {
        let mut seen: HashSet<&String> = HashSet::new();
        for i in ids {
            if seen.contains(i) {
                self.code(
                    at,
                    &format!("duplicate id {}", repr(i)),
                    "duplicate_id",
                    vec![kv("id", Json::str(i))],
                );
            }
            seen.insert(i);
        }
    }

    /// What page `n` of a menu has of its own (page_looks; §471): its
    /// background, the video behind it, its colour and its music. A crop or a
    /// brightness set for the menu's background is not for another one.
    fn page_look(&mut self, at: &str, page: &mut Menu, m: &Json, n: i64) -> Result<()> {
        let looks = m.get("page_looks");
        let own = page_own(looks, n as usize - 1);
        if own.is_empty() {
            return Ok(());
        }
        let own_j = Json::Obj(own);
        let mut spec: Vec<(String, Json)> = match m {
            Json::Obj(o) => o.iter().filter(|(k, _)| k != "page_looks").cloned().collect(),
            _ => vec![],
        };
        json::set(&mut spec, "pages", looks.cloned().unwrap_or(Json::Null));
        let spec = Json::Obj(page_spec(&spec, n as usize - 1));
        if let Some(v) = own_j.get("background") {
            page.background = self.file(&format!("{at}.background"), v);
        }
        if let Some(v) = own_j.get("background_video") {
            page.background_video = self.file(&format!("{at}.background_video"), v);
        }
        if let Some(v) = own_j.get("audio") {
            page.audio = self.file(&format!("{at}.audio"), v);
        }
        if has(&own_j, "background") || has(&own_j, "background_video") {
            page.background_adjust = None;
            if !truthy(&spec, "background_video") {
                page.background_video = None;
            }
        }
        if let Some(v) = own_j.get("background_adjust") {
            page.background_adjust = self.adjust(&format!("{at}.background_adjust"), v);
        }
        if let Some(v) = own_j.get("background_color") {
            page.background_color = v.clone();
        }
        page.duration = self.themed_duration(&spec)?;
        Ok(())
    }

    fn paginate(&mut self, i: usize, menu: Menu, m: &Json) -> Result<Vec<Menu>> {
        if menu.pages == 1 {
            return Ok(vec![menu]);
        }
        let at = format!("menus[{i}]");
        let mut out = Vec::new();
        for n in 1..=menu.pages {
            let on = |page: &Json| py_eq(page, &Json::Int(0)) || py_eq(page, &Json::Int(n));
            let mut buttons = Vec::new();
            for (bi, b) in menu.buttons.iter().enumerate() {
                if !on(&b.page) {
                    continue;
                }
                let mut b = b.clone();
                let a = action(&b.action)?;
                if a.kind == "page" {
                    let target = a.target.clone().unwrap_or_default();
                    let mut to = match target.as_str() {
                        "next" => n % menu.pages + 1,
                        "prev" => py::modulo(n - 2, menu.pages)? + 1,
                        t => small(&py::int_of(t)?)?,
                    };
                    if to > menu.pages {
                        self.err(
                            &format!("{at}.buttons[{bi}].action"),
                            &format!("the menu has {} pages", menu.pages),
                        );
                        to = 1;
                    }
                    b.action = format!("menu:{}", page_id(&menu.id, &Json::Int(to)));
                }
                buttons.push(b);
            }
            if buttons.is_empty() {
                self.code(
                    &format!("{at}.pages"),
                    &format!("page {n} has no buttons"),
                    "page_no_buttons",
                    vec![kv("n", Json::Int(n))],
                );
            }
            let ids: Vec<&String> = buttons.iter().map(|b| &b.id).collect();
            let default_button = match &menu.default_button {
                Json::Str(d) if ids.contains(&d) => menu.default_button.clone(),
                _ => Json::Null,
            };
            let mut page = menu.clone();
            page.id = page_id(&menu.id, &Json::Int(n));
            page.page_of = Some(menu.id.clone());
            page.page = n;
            page.buttons = buttons;
            page.texts = menu.texts.iter().filter(|x| on(&x.page)).cloned().collect();
            page.shapes = menu.shapes.iter().filter(|x| on(&x.page)).cloned().collect();
            page.images = menu.images.iter().filter(|x| on(&x.page)).cloned().collect();
            page.default_button = default_button;
            self.page_look(&format!("{at}.page_looks[{}]", n - 1), &mut page, m, n)?;
            out.push(page);
        }
        Ok(out)
    }

    // -- titles ------------------------------------------------------------------

    fn subtitle_offset(&mut self, at: &str, value: &Json) -> f64 {
        let r = (|| -> Result<f64> {
            if at.contains(".subtitles[") && !crate::contract::as_1_6() {
                return subtitles::offset_seconds(value, &self.disc().standard);
            }
            if let Json::Str(s) = value {
                if subtitles::timecode(unicode::strip(s)).is_some() {
                    return subtitles::timecode_seconds(s, &self.disc().standard.clone());
                }
            }
            parse_time(value)
        })();
        match r {
            Ok(x) => x,
            Err(e) if e.kind == "ValueError" => {
                self.err(at, &e.message);
                0.0
            }
            Err(_) => 0.0,
        }
    }

    /// A title trimmed with in and out, as the rest of title() reads it.
    fn trimmed(&mut self, at: &str, t: &Json) -> Result<Json> {
        let plain: Vec<(String, Json)> = items(t)
            .into_iter()
            .filter(|(k, _)| k != "in" && k != "out")
            .collect();
        let plain_j = Json::Obj(plain.clone());
        let times = (|| -> Result<(f64, Option<f64>)> {
            let a = parse_time(&get_or(t, "in", Json::Int(0)))?;
            let b = match t.get("out") {
                Some(v) if !matches!(v, Json::Null) => Some(parse_time(v)?),
                _ => None,
            };
            Ok((a, b))
        })();
        let (a, b) = match times {
            Ok(x) => x,
            Err(e) if e.kind == "ValueError" => {
                self.err(&format!("{at}.in"), &e.message);
                return Ok(plain_j);
            }
            Err(e) => return Err(e),
        };
        if let Some(b) = b {
            if b <= a {
                self.code(&format!("{at}.out"), "must be after in", "out_before_in", vec![]);
                return Ok(plain_j);
            }
        }
        if !has(t, "source") {
            if has(t, "clips") || has(t, "slideshow") {
                let key = if has(t, "clips") { "clips" } else { "slideshow" };
                self.code(
                    &format!("{at}.in"),
                    "in and out are for a title from one recording; a clip has its own in and out",
                    "trim_not_with",
                    vec![kv("key", Json::str(key))],
                );
            }
            return Ok(plain_j);
        }
        let audio = match t.get("audio") {
            Some(v) if v.truthy() => v.clone(),
            _ => Json::Obj(vec![]),
        };
        let mut clash: Vec<&str> = [
            ("audio_tracks", has(t, "audio_tracks")),
            ("angles", has(t, "angles")),
            ("transcode", getn(t, "transcode") == Json::Bool(false)),
            (
                "audio.passthrough",
                truthy(&audio, "passthrough") || getn(&audio, "codec") == Json::str("dts"),
            ),
            ("picture", has(t, "picture")),
        ]
        .iter()
        .filter(|(_, bad)| *bad)
        .map(|(k, _)| *k)
        .collect();
        if is_image(&str_of(&getn(t, "source"))) {
            clash.insert(0, "source");
        }
        for k in &clash {
            self.code(
                &format!("{at}.{k}"),
                &format!(
                    "a title trimmed with in and out is encoded from its one recording's picture and sound, so it cannot have {k}"
                ),
                "trim_not_with",
                vec![kv("key", Json::str(k))],
            );
        }
        if !clash.is_empty() {
            return Ok(plain_j);
        }
        let eps = 1e-6;
        let inside = |x: f64| x >= a - eps && b.map_or(true, |b| x < b - eps);
        let mut out = plain.clone();
        if let Some(chs) = t.get("chapters") {
            let mut parsed: Vec<(f64, Vec<(String, Json)>, Option<f64>)> = Vec::new();
            let mut bad: Vec<Json> = Vec::new();
            for c in arr_of(Some(chs)) {
                let spec = if let Json::Obj(o) = &c {
                    o.clone()
                } else {
                    vec![kv("time", c.clone())]
                };
                let sj = Json::Obj(spec.clone());
                let r = (|| -> Result<(f64, Option<f64>)> {
                    let Some(tm) = sj.get("time") else {
                        return raise("KeyError", "'time'");
                    };
                    let at = parse_time(tm)?;
                    let poster = match sj.get("poster") {
                        Some(p) => Some(parse_time(p)?),
                        None => None,
                    };
                    Ok((at, poster))
                })();
                match r {
                    Ok((x, p)) => parsed.push((x, spec, p)),
                    Err(e) if e.kind == "ValueError" || e.kind == "KeyError" => bad.push(c.clone()),
                    Err(e) => return Err(e),
                }
            }
            // (a stable sort on the time, as Python's)
            parsed.sort_by(|x, y| x.0.partial_cmp(&y.0).unwrap_or(std::cmp::Ordering::Equal));
            let before: Vec<usize> = (0..parsed.len()).filter(|&i| parsed[i].0 < a - eps).collect();
            let starts = !parsed.iter().any(|x| (x.0 - a).abs() <= eps);
            let carried = if starts { before.last().copied() } else { None };
            let mut dropped: Vec<f64> = before
                .iter()
                .filter(|&&i| {
                    Some(i) != carried && parsed[i].0 > eps
                        || Some(i) != carried
                            && Json::Obj(parsed[i].1.clone())
                                .get("name")
                                .is_some_and(Json::truthy)
                })
                .map(|&i| parsed[i].0)
                .collect();
            if let Some(b) = b {
                dropped.extend(parsed.iter().filter(|x| x.0 >= b - eps).map(|x| x.0));
            }
            let mut kept: Vec<Json> = Vec::new();
            let mut take: Vec<(f64, Vec<(String, Json)>, Option<f64>)> = Vec::new();
            if let Some(c) = carried {
                take.push((a, parsed[c].1.clone(), parsed[c].2));
            }
            take.extend(parsed.iter().filter(|x| inside(x.0)).cloned());
            for (x, spec, poster) in take {
                let mut spec = spec;
                json::set(&mut spec, "time", Json::Float(py::round_to(x - a, 6)));
                spec.retain(|(k, _)| k != "poster");
                if let Some(p) = poster.filter(|&p| inside(p)) {
                    spec.push(kv("poster", Json::Float(py::round_to(p - a, 6))));
                }
                kept.push(Json::Obj(spec));
            }
            if !dropped.is_empty() {
                let end = match b {
                    Some(b) => format_time(&Json::Float(b))?,
                    None => "the end".into(),
                };
                let list: Result<Vec<String>> =
                    dropped.iter().map(|x| format_time(&Json::Float(*x))).collect();
                self.warnings.push(format!(
                    "{at}.chapters: {} chapter(s) outside the kept part ({} to {end}) are dropped: {}",
                    dropped.len(),
                    format_time(&Json::Float(a))?,
                    list?.join(", ")
                ));
            }
            kept.extend(bad);
            if kept.is_empty() {
                kept.push(Json::Int(0));
            }
            json::set(&mut out, "chapters", Json::Arr(kept));
        }
        if let Some(bts) = t.get("buttons") {
            let mut kept = Vec::new();
            for bt in arr_of(Some(bts)) {
                let r = (|| -> Result<(f64, Option<f64>)> {
                    let Some(st) = bt.get("start") else {
                        return raise("KeyError", "'start'");
                    };
                    let s = parse_time(st)?;
                    let e = match bt.get("end") {
                        Some(v) if !matches!(v, Json::Null) => Some(parse_time(v)?),
                        _ => None,
                    };
                    Ok((s, e))
                })();
                let (s, e) = match r {
                    Ok(x) => x,
                    Err(er) if er.kind == "ValueError" || er.kind == "KeyError" => {
                        kept.push(bt.clone());
                        continue;
                    }
                    Err(er) => return Err(er),
                };
                if b.is_some_and(|b| s >= b - eps) || e.is_some_and(|e| e <= a + eps) {
                    self.warnings.push(format!(
                        "{at}.buttons: {} is outside the kept part and is dropped",
                        getn(&bt, "id").repr()
                    ));
                    continue;
                }
                let mut o = items(&bt);
                json::set(&mut o, "start", Json::Float(py::round_to(0.0f64.max(s - a), 6)));
                if e.is_none() || b.is_some_and(|b| e.unwrap() >= b - eps) {
                    o.retain(|(k, _)| k != "end");
                } else {
                    json::set(&mut o, "end", Json::Float(py::round_to(e.unwrap() - a, 6)));
                }
                kept.push(Json::Obj(o));
            }
            json::set(&mut out, "buttons", Json::Arr(kept));
        }
        if let Some(list) = t.get("overlays") {
            // (one that begins before the kept part comes in part-way
            // through; _at: where it stands in the project)
            let mut kept = Vec::new();
            for (j, ov) in arr_of(Some(list)).iter().enumerate() {
                let mut o = items(ov);
                // (0 is a time too: the beginning of the recording)
                let time = |k: &str| (!matches!(getn(ov, k), Json::Null)).then(|| parse_time(&getn(ov, k))).transpose();
                let (Ok(s), Ok(e)) = (time("start"), time("end")) else {
                    kept.push(ov.clone());
                    continue;
                };
                let s = s.unwrap_or(a);
                if (b.is_some_and(|b| s >= b - eps) || e.is_some_and(|e| e <= a + eps && e > s)) && !truthy(ov, "hidden") {
                    self.warnings.push(crate::titleoverlay::outside_time(&format!("{at}.overlays[{j}]")));
                    continue;
                }
                json::set(&mut o, "start", Json::Float(py::round_to(s - a, 6)));
                if let Some(e) = e {
                    json::set(&mut o, "end", Json::Float(py::round_to(e - a, 6)));
                }
                json::set(&mut o, "_at", Json::Int(j as i64));
                kept.push(Json::Obj(o));
            }
            json::set(&mut out, "overlays", Json::Arr(kept));
        }
        if a != 0.0 && truthy(t, "subtitles") {
            let mut subs = Vec::new();
            for (j, sv) in arr_of(t.get("subtitles")).iter().enumerate() {
                let off = self.subtitle_offset(
                    &format!("{at}.subtitles[{j}].offset"),
                    &get_or(sv, "offset", Json::Int(0)),
                ) + if has(sv, "stream") { 0.0 } else { a };        // (a picture subtitle's are cut with its film; 2.0)
                let mut o = items(sv);
                json::set(&mut o, "offset", Json::Float(off));
                subs.push(Json::Obj(o));
            }
            json::set(&mut out, "subtitles", Json::Arr(subs));
        }
        if a != 0.0 && truthy(t, "captions") {
            let c = getn(t, "captions");
            let cap = if let Json::Obj(_) = c {
                c.clone()
            } else {
                Json::Obj(vec![kv("file", c.clone())])
            };
            let off = self.subtitle_offset(
                &format!("{at}.captions.offset"),
                &get_or(&cap, "offset", Json::Int(0)),
            ) + a;
            let mut o = items(&cap);
            json::set(&mut o, "offset", Json::Float(off));
            json::set(&mut out, "captions", Json::Obj(o));
        }
        self.sound_trimmed(&at.to_string(), &mut out, a, b);
        let source = out
            .iter()
            .find(|(k, _)| k == "source")
            .map(|(_, v)| v.clone())
            .unwrap();
        out.retain(|(k, _)| k != "source");
        let mut clip = vec![kv("source", source), kv("in", Json::Float(a))];
        if let Some(b) = b {
            clip.push(kv("out", Json::Float(b)));
        }
        json::set(&mut out, "clips", Json::Arr(vec![Json::Obj(clip)]));
        Ok(Json::Obj(out))
    }

    // -- 2.0 sound (soundmix.rs) ------------------------------------------------------------

    /// The music, the voices and the places where somebody speaks of a title trimmed from `a` to `b`: their times
    /// are the recording's, as the chapters' are; what begins before `a` begins before 0 (its start is skipped)
    fn sound_trimmed(&mut self, at: &str, out: &mut Vec<(String, Json)>, a: f64, b: Option<f64>) {
        let Some(Json::Obj(mut audio)) = out.iter().find(|(k, _)| k == "audio").map(|(_, v)| v.clone()) else { return };
        let moved = |v: &Json| crate::soundmix::time_of(v).map_or(v.clone(), |x| Json::Float(py::round_to(x - a, 6)));
        for key in ["music", "voice"] {
            let Some(Json::Arr(pieces)) = audio.iter().find(|(k, _)| k == key).map(|(_, v)| v.clone()) else { continue };
            let mut kept = vec![];
            for p in pieces {
                let mut o = items(&p);
                let (start, end) = (moved(&get_or(&p, "start", Json::Int(0))), p.get("end").map(moved));
                if b.is_some_and(|b| start.f() >= b - a) || end.as_ref().is_some_and(|e| matches!(e, Json::Float(e) if *e <= 0.0)) {
                    self.warnings.push(format!(
                        "{at}.audio.{key}: {} is outside the kept part and is dropped",
                        getn(&p, "file").to_str()
                    ));
                    continue;
                }
                json::set(&mut o, "start", start);
                if let Some(e) = end {
                    json::set(&mut o, "end", e);
                }
                kept.push(Json::Obj(o));
            }
            json::set(&mut audio, key, Json::Arr(kept));
        }
        if let Some(Json::Arr(places)) = audio.iter().find(|(k, _)| k == "speech").map(|(_, v)| v.clone()) {
            // (the third is no time: how far the songs step back there)
            let place = |p: &Json| arr_of(Some(p)).iter().enumerate().map(|(i, v)| if i < 2 { moved(v) } else { v.clone() }).collect();
            let places = places.iter().map(|p| Json::Arr(place(p))).collect();
            json::set(&mut audio, "speech", Json::Arr(places));
        }
        json::set(out, "audio", Json::Obj(audio));
    }

    /// The title's mix and its fades, checked: full paths, times in seconds (what soundmix::Mix and Fade read)
    fn title_sound(&mut self, at: &str, t: &Json, audio: &Json, title: &mut Title) -> Result<()> {
        let mut good = true;
        let mut time = |b: &mut Self, w: &str, v: &Json| -> Result<Json> {
            match crate::soundmix::time_of(v) {
                Ok(x) => Ok(Json::Float(x)),
                Err(e) if e.kind == "ValueError" => {
                    b.err(w, &e.message);
                    good = false;
                    Ok(Json::Float(0.0))
                }
                Err(e) => Err(e),
            }
        };
        let said = |id: &str| vec![kv("title", Json::str(id))];
        let id = title.id.clone();
        let mut mix: Vec<(String, Json)> = vec![];
        for k in ["own_db", "denoise_db"] {
            if let Some(v) = audio.get(k) {
                mix.push(kv(k, v.clone()));
            }
        }
        if let Some(Json::Arr(places)) = audio.get("speech") {
            let mut out: Vec<Json> = vec![];
            for (j, p) in places.iter().enumerate() {
                let w = format!("{at}.audio.speech[{j}]");
                let p = arr_of(Some(p));
                let (a, b) = (time(self, &w, &p[0])?, time(self, &w, &p[1])?);
                if b.f() <= a.f() {
                    let text = format!("{w}: the end must be after the start.");
                    self.code(&w, &text, "piece_order", vec![kv("where", Json::str(&w))]);
                }
                let mut place = vec![a, b];
                if let Some(d) = p.get(2) {
                    place.push(time(self, &w, d)?);
                }
                out.push(Json::Arr(place));
            }
            mix.push(kv("speech", Json::Arr(out)));
        }
        for key in ["music", "voice"] {
            let mut out = vec![];
            for (j, p) in arr_of(audio.get(key)).iter().enumerate() {
                let w = format!("{at}.audio.{key}[{j}]");
                let mut o = items(p);
                let file = self.file(&format!("{w}.file"), &getn(p, "file"));
                json::set(&mut o, "file", file.map_or(Json::Null, Json::Str));
                for k in ["start", "end", "from", "to", "fade_in", "fade_out"] {
                    if let Some(v) = p.get(k) {
                        let v = time(self, &format!("{w}.{k}"), v)?;
                        json::set(&mut o, k, v);
                    }
                }
                let o = Json::Obj(o);
                let n = |k: &str| o.get(k).map(Json::f);
                for (first, last) in [("start", "end"), ("from", "to")] {
                    if n(last).is_some_and(|e| e <= n(first).unwrap_or(0.0)) {
                        let w = format!("{w}.{last}");
                        self.code(&w, &format!("{w}: the end must be after the start."), "piece_order", vec![kv("where", Json::str(&w))]);
                    }
                }
                out.push(o);
            }
            if !out.is_empty() {
                // (a picture held until Next has no time a song goes on in, as with the slideshow's own music; §510)
                if t.get("slideshow").and_then(|s| s.get("advance")).and_then(Json::as_str) == Some("manual") {
                    self.err(&format!("{at}.audio.{key}"), "a slideshow advanced by hand has no music or voice");
                }
                mix.push(kv(key, Json::Arr(out)));
            }
        }
        let clips = arr_of(t.get("clips"));
        if clips.iter().any(|c| c.get("own_db").is_some() || c.get("denoise_db").is_some()) {
            let own = |c: &Json| Json::Obj(items(c).into_iter().filter(|(k, _)| k == "own_db" || k == "denoise_db").collect());
            mix.push(kv("clips", Json::Arr(clips.iter().map(own).collect())));
        }
        if let Some(Json::Arr(on)) = audio.get("mix_tracks") {
            for (j, n) in on.iter().enumerate() {
                if n.f() < 1.0 || n.f() > title.audio_tracks.len() as f64 {
                    let more = [said(&id), vec![kv("n", n.clone())]].concat();
                    let text = format!("Title \"{id}\" has no sound track {}.", n.to_str());
                    self.code(&format!("{at}.audio.mix_tracks[{j}]"), &text, "mix_track_none", more);
                }
            }
            mix.push(kv("mix_tracks", Json::Arr(on.clone())));
        }
        let mut fade: Vec<(String, Json)> = vec![];
        if let Some(f) = t.get("fade") {
            for k in ["in", "out"] {
                if let Some(v) = f.get(k) {
                    let v = time(self, &format!("{at}.fade.{k}"), v)?;
                    if v.f() > 0.0 {
                        fade.push(kv(k, v));
                    }
                }
            }
            if !fade.is_empty() {
                fade.push(kv("what", get_or(f, "what", s("both"))));
            }
        }
        if !good {
            return Ok(());
        }
        let (mix, fade) = (Json::Obj(mix), Json::Obj(fade));
        let mixes = crate::soundmix::Mix::read(Some(&mix)).is_some();
        let f = crate::soundmix::Fade::read(Some(&fade));
        if title.audio_passthrough && (mixes || f.of_sound()) {
            let text = format!("Title \"{id}\": its sound is copied as it is, so nothing can be mixed into it. Choose AC-3 or LPCM without \"copy\".");
            self.code(&format!("{at}.audio"), &text, "mix_copied", said(&id));
        }
        if mixes {
            title.mix = mix;
        }
        title.fade = if f.fin + f.fout > 0.0 { fade } else { Json::Null };
        Ok(())
    }

    fn title_audio(&self, t: &Json) -> Json {
        let own = get_or(t, "audio", Json::Obj(vec![]));
        if self.disc_audio.is_empty() {
            return own;
        }
        let mut o = items(&own);
        let ownj = Json::Obj(o.clone());
        if truthy(&ownj, "passthrough") || getn(&ownj, "codec") == Json::str("dts") {
            return ownj;
        }
        let dflt = Json::Obj(self.disc_audio.clone());
        if let Some(codec) = dflt.get("codec") {
            let lpcm_keeps = *codec == Json::str("lpcm")
                && (py_eq(&getn(&ownj, "channels"), &Json::Int(6)) || has(&ownj, "bitrate"));
            if !has(&ownj, "codec") && !lpcm_keeps {
                json::set(&mut o, "codec", codec.clone());
            }
        }
        if let Some(l) = dflt.get("loudness") {
            if !has(&ownj, "loudness") {
                json::set(&mut o, "loudness", l.clone());
            }
        }
        Json::Obj(o)
    }

    fn title(&mut self, i: usize, t: &Json) -> Result<Title> {
        let at = format!("titles[{i}]");
        let t = if has(t, "in") || has(t, "out") {
            self.trimmed(&at, t)?
        } else {
            t.clone()
        };
        let t = &t;
        let mut chapters: Vec<f64> = Vec::new();
        let mut names: Vec<Json> = Vec::new();
        let mut breaks: Vec<Json> = Vec::new();
        let mut posters: Vec<Option<f64>> = Vec::new();
        let built = self.built_as();
        let most = chapter_limit(&built);
        let chs = arr_of(t.get("chapters"));
        if chs.len() as i64 > most {
            let extra = if built == "bluray" || built == "uhd" {
                String::new()
            } else {
                format!(" (a Blu-ray {BD_CHAPTERS})")
            };
            self.code(
                &format!("{at}.chapters"),
                &format!(
                    "{} chapters; {} title has at most {most}{extra}",
                    chs.len(),
                    format_name(&built)?
                ),
                "too_many_chapters",
                vec![kv("n", Json::Int(chs.len() as i64)), kv("max", Json::Int(most))],
            );
        }
        for (j, c) in chs.iter().enumerate() {
            let spec = if let Json::Obj(_) = c {
                c.clone()
            } else {
                Json::Obj(vec![kv("time", c.clone())])
            };
            let r = (|| -> Result<f64> {
                let Some(tm) = spec.get("time") else {
                    return raise("KeyError", "'time'");
                };
                parse_time(tm)
            })();
            match r {
                Ok(x) => chapters.push(x),
                Err(e) if e.kind == "ValueError" => {
                    self.err(&format!("{at}.chapters[{j}]"), &e.message);
                    continue;
                }
                Err(e) => return Err(e),
            }
            let p = match spec.get("poster") {
                Some(p) => match parse_time(p) {
                    Ok(x) => Some(x),
                    Err(e) if e.kind == "ValueError" => {
                        self.err(&format!("{at}.chapters[{j}]"), &e.message);
                        continue;
                    }
                    Err(e) => return Err(e),
                },
                None => None,
            };
            posters.push(p);
            let n = one_line_json(&getn(&spec, "name"));
            names.push(if n.truthy() { n } else { Json::Null });
            breaks.push(match getn(&spec, "name").as_str() {
                Some(x) => {
                    let two = crate::project::picture_label(x);
                    if two.contains('\n') { Json::Str(two) } else { Json::Null }
                }
                None => Json::Null,
            });
        }
        if chapters.is_empty() || chapters[0] != 0.0 {
            if !chapters.is_empty() && chapters.iter().cloned().fold(f64::INFINITY, py_min) > 0.0 {
                chapters.insert(0, 0.0);
                names.insert(0, Json::Null);
                breaks.insert(0, Json::Null);
                posters.insert(0, None);
            } else if chapters.is_empty() {
                chapters = vec![0.0];
                names = vec![Json::Null];
                breaks = vec![Json::Null];
                posters = vec![None];
            }
        }
        if chapters.windows(2).any(|w| w[1] <= w[0]) {
            self.code(
                &format!("{at}.chapters"),
                "chapter times must be strictly increasing",
                "chapters_order",
                vec![],
            );
        }
        let audio = self.title_audio(t);
        let codec = get_or(&audio, "codec", Json::str("ac3"));
        if !["ac3", "lpcm", "dts"].iter().any(|c| codec == Json::str(c)) {
            self.err(&format!("{at}.audio.codec"), "must be ac3, lpcm or dts");
        }
        let is_dts = codec == Json::str("dts");
        let is_lpcm = codec == Json::str("lpcm");
        let channels = get_or(&audio, "channels", Json::Int(if is_dts { 6 } else { 2 }));
        let six = py_eq(&channels, &Json::Int(6));
        let bitrate = if is_dts {
            if has(&audio, "bitrate") {
                self.warnings.push(format!(
                    "{at}.audio.bitrate is ignored for dts (the source's own rate)"
                ));
            }
            if getn(&audio, "passthrough") == Json::Bool(false) {
                self.err(
                    &format!("{at}.audio.passthrough"),
                    "DTS is copied from the sources; it cannot be encoded",
                );
            }
            Json::Int(1_536_000)
        } else {
            self.bitrate(
                &format!("{at}.audio.bitrate"),
                &get_or(&audio, "bitrate", Json::str(if six { "448k" } else { "192k" })),
                Json::Int(if six { 448_000 } else { 192_000 }),
            )?
        };
        if codec == Json::str("ac3") && !between(64_000, &bitrate, 448_000) {
            self.code(
                &format!("{at}.audio.bitrate"),
                "AC-3 bitrate must be between 64k and 448k",
                "ac3_bitrate_range",
                vec![],
            );
        }
        if is_lpcm && !py_eq(&channels, &Json::Int(2)) {
            self.err(
                &format!("{at}.audio.channels"),
                "5.1 needs AC-3; LPCM is stereo only",
            );
        } else if six && json_lt(&bitrate, &Json::Int(384_000)) {
            let k = match &bitrate {
                Json::Int(v) => py::floordiv(*v, 1000)?.to_string(),
                other => return raise("NotPorted", format!("{} // 1000", other.repr())),
            };
            self.warnings.push(format!(
                "{at}.audio.bitrate {k}k is low for 5.1 (384k or 448k recommended)"
            ));
        }
        if is_lpcm && has(&audio, "bitrate") {
            self.warnings
                .push(format!("{at}.audio.bitrate is ignored for lpcm (fixed 1536k)"));
        }
        let mut lpcm_bits = get_or(&audio, "lpcm_bits", Json::str("auto"));
        let mut dither = getn(&audio, "dither");
        let bits_ok = matches!(&lpcm_bits, Json::Str(s) if s == "auto")
            || (matches!(lpcm_bits, Json::Int(_) | Json::Float(_))
                && (py_eq(&lpcm_bits, &Json::Int(16)) || py_eq(&lpcm_bits, &Json::Int(24))));
        if !bits_ok {
            self.code(
                &format!("{at}.audio.lpcm_bits"),
                "must be auto, 16 or 24 (ffmpeg writes LPCM at 16 or 24 bits; a 20-bit source is kept whole at 24)",
                "lpcm_bits",
                vec![],
            );
            lpcm_bits = Json::str("auto");
        }
        if !matches!(dither, Json::Null) && !LPCM_DITHERS.iter().any(|x| dither == Json::str(x)) {
            self.code(
                &format!("{at}.audio.dither"),
                "must be triangular, triangular_hp, shibata or none",
                "dither",
                vec![],
            );
            dither = Json::Null;
        }
        for key in ["lpcm_bits", "dither"] {
            if has(&audio, key) && !is_lpcm {
                self.warnings.push(format!(
                    "{at}.audio.{key} is for lpcm; it is ignored for {}",
                    codec.to_str()
                ));
            }
        }
        let look = self.look(&at, t, &Look::default());
        let mut show: Option<Slideshow> = None;
        let mut clips: Vec<Clip> = Vec::new();
        let given = ["source", "slideshow", "clips"]
            .iter()
            .filter(|k| has(t, k))
            .count();
        if given > 1 {
            self.code(
                &at,
                "give one of source, slideshow or clips",
                "title_no_source",
                vec![],
            );
        }
        let source: Option<String>;
        if has(t, "clips") {
            for (j, c) in arr_of(t.get("clips")).iter().enumerate() {
                let cw = format!("{at}.clips[{j}]");
                let r = (|| -> Result<(f64, Option<f64>)> {
                    let start = parse_time(&get_or(c, "in", Json::Int(0)))?;
                    let end = match c.get("out") {
                        Some(v) => Some(parse_time(v)?),
                        None => None,
                    };
                    Ok((start, end))
                })();
                let (start, end) = match r {
                    Ok(x) => x,
                    Err(e) if e.kind == "ValueError" => {
                        self.err(&cw, &e.message);
                        (0.0, None)
                    }
                    Err(e) => return Err(e),
                };
                if let Some(e) = end {
                    if e <= start {
                        self.code(&format!("{cw}.out"), "must be after in", "out_before_in", vec![]);
                    }
                }
                let src = getn(c, "source");
                let mut clip = Clip {
                    source: self.file(&format!("{cw}.source"), &src),
                    start,
                    end,
                    duration: None,
                    hold: None,
                    fit: Json::Null,
                    transition: s("cut"),
                    transition_duration: 0.5,
                    look: self.look(&cw, c, &look),
                };
                if is_image(&str_of(&src)) {
                    if has(c, "in") || has(c, "out") {
                        self.err(&cw, "a still picture has no in or out; give its duration");
                    }
                    let hold = match parse_time(&get_or(c, "duration", Json::Float(STILL_DEFAULT))) {
                        Ok(x) => x,
                        Err(e) if e.kind == "ValueError" => {
                            self.err(&format!("{cw}.duration"), &e.message);
                            STILL_DEFAULT
                        }
                        Err(e) => return Err(e),
                    };
                    clip.hold = Some(hold);
                    if hold < 0.5 {
                        self.err(&format!("{cw}.duration"), "must be 0.5 s or more");
                    }
                    clip.start = 0.0;
                    clip.end = None;
                    clip.fit = getn(c, "fit");
                } else if has(c, "duration") || has(c, "fit") {
                    self.err(
                        &cw,
                        "duration and fit are for still pictures; a video is trimmed with in and out",
                    );
                }
                clip.transition = get_or(c, "transition", s("cut"));
                clip.transition_duration = float(&get_or(c, "transition_duration", Json::Float(0.5)))?;
                clips.push(clip);
            }
            source = match clips.first() {
                Some(c) => c.source.clone(),
                None => return raise("IndexError", "list index out of range"),
            };
            if has(t, "audio_tracks") {
                self.err(
                    &format!("{at}.audio_tracks"),
                    "a title made of clips uses the clips' own sound (one track)",
                );
            }
            if truthy(&audio, "passthrough") || is_dts {
                let w = if truthy(&audio, "passthrough") {
                    format!("{at}.audio.passthrough")
                } else {
                    format!("{at}.audio.codec")
                };
                self.err(
                    &w,
                    "clips are joined, so their sound is encoded again (AC-3 or LPCM)",
                );
            }
        } else if has(t, "slideshow") {
            let mut sh = self.slideshow(&at, &getn(t, "slideshow"))?;
            let mut tdisc = self.disc().clone();
            let ta = getn(t, "aspect");
            if ta.truthy() {
                tdisc.aspect = str_of(&ta);
            }
            source = Some(self.host.slideshow_path(&self.base, &sh, &tdisc));
            sh.auto_chapters = !has(t, "chapters");
            if !has(t, "chapters") {
                chapters = sh.chapter_times();
                names = vec![Json::Null; chapters.len()];
                posters = vec![None; chapters.len()];
            }
            show = Some(sh);
        } else if has(t, "source") {
            source = self.file(&format!("{at}.source"), &getn(t, "source"));
        } else {
            source = None;
            let msg = format!(
                "title {} has no recording yet: add its video",
                getn(t, "id").repr()
            );
            if self.check_files && !self.slots {
                self.code(
                    &format!("{at}.source"),
                    &msg,
                    "no_recording",
                    vec![kv("title", getn(t, "id"))],
                );
            } else {
                self.warnings.push(msg);
            }
        }
        if !clips.is_empty() && !has(t, "chapters") {
            chapters = (0..clips.len()).map(|k| k as f64).collect();
            names = vec![Json::Null; clips.len()];
            posters = vec![None; clips.len()];
        }
        let tracks: Vec<AudioTrack> = if has(t, "audio_tracks") {
            let mut tracks = Vec::new();
            for (j, a) in arr_of(t.get("audio_tracks")).iter().enumerate() {
                let src = if truthy(a, "source") {
                    self.file(&format!("{at}.audio_tracks[{j}].source"), &getn(a, "source"))
                } else {
                    source.clone()
                };
                tracks.push(AudioTrack {
                    source: src,
                    stream: get_or(a, "stream", Json::Int(0)),
                    lang: getn(a, "lang"),
                    default: truthy(a, "default"),
                });
            }
            if tracks.iter().filter(|a| a.default).count() > 1 {
                self.code(
                    &format!("{at}.audio_tracks"),
                    "only one audio track can be the default",
                    "one_default_audio",
                    vec![],
                );
            }
            let most = audio_track_limit(&built);
            if tracks.len() as i64 > most {
                let extra = if built == "bluray" || built == "uhd" {
                    String::new()
                } else {
                    format!(" (a Blu-ray {BD_AUDIO_TRACKS})")
                };
                self.code(
                    &format!("{at}.audio_tracks"),
                    &format!(
                        "{} audio tracks; {} title has at most {most}{extra}",
                        tracks.len(),
                        format_name(&built)?
                    ),
                    "too_many_audio_tracks",
                    vec![
                        kv("n", Json::Int(tracks.len() as i64)),
                        kv("max", Json::Int(most)),
                    ],
                );
            }
            tracks
        } else {
            vec![AudioTrack {
                source: source.clone(),
                stream: Json::Int(0),
                lang: getn(&audio, "lang"),
                default: false,
            }]
        };
        let mut subs = Vec::new();
        for (j, sub) in arr_of(t.get("subtitles")).iter().enumerate() {
            let file = self.file(&format!("{at}.subtitles[{j}].file"), &getn(sub, "file"));
            let offset = self.subtitle_offset(
                &format!("{at}.subtitles[{j}].offset"),
                &get_or(sub, "offset", Json::Int(0)),
            );
            subs.push(SubtitleTrack {
                file,
                lang: getn(sub, "lang"),
                default: truthy(sub, "default"),
                position: get_or(sub, "position", s("bottom")),
                color: getn(sub, "color"),
                offset,
                forced: truthy(sub, "forced"),
                style: if truthy(sub, "style") {
                    getn(sub, "style")
                } else {
                    Json::Null
                },
                // 2.0 reopen
                stream: sub.get("stream").filter(|n| matches!(n, Json::Int(_))).map(|n| n.f() as i64),
                palette: arr_of(sub.get("palette")).iter().map(str_of).collect(),
                pictures: getn(sub, "pictures"),
            });
            self.picture_subtitle(&format!("{at}.subtitles[{j}]"), sub);
        }
        let frame_h = self.disc().height();
        for (j, sub) in subs.iter().enumerate() {
            let m = sub.style.get("margin");
            if let Some(m) = m.filter(|m| matches!(m, Json::Int(_) | Json::Big(_))) {
                if ge(m, &Json::Int(frame_h)) {
                    self.code(
                        &format!("{at}.subtitles[{j}].style.margin"),
                        &format!(
                            "must be less than the frame's height ({frame_h}): the lines would be off the picture"
                        ),
                        "subtitle_margin",
                        vec![kv("h", Json::Int(frame_h))],
                    );
                }
            }
        }
        if subs.iter().filter(|x| x.default).count() > 1 {
            self.code(
                &format!("{at}.subtitles"),
                "only one subtitle track can be the default",
                "one_default_subtitle",
                vec![],
            );
        }
        let name = one_line_json(&getn(t, "name"));
        let id = str_of(&getn(t, "id"));
        let video_bitrate = if has(t, "video_bitrate") {
            self.bitrate(
                &format!("{at}.video_bitrate"),
                &getn(t, "video_bitrate"),
                Json::Null,
            )?
        } else {
            Json::Null
        };
        let picture = self.file(&format!("{at}.picture"), &getn(t, "picture"));
        let prohibit = self.prohibit(&at, t);
        let loudness = match audio.get("loudness") {
            Some(v) if !matches!(v, Json::Null) => Some(float(v)?),
            _ => None,
        };
        let mut title = Title {
            id: id.clone(),
            name: if name.truthy() { name } else { Json::str(&id) },
            source: source.clone(),
            chapters,
            audio_codec: codec.clone(),
            audio_bitrate: bitrate.clone(),
            audio_channels: channels.clone(),
            audio_channels_given: has(&audio, "channels"),
            end_action: str_of(&get_or(t, "end_action", s("stop"))),
            number: 0,
            audio_tracks: tracks.clone(),
            subtitles: subs,
            aspect: opt_str(&getn(t, "aspect")),
            titleset: 1,
            global_number: 0,
            remote_menu: opt_str(&getn(t, "remote_menu")),
            slideshow: show.clone(),
            video_bitrate,
            web_quality: getn(t, "web_quality"),
            audio_passthrough: truthy(&audio, "passthrough") || is_dts,
            chapter_names: names,
            chapter_breaks: breaks,
            chapter_posters: posters,
            scan: get_or(t, "scan", s("auto")),
            transcode: get_or(t, "transcode", Json::Bool(true)),
            auto: false,
            picture,
            clips: clips.clone(),
            clip_chapters: !clips.is_empty() && !has(t, "chapters"),
            captions: None,
            captions_offset: 0.0,
            prohibit,
            angles: vec![],
            buttons: vec![],
            button_highlight: s(DEFAULT_HIGHLIGHT),
            button_select: s(DEFAULT_SELECT),
            fit: get_or(t, "fit", s("fit")),
            background_color: getn(t, "background_color"),
            audio_delay: int(&get_or(&audio, "delay_ms", Json::Int(0)))?,
            audio_gain: float(&get_or(&audio, "gain_db", Json::Int(0)))?,
            loudness,
            loudness_from_disc: !has(&get_or(t, "audio", Json::Obj(vec![])), "loudness"),
            tone_map: get_or(t, "tone_map", Json::Bool(true)),
            lpcm_bits,
            dither,
            // step 8f (DECISIONS §423): set by a build
            video_mode: None,
            bd_copy: false,
            bd_headers: false,
            dts_hd: vec![],
            audio_peak_bps: Json::Int(0),
            lpcm_depth: 16,
            lpcm_dither: None,
            look,
            mix: Json::Null,
            fade: Json::Null,
            angle_looks: vec![],
            overlays: self.overlays(&at, t)?,
            avchd_video: opt_str(&getn(t, "avchd_video")),
            bd_video: None,
            bd_max_bps: None,
            dynamic_range: opt_str(&getn(t, "dynamic_range")),
            uhd: None,
            // 2.0 reopen
            ready: vec![],
        };
        self.title_sound(&at, t, &audio, &mut title)?;
        let changed: Vec<&str> = ["delay_ms", "gain_db", "loudness"]
            .into_iter()
            .filter(|k| truthy(&audio, k))
            .collect();
        if !changed.is_empty() && title.audio_passthrough {
            self.code(
                &format!("{at}.audio.{}", changed[0]),
                "the sound is copied as it is (passthrough or DTS), so it cannot be moved or made louder",
                "sound_copied",
                vec![],
            );
        }
        if show.is_some() && (has(t, "fit") || has(t, "background_color")) {
            let w = if has(t, "fit") {
                format!("{at}.fit")
            } else {
                format!("{at}.background_color")
            };
            self.err(&w, "a slideshow has its own fit and background_color");
        }
        if has(t, "angles") {
            let mut angles = Vec::new();
            for (j, a) in arr_of(t.get("angles")).iter().enumerate() {
                angles.push(self.file(&format!("{at}.angles[{j}]"), a));
            }
            title.angles = angles;
            title.angle_looks = arr_of(t.get("angle_looks"))
                .iter()
                .take(title.angles.len())
                .enumerate()
                .map(|(j, l)| self.look(&format!("{at}.angle_looks[{j}]"), l, &title.look))
                .collect();
            if !clips.is_empty() || show.is_some() {
                self.err(
                    &format!("{at}.angles"),
                    "angles are for a title from one video file",
                );
            }
            if !get_or(t, "transcode", Json::Bool(true)).truthy() {
                self.err(
                    &format!("{at}.angles"),
                    "angles are encoded to line up; the picture cannot be used as it is (transcode: false)",
                );
            }
            let built = self.built_as();
            let most = angle_limit(&built);
            let n = title.angles.len() as i64;
            if n > most {
                self.code(
                    &format!("{at}.angles"),
                    &format!(
                        "{n} angles besides the source; {} title has at most {most} ({} with the source)",
                        format_name(&built)?,
                        most + 1
                    ),
                    "too_many_angles",
                    vec![kv("n", Json::Int(n)), kv("max", Json::Int(most))],
                );
            }
        }
        if has(t, "buttons") {
            self.title_buttons(&at, t, &mut title)?;
        }
        if has(t, "captions") {
            let c = getn(t, "captions");
            let cap = if let Json::Obj(_) = c {
                c.clone()
            } else {
                Json::Obj(vec![kv("file", c.clone())])
            };
            let Some(f) = cap.get("file") else {
                return raise("KeyError", "'file'");
            };
            title.captions = self.file(&format!("{at}.captions"), &f.clone());
            title.captions_offset = self.subtitle_offset(
                &format!("{at}.captions.offset"),
                &get_or(&cap, "offset", Json::Int(0)),
            );
            if self.disc().standard != "NTSC" {
                self.code(
                    &format!("{at}.captions"),
                    "line-21 closed captions are for NTSC discs",
                    "captions_ntsc",
                    vec![],
                );
            }
        }
        if title.picture.as_deref().is_some_and(|p| !p.is_empty()) && (!clips.is_empty() || show.is_some()) {
            self.err(
                &format!("{at}.picture"),
                "a picture is for a title from a sound file",
            );
        }
        if !title.transcode.truthy() {
            // (2.0 reopen: joined parts of a disc's title are used as they are on a Blu-ray)
            let parts = !clips.is_empty() && self.built_as() == "bluray" && clips.iter().all(|c| {
                c.source.as_deref().is_some_and(|x| !crate::reopen::ready::companions(x).is_empty())
            });
            if (!clips.is_empty() && !parts) || show.is_some() {
                self.err(
                    &format!("{at}.transcode"),
                    "only a title from one video file can use its picture as it is",
                );
            }
            for key in ["video_bitrate", "scan"] {
                if has(t, key) {
                    self.err(
                        &format!("{at}.{key}"),
                        "the picture is not encoded (transcode: false)",
                    );
                }
            }
        }
        if (title.scan == s("pulldown") || title.scan == s("ivtc")) && self.disc().standard != "NTSC" {
            self.code(
                &format!("{at}.scan"),
                "3:2 pulldown is for NTSC discs (PAL plays film at 25 fps)",
                "pulldown_ntsc",
                vec![],
            );
        }
        if !matches!(title.video_bitrate, Json::Null) && !between(1_000_000, &title.video_bitrate, 8_000_000)
        {
            self.code(
                &format!("{at}.video_bitrate"),
                "must be between 1M and 8M",
                "video_bitrate_range",
                vec![],
            );
        }
        if title.audio_passthrough && is_lpcm {
            self.err(
                &format!("{at}.audio.passthrough"),
                "only AC-3 or DTS audio can be copied unchanged",
            );
        }
        let bps = title.audio_bps();
        if json_lt(&Json::Int(8_800_000), &bps) {
            self.err(
                &format!("{at}.audio_tracks"),
                &format!(
                    "{} {} tracks need {:.2} Mbit/s; DVD allows 9.8 Mbit/s in total and video needs at least 1",
                    tracks.len(),
                    codec.to_str(),
                    py::to_float(&bps)? / 1e6
                ),
            );
        }
        Ok(title)
    }

    fn title_buttons(&mut self, at: &str, t: &Json, title: &mut Title) -> Result<()> {
        let colours = get_or(t, "button_colors", Json::Obj(vec![]));
        title.button_highlight = get_or(&colours, "highlight", self.themed("highlight_color"));
        title.button_select = get_or(&colours, "select", self.themed("select_color"));
        let mut ids: Vec<Json> = Vec::new();
        let (w, h) = (self.disc().width(), self.disc().height());
        for (j, b) in arr_of(t.get("buttons")).iter().enumerate() {
            let bw = format!("{at}.buttons[{j}]");
            let r = (|| -> Result<(f64, Option<f64>)> {
                let Some(st) = b.get("start") else {
                    return raise("KeyError", "'start'");
                };
                let start = parse_time(st)?;
                let end = match b.get("end") {
                    Some(v) if !matches!(v, Json::Null) => Some(parse_time(v)?),
                    _ => None,
                };
                Ok((start, end))
            })();
            let (start, end) = match r {
                Ok(x) => x,
                Err(e) if e.kind == "ValueError" => {
                    self.err(&bw, &e.message);
                    continue;
                }
                Err(e) => return Err(e),
            };
            if end.is_some_and(|e| e <= start) {
                self.code(
                    &format!("{bw}.end"),
                    "must be after start",
                    "end_before_start",
                    vec![],
                );
            }
            let id = getn(b, "id");
            if ids.iter().any(|x| py_eq(x, &id)) {
                self.err(
                    &format!("{bw}.id"),
                    &format!("another button of the title is {}", id.repr()),
                );
            }
            ids.push(id.clone());
            let (x, y, bwid, bh) = (getn(b, "x"), getn(b, "y"), getn(b, "width"), getn(b, "height"));
            if json_lt(&Json::Int(w), &add(&x, &bwid)?) || json_lt(&Json::Int(h), &add(&y, &bh)?) {
                self.err(
                    &bw,
                    &format!(
                        "the button ({}, {}, {} x {}) is not inside the {w} x {h} picture",
                        x.to_str(),
                        y.to_str(),
                        bwid.to_str(),
                        bh.to_str()
                    ),
                );
            }
            title.buttons.push(TitleButton {
                id,
                start,
                end,
                x,
                y,
                width: bwid,
                height: bh,
                action: str_of(&getn(b, "action")),
            });
        }
        if !title.subtitles.is_empty() {
            self.err(
                &format!("{at}.buttons"),
                "a title with buttons over its picture cannot have subtitles yet: the player lights the buttons in the subtitle stream it shows",
            );
        }
        let shown: Vec<crate::project::Shown> = title
            .buttons
            .iter()
            .map(|b| crate::project::Shown {
                start: b.start,
                end: b.end,
            })
            .collect();
        for (a, b) in crate::project::button_stretches(&shown) {
            let n = title
                .buttons
                .iter()
                .filter(|x| x.start <= a && (x.end.is_none() || b.is_some_and(|b| x.end.unwrap() >= b)))
                .count();
            if n > 36 {
                self.err(
                    &format!("{at}.buttons"),
                    &format!("{n} buttons at {a:.3} s (at most 36 at a time)"),
                );
            }
        }
        let mut times: Vec<f64> = crate::project::button_times(&shown);
        for &c in &title.chapters {
            if c > 0.0 && !times.contains(&c) {
                times.push(c);
            }
        }
        times.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
        times.dedup();
        for w2 in times.windows(2) {
            if w2[1] - w2[0] < MIN_BUTTON_GAP {
                self.err(
                    &format!("{at}.buttons"),
                    &format!(
                        "buttons appear or go at {:.3} s and {:.3} s, with a chapter or each other: leave at least {} s between them (a DVD changes its buttons once a VOBU, about half a second)",
                        w2[0],
                        w2[1],
                        py::float_repr(MIN_BUTTON_GAP)
                    ),
                );
                break;
            }
        }
        Ok(())
    }

    fn slideshow(&mut self, at: &str, spec: &Json) -> Result<Slideshow> {
        let own_pz = |sl: &Json| -> Json {
            match sl.get("pan_zoom") {
                None => Json::Null,
                Some(p @ Json::Obj(_)) => p.clone(),
                Some(p) => Json::Bool(p.truthy()),
            }
        };
        let slides_data = arr_of(spec.get("slides"));
        let mut slides = Vec::new();
        for (j, sl) in slides_data.iter().enumerate() {
            let image = self.file(&format!("{at}.slideshow.slides[{j}].image"), &getn(sl, "image"));
            slides.push(Slide {
                image,
                duration: float(&get_or(sl, "duration", Json::Int(5)))?,
                fit: getn(sl, "fit"),
                transition: getn(sl, "transition"),
                transition_duration: getn(sl, "transition_duration"),
                pan_zoom: own_pz(sl),
            });
        }
        let transition = get_or(spec, "transition", s("crossfade"));
        let transition_duration = float(&get_or(spec, "transition_duration", Json::Float(1.0)))?;
        let pan_zoom = match spec.get("pan_zoom") {
            Some(p @ Json::Obj(_)) => p.clone(),
            other => Json::Bool(other.is_some_and(Json::truthy)),
        };
        let audio_fade = float(&get_or(spec, "audio_fade", Json::Float(2.0)))?;
        let audio = match spec.get("audio") {
            Some(Json::Arr(list)) => {
                let mut out = Vec::new();
                for (j, a) in list.iter().enumerate() {
                    out.push(os(&self.file(&format!("{at}.slideshow.audio[{j}]"), a)));
                }
                Json::Arr(out)
            }
            other => os(&self.file(&format!("{at}.slideshow.audio"), other.unwrap_or(&Json::Null))),
        };
        let mut show = Slideshow {
            slides,
            transition,
            transition_duration,
            pan_zoom,
            audio_fade,
            audio,
            background_color: get_or(spec, "background_color", s("#000000")),
            fit: get_or(spec, "fit", s("fit")),
            fit_to_audio: truthy(spec, "fit_to_audio"),
            advance: get_or(spec, "advance", s("auto")),
            auto_chapters: true,
            music_length: Json::Null,
        };
        if show.advance == s("manual") {
            if !show.music().is_empty() {
                self.err(
                    &format!("{at}.slideshow.audio"),
                    "a slideshow advanced by hand has no music",
                );
            }
            let none = s("none");
            if get_or(spec, "transition", none.clone()) != none
                || slides_data
                    .iter()
                    .any(|sl| get_or(sl, "transition", none.clone()) != none)
            {
                self.err(
                    &format!("{at}.slideshow.transition"),
                    "a slideshow advanced by hand changes pictures with cuts",
                );
            }
            show.transition = none;
            let secs = float(&get_or(spec, "manual_seconds", Json::Float(MANUAL_SECONDS)))?;
            for sl in show.slides.iter_mut() {
                sl.duration = secs;
                sl.transition = Json::Null;
            }
        } else if has(spec, "manual_seconds") {
            self.err(
                &format!("{at}.slideshow.manual_seconds"),
                "is for a slideshow advanced by hand (advance manual)",
            );
        }
        if show.fit_to_audio && show.music().is_empty() {
            self.err(&format!("{at}.slideshow.fit_to_audio"), "needs music (audio)");
        }
        let fade = show.fade();
        if fade != 0.0 && !show.fit_to_audio && show.slides.iter().any(|sl| sl.duration <= fade) {
            self.err(
                &format!("{at}.slideshow.transition_duration"),
                "every slide must be longer than the cross-fade",
            );
        }
        Ok(show)
    }

    // -- menus -------------------------------------------------------------------

    fn transform(spec: &Json) -> Result<(f64, Json)> {
        let r = getn(spec, "rotate");
        let r = if r.truthy() { float(&r)? } else { 0.0 };
        Ok((py_mod(r, 360.0), getn(spec, "flip")))
    }

    fn style(&mut self, at: &str, spec: &Json) -> Result<Style> {
        let font = self.file(&format!("{at}.font"), &getn(spec, "font"));
        let ls = getn(spec, "letter_spacing");
        let (rotate, flip) = Self::transform(spec)?;
        let glow = match spec.get("glow") {
            Some(g @ Json::Obj(_)) => Some(Glow {
                color: str_of(&getn(g, "color")),
                size: float(&get_or(g, "size", Json::Int(16)))?,
                strength: float(&get_or(g, "strength", Json::Int(1)))?,
            }),
            _ => None,
        };
        Ok(Style {
            font,
            outline: getn(spec, "outline"),
            outline_width: get_or(spec, "outline_width", Json::Int(2)),
            shadow: getn(spec, "shadow"),
            shadow_offset: get_or(spec, "shadow_offset", Json::Int(3)),
            shadow_blur: float(&get_or(spec, "shadow_blur", Json::Int(0)))?,
            glow,
            gradient: arr_of(spec.get("gradient")).iter().map(str_of).collect(),
            bold: get_or(spec, "bold", Json::Bool(false)).truthy(),
            italic: get_or(spec, "italic", Json::Bool(false)).truthy(),
            letter_spacing: int(&if ls.truthy() { ls } else { Json::Int(0) })?,
            kerning: get_or(spec, "kerning", Json::Bool(true)) != Json::Bool(false),
            rotate,
            flip,
        })
    }

    fn animate(&mut self, at: &str, spec: &Json, scales: bool) -> Result<Option<Animate>> {
        if !spec.truthy() {
            return Ok(None);
        }
        if has(spec, "keys") {
            return self.key_frames(at, spec);
        }
        if has(spec, "scale") && !scales {
            self.err(
                &format!("{at}.scale"),
                "a text moves and fades in; only a picture grows",
            );
        }
        let a = Animate {
            start: float(&get_or(spec, "start", Json::Int(0)))?,
            duration: float(&get_or(spec, "duration", Json::Int(1)))?,
            dx: int(&get_or(spec, "dx", Json::Int(0)))?,
            dy: int(&get_or(spec, "dy", Json::Int(0)))?,
            scale: float(&get_or(spec, "scale", Json::Int(1)))?,
            fade: truthy(spec, "fade"),
            keys: None,
        };
        if py_eq(&a.dx, &Json::Int(0)) && py_eq(&a.dy, &Json::Int(0)) && a.scale == 1.0 && !a.fade {
            self.warnings
                .push(format!("{at}: it neither moves, grows nor fades in"));
            return Ok(None);
        }
        Ok(Some(a))
    }

    fn key_frames(&mut self, at: &str, spec: &Json) -> Result<Option<Animate>> {
        let mut others: Vec<String> = items(spec)
            .into_iter()
            .map(|(k, _)| k)
            .filter(|k| k != "keys")
            .collect();
        others.sort();
        if !others.is_empty() {
            self.code(
                &format!("{at}.keys"),
                &format!(
                    "key frames say everything themselves: not with {}",
                    others.join(", ")
                ),
                "keys_and_more",
                vec![],
            );
            return Ok(None);
        }
        let mut keys = Vec::new();
        for k in arr_of(spec.get("keys")) {
            keys.push((
                float(&get_or(&k, "t", Json::Int(0)))?,
                int(&get_or(&k, "dx", Json::Int(0)))?,
                int(&get_or(&k, "dy", Json::Int(0)))?,
                float(&get_or(&k, "opacity", Json::Int(1)))?,
            ));
        }
        if keys.len() < 2 {
            self.code(
                &format!("{at}.keys"),
                "key frames need at least two (where it starts and where it goes)",
                "keys_too_few",
                vec![],
            );
            return Ok(None);
        }
        if keys.windows(2).any(|w| w[1].0 <= w[0].0) {
            self.code(
                &format!("{at}.keys"),
                "each key frame's time (t) must be later than the one before it",
                "keys_order",
                vec![],
            );
            return Ok(None);
        }
        let first = &keys[0];
        if keys
            .iter()
            .all(|k| py_eq(&k.1, &first.1) && py_eq(&k.2, &first.2) && k.3 == first.3)
        {
            self.warnings
                .push(format!("{at}: its key frames neither move nor fade it"));
            return Ok(None);
        }
        let start = keys[0].0;
        let duration = keys[keys.len() - 1].0 - keys[0].0;
        Ok(Some(Animate {
            start,
            duration,
            dx: Json::Int(0),
            dy: Json::Int(0),
            scale: 1.0,
            fade: false,
            keys: Some(keys),
        }))
    }

    /// A title's or a clip's own picture, over `under` (2.0, DECISIONS §492).
    fn look(&mut self, at: &str, spec: &Json, under: &Look) -> Look {
        self.adjust(&format!("{at}.adjust"), &getn(spec, "adjust"));
        let look = under.over(spec);
        if has(spec, "rotate") && getn(spec, "rotate").f() % 90.0 != 0.0 {
            self.code(
                &format!("{at}.rotate"),
                "a title's picture turns by 90, 180 or 270 degrees",
                "picture_turn",
                vec![],
            );
        }
        look
    }

    /// Text and pictures over a title (2.0, DECISIONS §492); hidden ones are
    /// looked at and left out.
    fn overlays(&mut self, title: &str, t: &Json) -> Result<Vec<TitleOverlay>> {
        let mut out = vec![];
        let (grid, wide, font) = (self.disc().height(), self.disc().aspect.clone(), self.disc().font.clone());
        let aspect = opt_str(&getn(t, "aspect")).filter(|a| !a.is_empty()).unwrap_or(wide);
        for (j, o) in arr_of(t.get("overlays")).iter().enumerate() {
            let at = format!("{title}.overlays[{}]", o.get("_at").map_or(j as i64, |x| x.f() as i64));
            if has(o, "text") == has(o, "file") {
                self.code(&at, "give a text or a picture (text or file), one of the two", "overlay_what", vec![]);
                continue;
            }
            let mut time = |k: &str| match o.get(k) {
                None | Some(Json::Null) => None,
                // (a trimmed title's are numbers, before 0 too)
                Some(v @ (Json::Float(_) | Json::Int(_))) => Some(v.f()),
                Some(v) => match parse_time(v) {
                    Ok(x) => Some(x),
                    Err(e) => {
                        self.err(&format!("{at}.{k}"), &e.message);
                        None
                    }
                },
            };
            let (start, end) = (time("start").unwrap_or(0.0), time("end"));
            if end.is_some_and(|e| e <= start) {
                self.code(&format!("{at}.end"), "it ends before it starts", "overlay_time", vec![]);
            }
            let (x, y) = (getn(o, "x"), getn(o, "y"));
            let what = if has(o, "text") {
                let style = self.style(&at, o)?;
                What::Text(Text {
                    text: whole_json(&getn(o, "text")),
                    x,
                    y,
                    size: get_or(o, "size", Json::Int(30)),
                    color: get_or(o, "color", s("#FFFFFF")),
                    style,
                    align: get_or(o, "align", s("left")),
                    line_spacing: get_or(o, "line_spacing", Json::Int(0)),
                    page: Json::Int(0),
                    width: getn(o, "width"),
                    height: getn(o, "height"),
                    vertical: truthy(o, "vertical"),
                    underline: truthy(o, "underline"),
                    strikethrough: truthy(o, "strikethrough"),
                    animate: None,
                })
            } else {
                let (rotate, flip) = Self::transform(o)?;
                if !has(o, "w") {
                    self.code(&format!("{at}.w"), "a picture over a title needs its width", "overlay_width", vec![]);
                }
                What::Picture(Picture {
                    file: self.file(&format!("{at}.file"), &getn(o, "file")),
                    x,
                    y,
                    w: getn(o, "w"),
                    h: getn(o, "h"),
                    opacity: Json::Int(1),
                    rotate,
                    flip,
                    page: Json::Int(0),
                    adjust: self.adjust(&format!("{at}.adjust"), &getn(o, "adjust")),
                    animate: None,
                })
            };
            if truthy(o, "hidden") {
                continue;
            }
            let num = |k: &str, d: f64| o.get(k).map_or(d, Json::f);
            out.push(TitleOverlay {
                what,
                start,
                end,
                fade_in: num("fade_in", 0.0),
                fade_out: num("fade_out", 0.0),
                opacity: num("opacity", 1.0),
                font: font.clone(),
                grid,
                aspect: aspect.clone(),
                at,
            });
        }
        Ok(out)
    }

    fn adjust(&mut self, at: &str, spec: &Json) -> Option<Adjust> {
        if !spec.truthy() {
            return None;
        }
        let crop = getn(spec, "crop");
        let mut c = None;
        if crop.truthy() {
            let (x, y, w, h) = (
                getn(&crop, "x"),
                getn(&crop, "y"),
                getn(&crop, "w"),
                getn(&crop, "h"),
            );
            if x.f() + w.f() > 1.0001 || y.f() + h.f() > 1.0001 {
                self.err(
                    &format!("{at}.crop"),
                    "the crop goes past the picture's edge (x + w and y + h are at most 1)",
                );
            }
            let all = vec![x, y, w, h];
            let whole = [0, 0, 1, 1]
                .iter()
                .zip(&all)
                .all(|(a, b)| py_eq(&Json::Int(*a), b));
            c = if whole { None } else { Some(all) };
        }
        let a = Adjust {
            crop: c,
            brightness: get_or(spec, "brightness", Json::Float(0.0)),
            contrast: get_or(spec, "contrast", Json::Float(1.0)),
            saturation: get_or(spec, "saturation", Json::Float(1.0)),
            warmth: get_or(spec, "warmth", Json::Float(0.0)).f(),
            tint: get_or(spec, "tint", Json::Float(0.0)).f(),
            blur: get_or(spec, "blur", Json::Float(0.0)).f(),
            fade: {
                let f = getn(spec, "fade");
                ["left", "right", "up", "down"].map(|k| get_or(&f, k, Json::Float(0.0)).f())
            },
        };
        let plain = a.crop.is_none()
            && py_eq(&a.brightness, &Json::Float(0.0))
            && py_eq(&a.contrast, &Json::Float(1.0))
            && py_eq(&a.saturation, &Json::Float(1.0))
            && a.warmth == 0.0
            && a.tint == 0.0
            && a.blur == 0.0
            && !a.fades();
        if plain {
            None
        } else {
            Some(a)
        }
    }

    fn highlight_area(&mut self, at: &str, spec: &Json) -> Option<HighlightArea> {
        let kind = getn(spec, "highlight");
        let area = getn(spec, "highlight_area");
        if kind == s("underline") && truthy(spec, "image") {
            self.err(
                &format!("{at}.highlight"),
                "\"underline\" is for text buttons; an image button has \"frame\", \"shape\" or \"drawn\"",
            );
        }
        for own in ["text", "text_frame"] {
            if kind == s(own) && truthy(spec, "image") {
                let why = format!("\"{own}\" is for text buttons; an image button has \"frame\", \"shape\" or \"drawn\"");
                self.err(&format!("{at}.highlight"), &why);
            }
        }
        if matches!(area, Json::Null) {
            if kind == s("drawn") {
                self.err(
                    &format!("{at}.highlight_area"),
                    "a \"drawn\" highlight needs its highlight_area (x, y, w, h)",
                );
            }
            return None;
        }
        if !matches!(kind, Json::Null) && kind != s("drawn") {
            self.err(
                &format!("{at}.highlight_area"),
                &format!(
                    "only for a \"drawn\" highlight (this button's is {})",
                    kind.repr()
                ),
            );
            return None;
        }
        if truthy(spec, "highlight_image") {
            self.err(
                &format!("{at}.highlight_area"),
                "a button has a highlight picture or a drawn highlight, not both",
            );
            return None;
        }
        let a = HighlightArea {
            x: getn(&area, "x"),
            y: getn(&area, "y"),
            w: getn(&area, "w"),
            h: getn(&area, "h"),
            form: get_or(&area, "form", s("rectangle")),
            filled: get_or(&area, "filled", Json::Bool(true)),
        };
        let (dw, dh) = (self.disc().width(), self.disc().height());
        let past =
            |p: &Json, q: &Json, lim: i64| add(p, q).map(|v| json_lt(&Json::Int(lim), &v)).unwrap_or(false);
        if past(&a.x, &a.w, dw) || past(&a.y, &a.h, dh) {
            self.err(
                &format!("{at}.highlight_area"),
                &format!(
                    "({}x{} at {},{}) runs off the {dw}x{dh} menu",
                    a.w.to_str(),
                    a.h.to_str(),
                    a.x.to_str(),
                    a.y.to_str()
                ),
            );
        }
        Some(a)
    }

    fn thumbnail(&mut self, at: &str, button: &Button, spec: &Json) -> Result<Option<Thumb>> {
        let a = action(&button.action)?;
        let title = if a.kind == "title" || a.kind == "chapter" {
            let tid = a.target.clone().unwrap_or_default();
            self.titles.iter().find(|t| t.id == tid).cloned()
        } else {
            None
        };
        let Some(title) = title else {
            self.err(at, "a thumbnail needs a title:... or chapter:... action");
            return Ok(None);
        };
        let num = if a.num.truthy() { small(&a.num)? } else { 1 };
        let chapter = num - 1;
        if chapter >= title.chapters.len() as i64 {
            return Ok(None);
        }
        let offset = float(&get_or(spec, "offset", Json::Float(self.disc().thumbnail_offset)))?;
        let mut follows = None;
        let time = if has(spec, "time") {
            match parse_time(&getn(spec, "time")) {
                Ok(x) => x,
                Err(e) if e.kind == "ValueError" => {
                    self.err(&format!("{at}.time"), &e.message);
                    chapter_at(&title.chapters, chapter)?
                }
                Err(e) => return Err(e),
            }
        } else {
            follows = Some(chapter);
            thumb_at(&title.chapters, chapter, offset, None)?
        };
        let mask_image = self.file(&format!("{at}.mask_image"), &getn(spec, "mask_image"));
        if mask_image.is_some() && truthy(spec, "animated") {
            self.err(
                &format!("{at}.mask_image"),
                "a picture mask is for a still thumbnail (an animated one takes mask rounded or ellipse)",
            );
        }
        let mask = getn(spec, "mask");
        Ok(Some(Thumb {
            title_id: title.id.clone(),
            time,
            x: getn(spec, "x"),
            y: getn(spec, "y"),
            w: getn(spec, "w"),
            h: getn(spec, "h"),
            animated: truthy(spec, "animated"),
            chapter: follows,
            mask: if mask == s("rectangle") { Json::Null } else { mask },
            mask_image,
            offset,
            border: crate::lines::Border::of(spec),
        }))
    }

    fn default_highlight(&self, m: &Json, b: &Json) -> Json {
        let own = getn(m, "highlight_style");
        let style = if own.truthy() {
            own
        } else {
            self.theme
                .iter()
                .find(|(k, _)| k == "highlight_style")
                .map(|(_, v)| v.clone())
                .unwrap_or(Json::Null)
        };
        if truthy(b, "image") {
            if style == s("shape") || style == s("frame") {
                return style;
            }
            return s("frame");
        }
        if style.truthy() {
            style
        } else {
            s("underline")
        }
    }

    fn themed_duration(&self, m: &Json) -> Result<Option<f64>> {
        if truthy(m, "duration") {
            return Ok(Some(float(&getn(m, "duration"))?));
        }
        if truthy(m, "background_video") || truthy(m, "audio") {
            return Ok(None);
        }
        match self.theme.iter().find(|(k, _)| k == "menu_duration") {
            Some((_, d)) if d.truthy() => Ok(Some(float(d)?)),
            _ => Ok(None),
        }
    }

    fn still_menu(&mut self, at: &str, m: &Json, has_loop: bool) -> Result<bool> {
        if !truthy(m, "still") {
            return Ok(false);
        }
        let refused: Vec<&str> = ["fade_out", "loop_point", "buttons_at_loop"]
            .into_iter()
            .filter(|k| truthy(m, k))
            .collect();
        if !refused.is_empty() {
            let what = refused.join(", ");
            self.code(
                &format!("{at}.still"),
                &format!(
                    "a menu that holds its picture plays once: it has no loop point (nor buttons waiting for one), and no fade-out (it would hold a black picture); it has {what}"
                ),
                "still_moving",
                vec![kv("what", Json::str(&what))],
            );
            return Ok(false);
        }
        if has_loop {
            let mut seconds = self.themed_duration(m)?;
            if seconds.is_none() && !(truthy(m, "background_video") || truthy(m, "audio")) {
                seconds = Some(5.0);
            }
            if let Some(sec) = seconds {
                if py::round_i(sec) > 254 {
                    self.code(
                        &format!("{at}.duration"),
                        &format!(
                            "a still menu that times out holds at most 254 s at a time ({} s); give it more plays (loop) instead",
                            fmt_g(sec)
                        ),
                        "still_too_long",
                        vec![kv("seconds", Json::Float(sec))],
                    );
                }
            }
        }
        Ok(true)
    }

    fn menu(&mut self, i: usize, m0: &Json) -> Result<Menu> {
        let at = format!("menus[{i}]");
        let size = get_or(m0, "font_size", self.themed("font_size"));
        let tcolor = get_or(m0, "text_color", self.themed("text_color"));
        let all_buttons = arr_of(m0.get("buttons"));
        let hidden: Vec<Json> = all_buttons
            .iter()
            .filter(|b| truthy(b, "hidden"))
            .map(|b| getn(b, "id"))
            .collect();
        let shown =
            |list: Vec<Json>| -> Vec<Json> { list.into_iter().filter(|x| !truthy(x, "hidden")).collect() };
        let mut m = items(m0);
        json::set(&mut m, "buttons", Json::Arr(shown(all_buttons.clone())));
        json::set(&mut m, "texts", Json::Arr(shown(arr_of(m0.get("texts")))));
        json::set(&mut m, "shapes", Json::Arr(shown(arr_of(m0.get("shapes")))));
        json::set(&mut m, "images", Json::Arr(shown(arr_of(m0.get("images")))));
        let is_hidden = |v: &Json| hidden.iter().any(|h| py_eq(h, v));
        if !hidden.is_empty() {
            let original = arr_of(Json::Obj(m.clone()).get("buttons"));
            for b in &original {
                let nav = get_or(b, "nav", Json::Obj(vec![]));
                if items(&nav).iter().any(|(_, v)| is_hidden(v)) {
                    let mut nb = items(b);
                    let kept: Vec<(String, Json)> =
                        items(&nav).into_iter().filter(|(_, v)| !is_hidden(v)).collect();
                    json::set(&mut nb, "nav", Json::Obj(kept));
                    let nb = Json::Obj(nb);
                    let current = arr_of(Json::Obj(m.clone()).get("buttons"));
                    let id = getn(&nb, "id");
                    let replaced: Vec<Json> = current
                        .into_iter()
                        .map(|x| {
                            if py_eq(&getn(&x, "id"), &id) {
                                nb.clone()
                            } else {
                                x
                            }
                        })
                        .collect();
                    json::set(&mut m, "buttons", Json::Arr(replaced));
                }
            }
            if is_hidden(&getn(&Json::Obj(m.clone()), "default_button")) {
                json::set(&mut m, "default_button", Json::Null);
            }
            if arr_of(Json::Obj(m.clone()).get("buttons")).is_empty() {
                self.code(
                    &format!("{at}.buttons"),
                    "every button is hidden: a menu needs at least one",
                    "all_buttons_hidden",
                    vec![],
                );
            }
        }
        let m = Json::Obj(m);
        let specs = arr_of(m.get("buttons"));
        let mut buttons = Vec::new();
        for (j, b) in specs.iter().enumerate() {
            let bw = format!("{at}.buttons[{j}]");
            let label = get_or(b, "label", s(""));
            let label = match &label {
                Json::Str(t) if has(b, "thumbnail") => Json::str(&picture_label(t)),
                Json::Str(t) => Json::str(&one_line(t)),
                other => other.clone(),
            };
            let image = self.file(&format!("{bw}.image"), &getn(b, "image"));
            let highlight_image = self.file(&format!("{bw}.highlight_image"), &getn(b, "highlight_image"));
            let style = self.style(&bw, b)?;
            let hl = getn(b, "highlight");
            let highlight = if hl.truthy() {
                hl
            } else if has(b, "highlight_area") {
                s("drawn")
            } else {
                self.default_highlight(&m, b)
            };
            let area = self.highlight_area(&bw, b);
            let transition = self.file(&format!("{bw}.transition"), &getn(b, "transition"));
            let state_colors = if matches!(highlight.as_str(), Some("frame" | "text_frame")) && !has(b, "highlight_image") {
                getn(b, "state_colors")
            } else {
                Json::Null
            };
            buttons.push(Button {
                id: str_of(&getn(b, "id")),
                label,
                x: getn(b, "x"),
                y: getn(b, "y"),
                action: str_of(&getn(b, "action")),
                size: get_or(b, "size", size.clone()),
                color: get_or(b, "color", tcolor.clone()),
                nav: items(&get_or(b, "nav", Json::Obj(vec![]))),
                thumb: None,
                image,
                auto_activate: truthy(b, "auto_activate"),
                hide_normal: truthy(b, "hide_normal"),
                state_colors: if self.built_as() == "bluray" { state_colors.clone() } else { Json::Null },
                web_state_colors: state_colors,
                style,
                underline: truthy(b, "underline"),
                strikethrough: truthy(b, "strikethrough"),
                highlight_image,
                width: getn(b, "width"),
                highlight,
                area,
                override_: opt_str(&getn(b, "override")),
                audio: getn(b, "audio"),
                subtitle: getn(b, "subtitle"),
                transition,
                transition_effect: getn(b, "transition_effect"),
                transition_duration: float(&get_or(b, "transition_duration", Json::Float(1.0)))?,
                page: get_or(b, "page", Json::Int(0)),
            });
        }
        for (j, spec) in specs.iter().enumerate() {
            if has(spec, "thumbnail") {
                let b = buttons[j].clone();
                buttons[j].thumb = self.thumbnail(
                    &format!("{at}.buttons[{j}].thumbnail"),
                    &b,
                    &getn(spec, "thumbnail"),
                )?;
            }
        }
        let mut texts = Vec::new();
        for (j, t) in arr_of(m.get("texts")).iter().enumerate() {
            let animate = self.animate(&format!("{at}.texts[{j}].animate"), &getn(t, "animate"), false)?;
            let style = self.style(&format!("{at}.texts[{j}]"), t)?;
            texts.push(Text {
                text: whole_json(&getn(t, "text")),
                x: getn(t, "x"),
                y: getn(t, "y"),
                size: get_or(t, "size", size.clone()),
                color: get_or(t, "color", tcolor.clone()),
                style,
                align: get_or(t, "align", s("left")),
                line_spacing: get_or(t, "line_spacing", Json::Int(0)),
                page: get_or(t, "page", Json::Int(0)),
                width: getn(t, "width"),
                height: getn(t, "height"),
                vertical: truthy(t, "vertical"),
                underline: truthy(t, "underline"),
                strikethrough: truthy(t, "strikethrough"),
                animate,
            });
        }
        let (dh, std) = (self.disc().height(), self.disc().standard.clone());
        for (j, b) in buttons.iter().enumerate() {
            if ge(&b.y, &Json::Int(dh)) {
                self.code(
                    &format!("{at}.buttons[{j}].y"),
                    &format!("must be < {dh} for {std}"),
                    "y_too_low",
                    vec![kv("max", Json::Int(dh)), kv("standard", Json::str(&std))],
                );
            }
        }
        for (j, t) in texts.iter().enumerate() {
            if ge(&t.y, &Json::Int(dh)) {
                self.code(
                    &format!("{at}.texts[{j}].y"),
                    &format!("must be < {dh} for {std}"),
                    "y_too_low",
                    vec![kv("max", Json::Int(dh)), kv("standard", Json::str(&std))],
                );
            }
        }
        let ids: Vec<String> = buttons.iter().map(|b| b.id.clone()).collect();
        self.unique(&ids, &format!("{at}.buttons"));
        // ({id: page}: the last button of an id gives its page)
        let page_of = |id: &str| -> Json {
            buttons
                .iter()
                .rev()
                .find(|b| b.id == id)
                .map(|b| b.page.clone())
                .unwrap_or(Json::Null)
        };
        let mut nav_errs = Vec::new();
        for (j, b) in buttons.iter().enumerate() {
            for (k2, v) in &b.nav {
                let vid = v.as_str();
                if !vid.is_some_and(|v| ids.iter().any(|x| x == v)) {
                    nav_errs.push((
                        format!("{at}.buttons[{j}].nav.{k2}"),
                        format!("no button {} in this menu", v.repr()),
                        Some(v.clone()),
                    ));
                } else {
                    let p = page_of(vid.unwrap());
                    if p.truthy() && !py_eq(&p, &b.page) {
                        nav_errs.push((
                            format!("{at}.buttons[{j}].nav.{k2}"),
                            format!("button {} is on page {} only", v.repr(), p.to_str()),
                            None,
                        ));
                    }
                }
            }
        }
        for (w, msg, id) in nav_errs {
            match id {
                Some(id) => self.code(&w, &msg, "no_button_here", vec![kv("id", id)]),
                None => self.err(&w, &msg),
            }
        }
        let lp = get_or(&m, "loop", s("forever"));
        let loop_ = if lp == s("forever") { Json::Null } else { int(&lp)? };
        let mut loop_point = 0.0;
        if has(&m, "loop_point") {
            match parse_time(&getn(&m, "loop_point")) {
                Ok(x) => loop_point = x,
                Err(e) if e.kind == "ValueError" => self.err(&format!("{at}.loop_point"), &e.message),
                Err(e) => return Err(e),
            }
        }
        let mut fade_in = 0.0;
        if has(&m, "fade_in") {
            match parse_time(&getn(&m, "fade_in")) {
                Ok(x) => fade_in = x,
                Err(e) if e.kind == "ValueError" => self.err(&format!("{at}.fade_in"), &e.message),
                Err(e) => return Err(e),
            }
        }
        loop_point = py_max(loop_point, fade_in);
        let mut fade_out = 0.0;
        if has(&m, "fade_out") {
            match parse_time(&getn(&m, "fade_out")) {
                Ok(x) => fade_out = x,
                Err(e) if e.kind == "ValueError" => self.err(&format!("{at}.fade_out"), &e.message),
                Err(e) => return Err(e),
            }
        }
        if has(&m, "end_action") && matches!(loop_, Json::Null) {
            self.warnings
                .push(format!("{at}.end_action is only used with a loop count"));
        }
        if truthy(&m, "buttons_at_loop") && loop_point == 0.0 {
            self.err(
                &format!("{at}.buttons_at_loop"),
                "needs a loop point (or a fade-in) to wait for",
            );
        }
        let db = getn(&m, "default_button");
        if db.truthy() && !db.as_str().is_some_and(|d| ids.iter().any(|x| x == d)) {
            self.code(
                &format!("{at}.default_button"),
                &format!("no button {} in this menu", db.repr()),
                "no_button_here",
                vec![kv("id", db.clone())],
            );
        }
        let pages_j = get_or(&m, "pages", Json::Int(1));
        let pages = small(&pages_j)?;
        let lists: [(&str, Vec<Json>); 4] = [
            ("buttons", buttons.iter().map(|b| b.page.clone()).collect()),
            ("texts", texts.iter().map(|t| t.page.clone()).collect()),
            (
                "shapes",
                arr_of(m.get("shapes"))
                    .iter()
                    .map(|x| get_or(x, "page", Json::Int(0)))
                    .collect(),
            ),
            (
                "images",
                arr_of(m.get("images"))
                    .iter()
                    .map(|x| get_or(x, "page", Json::Int(0)))
                    .collect(),
            ),
        ];
        for (kind, pages_of) in &lists {
            for (j, n) in pages_of.iter().enumerate() {
                if json_lt(&pages_j, n) {
                    self.err(
                        &format!("{at}.{kind}[{j}].page"),
                        &format!("the menu has {pages} page{}", if pages > 1 { "s" } else { "" }),
                    );
                }
            }
        }
        let mut count = 0;
        for n in 1..=pages {
            let c = buttons
                .iter()
                .filter(|b| py_eq(&b.page, &Json::Int(0)) || py_eq(&b.page, &Json::Int(n)))
                .count();
            count = count.max(c as i64);
        }
        let offset = get_or(&m, "button_offset", Json::Int(0));
        let last = add(&offset, &Json::Int(count))?;
        if json_lt(&Json::Int(99), &last) {
            self.err(
                &format!("{at}.button_offset"),
                &format!(
                    "buttons {}-{}: a remote's number keys go to 99",
                    add(&offset, &Json::Int(1))?.to_str(),
                    last.to_str()
                ),
            );
        }
        let still = self.still_menu(&at, &m, !matches!(loop_, Json::Null))?;
        if still {
            loop_point = 0.0;
        }
        let prohibit = self.prohibit(&at, &m);
        let mut shapes = Vec::new();
        for sh in arr_of(m.get("shapes")) {
            let (rotate, flip) = Self::transform(&sh)?;
            shapes.push(Shape {
                above_images: truthy(&sh, "above_images"),
                x: getn(&sh, "x"),
                y: getn(&sh, "y"),
                w: getn(&sh, "w"),
                h: getn(&sh, "h"),
                color: get_or(&sh, "color", s("#00000080")),
                rotate,
                flip,
                page: get_or(&sh, "page", Json::Int(0)),
                fade: sh.get("fade").filter(|f| f.truthy()).map(|f| (str_of(&getn(f, "to")), get_or(f, "hold", Json::Int(0)).f())),
                filled: !has(&sh, "filled") || truthy(&sh, "filled"),
                border: crate::lines::Border::of(&sh),
            });
        }
        let mut images = Vec::new();
        for (j, p) in arr_of(m.get("images")).iter().enumerate() {
            let file = self.file(&format!("{at}.images[{j}].file"), &getn(p, "file"));
            let adjust = self.adjust(&format!("{at}.images[{j}].adjust"), &getn(p, "adjust"));
            let animate = self.animate(&format!("{at}.images[{j}].animate"), &getn(p, "animate"), true)?;
            let (rotate, flip) = Self::transform(p)?;
            images.push(Picture {
                file,
                x: getn(p, "x"),
                y: getn(p, "y"),
                w: getn(p, "w"),
                h: getn(p, "h"),
                opacity: get_or(p, "opacity", Json::Float(1.0)),
                rotate,
                flip,
                page: get_or(p, "page", Json::Int(0)),
                adjust,
                animate,
            });
        }
        let background_adjust =
            self.adjust(&format!("{at}.background_adjust"), &getn(&m, "background_adjust"));
        let background_video = self.file(&format!("{at}.background_video"), &getn(&m, "background_video"));
        let background = self.file(&format!("{at}.background"), &getn(&m, "background"));
        let audio = self.file(&format!("{at}.audio"), &getn(&m, "audio"));
        Ok(Menu {
            id: str_of(&getn(&m, "id")),
            audio_start: get_or(&m, "audio_start", Json::Float(0.0)).f(),
            audio_gain_db: get_or(&m, "audio_gain_db", Json::Float(0.0)).f(),
            pages,
            loop_: loop_.clone(),
            loop_point,
            fade_in,
            fade_out,
            end_action: str_of(&get_or(&m, "end_action", s("stop"))),
            default_button: getn(&m, "default_button"),
            remember_button: get_or(&m, "remember_button", Json::Bool(true)),
            buttons_at_loop: truthy(&m, "buttons_at_loop") && loop_point > 0.0,
            prohibit,
            button_offset: offset,
            shapes,
            images,
            background_adjust,
            background_video,
            background,
            background_color: get_or(&m, "background_color", self.themed("background_color")),
            audio,
            duration: self.themed_duration(&m)?,
            highlight_color: get_or(&m, "highlight_color", self.themed("highlight_color")),
            select_color: get_or(&m, "select_color", self.themed("select_color")),
            normal_color: getn(&m, "normal_color"),
            highlight_width: get_or(&m, "highlight_width", self.themed("highlight_width")),
            themed_width: !has(&m, "highlight_width"),
            highlight_text_color: self.lit_words(&m),
            normal_width: get_or(&m, "normal_width", self.themed("normal_width")),
            themed_normal: !has(&m, "normal_width"),
            highlight_glow: float(&get_or(&m, "highlight_glow", self.themed_or("highlight_glow", Json::Int(0))))?,
            texts,
            buttons,
            still,
            return_to: getn(&m, "return_to"),
            dynamic_range: opt_str(&getn(&m, "dynamic_range")),
            popup_shows: get_or(&m, "popup_shows", s("buttons")),
            even_frames: truthy(&m, "even_frames"),
            uniform_frames: false,
            align_thumbnail_frames: false,
            generated: false,
            number: 0,
            loop_pgc: 0,
            page_of: None,
            page: 0,
        })
    }

    fn playlist(&mut self, i: usize, pl: &Json) -> Result<Playlist> {
        let at = format!("playlists[{i}]");
        let mut items_out = Vec::new();
        for (j, spec) in arr_of(pl.get("items")).iter().enumerate() {
            let text = str_of(spec);
            match playlist_item(&text) {
                Some((_, a, b))
                    if a.as_ref().map_or(0, |x| x.len()) > 3 || b.as_ref().map_or(0, |x| x.len()) > 3 =>
                {
                    // (no format has a chapter past 999; and int() stops
                    // at 4300 digits: §397)
                    self.err(
                        &format!("{at}.items[{j}]"),
                        &format!(
                            "{}: a title has at most 999 chapters",
                            Json::str(&crate::project::shown(&text, 40)).repr()
                        ),
                    );
                }
                Some((tid, a, b)) => {
                    let (a, b) = (
                        a.map(|x| x.parse::<i64>().unwrap()),
                        b.map(|x| x.parse::<i64>().unwrap()),
                    );
                    items_out.push(PlaylistItem {
                        title_id: tid,
                        first: a.unwrap_or(1),
                        last: match (a, b) {
                            (None, _) => None,
                            (Some(a), None) => Some(a),
                            (Some(_), Some(b)) => Some(b),
                        },
                    })
                }
                None => self.err(
                    &format!("{at}.items[{j}]"),
                    &format!(
                        "{} is not <title>, <title>:<n> or <title>:<first>-<last>",
                        spec.repr()
                    ),
                ),
            }
        }
        let id = str_of(&getn(pl, "id"));
        let name = one_line_json(&getn(pl, "name"));
        Ok(Playlist {
            id: id.clone(),
            name: if name.truthy() { name } else { Json::str(&id) },
            items: items_out,
            end_action: str_of(&get_or(pl, "end_action", s("stop"))),
            order: get_or(pl, "order", s("sequential")),
        })
    }

    // -- generated chapter menus ---------------------------------------------------

    fn chapter_menus(
        &mut self,
        i: usize,
        title: &Title,
        spec: &Json,
        default_menu: &Option<String>,
        own: &[String],
    ) -> Result<Vec<Menu>> {
        let mine = format!("titles[{i}].auto_chapter_menu");
        let disc_cm = self.disc_cm.clone();
        let at = |keys: &[&str]| -> String {
            if keys.iter().any(|k| own.iter().any(|o| o == k))
                || !keys.iter().any(|k| disc_cm.iter().any(|(x, _)| x == k))
            {
                mine.clone()
            } else {
                "disc.chapter_menu".to_string()
            }
        };
        let disc = self.disc().clone();
        let base_id = str_of(&get_or(spec, "id", Json::str(&format!("chapters_{}", title.id))));
        let back = match spec.get("back") {
            Some(v) => opt_str(v),
            None => default_menu.clone(),
        };
        let fmt = str_of(&get_or(spec, "label_format", s("Chapter {n}")));
        let hh = disc.height();
        let ww = disc.width();
        let mut per_page = get_or(spec, "chapters_per_page", Json::Int(CHAPTERS_PER_PAGE));
        let mut margin = get_or(spec, "margin", safe_margin(Num::Int(ww))?);
        let per = small(&per_page)?;
        let mut label_size = get_or(spec, "label_size", Json::Int(if per <= 6 { 22 } else { 20 }));
        let mut nav_size = get_or(spec, "nav_size", Json::Int(26));
        let mut heading_size = get_or(spec, "heading_size", Json::Int(32));
        let offset = float(&get_or(
            spec,
            "thumbnail_offset",
            Json::Float(disc.thumbnail_offset),
        ))?;
        let heading_align = get_or(spec, "heading_align", s("left"));
        let label_align = get_or(spec, "label_align", s("left"));
        let mut page_format = str_of(&get_or(spec, "page_format", s(PAGE_FORMAT)));
        if !page_format_ok(&page_format)? {
            self.err(
                &format!("{}.page_format", at(&["page_format"])),
                "takes {p} (the page) and {pages} (how many), and no other {...}",
            );
            page_format = PAGE_FORMAT.into();
        }
        let mask = getn(spec, "thumbnail_mask");
        let mask = if mask == s("rectangle") { Json::Null } else { mask };
        let n = title.chapters.len();
        // (a field of n that reaches into it ({n.real}, {n[0]}) or a spec
        // that does not suit it or is wider than a label is said, and the
        // default used meanwhile; every chapter's number is tried, as a
        // nested width ({n:{n}}) grows with it; §399)
        let mut fmt = fmt;
        for ci in 0..n {
            match chapter_label(&fmt, ci as i64 + 1) {
                Ok(_) => {}
                Err(e) if e.kind == "LabelFormatError" => {
                    self.err(
                        &format!("{}.label_format", at(&["label_format"])),
                        &format!(
                            "{} cannot be filled in for chapter {}: {}",
                            Json::str(&fmt).repr(),
                            ci + 1,
                            e.message
                        ),
                    );
                    fmt = "Chapter {n}".to_string();
                    break;
                }
                Err(e) => return Err(e),
            }
        }
        let mut names: Vec<Vec<char>> = Vec::new();
        for ci in 0..n {
            let given = match title.chapter_breaks.get(ci) {
                Some(b) if b.truthy() => b.clone(),
                _ => title.chapter_names.get(ci).cloned().unwrap_or(Json::Null),
            };
            let text = if given.truthy() {
                str_of(&given)
            } else {
                chapter_label(&fmt, ci as i64 + 1)?
            };
            names.push(text.chars().collect());
        }
        // (its own fonts, §494: the labels are measured with the font that draws them)
        let words: Vec<String> = names
            .iter()
            .map(|n| n.iter().collect())
            .chain([str_of(&title.name), str_of(&getn(spec, "title")), "0123456789./()…".into()])
            .collect();
        let label_file = self.file(&format!("{}.font", at(&["font"])), &getn(spec, "font"));
        let heading_file = self.file(&format!("{}.heading_font", at(&["heading_font"])), &getn(spec, "heading_font"));
        let own_font = label_file.as_deref().and_then(|p| self.host.font_at(p, &words));
        let host_font = self.host.font();
        let font = own_font.as_ref().or(host_font);
        let display = py::round_i(hh as f64 * disc.dar().unwrap_or(f64::NAN) / 2.0) * 2;
        let ms = Measure {
            font,
            squeeze: ww as f64 / display as f64,
            compensated: self.host.compensated_sum(),
        };
        let tall = match font {
            Some(f) => py_sum2(f.extent.0, f.extent.1, ms.compensated),
            None => 1.45,
        };
        let labelled = get_or(spec, "labels", Json::Bool(true)) != Json::Bool(false);
        let line = get_or(spec, "selection", s("frame")) == s("line");
        if !labelled && !line && getn(spec, "label_frame") == s("none") {
            self.warn_once(format!(
                "{}.label_frame: \"none\" leaves nothing to show the selected chapter without labels; the frame round the picture shows it (for no frame, \"selection\": \"line\" draws a line under the picture instead)",
                at(&["label_frame"])
            ));
        }
        let grid_of = |per_page: &Json,
                       margin: Option<&Json>,
                       label_size: &Json,
                       heading_size: &Json,
                       nav_size: &Json,
                       lines: i64,
                       pitch: Option<i64>,
                       labels: bool|
         -> Result<Json> {
            let numv = |v: &Json| {
                Num::from_json(v).map_or_else(
                    || raise("NotPorted", format!("{} in a chapter menu", v.repr())),
                    Ok,
                )
            };
            chapter_grid(&GridArgs {
                per_page: per_page.clone(),
                width: ww,
                height: hh,
                margin: match margin {
                    Some(m) => Some(small(m)?),
                    None => None,
                },
                label_size: numv(label_size)?,
                heading_size: numv(heading_size)?,
                nav_size: numv(nav_size)?,
                lines,
                line_pitch: pitch.map(Num::Int),
                tall: Num::Float(tall),
                labels,
            })
        };
        let mut grid = match grid_of(
            &per_page,
            Some(&margin),
            &label_size,
            &heading_size,
            &nav_size,
            1,
            None,
            labelled,
        ) {
            Ok(g) => g,
            Err(e) if e.kind == "ValueError" => {
                self.err(
                    &at(&[
                        "chapters_per_page",
                        "margin",
                        "label_size",
                        "heading_size",
                        "nav_size",
                    ]),
                    &e.message,
                );
                per_page = Json::Int(CHAPTERS_PER_PAGE);
                // (and the sizes that grid is laid out with: a size such as
                // 1e308 would measure as infinity; §397)
                margin = safe_margin(Num::Int(ww))?;
                label_size = Json::Int(22);
                heading_size = Json::Int(32);
                nav_size = Json::Int(26);
                chapter_grid(&GridArgs {
                    per_page: Json::Int(CHAPTERS_PER_PAGE),
                    width: ww,
                    height: hh,
                    margin: None,
                    label_size: Num::Int(22),
                    heading_size: Num::Int(32),
                    nav_size: Num::Int(26),
                    lines: 1,
                    line_pitch: None,
                    tall: Num::Float(1.45),
                    labels: labelled,
                })?
            }
            Err(e) => return Err(e),
        };
        let gi = |g: &Json, k: &str| -> i64 {
            match g.get(k) {
                Some(Json::Int(v)) => *v,
                _ => 0,
            }
        };
        let gl = |g: &Json, k: &str| -> Vec<i64> {
            arr_of(g.get(k))
                .iter()
                .map(|v| if let Json::Int(i) = v { *i } else { 0 })
                .collect()
        };
        let mut ls = label_size.f();
        let ends_size = (2.0f64).max(ls - 2.0);
        let room = 4.0 * gi(&grid, "label_w") as f64 + 4.0 * ls;
        names = names.iter().map(|x| ms.ends(x, room, ends_size)).collect();
        let mut lines = 1;
        if labelled
            && names
                .iter()
                .any(|x| x.contains(&'\n') || ms.width(x, ls) > gi(&grid, "label_w") as f64)
        {
            let mut sizes = vec![label_size.clone()];
            if !has(spec, "label_size") && json_lt(&Json::Int(18), &label_size) {
                sizes.push(add(&label_size, &Json::Int(-2))?);
            }
            let mut chosen: Option<(Json, Json)> = None;
            for size in sizes {
                let sz = size.f();
                let pitch = match font {
                    Some(f) => (f.line_height * sz).ceil() as i64,
                    None => (1.45 * sz).ceil() as i64,
                };
                let one = grid_of(
                    &per_page,
                    Some(&margin),
                    &size,
                    &heading_size,
                    &nav_size,
                    1,
                    None,
                    true,
                );
                let two = grid_of(
                    &per_page,
                    Some(&margin),
                    &size,
                    &heading_size,
                    &nav_size,
                    2,
                    Some(pitch),
                    true,
                );
                let (one, two) = match (one, two) {
                    (Ok(a), Ok(b)) => (a, b),
                    (Err(e), _) | (_, Err(e)) if e.kind == "ValueError" => break,
                    (Err(e), _) | (_, Err(e)) => return Err(e),
                };
                if (gi(&two, "thumb_h") as f64) < 0.75 * gi(&one, "thumb_h") as f64 {
                    break;
                }
                if chosen.is_none() {
                    chosen = Some((two.clone(), size.clone()));
                }
                let lw = gi(&two, "label_w") as f64;
                if names.iter().all(|x| ms.fits_lines(x, lw, sz, 2)) {
                    chosen = Some((two, size));
                    break;
                }
            }
            if let Some((g, size)) = chosen {
                grid = g;
                label_size = size;
                ls = label_size.f();
                lines = 2;
            }
        }
        if lines == 1 {
            for x in names.iter_mut() {
                x.iter_mut().filter(|c| **c == '\n').for_each(|c| *c = ' ');
            }
        }
        let label_frame = if labelled && !line {
            let f = getn(spec, "label_frame");
            if f.truthy() {
                f
            } else if lines > 1 {
                s("even")
            } else {
                s("fit")
            }
        } else {
            s("fit")
        };
        let cols = gi(&grid, "cols");
        let (thumb_w, thumb_h) = (gi(&grid, "thumb_w"), gi(&grid, "thumb_h"));
        let xs = gl(&grid, "xs");
        let label_xs = gl(&grid, "label_xs");
        let label_w = gi(&grid, "label_w");
        let left = gi(&grid, "left");
        let safe = small(&safe_margin(Num::Int(ww))?)?;
        if left.min(xs[0]) < safe
            || (xs[xs.len() - 1] + thumb_w).max(label_xs[label_xs.len() - 1] + label_w) > ww - safe
        {
            self.warn_once(format!(
                "{}.margin: {} puts the pictures, labels or BACK outside the title-safe area (left out, the margin is {safe} and keeps them in it)",
                at(&["margin"]),
                margin.to_str()
            ));
        }
        let row_y = gl(&grid, "row_y");
        let nav_y = nav_row(
            Num::Int(hh),
            Num::from_json(&nav_size).map_or_else(|| raise("NotPorted", "nav_size"), Ok)?,
            Num::Float(tall),
        )?;
        let per = small(&per_page)? as usize;
        let mut pages: Vec<Vec<usize>> = Vec::new();
        let mut st = 0;
        while st < n {
            pages.push((st..(st + per).min(n)).collect());
            st += per;
        }
        let mut ids = vec![base_id.clone()];
        for p in 2..=pages.len() {
            ids.push(format!("{base_id}_{p}"));
        }
        // (a page's own background, music, heading and colours, over the
        // menu's; one past the last page waits for the chapters to reach it; §471)
        let whole: Vec<(String, Json)> = match spec {
            Json::Obj(o) => o.clone(),
            _ => vec![],
        };
        let own_pages: Vec<Json> = (0..pages.len()).map(|p| Json::Obj(page_spec(&whole, p))).collect();
        if truthy(spec, "animated_thumbnails") && !own_pages.iter().any(|x| truthy(x, "background_video")) {
            self.warn_once(format!(
                "{}.animated_thumbnails needs background_video; the thumbnails stay still",
                at(&["animated_thumbnails", "background_video"])
            ));
        }
        let still = self.still_menu(
            &at(&["still", "fade_out", "loop_point", "buttons_at_loop"]),
            spec,
            false,
        )?;
        let nav_sz = nav_size.f();
        let heading_sz = heading_size.f();
        let mut out = Vec::new();
        for (p, chaps) in pages.iter().enumerate() {
            let mut buttons: Vec<Button> = Vec::new();
            let page = &own_pages[p];
            let given = page_own(spec.get("pages"), p);
            let place = |key: &str| -> String {
                if given.iter().any(|(k, _)| k == key) {
                    format!("{}.pages[{p}].{key}", at(&["pages"]))
                } else {
                    format!("{}.{key}", at(&[key]))
                }
            };
            let color = get_or(page, "text_color", self.themed("text_color"));
            let page_file = |me: &mut Self, key: &str, all: &Option<String>| match given.iter().find(|(k, _)| k == key) {
                Some((_, v)) => me.file(&place(key), v),
                None => all.clone(),
            };
            let label_font = page_file(self, "font", &label_file);
            let heading_font = page_file(self, "heading_font", &heading_file).or(label_font.clone());
            let read = |f: &Option<String>| f.as_deref().and_then(|p| self.host.font_at(p, &words));
            let (page_f, head_f) = (if label_font == label_file { None } else { read(&label_font) }, read(&heading_font));
            let ms = Measure { font: page_f.as_ref().or(if label_font.is_none() { host_font } else { font }), ..ms };
            let mh = Measure { font: head_f.as_ref().or(if heading_font.is_none() { host_font } else { ms.font }), ..ms };
            let heading = match page.get("title") {
                Some(Json::Str(h)) => Json::str(&one_line(h)),
                Some(other) => other.clone(),
                None => match &title.name {
                    Json::Str(h) => Json::str(&one_line(h)),
                    other => other.clone(),
                },
            };
            let labels: Vec<Vec<char>> = if labelled {
                let texts: Vec<Vec<char>> = chaps.iter().map(|&ci| names[ci].clone()).collect();
                let fitted = ms.fit_apart(&texts, label_w as f64, ls, lines);
                // A common prefix and even the ellipsis can leave no space for
                // the one digit that distinguishes two chapters (§582).
                let lost = fitted.iter().enumerate().any(|(i, x)| {
                    (0..i).any(|j| fitted[j] == *x && texts[i] != texts[j])
                });
                if lost && !crate::contract::as_1_6() {
                    let numbers: Vec<Vec<char>> = chaps.iter()
                        .map(|&ci| (ci + 1).to_string().chars().collect()).collect();
                    if numbers.iter().all(|x| ms.fits_lines(x, label_w as f64, ls, lines)) {
                        numbers
                    } else {
                        fitted
                    }
                } else {
                    fitted
                }
            } else {
                vec![vec![]; chaps.len()]
            };
            for (slot, &ci) in chaps.iter().enumerate() {
                let (col, row) = (slot as i64 % cols, slot as i64 / cols);
                let x = xs[col as usize];
                let y = row_y[row as usize];
                let poster = title.chapter_posters.get(ci).copied().flatten();
                let mut label = labels[slot].clone();
                if lines > 1 {
                    label = ms.wrap(&label, label_w as f64, ls);
                }
                let mut lx = label_xs[col as usize];
                if label_align == s("center") && !label.is_empty() {
                    let mut w = f64::NEG_INFINITY;
                    for part in label.split(|&c| c == '\n') {
                        let pw = ms.width(part, ls);
                        if pw > w {
                            w = pw;
                        }
                    }
                    lx =
                        0.max((ww - w.ceil() as i64).min(py::round_i(x as f64 + (thumb_w as f64 - w) / 2.0)));
                }
                let mut b = Button::plain(
                    &format!("ch{}", ci + 1),
                    Json::Str(label.iter().collect()),
                    Json::Int(lx),
                    Json::Int(y + thumb_h + 8),
                    &format!("chapter:{}:{}", title.id, ci + 1),
                    label_size.clone(),
                    color.clone(),
                );
                b.highlight = if line {
                    s("drawn")
                } else if label_frame == s("none") {
                    s("shape")
                } else {
                    s("frame")
                };
                if line {
                    b.area = Some(HighlightArea {
                        x: Json::Int(x),
                        y: Json::Int(y + thumb_h + 2),
                        w: Json::Int(thumb_w),
                        h: self.themed_or("uniform_frame_width", Json::Int(LINE_H)),
                        form: s("rectangle"),
                        filled: Json::Bool(true),
                    });
                }
                b.thumb = Some(Thumb {
                    title_id: title.id.clone(),
                    time: match poster {
                        Some(p) => p,
                        None => thumb_at(&title.chapters, ci as i64, offset, None)?,
                    },
                    x: Json::Int(x),
                    y: Json::Int(y),
                    w: Json::Int(thumb_w),
                    h: Json::Int(thumb_h),
                    animated: truthy(spec, "animated_thumbnails"),
                    chapter: if poster.is_some() { None } else { Some(ci as i64) },
                    mask: mask.clone(),
                    mask_image: None,
                    offset,
                    border: None,
                });
                buttons.push(b);
            }
            let next_label = get_or(spec, "next_label", s("NEXT"));
            let prev_label = get_or(spec, "prev_label", s("PREV"));
            let wid = |t: &Json, sz: f64| ms.width(&str_of(t).chars().collect::<Vec<_>>(), sz);
            let next_x = 560.min(ww - left - wid(&next_label, nav_sz).ceil() as i64);
            let prev_x = 400.min(
                (if p + 1 < pages.len() { next_x } else { ww - left })
                    - 40
                    - wid(&prev_label, nav_sz).ceil() as i64,
            );
            if let Some(back) = back.as_ref().filter(|b| !b.is_empty()) {
                buttons.push(Button::plain(
                    "back",
                    get_or(spec, "back_label", s("BACK")),
                    Json::Int(left),
                    Json::Int(nav_y),
                    back,
                    nav_size.clone(),
                    color.clone(),
                ));
            }
            if p > 0 {
                buttons.push(Button::plain(
                    "prev",
                    prev_label.clone(),
                    Json::Int(prev_x),
                    Json::Int(nav_y),
                    &format!("menu:{}", ids[p - 1]),
                    nav_size.clone(),
                    color.clone(),
                ));
            }
            if p + 1 < pages.len() {
                buttons.push(Button::plain(
                    "next",
                    next_label.clone(),
                    Json::Int(next_x),
                    Json::Int(nav_y),
                    &format!("menu:{}", ids[p + 1]),
                    nav_size.clone(),
                    color.clone(),
                ));
            }
            let row: Vec<usize> = (0..buttons.len())
                .filter(|&k| ["back", "prev", "next"].contains(&buttons[k].id.as_str()))
                .collect();
            if row.len() > 1 {
                for (k, &bi) in row.iter().enumerate() {
                    let l = buttons[row[(k + row.len() - 1) % row.len()]].id.clone();
                    let r = buttons[row[(k + 1) % row.len()]].id.clone();
                    json::set(&mut buttons[bi].nav, "left", Json::str(&l));
                    json::set(&mut buttons[bi].nav, "right", Json::str(&r));
                }
            }
            let page_label: Vec<char> = if pages.len() > 1 {
                pyfmt::format(
                    &page_format,
                    &[("p", p as i64 + 1), ("pages", pages.len() as i64)],
                )?
                .chars()
                .collect()
            } else {
                vec![]
            };
            let room = (ww - 2 * left) as f64 - mh.width(&page_label, heading_sz);
            let (shown, heading_text): (Json, Option<Vec<char>>) = match &heading {
                Json::Str(h) if !h.is_empty() => {
                    let hc: Vec<char> = h.chars().collect();
                    let f = mh.fit(&hc, room, heading_sz);
                    (Json::Str(f.iter().collect()), Some(f))
                }
                other => (other.clone(), None),
            };
            let mut hx = left;
            if heading_align == s("center") && py_eq(&shown, &heading) {
                let mut whole = heading_text.clone().unwrap_or_default();
                whole.extend(page_label.iter());
                let w = mh.width(&whole, heading_sz);
                hx = left.max(py::round_i(left as f64 + ((ww - 2 * left) as f64 - w) / 2.0));
            }
            let text = match &shown {
                Json::Str(t) => Json::Str(format!("{t}{}", page_label.iter().collect::<String>())),
                other => {
                    return raise(
                        "TypeError",
                        format!("unsupported operand type(s) for +: '{}' and 'str'", other.class()),
                    )
                }
            };
            let background_video = self.file(&place("background_video"), &getn(page, "background_video"));
            let background = self.file(&place("background"), &getn(page, "background"));
            let audio = self.file(&place("audio"), &getn(page, "audio"));
            // (what is set for the menu's picture is not for a page's own; §471)
            let own_picture = given.iter().any(|(k, _)| k == "background" || k == "background_video");
            let own_adjust = given.iter().any(|(k, _)| k == "background_adjust");
            let background_adjust = if own_picture && !own_adjust {
                None
            } else {
                self.adjust(&place("background_adjust"), &getn(page, "background_adjust"))
            };
            for b in buttons.iter_mut() {
                b.style.font = label_font.clone();
            }
            let mut heading_text = Text::plain(
                text,
                Json::Int(hx),
                heading_y(Num::Int(hh)).map(Json::Int)?,
                heading_size.clone(),
                color.clone(),
            );
            heading_text.style.font = heading_font;
            out.push(Menu {
                id: ids[p].clone(),
                audio_start: 0.0,
                audio_gain_db: 0.0,
                background_video,
                background,
                background_color: get_or(
                    page,
                    "background_color",
                    self.themed_or("background_color", s(DEFAULT_BG)),
                ),
                audio,
                duration: self.themed_duration(page)?,
                highlight_color: get_or(page, "highlight_color", self.themed("highlight_color")),
                select_color: get_or(page, "select_color", self.themed("select_color")),
                normal_color: getn(page, "normal_color"),
                highlight_width: get_or(page, "highlight_width", self.themed("highlight_width")),
                themed_width: !has(page, "highlight_width"),
                highlight_text_color: self.lit_words(page),
                normal_width: get_or(page, "normal_width", self.themed("normal_width")),
                themed_normal: !has(page, "normal_width"),
                highlight_glow: float(&get_or(page, "highlight_glow", self.themed_or("highlight_glow", Json::Int(0))))?,
                texts: vec![heading_text],
                buttons,
                generated: true,
                still,
                return_to: getn(spec, "return_to"),
                dynamic_range: opt_str(&getn(spec, "dynamic_range")),
                even_frames: label_frame == s("even"),
                uniform_frames: false,
                align_thumbnail_frames: false,
                number: 0,
                background_adjust,
                loop_: Json::Null,
                loop_point: 0.0,
                end_action: "stop".into(),
                default_button: Json::Null,
                remember_button: Json::Bool(true),
                shapes: vec![],
                images: vec![],
                fade_in: 0.0,
                fade_out: 0.0,
                buttons_at_loop: false,
                loop_pgc: 0,
                prohibit: vec![],
                button_offset: Json::Int(0),
                pages: 1,
                page_of: None,
                page: 0,
                popup_shows: s("buttons"),
            });
        }
        Ok(out)
    }

    // -- references between the project's parts ---------------------------------------

    fn check_refs(&mut self, project: &mut Project, user_menu_ids: &[String]) -> Result<()> {
        let mut used: Vec<String> = Vec::new();
        let fp = project.disc.first_play.clone().unwrap_or_default();
        self.check(
            project,
            &mut used,
            "disc.first_play",
            &fp,
            true,
            false,
            false,
            None,
        )?;
        let (kind, fid) = match fp.split_once(':') {
            Some((a, b)) => (a.to_string(), b.to_string()),
            None => (fp.clone(), String::new()),
        };
        let first_end = if kind == "title" {
            project.title(&fid).map(|t| t.end_action.clone())
        } else if kind == "playlist" {
            project.playlist(&fid).map(|p| p.end_action.clone())
        } else {
            None
        };
        // (what a Blu-ray's menus leave out is said by a check already, not only by the build; §533)
        if !crate::contract::as_1_6() && project.disc.format == s("bluray") {
            self.warnings.extend(crate::bdmenu::unsupported(project));
        }
        if first_end.as_deref() == Some("stop") && !project.menus.is_empty() {
            self.warnings.push(format!(
                "disc.first_play: {kind} {} ends with stop, so the disc stops after it; set its end action to a menu (end_action: \"menu:{}\")",
                repr(&fid),
                project.menus[0].id
            ));
        }
        if let Some((tid, ch)) = project.disc.layer_break.clone() {
            let t = project.title(&tid);
            if project.disc.target != s("DVD9") {
                self.warnings
                    .push("disc.layer_break is for a dual-layer disc (DVD9); ignored".into());
            } else if t.is_none() {
                self.code(
                    "disc.layer_break",
                    &format!("no title with id {}", repr(&tid)),
                    "no_title",
                    vec![kv("id", Json::str(&tid))],
                );
            } else {
                let n = t.unwrap().chapters.len() as i64;
                if json_lt(&ch, &Json::Int(1)) || json_lt(&Json::Int(n), &ch) {
                    self.err(
                        "disc.layer_break",
                        &format!("title {} has {n} chapters", repr(&tid)),
                    );
                }
            }
        }
        if let Some(tk) = project.disc.title_key.clone().filter(|x| !x.is_empty()) {
            self.check(
                project,
                &mut used,
                "disc.title_key",
                &tk,
                true,
                false,
                false,
                None,
            )?;
            if project.menus.is_empty() {
                self.warnings
                    .push("disc.title_key needs at least one menu; ignored".into());
            }
        }
        for i in 0..project.titles.len() {
            let t = project.titles[i].clone();
            self.check(
                project,
                &mut used,
                &format!("titles[{i}].end_action"),
                &t.end_action,
                true,
                false,
                true,
                Some("title"),
            )?;
            if let Some(rm) = t.remote_menu.as_ref().filter(|x| !x.is_empty()) {
                if project.menu(rm).is_none() {
                    self.code(
                        &format!("titles[{i}].remote_menu"),
                        &format!("no menu with id {}", repr(rm)),
                        "no_menu",
                        vec![kv("id", Json::str(rm))],
                    );
                }
            }
            for (j, b) in t.buttons.iter().enumerate() {
                self.check(
                    project,
                    &mut used,
                    &format!("titles[{i}].buttons[{j}].action"),
                    &b.action,
                    true,
                    false,
                    true,
                    Some("title"),
                )?;
            }
        }
        for mi in 0..project.menus.len() {
            let m = project.menus[mi].clone();
            let src = m.page_of.clone().unwrap_or_else(|| m.id.clone());
            let at = match user_menu_ids.iter().position(|x| *x == src) {
                Some(k) if !m.generated => format!("menus[{k}]"),
                _ => format!("menu {}", repr(&m.id)),
            };
            if let Some(rt) = m.return_to.as_str().filter(|x| !x.is_empty()) {
                if project.menu(rt).is_none() {
                    self.code(
                        &format!("{at}.return_to"),
                        &format!("no menu with id {}", repr(rt)),
                        "no_menu",
                        vec![kv("id", Json::str(rt))],
                    );
                }
            } else if m.return_to.truthy() {
                return raise("NotPorted", "return_to that is not a str");
            }
            for (j, b) in m.buttons.iter().enumerate() {
                self.check(
                    project,
                    &mut used,
                    &format!("{at}.buttons[{j}].action"),
                    &b.action,
                    true,
                    true,
                    false,
                    Some("menu"),
                )?;
                for (key, n) in [("audio", &b.audio), ("subtitle", &b.subtitle)] {
                    if matches!(n, Json::Null) {
                        continue;
                    }
                    let kind = action(&b.action)?.kind;
                    if kind == "audio" || kind == "subtitle" {
                        self.err(
                            &format!("{at}.buttons[{j}].{key}"),
                            "already a stream button: use the action alone",
                        );
                    } else if n.truthy() {
                        self.check(
                            project,
                            &mut used,
                            &format!("{at}.buttons[{j}].{key}"),
                            &format!("{key}:{}", n.to_str()),
                            true,
                            false,
                            false,
                            None,
                        )?;
                    }
                }
                if let Some(o) = b.override_.as_ref().filter(|x| !x.is_empty()) {
                    let kind = action(&b.action)?.kind;
                    if kind != "title" && kind != "chapter" {
                        self.err(
                            &format!("{at}.buttons[{j}].override"),
                            "an override needs a title:... or chapter:... action",
                        );
                    }
                    self.check(
                        project,
                        &mut used,
                        &format!("{at}.buttons[{j}].override"),
                        o,
                        true,
                        false,
                        true,
                        None,
                    )?;
                }
                let has_transition = b.transition.as_deref().is_some_and(|x| !x.is_empty());
                if b.transition_effect.truthy() {
                    if has_transition {
                        self.code(
                            &format!("{at}.buttons[{j}].transition_effect"),
                            "a button has a link transition video or one made here (transition_effect), not both",
                            "transition_both",
                            vec![],
                        );
                    } else if !TRANSITION_ACTIONS.contains(&action(&b.action)?.kind.as_str()) {
                        self.err(
                            &format!("{at}.buttons[{j}].transition_effect"),
                            "a link transition needs a link to a menu, title, chapter, playlist or play all",
                        );
                    }
                }
                if has_transition {
                    if !TRANSITION_ACTIONS.contains(&action(&b.action)?.kind.as_str()) {
                        self.err(
                            &format!("{at}.buttons[{j}].transition"),
                            "a link transition needs a link to a menu, title, chapter, playlist or play all",
                        );
                    } else if is_image(b.transition.as_deref().unwrap()) {
                        self.err(
                            &format!("{at}.buttons[{j}].transition"),
                            "a link transition is a video (a still picture cannot play)",
                        );
                    }
                }
            }
            if !matches!(m.loop_, Json::Null) {
                self.check(
                    project,
                    &mut used,
                    &format!("{at}.end_action"),
                    &m.end_action,
                    true,
                    false,
                    false,
                    Some("menu"),
                )?;
            }
        }
        for i in 0..project.playlists.len() {
            let pl = project.playlists[i].clone();
            self.check(
                project,
                &mut used,
                &format!("playlists[{i}].end_action"),
                &pl.end_action,
                true,
                false,
                true,
                Some("title"),
            )?;
            if pl.items.is_empty() {
                self.code(
                    &format!("playlists[{i}].items"),
                    "a playlist needs at least one item",
                    "playlist_empty",
                    vec![],
                );
            }
            for (j, it) in pl.items.iter().enumerate() {
                let Some(t) = project.title(&it.title_id) else {
                    self.code(
                        &format!("playlists[{i}].items[{j}]"),
                        &format!("no title with id {}", repr(&it.title_id)),
                        "no_title",
                        vec![kv("id", Json::str(&it.title_id))],
                    );
                    continue;
                };
                let n = t.chapters.len() as i64;
                let tid = t.id.clone();
                let last = it.last.filter(|&l| l != 0).unwrap_or(n);
                if !(it.first <= last && last <= n) {
                    self.err(
                        &format!("playlists[{i}].items[{j}]"),
                        &format!(
                            "title {} has chapters 1-{n}; {}-{last} is not a range of them",
                            repr(&tid),
                            it.first
                        ),
                    );
                } else if it.last == Some(n) {
                    project.playlists[i].items[j].last = None;
                }
            }
        }
        if !project.titles.is_empty() {
            if project.uses_resume() && author::resume_reg(project)?.is_none() {
                self.err(
                    "menus",
                    "a resume button needs one free player register, and this disc uses them all (fewer menus that remember their last button would free one)",
                );
            }
            if project.titleset_count().unwrap_or(0) > 1
                && project.menus.is_empty()
                && !author::end_chapters(project)?.is_empty()
            {
                self.err(
                    "titles",
                    "on a disc with several titlesets, an end action that goes to a chapter needs a menu (its route goes through the disc's title menu)",
                );
            }
            if !project.entry_buttons()?.is_empty() && author::entry_reg(project)?.is_none() {
                self.err(
                    "menus",
                    "links to a menu button need one free player register, and this disc uses them all (fewer menus that remember their last button would free one)",
                );
            }
            if project.uses_last_menu()? && author::last_menu_reg(project)?.is_none() {
                self.err(
                    "menus",
                    "returning to the last menu needs one free player register, and this disc uses them all (fewer menus that remember their last button would free one)",
                );
            }
            if !project.scripts.is_empty() {
                match author::script_registers(project) {
                    Ok(_) => {}
                    Err(e) if e.kind == "ValueError" => self.err("scripts", &e.message),
                    Err(e) => return Err(e),
                }
            }
            if !project.overrides().is_empty() && author::override_reg(project)?.is_none() {
                self.err(
                    "menus",
                    "end-action overrides need one free player register, and this disc uses them all (fewer menus that remember their last button would free one)",
                );
            }
        }
        for (sid, _) in &project.scripts {
            if !used.contains(sid) {
                self.warnings.push(format!(
                    "scripts.{sid} is not run by any button, time-out or end action"
                ));
            }
        }
        for kind in ["audio", "subtitle"] {
            let attr = if kind == "audio" {
                "audio_tracks"
            } else {
                "subtitles"
            };
            let mut seen: Vec<(usize, Json)> = Vec::new();
            for (i, t) in project.titles.iter().enumerate() {
                let langs: Vec<Json> = if kind == "audio" {
                    t.audio_tracks.iter().map(|a| a.lang.clone()).collect()
                } else {
                    t.subtitles.iter().map(|a| a.lang.clone()).collect()
                };
                for (j, lang) in langs.iter().enumerate() {
                    if !lang.truthy() {
                        continue;
                    }
                    let first = match seen.iter().find(|(k, _)| *k == j) {
                        Some((_, v)) => v.clone(),
                        None => {
                            seen.push((j, lang.clone()));
                            lang.clone()
                        }
                    };
                    if !py_eq(&first, lang) {
                        self.err(
                            &format!("titles[{i}].{attr}[{j}].lang"),
                            &format!(
                                "{kind} stream {} is {} in another title; stream languages are shared by all titles on the disc",
                                j + 1,
                                first.repr()
                            ),
                        );
                    }
                }
            }
        }
        Ok(())
    }

    #[allow(clippy::too_many_arguments)]
    fn check(
        &mut self,
        project: &Project,
        used: &mut Vec<String>,
        at: &str,
        act: &str,
        allow_chapter: bool,
        allow_resume: bool,
        allow_last: bool,
        domain: Option<&str>,
    ) -> Result<()> {
        let a = action(act)?;
        let target = a.target.clone().unwrap_or_default();
        let kind = a.kind.as_str();
        if kind == "commands" {
            if domain.is_none() {
                self.err(
                    at,
                    "commands:... runs on a menu's or a title's button, a menu's time-out or the end of a title or playlist",
                );
            } else if project.script(&target).is_none() {
                let said = format!("scripts.{target}");
                if !self
                    .issues
                    .iter()
                    .any(|x| x.get("path").and_then(Json::as_str) == Some(said.as_str()))
                {
                    self.code(
                        at,
                        &format!("no script with id {}", repr(&target)),
                        "no_script",
                        vec![kv("id", Json::str(&target))],
                    );
                }
            } else {
                if !used.contains(&target) {
                    used.push(target.clone());
                }
                for x in project.plays(Some(act)).into_iter().flatten() {
                    self.check(
                        project,
                        used,
                        &format!("{at} (script {})", repr(&target)),
                        &x,
                        allow_chapter,
                        false,
                        domain == Some("title"),
                        None,
                    )?;
                }
            }
        } else if kind == "page" {
            self.err(at, "page:... is for the buttons of a menu with pages");
        } else if kind == "resume" && !allow_resume {
            self.code(at, "resume is only for menu buttons", "resume_menu_only", vec![]);
        } else if kind == "lastmenu" && !allow_last {
            self.err(
                at,
                "lastmenu is only for the end of titles and playlists (and overrides)",
            );
        } else if kind == "lastmenu" && project.menus.is_empty() {
            self.code(at, "lastmenu needs a menu", "lastmenu_no_menu", vec![]);
        } else if kind == "menu" && project.menu(&target).is_none() {
            self.code(
                at,
                &format!("no menu with id {}", repr(&target)),
                "no_menu",
                vec![kv("id", Json::str(&target))],
            );
        } else if kind == "menu"
            && a.num.truthy()
            && !project
                .menu(&target)
                .unwrap()
                .buttons
                .iter()
                .any(|b| Json::str(&b.id) == a.num)
        {
            self.code(
                at,
                &format!("menu {} has no button {}", repr(&target), a.num.repr()),
                "menu_no_button",
                vec![kv("menu", Json::str(&target)), kv("button", a.num.clone())],
            );
        } else if kind == "audio" && json_lt(&Json::Int(project.audio_langs().len() as i64), &a.num) {
            let have = project.audio_langs().len();
            self.code(
                at,
                &format!("no audio stream {} (titles have {have})", a.num.to_str()),
                "no_audio_stream",
                vec![kv("n", a.num.clone()), kv("have", Json::Int(have as i64))],
            );
        } else if kind == "subtitle" && json_lt(&Json::Int(project.subtitle_langs().len() as i64), &a.num) {
            let have = project.subtitle_langs().len();
            self.code(
                at,
                &format!("no subtitle stream {} (titles have {have})", a.num.to_str()),
                "no_subtitle_stream",
                vec![kv("n", a.num.clone()), kv("have", Json::Int(have as i64))],
            );
        } else if kind == "angle" && json_lt(&Json::Int(1 + most_angles(project)), &a.num) {
            // (a hint: a title with fewer angles plays its angle 1)
            let most = 1 + most_angles(project);
            self.warn_once(format!(
                "{at}: no title has {} angles (the most is {most}); a title with fewer plays its first angle",
                a.num.to_str()
            ));
        } else if kind == "playlist" && project.playlist(&target).is_none() {
            self.code(
                at,
                &format!("no playlist with id {}", repr(&target)),
                "no_playlist",
                vec![kv("id", Json::str(&target))],
            );
        } else if kind == "title" || kind == "chapter" {
            match project.title(&target) {
                None => self.code(
                    at,
                    &format!("no title with id {}", repr(&target)),
                    "no_title",
                    vec![kv("id", Json::str(&target))],
                ),
                Some(t) => {
                    if kind == "chapter" {
                        let n = t.chapters.len() as i64;
                        if !allow_chapter {
                            self.err(at, "chapter actions are not allowed here");
                        } else if json_lt(&Json::Int(n), &a.num) {
                            self.code(
                                at,
                                &format!("title {} has only {n} chapters", repr(&target)),
                                "few_chapters",
                                vec![kv("title", Json::str(&target)), kv("n", Json::Int(n))],
                            );
                        }
                    }
                }
            }
        }
        Ok(())
    }
}

/// resolve_pages: links to a button on another page of a menu than the first go to that page.
fn resolve_pages(project: &mut Project) -> Result<()> {
    let mut wher: Vec<((String, String), String)> = Vec::new();
    for m in &project.menus {
        if let Some(of) = m.page_of.as_ref().filter(|x| !x.is_empty()) {
            for b in &m.buttons {
                let key = (of.clone(), b.id.clone());
                if !wher.iter().any(|(k, _)| *k == key) {
                    wher.push((key, m.id.clone()));
                }
            }
        }
    }
    let fix = |a: &str| -> Result<String> {
        if !a.starts_with("menu:") {
            return Ok(a.to_string());
        }
        let x = action(a)?;
        let mid = x.target.unwrap_or_default();
        let button = x.num.as_str().unwrap_or("").to_string();
        let page = wher
            .iter()
            .find(|((m, b), _)| *m == mid && *b == button)
            .map(|(_, p)| p.clone());
        Ok(match page {
            Some(p) if !button.is_empty() && !p.is_empty() => format!("menu:{p}:{button}"),
            _ => a.to_string(),
        })
    };
    let fix_opt = |a: &Option<String>| -> Result<Option<String>> {
        match a {
            Some(x) if !x.is_empty() => fix(x).map(Some),
            other => Ok(other.clone()),
        }
    };
    project.disc.first_play = fix_opt(&project.disc.first_play)?;
    project.disc.title_key = fix_opt(&project.disc.title_key)?;
    for (_, stmts) in project.scripts.iter_mut() {
        fix_plays(stmts, &fix)?;
    }
    for t in project.titles.iter_mut() {
        t.end_action = fix(&t.end_action)?;
    }
    for p in project.playlists.iter_mut() {
        p.end_action = fix(&p.end_action)?;
    }
    for m in project.menus.iter_mut() {
        m.end_action = fix(&m.end_action)?;
        for b in m.buttons.iter_mut() {
            if b.action.starts_with("menu:") || b.override_.as_deref().unwrap_or("").starts_with("menu:") {
                b.action = fix(&b.action)?;
                b.override_ = fix_opt(&b.override_)?;
            }
        }
    }
    Ok(())
}

fn fix_plays(stmts: &mut [Stmt], fix: &dyn Fn(&str) -> Result<String>) -> Result<()> {
    for st in stmts.iter_mut() {
        match st {
            Stmt::Play(a) => *a = fix(a)?,
            Stmt::If(_, then, orelse) => {
                fix_plays(then, fix)?;
                fix_plays(orelse, fix)?;
            }
            _ => {}
        }
    }
    Ok(())
}

/// _Builder.ITEM_RE: <title>, <title>:<n> or <title>:<first>-<last>, with
/// the numbers as their digits.
#[allow(clippy::type_complexity)]
fn playlist_item(s: &str) -> Option<(String, Option<String>, Option<String>)> {
    // (re's $ also matches before a newline at the end)
    let s = s.strip_suffix('\n').unwrap_or(s);
    let (id, rest) = match s.split_once(':') {
        Some((a, b)) => (a, Some(b)),
        None => (s, None),
    };
    let idc = id.chars().count();
    if !(1..=100).contains(&idc)
        || !id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
    {
        return None;
    }
    let digits =
        |t: &str| t.starts_with(|c: char| ('1'..='9').contains(&c)) && t.chars().all(|c| c.is_ascii_digit());
    match rest {
        None => Some((id.to_string(), None, None)),
        Some(r) => match r.split_once('-') {
            Some((a, b)) if digits(a) && digits(b) => Some((id.to_string(), Some(a.into()), Some(b.into()))),
            None if digits(r) => Some((id.to_string(), Some(r.into()), None)),
            _ => None,
        },
    }
}

fn whole_json(v: &Json) -> Json {
    match v {
        Json::Str(s) => Json::Str(unicode::whole(s)),
        other => other.clone(),
    }
}

fn one_line_json(v: &Json) -> Json {
    match v {
        Json::Str(s) => Json::str(&one_line(s)),
        other => other.clone(),
    }
}

/// min() of floats as Python's: the first of equals, NaN kept where it is first.
fn py_min(a: f64, b: f64) -> f64 {
    if b < a {
        b
    } else {
        a
    }
}

fn py_max(a: f64, b: f64) -> f64 {
    if a < b {
        b
    } else {
        a
    }
}

/// x % m of floats (Python's: the sign of m).
fn py_mod(x: f64, m: f64) -> f64 {
    let r = x % m;
    if r != 0.0 && (r < 0.0) != (m < 0.0) {
        r + m
    } else if r == 0.0 {
        0.0f64.copysign(m)
    } else {
        r
    }
}

fn py_sum2(a: f64, b: f64, compensated: bool) -> f64 {
    crate::labels::py_sum([a, b].into_iter(), compensated)
}

fn chapter_at(chapters: &[f64], k: i64) -> Result<f64> {
    let n = chapters.len() as i64;
    let i = if k < 0 { k + n } else { k };
    if i < 0 || i >= n {
        return raise("IndexError", "list index out of range");
    }
    Ok(chapters[i as usize])
}

fn thumb_at(chapters: &[f64], k: i64, offset: f64, end: Option<f64>) -> Result<f64> {
    let nums: Vec<Num> = chapters.iter().map(|c| Num::Float(*c)).collect();
    Ok(thumb_time(&nums, k, Num::Float(offset), end.map(Num::Float))?.f())
}

/// The model as the parity driver writes it, with what the build reads off it.
pub fn derived(p: &Project) -> Result<Json> {
    let d = &p.disc;
    let fps = d.fps();
    let fps_j = |f: (i64, i64)| Json::Arr(vec![Json::Int(f.0), Json::Int(f.1)]);
    let try_ = |r: Result<Json>| -> Json {
        match r {
            Ok(v) => Json::Obj(vec![kv("ok", v)]),
            Err(e) => Json::Obj(vec![
                kv("raise", Json::str(&e.kind)),
                kv("message", Json::str(&e.message)),
            ]),
        }
    };
    let dar = try_(match d.dar() {
        Some(x) => Ok(Json::Float(x)),
        None => raise("NotPorted", "an aspect that is not two numbers"),
    });
    let capacity = try_(match &d.target {
        Json::Str(t) if t == "DVD5" => Ok(Json::Int(2_295_104 * 2048)),
        Json::Str(t) if t == "DVD9" => Ok(Json::Int(4_171_712 * 2048)),
        other => raise("KeyError", other.repr()),
    });
    let mut titles = Vec::new();
    for t in &p.titles {
        // (title_fps: 23.976 only once the build's inspection sets video_mode)
        let tfps = fps;
        let chs: Vec<Json> = t.chapters.iter().map(|c| Json::Float(*c)).collect();
        let pts = try_(
            crate::project::chapter_points(&chs, &[Json::Int(tfps.0), Json::Int(tfps.1)]).map(|(k, m)| {
                Json::Arr(vec![
                    Json::Arr(k.into_iter().map(Json::Float).collect()),
                    Json::Arr(m.into_iter().map(Json::Float).collect()),
                ])
            }),
        );
        titles.push(Json::Obj(vec![
            kv("track_bps", t.track_bps()),
            kv("audio_bps", t.audio_bps()),
            kv("fps", fps_j(tfps)),
            kv("points", pts),
        ]));
    }
    let strs = |v: Vec<String>| Json::Arr(v.into_iter().map(|x| Json::str(&x)).collect());
    let optj = |v: Option<String>| v.map(|x| Json::str(&x)).unwrap_or(Json::Null);
    let entry = p.entry_buttons()?;
    let script_regs = try_(
        author::script_registers(p)
            .map(|r| Json::Obj(r.into_iter().map(|(k, v)| (k, Json::str(&v))).collect())),
    );
    Ok(Json::Obj(vec![
        kv(
            "disc",
            Json::Obj(vec![
                kv("width", Json::Int(d.width())),
                kv("height", Json::Int(d.height())),
                kv("fps", fps_j(fps)),
                kv("dar", dar),
                kv("capacity", capacity),
            ]),
        ),
        kv("titles", Json::Arr(titles)),
        kv(
            "titleset_count",
            try_(match p.titleset_count() {
                Some(n) => Ok(Json::Int(n)),
                None => value_error("max() iterable argument is empty"),
            }),
        ),
        kv(
            "titlesets",
            Json::Arr(
                (1..4)
                    .map(|n| strs(p.titleset_titles(n).iter().map(|t| t.id.clone()).collect()))
                    .collect(),
            ),
        ),
        kv("uses_playlists", Json::Bool(p.uses_playlists())),
        kv("uses_remote_menu", Json::Bool(p.uses_remote_menu())),
        kv("uses_playall", Json::Bool(p.uses_playall()?)),
        kv("uses_resume", Json::Bool(p.uses_resume())),
        kv("uses_last_menu", Json::Bool(p.uses_last_menu()?)),
        kv("overrides", strs(p.overrides())),
        kv("link_transitions", Json::Arr(p.link_transitions())),
        kv(
            "link_effects",
            Json::Arr(
                p.link_effects()
                    .into_iter()
                    .map(|(m, b)| Json::Arr(vec![Json::str(&m), Json::str(&b)]))
                    .collect(),
            ),
        ),
        kv("actions", strs(p.actions(true)?)),
        kv("actions_as_written", strs(p.actions(false)?)),
        kv(
            "entry_buttons",
            Json::Obj(entry.into_iter().map(|(k, v)| (k, strs(v))).collect()),
        ),
        kv("audio_langs", Json::Arr(p.audio_langs())),
        kv("subtitle_langs", Json::Arr(p.subtitle_langs())),
        kv(
            "forced_streams",
            Json::Arr(p.forced_streams().into_iter().map(Json::Int).collect()),
        ),
        kv(
            "root_menu",
            p.menus.first().map(|m| Json::str(&m.id)).unwrap_or(Json::Null),
        ),
        kv(
            "button_regs",
            Json::Arr(p.menus.iter().map(|m| optj(author::button_reg(m))).collect()),
        ),
        kv("resume_reg", optj(author::resume_reg(p)?)),
        kv("override_reg", optj(author::override_reg(p)?)),
        kv("last_menu_reg", optj(author::last_menu_reg(p)?)),
        kv("entry_reg", optj(author::entry_reg(p)?)),
        kv("script_registers", script_regs),
        kv(
            "end_chapters",
            Json::Arr(
                author::end_chapters(p)?
                    .into_iter()
                    .map(|(t, n)| Json::Arr(vec![Json::str(&t), n]))
                    .collect(),
            ),
        ),
        kv("playlist_states", {
            let mut out = Vec::new();
            for pl in &p.playlists {
                for (i, it) in pl.items.iter().enumerate() {
                    out.push(Json::Arr(vec![
                        Json::Int(out.len() as i64 + 1),
                        Json::str(&pl.id),
                        Json::Int(i as i64),
                        Json::str(&it.title_id),
                    ]));
                }
            }
            Json::Arr(out)
        }),
    ]))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn paths_as_posixpath() {
        assert_eq!(normpath("/p/./a/../b//c/"), "/p/b/c");
        assert_eq!(normpath("//p/x"), "//p/x");
        assert_eq!(normpath("../a"), "../a");
        assert_eq!(dirname("/p/project.json"), "/p");
        assert_eq!(join("/p", "/abs"), "/abs");
        assert_eq!(extension("a/.hidden"), "");
        assert_eq!(extension("a/b.tar.PNG"), ".PNG");
    }

    #[test]
    fn labels() {
        assert_eq!(normalize_label("Recital 2026 さくら"), "RECITAL_2026");
        assert_eq!(normalize_label("Ærø"), "AERO");
        assert_eq!(chapter_label("Chapter {n:02d}", 7).unwrap(), "Chapter 07");
        assert_eq!(chapter_label("{m}", 7).unwrap(), "{m}");
        assert!(page_format_ok(" ({p}/{pages})").unwrap());
        assert!(!page_format_ok("{q}").unwrap());
    }
}
