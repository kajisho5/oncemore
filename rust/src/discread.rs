//! discread: a DVD-Video disc read back as sources (DECISIONS §240; step
//! 7b, §414). A VIDEO_TS folder (or a folder holding one) or an ISO image,
//! read through its ISO 9660 directory; the IFOs from the public
//! descriptions only (dvdinfo's ifo, ifo_vmg, ifo_vts and pgc pages), as
//! oncemore/discread.py reads them, its errors included.
//!
//! The programs `import_titles` runs (ffprobe, through `encode.probe`,
//! `encode.longest_gop` and its own stream list) and encode's check of a
//! picture (`dvd_compliance`, encode's, ported with encode) are the
//! caller's `Host`.

use crate::errors::{oncemore, raise, PyErr, Result};
use crate::json::{self, Json};
use crate::py::{repr_str, round_to};
use crate::pyos;
use crate::pypath::{abspath, basename, dirname, expanduser, join, open_rb, read_at, relpath, splitext};

pub const SECTOR: i64 = 2048;

fn index_error<T>() -> Result<T> {
    raise("IndexError", "index out of range")
}

/// d[i] of bytes
fn at(d: &[u8], i: i64) -> Result<i64> {
    if i < 0 || i as usize >= d.len() {
        return index_error();
    }
    Ok(d[i as usize] as i64)
}

/// d[a:b] of bytes (both ends at least 0)
fn slice(d: &[u8], a: i64, b: i64) -> &[u8] {
    let n = d.len() as i64;
    let a = a.clamp(0, n) as usize;
    let b = b.clamp(0, n) as usize;
    if a >= b {
        &[]
    } else {
        &d[a..b]
    }
}

/// struct.unpack(">H"/">I", d[o:o+n]) (or "<I" with `le`)
fn unpack(d: &[u8], o: i64, n: usize, le: bool) -> Result<i64> {
    let s = slice(d, o, o + n as i64);
    if s.len() != n {
        return raise("error", format!("unpack requires a buffer of {n} bytes"));
    }
    Ok(if le {
        s.iter().rev().fold(0i64, |v, &x| v << 8 | x as i64)
    } else {
        s.iter().fold(0i64, |v, &x| v << 8 | x as i64)
    })
}

fn u16(d: &[u8], o: i64) -> Result<i64> {
    unpack(d, o, 2, false)
}

fn u32(d: &[u8], o: i64) -> Result<i64> {
    unpack(d, o, 4, false)
}

fn bcd(b: i64) -> i64 {
    (b >> 4) * 10 + (b & 15)
}

/// bytes.decode("ascii", "replace")
fn ascii(b: &[u8]) -> String {
    b.iter()
        .map(|&c| if c < 0x80 { c as char } else { '\u{fffd}' })
        .collect()
}

fn upper(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        crate::unicode::push_upper(c, &mut out);
    }
    out
}

/// frames_of(t): a playback time (BCD hh mm ss ff, the rate in ff's top
/// bits) as (frames, nominal rate)
pub fn frames_of(t: &[u8]) -> Result<(i64, i64)> {
    let rate = match at(t, 3)? >> 6 {
        3 => 30,
        1 => 25,
        _ => return Ok((0, 30)),
    };
    let (h, m, s, f) = (at(t, 0)?, at(t, 1)?, at(t, 2)?, at(t, 3)?);
    Ok((
        ((bcd(h) * 60 + bcd(m)) * 60 + bcd(s)) * rate + bcd(f & 0x3F),
        rate,
    ))
}

/// seconds_of(frames, rate)
pub fn seconds_of(frames: i64, rate: i64) -> f64 {
    if rate == 30 {
        (frames * 1001) as f64 / 30000.0
    } else {
        frames as f64 / rate as f64
    }
}

// -- where the disc's files are ---------------------------------------------------

/// _Folder or _Iso: the disc's files by their names in capitals
pub enum Disc {
    Folder {
        names: Vec<(String, String)>,
    },
    Iso {
        path: String,
        names: Vec<(String, (i64, i64, bool))>,
    },
}

fn key_error<T>(name: &str) -> Result<T> {
    Err(PyErr {
        kind: "KeyError".into(),
        message: repr_str(name),
    })
}

impl Disc {
    /// sorted(names)
    pub fn names(&self) -> Vec<String> {
        let mut v: Vec<String> = match self {
            Disc::Folder { names } => names.iter().map(|(k, _)| k.clone()).collect(),
            Disc::Iso { names, .. } => names.iter().map(|(k, _)| k.clone()).collect(),
        };
        v.sort();
        v
    }

    pub fn has(&self, name: &str) -> bool {
        match self {
            Disc::Folder { names } => names.iter().any(|(k, _)| k == name),
            Disc::Iso { names, .. } => names.iter().any(|(k, _)| k == name),
        }
    }

    pub fn size(&self, name: &str) -> Result<i64> {
        match self {
            Disc::Folder { names } => match names.iter().find(|(k, _)| k == name) {
                Some((_, p)) => pyos::getsize(p),
                None => key_error(name),
            },
            Disc::Iso { names, .. } => match names.iter().find(|(k, _)| k == name) {
                Some((_, v)) => Ok(v.1),
                None => key_error(name),
            },
        }
    }

    /// read(name, offset, length)
    pub fn read(&self, name: &str, offset: i64, length: Option<i64>) -> Result<Vec<u8>> {
        match self {
            Disc::Folder { names } => {
                let Some((_, p)) = names.iter().find(|(k, _)| k == name) else {
                    return key_error(name);
                };
                let mut f = open_rb(p)?;
                read_at(
                    &mut f,
                    offset as u64,
                    length.map_or(u64::MAX, |l| l.max(0) as u64),
                )
            }
            Disc::Iso { path, names } => {
                let Some((_, (lba, size, _))) = names.iter().find(|(k, _)| k == name) else {
                    return key_error(name);
                };
                let length = match length {
                    None => size - offset,
                    Some(l) => l.min(size - offset),
                };
                let mut f = open_rb(path)?;
                read_at(&mut f, (lba * SECTOR + offset) as u64, length.max(0) as u64)
            }
        }
    }
}

fn folder(path: &str) -> Result<Disc> {
    let mut names: Vec<(String, String)> = vec![];
    for n in pyos::listdir(path)? {
        let k = upper(&n);
        let p = join(path, &n);
        match names.iter_mut().find(|(x, _)| *x == k) {
            Some(item) => item.1 = p,
            None => names.push((k, p)),
        }
    }
    Ok(Disc::Folder { names })
}

/// _Iso._extent(rec): (extent, size), the little-endian halves
fn extent(rec: &[u8]) -> Result<(i64, i64)> {
    Ok((unpack(rec, 2, 4, true)?, unpack(rec, 10, 4, true)?))
}

/// _Iso._entries(f, lba, size): {NAME: (extent, size, is folder)}
fn entries(f: &mut std::fs::File, lba: i64, size: i64) -> Result<Vec<(String, (i64, i64, bool))>> {
    let data = read_at(f, (lba * SECTOR) as u64, size.max(0) as u64)?;
    let mut out: Vec<(String, (i64, i64, bool))> = vec![];
    let mut o = 0i64;
    while (o as usize) < data.len() {
        let n = data[o as usize] as i64;
        if n == 0 {
            o = (o / SECTOR + 1) * SECTOR;
            continue;
        }
        let rec = slice(&data, o, o + n);
        let len = at(rec, 32)?;
        let name = slice(rec, 33, 33 + len);
        if name != b"\x00" && name != b"\x01" {
            let text = ascii(name);
            let first = text.split(';').next().unwrap_or("");
            let name = upper(first.trim_end_matches('.'));
            let (e, s) = extent(rec)?;
            let dir = at(rec, 25)? & 2 != 0;
            match out.iter_mut().find(|(k, _)| *k == name) {
                Some(item) => item.1 = (e, s, dir),
                None => out.push((name, (e, s, dir))),
            }
        }
        o += n;
    }
    Ok(out)
}

fn iso(path: &str) -> Result<Disc> {
    let mut f = open_rb(path)?;
    let mut root = None;
    for n in 16..32 {
        let d = read_at(&mut f, (n * SECTOR) as u64, SECTOR as u64)?;
        if (d.len() as i64) < SECTOR || &d[1..6] != b"CD001" || d[0] == 255 {
            break;
        }
        if d[0] == 1 {
            root = Some(d[156..190].to_vec());
            break;
        }
    }
    let Some(root) = root else {
        return oncemore(
            "OncemoreError",
            format!("{}: no ISO 9660 directory in the image", basename(path)),
            vec![
                (
                    "hint",
                    Json::str("Open the image in the Finder (or hdiutil attach on a Mac) and choose the VIDEO_TS folder of the disc it shows."),
                ),
                ("code", Json::str("disc_no_iso9660")),
            ],
        );
    };
    let (lba, size) = extent(&root)?;
    let top = entries(&mut f, lba, size)?;
    let sub = top.iter().find(|(k, _)| k == "VIDEO_TS").map(|(_, v)| *v);
    let Some((lba, size, true)) = sub else {
        return oncemore(
            "OncemoreError",
            format!("{}: no VIDEO_TS folder in the image", basename(path)),
            vec![
                ("hint", Json::str("Only a DVD-Video image can be read.")),
                ("code", Json::str("disc_no_video_ts")),
            ],
        );
    };
    let names: Vec<_> = entries(&mut f, lba, size)?
        .into_iter()
        .filter(|(_, v)| !v.2)
        .collect();
    let need = names.iter().map(|(_, (lba, size, _))| lba * SECTOR + size).max().unwrap_or(0);
    if need > pyos::getsize(path)? {
        return Err(cut_off(path, need)?);
    }
    Ok(Disc::Iso {
        path: path.to_string(),
        names,
    })
}

fn full_path(path: &str) -> String {
    let home = std::env::var("HOME").unwrap_or_else(|_| "/".into());
    abspath(&expanduser(path, &home))
}

/// open_disc(path): an .iso, a VIDEO_TS folder, or a folder holding one
pub fn open_disc(path: &str) -> Result<Disc> {
    let path = full_path(path);
    if pyos::isfile(&path) {
        return iso(&path);
    }
    if !pyos::isdir(&path) {
        return oncemore(
            "OncemoreError",
            format!("not found: {path}"),
            vec![
                ("code", Json::str("disc_not_found")),
                ("params", Json::Obj(vec![("path".into(), Json::str(&path))])),
            ],
        );
    }
    let mut inner = None;
    for n in pyos::listdir(&path)? {
        if upper(&n) == "VIDEO_TS" && pyos::isdir(&join(&path, &n)) {
            inner = Some(join(&path, &n));
            break;
        }
    }
    let src = folder(inner.as_deref().unwrap_or(&path))?;
    if !src.has("VIDEO_TS.IFO") {
        return oncemore(
            "OncemoreError",
            format!("{path}: no VIDEO_TS.IFO (not a DVD-Video disc or folder)"),
            vec![
                (
                    "hint",
                    Json::str("Choose a VIDEO_TS folder, a disc's folder or a DVD .iso image."),
                ),
                ("code", Json::str("disc_no_video_ts")),
            ],
        );
    }
    Ok(src)
}

/// The error of an image whose file ends before the disc does: half copied, and its last title would only be shorter
/// (§517).
pub fn cut_off(path: &str, need: i64) -> Result<crate::errors::PyErr> {
    let say = |n: i64| match need >= 1_000_000_000 {
        true => format!("{} GB", crate::py::fixed(n as f64 / 1e9, 2)),
        false => format!("{} MB", crate::py::fixed(n as f64 / 1e6, 1)),
    };
    let (name, have, whole) = (basename(path), say(pyos::getsize(path)?), say(need));
    Ok(oncemore::<()>(
        "OncemoreError",
        format!("{name} is incomplete: the file ends before the disc does ({have} of {whole})"),
        vec![
            ("hint", Json::str("Copy or make the image again, then try again.")),
            ("code", Json::str("disc_cut_off")),
            (
                "params",
                Json::Obj(vec![
                    ("file".into(), Json::Str(name)),
                    ("have".into(), Json::Str(have)),
                    ("need".into(), Json::Str(whole)),
                ]),
            ),
        ],
    )
    .unwrap_err())
}

// -- the IFOs ------------------------------------------------------------------------

/// read(bytes) of an IFO; where that is damaged, of the copy every disc has of it (.BUP; §517)
fn ifo<T>(src: &Disc, name: &str, read: impl Fn(&[u8], &str) -> Result<T>) -> Result<T> {
    let mut first = None;
    for n in [name.to_string(), format!("{}BUP", &name[..name.len() - 3])] {
        if !src.has(&n) {
            continue;
        }
        match read(&src.read(&n, 0, None)?, name) {
            Ok(x) => return Ok(x),
            Err(e) if matches!(e.kind.as_str(), "error" | "IndexError" | "KeyError") => {
                first = first.or_else(|| {
                    oncemore::<()>(
                        "OncemoreError",
                        format!("{name} is damaged"),
                        vec![("hint", Json::str("Copy the disc again, then try again.")), ("code", Json::str("disc_bad_ifo"))],
                    )
                    .err()
                })
            }
            Err(e) if e.kind == "OncemoreError" => first = first.or(Some(e)),
            Err(e) => return Err(e),
        }
    }
    Err(first.unwrap_or_else(|| {
        oncemore::<()>(
            "OncemoreError",
            format!("{name} is damaged"),
            vec![("hint", Json::str("Copy the disc again, then try again.")), ("code", Json::str("disc_bad_ifo"))],
        )
        .unwrap_err()
    }))
}

fn bad_ifo<T>(message: String) -> Result<T> {
    oncemore(
        "OncemoreError",
        message,
        vec![("code", Json::str("disc_bad_ifo"))],
    )
}

fn audio_codec(k: i64) -> Json {
    match k {
        0 => Json::str("ac3"),
        2 | 3 => Json::str("mp2"),
        4 => Json::str("lpcm"),
        6 => Json::str("dts"),
        _ => Json::Null,
    }
}

#[derive(Clone)]
pub struct Cell {
    pub mode: i64,
    pub angle: bool,
    pub frames: i64,
    pub rate: i64,
    pub first: i64,
    pub last: i64,
}

pub struct Pgc {
    pub entry: Vec<i64>,
    pub cells: Vec<Cell>,
}

/// _vts(src, n): a title set's video, audio, chapters and program chains
pub struct Vts {
    pub standard: &'static str,
    pub aspect: &'static str,
    pub audio: Json,
    pub ptt: Vec<Vec<(i64, i64)>>,
    pub pgcs: Vec<Pgc>,
}

fn vts(src: &Disc, n: i64) -> Result<Vts> {
    let name = format!("VTS_{n:02}_0.IFO");
    if !src.has(&name) {
        return bad_ifo(format!("{name} is missing"));
    }
    ifo(src, &name, title_set)
}

fn title_set(d: &[u8], name: &str) -> Result<Vts> {
    if d.get(..12) != Some(b"DVDVIDEO-VTS") {
        return bad_ifo(format!("{name} is not a title set's IFO"));
    }
    let v = at(&d, 0x200)?;
    let standard = if (v >> 4) & 3 == 1 { "PAL" } else { "NTSC" };
    let aspect = if (v >> 2) & 3 == 3 { "16:9" } else { "4:3" };
    let mut audio = vec![];
    for k in 0..u16(&d, 0x202)?.min(8) {
        let a = slice(&d, 0x204 + 8 * k, 0x204 + 8 * k + 8);
        let lang = if (at(a, 0)? >> 2) & 3 == 1 {
            Some(ascii(slice(a, 2, 4)))
        } else {
            None
        };
        let codec = audio_codec(at(a, 0)? >> 5);
        let channels = (at(a, 1)? & 7) + 1;
        let lang = match lang {
            Some(l) if l.chars().count() == 2 && l.chars().all(|c| c.is_ascii_lowercase()) => Json::Str(l),
            _ => Json::Null,
        };
        audio.push(Json::Obj(vec![
            ("codec".into(), codec),
            ("channels".into(), Json::Int(channels)),
            ("lang".into(), lang),
        ]));
    }
    let ptt = u32(&d, 0xC8)? * SECTOR;
    let (count, end) = (u16(&d, ptt)?, u32(&d, ptt + 4)?);
    let mut offs = vec![];
    for k in 0..count {
        offs.push(u32(&d, ptt + 8 + 4 * k)?);
    }
    offs.push(end + 1);
    let mut ptts = vec![];
    for w in offs.windows(2) {
        let mut one = vec![];
        let mut o = w[0];
        while o < w[1] {
            one.push((u16(&d, ptt + o)?, u16(&d, ptt + o + 2)?));
            o += 4;
        }
        ptts.push(one);
    }
    let pgci = u32(&d, 0xCC)? * SECTOR;
    let mut pgcs = vec![];
    for k in 0..u16(&d, pgci)? {
        let p = pgci + u32(&d, pgci + 8 + 8 * k + 4)?;
        let (programs, cells) = (at(&d, p + 2)?, at(&d, p + 3)?);
        let pmap = u16(&d, p + 0xE6)?;
        let play = u16(&d, p + 0xE8)?;
        let mut entry = vec![];
        for j in 0..programs {
            entry.push(at(&d, p + pmap + j)?);
        }
        let mut cl = vec![];
        for j in 0..cells {
            let c = p + play + 24 * j;
            let (frames, rate) = frames_of(slice(&d, c + 4, c + 8))?;
            let mode = at(&d, c)? >> 6;
            let angle = (at(&d, c)? >> 4) & 3 == 1;
            cl.push(Cell {
                mode,
                angle,
                frames,
                rate,
                first: u32(&d, c + 8)?,
                last: u32(&d, c + 20)?,
            });
        }
        pgcs.push(Pgc { entry, cells: cl });
    }
    Ok(Vts {
        standard,
        aspect,
        audio: Json::Arr(audio),
        ptt: ptts,
        pgcs,
    })
}

/// read_disc(path): the disc's titles as players number them
pub fn read_disc(path: &str) -> Result<Vec<Json>> {
    let src = open_disc(path)?;
    // the entry of each title in the video manager's IFO
    let entries = ifo(&src, "VIDEO_TS.IFO", |vmg, name| {
        if vmg.get(..12) != Some(b"DVDVIDEO-VMG") {
            return bad_ifo(format!("{name} is not a video manager's IFO"));
        }
        let tt = u32(vmg, 0xC4)? * SECTOR;
        let out: Vec<Vec<u8>> = (0..u16(vmg, tt)?).map(|k| slice(vmg, tt + 8 + 12 * k, tt + 20 + 12 * k).to_vec()).collect();
        for e in &out {
            at(e, 7)?;
        }
        Ok(out)
    })?;
    let mut sets: Vec<(i64, Vts)> = vec![];
    let mut out = vec![];
    for (k, e) in entries.iter().enumerate() {
        let k = k as i64;
        let (vtsn, ttn) = (at(e, 6)?, at(e, 7)?);
        if !sets.iter().any(|(n, _)| *n == vtsn) {
            let v = vts(&src, vtsn)?;
            sets.push((vtsn, v));
        }
        let vts = &sets.iter().find(|(n, _)| *n == vtsn).unwrap().1;
        if !(1 <= ttn && ttn as usize <= vts.ptt.len()) {
            return bad_ifo(format!("title {}: no chapters in VTS {vtsn}", k + 1));
        }
        let mut cells: Vec<Cell> = vec![];
        let mut starts: Vec<((i64, i64), i64)> = vec![];
        let mut chapters: Vec<i64> = vec![];
        let mut seen: Vec<i64> = vec![];
        for &(pgcn, pgn) in &vts.ptt[ttn as usize - 1] {
            if !(1 <= pgcn && pgcn as usize <= vts.pgcs.len()) {
                continue;
            }
            let pgc = &vts.pgcs[pgcn as usize - 1];
            if !seen.contains(&pgcn) {
                seen.push(pgcn);
                for (j, c) in pgc.cells.iter().enumerate() {
                    if c.angle && c.mode != 1 {
                        continue;
                    }
                    let sum: i64 = cells.iter().map(|x| x.frames).sum();
                    let key = (pgcn, j as i64 + 1);
                    match starts.iter_mut().find(|(k, _)| *k == key) {
                        Some(item) => item.1 = sum,
                        None => starts.push((key, sum)),
                    }
                    cells.push(c.clone());
                }
            }
            if 1 <= pgn && pgn as usize <= pgc.entry.len() {
                let key = (pgcn, pgc.entry[pgn as usize - 1]);
                if let Some((_, at)) = starts.iter().find(|(k, _)| *k == key) {
                    chapters.push(*at);
                }
            }
        }
        let rate = cells.first().map_or(30, |c| c.rate);
        let mut ranges: Vec<[i64; 2]> = vec![];
        for c in &cells {
            match ranges.last_mut() {
                Some(r) if c.first == r[1] + 1 => r[1] = c.last,
                _ => ranges.push([c.first, c.last]),
            }
        }
        chapters.sort();
        chapters.dedup();
        if chapters.is_empty() {
            chapters.push(0);
        }
        let total: i64 = cells.iter().map(|c| c.frames).sum();
        out.push(Json::Obj(vec![
            ("number".into(), Json::Int(k + 1)),
            ("vts".into(), Json::Int(vtsn)),
            ("angles".into(), Json::Int(at(e, 1)?)),
            (
                "chapters".into(),
                Json::Arr(
                    chapters
                        .iter()
                        .map(|&f| Json::Float(round_to(seconds_of(f, rate), 3)))
                        .collect(),
                ),
            ),
            (
                "duration".into(),
                Json::Float(round_to(seconds_of(total, rate), 3)),
            ),
            ("standard".into(), Json::str(vts.standard)),
            ("aspect".into(), Json::str(vts.aspect)),
            ("audio".into(), vts.audio.clone()),
            (
                "ranges".into(),
                Json::Arr(
                    ranges
                        .iter()
                        .map(|r| Json::Arr(vec![Json::Int(r[0]), Json::Int(r[1])]))
                        .collect(),
                ),
            ),
            (
                "bytes".into(),
                Json::Int(ranges.iter().map(|r| (r[1] - r[0] + 1) * SECTOR).sum()),
            ),
        ]));
    }
    Ok(out)
}

/// title[key] of a title given as JSON
fn field<'j>(title: &'j Json, key: &str) -> Result<&'j Json> {
    title.get(key).ok_or_else(|| PyErr {
        kind: "KeyError".into(),
        message: repr_str(key),
    })
}

fn int(v: &Json) -> Result<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        Json::Bool(b) => Ok(*b as i64),
        other => raise("TypeError", format!("unsupported type {}", other.class())),
    }
}

/// copy_title(path, title, dest, progress): the title's sectors written to
/// dest (through dest.part)
pub fn copy_title(
    path: &str,
    title: &Json,
    dest: &str,
    progress: &mut dyn FnMut(i64, &Json),
) -> Result<String> {
    let src = open_disc(path)?;
    let vtsn = int(field(title, "vts")?)?;
    let mut parts: Vec<(String, i64)> = vec![];
    let mut n = 1;
    while src.has(&format!("VTS_{vtsn:02}_{n}.VOB")) {
        let name = format!("VTS_{vtsn:02}_{n}.VOB");
        let size = src.size(&name)?.div_euclid(SECTOR);
        parts.push((name, size));
        n += 1;
    }
    let total: i64 = parts.iter().map(|p| p.1).sum();
    let mut done = 0i64;
    let tmp = format!("{dest}.part");
    let mut out = std::fs::File::create(&tmp).map_err(|e| crate::pypath::os_error(&e, &tmp))?;
    let ranges = field(title, "ranges")?.as_arr().cloned().unwrap_or_default();
    for r in ranges {
        let r = r.as_arr().cloned().unwrap_or_default();
        let (first, last) = (int(&r[0])?, int(&r[1])?);
        if last >= total {
            return bad_ifo(format!(
                "title {}: its cells go past the end of the title set's VOBs (sector {last} of {total})",
                field(title, "number")?.to_str()
            ));
        }
        let mut sector = first;
        while sector <= last {
            let mut base = 0;
            let mut which = 0;
            for (i, (_, size)) in parts.iter().enumerate() {
                which = i;
                if sector < base + size {
                    break;
                }
                base += size;
            }
            let (name, size) = &parts[which];
            let n = (last + 1).min(base + size) - sector;
            let mut k = 0;
            while k < n {
                let step = (n - k).min(8192);
                let data = src.read(name, (sector - base + k) * SECTOR, Some(step * SECTOR))?;
                use std::io::Write;
                out.write_all(&data)
                    .map_err(|e| crate::pypath::os_error(&e, &tmp))?;
                k += step;
                done += step;
                progress(done * SECTOR, field(title, "bytes")?);
            }
            sector += n;
        }
    }
    drop(out);
    pyos::replace(&tmp, dest)?;
    Ok(dest.to_string())
}

// -- into a project ------------------------------------------------------------------

/// disc_label(path): an image's ISO 9660 volume name, else the folder's
/// name
pub fn disc_label(path: &str) -> Result<String> {
    let path = full_path(path);
    if pyos::isfile(&path) {
        let mut f = open_rb(&path)?;
        let d = read_at(&mut f, 16 * SECTOR as u64, SECTOR as u64)?;
        if slice(&d, 1, 6) == b"CD001" {
            let name = ascii(slice(&d, 40, 72));
            let name = crate::unicode::strip(&name);
            if !name.is_empty() {
                return Ok(name.to_string());
            }
        }
        return Ok(splitext(&basename(&path)).0);
    }
    let path = if upper(&basename(&path)) == "VIDEO_TS" {
        dirname(&path)
    } else {
        path
    };
    let b = basename(&path);
    Ok(if b.is_empty() { "DISC".into() } else { b })
}

/// What import_titles asks of the computer: tools.find, a program's
/// standard output (subprocess.run(cmd, text=True).stdout), encode.probe,
/// encode.longest_gop and encode.dvd_compliance (the disc as {"label",
/// "standard", "aspect", "target", "first_play"}).
pub trait Host {
    fn find(&self, name: &str) -> Result<String>;
    fn run(&self, cmd: &[String]) -> Result<String>;
    fn probe(&self, path: &str) -> Result<Json>;
    fn longest_gop(&self, path: &str) -> Result<Json>;
    fn dvd_compliance(&self, info: &Json, disc: &Json) -> Result<Json>;
}

/// _stream_ids(path): the audio streams' MPEG ids as ffprobe numbers them
pub fn stream_ids(path: &str, host: &dyn Host) -> Result<Vec<String>> {
    let mut cmd = vec![host.find("ffprobe")?];
    for a in [
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=id",
        "-of",
        "csv=p=0",
    ] {
        cmd.push(a.to_string());
    }
    cmd.push(path.to_string());
    let out = host.run(&cmd)?;
    let mut ids = vec![];
    for line in crate::chapterfile::splitlines(&out) {
        let s = crate::unicode::strip(&line);
        if !s.is_empty() {
            let mut l = String::new();
            for c in s.chars() {
                crate::unicode::push_lower(c, &mut l);
            }
            ids.push(l);
        }
    }
    Ok(ids)
}

fn audio_id(codec: &Json) -> Option<i64> {
    match codec.as_str()? {
        "ac3" => Some(0x80),
        "dts" => Some(0x88),
        "lpcm" => Some(0xA0),
        "mp2" => Some(0x1C0),
        _ => None,
    }
}

fn setdefault(items: &mut Json, key: &str, value: Json) -> Result<Json> {
    match items {
        Json::Obj(v) => {
            if let Some((_, x)) = v.iter().find(|(k, _)| k == key) {
                return Ok(x.clone());
            }
            v.push((key.to_string(), value.clone()));
            Ok(value)
        }
        other => crate::usertemplates::no_attr(other, "setdefault"),
    }
}

fn get_mut<'j>(items: &'j mut Json, key: &str) -> &'j mut Json {
    match items {
        Json::Obj(v) => &mut v.iter_mut().find(|(k, _)| k == key).unwrap().1,
        _ => unreachable!(),
    }
}

/// re.sub(r"[^\w.\- ()぀-ヿ一-鿿]", "_", s).strip(" ._") or "disc"
pub(crate) fn stem_of(s: &str) -> String {
    let kept: String = s
        .chars()
        .map(|c| {
            if crate::unicode::word(c)
                || ".- ()".contains(c)
                || ('\u{3040}'..='\u{30ff}').contains(&c)
                || ('\u{4e00}'..='\u{9fff}').contains(&c)
            {
                c
            } else {
                '_'
            }
        })
        .collect();
    let t = kept.trim_matches(|c| c == ' ' || c == '.' || c == '_');
    if t.is_empty() {
        "disc".into()
    } else {
        t.to_string()
    }
}

fn free_id(number: i64, ids: &[Json]) -> String {
    let (mut tid, mut k) = (format!("t{number}"), 2);
    while ids.iter().any(|x| x.as_str() == Some(tid.as_str())) {
        tid = format!("disc_t{number}") + &if k == 2 { String::new() } else { format!("_{k}") };
        k += 1;
    }
    tid
}

/// _folder(path, made): made with what is missing above it, each folder made noted
fn make_folder(path: &str, made: &mut Vec<String>) -> Result<()> {
    if !pyos::isdir(path) {
        make_folder(&crate::pypath::dirname(path), made)?;
        std::fs::create_dir(path).map_err(|e| crate::pypath::os_error(&e, path))?;
        made.push(path.to_string());
    }
    Ok(())
}

/// take_back(made): what an import put on the disk removed (its files, and
/// the folders that are empty then): the project does not name it
pub fn take_back(made: &[String]) {
    for p in made.iter().rev() {
        if pyos::isdir(p) {
            let _ = std::fs::remove_dir(p);
        } else {
            let _ = std::fs::remove_file(p);
            let _ = std::fs::remove_file(format!("{p}.part"));
        }
    }
}

/// added_to(now, data, report): the titles import_titles added to `data`
/// added to the project as it is `now`: somebody else changed it while they
/// were copied (§517)
pub fn added_to(now: &Json, data: &Json, report: &mut Json) -> Result<Json> {
    let mut now = now.clone();
    let notes = report.get("titles").and_then(Json::as_arr).cloned().unwrap_or_default();
    let all = data.get("titles").and_then(Json::as_arr).cloned().unwrap_or_default();
    let mut added = all[all.len().saturating_sub(notes.len())..].to_vec();
    setdefault(&mut now, "version", Json::Int(1))?;
    setdefault(&mut now, "disc", Json::Obj(vec![]))?;
    let titles = setdefault(&mut now, "titles", Json::Arr(vec![]))?;
    setdefault(&mut now, "menus", Json::Arr(vec![]))?;
    for key in ["standard", "aspect", "label", "target"] {
        let v = data.get("disc").and_then(|d| d.get(key)).cloned().unwrap_or(Json::Null);
        setdefault(get_mut(&mut now, "disc"), key, v)?;
    }
    let mut ids: Vec<Json> = vec![];
    for t in crate::usertemplates::iterate(&titles)? {
        ids.push(crate::usertemplates::get_or(&t, "id", Json::Null)?);
    }
    let mut noted = vec![];
    for (t, note) in added.iter_mut().zip(notes) {
        let id = Json::Str(free_id(int(field(&note, "number")?)?, &ids));
        ids.push(id.clone());
        let mut note = note;
        for x in [t, &mut note] {
            if let Json::Obj(items) = x {
                json::set(items, "id", id.clone());
            }
        }
        noted.push(note);
    }
    for i in 0..added.len().saturating_sub(1) {
        let next = field(&added[i + 1], "id")?.to_str();
        if let Json::Obj(items) = &mut added[i] {
            json::set(items, "end_action", Json::Str(format!("title:{next}")));
        }
    }
    let first = added.first().and_then(|t| t.get("id")).map_or_else(String::new, Json::to_str);
    if let Json::Arr(list) = get_mut(&mut now, "titles") {
        list.extend(added);
    }
    let disc = get_mut(&mut now, "disc");
    if !disc.get("first_play").is_some_and(Json::truthy) {
        if let Json::Obj(items) = disc {
            json::set(items, "first_play", Json::Str(format!("title:{first}")));
        }
    }
    if let Json::Obj(items) = report {
        json::set(items, "titles", Json::Arr(noted));
    }
    Ok(now)
}

/// import_titles(disc_path, data, project_dir, numbers, write, progress):
/// (the project with the disc's titles added, the report). One that fails
/// or is stopped takes back what it copied; `made`: what it made, for a
/// caller that fails later.
#[allow(clippy::too_many_arguments)]
pub fn import_titles(
    disc_path: &str,
    data: &Json,
    project_dir: &str,
    numbers: &Json,
    write: bool,
    progress: &mut dyn FnMut(i64, &Json),
    host: &dyn Host,
    made: &mut Vec<String>,
) -> Result<(Json, Json)> {
    let r = import_all(disc_path, data, project_dir, numbers, write, progress, host, made);
    if r.is_err() {
        take_back(made);
    }
    r
}

#[allow(clippy::too_many_arguments)]
fn import_all(
    disc_path: &str,
    data: &Json,
    project_dir: &str,
    numbers: &Json,
    write: bool,
    progress: &mut dyn FnMut(i64, &Json),
    host: &dyn Host,
    made: &mut Vec<String>,
) -> Result<(Json, Json)> {
    let mut found = read_disc(disc_path)?;
    if found.is_empty() {
        return oncemore(
            "OncemoreError",
            "the disc has no titles",
            vec![("code", Json::str("disc_no_titles"))],
        );
    }
    if numbers.truthy() {
        let numbers = crate::usertemplates::iterate(numbers)?;
        let count = found.len() as i64;
        for n in &numbers {
            let v = int(n)?;
            if !(1 <= v && v <= count) {
                return oncemore(
                    "OncemoreError",
                    format!("no title {} on the disc (it has {count})", n.to_str()),
                    vec![
                        ("code", Json::str("disc_no_title")),
                        (
                            "params",
                            Json::Obj(vec![("n".into(), n.clone()), ("count".into(), Json::Int(count))]),
                        ),
                    ],
                );
            }
        }
        found.retain(|t| numbers.iter().any(|n| json::py_eq(n, t.get("number").unwrap())));
    }
    let mut data = data.clone();
    setdefault(&mut data, "disc", Json::Obj(vec![]))?;
    let label = disc_label(disc_path)?;
    {
        let disc = get_mut(&mut data, "disc");
        setdefault(disc, "standard", found[0].get("standard").unwrap().clone())?;
        setdefault(disc, "aspect", found[0].get("aspect").unwrap().clone())?;
        setdefault(disc, "label", Json::Str(crate::build::normalize_label(&label)))?;
        let bytes: i64 = found
            .iter()
            .map(|t| t.get("bytes").and_then(|b| int(b).ok()).unwrap_or(0))
            .sum();
        setdefault(
            disc,
            "target",
            Json::str(if bytes < 2_295_104 * 2048 { "DVD5" } else { "DVD9" }),
        )?;
    }
    setdefault(&mut data, "version", Json::Int(1))?;
    let titles = setdefault(&mut data, "titles", Json::Arr(vec![]))?;
    setdefault(&mut data, "menus", Json::Arr(vec![]))?;
    let mut ids: Vec<Json> = vec![];
    for t in crate::usertemplates::iterate(&titles)? {
        ids.push(crate::usertemplates::get_or(&t, "id", Json::Null)?);
    }
    let folder = join(&join(project_dir, "media"), &stem_of(&label));
    let mut report_titles = vec![];
    let report_folder = relpath(&folder, project_dir);
    let disc = get_mut(&mut data, "disc").clone();
    let mut added: Vec<Json> = vec![];
    if write {
        let bytes = found.iter().map(|t| t.get("bytes").and_then(|b| int(b).ok()).unwrap_or(0)).sum();
        crate::space::check_here(project_dir, bytes, "the disc's titles")?;
    }
    for t in &found {
        let number = int(t.get("number").unwrap())?;
        let tid = free_id(number, &ids);
        ids.push(Json::Str(tid.clone()));
        let mut name = format!("title-{number:02}.vob");
        let mut n = 2;
        while pyos::exists(&join(&folder, &name)) {
            name = format!("title-{number:02}-{n}.vob");
            n += 1;
        }
        let rel = relpath(&join(&folder, &name), project_dir);
        let chapters = t.get("chapters").unwrap().clone();
        let mut entry = vec![
            ("id".to_string(), Json::Str(tid.clone())),
            ("name".to_string(), Json::Str(format!("Title {number}"))),
            ("source".to_string(), Json::Str(rel.clone())),
            ("chapters".to_string(), chapters.clone()),
        ];
        let aspect = t.get("aspect").unwrap().clone();
        let disc_aspect = disc.get("aspect").cloned().unwrap_or(Json::Null);
        if !json::py_eq(&aspect, &disc_aspect) {
            entry.push(("aspect".into(), aspect.clone()));
        }
        let audio = t.get("audio").unwrap().as_arr().cloned().unwrap_or_default();
        let mut note = vec![
            ("number".to_string(), Json::Int(number)),
            ("id".to_string(), Json::Str(tid.clone())),
            ("source".to_string(), Json::Str(rel.clone())),
            (
                "chapters".to_string(),
                Json::Int(chapters.as_arr().map_or(0, |c| c.len() as i64)),
            ),
            ("duration".to_string(), t.get("duration").unwrap().clone()),
            ("bytes".to_string(), t.get("bytes").unwrap().clone()),
            ("audio".to_string(), Json::Arr(audio.clone())),
            ("angles".to_string(), t.get("angles").unwrap().clone()),
        ];
        let first = audio
            .first()
            .and_then(|a| a.get("codec"))
            .cloned()
            .unwrap_or(Json::Null);
        match first.as_str() {
            Some("ac3") => entry.push((
                "audio".into(),
                Json::Obj(vec![
                    ("codec".into(), Json::str("ac3")),
                    ("passthrough".into(), Json::Bool(true)),
                ]),
            )),
            Some("dts") => entry.push((
                "audio".into(),
                Json::Obj(vec![("codec".into(), Json::str("dts"))]),
            )),
            Some("lpcm") => entry.push((
                "audio".into(),
                Json::Obj(vec![("codec".into(), Json::str("lpcm"))]),
            )),
            _ => {}
        }
        if write {
            make_folder(&folder, made)?;
            let full = join(project_dir, &rel);
            made.push(full.clone());
            copy_title(disc_path, t, &full, progress)?;
            let ffids = stream_ids(&full, host)?;
            if audio.len() > 1 {
                let mut tracks = vec![];
                for (j, a) in audio.iter().enumerate() {
                    let want = audio_id(a.get("codec").unwrap_or(&Json::Null))
                        .map(|w| format!("0x{:x}", w + j as i64));
                    let stream = match want.as_ref().and_then(|w| ffids.iter().position(|x| x == w)) {
                        Some(i) => i as i64,
                        None => j as i64,
                    };
                    let mut tr = vec![
                        ("source".to_string(), Json::Str(rel.clone())),
                        ("stream".to_string(), Json::Int(stream)),
                    ];
                    if let Some(l) = a.get("lang").filter(|l| l.truthy()) {
                        tr.push(("lang".into(), l.clone()));
                    }
                    tracks.push(Json::Obj(tr));
                }
                entry.push(("audio_tracks".into(), Json::Arr(tracks)));
            }
            let mut info = match host.probe(&full)? {
                Json::Obj(items) => items,
                _ => vec![],
            };
            let gop = host.longest_gop(&full)?;
            json::set(&mut info, "gop", gop);
            let get = |k: &str| disc.get(k).cloned().unwrap_or(Json::Null);
            let probe_disc = Json::Obj(vec![
                ("label".into(), get("label")),
                ("standard".into(), get("standard")),
                (
                    "aspect".into(),
                    entry
                        .iter()
                        .find(|(k, _)| k == "aspect")
                        .map_or(get("aspect"), |(_, v)| v.clone()),
                ),
                ("target".into(), get("target")),
                ("first_play".into(), Json::str("")),
            ]);
            let why = host.dvd_compliance(&Json::Obj(info), &probe_disc)?;
            if why.truthy() {
                note.push(("encoded".into(), why));
            } else {
                entry.push(("transcode".into(), Json::Bool(false)));
            }
        }
        added.push(Json::Obj(entry));
        report_titles.push(Json::Obj(note));
    }
    for i in 0..added.len().saturating_sub(1) {
        let next = added[i + 1].get("id").unwrap().to_str();
        setdefault(&mut added[i], "end_action", Json::Str(format!("title:{next}")))?;
    }
    let first_id = added[0].get("id").unwrap().to_str();
    match get_mut(&mut data, "titles") {
        Json::Arr(list) => list.extend(added),
        other => return crate::usertemplates::no_attr(other, "extend"),
    }
    let disc = get_mut(&mut data, "disc");
    if !disc.get("first_play").is_some_and(Json::truthy) {
        if let Json::Obj(items) = disc {
            json::set(items, "first_play", Json::Str(format!("title:{first_id}")));
        }
    }
    let report = Json::Obj(vec![
        ("disc".into(), Json::Str(label)),
        ("titles".into(), Json::Arr(report_titles)),
        ("folder".into(), Json::Str(report_folder)),
    ]);
    Ok((data, report))
}
