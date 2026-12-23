//! JSON as Python's json module reads and writes it: ints and floats kept
//! apart (an int of any size), NaN and Infinity read, an object's keys in
//! order (a repeated key keeps its first place and its last value, as a
//! dict does), and json.dumps's text (ensure_ascii, ", " and ": ").
//! Also repr() and str() of the values, as Python's messages print them.

use crate::errors::{raise, Result};
use crate::py;

#[derive(Clone, Debug, PartialEq)]
pub enum Json {
    Null,
    Bool(bool),
    Int(i64),
    /// an int outside i64: its decimal digits, with "-" when negative
    Big(String),
    Float(f64),
    Str(String),
    Arr(Vec<Json>),
    Obj(Vec<(String, Json)>),
}

impl Json {
    pub fn get(&self, key: &str) -> Option<&Json> {
        match self {
            Json::Obj(items) => items.iter().find(|(k, _)| k == key).map(|(_, v)| v),
            _ => None,
        }
    }

    pub fn has(&self, key: &str) -> bool {
        self.get(key).is_some()
    }

    pub fn str(s: &str) -> Json {
        Json::Str(s.to_string())
    }

    /// An int from its decimal text (as int() makes it, any size).
    pub fn int_text(text: &str) -> Json {
        match text.parse::<i64>() {
            Ok(v) => Json::Int(v),
            Err(_) => Json::Big(text.to_string()),
        }
    }

    pub fn as_str(&self) -> Option<&str> {
        match self {
            Json::Str(s) => Some(s),
            _ => None,
        }
    }

    pub fn as_arr(&self) -> Option<&Vec<Json>> {
        match self {
            Json::Arr(a) => Some(a),
            _ => None,
        }
    }

    /// int or float, not bool (isinstance(v, (int, float)) and not bool)
    pub fn is_number(&self) -> bool {
        matches!(self, Json::Int(_) | Json::Big(_) | Json::Float(_))
    }

    pub fn is_int(&self) -> bool {
        matches!(self, Json::Int(_) | Json::Big(_))
    }

    /// The value as a float (bools as 0 and 1), for numbers whose size the
    /// callers keep well inside a float's.
    pub fn f(&self) -> f64 {
        match self {
            Json::Bool(b) => *b as i64 as f64,
            Json::Int(i) => *i as f64,
            Json::Big(s) => s.parse::<f64>().unwrap_or(f64::NAN),
            Json::Float(x) => *x,
            _ => f64::NAN,
        }
    }

    /// Python's truth value.
    pub fn truthy(&self) -> bool {
        match self {
            Json::Null => false,
            Json::Bool(b) => *b,
            Json::Int(i) => *i != 0,
            Json::Big(_) => true,
            Json::Float(x) => *x != 0.0,
            Json::Str(s) => !s.is_empty(),
            Json::Arr(a) => !a.is_empty(),
            Json::Obj(o) => !o.is_empty(),
        }
    }

    /// The name of the value's Python class.
    pub fn class(&self) -> &'static str {
        match self {
            Json::Null => "NoneType",
            Json::Bool(_) => "bool",
            Json::Int(_) | Json::Big(_) => "int",
            Json::Float(_) => "float",
            Json::Str(_) => "str",
            Json::Arr(_) => "list",
            Json::Obj(_) => "dict",
        }
    }

    /// repr() of the value.
    pub fn repr(&self) -> String {
        let mut out = String::new();
        repr_into(self, &mut out);
        out
    }

    /// str() of the value (a str as it is, the rest as repr()).
    pub fn to_str(&self) -> String {
        match self {
            Json::Str(s) => s.clone(),
            other => other.repr(),
        }
    }
}

fn repr_into(v: &Json, out: &mut String) {
    match v {
        Json::Null => out.push_str("None"),
        Json::Bool(true) => out.push_str("True"),
        Json::Bool(false) => out.push_str("False"),
        Json::Int(i) => out.push_str(&i.to_string()),
        Json::Big(s) => out.push_str(s),
        Json::Float(x) => out.push_str(&py::float_repr(*x)),
        Json::Str(s) => out.push_str(&py::repr_str(s)),
        Json::Arr(items) => {
            out.push('[');
            for (i, x) in items.iter().enumerate() {
                if i > 0 {
                    out.push_str(", ");
                }
                repr_into(x, out);
            }
            out.push(']');
        }
        Json::Obj(items) => {
            out.push('{');
            for (i, (k, x)) in items.iter().enumerate() {
                if i > 0 {
                    out.push_str(", ");
                }
                out.push_str(&py::repr_str(k));
                out.push_str(": ");
                repr_into(x, out);
            }
            out.push('}');
        }
    }
}

/// Python's == between two values json.load made: 1 == 1.0 == True, a
/// dict equal whatever the order of its keys.
pub fn py_eq(a: &Json, b: &Json) -> bool {
    use Json::*;
    match (a, b) {
        (Null, Null) => true,
        (Str(x), Str(y)) => x == y,
        (Arr(x), Arr(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| py_eq(p, q)),
        (Obj(x), Obj(y)) => {
            x.len() == y.len()
                && x.iter()
                    .all(|(k, v)| y.iter().any(|(k2, v2)| k == k2 && py_eq(v, v2)))
        }
        (Big(x), Big(y)) => x == y,
        (Big(_), Int(_) | Bool(_)) | (Int(_) | Bool(_), Big(_)) => false,
        (Big(x), Float(f)) | (Float(f), Big(x)) => {
            py::cmp_big_float(x, *f) == Some(std::cmp::Ordering::Equal)
        }
        _ => match (num_of(a), num_of(b)) {
            (Some(x), Some(y)) => py::num_cmp(x, y) == Some(std::cmp::Ordering::Equal),
            _ => false,
        },
    }
}

fn num_of(v: &Json) -> Option<py::Num> {
    match v {
        Json::Bool(b) => Some(py::Num::Int(*b as i64)),
        Json::Int(i) => Some(py::Num::Int(*i)),
        Json::Float(x) => Some(py::Num::Float(*x)),
        _ => None,
    }
}

/// The most lists and objects one inside another that are read: each is a call of its own, and a text of a thousand would
/// end the program (§517). A project has about ten.
pub const DEEPEST: usize = 200;
/// What parse() says of an escape that is half of a character
pub const HALF: &str = "a lone surrogate";

struct Parser<'a> {
    s: &'a [u8],
    i: usize,
    depth: usize,
}

impl Parser<'_> {
    fn bad<T>(&self, what: &str) -> Result<T> {
        raise("JSONDecodeError", format!("{what} (byte {})", self.i))
    }

    fn ws(&mut self) {
        while self.i < self.s.len() && matches!(self.s[self.i], b' ' | b'\t' | b'\n' | b'\r') {
            self.i += 1;
        }
    }

    fn starts(&self, word: &[u8]) -> bool {
        self.s[self.i..].starts_with(word)
    }

    fn value(&mut self) -> Result<Json> {
        self.depth += 1;
        if self.depth > DEEPEST + 1 && !crate::contract::as_1_6() {
            return self.bad("nested too deeply");
        }
        let v = self.value_();
        self.depth -= 1;
        v
    }

    fn value_(&mut self) -> Result<Json> {
        self.ws();
        let Some(&c) = self.s.get(self.i) else {
            return self.bad("Expecting value");
        };
        match c {
            b'{' => {
                self.i += 1;
                let mut items: Vec<(String, Json)> = Vec::new();
                self.ws();
                if self.s.get(self.i) == Some(&b'}') {
                    self.i += 1;
                    return Ok(Json::Obj(items));
                }
                loop {
                    self.ws();
                    if self.s.get(self.i) != Some(&b'"') {
                        return self.bad("Expecting property name enclosed in double quotes");
                    }
                    let k = self.string()?;
                    self.ws();
                    if self.s.get(self.i) != Some(&b':') {
                        return self.bad("Expecting ':' delimiter");
                    }
                    self.i += 1;
                    let v = self.value()?;
                    match items.iter_mut().find(|(key, _)| *key == k) {
                        Some(item) => item.1 = v,
                        None => items.push((k, v)),
                    }
                    self.ws();
                    match self.s.get(self.i) {
                        Some(b',') => self.i += 1,
                        Some(b'}') => {
                            self.i += 1;
                            return Ok(Json::Obj(items));
                        }
                        _ => return self.bad("Expecting ',' delimiter"),
                    }
                }
            }
            b'[' => {
                self.i += 1;
                let mut items = Vec::new();
                self.ws();
                if self.s.get(self.i) == Some(&b']') {
                    self.i += 1;
                    return Ok(Json::Arr(items));
                }
                loop {
                    items.push(self.value()?);
                    self.ws();
                    match self.s.get(self.i) {
                        Some(b',') => self.i += 1,
                        Some(b']') => {
                            self.i += 1;
                            return Ok(Json::Arr(items));
                        }
                        _ => return self.bad("Expecting ',' delimiter"),
                    }
                }
            }
            b'"' => Ok(Json::Str(self.string()?)),
            b't' if self.starts(b"true") => {
                self.i += 4;
                Ok(Json::Bool(true))
            }
            b'f' if self.starts(b"false") => {
                self.i += 5;
                Ok(Json::Bool(false))
            }
            b'n' if self.starts(b"null") => {
                self.i += 4;
                Ok(Json::Null)
            }
            b'N' if self.starts(b"NaN") => {
                self.i += 3;
                Ok(Json::Float(f64::NAN))
            }
            b'I' if self.starts(b"Infinity") => {
                self.i += 8;
                Ok(Json::Float(f64::INFINITY))
            }
            b'-' if self.starts(b"-Infinity") => {
                self.i += 9;
                Ok(Json::Float(f64::NEG_INFINITY))
            }
            b'-' | b'0'..=b'9' => self.number(),
            _ => self.bad("Expecting value"),
        }
    }

    /// json's NUMBER_RE: -?(0|[1-9]\d*)(\.\d+)?([eE][-+]?\d+)?, an int
    /// without a fraction or an exponent.
    fn number(&mut self) -> Result<Json> {
        let start = self.i;
        let digits = |p: &mut Self| {
            let k = p.i;
            while p.s.get(p.i).is_some_and(|c| c.is_ascii_digit()) {
                p.i += 1;
            }
            p.i - k
        };
        if self.s[self.i] == b'-' {
            self.i += 1;
        }
        match self.s.get(self.i) {
            Some(b'0') => self.i += 1,
            Some(b'1'..=b'9') => {
                digits(self);
            }
            _ => {
                self.i = start;
                return self.bad("Expecting value");
            }
        }
        let mut float = false;
        if self.s.get(self.i) == Some(&b'.') && self.s.get(self.i + 1).is_some_and(|c| c.is_ascii_digit()) {
            self.i += 1;
            digits(self);
            float = true;
        }
        if matches!(self.s.get(self.i), Some(b'e' | b'E')) {
            let save = self.i;
            self.i += 1;
            if matches!(self.s.get(self.i), Some(b'+' | b'-')) {
                self.i += 1;
            }
            if digits(self) == 0 {
                self.i = save;
            } else {
                float = true;
            }
        }
        let text = std::str::from_utf8(&self.s[start..self.i]).unwrap();
        if float {
            Ok(Json::Float(text.parse::<f64>().unwrap()))
        } else {
            let t = text
                .strip_prefix("-0")
                .map(|r| if r.is_empty() { "0" } else { text })
                .unwrap_or(text);
            Ok(Json::int_text(t))
        }
    }

    fn hex4(&mut self) -> Result<u32> {
        let h = self
            .s
            .get(self.i..self.i + 4)
            .and_then(|h| std::str::from_utf8(h).ok());
        match h.and_then(|h| u32::from_str_radix(h, 16).ok()) {
            Some(v) => {
                self.i += 4;
                Ok(v)
            }
            None => self.bad("Invalid \\uXXXX escape"),
        }
    }

    fn string(&mut self) -> Result<String> {
        self.i += 1;
        let mut text = String::new();
        loop {
            let Some(&c) = self.s.get(self.i) else {
                return self.bad("Unterminated string");
            };
            match c {
                b'"' => {
                    self.i += 1;
                    return Ok(text);
                }
                b'\\' => {
                    let e = self.s.get(self.i + 1).copied();
                    self.i += 2;
                    let ch = match e {
                        Some(b'"') => '"',
                        Some(b'\\') => '\\',
                        Some(b'/') => '/',
                        Some(b'b') => '\u{8}',
                        Some(b'f') => '\u{c}',
                        Some(b'n') => '\n',
                        Some(b'r') => '\r',
                        Some(b't') => '\t',
                        Some(b'u') => {
                            let mut v = self.hex4()?;
                            if (0xD800..0xDC00).contains(&v) && self.starts(b"\\u") {
                                self.i += 2;
                                let lo = self.hex4()?;
                                if !(0xDC00..0xE000).contains(&lo) {
                                    return self.bad(HALF);
                                }
                                v = 0x10000 + ((v - 0xD800) << 10) + (lo - 0xDC00);
                            }
                            match char::from_u32(v) {
                                Some(c) => c,
                                None => return self.bad(HALF),
                            }
                        }
                        _ => return self.bad("Invalid \\escape"),
                    };
                    text.push(ch);
                }
                0..=0x1f => return self.bad("Invalid control character"),
                _ => {
                    // (the input is a str: one character's bytes at a time)
                    let n = match c {
                        0..=0x7f => 1,
                        0xc0..=0xdf => 2,
                        0xe0..=0xef => 3,
                        _ => 4,
                    };
                    let end = (self.i + n).min(self.s.len());
                    match std::str::from_utf8(&self.s[self.i..end]) {
                        Ok(ch) => text.push_str(ch),
                        Err(_) => return self.bad("Invalid UTF-8"),
                    }
                    self.i = end;
                }
            }
        }
    }
}

/// json.loads(text).
pub fn parse(text: &str) -> Result<Json> {
    let mut p = Parser {
        s: text.as_bytes(),
        i: 0,
        depth: 0,
    };
    let v = p.value()?;
    p.ws();
    if p.i != p.s.len() {
        return p.bad("Extra data");
    }
    Ok(v)
}

fn quote(s: &str, out: &mut String) {
    quote_as(s, out, true)
}

fn quote_as(s: &str, out: &mut String, ascii: bool) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            ' '..='~' => out.push(c),
            _ if !ascii && c >= ' ' => out.push(c),
            _ => {
                let mut buf = [0u16; 2];
                for u in c.encode_utf16(&mut buf) {
                    out.push_str(&format!("\\u{:04x}", u));
                }
            }
        }
    }
    out.push('"');
}

fn write(v: &Json, out: &mut String) {
    match v {
        Json::Null => out.push_str("null"),
        Json::Bool(true) => out.push_str("true"),
        Json::Bool(false) => out.push_str("false"),
        Json::Int(i) => out.push_str(&i.to_string()),
        Json::Big(s) => out.push_str(s),
        Json::Float(x) => {
            if x.is_nan() {
                out.push_str("NaN")
            } else if x.is_infinite() {
                out.push_str(if *x > 0.0 { "Infinity" } else { "-Infinity" })
            } else {
                out.push_str(&py::float_repr(*x))
            }
        }
        Json::Str(s) => quote(s, out),
        Json::Arr(items) => {
            out.push('[');
            for (i, x) in items.iter().enumerate() {
                if i > 0 {
                    out.push_str(", ");
                }
                write(x, out);
            }
            out.push(']');
        }
        Json::Obj(items) => {
            out.push('{');
            for (i, (k, x)) in items.iter().enumerate() {
                if i > 0 {
                    out.push_str(", ");
                }
                quote(k, out);
                out.push_str(": ");
                write(x, out);
            }
            out.push('}');
        }
    }
}

/// json.dumps(v, ensure_ascii=..., sort_keys=...) with its separators.
pub fn dumps_with(v: &Json, ascii: bool, sort_keys: bool) -> String {
    fn w(v: &Json, out: &mut String, ascii: bool, sort: bool) {
        match v {
            Json::Str(s) => quote_as(s, out, ascii),
            Json::Arr(items) => {
                out.push('[');
                for (i, x) in items.iter().enumerate() {
                    if i > 0 {
                        out.push_str(", ");
                    }
                    w(x, out, ascii, sort);
                }
                out.push(']');
            }
            Json::Obj(items) => {
                let mut items: Vec<&(String, Json)> = items.iter().collect();
                if sort {
                    items.sort_by(|a, b| a.0.cmp(&b.0));
                }
                out.push('{');
                for (i, (k, x)) in items.into_iter().enumerate() {
                    if i > 0 {
                        out.push_str(", ");
                    }
                    quote_as(k, out, ascii);
                    out.push_str(": ");
                    w(x, out, ascii, sort);
                }
                out.push('}');
            }
            other => write(other, out),
        }
    }
    let mut out = String::new();
    w(v, &mut out, ascii, sort_keys);
    out
}

/// json.dumps(v) with its defaults.
pub fn dumps(v: &Json) -> String {
    let mut out = String::new();
    write(v, &mut out);
    out
}

/// A dict built in order: a key set again keeps its place (as d[k] = v does).
pub fn set(items: &mut Vec<(String, Json)>, key: &str, value: Json) {
    match items.iter_mut().find(|(k, _)| k == key) {
        Some(item) => item.1 = value,
        None => items.push((key.to_string(), value)),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_and_writes() {
        let v = parse(r#"{"a": [1, 2.5, -0.0, 1e400, NaN, "\u00e9\ud83c\udf82"], "b": 99999999999999999999, "a": null}"#).unwrap();
        assert_eq!(dumps(&v), r#"{"a": null, "b": 99999999999999999999}"#);
        let v = parse(r#"[1, 2.5, -0.0, 1e400, -Infinity, "\u00e9\ud83c\udf82", true]"#).unwrap();
        assert_eq!(
            dumps(&v),
            r#"[1, 2.5, -0.0, Infinity, -Infinity, "\u00e9\ud83c\udf82", true]"#
        );
        assert_eq!(v.repr(), "[1, 2.5, -0.0, inf, -inf, 'é🎂', True]");
    }

    #[test]
    fn equal_as_python() {
        let a = parse("[1, true, {\"x\": 1, \"y\": 2}]").unwrap();
        let b = parse("[1.0, 1, {\"y\": 2.0, \"x\": true}]").unwrap();
        assert!(py_eq(&a, &b));
        assert!(!py_eq(&parse("NaN").unwrap(), &parse("NaN").unwrap()));
    }
}
