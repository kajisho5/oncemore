//! What a program answered, and what a font holds, kept while the files it was asked about stay as they are
//! (DECISIONS §505).
//!
//! `asked` stands before every start of a program (tools::ProcessHost). Three kinds of question are kept, all of
//! them those whose answer hangs on nothing but the words of the command and the files it names:
//!
//!  * what ffprobe says of a file, and what an ffmpeg or ffprobe can do (`-filters`, `-version`, `-encoders`);
//!  * a measurement (`-f null -`): the loudness, the silences and the scenes of a file;
//!  * one picture (`-frames:v 1`), to the output or to a .png or .jpg: labels, thumbnails, menus, the preview.
//!
//! A file is known by its device, number, size and times (`signature`), one in the work folder a picture is drawn in by
//! its content; the work folder's own name, another each time, is left out. A question that cannot be known like that is
//! not kept. Two who ask the same at once wait for one answer. The oldest answers go first past `LIMIT`.

use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Condvar, Mutex, MutexGuard, PoisonError};

use crate::tools::{Io, Ran, Spawn};

/// The bytes of the answers kept (packed)
pub const LIMIT: usize = 32 << 20;
/// An answer larger than this (packed) is not kept
const LARGEST: usize = 4 << 20;
/// A work file larger than this is not read for its content
const WORK_FILE: u64 = 16 << 20;
/// The bytes of the fonts kept open
const FONTS: usize = 24 << 20;

fn lock<T>(m: &Mutex<T>) -> MutexGuard<'_, T> {
    m.lock().unwrap_or_else(PoisonError::into_inner)
}

/// Things kept by a key, the one used longest ago dropped first past `limit` bytes.
pub struct Shelf<T> {
    items: HashMap<String, (T, usize, u64)>,
    bytes: usize,
    clock: u64,
    limit: usize,
}

impl<T: Clone> Shelf<T> {
    pub fn new(limit: usize) -> Shelf<T> {
        Shelf { items: HashMap::new(), bytes: 0, clock: 0, limit }
    }

    pub fn get(&mut self, key: &str) -> Option<T> {
        self.clock += 1;
        let now = self.clock;
        self.items.get_mut(key).map(|x| {
            x.2 = now;
            x.0.clone()
        })
    }

    pub fn put(&mut self, key: &str, value: T, bytes: usize) {
        let bytes = bytes + key.len();
        if let Some(old) = self.items.remove(key) {
            self.bytes -= old.1;
        }
        while self.bytes + bytes > self.limit && !self.items.is_empty() {
            let oldest = self.items.iter().min_by_key(|(_, x)| x.2).map(|(k, _)| k.clone()).unwrap_or_default();
            self.bytes -= self.items.remove(&oldest).map_or(0, |x| x.1);
        }
        self.clock += 1;
        self.bytes += bytes;
        self.items.insert(key.to_string(), (value, bytes, self.clock));
    }
}

/// What tells a file from itself after a change. None: not a file, or written in the last two seconds, when it may
/// change again with nothing of this changing (a disk that keeps times to two seconds).
pub fn signature(path: &str) -> Option<String> {
    use std::os::unix::fs::MetadataExt;
    let m = std::fs::metadata(path).ok().filter(|m| m.is_file())?;
    let age = std::time::SystemTime::now().duration_since(m.modified().ok()?).ok()?;
    if age.as_secs() < 2 {
        return None;
    }
    Some(format!("{}:{}:{}:{}.{}:{}.{}", m.dev(), m.ino(), m.len(), m.mtime(), m.mtime_nsec(), m.ctime(), m.ctime_nsec()))
}

/// A program's answer
#[derive(Clone)]
struct Answer {
    out: Arc<Vec<u8>>,
    err: Arc<Vec<u8>>,
    /// the picture written to its file
    file: Option<Arc<Vec<u8>>>,
}

/// Runs of one byte (the black around the letters) made short: pairs of (how many, which), when that is smaller.
pub fn pack(d: &[u8]) -> Vec<u8> {
    let mut v = vec![1u8];
    let mut i = 0;
    while i < d.len() && v.len() < d.len() {
        let n = d[i..].iter().take(255).take_while(|b| **b == d[i]).count();
        v.extend([n as u8, d[i]]);
        i += n;
    }
    if v.len() < d.len() {
        v.shrink_to_fit();
        return v;
    }
    let mut v = Vec::with_capacity(d.len() + 1);
    v.push(0);
    v.extend_from_slice(d);
    v
}

fn unpack(v: &[u8]) -> Vec<u8> {
    match v.split_first() {
        Some((1, d)) => d.chunks_exact(2).flat_map(|c| std::iter::repeat_n(c[1], c[0] as usize)).collect(),
        Some((_, d)) => d.to_vec(),
        None => vec![],
    }
}

struct Answers {
    shelf: Shelf<Answer>,
    /// the questions being asked of a program now
    asking: HashSet<String>,
}

fn answers() -> &'static (Mutex<Answers>, Condvar) {
    static A: std::sync::OnceLock<(Mutex<Answers>, Condvar)> = std::sync::OnceLock::new();
    A.get_or_init(|| (Mutex::new(Answers { shelf: Shelf::new(LIMIT), asking: HashSet::new() }), Condvar::new()))
}

/// A question to a program whose answer is kept when it comes (`answered`); the others who ask it wait until this is
/// answered or dropped.
pub struct Asking {
    key: String,
    /// the picture file the program writes
    file: Option<String>,
}

pub enum Asked {
    /// answered before
    Kept(Ran),
    /// the program is started, and `Asking` told what it answered; None: a question that is not kept
    Start(Option<Asking>),
}

/// The folder of oncemore's own (a temporary one) that `path` is in: the path as far as its name.
fn work_folder(path: &str) -> Option<&str> {
    let at = path.rfind("/oncemore-")?;
    let end = path[at + 1..].find('/').map_or(path.len(), |i| at + 1 + i);
    let name = &path[at + 1..end];
    // (mkdtemp's: a word and eight characters)
    (name.rsplit('-').next().is_some_and(|x| x.len() == 8) && std::path::Path::new(&path[..end]).is_dir()).then_some(&path[..end])
}

/// Files that name others, which the command does not
const LISTS: [&str; 11] = [".idx", ".sub", ".ifo", ".m3u8", ".m3u", ".txt", ".ffconcat", ".cue", ".mpls", ".mpd", ".mxl"];

fn after<'a>(cmd: &'a [String], word: &str) -> Option<&'a str> {
    cmd.iter().position(|w| w == word).and_then(|i| cmd.get(i + 1)).map(String::as_str)
}

/// (what the question is known by, the picture file it writes); None: not a question that is kept
fn question(s: &Spawn) -> Option<(String, Option<String>)> {
    let program = crate::pypath::basename(&s.cmd[0]);
    let words = &s.cmd[1..];
    let last = words.last()?;
    let probe = program == "ffprobe";
    if !probe && program != "ffmpeg" || !matches!(s.stdin, Io::Inherit | Io::DevNull) || !s.env.is_empty() {
        return None;
    }
    let able = words.len() <= 2 && ["-filters", "-encoders", "-version"].contains(&last.as_str());
    let measured = !probe && last == "-" && words.len() > 2 && words[words.len() - 3..words.len() - 1] == ["-f", "null"];
    let picture = !probe
        && !s.passing
        && after(words, "-frames:v") == Some("1")
        && words.iter().filter(|w| *w == "-frames:v").count() == 1;
    let drawn = picture && last == "pipe:1";
    let written = picture && [".png", ".jpg"].iter().any(|e| last.ends_with(e));
    // (a measurement's own output is empty: it may as well go nowhere)
    let heard = matches!(s.stdout, Io::Pipe) || measured && matches!(s.stdout, Io::DevNull);
    if !(able || probe || measured || drawn || written) || !written && !heard {
        return None;
    }
    // (its words to a file, a log, are not asked for again; nor are those of a measurement kept without them)
    if (probe || measured) && !matches!(s.stderr, Io::Pipe | Io::Stdout) {
        return None;
    }
    // (a pass or a filter that leaves a file of its own is not a question alone)
    if words.iter().any(|w| w == "-pass" || w == "-report" || measured && (w.contains("file=") || w.contains("filename="))) {
        return None;
    }
    let mut key = format!("{}\0{:?}\0{:?}", signature(&s.cmd[0])?, matches!(s.stdout, Io::Pipe), matches!(s.stderr, Io::Stdout));
    let full = |w: &str| match &s.cwd {
        Some(d) if !w.starts_with('/') => format!("{d}/{w}"),
        _ => w.to_string(),
    };
    let output = written.then(|| full(last));
    // (a menu is drawn in a work folder: the temporary one of a check, or the build's)
    let work = s.cwd.as_deref().filter(|_| picture).or_else(|| output.as_deref().and_then(work_folder)).map(str::to_string);
    let content = |p: &str| -> Option<String> {
        // (a work file by its content, but a link in it, a font's, by what it leads to)
        let m = std::fs::symlink_metadata(p).ok()?;
        let ours = work.as_ref().is_some_and(|w| p.starts_with(&format!("{w}/")));
        if m.file_type().is_symlink() || !ours {
            return Some(format!("{}\0{}", std::fs::canonicalize(p).ok()?.display(), signature(p)?));
        }
        if !m.is_file() || m.len() > WORK_FILE {
            return None;
        }
        crate::sha256::file_hex(p).ok()
    };
    let mut files = 0;
    for (i, w) in words.iter().enumerate() {
        let input = if probe { i + 1 == words.len() && !able } else { i > 0 && words[i - 1] == "-i" };
        if output.is_some() && i + 1 == words.len() {
            key += if last.ends_with(".png") { "\0out.png" } else { "\0out.jpg" };
        } else if input && !(i > 2 && words[i - 3] == "-f" && words[i - 2] == "lavfi") {
            let p = full(w);
            let e = crate::pypath::splitext(&p).1.to_lowercase();
            if LISTS.contains(&e.as_str()) || w.contains('%') {
                return None;
            }
            // (its name as it was given: the answer has it)
            let named = work.as_ref().filter(|_| picture).map_or(w.clone(), |d| w.replace(d.as_str(), "\u{1}"));
            key += &format!("\0{named}\0{}", content(&p)?);
            files += 1;
        } else {
            if w.contains("subtitles=") || w.contains("ass=") || w.contains("movie=") {
                return None;
            }
            let said = work.as_ref().map_or(w.clone(), |d| w.replace(d.as_str(), "\u{1}"));
            // (a filter that reads a file from elsewhere: what is in it is not known here)
            if said.contains("=/") || said.contains("='/") {
                return None;
            }
            key += "\0";
            key += &said;
        }
    }
    if files == 0 && (probe || measured) && !able {
        return None;
    }
    // (the texts, fonts and commands a filter reads from the folder it runs in)
    if let Some(d) = s.cwd.as_deref().filter(|_| picture) {
        let mut names: Vec<String> = std::fs::read_dir(d).ok()?.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
        names.retain(|n| words[..words.len() - 1].iter().any(|w| w.len() > n.len() && w.contains(n.as_str())));
        names.sort();
        for n in names {
            key += &format!("\0{n}\0{}", content(&format!("{d}/{n}"))?);
        }
    }
    let mut h = crate::sha256::Sha256::new();
    h.update(key.as_bytes());
    Some((h.hex(), output))
}

/// A program is about to be started: what it said to the same question before, or leave to start it.
pub fn asked(s: &Spawn) -> Asked {
    let Some((key, file)) = question(s) else { return Asked::Start(None) };
    let (all, over) = answers();
    let mut a = lock(all);
    loop {
        if let Some(x) = a.shelf.get(&key) {
            drop(a);
            if let (Some(f), Some(d)) = (&file, &x.file) {
                if std::fs::write(f, d.as_slice()).is_err() {
                    return Asked::Start(None); // (the program says what is wrong)
                }
            }
            return Asked::Kept(Ran { rc: Some(0), out: unpack(&x.out), err: unpack(&x.err), stalled: false });
        }
        if a.asking.insert(key.clone()) {
            return Asked::Start(Some(Asking { key, file }));
        }
        // (somebody asks this now; a job stopped meanwhile does not wait for it)
        if crate::tools::current_token().is_some_and(|t| t.cancelled()) {
            return Asked::Start(None);
        }
        a = over.wait_timeout(a, std::time::Duration::from_millis(200)).unwrap_or_else(PoisonError::into_inner).0;
    }
}

/// The output kept for a question, without asking it
pub fn known(s: &Spawn) -> Option<Vec<u8>> {
    let (key, _) = question(s)?;
    let x = lock(&answers().0).shelf.get(&key)?;
    Some(unpack(&x.out))
}

/// The output (packed) of a question answered otherwise: one picture of several drawn together
pub fn learned(s: &Spawn, out: Vec<u8>) {
    if let Some((key, None)) = question(s) {
        let x = Answer { out: Arc::new(out), err: Arc::default(), file: None };
        let n = x.out.len();
        lock(&answers().0).shelf.put(&key, x, n);
    }
}

impl Asking {
    /// What the program answered: kept when it went well
    pub fn answered(self, r: &Ran) {
        if r.rc != Some(0) || r.stalled {
            return;
        }
        let file = match &self.file {
            None => None,
            Some(f) => match std::fs::metadata(f) {
                Ok(m) if m.len() > 0 && m.len() <= LARGEST as u64 => std::fs::read(f).ok(),
                _ => return,
            },
        };
        let x = Answer { out: Arc::new(pack(&r.out)), err: Arc::new(pack(&r.err)), file: file.map(Arc::new) };
        let n = x.out.len() + x.err.len() + x.file.as_ref().map_or(0, |f| f.len());
        if n <= LARGEST {
            lock(&answers().0).shelf.put(&self.key, x, n);
        }
    }
}

impl Drop for Asking {
    fn drop(&mut self) {
        let (all, over) = answers();
        lock(all).asking.remove(&self.key);
        over.notify_all();
    }
}

// -- fonts ---------------------------------------------------------------------------------

/// The tables that hold the letters' shapes: most of a font, and nothing here reads them
const SHAPES: [&[u8; 4]; 9] = [b"glyf", b"CFF ", b"CFF2", b"SVG ", b"CBDT", b"EBDT", b"sbix", b"VORG", b"gvar"];

/// A font file's bytes where they are in the file, but for its letters' shapes, which are left 0 and never read.
fn read_font(path: &str) -> crate::errors::Result<Vec<u8>> {
    use std::os::unix::fs::FileExt;
    let f = crate::pypath::open_rb(path)?;
    let oops = |e: std::io::Error| crate::pypath::os_error(&e, "");
    let len = f.metadata().map_err(oops)?.len();
    let four = |at: u64| -> Option<u32> {
        let mut b = [0u8; 4];
        f.read_exact_at(&mut b, at).ok().map(|_| u32::from_be_bytes(b))
    };
    let mut faces = vec![0u64];
    if four(0) == Some(u32::from_be_bytes(*b"ttcf")) {
        faces = (0..four(8).unwrap_or(0).min(256) as u64).filter_map(|i| four(12 + 4 * i)).map(u64::from).collect();
    }
    // (left out: the shapes of every face, unless another table lies over them)
    let (mut out, mut others): (Vec<(u64, u64)>, Vec<(u64, u64)>) = (vec![], vec![]);
    for at in faces {
        for i in 0..(four(at + 4).unwrap_or(0) >> 16) as u64 {
            let e = at + 12 + 16 * i;
            let (Some(tag), Some(from), Some(n)) = (four(e), four(e + 8), four(e + 12)) else { break };
            let (from, to) = (u64::from(from).min(len), (u64::from(from) + u64::from(n)).min(len));
            if SHAPES.iter().any(|t| u32::from_be_bytes(**t) == tag) { &mut out } else { &mut others }.push((from, to));
        }
    }
    out.retain(|(a, b)| !others.iter().any(|(x, y)| x < b && a < y));
    out.sort();
    let mut data = vec![0u8; len as usize]; // (pages of zeros that take no memory until they are written)
    let mut at = 0u64;
    for (a, b) in out.into_iter().chain([(len, len)]) {
        if a > at {
            let got = f.read_exact_at(&mut data[at as usize..a as usize], at);
            if got.is_err() {
                // (cut short meanwhile: as it is now)
                return std::fs::read(path).map_err(oops);
            }
        }
        at = at.max(b);
    }
    Ok(data)
}

/// A font's bytes, kept while the file stays as it is.
pub fn font_bytes(path: &str) -> crate::errors::Result<Arc<Vec<u8>>> {
    static KEPT: Mutex<Option<Shelf<Arc<Vec<u8>>>>> = Mutex::new(None);
    let key = signature(path);
    let mut all = lock(&KEPT);
    let shelf = all.get_or_insert_with(|| Shelf::new(FONTS));
    if let Some(d) = key.as_deref().and_then(|k| shelf.get(k)) {
        return Ok(d);
    }
    let d = Arc::new(read_font(path)?);
    if let Some(k) = key {
        shelf.put(&k, d.clone(), d.len());
    }
    Ok(d)
}

/// Which characters a font can draw (fontcheck::coverage), kept while the file stays as it is.
pub fn coverage(path: &str) -> crate::errors::Result<Arc<crate::fontcheck::Coverage>> {
    static KEPT: Mutex<Option<Shelf<Arc<crate::fontcheck::Coverage>>>> = Mutex::new(None);
    let key = signature(path);
    if let Some(c) = key.as_deref().and_then(|k| lock(&KEPT).get_or_insert_with(|| Shelf::new(1 << 20)).get(k)) {
        return Ok(c);
    }
    let c = Arc::new(crate::fontcheck::coverage_of(&font_bytes(path)?)?);
    if let Some(k) = key {
        lock(&KEPT).get_or_insert_with(|| Shelf::new(1 << 20)).put(&k, c.clone(), 8 * c.ranges.len());
    }
    Ok(c)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_oldest_go_first() {
        let mut s: Shelf<u8> = Shelf::new(30);
        for (i, k) in ["a", "b", "c"].iter().enumerate() {
            s.put(k, i as u8, 8);
        }
        assert_eq!(s.get("a"), Some(0));
        s.put("d", 3, 8);
        assert_eq!((s.get("a"), s.get("b"), s.get("c"), s.get("d")), (Some(0), None, Some(2), Some(3)));
        s.put("large", 9, 100); // (alone, over the limit, as the frames are)
        assert_eq!((s.get("a"), s.get("large"), s.items.len()), (None, Some(9), 1));
    }

    #[test]
    fn packed_and_back() {
        for d in [vec![], vec![7u8; 1000], (0..=255u8).collect::<Vec<_>>(), [vec![0; 700], vec![1, 2, 3]].concat()] {
            assert_eq!(unpack(&pack(&d)), d);
            assert!(pack(&d).len() <= d.len() + 1);
        }
        assert!(pack(&vec![0u8; 720 * 576]).len() < 4000);
    }

    /// A title of gigabytes takes no memory of the engine's own while it is gone through
    #[cfg(target_os = "linux")]
    #[test]
    fn a_large_file_is_not_held() {
        let own = || -> u64 {
            let s = std::fs::read_to_string("/proc/self/status").unwrap();
            let l = s.lines().find(|l| l.starts_with("RssAnon:")).unwrap().to_string();
            l.split_whitespace().nth(1).unwrap().parse::<u64>().unwrap() >> 10
        };
        let path = std::env::temp_dir().join(format!("oncemore-large-{}", std::process::id()));
        std::fs::File::create(&path).unwrap().set_len(256 << 20).unwrap();
        let p = path.to_str().unwrap();
        let before = own();
        let mut m = crate::pulldown::read(p).unwrap();
        assert_eq!((m.len(), m.iter().step_by(4096).map(|b| u64::from(*b)).sum::<u64>()), (256 << 20, 0));
        m[5] = 7; // (changed in memory only)
        let d = crate::psd::bytes_of(p).unwrap();
        assert_eq!(d.base()[..8], [0; 8]);
        assert_eq!(d.base().iter().step_by(4096).map(|b| u64::from(*b)).sum::<u64>(), 0);
        assert!(own() < before + 100, "{} MB, then {}", before, own());
        std::fs::remove_file(&path).unwrap();
    }

    #[test]
    fn what_is_kept() {
        let to = |w: &str, out: Io| {
            let mut s = Spawn::new(w.split(' ').map(String::from).collect());
            (s.stdin, s.stdout) = (Io::DevNull, out);
            question(&s).is_some()
        };
        let of = |w: &str| to(w, Io::Pipe);
        let dir = std::env::temp_dir().join(format!("oncemore-kept-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let old = std::time::SystemTime::now() - std::time::Duration::from_secs(60);
        for n in ["ffmpeg", "ffprobe", "a.mp4", "new.mp4"] {
            std::fs::write(dir.join(n), n).unwrap();
            if n != "new.mp4" {
                std::fs::File::options().write(true).open(dir.join(n)).unwrap().set_modified(old).unwrap();
            }
        }
        let d = dir.to_str().unwrap();
        assert!(of(&format!("{d}/ffprobe -v error {d}/a.mp4")));
        assert!(!of(&format!("{d}/ffprobe -v error {d}/new.mp4")));
        assert!(!of(&format!("{d}/ffprobe -v error {d}/none.mp4")));
        assert!(of(&format!("{d}/ffmpeg -hide_banner -filters")));
        assert!(of(&format!("{d}/ffmpeg -i {d}/a.mp4 -af loudnorm -f null -")));
        // (a measurement is what it says; what it writes may go nowhere, a picture's or an answer's may not)
        assert!(to(&format!("{d}/ffmpeg -i {d}/a.mp4 -af ebur128 -f null -"), Io::DevNull));
        assert!(!to(&format!("{d}/ffprobe -v error {d}/a.mp4"), Io::DevNull));
        assert!(!to(&format!("{d}/ffmpeg -i {d}/a.mp4 -frames:v 1 -f image2 pipe:1"), Io::DevNull));
        assert!(!of(&format!("{d}/ffmpeg -i {d}/a.mp4 -vf lut3d=file=/x.cube -frames:v 1 {d}/x.png")));
        assert!(!of(&format!("{d}/ffmpeg -i {d}/a.mp4 -pass 1 -f null -")));
        assert!(!of(&format!("{d}/ffmpeg -i {d}/a.mp4 -vf metadata=print:file={d}/x -f null -")));
        assert!(!of(&format!("{d}/ffmpeg -f lavfi -i testsrc -f null -")));
        assert!(of(&format!("{d}/ffmpeg -i {d}/a.mp4 -frames:v 1 {d}/x.png")));
        assert!(!of(&format!("{d}/ffmpeg -i {d}/a.mp4 {d}/x.mpg")));
        assert!(!of("/bin/ls -l"));
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
