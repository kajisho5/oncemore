//! oncemore.tools: finding ffmpeg, ffprobe and the ISO tools, what each
//! can do, `doctor`, the errors a failed program gives (`failed`,
//! `os_failure`), the job's controls (`CancelToken`) and the runner
//! (`run`), ported with Python's behaviour (DECISIONS §413).
//!
//! Every program is started through the `Host`: it is given the command,
//! its folder, its environment and where its output goes, and answers
//! with its exit status and output (or that it did not finish in time, or
//! an OSError). The parity cases answer from the case and record what was
//! asked; `ProcessHost` runs real programs with std::process. The
//! computer's facts `find` reads (the environment, which files are there
//! and may be run, PATH) are the host's too.

use std::collections::HashMap;
use std::sync::{Arc, Condvar, Mutex};

use crate::errors::{oncemore, PyErr, Result};
use crate::json::Json;
use crate::pypath::{basename, join};
use crate::settings::Env;
use crate::unicode;

pub const REQUIRED: [&str; 2] = ["ffmpeg", "ffprobe"];
pub const ISO_TOOLS: [&str; 5] = ["builtin", "hdiutil", "genisoimage", "mkisofs", "xorriso"];
pub const UDF_TOOLS: [&str; 4] = ["builtin", "hdiutil", "genisoimage", "mkisofs"];
pub const FFMPEG_KEGS: [&str; 2] = ["/opt/homebrew/opt/ffmpeg-full/bin", "/usr/local/opt/ffmpeg-full/bin"];

fn env_override(name: &str) -> Option<&'static str> {
    Some(match name {
        "ffmpeg" => "ONCEMORE_FFMPEG",
        "ffprobe" => "ONCEMORE_FFPROBE",
        "xorriso" => "ONCEMORE_XORRISO",
        "genisoimage" => "ONCEMORE_GENISOIMAGE",
        "mkisofs" => "ONCEMORE_MKISOFS",
        _ => return None,
    })
}

/// _VERSION_ARGS: None for hdiutil (no version), --version for the rest
fn version_args(name: &str) -> Option<Vec<&'static str>> {
    match name {
        "ffmpeg" | "ffprobe" => Some(vec!["-hide_banner", "-version"]),
        "xorriso" | "genisoimage" | "mkisofs" => Some(vec!["-version"]),
        "hdiutil" => None,
        _ => Some(vec!["--version"]),
    }
}

// -- the host ---------------------------------------------------------------

/// Where a program's stream goes (subprocess's stdin/stdout/stderr).
#[derive(Clone, Debug, PartialEq)]
pub enum Io {
    /// the parent's own
    Inherit,
    Pipe,
    DevNull,
    /// stderr into stdout (subprocess.STDOUT)
    Stdout,
    /// a file, appended to (a log oncemore has written its first line to)
    File(String),
}

/// A program to run, as subprocess.Popen is given it.
#[derive(Clone, Debug)]
pub struct Spawn {
    pub cmd: Vec<String>,
    pub cwd: Option<String>,
    /// variables set over the process's own (tools.run's `env`)
    pub env: Vec<(String, String)>,
    pub stdin: Io,
    pub stdout: Io,
    pub stderr: Io,
    pub text: bool,
    /// the time limit the program is waited for with (None: none)
    pub timeout: Option<Json>,
    /// a time limit kept by a watcher while its output is read (tools'
    /// _stream), not by the wait: hosts that record runs leave it out
    pub watch: Option<f64>,
    /// stopped when its stdout says nothing for this many seconds (encode's
    /// run_ffmpeg watchdog): real time, which hosts that record runs leave out
    pub stall: Option<f64>,
    /// Python starts it with subprocess.run, not tools.popen: a job's Stop
    /// and Pause leave it alone (it is waited for)
    pub alone: bool,
    /// its output is taken as it comes (`each`), and not given again at the end: pictures or sound, more than memory
    /// should hold. The program waits while `each` does
    pub passing: bool,
}

impl Spawn {
    pub fn new(cmd: Vec<String>) -> Spawn {
        Spawn {
            cmd,
            cwd: None,
            env: vec![],
            stdin: Io::Inherit,
            stdout: Io::Pipe,
            stderr: Io::Pipe,
            text: false,
            timeout: None,
            watch: None,
            stall: None,
            alone: false,
            passing: false,
        }
    }
}

/// How a program ended: its exit status (None: still running when its time
/// was up, then killed) and what came on its pipes (stdout with stderr when
/// stderr is Io::Stdout).
#[derive(Clone, Debug, Default)]
pub struct Ran {
    pub rc: Option<i64>,
    pub out: Vec<u8>,
    pub err: Vec<u8>,
    /// stopped for want of output (Spawn::stall)
    pub stalled: bool,
}

/// What oncemore asks of the computer.
pub trait Host: Env {
    fn isfile(&self, p: &str) -> bool;
    /// os.access(p, X_OK)
    fn executable(&self, p: &str) -> bool;
    /// os.access(p, W_OK)
    fn writable(&self, p: &str) -> bool;
    /// shutil.which(name)
    fn which(&self, name: &str) -> Option<String>;
    /// Oncemore.app's own ffmpeg folder (Contents/Resources/ffmpeg)
    fn bundled_dir(&self) -> String;
    /// (platform.system(), release(), machine(), the Python version)
    fn uname(&self) -> [String; 4];
    /// Whether what its programs answer is kept (kept.rs, §505): the real ones' only
    fn keeps(&self) -> bool {
        false
    }
    /// Run a program to its end. `each` is given its stdout (a pipe) as it
    /// comes. Err: an OSError starting it (FileNotFoundError: not there).
    fn spawn(&mut self, s: &Spawn, each: Option<&mut dyn FnMut(&[u8])>) -> Result<Ran>;
    /// tempfile.mkdtemp(prefix)
    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        crate::pyos::mkdtemp(prefix)
    }
    /// time.monotonic()
    fn monotonic(&self) -> f64;
    /// sum() of floats compensated (Python 3.12 and later) or not (3.11)
    fn compensated(&self) -> bool {
        true
    }
    /// whether the Python is 3.13 or later (json's words for a bad text)
    fn py313(&self) -> bool {
        true
    }
}

/// tools' caches (`_cache`): found programs and what each ffmpeg can do,
/// per process in Python; per Tools here.
#[derive(Default)]
pub struct Cache {
    found: HashMap<String, Option<String>>,
    asked: HashMap<(String, String, Option<String>), bool>,
}

/// The host and tools' cache, which the programs' callers share.
pub struct Tools<'a> {
    pub host: &'a mut dyn Host,
    pub cache: Cache,
}

impl<'a> Tools<'a> {
    pub fn new(host: &'a mut dyn Host) -> Tools<'a> {
        Tools { host, cache: Cache::default() }
    }

    pub fn is_macos(&self) -> bool {
        self.host.platform() == "darwin"
    }

    /// install_hint(names): a copy-pasteable install command
    pub fn install_hint(&self, names: &[String]) -> String {
        let mac = self.is_macos();
        let pkg = |n: &str| -> Option<String> {
            let p: Option<&str> = if mac {
                match n {
                    "ffmpeg" | "ffprobe" | "drawtext" => Some("ffmpeg-full"),
                    "xorriso" => Some("xorriso"),
                    "genisoimage" | "mkisofs" => Some("cdrtools"),
                    "iso" => None,
                    other => Some(other),
                }
            } else {
                match n {
                    "ffmpeg" | "ffprobe" | "drawtext" => Some("ffmpeg"),
                    "xorriso" => Some("xorriso"),
                    "genisoimage" | "mkisofs" | "iso" => Some("genisoimage"),
                    other => Some(other),
                }
            };
            p.map(|s| s.to_string())
        };
        let cmd = if mac { "brew install" } else { "sudo apt-get install -y" };
        let wanted: Vec<String> =
            if names.is_empty() { vec!["ffmpeg".into(), "iso".into()] } else { names.to_vec() };
        let mut out: Vec<String> = vec![];
        for n in &wanted {
            if let Some(p) = pkg(n) {
                if !p.is_empty() && !out.contains(&p) {
                    out.push(p);
                }
            }
        }
        format!("{cmd} {}", out.join(" "))
    }

    /// find(name): the program's path, or None
    pub fn find(&mut self, name: &str) -> Option<String> {
        if let Some(p) = self.cache.found.get(name) {
            return p.clone();
        }
        let mut path: Option<String> = None;
        let mut chosen = false;
        if let Some(var) = env_override(name) {
            if let Some(cand) = self.host.getenv(var).filter(|v| !v.is_empty()) {
                // (that program or none: no other is used in its place; §425)
                chosen = true;
                path = if self.host.isfile(&cand) { Some(cand) } else { self.host.which(&cand) };
            }
        }
        let ff = name == "ffmpeg" || name == "ffprobe";
        if path.is_none() && !chosen && ff {
            let cand = join(&self.host.bundled_dir(), name);
            if self.host.isfile(&cand) && self.host.executable(&cand) {
                path = Some(cand);
            }
        }
        if path.is_none() && !chosen && ff && self.is_macos() {
            for keg in FFMPEG_KEGS {
                let cand = join(keg, name);
                if self.host.executable(&cand) {
                    path = Some(cand);
                    break;
                }
            }
        }
        if path.is_none() && !chosen {
            path = self.host.which(name);
        }
        self.cache.found.insert(name.to_string(), path.clone());
        path
    }

    pub fn reset_cache(&mut self) {
        self.cache = Cache::default();
    }

    /// subprocess.run(cmd, capture_output=True, text=True, timeout=t).stdout,
    /// or None for an OSError or a SubprocessError (a time out)
    fn output(&mut self, cmd: Vec<String>, timeout: i64) -> Option<String> {
        let mut s = Spawn::new(cmd);
        s.text = true;
        s.alone = true;
        s.timeout = Some(Json::Int(timeout));
        match self.host.spawn(&s, None) {
            Ok(r) if r.rc.is_some() => Some(String::from_utf8_lossy(&r.out).into_owned()),
            _ => None,
        }
    }

    fn ask(&mut self, kind: &str, name: &str, ffmpeg: Option<&str>, args: &[&str], test: impl Fn(&str) -> bool) -> bool {
        let key = (kind.to_string(), name.to_string(), ffmpeg.map(str::to_string));
        if let Some(v) = self.cache.asked.get(&key) {
            return *v;
        }
        let prog = match ffmpeg.filter(|f| !f.is_empty()) {
            Some(f) => Some(f.to_string()),
            None => self.find("ffmpeg"),
        };
        let mut ok = false;
        if let Some(prog) = prog {
            let mut cmd = vec![prog];
            cmd.extend(args.iter().map(|a| a.to_string()));
            if let Some(out) = self.output(cmd, 30) {
                ok = test(&out);
            }
        }
        self.cache.asked.insert(key, ok);
        ok
    }

    /// drawtext_option(name, ffmpeg): whether drawtext has the option
    pub fn drawtext_option(&mut self, name: &str, ffmpeg: Option<&str>) -> bool {
        let n: Vec<char> = name.chars().collect();
        self.ask("drawtext_option", name, ffmpeg, &["-hide_banner", "-h", "filter=drawtext"], |out| {
            line_starts(out, |s, i| ws_then(s, i, |s, j| word_then_space(s, j, &n)))
        })
    }

    /// has_filter(name, ffmpeg)
    pub fn has_filter(&mut self, name: &str, ffmpeg: Option<&str>) -> bool {
        let n: Vec<char> = name.chars().collect();
        self.ask("filter", name, ffmpeg, &["-hide_banner", "-filters"], |out| {
            line_starts(out, |s, i| ws_then(s, i, |s, j| token_then(s, j, None, |s, k| ws_then1(s, k, |s, m| word_then_space(s, m, &n)))))
        })
    }

    /// has_encoder(name, ffmpeg)
    pub fn has_encoder(&mut self, name: &str, ffmpeg: Option<&str>) -> bool {
        let n: Vec<char> = name.chars().collect();
        self.ask("encoder", name, ffmpeg, &["-hide_banner", "-encoders"], |out| {
            line_starts(out, |s, i| ws_then(s, i, |s, j| token_then(s, j, Some(6), |s, k| ws_then1(s, k, |s, m| word_then_space(s, m, &n)))))
        })
    }

    /// has_drawtext(ffmpeg)
    pub fn has_drawtext(&mut self, ffmpeg: Option<&str>) -> bool {
        let n: Vec<char> = "drawtext".chars().collect();
        self.ask("drawtext", "", ffmpeg, &["-hide_banner", "-filters"], |out| {
            line_starts(out, |s, i| ws_then(s, i, |s, j| token_then(s, j, None, |s, k| ws_then1(s, k, |s, m| word_then_space(s, m, &n)))))
        })
    }

    /// version(name): the program's version, "present", "unknown" or None
    pub fn version(&mut self, name: &str) -> Option<String> {
        let path = self.find(name)?;
        let Some(args) = version_args(name) else {
            return Some("present".into());
        };
        let mut s = Spawn::new([vec![path], args.iter().map(|a| a.to_string()).collect()].concat());
        s.text = true;
        s.alone = true;
        s.timeout = Some(Json::Int(30));
        let r = match self.host.spawn(&s, None) {
            Ok(r) if r.rc.is_some() => r,
            _ => return Some("unknown".into()),
        };
        let text = String::from_utf8_lossy(&r.out).into_owned() + &String::from_utf8_lossy(&r.err);
        for line in crate::chapterfile::splitlines(&text) {
            let line = unicode::strip(&line);
            if line.is_empty() {
                continue;
            }
            if let Some(v) = version_in(line).or_else(|| xorriso_in(line)) {
                return Some(v.trim_end_matches(['.', ',']).to_string());
            }
        }
        Some("unknown".into())
    }

    /// iso_tool(preferred): (name, path) of the ISO backend
    pub fn iso_tool(&mut self, preferred: &str) -> (Option<String>, Option<String>) {
        let order: Vec<String> = if preferred == "auto" {
            ISO_TOOLS.iter().map(|s| s.to_string()).collect()
        } else {
            vec![preferred.to_string()]
        };
        for n in order {
            if n == "builtin" {
                return (Some(n), None);
            }
            if n == "hdiutil" && !self.is_macos() {
                continue;
            }
            if let Some(p) = self.find(&n) {
                return (Some(n), Some(p));
            }
        }
        (None, None)
    }

    /// require(names, need_drawtext, need_iso, iso_preference)
    pub fn require(&mut self, names: &[&str], need_drawtext: bool, need_iso: bool, iso_preference: &str) -> Result<()> {
        let mut missing: Vec<String> = vec![];
        for n in names {
            if self.find(n).is_none() {
                missing.push(n.to_string());
            }
        }
        let mut problems: Vec<String> = missing.iter().map(|n| format!("{n} not found")).collect();
        if need_drawtext && !missing.iter().any(|m| m == "ffmpeg") && !self.has_drawtext(None) {
            missing.push("drawtext".into());
            let at = self.find("ffmpeg").unwrap_or_else(|| "None".into());
            problems.push(format!("ffmpeg at {at} has no 'drawtext' filter (built without libfreetype)"));
        }
        if need_iso && self.iso_tool(iso_preference).0.is_none() {
            if iso_preference == "auto" {
                missing.push("iso".into());
                problems.push("no ISO tool found (hdiutil, genisoimage, mkisofs or xorriso)".into());
            } else {
                missing.push(iso_preference.into());
                problems.push(format!("{iso_preference} not found"));
            }
        }
        if missing.is_empty() {
            return Ok(());
        }
        let mut hint = format!("Install with:  {}", self.install_hint(&missing));
        if self.is_macos() && missing.iter().any(|m| m == "drawtext" || m == "ffmpeg") {
            hint += "\n(Homebrew's plain 'ffmpeg' lacks drawtext; oncemore finds the keg-only \
                     'ffmpeg-full' automatically, or set ONCEMORE_FFMPEG / ONCEMORE_FFPROBE.)";
        }
        let list = Json::Arr(missing.iter().map(|m| Json::str(m)).collect());
        oncemore(
            "MissingToolsError",
            format!("Missing external tools: {}", problems.join("; ")),
            vec![
                ("hint", Json::Str(hint)),
                ("details", Json::Obj(vec![("missing".into(), list)])),
                ("code", Json::str("tools_missing")),
                (
                    "params",
                    Json::Obj(vec![
                        ("tools".into(), Json::Str(missing.join(", "))),
                        ("install".into(), Json::Str(self.install_hint(&missing))),
                    ]),
                ),
            ],
        )
    }

    /// doctor(): the tools' status, as `oncemore doctor` shows it
    pub fn doctor(&mut self) -> Json {
        let mut rows = vec![];
        for n in REQUIRED.iter().chain(ISO_TOOLS[1..].iter()) {
            if *n == "hdiutil" && !self.is_macos() {
                continue;
            }
            let p = self.find(n);
            let version = if p.is_some() { self.version(n).map_or(Json::Null, Json::Str) } else { Json::Null };
            let mut row = vec![
                ("name".to_string(), Json::str(n)),
                ("path".to_string(), p.clone().map_or(Json::Null, Json::Str)),
                ("version".to_string(), version),
                ("required".to_string(), Json::Bool(REQUIRED.contains(n))),
            ];
            if *n == "ffmpeg" && p.is_some() {
                row.push(("drawtext".into(), Json::Bool(self.has_drawtext(None))));
            }
            rows.push(Json::Obj(row));
        }
        let [system, release, machine, python] = self.host.uname();
        let tool = self.iso_tool("auto").0;
        let udf = self.iso_tool("auto").0.is_some_and(|t| UDF_TOOLS.contains(&t.as_str()));
        Json::Obj(vec![
            ("platform".into(), Json::Str(format!("{system} {release} ({machine})"))),
            ("python".into(), Json::Str(python)),
            ("tools".into(), Json::Arr(rows)),
            ("iso_tool".into(), tool.map_or(Json::Null, Json::Str)),
            ("iso_udf".into(), Json::Bool(udf)),
        ])
    }
}

// -- the patterns of what ffmpeg lists (re.M, matched as re matches) ----------

/// Any start of a line (`^` with re.M) where `at` matches.
fn line_starts(text: &str, at: impl Fn(&[char], usize) -> bool) -> bool {
    let s: Vec<char> = text.chars().collect();
    (0..=s.len()).any(|i| (i == 0 || s[i - 1] == '\n') && at(&s, i))
}

fn spaces(s: &[char], i: usize) -> usize {
    s[i..].iter().take_while(|c| unicode::space(**c)).count()
}

/// `\s*` then `rest`, every length tried from the longest
fn ws_then(s: &[char], i: usize, rest: impl Fn(&[char], usize) -> bool) -> bool {
    (0..=spaces(s, i)).rev().any(|k| rest(s, i + k))
}

/// `\s+` then `rest`
fn ws_then1(s: &[char], i: usize, rest: impl Fn(&[char], usize) -> bool) -> bool {
    (1..=spaces(s, i)).rev().any(|k| rest(s, i + k))
}

/// `\S+` (or `\S{n}`) then `rest`
fn token_then(s: &[char], i: usize, n: Option<usize>, rest: impl Fn(&[char], usize) -> bool) -> bool {
    let run = s[i..].iter().take_while(|c| !unicode::space(**c)).count();
    match n {
        Some(n) => run >= n && rest(s, i + n),
        None => (1..=run).rev().any(|k| rest(s, i + k)),
    }
}

/// the literal `name` then `\s`
fn word_then_space(s: &[char], i: usize, name: &[char]) -> bool {
    s.len() >= i + name.len() + 1 && s[i..i + name.len()] == *name && unicode::space(s[i + name.len()])
}

/// re.I's view of a character: its simple lower case, and the few
/// characters re folds together beside (ı and İ with i, ſ with s, K with k)
pub fn fold(c: char) -> char {
    match c {
        '\u{130}' | '\u{131}' => 'i',
        '\u{17f}' => 's',
        '\u{212a}' => 'k',
        _ => {
            let mut l = c.to_lowercase();
            match (l.next(), l.next()) {
                (Some(x), None) => x,
                _ => c,
            }
        }
    }
}

/// `pat` (lower case) at s[i..], letters matched as re.I does
fn ci_at(s: &[char], i: usize, pat: &str) -> bool {
    let p: Vec<char> = pat.chars().collect();
    s.len() >= i + p.len() && s[i..i + p.len()].iter().zip(&p).all(|(a, b)| fold(*a) == *b)
}

/// re.search(pattern, text, re.I) for a plain lower-case pattern
pub fn ci_search(text: &str, pat: &str) -> bool {
    let s: Vec<char> = text.chars().collect();
    (0..=s.len()).any(|i| ci_at(&s, i, pat))
}

/// re.search(r"version\s+([0-9][\w.\-~+]*)", line, re.I).group(1)
fn version_in(line: &str) -> Option<String> {
    let s: Vec<char> = line.chars().collect();
    for i in 0..s.len() {
        if !ci_at(&s, i, "version") {
            continue;
        }
        let j = i + 7;
        let k = spaces(&s, j);
        if k == 0 || j + k >= s.len() || !s[j + k].is_ascii_digit() {
            continue;
        }
        let st = j + k;
        let n = 1 + s[st + 1..].iter().take_while(|c| unicode::word(**c) || matches!(c, '.' | '-' | '~' | '+')).count();
        return Some(s[st..st + n].iter().collect());
    }
    None
}

/// re.search(r"xorriso\s+([0-9][\w.]*)", line).group(1)
fn xorriso_in(line: &str) -> Option<String> {
    let s: Vec<char> = line.chars().collect();
    let p: Vec<char> = "xorriso".chars().collect();
    for i in 0..s.len() {
        if s.len() < i + 7 || s[i..i + 7] != *p {
            continue;
        }
        let j = i + 7;
        let k = spaces(&s, j);
        if k == 0 || j + k >= s.len() || !s[j + k].is_ascii_digit() {
            continue;
        }
        let st = j + k;
        let n = 1 + s[st + 1..].iter().take_while(|c| unicode::word(**c) || **c == '.').count();
        return Some(s[st..st + n].iter().collect());
    }
    None
}

// -- small things -------------------------------------------------------------

/// still_input(path): ffmpeg's options before -i for a still picture
pub fn still_input(path: &str) -> Vec<String> {
    let (_, ext) = crate::pypath::splitext(path);
    let mut low = String::new();
    for c in ext.chars() {
        unicode::push_lower(c, &mut low);
    }
    if low == ".gif" {
        ["-f", "image2", "-c:v", "gif"].iter().map(|s| s.to_string()).collect()
    } else {
        vec![]
    }
}

/// The command of ffmpeg or ffprobe as it is started: a picture whose path has "%d" in it (a folder named "100%done")
/// is one file, not a numbered row of them, which is what ffmpeg takes it for (§517). Its other names are read by
/// another reader, which does not know the option: only where it is needed.
pub fn as_named(cmd: &[String]) -> std::borrow::Cow<'_, [String]> {
    const PICTURES: [&str; 14] =
        ["png", "jpg", "jpeg", "jps", "mpo", "gif", "bmp", "tif", "tiff", "tga", "webp", "jp2", "jxl", "psd"];
    let program = cmd.first().map(|c| crate::pypath::basename(c)).unwrap_or_default();
    if !program.starts_with("ffmpeg") && !program.starts_with("ffprobe") {
        return cmd.into();
    }
    let row = |p: &str| {
        let ext = crate::pypath::splitext(p).1.trim_start_matches('.').to_ascii_lowercase();
        // (one "%d" or "%03d", and no "%" but "%%" beside it, is a row to ffmpeg; two are a name again)
        let mut found = false;
        let mut c = p.chars();
        while let Some(x) = c.next() {
            if x == '%' {
                match c.find(|x| !x.is_ascii_digit()) {
                    Some('%') => {}
                    Some('d') if !found => found = true,
                    _ => return false,
                }
            }
        }
        found && PICTURES.contains(&ext.as_str())
    };
    let probed = program.starts_with("ffprobe") && !cmd.iter().any(|x| x == "-i");
    let named = |i: usize| i > 0 && row(&cmd[i]) && (cmd[i - 1] == "-i" || probed && i + 1 == cmd.len());
    if !(0..cmd.len()).any(named) {
        return cmd.into();
    }
    let mut out: Vec<String> = vec![];
    for (i, x) in cmd.iter().enumerate() {
        if named(i) {
            let at = if cmd[i - 1] == "-i" { out.len() - 1 } else { out.len() };
            out.splice(at..at, ["-pattern_type".to_string(), "none".to_string()]);
        }
        out.push(x.clone());
    }
    out.into()
}

/// tail(text, lines)
pub fn tail(text: &str, lines: usize) -> String {
    crate::scenes::tail(text, lines)
}

/// _q(s): a word as a shell would take it, else quoted
pub fn quote(s: &str) -> String {
    if !s.is_empty() && s.chars().all(|c| unicode::word(c) || "@%+=:,./-".contains(c)) {
        s.to_string()
    } else {
        format!("'{}'", s.replace('\'', "'\\''"))
    }
}

/// "$ " and the command, as a log's first line
pub fn command_line(cmd: &[String]) -> String {
    format!("$ {}\n", cmd.iter().map(|c| quote(c)).collect::<Vec<_>>().join(" "))
}

/// The errno values os_failure names.
pub const ENOENT: i64 = 2;
pub const EPERM: i64 = 1;
pub const EACCES: i64 = 13;
pub const ENOTDIR: i64 = 20;
pub const EROFS: i64 = 30;
pub const EEXIST: i64 = 17;
pub const ENOSPC: i64 = 28;
pub const EIO: i64 = 5;
pub const EISDIR: i64 = 21;
#[cfg(target_os = "macos")]
pub const ENAMETOOLONG: i64 = 63;
#[cfg(not(target_os = "macos"))]
pub const ENAMETOOLONG: i64 = 36;
#[cfg(target_os = "macos")]
pub const ELOOP: i64 = 62;
#[cfg(not(target_os = "macos"))]
pub const ELOOP: i64 = 40;
#[cfg(target_os = "macos")]
pub const EDQUOT: i64 = 69;
#[cfg(not(target_os = "macos"))]
pub const EDQUOT: i64 = 122;

const MAKE_ROOM: &str = "Make room on the disk (the output folder, the media cache \
and the temporary folder are on it), then try again.";
const PUT_BACK: &str = "Put the file back, or choose it again, then try again.";

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn coded(class: &str, message: String, extra: Vec<(&str, Json)>) -> PyErr {
    oncemore::<()>(class, message, extra).unwrap_err()
}

/// os_failure(e): the OncemoreError for an OSError oncemore met itself
/// (`errno`, the error's number; `filename`, its file), or None
pub fn os_failure(host: &dyn Host, errno: i64, filename: Option<&str>) -> Option<PyErr> {
    let path = filename.unwrap_or("");
    if errno == ENOSPC || errno == EDQUOT {
        return Some(coded(
            "ToolFailedError",
            format!("the disk is full: {} could not be written", if path.is_empty() { "a file" } else { path }),
            vec![
                ("hint", Json::str(MAKE_ROOM)),
                ("code", Json::str("disk_full")),
                ("params", obj(vec![("tool", Json::str("oncemore"))])),
            ],
        ));
    }
    let said = |message: String, hint: &str, code: &str, params: Vec<(&str, Json)>| {
        Some(coded("OncemoreError", message, vec![("hint", Json::str(hint)), ("code", Json::str(code)), ("params", obj(params))]))
    };
    let folder = crate::pypath::dirname(path);
    if errno == ENOENT && !folder.is_empty() && !crate::pyos::lexists(&folder) {
        return said(
            format!("the folder {folder} does not exist"),
            "Make the folder, or choose another one, then try again.",
            "folder_missing",
            vec![("path", Json::Str(folder))],
        );
    }
    if errno == ENOENT {
        return Some(coded(
            "ToolFailedError",
            format!("a file is not there{}", if path.is_empty() { String::new() } else { format!(": {path}") }),
            vec![
                ("hint", Json::str(PUT_BACK)),
                ("code", Json::str("file_missing")),
                ("params", obj(vec![("tool", Json::str("oncemore")), ("path", Json::str(path))])),
            ],
        ));
    }
    if !path.is_empty() && (errno == ENOTDIR || errno == EEXIST && crate::pyos::isfile(path)) {
        // (an image's own path typed as the output folder: the first part of it that is there; §514)
        let mut wher = path.to_string();
        while !crate::pyos::lexists(&wher) && crate::pypath::dirname(&wher) != wher {
            wher = crate::pypath::dirname(&wher);
        }
        return Some(coded(
            "OncemoreError",
            format!("{wher} is a file, not a folder"),
            vec![
                ("hint", Json::str("Choose a folder, then try again.")),
                ("code", Json::str("not_a_folder")),
                ("params", obj(vec![("path", Json::Str(wher))])),
            ],
        ));
    }
    if !path.is_empty() && errno == EISDIR {
        return said(
            format!("{path} is a folder, not a file"),
            "Choose a file, then try again.",
            "not_a_file",
            vec![("path", Json::str(path))],
        );
    }
    if !path.is_empty() && errno == ENAMETOOLONG {
        let name: String = crate::pypath::basename(path).chars().take(40).chain("...".chars()).collect();
        return said(
            format!("the name is too long: {name}"),
            "Choose a shorter name, then try again.",
            "name_too_long",
            vec![("name", Json::Str(name))],
        );
    }
    if !path.is_empty() && errno == ELOOP {
        return said(
            format!("{path} is a link that leads back to itself"),
            "Choose the file or folder itself, then try again.",
            "link_loop",
            vec![("path", Json::str(path))],
        );
    }
    if !path.is_empty() && errno == EIO {
        return said(
            format!("{path} could not be read or written: the disk it is on gives an error"),
            "Check that disk and its cable (a scratched disc: clean it), then try again.",
            "disk_error",
            vec![("path", Json::str(path))],
        );
    }
    // (a disk that only reads, a DVD or a shared one, as a folder that may not be written: §514)
    if errno == EACCES || errno == EPERM || errno == EROFS {
        let mut wher = path.to_string();
        while !wher.is_empty() && !crate::pyos::lexists(&wher) && crate::pypath::dirname(&wher) != wher {
            wher = crate::pypath::dirname(&wher);
        }
        if !wher.is_empty() && wher != path && crate::pyos::isdir(&wher) && !host.writable(&wher) {
            return Some(coded(
                "OncemoreError",
                format!("cannot write in {wher}: the folder is read-only"),
                vec![
                    (
                        "hint",
                        Json::str(
                            "Choose an output folder you may write in (or change this folder's permissions), then try again.",
                        ),
                    ),
                    ("code", Json::str("folder_read_only")),
                    ("params", obj(vec![("path", Json::Str(wher))])),
                ],
            ));
        }
        return Some(coded(
            "OncemoreError",
            format!("no permission to read or write {path}"),
            vec![
                ("code", Json::str("file_denied")),
                ("params", obj(vec![("tool", Json::str("oncemore")), ("path", Json::str(path))])),
            ],
        ));
    }
    None
}

/// The lines of a text as re.M sees them (split on "\n" only).
fn re_lines(text: &str) -> Vec<Vec<char>> {
    text.split('\n').map(|l| l.chars().collect()).collect()
}

/// _OPENING.search(text).group(1): r"^Error opening (?:input|output) file (.+?)\.?$"
fn opening(text: &str) -> Option<String> {
    for line in re_lines(text) {
        for head in ["Error opening input file ", "Error opening output file "] {
            let h: Vec<char> = head.chars().collect();
            if line.len() > h.len() && line[..h.len()] == *h {
                let rest = &line[h.len()..];
                // (the shortest group that leaves "" or ".")
                let n = if rest.len() >= 2 && rest[rest.len() - 1] == '.' { rest.len() - 1 } else { rest.len() };
                return Some(rest[..n].iter().collect());
            }
        }
    }
    None
}

/// r"^([^\[\n][^\n]*?): <tail>$" with re.M | re.I: the group
fn line_with_tail(text: &str, tail: &str) -> Option<String> {
    let t: Vec<char> = tail.chars().collect();
    for line in re_lines(text) {
        if line.len() > t.len() && line[0] != '[' {
            let k = line.len() - t.len();
            if line[k..].iter().zip(&t).all(|(a, b)| fold(*a) == fold(*b)) {
                return Some(line[..k].iter().collect());
            }
        }
    }
    None
}

/// failed(label, why, output, details): the ToolFailedError for a
/// program that failed, named after the cause its output gives
pub fn failed(label: &str, why: &str, output: Option<&str>, details: Vec<(String, Json)>) -> PyErr {
    let text = output.unwrap_or("");
    let mut details = details;
    crate::json::set(&mut details, "output", Json::Str(tail(text, 25)));
    let details = Json::Obj(details);
    if ci_search(text, "no space left on device")
        || ci_search(text, "disk quota exceeded")
        || ci_search(text, "not enough free space on the disk")
        || ci_search(text, "not enough space on the disk")
    {
        return coded(
            "ToolFailedError",
            format!("the disk is full: {label} could not write its output"),
            vec![
                ("hint", Json::str(MAKE_ROOM)),
                ("details", details),
                ("code", Json::str("disk_full")),
                ("params", obj(vec![("tool", Json::str(label))])),
            ],
        );
    }
    if ci_search(text, "no such file or directory") {
        let m = opening(text).or_else(|| line_with_tail(text, ": no such file or directory"));
        let path = match m {
            Some(g) if !g.starts_with("Error ") => unicode::strip(&g).to_string(),
            _ => String::new(),
        };
        return coded(
            "ToolFailedError",
            format!(
                "a file is not there{} ({label} could not open it)",
                if path.is_empty() { String::new() } else { format!(": {path}") }
            ),
            vec![
                ("hint", Json::str(PUT_BACK)),
                ("details", details),
                ("code", Json::str("file_missing")),
                ("params", obj(vec![("tool", Json::str(label)), ("path", Json::Str(path))])),
            ],
        );
    }
    if let Some(g) = line_with_tail(text, ": permission denied") {
        if !g.starts_with("Error ") {
            let p = unicode::strip(&g).to_string();
            return coded(
                "ToolFailedError",
                format!("no permission to read or write {p} ({label})"),
                vec![
                    ("details", details),
                    ("code", Json::str("file_denied")),
                    ("params", obj(vec![("tool", Json::str(label)), ("path", Json::Str(p))])),
                ],
            );
        }
    }
    coded(
        "ToolFailedError",
        format!("{label} {why}"),
        vec![("details", details), ("code", Json::str("tool_failed")), ("params", obj(vec![("tool", Json::str(label))]))],
    )
}

// -- stopping a job (DECISIONS §188, §236) ------------------------------------

/// A program a job runs, as its controls reach it.
pub trait Proc: Send + Sync {
    /// proc.poll(): its exit status, None while it runs
    fn poll(&self) -> Option<i64>;
    /// os.kill(pid, SIGSTOP / SIGCONT)
    fn signal(&self, name: &str);
    /// os.getpriority(PRIO_PROCESS, pid)
    fn priority(&self) -> Option<i64>;
    /// os.setpriority(PRIO_PROCESS, pid, nice)
    fn set_priority(&self, nice: i64);
    fn terminate(&self);
    fn kill(&self);
    /// proc.wait(grace): false when it is still running then
    fn wait(&self, grace: f64) -> bool;
}

struct TokenState {
    cancelled: bool,
    low: bool,
    procs: Vec<Arc<dyn Proc>>,
    paused_at: Option<f64>,
    paused_total: f64,
    unpausable: i64,
}

/// A job's controls: Cancel, Pause / Resume and a lower priority for its
/// programs. The clock is the host's (time.monotonic).
pub struct CancelToken {
    state: Mutex<TokenState>,
    running: (Mutex<bool>, Condvar),
    clock: Box<dyn Fn() -> f64 + Send + Sync>,
}

pub const TERM_GRACE: f64 = 2.0;
pub const LOW_NICE: i64 = 10;

impl CancelToken {
    pub fn new(low: bool, clock: Box<dyn Fn() -> f64 + Send + Sync>) -> CancelToken {
        CancelToken {
            state: Mutex::new(TokenState {
                cancelled: false,
                low,
                procs: vec![],
                paused_at: None,
                paused_total: 0.0,
                unpausable: 0,
            }),
            running: (Mutex::new(true), Condvar::new()),
            clock,
        }
    }

    /// time.monotonic() as this token counts it
    pub fn monotonic(&self) -> f64 {
        (self.clock)()
    }

    fn st(&self) -> std::sync::MutexGuard<'_, TokenState> {
        self.state.lock().unwrap_or_else(|e| e.into_inner())
    }

    pub fn cancelled(&self) -> bool {
        self.st().cancelled
    }

    pub fn low(&self) -> bool {
        self.st().low
    }

    pub fn paused(&self) -> bool {
        self.st().paused_at.is_some()
    }

    pub fn pausable(&self) -> bool {
        self.st().unpausable == 0
    }

    /// clock(now): the monotonic clock without the time spent paused
    pub fn clock(&self, now: Option<f64>) -> f64 {
        let now = now.unwrap_or_else(|| (self.clock)());
        let s = self.st();
        let held = s.paused_at.map_or(0.0, |p| now - p);
        now - s.paused_total - held
    }

    fn set_running(&self, on: bool) {
        let (m, c) = &self.running;
        *m.lock().unwrap_or_else(|e| e.into_inner()) = on;
        if on {
            c.notify_all();
        }
    }

    pub fn cancel(&self) {
        let procs = {
            let mut s = self.st();
            s.cancelled = true;
            s.procs.clone()
        };
        self.resume();
        for p in procs {
            stop(p, TERM_GRACE);
        }
    }

    pub fn pause(&self) -> bool {
        let procs = {
            let mut s = self.st();
            if s.cancelled || s.unpausable != 0 {
                return false;
            }
            if s.paused_at.is_none() {
                s.paused_at = Some((self.clock)());
                self.set_running(false);
            }
            s.procs.clone()
        };
        for p in procs {
            signal(&*p, "SIGSTOP");
        }
        true
    }

    pub fn resume(&self) {
        let procs = {
            let mut s = self.st();
            let Some(at) = s.paused_at else {
                return;
            };
            s.paused_total += (self.clock)() - at;
            s.paused_at = None;
            s.procs.clone()
        };
        for p in procs {
            signal(&*p, "SIGCONT");
        }
        self.set_running(true);
    }

    pub fn set_low(&self, low: bool) {
        let procs = {
            let mut s = self.st();
            s.low = low;
            if low {
                s.procs.clone()
            } else {
                vec![]
            }
        };
        for p in procs {
            lower(&*p, LOW_NICE);
        }
    }

    /// wait_running(): wait while the job is paused (not when stopped)
    pub fn wait_running(&self) {
        let (m, c) = &self.running;
        let mut on = m.lock().unwrap_or_else(|e| e.into_inner());
        while !*on {
            let (g, _) = c.wait_timeout(on, std::time::Duration::from_millis(500)).unwrap_or_else(|e| e.into_inner());
            on = g;
            if !*on && self.cancelled() {
                return;
            }
        }
    }

    /// The start of an unpausable block (a burn): it waits for a pause to end.
    pub fn enter_unpausable(&self) -> Result<()> {
        loop {
            self.wait_running();
            self.check()?;
            let mut s = self.st();
            if s.paused_at.is_none() {
                s.unpausable += 1;
                return Ok(());
            }
        }
    }

    pub fn exit_unpausable(&self) {
        self.st().unpausable -= 1;
    }

    /// unpausable(): `f` run as a block that is never paused
    pub fn unpausable<T>(&self, f: impl FnOnce() -> T) -> Result<T> {
        self.enter_unpausable()?;
        let out = f();
        self.exit_unpausable();
        Ok(out)
    }

    pub fn register(&self, proc: Arc<dyn Proc>) {
        let (late, paused, low) = {
            let mut s = self.st();
            s.procs.push(proc.clone());
            (s.cancelled, s.paused_at.is_some(), s.low && s.unpausable == 0)
        };
        if low {
            lower(&*proc, LOW_NICE);
        }
        if late {
            stop(proc, TERM_GRACE);
        } else if paused {
            signal(&*proc, "SIGSTOP");
        }
    }

    pub fn unregister(&self, proc: &Arc<dyn Proc>) {
        self.st().procs.retain(|p| !Arc::ptr_eq(p, proc));
    }

    pub fn check(&self) -> Result<()> {
        self.wait_running();
        if self.cancelled() {
            return oncemore("Cancelled", "stopped", vec![]);
        }
        Ok(())
    }
}

fn signal(proc: &dyn Proc, name: &str) {
    if proc.poll().is_some() {
        return;
    }
    proc.signal(name);
}

fn lower(proc: &dyn Proc, nice: i64) {
    if let Some(p) = proc.priority() {
        if p < nice {
            proc.set_priority(nice);
        }
    }
}

/// stop(proc, grace): SIGTERM, then a kill after `grace` seconds
pub fn stop(proc: Arc<dyn Proc>, grace: f64) {
    if proc.poll().is_some() {
        return;
    }
    proc.terminate();
    std::thread::spawn(move || {
        if !proc.wait(grace) {
            proc.kill();
        }
    });
}

thread_local! {
    static TOKEN: std::cell::RefCell<Option<Arc<CancelToken>>> = const { std::cell::RefCell::new(None) };
}

/// current_token()
pub fn current_token() -> Option<Arc<CancelToken>> {
    TOKEN.with(|t| t.borrow().clone())
}

/// cancellable(token): `f` run with `token` as the current CancelToken
pub fn cancellable<T>(token: Option<Arc<CancelToken>>, f: impl FnOnce() -> T) -> T {
    let _working = token.is_some().then(crate::children::Working::begin);
    let saved = TOKEN.with(|t| t.replace(token));
    struct Back(Option<Option<Arc<CancelToken>>>);
    impl Drop for Back {
        fn drop(&mut self) {
            let v = self.0.take().unwrap();
            TOKEN.with(|t| *t.borrow_mut() = v);
        }
    }
    let _back = Back(Some(saved));
    f()
}

/// check_cancelled(): Cancelled when the current job was stopped
pub fn check_cancelled() -> Result<()> {
    match current_token() {
        Some(t) => t.check(),
        None => Ok(()),
    }
}

/// carry(fn): `f` for another thread, run with this thread's token
pub fn carry<T>(f: impl FnOnce() -> T) -> impl FnOnce() -> T {
    let tok = current_token();
    move || cancellable(tok, f)
}

/// The current job's clock without its pauses, or the monotonic one.
pub fn job_clock(host: &dyn Host) -> f64 {
    match current_token() {
        Some(t) => t.clock(Some(host.monotonic())),
        None => host.monotonic(),
    }
}

// -- running a program --------------------------------------------------------

/// popen + wait: a program run, registered with the current CancelToken
/// (refused when the job was already stopped; Cancelled after it when
/// the job was stopped meanwhile).
pub fn popen(host: &mut dyn Host, s: &Spawn, each: Option<&mut dyn FnMut(&[u8])>) -> Result<Ran> {
    check_cancelled()?;
    host.spawn(s, each)
}

/// finished(proc): Cancelled when the job was stopped meanwhile
pub fn finished() -> Result<()> {
    check_cancelled()
}

/// The pieces of a program's output as they come: lines ended by "\n" or
/// "\r", then what is left (_pieces).
pub struct Pieces {
    buf: Vec<u8>,
}

impl Pieces {
    pub fn new() -> Pieces {
        Pieces { buf: vec![] }
    }

    pub fn feed(&mut self, chunk: &[u8], out: &mut dyn FnMut(String)) {
        self.buf.extend_from_slice(chunk);
        while let Some(cut) = self.buf.iter().position(|b| *b == b'\n' || *b == b'\r') {
            let rest = self.buf.split_off(cut + 1);
            let piece = std::mem::replace(&mut self.buf, rest);
            out(String::from_utf8_lossy(&piece).into_owned());
        }
    }

    pub fn end(&mut self, out: &mut dyn FnMut(String)) {
        if !self.buf.is_empty() {
            out(String::from_utf8_lossy(&std::mem::take(&mut self.buf)).into_owned());
        }
    }
}

impl Default for Pieces {
    fn default() -> Self {
        Pieces::new()
    }
}

/// What run() gives back: the exit status, and the output when it was
/// kept (CompletedProcess's stdout and stderr; None for a log's run).
#[derive(Clone, Debug)]
pub struct Completed {
    pub returncode: i64,
    pub stdout: Option<Vec<u8>>,
    pub stderr: Option<Vec<u8>>,
}

/// run()'s keyword arguments.
#[derive(Default)]
pub struct RunOpts<'a> {
    pub cwd: Option<String>,
    pub env: Vec<(String, String)>,
    pub stdin: Option<Io>,
    pub stdout: Option<Io>,
    pub log: Option<String>,
    pub what: Option<String>,
    pub timeout: Option<Json>,
    pub on_output: Option<&'a mut dyn FnMut(&str)>,
}

/// open(path, encoding="utf-8", errors="replace").read(): newlines made "\n"
pub fn read_text(path: &str) -> Result<String> {
    let bytes = std::fs::read(path).map_err(|e| crate::pypath::os_error(&e, path))?;
    Ok(String::from_utf8_lossy(&bytes).replace("\r\n", "\n").replace('\r', "\n"))
}

fn append(path: &str, text: &str) -> Result<()> {
    use std::io::Write;
    let mut f = std::fs::OpenOptions::new()
        .append(true)
        .create(true)
        .open(path)
        .map_err(|e| crate::pypath::os_error(&e, path))?;
    f.write_all(text.as_bytes()).map_err(|e| crate::pypath::os_error(&e, path))
}

fn timeout_text(t: &Option<Json>) -> String {
    t.as_ref().map_or("None".into(), |v| v.to_str())
}

/// run(cmd, ...): the program run; ToolFailedError with the end of its
/// output when it fails or runs past `timeout`, MissingToolsError when it
/// cannot be started, Cancelled when the job was stopped
pub fn run(t: &mut Tools, cmd: &[String], o: RunOpts) -> Result<Completed> {
    let RunOpts { cwd, env, stdin, stdout, log, what, timeout, mut on_output } = o;
    let log = log.filter(|l| !l.is_empty());
    let label = what.filter(|w| !w.is_empty()).unwrap_or_else(|| basename(&cmd[0]));
    let mut s = Spawn::new(cmd.to_vec());
    s.cwd = cwd;
    s.env = env;
    s.stdin = stdin.unwrap_or(Io::Inherit);
    let res: Result<Completed> = (|| {
        if let (Some(cb), None) = (on_output.as_deref_mut(), &log) {
            s.stdout = Io::Pipe;
            s.stderr = Io::Stdout;
            s.timeout = None;
            s.watch = timeout.as_ref().map(|t| t.f()).filter(|t| *t != 0.0);
            let mut buf = String::new();
            let mut pieces = Pieces::new();
            let mut each = |chunk: &[u8]| {
                pieces.feed(chunk, &mut |p| {
                    buf.push_str(&p);
                    cb(&p);
                })
            };
            let r = popen(t.host, &s, Some(&mut each))?;
            pieces.end(&mut |p| {
                buf.push_str(&p);
                cb(&p);
            });
            finished()?;
            let Some(rc) = r.rc else {
                return oncemore(
                    "ToolFailedError",
                    format!("{label} did not finish within {} s", timeout_text(&timeout)),
                    vec![("details", Json::Obj(vec![("output".into(), Json::Str(tail(&buf, 25)))]))],
                );
            };
            if rc != 0 {
                return Err(failed(&label, &format!("failed (exit {rc})"), Some(&buf), vec![]));
            }
            return Ok(Completed { returncode: rc, stdout: None, stderr: None });
        }
        if let Some(log) = &log {
            crate::pyos::makedirs(&crate::pypath::dirname(log), true)?;
            crate::pyos::write(log, command_line(cmd).as_bytes())?;
            let rc;
            if let Some(cb) = on_output.as_deref_mut() {
                s.stdout = Io::Pipe;
                s.stderr = Io::Stdout;
                s.timeout = None;
                s.watch = timeout.as_ref().map(|t| t.f()).filter(|t| *t != 0.0);
                let mut pieces = Pieces::new();
                let mut wrote: Result<()> = Ok(());
                let mut put = |p: String| {
                    if wrote.is_ok() {
                        wrote = append(log, &p);
                    }
                    cb(&p);
                };
                let mut each = |chunk: &[u8]| pieces.feed(chunk, &mut put);
                let r = popen(t.host, &s, Some(&mut each))?;
                pieces.end(&mut put);
                wrote?;
                rc = r.rc;
            } else {
                s.stdout = stdout.clone().unwrap_or(Io::File(log.clone()));
                s.stderr = Io::File(log.clone());
                s.timeout = timeout.clone();
                rc = popen(t.host, &s, None)?.rc;
            }
            finished()?;
            let Some(rc) = rc else {
                let out = read_text(log)?;
                return oncemore(
                    "ToolFailedError",
                    format!("{label} did not finish within {} s", timeout_text(&timeout)),
                    vec![(
                        "details",
                        Json::Obj(vec![("log".into(), Json::str(log)), ("output".into(), Json::Str(tail(&out, 25)))]),
                    )],
                );
            };
            if rc != 0 {
                let out = read_text(log)?;
                return Err(failed(
                    &label,
                    &format!("failed (exit {rc})"),
                    Some(&out),
                    vec![("log".into(), Json::str(log))],
                ));
            }
            return Ok(Completed { returncode: rc, stdout: None, stderr: None });
        }
        s.stdout = stdout.clone().unwrap_or(Io::Pipe);
        s.stderr = Io::Pipe;
        s.timeout = timeout.clone();
        let r = popen(t.host, &s, None)?;
        let Some(rc) = r.rc else {
            finished()?;
            return oncemore(
                "ToolFailedError",
                format!("{label} did not finish within {} s", timeout_text(&timeout)),
                vec![],
            );
        };
        finished()?;
        let out = if s.stdout == Io::Pipe { Some(r.out) } else { None };
        Ok(Completed { returncode: rc, stdout: out, stderr: Some(r.err) })
    })();
    let done = match res {
        Err(e) if e.kind == "FileNotFoundError" => {
            let hint = t.install_hint(&[]);
            return oncemore(
                "MissingToolsError",
                format!("Cannot execute {}: {}", cmd[0], e.message),
                vec![
                    ("hint", Json::Str(hint)),
                    ("code", Json::str("tool_cannot_run")),
                    ("params", obj(vec![("tool", Json::Str(basename(&cmd[0])))])),
                ],
            );
        }
        other => other?,
    };
    if done.returncode != 0 {
        let err = done.stderr.as_ref().map(|e| String::from_utf8_lossy(e).into_owned());
        return Err(failed(&label, &format!("failed (exit {})", done.returncode), err.as_deref(), vec![]));
    }
    Ok(done)
}

/// subprocess.TimeoutExpired's words
pub fn timeout_expired(cmd: &[String], timeout: &Json) -> PyErr {
    let list = Json::Arr(cmd.iter().map(|c| Json::str(c)).collect());
    PyErr {
        kind: "TimeoutExpired".into(),
        message: format!("Command '{}' timed out after {} seconds", list.repr(), timeout.to_str()),
    }
}

/// subprocess.run(cmd, capture_output=True, text=..., timeout=...): the
/// program's exit status and output; TimeoutExpired when it runs past
/// the time limit
pub fn capture(host: &mut dyn Host, cmd: &[String], text: bool, timeout: Option<Json>) -> Result<(i64, Vec<u8>, Vec<u8>)> {
    let mut s = Spawn::new(cmd.to_vec());
    s.text = text;
    s.alone = true;
    s.timeout = timeout.clone();
    let r = host.spawn(&s, None)?;
    match r.rc {
        Some(rc) => Ok((rc, r.out, r.err)),
        None => Err(timeout_expired(cmd, timeout.as_ref().unwrap_or(&Json::Null))),
    }
}

// -- a host that runs real programs -------------------------------------------

/// A program running for a job, by its process id.
struct Running {
    pid: u32,
    /// its exit status, once it is over (the id may then be another's)
    done: Mutex<Option<i64>>,
    over: Condvar,
}

extern "C" {
    fn kill(pid: i32, sig: i32) -> i32;
    fn getpriority(which: i32, who: u32) -> i32;
    fn setpriority(which: i32, who: u32, prio: i32) -> i32;
    fn dup2(old: i32, new: i32) -> i32;
    fn access(path: *const std::ffi::c_char, mode: i32) -> i32;
}

impl Running {
    fn send(&self, sig: i32) {
        // (held while the signal goes: the id is this program's until then)
        let done = self.done.lock().unwrap_or_else(|e| e.into_inner());
        if done.is_none() {
            unsafe { kill(self.pid as i32, sig) };
        }
    }
}

impl Proc for Running {
    fn poll(&self) -> Option<i64> {
        *self.done.lock().unwrap_or_else(|e| e.into_inner())
    }
    fn signal(&self, name: &str) {
        let mac = cfg!(target_os = "macos");
        match name {
            "SIGSTOP" => self.send(if mac { 17 } else { 19 }),
            "SIGCONT" => self.send(if mac { 19 } else { 18 }),
            _ => {}
        }
    }
    fn priority(&self) -> Option<i64> {
        Some(unsafe { getpriority(0, self.pid) } as i64)
    }
    fn set_priority(&self, nice: i64) {
        unsafe { setpriority(0, self.pid, nice as i32) };
    }
    fn terminate(&self) {
        self.send(15);
    }
    fn kill(&self) {
        self.send(9);
    }
    fn wait(&self, grace: f64) -> bool {
        let done = self.done.lock().unwrap_or_else(|e| e.into_inner());
        let limit = std::time::Duration::from_secs_f64(grace);
        let (done, _) = self.over.wait_timeout_while(done, limit, |d| d.is_none()).unwrap_or_else(|e| e.into_inner());
        done.is_some()
    }
}

/// A Running program known to the current job's token while it runs.
struct Registered {
    token: Option<Arc<CancelToken>>,
    run: Arc<Running>,
}

impl Registered {
    fn new(token: Option<Arc<CancelToken>>, pid: u32) -> Registered {
        let run = Arc::new(Running { pid, done: Mutex::new(None), over: Condvar::new() });
        if let Some(t) = &token {
            t.register(run.clone());
        }
        Registered { token, run }
    }

    fn over(&self, rc: i64) {
        *self.run.done.lock().unwrap_or_else(|e| e.into_inner()) = Some(rc);
        self.run.over.notify_all();
    }
}

impl Drop for Registered {
    fn drop(&mut self) {
        self.over(-9);
        if let Some(t) = &self.token {
            t.unregister(&(self.run.clone() as Arc<dyn Proc>));
        }
    }
}

/// The computer itself: std::process for the programs, std::env and the
/// file system for the rest. (A program's time limit is waited for by
/// polling; the file modes stand for os.access.)
pub struct ProcessHost {
    pub bundled: String,
    pub python: String,
    /// Python 3.12 or later (sum() compensated); the command line's flavour sets it
    pub py312: bool,
    start: std::time::Instant,
}

impl ProcessHost {
    pub fn new(bundled: &str) -> ProcessHost {
        ProcessHost { bundled: bundled.into(), python: "none".into(), py312: true, start: std::time::Instant::now() }
    }
}

impl Env for ProcessHost {
    fn getenv(&self, name: &str) -> Option<String> {
        std::env::var(name).ok()
    }

    fn platform(&self) -> String {
        crate::settings::ProcessEnv.platform()
    }
}

#[cfg(unix)]
fn mode_allows(p: &str, bits: u32) -> bool {
    use std::os::unix::fs::PermissionsExt;
    std::fs::metadata(p).is_ok_and(|m| m.permissions().mode() & bits != 0)
}

#[cfg(not(unix))]
fn mode_allows(p: &str, _bits: u32) -> bool {
    std::fs::metadata(p).is_ok()
}

impl Host for ProcessHost {
    fn keeps(&self) -> bool {
        true
    }

    fn isfile(&self, p: &str) -> bool {
        crate::pyos::isfile(p)
    }

    fn executable(&self, p: &str) -> bool {
        mode_allows(p, 0o111)
    }

    fn writable(&self, p: &str) -> bool {
        // (asked of the system, as os.access is: a disk that only reads and another person's folder have the bits too; §514)
        std::ffi::CString::new(p).is_ok_and(|c| unsafe { access(c.as_ptr(), 2) == 0 })
    }

    fn which(&self, name: &str) -> Option<String> {
        if name.contains('/') {
            return (self.isfile(name) && self.executable(name)).then(|| name.to_string());
        }
        let path = std::env::var("PATH").ok()?;
        path.split(':').map(|d| join(if d.is_empty() { "." } else { d }, name)).find(|p| self.isfile(p) && self.executable(p))
    }

    fn bundled_dir(&self) -> String {
        self.bundled.clone()
    }

    fn compensated(&self) -> bool {
        self.py312
    }

    fn uname(&self) -> [String; 4] {
        let [system, release, machine] = crate::gui::sys::platform();
        [system, release, machine, self.python.clone()]
    }

    fn spawn(&mut self, s: &Spawn, each: Option<&mut dyn FnMut(&[u8])>) -> Result<Ran> {
        use std::io::Read;
        use std::process::{Command, Stdio};
        let file = |p: &str| -> Result<std::fs::File> {
            std::fs::OpenOptions::new().append(true).create(true).open(p).map_err(|e| crate::pypath::os_error(&e, p))
        };
        let io = |x: &Io| -> Result<Stdio> {
            Ok(match x {
                Io::Inherit if crate::children::input_is_mine() => Stdio::null(),
                Io::Inherit => Stdio::inherit(),
                Io::Pipe => Stdio::piped(),
                Io::Stdout | Io::DevNull => Stdio::null(),
                Io::File(p) => Stdio::from(file(p)?),
            })
        };
        if let Some(d) = &s.cwd {
            if !crate::pyos::isdir(d) {
                return Err(PyErr {
                    kind: "FileNotFoundError".into(),
                    message: format!("[Errno 2] No such file or directory: {}", crate::py::repr_str(d)),
                });
            }
        }
        // (answered before, of files that have not changed: §505)
        let asking = match crate::kept::asked(s) {
            crate::kept::Asked::Kept(r) => {
                if let Some(cb) = each {
                    cb(&r.out);
                }
                return Ok(r);
            }
            crate::kept::Asked::Start(a) => a,
        };
        let cmd = as_named(&s.cmd);
        let mut c = Command::new(&cmd[0]);
        c.args(&cmd[1..]);
        if let Some(d) = &s.cwd {
            c.current_dir(d);
        }
        for (k, v) in &s.env {
            c.env(k, v);
        }
        c.stdin(io(&s.stdin)?).stdout(io(&s.stdout)?).stderr(io(&s.stderr)?);
        // (stderr=STDOUT, as in Python: one pipe for both, so that what a
        // disc writer says there is heard, and is in the log in its order. It
        // went to a pipe of its own that nobody read; §514)
        if s.stderr == Io::Stdout {
            use std::os::unix::process::CommandExt;
            // SAFETY: dup2 may be called between fork and exec; it changes the new program's own descriptors only.
            unsafe { c.pre_exec(|| if dup2(1, 2) < 0 { Err(std::io::Error::last_os_error()) } else { Ok(()) }) };
        }
        // (the time limits do not count a job's pauses; its Cancel and
        // Pause reach the program: DECISIONS §188, §236)
        let token = if s.alone { None } else { current_token() };
        let clock = || match &token {
            Some(t) => t.clock(None),
            None => self.start.elapsed().as_secs_f64(),
        };
        let begun = clock();
        let mut kid = match crate::children::spawn(&mut c) {
            Err(_) if crate::children::closing() => return oncemore("Cancelled", "stopped", vec![]),
            r => r.map_err(|e| crate::pypath::os_error(&e, &s.cmd[0]))?,
        };
        let watched = Registered::new(token.clone(), kid.child.id());
        type Put = Box<dyn Fn(Vec<u8>) -> bool + Send>;
        let drain = |mut r: Box<dyn Read + Send>, put: Put| {
            std::thread::spawn(move || {
                let mut chunk = [0u8; 4096];
                while let Ok(n) = r.read(&mut chunk) {
                    if n == 0 || !put(chunk[..n].to_vec()) {
                        break;
                    }
                }
            })
        };
        let (otx, orx): (Put, _) = if s.passing {
            // (a megabyte: then its pipe fills, and it waits)
            let (tx, rx) = std::sync::mpsc::sync_channel(256);
            (Box::new(move |b| tx.send(b).is_ok()), rx)
        } else {
            let (tx, rx) = std::sync::mpsc::channel();
            (Box::new(move |b| tx.send(b).is_ok()), rx)
        };
        let (etx, erx) = std::sync::mpsc::channel();
        if let Some(o) = kid.child.stdout.take() {
            drain(Box::new(o), otx);
        } else {
            drop(otx);
        }
        if let Some(e) = kid.child.stderr.take() {
            drain(Box::new(e), Box::new(move |b| etx.send(b).is_ok()));
        } else {
            drop(etx);
        }
        let limit = s.timeout.as_ref().map(|t| t.f()).or(s.watch);
        let mut each = each;
        let (mut out, mut err) = (vec![], vec![]);
        let mut heard = clock();
        let mut stalled = false;
        let rc = loop {
            loop {
                match orx.recv_timeout(std::time::Duration::from_millis(20)) {
                    Ok(chunk) => {
                        heard = clock();
                        if let Some(cb) = each.as_deref_mut() {
                            cb(&chunk);
                        }
                        if !s.passing {
                            out.extend_from_slice(&chunk);
                        }
                    }
                    Err(std::sync::mpsc::RecvTimeoutError::Timeout) => break,
                    Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => {
                        std::thread::sleep(std::time::Duration::from_millis(20));
                        break;
                    }
                }
            }
            while let Ok(chunk) = erx.try_recv() {
                err.extend_from_slice(&chunk);
            }
            if let Some(st) = kid.try_wait().map_err(|e| crate::pypath::os_error(&e, &s.cmd[0]))? {
                watched.over(st.code().map_or(-9, |c| c as i64));
                for chunk in orx.iter() {
                    if let Some(cb) = each.as_deref_mut() {
                        cb(&chunk);
                    }
                    if !s.passing {
                        out.extend_from_slice(&chunk);
                    }
                }
                err.extend(erx.iter().flatten());
                break Some(st.code().map_or(-9, |c| c as i64));
            }
            if s.stall.is_some_and(|l| clock() - heard > l) {
                stalled = true;
                let _ = kid.kill();
                let st = kid.wait().map_err(|e| crate::pypath::os_error(&e, &s.cmd[0]))?;
                break Some(st.code().map_or(-9, |c| c as i64));
            }
            if limit.is_some_and(|l| clock() - begun > l) {
                let _ = kid.kill();
                let _ = kid.wait();
                break None;
            }
        };
        watched.over(rc.unwrap_or(-9));
        let ran = Ran { rc, out, err, stalled };
        if let Some(a) = asking {
            a.answered(&ran);
        }
        Ok(ran)
    }

    fn monotonic(&self) -> f64 {
        self.start.elapsed().as_secs_f64()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn quotes_as_the_log_does() {
        assert_eq!(quote("a/b.mp4"), "a/b.mp4");
        assert_eq!(quote("it's"), "'it'\\''s'");
        assert_eq!(quote(""), "''");
    }

    #[test]
    fn what_is_said_on_stderr_is_heard_in_its_order() {
        let says = "echo a; echo b >&2; echo c; echo d >&2; exit 3";
        let dir = std::env::temp_dir().join(format!("oncemore-514-{}", std::process::id()));
        let log = dir.join("burn.log").to_string_lossy().into_owned();
        for log in [None, Some(log)] {
            let mut host = ProcessHost::new("");
            let mut t = Tools::new(&mut host);
            let mut heard = String::new();
            let mut on = |p: &str| heard.push_str(p);
            let cmd: Vec<String> = ["sh", "-c", says].iter().map(|x| x.to_string()).collect();
            let e = run(&mut t, &cmd, RunOpts { log: log.clone(), on_output: Some(&mut on), ..Default::default() }).err().unwrap();
            assert_eq!((e.kind.as_str(), heard.as_str()), ("ToolFailedError", "a\nb\nc\nd\n"));
            if let Some(log) = log {
                assert!(std::fs::read_to_string(log).unwrap().ends_with("a\nb\nc\nd\n"));
            }
        }
        let _ = std::fs::remove_dir_all(dir);
    }

    #[test]
    fn pieces_cut_at_line_ends() {
        let mut p = Pieces::new();
        let mut got = vec![];
        p.feed(b"a\rb\nc", &mut |x| got.push(x));
        p.end(&mut |x| got.push(x));
        assert_eq!(got, vec!["a\r", "b\n", "c"]);
    }

    #[test]
    fn lists_as_ffmpeg_does() {
        let n: Vec<char> = "zscale".chars().collect();
        let out = " ... zscale           V->V       Apply resizing\n";
        assert!(line_starts(out, |s, i| ws_then(s, i, |s, j| token_then(s, j, None, |s, k| ws_then1(s, k, |s, m| word_then_space(s, m, &n))))));
        assert_eq!(version_in("ffmpeg version 7.1.1-static Copyright"), Some("7.1.1-static".into()));
        assert_eq!(xorriso_in("xorriso 1.5.6 : RockRidge"), Some("1.5.6".into()));
    }
}
