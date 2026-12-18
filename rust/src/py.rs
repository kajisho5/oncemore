//! What the port needs of Python's own behaviour: repr() of a float and
//! of a str, int() of a str, round(), and numbers that stay an int or a
//! float as Python keeps them (their str() differs: "1" and "1.0").

use std::cmp::Ordering;

use crate::errors::{raise, value_error, Result};
use crate::json::Json;
use crate::unicode;

/// repr() of a float: the shortest digits that read back, in fixed
/// notation from 1e-4 up to 1e16, else in Python's exponent form.
pub fn float_repr(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    if x == 0.0 {
        return if x.is_sign_negative() {
            "-0.0".into()
        } else {
            "0.0".into()
        };
    }
    // Rust's {:e} gives the shortest round-trip digits: "-1.2345e-7"
    let sci = format!("{:e}", x);
    let (mant, exp) = sci.split_once('e').unwrap();
    let exp: i32 = exp.parse().unwrap();
    let (sign, mant) = match mant.strip_prefix('-') {
        Some(m) => ("-", m),
        None => ("", mant),
    };
    let digits: String = mant.chars().filter(|c| *c != '.').collect();
    if (-4..16).contains(&exp) {
        let n = digits.len() as i32;
        let point = exp + 1; // digits before the point
        let body = if point <= 0 {
            format!("0.{}{}", "0".repeat((-point) as usize), digits)
        } else if point >= n {
            format!("{}{}.0", digits, "0".repeat((point - n) as usize))
        } else {
            format!("{}.{}", &digits[..point as usize], &digits[point as usize..])
        };
        format!("{sign}{body}")
    } else {
        let m = if digits.len() == 1 {
            digits.clone()
        } else {
            format!("{}.{}", &digits[..1], &digits[1..])
        };
        format!("{sign}{m}e{}{:02}", if exp < 0 { '-' } else { '+' }, exp.abs())
    }
}

/// repr() of a str.
pub fn repr_str(s: &str) -> String {
    let quote = if s.contains('\'') && !s.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(quote);
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\t' => out.push_str("\\t"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c if unicode::printable(c) => out.push(c),
            c if (c as u32) < 0x100 => out.push_str(&format!("\\x{:02x}", c as u32)),
            c if (c as u32) < 0x10000 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push_str(&format!("\\U{:08x}", c as u32)),
        }
    }
    out.push(quote);
    out
}

/// int(text) of a str: Python's decimal digits of any script, spaces
/// round it, a sign, "_" between digits. The value's decimal text (any
/// size) or Python's ValueError.
pub fn int_text(text: &str) -> Result<String> {
    let bad = || {
        value_error(format!(
            "invalid literal for int() with base 10: {}",
            repr_str(text)
        ))
    };
    let s = unicode::strip(text);
    let (neg, body) = match s.chars().next() {
        Some('-') => (true, &s[1..]),
        Some('+') => (false, &s[1..]),
        _ => (false, s),
    };
    let mut digits = String::new();
    let mut last_us = true; // (no "_" first)
    for c in body.chars() {
        if c == '_' {
            if last_us {
                return bad();
            }
            last_us = true;
            continue;
        }
        match unicode::decimal(c) {
            Some(d) => digits.push(char::from_digit(d, 10).unwrap()),
            None => return bad(),
        }
        last_us = false;
    }
    if digits.is_empty() || last_us {
        return bad();
    }
    if digits.len() > 4300 {
        return value_error(format!(
            "Exceeds the limit (4300 digits) for integer string conversion: value has {} digits; \
             use sys.set_int_max_str_digits() to increase the limit",
            digits.len()
        ));
    }
    let trimmed = digits.trim_start_matches('0');
    let trimmed = if trimmed.is_empty() { "0" } else { trimmed };
    Ok(if neg && trimmed != "0" {
        format!("-{trimmed}")
    } else {
        trimmed.to_string()
    })
}

/// int(text) as a Json int (i64 or larger).
pub fn int_of(text: &str) -> Result<Json> {
    Ok(Json::int_text(&int_text(text)?))
}

/// The exact decimal text of an integral float (int(x) of a float that
/// has no fraction), any size.
pub fn integral_text(x: f64) -> String {
    if x.abs() < 9.0e15 {
        return format!("{}", x as i64);
    }
    let bits = x.to_bits();
    let neg = bits >> 63 == 1;
    let exp = ((bits >> 52) & 0x7ff) as i32 - 1075;
    let mant = (bits & ((1u64 << 52) - 1)) | (1u64 << 52);
    // little-endian base-1e9 limbs
    let mut limbs: Vec<u64> = vec![mant % 1_000_000_000, mant / 1_000_000_000];
    let shift = |limbs: &mut Vec<u64>, by: u32| {
        let mut carry = 0u64;
        for l in limbs.iter_mut() {
            let v = (*l << by) + carry;
            *l = v % 1_000_000_000;
            carry = v / 1_000_000_000;
        }
        while carry > 0 {
            limbs.push(carry % 1_000_000_000);
            carry /= 1_000_000_000;
        }
    };
    let mut e = exp;
    while e > 0 {
        let by = e.min(20) as u32;
        shift(&mut limbs, by);
        e -= by as i32;
    }
    while limbs.len() > 1 && *limbs.last().unwrap() == 0 {
        limbs.pop();
    }
    let mut out = String::new();
    if neg {
        out.push('-');
    }
    out.push_str(&limbs.last().unwrap().to_string());
    for l in limbs.iter().rev().skip(1) {
        out.push_str(&format!("{:09}", l));
    }
    out
}

/// divmod(n, d) of an integer given as its decimal text (any size) and a
/// small positive d, with Python's floor: (quotient text, remainder).
pub fn divmod_text(n: &str, d: u64) -> (String, u64) {
    let (neg, digits) = match n.strip_prefix('-') {
        Some(rest) => (true, rest),
        None => (false, n),
    };
    let mut q: Vec<u8> = Vec::with_capacity(digits.len());
    let mut r: u64 = 0;
    for c in digits.bytes() {
        let v = r * 10 + (c - b'0') as u64;
        q.push(b'0' + (v / d) as u8);
        r = v % d;
    }
    if neg && r != 0 {
        // floor: one more in size, and the remainder taken from d
        let mut i = q.len();
        loop {
            if i == 0 {
                q.insert(0, b'1');
                break;
            }
            i -= 1;
            if q[i] == b'9' {
                q[i] = b'0';
            } else {
                q[i] += 1;
                break;
            }
        }
        r = d - r;
    }
    let text = String::from_utf8(q).unwrap();
    let text = text.trim_start_matches('0');
    let text = if text.is_empty() { "0" } else { text };
    let q = if neg && text != "0" {
        format!("-{text}")
    } else {
        text.to_string()
    };
    (q, r)
}

/// int(x) of a float, or round(x) (already rounded): Python's errors for
/// NaN and the infinities.
pub fn float_to_int(x: f64) -> Result<Json> {
    if x.is_nan() {
        return value_error("cannot convert float NaN to integer");
    }
    if x.is_infinite() {
        return raise("OverflowError", "cannot convert float infinity to integer");
    }
    Ok(Json::int_text(&integral_text(x.trunc())))
}

/// round(x) of a float: the nearest integer, halves to even.
pub fn round(x: f64) -> Result<Json> {
    float_to_int(x.round_ties_even())
}

/// round(x) where the result is known to fit an i64.
pub fn round_i(x: f64) -> i64 {
    x.round_ties_even() as i64
}

/// round(x, n) of a float: the nearest float to x correctly rounded to n
/// decimals (Rust's fixed formatting rounds the exact value, as Python's
/// dtoa does).
pub fn round_to(x: f64, n: usize) -> f64 {
    if !x.is_finite() || x == 0.0 {
        return x;
    }
    let r: f64 = format!("{:.*}", n, x).parse().unwrap();
    if r == 0.0 {
        // (Python keeps the sign of a value rounded to zero)
        return if x < 0.0 { -0.0 } else { 0.0 };
    }
    r
}

/// A number as Python holds it: an int or a float.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Num {
    Int(i64),
    Float(f64),
}

// (named as Python's operators; Num is not std::ops: an int and a float mix)
#[allow(clippy::should_implement_trait)]
impl Num {
    pub fn f(self) -> f64 {
        match self {
            Num::Int(i) => i as f64,
            Num::Float(x) => x,
        }
    }

    pub fn from_json(v: &Json) -> Option<Num> {
        match v {
            Json::Int(i) => Some(Num::Int(*i)),
            Json::Float(x) => Some(Num::Float(*x)),
            Json::Bool(b) => Some(Num::Int(*b as i64)),
            _ => None,
        }
    }

    pub fn json(self) -> Json {
        match self {
            Num::Int(i) => Json::Int(i),
            Num::Float(x) => Json::Float(x),
        }
    }

    /// str() of the number
    pub fn text(self) -> String {
        match self {
            Num::Int(i) => i.to_string(),
            Num::Float(x) => float_repr(x),
        }
    }

    pub fn add(self, o: Num) -> Num {
        match (self, o) {
            (Num::Int(a), Num::Int(b)) => Num::Int(a + b),
            _ => Num::Float(self.f() + o.f()),
        }
    }

    pub fn sub(self, o: Num) -> Num {
        match (self, o) {
            (Num::Int(a), Num::Int(b)) => Num::Int(a - b),
            _ => Num::Float(self.f() - o.f()),
        }
    }

    pub fn mul(self, o: Num) -> Num {
        match (self, o) {
            (Num::Int(a), Num::Int(b)) => Num::Int(a * b),
            _ => Num::Float(self.f() * o.f()),
        }
    }

    pub fn lt(self, o: Num) -> bool {
        num_cmp(self, o) == Some(Ordering::Less)
    }

    /// min(a, b): b only when b < a (the first of equals).
    pub fn min(self, o: Num) -> Num {
        if o.lt(self) {
            o
        } else {
            self
        }
    }

    /// max(a, b): b only when b > a.
    pub fn max(self, o: Num) -> Num {
        if self.lt(o) {
            o
        } else {
            self
        }
    }
}

/// An int and a float compared exactly, as Python does.
pub fn cmp_int_float(i: i64, f: f64) -> Option<Ordering> {
    if f.is_nan() {
        return None;
    }
    if f >= 9.3e18 {
        return Some(Ordering::Less);
    }
    if f <= -9.3e18 {
        return Some(Ordering::Greater);
    }
    let t = f.trunc();
    let ti = t as i128;
    match (i as i128).cmp(&ti) {
        Ordering::Equal => {
            if f > t {
                Some(Ordering::Less)
            } else if f < t {
                Some(Ordering::Greater)
            } else {
                Some(Ordering::Equal)
            }
        }
        o => Some(o),
    }
}

pub fn num_cmp(a: Num, b: Num) -> Option<Ordering> {
    match (a, b) {
        (Num::Int(x), Num::Int(y)) => Some(x.cmp(&y)),
        (Num::Float(x), Num::Float(y)) => x.partial_cmp(&y),
        (Num::Int(x), Num::Float(y)) => cmp_int_float(x, y),
        (Num::Float(x), Num::Int(y)) => cmp_int_float(y, x).map(Ordering::reverse),
    }
}

/// An int outside i64 (its decimal text) against a float, exactly.
pub fn cmp_big_float(big: &str, f: f64) -> Option<Ordering> {
    if f.is_nan() {
        return None;
    }
    if f.is_infinite() {
        return Some(if f > 0.0 {
            Ordering::Less
        } else {
            Ordering::Greater
        });
    }
    let neg = big.starts_with('-');
    if f.fract() != 0.0 || f.abs() < 9.2e18 {
        // |big| > every i64, so beyond f unless f is past i64 too
        if f.abs() < 9.2e18 {
            return Some(if neg { Ordering::Less } else { Ordering::Greater });
        }
    }
    let ft = integral_text(f);
    Some(cmp_int_texts(big, &ft))
}

/// Two decimal int texts compared.
pub fn cmp_int_texts(a: &str, b: &str) -> Ordering {
    let (an, a) = a.strip_prefix('-').map(|r| (true, r)).unwrap_or((false, a));
    let (bn, b) = b.strip_prefix('-').map(|r| (true, r)).unwrap_or((false, b));
    let mag = a.len().cmp(&b.len()).then_with(|| a.cmp(b));
    match (an, bn) {
        (false, false) => mag,
        (true, true) => mag.reverse(),
        (false, true) => {
            if a == "0" && b == "0" {
                Ordering::Equal
            } else {
                Ordering::Greater
            }
        }
        (true, false) => {
            if a == "0" && b == "0" {
                Ordering::Equal
            } else {
                Ordering::Less
            }
        }
    }
}

/// a < b for two JSON numbers (int of any size, float), as Python.
pub fn json_lt(a: &Json, b: &Json) -> bool {
    json_cmp(a, b) == Some(Ordering::Less)
}

pub fn json_cmp(a: &Json, b: &Json) -> Option<Ordering> {
    match (a, b) {
        (Json::Big(x), Json::Big(y)) => Some(cmp_int_texts(x, y)),
        (Json::Big(x), Json::Float(f)) => cmp_big_float(x, *f),
        (Json::Float(f), Json::Big(x)) => cmp_big_float(x, *f).map(Ordering::reverse),
        (Json::Big(x), other) => Num::from_json(other).map(|n| cmp_int_texts(x, &n.text())),
        (other, Json::Big(y)) => Num::from_json(other).map(|n| cmp_int_texts(&n.text(), y)),
        _ => num_cmp(Num::from_json(a)?, Num::from_json(b)?),
    }
}

/// math.isfinite(v) of an int or a float: an int too large for a float
/// raises, as Python's does.
pub fn isfinite(v: &Json) -> Result<bool> {
    match v {
        Json::Float(x) => Ok(x.is_finite()),
        Json::Big(s) => {
            if s.parse::<f64>().map(|x| x.is_infinite()).unwrap_or(true) {
                raise("OverflowError", "int too large to convert to float")
            } else {
                Ok(true)
            }
        }
        _ => Ok(true),
    }
}

/// float(v) of a JSON number.
pub fn to_float(v: &Json) -> Result<f64> {
    match v {
        Json::Big(s) => {
            let x: f64 = s.parse().unwrap();
            if x.is_infinite() {
                raise("OverflowError", "int too large to convert to float")
            } else {
                Ok(x)
            }
        }
        other => Ok(other.f()),
    }
}

/// Python's // of two ints (floor division).
pub fn floordiv(a: i64, b: i64) -> Result<i64> {
    if b == 0 {
        return raise("ZeroDivisionError", "integer division or modulo by zero");
    }
    Ok(a.div_euclid(b) - if b < 0 && a.rem_euclid(b) != 0 { 1 } else { 0 })
}

/// Python's % of two ints (the sign of the divisor).
pub fn modulo(a: i64, b: i64) -> Result<i64> {
    Ok(a - b * floordiv(a, b)?)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn float_reprs() {
        for (x, s) in [
            (1.0, "1.0"),
            (0.1, "0.1"),
            (1e16, "1e+16"),
            (1.5e16, "1.5e+16"),
            (1234567890123456.0, "1234567890123456.0"),
            (0.0001, "0.0001"),
            (0.00001, "1e-05"),
            (-2.5e-7, "-2.5e-07"),
            (1e300, "1e+300"),
            (123.456, "123.456"),
        ] {
            assert_eq!(float_repr(x), s);
        }
    }

    #[test]
    fn ints_as_python() {
        assert_eq!(int_text(" 1_000 ").unwrap(), "1000");
        assert_eq!(int_text("-0").unwrap(), "0");
        assert_eq!(int_text("٣").unwrap(), "3");
        assert!(int_text("1__0").is_err());
        assert!(int_text("_1").is_err());
        assert_eq!(integral_text(1e20), "100000000000000000000");
        assert_eq!(integral_text(2f64.powi(70)), "1180591620717411303424");
        assert_eq!(floordiv(-7, 2).unwrap(), -4);
        assert_eq!(floordiv(7, -2).unwrap(), -4);
        assert_eq!(modulo(-7, 2).unwrap(), 1);
        assert_eq!(modulo(7, -2).unwrap(), -1);
    }

    #[test]
    fn rounds() {
        assert_eq!(round_i(2.5), 2);
        assert_eq!(round_i(3.5), 4);
        assert_eq!(round_to(0.1 + 0.2, 6), 0.3);
        assert_eq!(round_to(2.675, 2), 2.67);
    }
}

/// float(text) of a str: spaces round it, a sign, digits of any script
/// with "_" between them, a point, an exponent; "inf", "infinity" and
/// "nan" in any case. Python's ValueError otherwise.
pub fn float_of(text: &str) -> Result<f64> {
    let bad = || value_error(format!("could not convert string to float: {}", repr_str(text)));
    let s = unicode::strip(text);
    let mut ascii = String::with_capacity(s.len());
    let mut prev_digit = false;
    let chars: Vec<char> = s.chars().collect();
    for (i, &c) in chars.iter().enumerate() {
        if c == '_' {
            let next_digit = chars.get(i + 1).is_some_and(|n| unicode::decimal(*n).is_some());
            if !prev_digit || !next_digit {
                return bad();
            }
            prev_digit = false;
            continue;
        }
        if let Some(d) = unicode::decimal(c) {
            ascii.push(char::from_digit(d, 10).unwrap());
            prev_digit = true;
        } else if c.is_ascii() {
            ascii.push(c);
            prev_digit = false;
        } else {
            return bad();
        }
    }
    let body = ascii.strip_prefix(['+', '-']).unwrap_or(&ascii);
    let word = body.to_ascii_lowercase();
    if ["inf", "infinity", "nan"].contains(&word.as_str()) {
        let v = if word == "nan" { f64::NAN } else { f64::INFINITY };
        return Ok(if ascii.starts_with('-') { -v } else { v });
    }
    // digits, a point and an exponent only (Rust's parser takes no more)
    if body.is_empty() || !body.chars().all(|c| c.is_ascii_digit() || "+-.eE".contains(c)) {
        return bad();
    }
    match ascii.parse::<f64>() {
        Ok(v) => Ok(v),
        Err(_) => bad(),
    }
}

/// f"{x:.1f}" (and any number of places) as Python writes it.
pub fn fixed(x: f64, places: usize) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    format!("{x:.places$}")
}

/// float(v) of any value json.load makes, with Python's errors.
pub fn float_call(v: &Json) -> Result<f64> {
    match v {
        Json::Str(s) => float_of(s),
        Json::Bool(b) => Ok(*b as i64 as f64),
        Json::Int(_) | Json::Big(_) | Json::Float(_) => to_float(v),
        other => raise(
            "TypeError",
            format!("float() argument must be a string or a real number, not '{}'", other.class()),
        ),
    }
}

/// min(a, b) of two floats as Python picks: b only when b < a.
pub fn min2(a: f64, b: f64) -> f64 {
    if b < a {
        b
    } else {
        a
    }
}

/// max(a, b) of two floats as Python picks: b only when b > a.
pub fn max2(a: f64, b: f64) -> f64 {
    if b > a {
        b
    } else {
        a
    }
}

/// f"{x:g}" of any float.
pub fn g_any(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    let body = crate::pyfmt::g(x.abs());
    if x.is_sign_negative() {
        format!("-{body}")
    } else {
        body
    }
}

/// f"{x:W.Pf}": fixed with `places`, right-aligned in `width`.
pub fn fixed_w(x: f64, places: usize, width: usize) -> String {
    let s = fixed(x, places);
    format!("{s:>width$}")
}
