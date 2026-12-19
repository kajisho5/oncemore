//! oncemore.layerbreak: a dual-layer DVD's layer break, from the chapters
//! of its IFO files (their bytes, read as Python's struct reads them,
//! errors included), a VIDEO_TS folder's IFO files, and an ISO 9660
//! image's VIDEO_TS (step 4, DECISIONS §402).

use crate::errors::{raise, Result};
use crate::json::Json;

pub const SECTOR: i64 = 2048;
pub const ECC: i64 = 16;
pub const LAYER_MAX: i64 = 2_085_856;
pub const SINGLE_LAYER: i64 = 2_295_104;

/// struct.unpack_from(">H" or ">I", b, o)
fn unpack(b: &[u8], o: i64, n: usize) -> Result<u64> {
    let len = b.len() as i64;
    let mut at = o;
    if o < 0 {
        if o + len < 0 {
            return raise("error", format!("offset {o} out of range for {len}-byte buffer"));
        }
        at = o + len;
        if len - at < n as i64 {
            return raise(
                "error",
                format!("not enough data to unpack {n} bytes at offset {o}"),
            );
        }
    } else if o + n as i64 > len {
        return raise(
            "error",
            format!(
                "unpack_from requires a buffer of at least {} bytes for unpacking {n} bytes at offset {o} \
                 (actual buffer size is {len})",
                o + n as i64
            ),
        );
    }
    let at = at as usize;
    Ok(b[at..at + n].iter().fold(0u64, |v, &x| v << 8 | x as u64))
}

fn u16_(b: &[u8], o: i64) -> Result<i64> {
    Ok(unpack(b, o, 2)? as i64)
}

/// _u32 (public for burn.image_kind, step 8b)
pub fn u32_(b: &[u8], o: i64) -> Result<i64> {
    Ok(unpack(b, o, 4)? as i64)
}

/// b[i], negative from the end
fn byte(b: &[u8], i: i64) -> Result<i64> {
    let len = b.len() as i64;
    let k = if i < 0 { i + len } else { i };
    if k < 0 || k >= len {
        return raise("IndexError", "index out of range");
    }
    Ok(b[k as usize] as i64)
}

fn damaged<T>(name: &str, why: impl std::fmt::Display) -> Result<T> {
    raise("OncemoreError", format!("{name} is damaged: {why}"))
}

/// struct.error or IndexError (what the try blocks of §401 catch).
fn past_end(e: &crate::errors::PyErr) -> bool {
    e.kind == "error" || e.kind == "IndexError"
}

/// chapter_cells(ifo, name): [(title, chapter, first sector)]. Program
/// chain, program and cell numbers must be in their tables, and a table
/// that points past the file's end is said to be damaged (§401).
pub fn chapter_cells(ifo: &[u8], name: &str) -> Result<Vec<(i64, i64, i64)>> {
    if ifo.get(..12) != Some(b"DVDVIDEO-VTS") {
        return raise("OncemoreError", format!("{name} is not a titleset IFO"));
    }
    match chapter_cells_of(ifo, name) {
        Err(e) if past_end(&e) => damaged(name, "a table points past the end of the file"),
        other => other,
    }
}

fn chapter_cells_of(ifo: &[u8], name: &str) -> Result<Vec<(i64, i64, i64)>> {
    let ptt = u32_(ifo, 0xC8)? * SECTOR;
    let pgcit = u32_(ifo, 0xCC)? * SECTOR;
    let ntitles = u16_(ifo, ptt)?;
    let end = ptt + u32_(ifo, ptt + 4)? + 1;
    let npgcs = u16_(ifo, pgcit)?;
    let mut offsets = vec![];
    for k in 0..ntitles {
        offsets.push(ptt + u32_(ifo, ptt + 8 + 4 * k)?);
    }
    offsets.push(end);
    let mut out = vec![];
    for ttn in 1..=ntitles {
        let (a, b) = (offsets[ttn as usize - 1], offsets[ttn as usize]);
        let mut ch = 0;
        let mut o = a;
        while o < b - 3 {
            ch += 1;
            let (pgcn, pgn) = (u16_(ifo, o)?, u16_(ifo, o + 2)?);
            let at = format!("title {ttn} chapter {ch}");
            if !(1..=npgcs).contains(&pgcn) {
                return damaged(
                    name,
                    format!("{at} is in program chain {pgcn}, and there are {npgcs} (numbered from 1)"),
                );
            }
            let pgc = pgcit + u32_(ifo, pgcit + 8 + 8 * (pgcn - 1) + 4)?;
            // (a program chain's number of programs and of cells: bytes 2 and 3)
            let (nprograms, ncells) = (byte(ifo, pgc + 2)?, byte(ifo, pgc + 3)?);
            if !(1..=nprograms).contains(&pgn) {
                return damaged(
                    name,
                    format!("{at} is program {pgn} of program chain {pgcn}, which has {nprograms} (numbered from 1)"),
                );
            }
            let cell = byte(ifo, pgc + u16_(ifo, pgc + 0xE6)? + pgn - 1)?;
            if !(1..=ncells).contains(&cell) {
                return damaged(
                    name,
                    format!("{at} starts at cell {cell} of program chain {pgcn}, which has {ncells} (numbered from 1)"),
                );
            }
            let cpb = pgc + u16_(ifo, pgc + 0xE8)? + 24 * (cell - 1);
            out.push((ttn, ch, u32_(ifo, cpb + 8)?));
            o += 4;
        }
    }
    Ok(out)
}

/// The IFO files given: [(name, bytes)].
pub type Ifos = Vec<(String, Vec<u8>)>;

fn find<'a>(ifos: &'a Ifos, name: &str) -> Option<&'a [u8]> {
    ifos.iter().find(|(n, _)| n == name).map(|(_, b)| b.as_slice())
}

/// vts_bases(ifo_bytes): [(titleset, sector)] in the VMG's order.
pub fn vts_bases(ifos: &Ifos) -> Result<Vec<(i64, i64)>> {
    let Some(vmg) = find(ifos, "VIDEO_TS.IFO") else {
        return raise("OncemoreError", "there is no VIDEO_TS.IFO");
    };
    if vmg.get(..12) != Some(b"DVDVIDEO-VMG") {
        return raise("OncemoreError", "VIDEO_TS.IFO is not a DVD-Video IFO");
    }
    let mut starts: Vec<(i64, i64)> = vec![];
    let table = (|| -> Result<()> {
        let tt = u32_(vmg, 0xC4)? * SECTOR;
        for k in 0..u16_(vmg, tt)? {
            let o = tt + 8 + 12 * k;
            // (the value first, then the key: starts[vmg[o + 6]] = _u32(vmg, o + 8))
            let start = u32_(vmg, o + 8)?;
            let vts = byte(vmg, o + 6)?;
            match starts.iter_mut().find(|(v, _)| *v == vts) {
                Some(item) => item.1 = start,
                None => starts.push((vts, start)),
            }
        }
        Ok(())
    })();
    match table {
        Err(e) if past_end(&e) => {
            return damaged("VIDEO_TS.IFO", "its title table goes past the end of the file")
        }
        Err(e) => return Err(e),
        Ok(()) => {}
    }
    let mut out = vec![];
    for (vts, start) in starts {
        let name = format!("VTS_{vts:02}_0.IFO");
        let Some(b) = find(ifos, &name) else {
            return damaged(
                "VIDEO_TS.IFO",
                format!("its title table names titleset {vts}, and there is no {name}"),
            );
        };
        match u32_(b, 0xC4) {
            Ok(v) => out.push((vts, start + v)),
            Err(e) if e.kind == "error" => return damaged(&name, "it is shorter than its header"),
            Err(e) => return Err(e),
        }
    }
    Ok(out)
}

/// chapters(ifo_bytes): [(titleset, title, chapter, sector)] in disc order.
pub fn chapters(ifos: &Ifos) -> Result<Vec<[i64; 4]>> {
    let mut bases = vts_bases(ifos)?;
    bases.sort();
    let mut out = vec![];
    for (vts, base) in bases {
        let name = format!("VTS_{vts:02}_0.IFO");
        let b = find(ifos, &name).expect("vts_bases found it");
        for (ttn, ch, s) in chapter_cells(b, &name)? {
            out.push([vts, ttn, ch, base + s]);
        }
    }
    out.sort_by_key(|c| c[3]);
    Ok(out)
}

/// problem(sector, total).
pub fn problem(sector: i64, total: i64) -> Option<String> {
    if 2 * sector < total {
        return Some("the second layer would hold more than the first".into());
    }
    if sector > LAYER_MAX {
        return Some(format!(
            "the first layer would hold more than a layer of a dual-layer disc ({LAYER_MAX} sectors)"
        ));
    }
    if sector.rem_euclid(ECC) != 0 {
        return Some(format!(
            "sector {sector} is not on an ECC block (a multiple of {ECC})"
        ));
    }
    None
}

pub fn needed(total: i64) -> bool {
    total > SINGLE_LAYER
}

/// pick(chapter_list, total, want, shift_ok): (chapter, sector, shift).
pub fn pick(
    list: &[Vec<Json>],
    total: i64,
    want: Option<&[Json]>,
    shift_ok: bool,
) -> Result<(Json, i64, i64)> {
    let num = |v: &Json| match v {
        Json::Int(i) => Ok(*i),
        _ => raise("NotPorted", "a sector that is not an int"),
    };
    let fits = |s: i64| {
        let shift = if shift_ok { (-s).rem_euclid(ECC) } else { 0 };
        (shift, problem(s + shift, total + shift))
    };
    if let Some(want) = want {
        for c in list {
            if c.len() >= 3
                && c[..3].iter().zip(want).all(|(a, b)| crate::json::py_eq(a, b))
                && want.len() == 3
            {
                let s = num(&c[3])?;
                let (shift, why) = fits(s);
                if let Some(why) = why {
                    return raise("OncemoreError", format!("the layer break cannot go there: {why}"));
                }
                return Ok((Json::Arr(c.clone()), s + shift, shift));
            }
        }
        return raise("OncemoreError", "the layer break chapter is not on the disc");
    }
    for c in list {
        let s = num(&c[3])?;
        let (shift, why) = fits(s);
        if why.is_none() {
            return Ok((Json::Arr(c.clone()), s + shift, shift));
        }
    }
    raise(
        "OncemoreError",
        "no chapter is in the middle part of the disc where the layer break can go",
    )
}

// -- a VIDEO_TS folder, an ISO 9660 image (step 4, DECISIONS §402) ---------------

use crate::pypath::{open_rb, os_error, read_at};

/// read_folder(video_ts): the IFO files of a VIDEO_TS folder
pub fn read_folder(video_ts: &str) -> Result<Ifos> {
    let mut out = vec![];
    let entries = std::fs::read_dir(video_ts).map_err(|e| os_error(&e, video_ts))?;
    for e in entries {
        let n = e
            .map_err(|e| os_error(&e, video_ts))?
            .file_name()
            .to_string_lossy()
            .into_owned();
        if n == "VIDEO_TS.IFO" || n.ends_with("_0.IFO") {
            let path = crate::pypath::join(video_ts, &n);
            let mut f = open_rb(&path)?;
            let data = read_at(&mut f, 0, u64::MAX)?;
            out.push((n, data));
        }
    }
    Ok(out)
}

/// bytes.decode("ascii", "replace")
fn ascii(b: &[u8]) -> String {
    b.iter()
        .map(|&c| if c < 0x80 { c as char } else { '\u{fffd}' })
        .collect()
}

/// str.upper() of an ASCII-or-U+FFFD name
fn upper(s: &str) -> String {
    s.chars().map(|c| c.to_ascii_uppercase()).collect()
}

/// A directory's records: (name bytes, record bytes), or IndexError where
/// Python's generator meets a record too short for its name.
fn records(data: &[u8]) -> Vec<Result<(Vec<u8>, Vec<u8>)>> {
    let mut out = vec![];
    let mut i = 0usize;
    while i < data.len() {
        let n = data[i] as usize;
        if n == 0 {
            i = (i / SECTOR as usize + 1) * SECTOR as usize;
            continue;
        }
        let rec = &data[i..(i + n).min(data.len())];
        if rec.len() < 33 {
            out.push(raise("IndexError", "index out of range"));
            return out;
        }
        let name = rec[33..(33 + rec[32] as usize).min(rec.len())].to_vec();
        out.push(Ok((name, rec.to_vec())));
        i += n;
    }
    out
}

/// _records(f, lba, size): (name, lba, size, is_dir) from the big-endian
/// halves of the fields, one at a time as Python's generator gives them
pub fn records_be(f: &mut std::fs::File, lba: i64, size: i64) -> Result<Vec<Result<(String, i64, i64, bool)>>> {
    let data = read_at(f, (lba * SECTOR) as u64, size as u64)?;
    Ok(records(&data)
        .into_iter()
        .map(|r| {
            let (name, rec) = r?;
            let name = upper(&ascii(name.split(|&c| c == b';').next().unwrap_or(&[])));
            Ok((name, u32_(&rec, 6)?, u32_(&rec, 14)?, byte(&rec, 25)? & 2 != 0))
        })
        .collect())
}

/// iso_video_ts(path): {file name: (first sector, bytes)} of VIDEO_TS; a
/// directory the image is too short for is said to be damaged (§405)
pub fn iso_video_ts(path: &str) -> Result<Vec<(String, (i64, i64))>> {
    match iso_video_ts_(path) {
        Err(e) if past_end(&e) => damaged(path, "its ISO 9660 directory goes past the end of the image"),
        other => other,
    }
}

fn iso_video_ts_(path: &str) -> Result<Vec<(String, (i64, i64))>> {
    let mut f = open_rb(path)?;
    let pvd = read_at(&mut f, 16 * SECTOR as u64, SECTOR as u64)?;
    if pvd.get(..6) != Some(b"\x01CD001") {
        return raise("OncemoreError", format!("{path} has no ISO 9660 volume"));
    }
    let root = &pvd[156.min(pvd.len())..190.min(pvd.len())];
    for r in records_be(&mut f, u32_(root, 6)?, u32_(root, 14)?)? {
        let (name, lba, size, is_dir) = r?;
        if is_dir && name == "VIDEO_TS" {
            let mut out: Vec<(String, (i64, i64))> = vec![];
            for r in records_be(&mut f, lba, size)? {
                let (n, l, s, d) = r?;
                if d {
                    continue;
                }
                match out.iter_mut().find(|(k, _)| *k == n) {
                    Some(item) => item.1 = (l, s),
                    None => out.push((n, (l, s))),
                }
            }
            return Ok(out);
        }
    }
    raise("OncemoreError", format!("{path} has no VIDEO_TS folder"))
}

/// iso_chapters(path): ([(titleset, title, chapter, sector)], sectors)
pub fn iso_chapters(path: &str) -> Result<(Vec<[i64; 4]>, i64)> {
    let files = iso_video_ts(path)?;
    let mut ifos: Ifos = vec![];
    let mut f = open_rb(path)?;
    for (n, (lba, size)) in &files {
        if n == "VIDEO_TS.IFO" || n.ends_with("_0.IFO") {
            let data = read_at(&mut f, (*lba * SECTOR) as u64, *size as u64)?;
            ifos.push((n.clone(), data));
        }
    }
    let Some((_, (at, _))) = files.iter().find(|(n, _)| n == "VIDEO_TS.IFO") else {
        return raise(
            "OncemoreError",
            format!("{path} has no VIDEO_TS.IFO in its VIDEO_TS folder"),
        );
    };
    let found = chapters(&ifos)?;
    let total = std::fs::metadata(path).map_err(|e| os_error(&e, path))?.len() as i64 / SECTOR;
    Ok((
        found.into_iter().map(|[v, t, c, s]| [v, t, c, at + s]).collect(),
        total,
    ))
}

/// batch._iso9660_files(f, directory): {name: (sector, size)} of a
/// top-level directory, from the little-endian halves of the fields
pub fn iso9660_files(f: &mut std::fs::File, directory: &str) -> Result<Vec<(String, (i64, i64))>> {
    // (struct.unpack_from("<I", b, o): the bytes of the big-endian reader reversed)
    let le = |b: &[u8], o: i64| -> Result<i64> {
        let v = unpack(b, o, 4)? as u32;
        Ok(v.swap_bytes() as i64)
    };
    let walk =
        |f: &mut std::fs::File, sector: i64, size: i64| -> Result<Vec<Result<(Vec<u8>, i64, i64, bool)>>> {
            let data = read_at(f, (sector * SECTOR) as u64, size as u64)?;
            Ok(records(&data)
                .into_iter()
                .map(|r| {
                    let (ident, rec) = r?;
                    Ok((ident, le(&rec, 2)?, le(&rec, 10)?, rec[25] & 2 != 0))
                })
                .collect())
        };
    let pvd = read_at(f, 16 * SECTOR as u64, SECTOR as u64)?;
    if pvd.get(..6) != Some(b"\x01CD001") {
        return raise("OncemoreError", "no ISO 9660 volume descriptor in the image");
    }
    let root = &pvd[156.min(pvd.len())..190.min(pvd.len())];
    let mut found = None;
    for r in walk(f, le(root, 2)?, le(root, 10)?)? {
        let (ident, sector, size, is_dir) = r?;
        if is_dir && upper(&ascii(&ident)) == directory {
            found = Some((sector, size));
        }
    }
    let Some((sector, size)) = found else {
        return raise("OncemoreError", format!("no {directory} folder in the image"));
    };
    let mut files: Vec<(String, (i64, i64))> = vec![];
    for r in walk(f, sector, size)? {
        let (ident, sector, size, is_dir) = r?;
        if !is_dir && ident != b"\x00" && ident != b"\x01" {
            let name = upper(ascii(&ident).split(';').next().unwrap_or(""));
            match files.iter_mut().find(|(k, _)| *k == name) {
                Some(item) => item.1 = (sector, size),
                None => files.push((name, (sector, size))),
            }
        }
    }
    Ok(files)
}

/// struct.unpack(fmt, data) of n big-endian fields of `width` bytes
fn unpack_all(data: &[u8], n: usize, width: usize) -> Result<Vec<i64>> {
    if data.len() != n * width {
        return raise(
            "error",
            format!("unpack requires a buffer of {} bytes", n * width),
        );
    }
    Ok(data
        .chunks(width)
        .map(|c| c.iter().fold(0i64, |v, &x| v << 8 | x as i64))
        .collect())
}

/// request.dvd_chapters(image): the chapters of every title in a DVD image,
/// from VIDEO_TS.IFO's title table and each VTS_nn_0.IFO's part-of-title
/// table, through the image's ISO 9660 directory (batch._iso9660_files).
/// A title number must be one of its titleset's titles, a titleset needs
/// its IFO, and tables past the end of the image are damage (§405).
pub fn dvd_chapters(image: &str) -> Result<Vec<i64>> {
    match dvd_chapters_(image) {
        Err(e) if past_end(&e) => raise(
            "OncemoreError",
            format!("{image} is damaged: its directory or IFO tables go past the end of the image"),
        ),
        other => other,
    }
}

fn dvd_chapters_(image: &str) -> Result<Vec<i64>> {
    let mut f = open_rb(image)?;
    let files = iso9660_files(&mut f, "VIDEO_TS")?;
    let mut read = |name: &str, offset: i64, size: i64| -> Result<Vec<u8>> {
        let Some((_, (sector, length))) = files.iter().find(|(k, _)| k == name) else {
            return raise("KeyError", crate::py::repr_str(name));
        };
        if offset + size > *length {
            return raise(
                "OncemoreError",
                format!("{image}: VIDEO_TS/{name} is shorter than its tables say"),
            );
        }
        read_at(&mut f, (sector * SECTOR + offset) as u64, size as u64)
    };
    if !files.iter().any(|(k, _)| k == "VIDEO_TS.IFO") {
        return raise("OncemoreError", format!("{image}: no VIDEO_TS.IFO"));
    }
    let tt = unpack_all(&read("VIDEO_TS.IFO", 0xC4, 4)?, 1, 4)?[0] * SECTOR;
    let count = unpack_all(&read("VIDEO_TS.IFO", tt, 2)?, 1, 2)?[0];
    let mut out = vec![];
    let mut cache: Vec<(String, Vec<i64>)> = vec![];
    for k in 0..count {
        let entry = read("VIDEO_TS.IFO", tt + 8 + 12 * k, 12)?;
        let chapters = unpack_all(entry.get(2..4).unwrap_or(&entry[entry.len().min(2)..]), 1, 2)?[0];
        let vts = byte(&entry, 6)?;
        let vts_ttn = byte(&entry, 7)?;
        let name = format!("VTS_{vts:02}_0.IFO");
        if !files.iter().any(|(n, _)| *n == name) {
            return raise(
                "OncemoreError",
                format!(
                    "{image} is damaged: title {} is in titleset {vts}, and there is no VIDEO_TS/{name}",
                    k + 1
                ),
            );
        }
        if !cache.iter().any(|(n, _)| *n == name) {
            let ptt = unpack_all(&read(&name, 0xC8, 4)?, 1, 4)?[0] * SECTOR;
            let head = read(&name, ptt, 8)?;
            if head.len() != 8 {
                return raise("error", "unpack requires a buffer of 8 bytes");
            }
            let n = (head[0] as i64) << 8 | head[1] as i64;
            let end = unpack_all(&head[4..8], 1, 4)?[0];
            let offsets = unpack_all(&read(&name, ptt + 8, 4 * n)?, n as usize, 4)?;
            let parts = (0..n as usize)
                .map(|j| {
                    let next = if j + 1 < n as usize {
                        offsets[j + 1]
                    } else {
                        end + 1
                    };
                    (next - offsets[j]).div_euclid(4)
                })
                .collect();
            cache.push((name.clone(), parts));
        }
        let list = &cache.iter().find(|(n, _)| *n == name).unwrap().1;
        let titles = list.len() as i64;
        if !(1 <= vts_ttn && vts_ttn <= titles) {
            return raise(
                "OncemoreError",
                format!(
                    "{image} is damaged: title {} is title {vts_ttn} of {name}, which has {titles} (numbered from 1)",
                    k + 1
                ),
            );
        }
        let at = vts_ttn - 1;
        let parts = list[at as usize];
        if parts != chapters {
            return raise(
                "OncemoreError",
                format!(
                    "{image}: title {} has {chapters} chapters in VIDEO_TS.IFO and {parts} in {name}",
                    k + 1
                ),
            );
        }
        out.push(parts);
    }
    Ok(out)
}
