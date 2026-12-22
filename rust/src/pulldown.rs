//! oncemore.pulldown: soft 3:2 pulldown on an MPEG-2 video stream, and
//! progressive pictures flagged in an interlaced sequence in a program
//! stream (DECISIONS §196), both by editing header bits in place. The
//! Python module's docstring says why. A file is mapped, patched in the map,
//! and the bytes changed written back (Python's map writes back what
//! changed; the bytes left are the same, also when the program
//! stream turns out broken halfway).

use crate::errors::{raise, value_error, Result};
use crate::lpcmfix::os_error;

const PATTERN: [(u8, u8); 4] = [(1, 1), (0, 0), (0, 1), (1, 0)];
const WINDOW: usize = 12;

fn find(b: &[u8], pat: &[u8], from: usize) -> Option<usize> {
    if from > b.len() {
        return None;
    }
    b[from..]
        .windows(pat.len())
        .position(|w| w == pat)
        .map(|k| k + from)
}

/// soft_pulldown(b): patch `b` in place; the number of pictures.
pub fn soft_pulldown(b: &mut [u8]) -> i64 {
    soft_pulldown_at(b, &mut vec![])
}

/// soft_pulldown, noting each byte it writes in `touched`.
fn soft_pulldown_at(b: &mut [u8], touched: &mut Vec<usize>) -> i64 {
    let (mut i, mut pictures, mut base, mut in_gop, mut tr) = (0usize, 0i64, 0i64, 0i64, 0i64);
    let size = b.len();
    loop {
        match find(b, b"\x00\x00\x01", i) {
            Some(k) if k + 9 <= size => i = k,
            _ => break,
        }
        match b[i + 3] {
            0xB3 => {
                b[i + 7] = (b[i + 7] & 0xF0) | 4;
                touched.push(i + 7);
            }
            0xB8 => {
                base += in_gop;
                in_gop = 0;
            }
            0x00 => {
                tr = ((b[i + 4] as i64) << 2) | (b[i + 5] as i64 >> 6);
                in_gop = in_gop.max(tr + 1);
            }
            0xB5 => {
                let ext = b[i + 4] >> 4;
                if ext == 1 {
                    b[i + 5] &= 0xF7;
                    touched.push(i + 5);
                } else if ext == 8 {
                    let (tff, rff) = PATTERN[((base + tr) % 4) as usize];
                    b[i + 7] = (b[i + 7] & 0x7C) | (tff << 7) | (rff << 1) | 0x01;
                    b[i + 8] |= 0x80;
                    touched.extend([i + 7, i + 8]);
                    pictures += 1;
                }
            }
            _ => {}
        }
        i += 4;
    }
    pictures
}

/// The file's bytes to look at and change: a private map (§505), of which only what is changed takes memory, and
/// which changes nothing in the file; an empty file's are none.
pub(crate) struct Bytes {
    at: *mut u8,
    len: usize,
}

pub(crate) fn read(path: &str) -> Result<Bytes> {
    use std::os::unix::io::AsRawFd;
    extern "C" {
        fn mmap(at: *mut u8, len: usize, prot: i32, flags: i32, fd: i32, from: i64) -> *mut u8;
    }
    let (f, len) = std::fs::File::open(path)
        .and_then(|f| f.metadata().map(|m| (f, m.len() as usize)))
        .or_else(|e| os_error(e, path))?;
    if len == 0 {
        return Ok(Bytes { at: std::ptr::NonNull::dangling().as_ptr(), len });
    }
    // SAFETY: a new private map (2) of an open file, to read and write (3); given back in Drop
    let at = unsafe { mmap(std::ptr::null_mut(), len, 3, 2, f.as_raw_fd(), 0) };
    if at as isize == -1 {
        return os_error(std::io::Error::last_os_error(), path);
    }
    Ok(Bytes { at, len })
}

impl std::ops::Deref for Bytes {
    type Target = [u8];
    fn deref(&self) -> &[u8] {
        // SAFETY: `len` bytes, this map's alone while it lives
        unsafe { std::slice::from_raw_parts(self.at, self.len) }
    }
}

impl std::ops::DerefMut for Bytes {
    fn deref_mut(&mut self) -> &mut [u8] {
        // SAFETY: as above
        unsafe { std::slice::from_raw_parts_mut(self.at, self.len) }
    }
}

impl Drop for Bytes {
    fn drop(&mut self) {
        extern "C" {
            fn munmap(at: *mut u8, len: usize) -> i32;
        }
        if self.len > 0 {
            // SAFETY: the map made in read
            unsafe { munmap(self.at, self.len) };
        }
    }
}

/// The bytes at `touched` written back into the file (as a writable map
/// writes back only what changed).
fn write(path: &str, data: &[u8], mut touched: Vec<usize>) -> Result<()> {
    use std::os::unix::fs::FileExt;
    let f = std::fs::OpenOptions::new()
        .write(true)
        .open(path)
        .or_else(|e| os_error(e, path))?;
    touched.sort_unstable();
    touched.dedup();
    let mut k = 0;
    while k < touched.len() {
        let mut end = k + 1;
        while end < touched.len() && touched[end] < touched[end - 1] + 16 {
            end += 1;
        }
        let (a, b) = (touched[k], touched[end - 1] + 1);
        f.write_all_at(&data[a..b], a as u64)
            .or_else(|e| os_error(e, path))?;
        k = end;
    }
    Ok(())
}

/// patch_file(path).
pub fn patch_file(path: &str) -> Result<i64> {
    let mut data = read(path)?;
    if data.is_empty() {
        // (an empty file has no pictures: 0, and it is left as it is; §401)
        return Ok(0);
    }
    let mut touched = vec![];
    let n = soft_pulldown_at(&mut data, &mut touched);
    write(path, &data, touched)?;
    Ok(n)
}

struct Payloads {
    o: usize,
}

impl Payloads {
    /// The next video payload (start, end) of `m`; None at the end; Err:
    /// not a program stream. (Only payload bytes are ever patched, so the
    /// headers read are the file's.)
    fn next(&mut self, m: &[u8]) -> std::result::Result<Option<(usize, usize)>, String> {
        let size = m.len();
        while self.o + 4 <= size {
            let o = self.o;
            if &m[o..o + 3] != b"\x00\x00\x01" {
                return Err(format!("not a program stream at byte {o}"));
            }
            let code = m[o + 3];
            if code == 0xBA {
                if o + 14 > size {
                    return Ok(None);
                }
                self.o = o + 14 + (m[o + 13] & 7) as usize;
                continue;
            }
            if code == 0xB9 || o + 6 > size {
                return Ok(None);
            }
            let length = u16::from_be_bytes([m[o + 4], m[o + 5]]) as usize;
            let end = (o + 6 + length).min(size);
            self.o = o + 6 + length;
            if (0xE0..=0xEF).contains(&code) && o + 9 <= end {
                return Ok(Some((o + 9 + m[o + 8] as usize, end)));
            }
        }
        Ok(None)
    }
}

struct Flags {
    seq: bool,
    pictures: i64,
    touched: Vec<usize>,
    /// change the flags (else only count them)
    write: bool,
}

/// _flag: true when the stream is no progressive sequence.
fn flag(m: &mut [u8], data: &[u8], at: &dyn Fn(usize) -> usize, st: &mut Flags, limit: isize) -> bool {
    let touched = &mut st.touched;
    let mut i = 0;
    loop {
        let Some(k) = find(data, b"\x00\x00\x01\xb5", i) else {
            return false;
        };
        i = k;
        if i as isize >= limit || i + 9 > data.len() {
            return false;
        }
        let ext = data[i + 4] >> 4;
        if ext == 1 {
            if data[i + 5] & 0x08 == 0 {
                if !st.seq {
                    return true;
                }
            } else {
                st.seq = true;
                if st.write {
                    let p = at(i + 5);
                    m[p] &= 0xF7;
                    touched.push(p);
                }
            }
        } else if ext == 8 && st.seq {
            let p = at(i + 7);
            if m[p] & 0x02 == 0 {
                if st.write {
                    m[p] |= 0x80;
                    touched.push(p);
                }
                st.pictures += 1;
            }
        }
        i += 4;
    }
}

/// progressive_program_stream(path): all or nothing, as Python's since
/// §401: the stream is gone through once without a change, and only when
/// that reaches its end is it gone through again and changed, so a stream
/// found broken halfway is left as it was (OncemoreError).
pub fn progressive_program_stream(path: &str) -> Result<i64> {
    let mut m = read(path)?;
    if m.is_empty() {
        return Ok(0);
    }
    if let Err(e) = pass(&mut m, false) {
        return raise(
            "OncemoreError",
            format!("{path}: {e}; the file is left as it was"),
        );
    }
    let st = match pass(&mut m, true) {
        Ok(st) => st,
        Err(e) => return value_error(e),
    };
    write(path, &m, st.touched)?;
    Ok(st.pictures)
}

/// _pass: go through the video of the program stream `m`, changing its
/// flags when `write`. Err: not a program stream.
fn pass(m: &mut [u8], write: bool) -> std::result::Result<Flags, String> {
    let mut payloads = Payloads { o: 0 };
    let mut st = Flags {
        seq: false,
        pictures: 0,
        touched: vec![],
        write,
    };
    let (mut tail, mut where_): (Vec<u8>, Vec<usize>) = (vec![], vec![]);
    while let Some((start, end)) = payloads.next(m)? {
        let kept = tail.len();
        let mut data = tail.clone();
        // (the payload as the file is now: an earlier patch may sit in it)
        if start < end {
            data.extend_from_slice(&m[start..end]);
        }
        let w = where_.clone();
        let at = move |k: usize| if k < kept { w[k] } else { start + k - kept };
        if flag(m, &data, &at, &mut st, data.len() as isize - WINDOW as isize) {
            return Ok(st);
        }
        let keep = WINDOW.min(data.len());
        tail = data[data.len() - keep..].to_vec();
        where_ = (data.len() - keep..data.len()).map(at).collect();
    }
    let w = where_.clone();
    flag(m, &tail, &|k| w[k], &mut st, tail.len() as isize);
    Ok(st)
}
