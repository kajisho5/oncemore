//! xml.etree.ElementTree.fromstring as oncemore uses it (namelist's
//! workbook parts, chapterfile's Matroska chapters): the tree (tags and
//! attribute names as "{namespace}name", each element's text and tail),
//! and for a document that is not well-formed, ParseError's message as
//! Python's expat words it ("mismatched tag: line 3, column 2"): the same
//! error at the same place.
//!
//! Written from the XML 1.0 and Namespaces in XML recommendations and
//! from what expat reports, observed through Python (DECISIONS §402):
//! where it stops (the first character a token cannot have, the start of
//! a token left open at the end, the start tag for a namespace's errors),
//! and what it calls each error. A document type declaration is not read
//! (NotPorted); oncemore refuses one in a chapter file before parsing.

use crate::errors::{raise, Result};

#[derive(Clone, Debug, Default)]
pub struct Element {
    pub tag: String,
    pub attrs: Vec<(String, String)>,
    pub text: Option<String>,
    pub tail: Option<String>,
    pub children: Vec<Element>,
}

impl Element {
    pub fn get(&self, name: &str) -> Option<&str> {
        self.attrs.iter().find(|(k, _)| k == name).map(|(_, v)| v.as_str())
    }

    /// Element.iter(): this element and every one under it, in document order
    pub fn iter(&self) -> Vec<&Element> {
        let mut out = vec![self];
        for c in &self.children {
            out.extend(c.iter());
        }
        out
    }

    /// findall("a/b/c") with tags already expanded
    pub fn findall(&self, path: &[&str]) -> Vec<&Element> {
        let mut here = vec![self];
        for step in path {
            here = here.into_iter().flat_map(|e| e.children.iter().filter(|c| c.tag == *step)).collect();
        }
        here
    }

    pub fn find(&self, path: &[&str]) -> Option<&Element> {
        self.findall(path).into_iter().next()
    }
}

const XML_NS: &str = "http://www.w3.org/XML/1998/namespace";
const XMLNS_NS: &str = "http://www.w3.org/2000/xmlns/";

/// A parse error: expat's words, and the character it is at.
struct Fail(&'static str, usize);

type R<T> = std::result::Result<T, Fail>;

fn xml_char(c: char) -> bool {
    matches!(c, '\t' | '\n' | '\r' | '\u{20}'..='\u{D7FF}' | '\u{E000}'..='\u{FFFD}' | '\u{10000}'..)
}

fn name_start(c: char) -> bool {
    c.is_ascii_alphabetic() || c == '_' || (!c.is_ascii() && c.is_alphabetic())
}

fn name_char(c: char) -> bool {
    name_start(c) || c.is_ascii_digit() || c == '-' || c == '.' || c == '\u{b7}' || (!c.is_ascii() && c.is_alphanumeric())
}

fn space(c: char) -> bool {
    matches!(c, ' ' | '\t' | '\n' | '\r')
}

struct Attr {
    name: String,
    at: usize,
    value: String,
    vstart: usize,
}

struct P {
    s: Vec<char>,
    /// (prefix, uri) bindings, innermost last
    ns: Vec<(String, String)>,
    /// how many elements are open
    depth: usize,
}

impl P {
    fn at(&self, i: usize) -> Option<char> {
        self.s.get(i).copied()
    }

    fn eof(&self, i: usize) -> bool {
        i >= self.s.len()
    }

    /// A name from i in a namespace-aware parser (one colon at most, not
    /// first, followed by a name character): its end, or the error.
    fn qname(&self, start: usize, open: usize) -> R<usize> {
        let mut i = start;
        let mut colon = false;
        if self.at(i) == Some(':') {
            return Err(Fail("not well-formed (invalid token)", i));
        }
        loop {
            match self.at(i) {
                None => return Err(Fail("unclosed token", open)),
                Some(':') => {
                    if colon {
                        return Err(Fail("not well-formed (invalid token)", i));
                    }
                    colon = true;
                    i += 1;
                    match self.at(i) {
                        None => return Err(Fail("unclosed token", open)),
                        Some(c) if name_start(c) => {}
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
                    }
                }
                Some(c) if name_char(c) => i += 1,
                Some(_) => return Ok(i),
            }
        }
    }

    /// A reference after '&' at i (in content or in an attribute's value):
    /// its end (after ';') and what it stands for: Ok(Some(char)) for a
    /// character, Ok(None) for a named entity (its name is s[i+1..end-1]).
    fn reference(&self, amp: usize, open: usize) -> R<(usize, Option<char>)> {
        let mut i = amp + 1;
        let partial = |_: usize| Fail("unclosed token", open);
        match self.at(i) {
            None => Err(partial(i)),
            Some('#') => {
                i += 1;
                let hex = self.at(i) == Some('x');
                if hex {
                    i += 1;
                }
                let start = i;
                loop {
                    match self.at(i) {
                        None => return Err(partial(i)),
                        Some(';') if i > start => break,
                        Some(c) if (hex && c.is_ascii_hexdigit()) || (!hex && c.is_ascii_digit()) => i += 1,
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
                    }
                }
                let digits: String = self.s[start..i].iter().collect();
                let v = u64::from_str_radix(&digits, if hex { 16 } else { 10 }).unwrap_or(u64::MAX);
                let c = u32::try_from(v).ok().and_then(char::from_u32).filter(|&c| xml_char(c));
                match c {
                    Some(c) => Ok((i + 1, Some(c))),
                    None => Err(Fail("reference to invalid character number", amp)),
                }
            }
            Some(c) if name_start(c) => {
                i += 1;
                loop {
                    match self.at(i) {
                        None => return Err(partial(i)),
                        Some(';') => return Ok((i + 1, None)),
                        Some(c) if name_char(c) => i += 1,
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
                    }
                }
            }
            Some(_) => Err(Fail("not well-formed (invalid token)", i)),
        }
    }

    fn entity(name: &str) -> Option<char> {
        match name {
            "amp" => Some('&'),
            "lt" => Some('<'),
            "gt" => Some('>'),
            "quot" => Some('"'),
            "apos" => Some('\''),
            _ => None,
        }
    }

    /// A comment from i ('<' of "<!--"): its end. In content and in the
    /// prolog alike.
    fn comment(&self, open: usize) -> R<usize> {
        let mut i = open + 2;
        if self.eof(i) {
            return Err(Fail("unclosed token", open));
        }
        if self.at(i) != Some('-') {
            return Err(Fail("not well-formed (invalid token)", i));
        }
        i += 1;
        if self.eof(i) {
            return Err(Fail("unclosed token", open));
        }
        if self.at(i) != Some('-') {
            return Err(Fail("not well-formed (invalid token)", i));
        }
        i += 1;
        loop {
            match self.at(i) {
                None => return Err(Fail("unclosed token", open)),
                Some('-') if self.at(i + 1) == Some('-') => {
                    match self.at(i + 2) {
                        None => return Err(Fail("unclosed token", open)),
                        Some('>') => return Ok(i + 3),
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i + 2)),
                    }
                }
                Some('-') if self.at(i + 1).is_none() => return Err(Fail("unclosed token", open)),
                Some(c) if !xml_char(c) => return Err(Fail("not well-formed (invalid token)", i)),
                Some(_) => i += 1,
            }
        }
    }

    /// A processing instruction from i ('<' of "<?"): its end, and whether
    /// its target is "xml" (a declaration).
    fn pi(&self, open: usize) -> R<(usize, bool)> {
        let mut i = open + 2;
        match self.at(i) {
            None => return Err(Fail("unclosed token", open)),
            Some(c) if name_start(c) => {}
            Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
        }
        let start = i;
        while self.at(i).is_some_and(name_char) {
            i += 1;
        }
        if self.eof(i) {
            return Err(Fail("unclosed token", open));
        }
        let target: String = self.s[start..i].iter().collect();
        let is_xml = target == "xml";
        if !is_xml && target.eq_ignore_ascii_case("xml") {
            return Err(Fail("not well-formed (invalid token)", i));
        }
        match self.at(i) {
            Some('?') => match self.at(i + 1) {
                None => return Err(Fail("unclosed token", open)),
                Some('>') => return Ok((i + 2, is_xml)),
                Some(_) => return Err(Fail("not well-formed (invalid token)", i + 1)),
            },
            Some(c) if space(c) => {}
            Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
            None => return Err(Fail("unclosed token", open)),
        }
        loop {
            match self.at(i) {
                None => return Err(Fail("unclosed token", open)),
                Some('?') if self.at(i + 1) == Some('>') => return Ok((i + 2, is_xml)),
                Some('?') if self.at(i + 1).is_none() => return Err(Fail("unclosed token", open)),
                Some(c) if !xml_char(c) => return Err(Fail("not well-formed (invalid token)", i)),
                Some(_) => i += 1,
            }
        }
    }

    /// The XML declaration's pseudo-attributes (s[from..to] between
    /// "<?xml" and "?>").
    fn xml_decl(&self, from: usize, to: usize) -> R<Option<String>> {
        let bad = |i| Err(Fail("XML declaration not well-formed", i));
        let mut i = from;
        let mut seen = 0; // 1 version, 2 encoding, 3 standalone
        let mut encoding = None;
        loop {
            // one pseudo-attribute: (name, value) or the end
            if i >= to {
                break;
            }
            if !space(self.s[i]) {
                return bad(i);
            }
            while i < to && space(self.s[i]) {
                i += 1;
            }
            if i >= to {
                break;
            }
            let ns = i;
            let ne;
            loop {
                if i >= to || !self.s[i].is_ascii() {
                    return bad(i);
                }
                let c = self.s[i];
                if c == '=' {
                    ne = i;
                    break;
                }
                if space(c) {
                    ne = i;
                    while i < to && space(self.s[i]) {
                        i += 1;
                    }
                    if i >= to || self.s[i] != '=' {
                        return bad(i);
                    }
                    break;
                }
                i += 1;
            }
            if i == ns {
                return bad(i);
            }
            i += 1;
            while i < to && space(self.s[i]) {
                i += 1;
            }
            if i >= to || (self.s[i] != '"' && self.s[i] != '\'') {
                return bad(i);
            }
            let q = self.s[i];
            i += 1;
            let vs = i;
            loop {
                if i >= to {
                    return bad(i);
                }
                let c = self.s[i];
                if c == q {
                    break;
                }
                if !(c.is_ascii_alphanumeric() || c == '.' || c == '-' || c == '_') {
                    return bad(i);
                }
                i += 1;
            }
            let name: String = self.s[ns..ne].iter().collect();
            let value: String = self.s[vs..i].iter().collect();
            i += 1;
            if seen == 0 {
                if name != "version" {
                    return bad(ns);
                }
                let ok = value.len() > 2 && value.starts_with("1.") && value[2..].bytes().all(|b| b.is_ascii_digit());
                if !ok {
                    return bad(vs);
                }
                seen = 1;
                continue;
            }
            if seen == 1 && name == "encoding" {
                if !value.starts_with(|c: char| c.is_ascii_alphabetic()) {
                    return bad(vs);
                }
                encoding = Some(value);
                seen = 2;
                continue;
            }
            if seen == 3 || name != "standalone" {
                return bad(ns);
            }
            if value != "yes" && value != "no" {
                return bad(vs);
            }
            seen = 3;
        }
        if seen == 0 {
            return bad(i);
        }
        Ok(encoding)
    }

    /// Outside the root (before it, or after it when `after`): the next
    /// thing from i. Ok(None) at the end; Ok(Some(i)) where the root starts.
    fn outside(&self, mut i: usize, after: bool, first: usize) -> R<Option<usize>> {
        let other = |i: usize| -> Fail {
            if after {
                Fail("junk after document element", i)
            } else {
                Fail("syntax error", i)
            }
        };
        loop {
            let Some(c) = self.at(i) else {
                return Ok(None);
            };
            if space(c) {
                i += 1;
                continue;
            }
            if c == '<' {
                match self.at(i + 1) {
                    None => return Err(Fail("unclosed token", i)),
                    Some('?') => {
                        let (end, decl) = self.pi(i)?;
                        if decl && after {
                            return Err(other(i));
                        }
                        if decl {
                            if i != first {
                                return Err(Fail("XML or text declaration not at start of entity", i));
                            }
                            self.xml_decl(i + 5, end - 2)?;
                        }
                        i = end;
                    }
                    Some('!') => match self.at(i + 2) {
                        None => return Err(Fail("unclosed token", i)),
                        Some('-') => i = self.comment(i)?,
                        Some('[') => return Err(other(i)),
                        Some(c) if c.is_ascii_alphabetic() || c == '_' => {
                            let mut e = i + 2;
                            loop {
                                match self.at(e) {
                                    None => return Err(Fail("unclosed token", i)),
                                    Some(c) if c.is_ascii_alphabetic() || c == '_' => e += 1,
                                    Some(c) if space(c) => break,
                                    Some(_) => return Err(Fail("not well-formed (invalid token)", e)),
                                }
                            }
                            let word: String = self.s[i + 2..e].iter().collect();
                            if word == "DOCTYPE" && !after {
                                return Err(Fail("NotPorted", i));
                            }
                            return Err(other(i));
                        }
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i + 2)),
                    },
                    Some(c) if name_start(c) && c != ':' => {
                        return if after { Err(other(i)) } else { Ok(Some(i)) };
                    }
                    Some(_) => return Err(Fail("not well-formed (invalid token)", i + 1)),
                }
                continue;
            }
            if c == '#' {
                match self.at(i + 1) {
                    None => return Err(Fail("unclosed token", i)),
                    Some(x) if name_start(x) => {
                        let mut e = i + 1;
                        while self.at(e).is_some_and(name_char) {
                            e += 1;
                        }
                        return match self.at(e) {
                            None => Err(other(i)),
                            Some(x) if space(x) || matches!(x, ')' | '|' | '>' | '%' | ',' | ']') => Err(other(i)),
                            Some(_) => Err(Fail("not well-formed (invalid token)", e)),
                        };
                    }
                    Some(_) => return Err(Fail("not well-formed (invalid token)", i + 1)),
                }
            }
            if name_char(c) || c == ':' || c == '"' || c == '\'' {
                // a name, a name token or a literal: the prolog has no use
                // for one; the character that ends it decides
                let start = i;
                if c == '"' || c == '\'' {
                    i += 1;
                    while self.at(i).is_some_and(|x| x != c) {
                        i += 1;
                    }
                    if self.eof(i) {
                        return Err(Fail("unclosed token", start));
                    }
                    i += 1;
                    match self.at(i) {
                        None => return Err(other(start)),
                        Some(x) if space(x) || matches!(x, '>' | '%' | '[') => return Err(other(start)),
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
                    }
                }
                let is_name = name_start(c) || c == ':';
                if is_name {
                    while self.at(i).is_some_and(|c| name_char(c) || c == ':') {
                        i += 1;
                    }
                } else {
                    // (a name token takes ":" too, as expat reads one: "0:00"
                    // is a syntax error at its start; §417)
                    while self.at(i).is_some_and(|c| name_char(c) || c == ':') {
                        i += 1;
                    }
                }
                return match self.at(i) {
                    None => Err(other(start)),
                    Some(x)
                        if space(x) || matches!(x, ')' | ',' | '|' | '>' | '%' | '+' | '?' | '*' | '[' | ']') =>
                    {
                        Err(other(start))
                    }
                    Some(_) => Err(Fail("not well-formed (invalid token)", i)),
                };
            }
            if matches!(c, '(' | ')' | '[' | ']' | '|' | ',' | '>' | '%') {
                return Err(other(i));
            }
            return Err(Fail("not well-formed (invalid token)", i));
        }
    }

    fn lookup(&self, prefix: &str) -> Option<&str> {
        if prefix == "xml" {
            return Some(XML_NS);
        }
        self.ns.iter().rev().find(|(p, _)| p == prefix).map(|(_, u)| u.as_str())
    }

    /// A start tag from i ('<'): the element (attributes expanded), whether
    /// it is empty, its raw name, its end, and how many bindings it added.
    fn start_tag(&mut self, open: usize) -> R<(Element, bool, String, usize, usize)> {
        let name_end = self.qname(open + 1, open)?;
        let raw: String = self.s[open + 1..name_end].iter().collect();
        let mut i = name_end;
        let mut attrs: Vec<Attr> = vec![];
        let empty;
        loop {
            match self.at(i) {
                None => return Err(Fail("unclosed token", open)),
                Some('>') => {
                    empty = false;
                    i += 1;
                    break;
                }
                Some('/') => match self.at(i + 1) {
                    None => return Err(Fail("unclosed token", open)),
                    Some('>') => {
                        empty = true;
                        i += 2;
                        break;
                    }
                    Some(_) => return Err(Fail("not well-formed (invalid token)", i + 1)),
                },
                Some(c) if space(c) => {
                    while self.at(i).is_some_and(space) {
                        i += 1;
                    }
                    match self.at(i) {
                        None => return Err(Fail("unclosed token", open)),
                        Some('>') | Some('/') => continue,
                        Some(c) if name_start(c) => {}
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
                    }
                    let at = i;
                    i = self.qname(i, open)?;
                    let name: String = self.s[at..i].iter().collect();
                    while self.at(i).is_some_and(space) {
                        i += 1;
                    }
                    match self.at(i) {
                        None => return Err(Fail("unclosed token", open)),
                        Some('=') => i += 1,
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
                    }
                    while self.at(i).is_some_and(space) {
                        i += 1;
                    }
                    let q = match self.at(i) {
                        None => return Err(Fail("unclosed token", open)),
                        Some(q @ ('"' | '\'')) => q,
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
                    };
                    i += 1;
                    let vstart = i;
                    loop {
                        match self.at(i) {
                            None => return Err(Fail("unclosed token", open)),
                            Some(c) if c == q => break,
                            Some('<') => return Err(Fail("not well-formed (invalid token)", i)),
                            Some('&') => i = self.reference_syntax(i, open)?,
                            Some(c) if !xml_char(c) => return Err(Fail("not well-formed (invalid token)", i)),
                            Some(_) => i += 1,
                        }
                    }
                    let vend = i;
                    i += 1;
                    match self.at(i) {
                        None => return Err(Fail("unclosed token", open)),
                        Some(c) if space(c) || c == '/' || c == '>' => {}
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
                    }
                    attrs.push(Attr { name, at, value: self.s[vstart..vend].iter().collect(), vstart });
                }
                Some(_) => return Err(Fail("not well-formed (invalid token)", i)),
            }
        }
        // the attributes in order: a repeated name, then the value
        let mut values = vec![];
        for (k, a) in attrs.iter().enumerate() {
            if attrs[..k].iter().any(|b| b.name == a.name) {
                return Err(Fail("duplicate attribute", a.at));
            }
            values.push(self.attr_value(&a.value, a.vstart, open)?);
        }
        // namespace declarations, then the names
        let mut added = 0;
        for (a, v) in attrs.iter().zip(&values) {
            let prefix = if a.name == "xmlns" {
                ""
            } else if let Some(p) = a.name.strip_prefix("xmlns:") {
                p
            } else {
                continue;
            };
            if prefix == "xmlns" {
                return Err(Fail("reserved prefix (xmlns) must not be declared or undeclared", open));
            }
            if prefix == "xml" {
                if v != XML_NS {
                    return Err(Fail(
                        "reserved prefix (xml) must not be undeclared or bound to another namespace name",
                        open,
                    ));
                }
                continue;
            }
            if v == XML_NS || v == XMLNS_NS {
                return Err(Fail("prefix must not be bound to one of the reserved namespace names", open));
            }
            if !prefix.is_empty() && v.is_empty() {
                return Err(Fail("must not undeclare prefix", open));
            }
            self.ns.push((prefix.to_string(), v.clone()));
            added += 1;
        }
        let mut el = Element::default();
        for (a, v) in attrs.iter().zip(values) {
            if a.name == "xmlns" || a.name.starts_with("xmlns:") {
                continue;
            }
            let key = match a.name.split_once(':') {
                Some((p, local)) => match self.lookup(p) {
                    Some(u) => format!("{{{u}}}{local}"),
                    None => return Err(Fail("unbound prefix", open)),
                },
                None => a.name.clone(),
            };
            if el.attrs.iter().any(|(k, _)| *k == key) {
                return Err(Fail("duplicate attribute", open));
            }
            el.attrs.push((key, v));
        }
        el.tag = match raw.split_once(':') {
            Some((p, local)) => match self.lookup(p) {
                Some(u) => format!("{{{u}}}{local}"),
                None => return Err(Fail("unbound prefix", open)),
            },
            None => match self.lookup("") {
                Some(u) if !u.is_empty() => format!("{{{u}}}{raw}"),
                _ => raw.clone(),
            },
        };
        Ok((el, empty, raw, i, added))
    }

    /// A reference's syntax in an attribute's value: its end. (Its meaning
    /// is read when the tag is whole.)
    fn reference_syntax(&self, amp: usize, open: usize) -> R<usize> {
        match self.reference(amp, open) {
            Ok((end, _)) => Ok(end),
            Err(Fail("reference to invalid character number", _)) => {
                let mut e = amp;
                while self.at(e) != Some(';') {
                    e += 1;
                }
                Ok(e + 1)
            }
            Err(f) => Err(f),
        }
    }

    /// An attribute's value as the tree has it: references replaced, and
    /// each tab, line end and carriage return a space.
    fn attr_value(&self, raw: &str, start: usize, open: usize) -> R<String> {
        let mut out = String::new();
        let chars: Vec<char> = raw.chars().collect();
        let mut k = 0;
        while k < chars.len() {
            let c = chars[k];
            if c == '&' {
                let (end, ch) = self.reference(start + k, open)?;
                match ch {
                    Some(ch) => out.push(ch),
                    None => {
                        let name: String = self.s[start + k + 1..end - 1].iter().collect();
                        match Self::entity(&name) {
                            Some(e) => out.push(e),
                            None => return Err(Fail("undefined entity", open)),
                        }
                    }
                }
                k = end - start;
                continue;
            }
            if c == '\r' && chars.get(k + 1) == Some(&'\n') {
                k += 1;
                continue;
            }
            out.push(if matches!(c, '\t' | '\n' | '\r') { ' ' } else { c });
            k += 1;
        }
        Ok(out)
    }

    /// The root element from i: the element and where it ends.
    fn element(&mut self, open: usize) -> R<(Element, usize)> {
        let (mut el, empty, raw, mut i, added) = self.start_tag(open)?;
        if empty {
            self.ns.truncate(self.ns.len() - added);
            return Ok((el, i));
        }
        // (each level is a call of its own: a file of a thousand would end the whole app; §517)
        self.depth += 1;
        if self.depth > crate::json::DEEPEST {
            return Err(Fail("nested too deeply", open));
        }
        let mut data = String::new();
        let flush = |el: &mut Element, data: &mut String| {
            if !data.is_empty() {
                let d = std::mem::take(data);
                match el.children.last_mut() {
                    Some(c) => c.tail = Some(d),
                    None => el.text = Some(d),
                }
            }
        };
        loop {
            let Some(c) = self.at(i) else {
                // (a carriage return at the end waits for its line feed)
                let n = self.s.len();
                return Err(Fail("no element found", if self.s.last() == Some(&'\r') { n - 1 } else { n }));
            };
            match c {
                '<' => match self.at(i + 1) {
                    None => return Err(Fail("unclosed token", i)),
                    Some('/') => {
                        let ns = i + 2;
                        match self.at(ns) {
                            None => return Err(Fail("unclosed token", i)),
                            Some(c) if name_start(c) => {}
                            Some(_) => return Err(Fail("not well-formed (invalid token)", ns)),
                        }
                        let mut e = ns;
                        while self.at(e).is_some_and(|c| name_char(c) || c == ':') {
                            e += 1;
                        }
                        let name: String = self.s[ns..e].iter().collect();
                        while self.at(e).is_some_and(space) {
                            e += 1;
                        }
                        match self.at(e) {
                            None => return Err(Fail("unclosed token", i)),
                            Some('>') => {}
                            Some(_) => return Err(Fail("not well-formed (invalid token)", e)),
                        }
                        if name != raw {
                            return Err(Fail("mismatched tag", ns));
                        }
                        flush(&mut el, &mut data);
                        self.ns.truncate(self.ns.len() - added);
                        self.depth -= 1;
                        return Ok((el, e + 1));
                    }
                    Some('!') => match self.at(i + 2) {
                        None => return Err(Fail("unclosed token", i)),
                        Some('-') => i = self.comment(i)?,
                        Some('[') => {
                            let word = ['C', 'D', 'A', 'T', 'A', '['];
                            let mut j = i + 3;
                            for w in word {
                                match self.at(j) {
                                    None => return Err(Fail("unclosed token", i)),
                                    Some(x) if x == w => j += 1,
                                    Some(_) => return Err(Fail("not well-formed (invalid token)", j)),
                                }
                            }
                            loop {
                                match self.at(j) {
                                    None => {
                                        // (at a "]", "]]" or carriage return left at the end)
                                        let t = &self.s[i + 9..];
                                        let n = self.s.len();
                                        let at = if t.ends_with(&[']', ']']) {
                                            n - 2
                                        } else if t.ends_with(&[']']) || t.ends_with(&['\r']) {
                                            n - 1
                                        } else {
                                            n
                                        };
                                        return Err(Fail("unclosed CDATA section", at));
                                    }
                                    Some(']') if self.at(j + 1) == Some(']') && self.at(j + 2) == Some('>') => {
                                        j += 3;
                                        break;
                                    }
                                    Some(c) if !xml_char(c) => {
                                        return Err(Fail("not well-formed (invalid token)", j))
                                    }
                                    Some('\r') => {
                                        data.push('\n');
                                        j += if self.at(j + 1) == Some('\n') { 2 } else { 1 };
                                    }
                                    Some(c) => {
                                        data.push(c);
                                        j += 1;
                                    }
                                }
                            }
                            i = j;
                        }
                        Some(_) => return Err(Fail("not well-formed (invalid token)", i + 2)),
                    },
                    Some('?') => {
                        let (end, decl) = self.pi(i)?;
                        if decl {
                            return Err(Fail("XML or text declaration not at start of entity", i));
                        }
                        i = end;
                    }
                    Some(c) if name_start(c) => {
                        flush(&mut el, &mut data);
                        let (child, end) = self.element(i)?;
                        el.children.push(child);
                        i = end;
                    }
                    Some(_) => return Err(Fail("not well-formed (invalid token)", i + 1)),
                },
                '&' => {
                    let (end, ch) = self.reference(i, i)?;
                    match ch {
                        Some(ch) => data.push(ch),
                        None => {
                            let name: String = self.s[i + 1..end - 1].iter().collect();
                            match Self::entity(&name) {
                                Some(e) => data.push(e),
                                None => return Err(Fail("undefined entity", i)),
                            }
                        }
                    }
                    i = end;
                }
                ']' if self.at(i + 1) == Some(']') && self.at(i + 2) == Some('>') => {
                    return Err(Fail("not well-formed (invalid token)", i + 2));
                }
                '\r' => {
                    data.push('\n');
                    i += if self.at(i + 1) == Some('\n') { 2 } else { 1 };
                }
                c if !xml_char(c) => return Err(Fail("not well-formed (invalid token)", i)),
                c => {
                    data.push(c);
                    i += 1;
                }
            }
        }
    }

    /// expat's line (from 1) and column (from 0) of character i
    fn position(&self, i: usize) -> (usize, usize) {
        let (mut line, mut col) = (1, 0);
        let mut k = 0;
        while k < i.min(self.s.len()) {
            match self.s[k] {
                '\r' => {
                    line += 1;
                    col = 0;
                    if self.s.get(k + 1) == Some(&'\n') && k + 1 < i {
                        k += 1;
                    }
                }
                '\n' => {
                    line += 1;
                    col = 0;
                }
                _ => col += 1,
            }
            k += 1;
        }
        (line, col)
    }
}

fn parse_chars(s: Vec<char>, first: usize) -> Result<std::result::Result<Element, String>> {
    let mut p = P { s, ns: vec![], depth: 0 };
    let r = (|| -> R<Element> {
        let Some(start) = p.outside(first, false, first)? else {
            return Err(Fail("no element found", p.s.len()));
        };
        let (el, end) = p.element(start)?;
        p.outside(end, true, first)?;
        Ok(el)
    })();
    match r {
        Ok(el) => Ok(Ok(el)),
        Err(Fail("NotPorted", _)) => raise("NotPorted", "a document type declaration"),
        Err(Fail(msg, at)) => {
            let (line, col) = p.position(at);
            Ok(Err(format!("{msg}: line {line}, column {col}")))
        }
    }
}

/// ElementTree.fromstring(text) of a str: the root, or ParseError's message.
pub fn from_str(text: &str) -> Result<std::result::Result<Element, String>> {
    let s: Vec<char> = text.chars().collect();
    let first = usize::from(s.first() == Some(&'\u{feff}'));
    parse_chars(s, first)
}

/// ElementTree.fromstring(data) of bytes: UTF-8 (a byte order mark of
/// UTF-8 or UTF-16 read as expat reads it); the root, or ParseError's
/// message. Another encoding named in the declaration is NotPorted.
pub fn from_bytes(data: &[u8]) -> Result<std::result::Result<Element, String>> {
    let text = if data.starts_with(b"\xff\xfe") || data.starts_with(b"\xfe\xff") {
        match crate::codecs::utf16_any(data) {
            Some(t) => t,
            None => return raise("NotPorted", "broken UTF-16 XML"),
        }
    } else {
        // (a UTF-8 byte order mark stays: expat counts it in the column)
        let body = data;
        match std::str::from_utf8(body) {
            Ok(t) => t.to_string(),
            Err(e) => {
                // (expat stops at the first byte that is not UTF-8)
                let good = std::str::from_utf8(&body[..e.valid_up_to()]).unwrap();
                let r = from_str(good)?;
                return match r {
                    Err(m) if !m.starts_with("no element found") && !m.starts_with("unclosed") => Ok(Err(m)),
                    _ => {
                        let s: Vec<char> = good.chars().collect();
                        let p = P { s, ns: vec![], depth: 0 };
                        let (line, col) = p.position(p.s.len());
                        Ok(Err(format!("not well-formed (invalid token): line {line}, column {col}")))
                    }
                };
            }
        }
    };
    let s: Vec<char> = text.chars().collect();
    let first = usize::from(s.first() == Some(&'\u{feff}'));
    // the declaration's encoding: UTF-8 (or none) is all oncemore reads
    let r = parse_chars(s.clone(), first)?;
    if r.is_ok() {
        let head: String = s.iter().skip(first).take(200).collect();
        if let Some(rest) = head.strip_prefix("<?xml") {
            if let Some(k) = rest.find("encoding") {
                let v = rest[k + 8..].trim_start().trim_start_matches('=').trim_start();
                let v = v.trim_start_matches(['"', '\'']);
                let enc: String = v.chars().take_while(|c| !matches!(c, '"' | '\'')).collect();
                if !matches!(enc.to_ascii_lowercase().as_str(), "utf-8" | "utf8" | "utf-16" | "us-ascii") {
                    return raise("NotPorted", format!("XML in {enc}"));
                }
            }
        }
    }
    Ok(r)
}
