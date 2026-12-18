//! oncemore.navscript: a project's scripts (`commands:<id>`), read,
//! checked, written in dvdauthor's language for vtskit.lang, and played in
//! the disc simulator. The same statements, the same refusals with the
//! same words (ScriptError), the same text.

use std::sync::OnceLock;

use crate::errors::{key_error, raise, Result};
use crate::json::Json;
use crate::py::{self, repr_str};
use crate::regex::Regex;
use crate::unicode;

pub const LEAVING: [&str; 7] = [
    "menu", "title", "chapter", "playlist", "playall", "lastmenu", "stop",
];
pub const SYSTEM: [&str; 4] = ["audio", "subtitle", "angle", "button"];
const ASSIGN: [&str; 9] = ["=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^="];
const COMPARE: [&str; 6] = ["==", "!=", "<=", ">=", "<", ">"];
const ARITH: [&str; 8] = ["+", "-", "*", "/", "%", "&", "|", "^"];

fn limits(name: &str) -> (i64, i64) {
    match name {
        "audio" => (0, 7),
        "subtitle" => (0, 127),
        "angle" => (1, 9),
        _ => (1024, 36 * 1024),
    }
}

fn param(name: &str) -> Option<i64> {
    match name {
        "menu_language" => Some(0),
        "audio_language" => Some(16),
        "subtitle_language" => Some(18),
        "region" => Some(20),
        _ => None,
    }
}

pub const SPRM_NAMES: [&str; 24] = [
    "preferred menu language",
    "audio stream number",
    "sub-picture stream number",
    "angle number",
    "title number in volume",
    "title number in VTS",
    "PGC number",
    "PTT number",
    "highlighted button number",
    "navigation timer",
    "PGC jump for nav timer",
    "karaoke audio mixing mode",
    "parental management country code",
    "parental level",
    "video preference and current mode",
    "player audio capabilities",
    "preferred audio language",
    "preferred audio language extension",
    "preferred sub-picture language",
    "preferred sub-picture language extension",
    "player region code",
    "reserved",
    "reserved",
    "reserved for extended playback mode",
];

const ID: &str = "[A-Za-z0-9_-]{1,100}";
const MENU: &str = "[A-Za-z0-9_-]{1,113}";

fn action_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| {
        Regex::new(&format!(
            "(menu:{MENU}(:{ID})?|title:{ID}|chapter:{ID}:[1-9][0-9]*|playlist:{ID}|\
             audio:[1-8]|subtitle:([1-9]|[12][0-9]|3[0-2]|off)|playall|lastmenu|stop)"
        ))
        .unwrap()
    })
}

fn script_error<T>(message: impl Into<String>) -> Result<T> {
    raise("ScriptError", message)
}

/// re.fullmatch(prefix + r"\d+", word)
fn letter_digits(word: &str, prefix: char) -> bool {
    let mut cs = word.chars();
    cs.next() == Some(prefix) && {
        let rest: Vec<char> = cs.collect();
        !rest.is_empty() && rest.iter().all(|c| unicode::decimal(*c).is_some())
    }
}

// -- tokens ---------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq)]
enum Tok {
    Num(Json),
    Var(String),
    Action(String),
    Word(String),
    Sym(&'static str),
}

impl Tok {
    fn kind(&self) -> &'static str {
        match self {
            Tok::Num(_) => "num",
            Tok::Var(_) => "var",
            Tok::Action(_) => "action",
            Tok::Word(_) => "word",
            Tok::Sym(_) => "sym",
        }
    }

    /// repr() of the token's value
    fn repr(&self) -> String {
        match self {
            Tok::Num(v) => v.repr(),
            Tok::Var(s) | Tok::Action(s) | Tok::Word(s) => repr_str(s),
            Tok::Sym(s) => repr_str(s),
        }
    }

    /// the token's value as text (what an f-string prints)
    fn text(&self) -> String {
        match self {
            Tok::Num(v) => v.to_str(),
            Tok::Var(s) | Tok::Action(s) | Tok::Word(s) => s.clone(),
            Tok::Sym(s) => s.to_string(),
        }
    }

    fn is(&self, kind: &str, value: &str) -> bool {
        self.kind() == kind
            && match self {
                Tok::Num(_) => false,
                _ => self.text() == value,
            }
    }
}

const SYMS2: [&str; 14] = [
    "==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "&&", "||",
];
const SYMS1: [&str; 16] = [
    "-", "+", "*", "/", "%", "&", "|", "^", "<", ">", "=", "(", ")", "{", "}", ";",
];

fn ascii_word_start(c: char) -> bool {
    c.is_ascii_alphabetic() || c == '_'
}

fn tokens(text: &str) -> Result<Vec<Tok>> {
    // comments: # to the end of the line
    let mut clean = String::with_capacity(text.len());
    let mut in_comment = false;
    for c in text.chars() {
        if c == '#' {
            in_comment = true;
        }
        if in_comment && c == '\n' {
            in_comment = false;
        }
        if !in_comment {
            clean.push(c);
        }
    }
    let s: Vec<char> = unicode::strip(&clean).chars().collect();
    let mut out = Vec::new();
    let mut pos = 0;
    while pos < s.len() {
        let start = pos;
        let mut i = pos;
        while i < s.len() && unicode::space(s[i]) {
            i += 1;
        }
        let rest = &s[i..];
        let word_end = |from: usize| {
            let mut j = from;
            while j < rest.len() && unicode::word(rest[j]) {
                j += 1;
            }
            j
        };
        let tok_len;
        let tok;
        if !rest.is_empty() && unicode::decimal(rest[0]).is_some() {
            let mut j = 0;
            let mut digits = String::new();
            while j < rest.len() {
                match unicode::decimal(rest[j]) {
                    Some(d) => digits.push(char::from_digit(d, 10).unwrap()),
                    None => break,
                }
                j += 1;
            }
            // (a register holds 16 bits: a number of more digits than
            // 65535's is refused here, before int() (§397))
            let raw: Vec<char> = rest[..j].to_vec();
            let first = raw.iter().position(|&c| c != '0').unwrap_or(raw.len());
            if raw.len() - first > 5 {
                let shown: String = if raw.len() <= 12 {
                    raw.iter().collect()
                } else {
                    format!(
                        "{}\u{2026} ({} digits)",
                        raw[..10].iter().collect::<String>(),
                        raw.len()
                    )
                };
                return script_error(format!("{shown} is not 0 to 65535: a DVD register holds 16 bits"));
            }
            tok = Tok::Num(py::int_of(&digits)?);
            tok_len = j;
        } else if rest.len() >= 4
            && rest[0] == '\''
            && rest[1].is_ascii_lowercase()
            && rest[2].is_ascii_lowercase()
            && rest[3] == '\''
        {
            tok = Tok::Num(Json::Int(((rest[1] as i64) << 8) | rest[2] as i64));
            tok_len = 4;
        } else if rest.len() >= 2 && rest[0] == '$' && ascii_word_start(rest[1]) {
            let j = word_end(2);
            tok = Tok::Var(rest[1..j].iter().collect());
            tok_len = j;
        } else if let Some(j) = action_len(rest) {
            tok = Tok::Action(rest[..j].iter().collect());
            tok_len = j;
        } else if !rest.is_empty() && ascii_word_start(rest[0]) {
            let j = word_end(1);
            tok = Tok::Word(rest[..j].iter().collect());
            tok_len = j;
        } else if let Some(sym) = SYMS2.iter().find(|op| {
            let o: Vec<char> = op.chars().collect();
            rest.len() >= 2 && rest[..2] == o[..]
        }) {
            tok = Tok::Sym(sym);
            tok_len = 2;
        } else if let Some(sym) = SYMS1
            .iter()
            .find(|op| !rest.is_empty() && op.starts_with(rest[0]))
        {
            tok = Tok::Sym(sym);
            tok_len = 1;
        } else {
            let end = (start + 20).min(s.len());
            let piece: String = s[start..end].iter().collect();
            return script_error(format!("cannot read {}", repr_str(unicode::strip(&piece))));
        }
        out.push(tok);
        pos = i + tok_len;
    }
    Ok(out)
}

/// (?:menu|title|chapter|playlist|audio|subtitle):[A-Za-z0-9_:-]+
fn action_len(rest: &[char]) -> Option<usize> {
    for kind in ["menu", "title", "chapter", "playlist", "audio", "subtitle"] {
        let k: Vec<char> = kind.chars().collect();
        if rest.len() > k.len() + 1 && rest[..k.len()] == k[..] && rest[k.len()] == ':' {
            let mut j = k.len() + 1;
            while j < rest.len() && (rest[j].is_ascii_alphanumeric() || matches!(rest[j], '_' | ':' | '-')) {
                j += 1;
            }
            if j > k.len() + 1 {
                return Some(j);
            }
        }
    }
    None
}

// -- statements -------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq)]
pub enum Node {
    Var(String),
    Sys(String),
    Param(i64),
    Num(i64),
    Rand(i64),
    Op(Box<Node>, String, Box<Node>),
    Cmp(Box<Node>, String, Box<Node>),
    Junction(String, Vec<Node>),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Stmt {
    Set(Node, String, Node),
    If(Node, Vec<Stmt>, Vec<Stmt>),
    Play(String),
}

impl Node {
    /// repr() of the dataclass
    pub fn repr(&self) -> String {
        match self {
            Node::Var(n) => format!("Var(name={})", repr_str(n)),
            Node::Sys(n) => format!("Sys(name={})", repr_str(n)),
            Node::Param(n) => format!("Param(number={n})"),
            Node::Num(v) => format!("Num(value={v})"),
            Node::Rand(n) => format!("Rand(n={n})"),
            Node::Op(l, op, r) => format!("Op(left={}, op={}, right={})", l.repr(), repr_str(op), r.repr()),
            Node::Cmp(l, op, r) => format!("Cmp(left={}, op={}, right={})", l.repr(), repr_str(op), r.repr()),
            Node::Junction(kind, parts) => {
                let ps: Vec<String> = parts.iter().map(Node::repr).collect();
                format!("Junction(kind={}, parts=[{}])", repr_str(kind), ps.join(", "))
            }
        }
    }
}

impl Stmt {
    pub fn repr(&self) -> String {
        match self {
            Stmt::Set(t, op, v) => format!(
                "Set(target={}, op={}, value={})",
                t.repr(),
                repr_str(op),
                v.repr()
            ),
            Stmt::If(c, then, orelse) => {
                format!(
                    "If(cond={}, then={}, orelse={})",
                    c.repr(),
                    repr_list(then),
                    repr_list(orelse)
                )
            }
            Stmt::Play(a) => format!("Play(action={})", repr_str(a)),
        }
    }
}

pub fn repr_list(stmts: &[Stmt]) -> String {
    let parts: Vec<String> = stmts.iter().map(Stmt::repr).collect();
    format!("[{}]", parts.join(", "))
}

struct Parser {
    t: Vec<Tok>,
    i: usize,
}

impl Parser {
    fn peek(&self) -> Option<&Tok> {
        self.t.get(self.i)
    }

    fn peek_is(&self, kind: &str, value: &str) -> bool {
        self.peek().is_some_and(|t| t.is(kind, value))
    }

    fn take(&mut self, kind: Option<&str>, value: Option<&str>) -> Result<Tok> {
        let Some(t) = self.peek().cloned() else {
            let more = value
                .map(|v| format!(" (expected {})", repr_str(v)))
                .unwrap_or_default();
            return script_error(format!("the script ends early{more}"));
        };
        let wrong_kind = kind.is_some_and(|k| t.kind() != k);
        let wrong_value = value.is_some_and(|v| matches!(t, Tok::Num(_)) || t.text() != v);
        if wrong_kind || wrong_value {
            let want = value.or(kind).unwrap();
            return script_error(format!("expected {}, found {}", repr_str(want), t.repr()));
        }
        self.i += 1;
        Ok(t)
    }

    fn program(&mut self) -> Result<Vec<Stmt>> {
        let mut out = Vec::new();
        while self.peek().is_some() {
            out.push(self.statement()?);
        }
        Ok(out)
    }

    fn block(&mut self) -> Result<Vec<Stmt>> {
        if self.peek_is("sym", "{") {
            self.take(Some("sym"), Some("{"))?;
            let mut out = Vec::new();
            while !self.peek_is("sym", "}") {
                if self.peek().is_none() {
                    return script_error("the script ends early (expected '}')");
                }
                out.push(self.statement()?);
            }
            self.take(Some("sym"), Some("}"))?;
            return Ok(out);
        }
        Ok(vec![self.statement()?])
    }

    fn statement(&mut self) -> Result<Stmt> {
        let t = self.take(None, None)?;
        if t.is("word", "if") {
            self.take(Some("sym"), Some("("))?;
            let cond = self.condition()?;
            self.take(Some("sym"), Some(")"))?;
            let then = self.block()?;
            let mut orelse = vec![];
            if self.peek_is("word", "else") {
                self.take(None, None)?;
                orelse = self.block()?;
            }
            return Ok(Stmt::If(cond, then, orelse));
        }
        if t.is("word", "play") {
            let a = self.take(None, None)?;
            let ok = match &a {
                Tok::Word(w) if ["playall", "lastmenu", "stop"].contains(&w.as_str()) => true,
                Tok::Action(s) => action_re().fullmatch(s),
                _ => false,
            };
            if !ok {
                return script_error(format!(
                    "play takes an action (menu:<id>, title:<id>, …), not {}",
                    a.repr()
                ));
            }
            self.take(Some("sym"), Some(";"))?;
            return Ok(Stmt::Play(a.text()));
        }
        let v = t.text();
        let is_sys = matches!(&t, Tok::Word(w) if SYSTEM.contains(&w.as_str()));
        if matches!(t, Tok::Var(_)) || is_sys {
            let target = if is_sys {
                Node::Sys(v.clone())
            } else {
                Node::Var(v.clone())
            };
            let op = self.take(Some("sym"), None)?.text();
            if !ASSIGN.contains(&op.as_str()) {
                return script_error(format!(
                    "{} is not an assignment (=, +=, -=, *=, /=, %=, &=, |=, ^=)",
                    repr_str(&op)
                ));
            }
            let value;
            if is_sys {
                if op != "=" {
                    return script_error(format!("{v} takes = only"));
                }
                value = self.value()?;
                if !matches!(value, Node::Num(_) | Node::Var(_)) {
                    return script_error(format!("{v} is set to a number or a $name"));
                }
                let (low, high) = limits(&v);
                if let Node::Num(n) = value {
                    if !((low..=high).contains(&n) && (v != "button" || n % 1024 == 0)) {
                        let what = if v == "button" {
                            "a button number * 1024 (1024 to 36864)".to_string()
                        } else {
                            format!("{low} to {high}")
                        };
                        return script_error(format!("{v} = {n}: {what}"));
                    }
                }
            } else if op == "=" {
                value = self.expression()?;
                for node in chain(&value).into_iter().skip(1) {
                    if *node == target {
                        return script_error(format!(
                            "${v} may only come first in its own expression (${v} = ${v} + …)"
                        ));
                    }
                }
            } else {
                value = self.value()?;
                no_zero(&op[..1], &value)?;
            }
            self.take(Some("sym"), Some(";"))?;
            return Ok(Stmt::Set(target, op, value));
        }
        if let Tok::Word(w) = &t {
            if param(w).is_some() || letter_digits(w, 's') {
                return script_error(format!(
                    "{w} is the player's: a script reads it but sets only audio, subtitle, angle and button"
                ));
            }
            if w == "jump" || w == "call" || letter_digits(w, 'g') {
                return script_error(format!(
                    "{}: use play <action> for links and $names for values (the disc's own registers are oncemore's)",
                    repr_str(w)
                ));
            }
        }
        script_error(format!("cannot read the statement starting {}", t.repr()))
    }

    fn joined(&mut self, kind: &str, words: (&str, &str)) -> Result<Node> {
        let mut parts = vec![if kind == "or" {
            self.conjunction()?
        } else {
            self.comparison()?
        }];
        while self.peek_is("word", words.0) || self.peek_is("sym", words.1) {
            self.take(None, None)?;
            parts.push(if kind == "or" {
                self.conjunction()?
            } else {
                self.comparison()?
            });
        }
        if parts.len() == 1 {
            return Ok(parts.pop().unwrap());
        }
        if parts.iter().any(|p| matches!(p, Node::Junction(..))) {
            return script_error(
                "a condition joins comparisons with and, or with or, not both (use an if inside an if)",
            );
        }
        Ok(Node::Junction(kind.to_string(), parts))
    }

    fn condition(&mut self) -> Result<Node> {
        self.joined("or", ("or", "||"))
    }

    fn conjunction(&mut self) -> Result<Node> {
        self.joined("and", ("and", "&&"))
    }

    fn comparison(&mut self) -> Result<Node> {
        if self.peek_is("sym", "(") {
            self.take(None, None)?;
            let c = self.condition()?;
            self.take(Some("sym"), Some(")"))?;
            return Ok(c);
        }
        let left = self.value()?;
        let op = self.take(Some("sym"), None)?.text();
        if !COMPARE.contains(&op.as_str()) {
            return script_error(format!(
                "{} is not a comparison (==, !=, <, <=, >, >=)",
                repr_str(&op)
            ));
        }
        let right = self.value()?;
        if let (Node::Num(a), Node::Num(b)) = (&left, &right) {
            return script_error(format!(
                "{a} {op} {b} compares two numbers: one side is a $name or a player register"
            ));
        }
        Ok(Node::Cmp(Box::new(left), op, Box::new(right)))
    }

    fn expression(&mut self) -> Result<Node> {
        let mut left = self.term()?;
        while let Some(Tok::Sym(s)) = self.peek() {
            if !ARITH.contains(s) {
                break;
            }
            let op = self.take(None, None)?.text();
            let right = self.value()?;
            no_zero(&op, &right)?;
            left = Node::Op(Box::new(left), op, Box::new(right));
        }
        Ok(left)
    }

    fn value(&mut self) -> Result<Node> {
        let node = self.term()?;
        if matches!(node, Node::Rand(_)) {
            return script_error("random(n) is the first value of an assignment ($x = random(n) …)");
        }
        Ok(node)
    }

    fn term(&mut self) -> Result<Node> {
        let t = self.take(None, None)?;
        match &t {
            Tok::Num(v) => match v {
                Json::Int(n) if (0..=65535).contains(n) => return Ok(Node::Num(*n)),
                _ => return script_error(format!("{} is not 0 to 65535", v.to_str())),
            },
            Tok::Var(name) => return Ok(Node::Var(name.clone())),
            Tok::Word(w) => {
                if SYSTEM.contains(&w.as_str()) {
                    return Ok(Node::Sys(w.clone()));
                }
                if let Some(p) = param(w) {
                    return Ok(Node::Param(p));
                }
                if letter_digits(w, 's') {
                    // (s and a number of more than two digits is refused
                    // before int(), which stops at 4300 (§397))
                    let wc: Vec<char> = w.chars().collect();
                    let n: String = wc[1..]
                        .iter()
                        .collect::<String>()
                        .trim_start_matches('0')
                        .to_string();
                    let n = if n.is_empty() { "0".to_string() } else { n };
                    if n.chars().count() <= 2 {
                        if let Json::Int(n) = py::int_of(&n)? {
                            if (0..=23).contains(&n) {
                                return Ok(Node::Param(n));
                            }
                        }
                    }
                    let shown = if wc.len() <= 12 {
                        w.clone()
                    } else {
                        format!(
                            "{}\u{2026} ({} digits)",
                            wc[..10].iter().collect::<String>(),
                            wc.len() - 1
                        )
                    };
                    return script_error(format!("{shown}: the player's parameters are s0 to s23"));
                }
                if letter_digits(w, 'g') {
                    return script_error(format!(
                        "{}: the disc's own registers are oncemore's; use a $name",
                        repr_str(w)
                    ));
                }
                if w == "random" {
                    self.take(Some("sym"), Some("("))?;
                    let n = self.take(Some("num"), None)?;
                    self.take(Some("sym"), Some(")"))?;
                    return match n {
                        Tok::Num(Json::Int(n)) if (1..=65535).contains(&n) => Ok(Node::Rand(n)),
                        _ => script_error("random(n) takes n from 1 to 65535"),
                    };
                }
            }
            _ => {}
        }
        script_error(format!(
            "{} is not a value ($name, a number, 'xx' (a language), random(n), audio, subtitle, angle, \
             button, menu_language, audio_language, subtitle_language, region or s0 to s23)",
            t.repr()
        ))
    }
}

/// An expression's values, left to right.
fn chain(node: &Node) -> Vec<&Node> {
    match node {
        Node::Op(l, _, r) => {
            let mut out = chain(l);
            out.push(r);
            out
        }
        other => vec![other],
    }
}

fn ops(node: &Node) -> Vec<&str> {
    match node {
        Node::Op(l, op, _) => {
            let mut out = ops(l);
            out.push(op);
            out
        }
        _ => vec![],
    }
}

fn no_zero(op: &str, value: &Node) -> Result<()> {
    if (op == "/" || op == "%") && *value == Node::Num(0) {
        return script_error(format!("{op} 0: a player's result is not described"));
    }
    Ok(())
}

/// parse(text): the statements of a script, or ScriptError.
pub fn parse(text: &str) -> Result<Vec<Stmt>> {
    let mut p = Parser {
        t: tokens(text)?,
        i: 0,
    };
    let stmts = p.program()?;
    if stmts.is_empty() {
        return script_error("the script is empty");
    }
    no_dead_code(&stmts)?;
    if !leaves(&stmts) {
        return script_error(
            "the script must end with play <action> that leaves (a menu, title, chapter, playlist, \
             playall, lastmenu or stop) on every path",
        );
    }
    Ok(stmts)
}

fn no_dead_code(stmts: &[Stmt]) -> Result<()> {
    for (k, s) in stmts.iter().enumerate() {
        if let Stmt::If(_, then, orelse) = s {
            no_dead_code(then)?;
            no_dead_code(orelse)?;
        }
        if k + 1 < stmts.len() && leaves(&stmts[..k + 1]) {
            return script_error(format!(
                "nothing after play {} runs: the player has left",
                last_play(&stmts[..k + 1])
            ));
        }
    }
    Ok(())
}

fn last_play(stmts: &[Stmt]) -> &str {
    match stmts.last().unwrap() {
        Stmt::Play(a) => a,
        Stmt::If(_, then, _) => last_play(then),
        Stmt::Set(..) => unreachable!(),
    }
}

fn leaves(stmts: &[Stmt]) -> bool {
    match stmts.last() {
        Some(Stmt::Play(a)) => LEAVING.contains(&kind_of(a)),
        Some(Stmt::If(_, then, orelse)) => leaves(then) && !orelse.is_empty() && leaves(orelse),
        _ => false,
    }
}

pub fn kind_of(action: &str) -> &str {
    action.split(':').next().unwrap()
}

fn walk<'a>(stmts: &'a [Stmt], out: &mut Vec<&'a Stmt>) {
    for s in stmts {
        out.push(s);
        if let Stmt::If(_, then, orelse) = s {
            walk(then, out);
            walk(orelse, out);
        }
    }
}

fn values<'a>(node: &'a Node, out: &mut Vec<&'a Node>) {
    match node {
        Node::Op(l, _, r) | Node::Cmp(l, _, r) => {
            values(l, out);
            values(r, out);
        }
        Node::Junction(_, parts) => parts.iter().for_each(|p| values(p, out)),
        other => out.push(other),
    }
}

/// The script's variables, in the order they first appear.
pub fn variables(stmts: &[Stmt]) -> Vec<String> {
    let mut all = Vec::new();
    walk(stmts, &mut all);
    let mut out: Vec<String> = Vec::new();
    for s in all {
        let mut nodes = Vec::new();
        match s {
            Stmt::Set(t, _, v) => {
                nodes.push(t);
                values(v, &mut nodes);
            }
            Stmt::If(c, ..) => values(c, &mut nodes),
            Stmt::Play(_) => {}
        }
        for n in nodes {
            if let Node::Var(name) = n {
                if !out.contains(name) {
                    out.push(name.clone());
                }
            }
        }
    }
    out
}

/// The actions the script plays, in order.
pub fn actions(stmts: &[Stmt]) -> Vec<String> {
    let mut all = Vec::new();
    walk(stmts, &mut all);
    all.into_iter()
        .filter_map(|s| match s {
            Stmt::Play(a) => Some(a.clone()),
            _ => None,
        })
        .collect()
}

// -- dvdauthor's language --------------------------------------------------------

fn reg<'a>(regs: &'a [(String, String)], name: &str) -> Result<&'a str> {
    match regs.iter().find(|(k, _)| k == name) {
        Some((_, r)) => Ok(r),
        None => key_error(&Json::str(name)),
    }
}

fn expr(node: &Node, regs: &[(String, String)]) -> Result<String> {
    Ok(match node {
        Node::Num(v) => v.to_string(),
        Node::Var(n) => reg(regs, n)?.to_string(),
        Node::Sys(n) => n.clone(),
        Node::Param(n) => format!("s{n}"),
        Node::Rand(n) => format!("random({n})"),
        Node::Op(l, op, r) | Node::Cmp(l, op, r) => format!("{} {op} {}", expr(l, regs)?, expr(r, regs)?),
        Node::Junction(kind, parts) => {
            let sep = if kind == "and" { " and " } else { " or " };
            let ps: Result<Vec<String>> = parts
                .iter()
                .map(|p| Ok(format!("({})", expr(p, regs)?)))
                .collect();
            ps?.join(sep)
        }
    })
}

/// expand(stmts, regs, play): the script in dvdauthor's language.
pub fn expand(
    stmts: &[Stmt],
    regs: &[(String, String)],
    play: &dyn Fn(&str) -> Result<String>,
) -> Result<String> {
    let mut out = Vec::new();
    for s in stmts {
        match s {
            Stmt::Set(target @ Node::Var(name), op, value) if op == "=" => {
                let r = reg(regs, name)?;
                let ch = chain(value);
                if ch[0] != target {
                    out.push(format!("{r} = {};", expr(ch[0], regs)?));
                }
                for (op, v) in ops(value).into_iter().zip(ch.into_iter().skip(1)) {
                    out.push(format!("{r} {op}= {};", expr(v, regs)?));
                }
            }
            Stmt::Set(target, op, value) => {
                let t = match target {
                    Node::Var(n) => reg(regs, n)?.to_string(),
                    Node::Sys(n) => n.clone(),
                    _ => unreachable!(),
                };
                out.push(format!("{t} {op} {};", expr(value, regs)?));
            }
            Stmt::Play(a) => out.push(play(a)?),
            Stmt::If(c, then, orelse) => {
                let mut text = format!("if ({}) {{ {} }}", expr(c, regs)?, expand(then, regs, play)?);
                if !orelse.is_empty() {
                    text += &format!(" else {{ {} }}", expand(orelse, regs, play)?);
                }
                out.push(text);
            }
        }
    }
    Ok(out.join(" "))
}

// -- the simulator ------------------------------------------------------------------

/// What a script runs against: its variables, the player's registers and
/// parameters, a source of random numbers, and what it played.
pub trait Env {
    fn var(&self, name: &str) -> Option<i64>;
    fn set_var(&mut self, name: &str, value: i64);
    fn get(&mut self, name: &str) -> Result<i64>;
    fn set(&mut self, name: &str, value: i64) -> Result<()>;
    fn play(&mut self, action: &str) -> Result<()>;
    /// None: the env has no "param"
    fn param(&mut self, number: i64) -> Option<Result<i64>>;
    fn randint(&mut self, a: i64, b: i64) -> i64;
}

fn value_of(node: &Node, env: &mut dyn Env) -> Result<i64> {
    match node {
        Node::Num(v) => Ok(*v),
        Node::Var(n) => Ok(env.var(n).unwrap_or(0)),
        Node::Sys(n) => env.get(n),
        Node::Param(n) => match env.param(*n) {
            Some(v) => v,
            None => script_error(format!("s{n} ({}) is not known here", SPRM_NAMES[*n as usize])),
        },
        Node::Rand(n) => Ok(env.randint(1, *n)),
        other => script_error(format!("cannot work out {}", other.repr())),
    }
}

fn apply(a: i64, op: &str, b: i64) -> Result<i64> {
    if (op == "/" || op == "%") && b == 0 {
        return script_error(format!("{a} {op} 0: a player's result is not described"));
    }
    let (a2, b2) = (a as i128, b as i128);
    let d = if b == 0 { 1 } else { b2 };
    let floor = a2.div_euclid(d) - if d < 0 && a2.rem_euclid(d) != 0 { 1 } else { 0 };
    let r: i128 = match op {
        "+" => a2 + b2,
        "-" => a2 - b2,
        "*" => a2 * b2,
        "/" => floor,
        "%" => a2 - d * floor,
        "&" => a2 & b2,
        "|" => a2 | b2,
        _ => a2 ^ b2,
    };
    if !(0..=65535).contains(&r) {
        return script_error(format!(
            "{a} {op} {b} = {r}: outside 0 to 65535, a player's result is not described"
        ));
    }
    Ok(r as i64)
}

fn is_true(cond: &Node, env: &mut dyn Env) -> Result<bool> {
    if let Node::Junction(kind, parts) = cond {
        for p in parts {
            let t = is_true(p, env)?;
            if kind == "and" && !t {
                return Ok(false);
            }
            if kind != "and" && t {
                return Ok(true);
            }
        }
        return Ok(kind == "and");
    }
    let Node::Cmp(l, op, r) = cond else {
        return raise("AttributeError", "not a comparison");
    };
    let (a, b) = (value_of(l, env)?, value_of(r, env)?);
    Ok(match op.as_str() {
        "==" => a == b,
        "!=" => a != b,
        "<" => a < b,
        "<=" => a <= b,
        ">" => a > b,
        _ => a >= b,
    })
}

/// run(stmts, env): play a script; true once an action that leaves played.
pub fn run(stmts: &[Stmt], env: &mut dyn Env) -> Result<bool> {
    for s in stmts {
        match s {
            Stmt::Set(Node::Sys(name), _, value) => {
                let v = value_of(value, env)?;
                env.set(name, v)?;
            }
            Stmt::Set(target, op, value) => {
                let Node::Var(name) = target else { unreachable!() };
                let v = if op == "=" {
                    let ch = chain(value);
                    let mut v = value_of(ch[0], env)?;
                    for (op, node) in ops(value).into_iter().zip(ch.into_iter().skip(1)) {
                        let b = value_of(node, env)?;
                        v = apply(v, op, b)?;
                    }
                    v
                } else {
                    let a = env.var(name).unwrap_or(0);
                    let b = value_of(value, env)?;
                    apply(a, &op[..1], b)?
                };
                env.set_var(name, v);
            }
            Stmt::Play(a) => {
                env.play(a)?;
                if LEAVING.contains(&kind_of(a)) {
                    return Ok(true);
                }
            }
            Stmt::If(c, then, orelse) => {
                let branch = if is_true(c, env)? { then } else { orelse };
                if run(branch, env)? {
                    return Ok(true);
                }
            }
        }
    }
    Ok(false)
}
