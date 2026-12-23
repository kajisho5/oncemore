//! Where Python's json.loads refuses a text, and how it says so: the
//! message and the position (in characters) of its JSONDecodeError, as the
//! C scanner of CPython finds them, or the ValueError of an int longer than
//! int() reads (4300 digits). Python 3.13 differs from 3.11 and 3.12 in two
//! places: it names a trailing comma, and it reads a \uXXXX escape that
//! ends the text (and a surrogate pair that does) before it finds the
//! string unterminated. A text it accepts is read by json::parse.

use crate::json::{self, Json};

#[derive(Debug, PartialEq)]
pub enum Fail {
    /// JSONDecodeError(msg, pos)
    Decode(&'static str, usize),
    /// ValueError: an int of this many digits
    Digits(usize),
}

impl Fail {
    /// The JSONDecodeError's (msg, lineno, colno) in the text, or the
    /// ValueError's message.
    pub fn located(&self, text: &str) -> std::result::Result<(String, usize, usize), String> {
        match self {
            Fail::Decode(msg, pos) => {
                let before: Vec<char> = text.chars().take(*pos).collect();
                let line = before.iter().filter(|&&c| c == '\n').count() + 1;
                let col = match before.iter().rposition(|&c| c == '\n') {
                    Some(k) => pos - k,
                    None => pos + 1,
                };
                Ok((msg.to_string(), line, col))
            }
            Fail::Digits(n) => Err(format!(
                "Exceeds the limit (4300 digits) for integer string conversion: value has {n} digits; \
                 use sys.set_int_max_str_digits() to increase the limit"
            )),
        }
    }
}

struct Scan {
    s: Vec<char>,
    v313: bool,
    /// an int of more than 4300 digits read (schemalite.loads' parse_int)
    long_ok: bool,
    /// how many lists and objects are open here
    depth: std::cell::Cell<usize>,
}

type R = std::result::Result<usize, Fail>;

fn stop(idx: usize) -> Fail {
    Fail::Decode("Expecting value", idx)
}

impl Scan {
    fn ws(&self, mut i: usize) -> usize {
        while i < self.s.len() && matches!(self.s[i], ' ' | '\t' | '\n' | '\r') {
            i += 1;
        }
        i
    }

    fn at(&self, i: usize) -> Option<char> {
        self.s.get(i).copied()
    }

    fn word(&self, i: usize, w: &str) -> bool {
        let w: Vec<char> = w.chars().collect();
        self.s.get(i..i + w.len()) == Some(&w[..])
    }

    fn value(&self, idx: usize) -> R {
        let Some(c) = self.at(idx) else {
            return Err(stop(idx));
        };
        match c {
            '"' => return self.string(idx + 1),
            '{' | '[' => {
                // (each level is a call of its own: a file of a thousand would end the whole app; §517)
                if self.depth.get() >= json::DEEPEST && !crate::contract::as_1_6() {
                    return Err(Fail::Decode("nested too deeply", idx));
                }
                self.depth.set(self.depth.get() + 1);
                let r = if c == '{' { self.object(idx + 1) } else { self.array(idx + 1) };
                self.depth.set(self.depth.get() - 1);
                return r;
            }
            _ => {}
        }
        for (first, w) in [
            ('n', "null"),
            ('t', "true"),
            ('f', "false"),
            ('N', "NaN"),
            ('I', "Infinity"),
            ('-', "-Infinity"),
        ] {
            if c == first && self.word(idx, w) {
                return Ok(idx + w.chars().count());
            }
        }
        self.number(idx)
    }

    fn number(&self, start: usize) -> R {
        let n = self.s.len();
        let digit = |i: usize| i < n && self.s[i].is_ascii_digit();
        let mut idx = start;
        if self.s[idx] == '-' {
            idx += 1;
            if idx >= n {
                return Err(stop(start));
            }
        }
        match self.s[idx] {
            '1'..='9' => {
                idx += 1;
                while digit(idx) {
                    idx += 1;
                }
            }
            '0' => idx += 1,
            _ => return Err(stop(start)),
        }
        let mut float = false;
        if idx + 1 < n && self.s[idx] == '.' && digit(idx + 1) {
            float = true;
            idx += 2;
            while digit(idx) {
                idx += 1;
            }
        }
        if idx + 1 < n && matches!(self.s[idx], 'e' | 'E') {
            let e = idx;
            idx += 1;
            if idx + 1 < n && matches!(self.s[idx], '+' | '-') {
                idx += 1;
            }
            while digit(idx) {
                idx += 1;
            }
            if self.s[idx - 1].is_ascii_digit() {
                float = true;
            } else {
                idx = e;
            }
        }
        if !float {
            let digits = idx - start - usize::from(self.s[start] == '-');
            if digits > 4300 && !self.long_ok {
                return Err(Fail::Digits(digits));
            }
        }
        Ok(idx)
    }

    fn hex(&self, from: usize) -> Option<u32> {
        let mut v = 0;
        for i in from..from + 4 {
            v = v * 16 + self.at(i)?.to_digit(16)?;
        }
        Some(v)
    }

    /// The end of the string that opens at end - 1.
    fn string(&self, mut end: usize) -> R {
        let begin = end - 1;
        let len = self.s.len();
        loop {
            let mut next = end;
            let mut c = '\0';
            while next < len {
                c = self.s[next];
                if c == '"' || c == '\\' {
                    break;
                }
                if (c as u32) <= 0x1f {
                    return Err(Fail::Decode("Invalid control character at", next));
                }
                next += 1;
            }
            if next >= len {
                return Err(Fail::Decode("Unterminated string starting at", begin));
            }
            if c == '"' {
                return Ok(next + 1);
            }
            next += 1;
            if next == len {
                return Err(Fail::Decode("Unterminated string starting at", begin));
            }
            let c = self.s[next];
            if c != 'u' {
                end = next + 1;
                if !matches!(c, '"' | '\\' | '/' | 'b' | 'f' | 'n' | 'r' | 't') {
                    return Err(Fail::Decode("Invalid \\escape", end - 2));
                }
                continue;
            }
            next += 1;
            end = next + 4;
            if if self.v313 { end > len } else { end >= len } {
                return Err(Fail::Decode("Invalid \\uXXXX escape", next - 1));
            }
            let Some(v) = self.hex(next) else {
                return Err(Fail::Decode("Invalid \\uXXXX escape", end - 5));
            };
            let room = if self.v313 { end + 6 <= len } else { end + 6 < len };
            if (0xD800..0xDC00).contains(&v) && room && self.s[end] == '\\' && self.s[end + 1] == 'u' {
                end += 6;
                let Some(lo) = self.hex(end - 4) else {
                    return Err(Fail::Decode("Invalid \\uXXXX escape", end - 5));
                };
                if !(0xDC00..0xE000).contains(&lo) {
                    end -= 6;
                }
            }
        }
    }

    fn object(&self, idx: usize) -> R {
        let end = self.s.len();
        let mut idx = self.ws(idx);
        if idx >= end || self.s[idx] != '}' {
            while idx < end {
                if self.s[idx] != '"' {
                    return Err(Fail::Decode(
                        "Expecting property name enclosed in double quotes",
                        idx,
                    ));
                }
                idx = self.ws(self.string(idx + 1)?);
                if self.at(idx) != Some(':') {
                    return Err(Fail::Decode("Expecting ':' delimiter", idx));
                }
                idx = self.ws(self.value(self.ws(idx + 1))?);
                if self.at(idx) == Some('}') {
                    break;
                }
                if self.at(idx) != Some(',') {
                    return Err(Fail::Decode("Expecting ',' delimiter", idx));
                }
                let comma = idx;
                idx = self.ws(idx + 1);
                if self.v313 && self.at(idx) == Some('}') {
                    return Err(Fail::Decode("Illegal trailing comma before end of object", comma));
                }
            }
            if self.at(idx) != Some('}') {
                return Err(Fail::Decode(
                    "Expecting property name enclosed in double quotes",
                    idx,
                ));
            }
        }
        Ok(idx + 1)
    }

    fn array(&self, idx: usize) -> R {
        let end = self.s.len();
        let mut idx = self.ws(idx);
        if idx >= end || self.s[idx] != ']' {
            while idx < end {
                idx = self.ws(self.value(idx)?);
                if self.at(idx) == Some(']') {
                    break;
                }
                if self.at(idx) != Some(',') {
                    return Err(Fail::Decode("Expecting ',' delimiter", idx));
                }
                let comma = idx;
                idx = self.ws(idx + 1);
                if self.v313 && self.at(idx) == Some(']') {
                    return Err(Fail::Decode("Illegal trailing comma before end of array", comma));
                }
            }
            if self.at(idx) != Some(']') {
                return Err(Fail::Decode("Expecting value", idx));
            }
        }
        Ok(idx + 1)
    }
}

/// Why json.loads(text) refuses the text (None: it reads it). `v313`:
/// Python 3.13 or later.
pub fn check(text: &str, v313: bool) -> Option<Fail> {
    check_with(text, v313, false)
}

fn check_with(text: &str, v313: bool, long_ok: bool) -> Option<Fail> {
    let scan = Scan {
        s: text.chars().collect(),
        v313,
        long_ok,
        depth: std::cell::Cell::new(0),
    };
    if scan.at(0) == Some('\u{feff}') {
        return Some(Fail::Decode("Unexpected UTF-8 BOM (decode using utf-8-sig)", 0));
    }
    match scan.value(scan.ws(0)) {
        Err(f) => Some(f),
        Ok(end) => {
            let end = scan.ws(end);
            (end != scan.s.len()).then_some(Fail::Decode("Extra data", end))
        }
    }
}

/// schemalite.loads(text): json.loads with a parse_int that keeps an int
/// of more than 4300 digits (as its digits, Json::Big), and the (path,
/// message) of each such int; with any, the data is not to be used (§397).
#[allow(clippy::type_complexity)]
pub fn loads_long(
    text: &str,
    v313: bool,
) -> crate::errors::Result<std::result::Result<(Json, Vec<(String, String)>), Fail>> {
    if let Some(f) = check_with(text, v313, true) {
        return Ok(Err(f));
    }
    let data = match json::parse(text) {
        Ok(v) => v,
        // (half of a character, a surrogate alone: Python keeps it and fails when it writes; §517)
        Err(e) if e.kind == "JSONDecodeError" && e.message.starts_with(json::HALF) => {
            let at = e.message.rsplit("(byte ").next().and_then(|n| n.trim_end_matches(')').parse::<usize>().ok()).unwrap_or(0);
            let chars = text.char_indices().take_while(|(i, _)| *i < at).count();
            return Ok(Err(Fail::Decode("a damaged character (half of one)", chars.saturating_sub(1))));
        }
        Err(e) => return Err(e),
    };
    let mut long = vec![];
    long_numbers(&data, &mut vec![], &mut long);
    Ok(Ok((data, long)))
}

enum Step {
    Key(String),
    Index(usize),
}

/// schemalite._path
fn path_text(parts: &[Step]) -> String {
    let mut out = String::new();
    for p in parts {
        match p {
            Step::Index(i) => out.push_str(&format!("[{i}]")),
            Step::Key(k) => {
                if !out.is_empty() {
                    out.push('.');
                }
                out.push_str(k);
            }
        }
    }
    if out.is_empty() {
        "(root)".into()
    } else {
        out
    }
}

fn long_numbers(v: &Json, path: &mut Vec<Step>, out: &mut Vec<(String, String)>) {
    match v {
        Json::Big(t) => {
            let digits = t.trim_start_matches('-').chars().count();
            if digits > 4300 {
                out.push((
                    path_text(path),
                    format!("{}; this one has {digits} digits", crate::schemalite::TOO_LARGE),
                ));
            }
        }
        Json::Obj(items) => {
            for (k, x) in items {
                path.push(Step::Key(k.clone()));
                long_numbers(x, path, out);
                path.pop();
            }
        }
        Json::Arr(xs) => {
            for (i, x) in xs.iter().enumerate() {
                path.push(Step::Index(i));
                long_numbers(x, path, out);
                path.pop();
            }
        }
        _ => {}
    }
}

/// json.loads(text): the value, or why it is refused.
pub fn loads(text: &str, v313: bool) -> crate::errors::Result<std::result::Result<Json, Fail>> {
    Ok(match check(text, v313) {
        Some(f) => Err(f),
        None => Ok(json::parse(text)?),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn as_python() {
        let d = |t: &str, v| check(t, v);
        assert_eq!(d("[1, ]", false), Some(Fail::Decode("Expecting value", 4)));
        assert_eq!(
            d("[1, ]", true),
            Some(Fail::Decode("Illegal trailing comma before end of array", 2))
        );
        assert_eq!(
            d("\"\\u1234", false),
            Some(Fail::Decode("Invalid \\uXXXX escape", 2))
        );
        assert_eq!(
            d("\"\\u1234", true),
            Some(Fail::Decode("Unterminated string starting at", 0))
        );
        assert_eq!(d("1.", false), Some(Fail::Decode("Extra data", 1)));
        assert_eq!(d("-Infinity", false), None);
    }
}
