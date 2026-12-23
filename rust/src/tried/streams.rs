//! The one pass over a disc's bytes: every file read once, in pieces of a megabyte, in the order they lie on the disc.
//! What is noted of the streams is judged afterwards (`judge.rs`), beside the navigation and the project.

use std::collections::{BTreeMap, HashMap, HashSet};

use super::dvdnav::{self, Area};
use super::files::Files;
use super::made::{clock_of, Encoded};
use crate::errors::Result;

/// The piece the disc is read in: whole packs of a DVD, whole units of a Blu-ray, about a megabyte.
pub const PIECE: usize = 6144 * 170;

/// A short number that stands for some bytes: another when any of them is another, as far as chance goes. (Not against a
/// person who means to deceive: it finds what a drive or a cable did.)
pub fn number_of(d: &[u8]) -> u64 {
    const M: u64 = 0x9E37_79B9_7F4A_7C15;
    let mut lanes = [M, M.rotate_left(17), M.rotate_left(31), M.rotate_left(47)];
    let mut it = d.chunks_exact(32);
    for c in &mut it {
        for (k, lane) in lanes.iter_mut().enumerate() {
            let v = u64::from_le_bytes(c[k * 8..k * 8 + 8].try_into().unwrap());
            *lane = (*lane ^ v).wrapping_mul(M).rotate_left(29);
        }
    }
    let mut h = d.len() as u64;
    for v in lanes {
        h = (h ^ v).wrapping_mul(M).rotate_left(31);
    }
    for b in it.remainder() {
        h = (h ^ *b as u64).wrapping_mul(M).rotate_left(23);
    }
    h ^ h >> 29
}

/// Something wrong at a place of a file.
#[derive(Clone, Debug, PartialEq)]
pub struct Bad {
    pub file: String,
    /// the byte in the file
    pub at: u64,
    pub what: Wrong,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Wrong {
    /// no pack or packet begins where one must
    NotAPack,
    /// a stream that the format does not have
    UnknownStream,
    /// packets are missing in a stream
    Missing,
    /// the system could not read
    Unread,
}

/// A piece of a DVD's film, from one navigation pack to the next.
#[derive(Clone, Copy, Debug)]
pub struct Vobu {
    pub sector: u32,
    pub start: u32,
    pub end: u32,
    pub vob: u16,
    pub cell: u8,
    /// begins with a picture that needs none before it
    pub key: bool,
    pub video: bool,
    /// the sector its navigation pack says it is at
    pub said: u32,
    pub next: Option<u32>,
    pub previous: Option<u32>,
    /// sectors of it
    pub size: u32,
}

/// What is known of one stretch of film with a clock of its own (a DVD's VOB, a Blu-ray's clip). Times are in 1/90000 s.
#[derive(Clone, Debug, Default)]
pub struct Film {
    /// the end of each stream's data: a DVD's stream number (0x80…: AC-3, 0xC0…: MPEG, 0x20…: subtitles), a Blu-ray's PID
    pub ends: BTreeMap<u16, u64>,
    /// too fast: when, and how fast (bit/s)
    pub fast: Option<(u64, u64)>,
    /// comes after it is needed: when, and by how much
    pub late: Option<(u64, u64)>,
    pub first: u64,
    pub last: u64,
    /// the packs of `made` found again
    pub found: usize,
}

#[derive(Default)]
pub struct DvdFacts {
    pub vobus: Vec<Vobu>,
    pub films: HashMap<u16, Film>,
    pub sectors: u64,
}

#[derive(Default)]
pub struct ClipFacts {
    pub film: Film,
    pub packets: u64,
    /// entry points at which no picture begins that can be jumped to (packet numbers)
    pub no_key: Vec<u32>,
    /// the busiest second: when it began (1/90000 s from the clip's beginning) and its bits
    pub busiest: (u64, u64),
    pub seen: HashSet<u16>,
}

/// All of it.
#[derive(Default)]
pub struct Facts {
    pub areas: HashMap<Area, DvdFacts>,
    pub clips: HashMap<String, ClipFacts>,
    pub bad: Vec<Bad>,
    /// (file, its size, the number of each piece)
    pub sums: Vec<(String, u64, Vec<u64>)>,
    pub bytes: u64,
}

/// What to look for in a clip.
#[derive(Default, Clone)]
pub struct ClipAsk {
    pub video: u16,
    pub entries: HashSet<u32>,
    pub samples: Option<Encoded>,
}

/// What to look for: `dvd`: for each area the (VOBs, file) whose packs should be there.
#[derive(Default)]
pub struct Ask {
    pub dvd: HashMap<Area, Vec<(HashSet<u16>, Encoded)>>,
    pub clips: HashMap<String, ClipAsk>,
}

fn time_at(d: &[u8]) -> Option<u64> {
    let d: &[u8; 5] = d.get(..5)?.try_into().ok()?;
    let n = |b: u8, m: u8, by: u32| ((b & m) as u64) << by;
    Some(n(d[0], 0x0E, 29) | n(d[1], 0xFF, 22) | n(d[2], 0xFE, 14) | n(d[3], 0xFF, 7) | (d[4] >> 1) as u64)
}

/// (when it is shown, when it is decoded, where the data begins) of a packet of a stream, from its start code on
fn times(p: &[u8]) -> Option<(Option<u64>, Option<u64>, usize)> {
    let (flags, n) = (*p.get(7)?, *p.get(8)? as usize);
    if p[6] >> 6 != 2 {
        return None;
    }
    let pts = if flags & 0x80 != 0 { time_at(p.get(9..)?) } else { None };
    let dts = if flags & 0xC0 == 0xC0 { time_at(p.get(14..)?) } else { pts };
    Some((pts, dts, 9 + n))
}

struct DvdSink<'a> {
    out: DvdFacts,
    asked: Vec<(&'a HashSet<u16>, HashMap<u64, u64>)>,
    found: Vec<(u16, usize, u64)>,
    /// (VOB, clock of the last pack in 27 MHz)
    before: Option<(u16, u64)>,
    /// how far the packs are ahead of the drive, since when, and how many
    burst: (u64, u64, u64),
}

impl DvdSink<'_> {
    fn pack(&mut self, d: &[u8], bad: &mut dyn FnMut(Wrong)) {
        let sector = self.out.sectors;
        self.out.sectors += 1;
        if d[..4] != [0, 0, 1, 0xBA] || d[4] & 0xC4 != 0x44 {
            self.before = None;
            return bad(Wrong::NotAPack);
        }
        let b = |k: usize| d[k] as u64;
        let base = (b(4) & 0x38) << 27 | (b(4) & 3) << 28 | b(5) << 20 | (b(6) & 0xF8) << 12 | (b(6) & 3) << 13 | b(7) << 5 | b(8) >> 3;
        let clock = base * 300 + ((b(8) & 3) << 7 | b(9) >> 1);
        let mut at = 14 + (d[13] & 7) as usize;
        if let Ok(Some(n)) = dvdnav::nav("", d) {
            if let Some(v) = self.out.vobus.last_mut() {
                v.size = (sector as u32).wrapping_sub(v.sector);
            }
            self.out.vobus.push(Vobu { sector: sector as u32, start: n.start, end: n.end, vob: n.vob_id, cell: n.cell_id, key: false,
                                       video: false, said: n.sector, next: n.next, previous: n.previous, size: 1 });
            self.rate(n.vob_id, clock);
            return;
        }
        let Some(v) = self.out.vobus.last_mut() else { return bad(Wrong::NotAPack) };
        v.size = sector as u32 + 1 - v.sector;
        let vob = v.vob;
        self.rate(vob, clock);
        if !self.asked.is_empty() {
            let key = clock_of(d);
            for (k, (vobs, list)) in self.asked.iter().enumerate() {
                if vobs.contains(&vob) && list.get(&key).is_some_and(|s| *s == number_of(d)) {
                    self.found.push((vob, k, key));
                }
            }
        }
        while at + 6 <= d.len() {
            let p = &d[at..];
            if p[..3] != [0, 0, 1] {
                return bad(Wrong::NotAPack);
            }
            let end = (6 + u16::from_be_bytes([p[4], p[5]]) as usize).min(p.len());
            let p = &p[..end];
            at += end;
            let (id, step) = match p[3] {
                0xBB | 0xBE | 0xBF => continue,
                0xB9 => return,
                0xE0 => (0xE0, 0),
                n @ 0xC0..=0xDF => (n, 2160),
                0xBD => (0xBD, 0),
                _ => {
                    bad(Wrong::UnknownStream);
                    continue;
                }
            };
            let Some((pts, dts, from)) = times(p) else { continue };
            let data = p.get(from..).unwrap_or(&[]);
            let film = self.out.films.entry(vob).or_default();
            if let Some(due) = dts.filter(|due| clock > due * 300) {
                film.late.get_or_insert((due, clock / 300 - due));
            }
            if id == 0xE0 {
                let v = self.out.vobus.last_mut().unwrap();
                if !v.video {
                    v.video = true;
                    v.key = begins(data, &[0xB3]);
                }
                if let Some(t) = pts {
                    film.last = film.last.max(t);
                }
                continue;
            }
            let (id, step) = if id == 0xBD {
                let Some(&sub) = data.first() else { continue };
                let frames = data.get(1).copied().unwrap_or(1).max(1) as u64;
                match sub {
                    0x80..=0x87 => (sub, frames * 2880),
                    0x88..=0x8F => (sub, frames * 960),
                    0xA0..=0xA7 => (sub, frames * 150),
                    0x20..=0x3F => (sub, 0),
                    _ => {
                        bad(Wrong::UnknownStream);
                        continue;
                    }
                }
            } else {
                (id, step)
            };
            let e = film.ends.entry(id as u16).or_default();
            if let Some(t) = pts {
                *e = (*e).max(t + step);
            }
        }
    }

    /// Packs may not come faster than the drive gives them for longer than a player's buffer lasts: a pack takes 1/615
    /// of a second (one tick of 1/90000 s less for the writers that count in those). A few packs at once, as subtitles
    /// are put between the others, a player holds in its buffer; 64 packs (128 KB) more than the drive gives are a fault.
    fn rate(&mut self, vob: u16, clock: u64) {
        const PACK: u64 = 43_885 - 300;
        if let Some((v, before)) = self.before.filter(|b| b.0 == vob && clock >= b.1) {
            let gap = clock - before;
            let (ahead, from, packs) = &mut self.burst;
            *ahead = (*ahead + PACK).saturating_sub(gap);
            if *ahead == 0 {
                (*from, *packs) = (clock, 0);
            } else {
                *packs += 1;
                if *ahead > 64 * PACK {
                    let bits = *packs * 2048 * 8 * 27_000_000 / (clock - *from).max(1);
                    let f = self.out.films.entry(v).or_default();
                    if f.fast.is_none_or(|f| f.1 < bits) {
                        f.fast = Some((*from / 300, bits));
                    }
                }
            }
        } else {
            self.burst = (0, clock, 0);
        }
        self.before = Some((vob, clock));
    }

    fn end(mut self, facts: &mut Facts, area: Area) {
        self.found.sort_unstable();
        self.found.dedup();
        for (vob, _, _) in &self.found {
            self.out.films.entry(*vob).or_default().found += 1;
        }
        facts.areas.insert(area, self.out);
    }
}

/// whether one of these codes begins in the first part of a stream's data (00 00 01 code)
fn begins(d: &[u8], codes: &[u8]) -> bool {
    d.windows(4).take(400).any(|w| w[..3] == [0, 0, 1] && codes.contains(&w[3]))
}

/// a parameter set of H.264 or HEVC, or the header of MPEG-2 or VC-1, in the first packet of a picture
fn can_begin(d: &[u8]) -> bool {
    d.windows(4).any(|w| w[..3] == [0, 0, 1] && (w[3] & 0x1F == 7 || matches!(w[3] >> 1 & 0x3F, 32 | 33) || w[3] == 0xB3 || w[3] == 0x0F))
}

struct ClipSink<'a> {
    out: ClipFacts,
    ask: &'a ClipAsk,
    list: HashMap<u64, u64>,
    count: Box<[u8; 8192]>,
    /// arrival clock: its last value and how often it began again
    arrival: Option<(u32, u64)>,
    /// the clip's clock less the arrival clock, in 27 MHz
    ahead: Option<i64>,
    /// bits of each tenth of a second, from the first packet's arrival
    tenths: Vec<u32>,
    begun: Option<u64>,
}

impl ClipSink<'_> {
    fn packet(&mut self, d: &[u8], bad: &mut dyn FnMut(Wrong)) {
        let n = self.out.packets;
        self.out.packets += 1;
        if d[4] != 0x47 {
            return bad(Wrong::NotAPack);
        }
        let stamp = u32::from_be_bytes([d[0], d[1], d[2], d[3]]) & 0x3FFF_FFFF;
        let turns = match self.arrival {
            Some((last, turns)) if stamp < last && last - stamp > 1 << 29 => turns + 1,
            Some((_, turns)) => turns,
            None => 0,
        };
        self.arrival = Some((stamp, turns));
        let now = turns << 30 | stamp as u64;
        let begun = *self.begun.get_or_insert(now);
        let tenth = (now.saturating_sub(begun) / 2_700_000) as usize;
        if tenth < 1 << 20 {
            if self.tenths.len() <= tenth {
                self.tenths.resize(tenth + 1, 0);
            }
            self.tenths[tenth] += 188 * 8;
        }
        let pid = (d[5] as u16 & 0x1F) << 8 | d[6] as u16;
        if pid == 0x1FFF {
            return;
        }
        self.out.seen.insert(pid);
        let (starts, field, payload) = (d[5] & 0x40 != 0, d[7] & 0x20 != 0, d[7] & 0x10 != 0);
        let mut from = 8;
        let mut new_count = false;
        if field {
            let len = d[8] as usize;
            from = 9 + len;
            if len > 0 {
                new_count = d[9] & 0x80 != 0;
                if d[9] & 0x10 != 0 && len >= 7 {
                    let b = |k: usize| d[k] as u64;
                    let base = b(10) << 25 | b(11) << 17 | b(12) << 9 | b(13) << 1 | b(14) >> 7;
                    let pcr = base * 300 + ((b(14) & 1) << 8 | b(15));
                    self.ahead = Some(pcr as i64 - now as i64);
                }
            }
        }
        // each packet with data counts one on; the same number twice is a packet sent again
        let had = &mut self.count[pid as usize];
        let count = d[7] & 15;
        if payload {
            if *had != 0xFF && !new_count && count != (*had + 1) & 15 && count != *had {
                bad(Wrong::Missing);
            }
            *had = count;
        }
        let video = pid == self.ask.video;
        if video && self.list.get(&n).is_some_and(|s| *s == number_of(d)) {
            self.out.film.found += 1;
        }
        let entry = video && self.ask.entries.contains(&(n as u32));
        if !starts || !payload || from >= d.len() {
            if entry {
                self.out.no_key.push(n as u32);
            }
            return;
        }
        let p = &d[from..];
        if p.len() < 9 || p[..3] != [0, 0, 1] {
            return;
        }
        let Some((pts, dts, at)) = times(p) else { return };
        if entry && !can_begin(p.get(at..).unwrap_or(&[])) {
            self.out.no_key.push(n as u32);
        }
        let film = &mut self.out.film;
        if let (Some(due), Some(ahead)) = (dts, self.ahead) {
            let here = now as i64 + ahead;
            if here > due as i64 * 300 {
                film.late.get_or_insert((due, (here / 300 - due as i64) as u64));
            }
        }
        if let Some(t) = pts {
            if video {
                film.first = if film.last == 0 { t } else { film.first.min(t) };
                film.last = film.last.max(t);
            } else {
                let e = film.ends.entry(pid).or_default();
                *e = (*e).max(t);
            }
        }
    }

    fn end(mut self) -> ClipFacts {
        let mut sum = self.tenths.iter().take(10).map(|b| *b as u64).sum::<u64>();
        let mut best = (0, sum);
        for k in 10..self.tenths.len() {
            sum = sum + self.tenths[k] as u64 - self.tenths[k - 10] as u64;
            if sum > best.1 {
                best = (k as u64 - 9, sum);
            }
        }
        self.out.busiest = (best.0 * 9000, best.1);
        self.out
    }
}

/// Which DVD area a file belongs to, and its place in it.
fn area_of(path: &str) -> Option<(Area, u8)> {
    let name = path.rsplit('/').next()?.to_ascii_uppercase();
    if name == "VIDEO_TS.VOB" {
        return Some((Area::ManagerMenu, 0));
    }
    let n = name.strip_prefix("VTS_")?.strip_suffix(".VOB")?;
    let (set, part) = n.split_once('_')?;
    let (set, part) = (set.parse().ok()?, part.parse().ok()?);
    Some(if part == 0 { (Area::SetMenu(set), 0) } else { (Area::Titles(set), part) })
}

/// The pass. `go_on` gets the share that is done; it stops the pass by an error. `sums`: only the files' numbers (a burned
/// disc is held against its image).
pub fn read(files: &Files, ask: &Ask, sums: bool, go_on: &mut dyn FnMut(f64) -> Result<()>) -> Result<Facts> {
    let mut list = files.all("")?;
    // (a DVD's film first by its parts: they follow each other on the disc too)
    let place = |path: &str| files.extents(path).ok().flatten().and_then(|e| e.first().and_then(|e| e.at)).unwrap_or(u64::MAX);
    list.sort_by_cached_key(|(p, _)| (area_of(p).map(|(_, n)| n > 1), place(p), p.clone()));
    let mut groups: Vec<Vec<(String, u64)>> = vec![];
    let mut taken: HashSet<String> = HashSet::new();
    for (p, size) in &list {
        if !taken.insert(p.clone()) {
            continue;
        }
        let mut group = vec![(p.clone(), *size)];
        if let Some((area @ Area::Titles(_), 1)) = area_of(p) {
            let mut more: Vec<_> = list.iter().filter(|(q, _)| q != p && area_of(q).is_some_and(|a| a.0 == area)).cloned().collect();
            more.sort_by_key(|(q, _)| area_of(q).map(|a| a.1));
            taken.extend(more.iter().map(|m| m.0.clone()));
            group.extend(more);
        }
        groups.push(group);
    }
    let total: u64 = list.iter().map(|f| f.1).sum::<u64>().max(1);
    let mut facts = Facts::default();
    let mut buf = vec![0u8; PIECE];
    let mut done = 0u64;
    for group in groups {
        let first = &group[0].0;
        let area = area_of(first).map(|a| a.0).filter(|_| !sums && !first.contains("BACKUP"));
        let clip = first.rsplit('/').next().filter(|n| {
            let n = n.to_ascii_lowercase();
            !sums && (n.ends_with(".m2ts") || n.ends_with(".mts")) && !first.contains("BACKUP")
        }).map(|n| n.split('.').next().unwrap_or("").to_string());
        let none = ClipAsk::default();
        let mut dvd = area.map(|a| DvdSink {
            out: DvdFacts::default(),
            asked: ask.dvd.get(&a).map_or(vec![], |v| v.iter()
                .map(|(vobs, e)| (vobs, e.samples.iter().map(|s| (s.key, s.sum)).collect())).collect()),
            found: vec![],
            before: None,
            burst: (0, 0, 0),
        });
        let asked = clip.as_ref().and_then(|c| ask.clips.get(c)).unwrap_or(&none);
        let mut ts = clip.as_ref().map(|_| ClipSink {
            out: ClipFacts::default(), ask: asked, count: Box::new([0xFF; 8192]), arrival: None, ahead: None, tenths: vec![], begun: None,
            list: asked.samples.iter().flat_map(|e| e.samples.iter().map(|s| (s.key, s.sum))).collect(),
        });
        for (path, size) in &group {
            let mut numbers = vec![];
            let mut at = 0u64;
            let mut said: HashSet<Wrong> = HashSet::new();
            while at < *size {
                let want = (PIECE as u64).min(size - at) as usize;
                let got = match files.read_into(path, at, &mut buf[..want]) {
                    Ok(n) if n == want => true,
                    _ => {
                        if said.insert(Wrong::Unread) {
                            facts.bad.push(Bad { file: path.clone(), at, what: Wrong::Unread });
                        }
                        false
                    }
                };
                numbers.push(if got { number_of(&buf[..want]) } else { 0 });
                let mut note = |k: usize, unit: usize, w: Wrong| {
                    if said.insert(w) {
                        facts.bad.push(Bad { file: path.clone(), at: at + (k * unit) as u64, what: w });
                    }
                };
                if let Some(s) = &mut dvd {
                    if got {
                        for (k, pack) in buf[..want].chunks(2048).enumerate() {
                            if pack.len() < 2048 {
                                note(k, 2048, Wrong::NotAPack);
                            } else {
                                s.pack(pack, &mut |w| note(k, 2048, w));
                            }
                        }
                    } else {
                        s.out.sectors += want as u64 / 2048;
                        s.before = None;
                    }
                }
                if let Some(s) = &mut ts {
                    if got {
                        for (k, p) in buf[..want].chunks(192).enumerate() {
                            if p.len() < 192 {
                                note(k, 192, Wrong::NotAPack);
                            } else {
                                s.packet(p, &mut |w| note(k, 192, w));
                            }
                        }
                    } else {
                        s.out.packets += want as u64 / 192;
                        s.count.fill(0xFF);
                    }
                }
                at += want as u64;
                done += want as u64;
                go_on(done as f64 / total as f64)?;
            }
            facts.sums.push((path.clone(), *size, numbers));
        }
        if let (Some(s), Some(a)) = (dvd, area) {
            s.end(&mut facts, a);
        }
        if let (Some(s), Some(c)) = (ts, clip) {
            facts.clips.insert(c, s.end());
        }
    }
    facts.bytes = done;
    Ok(facts)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_number_for_bytes() {
        let d: Vec<u8> = (0..PIECE).map(|k| (k * 7 % 251) as u8).collect();
        let n = number_of(&d);
        for at in [0, 31, 32, 5000, PIECE - 1] {
            let mut e = d.clone();
            e[at] ^= 1;
            assert_ne!(number_of(&e), n);
        }
        // two bytes changed about, and one byte less
        let mut e = d.clone();
        e.swap(8, 40);
        assert_ne!(number_of(&e), n);
        assert_ne!(number_of(&d[1..]), number_of(&d[..PIECE - 1]));
        assert_eq!(number_of(&d), n);
    }

    #[test]
    fn times_of_a_packet() {
        let t = 90000u64;
        let w = [0x21 | (t >> 29) as u8 & 0x0E, (t >> 22) as u8, (t >> 14) as u8 | 1, (t >> 7) as u8, (t << 1) as u8 | 1];
        assert_eq!(time_at(&w), Some(t));
        let mut p = vec![0, 0, 1, 0xE0, 0, 0, 0x80, 0x80, 5];
        p.extend(w);
        assert_eq!(times(&p), Some((Some(t), Some(t), 14)));
        assert_eq!(times(&p[..8]), None);
    }

    #[test]
    fn a_part_that_cannot_be_read_is_told_and_the_rest_is_read() {
        let d = std::env::temp_dir().join(format!("oncemore-unread-{}", std::process::id()));
        std::fs::create_dir_all(d.join("VIDEO_TS")).unwrap();
        let film = d.join("VIDEO_TS/VTS_01_1.VOB");
        std::fs::write(&film, vec![0; 3 * PIECE]).unwrap();
        std::fs::write(d.join("VIDEO_TS/VTS_02_1.VOB"), vec![1; PIECE]).unwrap();
        let files = Files::open(d.to_str().unwrap()).unwrap();
        // (while it is read the file ends too early: what a drive that cannot read on answers)
        let mut cut = |_: f64| {
            std::fs::OpenOptions::new().write(true).open(&film).unwrap().set_len(PIECE as u64 + 5).unwrap();
            Ok(())
        };
        let got = read(&files, &Ask::default(), true, &mut cut).unwrap();
        std::fs::remove_dir_all(&d).unwrap();
        let unread: Vec<_> = got.bad.iter().filter(|b| b.what == Wrong::Unread).map(|b| (b.file.as_str(), b.at)).collect();
        assert_eq!(unread, [("VIDEO_TS/VTS_01_1.VOB", PIECE as u64)]);
        let pieces = |n: &str| &got.sums.iter().find(|s| s.0.ends_with(n)).unwrap().2;
        assert_eq!(pieces("VTS_01_1.VOB")[1..], [0, 0]);
        assert_ne!(pieces("VTS_02_1.VOB")[0], 0);
    }
}
