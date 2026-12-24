//! oncemore.fontfaces: face 0 of a TrueType/OpenType font (or collection)
//! read as the Python reads it (its names, style, advances and kerning
//! from the name, head, OS/2, hhea, hmtx, cmap, kern and GPOS tables), and
//! the faces of a family found beside it and through fc-list (step 5,
//! DECISIONS §406).
//!
//! fc-list is a program: the caller runs it and hands its output in
//! (`Fc`), as the earlier steps keep programs out of the crate. The
//! Python caches fonts and families per process, and reads them again
//! when a file or the font's folder changes (its modification time or
//! size, §408); here a family is looked up afresh each call, which gives
//! the same answers.

use std::cell::{OnceCell, RefCell};
use std::collections::HashMap;

use crate::errors::{raise, PyErr, Result};
use crate::{codecs, fontcheck, pypath, unicode};

pub const FONT_EXTS: [&str; 3] = [".ttf", ".otf", ".ttc"];

/// struct.unpack_from(fmt, d, o) of `size` bytes: the bytes, or struct.error
/// with Python's words (a negative offset counts from the end, as Python's does).
pub fn unpack_from(d: &[u8], o: i64, size: usize) -> Result<&[u8]> {
    let len = d.len() as i64;
    let mut at = o;
    if o < 0 {
        if o + len < 0 {
            return raise("error", format!("offset {o} out of range for {len}-byte buffer"));
        }
        at = o + len;
        if len - at < size as i64 {
            return raise("error", format!("not enough data to unpack {size} bytes at offset {o}"));
        }
    } else if len - at < size as i64 {
        return raise(
            "error",
            format!(
                "unpack_from requires a buffer of at least {} bytes for unpacking {size} bytes at offset {o} \
                 (actual buffer size is {len})",
                o + size as i64
            ),
        );
    }
    Ok(&d[at as usize..at as usize + size])
}

fn u16_(d: &[u8], o: i64) -> Result<i64> {
    let b = unpack_from(d, o, 2)?;
    Ok(u16::from_be_bytes([b[0], b[1]]) as i64)
}

fn i16_(d: &[u8], o: i64) -> Result<i64> {
    let b = unpack_from(d, o, 2)?;
    Ok(i16::from_be_bytes([b[0], b[1]]) as i64)
}

fn u32_(d: &[u8], o: i64) -> Result<i64> {
    let b = unpack_from(d, o, 4)?;
    Ok(u32::from_be_bytes([b[0], b[1], b[2], b[3]]) as i64)
}

/// n big-endian u16 at o, read as one unpack_from
fn u16s(d: &[u8], o: i64, n: usize) -> Result<Vec<i64>> {
    let b = unpack_from(d, o, 2 * n)?;
    Ok(b.chunks(2).map(|c| u16::from_be_bytes([c[0], c[1]]) as i64).collect())
}

fn font_error<T>(m: impl Into<String>) -> Result<T> {
    raise("FontError", m)
}

fn is_struct(e: &PyErr) -> bool {
    e.kind == "error"
}

/// Face 0 of a font file: its names, style, advances and kerning.
#[derive(Clone, Debug)]
pub struct Font {
    pub path: String,
    pub data: std::sync::Arc<Vec<u8>>,
    tables: Vec<([u8; 4], i64)>,
    pub upem: i64,
    pub weight: i64,
    pub italic: bool,
    pub bold: bool,
    pub family: String,
    pub subfamily: String,
    /// what the Python keeps once worked out (`functools.cached_property`
    /// and the per-font dicts): only results, never errors, as there
    cache: Cache,
}

#[derive(Clone, Debug, Default)]
struct Cache {
    cmap: OnceCell<i64>,
    subtables: OnceCell<Subtables>,
    kern_table: OnceCell<HashMap<(i64, i64), i64>>,
    glyphs: RefCell<HashMap<char, i64>>,
    advances: RefCell<HashMap<i64, i64>>,
    kerns: RefCell<HashMap<(i64, i64), i64>>,
}

/// A GPOS kern feature's lookups: the PairPos subtables of each.
type Subtables = Option<Vec<Vec<i64>>>;

impl Font {
    /// Font(path)
    pub fn open(path: &str) -> Result<Font> {
        Font::from_bytes(path, crate::kept::font_bytes(path)?)
    }

    pub fn from_bytes(path: &str, data: std::sync::Arc<Vec<u8>>) -> Result<Font> {
        // (a collection's first face: a collection cut short in its header
        // is no font either, DECISIONS §408)
        let offset = if data.get(..4) == Some(b"ttcf") {
            match u32_(&data, 12) {
                Ok(o) => o,
                Err(e) if is_struct(&e) => return font_error("not a TrueType/OpenType font"),
                Err(e) => return Err(e),
            }
        } else {
            0
        };
        let tables = match fontcheck::table_dir(&data, offset as usize) {
            Ok(t) => t,
            Err(e) if is_struct(&e) => return font_error("not a TrueType/OpenType font"),
            Err(e) => return Err(e),
        };
        let mut font = Font {
            path: path.to_string(),
            data,
            tables: tables.into_iter().map(|(t, (o, _))| (t, o as i64)).collect(),
            upem: 1000,
            weight: 400,
            italic: false,
            bold: false,
            family: String::new(),
            subfamily: String::new(),
            cache: Cache::default(),
        };
        match font.read() {
            Ok(()) => Ok(font),
            Err(e) if is_struct(&e) => font_error(format!("damaged font: {}", pypath::basename(path))),
            Err(e) => Err(e),
        }
    }

    /// Font._damaged: struct.error from a table that is not what it says
    /// (one that ends early, an offset past the file) as FontError (§408).
    fn damaged<T>(&self, r: Result<T>) -> Result<T> {
        match r {
            Err(e) if is_struct(&e) => font_error(format!("damaged font: {}", pypath::basename(&self.path))),
            r => r,
        }
    }

    fn table(&self, tag: &[u8; 4]) -> Option<i64> {
        self.tables.iter().find(|(t, _)| t == tag).map(|(_, o)| *o)
    }

    fn read(&mut self) -> Result<()> {
        let d = &self.data;
        let Some(head) = self.table(b"head") else {
            return font_error("font has no head table");
        };
        let upem = u16_(d, head + 18)?;
        self.upem = if upem == 0 { 1000 } else { upem };
        let mac_style = u16_(d, head + 44)?;
        let bold_bit;
        if let Some(os2) = self.table(b"OS/2") {
            self.weight = u16_(d, os2 + 4)?;
            let sel = u16_(d, os2 + 62)?;
            self.italic = sel & 0x201 != 0;
            bold_bit = sel & 0x20 != 0;
        } else {
            self.weight = 400;
            self.italic = mac_style & 2 != 0;
            bold_bit = mac_style & 1 != 0;
        }
        self.bold = self.weight >= 600 || bold_bit;
        let (family, sub) = self.names()?;
        self.family = family;
        self.subfamily = sub;
        Ok(())
    }

    fn names(&self) -> Result<(String, String)> {
        let d = &self.data;
        let Some(base) = self.table(b"name") else {
            return Ok((pypath::splitext(&pypath::basename(&self.path)).0, String::new()));
        };
        let count = u16_(d, base + 2)?;
        let strings = base + u16_(d, base + 4)?;
        let mut found: Vec<(i64, (i64, String))> = vec![];
        for i in 0..count {
            let r = u16s(d, base + 6 + 12 * i, 6)?;
            let (pid, eid, lang, nid, length, off) = (r[0], r[1], r[2], r[3], r[4], r[5]);
            if ![1, 2, 16, 17].contains(&nid) {
                continue;
            }
            let lo = ((strings + off) as usize).min(d.len());
            let hi = ((strings + off + length) as usize).min(d.len()).max(lo);
            let raw = &d[lo..hi];
            let (text, rank) = if pid == 3 || pid == 0 {
                (codecs::utf16be_replace(raw), if lang == 0x409 { 0 } else { 1 })
            } else if pid == 1 && eid == 0 {
                (codecs::mac_roman(raw), 2)
            } else {
                continue;
            };
            match found.iter_mut().find(|(n, _)| *n == nid) {
                Some(item) => {
                    if rank < item.1 .0 {
                        item.1 = (rank, text);
                    }
                }
                None => found.push((nid, (rank, text))),
            }
        }
        let get = |n: i64| found.iter().find(|(k, _)| *k == n).map(|(_, v)| v.1.clone());
        let family = get(16).or_else(|| get(1)).unwrap_or_default();
        let sub = get(17).or_else(|| get(2)).unwrap_or_default();
        Ok((family, sub))
    }

    // -- glyphs and advances --------------------------------------------------

    fn cmap(&self) -> Result<i64> {
        if let Some(&c) = self.cache.cmap.get() {
            return Ok(c);
        }
        let c = self.find_cmap()?;
        Ok(*self.cache.cmap.get_or_init(|| c))
    }

    fn find_cmap(&self) -> Result<i64> {
        let d = &self.data;
        let Some(base) = self.table(b"cmap") else {
            return font_error("font has no cmap table");
        };
        let mut subs: Vec<((i64, i64), i64)> = vec![];
        for i in 0..u16_(d, base + 2)? {
            let at = base + 4 + 8 * i;
            unpack_from(d, at, 8)?;
            let (pid, eid, off) = (u16_(d, at)?, u16_(d, at + 2)?, u32_(d, at + 4)?);
            if !subs.iter().any(|(k, _)| *k == (pid, eid)) {
                subs.push(((pid, eid), base + off));
            }
        }
        for key in [(3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 2), (0, 1), (0, 0)] {
            if let Some((_, off)) = subs.iter().find(|(k, _)| *k == key) {
                if [4, 12].contains(&u16_(d, *off)?) {
                    return Ok(*off);
                }
            }
        }
        font_error("font has no Unicode cmap (format 4 or 12)")
    }

    /// The glyph of a character (0: none).
    pub fn glyph(&self, ch: char) -> Result<i64> {
        if let Some(&g) = self.cache.glyphs.borrow().get(&ch) {
            return Ok(g);
        }
        let g = self.damaged(self.lookup(ch as i64))?;
        self.cache.glyphs.borrow_mut().insert(ch, g);
        Ok(g)
    }

    fn lookup(&self, cp: i64) -> Result<i64> {
        let d = &self.data;
        let off = self.cmap()?;
        if u16_(d, off)? == 12 {
            let (mut lo, mut hi) = (0, u32_(d, off + 12)?);
            while lo < hi {
                let mid = (lo + hi) / 2;
                let at = off + 16 + 12 * mid;
                unpack_from(d, at, 12)?;
                let (s, e, g) = (u32_(d, at)?, u32_(d, at + 4)?, u32_(d, at + 8)?);
                if cp < s {
                    hi = mid;
                } else if cp > e {
                    lo = mid + 1;
                } else {
                    return Ok(g + cp - s);
                }
            }
            return Ok(0);
        }
        if cp > 0xFFFF {
            return Ok(0);
        }
        let seg2 = u16_(d, off + 6)?;
        for i in 0..seg2 / 2 {
            let end = u16_(d, off + 14 + 2 * i)?;
            if cp > end {
                continue;
            }
            let start = u16_(d, off + 16 + seg2 + 2 * i)?;
            if cp < start {
                return Ok(0);
            }
            let delta = i16_(d, off + 16 + 2 * seg2 + 2 * i)?;
            let ro_at = off + 16 + 3 * seg2 + 2 * i;
            let ro = u16_(d, ro_at)?;
            if ro == 0 {
                return Ok((cp + delta) & 0xFFFF);
            }
            let g = u16_(d, ro_at + ro + 2 * (cp - start))?;
            return Ok(if g != 0 { (g + delta) & 0xFFFF } else { 0 });
        }
        Ok(0)
    }

    /// A glyph's advance width, in font units.
    pub fn advance(&self, glyph: i64) -> Result<i64> {
        if let Some(&a) = self.cache.advances.borrow().get(&glyph) {
            return Ok(a);
        }
        let a = self.damaged(self.find_advance(glyph))?;
        self.cache.advances.borrow_mut().insert(glyph, a);
        Ok(a)
    }

    fn find_advance(&self, glyph: i64) -> Result<i64> {
        let d = &self.data;
        let (Some(hhea), Some(hmtx)) = (self.table(b"hhea"), self.table(b"hmtx")) else {
            return font_error("font has no horizontal metrics");
        };
        let n = u16_(d, hhea + 34)?;
        if n == 0 {
            // (numberOfHMetrics is at least 1: with 0, the last metric
            // would be the 4 bytes before hmtx; DECISIONS §408)
            return font_error(format!("damaged font: {}", pypath::basename(&self.path)));
        }
        u16_(d, hmtx + 4 * glyph.min(n - 1))
    }

    /// How high the tallest letter of `text` stands over the baseline, in font units: its glyphs' own yMax. None: the
    /// font keeps its outlines in another table (§494).
    pub fn ink_top(&self, text: &str) -> Option<i64> {
        self.ink(text).map(|v| v.1)
    }

    /// The lowest and the highest place of `text`'s letters, from the baseline up
    pub fn ink(&self, text: &str) -> Option<(i64, i64)> {
        let (glyf, loca, head) = (self.table(b"glyf")?, self.table(b"loca")?, self.table(b"head")?);
        let d = &self.data;
        let long = i16_(d, head + 50).ok()? != 0;
        let at = |g: i64| if long { u32_(d, loca + 4 * g) } else { u16_(d, loca + 2 * g).map(|v| v * 2) };
        // (out of the file itself: the bytes kept of a font leave the letters' shapes out, `kept::font_bytes`)
        let file = std::fs::File::open(&self.path).ok()?;
        let mut reach: Option<(i64, i64)> = None;
        for c in text.chars() {
            let g = self.glyph(c).ok()?;
            let (a, b) = (at(g).ok()?, at(g + 1).ok()?);
            if b > a {
                // (its box: yMin, xMax, yMax)
                let mut v = [0u8; 6];
                std::os::unix::fs::FileExt::read_exact_at(&file, &mut v, u64::try_from(glyf + a + 4).ok()?).ok()?;
                let (low, high) = (i64::from(i16::from_be_bytes([v[0], v[1]])), i64::from(i16::from_be_bytes([v[4], v[5]])));
                reach = Some(reach.map_or((low, high), |r| (r.0.min(low), r.1.max(high))));
            }
        }
        reach
    }

    /// (ascender, descender, line gap) in font units, the descender positive, from the table FreeType takes them from:
    /// hhea, but OS/2's sTypo values when the font asks for them (USE_TYPO_METRICS, bit 7 of fsSelection) or hhea has
    /// none (DECISIONS §545). An OS/2 table that is cut short counts as none, as FreeType has it. None when neither
    /// gives any.
    fn reach(&self) -> Result<Option<(i64, i64, i64)>> {
        let d = &self.data;
        let three = |at: i64| Ok((i16_(d, at)?, i16_(d, at + 2)?, i16_(d, at + 4)?));
        let mut v = self.table(b"hhea").map_or(Ok((0, 0, 0)), |t| three(t + 4))?;
        if let Some(os2) = self.table(b"OS/2").filter(|os2| u16_(d, os2 + 76).is_ok()) {
            if u16_(d, os2 + 62)? & 0x80 != 0 || (v.0, v.1) == (0, 0) {
                v = three(os2 + 68)?;
            }
        }
        Ok((v.0 > 0).then(|| (v.0, v.1.abs(), v.2.max(0))))
    }

    /// (ascender, descender) as fractions of the font size
    pub fn extent(&self) -> Result<(f64, f64)> {
        let upem = self.upem as f64;
        Ok(self.reach()?.map_or((1.0, 0.3), |(asc, desc, _)| (asc as f64 / upem, desc as f64 / upem)))
    }

    /// How far apart drawtext puts two lines, as a fraction of the size.
    pub fn line_height(&self) -> Result<f64> {
        Ok(self.reach()?.map_or(1.3, |(asc, desc, gap)| (asc + desc + gap) as f64 / self.upem as f64))
    }

    // -- kerning --------------------------------------------------------------

    fn kern_subtables(&self) -> Result<&Subtables> {
        if let Some(s) = self.cache.subtables.get() {
            return Ok(s);
        }
        let s = self.find_kern_subtables()?;
        Ok(self.cache.subtables.get_or_init(|| s))
    }

    fn find_kern_subtables(&self) -> Result<Subtables> {
        let d = &self.data;
        let Some(gpos) = self.table(b"GPOS") else {
            return Ok(None);
        };
        let features = gpos + u16_(d, gpos + 6)?;
        let lookups = gpos + u16_(d, gpos + 8)?;
        let mut indices = vec![];
        for i in 0..u16_(d, features)? {
            let at = features + 2 + 6 * i;
            let tag = unpack_from(d, at, 6)?[..4].to_vec();
            let off = u16_(d, at + 4)?;
            if tag == b"kern" {
                let f = features + off;
                for k in 0..u16_(d, f + 2)? {
                    indices.push(u16_(d, f + 4 + 2 * k)?);
                }
            }
        }
        if indices.is_empty() {
            return Ok(None);
        }
        let mut seen = vec![];
        for li in indices {
            if !seen.contains(&li) {
                seen.push(li);
            }
        }
        let mut out = vec![];
        for li in seen {
            let lk = lookups + u16_(d, lookups + 2 + 2 * li)?;
            let (kind, n) = (u16_(d, lk)?, u16_(d, lk + 4)?);
            let mut subs = vec![];
            for k in 0..n {
                let mut st = lk + u16_(d, lk + 6 + 2 * k)?;
                if kind == 9 {
                    if u16_(d, st + 2)? != 2 {
                        continue;
                    }
                    st += u32_(d, st + 4)?;
                } else if kind != 2 {
                    continue;
                }
                subs.push(st);
            }
            out.push(subs);
        }
        Ok(Some(out))
    }

    fn coverage(&self, off: i64, glyph: i64) -> Result<Option<i64>> {
        let d = &self.data;
        if u16_(d, off)? == 1 {
            let n = u16_(d, off + 2)?;
            let (mut lo, mut hi) = (0, n);
            while lo < hi {
                let mid = (lo + hi) / 2;
                let g = u16_(d, off + 4 + 2 * mid)?;
                if g == glyph {
                    return Ok(Some(mid));
                }
                if g < glyph {
                    lo = mid + 1;
                } else {
                    hi = mid;
                }
            }
            return Ok(None);
        }
        for i in 0..u16_(d, off + 2)? {
            let r = u16s(d, off + 4 + 6 * i, 3)?;
            if r[0] <= glyph && glyph <= r[1] {
                return Ok(Some(r[2] + glyph - r[0]));
            }
        }
        Ok(None)
    }

    fn class(&self, off: i64, glyph: i64) -> Result<i64> {
        let d = &self.data;
        if u16_(d, off)? == 1 {
            let (start, n) = (u16_(d, off + 2)?, u16_(d, off + 4)?);
            return if start <= glyph && glyph < start + n { u16_(d, off + 6 + 2 * (glyph - start)) } else { Ok(0) };
        }
        for i in 0..u16_(d, off + 2)? {
            let r = u16s(d, off + 4 + 6 * i, 3)?;
            if r[0] <= glyph && glyph <= r[1] {
                return Ok(r[2]);
            }
        }
        Ok(0)
    }

    fn value_size(fmt: i64) -> i64 {
        2 * (fmt & 0xFF).count_ones() as i64
    }

    fn x_advance(d: &[u8], at: i64, fmt: i64) -> Result<i64> {
        if fmt & 4 == 0 {
            return Ok(0);
        }
        i16_(d, at + 2 * (fmt & 3).count_ones() as i64)
    }

    fn pair(&self, st: i64, a: i64, b: i64) -> Result<Option<i64>> {
        let d = &self.data;
        let h = u16s(d, st, 4)?;
        let (fmt, cov, vf1, vf2) = (h[0], h[1], h[2], h[3]);
        let Some(ci) = self.coverage(st + cov, a)? else {
            return Ok(None);
        };
        let (s1, s2) = (Self::value_size(vf1), Self::value_size(vf2));
        if fmt == 1 {
            if ci >= u16_(d, st + 8)? {
                return Ok(None);
            }
            let ps = st + u16_(d, st + 10 + 2 * ci)?;
            let rec = 2 + s1 + s2;
            let (mut lo, mut hi) = (0, u16_(d, ps)?);
            while lo < hi {
                let mid = (lo + hi) / 2;
                let at = ps + 2 + rec * mid;
                let g = u16_(d, at)?;
                if g == b {
                    return Self::x_advance(d, at + 2, vf1).map(Some);
                }
                if g < b {
                    lo = mid + 1;
                } else {
                    hi = mid;
                }
            }
            return Ok(None);
        }
        if fmt == 2 {
            let r = u16s(d, st + 8, 4)?;
            let (cd1, cd2, n1, n2) = (r[0], r[1], r[2], r[3]);
            let (c1, c2) = (self.class(st + cd1, a)?, self.class(st + cd2, b)?);
            if c1 >= n1 || c2 >= n2 {
                return Ok(None);
            }
            let at = st + 16 + (c1 * n2 + c2) * (s1 + s2);
            return Self::x_advance(d, at, vf1).map(Some);
        }
        Ok(None)
    }

    fn kern_table(&self) -> Result<&HashMap<(i64, i64), i64>> {
        if let Some(t) = self.cache.kern_table.get() {
            return Ok(t);
        }
        let t = self.find_kern_table()?;
        Ok(self.cache.kern_table.get_or_init(|| t))
    }

    fn find_kern_table(&self) -> Result<HashMap<(i64, i64), i64>> {
        let d = &self.data;
        let mut pairs = HashMap::new();
        let Some(base) = self.table(b"kern") else {
            return Ok(pairs);
        };
        if u16_(d, base)? != 0 {
            return Ok(pairs);
        }
        let mut at = base + 4;
        for _ in 0..u16_(d, base + 2)? {
            let (length, coverage) = (u16_(d, at + 2)?, u16_(d, at + 4)?);
            if coverage >> 8 == 0 && coverage & 1 != 0 {
                for k in 0..u16_(d, at + 6)? {
                    let r = unpack_from(d, at + 14 + 6 * k, 6)?;
                    let left = u16::from_be_bytes([r[0], r[1]]) as i64;
                    let right = u16::from_be_bytes([r[2], r[3]]) as i64;
                    let value = i16::from_be_bytes([r[4], r[5]]) as i64;
                    pairs.entry((left, right)).or_insert(value);
                }
            }
            at += length;
        }
        Ok(pairs)
    }

    /// The kerning of a glyph pair, in font units.
    pub fn kern(&self, a: i64, b: i64) -> Result<i64> {
        if let Some(&k) = self.cache.kerns.borrow().get(&(a, b)) {
            return Ok(k);
        }
        let k = self.damaged(self.find_kern(a, b))?;
        self.cache.kerns.borrow_mut().insert((a, b), k);
        Ok(k)
    }

    fn find_kern(&self, a: i64, b: i64) -> Result<i64> {
        let Some(subtables) = self.kern_subtables()? else {
            return Ok(*self.kern_table()?.get(&(a, b)).unwrap_or(&0));
        };
        let mut total = 0;
        for subs in subtables {
            for st in subs {
                if let Some(v) = self.pair(*st, a, b)? {
                    total += v;
                    break;
                }
            }
        }
        Ok(total)
    }

    /// Where each character of one line starts, and the line's width.
    pub fn offsets(&self, text: &str, size: f64, spacing: f64, kerning: bool) -> Result<(Vec<f64>, f64)> {
        let scale = size / self.upem as f64;
        let (mut out, mut x, mut prev) = (vec![], 0.0f64, None);
        for ch in text.chars() {
            let g = self.glyph(ch)?;
            if let Some(p) = prev {
                if kerning {
                    x += self.kern(p, g)? as f64 * scale;
                }
                x += spacing;
            }
            out.push(x);
            x += self.advance(g)? as f64 * scale;
            prev = Some(g);
        }
        Ok((out, x))
    }

    /// The width of text[:k] + tail for each k from 0 to len(text).
    pub fn cut_widths(&self, text: &str, size: f64, tail: &str, spacing: f64, kerning: bool) -> Result<Vec<f64>> {
        let scale = size / self.upem as f64;
        let tail_glyphs: Vec<i64> = tail.chars().map(|c| self.glyph(c)).collect::<Result<_>>()?;
        let chars: Vec<char> = text.chars().collect();
        let (mut out, mut x, mut prev) = (vec![], 0.0f64, None);
        for k in 0..=chars.len() {
            if k > 0 {
                let g = self.glyph(chars[k - 1])?;
                if let Some(p) = prev {
                    if kerning {
                        x += self.kern(p, g)? as f64 * scale;
                    }
                    x += spacing;
                }
                x += self.advance(g)? as f64 * scale;
                prev = Some(g);
            }
            let (mut w, mut p) = (x, prev);
            for &g in &tail_glyphs {
                if let Some(q) = p {
                    if kerning {
                        w += self.kern(q, g)? as f64 * scale;
                    }
                    w += spacing;
                }
                w += self.advance(g)? as f64 * scale;
                p = Some(g);
            }
            out.push(w);
        }
        Ok(out)
    }
}

/// What `fc-list :family=<family> file` gives: its output (None: fc-list
/// is not installed, so it is not run; Err: running it failed, OSError or
/// SubprocessError, which is no output).
pub trait Fc {
    fn list(&self, family: &str) -> Option<std::result::Result<String, ()>>;
}

fn lower(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        unicode::push_lower(c, &mut out);
    }
    out
}

fn font_file(name: &str) -> bool {
    let l = lower(name);
    FONT_EXTS.iter().any(|e| l.ends_with(e))
}

/// The files to try, as `_candidates` yields them: the font files beside
/// `path` (sorted), then what fc-list gives for the family, asked only
/// when the files beside it have all been tried.
fn folder_candidates(path: &str) -> Vec<String> {
    let folder = pypath::dirname(&pypath::abspath(path));
    let mut names: Vec<String> = match std::fs::read_dir(&folder) {
        Ok(it) => it.filter_map(|e| e.ok().map(|e| e.file_name().to_string_lossy().into_owned())).collect(),
        Err(_) => vec![],
    };
    names.sort();
    names.into_iter().filter(|n| font_file(n)).map(|n| pypath::join(&folder, &n)).collect()
}

fn listed_candidates(family: &str, seen: &mut Vec<String>, fc: &dyn Fc) -> Vec<String> {
    let mut out = vec![];
    if family.is_empty() {
        return out;
    }
    if let Some(listed) = fc.list(family) {
        let text = listed.unwrap_or_default();
        for line in crate::chapterfile::splitlines(&text) {
            let p = unicode::strip(line.split(':').next().unwrap_or("")).to_string();
            if !p.is_empty() && !seen.contains(&p) && font_file(&p) {
                seen.push(p.clone());
                out.push(p);
            }
        }
    }
    out
}

struct Faces<'a> {
    base: &'a Font,
    me: String,
    fonts: HashMap<String, Font>,
    out: Vec<((bool, bool), String)>,
}

impl Faces<'_> {
    fn weight_of(&mut self, p: &str) -> Result<i64> {
        if pypath::abspath(p) == self.me {
            return Ok(self.base.weight);
        }
        if let Some(f) = self.fonts.get(p) {
            return Ok(f.weight);
        }
        Ok(Font::open(p)?.weight)
    }

    fn take(&mut self, p: &str) -> Result<()> {
        let same = pypath::abspath(p) == self.me;
        let f = if same {
            self.base.clone()
        } else {
            match self.fonts.get(p) {
                Some(f) => f.clone(),
                None => match Font::open(p) {
                    Ok(f) => {
                        self.fonts.insert(p.to_string(), f.clone());
                        f
                    }
                    Err(e) if e.kind == "FontError" || is_os_error(&e) => return Ok(()),
                    Err(e) => return Err(e),
                },
            }
        };
        if f.family != self.base.family {
            return Ok(());
        }
        let key = (f.bold, f.italic);
        let want = if f.bold { 700 } else { 400 };
        match self.out.iter().position(|(k, _)| *k == key) {
            None => self.out.push((key, p.to_string())),
            Some(i) => {
                let best = self.out[i].1.clone();
                if (self.weight_of(&best)? - want).abs() > (f.weight - want).abs() || same {
                    self.out[i].1 = p.to_string();
                }
            }
        }
        Ok(())
    }
}

/// faces(path): [((bold, italic), font file)] of the family of the font at
/// `path`, in the order the Python's dict has them.
pub fn faces(path: &str, fc: &dyn Fc) -> Result<Vec<((bool, bool), String)>> {
    let base = Font::open(path)?;
    let mut st = Faces { base: &base, me: pypath::abspath(path), fonts: HashMap::new(), out: vec![] };
    let mut seen = folder_candidates(path);
    for p in seen.clone() {
        st.take(&p)?;
    }
    for p in listed_candidates(&base.family, &mut seen, fc) {
        st.take(&p)?;
    }
    let mut out = st.out;
    let key = (base.bold, base.italic);
    if !out.iter().any(|(k, _)| *k == key) {
        out.push((key, path.to_string()));
    }
    Ok(out)
}

fn is_os_error(e: &PyErr) -> bool {
    matches!(
        e.kind.as_str(),
        "OSError" | "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "NotADirectoryError"
    )
}

/// face(path, bold, italic): the file of the face asked for, or None
pub fn face(path: &str, bold: bool, italic: bool, fc: &dyn Fc) -> Result<Option<String>> {
    let base = Font::open(path)?;
    if base.bold == bold && base.italic == italic {
        return Ok(Some(path.to_string()));
    }
    Ok(faces(path, fc)?.into_iter().find(|(k, _)| *k == (bold, italic)).map(|(_, p)| p))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn struct_words() {
        let d = b"abc";
        assert_eq!(unpack_from(d, 2, 2).unwrap_err().message,
                   "unpack_from requires a buffer of at least 4 bytes for unpacking 2 bytes at offset 2 (actual buffer size is 3)");
        assert_eq!(unpack_from(d, -4, 2).unwrap_err().message, "offset -4 out of range for 3-byte buffer");
        assert_eq!(unpack_from(d, -1, 2).unwrap_err().message, "not enough data to unpack 2 bytes at offset -1");
        assert_eq!(unpack_from(d, -3, 2).unwrap(), b"ab");
    }

    #[test]
    fn a_letter_is_as_high_as_the_file_says() {
        // (the bytes kept of a font have its shapes left out, §505: read there, every letter was 0 high, and the words of
        // a designed menu stood a height too low, §494)
        let f = Font::open(&format!("{}/../oncemore/fonts/OncemoreArchivo-Medium.ttf", env!("CARGO_MANIFEST_DIR"))).unwrap();
        let high = |s: &str| f.ink_top(s).unwrap() as f64 / f.upem as f64;
        assert!((0.6..0.8).contains(&high("H")), "{}", high("H"));
        assert!(high("x") < high("H") && high("xH") == high("H"));
    }
}
