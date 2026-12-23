//! oncemore.burn: writing a built disc image to a disc (DECISIONS §186,
//! §188, §198–§200, §230–§233, §236, §257), ported with Python's behaviour
//! (DECISIONS §420): the burn speed, hdiutil's and growisofs's command
//! lines, the writers a computer reports, the image's kind and size, the
//! hint a failed burn's words choose, the progress read from the writer's
//! output, the layer break, the wait for a blank disc, and one image burned
//! on several writers.
//!
//! The programs are run through `tools::run` (its Host); what burn reads of
//! the computer itself (a writer's device being there, its clock, the pause
//! between tries, whether a timer may fire) is a `BurnSys`, and what it
//! says a `Rep`.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Condvar, Mutex};

use crate::errors::{oncemore, raise, PyErr, Result};
use crate::json::{self, Json};
use crate::layerbreak;
use crate::py;
use crate::pyos;
use crate::pypath;
use crate::regex::Regex;
use crate::report::Reporter;
use crate::tools::{self, RunOpts, Tools};
use crate::unicode;

/// where Linux usually has the first DVD writer
pub const DEVICES: [&str; 2] = ["/dev/dvd", "/dev/sr0"];
pub const WAIT_BLANK: f64 = 30.0 * 60.0;
pub const WAIT_BLANK_EVERY: f64 = 5.0;
pub const BURNING_AFTER: f64 = 8.0;
/// project.CAPACITY
pub const DVD5: i64 = 2_295_104 * 2048;
pub const DVD9: i64 = 4_171_712 * 2048;

fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn opt(v: Option<&str>) -> Json {
    v.map_or(Json::Null, Json::str)
}

/// What an OncemoreError carries beside its message: (message, extras).
pub fn parts(e: &PyErr) -> (String, Json) {
    match e.message.split_once("\0\0") {
        Some((m, x)) => (m.to_string(), json::parse(x).unwrap_or(Json::Obj(vec![]))),
        None => (e.message.clone(), Json::Obj(vec![])),
    }
}

fn is_os_error(kind: &str) -> bool {
    matches!(
        kind,
        "OSError"
            | "FileNotFoundError"
            | "PermissionError"
            | "IsADirectoryError"
            | "NotADirectoryError"
            | "FileExistsError"
            | "BlockingIOError"
            | "ChildProcessError"
            | "InterruptedError"
            | "TimeoutError"
    )
}

/// What burn says (report.Reporter's methods it calls), from any thread.
pub trait Rep: Sync {
    fn warn(&self, message: &str);
    fn step(&self, step: &str, message: &str, item: Option<&str>);
    fn progress(&self, step: &str, fraction: f64, item: Option<&str>, detail: Option<Json>);
}

/// A Reporter shared by the writers' threads, with the clock its progress
/// is timed by.
pub struct Shared<'a> {
    pub rep: Mutex<&'a mut Reporter>,
    pub clock: Box<dyn Fn() -> f64 + Sync + 'a>,
}

impl Rep for Shared<'_> {
    fn warn(&self, message: &str) {
        self.rep.lock().unwrap_or_else(std::sync::PoisonError::into_inner).warn(&Json::str(message));
    }

    fn step(&self, step: &str, message: &str, item: Option<&str>) {
        self.rep.lock().unwrap_or_else(std::sync::PoisonError::into_inner).step(&Json::str(step), &Json::str(message), &opt(item));
    }

    fn progress(&self, step: &str, fraction: f64, item: Option<&str>, detail: Option<Json>) {
        let now = (self.clock)();
        let detail = detail.unwrap_or(Json::Null);
        self.rep.lock().unwrap_or_else(std::sync::PoisonError::into_inner).progress(now, &Json::str(step), fraction, &opt(item), &detail);
    }
}

/// What burn reads of the computer besides the programs it runs.
pub trait BurnSys: Sync {
    /// os.path.exists of a writer's device
    fn exists(&self, p: &str) -> bool;
    /// time.monotonic()
    fn monotonic(&self) -> f64;
    /// later.pause(seconds)
    fn pause(&self, seconds: f64) -> Result<()>;
    /// whether a threading.Timer fires when its time is up (real time)
    fn timers(&self) -> bool {
        true
    }
}

/// The computer itself.
pub struct RealSys;

fn epoch() -> std::time::Instant {
    static START: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    *START.get_or_init(std::time::Instant::now)
}

impl BurnSys for RealSys {
    fn exists(&self, p: &str) -> bool {
        pyos::exists(p)
    }

    fn monotonic(&self) -> f64 {
        epoch().elapsed().as_secs_f64()
    }

    fn pause(&self, seconds: f64) -> Result<()> {
        crate::later::pause(seconds, &mut || self.monotonic(), &mut |s| {
            std::thread::sleep(std::time::Duration::from_secs_f64(s))
        })
    }
}

// -- the speed and the command -------------------------------------------------------

/// A burn speed: "max", a whole number from 1, or none.
#[derive(Clone, Debug, PartialEq)]
pub enum Speed {
    Max,
    N(Json),
}

impl Speed {
    pub fn json(&self) -> Json {
        match self {
            Speed::Max => Json::str("max"),
            Speed::N(n) => n.clone(),
        }
    }
}

/// check_speed(speed)
pub fn check_speed(speed: &Json) -> Result<Option<Speed>> {
    if matches!(speed, Json::Null) || *speed == Json::str("") {
        return Ok(None);
    }
    let text = speed.to_str();
    if unicode::strip(&text).to_lowercase() == "max" {
        return Ok(Some(Speed::Max));
    }
    let t = unicode::strip(&text).trim_end_matches(['x', 'X']).to_string();
    let n = py::int_of(&t).ok();
    match n {
        Some(n) if !py::json_cmp(&n, &Json::Int(1)).is_some_and(|o| o.is_lt()) => Ok(Some(Speed::N(n))),
        _ => oncemore(
            "OncemoreError",
            format!("a burn speed is max or a whole number from 1, not {}", speed.repr()),
            vec![("code", Json::str("burn_speed")), ("params", obj(vec![("speed", Json::Str(text))]))],
        ),
    }
}

fn platform_win(t: &Tools) -> bool {
    t.host.platform().starts_with("win")
}

/// command(iso, device, layer_break, speed, test)
pub fn command(t: &mut Tools, sys: &dyn BurnSys, iso: &str, device: Option<&str>, layer_break: &Json, speed: &Json, test: bool) -> Result<Vec<String>> {
    let speed = check_speed(speed)?;
    if t.is_macos() {
        let mut cmd = vec![t.find("hdiutil").unwrap_or_else(|| "hdiutil".into()), "burn".into(), iso.into(), "-forceclose".into()];
        if !crate::contract::as_1_6() {
            // (how far it is, as PERCENT:N lines; without it a pipe is told nothing, §534)
            cmd.push("-puppetstrings".into());
        }
        if let Some(s) = &speed {
            cmd.extend(["-speed".to_string(), s.json().to_str()]);
        }
        if test {
            cmd.extend(["-testburn".to_string(), "-noverifyburn".into()]);
        }
        if let Some(d) = device.filter(|d| !d.is_empty()) {
            cmd.extend(["-device".to_string(), d.into()]);
        }
        return Ok(cmd);
    }
    if test {
        return oncemore(
            "OncemoreError",
            "a test write needs a Mac (hdiutil burn -testburn); growisofs has no documented test mode",
            vec![("code", Json::str("burn_test_mac"))],
        );
    }
    if platform_win(t) {
        return oncemore(
            "OncemoreError",
            "oncemore cannot burn discs on Windows",
            vec![("hint", Json::str("Right-click the .iso in Explorer and choose \"Burn disc image\"."))],
        );
    }
    let Some(exe) = t.find("growisofs") else {
        return oncemore(
            "MissingToolsError",
            "burning a DVD needs growisofs",
            vec![("hint", Json::str("Install dvd+rw-tools (Debian / Ubuntu: sudo apt install growisofs)."))],
        );
    };
    let device = match device {
        Some(d) => d.to_string(),
        None => match DEVICES.iter().find(|d| sys.exists(d)) {
            Some(d) => d.to_string(),
            None => {
                return oncemore(
                    "OncemoreError",
                    format!("no DVD writer found (looked for {})", DEVICES.join(", ")),
                    vec![("hint", Json::str("Connect a DVD writer, or name its device.")), ("code", Json::str("no_burner"))],
                )
            }
        },
    };
    let mut cmd = vec![exe, "-dvd-compat".into()];
    if layer_break.truthy() {
        cmd.push(format!("-use-the-force-luke=break:{}", layer_break.to_str()));
    }
    if let Some(Speed::N(n)) = &speed {
        cmd.push(format!("-speed={}", n.to_str()));
    }
    cmd.extend(["-Z".to_string(), format!("{device}={iso}")]);
    Ok(cmd)
}

// -- the writers ------------------------------------------------------------------------

/// str.splitlines()
fn lines(text: &str) -> Vec<String> {
    crate::chapterfile::splitlines(text)
}

// (hdiutil's list and what -device takes: burn.py, §477)
const MAC_PATH: &str = r"IO[A-Za-z]+:/";
const MAC_NAME: &str = r"^(.+) via (\S+) \(\w+\)$";

struct Writer {
    line: String,
    path: String,
    info: Vec<(String, Json)>,
}

/// parse_hdiutil_list(text)
pub fn parse_hdiutil_list(text: &str) -> Result<Json> {
    let (is_path, named) = (Regex::new(MAC_PATH)?, Regex::new(MAC_NAME)?);
    let mut out: Vec<Writer> = vec![];
    for line in lines(text) {
        let said = unicode::strip(&line).to_string();
        if said.is_empty() {
            continue;
        }
        let chars: Vec<char> = said.chars().collect();
        if is_path.match_at(&chars, 0).is_some() {
            match out.last_mut().filter(|d| d.path.is_empty()) {
                Some(d) => d.path = said,
                None => out.push(Writer { line: said.clone(), path: said, info: vec![] }),
            }
        } else if !line.chars().next().is_some_and(unicode::space) {
            out.push(Writer { line: said, path: String::new(), info: vec![] });
        } else if let (Some(d), Some((key, value))) = (out.last_mut(), said.split_once(':')) {
            json::set(&mut d.info, &unicode::strip(key).to_lowercase(), Json::str(unicode::strip(value)));
        }
    }
    let mut drives = vec![];
    for d in out {
        let get = |k: &str| d.info.iter().find(|(n, _)| n == k).and_then(|(_, v)| v.as_str()).unwrap_or("").to_string();
        let words: Vec<String> = [get("vendor"), get("product")].into_iter().filter(|x| !x.is_empty()).collect();
        let name = if !words.is_empty() {
            words.join(" ")
        } else if let Some(g) = named.findall_groups(&d.line).first() {
            let what: Vec<&str> = g[0].split(unicode::space).filter(|w| !w.is_empty()).collect();
            format!("{} ({})", what.join(" "), g[1])
        } else {
            d.line.clone()
        };
        let device = if d.path.is_empty() { d.line } else { d.path };
        drives.push(obj(vec![("device", Json::Str(device)), ("name", Json::Str(name))]));
    }
    Ok(Json::Arr(drives))
}

/// mac_device(device, found)
pub fn mac_device(device: Option<&str>, found: &Json) -> Option<String> {
    let device = device.filter(|d| !d.is_empty())?;
    let found = found.as_arr().map(|a| a.to_vec()).unwrap_or_default();
    let text = |d: &Json, k: &str| d.get(k).and_then(|v| v.as_str()).unwrap_or("").to_string();
    let named = found.iter().find(|d| text(d, "device") == device || text(d, "name") == device);
    if named.is_some() && found.len() == 1 {
        return None;
    }
    let path = named.map_or(device.to_string(), |d| text(d, "device"));
    path.contains('/').then_some(path)
}

/// int(n[2:]) of a name sr\d+
fn sr_number(n: &str) -> Json {
    let digits: String = n.chars().skip(2).map(|c| unicode::decimal(c).map_or(c, |d| (b'0' + d as u8) as char)).collect();
    py::int_of(&digits).unwrap_or(Json::Int(0))
}

/// drives(sysfs)
pub fn drives(t: &mut Tools, sys: &dyn BurnSys, sysfs: &str) -> Result<Json> {
    if t.is_macos() {
        let cmd = vec![t.find("hdiutil").unwrap_or_else(|| "hdiutil".into()), "burn".into(), "-list".into()];
        return match tools::capture(t.host, &cmd, true, Some(Json::Int(20))) {
            Ok((_, out, _)) => parse_hdiutil_list(&String::from_utf8_lossy(&out)),
            Err(e) if is_os_error(&e.kind) || e.kind == "TimeoutExpired" || e.kind == "SubprocessError" => Ok(Json::Arr(vec![])),
            Err(e) => Err(e),
        };
    }
    if platform_win(t) {
        return Ok(Json::Arr(vec![]));
    }
    let re = Regex::new(r"sr\d+")?;
    let mut names: Vec<String> = match pyos::listdir(sysfs) {
        Ok(v) => v.into_iter().filter(|n| re.fullmatch(n)).collect(),
        Err(e) if is_os_error(&e.kind) => vec![],
        Err(e) => return Err(e),
    };
    names.sort_by(|a, b| py::json_cmp(&sr_number(a), &sr_number(b)).unwrap_or(std::cmp::Ordering::Equal));
    let mut found = vec![];
    for n in names {
        let mut words = vec![];
        for part in ["vendor", "model"] {
            let p = pypath::join(&pypath::join(&pypath::join(sysfs, &n), "device"), part);
            if let Ok(text) = tools::read_text(&p) {
                words.push(unicode::strip(&text).to_string());
            }
        }
        let device = format!("/dev/{n}");
        let label: Vec<String> = words.into_iter().filter(|w| !w.is_empty()).collect();
        let label = label.join(" ");
        let name = if label.is_empty() { device.clone() } else { format!("{label} ({device})") };
        found.push(obj(vec![("device", Json::Str(device)), ("name", Json::Str(name))]));
    }
    if found.is_empty() {
        found = DEVICES.iter().filter(|d| sys.exists(d)).map(|d| obj(vec![("device", Json::str(d)), ("name", Json::str(d))])).collect();
    }
    Ok(Json::Arr(found))
}

// -- the image ------------------------------------------------------------------------

fn le16(b: &[u8], o: usize) -> i64 {
    u16::from_le_bytes([b[o], b[o + 1]]) as i64
}

fn le32(b: &[u8], o: usize) -> i64 {
    u32::from_le_bytes([b[o], b[o + 1], b[o + 2], b[o + 3]]) as i64
}

fn read(f: &mut std::fs::File, at: i64, n: i64) -> Result<Vec<u8>> {
    pypath::read_at(f, at as u64, n as u64)
}

fn image_kind_(iso: &str) -> Result<Option<&'static str>> {
    let s = layerbreak::SECTOR;
    let mut f = pypath::open_rb(iso)?;
    let pvd = read(&mut f, 16 * s, s)?;
    if pvd.len() >= 6 && pvd[..6] == *b"\x01CD001" {
        let root = &pvd[156.min(pvd.len())..190.min(pvd.len())];
        let lba = layerbreak::u32_(root, 6)?;
        let size = layerbreak::u32_(root, 14)?.min(64 * s);
        let mut names = vec![];
        for r in layerbreak::records_be(&mut f, lba, size)? {
            let (n, _, _, d) = r?;
            if d {
                names.push(n);
            }
        }
        if names.iter().any(|n| n == "VIDEO_TS") {
            return Ok(Some("dvd"));
        }
        if names.iter().any(|n| n == "BDMV") {
            return Ok(Some("bluray"));
        }
    }
    let avdp = read(&mut f, 256 * s, s)?;
    if avdp.len() < 24 || le16(&avdp, 0) != 2 {
        return Ok(None);
    }
    let (length, loc) = (le32(&avdp, 16), le32(&avdp, 20));
    for i in 0..(length / s).max(1).min(64) {
        let d = read(&mut f, (loc + i) * s, s)?;
        if d.len() < 248 {
            return Ok(None);
        }
        let tag = le16(&d, 0);
        let mut id = d[217..236].to_vec();
        while id.last() == Some(&0) {
            id.pop();
        }
        if tag == 6 && id == b"*OSTA UDF Compliant" {
            let rev = le16(&d, 240);
            return Ok(if rev >= 0x0250 { Some("bluray") } else if rev != 0 { Some("dvd") } else { None });
        }
        if tag == 8 {
            break;
        }
    }
    Ok(None)
}

/// image_kind(iso): "dvd", "bluray" or None
pub fn image_kind(iso: &str) -> Result<Option<&'static str>> {
    match image_kind_(iso) {
        Ok(k) => Ok(k),
        Err(e) if is_os_error(&e.kind) || e.kind == "error" || e.kind == "IndexError" => Ok(None),
        Err(e) => Err(e),
    }
}

/// image_info(iso)
pub fn image_info(iso: &str) -> Result<Json> {
    let size = pyos::getsize(iso)?;
    Ok(obj(vec![("path", Json::str(iso)), ("bytes", Json::Int(size)), ("kind", opt(image_kind(iso)?))]))
}

fn gb(n: i64) -> String {
    format!("{} GB", py::fixed(n as f64 / 1e9, 1))
}

/// Whether an image is a 4K Blu-ray's: its index says so. The small files
/// are at the image's beginning or its end.
fn is_4k(iso: &str) -> bool {
    use std::io::{Read, Seek, SeekFrom};
    const PART: u64 = 32 << 20;
    let look = |at: u64| -> std::io::Result<bool> {
        let mut f = std::fs::File::open(iso)?;
        f.seek(SeekFrom::Start(at))?;
        let mut b = vec![];
        f.take(PART).read_to_end(&mut b)?;
        Ok(b.chunks(2048).any(|c| c.starts_with(b"INDX0300")))
    };
    let size = std::fs::metadata(iso).map_or(0, |m| m.len());
    look(0).unwrap_or(false) || (size > PART && look((size - PART) / 2048 * 2048).unwrap_or(false))
}

/// The blank discs an image of this kind goes on: (name, bytes), the smallest first. `uhd`: a 4K Blu-ray's
pub fn blanks(kind: Option<&str>, uhd: bool) -> Vec<(&'static str, i64)> {
    let mut v: Vec<(&'static str, i64)> = match kind {
        Some("dvd") => vec![("DVD5", DVD5), ("DVD9", DVD9)],
        Some("bluray") => crate::bluray::CAPACITY.iter().map(|x| (x.0, x.1)).collect(),
        _ => crate::bluray::CAPACITY.iter().skip(1).map(|x| (x.0, x.1)).collect(),
    };
    if uhd {
        v.push(("BD100", crate::uhd::BD100));
    }
    v
}

/// image_bytes(iso): how many bytes a disc image says it has; None: it says nothing, so it is no disc image
pub fn image_bytes(iso: &str) -> Result<Option<i64>> {
    let s = layerbreak::SECTOR;
    let mut f = pypath::open_rb(iso)?;
    let mut sector = |n: i64| read(&mut f, n * s, s);
    let pvd = sector(16)?;
    if pvd.len() as i64 == s && pvd[1..6] == *b"CD001" {
        return Ok(Some(if pvd[0] == 1 { le32(&pvd, 80) * s } else { 0 }));
    }
    let avdp = sector(256)?;
    if (avdp.len() as i64) < s || le16(&avdp, 0) != 2 {
        return Ok(None);
    }
    let (length, loc) = (le32(&avdp, 16), le32(&avdp, 20));
    for i in 0..(length / s).max(1).min(64) {
        let d = sector(loc + i)?;
        // (a Partition Descriptor, ECMA-167 3/10.5)
        if d.len() as i64 == s && le16(&d, 0) == 5 {
            return Ok(Some((le32(&d, 188) + le32(&d, 192)) * s));
        }
    }
    Ok(Some(0))
}

/// check_whole(iso): what would only use up a blank disc is refused, a file that is no disc image and one copied by half
/// (§517). A drive reads a disc a few sectors short at its end, so that much may be missing.
pub fn check_whole(iso: &str) -> Result<()> {
    let Some(need) = image_bytes(iso)? else {
        let name = pypath::basename(iso);
        return oncemore(
            "OncemoreError",
            format!("{name} is not a disc image"),
            vec![
                ("hint", Json::str("Choose the .iso file a disc build made, or another disc image, then try again.")),
                ("code", Json::str("burn_no_image")),
                ("params", obj(vec![("file", Json::Str(name))])),
            ],
        );
    };
    not_cut_off(iso, need)
}

/// check_whole() of what may be no image at all, or a folder: those are for others to say. (2.0 only)
pub fn whole_if_image(path: &str) -> Result<()> {
    if !pyos::isfile(path) {
        return Ok(());
    }
    image_bytes(path)?.map_or(Ok(()), |need| not_cut_off(path, need))
}

/// An image that says it holds `need` bytes and is shorter was copied by half.
pub fn not_cut_off(iso: &str, need: i64) -> Result<()> {
    if need - 150 * layerbreak::SECTOR > pyos::getsize(iso)? {
        return Err(crate::discread::cut_off(iso, need)?);
    }
    Ok(())
}

/// check_size(iso, kind, rep)
pub fn check_size(iso: &str, kind: Option<&str>, rep: Option<&dyn Rep>) -> Result<i64> {
    check_bytes(&pypath::basename(iso), pyos::getsize(iso)?, kind, &|| is_4k(iso), rep)
}

/// check_size for an image of `size` bytes named `base` (one that is not made yet has no file). `uhd`: whether it is a 4K
/// Blu-ray's, asked only when that matters
pub fn check_bytes(base: &str, size: i64, kind: Option<&str>, uhd: &dyn Fn() -> bool, rep: Option<&dyn Rep>) -> Result<i64> {
    let (bd25, bd50) = (crate::bluray::CAPACITY[0].1, crate::bluray::CAPACITY[1].1);
    let (one, two, names) = match kind {
        Some("bluray") => (bd25, bd50, ("BD25", "BD50")),
        Some("dvd") => (DVD5, DVD9, ("DVD5", "DVD9")),
        _ => (bd50, bd50, ("BD50", "BD50")),
    };
    let disc = if names.1 == "DVD9" { "a dual-layer DVD (DVD9)" } else { "a dual-layer Blu-ray (BD50)" };
    // (a 4K disc has a third size)
    let xl = kind == Some("bluray") && size > bd50 && !crate::contract::as_1_6() && uhd();
    let (two, disc) = if xl { (crate::uhd::BD100, "a triple-layer Blu-ray (BD-R XL, BD100)") } else { (two, disc) };
    if xl && size <= two {
        if let Some(rep) = rep {
            rep.warn(&format!("{base} is {}: it needs a 100 GB blank (BD-R XL)", gb(size)));
        }
        return Ok(size);
    }
    if size > two {
        return oncemore(
            "OncemoreError",
            format!("{base} is {}, more than {disc} holds ({})", gb(size), gb(two)),
            vec![
                ("hint", Json::str("Build the disc smaller: shorter titles or a lower bitrate.")),
                ("details", obj(vec![("problem", Json::str("too_big")), ("bytes", Json::Int(size)), ("capacity", Json::Int(two))])),
                ("code", Json::str("burn_too_big")),
                (
                    "params",
                    obj(vec![
                        ("file", Json::str(base)),
                        ("size", Json::Str(gb(size))),
                        ("disc", Json::str(names.1)),
                        ("capacity", Json::Str(gb(two))),
                    ]),
                ),
            ],
        );
    }
    if size > one {
        if let Some(rep) = rep {
            rep.warn(&format!(
                "{base} is {}: it needs a dual-layer blank ({}); a single-layer one ({}) holds {}",
                gb(size),
                names.1,
                names.0,
                gb(one)
            ));
        }
    }
    Ok(size)
}

// -- a failed burn's words ------------------------------------------------------------

pub const PROBLEMS: [(&str, &str, &str); 5] = [
    (
        "no_writer",
        r"\bno (?:cd/dvd )?(?:device|burner|drive|writer|recorder)s?\b|(?:could not|couldn't|unable to) find (?:a |the |any )?(?:device|burner|drive|writer|recorder)",
        "No disc writer was found. Connect the writer (and switch it on), or name it as the Recorder.",
    ),
    (
        "no_blank",
        r"\bno (?:media|medium|disc|disk)\b|\bnot (?:blank|empty|writ(?:e)?able|appendable|recordable|recognized as recordable)\b|read-only|\bwrite.?protect",
        "There is no blank disc in the writer, or the disc cannot be written. Insert a new blank disc (a DVD-R / DVD+R, or a BD-R for a Blu-ray image).",
    ),
    (
        "too_small",
        r"not enough (?:space|room|capacity)|insufficient (?:space|capacity)|\btoo (?:big|large|small)\b|exceeds? (?:the )?(?:\w+ )?capacity|\bblocks are free\b",
        "The image does not fit on this disc. A DVD image over 4.7 GB needs a dual-layer blank (DVD+R DL); a Blu-ray image over 25 GB needs a BD-R DL.",
    ),
    (
        "verify",
        r"\bverif(?:y|ying|ication|ied)\b",
        "The disc was written but did not read back correctly. Throw it away and try another blank disc, if you can of another brand, and at a lower speed.",
    ),
    (
        "busy",
        r"\bbusy\b|\bin use\b",
        "The writer is busy. Close any other program that uses it (a disc burning app, the Finder burning a folder) and try again.",
    ),
];

/// failure_hint(text, log): (problem, hint)
pub fn failure_hint(text: &str, log: &Json) -> Result<(String, String)> {
    let low = text.to_lowercase();
    for (problem, pattern, hint) in PROBLEMS {
        if Regex::new(pattern)?.search(&low) {
            return Ok((problem.into(), hint.into()));
        }
    }
    let at = if log.truthy() { format!("; the full log is at {}", log.to_str()) } else { "; the writer's output is above".into() };
    Ok(("other".into(), format!("Try another blank disc, at a lower speed{at}.")))
}

// -- progress -------------------------------------------------------------------------

fn digit(c: char) -> Option<char> {
    unicode::decimal(c).map(|d| (b'0' + d as u8) as char)
}

/// The run of digits at `i` (\d+, or \d{1,max}: None when longer): its end.
fn digits(s: &[char], i: usize) -> usize {
    let mut j = i;
    while j < s.len() && digit(s[j]).is_some() {
        j += 1;
    }
    j
}

/// (?:\.\d+)? at `i`: its end
fn fraction(s: &[char], i: usize) -> usize {
    if i < s.len() && s[i] == '.' {
        let j = digits(s, i + 1);
        if j > i + 1 {
            return j;
        }
    }
    i
}

fn spaces(s: &[char], i: usize) -> usize {
    let mut j = i;
    while j < s.len() && unicode::space(s[j]) {
        j += 1;
    }
    j
}

/// A number's text in ASCII (float() reads any decimal digits)
fn ascii(s: &[char]) -> String {
    s.iter().map(|c| digit(*c).unwrap_or(*c)).collect()
}

/// \d{1,3}(?:\.\d+)? at `i` followed by `then`: the end of the number
fn up_to_3(s: &[char], i: usize, then: &dyn Fn(usize) -> bool) -> Option<usize> {
    let run = digits(s, i);
    for n in (1..=3.min(run - i)).rev() {
        let at = i + n;
        let f = fraction(s, at);
        if f > at && then(f) {
            return Some(f);
        }
        if then(at) {
            return Some(at);
        }
    }
    None
}

/// BURN_PROGRESS.search(text): the number's text
fn burn_progress(s: &[char]) -> Option<String> {
    let pct: Vec<char> = "PERCENT:".chars().collect();
    for i in 0..=s.len() {
        if s[i..].starts_with(&pct) {
            let mut j = spaces(s, i + pct.len());
            let start = j;
            if j < s.len() && s[j] == '-' {
                j += 1;
            }
            let d = digits(s, j);
            if d > j {
                return Some(ascii(&s[start..fraction(s, d)]));
            }
        }
        if i > 0 && (digit(s[i - 1]).is_some() || s[i - 1] == '.') {
            continue;
        }
        if let Some(end) = up_to_3(s, i, &|k| {
            let k = spaces(s, k);
            k < s.len() && s[k] == '%'
        }) {
            return Some(ascii(&s[i..end]));
        }
    }
    None
}

/// progress_of(text)
pub fn progress_of(text: &str) -> Result<Option<f64>> {
    let s: Vec<char> = text.chars().collect();
    let Some(num) = burn_progress(&s) else { return Ok(None) };
    let value = py::float_of(&num)?;
    if !(0.0..=100.0).contains(&value) {
        return Ok(None);
    }
    Ok(Some(value / 100.0))
}

/// BURN_DETAIL.search(text): (written, total, speed)
fn burn_detail(s: &[char]) -> Option<(String, String, Option<String>)> {
    for i in 0..s.len() {
        if i > 0 && digit(s[i - 1]).is_some() {
            continue;
        }
        let a = digits(s, i);
        if a == i || a >= s.len() || s[a] != '/' {
            continue;
        }
        let b = digits(s, a + 1);
        if b == a + 1 {
            continue;
        }
        let mut k = spaces(s, b);
        if k >= s.len() || s[k] != '(' {
            continue;
        }
        k = spaces(s, k + 1);
        let Some(end) = up_to_3(s, k, &|j| j + 1 < s.len() && s[j] == '%' && s[j + 1] == ')') else {
            continue;
        };
        let mut speed = None;
        let mut j = spaces(s, end + 2);
        if j < s.len() && s[j] == '@' {
            j = spaces(s, j + 1);
            let d = digits(s, j);
            if d > j {
                let f = fraction(s, d);
                if f < s.len() && s[f] == 'x' {
                    speed = Some(ascii(&s[j..f]));
                }
            }
        }
        return Some((ascii(&s[i..a]), ascii(&s[a + 1..b]), speed));
    }
    None
}

/// BURN_BUFFER.findall(text)
fn burn_buffer(s: &[char]) -> Vec<(String, String)> {
    let mut out = vec![];
    let mut i = 0;
    while i <= s.len() {
        let edge = i == 0 || !unicode::word(s[i - 1]);
        let name: String = s[i..(i + 3).min(s.len())].iter().collect();
        if edge && (name == "RBU" || name == "UBU") {
            let k = spaces(s, i + 3);
            if k > i + 3 {
                if let Some(end) = up_to_3(s, k, &|j| j < s.len() && s[j] == '%') {
                    out.push((name, ascii(&s[k..end])));
                    i = end + 1;
                    continue;
                }
            }
        }
        i += 1;
    }
    out
}

/// A run of digits as an int (Python's are unbounded)
fn big_int(text: &str) -> Result<i64> {
    match py::int_of(text)? {
        Json::Int(i) => Ok(i),
        _ => raise("NotPorted", format!("a number too large: {text}")),
    }
}

/// detail_of(text)
pub fn detail_of(text: &str) -> Result<Vec<(String, Json)>> {
    let s: Vec<char> = text.chars().collect();
    let mut out: Vec<(String, Json)> = vec![];
    if let Some((w, t, speed)) = burn_detail(&s) {
        let (written, total) = (big_int(&w)?, big_int(&t)?);
        if 0 < total && written <= total {
            json::set(&mut out, "written", Json::Int(written));
            json::set(&mut out, "total", Json::Int(total));
        }
        if let Some(sp) = speed {
            json::set(&mut out, "speed", Json::Float(py::float_of(&sp)?));
        }
    }
    for (name, value) in burn_buffer(&s) {
        let v = py::float_of(&value)?;
        if v <= 100.0 {
            json::set(&mut out, if name == "RBU" { "ring_buffer" } else { "unit_buffer" }, Json::Float(v));
        }
    }
    Ok(out)
}

/// find_layer_break(iso, rep)
pub fn find_layer_break(iso: &str, rep: Option<&dyn Rep>) -> Result<Option<i64>> {
    let (chapters, total) = match layerbreak::iso_chapters(iso) {
        Ok(x) => x,
        Err(e)
            if crate::errors::exit_code(&e.kind).is_some()
                || is_os_error(&e.kind)
                || matches!(e.kind.as_str(), "IndexError" | "KeyError" | "ValueError" | "UnicodeDecodeError") =>
        {
            return Ok(None)
        }
        Err(e) => return Err(e),
    };
    if !layerbreak::needed(total) {
        return Ok(None);
    }
    let list: Vec<Vec<Json>> = chapters.iter().map(|c| c.iter().map(|x| Json::Int(*x)).collect()).collect();
    match layerbreak::pick(&list, total, None, false) {
        Ok((_, sector, _)) => Ok(Some(sector)),
        Err(e) if crate::errors::exit_code(&e.kind).is_some() => {
            if let Some(rep) = rep {
                rep.warn(&format!("{}; the writer will put the layer break in the middle", parts(&e).0));
            }
            Ok(None)
        }
        Err(e) => Err(e),
    }
}

/// verifies(cmd)
pub fn verifies(cmd: &[String]) -> bool {
    cmd.len() > 1
        && pypath::basename(&cmd[0]) == "hdiutil"
        && cmd[1] == "burn"
        && !cmd.iter().any(|c| c == "-noverifyburn")
        && !cmd.iter().any(|c| c == "-testburn")
}

/// What a Mac's writer is at: the writing or, after it, the reading back of the whole disc (§534)
#[derive(Default)]
struct At {
    top: f64,
    wrote: bool,
    back: bool,
}

impl At {
    /// Whether the reading back begins with this line: it says so after the writing, or the count starts anew at its end
    fn turns(&mut self, text: &str, f: Option<f64>) -> bool {
        let low = text.to_lowercase();
        let end = self.top >= 0.9;
        let begins = end && f.is_some_and(|f| f < 0.5) || low.contains("verif") && (end || self.wrote);
        self.wrote |= ["writing", "closing", "finishing"].iter().any(|w| low.contains(w));
        self.top = self.top.max(f.unwrap_or(0.0));
        let turns = begins && !self.back;
        self.back |= turns;
        turns
    }
}

// -- the burn -------------------------------------------------------------------------

/// burn's keyword arguments.
#[derive(Clone, Debug)]
pub struct BurnOpts {
    pub device: Option<String>,
    pub log: Option<String>,
    /// a sector, "auto" or None
    pub layer_break: Json,
    pub speed: Json,
    pub test: bool,
    pub wait_blank: Json,
    pub item: Option<String>,
}

impl Default for BurnOpts {
    fn default() -> Self {
        BurnOpts { device: None, log: None, layer_break: Json::str("auto"), speed: Json::Null, test: false, wait_blank: Json::Null, item: None }
    }
}

/// A timer that says the step again when its time is up (threading.Timer).
struct Timer<'a> {
    stop: &'a (Mutex<bool>, Condvar),
    fired: &'a AtomicBool,
    real: bool,
}

impl Timer<'_> {
    fn is_alive(&self) -> bool {
        !self.real || !self.fired.load(Ordering::SeqCst)
    }
}

/// burn(iso, rep, ...): the image written to a blank disc
pub fn burn(t: &mut Tools, sys: &dyn BurnSys, iso: &str, rep: &dyn Rep, o: &BurnOpts) -> Result<Json> {
    let speed = check_speed(&o.speed)?;
    let iso = pypath::abspath(iso);
    if !pyos::isfile(&iso) {
        return oncemore(
            "OncemoreError",
            format!("no disc image at {iso}"),
            vec![("code", Json::str("file_not_found")), ("params", obj(vec![("file", Json::str(&iso))]))],
        );
    }
    check_whole(&iso)?;
    check_size(&iso, image_kind(&iso)?, Some(rep))?;
    let sectors = pyos::getsize(&iso)? as f64 / layerbreak::SECTOR as f64;
    if let Json::Int(_) | Json::Big(_) = o.layer_break {
        if o.layer_break.to_str().parse::<f64>().is_ok_and(|n| n >= sectors) {
            return oncemore(
                "OncemoreError",
                format!("--layer-break {}: the image ends before it ({} sectors)", o.layer_break.to_str(), sectors as i64),
                vec![],
            );
        }
    }
    let mut layer_break = o.layer_break.clone();
    if layer_break == Json::str("auto") {
        layer_break = find_layer_break(&iso, Some(rep))?.map_or(Json::Null, Json::Int);
    }
    if layer_break.truthy() && t.is_macos() {
        rep.warn("hdiutil chooses the layer break of a dual-layer disc itself");
    }
    let speed_json = speed.as_ref().map_or(Json::Null, Speed::json);
    let writer = match o.device.as_deref() {
        Some(d) if !d.is_empty() && t.is_macos() => mac_device(Some(d), &drives(t, sys, "/sys/block")?),
        d => d.map(str::to_string),
    };
    let cmd = command(t, sys, &iso, writer.as_deref(), &layer_break, &speed_json, o.test)?;
    let item = o.item.as_deref().filter(|i| !i.is_empty());
    let what = format!(
        "{}{}",
        if o.test { "Test write (the laser off)" } else { "Burning the disc" },
        item.map_or(String::new(), |i| format!(" ({i})"))
    );
    let deadline = if o.wait_blank.truthy() { Some(sys.monotonic() + o.wait_blank.f()) } else { None };
    rep.step("burn", &what, o.item.as_deref());
    let mut waiting = false;
    loop {
        let stop = (Mutex::new(false), Condvar::new());
        let fired = AtomicBool::new(false);
        let done: Result<bool> = std::thread::scope(|sc| {
            let timer = if waiting {
                let real = sys.timers();
                if real {
                    let (stop, fired, what) = (&stop, &fired, &what);
                    let item = o.item.as_deref();
                    sc.spawn(move || {
                        let guard = stop.0.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                        let (guard, _) = stop
                            .1
                            .wait_timeout_while(guard, std::time::Duration::from_secs_f64(BURNING_AFTER), |s| !*s)
                            .unwrap();
                        if !*guard {
                            drop(guard);
                            rep.step("burn", what, item);
                        }
                        fired.store(true, Ordering::SeqCst);
                    });
                }
                Some(Timer { stop: &stop, fired: &fired, real })
            } else {
                None
            };
            let r = (|| -> Result<bool> {
                match run_(t, sys, &cmd, &iso, o.device.as_deref(), rep, o.log.as_deref(), o.item.as_deref()) {
                    Ok(()) => Ok(true),
                    Err(e) if e.kind == "ToolFailedError" => {
                        let (_, extra) = parts(&e);
                        let problem = extra.get("details").and_then(|d| d.get("problem")).cloned();
                        let over = deadline.is_none() || problem != Some(Json::str("no_blank")) || sys.monotonic() > deadline.unwrap();
                        if over {
                            return Err(e);
                        }
                        if timer.as_ref().is_none_or(|t| !t.is_alive()) {
                            waiting = true;
                            rep.step(
                                "wait_disc",
                                &format!("Waiting for a blank disc in the writer{}", item.map_or(String::new(), |i| format!(" ({i})"))),
                                o.item.as_deref(),
                            );
                        }
                        sys.pause(WAIT_BLANK_EVERY)?;
                        Ok(false)
                    }
                    Err(e) => Err(e),
                }
            })();
            if let Some(tm) = &timer {
                *tm.stop.0.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = true;
                tm.stop.1.notify_all();
            }
            r
        });
        if done? {
            break;
        }
    }
    let mut out = vec![
        ("burned", Json::Str(iso)),
        ("device", opt(o.device.as_deref())),
        ("burn_layer_break", layer_break),
    ];
    if let Some(s) = &speed {
        out.push(("speed", s.json()));
    }
    if o.test {
        out.push(("test", Json::Bool(true)));
    } else if verifies(&cmd) {
        out.push(("verified", Json::Bool(true)));
    }
    Ok(obj(out))
}

#[allow(clippy::too_many_arguments)]
fn run_(t: &mut Tools, sys: &dyn BurnSys, cmd: &[String], iso: &str, device: Option<&str>, rep: &dyn Rep, log: Option<&str>, item: Option<&str>) -> Result<()> {
    let start = sys.monotonic();
    let size = pyos::getsize(iso).unwrap_or(0);
    let mut bad: Result<()> = Ok(());
    let mut at = At::default();
    let reads_back = verifies(cmd) && !crate::contract::as_1_6();
    let mut output = |text: &str| {
        if bad.is_err() {
            return;
        }
        let r = (|| -> Result<()> {
            let f = progress_of(text)?;
            if reads_back && at.turns(text, f) {
                let what = format!("Reading the disc back{}", item.map_or(String::new(), |i| format!(" ({i})")));
                rep.step("burn_check", &what, item);
            }
            let Some(f) = f else { return Ok(()) };
            if at.back {
                rep.progress("burn_check", f, item, None);
                return Ok(());
            }
            let mut detail = detail_of(text)?;
            let took = sys.monotonic() - start;
            let done = match detail.iter().find(|(k, _)| k == "written") {
                Some((_, w)) => w.f(),
                None => f * size as f64,
            };
            if took >= 1.0 && done > 0.0 {
                let rate = match py::float_to_int(done / took)? {
                    Json::Int(i) => i,
                    _ => return raise("NotPorted", "a rate too large"),
                };
                json::set(&mut detail, "rate", Json::Int(rate));
            }
            rep.progress("burn", f, item, if detail.is_empty() { None } else { Some(Json::Obj(detail)) });
            Ok(())
        })();
        if r.is_err() {
            bad = r;
        }
    };
    let mut go = |output: &mut dyn FnMut(&str)| -> Result<()> {
        let opts = RunOpts { log: log.map(str::to_string), what: Some("burning the disc".into()), on_output: Some(output), ..Default::default() };
        tools::run(t, cmd, opts).map(|_| ())
    };
    let r = match tools::current_token() {
        Some(tok) => tok.unpausable(|| go(&mut output)).and_then(|x| x),
        None => go(&mut output),
    };
    bad?;
    match r {
        Ok(()) => Ok(()),
        Err(e) if e.kind == "Cancelled" => oncemore(
            "Cancelled",
            "Burning was stopped before the end: the disc may be unusable",
            vec![
                (
                    "hint",
                    Json::str("Try the disc in a player or a computer; if it does not play, throw it away and burn the image again on a new blank disc."),
                ),
                ("details", obj(vec![("problem", Json::str("burn_stopped")), ("image", Json::str(iso))])),
            ],
        ),
        Err(e) if e.kind == "ToolFailedError" => {
            let (message, extra) = parts(&e);
            let details = extra.get("details").cloned().unwrap_or(Json::Obj(vec![]));
            let mut text = details.get("output").filter(|o| o.truthy()).map_or(String::new(), |o| o.to_str());
            let log = details.get("log").cloned().unwrap_or(Json::Null);
            if log.truthy() {
                if let Ok(t) = tools::read_text(&log.to_str()) {
                    text = t;
                    let dir = pypath::dirname(iso);
                    for arg in [Some(iso), Some(dir.as_str()), device] {
                        if let Some(a) = arg.filter(|a| !a.is_empty()) {
                            text = text.replace(a, " ");
                        }
                    }
                }
            }
            let (problem, hint) = failure_hint(&text, &log)?;
            let code = extra.get("code").cloned().unwrap_or(Json::Null);
            let message = if matches!(code, Json::Null) || code == Json::str("tool_failed") { message } else { "burning the disc failed".into() };
            let mut d = match details {
                Json::Obj(items) => items,
                _ => vec![],
            };
            json::set(&mut d, "problem", Json::str(&problem));
            json::set(&mut d, "image", Json::str(iso));
            oncemore(
                "ToolFailedError",
                message,
                vec![
                    ("hint", Json::Str(hint)),
                    ("details", Json::Obj(d)),
                    ("code", Json::str("burn_failed")),
                    ("params", obj(vec![("problem", Json::Str(problem))])),
                ],
            )
        }
        Err(e) => Err(e),
    }
}

/// burn-<n>.log beside `log`
pub fn writer_log(log: Option<&str>, i: usize) -> Option<String> {
    log.filter(|l| !l.is_empty()).map(|l| format!("{}-{}.log", pypath::splitext(l).0, i + 1))
}

/// burn_many(iso, rep, devices, log, ...): `each` burns the image on every
/// writer, (i, device, its log), and gives what each did, in order (the
/// app runs them in threads at once: `in_threads`).
pub fn burn_many(
    iso: &str,
    devices: &[String],
    log: Option<&str>,
    test: bool,
    each: impl FnOnce(&[(usize, String, Option<String>)]) -> Vec<Result<Json>>,
) -> Result<Json> {
    let mut seen = std::collections::HashSet::new();
    if !devices.iter().all(|d| seen.insert(d.clone())) {
        return oncemore("OncemoreError", "each writer can be named only once", vec![]);
    }
    let jobs: Vec<(usize, String, Option<String>)> =
        devices.iter().enumerate().map(|(i, d)| (i, d.clone(), writer_log(log, i))).collect();
    let results: Vec<Result<Json>> = each(&jobs)
        .into_iter()
        .map(|r| match r {
            Err(e) if crate::errors::exit_code(&e.kind).is_none() => {
                let msg = e.message.split('\0').next().unwrap_or("").to_string();
                oncemore("OncemoreError", format!("internal error: {msg}"), vec![])
            }
            r => r,
        })
        .collect();
    let mut failed = vec![];
    let mut writers = vec![];
    for (d, r) in devices.iter().zip(&results) {
        match r {
            Ok(Json::Obj(items)) => {
                let mut v = items.clone();
                json::set(&mut v, "ok", Json::Bool(true));
                writers.push(Json::Obj(v));
            }
            Ok(other) => writers.push(other.clone()),
            Err(e) => {
                failed.push((d.clone(), e.clone()));
                let (message, extra) = parts(e);
                let mut v = vec![
                    ("device".to_string(), Json::str(d)),
                    ("ok".to_string(), Json::Bool(false)),
                    ("message".to_string(), Json::Str(message)),
                    ("hint".to_string(), extra.get("hint").cloned().unwrap_or(Json::Null)),
                ];
                if let Some(p) = extra.get("details").and_then(|x| x.get("problem")) {
                    v.push(("problem".to_string(), p.clone()));
                }
                writers.push(Json::Obj(v));
            }
        }
    }
    if !failed.is_empty() {
        if failed.iter().all(|(_, e)| e.kind == "Cancelled") {
            return Err(failed[0].1.clone());
        }
        let said: Vec<String> = failed.iter().map(|(d, e)| format!("{d}: {}", parts(e).0)).collect();
        let hint = parts(&failed[0].1).1.get("hint").cloned().unwrap_or(Json::Null);
        return oncemore(
            "OncemoreError",
            format!("burning failed on {} of {} writers: {}", failed.len(), devices.len(), said.join("; ")),
            vec![("hint", hint), ("details", obj(vec![("writers", Json::Arr(writers))]))],
        );
    }
    let verified = writers.iter().all(|w| w.get("verified").is_some_and(|v| v.truthy()));
    let mut out = vec![("burned", Json::Str(pypath::abspath(iso))), ("writers", Json::Arr(writers))];
    if test {
        out.push(("test", Json::Bool(true)));
    }
    if verified {
        out.push(("verified", Json::Bool(true)));
    }
    Ok(obj(out))
}

/// Each writer's burn in a thread of its own, the job's token carried to
/// it (burn_many's threads).
pub fn in_threads(
    jobs: &[(usize, String, Option<String>)],
    one: &(dyn Fn(usize, &str, Option<String>) -> Result<Json> + Sync),
) -> Vec<Result<Json>> {
    std::thread::scope(|sc| {
        let handles: Vec<_> = jobs
            .iter()
            .map(|(i, d, lg)| {
                let lg = lg.clone();
                let f = tools::carry(move || one(*i, d, lg));
                sc.spawn(f)
            })
            .collect();
        handles
            .into_iter()
            .map(|h| h.join().unwrap_or_else(|_| raise("RuntimeError", "a writer's thread failed")))
            .collect()
    })
}

#[cfg(test)]
mod four_k {
    use std::io::{Seek, SeekFrom, Write};

    #[test]
    fn a_4k_image_has_a_third_size() {
        let path = std::env::temp_dir().join(format!("oncemore-4k-{}.iso", std::process::id()));
        let iso = path.to_str().unwrap();
        let size = |n: u64, sign: &[u8]| {
            let mut f = std::fs::File::create(&path).unwrap();
            f.seek(SeekFrom::Start(300 * 2048)).unwrap();
            f.write_all(sign).unwrap();
            f.set_len(n).unwrap();
        };
        size(60_000_000_000, b"INDX0300");
        if crate::contract::as_1_6() {
            // (as 1.6, which knows no 4K: the second size is the last)
            assert!(super::check_size(iso, Some("bluray"), None).unwrap_err().message.contains("BD50"));
        } else {
            assert_eq!(super::check_size(iso, Some("bluray"), None).unwrap(), 60_000_000_000);
            size(101_000_000_000, b"INDX0300");
            assert!(super::check_size(iso, Some("bluray"), None).unwrap_err().message.contains("BD100"));
        }
        size(60_000_000_000, b"INDX0200");
        assert!(super::check_size(iso, Some("bluray"), None).unwrap_err().message.contains("BD50"));
        std::fs::remove_file(&path).unwrap();
    }
}

#[cfg(test)]
mod at_tests {
    use super::At;

    fn run(lines: &[(&str, Option<f64>)]) -> Vec<bool> {
        let mut at = At::default();
        lines.iter().map(|(t, f)| at.turns(t, *f)).collect()
    }

    #[test]
    fn the_reading_back_begins_once() {
        // (by its words, by the count alone where a Mac says them in its own language, and never before the writing)
        assert_eq!(run(&[("Verifying image", None), ("Writing track", None), ("Closing session", None), ("Verifying burn", None), ("Verifying", None)]),
                   [false, false, false, true, false]);
        assert_eq!(run(&[("PERCENT:-1", None), ("PERCENT:40", Some(0.4)), ("PERCENT:100", Some(1.0)), ("PERCENT:-1", None), ("PERCENT:1", Some(0.01)), ("PERCENT:9", Some(0.09))]),
                   [false, false, false, false, true, false]);
        assert_eq!(run(&[("PERCENT:30", Some(0.3)), ("PERCENT:10", Some(0.1))]), [false, false]);
    }
}
