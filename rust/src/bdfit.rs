//! A long Blu-ray that uses the whole disc (DECISIONS §501): the arithmetic, and what the first pass leaves behind.
//!
//! A title of such a disc is encoded at the format's own peak rate, with x264's notes of what each picture took. When all
//! titles fit so, that is the disc. When not, each is encoded a second time by its notes, all to the same part of what
//! they took. The build's side is buildflow/fit.rs.

use crate::errors::Result;
use crate::json::{self, Json};
use crate::pypath::{self, join};
use crate::{bluray, pyos};

/// The parts of the first pass's size that a second pass is made for: 98 %, 98 % of that and so on. (A few steps and not
/// any number, so that a small change to one title does not send the others through again.)
const STEP: f64 = 0.98;
/// how many steps smaller than needed a file from an earlier build may be and still be taken: 4 % less of the disc
const NEAR: i64 = 2;
/// (a hundredth of the size: far below what a plan lets through)
const LAST: i64 = 228;
/// a picture that takes less than this is left as it is, and is not asked for less
pub const LEAST_BPS: i64 = 100_000;
/// A BDAV packet has 184 bytes of the stream in its 192
const PACKETS: f64 = 192.0 / 184.0;
/// What x264's notes take on the disk for each picture, at the most: two bytes a macroblock of 1920x1080, and a line
pub const NOTES: i64 = 2 * 120 * 68 + 200;

/// What the first pass of a title says about it
#[derive(Clone, Debug, PartialEq)]
pub struct First {
    /// the whole file
    pub bytes: i64,
    /// the picture's part of it
    pub picture: i64,
    pub frames: i64,
    pub seconds: f64,
}

impl First {
    /// the rest of the file: its sound, its subtitles
    fn others(&self) -> i64 {
        (self.bytes - self.picture).max(0)
    }

    /// whether a second pass can make it smaller
    pub fn scales(&self) -> bool {
        self.picture as f64 / PACKETS * 8.0 / self.seconds.max(0.001) > LEAST_BPS as f64
    }

    /// its size after a second pass at step `n`
    pub fn at(&self, n: i64) -> i64 {
        if self.scales() {
            self.others() + (self.picture as f64 * part(n)) as i64
        } else {
            self.bytes
        }
    }

    /// The rate the second pass at step `n` is told to keep on average
    pub fn rate(&self, n: i64) -> i64 {
        ((self.picture as f64 / PACKETS * 8.0 / self.seconds.max(0.001) * part(n)) as i64).max(LEAST_BPS)
    }
}

/// The part of the first pass's size at step `n`
pub fn part(n: i64) -> f64 {
    STEP.powi(n as i32)
}

/// The first step at which the titles take at most `room` together: 0 when they fit as they are. The same for all, so
/// that all lose alike.
pub fn step_for(titles: &[First], room: i64) -> i64 {
    (0..LAST).find(|n| titles.iter().map(|t| t.at(*n)).sum::<i64>() <= room).unwrap_or(LAST)
}

/// The step to take: `n`, or one a little smaller at which there are more files already. `there(i, n)`: title i's file is.
pub fn near(titles: &[First], n: i64, there: &dyn Fn(usize, i64) -> bool) -> i64 {
    let left = |n: i64| -> f64 { titles.iter().enumerate().filter(|(i, t)| t.scales() && !there(*i, n)).map(|(_, t)| t.seconds).sum() };
    let mut best = n;
    for k in n + 1..=(n + NEAR).min(LAST) {
        if left(k) < left(best) {
            best = k;
        }
    }
    best
}

// -- the files --------------------------------------------------------------------------

/// The names of what the first pass of the cache entry `key` leaves beside it: its sizes, x264's notes and their
/// companion. (x264's own names: `-passlogfile <key>`.)
pub fn notes(key: &str) -> [String; 3] {
    [format!("{key}.fit"), format!("{key}-0.log"), format!("{key}-0.log.mbtree")]
}

/// The name of the second pass's file at step `n`
pub fn second(key: &str, n: i64) -> String {
    format!("{key}-f{n}")
}

/// Which cache entry a file of the cache belongs to, when it is one of this module's: its second pass or its notes
pub fn entry_of(name: &str) -> Option<&str> {
    let (key, rest) = name.split_at_checked(32)?;
    let second = rest.strip_prefix("-f").and_then(|x| x.strip_suffix(".mpg"));
    let ours = matches!(rest, ".fit" | "-0.log" | "-0.log.mbtree")
        || second.is_some_and(|n| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()));
    ours.then_some(key)
}

/// The second passes there are of `key`
pub fn seconds_of(store: &str, key: &str) -> Vec<String> {
    let Ok(rd) = std::fs::read_dir(store) else { return vec![] };
    let mut out: Vec<String> = rd.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    out.retain(|n| n.ends_with(".mpg") && entry_of(n) == Some(key));
    out
}

/// What is known of the first pass of `key`; None when one of its files is gone (it has to be made again)
pub fn read(store: &str, key: &str) -> Option<First> {
    let [fit, log, tree] = notes(key);
    if !pyos::isfile(&join(store, &log)) || !pyos::isfile(&join(store, &tree)) {
        return None;
    }
    let v = json::parse(&std::fs::read_to_string(join(store, &fit)).ok()?).ok()?;
    let n = |k: &str| v.get(k).filter(|x| x.is_number()).map(Json::f);
    Some(First { bytes: n("bytes")? as i64, picture: n("picture")? as i64, frames: n("frames")? as i64, seconds: n("seconds")? })
}

/// Remove what is there of the first pass of `key`, and its second passes
pub fn forget(store: &str, key: &str, notes_too: bool) {
    let mut names = seconds_of(store, key);
    names.push(format!("{key}.mpg"));
    if notes_too {
        names.extend(notes(key));
    }
    for n in names {
        let _ = std::fs::remove_file(join(store, &n));
    }
}

/// The first pass's notes from the folder it was made in into the cache; what they say. `bytes`: the size of its file.
pub fn keep(work: &str, store: &str, key: &str, bytes: i64, seconds: f64) -> Result<First> {
    let [fit, log, tree] = notes(key);
    let (picture, frames) = read_log(&join(work, &log))?;
    let first = First { bytes, picture: ((picture as f64 * PACKETS) as i64).min(bytes), frames, seconds };
    pyos::makedirs(store, true)?;
    let _ = std::fs::remove_file(join(store, &fit));
    for name in [&tree, &log] {
        let (from, to) = (join(work, name), join(store, name));
        if std::fs::rename(&from, &to).is_err() {
            // (the cache is on another disk)
            std::fs::copy(&from, &to).map_err(|e| pypath::os_error(&e, &to))?;
            let _ = std::fs::remove_file(&from);
        }
    }
    let said = Json::Obj(vec![
        ("bytes".into(), Json::Int(first.bytes)),
        ("picture".into(), Json::Int(first.picture)),
        ("frames".into(), Json::Int(frames)),
        ("seconds".into(), Json::Float(seconds)),
    ]);
    // (last, and whole: with it the others are taken for whole)
    let tmp = join(store, &format!("{fit}.part"));
    std::fs::write(&tmp, json::dumps(&said)).and_then(|_| std::fs::rename(&tmp, join(store, &fit))).map_err(|e| pypath::os_error(&e, &tmp))?;
    Ok(first)
}

/// (bytes, pictures) of x264's notes: what the pictures took is each line's tex, mv and misc, in bits
fn read_log(path: &str) -> Result<(i64, i64)> {
    use std::io::BufRead;
    let f = std::fs::File::open(path).map_err(|e| pypath::os_error(&e, path))?;
    let (mut bits, mut frames) = (0i64, 0i64);
    for line in std::io::BufReader::new(f).lines() {
        let line = line.map_err(|e| pypath::os_error(&e, path))?;
        if !line.starts_with("in:") {
            continue;
        }
        frames += 1;
        for word in line.split(' ') {
            if let Some((_, n)) = word.split_once(':').filter(|(k, _)| matches!(*k, "tex" | "mv" | "misc")) {
                bits += n.parse::<i64>().unwrap_or(0);
            }
        }
    }
    Ok((bits / 8, frames))
}

// -- the encode ----------------------------------------------------------------------------

/// Which pass an encode is (bluray::TitleOpts.pass)
#[derive(Default)]
pub enum Pass<'a> {
    /// the only one, at a quality
    #[default]
    One,
    /// the first: the same, with its notes to `log`, its file no bigger than `limit`
    First { log: String, limit: i64, wrote: &'a mut Wrote },
    /// the second: by the notes, to a rate; the hardware encoder has no notes and is only told the rate
    Second { log: Option<String>, rate: i64 },
}

/// How much came out of the encoder
#[derive(Default, Debug)]
pub struct Wrote {
    pub bytes: i64,
    /// it was more than the disc can hold, so nothing of it was kept
    pub over: bool,
}

/// The encoder's options `args` made those of this pass. (Everything else is the same in both, the key pictures too.)
pub fn options(args: &mut Vec<String>, pass: &Pass) {
    let rate = |args: &mut Vec<String>, bps: i64| {
        if let Some(k) = args.iter().position(|a| a == "-crf" || a == "-b:v") {
            args[k] = "-b:v".into();
            args[k + 1] = bps.to_string();
        }
    };
    let (n, log) = match pass {
        Pass::One => return,
        Pass::First { log, .. } => ("1", Some(log)),
        Pass::Second { log, rate: bps } => {
            rate(args, *bps);
            ("2", log.as_ref())
        }
    };
    if let Some(log) = log {
        args.extend(["-pass".to_string(), n.into()]);
        if n == "1" {
            // (else ffmpeg makes the first one with a faster x264, which is not the finished title)
            args.extend(["-fastfirstpass".to_string(), "0".into()]);
        }
        args.extend(["-passlogfile".to_string(), log.clone()]);
    }
}

/// `bluray::drop_nulls` into the file `out`, which is emptied and written no more when it passes `limit`
pub fn through<'a>(wrote: &'a mut Wrote, limit: i64, out: &'a str) -> impl FnMut(&mut dyn std::io::Read, &mut dyn std::io::Write) -> Result<()> + Send + 'a {
    move |r, w| {
        let mut to = Limited { to: w, wrote, limit, out };
        bluray::drop_nulls(r, &mut to, 192 * 8192)
    }
}

struct Limited<'a> {
    to: &'a mut dyn std::io::Write,
    wrote: &'a mut Wrote,
    limit: i64,
    out: &'a str,
}

impl std::io::Write for Limited<'_> {
    fn write(&mut self, buf: &[u8]) -> std::io::Result<usize> {
        self.wrote.bytes += buf.len() as i64;
        if !self.wrote.over && self.wrote.bytes > self.limit {
            self.wrote.over = true;
            // (its room is free at once, not when the title is done)
            std::fs::OpenOptions::new().write(true).truncate(true).open(self.out)?;
        }
        if !self.wrote.over {
            self.to.write_all(buf)?;
        }
        Ok(buf.len())
    }

    fn flush(&mut self) -> std::io::Result<()> {
        self.to.flush()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn title(bytes: i64, picture: i64, seconds: f64) -> First {
        First { bytes, picture, frames: 1, seconds }
    }

    #[test]
    fn one_part_for_all_and_never_over_the_room() {
        let t = [title(30_000_000_000, 27_000_000_000, 6000.0), title(3_000_000_000, 2_500_000_000, 600.0)];
        assert_eq!(step_for(&t, 33_000_000_000), 0);
        let n = step_for(&t, 24_000_000_000);
        let size = |n| t.iter().map(|x| x.at(n)).sum::<i64>();
        assert!(size(n) <= 24_000_000_000 && size(n - 1) > 24_000_000_000, "{n}");
        // (the sound is not made smaller, the picture is asked for the same part in both)
        assert_eq!(t[0].at(n), 3_000_000_000 + (27_000_000_000f64 * part(n)) as i64);
        assert!((t[0].rate(n) as f64 / (27e9 / PACKETS * 8.0 / 6000.0) - part(n)).abs() < 1e-6);
        // a black title is left as it is and has no say
        let still = title(1_000_000, 200_000, 60.0);
        assert_eq!((still.scales(), still.at(50), still.rate(50)), (false, 1_000_000, LEAST_BPS));
        // (what cannot fit ends at the last step, and the build says that it is too much)
        assert_eq!(step_for(&t, 1), LAST);
    }

    #[test]
    fn a_file_a_little_smaller_is_used_again() {
        let t = [title(10_000, 9_000, 0.1), title(20_000, 18_000, 0.2)];
        let none = |_: usize, _: i64| false;
        assert_eq!(near(&t, 5, &none), 5);
        assert_eq!(near(&t, 5, &|i, n| i == 1 && n == 7), 7);
        assert_eq!(near(&t, 5, &|i, n| i == 1 && n == 8), 5);
        // (the most that is spared counts, and the better picture when it is the same)
        assert_eq!(near(&t, 5, &|i, n| i == 0 && n == 6 || i == 1 && n == 7), 7);
        assert_eq!(near(&t, 5, &|_, n| n >= 5), 5);
    }

    #[test]
    fn the_names_in_the_cache() {
        let key = "0123456789abcdef0123456789abcdef";
        for n in notes(key) {
            assert_eq!(entry_of(&n), Some(key), "{n}");
        }
        assert_eq!(entry_of(&format!("{}.mpg", second(key, 12))), Some(key));
        for n in [format!("{key}.mpg"), format!("{key}-intro.mpg"), format!("{key}-f.mpg"), "short.fit".into(), format!("{key}.ref")] {
            assert_eq!(entry_of(&n), None, "{n}");
        }
    }

    #[test]
    fn the_notes_are_added_up() {
        let d = pyos::mkdtemp("oncemore-fit-test-").unwrap();
        let key = "0123456789abcdef0123456789abcdef";
        let line = "in:0 out:0 type:I dur:2 cpbdur:2 q:19.00 aq:20.79 tex:7000 mv:800 misc:200 imb:8 pmb:0 smb:0 d:-;";
        std::fs::write(join(&d, &notes(key)[1]), format!("#options: 1920x1080 mv:9\n{line}\n{line}\n")).unwrap();
        assert_eq!(read_log(&join(&d, &notes(key)[1])).unwrap(), (2000, 2));
        std::fs::write(join(&d, &notes(key)[2]), b"x").unwrap();
        let store = join(&d, "store");
        let first = keep(&d, &store, key, 5000, 2.0).unwrap();
        assert_eq!(first, First { bytes: 5000, picture: 2086, frames: 2, seconds: 2.0 });
        assert_eq!(read(&store, key), Some(first));
        std::fs::remove_file(join(&store, &notes(key)[2])).unwrap();
        assert_eq!(read(&store, key), None);
        pyos::rmtree(&d);
    }

    #[test]
    fn the_encoders_options() {
        let base: Vec<String> = ["-c:v", "libx264", "-crf", "19", "-maxrate", "40000000"].map(String::from).to_vec();
        let run = |p: &Pass| {
            let mut a = base.clone();
            options(&mut a, p);
            a.join(" ")
        };
        assert_eq!(run(&Pass::One), base.join(" "));
        let mut w = Wrote::default();
        assert_eq!(run(&Pass::First { log: "/c/k".into(), limit: 1, wrote: &mut w }),
                   "-c:v libx264 -crf 19 -maxrate 40000000 -pass 1 -fastfirstpass 0 -passlogfile /c/k");
        assert_eq!(run(&Pass::Second { log: Some("/c/k".into()), rate: 5_000_000 }),
                   "-c:v libx264 -b:v 5000000 -maxrate 40000000 -pass 2 -passlogfile /c/k");
        assert_eq!(run(&Pass::Second { log: None, rate: 5_000_000 }), "-c:v libx264 -b:v 5000000 -maxrate 40000000");
    }
}
