//! subtitles.TIMECODE and timecode_seconds: a time written as a timecode
//! of the disc's standard (hh;mm;ss;ff drop frame, hh:mm:ss:ff, or with
//! milliseconds after "." or ",").

use crate::errors::{value_error, Result};
use crate::py;
use crate::unicode;

/// The groups of subtitles.TIMECODE in `s` (already stripped):
/// (h, sep, m, sep, s, last sep, f), digits as Python's \d reads them.
pub fn timecode(s: &str) -> Option<(Vec<char>, char, Vec<char>, char, Vec<char>, char, Vec<char>)> {
    let c: Vec<char> = s.chars().collect();
    let mut i = 0;
    let digits = |i: &mut usize, lo: usize, hi: usize| -> Option<Vec<char>> {
        let st = *i;
        while *i < c.len() && *i - st < hi && unicode::decimal(c[*i]).is_some() {
            *i += 1;
        }
        if *i - st < lo {
            None
        } else {
            Some(c[st..*i].to_vec())
        }
    };
    let sep = |i: &mut usize, set: &str| -> Option<char> {
        let x = *c.get(*i)?;
        if set.contains(x) {
            *i += 1;
            Some(x)
        } else {
            None
        }
    };
    let h = digits(&mut i, 1, 2)?;
    let s1 = sep(&mut i, ":;")?;
    let m = digits(&mut i, 1, 2)?;
    let s2 = sep(&mut i, ":;")?;
    let sec = digits(&mut i, 1, 2)?;
    let s3 = sep(&mut i, ":;.,")?;
    let f = digits(&mut i, 1, 3)?;
    if i != c.len() {
        return None;
    }
    Some((h, s1, m, s2, sec, s3, f))
}

fn value(d: &[char]) -> i64 {
    d.iter()
        .fold(0, |a, &c| a * 10 + unicode::decimal(c).unwrap() as i64)
}

/// timecode_seconds(tc, standard): seconds from a timecode.
pub fn timecode_seconds(tc: &str, standard: &str) -> Result<f64> {
    let Some((h, s1, m, s2, s, last, f)) = timecode(crate::unicode::strip(tc)) else {
        return value_error(format!(
            "{} is not a timecode (hh;mm;ss;ff or hh:mm:ss:ff)",
            py::repr_str(tc)
        ));
    };
    let (h, mi, s) = (value(&h), value(&m), value(&s));
    if mi > 59 || s > 59 {
        return value_error(format!("{}: minutes and seconds go to 59", py::repr_str(tc)));
    }
    if last == '.' || last == ',' {
        let mut f = f.clone();
        while f.len() < 3 {
            f.push('0');
        }
        return Ok((h * 3600 + mi * 60 + s) as f64 + value(&f) as f64 / 1000.0);
    }
    let f = value(&f);
    let drop = s1 == ';' || s2 == ';' || last == ';';
    let base = if drop || standard == "NTSC" { 30 } else { 25 };
    if f >= base {
        return value_error(format!("{}: frame {f} of {base}", py::repr_str(tc)));
    }
    let mut frames = (h * 3600 + mi * 60 + s) * base + f;
    if drop {
        let minutes = h * 60 + mi;
        frames -= 2 * (minutes - minutes / 10);
    }
    Ok(if base == 30 {
        (frames * 1001) as f64 / 30000.0
    } else {
        frames as f64 / 25.0
    })
}
