//! The commands of the command line (oncemore.cli's cmd_* and main), for
//! the commands whose work is ported (DECISIONS §417). The others parse
//! their arguments in full and then stop with NOT_PORTED.
//!
//! What a run reads from the computer beyond its files: $HOME, the menu
//! font (disc.font, $ONCEMORE_FONT, else the installed fonts as
//! menu.find_font looks for them), the media cache folder
//! ($ONCEMORE_CACHE or the settings file) and the seed of the random
//! numbers a navigation script draws.

use std::cell::OnceCell;

use crate::argparse::{Flavor, Io, Namespace, Stop};
use crate::build::{self, Built, Host};
use crate::errors::{raise, PyErr, Result};
use crate::json::{self, Json};
use crate::labels;
use crate::model::{Disc, Project, Slideshow, Title};
use crate::report::Reporter;
use crate::{chapterfile, cli, convertmenu, fontcheck, fontfaces, graph, namelist, presets, project, py, pyos, pypath};
use crate::{simulate, slideshow, unicode};

/// The exit status of a command that is not ported yet (EX_UNAVAILABLE):
/// the caller can run the Python oncemore instead.
pub const NOT_PORTED: i32 = 69;

/// The project schema, as oncemore/project.schema.json has it.
const SCHEMA: &str = include_str!("../../oncemore/project.schema.json");
/// slideshow.py's text: _code() keys the rendered slideshows by it.
const SLIDESHOW_PY: &[u8] = include_bytes!("../../oncemore/slideshow.py");

/// What a run reads from its surroundings.
pub struct Env {
    pub flavor: Flavor,
    /// shutil.get_terminal_size().columns
    pub columns: i64,
    /// $HOME, as os.path.expanduser reads it
    pub home: String,
    /// $ONCEMORE_FONT (None: not set or empty)
    pub font: Option<String>,
    /// $ONCEMORE_CACHE (None: not set or empty)
    pub cache: Option<String>,
    /// settings.config_dir()
    pub config_dir: String,
    /// random.seed() before the run
    pub seed: i64,
    /// whether stderr is a terminal
    pub stderr_tty: bool,
}

impl Env {
    /// The process's own: its environment, a seed from the clock.
    pub fn from_process(flavor: Flavor, columns: i64, stderr_tty: bool) -> Env {
        let var = |k: &str| std::env::var(k).ok().filter(|v| !v.is_empty());
        let home = std::env::var("HOME").unwrap_or_else(|_| "/".into());
        let config_dir = match var("ONCEMORE_CONFIG") {
            Some(c) => c,
            None if cfg!(target_os = "macos") => format!("{}/Library/Application Support/oncemore", home.trim_end_matches('/')),
            None => {
                let base = var("XDG_CONFIG_HOME").unwrap_or_else(|| pypath::expanduser("~/.config", &home));
                pypath::join(&base, "oncemore")
            }
        };
        let seed = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos() as i64)
            .unwrap_or(0)
            ^ (std::process::id() as i64);
        Env {
            flavor,
            columns,
            home,
            font: var("ONCEMORE_FONT"),
            cache: var("ONCEMORE_CACHE"),
            config_dir,
            // ($ONCEMORE_SEED: the parity test's, which seeds Python's too)
            seed: var("ONCEMORE_SEED").and_then(|v| v.parse().ok()).unwrap_or(seed & 0x7fff_ffff_ffff),
            stderr_tty,
        }
    }

    /// settings.cache_folder(): $ONCEMORE_CACHE, else the settings' cache_dir
    fn cache_folder(&self) -> Option<String> {
        if let Some(c) = &self.cache {
            return Some(c.clone());
        }
        let path = pypath::join(&self.config_dir, "settings.json");
        let text = std::fs::read(&path).ok()?;
        let text = String::from_utf8(text).ok()?;
        let data = json::parse(text.trim_start_matches('\u{feff}')).ok()?;
        match data.get("cache_dir") {
            Some(Json::Str(s)) if !s.is_empty() => Some(s.clone()),
            _ => None,
        }
    }
}

// -- the computer, as build_project asks it -----------------------------------------

struct CliHost<'a> {
    env: &'a Env,
    /// disc.font as the build resolves it (None: not given)
    disc_font: Option<String>,
    /// the font's words, to measure: every character of the project
    text: Vec<String>,
    font: OnceCell<Option<labels::Font>>,
}

impl<'a> CliHost<'a> {
    fn new(env: &'a Env, data: &Json, path: &str) -> CliHost<'a> {
        let base = build::dirname(&build::normpath(path));
        let disc_font = match data.get("disc").and_then(|d| d.get("font")) {
            Some(v) if v.truthy() => {
                let r = match v {
                    Json::Str(s) => s.clone(),
                    other => other.to_str(),
                };
                let expanded = if r.starts_with('~') && (r.len() == 1 || r[1..].starts_with('/')) {
                    let e = format!("{}{}", env.home.trim_end_matches('/'), &r[1..]);
                    if e.is_empty() {
                        "/".to_string()
                    } else {
                        e
                    }
                } else {
                    r
                };
                Some(build::normpath(&build::join(&base, &expanded)))
            }
            _ => None,
        };
        let mut text = vec![];
        strings(data, &mut text);
        CliHost { env, disc_font, text, font: OnceCell::new() }
    }
}

fn strings(v: &Json, out: &mut Vec<String>) {
    match v {
        Json::Str(s) => out.push(s.clone()),
        Json::Arr(xs) => xs.iter().for_each(|x| strings(x, out)),
        Json::Obj(items) => items.iter().for_each(|(k, x)| {
            out.push(k.clone());
            strings(x, out)
        }),
        _ => {}
    }
}

impl Host for CliHost<'_> {
    fn is_file(&self, path: &str) -> bool {
        pyos::isfile(path)
    }
    fn exists(&self, path: &str) -> bool {
        pyos::exists(path)
    }
    fn home(&self) -> String {
        self.env.home.clone()
    }
    fn font(&self) -> Option<&labels::Font> {
        self.font
            .get_or_init(|| {
                // (step 8d: the font found once for each disc.font, as
                // project._LABEL_FONTS keeps it, and measured once for each
                // text: the MCP server builds many times; DECISIONS §422)
                if !KEEP_FONTS.with(|k| k.get()) {
                    let path = find_font(self.disc_font.as_deref().or(self.env.font.as_deref()), &self.env.home)?;
                    return measured(&path, &self.text);
                }
                let key = self.disc_font.clone();
                let path = FOUND.with(|f| {
                    f.borrow_mut()
                        .entry(key)
                        .or_insert_with(|| find_font(self.disc_font.as_deref().or(self.env.font.as_deref()), &self.env.home))
                        .clone()
                })?;
                let mut h = crate::sha256::Sha256::new();
                h.update(path.as_bytes());
                for t in &self.text {
                    h.update(b"\0");
                    h.update(t.as_bytes());
                }
                let key = h.hex();
                MEASURED.with(|m| m.borrow_mut().entry(key).or_insert_with(|| measured(&path, &self.text)).clone())
            })
            .as_ref()
    }
    fn slideshow_path(&self, base: &str, show: &Slideshow, disc: &Disc) -> String {
        let mut h = crate::sha256::Sha256::new();
        h.update(SLIDESHOW_PY);
        let code = h.hex()[..12].to_string();
        let cache = self.env.cache_folder();
        slideshow::output_path(base, &slideshow::Show::from_model(show), disc, cache.as_deref(), &code)
            .unwrap_or_else(|_| base.to_string())
    }
    fn compensated_sum(&self) -> bool {
        self.env.flavor.minor >= 12
    }
}

// -- the menu font (menu.find_font with no text, and fontfaces.font) ------------------

thread_local! {
    /// whether this thread keeps the fonts found and measured: the MCP
    /// server's, a long-lived process as Python's is (step 8d)
    static KEEP_FONTS: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
    /// the font found for each disc.font (step 8d)
    static FOUND: std::cell::RefCell<std::collections::HashMap<Option<String>, Option<String>>> = Default::default();
    /// the font measured for each path and text (step 8d)
    static MEASURED: std::cell::RefCell<std::collections::HashMap<String, Option<labels::Font>>> = Default::default();
}

const MAC_FONT_NAMES: [&str; 6] = [
    "ヒラギノ角ゴシック W6.ttc",
    "ヒラギノ角ゴシック W5.ttc",
    "ヒラギノ角ゴシック W4.ttc",
    "ヒラギノ角ゴシック W3.ttc",
    "Hiragino Sans GB.ttc",
    "ヒラギノ丸ゴ ProN W4.ttc",
];

/// unicodedata.normalize("NFC", name) for what a font's file name holds:
/// a kana and its (semi-)voiced sound mark made one character.
pub fn nfc(name: &str) -> String {
    let mut out: Vec<char> = vec![];
    for c in name.chars() {
        if let Some(&last) = out.last() {
            let l = last as u32;
            let voiced = c == '\u{3099}'
                && ((0x304B..=0x3062).contains(&l) && l % 2 == 1
                    || (0x3064..=0x3069).contains(&l) && l % 2 == 0
                    || (0x306F..=0x307D).contains(&l) && (l - 0x306F) % 3 == 0
                    || (0x30AB..=0x30C2).contains(&l) && l % 2 == 1
                    || (0x30C4..=0x30C9).contains(&l) && l % 2 == 0
                    || (0x30CF..=0x30DD).contains(&l) && (l - 0x30CF) % 3 == 0
                    || l == 0x3046
                    || l == 0x30A6
                    || l == 0x309D
                    || l == 0x30FD);
            let semi = c == '\u{309A}'
                && ((0x306F..=0x307D).contains(&l) && (l - 0x306F) % 3 == 0
                    || (0x30CF..=0x30DD).contains(&l) && (l - 0x30CF) % 3 == 0);
            if voiced || semi {
                let to = match l {
                    0x3046 => 0x3094,
                    0x30A6 => 0x30F4,
                    _ => l + if semi { 2 } else { 1 },
                };
                out.pop();
                out.push(char::from_u32(to).unwrap_or(last));
                continue;
            }
        }
        out.push(c);
    }
    out.into_iter().collect()
}

/// fnmatch of one name (*, ?, [...]); a leading "." only by a leading ".".
fn fnmatch(name: &[char], pat: &[char]) -> bool {
    match pat.first() {
        None => name.is_empty(),
        Some('*') => (0..=name.len()).any(|k| fnmatch(&name[k..], &pat[1..])),
        Some('?') => !name.is_empty() && fnmatch(&name[1..], &pat[1..]),
        Some('[') => {
            let Some(end) = pat.iter().skip(2).position(|&c| c == ']').map(|i| i + 2) else {
                return name.first() == Some(&'[') && fnmatch(&name[1..], &pat[1..]);
            };
            let Some(&c) = name.first() else { return false };
            let set = &pat[1..end];
            let (neg, set) = if set.first() == Some(&'!') { (true, &set[1..]) } else { (false, set) };
            let mut hit = false;
            let mut i = 0;
            while i < set.len() {
                if i + 2 < set.len() && set[i + 1] == '-' {
                    hit |= set[i] <= c && c <= set[i + 2];
                    i += 3;
                } else {
                    hit |= set[i] == c;
                    i += 1;
                }
            }
            hit != neg && fnmatch(&name[1..], &pat[end + 1..])
        }
        Some(&p) => name.first() == Some(&p) && fnmatch(&name[1..], &pat[1..]),
    }
}

fn magic(s: &str) -> bool {
    s.contains(['*', '?', '['])
}

fn sorted_dir(d: &str) -> Vec<String> {
    let mut names: Vec<String> = std::fs::read_dir(d)
        .map(|r| r.filter_map(|e| e.ok()).map(|e| e.file_name().to_string_lossy().into_owned()).collect())
        .unwrap_or_default();
    names.sort();
    names
}

/// The folders under `d` (itself first), as glob's "**" finds them: not hidden.
fn subdirs(d: &str, out: &mut Vec<String>) {
    out.push(d.to_string());
    for n in sorted_dir(d) {
        if n.starts_with('.') {
            continue;
        }
        let p = pypath::join(d, &n);
        if pyos::isdir(&p) {
            subdirs(&p, out);
        }
    }
}

/// sorted(glob.glob(pattern, recursive=True)) for the font patterns: a
/// literal folder, then "**/" or not, then a file-name pattern.
fn glob(pattern: &str) -> Vec<String> {
    if !magic(pattern) {
        return if pyos::lexists(pattern) { vec![pattern.to_string()] } else { vec![] };
    }
    let (dirs, name) = match pattern.split_once("/**/") {
        Some((root, name)) => {
            let mut ds = vec![];
            if pyos::isdir(root) {
                subdirs(root, &mut ds);
            }
            (ds, name.to_string())
        }
        None => {
            let d = pypath::dirname(pattern);
            (if pyos::isdir(&d) { vec![d] } else { vec![] }, pypath::basename(pattern))
        }
    };
    let pat: Vec<char> = name.chars().collect();
    let mut out = vec![];
    for d in dirs {
        for n in sorted_dir(&d) {
            if n.starts_with('.') && !name.starts_with('.') {
                continue;
            }
            let cs: Vec<char> = n.chars().collect();
            if fnmatch(&cs, &pat) {
                out.push(pypath::join(&d, &n));
            }
        }
    }
    out.sort();
    out.dedup();
    out
}

fn which(prog: &str) -> Option<String> {
    let path = std::env::var("PATH").ok()?;
    for d in path.split(':') {
        let p = pypath::join(if d.is_empty() { "." } else { d }, prog);
        if let Ok(m) = std::fs::metadata(&p) {
            use std::os::unix::fs::PermissionsExt;
            if m.is_file() && m.permissions().mode() & 0o111 != 0 {
                return Some(p);
            }
        }
    }
    None
}

/// menu._font_candidates(): where an installed menu font is looked for, in order.
pub fn font_candidates(home: &str) -> Vec<String> {
    let mut out = vec![];
    let mac = ["/System/Library/Fonts".to_string(), "/Library/Fonts".to_string(), pypath::expanduser("~/Library/Fonts", home)];
    for d in &mac {
        let Ok(rd) = std::fs::read_dir(d) else { continue };
        let names: Vec<(String, String)> = rd
            .filter_map(|e| e.ok())
            .map(|e| e.file_name().to_string_lossy().into_owned())
            .map(|n| (nfc(&n), n))
            .collect();
        for want in MAC_FONT_NAMES {
            // (the last of the names that normalize alike, as a dict keeps it)
            if let Some((_, real)) = names.iter().rev().find(|(k, _)| *k == nfc(want)) {
                out.push(pypath::join(d, real));
            }
        }
    }
    let globs = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc".to_string(),
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc".into(),
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc".into(),
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc".into(),
        "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Bold.ttc".into(),
        "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Regular.ttc".into(),
        "/usr/share/fonts/**/NotoSansCJK*-Bold.tt[cf]".into(),
        "/usr/share/fonts/**/NotoSansCJK*.tt[cf]".into(),
        "/usr/share/fonts/**/NotoSansJP-*.[ot]tf".into(),
        pypath::expanduser("~/Library/Fonts/NotoSansCJK*.tt[cf]", home),
        pypath::expanduser("~/Library/Fonts/NotoSansJP*.[ot]tf", home),
        "/opt/homebrew/share/fonts/**/NotoSansCJK*.tt[cf]".into(),
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf".into(),
        "/usr/share/fonts/**/DejaVuSans-Bold.ttf".into(),
        "/usr/share/fonts/**/DejaVuSans.ttf".into(),
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf".into(),
        "/System/Library/Fonts/Helvetica.ttc".into(),
    ];
    for g in &globs {
        out.extend(glob(g));
    }
    if let Some(fc) = which("fc-match") {
        for q in ["Noto Sans CJK JP:bold", "sans-serif:bold"] {
            let p = std::process::Command::new(&fc)
                .args(["-f", "%{file}", q])
                .stdin(std::process::Stdio::null())
                .output()
                .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
                .unwrap_or_default();
            if !p.is_empty() && pyos::isfile(&p) {
                out.push(p);
            }
        }
    }
    out
}

/// menu.find_font(explicit) with no text: the font's path (None where
/// find_font raises).
fn find_font(explicit: Option<&str>, home: &str) -> Option<String> {
    if let Some(e) = explicit {
        return if pyos::isfile(e) { Some(e.to_string()) } else { None };
    }
    let mut seen = std::collections::HashSet::new();
    for p in font_candidates(home) {
        if !seen.insert(p.clone()) {
            continue;
        }
        if fontcheck::missing(&p, "").is_ok() {
            return Some(p);
        }
    }
    None
}

/// The font's advances and kerning for what the labels can hold: every
/// character of the project, ASCII, "." and "…" (fontfaces.font; None
/// where it raises FontError or OSError).
fn measured(path: &str, text: &[String]) -> Option<labels::Font> {
    let f = fontfaces::Font::open(path).ok()?;
    let mut chars: Vec<char> = (32u8..127).map(char::from).collect();
    chars.push('…');
    let mut pairs = std::collections::HashSet::new();
    for s in text {
        let cs: Vec<char> = s.chars().collect();
        chars.extend(&cs);
        for w in cs.windows(2) {
            pairs.insert((w[0], w[1]));
        }
    }
    chars.sort();
    chars.dedup();
    let ascii: Vec<char> = chars.iter().copied().filter(|c| c.is_ascii() || *c == '…').collect();
    let all = chars.len() <= 300;
    for &a in &chars {
        for &b in if all { &chars } else { &ascii } {
            pairs.insert((a, b));
            pairs.insert((b, a));
        }
    }
    let upem = f.upem as f64;
    let mut advances = std::collections::HashMap::new();
    let mut glyphs = std::collections::HashMap::new();
    for &c in &chars {
        let g = f.glyph(c).ok()?;
        glyphs.insert(c, g);
        advances.insert(c, f.advance(g).ok()? as f64);
    }
    let mut kern = std::collections::HashMap::new();
    for (a, b) in pairs {
        let k = f.kern(glyphs[&a], glyphs[&b]).ok()?;
        if k != 0 {
            kern.insert((a, b), k as f64);
        }
    }
    Some(labels::Font {
        upem,
        default: f.advance(0).ok()? as f64,
        advances,
        kern,
        extent: f.extent().ok()?,
        line_height: f.line_height().ok()?,
    })
}

// -- errors -------------------------------------------------------------------------

/// An OncemoreError (or one of its classes) taken apart: its message and
/// what it carries ("hint", "code", "params", "details", "issues").
struct Raised {
    class: String,
    message: String,
    extra: Vec<(String, Json)>,
}

const ONCEMORE_ERRORS: [&str; 5] = ["OncemoreError", "ProjectError", "MissingToolsError", "ToolFailedError", "Cancelled"];

fn taken_apart(e: &PyErr) -> Raised {
    let (message, extra) = if let Some((m, x)) = e.message.split_once("\0\0") {
        let extra = match json::parse(x) {
            Ok(Json::Obj(items)) => items,
            _ => vec![],
        };
        (m.to_string(), extra)
    } else if let Some((m, h)) = e.message.split_once('\0') {
        (m.to_string(), vec![("hint".to_string(), Json::str(h))])
    } else {
        (e.message.clone(), vec![])
    };
    Raised { class: e.kind.clone(), message, extra }
}

fn oncemore_err<T>(class: &str, message: impl Into<String>, hint: Option<&str>) -> Result<T> {
    let mut extra = vec![];
    if let Some(h) = hint {
        extra.push(("hint", Json::str(h)));
    }
    crate::errors::oncemore(class, message, extra)
}

/// "[Errno n] text: 'path'": (errno, filename)
fn os_parts(message: &str) -> Option<(i64, String)> {
    let rest = message.strip_prefix("[Errno ")?;
    let (n, rest) = rest.split_once(']')?;
    let n: i64 = n.parse().ok()?;
    let path = match rest.rfind(": '").or_else(|| rest.rfind(": \"")) {
        Some(i) => unrepr(&rest[i + 2..]).unwrap_or_default(),
        None => String::new(),
    };
    Some((n, path))
}

/// The text of a str's repr().
fn unrepr(r: &str) -> Option<String> {
    let q = r.chars().next()?;
    let body = r.strip_prefix(q)?.strip_suffix(q)?;
    let mut out = String::new();
    let mut it = body.chars();
    while let Some(c) = it.next() {
        if c != '\\' {
            out.push(c);
            continue;
        }
        match it.next()? {
            'n' => out.push('\n'),
            't' => out.push('\t'),
            'r' => out.push('\r'),
            'x' => {
                let h: String = it.by_ref().take(2).collect();
                out.push(char::from_u32(u32::from_str_radix(&h, 16).ok()?)?);
            }
            'u' => {
                let h: String = it.by_ref().take(4).collect();
                out.push(char::from_u32(u32::from_str_radix(&h, 16).ok()?)?);
            }
            'U' => {
                let h: String = it.by_ref().take(8).collect();
                out.push(char::from_u32(u32::from_str_radix(&h, 16).ok()?)?);
            }
            other => out.push(other),
        }
    }
    Some(out)
}

fn writable(path: &str) -> bool {
    extern "C" {
        fn access(path: *const std::ffi::c_char, mode: i32) -> i32;
    }
    let Ok(c) = std::ffi::CString::new(path) else { return false };
    unsafe { access(c.as_ptr(), 2) == 0 }
}

/// tools.os_failure(e): the OncemoreError an OSError is said as (None: another).
fn os_failure(errno: i64, path: &str) -> Option<Raised> {
    let r = |class: &str, message: String, extra: Vec<(&str, Json)>| {
        Some(Raised {
            class: class.into(),
            message,
            extra: extra.into_iter().map(|(k, v)| (k.to_string(), v)).collect(),
        })
    };
    match errno {
        28 | 122 => r(
            "ToolFailedError",
            format!("the disk is full: {} could not be written", if path.is_empty() { "a file" } else { path }),
            vec![(
                "hint",
                Json::str("Make room on the disk (the output folder, the media cache and the temporary folder are on it), then build again."),
            )],
        ),
        2 => r(
            "ToolFailedError",
            format!("a file is not there{}", if path.is_empty() { String::new() } else { format!(": {path}") }),
            vec![("hint", Json::str("Put the file back, or choose it again, then build again."))],
        ),
        13 | 1 => {
            let mut wh = path.to_string();
            while !wh.is_empty() && !pyos::lexists(&wh) && pypath::dirname(&wh) != wh {
                wh = pypath::dirname(&wh);
            }
            if !wh.is_empty() && wh != path && pyos::isdir(&wh) && !writable(&wh) {
                return r(
                    "OncemoreError",
                    format!("cannot write in {wh}: the folder is read-only"),
                    vec![(
                        "hint",
                        Json::str("Choose an output folder you may write in (or change this folder's permissions), then build again."),
                    )],
                );
            }
            r("OncemoreError", format!("no permission to read or write {path}"), vec![])
        }
        _ => None,
    }
}

/// main()'s except clauses: the exit status, the error said.
fn failed(e: &PyErr, rep: &mut Reporter) -> i32 {
    let mut r = taken_apart(e);
    if !ONCEMORE_ERRORS.contains(&r.class.as_str()) {
        let os = matches!(
            r.class.as_str(),
            "OSError" | "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "NotADirectoryError" | "FileExistsError"
        );
        match os.then(|| os_parts(&r.message)).flatten().and_then(|(n, p)| os_failure(n, &p)) {
            Some(x) => r = x,
            None => {
                // (an error Python does not catch: its traceback, the last line the same)
                rep.err.push_str(&format!(
                    "Traceback (most recent call last):\n  (oncemore-core)\n{}: {}\n",
                    r.class, r.message
                ));
                return 1;
            }
        }
    }
    let hint = r.extra.iter().find(|(k, _)| k == "hint").map(|(_, v)| v.clone()).unwrap_or(Json::Null);
    let code = crate::errors::exit_code(&r.class).unwrap_or(1) as i32;
    let extra: Vec<(String, Json)> = if r.class == "ProjectError" {
        let issues = r.extra.iter().find(|(k, _)| k == "issues").map(|(_, v)| v.clone());
        vec![("issues".into(), issues.filter(Json::truthy).unwrap_or(Json::Arr(vec![])))]
    } else {
        match r.extra.iter().find(|(k, _)| k == "details") {
            Some((_, Json::Obj(d))) => d.clone(),
            _ => vec![],
        }
    };
    let hint = if r.class == "ProjectError" { Json::Null } else { hint };
    match rep.error(&Json::str(&r.message), &hint, &extra) {
        Ok(()) => code,
        Err(e) => failed(&e, rep),
    }
}

// -- the commands --------------------------------------------------------------------

struct Run<'a> {
    args: Namespace,
    env: &'a Env,
    rep: Reporter,
}

fn s(v: &str) -> Json {
    Json::str(v)
}

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// f"{x:<w}" / f"{x:>w}" of a str
fn pad(x: &str, w: usize, right: bool) -> String {
    let n = x.chars().count();
    let fill = " ".repeat(w.saturating_sub(n));
    if right {
        format!("{fill}{x}")
    } else {
        format!("{x}{fill}")
    }
}

/// shlex.quote
fn shlex_quote(s: &str) -> String {
    if s.is_empty() {
        return "''".into();
    }
    if s.chars().all(|c| c.is_ascii_alphanumeric() || "_@%+=:,./-".contains(c)) {
        return s.to_string();
    }
    format!("'{}'", s.replace('\'', "'\"'\"'"))
}

/// json.dump(data, f, indent=2, ensure_ascii=False); f.write("\n") through a
/// temporary file, then os.replace.
fn write_json(path: &str, data: &Json, tmp: bool) -> Result<()> {
    let mut text = String::new();
    presets::indented(data, 0, &mut text);
    text.push('\n');
    if tmp {
        let t = format!("{path}.tmp");
        pyos::write(&t, text.as_bytes())?;
        pyos::replace(&t, path)
    } else {
        pyos::write(path, text.as_bytes())
    }
}

impl Run<'_> {
    fn str(&self, k: &str) -> Option<String> {
        self.args.str(k)
    }
    fn flag(&self, k: &str) -> bool {
        self.args.get(k).is_some_and(Json::truthy)
    }
    fn v313(&self) -> bool {
        self.env.flavor.v313
    }

    /// build_project(data, path, check_files, fmt): the project, or its ProjectError
    fn build(&self, data: &Json, path: &str, check_files: bool, fmt: Option<&str>) -> Result<Box<Project>> {
        let schema = json::parse(SCHEMA)?;
        let host = CliHost::new(self.env, data, path);
        match build::build_project(data, path, check_files, false, fmt, &schema, &host)? {
            Built::Project(p) => Ok(p),
            Built::Invalid { message, code, issues } => convertmenu::refused(&obj(vec![
                ("error", Json::Str(message)),
                ("code", Json::Str(code)),
                ("params", Json::Obj(vec![])),
                ("issues", Json::Arr(issues)),
            ])),
        }
    }

    /// read_json(path)
    fn read(&self, path: &str) -> Result<Json> {
        match project::read_json(path, self.v313())? {
            Ok(d) => Ok(d),
            Err(e) => convertmenu::refused(&e),
        }
    }

    /// load_project(path, check_files, fmt)
    fn load(&self, path: &str, check_files: bool, fmt: Option<&str>) -> Result<Box<Project>> {
        let path = project::resolve_project_path(path);
        let data = self.read(&path)?;
        self.build(&data, &path, check_files, fmt)
    }

    fn result(&mut self, data: Json, human: String) -> Result<i32> {
        self.rep.result(&data, &Json::Str(human))?;
        Ok(0)
    }

    fn new_project(&mut self) -> Result<i32> {
        if self.flag("list_presets") {
            let items = presets::list_presets(None);
            let mut lines = vec![];
            for x in items.as_arr().cloned().unwrap_or_default() {
                let en = |k: &str| x.get(k).and_then(|d| d.get("en")).map(Json::to_str).unwrap_or_default();
                let id = x.get("id").map(Json::to_str).unwrap_or_default();
                lines.push(format!("{} {}\n{} {}", pad(&id, 22, false), en("name"), pad("", 22, false), en("description")));
            }
            return self.result(obj(vec![("presets", items)]), lines.join("\n"));
        }
        let folder = self.str("folder").filter(|f| !f.is_empty());
        let Some(folder) = folder else {
            return oncemore_err(
                "OncemoreError",
                "give the new project's folder",
                Some("oncemore new <folder> [--preset NAME]; oncemore new --list-presets lists the presets."),
            );
        };
        let get = |k: &str| self.args.get(k).cloned().unwrap_or(Json::Null);
        let force = self.flag("force");
        let res = if let Some(pid) = self.str("preset").filter(|p| !p.is_empty()) {
            // (presets.rs gives its own hints: "Built-in presets: ..." and
            // "Choose an empty folder ...", as presets.py does; DECISIONS §416)
            presets::new(&pid, &folder, &get("label"), &get("standard"), &get("aspect"), force)?
        } else {
            let path = pypath::join(&folder, project::PROJECT_FILENAME);
            if pyos::exists(&path) && !force {
                return oncemore_err(
                    "OncemoreError",
                    format!("{folder} already has a project"),
                    Some("Choose an empty folder for the new project, or --force."),
                );
            }
            pyos::makedirs(&pypath::join(&folder, "media"), true)?;
            let label = match get("label") {
                Json::Str(l) => unicode::strip(&l).to_string(),
                _ => String::new(),
            };
            let or = |v: Json, d: &str| if v.truthy() { v } else { s(d) };
            let disc = obj(vec![
                ("label", s(if label.is_empty() { "MY_DISC" } else { &label })),
                ("standard", or(get("standard"), "NTSC")),
                ("aspect", or(get("aspect"), "16:9")),
                ("target", s("DVD5")),
            ]);
            let data = obj(vec![
                ("version", Json::Int(1)),
                ("disc", disc),
                ("titles", Json::Arr(vec![])),
                ("menus", Json::Arr(vec![])),
            ]);
            write_json(&path, &data, false)?;
            obj(vec![("project", Json::Str(path)), ("slots", Json::Arr(vec![])), ("files", Json::Arr(vec![]))])
        };
        let slots = res.get("slots").and_then(Json::as_arr).cloned().unwrap_or_default();
        let empty: Vec<String> = slots.iter().map(Json::repr).collect();
        let mut human = format!("Created {}", res.get("project").map(Json::to_str).unwrap_or_default());
        if !slots.is_empty() {
            human.push_str(&format!("\n\nAdd the recording of title(s) {} (their source) before building.", empty.join(", ")));
        }
        self.result(res, human)
    }

    fn navigation(&mut self, p: &Project) -> Result<Json> {
        let notes = graph::check(p, false)?;
        for n in notes.as_arr().cloned().unwrap_or_default() {
            if n.get("level").and_then(Json::as_str) == Some("warning") {
                let g = |k: &str| n.get(k).map(Json::to_str).unwrap_or_default();
                self.rep.warn(&Json::Str(format!("{}: {}", g("path"), g("message"))));
            }
        }
        Ok(notes)
    }

    fn validate(&mut self) -> Result<i32> {
        if !self.flag("no_media") {
            return not_ported("validate", "the media checks (build.inspect, ffprobe)");
        }
        let fmt = self.str("format");
        let p = self.load(&self.str("project").unwrap_or_default(), false, fmt.as_deref())?;
        let ids = |xs: Vec<&str>| Json::Arr(xs.into_iter().map(s).collect());
        let mut data = vec![
            ("valid".to_string(), Json::Bool(true)),
            ("media_checked".into(), Json::Bool(false)),
            ("warnings".into(), Json::Arr(p.warnings.iter().map(|w| s(w)).collect())),
            ("titles".into(), ids(p.titles.iter().map(|t| t.id.as_str()).collect())),
            ("menus".into(), ids(p.menus.iter().map(|m| m.id.as_str()).collect())),
        ];
        for w in &p.warnings {
            self.rep.warn(&s(w));
        }
        let notes = self.navigation(&p)?;
        data.push(("navigation".into(), notes));
        self.result(Json::Obj(data), "Project is valid (media not checked).".into())
    }

    /// {menu id: buttons} from menu.MenuBuilder.layout, for simulate
    fn layouts(&self, p: &Project, work: &str) -> Result<Vec<(String, Vec<simulate::Geom>)>> {
        let mut host = crate::tools::ProcessHost::new(&crate::gui::sys::bundled_dir());
        host.py312 = self.env.flavor.minor != 11;
        let mut t = crate::tools::Tools::new(&mut host);
        let fc = crate::gui::sys::SysFc;
        let mut mb = crate::menu::MenuBuilder::new(p, work, false, None, &mut t, &fc, font_candidates(&self.env.home))?;
        let mut out = vec![];
        for m in &p.menus {
            let geoms = mb.layout(m, None)?;
            out.push((
                m.id.clone(),
                geoms
                    .into_iter()
                    .map(|g| simulate::Geom { id: Json::Str(g.id), nav: g.nav, auto: g.auto, action: g.action })
                    .collect(),
            ));
        }
        Ok(out)
    }

    fn simulate(&mut self) -> Result<i32> {
        let p = self.load(&self.str("project").unwrap_or_default(), false, None)?;
        // (before the layout, which Python makes first: a title made of
        // clips stops here either way, and its menus are not drawn for nothing)
        if p.titles.iter().any(|t| !t.clips.is_empty()) {
            return not_ported("simulate", "the clips' lengths (encode.probe) for a title made of clips");
        }
        let mut layouts = vec![];
        if !self.flag("simple_layout") {
            // the menus as they will be drawn (MenuBuilder.layout; §430)
            let work = pyos::mkdtemp("oncemore-sim-")?;
            let laid = self.layouts(&p, &work);
            pyos::rmtree(&work);
            layouts = laid?;
        }
        let mut sim = simulate::Simulator::new(&p, self.env.seed, self.env.flavor.minor == 11);
        sim.layouts = layouts;
        let sim = sim;
        let mut state = sim.start()?;
        let step = |key: Json, state: &Vec<(String, Json)>| -> Result<Json> {
            let g = |k: &str| state.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or(Json::Null);
            let mut out = vec![
                ("key".to_string(), key),
                ("view".into(), sim.view(state)?),
                ("log".into(), g("log")),
            ];
            if g("domain") == s("title") {
                if let Some(t) = g("title").as_str().and_then(|id| p.title(id)) {
                    if !t.angles.is_empty() {
                        out.push((
                            "angle".into(),
                            Json::Arr(vec![Json::Int(angle_of(state, t)), Json::Int(1 + t.angles.len() as i64)]),
                        ));
                    }
                }
            }
            Ok(Json::Obj(out))
        };
        let mut steps = vec![step(Json::Null, &state)?];
        let keys = self.str("keys").unwrap_or_default();
        for key in keys.split(',').filter(|k| !unicode::strip(k).is_empty()) {
            let key = unicode::strip(key);
            if let Err(e) = sim.press(&mut state, key) {
                if e.kind == "SimError" {
                    return oncemore_err("OncemoreError", e.message, None);
                }
                return Err(e);
            }
            steps.push(step(s(key), &state)?);
        }
        let mut lines = vec![];
        for st in &steps {
            let v = st.get("view").and_then(Json::as_arr).cloned().unwrap_or_default();
            let shown = match v.first().and_then(Json::as_str) {
                Some("menu") => {
                    let m = v[1].as_str().and_then(|id| p.menu(id));
                    let Some(m) = m else {
                        return raise("AttributeError", "'NoneType' object has no attribute 'buttons'");
                    };
                    let b = if m.buttons.is_empty() {
                        "-".to_string()
                    } else {
                        let n = m.buttons.len() as i64;
                        let mut i = match &v[2] {
                            Json::Int(i) => i - 1,
                            other => return raise("TypeError", format!("unsupported operand type(s) for -: '{}' and 'int'", other.class())),
                        };
                        if i < 0 {
                            i += n;
                        }
                        if i < 0 || i >= n {
                            return raise("IndexError", "list index out of range");
                        }
                        m.buttons[i as usize].id.clone()
                    };
                    format!("menu {}, button {b}", v[1].to_str())
                }
                Some("title") => {
                    let angle = match st.get("angle").and_then(Json::as_arr) {
                        Some(a) => format!(", angle {} of {}", a[0].to_str(), a[1].to_str()),
                        None => String::new(),
                    };
                    format!("title {}, chapter {}{angle}", v[1].to_str(), v[2].to_str())
                }
                _ => "stopped".into(),
            };
            let key = match st.get("key") {
                Some(Json::Str(k)) => k.clone(),
                _ => "start".into(),
            };
            lines.push(format!("{}  {shown}", pad(&key, 8, true)));
        }
        let data = obj(vec![("steps", Json::Arr(steps)), ("state", Json::Obj(state))]);
        self.result(data, lines.join("\n"))
    }

    /// `oncemore build` (DVD, step 10a, §435; Blu-ray and AVCHD, step 10b,
    /// §436) and `oncemore iso` (step 10b) on the production Env; a build
    /// request, --at and the web version are not ported yet
    fn build_disc(&mut self, iso: bool) -> Result<i32> {
        let command = if iso { "iso" } else { "build" };
        let needs = "the build (encode, menu, the disc writers)";
        if self.str("request").is_some_and(|r| !r.is_empty()) || self.str("at").is_some_and(|a| !a.is_empty()) {
            return not_ported(command, needs);
        }
        let fmt = self.str("format").filter(|f| !f.is_empty());
        let mut p = self.load(&self.str("project").unwrap_or_default(), true, fmt.as_deref())?;
        let fmt = fmt.unwrap_or_else(|| p.disc.format.to_str());
        if fmt == "web" {
            return not_ported(command, needs);
        }
        let iso_tool = self.str("iso_tool").unwrap_or_else(|| "auto".into());
        if iso && fmt == "bluray" && iso_tool != "auto" && iso_tool != "builtin" {
            return crate::errors::oncemore(
                "OncemoreError",
                "Blu-ray images are written by the built-in UDF 2.50 writer",
                vec![("hint", s("Leave out --iso-tool."))],
            );
        }
        let what = match (iso, fmt.as_str()) {
            (true, "bluray") => "bluray_iso",
            (true, _) => "iso",
            (false, "bluray") => "bluray",
            (false, "avchd") => "avchd",
            _ => "dvd",
        };
        let py311 = self.env.flavor.minor == 11;
        let out = self.str("output").unwrap_or_default();
        let (fast, keep, cache) = (self.flag("fast"), self.flag("keep_work"), !self.flag("no_cache"));
        let build_dir = self.str("build_dir").filter(|d| !d.is_empty());
        let font = self.env.font.clone();
        let cands = font_candidates(&self.env.home);
        let res = crate::prodenv::build_any(what, &mut p, &out, &mut self.rep, fast, keep, cache, &iso_tool,
                                            build_dir.as_deref(), font, cands, py311)?;
        let g = |k: &str| res.get(k).cloned().unwrap_or(Json::Null);
        let gib = |k: &str| format!("{} GiB", crate::py::fixed(g(k).f() / (1u64 << 30) as f64, 2));
        let human = match what {
            "bluray_iso" => format!("Blu-ray image written to {} ({}, UDF 2.50)", g("iso").to_str(), gib("iso_bytes")),
            "iso" => {
                let mut msg = format!("ISO written to {} ({}, {})", g("iso").to_str(), gib("iso_bytes"), g("iso_tool").to_str());
                let lb = g("layer_break");
                if lb.truthy() {
                    let f = |k: &str| lb.get(k).cloned().unwrap_or(Json::Null).to_str();
                    msg += &format!(
                        "\nLayer break: sector {} (title {}, chapter {}); give it to the burning tool, as `oncemore burn` does",
                        f("sector"),
                        f("title"),
                        f("chapter")
                    );
                }
                msg
            }
            "avchd" => format!(
                "AVCHD written to {} ({}); copy the folder PRIVATE to the root of an SD card or USB stick",
                g("avchd").to_str(),
                gib("bytes")
            ),
            "bluray" => format!("BDMV written to {} ({})", g("bdmv").to_str(), gib("bytes")),
            _ => format!("VIDEO_TS written to {} ({})", g("video_ts").to_str(), gib("bytes")),
        };
        self.result(res, human)
    }

    fn convert_chapter_menu(&mut self) -> Result<i32> {
        let title = self.str("title").unwrap_or_default();
        let build = |data: &Json, path: &str, check: bool| self.build(data, path, check, None);
        let res = convertmenu::convert_file(&self.str("project").unwrap_or_default(), &title, &build, self.v313())?;
        let pages: Vec<String> = res.get("menus").and_then(Json::as_arr).cloned().unwrap_or_default().iter().map(Json::to_str).collect();
        let human = format!(
            "The chapter menu of title '{title}' is now {} ordinary menu{}: {}. It no longer follows the title's chapters.",
            pages.len(),
            if pages.len() > 1 { "s" } else { "" },
            pages.join(", ")
        );
        self.result(res, human)
    }

    fn chapters(&mut self) -> Result<i32> {
        if let Some(t) = self.str("template") {
            if !t.is_empty() {
                let path = namelist::write_template(&t)?;
                let human = format!(
                    "Wrote {path}: write the team names in column B, one a row, then run oncemore chapters <project> --names {}",
                    shlex_quote(&path)
                );
                return self.result(obj(vec![("template", Json::Str(path))]), human);
            }
        }
        let given = |k: &str| self.str(k).is_some_and(|v| !v.is_empty());
        if !given("project") || !given("names") {
            return oncemore_err("OncemoreError", "give a project and --names (or --template FILE.xlsx)", None);
        }
        not_ported("chapters", "the silences and the marker sound found in the recording (silencechapters, ffmpeg)")
    }

    /// _chapter_title(project, wanted)
    fn chapter_title<'p>(&self, p: &'p Project) -> Result<&'p Title> {
        let ids = || p.titles.iter().map(|t| t.id.clone()).collect::<Vec<_>>().join(", ");
        if let Some(w) = self.str("title").filter(|w| !w.is_empty()) {
            return match p.title(&w) {
                Some(t) => Ok(t),
                None => oncemore_err("OncemoreError", format!("no title {}", py::repr_str(&w)), Some(&format!("titles: {}", ids()))),
            };
        }
        if p.titles.len() != 1 {
            return oncemore_err(
                "OncemoreError",
                "the project has several titles: say which with --title ID",
                Some(&format!("titles: {}", ids())),
            );
        }
        Ok(&p.titles[0])
    }

    /// chapterfile.fps_of(project, title), the title not inspected
    fn fps_of(p: &Project) -> Vec<Json> {
        let mut fps = crate::clips::title_fps(None, p);
        if p.disc.format.as_str() == Some("bluray")
            && p.disc.bluray_video.as_str().unwrap_or("1080") == "720"
            && (fps == (25, 1) || fps == (30000, 1001))
        {
            fps = (2 * fps.0, fps.1);
        }
        vec![Json::Int(fps.0), Json::Int(fps.1)]
    }

    fn import_chapters(&mut self) -> Result<i32> {
        let path = project::resolve_project_path(&self.str("project").unwrap_or_default());
        let mut data = self.read(&path)?;
        let p = self.build(&data, &path, false, None)?;
        let title = self.chapter_title(&p)?;
        let file = self.str("file").unwrap_or_default();
        let raw = {
            use std::io::Read;
            let mut f = pypath::open_rb(&file)?;
            let mut b = vec![];
            f.read_to_end(&mut b).map_err(|e| pypath::os_error(&e, &file))?;
            b
        };
        let text = chapterfile::decode(&raw)?;
        let want = self.str("format").filter(|f| f != "auto");
        let (found, fmt) = chapterfile::parse(&text, want.as_deref())?;
        let entries = chapterfile::entries(&found, &Self::fps_of(&p))?;
        let tid = title.id.clone();
        if let Json::Obj(top) = &mut data {
            if let Some((_, Json::Arr(titles))) = top.iter_mut().find(|(k, _)| k == "titles") {
                if let Some(Json::Obj(t)) = titles.iter_mut().find(|t| t.get("id") == Some(&Json::Str(tid.clone()))) {
                    json::set(t, "chapters", entries.clone());
                }
            }
        }
        self.build(&data, &path, false, None)?;
        write_json(&path, &data, true)?;
        let chapters = entries.as_arr().cloned().unwrap_or_default();
        let lines: Vec<String> = chapters
            .iter()
            .enumerate()
            .map(|(k, c)| match c {
                Json::Obj(_) => format!(
                    "  {:02}  {}  {}",
                    k + 1,
                    c.get("time").map(Json::to_str).unwrap_or_default(),
                    c.get("name").map(Json::to_str).unwrap_or_default()
                ),
                other => format!("  {:02}  {}", k + 1, other.to_str()),
            })
            .collect();
        let human = format!(
            "{} chapter(s) from {file} ({fmt}) in {}:\n{}\n\nWritten to {path}",
            chapters.len(),
            py::repr_str(&tid),
            lines.join("\n")
        );
        let res = obj(vec![
            ("project", Json::Str(path)),
            ("title", Json::Str(tid)),
            ("format", Json::Str(fmt)),
            ("chapters", entries),
        ]);
        self.result(res, human)
    }

    fn export_chapters(&mut self) -> Result<i32> {
        let p = self.load(&self.str("project").unwrap_or_default(), false, None)?;
        let title = self.chapter_title(&p)?;
        if title.clip_chapters {
            return not_ported("export-chapters", "the clips' lengths (encode.probe) for a chapter at every clip");
        }
        let output = self.str("output");
        let fmt = match self.str("format").filter(|f| !f.is_empty()) {
            Some(f) => f,
            None if output.as_deref().unwrap_or("").to_lowercase().ends_with(".xml") => "xml".into(),
            None => "text".into(),
        };
        let fps = Self::fps_of(&p);
        let mut chapters = vec![];
        for (k, t) in title.chapters.iter().enumerate() {
            let name = match title.chapter_names.get(k) {
                Some(Json::Str(n)) => Some(n.clone()),
                Some(Json::Null) | None => None,
                Some(other) => Some(other.to_str()),
            };
            chapters.push((chapterfile::keep_frame(*t, &fps)?, name));
        }
        let text = chapterfile::write(&chapters, &fmt)?;
        let tid = title.id.clone();
        if let Some(out) = output.filter(|o| !o.is_empty()) {
            pyos::write(&out, text.as_bytes())?;
            let res = obj(vec![
                ("path", Json::Str(pypath::abspath(&out))),
                ("format", s(&fmt)),
                ("title", s(&tid)),
                ("chapters", Json::Int(chapters.len() as i64)),
            ]);
            let human = format!("{} chapter(s) of {} written to {out} ({fmt})", chapters.len(), py::repr_str(&tid));
            self.result(res, human)
        } else {
            let human = text.trim_end_matches('\n').to_string();
            let res = obj(vec![
                ("format", s(&fmt)),
                ("title", s(&tid)),
                ("chapters", Json::Int(chapters.len() as i64)),
                ("text", Json::Str(text)),
            ]);
            self.result(res, human)
        }
    }

    // -- step 9c: clean, cache and template (DECISIONS §430) --

    /// settings' view of this run's environment
    fn settings_env(&self) -> RunSettings<'_> {
        RunSettings(self.env)
    }

    /// the folder of `args.project` and whether it holds a project
    fn project_base(&self) -> (String, String) {
        let given = self.str("project").unwrap_or_default();
        let path = pypath::abspath(&given);
        let base = if pyos::isdir(&path) { path.clone() } else { pypath::dirname(&path) };
        (path, base)
    }

    fn clean(&mut self) -> Result<i32> {
        let given = self.str("project").unwrap_or_default();
        let (path, base) = self.project_base();
        if !pyos::exists(&path) || !pyos::isfile(&pypath::join(&base, project::PROJECT_FILENAME)) {
            return oncemore_err("OncemoreError", format!("{given}: project file not found"), None);
        }
        let cache = crate::settings::cache_dir(&self.settings_env(), &base)?;
        let mut size: i64 = 0;
        for f in pyos::walk_files(&cache) {
            if let Ok(m) = std::fs::metadata(&f) {
                size += m.len() as i64;
            }
        }
        pyos::rmtree(&cache);
        let mib = py::fixed(size as f64 / (1u64 << 20) as f64, 1);
        self.result(
            obj(vec![("removed", Json::Str(cache.clone())), ("bytes", Json::Int(size))]),
            format!("Removed {cache} ({mib} MiB); the next build encodes everything again"),
        )
    }

    fn cache(&mut self) -> Result<i32> {
        let env = RunSettings(self.env);
        if let Some(Json::Str(limit)) = self.args.get("limit").cloned() {
            let gb = if limit == "default" {
                Json::Null
            } else {
                match py::float_of(&limit) {
                    Ok(x) => Json::Float(x),
                    Err(_) => {
                        return oncemore_err(
                            "OncemoreError",
                            format!("--limit {limit}: a number of GB, 0 for none, or default"),
                            None,
                        )
                    }
                }
            };
            if let Err(e) = crate::settings::set_cache_limit(&env, &gb) {
                if e.kind != "ValueError" {
                    return Err(e);
                }
                return oncemore_err("OncemoreError", format!("--limit {limit}: {}", e.message), None);
            }
        }
        if self.flag("clear") {
            if !self.str("project").is_some_and(|p| !p.is_empty()) {
                return oncemore_err("OncemoreError", "--clear needs the project", None);
            }
            return self.clean();
        }
        let gb = crate::settings::cache_limit_gb(&env)?;
        let (from_env, bad) = crate::settings::cache_limit_env(&env)?;
        let mut res = vec![("limit_gb", gb.clone()), ("env", Json::Bool(from_env != Json::Null))];
        let mut line = format!(
            "Limit: {}",
            if gb.truthy() { format!("{} GB per project", py::g_any(py::to_float(&gb)?)) } else { "none".into() }
        );
        if let Json::Str(b) = &bad {
            self.rep.warn(&Json::Str(format!(
                "ONCEMORE_CACHE_LIMIT={} is not a limit (a number of GB from 1, or 0 for none): not used",
                py::repr_str(b)
            )));
        }
        let given = self.str("project").unwrap_or_default();
        if !given.is_empty() {
            let (_, base) = self.project_base();
            if !pyos::isfile(&pypath::join(&base, project::PROJECT_FILENAME)) {
                return oncemore_err("OncemoreError", format!("{given}: project file not found"), None);
            }
            let store = pypath::join(&crate::settings::cache_dir(&env, &base)?, "encode");
            let entries = crate::buildflow::cache_entries(&store);
            let bytes: i64 = entries.iter().map(|e| e.1).sum();
            res.push(("cache", Json::Str(store.clone())));
            res.push(("entries", Json::Int(entries.len() as i64)));
            res.push(("bytes", Json::Int(bytes)));
            line = format!(
                "{store}: {} encoded title(s) and menu(s), {} GB\n{line} (the entries used longest ago are removed past it when a build ends)",
                entries.len(),
                py::fixed(bytes as f64 / 1e9, 2)
            );
        }
        self.result(obj(res), line)
    }

    /// projecttemplates.library() for this run's $HOME
    fn templates_root(&self) -> String {
        let home = self.env.home.clone();
        let get = |k: &str| if k == "HOME" { Some(home.clone()) } else { std::env::var(k).ok() };
        crate::projecttemplates::library(&crate::usertemplates::library(&get, &self.env.home))
    }

    fn template(&mut self) -> Result<i32> {
        let act = self.str("template_command").unwrap_or_default();
        let root = self.templates_root();
        let v313 = self.v313();
        if act == "list" {
            let items = crate::projecttemplates::list_templates(&root, v313)?;
            let mut lines = vec![];
            for x in items.as_arr().cloned().unwrap_or_default() {
                let g = |k: &str| x.get(k).cloned().unwrap_or(Json::Null);
                let titles = g("titles").as_arr().cloned().unwrap_or_default();
                let ids: Vec<String> =
                    titles.iter().map(|t| text_of(&t.get("id").cloned().unwrap_or(Json::Null))).collect();
                lines.push(format!(
                    "{} {}  ({} title(s): {})",
                    pad(&text_of(&g("id")), 24, false),
                    text_of(&g("name")),
                    titles.len(),
                    ids.join(", ")
                ));
            }
            let human = if lines.is_empty() { format!("No project templates in {root}.") } else { lines.join("\n") };
            return self.result(obj(vec![("templates", items), ("folder", Json::Str(root))]), human);
        }
        // (the MCP tool import_from_template gives its argument as it came)
        let tid = self.args.get("name").cloned().unwrap_or(Json::Null);
        let done = self.template_act(&act, &root, &tid);
        match done {
            Err(e) if e.kind == "FileNotFoundError" => {
                let message = if act != "save" {
                    format!("no project template {}", tid.repr())
                } else {
                    let f = os_parts(&e.message).map(|(_, p)| p).unwrap_or(e.message.clone());
                    format!("not found: {f}")
                };
                oncemore_err("OncemoreError", message, Some("oncemore template list shows them."))
            }
            Err(e) if e.kind == "ValueError" => {
                let m = e.message.split('\0').next().unwrap_or("").to_string();
                oncemore_err("OncemoreError", m, None)
            }
            other => other,
        }
    }

    fn template_act(&mut self, act: &str, root: &str, tid: &Json) -> Result<i32> {
        use crate::projecttemplates as pt;
        let v313 = self.v313();
        let tid = tid.clone();
        match act {
            "save" => {
                let path = project::resolve_project_path(&self.str("project").unwrap_or_default());
                let data = self.read(&path)?;
                let created = now_iso();
                let id = pt::save(
                    root,
                    &data,
                    &tid,
                    &pypath::dirname(&path),
                    &self.env.home,
                    crate::update::version().as_str(),
                    &created,
                )?;
                let folder = pypath::join(root, &id);
                self.result(
                    obj(vec![("id", Json::Str(id.clone())), ("folder", Json::Str(folder))]),
                    format!("Saved project template {} in {root}", py::repr_str(&id)),
                )
            }
            "new" => {
                let folder = self.str("folder").unwrap_or_default();
                let res = pt::new(root, &tid, &folder, self.flag("force"), v313)?;
                let slots = res.get("slots").and_then(Json::as_arr).cloned().unwrap_or_default();
                let empty: Vec<String> = slots.iter().map(Json::repr).collect();
                let mut human = format!("Created {}", text_of(&res.get("project").cloned().unwrap_or(Json::Null)));
                if !slots.is_empty() {
                    human.push_str(&format!(
                        "\n\nAdd the recording of title(s) {} (their source) before building.",
                        empty.join(", ")
                    ));
                }
                self.result(res, human)
            }
            "rename" => {
                let new_name = self.str("new_name").unwrap_or_default();
                pt::rename(root, &tid, &Json::str(&new_name), v313)?;
                self.result(
                    obj(vec![("id", tid.clone()), ("name", Json::str(&new_name))]),
                    format!("Renamed {} to {}", tid.repr(), py::repr_str(&new_name)),
                )
            }
            "delete" => {
                pt::delete(root, &tid)?;
                self.result(
                    obj(vec![("deleted", tid.clone())]),
                    format!("Deleted project template {}", tid.repr()),
                )
            }
            "import" => {
                let path = project::resolve_project_path(&self.str("project").unwrap_or_default());
                let (mut menus, disc, titles) = (self.flag("menus"), self.flag("disc"), self.flag("titles"));
                if !(menus || disc || titles) {
                    menus = true;
                }
                let dir = pypath::dirname(&path);
                let mut parts = pt::Parts { menus, disc, titles, write: false };
                let data = self.read(&path)?;
                let host = CliHost::new(self.env, &data, &path);
                let (made, _) = pt::import_parts(root, &tid, &data, &dir, &parts, &host, v313)?;
                self.build(&made, &path, false, None)?;
                parts.write = true;
                let data = self.read(&path)?;
                let host = CliHost::new(self.env, &data, &path);
                let (made, report) = pt::import_parts(root, &tid, &data, &dir, &parts, &host, v313)?;
                write_json(&path, &made, true)?;
                let r = |k: &str| report.get(k).cloned().unwrap_or(Json::Null);
                let list = |v: Json| -> Vec<String> { v.as_arr().cloned().unwrap_or_default().iter().map(text_of).collect() };
                let added = list(r("menus")).join(", ");
                let mut lines = vec![format!("Added menu(s): {}", if added.is_empty() { "none" } else { &added })];
                if let Json::Obj(renamed) = r("renamed") {
                    for (a, b) in renamed {
                        lines.push(format!("  {a} is now {} (the project has a menu {a})", text_of(&b)));
                    }
                }
                if r("disc").truthy() {
                    lines.push(format!("Disc settings: {}", list(r("disc")).join(", ")));
                }
                if r("titles").truthy() {
                    lines.push(format!("Title settings on: {}", list(r("titles")).join(", ")));
                }
                for x in r("skipped").as_arr().cloned().unwrap_or_default() {
                    lines.push(format!("Not taken: {}", json::dumps_with(&x, false, false)));
                }
                let mut res = vec![("project".to_string(), Json::Str(path.clone()))];
                if let Json::Obj(items) = report {
                    res.extend(items);
                }
                self.result(Json::Obj(res), lines.join("\n"))
            }
            _ => oncemore_err("OncemoreError", "give save, new, list, rename, delete or import", None),
        }
    }
    // -- end of step 9c --

    fn contract(&mut self) -> Result<i32> {
        let doc = contract();
        let mut text = String::new();
        presets::indented(&doc, 0, &mut text);
        self.result(doc, text)
    }
}

// -- step 9c --

/// settings.Env of a run: its $HOME, config folder and $ONCEMORE_CACHE,
/// the process's other variables
struct RunSettings<'a>(&'a Env);

impl crate::settings::Env for RunSettings<'_> {
    fn getenv(&self, name: &str) -> Option<String> {
        match name {
            "HOME" => Some(self.0.home.clone()),
            "ONCEMORE_CONFIG" => Some(self.0.config_dir.clone()),
            "ONCEMORE_CACHE" => self.0.cache.clone(),
            _ => std::env::var(name).ok(),
        }
    }
    fn platform(&self) -> String {
        crate::settings::ProcessEnv.platform()
    }
}

/// str(v) of a value json.load made
fn text_of(v: &Json) -> String {
    match v {
        Json::Str(s) => s.clone(),
        other => other.repr(),
    }
}

/// datetime.now().astimezone().isoformat(timespec="seconds")
fn now_iso() -> String {
    crate::gui::sys::now_iso()
}

/// Simulator.angle(s, t)
fn angle_of(s: &[(String, Json)], t: &Title) -> i64 {
    let a = match s.iter().find(|(k, _)| k == "angle").map(|(_, v)| v) {
        Some(Json::Int(i)) => *i,
        Some(Json::Bool(b)) => *b as i64,
        Some(_) => return 1,
        None => 1,
    };
    if 1 <= a && a <= 1 + t.angles.len() as i64 {
        a
    } else {
        1
    }
}

/// The command's work is not ported yet: said as an error, NOT_PORTED.
fn not_ported<T>(command: &str, needs: &str) -> Result<T> {
    crate::errors::oncemore(
        "NotPorted",
        format!("oncemore {command} is not in the Rust core yet: it needs {needs}"),
        vec![
            ("hint", s("Run it with the Python oncemore for now (python -m oncemore).")),
            ("details", obj(vec![("code", s("not_ported")), ("params", obj(vec![("command", s(command))]))])),
        ],
    )
}

/// contract.COMMANDS: capability, command, description
const COMMANDS: [(&str, &str, &str); 15] = [
    ("disc.create_project", "init", "create a sample project"),
    ("disc.test_disc", "testdisc", "create a disc project for testing a set-top player"),
    ("disc.validate", "validate", "check project, media and size"),
    ("disc.menu_from_psd", "import-psd", "make a menu from a layered Photoshop file"),
    ("disc.simulate", "simulate", "press remote-control keys on the project (no encoding)"),
    ("disc.author", "build", "author VIDEO_TS (or a Blu-ray BDMV) into a directory"),
    ("disc.image", "iso", "build and write an ISO image"),
    ("disc.batch_images", "batch", "one verified DVD image per row of a CSV, with a manifest"),
    ("disc.queue_builds", "queue", "build several projects one after another, each into its own output folder"),
    (
        "disc.build_request",
        "request",
        "check a typed build request (titles, chapters, menu texts, subtitle tracks) and give the token build / iso --request --confirm need",
    ),
    ("disc.burn", "burn", "write a disc image to a blank DVD or BD"),
    ("disc.chapter_suggestions", "scenes", "find the scene changes in a video: chapter suggestions"),
    (
        "disc.chapters_from_silence",
        "chapters",
        "chapters where a recording falls silent, named from an Excel or CSV list, with a menu of the names",
    ),
    ("disc.transcode", "transcode", "encode titles now; the next build or iso reuses them"),
    ("disc.preview_menu", "preview-menu", "render a menu to PNG"),
];

/// contract.contract()
pub fn contract() -> Json {
    let id = "oncemore";
    let cmds = &COMMANDS;
    let strs = |xs: &[&str]| Json::Arr(xs.iter().map(|x| s(x)).collect());
    obj(vec![
        ("skill_id", s(id)),
        ("id", s(id)),
        ("version", Json::Str(cli::version())),
        ("contract_version", s("1.0")),
        (
            "provides",
            Json::Arr(
                cmds.iter()
                    .map(|(cap, cmd, _)| {
                        obj(vec![("id", s(cap)), ("lifecycle", s("STABLE")), ("tool_id", Json::Str(format!("{id}/{cmd}")))])
                    })
                    .collect(),
            ),
        ),
        ("dependencies", Json::Arr(vec![])),
        ("vendored", strs(&["bdmvkit", "vtskit", "udfkit", "dvdcc"])),
        (
            "external_tools",
            obj(vec![("required", strs(&["ffmpeg", "ffprobe"])), ("report", strs(&["oncemore", "doctor", "--json"]))]),
        ),
        (
            "not_provided",
            strs(&[
                "editing, grading or mixing the titles (the video production Skills)",
                "copy protection of any kind",
                "network access (but the app's own Help > Check for Updates, when asked, and one check at start if the person turned it on)",
            ]),
        ),
        (
            "tools",
            Json::Arr(
                cmds.iter()
                    .map(|(_, cmd, desc)| {
                        obj(vec![("tool_id", Json::Str(format!("{id}/{cmd}"))), ("command", s(cmd)), ("description", s(desc))])
                    })
                    .collect(),
            ),
        ),
        (
            "build_request",
            obj(vec![
                ("schema", s("oncemore/build-request@1")),
                ("schema_file", s("schema/build-request.schema.json")),
                ("check", strs(&["oncemore", "request", "<request.json>", "--json"])),
                (
                    "run",
                    strs(&["oncemore", "iso", "--request", "<request.json>", "--confirm", "<token>", "-o", "<disc.iso>", "--json"]),
                ),
                (
                    "confirm",
                    s("the token is the request's SHA-256 with the size and modification time of every file it names; a changed request or file needs a new one"),
                ),
                ("verified", s("a DVD image is read back: each title's chapters are the request's")),
            ]),
        ),
        (
            "execution",
            obj(vec![
                ("canonical_invocation", strs(&["oncemore", "<command>", "...", "--json"])),
                ("output", s("JSON Lines on stdout with --json; the last line is the result")),
                ("mcp", strs(&["oncemore", "mcp"])),
                ("network", Json::Bool(false)),
                ("shell", Json::Bool(false)),
            ]),
        ),
    ])
}

/// The commands that run for real here, and what each of the others needs.
pub const NOT_PORTED_COMMANDS: [(&str, &str); 23] = [
    ("doctor", "the programs' checks (tools)"),
    ("init", "the sample project and its media (scaffold, ffmpeg)"),
    ("testdisc", "the test disc's media (testdisc, ffmpeg)"),
    ("split-disc", "the media checks (build.inspect, ffprobe)"),
    ("import-psd", "the menu's pictures written (psdmenu's files)"),
    ("scenes", "the scene changes found (encode, ffmpeg)"),
    ("request", "the media checks (build.inspect, ffprobe)"),
    ("build", "the build (encode, menu, the disc writers)"),
    ("export-mp4", "the build (encode)"),
    ("iso", "the build (encode, menu, the disc writers)"),
    ("batch", "the build (encode, menu, the disc writers)"),
    ("queue", "the build (encode, menu, the disc writers)"),
    ("burn", "the burner (burn)"),
    ("transcode", "the encoder (encode)"),
    ("preview-menu", "the menus' pictures (menu, ffmpeg)"),
    ("print-files", "the printables' pictures (printables, ffmpeg)"),
    ("import-disc", "the disc reader (discread)"),
    ("gui", "the app's server (web)"),
    ("mcp", "the MCP server (mcp)"),
    ("validate", "the media checks (build.inspect, ffprobe); --no-media runs"),
    ("simulate", "the menus' layout (menu.MenuBuilder) and clips' lengths (encode.probe); --simple-layout runs"),
    ("chapters", "the silences found (silencechapters, ffmpeg); --template runs"),
    ("export-chapters", "the clips' lengths (encode.probe) for a chapter at every clip"),
];

/// `python -m oncemore ARGS`: the exit status; the output in `io`.
pub fn run(argv: &[String], env: &Env, io: &mut Io) -> i32 {
    let ns = match cli::parse(argv, env.flavor, env.columns, io) {
        Ok(ns) => ns,
        Err(Stop(code)) => return code,
    };
    let json_mode = ns.get("json").is_some_and(Json::truthy);
    let verbose = ns.get("verbose").is_some_and(Json::truthy);
    let func = ns.str("func").unwrap_or_default();
    // -- step 8d: `oncemore mcp`, the MCP server on stdio (DECISIONS §422) --
    if func == "cmd_mcp" {
        let roots = ns.get("root").and_then(Json::as_arr).map(|r| r.iter().map(Json::to_str).collect());
        return crate::mcp::serve(roots, env);
    }
    // -- end of step 8d --
    let mut r = Run { args: ns, env, rep: Reporter::new(json_mode, verbose, env.stderr_tty) };
    let done = match func.as_str() {
        "cmd_new" => r.new_project(),
        "cmd_validate" => r.validate(),
        "cmd_simulate" => r.simulate(),
        "cmd_convert_chapter_menu" => r.convert_chapter_menu(),
        "cmd_chapters" => r.chapters(),
        "cmd_import_chapters" => r.import_chapters(),
        "cmd_export_chapters" => r.export_chapters(),
        "cmd_contract" => r.contract(),
        "cmd_clean" => r.clean(),
        "cmd_cache" => r.cache(),
        "cmd_template" => r.template(),
        "cmd_build" => r.build_disc(false),
        "cmd_iso" => r.build_disc(true),
        other => {
            let name = other.trim_start_matches("cmd_").replace('_', "-");
            let name = if name == "preview" { "preview-menu".to_string() } else { name };
            let needs = NOT_PORTED_COMMANDS.iter().find(|(c, _)| *c == name).map_or("modules not ported yet", |x| x.1);
            not_ported(&name, needs)
        }
    };
    let code = match done {
        Ok(c) => c,
        Err(e) if e.kind == "NotPorted" => {
            let x = taken_apart(&e);
            let hint = x.extra.iter().find(|(k, _)| k == "hint").map(|(_, v)| v.clone()).unwrap_or(Json::Null);
            let details = match x.extra.iter().find(|(k, _)| k == "details") {
                Some((_, Json::Obj(d))) => d.clone(),
                _ => vec![],
            };
            let _ = r.rep.error(&Json::str(&x.message), &hint, &details);
            NOT_PORTED
        }
        Err(e) => failed(&e, &mut r.rep),
    };
    io.out.push_str(&r.rep.out);
    io.err.push_str(&r.rep.err);
    code
}

// -- step 8d: what the MCP server runs of the command line (DECISIONS §422) --

/// From now on this thread keeps the menu fonts it finds and measures, as
/// a long-lived Python process keeps them (project._LABEL_FONTS).
pub fn keep_fonts() {
    KEEP_FONTS.with(|k| k.set(true));
}

/// `func` run on `args` as mcp.Server.run_cli runs it: the JSON Lines its
/// reporter wrote, and its error as it was raised.
pub fn run_for_mcp(func: &str, args: Namespace, env: &Env) -> (String, Result<i32>) {
    let mut r = Run { args, env, rep: Reporter::new(true, false, false) };
    let done = match func {
        "cmd_validate" => r.validate(),
        "cmd_simulate" => r.simulate(),
        "cmd_convert_chapter_menu" => r.convert_chapter_menu(),
        "cmd_template" => r.template(),
        other => not_ported(other, "modules not ported yet"),
    };
    (r.rep.out, done)
}

/// build_project(data, path, check_files) with the menu font found as the
/// command line finds it: the project, or its ProjectError.
pub fn build_for_mcp(env: &Env, data: &Json, path: &str, check_files: bool) -> Result<Box<Project>> {
    let r = Run { args: Namespace::default(), env, rep: Reporter::new(true, false, false) };
    r.build(data, path, check_files, None)
}

// -- end of step 8d --

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn helpers() {
        // NFD kana made one, as the Mac's file names may hold them
        assert_eq!(nfc("ヒラキ\u{3099}ノ角コ\u{3099}シック"), "ヒラギノ角ゴシック");
        assert_eq!(nfc("ハ\u{309A}"), "パ");
        let m = |n: &str, p: &str| fnmatch(&n.chars().collect::<Vec<_>>(), &p.chars().collect::<Vec<_>>());
        assert!(m("NotoSansCJK-Bold.ttc", "NotoSansCJK*-Bold.tt[cf]"));
        assert!(!m("NotoSansCJK-Bold.ttx", "NotoSansCJK*-Bold.tt[cf]"));
        assert!(m("NotoSansJP-Regular.otf", "NotoSansJP-*.[ot]tf"));
        assert_eq!(shlex_quote("t.xlsx"), "t.xlsx");
        assert_eq!(shlex_quote("a b.xlsx"), "'a b.xlsx'");
        assert_eq!(shlex_quote("it's"), "'it'\"'\"'s'");
        assert_eq!(shlex_quote(""), "''");
        assert_eq!(os_parts("[Errno 2] No such file or directory: 'a\\'b'"), Some((2, "a'b".into())));
        assert_eq!(os_parts("[Errno 28] No space left on device"), Some((28, String::new())));
        assert_eq!(pad("é", 3, true), "  é");
    }

    #[test]
    fn contract_lists_the_commands() {
        let c = contract();
        assert_eq!(c.get("tools").and_then(Json::as_arr).map(Vec::len), Some(15));
        assert_eq!(c.get("version").map(Json::to_str), Some(cli::version()));
    }
}
