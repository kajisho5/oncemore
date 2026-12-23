//! oncemore.psd: layered Photoshop files (PSD, and PSB "large document"
//! files) read as the Python reads them: the header, image resources,
//! layer records and their tree, channel data in all four compressions,
//! user masks, the merged image with its white matte taken off, guides,
//! and the PNG written of a picture (step 5, DECISIONS §406).
//!
//! PsdError carries its hint after a NUL in the message, as namelist's
//! errors do; the parity driver splits it off.

use crate::errors::{raise, Result};
use crate::{codecs, py, zlib};

pub const MAX_DIMENSION: i64 = 300_000;
pub const MAX_LAYERS: i64 = 10_000;
pub const MAX_CHANNELS: i64 = 56;
pub const MAX_PIXELS: i64 = 1 << 27;

pub const RGB: i64 = 3;
pub const GRAYSCALE: i64 = 1;
pub const OPEN_FOLDER: i64 = 1;
pub const CLOSED_FOLDER: i64 = 2;
pub const DIVIDER: i64 = 3;

const BIG_KEYS: [&[u8; 4]; 21] = [
    b"LMsk", b"Lr16", b"Lr32", b"Layr", b"Mt16", b"Mt32", b"Mtrn", b"Alph", b"FMsk", b"lnk2", b"lnk3", b"lnkE",
    b"FEid", b"FXid", b"PxSD", b"FELS", b"artd", b"cinf", b"extd", b"extn", b"pths",
];
const GROUP_KEYS: [&[u8; 4]; 2] = [b"lsct", b"lsdk"];
const TEXT_KEYS: [&[u8; 4]; 2] = [b"TySh", b"tySh"];
const SMART_KEYS: [&[u8; 4]; 3] = [b"SoLd", b"PlLd", b"SoLE"];
const VECTOR_KEYS: [&[u8; 4]; 2] = [b"vmsk", b"vsms"];
const FILL_KEYS: [&[u8; 4]; 3] = [b"SoCo", b"GdFl", b"PtFl"];
const ADJUSTMENT_KEYS: [&[u8; 4]; 17] = [
    b"levl", b"curv", b"hue ", b"hue2", b"brit", b"blnc", b"blwh", b"expA", b"vibA", b"mixr", b"selc", b"phfl",
    b"nvrt", b"post", b"thrs", b"grdm", b"clrL",
];

fn psd_error<T>(m: impl Into<String>) -> Result<T> {
    raise("PsdError", m)
}

fn psd_hint<T>(m: impl Into<String>, hint: &str) -> Result<T> {
    raise("PsdError", format!("{}\0{hint}", m.into()))
}

/// repr() of bytes
pub fn repr_bytes(b: &[u8]) -> String {
    let quote = if b.contains(&b'\'') && !b.contains(&b'"') { b'"' } else { b'\'' };
    let mut out = String::from("b");
    out.push(quote as char);
    for &c in b {
        match c {
            b'\\' => out.push_str("\\\\"),
            b'\t' => out.push_str("\\t"),
            b'\n' => out.push_str("\\n"),
            b'\r' => out.push_str("\\r"),
            c if c == quote => {
                out.push('\\');
                out.push(c as char);
            }
            0x20..=0x7e => out.push(c as char),
            c => out.push_str(&format!("\\x{c:02x}")),
        }
    }
    out.push(quote as char);
    out
}

// -- byte reading -------------------------------------------------------------

/// Bounds-checked cursor over [pos, end) of a buffer.
struct Reader<'a> {
    data: &'a [u8],
    pos: usize,
    end: usize,
}

impl<'a> Reader<'a> {
    fn new(data: &'a [u8]) -> Reader<'a> {
        Reader { data, pos: 0, end: data.len() }
    }

    fn left(&self) -> usize {
        self.end - self.pos
    }

    fn need(&self, n: u128, what: &str) -> Result<()> {
        if n > self.left() as u128 {
            return psd_error(format!(
                "truncated or damaged Photoshop file: {what} at byte {} needs {n} bytes, only {} left",
                self.pos,
                self.left()
            ));
        }
        Ok(())
    }

    fn take(&mut self, n: u128, what: &str) -> Result<&'a [u8]> {
        self.need(n, what)?;
        let b = &self.data[self.pos..self.pos + n as usize];
        self.pos += n as usize;
        Ok(b)
    }

    fn u8(&mut self, what: &str) -> Result<u8> {
        Ok(self.take(1, what)?[0])
    }

    fn u16(&mut self, what: &str) -> Result<u16> {
        let b = self.take(2, what)?;
        Ok(u16::from_be_bytes([b[0], b[1]]))
    }

    fn u32(&mut self, what: &str) -> Result<u32> {
        let b = self.take(4, what)?;
        Ok(u32::from_be_bytes([b[0], b[1], b[2], b[3]]))
    }

    fn i32(&mut self, what: &str) -> Result<i64> {
        let b = self.take(4, what)?;
        Ok(i32::from_be_bytes([b[0], b[1], b[2], b[3]]) as i64)
    }

    /// A length field: 4 bytes, or 8 when `wide` (PSB).
    fn length(&mut self, wide: bool, what: &str) -> Result<u64> {
        if wide {
            let b = self.take(8, what)?;
            Ok(u64::from_be_bytes(b.try_into().unwrap()))
        } else {
            Ok(self.u32(what)? as u64)
        }
    }

    /// A reader over the next n bytes; this one skips past them.
    fn sub(&mut self, n: u64, what: &str) -> Result<Reader<'a>> {
        self.need(n as u128, what)?;
        let r = Reader { data: self.data, pos: self.pos, end: self.pos + n as usize };
        self.pos += n as usize;
        Ok(r)
    }

    fn skip(&mut self, n: usize) {
        self.pos += n.min(self.left());
    }

    fn rest(&self) -> &'a [u8] {
        &self.data[self.pos..self.end]
    }
}

fn pascal(r: &mut Reader, pad: usize, what: &str) -> Result<String> {
    let n = r.u8(what)? as usize;
    let raw = r.take(n as u128, what)?;
    r.skip((pad - (n + 1) % pad) % pad);
    Ok(codecs::mac_roman(raw))
}

fn unicode_string(data: &[u8]) -> Option<String> {
    if data.len() < 4 {
        return None;
    }
    let n = u32::from_be_bytes([data[0], data[1], data[2], data[3]]) as usize;
    let raw = &data[4..(4 + 2 * n).min(data.len())];
    Some(codecs::utf16be_replace(raw).trim_end_matches('\0').to_string())
}

type Blocks = Vec<([u8; 4], Vec<u8>)>;

fn blocks(r: &mut Reader, wide: bool, pad: u64) -> Result<Blocks> {
    let mut out: Blocks = vec![];
    while r.left() >= 12 {
        let sig = &r.data[r.pos..r.pos + 4];
        if sig != b"8BIM" && sig != b"8B64" {
            break;
        }
        r.pos += 4;
        let key: [u8; 4] = r.take(4, "additional-info key")?.try_into().unwrap();
        let n = r.length(wide && BIG_KEYS.contains(&&key), &format!("length of {} block", repr_bytes(&key)))?;
        let body = r.take(n as u128, &format!("{} block", repr_bytes(&key)))?;
        if !out.iter().any(|(k, _)| *k == key) {
            out.push((key, body.to_vec()));
        }
        let skip = (pad - n % pad) % pad;
        r.skip(skip as usize);
    }
    Ok(out)
}

fn get<'b>(info: &'b Blocks, key: &[u8; 4]) -> Option<&'b Vec<u8>> {
    info.iter().find(|(k, _)| k == key).map(|(_, v)| v)
}

// -- decompression ------------------------------------------------------------

/// PackBits-decode one row, giving exactly n bytes.
fn unpackbits(src: &[u8], n: usize) -> Vec<u8> {
    let mut out = Vec::with_capacity(n);
    let (mut i, end) = (0, src.len());
    while i < end && out.len() < n {
        let c = src[i] as usize;
        i += 1;
        if c < 128 {
            out.extend_from_slice(&src[i.min(end)..(i + c + 1).min(end)]);
            i += c + 1;
        } else if c > 128 && i < end {
            let b = src[i];
            out.extend(std::iter::repeat(b).take(257 - c));
            i += 1;
        }
    }
    out.resize(n, 0);
    out
}

fn rle_counts(r: &mut Reader, rows: u64, wide: bool, what: &str) -> Result<Vec<u64>> {
    let w = if wide { 4 } else { 2 };
    let b = r.take(rows as u128 * w, &format!("{what} row byte counts"))?;
    Ok(b.chunks(w as usize)
        .map(|c| if wide { u32::from_be_bytes([c[0], c[1], c[2], c[3]]) as u64 } else { u16::from_be_bytes([c[0], c[1]]) as u64 })
        .collect())
}

fn inflate(data: &[u8], size: usize, what: &str) -> Result<Vec<u8>> {
    let out = match zlib::decompress_max(data, size) {
        Ok(o) => o,
        Err(e) => return psd_error(format!("{what}: damaged ZIP data ({e})")),
    };
    if out.len() < size {
        return psd_error(format!("{what}: ZIP data holds {} bytes, expected {size}", out.len()));
    }
    Ok(out)
}

fn unpredict(data: &[u8], width: usize, height: usize, depth: i64) -> Vec<u8> {
    let mut out = Vec::with_capacity(data.len());
    if depth == 8 {
        for y in 0..height {
            let mut acc = 0u8;
            for (x, &b) in data[y * width..(y + 1) * width].iter().enumerate() {
                acc = if x == 0 { b } else { acc.wrapping_add(b) };
                out.push(acc);
            }
        }
    } else {
        for y in 0..height {
            let mut acc = 0u16;
            for x in 0..width {
                let o = (y * width + x) * 2;
                let v = u16::from_be_bytes([data[o], data[o + 1]]);
                acc = if x == 0 { v } else { acc.wrapping_add(v) };
                out.extend_from_slice(&acc.to_be_bytes());
            }
        }
    }
    out
}

fn to8(plane: Vec<u8>, depth: i64) -> Vec<u8> {
    if depth == 8 {
        plane
    } else {
        plane.into_iter().step_by(2).collect()
    }
}

/// One channel's data (after the compression word) -> 8-bit plane.
fn decode(comp: u16, data: &[u8], width: i64, height: i64, depth: i64, wide: bool, what: &str) -> Result<Vec<u8>> {
    let row = (width * depth / 8) as usize;
    let size = row * height as usize;
    if size == 0 {
        return Ok(vec![]);
    }
    let plane = match comp {
        0 => {
            if data.len() < size {
                return psd_error(format!("{what}: raw data is {} bytes, expected {size}", data.len()));
            }
            data[..size].to_vec()
        }
        1 => {
            let mut r = Reader::new(data);
            let counts = rle_counts(&mut r, height as u64, wide, what)?;
            if counts.iter().sum::<u64>() as u128 * 64 < size as u128 {
                return psd_error(format!("{what}: PackBits data too short for {width} x {height}"));
            }
            let mut plane = Vec::with_capacity(size);
            for n in counts {
                plane.extend(unpackbits(r.take(n as u128, what)?, row));
            }
            plane
        }
        2 => {
            let mut p = inflate(data, size, what)?;
            p.truncate(size);
            p
        }
        3 => unpredict(&inflate(data, size, what)?, width as usize, height as usize, depth),
        _ => return psd_error(format!("{what}: unknown compression {comp}")),
    };
    Ok(to8(plane, depth))
}

fn interleave(planes: &[&[u8]], alpha: &[u8], count: usize) -> Vec<u8> {
    let mut out = vec![0u8; count * 4];
    for i in 0..3 {
        let p = if planes.len() == 1 { planes[0] } else { planes[i] };
        for (k, &v) in p.iter().enumerate() {
            out[4 * k + i] = v;
        }
    }
    for (k, &v) in alpha.iter().enumerate() {
        out[4 * k + 3] = v;
    }
    out
}

fn mul(a: u8, m: u8) -> u8 {
    ((a as u32 * m as u32 + 127) / 255) as u8
}

fn unmatte(a: u8, s: u8) -> u8 {
    if a == 0 {
        return s;
    }
    let v = ((s as f64 - (255.0 - a as f64)) * 255.0 / a as f64).round_ties_even();
    v.clamp(0.0, 255.0) as u8
}

fn check_pixels(width: i64, height: i64, what: &str) -> Result<()> {
    if width * height > MAX_PIXELS {
        return psd_error(format!("{what} is {width} x {height} pixels; too large to decode"));
    }
    Ok(())
}

// -- layers -------------------------------------------------------------------

#[derive(Clone, Debug)]
pub struct LayerMask {
    pub top: i64,
    pub left: i64,
    pub bottom: i64,
    pub right: i64,
    pub default_color: u8,
    pub flags: u8,
    pub relative: bool,
    pub disabled: bool,
}

impl LayerMask {
    pub fn width(&self) -> i64 {
        (self.right - self.left).max(0)
    }
    pub fn height(&self) -> i64 {
        (self.bottom - self.top).max(0)
    }
}

#[derive(Clone, Debug)]
pub struct Layer {
    pub index: usize,
    pub name: String,
    pub kind: &'static str,
    pub visible: bool,
    pub opacity: u8,
    pub fill_opacity: u8,
    pub blend_mode: String,
    pub clipping: bool,
    pub flags: u8,
    pub top: i64,
    pub left: i64,
    pub bottom: i64,
    pub right: i64,
    pub children: Vec<usize>,
    pub parent: Option<usize>,
    pub folder: Option<i64>,
    pub layer_id: Option<u32>,
    pub mask: Option<LayerMask>,
    pub info: Blocks,
    /// channel id -> (compression, data), in the order first stored
    pub channels: Vec<(i64, u16, Vec<u8>)>,
}

impl Layer {
    pub fn width(&self) -> i64 {
        (self.right - self.left).max(0)
    }
    pub fn height(&self) -> i64 {
        (self.bottom - self.top).max(0)
    }
    pub fn is_empty(&self) -> bool {
        self.width() == 0 || self.height() == 0
    }
    pub fn is_group(&self) -> bool {
        self.kind == "group"
    }
    pub fn folder_open(&self) -> Option<bool> {
        if self.is_group() {
            Some(self.folder == Some(OPEN_FOLDER))
        } else {
            None
        }
    }
    fn channel(&self, cid: i64) -> Option<&(i64, u16, Vec<u8>)> {
        self.channels.iter().find(|c| c.0 == cid)
    }
}

fn classify(layer: &mut Layer) -> &'static str {
    let has = |keys: &[&[u8; 4]]| keys.iter().any(|k| get(&layer.info, k).is_some());
    for key in GROUP_KEYS {
        if let Some(v) = get(&layer.info, key) {
            if v.len() >= 4 {
                let kind = u32::from_be_bytes([v[0], v[1], v[2], v[3]]) as i64;
                if [OPEN_FOLDER, CLOSED_FOLDER, DIVIDER].contains(&kind) {
                    let blend = if v.len() >= 12 && &v[4..8] == b"8BIM" { Some(codecs::latin1(&v[8..12])) } else { None };
                    layer.folder = Some(kind);
                    if let Some(b) = blend {
                        layer.blend_mode = b;
                    }
                    return if kind == DIVIDER { "divider" } else { "group" };
                }
            }
        }
    }
    if has(&TEXT_KEYS) {
        return "text";
    }
    if has(&SMART_KEYS) {
        return "smart";
    }
    let has_fill = has(&FILL_KEYS);
    if has(&VECTOR_KEYS) && (has_fill || get(&layer.info, b"vscg").is_some()) {
        return "shape";
    }
    if has_fill {
        return "fill";
    }
    if has(&ADJUSTMENT_KEYS) {
        return "adjustment";
    }
    "pixel"
}

// -- document -----------------------------------------------------------------

#[derive(Clone, Debug, Default)]
pub struct Document {
    pub version: u16,
    pub width: i64,
    pub height: i64,
    pub depth: i64,
    pub channels: i64,
    pub color_mode: i64,
    /// every layer record in file order (bottom first)
    pub records: Vec<Layer>,
    /// the top level, top first (indices into records)
    pub layers: Vec<usize>,
    pub resources: Vec<(u16, Vec<u8>)>,
    pub merged_alpha_flag: bool,
    pub global_info: Blocks,
    pub merged: Option<(u16, Vec<u8>)>,
}

pub fn mode_name(mode: i64) -> String {
    match mode {
        0 => "Bitmap".into(),
        1 => "Grayscale".into(),
        2 => "Indexed".into(),
        3 => "RGB".into(),
        4 => "CMYK".into(),
        7 => "Multichannel".into(),
        8 => "Duotone".into(),
        9 => "Lab".into(),
        m => m.to_string(),
    }
}

fn base_channels(mode: i64) -> i64 {
    if mode == RGB {
        3
    } else {
        1
    }
}

impl Document {
    pub fn is_psb(&self) -> bool {
        self.version == 2
    }

    pub fn color_mode_name(&self) -> String {
        mode_name(self.color_mode)
    }

    fn walk_into(&self, i: usize, out: &mut Vec<usize>) {
        for &c in &self.records[i].children {
            out.push(c);
            self.walk_into(c, out);
        }
    }

    /// Layer.walk(): descendants, depth first, top first
    pub fn walk_layer(&self, i: usize) -> Vec<usize> {
        let mut out = vec![];
        self.walk_into(i, &mut out);
        out
    }

    /// Every layer of the tree, depth first, top first.
    pub fn walk(&self) -> Vec<usize> {
        let mut out = vec![];
        for &l in &self.layers {
            out.push(l);
            self.walk_into(l, &mut out);
        }
        out
    }

    pub fn effective_visible(&self, i: usize) -> bool {
        let mut at = Some(i);
        while let Some(k) = at {
            if !self.records[k].visible {
                return false;
            }
            at = self.records[k].parent;
        }
        true
    }

    pub fn path(&self, i: usize) -> Vec<String> {
        let mut names = vec![];
        let mut at = Some(i);
        while let Some(k) = at {
            names.push(self.records[k].name.clone());
            at = self.records[k].parent;
        }
        names.reverse();
        names
    }

    pub fn find(&self, name: &str) -> Option<usize> {
        self.walk().into_iter().find(|&i| self.records[i].name == name)
    }

    fn resource(&self, id: u16) -> Option<&Vec<u8>> {
        self.resources.iter().find(|(k, _)| *k == id).map(|(_, v)| v)
    }

    /// Photoshop's guides: ("vertical" | "horizontal", position).
    pub fn guides(&self) -> Vec<(&'static str, f64)> {
        let Some(data) = self.resource(1032) else {
            return vec![];
        };
        if data.len() < 16 {
            return vec![];
        }
        let count = u32::from_be_bytes([data[12], data[13], data[14], data[15]]) as usize;
        let mut out = vec![];
        for k in 0..count.min((data.len() - 16) / 5) {
            let o = 16 + 5 * k;
            let pos = i32::from_be_bytes([data[o], data[o + 1], data[o + 2], data[o + 3]]);
            out.push((if data[o + 4] == 0 { "vertical" } else { "horizontal" }, pos as f64 / 32.0));
        }
        out
    }

    pub fn has_transparency(&self) -> bool {
        let base = base_channels(self.color_mode);
        if self.channels <= base {
            return false;
        }
        if [b"Mtrn", b"Mt16", b"Mt32"].iter().any(|k| get(&self.global_info, k).is_some()) {
            return true;
        }
        if self.merged_alpha_flag {
            return true;
        }
        if let Some(ids) = self.resource(1053) {
            if ids.len() >= 4 && ids.chunks_exact(4).all(|c| u32::from_be_bytes([c[0], c[1], c[2], c[3]]) > 0) {
                return false;
            }
        }
        self.records.is_empty()
    }

    fn decode_channel(&self, layer: &Layer, ch: &(i64, u16, Vec<u8>), w: i64, h: i64, what: &str) -> Result<Vec<u8>> {
        decode(ch.1, &ch.2, w, h, self.depth, self.is_psb(), &format!("layer {} {what} channel", py::repr_str(&layer.name)))
    }

    /// LayerMask.data(): the mask's values for its rectangle, or None
    pub fn mask_data(&self, i: usize) -> Result<Option<Vec<u8>>> {
        let layer = &self.records[i];
        let (Some(m), Some(ch)) = (&layer.mask, layer.channel(-2)) else {
            return Ok(None);
        };
        check_pixels(m.width(), m.height(), &format!("mask of layer {}", py::repr_str(&layer.name)))?;
        self.decode_channel(layer, ch, m.width(), m.height(), "mask").map(Some)
    }

    /// Layer.rgba(): the layer's own pixels as straight RGBA.
    pub fn rgba(&self, i: usize) -> Result<Vec<u8>> {
        let layer = &self.records[i];
        let (w, h) = (layer.width(), layer.height());
        if w == 0 || h == 0 {
            return Ok(vec![]);
        }
        check_pixels(w, h, &format!("layer {}", py::repr_str(&layer.name)))?;
        let count = (w * h) as usize;
        let ids: &[i64] = if self.color_mode == GRAYSCALE { &[0] } else { &[0, 1, 2] };
        let mut planes = vec![];
        for &cid in ids {
            planes.push(match layer.channel(cid) {
                Some(ch) => self.decode_channel(layer, ch, w, h, &cid.to_string())?,
                None => vec![0u8; count],
            });
        }
        let mut alpha = match layer.channel(-1) {
            Some(ch) => self.decode_channel(layer, ch, w, h, "alpha")?,
            None => vec![0xff; count],
        };
        if let Some(m) = &layer.mask {
            if !m.disabled && layer.channel(-2).is_some() {
                alpha = self.apply_mask(i, &alpha)?;
            }
        }
        let refs: Vec<&[u8]> = planes.iter().map(|p| p.as_slice()).collect();
        Ok(interleave(&refs, &alpha, count))
    }

    fn apply_mask(&self, i: usize, alpha: &[u8]) -> Result<Vec<u8>> {
        let layer = &self.records[i];
        let m = layer.mask.as_ref().unwrap();
        let values = self.mask_data(i)?.unwrap_or_default();
        let w = layer.width();
        let x0 = m.left.max(layer.left).min(layer.right);
        let x1 = m.right.min(layer.right).max(x0);
        let (before, inside, after) = (x0 - layer.left, x1 - x0, layer.right - x1);
        let mw = m.width();
        let mut out = Vec::with_capacity(alpha.len());
        let d = m.default_color;
        let slice = |a: i64, b: i64| -> &[u8] {
            let n = values.len() as i64;
            let (a, b) = (a.clamp(0, n) as usize, b.clamp(0, n) as usize);
            &values[a..b.max(a)]
        };
        for y in layer.top..layer.bottom {
            let mut mrow: Vec<u8> = vec![];
            if m.top <= y && y < m.bottom && inside != 0 {
                let o = (y - m.top) * mw + (x0 - m.left);
                mrow.extend(std::iter::repeat(d).take(before.max(0) as usize));
                mrow.extend_from_slice(slice(o, o + inside));
                mrow.extend(std::iter::repeat(d).take(after.max(0) as usize));
            } else {
                mrow.extend(std::iter::repeat(d).take(w.max(0) as usize));
            }
            let o = ((y - layer.top) * w) as usize;
            let arow = &alpha[o.min(alpha.len())..(o + w as usize).min(alpha.len())];
            out.extend(arow.iter().zip(&mrow).map(|(&a, &v)| mul(a, v)));
        }
        Ok(out)
    }

    /// The merged image as straight RGBA, or None when the file has none.
    pub fn composite(&self) -> Result<Option<Vec<u8>>> {
        let Some((comp, data)) = &self.merged else {
            return Ok(None);
        };
        let (w, h, depth) = (self.width, self.height, self.depth);
        check_pixels(w, h, "the merged image")?;
        let base = base_channels(self.color_mode) as usize;
        let alpha_index = if self.has_transparency() { Some(base) } else { None };
        let wanted = base + alpha_index.is_some() as usize;
        let row = (w * depth / 8) as usize;
        let size = row * h as usize;
        let what = "merged image";
        let mut planes = vec![];
        match comp {
            0 => {
                for i in 0..wanted {
                    let chunk = &data[(i * size).min(data.len())..((i + 1) * size).min(data.len())];
                    planes.push(decode(0, chunk, w, h, depth, false, what)?);
                }
            }
            1 => {
                let mut r = Reader::new(data);
                let counts = rle_counts(&mut r, (h * self.channels) as u64, self.is_psb(), what)?;
                let mut pos = r.pos;
                for i in 0..wanted {
                    let mut plane = Vec::with_capacity(size);
                    let hh = h as usize;
                    for &n in &counts[(i * hh).min(counts.len())..((i + 1) * hh).min(counts.len())] {
                        let a = pos.min(data.len());
                        let b = (pos + n as usize).min(data.len());
                        plane.extend(unpackbits(&data[a..b], row));
                        pos += n as usize;
                    }
                    planes.push(to8(plane, depth));
                }
            }
            2 | 3 => {
                let raw = inflate(data, size * wanted, what)?;
                for i in 0..wanted {
                    let mut plane = raw[(i * size).min(raw.len())..((i + 1) * size).min(raw.len())].to_vec();
                    if *comp == 3 {
                        plane = unpredict(&plane, w as usize, h as usize, depth);
                    }
                    planes.push(to8(plane, depth));
                }
            }
            _ => return psd_error(format!("merged image: unknown compression {comp}")),
        }
        let count = (w * h) as usize;
        let Some(ai) = alpha_index else {
            let refs: Vec<&[u8]> = planes.iter().map(|p| p.as_slice()).collect();
            return Ok(Some(interleave(&refs, &vec![0xff; count], count)));
        };
        let alpha = planes[ai].clone();
        let colour: Vec<Vec<u8>> =
            planes[..base].iter().map(|p| alpha.iter().zip(p).map(|(&a, &s)| unmatte(a, s)).collect()).collect();
        let refs: Vec<&[u8]> = colour.iter().map(|p| p.as_slice()).collect();
        Ok(Some(interleave(&refs, &alpha, count)))
    }
}

fn read_record(doc: &Document, r: &mut Reader, index: usize) -> Result<(Layer, Vec<(i64, u64)>)> {
    let what = format!("layer record {index}");
    r.need(18, &what)?;
    let (top, left, bottom, right) = (r.i32(&what)?, r.i32(&what)?, r.i32(&what)?, r.i32(&what)?);
    let nch = r.u16(&what)? as i64;
    if nch > MAX_CHANNELS {
        return psd_error(format!("{what} claims {nch} channels"));
    }
    for size in [right - left, bottom - top] {
        if size > MAX_DIMENSION {
            return psd_error(format!(
                "{what} is {} x {} pixels; the limit is {MAX_DIMENSION}",
                right - left,
                bottom - top
            ));
        }
    }
    let mut channels = vec![];
    for _ in 0..nch {
        let cid = r.u16(&what)? as i16 as i64;
        channels.push((cid, r.length(doc.is_psb(), &what)?));
    }
    r.need(12, &what)?;
    let sig = r.take(4, &what)?;
    let blend = r.take(4, &what)?;
    let (opacity, clipping, flags) = (r.u8(&what)?, r.u8(&what)?, r.u8(&what)?);
    r.u8(&what)?;
    if sig != b"8BIM" && sig != b"8B64" {
        return psd_error(format!("{what}: bad blend-mode signature {}", repr_bytes(sig)));
    }
    let n = r.u32(&what)?;
    let mut extra = r.sub(n as u64, &what)?;
    let n = extra.u32(&what)?;
    let mut mask = extra.sub(n as u64, &format!("{what} mask"))?;
    let mut layer_mask = None;
    if mask.left() >= 18 {
        let mw = format!("{what} mask");
        let (mt, ml, mb, mr) = (mask.i32(&mw)?, mask.i32(&mw)?, mask.i32(&mw)?, mask.i32(&mw)?);
        let (default, mflags) = (mask.u8(&mw)?, mask.u8(&mw)?);
        let m = LayerMask {
            top: mt,
            left: ml,
            bottom: mb,
            right: mr,
            default_color: default,
            flags: mflags,
            relative: mflags & 1 != 0,
            disabled: mflags & 2 != 0,
        };
        if m.width() > MAX_DIMENSION || m.height() > MAX_DIMENSION {
            return psd_error(format!("{what}: mask rectangle is too large"));
        }
        layer_mask = Some(m);
    }
    let n = extra.u32(&what)?;
    extra.sub(n as u64, &format!("{what} blending ranges"))?;
    let name = pascal(&mut extra, 4, &format!("{what} name"))?;
    let info = blocks(&mut extra, doc.is_psb(), 1)?;
    let mut layer = Layer {
        index,
        name,
        kind: "pixel",
        visible: flags & 2 == 0,
        opacity,
        fill_opacity: 255,
        blend_mode: codecs::latin1(blend),
        clipping: clipping != 0,
        flags,
        top,
        left,
        bottom,
        right,
        children: vec![],
        parent: None,
        folder: None,
        layer_id: None,
        mask: layer_mask,
        info,
        channels: vec![],
    };
    let empty = vec![];
    if let Some(u) = unicode_string(get(&layer.info, b"luni").unwrap_or(&empty)) {
        if !u.is_empty() {
            layer.name = u;
        }
    }
    if let Some(id) = get(&layer.info, b"lyid") {
        if id.len() >= 4 {
            layer.layer_id = Some(u32::from_be_bytes([id[0], id[1], id[2], id[3]]));
        }
    }
    if let Some(o) = get(&layer.info, b"iOpa") {
        if !o.is_empty() {
            layer.fill_opacity = o[0];
        }
    }
    layer.kind = classify(&mut layer);
    Ok((layer, channels))
}

fn read_layer_info(doc: &mut Document, r: &mut Reader) -> Result<Vec<Layer>> {
    if r.left() < 2 {
        return Ok(vec![]);
    }
    let b = r.take(2, "layer count")?;
    let count = i16::from_be_bytes([b[0], b[1]]) as i64;
    doc.merged_alpha_flag = count < 0;
    let count = count.abs();
    if count > MAX_LAYERS {
        return psd_error(format!("the file claims {count} layers; the limit is {MAX_LAYERS}"));
    }
    let mut records = vec![];
    for i in 0..count as usize {
        records.push(read_record(doc, r, i)?);
    }
    let mut out = vec![];
    for (mut layer, channels) in records {
        for (cid, length) in channels {
            let what = format!("layer {} channel {cid}", py::repr_str(&layer.name));
            let mut body = r.sub(length, &what)?;
            if length < 2 {
                continue;
            }
            let comp = body.u16(&what)?;
            let data = body.rest().to_vec();
            match layer.channels.iter_mut().find(|c| c.0 == cid) {
                Some(c) => {
                    c.1 = comp;
                    c.2 = data;
                }
                None => layer.channels.push((cid, comp, data)),
            }
        }
        out.push(layer);
    }
    Ok(out)
}

fn build_tree(records: &mut [Layer]) -> Vec<usize> {
    let mut stack: Vec<Vec<usize>> = vec![vec![]];
    for i in 0..records.len() {
        match records[i].kind {
            "divider" => stack.push(vec![]),
            "group" => {
                let mut children = if stack.len() > 1 { stack.pop().unwrap() } else { vec![] };
                children.reverse();
                for &c in &children {
                    records[c].parent = Some(i);
                }
                records[i].children = children;
                stack.last_mut().unwrap().push(i);
            }
            _ => stack.last_mut().unwrap().push(i),
        }
    }
    while stack.len() > 1 {
        let orphans = stack.pop().unwrap();
        stack.last_mut().unwrap().extend(orphans);
    }
    let mut top = stack.pop().unwrap();
    top.reverse();
    top
}

fn read_header(doc: &mut Document, r: &mut Reader) -> Result<()> {
    r.need(6, "header")?;
    let sig = r.take(4, "header")?;
    let version = r.u16("header")?;
    if sig != b"8BPS" {
        return psd_error("not a Photoshop file (no 8BPS signature)");
    }
    if version != 1 && version != 2 {
        return psd_error(format!("unknown Photoshop file version {version}"));
    }
    r.take(6, "header")?;
    r.need(14, "header")?;
    let channels = r.u16("header")? as i64;
    let height = r.u32("header")? as i64;
    let width = r.u32("header")? as i64;
    let depth = r.u16("header")? as i64;
    let mode = r.u16("header")? as i64;
    doc.version = version;
    doc.channels = channels;
    doc.width = width;
    doc.height = height;
    doc.depth = depth;
    doc.color_mode = mode;
    if !(1..=MAX_CHANNELS).contains(&channels) {
        return psd_error(format!("the file claims {channels} channels"));
    }
    if !((1..=MAX_DIMENSION).contains(&width) && (1..=MAX_DIMENSION).contains(&height)) {
        return psd_error(format!("image size {width} x {height} is out of range (1 to {MAX_DIMENSION} pixels per side)"));
    }
    if mode != RGB && mode != GRAYSCALE {
        return psd_hint(
            format!("{} Photoshop files are not supported; save the design as RGB", doc.color_mode_name()),
            "In Photoshop, choose Image > Mode > RGB Color (8 Bits/Channel) and save again.",
        );
    }
    if depth != 8 && depth != 16 {
        return psd_hint(
            format!("{depth}-bit Photoshop files are not supported; save the design as 8 bits per channel"),
            "In Photoshop, choose Image > Mode > 8 Bits/Channel and save again.",
        );
    }
    if channels < base_channels(mode) {
        return psd_error(format!("{} file with only {channels} channels", doc.color_mode_name()));
    }
    Ok(())
}

fn read_resources(doc: &mut Document, r: &mut Reader) -> Result<()> {
    while r.left() >= 12 {
        if r.take(4, "image resource")? != b"8BIM" {
            break;
        }
        let rid = r.u16("image resource id")?;
        pascal(r, 2, "image resource name")?;
        let n = r.u32("image resource length")?;
        let body = r.take(n as u128, &format!("image resource {rid}"))?.to_vec();
        match doc.resources.iter_mut().find(|(k, _)| *k == rid) {
            Some(item) => item.1 = body,
            None => doc.resources.push((rid, body)),
        }
        let pad = if r.left() > 0 { n % 2 } else { 0 };
        r.take(pad as u128, "image resource padding")?;
    }
    Ok(())
}

fn read_layer_and_mask(doc: &mut Document, r: &mut Reader) -> Result<Vec<Layer>> {
    let wide = doc.is_psb();
    let n = r.length(wide, "layer info length")?;
    let mut info = r.sub(n, "layer info")?;
    let mut records = read_layer_info(doc, &mut info)?;
    if r.left() >= 4 {
        let sig = &r.data[r.pos..r.pos + 4];
        if sig != b"8BIM" && sig != b"8B64" {
            let n = r.u32("global layer mask length")?;
            r.sub(n as u64, "global layer mask")?;
        }
    }
    doc.global_info = blocks(r, wide, 4)?;
    if records.is_empty() {
        if let Some(lr16) = get(&doc.global_info, b"Lr16").cloned() {
            records = read_layer_info(doc, &mut Reader::new(&lr16))?;
        } else if get(&doc.global_info, b"Lr32").is_some() {
            return psd_hint("32-bit layers are not supported", "Convert the document to 8 Bits/Channel.");
        }
    }
    Ok(records)
}

fn check_merged(doc: &Document) -> Result<()> {
    let (comp, data) = doc.merged.as_ref().unwrap();
    let row = (doc.width * doc.depth / 8) as u128;
    let what = "merged image";
    match comp {
        0 => Reader::new(data).need(row * doc.height as u128 * doc.channels as u128, what),
        1 => {
            let mut r = Reader::new(data);
            let counts = rle_counts(&mut r, (doc.height * doc.channels) as u64, doc.is_psb(), what)?;
            r.need(counts.iter().map(|&c| c as u128).sum(), what)
        }
        2 | 3 => Ok(()),
        _ => psd_error(format!("merged image: unknown compression {comp}")),
    }
}

/// read_psd(path): parse a .psd / .psb file into a Document.
pub fn read_path(path: &str) -> Result<Document> {
    let data = match std::fs::metadata(path) {
        Ok(m) if m.is_dir() => return psd_error(format!("cannot read {path}: Is a directory")),
        _ => match bytes_of(path) {
            Ok(d) => d,
            Err(e) => {
                let text = e.to_string();
                let why = text.split(" (os error").next().unwrap_or(&text).to_string();
                return psd_error(format!("cannot read {path}: {why}"));
            }
        },
    };
    read_bytes(data.base())
}

/// The file's bytes: mapped, as only the pictures used are looked at in it (§505); what cannot be mapped is read
pub(crate) fn bytes_of(path: &str) -> std::io::Result<vtskit::mapped::Buffer> {
    match vtskit::mapped::Buffer::map(path) {
        Ok(m) => Ok(m),
        Err(_) => std::fs::read(path).map(vtskit::mapped::Buffer::Mem),
    }
}

/// read_psd(bytes)
pub fn read_bytes(data: &[u8]) -> Result<Document> {
    let mut doc = Document { version: 1, depth: 8, color_mode: RGB, ..Default::default() };
    let mut r = Reader::new(data);
    read_header(&mut doc, &mut r)?;
    let n = r.u32("colour mode data length")?;
    r.sub(n as u64, "colour mode data")?;
    let n = r.u32("image resources length")?;
    let mut res = r.sub(n as u64, "image resources")?;
    read_resources(&mut doc, &mut res)?;
    let n = r.length(doc.is_psb(), "layer section length")?;
    let mut lm = r.sub(n, "layer and mask section")?;
    let mut records = read_layer_and_mask(&mut doc, &mut lm)?;
    doc.layers = build_tree(&mut records);
    doc.records = records;
    if r.left() >= 2 {
        let comp = r.u16("merged image compression")?;
        doc.merged = Some((comp, r.rest().to_vec()));
        check_merged(&doc)?;
    }
    Ok(doc)
}

// -- PNG output ---------------------------------------------------------------

fn png_chunk(kind: &[u8], data: &[u8]) -> Vec<u8> {
    let mut c = (data.len() as u32).to_be_bytes().to_vec();
    c.extend_from_slice(kind);
    c.extend_from_slice(data);
    let mut crc_in = kind.to_vec();
    crc_in.extend_from_slice(data);
    c.extend_from_slice(&zlib::crc32(&crc_in).to_be_bytes());
    c
}

/// png_bytes(width, height, rgba): an 8-bit RGBA PNG.
pub fn png_bytes(width: i64, height: i64, rgba: &[u8]) -> Result<Vec<u8>> {
    if !((0..=0x7FFF_FFFF).contains(&width) && (0..=0x7FFF_FFFF).contains(&height)) {
        // (a negative width and height pass the length check below; the
        // PNG's IHDR holds 0 to 2**31 - 1: DECISIONS §408)
        return raise("ValueError", format!("a PNG is 0 to 2147483647 pixels each way, not {width}x{height}"));
    }
    if rgba.len() as i64 != width * height * 4 {
        return raise("ValueError", format!("expected {} RGBA bytes, got {}", width * height * 4, rgba.len()));
    }
    let stride = (width * 4) as usize;
    let mut raw = Vec::with_capacity(rgba.len() + height as usize);
    for y in 0..height.max(0) as usize {
        raw.push(0);
        raw.extend_from_slice(&rgba[y * stride..(y + 1) * stride]);
    }
    let mut ihdr = (width as u32).to_be_bytes().to_vec();
    ihdr.extend_from_slice(&(height as u32).to_be_bytes());
    ihdr.extend_from_slice(&[8, 6, 0, 0, 0]);
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    out.extend(png_chunk(b"IHDR", &ihdr));
    out.extend(png_chunk(b"IDAT", &zlib::compress(&raw, 9)));
    out.extend(png_chunk(b"IEND", b""));
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn packbits_and_repr() {
        assert_eq!(unpackbits(&[2, 1, 2, 3, 0xfe, 9], 6), vec![1, 2, 3, 9, 9, 9]);
        assert_eq!(unpackbits(&[0x80, 5], 2), vec![0, 0]);
        assert_eq!(repr_bytes(b"lu'i\x00"), "b\"lu'i\\x00\"");
        assert_eq!(unmatte(128, 255), 255);
        assert_eq!(unmatte(0, 7), 7);
    }
}
