//! oncemore.png4: palette PNGs (colour type 3) written and read, the
//! canvas of palette indices they hold, a mask from a gray frame, and a
//! colour's text (step 4, DECISIONS §402). Errors as Python raises them;
//! the IDAT is zlib level 9, byte for byte (zlib.rs).

use crate::errors::{raise, value_error, Result};
use crate::zlib;

pub const SIG: &[u8] = b"\x89PNG\r\n\x1a\n";

/// struct's words for a byte out of range ('B' format since Python 3.12)
fn ubyte_error<T>(py312: bool) -> Result<T> {
    raise(
        "error",
        if py312 {
            "'B' format requires 0 <= number <= 255"
        } else {
            "ubyte format requires 0 <= number <= 255"
        },
    )
}

#[derive(Clone, Debug)]
pub struct Canvas {
    pub width: i64,
    pub height: i64,
    pub pixels: Vec<u8>,
}

fn byte_of(v: i64, many: bool) -> Result<u8> {
    if (0..256).contains(&v) {
        Ok(v as u8)
    } else {
        value_error(if many {
            "bytes must be in range(0, 256)"
        } else {
            "byte must be in range(0, 256)"
        })
    }
}

impl Canvas {
    /// Canvas(width, height, fill)
    pub fn new(width: i64, height: i64, fill: i64) -> Result<Canvas> {
        if width <= 0 || height <= 0 {
            return value_error("canvas size must be positive");
        }
        let fill = byte_of(fill, false)?;
        Ok(Canvas {
            width,
            height,
            pixels: vec![fill; (width * height) as usize],
        })
    }

    fn clip(&self, x0: i64, y0: i64, x1: i64, y1: i64) -> (i64, i64, i64, i64) {
        (x0.max(0), y0.max(0), x1.min(self.width), y1.min(self.height))
    }

    /// fill_rect(x0, y0, x1, y1, index): [x0, x1) x [y0, y1)
    pub fn fill_rect(&mut self, x0: i64, y0: i64, x1: i64, y1: i64, index: i64) -> Result<()> {
        let (x0, y0, x1, y1) = self.clip(x0, y0, x1, y1);
        if x1 <= x0 {
            return Ok(());
        }
        let v = byte_of(index, true)?;
        for y in y0..y1 {
            let o = y * self.width;
            self.pixels[(o + x0) as usize..(o + x1) as usize].fill(v);
        }
        Ok(())
    }

    /// stroke_rect(x0, y0, x1, y1, index, width)
    pub fn stroke_rect(&mut self, x0: i64, y0: i64, x1: i64, y1: i64, index: i64, width: i64) -> Result<()> {
        self.fill_rect(x0, y0, x1, y0 + width, index)?;
        self.fill_rect(x0, y1 - width, x1, y1, index)?;
        self.fill_rect(x0, y0, x0 + width, y1, index)?;
        self.fill_rect(x1 - width, y0, x1, y1, index)
    }

    /// blit_mask(mask, index)
    pub fn blit_mask(&mut self, mask: &Mask, index: i64) -> Result<()> {
        for (x, y) in mask.points() {
            if 0 <= x && x < self.width && 0 <= y && y < self.height {
                self.pixels[(y * self.width + x) as usize] = byte_of(index, false)?;
            }
        }
        Ok(())
    }

    /// get(x, y): a place outside the canvas is no pixel of it (§405)
    pub fn get(&self, x: i64, y: i64) -> Result<u8> {
        if !((0..self.width).contains(&x) && (0..self.height).contains(&y)) {
            return raise(
                "IndexError",
                format!("({x}, {y}) is outside the {}x{} canvas", self.width, self.height),
            );
        }
        Ok(self.pixels[(y * self.width + x) as usize])
    }

    pub fn used_indices(&self) -> Vec<u8> {
        let mut seen = [false; 256];
        for &p in &self.pixels {
            seen[p as usize] = true;
        }
        (0..256).filter(|&i| seen[i]).map(|i| i as u8).collect()
    }
}

/// A binary mask as row runs (y, x0, x1), half-open.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Mask {
    pub width: i64,
    pub height: i64,
    pub runs: Vec<(i64, i64, i64)>,
}

impl Mask {
    /// Mask.from_gray(data, width, height, threshold)
    pub fn from_gray(data: &[u8], width: i64, height: i64, threshold: i64) -> Result<Mask> {
        let mut runs = vec![];
        for y in 0..height.max(0) {
            let from = ((y * width).max(0) as usize).min(data.len());
            let to = (((y + 1) * width).max(0) as usize).min(data.len()).max(from);
            let row = &data[from..to];
            let at = |x: i64| -> Result<i64> {
                match row.get(x as usize) {
                    Some(&v) => Ok(v as i64),
                    None => raise("IndexError", "index out of range"),
                }
            };
            let mut x = 0;
            while x < width {
                if at(x)? >= threshold {
                    let s = x;
                    while x < width && at(x)? >= threshold {
                        x += 1;
                    }
                    runs.push((y, s, x));
                } else {
                    x += 1;
                }
            }
        }
        Ok(Mask { width, height, runs })
    }

    pub fn bbox(&self) -> Option<(i64, i64, i64, i64)> {
        if self.runs.is_empty() {
            return None;
        }
        Some((
            self.runs.iter().map(|r| r.1).min().unwrap(),
            self.runs.iter().map(|r| r.0).min().unwrap(),
            self.runs.iter().map(|r| r.2).max().unwrap(),
            self.runs.iter().map(|r| r.0).max().unwrap() + 1,
        ))
    }

    pub fn points(&self) -> Vec<(i64, i64)> {
        self.runs
            .iter()
            .flat_map(|&(y, x0, x1)| (x0..x1).map(move |x| (x, y)))
            .collect()
    }
}

fn chunk(out: &mut Vec<u8>, kind: &[u8], data: &[u8]) {
    out.extend_from_slice(&(data.len() as u32).to_be_bytes());
    out.extend_from_slice(kind);
    out.extend_from_slice(data);
    let crc = zlib::crc32_update(zlib::crc32(kind), data);
    out.extend_from_slice(&crc.to_be_bytes());
}

/// encode_indexed_png(canvas, palette, bit_depth): `palette` entries are
/// (r, g, b) or (r, g, b, a); `py312`: struct's words of Python 3.12 on.
pub fn encode(canvas: &Canvas, palette: &[Vec<i64>], bit_depth: Option<i64>, py312: bool) -> Result<Vec<u8>> {
    if palette.is_empty() {
        return value_error("palette is empty");
    }
    if canvas.pixels.iter().copied().max().unwrap_or(0) as usize >= palette.len() {
        return value_error("canvas uses an index outside the palette");
    }
    let n = palette.len() as i64;
    let depth = match bit_depth.filter(|&d| d != 0) {
        Some(d) => d,
        None => match [1, 2, 4, 8].into_iter().find(|&d| n <= 1 << d) {
            Some(d) => d,
            None => return value_error("palette has more than 256 entries"),
        },
    };
    // (a palette PNG's bit depths; 16 is for other colour types: §405)
    if ![1, 2, 4, 8].contains(&depth) {
        return value_error(format!("bit depth must be 1, 2, 4 or 8, not {depth}"));
    }
    if n > 1 << depth {
        return value_error(format!("{n} colours do not fit in {depth} bits"));
    }
    let (w, h) = (canvas.width, canvas.height);
    let per_byte = 8 / depth;
    let mut raw = vec![];
    for y in 0..h {
        raw.push(0u8);
        let row = &canvas.pixels[(y * w) as usize..((y + 1) * w) as usize];
        if depth == 8 {
            raw.extend_from_slice(row);
            continue;
        }
        if per_byte == 0 {
            return value_error("range() arg 3 must not be zero");
        }
        let mut i = 0;
        while i < w {
            let mut b: i64 = 0;
            for j in 0..per_byte {
                let v = if i + j < w {
                    row[(i + j) as usize] as i64
                } else {
                    0
                };
                b |= v << (8 - depth * (j + 1));
            }
            raw.push(b as u8);
            i += per_byte;
        }
    }
    let mut plte = vec![];
    for c in palette {
        let three: Vec<i64> = c.iter().take(3).copied().collect();
        if three.len() != 3 {
            return raise(
                "error",
                format!("pack expected 3 items for packing (got {})", three.len()),
            );
        }
        for v in three {
            if !(0..256).contains(&v) {
                return ubyte_error(py312);
            }
            plte.push(v as u8);
        }
    }
    let mut alphas = vec![];
    for c in palette {
        alphas.push(byte_of(if c.len() > 3 { c[3] } else { 255 }, true)?);
    }
    if !(0..256).contains(&depth) {
        return ubyte_error(py312);
    }
    let mut out = SIG.to_vec();
    let mut ihdr = vec![];
    ihdr.extend_from_slice(&(w as u32).to_be_bytes());
    ihdr.extend_from_slice(&(h as u32).to_be_bytes());
    ihdr.extend_from_slice(&[depth as u8, 3, 0, 0, 0]);
    chunk(&mut out, b"IHDR", &ihdr);
    chunk(&mut out, b"PLTE", &plte);
    if alphas.iter().any(|&a| a != 255) {
        let keep = alphas.iter().rposition(|&a| a != 255).map_or(0, |k| k + 1);
        chunk(&mut out, b"tRNS", &alphas[..keep]);
    }
    chunk(&mut out, b"IDAT", &zlib::compress(&raw, 9));
    chunk(&mut out, b"IEND", b"");
    Ok(out)
}

fn be32(b: &[u8]) -> Result<u32> {
    if b.len() != 4 {
        return raise("error", "unpack requires a buffer of 4 bytes");
    }
    Ok(u32::from_be_bytes([b[0], b[1], b[2], b[3]]))
}

fn slice(d: &[u8], a: usize, b: usize) -> &[u8] {
    &d[a.min(d.len())..b.min(d.len()).max(a.min(d.len()))]
}

/// read_indexed_png(data): the canvas and the palette (r, g, b, a)
pub fn read(data: &[u8]) -> Result<(Canvas, Vec<[u8; 4]>)> {
    if data.get(..8) != Some(SIG) {
        return value_error("not a PNG");
    }
    let mut pos = 8usize;
    let (mut ihdr, mut plte, mut trns, mut idat): (Option<Vec<u8>>, Vec<u8>, Vec<u8>, Vec<u8>) =
        (None, vec![], vec![], vec![]);
    while pos < data.len() {
        let length = be32(slice(data, pos, pos + 4))? as usize;
        let kind = slice(data, pos + 4, pos + 8);
        let body = slice(data, pos + 8, pos + 8 + length);
        let crc = be32(slice(data, pos + 8 + length, pos + 12 + length))?;
        if zlib::crc32_update(zlib::crc32(kind), body) != crc {
            return value_error(format!("bad CRC in {}", crate::zip::bytes_repr(kind)));
        }
        pos += 12 + length;
        match kind {
            b"IHDR" => {
                if body.len() != 13 {
                    return raise("error", "unpack requires a buffer of 13 bytes");
                }
                ihdr = Some(body.to_vec());
            }
            b"PLTE" => plte = body.to_vec(),
            b"tRNS" => trns = body.to_vec(),
            b"IDAT" => idat.extend_from_slice(body),
            b"IEND" => break,
            _ => {}
        }
    }
    let Some(ihdr) = ihdr else {
        return value_error("missing IHDR");
    };
    let w = u32::from_be_bytes([ihdr[0], ihdr[1], ihdr[2], ihdr[3]]) as i64;
    let h = u32::from_be_bytes([ihdr[4], ihdr[5], ihdr[6], ihdr[7]]) as i64;
    let (depth, ctype, interlace) = (ihdr[8] as i64, ihdr[9], ihdr[12]);
    if ctype != 3 || interlace != 0 {
        return value_error("only non-interlaced palette PNGs are supported");
    }
    if ![1, 2, 4, 8].contains(&depth) {
        return value_error(format!(
            "bit depth {depth} is not one of a palette PNG (1, 2, 4 or 8)"
        ));
    }
    let raw = zlib::decompress(&idat).or_else(|m| raise("error", m))?;
    let stride = ((w * depth + 7) / 8) as usize;
    let mut canvas = Canvas::new(w, h, 0)?;
    let mut prev = vec![0u8; stride];
    let mut pos = 0usize;
    for y in 0..h {
        let Some(&ftype) = raw.get(pos) else {
            return raise("IndexError", "index out of range");
        };
        let mut line = slice(&raw, pos + 1, pos + 1 + stride).to_vec();
        pos += 1 + stride;
        unfilter(ftype, &mut line, &prev)?;
        if depth == 0 {
            return raise("ZeroDivisionError", "integer division or modulo by zero");
        }
        let per_byte = 8 / depth;
        let mask = if depth < 63 { (1i64 << depth) - 1 } else { -1 };
        for x in 0..w {
            let v = if depth == 8 {
                match line.get(x as usize) {
                    Some(&v) => v,
                    None => return raise("IndexError", "bytearray index out of range"),
                }
            } else {
                if per_byte == 0 {
                    return raise("ZeroDivisionError", "integer division or modulo by zero");
                }
                let Some(&b) = line.get((x / per_byte) as usize) else {
                    return raise("IndexError", "bytearray index out of range");
                };
                let shift = 8 - depth * ((x % per_byte) + 1);
                ((b as i64 >> shift) & mask) as u8
            };
            canvas.pixels[(y * w + x) as usize] = v;
        }
        prev = line;
    }
    let palette = (0..plte.len() / 3)
        .map(|i| {
            [
                plte[3 * i],
                plte[3 * i + 1],
                plte[3 * i + 2],
                trns.get(i).copied().unwrap_or(255),
            ]
        })
        .collect();
    Ok((canvas, palette))
}

fn unfilter(ftype: u8, line: &mut [u8], prev: &[u8]) -> Result<()> {
    for i in 0..line.len() {
        let a = if i >= 1 { line[i - 1] as i64 } else { 0 };
        let b = prev[i] as i64;
        let c = if i >= 1 { prev[i - 1] as i64 } else { 0 };
        let x = line[i] as i64;
        line[i] = match ftype {
            0 => continue,
            1 => (x + a) & 0xff,
            2 => (x + b) & 0xff,
            3 => (x + ((a + b) >> 1)) & 0xff,
            4 => {
                let p = a + b - c;
                let (pa, pb, pc) = ((p - a).abs(), (p - b).abs(), (p - c).abs());
                let pr = if pa <= pb && pa <= pc {
                    a
                } else if pb <= pc {
                    b
                } else {
                    c
                };
                (x + pr) & 0xff
            }
            _ => return value_error(format!("unknown PNG filter {ftype}")),
        } as u8;
    }
    Ok(())
}

/// int(s, 16) as Python reads it: spaces around, a sign, digits of any
/// script, underscores between digits
fn int16(s: &str) -> Option<i64> {
    let t = crate::unicode::strip(s);
    let mut chars = t.chars().peekable();
    let neg = match chars.peek() {
        Some('-') => {
            chars.next();
            true
        }
        Some('+') => {
            chars.next();
            false
        }
        _ => false,
    };
    let rest: Vec<char> = chars.collect();
    let mut body: &[char] = &rest;
    if body.len() >= 2 && body[0] == '0' && (body[1] == 'x' || body[1] == 'X') {
        body = &body[2..];
        if body.first() == Some(&'_') {
            body = &body[1..];
        }
    }
    if body.is_empty() || body[0] == '_' || body[body.len() - 1] == '_' {
        return None;
    }
    let mut v: i64 = 0;
    let mut last_underscore = false;
    for &c in body {
        if c == '_' {
            if last_underscore {
                return None;
            }
            last_underscore = true;
            continue;
        }
        last_underscore = false;
        let d = match c {
            'a'..='f' => c as i64 - 'a' as i64 + 10,
            'A'..='F' => c as i64 - 'A' as i64 + 10,
            _ => crate::unicode::decimal(c)? as i64,
        };
        v = v * 16 + d;
    }
    Some(if neg { -v } else { v })
}

/// parse_color(value): '#RRGGBB' or '#RRGGBBAA'
pub fn parse_color(value: &str) -> Result<[i64; 4]> {
    let s: Vec<char> = value.trim_start_matches('#').chars().collect();
    // (hex digits only: int(s, 16) also takes signs, underscores, spaces
    // and other scripts' digits; §405)
    if (s.len() != 6 && s.len() != 8) || !s.iter().all(|c| c.is_ascii_hexdigit()) {
        return value_error(format!("invalid colour {}", crate::py::repr_str(value)));
    }
    let part = |k: usize| -> Result<i64> {
        let t: String = s[k..k + 2].iter().collect();
        int16(&t).map_or_else(
            || {
                value_error(format!(
                    "invalid literal for int() with base 16: {}",
                    crate::py::repr_str(&t)
                ))
            },
            Ok,
        )
    };
    let (r, g, b) = (part(0)?, part(2)?, part(4)?);
    let a = if s.len() == 8 { part(6)? } else { 255 };
    Ok([r, g, b, a])
}
