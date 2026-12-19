//! The few regular expressions oncemore uses, matched as Python's `re`
//! matches them (str patterns, no flags): literals, `.`, classes with
//! ranges, `\d` `\w` `\s` (Unicode, as re's), groups `( )` and `(?: )`,
//! `|`, the greedy `? * + {m} {m,} {m,n}`, `^` (the start), `$` (the end,
//! or before a last "\n"), `\Z` (the end) and `\b` (a word's edge, as
//! re's Unicode one; step 8b, DECISIONS §420). A backtracking matcher, as
//! re's is: every way is tried in the same order, so which strings match
//! is the same. Step 10a (DECISIONS §435) added what subtitles.py's
//! patterns use: capturing groups (each the span of its last match, as
//! re's), the lazy `?? *? +? {m,n}?`, a one-character negative lookbehind
//! `(?<!x)`, re.IGNORECASE (`Regex::icase`), and search, findall, sub
//! and split over the groups. A pattern outside this set is refused with
//! ValueError.

use std::cell::RefCell;

use crate::errors::{value_error, Result};
use crate::unicode;

#[derive(Clone, Debug)]
enum Item {
    One(char),
    Range(char, char),
    Digit,
    Word,
    Space,
    NotDigit,
    NotWord,
    NotSpace,
}

#[derive(Clone, Debug)]
enum Node {
    Char(char),
    Any,
    Class(Vec<Item>, bool),
    Start,
    Dollar,
    EndZ,
    /// \b: between a word character and another or the ends
    WordB,
    Seq(Vec<Node>),
    Alt(Vec<Node>),
    /// (node, min, max, lazy)
    Repeat(Box<Node>, usize, Option<usize>, bool),
    /// a capturing group: its number (1 on) and what it holds
    Group(usize, Box<Node>),
    /// (?<!x): the character before is not x
    NotBehind(Box<Node>),
}

/// The span of each group (0: the whole match), None where it took no part.
pub type Caps = Vec<Option<(usize, usize)>>;

#[derive(Clone, Debug)]
pub struct Regex {
    node: Node,
    groups: usize,
    icase: bool,
}

struct P<'a> {
    p: &'a [char],
    i: usize,
    groups: usize,
}

impl P<'_> {
    fn peek(&self) -> Option<char> {
        self.p.get(self.i).copied()
    }

    fn alt(&mut self) -> Result<Node> {
        let mut alts = vec![self.seq()?];
        while self.peek() == Some('|') {
            self.i += 1;
            alts.push(self.seq()?);
        }
        Ok(if alts.len() == 1 {
            alts.pop().unwrap()
        } else {
            Node::Alt(alts)
        })
    }

    fn seq(&mut self) -> Result<Node> {
        let mut items = Vec::new();
        while let Some(c) = self.peek() {
            if c == '|' || c == ')' {
                break;
            }
            let atom = self.atom()?;
            let atom = self.quantified(atom)?;
            items.push(atom);
        }
        Ok(Node::Seq(items))
    }

    fn number(&mut self) -> Option<usize> {
        let start = self.i;
        while self.peek().is_some_and(|c| c.is_ascii_digit()) {
            self.i += 1;
        }
        if self.i == start {
            None
        } else {
            self.p[start..self.i].iter().collect::<String>().parse().ok()
        }
    }

    fn quantified(&mut self, atom: Node) -> Result<Node> {
        let (min, max) = match self.peek() {
            Some('?') => (0, Some(1)),
            Some('*') => (0, None),
            Some('+') => (1, None),
            Some('{') => {
                let save = self.i;
                self.i += 1;
                let Some(m) = self.number() else {
                    self.i = save;
                    return Ok(atom);
                };
                let max = if self.peek() == Some(',') {
                    self.i += 1;
                    self.number()
                } else {
                    Some(m)
                };
                if self.peek() != Some('}') {
                    return value_error("unsupported pattern: a bad repeat");
                }
                (m, max)
            }
            _ => return Ok(atom),
        };
        self.i += 1;
        let lazy = self.peek() == Some('?');
        if lazy {
            self.i += 1;
        }
        if self.peek() == Some('+') {
            return value_error("unsupported pattern: a possessive repeat");
        }
        Ok(Node::Repeat(Box::new(atom), min, max, lazy))
    }

    fn escape(&mut self) -> Result<Item> {
        let Some(c) = self.peek() else {
            return value_error("unsupported pattern: a lone \\");
        };
        self.i += 1;
        Ok(match c {
            'd' => Item::Digit,
            'w' => Item::Word,
            's' => Item::Space,
            'D' => Item::NotDigit,
            'W' => Item::NotWord,
            'S' => Item::NotSpace,
            'n' => Item::One('\n'),
            't' => Item::One('\t'),
            'r' => Item::One('\r'),
            'f' => Item::One('\u{c}'),
            'v' => Item::One('\u{b}'),
            c if c.is_ascii_alphanumeric() => return value_error(format!("unsupported pattern: \\{c}")),
            c => Item::One(c),
        })
    }

    fn atom(&mut self) -> Result<Node> {
        let c = self.peek().unwrap();
        self.i += 1;
        Ok(match c {
            '(' => {
                let mut group = None;
                let mut behind = false;
                if self.peek() == Some('?') {
                    if self.p.get(self.i + 1) == Some(&':') {
                        self.i += 2;
                    } else if self.p.get(self.i + 1) == Some(&'<') && self.p.get(self.i + 2) == Some(&'!') {
                        self.i += 3;
                        behind = true;
                    } else {
                        return value_error("unsupported pattern: (? other than (?: and (?<!");
                    }
                } else {
                    self.groups += 1;
                    group = Some(self.groups);
                }
                let inner = self.alt()?;
                if self.peek() != Some(')') {
                    return value_error("missing ), unterminated subpattern");
                }
                self.i += 1;
                if behind {
                    let one = match &inner {
                        Node::Seq(v) if v.len() == 1 && is_single(&v[0]) => v[0].clone(),
                        n if is_single(n) => n.clone(),
                        _ => return value_error("unsupported pattern: a lookbehind of more than one character"),
                    };
                    return Ok(Node::NotBehind(Box::new(one)));
                }
                match group {
                    Some(g) => Node::Group(g, Box::new(inner)),
                    None => inner,
                }
            }
            '[' => {
                let mut items = Vec::new();
                let neg = self.peek() == Some('^');
                if neg {
                    self.i += 1;
                }
                let mut first = true;
                loop {
                    let Some(c) = self.peek() else {
                        return value_error("unterminated character set");
                    };
                    if c == ']' && !first {
                        self.i += 1;
                        break;
                    }
                    first = false;
                    self.i += 1;
                    let item = if c == '\\' { self.escape()? } else { Item::One(c) };
                    if let Item::One(lo) = item {
                        if self.peek() == Some('-') && self.p.get(self.i + 1).is_some_and(|c| *c != ']') {
                            self.i += 1;
                            let hc = self.peek().unwrap();
                            self.i += 1;
                            let hi = if hc == '\\' {
                                match self.escape()? {
                                    Item::One(h) => h,
                                    _ => return value_error("bad character range"),
                                }
                            } else {
                                hc
                            };
                            items.push(Item::Range(lo, hi));
                            continue;
                        }
                    }
                    items.push(item);
                }
                Node::Class(items, neg)
            }
            '.' => Node::Any,
            '^' => Node::Start,
            '$' => Node::Dollar,
            '\\' => {
                if self.peek() == Some('Z') {
                    self.i += 1;
                    Node::EndZ
                } else if self.peek() == Some('b') {
                    self.i += 1;
                    Node::WordB
                } else {
                    match self.escape()? {
                        Item::One(c) => Node::Char(c),
                        item => Node::Class(vec![item], false),
                    }
                }
            }
            '*' | '+' | '?' => return value_error("nothing to repeat"),
            c => Node::Char(c),
        })
    }
}

fn in_class(items: &[Item], neg: bool, c: char) -> bool {
    let hit = items.iter().any(|it| match it {
        Item::One(x) => *x == c,
        Item::Range(a, b) => *a <= c && c <= *b,
        Item::Digit => unicode::decimal(c).is_some(),
        Item::Word => unicode::word(c),
        Item::Space => unicode::space(c),
        Item::NotDigit => unicode::decimal(c).is_none(),
        Item::NotWord => !unicode::word(c),
        Item::NotSpace => !unicode::space(c),
    });
    hit != neg
}

/// One character as re.IGNORECASE folds it (the simple lower and upper case).
fn folds(c: char) -> [char; 2] {
    let one = |mut it: std::iter::Peekable<std::vec::IntoIter<char>>| -> char {
        let first = it.next().unwrap_or(c);
        if it.peek().is_some() {
            c
        } else {
            first
        }
    };
    [one(c.to_lowercase().collect::<Vec<_>>().into_iter().peekable()), one(c.to_uppercase().collect::<Vec<_>>().into_iter().peekable())]
}

/// The node matches exactly one character: which ones.
fn single(node: &Node, c: char, icase: bool) -> Option<bool> {
    let hit = |c: char| match node {
        Node::Char(x) => Some(*x == c),
        Node::Any => Some(c != '\n'),
        Node::Class(items, neg) => Some(in_class(items, *neg, c)),
        _ => None,
    };
    let r = hit(c)?;
    if r || !icase {
        return Some(r);
    }
    if let Node::Class(items, true) = node {
        // (a negated class: none of the case forms is in it)
        let [lo, up] = folds(c);
        return Some(in_class(items, true, c) && in_class(items, true, lo) && in_class(items, true, up));
    }
    let [lo, up] = folds(c);
    let same = |x: char| hit(x) == Some(true);
    Some(same(lo) || same(up) || matches!(node, Node::Char(x) if folds(*x).contains(&c) || folds(*x).contains(&lo)))
}

fn is_single(node: &Node) -> bool {
    matches!(node, Node::Char(_) | Node::Any | Node::Class(..))
}

struct Ctx {
    icase: bool,
    caps: RefCell<Caps>,
}

fn m(node: &Node, s: &[char], i: usize, x: &Ctx, k: &mut dyn FnMut(usize) -> bool) -> bool {
    match node {
        Node::Char(_) | Node::Any | Node::Class(..) => {
            i < s.len() && single(node, s[i], x.icase) == Some(true) && k(i + 1)
        }
        Node::Start => i == 0 && k(i),
        Node::Dollar => (i == s.len() || (i + 1 == s.len() && s[i] == '\n')) && k(i),
        Node::EndZ => i == s.len() && k(i),
        Node::WordB => {
            let before = i > 0 && unicode::word(s[i - 1]);
            let after = i < s.len() && unicode::word(s[i]);
            before != after && k(i)
        }
        Node::NotBehind(inner) => !(i > 0 && single(inner, s[i - 1], x.icase) == Some(true)) && k(i),
        Node::Seq(items) => seq(items, s, i, x, k),
        Node::Alt(alts) => alts.iter().any(|a| m(a, s, i, x, k)),
        Node::Group(g, inner) => {
            let g = *g;
            m(inner, s, i, x, &mut |j| {
                let prev = x.caps.borrow()[g];
                x.caps.borrow_mut()[g] = Some((i, j));
                if k(j) {
                    true
                } else {
                    x.caps.borrow_mut()[g] = prev;
                    false
                }
            })
        }
        Node::Repeat(inner, min, max, lazy) => {
            if is_single(inner) {
                // (a run of single characters, longest first, without recursion)
                let limit = max.unwrap_or(usize::MAX);
                let mut n = 0;
                while n < limit && i + n < s.len() && single(inner, s[i + n], x.icase) == Some(true) {
                    n += 1;
                }
                if n < *min {
                    return false;
                }
                if *lazy {
                    (*min..=n).any(|c| k(i + c))
                } else {
                    (*min..=n).rev().any(|c| k(i + c))
                }
            } else {
                rep(inner, *min, *max, *lazy, 0, s, i, x, k)
            }
        }
    }
}

fn seq(items: &[Node], s: &[char], i: usize, x: &Ctx, k: &mut dyn FnMut(usize) -> bool) -> bool {
    match items.split_first() {
        None => k(i),
        Some((first, rest)) => m(first, s, i, x, &mut |j| seq(rest, s, j, x, k)),
    }
}

#[allow(clippy::too_many_arguments)]
fn rep(
    node: &Node,
    min: usize,
    max: Option<usize>,
    lazy: bool,
    count: usize,
    s: &[char],
    i: usize,
    x: &Ctx,
    k: &mut dyn FnMut(usize) -> bool,
) -> bool {
    if lazy && count >= min && k(i) {
        return true;
    }
    if max.is_none_or(|mx| count < mx)
        && m(node, s, i, x, &mut |j| {
            (j != i || count < min) && rep(node, min, max, lazy, count + 1, s, j, x, k)
        })
    {
        return true;
    }
    !lazy && count >= min && k(i)
}

impl Regex {
    pub fn new(pattern: &str) -> Result<Regex> {
        let chars: Vec<char> = pattern.chars().collect();
        let mut p = P { p: &chars, i: 0, groups: 0 };
        let node = p.alt()?;
        if p.i != chars.len() {
            return value_error("unbalanced parenthesis");
        }
        Ok(Regex { node, groups: p.groups, icase: false })
    }

    /// The pattern compiled with re.IGNORECASE.
    pub fn icase(pattern: &str) -> Result<Regex> {
        Ok(Regex { icase: true, ..Regex::new(pattern)? })
    }

    fn ctx(&self) -> Ctx {
        Ctx { icase: self.icase, caps: RefCell::new(vec![None; self.groups + 1]) }
    }

    /// The end of the match at `at` (re's pattern.match(text, at)), the
    /// longest the backtracking order finds first.
    pub fn match_at(&self, s: &[char], at: usize) -> Option<usize> {
        self.captures_at(s, at).map(|c| c[0].unwrap().1)
    }

    /// The groups of the match at `at` (pattern.match(text, at)).
    pub fn captures_at(&self, s: &[char], at: usize) -> Option<Caps> {
        let x = self.ctx();
        let mut end = None;
        m(&self.node, s, at, &x, &mut |j| {
            end = Some(j);
            true
        });
        let j = end?;
        let mut caps = x.caps.into_inner();
        caps[0] = Some((at, j));
        Some(caps)
    }

    /// The groups of the first match at `from` or after (pattern.search).
    pub fn search_from(&self, s: &[char], from: usize) -> Option<Caps> {
        (from..=s.len()).find_map(|at| self.captures_at(s, at))
    }

    /// re.search(pattern, text) is not None
    pub fn search(&self, text: &str) -> bool {
        let s: Vec<char> = text.chars().collect();
        self.search_from(&s, 0).is_some()
    }

    /// re.fullmatch(pattern, text) is not None
    pub fn fullmatch(&self, text: &str) -> bool {
        let s: Vec<char> = text.chars().collect();
        let x = self.ctx();
        m(&self.node, &s, 0, &x, &mut |j| j == s.len())
    }

    /// The matches one after another, none overlapping (finditer).
    pub fn find_iter(&self, s: &[char]) -> Vec<Caps> {
        let mut out = vec![];
        let mut at = 0;
        let mut last_empty_at: Option<usize> = None;
        while at <= s.len() {
            let Some(c) = self.search_from(s, at) else { break };
            let (a, b) = c[0].unwrap();
            if a == b && last_empty_at == Some(a) {
                // (an empty match where the last one ended: one further on)
                at = a + 1;
                continue;
            }
            out.push(c);
            if a == b {
                last_empty_at = Some(a);
                at = a + 1;
            } else {
                last_empty_at = Some(b);
                at = b;
            }
        }
        out
    }

    /// re.findall: each match's group 1 (or the whole match without groups)
    pub fn findall(&self, text: &str) -> Vec<String> {
        let s: Vec<char> = text.chars().collect();
        let g = usize::from(self.groups > 0);
        self.find_iter(&s).iter().map(|c| group(&s, c, g).unwrap_or_default()).collect()
    }

    /// re.findall with several groups: each match's groups ("" where one took no part)
    pub fn findall_groups(&self, text: &str) -> Vec<Vec<String>> {
        let s: Vec<char> = text.chars().collect();
        self.find_iter(&s)
            .iter()
            .map(|c| (1..=self.groups).map(|g| group(&s, c, g).unwrap_or_default()).collect())
            .collect()
    }

    /// re.sub(pattern, f, text): each match replaced by f(its groups, the text)
    pub fn sub(&self, text: &str, f: &mut dyn FnMut(&Caps, &[char]) -> String) -> String {
        let s: Vec<char> = text.chars().collect();
        let mut out = String::new();
        let mut at = 0;
        for c in self.find_iter(&s) {
            let (a, b) = c[0].unwrap();
            out.extend(&s[at..a]);
            out.push_str(&f(&c, &s));
            at = b;
        }
        out.extend(&s[at..]);
        out
    }

    /// re.split(pattern, text) (a pattern without groups)
    pub fn split(&self, text: &str) -> Vec<String> {
        let s: Vec<char> = text.chars().collect();
        let mut out = vec![];
        let mut at = 0;
        for c in self.find_iter(&s) {
            let (a, b) = c[0].unwrap();
            out.push(s[at..a].iter().collect());
            at = b;
        }
        out.push(s[at..].iter().collect());
        out
    }
}

/// The text of group `g` of a match, None where it took no part.
pub fn group(s: &[char], caps: &Caps, g: usize) -> Option<String> {
    caps.get(g).copied().flatten().map(|(a, b)| s[a..b].iter().collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn matches_as_re() {
        let r = Regex::new(r"^([0-9]+:){0,2}[0-9]+(\.[0-9]+)?$").unwrap();
        assert!(r.search("1:02:03.5"));
        assert!(r.search("12\n"));
        assert!(!r.search("1:2:3:4"));
        let r = Regex::new(r"^(menu:[A-Za-z0-9_-]{1,113}(:[A-Za-z0-9_-]{1,100})?|stop)\Z").unwrap();
        assert!(r.search("menu:a:b"));
        assert!(!r.search("menu:a:b\n"));
        assert!(r.search("stop"));
        let r = Regex::new(r"#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})").unwrap();
        assert!(r.fullmatch("#FFD40080"));
        assert!(!r.fullmatch("#FFD4008"));
        assert!(Regex::new(r"s\d+").unwrap().fullmatch("s١٢"));
    }

    #[test]
    fn groups_lazy_and_case() {
        let r = Regex::new(r"^(.+?)[ \t]+(\S+)$").unwrap();
        let s: Vec<char> = "a b c".chars().collect();
        let c = r.captures_at(&s, 0).unwrap();
        assert_eq!(group(&s, &c, 1).as_deref(), Some("a b"));
        assert_eq!(group(&s, &c, 2).as_deref(), Some("c"));
        let r = Regex::new(r"(\d+):(\d{1,2})").unwrap();
        assert_eq!(r.findall_groups("1:02 x 3:4"), vec![vec!["1", "02"], vec!["3", "4"]]);
        let r = Regex::new(r"(?<![\d:])\d{1,2}:\d{2}").unwrap();
        assert_eq!(r.sub("05:06 1:05:06", &mut |c, s| format!("<{}>", group(s, c, 0).unwrap())), "<05:06> <1:05>:06");
        assert!(Regex::icase(r"^display_area$").unwrap().search("Display_Area"));
        assert!(Regex::icase(r"\.(png|tiff?)$").unwrap().search("A.TIF"));
        assert_eq!(Regex::new(r"\n\s*\n").unwrap().split("a\n\nb\n \nc"), vec!["a", "b", "c"]);
        let r = Regex::new(r"(a)|b").unwrap();
        let s: Vec<char> = "b".chars().collect();
        assert_eq!(r.captures_at(&s, 0).unwrap()[1], None);
    }
}
