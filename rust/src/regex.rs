//! The few regular expressions oncemore uses, matched as Python's `re`
//! matches them (str patterns, no flags): literals, `.`, classes with
//! ranges, `\d` `\w` `\s` (Unicode, as re's), groups `( )` and `(?: )`,
//! `|`, the greedy `? * + {m} {m,} {m,n}`, `^` (the start), `$` (the end,
//! or before a last "\n"), `\Z` (the end) and `\b` (a word's edge, as
//! re's Unicode one; step 8b, DECISIONS §420). A backtracking matcher, as
//! re's is: every way is tried in the same order, so which strings match
//! is the same. No captures: the callers that need parts read them
//! themselves. A pattern outside this set is refused with ValueError.

use crate::errors::{value_error, Result};
use crate::unicode;

#[derive(Clone, Debug)]
enum Item {
    One(char),
    Range(char, char),
    Digit,
    Word,
    Space,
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
    Repeat(Box<Node>, usize, Option<usize>),
}

#[derive(Clone, Debug)]
pub struct Regex {
    node: Node,
}

struct P<'a> {
    p: &'a [char],
    i: usize,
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
        if matches!(self.peek(), Some('?' | '+')) {
            return value_error("unsupported pattern: a lazy or possessive repeat");
        }
        Ok(Node::Repeat(Box::new(atom), min, max))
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
                if self.peek() == Some('?') {
                    if self.p.get(self.i + 1) == Some(&':') {
                        self.i += 2;
                    } else {
                        return value_error("unsupported pattern: (? other than (?:");
                    }
                }
                let inner = self.alt()?;
                if self.peek() != Some(')') {
                    return value_error("missing ), unterminated subpattern");
                }
                self.i += 1;
                inner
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
    });
    hit != neg
}

/// The node matches exactly one character: which ones.
fn single(node: &Node, c: char) -> Option<bool> {
    match node {
        Node::Char(x) => Some(*x == c),
        Node::Any => Some(c != '\n'),
        Node::Class(items, neg) => Some(in_class(items, *neg, c)),
        _ => None,
    }
}

fn is_single(node: &Node) -> bool {
    matches!(node, Node::Char(_) | Node::Any | Node::Class(..))
}

fn m(node: &Node, s: &[char], i: usize, k: &mut dyn FnMut(usize) -> bool) -> bool {
    match node {
        Node::Char(_) | Node::Any | Node::Class(..) => {
            i < s.len() && single(node, s[i]) == Some(true) && k(i + 1)
        }
        Node::Start => i == 0 && k(i),
        Node::Dollar => (i == s.len() || (i + 1 == s.len() && s[i] == '\n')) && k(i),
        Node::EndZ => i == s.len() && k(i),
        Node::WordB => {
            let before = i > 0 && unicode::word(s[i - 1]);
            let after = i < s.len() && unicode::word(s[i]);
            before != after && k(i)
        }
        Node::Seq(items) => seq(items, s, i, k),
        Node::Alt(alts) => alts.iter().any(|a| m(a, s, i, k)),
        Node::Repeat(inner, min, max) => {
            if is_single(inner) {
                // (a run of single characters, longest first, without recursion)
                let limit = max.unwrap_or(usize::MAX);
                let mut n = 0;
                while n < limit && i + n < s.len() && single(inner, s[i + n]) == Some(true) {
                    n += 1;
                }
                if n < *min {
                    return false;
                }
                (*min..=n).rev().any(|c| k(i + c))
            } else {
                rep(inner, *min, *max, 0, s, i, k)
            }
        }
    }
}

fn seq(items: &[Node], s: &[char], i: usize, k: &mut dyn FnMut(usize) -> bool) -> bool {
    match items.split_first() {
        None => k(i),
        Some((first, rest)) => m(first, s, i, &mut |j| seq(rest, s, j, k)),
    }
}

fn rep(
    node: &Node,
    min: usize,
    max: Option<usize>,
    count: usize,
    s: &[char],
    i: usize,
    k: &mut dyn FnMut(usize) -> bool,
) -> bool {
    if max.is_none_or(|mx| count < mx)
        && m(node, s, i, &mut |j| {
            (j != i || count < min) && rep(node, min, max, count + 1, s, j, k)
        })
    {
        return true;
    }
    count >= min && k(i)
}

impl Regex {
    pub fn new(pattern: &str) -> Result<Regex> {
        let chars: Vec<char> = pattern.chars().collect();
        let mut p = P { p: &chars, i: 0 };
        let node = p.alt()?;
        if p.i != chars.len() {
            return value_error("unbalanced parenthesis");
        }
        Ok(Regex { node })
    }

    /// The end of the match at `at` (re's pattern.match(text, at)), the
    /// longest the backtracking order finds first.
    pub fn match_at(&self, s: &[char], at: usize) -> Option<usize> {
        let mut end = None;
        m(&self.node, s, at, &mut |j| {
            end = Some(j);
            true
        });
        end
    }

    /// re.search(pattern, text) is not None
    pub fn search(&self, text: &str) -> bool {
        let s: Vec<char> = text.chars().collect();
        (0..=s.len()).any(|at| self.match_at(&s, at).is_some())
    }

    /// re.fullmatch(pattern, text) is not None
    pub fn fullmatch(&self, text: &str) -> bool {
        let s: Vec<char> = text.chars().collect();
        m(&self.node, &s, 0, &mut |j| j == s.len())
    }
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
}
