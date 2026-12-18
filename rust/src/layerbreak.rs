//! oncemore.layerbreak: a dual-layer DVD's layer break, from the chapters
//! of its IFO files (their bytes, read as Python's struct reads them,
//! errors included). Reading an ISO image is not ported.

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

fn u32_(b: &[u8], o: i64) -> Result<i64> {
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
