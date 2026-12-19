//! Python's text codecs and normalization where step 4 reads text:
//! cp932 (Shift_JIS), UTF-16 with Python's errors (strict, and the
//! replacing handler), mac_roman, ASCII with replacement, and
//! unicodedata.normalize("NFKC"). The tables are rust/src/codec_tables.rs.

use crate::codec_tables::{CCC, COMPOSE, CP932_DOUBLE, CP932_SINGLE, MAC_ROMAN, NFKD};
use crate::errors::{raise, Result};

/// bytes.decode("cp932"): None where Python raises UnicodeDecodeError.
pub fn cp932(raw: &[u8]) -> Option<String> {
    let mut out = String::with_capacity(raw.len());
    let mut i = 0;
    while i < raw.len() {
        let b = raw[i];
        if let Ok(k) = CP932_SINGLE.binary_search_by_key(&b, |x| x.0) {
            out.push(char::from_u32(CP932_SINGLE[k].1)?);
            i += 1;
            continue;
        }
        let pair = (b as u16) << 8 | *raw.get(i + 1)? as u16;
        let k = CP932_DOUBLE.binary_search_by_key(&pair, |x| x.0).ok()?;
        out.push(char::from_u32(CP932_DOUBLE[k].1)?);
        i += 2;
    }
    Some(out)
}

/// bytes.decode("mac_roman")
pub fn mac_roman(raw: &[u8]) -> String {
    raw.iter()
        .map(|&b| if b < 128 { b as char } else { char::from_u32(MAC_ROMAN[b as usize - 128]).unwrap() })
        .collect()
}

/// bytes.decode("latin-1")
pub fn latin1(raw: &[u8]) -> String {
    raw.iter().map(|&b| b as char).collect()
}

/// bytes.decode("ascii", "replace")
pub fn ascii_replace(raw: &[u8]) -> String {
    raw.iter().map(|&b| if b < 128 { b as char } else { '\u{fffd}' }).collect()
}

/// A UTF-16 decoding error: (start, end, reason), positions in bytes.
type Utf16Err = (usize, usize, &'static str);

fn utf16(raw: &[u8], from: usize, le: bool, replace: bool) -> std::result::Result<String, Utf16Err> {
    let unit = |i: usize| -> u32 {
        if le {
            u16::from_le_bytes([raw[i], raw[i + 1]]) as u32
        } else {
            u16::from_be_bytes([raw[i], raw[i + 1]]) as u32
        }
    };
    let mut out = String::new();
    let mut q = from;
    let e = raw.len();
    loop {
        if e - q < 2 {
            if q == e {
                break;
            }
            if replace {
                out.push('\u{fffd}');
                break;
            }
            return Err((q, e, "truncated data"));
        }
        let ch = unit(q);
        q += 2;
        if !(0xD800..=0xDFFF).contains(&ch) {
            out.push(char::from_u32(ch).unwrap());
            continue;
        }
        if e - q < 2 {
            if replace {
                out.push('\u{fffd}');
                break;
            }
            return Err((q - 2, e, "unexpected end of data"));
        }
        if ch <= 0xDBFF {
            let ch2 = unit(q);
            q += 2;
            if (0xDC00..=0xDFFF).contains(&ch2) {
                out.push(char::from_u32(0x10000 + ((ch - 0xD800) << 10) + (ch2 - 0xDC00)).unwrap());
                continue;
            }
            if replace {
                out.push('\u{fffd}');
                q -= 2;
                continue;
            }
            return Err((q - 4, q - 2, "illegal UTF-16 surrogate"));
        }
        if replace {
            out.push('\u{fffd}');
            continue;
        }
        return Err((q - 2, q, "illegal encoding"));
    }
    Ok(out)
}

/// UnicodeDecodeError's message
pub fn decode_error(codec: &str, raw: &[u8], start: usize, end: usize, why: &str) -> String {
    if end - start == 1 {
        format!("'{codec}' codec can't decode byte 0x{:02x} in position {start}: {why}", raw[start])
    } else {
        format!("'{codec}' codec can't decode bytes in position {start}-{}: {why}", end - 1)
    }
}

/// bytes.decode("utf-16") of bytes that start with a byte order mark.
pub fn utf16_bom(raw: &[u8]) -> Result<String> {
    let le = raw[0] == 0xff;
    utf16(raw, 2, le, false).or_else(|(s, e, why)| {
        raise(
            "UnicodeDecodeError",
            decode_error(if le { "utf-16-le" } else { "utf-16-be" }, raw, s, e, why),
        )
    })
}

/// bytes.decode("utf-16") with or without a byte order mark (none: the
/// machine's order, little-endian here); None where Python raises.
pub fn utf16_any(raw: &[u8]) -> Option<String> {
    let (from, le) = match raw.get(..2) {
        Some([0xff, 0xfe]) => (2, true),
        Some([0xfe, 0xff]) => (2, false),
        _ => (0, true),
    };
    utf16(raw, from, le, false).ok()
}

/// bytes.decode("utf-16-be", "replace")
pub fn utf16be_replace(raw: &[u8]) -> String {
    utf16(raw, 0, false, true).unwrap_or_default()
}

/// bytes.decode("utf-16-le") (or "utf-16-be"): a byte order mark kept as
/// a character; None where Python raises.
pub fn utf16_plain(raw: &[u8], le: bool) -> Option<String> {
    utf16(raw, 0, le, false).ok()
}

/// bytes.decode("utf-8-sig"): None where Python raises.
pub fn utf8_sig(raw: &[u8]) -> Option<String> {
    let body = raw.strip_prefix(b"\xef\xbb\xbf").unwrap_or(raw);
    std::str::from_utf8(body).ok().map(str::to_string)
}

// -- NFKC ------------------------------------------------------------------------------

const S_BASE: u32 = 0xAC00;
const L_BASE: u32 = 0x1100;
const V_BASE: u32 = 0x1161;
const T_BASE: u32 = 0x11A7;
const L_COUNT: u32 = 19;
const V_COUNT: u32 = 21;
const T_COUNT: u32 = 28;
const N_COUNT: u32 = V_COUNT * T_COUNT;
const S_COUNT: u32 = L_COUNT * N_COUNT;

fn ccc(c: char) -> u8 {
    CCC.binary_search_by_key(&(c as u32), |x| x.0).map(|k| CCC[k].1).unwrap_or(0)
}

fn decompose(c: char, out: &mut Vec<char>) {
    let cp = c as u32;
    if (S_BASE..S_BASE + S_COUNT).contains(&cp) {
        let s = cp - S_BASE;
        out.push(char::from_u32(L_BASE + s / N_COUNT).unwrap());
        out.push(char::from_u32(V_BASE + (s % N_COUNT) / T_COUNT).unwrap());
        if s % T_COUNT != 0 {
            out.push(char::from_u32(T_BASE + s % T_COUNT).unwrap());
        }
        return;
    }
    match NFKD.binary_search_by_key(&cp, |x| x.0) {
        Ok(k) => out.extend(NFKD[k].1.chars()),
        Err(_) => out.push(c),
    }
}

fn compose_pair(a: char, b: char) -> Option<char> {
    let (a, b) = (a as u32, b as u32);
    if (L_BASE..L_BASE + L_COUNT).contains(&a) && (V_BASE..V_BASE + V_COUNT).contains(&b) {
        return char::from_u32(S_BASE + ((a - L_BASE) * V_COUNT + (b - V_BASE)) * T_COUNT);
    }
    if (S_BASE..S_BASE + S_COUNT).contains(&a) && (a - S_BASE) % T_COUNT == 0 && (T_BASE + 1..T_BASE + T_COUNT).contains(&b)
    {
        return char::from_u32(a + (b - T_BASE));
    }
    COMPOSE.binary_search_by(|x| (x.0, x.1).cmp(&(a, b))).ok().and_then(|k| char::from_u32(COMPOSE[k].2))
}

/// unicodedata.normalize("NFKC", s)
pub fn nfkc(s: &str) -> String {
    let mut d = Vec::with_capacity(s.len());
    for c in s.chars() {
        decompose(c, &mut d);
    }
    // canonical order: marks sorted by class between starters (stable)
    let mut i = 0;
    while i < d.len() {
        if ccc(d[i]) == 0 {
            i += 1;
            continue;
        }
        let j = (i..d.len()).find(|&j| ccc(d[j]) == 0).unwrap_or(d.len());
        d[i..j].sort_by_key(|&c| ccc(c));
        i = j;
    }
    // canonical composition
    let mut out: Vec<char> = Vec::with_capacity(d.len());
    let mut starter: Option<usize> = None;
    let mut last_class: i32 = -1;
    for c in d {
        let k = ccc(c) as i32;
        if let Some(si) = starter {
            let blocked = last_class != -1 && (last_class >= k || last_class == 0);
            if !blocked {
                if let Some(x) = compose_pair(out[si], c) {
                    out[si] = x;
                    continue;
                }
            }
        }
        if k == 0 {
            starter = Some(out.len());
            last_class = -1;
        } else {
            last_class = k;
        }
        out.push(c);
    }
    out.into_iter().collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn as_python() {
        assert_eq!(nfkc("ﾁｰﾑ名"), "チーム名");
        assert_eq!(nfkc("ＮＡＭＥ"), "NAME");
        assert_eq!(nfkc("e\u{301}"), "é");
        assert_eq!(nfkc("\u{1100}\u{1161}\u{11a8}"), "각");
        assert_eq!(cp932(b"\x82\xa0").as_deref(), Some("あ"));
        assert_eq!(cp932(b"\x81"), None);
        assert_eq!(utf16be_replace(b"\xd8\x00\x00A"), "\u{fffd}A");
    }
}
