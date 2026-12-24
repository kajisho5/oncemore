//! What the GUI server asks of the computer, as the Python server's modules
//! answer it: os.path.realpath, the clock, random tokens, the settings
//! folder (settings.config_dir, settings.cache_dir) and the programs it
//! looks for (tools.find, tools.iso_tool, tools.install_hint). Only what the
//! frame needs: settings and tools are ported on their own (DECISIONS §416).

use std::collections::HashMap;
use std::io::Read;
use std::sync::{Mutex, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

use crate::json::Json;

// -- paths ---------------------------------------------------------------------------

/// os.path.join of two parts
pub fn join(a: &str, b: &str) -> String {
    if b.starts_with('/') || a.is_empty() {
        b.to_string()
    } else if a.ends_with('/') {
        format!("{a}{b}")
    } else {
        format!("{a}/{b}")
    }
}

/// os.path.dirname
pub fn dirname(p: &str) -> String {
    let i = p.rfind('/').map_or(0, |i| i + 1);
    let head = &p[..i];
    if !head.is_empty() && head.chars().any(|c| c != '/') {
        head.trim_end_matches('/').to_string()
    } else {
        head.to_string()
    }
}

/// os.path.basename
pub fn basename(p: &str) -> String {
    p.rsplit('/').next().unwrap_or("").to_string()
}

/// os.path.normpath (posix)
pub fn normpath(p: &str) -> String {
    if p.is_empty() {
        return ".".into();
    }
    let initial = if p.starts_with("//") && !p.starts_with("///") {
        2
    } else if p.starts_with('/') {
        1
    } else {
        0
    };
    let mut out: Vec<&str> = vec![];
    for c in p.split('/') {
        if c.is_empty() || c == "." {
            continue;
        }
        if c != ".." || (initial == 0 && out.is_empty()) || out.last() == Some(&"..") {
            out.push(c);
        } else if !out.is_empty() {
            out.pop();
        }
    }
    let s = "/".repeat(initial) + &out.join("/");
    if s.is_empty() {
        ".".into()
    } else {
        s
    }
}

pub fn home() -> String {
    std::env::var("HOME").unwrap_or_else(|_| "/".into())
}

/// os.path.expanduser
pub fn expanduser(p: &str) -> String {
    crate::pypath::expanduser(p, &home())
}

fn cwd() -> String {
    std::env::current_dir()
        .map(|p| p.to_string_lossy().into_owned())
        .unwrap_or_else(|_| "/".into())
}

/// os.path.realpath(p) (not strict): each link resolved in turn, a part that
/// is not there kept as written.
pub fn realpath(filename: &str) -> String {
    enum Part {
        Name(String),
        Seen(String),
    }
    let mut rest: Vec<Part> = filename
        .split('/')
        .rev()
        .map(|s| Part::Name(s.to_string()))
        .collect();
    let mut path = if filename.starts_with('/') {
        "/".to_string()
    } else {
        cwd()
    };
    let mut seen: HashMap<String, Option<String>> = HashMap::new();
    while let Some(part) = rest.pop() {
        let name = match part {
            Part::Seen(link) => {
                seen.insert(link, Some(path.clone()));
                continue;
            }
            Part::Name(n) => n,
        };
        if name.is_empty() || name == "." {
            continue;
        }
        if name == ".." {
            path = match path.rfind('/') {
                Some(0) | None => "/".into(),
                Some(i) => path[..i].to_string(),
            };
            continue;
        }
        let newpath = if path == "/" {
            format!("/{name}")
        } else {
            format!("{path}/{name}")
        };
        let meta = match std::fs::symlink_metadata(&newpath) {
            Ok(m) => m,
            Err(_) => {
                path = newpath;
                continue;
            }
        };
        if !meta.file_type().is_symlink() {
            path = newpath;
            continue;
        }
        if let Some(known) = seen.get(&newpath) {
            match known {
                Some(p) => path = p.clone(),
                None => path = newpath, // (a loop: left as it is)
            }
            continue;
        }
        let target = match std::fs::read_link(&newpath) {
            Ok(t) => t.to_string_lossy().into_owned(),
            Err(_) => {
                path = newpath;
                continue;
            }
        };
        seen.insert(newpath.clone(), None);
        if target.starts_with('/') {
            path = "/".into();
        }
        rest.push(Part::Seen(newpath));
        rest.extend(target.split('/').rev().map(|s| Part::Name(s.to_string())));
    }
    path
}

pub fn isfile(p: &str) -> bool {
    std::fs::metadata(p).is_ok_and(|m| m.is_file())
}

pub fn isdir(p: &str) -> bool {
    std::fs::metadata(p).is_ok_and(|m| m.is_dir())
}

pub fn islink(p: &str) -> bool {
    std::fs::symlink_metadata(p).is_ok_and(|m| m.file_type().is_symlink())
}

pub fn lexists(p: &str) -> bool {
    std::fs::symlink_metadata(p).is_ok()
}

pub fn exists(p: &str) -> bool {
    std::fs::metadata(p).is_ok()
}

/// st_mtime as Python makes the float: seconds + nanoseconds * 1e-9
pub fn mtime_of(m: &std::fs::Metadata) -> f64 {
    use std::os::unix::fs::MetadataExt;
    m.mtime() as f64 + m.mtime_nsec() as f64 * 1e-9
}

/// os.path.getmtime
pub fn getmtime(p: &str) -> Option<f64> {
    std::fs::metadata(p).ok().map(|m| mtime_of(&m))
}

/// The OSError's strerror: the system's words without the error number.
pub fn strerror(e: &std::io::Error) -> String {
    let text = e.to_string();
    text.split(" (os error").next().unwrap_or(&text).to_string()
}

// -- time -----------------------------------------------------------------------------

/// time.time()
pub fn now() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0)
}

fn civil(days: i64) -> (i64, u32, u32) {
    // (days since 1970-01-01 to a date: H. Hinnant's algorithm)
    let z = days + 719468;
    let era = z.div_euclid(146097);
    let doe = z.rem_euclid(146097);
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let m = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    (yoe + era * 400 + i64::from(m <= 2), m, d)
}

/// email.utils.formatdate(t, usegmt=True): the Date header's words
pub fn http_date(t: f64) -> String {
    let secs = t.floor() as i64;
    let days = secs.div_euclid(86400);
    let rem = secs.rem_euclid(86400);
    let (y, m, d) = civil(days);
    const WD: [&str; 7] = ["Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed"];
    const MON: [&str; 12] = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ];
    format!(
        "{}, {:02} {} {:04} {:02}:{:02}:{:02} GMT",
        WD[days.rem_euclid(7) as usize],
        d,
        MON[m as usize - 1],
        y,
        rem / 3600,
        rem % 3600 / 60,
        rem % 60
    )
}

#[repr(C)]
struct Tm {
    sec: i32,
    min: i32,
    hour: i32,
    mday: i32,
    mon: i32,
    year: i32,
    wday: i32,
    yday: i32,
    isdst: i32,
    // (tm_gmtoff and tm_zone on Linux and macOS, and room to spare)
    rest: [u64; 8],
}

extern "C" {
    fn localtime_r(t: *const i64, out: *mut Tm) -> *mut Tm;
    #[link_name = "mktime"]
    fn c_mktime(t: *mut Tm) -> i64;
}

/// time.localtime(t) as (year, month, day, hour, minute, second)
pub fn localtime(t: f64) -> (i32, i32, i32, i32, i32, i32) {
    let secs = t.floor() as i64;
    let mut tm = Tm {
        sec: 0,
        min: 0,
        hour: 0,
        mday: 1,
        mon: 0,
        year: 70,
        wday: 0,
        yday: 0,
        isdst: 0,
        rest: [0; 8],
    };
    // SAFETY: localtime_r writes one struct tm, which Tm holds with room to
    // spare, and reads the one time_t given.
    unsafe {
        localtime_r(&secs, &mut tm);
    }
    (tm.year + 1900, tm.mon + 1, tm.mday, tm.hour, tm.min, tm.sec)
}

/// time.mktime of a local date and time (datetime.timestamp() of one)
pub fn mktime(year: i64, month: i64, day: i64, hour: i64, minute: i64, second: i64) -> f64 {
    let mut tm = Tm {
        sec: second as i32,
        min: minute as i32,
        hour: hour as i32,
        mday: day as i32,
        mon: month as i32 - 1,
        year: year as i32 - 1900,
        wday: 0,
        yday: 0,
        isdst: -1,
        rest: [0; 8],
    };
    // SAFETY: mktime reads and normalizes the one struct tm given.
    unsafe { c_mktime(&mut tm) as f64 }
}

// -- random ----------------------------------------------------------------------------

/// os.urandom(n)
pub fn urandom(n: usize) -> Vec<u8> {
    let mut buf = vec![0u8; n];
    match std::fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut buf)) {
        Ok(()) => buf,
        Err(e) => panic!("no randomness: {e}"),
    }
}

/// secrets.token_urlsafe(n)
pub fn token_urlsafe(n: usize) -> String {
    const A: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    let b = urandom(n);
    let mut out = String::new();
    for chunk in b.chunks(3) {
        let v = (u32::from(chunk[0]) << 16)
            | (u32::from(*chunk.get(1).unwrap_or(&0)) << 8)
            | u32::from(*chunk.get(2).unwrap_or(&0));
        for i in 0..chunk.len() + 1 {
            out.push(A[(v >> (18 - 6 * i) & 63) as usize] as char);
        }
    }
    out
}

/// secrets.token_hex(n)
pub fn token_hex(n: usize) -> String {
    urandom(n).iter().map(|b| format!("{b:02x}")).collect()
}

// -- settings (the part the frame reads) -------------------------------------------------

/// settings.config_dir()
pub fn config_dir() -> String {
    if let Ok(env) = std::env::var("ONCEMORE_CONFIG") {
        if !env.is_empty() {
            return env;
        }
    }
    if cfg!(target_os = "macos") {
        return expanduser("~/Library/Application Support/oncemore");
    }
    let base = match std::env::var("XDG_CONFIG_HOME") {
        Ok(b) if !b.is_empty() => b,
        _ => expanduser("~/.config"),
    };
    join(&base, "oncemore")
}

/// json.load of a file: None when it cannot be read or is not JSON
pub fn load_json(path: &str) -> Option<Json> {
    let raw = std::fs::read(path).ok()?;
    let text = String::from_utf8(raw).ok()?;
    // (open(..., encoding="utf-8") reads any line end as "\n")
    let text = text.replace("\r\n", "\n").replace('\r', "\n");
    match crate::pyjson::loads(&text, true) {
        Ok(Ok(v)) => Some(v),
        _ => None,
    }
}

/// settings.load(): settings.json, {} when it is not a dict
pub fn settings_load() -> Json {
    match load_json(&join(&config_dir(), "settings.json")) {
        Some(v @ Json::Obj(_)) => v,
        _ => Json::Obj(vec![]),
    }
}

/// settings.cache_folder()
pub fn cache_folder() -> Option<String> {
    if let Ok(env) = std::env::var("ONCEMORE_CACHE") {
        if !env.is_empty() {
            return Some(env);
        }
    }
    match settings_load().get("cache_dir") {
        Some(Json::Str(s)) if !s.is_empty() => Some(s.clone()),
        _ => None,
    }
}

/// settings.cache_dir(base_dir)
pub fn cache_dir(base_dir: &str) -> String {
    crate::clips::cache_dir(base_dir, cache_folder().as_deref())
}

// -- tools (the part the frame reads) ----------------------------------------------------

fn which_cache() -> &'static Mutex<HashMap<String, Option<String>>> {
    static C: OnceLock<Mutex<HashMap<String, Option<String>>>> = OnceLock::new();
    C.get_or_init(|| Mutex::new(HashMap::new()))
}

fn executable(p: &str) -> bool {
    use std::os::unix::fs::PermissionsExt;
    std::fs::metadata(p).is_ok_and(|m| m.is_file() && m.permissions().mode() & 0o111 != 0)
}

/// shutil.which(cmd)
pub fn which(cmd: &str) -> Option<String> {
    if cmd.contains('/') {
        return executable(cmd).then(|| cmd.to_string());
    }
    let path = std::env::var("PATH").unwrap_or_else(|_| "/bin:/usr/bin".into());
    for dir in path.split(':') {
        let full = join(if dir.is_empty() { "." } else { dir }, cmd);
        if executable(&full) {
            return Some(full);
        }
    }
    None
}

/// What goes with this program where it is installed: `Resources` beside the
/// folder it is in, with the page, the fonts and, in the Mac app, ffmpeg. Also
/// where it is started through a link (`oncemore` in a terminal; §557).
pub fn resources() -> Option<String> {
    let exe = std::env::current_exe().and_then(|p| p.canonicalize()).ok()?;
    let d = exe.parent()?.parent()?.join("Resources");
    d.join("app/oncemore/gui/static/index.html").is_file().then(|| d.to_string_lossy().into_owned())
}

/// Where the app keeps its own ffmpeg (tools._BUNDLED_DIR)
pub fn bundled_dir() -> String {
    resources().map_or_else(|| "/nonexistent".into(), |d| join(&d, "ffmpeg"))
}

/// tools.find(name)
pub fn find(name: &str) -> Option<String> {
    if let Some(hit) = which_cache().lock().unwrap_or_else(std::sync::PoisonError::into_inner).get(name) {
        return hit.clone();
    }
    let mut path = None;
    let mut chosen = false;
    let env = match name {
        "ffmpeg" => Some("ONCEMORE_FFMPEG"),
        "ffprobe" => Some("ONCEMORE_FFPROBE"),
        "xorriso" => Some("ONCEMORE_XORRISO"),
        "genisoimage" => Some("ONCEMORE_GENISOIMAGE"),
        "mkisofs" => Some("ONCEMORE_MKISOFS"),
        _ => None,
    };
    if let Some(Ok(cand)) = env.map(std::env::var) {
        if !cand.is_empty() {
            // (that program or none: no other is used in its place; §425)
            chosen = true;
            path = if isfile(&cand) {
                Some(cand.clone())
            } else {
                which(&cand)
            };
        }
    }
    if path.is_none() && !chosen && matches!(name, "ffmpeg" | "ffprobe") {
        let cand = join(&bundled_dir(), name);
        if executable(&cand) {
            path = Some(cand);
        }
    }
    if path.is_none() && !chosen && matches!(name, "ffmpeg" | "ffprobe") && cfg!(target_os = "macos") {
        for keg in [
            "/opt/homebrew/opt/ffmpeg-full/bin",
            "/usr/local/opt/ffmpeg-full/bin",
        ] {
            let cand = join(keg, name);
            if executable(&cand) {
                path = Some(cand);
                break;
            }
        }
    }
    if path.is_none() && !chosen {
        path = which(name);
    }
    which_cache()
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .insert(name.to_string(), path.clone());
    path
}

/// tools.iso_tool()[0]: "builtin" comes first, so it is always the one
pub fn iso_tool() -> &'static str {
    "builtin"
}

/// tools.install_hint()
pub fn install_hint() -> String {
    if cfg!(target_os = "macos") {
        "brew install ffmpeg-full".into()
    } else {
        "sudo apt-get install -y ffmpeg genisoimage".into()
    }
}

/// tools.has_drawtext(): whether this ffmpeg lists the drawtext filter
pub fn has_drawtext(ffmpeg: &str) -> bool {
    let cmd = [ffmpeg, "-hide_banner", "-filters"].map(String::from);
    let Ok((_, out, _)) = crate::tools::capture(&mut crate::tools::ProcessHost::new(""), &cmd, false, None) else {
        return false;
    };
    String::from_utf8_lossy(&out).lines().any(|l| {
        let mut w = l.split_whitespace();
        w.next().is_some() && w.next() == Some("drawtext")
    })
}

/// menu.drawtext_probe()["ok"], as far as the frame can say it: the filter
/// listed, and, with ONCEMORE_FONT, that font there and one picture drawn
/// with it. Finding the menu font without ONCEMORE_FONT (fc-list) is the
/// menu module's, not ported yet: the filter's being listed answers then.
pub fn drawtext_ok(ffmpeg: &str) -> bool {
    if !has_drawtext(ffmpeg) {
        return false;
    }
    let font = match std::env::var("ONCEMORE_FONT") {
        Ok(f) if !f.is_empty() => f,
        _ => return true,
    };
    if !isfile(&font) {
        return false;
    }
    let Ok(dir) = crate::pyos::mkdtemp("oncemore-doctor-") else {
        return false;
    };
    let ext = crate::pypath::splitext(&font).1;
    let link = join(
        &dir,
        &format!("font{}", if ext.is_empty() { ".ttf" } else { &ext }),
    );
    if std::os::unix::fs::symlink(&font, &link).is_err() && std::fs::copy(&font, &link).is_err() {
        crate::pyos::rmtree(&dir);
        return false;
    }
    let _ = std::fs::write(join(&dir, "t.txt"), "Ag");
    let mut c = std::process::Command::new(ffmpeg);
    c.args([
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=64x32:d=1",
            "-vf",
        ])
        .arg(format!(
            "drawtext=fontfile={}:textfile=t.txt:fontsize=24:fontcolor=white:x=2:y=2,format=gray",
            basename(&link)
        ))
        .args(["-frames:v", "1", "-f", "rawvideo", "pipe:1"])
        .current_dir(&dir)
        .stderr(std::process::Stdio::null());
    let out = crate::children::output(&mut c);
    crate::pyos::rmtree(&dir);
    matches!(out, Ok(o) if o.status.success() && o.stdout.iter().any(|&b| b > 128))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dates_and_tokens() {
        assert_eq!(http_date(0.0), "Thu, 01 Jan 1970 00:00:00 GMT");
        assert_eq!(http_date(1797552000.5), "Fri, 18 Dec 2026 00:00:00 GMT");
        assert_eq!(token_urlsafe(18).len(), 24);
        assert!(token_urlsafe(18)
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_'));
        assert_eq!(token_hex(4).len(), 8);
    }

    #[test]
    fn paths() {
        assert_eq!(normpath("/a/./b/../c//"), "/a/c");
        assert_eq!(dirname("/a/b"), "/a");
        assert_eq!(dirname("/a"), "/");
        assert_eq!(realpath("/"), "/");
        assert_eq!(realpath("/nonexistent-x/../y"), "/y");
    }
}

// -- fc-list (the faces of a font's family) ----------------------------------------------

/// fontfaces' fc-list as the Python runs it: `which("fc-list")`, then its
/// output as text (a failure to run it is no output).
pub struct SysFc;

impl crate::fontfaces::Fc for SysFc {
    fn list(&self, family: &str) -> Option<std::result::Result<String, ()>> {
        let fc = which("fc-list")?;
        let mut c = std::process::Command::new(fc);
        c.args([format!(":family={family}"), "file".to_string()]).stderr(std::process::Stdio::null());
        match crate::children::output(&mut c) {
            Ok(out) => Some(Ok(String::from_utf8_lossy(&out.stdout).into_owned())),
            Err(_) => Some(Err(())),
        }
    }
}

extern "C" {
    fn sysconf(name: i32) -> i64;
}

/// os.cpu_count() or 1 (sysconf of the processors online)
pub fn cpu_count() -> i64 {
    // (_SC_NPROCESSORS_ONLN: 84 on Linux, 58 on macOS)
    let name = if cfg!(target_os = "macos") { 58 } else { 84 };
    // SAFETY: sysconf reads nothing of ours and returns a number.
    let n = unsafe { sysconf(name) };
    if n < 1 {
        1
    } else {
        n
    }
}

/// datetime.now().astimezone().isoformat(timespec="seconds")
pub fn now_iso() -> String {
    let secs = now().floor() as i64;
    let mut tm = Tm {
        sec: 0,
        min: 0,
        hour: 0,
        mday: 1,
        mon: 0,
        year: 70,
        wday: 0,
        yday: 0,
        isdst: 0,
        rest: [0; 8],
    };
    // SAFETY: as in localtime()
    unsafe {
        localtime_r(&secs, &mut tm);
    }
    // (tm_gmtoff: the first long after the nine ints)
    let off = tm.rest[0] as i64;
    let (sign, a) = if off < 0 { ('-', -off) } else { ('+', off) };
    let mut zone = format!("{sign}{:02}:{:02}", a / 3600, a % 3600 / 60);
    if a % 60 != 0 {
        zone.push_str(&format!(":{:02}", a % 60));
    }
    format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}{zone}",
        tm.year + 1900,
        tm.mon + 1,
        tm.mday,
        tm.hour,
        tm.min,
        tm.sec
    )
}

extern "C" {
    fn access(path: *const std::os::raw::c_char, mode: i32) -> i32;
}

/// os.access(p, os.W_OK)
pub fn writable(p: &str) -> bool {
    let Ok(c) = std::ffi::CString::new(p) else {
        return false;
    };
    // SAFETY: a NUL-terminated path, read only
    unsafe { access(c.as_ptr(), 2) == 0 }
}

/// datetime.now(timezone.utc).replace(microsecond=0).isoformat()
pub fn utc_iso() -> String {
    let secs = now().floor() as i64;
    let (days, s) = (secs.div_euclid(86400), secs.rem_euclid(86400));
    // (the civil date of a day count from 1970-01-01)
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let (d, m) = (doy - (153 * mp + 2) / 5 + 1, if mp < 10 { mp + 3 } else { mp - 9 });
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}+00:00", s / 3600, s / 60 % 60, s % 60)
}

extern "C" {
    fn uname(buf: *mut u8) -> i32;
}

/// platform.system(), platform.release(), platform.machine()
pub fn platform() -> [String; 3] {
    // (struct utsname: names of 65 bytes each on Linux, 256 on macOS)
    let n = if cfg!(target_os = "macos") { 256 } else { 65 };
    let mut buf = vec![0u8; 4096];
    // SAFETY: uname fills one struct utsname, at most 6 * 256 bytes.
    if unsafe { uname(buf.as_mut_ptr()) } != 0 {
        return Default::default();
    }
    let field = |k: usize| {
        let b = &buf[k * n..(k + 1) * n];
        String::from_utf8_lossy(&b[..b.iter().position(|c| *c == 0).unwrap_or(n)]).into_owned()
    };
    [field(0), field(2), field(4)]
}
