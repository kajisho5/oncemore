//! oncemore/h264disc.py: a copied H.264 picture made a Blu-ray's own,
//! without encoding it again (DECISIONS §478). The headers of the stream are
//! written anew as the BDAV stream goes by; the pictures stay as they are.

use crate::errors::{raise, PyErr, Result};
use crate::py;
use std::io::{Read, Write};

const HIGH_PROFILES: [u32; 13] = [100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135];
pub const CPB: i64 = 30_000_000;
const FILL: f64 = 0.9;

/// RATES[level]: bits a second a level is read at
pub fn rate_of(level: u32) -> i64 {
    match level {
        40 => 24_000_000,
        // (1080p at 50 or 59.94 on AVCHD: its whole stream's rate; 2.0)
        42 => 28_000_000,
        _ => 40_000_000,
    }
}

fn cannot<T>(m: impl Into<String>) -> Result<T> {
    raise("CannotCopy", m)
}

/// Reads bits, as 7.2 has it.
struct Bits<'a> {
    data: &'a [u8],
    size: usize,
    pos: usize,
}

impl<'a> Bits<'a> {
    fn new(data: &'a [u8]) -> Bits<'a> {
        Bits { data, size: data.len() * 8, pos: 0 }
    }

    fn u(&mut self, n: usize) -> Result<u64> {
        if self.pos + n > self.size {
            self.pos += n;
            return cannot("a header is cut short");
        }
        let mut v = 0u64;
        for _ in 0..n {
            v = v << 1 | (self.data[self.pos >> 3] >> (7 - (self.pos & 7)) & 1) as u64;
            self.pos += 1;
        }
        Ok(v)
    }

    fn ue(&mut self) -> Result<u64> {
        let mut zeros = 0;
        while self.u(1)? == 0 {
            zeros += 1;
            if zeros > 32 {
                return cannot("a header cannot be read");
            }
        }
        Ok((1u64 << zeros) - 1 + self.u(zeros)?)
    }

    fn se(&mut self) -> Result<i64> {
        let k = self.ue()? as i64;
        Ok(if k & 1 == 1 { (k + 1) / 2 } else { -(k / 2) })
    }

    /// The place of the stop bit: the last 1.
    fn end(&self) -> usize {
        let mut i = self.data.len();
        while i > 0 && self.data[i - 1] == 0 {
            i -= 1;
        }
        if i == 0 {
            return self.size;
        }
        i * 8 - 1 - self.data[i - 1].trailing_zeros() as usize
    }
}

/// Writes bits.
#[derive(Default)]
struct Out {
    data: Vec<u8>,
    size: usize,
}

impl Out {
    fn bit(&mut self, b: u64) {
        if self.size & 7 == 0 {
            self.data.push(0);
        }
        if b & 1 == 1 {
            self.data[self.size >> 3] |= 0x80 >> (self.size & 7);
        }
        self.size += 1;
    }

    fn u(&mut self, x: u64, n: usize) {
        for k in (0..n).rev() {
            self.bit(x >> k);
        }
    }

    fn ue(&mut self, x: u64) {
        let n = 64 - (x + 1).leading_zeros() as usize;
        self.u(x + 1, 2 * n - 1);
    }

    /// The bits `start` to `end` of `bits` as they are.
    fn take(&mut self, bits: &Bits, start: usize, end: usize) {
        let mut at = start;
        while at < end && self.size & 7 != 0 {
            self.bit((bits.data[at >> 3] >> (7 - (at & 7))) as u64);
            at += 1;
        }
        // (whole bytes at a time: a CAVLC slice is moved by one bit to its end)
        while at + 8 <= end {
            let (i, s) = (at >> 3, at & 7);
            let b = if s == 0 { bits.data[i] } else { bits.data[i] << s | bits.data[i + 1] >> (8 - s) };
            self.data.push(b);
            self.size += 8;
            at += 8;
        }
        while at < end {
            self.bit((bits.data[at >> 3] >> (7 - (at & 7))) as u64);
            at += 1;
        }
    }

    fn trail(&mut self) {
        self.bit(1);
        while self.size & 7 != 0 {
            self.bit(0);
        }
    }
}

fn unescape(nal: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(nal.len());
    let mut i = 0;
    while i < nal.len() {
        if nal[i] == 0 && nal[i..].starts_with(b"\0\0\x03") {
            out.extend_from_slice(b"\0\0");
            i += 3;
        } else {
            out.push(nal[i]);
            i += 1;
        }
    }
    out
}

fn escape(first: u8, data: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(data.len() + data.len() / 64 + 4);
    out.push(first);
    let mut zeros = 0;
    for &b in data {
        if zeros >= 2 && b <= 3 {
            out.push(3);
            zeros = 0;
        }
        out.push(b);
        zeros = if b == 0 { zeros + 1 } else { 0 };
    }
    out
}

fn skip_scaling_lists(r: &mut Bits) -> Result<()> {
    for k in 0..8 {
        if r.u(1)? == 1 {
            let (mut last, mut following) = (8i64, 8i64);
            for _ in 0..if k < 6 { 16 } else { 64 } {
                if following != 0 {
                    following = (last + r.se()?).rem_euclid(256);
                }
                if following != 0 {
                    last = following;
                }
            }
        }
    }
    Ok(())
}

fn skip_hrd(r: &mut Bits) -> Result<()> {
    let n = r.ue()? + 1;
    r.u(8)?;
    for _ in 0..n {
        r.ue()?;
        r.ue()?;
        r.u(1)?;
    }
    r.u(20)?;
    Ok(())
}

fn vui(r: &mut Bits, w: &mut Out, tick: (i64, i64), level: u32) -> Result<()> {
    w.u(1, 1);
    let old = r.u(1)? == 1;
    let start = r.pos;
    if old {
        if r.u(1)? == 1 && r.u(8)? == 255 {
            r.u(32)?;
        }
        if r.u(1)? == 1 {
            r.u(1)?;
        }
        if r.u(1)? == 1 {
            r.u(4)?;
            if r.u(1)? == 1 {
                r.u(24)?;
            }
        }
        if r.u(1)? == 1 {
            r.ue()?;
            r.ue()?;
        }
        w.take(r, start, r.pos);
        if r.u(1)? == 1 {
            r.u(32)?;
            r.u(32)?;
            r.u(1)?;
        }
        let mut any = false;
        for _ in 0..2 {
            if r.u(1)? == 1 {
                skip_hrd(r)?;
                any = true;
            }
        }
        if any {
            r.u(1)?;
        }
        r.u(1)?;
    } else {
        w.u(0, 4);
    }
    w.u(1, 1);
    w.u(tick.0 as u64, 32);
    w.u(tick.1 as u64, 32);
    w.u(1, 1);
    w.u(1, 1);
    w.ue(0);
    w.u(0, 4);
    w.u(3, 4);
    w.ue((rate_of(level) / 64 - 1) as u64);
    w.ue((CPB / 128 - 1) as u64);
    w.u(0, 1);
    w.u(19, 5);
    w.u(9, 5);
    w.u(6, 5);
    w.u(0, 5);
    w.u(0, 1);
    w.u(0, 1);
    w.u(1, 1);
    if old {
        w.take(r, r.pos, r.end());
    } else {
        w.u(0, 1);
    }
    Ok(())
}

/// What a slice header needs of its sequence parameter set.
#[derive(Clone, Default)]
struct Sequence {
    id: u64,
    frame_num: usize,
    poc: u64,
    lsb: usize,
    always_zero: bool,
    add: bool,
}

fn sequence(nal: &[u8], fields: bool, tick: (i64, i64), level: u32) -> Result<(Vec<u8>, Sequence)> {
    let body = unescape(&nal[1..]);
    let (mut r, mut w, mut info) = (Bits::new(&body), Out::default(), Sequence::default());
    let (profile, flags, source) = (r.u(8)?, r.u(8)?, r.u(8)?);
    if source > level.max(41) as u64 {
        return cannot(format!("level {}", py::fixed(source as f64 / 10.0, 1)));
    }
    w.u(profile, 8);
    w.u(flags, 8);
    w.u(level as u64, 8);
    let start = r.pos;
    info.id = r.ue()?;
    if HIGH_PROFILES.contains(&(profile as u32)) {
        if r.ue()? != 1 {
            return cannot("not 4:2:0");
        }
        r.ue()?;
        r.ue()?;
        r.u(1)?;
        if r.u(1)? == 1 {
            skip_scaling_lists(&mut r)?;
        }
    }
    info.frame_num = r.ue()? as usize + 4;
    info.poc = r.ue()?;
    if info.poc == 0 {
        info.lsb = r.ue()? as usize + 4;
    } else if info.poc == 1 {
        info.always_zero = r.u(1)? == 1;
        r.se()?;
        r.se()?;
        for _ in 0..r.ue()? {
            r.se()?;
        }
    }
    r.ue()?;
    r.u(1)?;
    r.ue()?;
    let before_height = r.pos;
    let height = r.ue()? + 1;
    let frames_only = r.u(1)? == 1;
    info.add = fields && frames_only;
    if info.add {
        if height % 2 == 1 {
            return cannot("an odd number of macroblock rows");
        }
        if r.u(1)? == 0 {
            return cannot("direct_8x8_inference_flag is 0");
        }
        w.take(&r, start, before_height);
        w.ue(height / 2 - 1);
        w.u(0, 1);
        w.u(0, 1);
        w.u(1, 1);
        let crop = r.u(1)?;
        w.u(crop, 1);
        if crop == 1 {
            let (left, right, top, bottom) = (r.ue()?, r.ue()?, r.ue()?, r.ue()?);
            if top % 2 == 1 || bottom % 2 == 1 {
                return cannot("a crop of an odd number of field lines");
            }
            for x in [left, right, top / 2, bottom / 2] {
                w.ue(x);
            }
        }
    } else {
        if !frames_only {
            r.u(1)?;
        }
        r.u(1)?;
        if r.u(1)? == 1 {
            for _ in 0..4 {
                r.ue()?;
            }
        }
        w.take(&r, start, r.pos);
    }
    vui(&mut r, &mut w, tick, level)?;
    w.trail();
    Ok((escape(nal[0], &w.data), info))
}

/// What a slice header needs of its picture parameter set.
#[derive(Clone, Default)]
struct PictureSet {
    id: u64,
    sequence: u64,
    cabac: bool,
    bottom: bool,
    l0: u64,
    l1: u64,
    weighted: bool,
    weighted_b: u64,
    deblocking: bool,
    redundant: bool,
}

fn picture_set(nal: &[u8]) -> Result<PictureSet> {
    let body = unescape(&nal[1..]);
    let mut r = Bits::new(&body);
    let mut p = PictureSet { id: r.ue()?, sequence: r.ue()?, cabac: r.u(1)? == 1, bottom: r.u(1)? == 1, ..Default::default() };
    if r.ue()? != 0 {
        return cannot("slice groups");
    }
    p.l0 = r.ue()? + 1;
    p.l1 = r.ue()? + 1;
    p.weighted = r.u(1)? == 1;
    p.weighted_b = r.u(2)?;
    r.se()?;
    r.se()?;
    r.se()?;
    p.deblocking = r.u(1)? == 1;
    r.u(1)?;
    p.redundant = r.u(1)? == 1;
    Ok(p)
}

const HEADER: usize = 1024;

fn no_key<T>() -> Result<T> {
    raise("KeyError", "")
}

fn slice_with_flag(nal: &[u8], sequences: &[Sequence], pictures: &[PictureSet]) -> Result<Vec<u8>> {
    let (reference, kind) = (nal[0] >> 5 & 3, nal[0] & 31);
    let body = unescape(&nal[1..]);
    let mut r = Bits::new(&body[..body.len().min(HEADER)]);
    r.ue()?;
    let st = r.ue()? % 5;
    let id = r.ue()?;
    let Some(p) = pictures.iter().find(|p| p.id == id) else { return no_key() };
    let Some(s) = sequences.iter().find(|s| s.id == p.sequence) else { return no_key() };
    r.u(s.frame_num)?;
    let at = r.pos;
    if kind == 5 {
        r.ue()?;
    }
    if s.poc == 0 {
        r.u(s.lsb)?;
        if p.bottom {
            r.se()?;
        }
    } else if s.poc == 1 && !s.always_zero {
        r.se()?;
        if p.bottom {
            r.se()?;
        }
    }
    let mut w = Out::default();
    if p.cabac {
        if p.redundant {
            r.ue()?;
        }
        if st == 1 {
            r.u(1)?;
        }
        let (mut l0, mut l1) = (p.l0, p.l1);
        if matches!(st, 0 | 1 | 3) && r.u(1)? == 1 {
            l0 = r.ue()? + 1;
            if st == 1 {
                l1 = r.ue()? + 1;
            }
        }
        for _ in 0..match st {
            0 | 3 => 1,
            1 => 2,
            _ => 0,
        } {
            if r.u(1)? == 1 {
                while r.ue()? != 3 {
                    r.ue()?;
                }
            }
        }
        if (p.weighted && matches!(st, 0 | 3)) || (p.weighted_b == 1 && st == 1) {
            r.ue()?;
            r.ue()?;
            for n in if st == 1 { vec![l0, l1] } else { vec![l0] } {
                for _ in 0..n {
                    if r.u(1)? == 1 {
                        r.se()?;
                        r.se()?;
                    }
                    if r.u(1)? == 1 {
                        for _ in 0..4 {
                            r.se()?;
                        }
                    }
                }
            }
        }
        if reference != 0 {
            if kind == 5 {
                r.u(2)?;
            } else if r.u(1)? == 1 {
                loop {
                    let op = r.ue()?;
                    if op == 0 {
                        break;
                    }
                    if op != 5 {
                        r.ue()?;
                    }
                    if op == 3 {
                        r.ue()?;
                    }
                }
            }
        }
        if matches!(st, 0 | 1 | 3) {
            r.ue()?;
        }
        r.se()?;
        if matches!(st, 3 | 4) {
            if st == 3 {
                r.u(1)?;
            }
            r.se()?;
        }
        if p.deblocking && r.ue()? != 1 {
            r.se()?;
            r.se()?;
        }
        w.take(&r, 0, at);
        w.u(0, 1);
        w.take(&r, at, r.pos);
        while w.size & 7 != 0 {
            w.bit(1);
        }
        w.data.extend_from_slice(&body[r.pos.div_ceil(8)..]);
        return Ok(escape(nal[0], &w.data));
    }
    let whole = Bits::new(&body);
    w.take(&whole, 0, at);
    w.u(0, 1);
    w.take(&whole, at, whole.end());
    w.trail();
    Ok(escape(nal[0], &w.data))
}

fn sei(kind: u8, payload: &[u8]) -> Vec<u8> {
    let mut d = vec![kind, payload.len() as u8];
    d.extend_from_slice(payload);
    d.push(0x80);
    escape(6, &d)
}

fn without_timing(nal: &[u8]) -> Result<Option<Vec<u8>>> {
    let data = unescape(&nal[1..]);
    let (mut i, mut keep) = (0usize, vec![]);
    let at = |i: usize| -> Result<u8> {
        match data.get(i) {
            Some(b) => Ok(*b),
            None => raise("IndexError", "index out of range"),
        }
    };
    while i + 1 < data.len() && data[i..] != [0x80] {
        let (start, mut kind, mut size) = (i, 0usize, 0usize);
        while at(i)? == 255 {
            kind += 255;
            i += 1;
        }
        kind += at(i)? as usize;
        i += 1;
        while at(i)? == 255 {
            size += 255;
            i += 1;
        }
        size += at(i)? as usize;
        i += 1 + size;
        if kind > 1 {
            keep.extend_from_slice(&data[start.min(data.len())..i.min(data.len())]);
        }
    }
    if keep.is_empty() {
        return Ok(None);
    }
    keep.push(0x80);
    Ok(Some(escape(nal[0], &keep)))
}

/// The NAL units of a picture (Annex B).
fn units(es: &[u8]) -> Vec<&[u8]> {
    let mut marks = vec![];
    let mut i = 0;
    while i + 3 <= es.len() {
        if es[i + 2] > 1 {
            i += 3;
        } else if es[i] == 0 && es[i + 1] == 0 && es[i + 2] == 1 {
            marks.push(i + 3);
            i += 3;
        } else {
            i += 1;
        }
    }
    let mut out = vec![];
    for (k, &a) in marks.iter().enumerate() {
        let mut b = marks.get(k + 1).map_or(es.len(), |m| m - 3);
        while b > a && es[b - 1] == 0 {
            b -= 1;
        }
        out.push(&es[a..b]);
    }
    out
}

/// The pictures of one stream, written anew one after another.
pub struct Pictures {
    fields: bool,
    tick: (i64, i64),
    level: u32,
    sequences: Vec<Sequence>,
    pictures: Vec<PictureSet>,
    wait: i64,
    count: i64,
    since: i64,
    arrived: Option<f64>,
    pub late: i64,
}

impl Pictures {
    pub fn new(fps: (i64, i64), fields: bool, level: u32) -> Pictures {
        Pictures {
            fields,
            tick: (fps.1, fps.0 * 2),
            level,
            sequences: vec![],
            pictures: vec![],
            wait: py::round_i(90000.0 * FILL * CPB as f64 / rate_of(level) as f64),
            count: 0,
            since: 0,
            arrived: None,
            late: 0,
        }
    }

    pub fn picture(&mut self, es: &[u8], ahead: i64) -> Result<Vec<u8>> {
        match self.written(es, ahead) {
            Err(e) if e.kind == "KeyError" || e.kind == "IndexError" => cannot("a header cannot be read"),
            r => r,
        }
    }

    fn written(&mut self, es: &[u8], ahead: i64) -> Result<Vec<u8>> {
        let (mut head, mut others, mut slices): (Vec<Vec<u8>>, Vec<Vec<u8>>, Vec<Vec<u8>>) = (vec![], vec![], vec![]);
        let (mut key, mut aud) = (false, b"\x09\xf0".to_vec());
        for nal in units(es) {
            let Some(&first) = nal.first() else { return raise("IndexError", "index out of range") };
            match first & 31 {
                7 => {
                    let (new, info) = sequence(nal, self.fields, self.tick, self.level)?;
                    match self.sequences.iter_mut().find(|s| s.id == info.id) {
                        Some(s) => *s = info,
                        None => self.sequences.push(info),
                    }
                    if !head.contains(&new) {
                        head.push(new);
                    }
                    key = true;
                }
                8 => {
                    let p = picture_set(nal)?;
                    match self.pictures.iter_mut().find(|q| q.id == p.id) {
                        Some(q) => *q = p,
                        None => self.pictures.push(p),
                    }
                    if !head.iter().any(|h| h == nal) {
                        head.push(nal.to_vec());
                    }
                }
                6 => others.extend(without_timing(nal)?),
                1 | 5 => {
                    let mut start = unescape(&nal[1..nal.len().min(40)]);
                    start.extend_from_slice(&[0; 8]);
                    let mut r = Bits::new(&start);
                    r.ue()?;
                    r.ue()?;
                    let id = r.ue()?;
                    let Some(p) = self.pictures.iter().find(|p| p.id == id) else {
                        return cannot("a picture without its parameter sets");
                    };
                    let Some(s) = self.sequences.iter().find(|s| s.id == p.sequence) else {
                        return cannot("a picture without its parameter sets");
                    };
                    slices.push(if s.add { slice_with_flag(nal, &self.sequences, &self.pictures)? } else { nal.to_vec() });
                }
                2..=4 => return cannot("data partitions"),
                9 => aud = nal.to_vec(),
                10..=12 => {}
                _ => others.push(nal.to_vec()),
            }
        }
        let each = (2 * self.tick.0) as f64 / self.tick.1 as f64;
        if !key && self.since >= py::round_i(1.0 / each) {
            return cannot("a group of pictures is longer than a second");
        }
        let decoded = self.count as f64 * each;
        let mut timing = Out::default();
        timing.u((self.since * 2).min(1023) as u64, 10);
        timing.u(py::round_i(ahead as f64 / 45000.0 / each).clamp(0, 127) as u64, 7);
        timing.u(0, 4);
        timing.u(0, 1);
        timing.trail();
        let mut rest = others;
        rest.push(sei(1, &timing.data));
        rest.append(&mut slices);
        if key {
            let left = match self.arrived {
                None => self.wait,
                Some(a) => self.wait.min((90000.0 * (decoded - a)) as i64).max(1),
            };
            let mut period = Out::default();
            period.ue(self.sequences[0].id);
            period.u(left as u64, 20);
            period.u((self.wait - left) as u64, 20);
            if period.size & 7 != 0 {
                period.trail();
            }
            rest.insert(0, sei(0, &period.data));
            self.since = 0;
        }
        let mut new = vec![];
        for n in std::iter::once(&aud).chain(head.iter()) {
            new.extend_from_slice(b"\0\0\0\x01");
            new.extend_from_slice(n);
        }
        for n in &rest {
            new.extend_from_slice(b"\0\0\x01");
            new.extend_from_slice(n);
        }
        let begins = decoded - self.wait as f64 / 90000.0;
        let start = self.arrived.map_or(begins, |a| a.max(begins));
        let arrived = start + (new.len() * 8) as f64 / rate_of(self.level) as f64;
        self.arrived = Some(arrived);
        if arrived > decoded + 1e-9 {
            if self.level < 41 {
                return raise("TooFast", "more than level 4.0 reads");
            }
            self.late += 1;
        }
        self.count += 1;
        self.since += 1;
        Ok(new)
    }
}

/// why_not(es, fps, fields): why the headers cannot be written anew
pub fn why_not(es: &[u8], fps: (i64, i64), fields: bool) -> Option<String> {
    match Pictures::new(fps, fields, 41).picture(es, 0) {
        Ok(_) => None,
        Err(e) => Some(e.message),
    }
}

/// (the packet's adaptation field without its stuffing, its payload)
fn packet_head(p: &[u8]) -> Result<(Vec<u8>, &[u8])> {
    let how = p[7] >> 4 & 3;
    if how == 1 {
        return Ok((vec![], &p[8..]));
    }
    let size = p[8] as usize;
    let mut field = p[9..(9 + size).min(192)].to_vec();
    if !field.is_empty() && field[0] & 0x1F != 0 {
        if field[0] & 7 != 0 {
            return cannot("a packet of its own kind");
        }
        let n = 1 + if field[0] & 0x10 != 0 { 6 } else { 0 } + if field[0] & 8 != 0 { 6 } else { 0 };
        field.truncate(n);
    } else if !field.is_empty() && field[0] != 0 {
        field.truncate(1);
    } else {
        field.clear();
    }
    Ok((field, if how == 3 { &p[(9 + size).min(192)..] } else { &[] }))
}

fn packet(stamp: &[u8], start: bool, counter: u8, field: &[u8], data: &[u8]) -> (Vec<u8>, usize) {
    let room = 184 - if field.is_empty() { 0 } else { field.len() + 1 };
    let part = &data[..data.len().min(room)];
    let mut empty = room - part.len();
    let mut f = vec![];
    if empty > 0 || !field.is_empty() {
        let mut inner = field.to_vec();
        if field.is_empty() {
            if empty != 1 {
                inner.push(0);
            }
            empty -= 1 + inner.len();
        }
        f.push((inner.len() + empty) as u8);
        f.extend(inner);
        f.extend(std::iter::repeat_n(0xFF, empty));
    }
    let mut out = stamp.to_vec();
    out.push(0x47);
    out.push(if start { 0x50 } else { 0x10 });
    out.push(0x11);
    out.push(if part.is_empty() { 0 } else { 0x10 } | if f.is_empty() { 0 } else { 0x20 } | counter);
    out.extend(f);
    out.extend_from_slice(part);
    (out, part.len())
}

fn null(p: &[u8]) -> bool {
    p[6] == 0xFF && p[5] & 0x1F == 0x1F
}

fn time(p: &[u8], i: usize) -> i64 {
    let b = |k: usize| p[i + k] as i64;
    (b(0) >> 1 & 7) << 30 | ((b(1) << 8 | b(2)) >> 1) << 15 | (b(3) << 8 | b(4)) >> 1
}

/// `through` for run_ffmpeg: null packets left out, pictures written anew.
pub struct Rewriter<'a> {
    pub pictures: &'a mut Pictures,
    counter: Option<u8>,
}

impl<'a> Rewriter<'a> {
    pub fn new(pictures: &'a mut Pictures) -> Rewriter<'a> {
        Rewriter { pictures, counter: None }
    }

    pub fn run(&mut self, src: &mut dyn Read, dst: &mut dyn Write, chunk: usize) -> Result<()> {
        let put = |dst: &mut dyn Write, d: &[u8]| -> Result<()> {
            dst.write_all(d).map_err(|e| PyErr { kind: "OSError".into(), message: e.to_string() })
        };
        let mut rest: Vec<u8> = vec![];
        let (mut held, mut video): (Vec<Vec<u8>>, Vec<usize>) = (vec![], vec![]);
        loop {
            let data = crate::bluray::read_up_to(src, chunk)?;
            if data.is_empty() {
                break;
            }
            let mut buf = std::mem::take(&mut rest);
            buf.extend_from_slice(&data);
            let end = buf.len() - buf.len() % 192;
            let mut was_null = false;
            for p in buf[..end].chunks_exact(192) {
                if null(p) {
                    // (one is enough: a picture grows by less)
                    if !video.is_empty() && !was_null {
                        held.push(p.to_vec());
                    }
                    was_null = true;
                    continue;
                }
                was_null = false;
                if p[6] == 0x11 && p[5] & 0x1F == 0x10 {
                    if p[5] & 0x40 != 0 && !video.is_empty() {
                        let d = self.done(&held, &video)?;
                        put(dst, &d)?;
                        held.clear();
                        video.clear();
                    }
                    if !video.is_empty() || p[5] & 0x40 != 0 {
                        video.push(held.len());
                    }
                }
                held.push(p.to_vec());
            }
            if video.is_empty() && !held.is_empty() {
                put(dst, &held.concat())?;
                held.clear();
            }
            rest = buf[end..].to_vec();
        }
        let d = if video.is_empty() { held.concat() } else { self.done(&held, &video)? };
        put(dst, &d)?;
        put(dst, &rest)
    }

    fn done(&mut self, held: &[Vec<u8>], video: &[usize]) -> Result<Vec<u8>> {
        let (mut fields, mut pes) = (vec![], vec![]);
        for &k in video {
            let (f, part) = packet_head(&held[k])?;
            fields.push(f);
            pes.extend_from_slice(part);
        }
        if pes.len() < 19 || !pes.starts_with(b"\0\0\x01") {
            return cannot("a picture that does not start its packet");
        }
        let mut counter = self.counter.unwrap_or(held[video[0]][7] & 15);
        let head = 9 + pes[8] as usize;
        let shown = time(&pes, 9);
        let decoded = if pes[7] & 0x40 != 0 { time(&pes, 14) } else { shown };
        let new = self.pictures.picture(&pes[head..], (shown - decoded).rem_euclid(1 << 33))?;
        if pes[4] != 0 || pes[5] != 0 {
            let size = new.len() + head - 6;
            let size = if size < 65536 { size as u16 } else { 0 };
            pes[4..6].copy_from_slice(&size.to_be_bytes());
        }
        pes.truncate(head);
        pes.extend_from_slice(&new);
        let data = pes;
        let mut out: Vec<Vec<u8>> = held.to_vec();
        let (mut k, mut at) = (0usize, 0usize);
        let mut last = video[video.len() - 1];
        let mut spare = (last + 1..held.len()).filter(|&i| null(&held[i]));
        while at < data.len() || k < video.len() {
            let (slot, field): (Option<usize>, &[u8]) = if k < video.len() {
                if at >= data.len() && fields[k].is_empty() {
                    out[video[k]].clear();
                    k += 1;
                    continue;
                }
                (Some(video[k]), &fields[k])
            } else {
                (spare.next(), &[])
            };
            let stamp = &held[slot.unwrap_or(last)][..4];
            let number = if at < data.len() { counter } else { counter.wrapping_sub(1) & 15 };
            let (p, n) = packet(stamp, k == 0, number, field, &data[at.min(data.len())..(at + 184).min(data.len())]);
            if n > 0 {
                counter = (counter + 1) & 15;
            }
            match slot {
                None => out[last].extend(p),
                Some(i) => {
                    out[i] = p;
                    last = i;
                }
            }
            at += n;
            k += 1;
        }
        self.counter = Some(counter);
        Ok(out.into_iter().filter(|x| !(x.len() == 192 && null(x))).flatten().collect())
    }
}
