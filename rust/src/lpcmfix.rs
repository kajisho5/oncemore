//! oncemore.lpcmfix: the LPCM private-stream headers ffmpeg writes into a
//! DVD program stream, repaired in place. Each PES's frame count and
//! first-frame pointer are worked out from the packet's byte position in
//! its audio stream; for a 20- or 24-bit stream the PTS too is put on the
//! first 1/600 s frame the pointer names (DECISIONS §222). The Python
//! module's docstring says why.

use std::collections::HashMap;
use std::io::{Read, Seek, SeekFrom, Write};

use crate::errors::{raise, Result};
use crate::py::repr_str;

/// 1/600 s in 90 kHz ticks.
const FRAME_TICKS: u64 = 150;

/// Bytes per 1/600 s from the second LPCM header byte.
pub fn frame_bytes(hdr1: u8) -> u64 {
    let (quant, freq, ch) = (hdr1 >> 6, (hdr1 >> 4) & 3, (hdr1 & 7) as u64 + 1);
    let samples = if freq == 1 { 160 } else { 80 };
    let bits = match quant {
        1 => 20,
        2 => 24,
        _ => 16,
    };
    samples * ch * bits / 8
}

pub(crate) fn read_pts(b: &[u8]) -> u64 {
    (((b[0] >> 1) & 7) as u64) << 30
        | (b[1] as u64) << 22
        | ((b[2] >> 1) as u64) << 15
        | (b[3] as u64) << 7
        | (b[4] >> 1) as u64
}

/// A 33-bit PTS into the 5 bytes of `b`, keeping their 4-bit prefix.
pub(crate) fn write_pts(b: &mut [u8], pts: u64) {
    let pts = pts & ((1 << 33) - 1);
    b[0] = (b[0] & 0xF0) | ((pts >> 29) & 0x0E) as u8 | 1;
    b[1] = ((pts >> 22) & 0xFF) as u8;
    b[2] = ((pts >> 14) & 0xFE) as u8 | 1;
    b[3] = ((pts >> 7) & 0xFF) as u8;
    b[4] = ((pts << 1) & 0xFE) as u8 | 1;
}

/// What fix_buffer remembers between buffers: per substream, the bytes seen
/// so far, and for a 20- or 24-bit stream the PTS of its byte 0 (None: its
/// first packet had none, and it is left alone).
#[derive(Default)]
pub struct State {
    seen: HashMap<u8, u64>,
    pts: HashMap<u8, Option<u64>>,
}

fn find(buf: &[u8], from: usize) -> Option<usize> {
    const START: [u8; 4] = [0, 0, 1, 0xBD];
    if from >= buf.len() {
        return None;
    }
    buf[from..].windows(4).position(|w| w == START).map(|k| from + k)
}

/// Patch the LPCM PES headers in `buf`. Returns the packets fixed. Raises
/// ValueError (as Python's bytearray) when a packet holds more than 255
/// frames; what was patched before stays patched in `buf`.
pub fn fix_buffer(buf: &mut [u8], state: &mut State) -> Result<u64> {
    let mut fixed = 0;
    let n = buf.len();
    let mut i = 0;
    loop {
        let Some(at) = find(buf, i) else {
            return Ok(fixed);
        };
        i = at;
        if i + 9 > n {
            return Ok(fixed);
        }
        let length = u16::from_be_bytes([buf[i + 4], buf[i + 5]]) as usize;
        let end = i + 6 + length;
        if end > n || (buf[i + 6] & 0xC0) != 0x80 {
            i += 4;
            continue;
        }
        let sub = i + 9 + buf[i + 8] as usize;
        if sub + 7 <= end && (0xA0..=0xA7).contains(&buf[sub]) {
            let sid = buf[sub];
            let fb = frame_bytes(buf[sub + 5]);
            let payload = (end - (sub + 7)) as u64;
            let seen = *state.seen.get(&sid).unwrap_or(&0);
            let first = (fb - seen % fb) % fb;
            let count = if first >= payload {
                0
            } else {
                1 + (payload - first - 1) / fb
            };
            if count > 255 {
                return raise("ValueError", "byte must be in range(0, 256)");
            }
            buf[sub + 1] = count as u8;
            let ptr = if count > 0 { first + 4 } else { 0 } as u16;
            buf[sub + 2..sub + 4].copy_from_slice(&ptr.to_be_bytes());
            if buf[sub + 5] >> 6 != 0 && buf[i + 7] & 0x80 != 0 {
                let base = *state.pts.entry(sid).or_insert_with(|| {
                    if seen == 0 {
                        Some(read_pts(&buf[i + 9..i + 14]))
                    } else {
                        None
                    }
                });
                if let Some(base) = base {
                    if count > 0 {
                        write_pts(&mut buf[i + 9..i + 14], base + (seen + first) / fb * FRAME_TICKS);
                    }
                }
            }
            state.seen.insert(sid, seen + payload);
            fixed += 1;
        }
        i = end;
    }
}

pub fn os_error<T>(e: std::io::Error, path: &str) -> Result<T> {
    let (kind, text) = match e.raw_os_error() {
        Some(2) => ("FileNotFoundError", "No such file or directory"),
        Some(13) => ("PermissionError", "Permission denied"),
        Some(21) => ("IsADirectoryError", "Is a directory"),
        _ => return raise("OSError", e.to_string()),
    };
    raise(
        kind,
        format!("[Errno {}] {text}: {}", e.raw_os_error().unwrap(), repr_str(path)),
    )
}

/// Fix every LPCM packet of an MPEG-PS file in place, `chunk` bytes at a
/// time (whole 2048-byte packs; a negative chunk reads the rest at once, as
/// Python's read(-1)). Returns the packets fixed.
pub fn fix_file(path: &str, chunk: i64) -> Result<u64> {
    let mut f = match std::fs::OpenOptions::new().read(true).write(true).open(path) {
        Ok(f) => f,
        Err(e) => return os_error(e, path),
    };
    let (mut state, mut fixed, mut pos) = (State::default(), 0, 0u64);
    let mut data = Vec::new();
    loop {
        let io = |r: std::io::Result<()>| -> Result<()> { r.or_else(|e| os_error(e, path)) };
        io(f.seek(SeekFrom::Start(pos)).map(|_| ()))?;
        data.clear();
        if chunk < 0 {
            io(f.read_to_end(&mut data).map(|_| ()))?;
        } else {
            io((&mut f).take(chunk as u64).read_to_end(&mut data).map(|_| ()))?;
        }
        if data.is_empty() {
            break;
        }
        let usable = if data.len() >= 2048 {
            data.len() - data.len() % 2048
        } else {
            data.len()
        };
        let buf = &mut data[..usable];
        fixed += fix_buffer(buf, &mut state)?;
        io(f.seek(SeekFrom::Start(pos)).map(|_| ()))?;
        io(f.write_all(buf))?;
        pos += usable as u64;
        if usable == 0 {
            break;
        }
    }
    Ok(fixed)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn frame_bytes_of_each_format() {
        assert_eq!(frame_bytes(0x01), 320); // 16 bits, 48 kHz, stereo
        assert_eq!(frame_bytes(0x81), 480); // 24 bits
        assert_eq!(frame_bytes(0x41), 400); // 20 bits
        assert_eq!(frame_bytes(0x91), 960); // 24 bits, 96 kHz
        assert_eq!(frame_bytes(0x05), 960); // 16 bits, 5.1
    }

    #[test]
    fn pts_round_trip() {
        let mut b = [0x21, 0, 1, 0, 1];
        for pts in [0u64, 90000, (1 << 33) - 1, 1234567890] {
            write_pts(&mut b, pts);
            assert_eq!(read_pts(&b), pts);
            assert_eq!(b[0] & 0xF0, 0x20);
        }
    }
}
