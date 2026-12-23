//! oncemore.fontcheck: which characters face 0 of a TrueType/OpenType
//! font (or collection) can draw, from its cmap (formats 4 and 12), with
//! struct's errors where the file is short (step 4, DECISIONS §402).

use crate::errors::{raise, Result};

const UNICODE_SUBTABLES: [(u32, u32); 8] = [(3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 2), (0, 1), (0, 0)];

fn font_error<T>(m: &str) -> Result<T> {
    raise("FontError", m)
}

/// struct.unpack_from of `size` bytes at `o`
fn at(data: &[u8], o: usize, size: usize) -> Result<&[u8]> {
    if o + size > data.len() {
        return raise(
            "error",
            format!(
                "unpack_from requires a buffer of at least {} bytes for unpacking {size} bytes at offset {o} \
                 (actual buffer size is {})",
                o + size,
                data.len()
            ),
        );
    }
    Ok(&data[o..o + size])
}

fn u16_(data: &[u8], o: usize) -> Result<u32> {
    let b = at(data, o, 2)?;
    Ok((b[0] as u32) << 8 | b[1] as u32)
}

fn u32_(data: &[u8], o: usize) -> Result<u32> {
    let b = at(data, o, 4)?;
    Ok(u32::from_be_bytes([b[0], b[1], b[2], b[3]]))
}

/// n big-endian u16 at o (checked as one unpack_from)
fn u16s(data: &[u8], o: usize, n: usize) -> Result<Vec<u32>> {
    let b = at(data, o, 2 * n)?;
    Ok(b.chunks(2).map(|c| (c[0] as u32) << 8 | c[1] as u32).collect())
}

pub fn table_dir(data: &[u8], offset: usize) -> Result<Vec<([u8; 4], (u32, u32))>> {
    let magic = &data[offset.min(data.len())..(offset + 4).min(data.len())];
    if !matches!(magic, b"\x00\x01\x00\x00" | b"OTTO" | b"true") {
        return font_error("not a TrueType/OpenType font");
    }
    let num = u16_(data, offset + 4)? as usize;
    let mut tables: Vec<([u8; 4], (u32, u32))> = vec![];
    for i in 0..num {
        let b = at(data, offset + 12 + 16 * i, 16)?;
        let tag = [b[0], b[1], b[2], b[3]];
        let off = u32::from_be_bytes([b[8], b[9], b[10], b[11]]);
        let len = u32::from_be_bytes([b[12], b[13], b[14], b[15]]);
        match tables.iter_mut().find(|(t, _)| *t == tag) {
            Some(item) => item.1 = (off, len),
            None => tables.push((tag, (off, len))),
        }
    }
    Ok(tables)
}

/// Codepoint ranges [(start, end)], inclusive, sorted.
#[derive(Debug, Clone)]
pub struct Coverage {
    pub ranges: Vec<(u32, u32)>,
}

impl Coverage {
    pub fn new(mut ranges: Vec<(u32, u32)>) -> Coverage {
        ranges.sort();
        Coverage { ranges }
    }

    /// cp in coverage: the binary search Python's does, overlaps and all
    pub fn contains(&self, cp: u32) -> bool {
        let (mut lo, mut hi) = (0, self.ranges.len());
        while lo < hi {
            let mid = (lo + hi) / 2;
            let (s, e) = self.ranges[mid];
            if cp < s {
                hi = mid;
            } else if cp > e {
                lo = mid + 1;
            } else {
                return true;
            }
        }
        false
    }
}

fn runs(s: u32, e: u32, ok: impl Fn(u32) -> Result<bool>, out: &mut Vec<(u32, u32)>) -> Result<()> {
    let mut run = None;
    for cp in s..=e {
        let good = ok(cp)?;
        if good && run.is_none() {
            run = Some(cp);
        } else if !good {
            if let Some(r) = run.take() {
                out.push((r, cp - 1));
            }
        }
    }
    if let Some(r) = run {
        out.push((r, e));
    }
    Ok(())
}

fn format4(data: &[u8], off: usize) -> Result<Vec<(u32, u32)>> {
    let seg2 = u16_(data, off + 6)? as usize;
    let n = seg2 / 2;
    let ends = u16s(data, off + 14, n)?;
    let starts = u16s(data, off + 16 + seg2, n)?;
    let deltas: Vec<i64> = u16s(data, off + 16 + 2 * seg2, n)?.into_iter().map(|d| d as u16 as i16 as i64).collect();
    let ro_base = off + 16 + 3 * seg2;
    let ro = u16s(data, ro_base, n)?;
    let mut ranges = vec![];
    for i in 0..n {
        let (s, e) = (starts[i], ends[i]);
        if s == 0xffff {
            continue;
        }
        if s > e {
            continue;
        }
        if ro[i] == 0 {
            runs(s, e, |cp| Ok((cp as i64 + deltas[i]) & 0xffff != 0), &mut ranges)?;
        } else {
            runs(
                s,
                e,
                |cp| {
                    let gpos = ro_base + 2 * i + ro[i] as usize + 2 * (cp - s) as usize;
                    Ok(gpos + 2 <= data.len() && u16_(data, gpos)? != 0)
                },
                &mut ranges,
            )?;
        }
    }
    Ok(ranges)
}

fn format12(data: &[u8], off: usize) -> Result<Vec<(u32, u32)>> {
    let groups = u32_(data, off + 12)? as usize;
    let mut ranges = vec![];
    for i in 0..groups {
        let b = at(data, off + 16 + 12 * i, 12)?;
        let mut s = u32::from_be_bytes([b[0], b[1], b[2], b[3]]) as u64;
        let e = u32::from_be_bytes([b[4], b[5], b[6], b[7]]) as u64;
        let g = u32::from_be_bytes([b[8], b[9], b[10], b[11]]);
        if g == 0 {
            s += 1;
        }
        if s <= e {
            ranges.push((s as u32, e as u32));
        }
    }
    Ok(ranges)
}

/// coverage(path): face 0's coverage
pub fn coverage(path: &str) -> Result<Coverage> {
    let mut f = crate::pypath::open_rb(path)?;
    let data = crate::pypath::read_at(&mut f, 0, u64::MAX)?;
    coverage_of(&data)
}

pub fn coverage_of(data: &[u8]) -> Result<Coverage> {
    let offset = if data.get(..4) == Some(b"ttcf") { u32_(data, 12)? as usize } else { 0 };
    let tables = table_dir(data, offset)?;
    let Some((_, (base, _))) = tables.iter().find(|(t, _)| t == b"cmap") else {
        return font_error("font has no cmap table");
    };
    let base = *base as usize;
    let n = u16_(data, base + 2)? as usize;
    let mut subs: Vec<((u32, u32), usize)> = vec![];
    for i in 0..n {
        let pid = u16_(data, base + 4 + 8 * i)?;
        let eid = u16_(data, base + 4 + 8 * i + 2)?;
        let off = u32_(data, base + 4 + 8 * i + 4)? as usize;
        if !subs.iter().any(|(k, _)| *k == (pid, eid)) {
            subs.push(((pid, eid), base + off));
        }
    }
    for key in UNICODE_SUBTABLES {
        let Some((_, off)) = subs.iter().find(|(k, _)| *k == key) else {
            continue;
        };
        let fmt = u16_(data, *off)?;
        if fmt == 12 {
            return Ok(Coverage::new(format12(data, *off)?));
        }
        if fmt == 4 {
            return Ok(Coverage::new(format4(data, *off)?));
        }
    }
    font_error("font has no Unicode cmap (format 4 or 12)")
}

/// missing(path, text): the characters the font cannot draw, sorted
pub fn missing(path: &str, text: &str) -> Result<Vec<char>> {
    let cov = crate::kept::coverage(path)?;
    let mut out: Vec<char> = text.chars().filter(|&c| !crate::unicode::space(c) && !cov.contains(c as u32)).collect();
    out.sort();
    out.dedup();
    Ok(out)
}
