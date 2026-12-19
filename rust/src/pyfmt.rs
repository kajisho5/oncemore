//! Python's str.format with int keyword arguments, as project's
//! label_format ("{n}", "{n:02d}") and page_format ("{p}/{pages}") use it:
//! literal braces, field names with attributes and indexes, conversions,
//! nested fields in a format spec, and the format spec mini-language for
//! an int (and for its str, after a conversion). A refusal is the class
//! Python raises (ValueError, KeyError, IndexError, TypeError,
//! AttributeError): the callers catch some and not others.
//!
//! Not ported: an attribute of int other than real, imag, numerator and
//! denominator (a bound method or a class, whose text has an address)
//! raises "NotPorted".

use crate::errors::{raise, value_error, Result};

fn err<T>(kind: &str, m: impl Into<String>) -> Result<T> {
    raise(kind, m)
}

/// One piece of a format string, as string.Formatter().parse gives it:
/// literal text, then the field (name, spec, conversion) when there is one.
pub struct Piece {
    pub literal: String,
    pub field: Option<(String, String, Option<char>)>,
}

/// string.Formatter().parse(fmt), all at once (it raises at the first
/// fault, as the list() of it does).
pub fn parse(fmt: &str) -> Result<Vec<Piece>> {
    let s: Vec<char> = fmt.chars().collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < s.len() {
        let (piece, next) = next_piece(&s, i)?;
        out.push(piece);
        i = next;
    }
    Ok(out)
}

/// The piece starting at `i` and where the next starts.
fn next_piece(s: &[char], mut i: usize) -> Result<(Piece, usize)> {
    let mut literal = String::new();
    while i < s.len() {
        let c = s[i];
        if c == '{' || c == '}' {
            let doubled = i + 1 < s.len() && s[i + 1] == c;
            if doubled {
                literal.push(c);
                i += 2;
                return Ok((Piece { literal, field: None }, i));
            }
            if c == '}' {
                return value_error("Single '}' encountered in format string");
            }
            break;
        }
        literal.push(c);
        i += 1;
    }
    if i >= s.len() {
        return Ok((Piece { literal, field: None }, i));
    }
    // a field: s[i] == '{'
    i += 1;
    if i >= s.len() {
        return value_error("Single '{' encountered in format string");
    }
    // its extent: braces counted, a bracket's insides and a conversion's
    // character skipped
    let start = i;
    let mut count = 1;
    let mut in_name = true;
    let end;
    loop {
        if i >= s.len() {
            return value_error("expected '}' before end of string");
        }
        let c = s[i];
        i += 1;
        if in_name {
            match c {
                '[' => {
                    while i < s.len() && s[i] != ']' {
                        i += 1;
                    }
                    continue;
                }
                '!' => {
                    // (the conversion's character, then ':' or the end)
                    if i >= s.len() {
                        return value_error("end of string while looking for conversion specifier");
                    }
                    i += 1;
                    if i < s.len() && s[i] != ':' && s[i] != '}' {
                        return value_error("expected ':' after conversion specifier");
                    }
                    if i >= s.len() {
                        return value_error("unmatched '{' in format spec");
                    }
                    in_name = false;
                    continue;
                }
                ':' => {
                    in_name = false;
                    continue;
                }
                '{' => {
                    count += 1;
                    in_name = false;
                    continue;
                }
                '}' => {
                    end = i - 1;
                    break;
                }
                _ => continue,
            }
        }
        match c {
            '{' => count += 1,
            '}' => {
                count -= 1;
                if count == 0 {
                    end = i - 1;
                    break;
                }
            }
            _ => {}
        }
    }
    let body: Vec<char> = s[start..end].to_vec();
    let field = split_field(&body)?;
    Ok((
        Piece {
            literal,
            field: Some(field),
        },
        i,
    ))
}

/// (name, spec, conversion) of a field's text.
fn split_field(b: &[char]) -> Result<(String, String, Option<char>)> {
    let mut i = 0;
    while i < b.len() {
        match b[i] {
            '[' => {
                while i < b.len() && b[i] != ']' {
                    i += 1;
                }
                if i < b.len() {
                    i += 1;
                }
                continue;
            }
            '{' => return value_error("unexpected '{' in field name"),
            ':' | '!' => break,
            _ => i += 1,
        }
    }
    let name: String = b[..i].iter().collect();
    if i >= b.len() {
        return Ok((name, String::new(), None));
    }
    let mut conv = None;
    if b[i] == '!' {
        if i + 1 >= b.len() {
            return value_error("end of string while looking for conversion specifier");
        }
        conv = Some(b[i + 1]);
        i += 2;
        if i < b.len() {
            if b[i] != ':' {
                return value_error("expected ':' after conversion specifier");
            }
            i += 1;
        }
    } else {
        i += 1;
    }
    Ok((name, b[i..].iter().collect(), conv))
}

/// fmt.format(**kw) for int arguments.
pub fn format(fmt: &str, kw: &[(&str, i64)]) -> Result<String> {
    build(fmt, kw, 2)
}

fn build(fmt: &str, kw: &[(&str, i64)], depth: i32) -> Result<String> {
    if depth <= 0 {
        return value_error("Max string recursion exceeded");
    }
    let s: Vec<char> = fmt.chars().collect();
    let mut out = String::new();
    let mut i = 0;
    let mut auto: Option<bool> = None;
    while i < s.len() {
        let (piece, next) = next_piece(&s, i)?;
        i = next;
        out.push_str(&piece.literal);
        let Some((name, spec, conv)) = piece.field else {
            continue;
        };
        let value = field_value(&name, kw, &mut auto)?;
        let text = match conv {
            None => None,
            Some('r') | Some('s') | Some('a') => Some(value.to_string()),
            Some(c) => return value_error(format!("Unknown conversion specifier {c}")),
        };
        // (expanded only when it has a field, as CPython's build_string)
        let spec = if spec.contains('{') {
            build(&spec, kw, depth - 1)?
        } else {
            spec
        };
        out.push_str(&match text {
            Some(t) => format_str(&t, &spec)?,
            None => format_int(value, &spec)?,
        });
    }
    Ok(out)
}

fn field_value(name: &str, kw: &[(&str, i64)], auto: &mut Option<bool>) -> Result<i64> {
    let n: Vec<char> = name.chars().collect();
    let mut i = 0;
    while i < n.len() && n[i] != '.' && n[i] != '[' {
        i += 1;
    }
    let first: String = n[..i].iter().collect();
    let mut value = if first.is_empty() {
        if *auto == Some(false) {
            return value_error("cannot switch from manual field specification to automatic field numbering");
        }
        *auto = Some(true);
        return err(
            "IndexError",
            "Replacement index 0 out of range for positional args tuple",
        );
    } else if first.chars().all(|c| c.is_ascii_digit()) {
        if *auto == Some(true) {
            return value_error("cannot switch from automatic field numbering to manual field specification");
        }
        *auto = Some(false);
        let k = first.trim_start_matches('0');
        return err(
            "IndexError",
            format!(
                "Replacement index {} out of range for positional args tuple",
                if k.is_empty() { "0" } else { k }
            ),
        );
    } else {
        match kw.iter().find(|(k, _)| *k == first) {
            Some((_, v)) => *v,
            None => return err("KeyError", crate::py::repr_str(&first)),
        }
    };
    // the attributes and indexes, each looked up as it is read
    while i < n.len() {
        let c = n[i];
        i += 1;
        if c == '.' {
            let st = i;
            while i < n.len() && n[i] != '.' && n[i] != '[' {
                i += 1;
            }
            let attr: String = n[st..i].iter().collect();
            if attr.is_empty() {
                return value_error("Empty attribute in format string");
            }
            value = match attr.as_str() {
                "real" | "numerator" => value,
                "imag" => 0,
                "denominator" => 1,
                a if INT_ATTRS.contains(&a) => return err("NotPorted", format!("int.{a}")),
                a => return err("AttributeError", format!("'int' object has no attribute '{a}'")),
            };
        } else if c == '[' {
            let st = i;
            while i < n.len() && n[i] != ']' {
                i += 1;
            }
            if i >= n.len() {
                return value_error("Missing ']' in format string");
            }
            if i == st {
                return value_error("Empty attribute in format string");
            }
            return err("TypeError", "'int' object is not subscriptable");
        } else {
            return value_error("Only '.' or '[' may follow ']' in format field specifier");
        }
    }
    Ok(value)
}

/// dir(int) less the four read above.
const INT_ATTRS: [&str; 22] = [
    "as_integer_ratio",
    "bit_count",
    "bit_length",
    "conjugate",
    "from_bytes",
    "is_integer",
    "to_bytes",
    "__class__",
    "__doc__",
    "__abs__",
    "__add__",
    "__bool__",
    "__int__",
    "__float__",
    "__str__",
    "__repr__",
    "__format__",
    "__hash__",
    "__index__",
    "__init__",
    "__new__",
    "__sizeof__",
];

struct Spec {
    fill: char,
    align: Option<char>,
    sign: Option<char>,
    z: bool,
    alt: bool,
    width: usize,
    grouping: Option<char>,
    precision: Option<usize>,
    kind: Option<char>,
}

fn parse_spec(spec: &str, of: &str) -> Result<Spec> {
    let s: Vec<char> = spec.chars().collect();
    let mut i = 0;
    let mut sp = Spec {
        fill: ' ',
        align: None,
        sign: None,
        z: false,
        alt: false,
        width: 0,
        grouping: None,
        precision: None,
        kind: None,
    };
    let is_align = |c: char| matches!(c, '<' | '>' | '=' | '^');
    let mut fill_given = false;
    if s.len() >= 2 && is_align(s[1]) {
        sp.fill = s[0];
        sp.align = Some(s[1]);
        fill_given = true;
        i = 2;
    } else if !s.is_empty() && is_align(s[0]) {
        sp.align = Some(s[0]);
        i = 1;
    }
    if i < s.len() && matches!(s[i], '+' | '-' | ' ') {
        sp.sign = Some(s[i]);
        i += 1;
    }
    if i < s.len() && s[i] == 'z' {
        sp.z = true;
        i += 1;
    }
    if i < s.len() && s[i] == '#' {
        sp.alt = true;
        i += 1;
    }
    if i < s.len() && s[i] == '0' {
        if !fill_given {
            sp.fill = '0';
        }
        if sp.align.is_none() {
            sp.align = Some('=');
        }
        i += 1;
    }
    let digits = |i: &mut usize| -> Result<Option<usize>> {
        let st = *i;
        while *i < s.len() && s[*i].is_ascii_digit() {
            *i += 1;
        }
        if *i == st {
            return Ok(None);
        }
        let t: String = s[st..*i].iter().collect();
        match t.parse::<usize>() {
            Ok(v) if v <= isize::MAX as usize => Ok(Some(v)),
            _ => value_error("Too many decimal digits in format string"),
        }
    };
    sp.width = digits(&mut i)?.unwrap_or(0);
    if i < s.len() && (s[i] == ',' || s[i] == '_') {
        sp.grouping = Some(s[i]);
        i += 1;
        if i < s.len() && (s[i] == ',' || s[i] == '_') {
            if s[i] != s[i - 1] {
                return value_error("Cannot specify both ',' and '_'.");
            }
            return value_error(format!("Cannot specify '{}' with '{}'.", s[i], s[i]));
        }
    }
    if i < s.len() && s[i] == '.' {
        i += 1;
        match digits(&mut i)? {
            Some(p) => sp.precision = Some(p),
            None => return value_error("Format specifier missing precision"),
        }
    }
    if s.len() - i > 1 {
        return value_error(format!(
            "Invalid format specifier '{spec}' for object of type '{of}'"
        ));
    }
    if i < s.len() {
        sp.kind = Some(s[i]);
    }
    if sp.width > 100_000_000 {
        return raise("NotPorted", "a field this wide");
    }
    Ok(sp)
}

fn pad(body: &str, prefix: &str, sp: &Spec, default: char) -> String {
    let len = body.chars().count() + prefix.chars().count();
    if len >= sp.width {
        return format!("{prefix}{body}");
    }
    let n = sp.width - len;
    let fill = |k: usize| sp.fill.to_string().repeat(k);
    match sp.align.unwrap_or(default) {
        '<' => format!("{prefix}{body}{}", fill(n)),
        '^' => format!("{}{prefix}{body}{}", fill(n / 2), fill(n - n / 2)),
        '=' => format!("{prefix}{}{body}", fill(n)),
        _ => format!("{}{prefix}{body}", fill(n)),
    }
}

/// Digits with a separator every `every` from the right.
fn group(digits: &str, sep: char, every: usize) -> String {
    let d: Vec<char> = digits.chars().collect();
    let mut out = String::new();
    for (k, c) in d.iter().enumerate() {
        if k > 0 && (d.len() - k) % every == 0 {
            out.push(sep);
        }
        out.push(*c);
    }
    out
}

/// Digits grouped, zero-padded (separators too) to `min` characters when
/// the spec pads with zeros after the sign.
fn grouped(digits: &str, sp: &Spec, every: usize, min: usize) -> String {
    let Some(sep) = sp.grouping else {
        if sp.fill == '0' && sp.align == Some('=') && digits.len() < min {
            return format!("{}{digits}", "0".repeat(min - digits.len()));
        }
        return digits.to_string();
    };
    let mut d = digits.to_string();
    let mut out = group(&d, sep, every);
    if sp.fill == '0' && sp.align == Some('=') {
        while out.chars().count() < min {
            d.insert(0, '0');
            out = group(&d, sep, every);
            if out.starts_with(sep) {
                break;
            }
        }
    }
    out
}

fn sign_of(neg: bool, sp: &Spec) -> &'static str {
    if neg {
        "-"
    } else {
        match sp.sign {
            Some('+') => "+",
            Some(' ') => " ",
            _ => "",
        }
    }
}

/// format(value, spec) of an int.
pub fn format_int(value: i64, spec: &str) -> Result<String> {
    let sp = parse_spec(spec, "int")?;
    let kind = sp.kind;
    match kind {
        Some('e' | 'E' | 'f' | 'F' | 'g' | 'G' | '%') => return format_float(value as f64, &sp),
        None | Some('d' | 'n' | 'b' | 'o' | 'x' | 'X' | 'c') => {}
        Some(k) => return value_error(format!("Unknown format code '{k}' for object of type 'int'")),
    }
    if sp.precision.is_some() {
        return value_error("Precision not allowed in integer format specifier");
    }
    if sp.z {
        return value_error("Negative zero coercion (z) not allowed in integer format specifier");
    }
    if let Some(g) = sp.grouping {
        let bad = match kind {
            Some('n' | 'c') => true,
            Some('b' | 'o' | 'x' | 'X') => g == ',',
            _ => false,
        };
        if bad {
            return value_error(format!("Cannot specify '{g}' with '{}'.", kind.unwrap()));
        }
    }
    if kind == Some('c') {
        if sp.sign.is_some() {
            return value_error("Sign not allowed with integer format specifier 'c'");
        }
        if sp.alt {
            return value_error("Alternate form (#) not allowed with integer format specifier 'c'");
        }
        let Some(ch) = u32::try_from(value).ok().and_then(char::from_u32) else {
            return raise("OverflowError", "%c arg not in range(0x110000)");
        };
        return Ok(pad(&ch.to_string(), "", &sp, '<'));
    }
    let neg = value < 0;
    let m = value.unsigned_abs();
    let (digits, every, base_prefix) = match kind {
        Some('b') => (format!("{m:b}"), 4, "0b"),
        Some('o') => (format!("{m:o}"), 4, "0o"),
        Some('x') => (format!("{m:x}"), 4, "0x"),
        Some('X') => (format!("{m:X}"), 4, "0X"),
        _ => (m.to_string(), 3, ""),
    };
    let prefix = format!("{}{}", sign_of(neg, &sp), if sp.alt { base_prefix } else { "" });
    let min = sp.width.saturating_sub(prefix.chars().count());
    let body = grouped(&digits, &sp, every, min);
    Ok(pad(&body, &prefix, &sp, '>'))
}

/// Python's repr-free float formatting of the f, e, g and % kinds.
fn format_float(x: f64, sp: &Spec) -> Result<String> {
    let kind = sp.kind.unwrap();
    let neg = x.is_sign_negative() && !(sp.z && x == 0.0);
    let a = x.abs();
    let p = sp.precision.unwrap_or(6);
    let (mut body, upper) = match kind {
        'f' | 'F' => (fixed(a, p, sp.alt), kind == 'F'),
        '%' => (format!("{}%", fixed(a * 100.0, p, sp.alt)), false),
        'e' | 'E' => (expo(a, p, sp.alt), kind == 'E'),
        _ => (general(a, p, sp.alt), kind == 'G'),
    };
    if upper {
        body = body.to_uppercase();
    }
    // the integer part grouped
    let split = body.find(|c: char| !c.is_ascii_digit()).unwrap_or(body.len());
    let (int_part, rest) = body.split_at(split);
    let prefix = sign_of(neg, sp).to_string();
    let min = sp.width.saturating_sub(prefix.len() + rest.chars().count());
    let int_part = grouped(int_part, sp, 3, min);
    Ok(pad(&format!("{int_part}{rest}"), &prefix, sp, '>'))
}

fn fixed(a: f64, p: usize, alt: bool) -> String {
    let s = format!("{a:.p$}");
    if alt && p == 0 {
        format!("{s}.")
    } else {
        s
    }
}

fn expo(a: f64, p: usize, alt: bool) -> String {
    let s = format!("{a:.p$e}");
    let (m, e) = s.split_once('e').unwrap();
    let e: i32 = e.parse().unwrap();
    let m = if alt && p == 0 {
        format!("{m}.")
    } else {
        m.to_string()
    };
    format!("{m}e{}{:02}", if e < 0 { '-' } else { '+' }, e.abs())
}

/// f"{a:g}" of a non-negative finite float.
pub fn g(a: f64) -> String {
    general(a, 6, false)
}

fn general(a: f64, p: usize, alt: bool) -> String {
    let p = p.max(1);
    // the exponent once rounded to p significant digits
    let e = if a == 0.0 {
        0
    } else {
        let s = format!("{a:.prec$e}", prec = p - 1);
        s.split_once('e').unwrap().1.parse::<i32>().unwrap()
    };
    let out = if -4 <= e && e < p as i32 {
        fixed(a, (p as i32 - 1 - e) as usize, false)
    } else {
        expo(a, p - 1, false)
    };
    if alt {
        if !out.contains('.') {
            return match out.split_once('e') {
                Some((m, x)) => format!("{m}.e{x}"),
                None => format!("{out}."),
            };
        }
        return out;
    }
    match out.split_once('e') {
        Some((m, x)) => {
            let m = if m.contains('.') {
                m.trim_end_matches('0').trim_end_matches('.')
            } else {
                m
            };
            format!("{m}e{x}")
        }
        None if out.contains('.') => out.trim_end_matches('0').trim_end_matches('.').to_string(),
        None => out,
    }
}

/// format(text, spec) of a str (a field with a conversion).
pub fn format_str(text: &str, spec: &str) -> Result<String> {
    let sp = parse_spec(spec, "str")?;
    match sp.kind {
        None | Some('s') => {}
        Some(k) => return value_error(format!("Unknown format code '{k}' for object of type 'str'")),
    }
    if sp.sign.is_some() {
        return value_error("Sign not allowed in string format specifier");
    }
    if sp.alt {
        return value_error("Alternate form (#) not allowed in string format specifier");
    }
    if sp.z {
        return value_error("Negative zero coercion (z) not allowed in format specifier");
    }
    if sp.align == Some('=') {
        return value_error("'=' alignment not allowed in string format specifier");
    }
    if let Some(g) = sp.grouping {
        return value_error(format!("Cannot specify '{g}' with 's'."));
    }
    let t: String = match sp.precision {
        Some(p) => text.chars().take(p).collect(),
        None => text.to_string(),
    };
    Ok(pad(&t, "", &sp, '<'))
}

// -- project.fill_label (§399) ----------------------------------------------------

/// project.LABEL_FIELD_MAX: the widest a field of a label may be padded or
/// cut to (a menu is 1920 pixels wide at most).
pub const LABEL_FIELD_MAX: i64 = 1920;

fn label_error<T>(m: impl Into<String>) -> Result<T> {
    err("LabelFormatError", m)
}

/// The root of a field's name: what comes before its first '.' or '['.
fn root_of(name: &str) -> &str {
    match name.find(['.', '[']) {
        Some(i) => &name[..i],
        None => name,
    }
}

fn reaches(name: &str, root: &str) -> String {
    format!(
        "{{{name}}} reaches into {{{root}}}: write {{{root}}} itself (a format spec such as {{{root}:02d}} is fine)"
    )
}

/// project.fill_label(fmt, **values) for int values: a label format filled
/// in through string.Formatter, whose subclass refuses a field that
/// reaches into a value, a format spec that does not suit it or one wider
/// than a label (LabelFormatError). A field of another name raises
/// KeyError, broken braces ValueError, as Python's do (the caller catches
/// those; which of the three it is does not show).
pub fn fill_label(fmt: &str, kw: &[(&str, i64)]) -> Result<String> {
    let kw: Vec<(&str, Label)> = kw.iter().map(|(k, v)| (*k, Label::Int(*v))).collect();
    fill_label_any(fmt, &kw)
}

/// A value a label format is filled in with: the chapter number or a name.
#[derive(Clone, Debug)]
pub enum Label {
    Int(i64),
    Str(String),
}

impl Label {
    fn repr(&self) -> String {
        match self {
            Label::Int(v) => v.to_string(),
            Label::Str(s) => crate::py::repr_str(s),
        }
    }
}

/// ascii(s): repr() with what is not ASCII escaped
pub fn ascii_repr(s: &str) -> String {
    let mut out = String::new();
    for c in crate::py::repr_str(s).chars() {
        let n = c as u32;
        if n < 0x80 {
            out.push(c);
        } else if n < 0x100 {
            out.push_str(&format!("\\x{n:02x}"));
        } else if n < 0x10000 {
            out.push_str(&format!("\\u{n:04x}"));
        } else {
            out.push_str(&format!("\\U{n:08x}"));
        }
    }
    out
}

/// fill_label(fmt, **values) for int and str values (silencechapters' n
/// and name).
pub fn fill_label_any(fmt: &str, kw: &[(&str, Label)]) -> Result<String> {
    // (any field that reaches into a value is refused before anything is
    // filled in, wherever it is, a nested spec too)
    walk(fmt, 0, kw)?;
    vformat(fmt, 2, kw)
}

/// string.Formatter().parse(s), lazily: `each` is called on each piece as
/// it is read, so a fault later in the text comes after it.
fn each_piece(fmt: &str, mut each: impl FnMut(Piece) -> Result<()>) -> Result<()> {
    let s: Vec<char> = fmt.chars().collect();
    let mut i = 0;
    while i < s.len() {
        let (piece, next) = next_piece(&s, i)?;
        i = next;
        each(piece)?;
    }
    Ok(())
}

fn walk(fmt: &str, depth: i32, kw: &[(&str, Label)]) -> Result<()> {
    each_piece(fmt, |piece| {
        let Some((name, spec, _)) = piece.field else {
            return Ok(());
        };
        let root = root_of(&name);
        if kw.iter().any(|(k, _)| *k == root) && root != name {
            return label_error(reaches(&name, root));
        }
        if !spec.is_empty() && depth < 2 {
            walk(&spec, depth + 1, kw)?;
        }
        Ok(())
    })
}

/// Formatter._vformat: every field's spec is filled in one level down,
/// and below level 0 is "Max string recursion exceeded".
fn vformat(fmt: &str, depth: i32, kw: &[(&str, Label)]) -> Result<String> {
    if depth < 0 {
        return value_error("Max string recursion exceeded");
    }
    let mut out = String::new();
    each_piece(fmt, |piece| {
        out.push_str(&piece.literal);
        let Some((name, spec, conv)) = piece.field else {
            return Ok(());
        };
        // get_field: one of the values as it is; anything else is not
        // found (an index of the empty args, or a name not given)
        let root = root_of(&name);
        let value = match kw.iter().find(|(k, _)| *k == root) {
            Some((_, v)) if root == name => v.clone(),
            Some(_) => return label_error(reaches(&name, root)),
            None if name.is_empty() || name.chars().all(|c| crate::unicode::decimal(c).is_some()) => {
                return err("IndexError", "tuple index out of range")
            }
            None => return err("KeyError", crate::py::repr_str(root)),
        };
        let text = match (conv, &value) {
            (None, Label::Str(s)) => Some(s.clone()),
            (None, Label::Int(_)) => None,
            (Some('s'), Label::Str(s)) => Some(s.clone()),
            (Some('r'), Label::Str(s)) => Some(crate::py::repr_str(s)),
            (Some('a'), Label::Str(s)) => Some(ascii_repr(s)),
            (Some('r' | 's' | 'a'), Label::Int(v)) => Some(v.to_string()),
            (Some(c), _) => {
                return label_error(format!(
                    "!{c} is not a conversion (Unknown conversion specifier {c}); use !r, !s or !a, or none"
                ))
            }
        };
        let spec = vformat(&spec, depth - 1, kw)?;
        out.push_str(&format_field(&value, conv.is_some(), text.as_deref(), &spec)?);
        Ok(())
    })?;
    Ok(out)
}

/// The label formatter's format_field: a spec asking for more characters
/// than a label shows, or one that does not suit the value, is refused.
fn format_field(value: &Label, converted: bool, text: Option<&str>, spec: &str) -> Result<String> {
    // re.findall(r"\d+", spec): runs of Unicode decimal digits
    let c: Vec<char> = spec.chars().collect();
    let mut i = 0;
    while i < c.len() {
        if crate::unicode::decimal(c[i]).is_none() {
            i += 1;
            continue;
        }
        let st = i;
        while i < c.len() && crate::unicode::decimal(c[i]).is_some() {
            i += 1;
        }
        let d: String = c[st..i].iter().collect();
        let big = d.trim_start_matches('0').chars().count() > 6
            || match crate::py::int_of(&d)? {
                crate::json::Json::Int(v) => v > LABEL_FIELD_MAX,
                _ => true,
            };
        if big {
            return label_error(format!(
                "the format spec {} asks for {d} characters; a label can show {LABEL_FIELD_MAX} at most",
                crate::py::repr_str(spec)
            ));
        }
    }
    let done = match (text, value) {
        (Some(t), _) => format_str(t, spec),
        (None, Label::Int(v)) => format_int(*v, spec),
        (None, Label::Str(s)) => format_str(s, spec),
    };
    match done {
        Err(e) if ["ValueError", "TypeError", "OverflowError"].contains(&e.kind.as_str()) => {
            let shown = match (text, converted) {
                (Some(t), true) => crate::py::repr_str(t),
                _ => value.repr(),
            };
            label_error(format!(
                "the format spec {} does not suit {shown} ({})",
                crate::py::repr_str(spec),
                e.message
            ))
        }
        other => other,
    }
}
