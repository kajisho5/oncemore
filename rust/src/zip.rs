//! Python's zipfile as namelist uses it: an archive's central directory
//! read (ZipFile(path)), a member read (ZipFile.read, with its errors in
//! Python's words), and an archive written as ZipFile(path, "w",
//! ZIP_DEFLATED).writestr writes it (the same bytes: local headers, raw
//! DEFLATE at zlib's default level, the central directory, the end
//! record). Written from the ZIP file format (PKWARE's APPNOTE) and the
//! bytes Python writes; an archive of more than 65535 members, ZIP64,
//! encryption and compressions other than stored and deflated are
//! NotPorted.

use crate::errors::{raise, Result};
use crate::zlib;

pub struct Member {
    pub name: String,
    orig: String,
    end: i64,
    flags: u16,
    method: u16,
    crc: u32,
    csize: u64,
    size: u64,
    offset: i64,
}

pub struct Archive {
    data: Vec<u8>,
    pub members: Vec<Member>,
}

/// namelist.LARGEST_PART
const LARGEST: u64 = 256 << 20;

fn u16_at(b: &[u8], o: usize) -> u16 {
    u16::from_le_bytes([b[o], b[o + 1]])
}

fn u32_at(b: &[u8], o: usize) -> u32 {
    u32::from_le_bytes([b[o], b[o + 1], b[o + 2], b[o + 3]])
}

fn bad<T>(m: impl Into<String>) -> Result<T> {
    raise("BadZipFile", m)
}

/// cp437's characters for the bytes 0x80 to 0xFF
const CP437_HIGH: &str = "ÇüéâäàåçêëèïîìÄÅÉæÆôöòûùÿÖÜ¢£¥₧ƒáíóúñÑªº¿⌐¬½¼¡«»░▒▓│┤╡╢╖╕╣║╗╝╜╛┐└┴┬├─┼╞╟╚╔╩╦╠═╬╧╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀αßΓπΣσµτΦΘΩδ∞φε∩≡±≥≤⌠⌡÷≈°∙·√ⁿ²■ ";

fn name_of(raw: &[u8], flags: u16) -> Result<String> {
    if flags & 0x800 != 0 {
        return utf8(raw);
    }
    let high: Vec<char> = CP437_HIGH.chars().collect();
    Ok(raw.iter().map(|&b| if b < 0x80 { b as char } else { high[b as usize - 0x80] }).collect())
}

/// bytes.decode("utf-8"), UnicodeDecodeError in Python's words
pub fn utf8(raw: &[u8]) -> Result<String> {
    match std::str::from_utf8(raw) {
        Ok(s) => Ok(s.to_string()),
        Err(e) => {
            let start = e.valid_up_to();
            let (end, why) = match e.error_len() {
                None => (raw.len(), "unexpected end of data"),
                Some(n) => {
                    let b = raw[start];
                    (start + n, if n == 1 && !(0xc2..=0xf4).contains(&b) { "invalid start byte" } else { "invalid continuation byte" })
                }
            };
            let m = if end - start == 1 {
                format!("'utf-8' codec can't decode byte 0x{:02x} in position {start}: {why}", raw[start])
            } else {
                format!("'utf-8' codec can't decode bytes in position {start}-{}: {why}", end - 1)
            };
            raise("UnicodeDecodeError", m)
        }
    }
}

impl Archive {
    /// ZipFile(path) on the file's bytes (BadZipFile as Python raises it)
    pub fn open(data: Vec<u8>) -> Result<Archive> {
        let n = data.len();
        let not_zip = || bad("File is not a zip file");
        if n < 22 {
            return not_zip();
        }
        let (at, end) = if &data[n - 22..n - 18] == b"PK\x05\x06" && data[n - 2..] == [0, 0] {
            (n - 22, &data[n - 22..])
        } else {
            let from = n.saturating_sub((1 << 16) + 22);
            let hay = &data[from..];
            let Some(k) = hay.windows(4).rposition(|w| w == b"PK\x05\x06") else {
                return not_zip();
            };
            if hay.len() - k < 22 {
                return not_zip();
            }
            (from + k, &data[from + k..])
        };
        if at >= 20 && &data[at - 20..at - 16] == b"PK\x06\x07" {
            return raise("NotPorted", "ZIP64");
        }
        let count = u16_at(end, 10) as usize;
        let size_cd = u32_at(end, 12) as u64;
        let offset_cd = u32_at(end, 16) as u64;
        let concat = at as i64 - size_cd as i64 - offset_cd as i64;
        let start = offset_cd as i64 + concat;
        if start < 0 {
            return bad("Bad offset for central directory");
        }
        let start = start as usize;
        let cd = &data[start.min(n)..(start + size_cd as usize).min(n)];
        let mut members = vec![];
        let mut pos = 0usize;
        let _ = count;
        while (pos as u64) < size_cd {
            if cd.len() < pos + 46 {
                return bad("Truncated central directory");
            }
            let h = &cd[pos..pos + 46];
            if &h[..4] != b"PK\x01\x02" {
                return bad("Bad magic number for central directory");
            }
            let flags = u16_at(h, 8);
            let method = u16_at(h, 10);
            let crc = u32_at(h, 16);
            let csize = u32_at(h, 20) as u64;
            let size = u32_at(h, 24) as u64;
            let (nl, el, cl) = (u16_at(h, 28) as usize, u16_at(h, 30) as usize, u16_at(h, 32) as usize);
            if h[6] > 63 {
                return raise("NotImplementedError", format!("zip file version {:.1}", h[6] as f64 / 10.0));
            }
            let raw = &cd[(pos + 46).min(cd.len())..(pos + 46 + nl).min(cd.len())];
            let orig = name_of(raw, flags)?;
            // (ZipInfo cuts a name at a NUL)
            let name = orig.split('\0').next().unwrap_or("").to_string();
            let mut extra = &cd[(pos + 46 + nl).min(cd.len())..(pos + 46 + nl + el).min(cd.len())];
            while extra.len() >= 4 {
                let (tp, ln) = (u16_at(extra, 0), u16_at(extra, 2) as usize);
                if ln + 4 > extra.len() {
                    return bad(format!("Corrupt extra field {tp:04x} (size={ln})"));
                }
                if tp == 1 || tp == 0x7075 {
                    return raise("NotPorted", format!("extra field {tp:04x}"));
                }
                extra = &extra[ln + 4..];
            }
            let offset = u32_at(h, 42) as i64 + concat;
            members.push(Member { name, orig, end: 0, flags, method, crc, csize, size, offset });
            pos += 46 + nl + el + cl;
        }
        // (each member ends where the next one in the file starts, the last
        // at the central directory)
        let mut order: Vec<usize> = (0..members.len()).collect();
        order.sort_by_key(|&i| members[i].offset);
        let mut end_offset = start as i64;
        for &i in order.iter().rev() {
            members[i].end = end_offset;
            end_offset = members[i].offset;
        }
        Ok(Archive { data, members })
    }

    pub fn names(&self) -> Vec<&str> {
        self.members.iter().map(|m| m.name.as_str()).collect()
    }

    /// ZipFile.read(name): KeyError, BadZipFile, zlib.error as Python raises them
    pub fn read(&self, name: &str) -> Result<Vec<u8>> {
        let Some(m) = self.members.iter().rev().find(|m| m.name == name) else {
            return raise("KeyError", crate::py::repr_str(&format!("There is no item named {} in the archive",
                                                                  crate::py::repr_str(name))));
        };
        // (it unpacks into memory: a few kilobytes may hold gigabytes; namelist.LARGEST_PART, §553)
        if m.size > LARGEST {
            return raise("ValueError", format!("{name}: larger than {LARGEST} bytes"));
        }
        let d = &self.data;
        if m.offset < 0 {
            // (seek to a place before the file's start)
            return raise("OSError", "[Errno 22] Invalid argument");
        }
        let at = m.offset as usize;
        if at >= d.len() || d.len() - at < 30 {
            return bad("Truncated file header");
        }
        let h = &d[at..at + 30];
        if &h[..4] != b"PK\x03\x04" {
            return bad("Bad magic number for file header");
        }
        let nl = u16_at(h, 26) as usize;
        let el = u16_at(h, 28) as usize;
        let raw = &d[(at + 30).min(d.len())..(at + 30 + nl).min(d.len())];
        if m.flags & 0x20 != 0 {
            return raise("NotImplementedError", "compressed patched data (flag bit 5)");
        }
        if m.flags & 0x40 != 0 {
            return raise("NotImplementedError", "strong encryption (flag bit 6)");
        }
        let fname = name_of(raw, u16_at(h, 6))?;
        if fname != m.orig {
            return bad(format!(
                "File name in directory {} and header {} differ.",
                crate::py::repr_str(&m.orig),
                bytes_repr(raw)
            ));
        }
        // (where the file is after the header: past its end if cut short)
        let tell = (at + 30 + nl).min(d.len()) as i64 + el as i64;
        if tell + m.csize as i64 > m.end && m.end != m.offset {
            return bad(format!("Overlapped entries: {} (possible zip bomb)", crate::py::repr_str(&m.orig)));
        }
        if m.flags & 1 != 0 {
            return raise("RuntimeError", format!("File {} is encrypted, password required for extraction",
                                                 crate::py::repr_str(name)));
        }
        let start = (at + 30 + nl + el).min(d.len());
        let body = &d[start..(start + m.csize as usize).min(d.len())];
        let out = match m.method {
            0 => {
                if (body.len() as u64) < m.csize {
                    return raise("EOFError", "");
                }
                body.to_vec()
            }
            8 => {
                let (out, r) = zlib::inflate(body, true, Some(m.size as usize));
                match r {
                    Err(e) => return raise("error", zlib::message(e)),
                    Ok(zlib::Inflated::End(_)) => out,
                    Ok(_) => {
                        if (body.len() as u64) < m.csize {
                            return raise("EOFError", "");
                        }
                        out
                    }
                }
            }
            12 | 14 => return raise("NotPorted", format!("compression type {}", m.method)),
            _ => return raise("NotImplementedError", "That compression method is not supported"),
        };
        if zlib::crc32(&out) != m.crc {
            return bad(format!("Bad CRC-32 for file {}", crate::py::repr_str(name)));
        }
        Ok(out)
    }
}

/// repr() of bytes
pub fn bytes_repr(b: &[u8]) -> String {
    let quote = if b.contains(&b'\'') && !b.contains(&b'"') { '"' } else { '\'' };
    let mut s = format!("b{quote}");
    for &c in b {
        match c {
            b'\\' => s.push_str("\\\\"),
            b'\t' => s.push_str("\\t"),
            b'\n' => s.push_str("\\n"),
            b'\r' => s.push_str("\\r"),
            c if c as char == quote => {
                s.push('\\');
                s.push(quote);
            }
            0x20..=0x7e => s.push(c as char),
            c => s.push_str(&format!("\\x{c:02x}")),
        }
    }
    s.push(quote);
    s
}

/// The bytes ZipFile(path, "w", ZIP_DEFLATED) leaves after writestr of
/// each (name, data), every member dated `date` (y, m, d, h, min, s) with
/// the permissions `mode`, as Python on a Unix writes them.
pub fn write(parts: &[(&str, Vec<u8>)], date: [u16; 6], mode: u32) -> Vec<u8> {
    let dosdate = (date[0] - 1980) << 9 | date[1] << 5 | date[2];
    let dostime = date[3] << 11 | date[4] << 5 | date[5] / 2;
    let mut out = vec![];
    let mut central = vec![];
    for (name, data) in parts {
        let comp = zlib::deflate_raw(data, 6);
        let crc = zlib::crc32(data);
        let offset = out.len() as u32;
        let head = |sig: &[u8]| -> Vec<u8> {
            let mut h = sig.to_vec();
            h.extend_from_slice(&[20, 0]);
            h.extend_from_slice(&0u16.to_le_bytes());
            h.extend_from_slice(&8u16.to_le_bytes());
            h.extend_from_slice(&dostime.to_le_bytes());
            h.extend_from_slice(&dosdate.to_le_bytes());
            h.extend_from_slice(&crc.to_le_bytes());
            h.extend_from_slice(&(comp.len() as u32).to_le_bytes());
            h.extend_from_slice(&(data.len() as u32).to_le_bytes());
            h.extend_from_slice(&(name.len() as u16).to_le_bytes());
            h.extend_from_slice(&0u16.to_le_bytes());
            h
        };
        out.extend(head(b"PK\x03\x04"));
        out.extend_from_slice(name.as_bytes());
        out.extend_from_slice(&comp);
        // central: sig, create version and system (3: Unix), then as the local header
        let mut c = b"PK\x01\x02".to_vec();
        c.extend_from_slice(&[20, 3]);
        c.extend_from_slice(&head(b"")[..]);
        c.extend_from_slice(&0u16.to_le_bytes()); // comment
        c.extend_from_slice(&0u16.to_le_bytes()); // disk
        c.extend_from_slice(&0u16.to_le_bytes()); // internal attributes
        c.extend_from_slice(&(mode << 16).to_le_bytes());
        c.extend_from_slice(&offset.to_le_bytes());
        c.extend_from_slice(name.as_bytes());
        central.extend(c);
    }
    let cd_offset = out.len() as u32;
    out.extend_from_slice(&central);
    out.extend_from_slice(b"PK\x05\x06");
    out.extend_from_slice(&[0, 0, 0, 0]);
    out.extend_from_slice(&(parts.len() as u16).to_le_bytes());
    out.extend_from_slice(&(parts.len() as u16).to_le_bytes());
    out.extend_from_slice(&(central.len() as u32).to_le_bytes());
    out.extend_from_slice(&cd_offset.to_le_bytes());
    out.extend_from_slice(&[0, 0]);
    out
}
