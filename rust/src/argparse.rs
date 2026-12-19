//! Python's argparse, as much of it as oncemore's command line uses
//! (oncemore/cli.py): positionals with nargs None, "?" and "+", options that
//! store a value, store True or append, -h, --version, sub-commands (two
//! levels), choices, types (str, int, float and the command's own checks),
//! required options, parents' options, abbreviated long options and joined
//! short ones. Parsing follows ArgumentParser._parse_known_args step by
//! step, and the help, the usage and the error messages are
//! HelpFormatter's, wrapped at the width it takes from $COLUMNS, byte for
//! byte (DECISIONS §417).
//!
//! argparse changed between the Python versions oncemore runs on, so the
//! Python whose behaviour is copied is a `Flavor`:
//!
//! * 3.11, and 3.12 before 3.12.8: an ambiguous abbreviation is an error as
//!   soon as the parser sorts its arguments into options and others, "--"
//!   is taken out of a positional's values only when they are read, and a
//!   positional that may be empty is filled even when an option follows.
//! * 3.12.8 and later 3.12s: an ambiguous abbreviation is an error only
//!   when that option is read, "--" before a sub-command is dropped, a
//!   positional that may be empty waits for what follows an option, and
//!   "invalid choice" lists the choices without quotes.
//! * 3.13: as 3.12.8, with the choices quoted again; an option's help line
//!   names its value once ("-o, --output OUTPUT"), and the usage is wrapped
//!   by its parts ("<command> ..." stays on one line).
//!
//! Everything printed goes into `Io`'s two strings; an exit is `Stop`.

use crate::json::Json;
use crate::py;
use crate::textwrap;
use crate::unicode;

/// Which Python's argparse is copied.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Flavor {
    /// 3.12.8 and later: ambiguity found late, "--" dropped by position,
    /// empty positionals wait for what follows an option
    pub new_parse: bool,
    /// 3.12.8 to the last 3.12: "invalid choice" lists choices without quotes
    pub plain_choices: bool,
    /// 3.13: "-o, --output OUTPUT", and the usage wrapped by its parts
    pub v313: bool,
    /// before 3.13.11: textwrap leaves the space before a long word that
    /// starts on a full line
    pub wrap_keeps_space: bool,
    /// the Python's minor version (what the commands' own modules differ by)
    pub minor: i64,
}

impl Flavor {
    pub fn of(major: i64, minor: i64, micro: i64) -> Flavor {
        let v = (major, minor, micro);
        let new_parse = v >= (3, 12, 8);
        Flavor {
            new_parse,
            plain_choices: new_parse && minor == 12,
            v313: v >= (3, 13, 0),
            wrap_keeps_space: v < (3, 13, 11),
            minor,
        }
    }

    /// The Python the command line is copied from when nothing says which:
    /// 3.13, the one the Mac app's Python is.
    pub fn default_flavor() -> Flavor {
        Flavor::of(3, 13, 11)
    }
}

/// The two streams a run writes to.
#[derive(Default, Debug)]
pub struct Io {
    pub out: String,
    pub err: String,
}

/// sys.exit(status) from inside the parser (help, version, an error).
#[derive(Debug, PartialEq)]
pub struct Stop(pub i32);

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Nargs {
    /// None: one value
    One,
    /// 0: a flag
    Zero,
    /// "?"
    Optional,
    /// "+"
    OneOrMore,
    /// argparse.PARSER: a sub-command and everything after it
    Parser,
}

/// Why a type function refused a value.
pub enum TypeFail {
    /// argparse.ArgumentTypeError(message)
    ArgumentType(String),
    /// TypeError or ValueError: "invalid <type> value: <repr>"
    Value,
}

pub type TypeFn = fn(&str) -> Result<Json, TypeFail>;

#[derive(Clone, Copy)]
pub struct Type {
    /// the type's __name__ ("float", "int", "_copies_arg")
    pub name: &'static str,
    pub call: TypeFn,
}

pub fn float_type() -> Type {
    Type {
        name: "float",
        call: |s| py::float_of(s).map(Json::Float).map_err(|_| TypeFail::Value),
    }
}

pub fn int_type() -> Type {
    Type {
        name: "int",
        call: |s| py::int_of(s).map_err(|_| TypeFail::Value),
    }
}

#[derive(Clone, Debug, PartialEq)]
pub enum Kind {
    Help,
    Version(String),
    Store,
    StoreTrue,
    Append,
    Parsers,
}

/// argparse.SUPPRESS as a default, or a value (Json::Null is None).
#[derive(Clone, Debug, PartialEq)]
pub enum Default {
    Suppress,
    Value(Json),
}

pub struct Action {
    pub kind: Kind,
    pub option_strings: Vec<String>,
    /// None: SUPPRESS
    pub dest: Option<String>,
    pub default: Default,
    pub nargs: Nargs,
    pub ty: Option<Type>,
    pub choices: Option<Vec<String>>,
    pub required: bool,
    pub help: Option<String>,
    pub metavar: Option<String>,
    /// the sub-commands of a Parsers action
    pub sub: Option<SubParsers>,
}

pub struct SubParsers {
    pub parsers: Vec<(String, Parser)>,
    /// (name, help) of each sub-command added with a help
    pub choices_actions: Vec<(String, String)>,
}

pub struct Parser {
    pub prog: String,
    pub description: Option<String>,
    pub actions: Vec<Action>,
    /// set_defaults(...)
    pub defaults: Vec<(String, Json)>,
}

/// An argparse.Namespace: its attributes in the order they were set.
#[derive(Clone, Debug, Default)]
pub struct Namespace {
    pub items: Vec<(String, Json)>,
    unrecognized: Option<Vec<String>>,
}

impl Namespace {
    pub fn get(&self, k: &str) -> Option<&Json> {
        self.items.iter().find(|(x, _)| x == k).map(|(_, v)| v)
    }
    pub fn has(&self, k: &str) -> bool {
        self.get(k).is_some()
    }
    pub fn set(&mut self, k: &str, v: Json) {
        crate::json::set(&mut self.items, k, v);
    }
    /// getattr(args, k, None) as a str
    pub fn str(&self, k: &str) -> Option<String> {
        match self.get(k) {
            Some(Json::Str(s)) => Some(s.clone()),
            _ => None,
        }
    }
    pub fn flag(&self, k: &str) -> bool {
        self.get(k).is_some_and(Json::truthy)
    }
}

/// ArgumentError: the action's name (None for the parser's own words) and
/// the message.
struct ArgError(Option<String>, String);

impl ArgError {
    fn text(&self) -> String {
        match &self.0 {
            None => self.1.clone(),
            Some(n) => format!("argument {n}: {}", self.1),
        }
    }
}

enum Fail {
    Arg(ArgError),
    Stop(Stop),
}

impl From<Stop> for Fail {
    fn from(s: Stop) -> Fail {
        Fail::Stop(s)
    }
}

impl From<ArgError> for Fail {
    fn from(e: ArgError) -> Fail {
        Fail::Arg(e)
    }
}

/// The parse's context: the Python copied, the terminal's width, the streams.
pub struct Ctx<'a> {
    pub flavor: Flavor,
    /// shutil.get_terminal_size().columns
    pub columns: i64,
    pub io: &'a mut Io,
}

// -- building -------------------------------------------------------------------------

impl Action {
    fn new(kind: Kind) -> Action {
        Action {
            kind,
            option_strings: vec![],
            dest: None,
            default: Default::Value(Json::Null),
            nargs: Nargs::One,
            ty: None,
            choices: None,
            required: false,
            help: None,
            metavar: None,
            sub: None,
        }
    }

    pub fn help_action() -> Action {
        let mut a = Action::new(Kind::Help);
        a.option_strings = vec!["-h".into(), "--help".into()];
        a.default = Default::Suppress;
        a.nargs = Nargs::Zero;
        a.help = Some("show this help message and exit".into());
        a
    }

    pub fn version(option: &str, version: &str) -> Action {
        let mut a = Action::new(Kind::Version(version.into()));
        a.option_strings = vec![option.into()];
        a.default = Default::Suppress;
        a.nargs = Nargs::Zero;
        a.help = Some("show program's version number and exit".into());
        a
    }

    /// add_argument(*names): a positional (a name without "-") or an option
    /// (its dest the first long name, "-" made "_").
    pub fn arg(names: &[&str]) -> Action {
        let mut a = Action::new(Kind::Store);
        if names.len() == 1 && !names[0].starts_with('-') {
            a.dest = Some(names[0].to_string());
            a.required = true;
        } else {
            a.option_strings = names.iter().map(|s| s.to_string()).collect();
            let long = names.iter().find(|n| n.starts_with("--")).unwrap_or(&names[0]);
            a.dest = Some(long.trim_start_matches('-').replace('-', "_"));
        }
        a
    }

    pub fn store_true(mut self) -> Action {
        self.kind = Kind::StoreTrue;
        self.nargs = Nargs::Zero;
        if self.default == Default::Value(Json::Null) {
            self.default = Default::Value(Json::Bool(false));
        }
        self
    }
    pub fn append(mut self) -> Action {
        self.kind = Kind::Append;
        self
    }
    pub fn help(mut self, h: &str) -> Action {
        self.help = Some(h.into());
        self
    }
    pub fn metavar(mut self, m: &str) -> Action {
        self.metavar = Some(m.into());
        self
    }
    pub fn choices(mut self, c: &[&str]) -> Action {
        self.choices = Some(c.iter().map(|s| s.to_string()).collect());
        self
    }
    pub fn default(mut self, v: Json) -> Action {
        self.default = Default::Value(v);
        self
    }
    pub fn suppress(mut self) -> Action {
        self.default = Default::Suppress;
        self
    }
    pub fn required(mut self) -> Action {
        self.required = true;
        self
    }
    pub fn ty(mut self, t: Type) -> Action {
        self.ty = Some(t);
        self
    }
    /// nargs="?" (a positional so is not required)
    pub fn optional(mut self) -> Action {
        self.nargs = Nargs::Optional;
        self.required = false;
        self
    }
    pub fn one_or_more(mut self) -> Action {
        self.nargs = Nargs::OneOrMore;
        self
    }

    /// add_subparsers(dest=..., metavar=...) with required = True
    pub fn subparsers(dest: &str, metavar: &str) -> Action {
        let mut a = Action::new(Kind::Parsers);
        a.dest = Some(dest.into());
        a.metavar = Some(metavar.into());
        a.nargs = Nargs::Parser;
        a.required = true;
        a.sub = Some(SubParsers {
            parsers: vec![],
            choices_actions: vec![],
        });
        a
    }

    fn is_optional(&self) -> bool {
        !self.option_strings.is_empty()
    }

    fn choice_names(&self) -> Option<Vec<String>> {
        if let Some(s) = &self.sub {
            return Some(s.parsers.iter().map(|(n, _)| n.clone()).collect());
        }
        self.choices.clone()
    }
}

impl Parser {
    /// ArgumentParser(prog, parents=[common]): -h first, then the parents' options.
    pub fn new(prog: &str, parents: Vec<Action>) -> Parser {
        let mut actions = vec![Action::help_action()];
        actions.extend(parents);
        Parser {
            prog: prog.into(),
            description: None,
            actions,
            defaults: vec![],
        }
    }

    pub fn add(&mut self, a: Action) -> &mut Parser {
        self.actions.push(a);
        self
    }

    /// sub.add_parser(name, help=..., parents=...) on the Parsers action `i`
    pub fn add_parser(&mut self, name: &str, help: Option<&str>, parents: Vec<Action>) -> &mut Parser {
        let prefix = self.prog.clone();
        let a = self.actions.iter_mut().find(|a| a.kind == Kind::Parsers).expect("no sub-commands");
        let sub = a.sub.as_mut().unwrap();
        if let Some(h) = help {
            sub.choices_actions.push((name.into(), h.into()));
        }
        sub.parsers.push((name.into(), Parser::new(&format!("{prefix} {name}"), parents)));
        &mut sub.parsers.last_mut().unwrap().1
    }

    pub fn set_default(&mut self, k: &str, v: Json) {
        crate::json::set(&mut self.defaults, k, v);
    }

    /// The sub-command parser `name` of this parser.
    pub fn sub(&self, name: &str) -> Option<&Parser> {
        self.actions
            .iter()
            .find_map(|a| a.sub.as_ref())
            .and_then(|s| s.parsers.iter().find(|(n, _)| n == name).map(|(_, p)| p))
    }

    /// _option_string_actions: (option string, action index) in the order added
    fn option_strings(&self) -> Vec<(&str, usize)> {
        let mut out = vec![];
        for (i, a) in self.actions.iter().enumerate() {
            for s in &a.option_strings {
                out.push((s.as_str(), i));
            }
        }
        out
    }

    fn lookup(&self, s: &str) -> Option<usize> {
        self.option_strings().into_iter().find(|(o, _)| *o == s).map(|(_, i)| i)
    }
}

// -- parsing ----------------------------------------------------------------------

type OptionTuple = (Option<usize>, String, Option<String>, Option<String>);

fn action_name(a: &Action) -> Option<String> {
    if a.is_optional() {
        Some(a.option_strings.join("/"))
    } else if let Some(m) = &a.metavar {
        Some(m.clone())
    } else {
        a.dest.clone()
    }
}

/// `^-\d+$|^-\d*\.\d+$` (\d of any script)
fn negative_number(s: &str) -> bool {
    let c: Vec<char> = s.chars().collect();
    if c.first() != Some(&'-') {
        return false;
    }
    let digit = |x: &char| unicode::decimal(*x).is_some();
    let rest = &c[1..];
    if !rest.is_empty() && rest.iter().all(digit) {
        return true;
    }
    match rest.iter().position(|x| *x == '.') {
        Some(p) => rest[..p].iter().all(digit) && p + 1 < rest.len() && rest[p + 1..].iter().all(digit),
        None => false,
    }
}

/// One group of a nargs pattern: (characters, least, most) items.
type Item = (&'static str, usize, usize);

const MANY: usize = usize::MAX;

fn nargs_pattern(a: &Action, flavor: Flavor) -> Vec<Item> {
    let option = a.is_optional();
    // (an option's pattern has no "-": it takes no "--" among its values)
    match (a.nargs, option) {
        (Nargs::One, true) => vec![("A", 1, 1)],
        (Nargs::One, false) => vec![("-", 0, MANY), ("A", 1, 1), ("-", 0, MANY)],
        (Nargs::Optional, true) => vec![("A", 0, 1)],
        (Nargs::Optional, false) => vec![("-", 0, MANY), ("A", 0, 1), ("-", 0, MANY)],
        (Nargs::OneOrMore, true) => vec![("A", 1, 1), ("A", 0, MANY)],
        (Nargs::OneOrMore, false) => vec![("-", 0, MANY), ("A", 1, 1), ("A-", 0, MANY)],
        (Nargs::Parser, true) => vec![("A", 1, 1), ("AO", 0, MANY)],
        (Nargs::Parser, false) => vec![("-", 0, MANY), ("A", 1, 1), ("-AO", 0, MANY)],
        (Nargs::Zero, _) => {
            let _ = flavor;
            vec![]
        }
    }
}

/// re.match of the groups' concatenated pattern against `s`: each group's
/// length, as the backtracking matcher finds them (greedy items, the first
/// way that works).
fn match_groups(groups: &[Vec<Item>], s: &[char]) -> Option<Vec<usize>> {
    fn go(groups: &[Vec<Item>], gi: usize, ii: usize, s: &[char], pos: usize, starts: &mut Vec<usize>) -> Option<usize> {
        if gi == groups.len() {
            return Some(pos);
        }
        if ii == groups[gi].len() {
            starts.push(pos);
            let r = go(groups, gi + 1, 0, s, pos, starts);
            if r.is_none() {
                starts.pop();
            }
            return r;
        }
        let (set, least, most) = groups[gi][ii];
        let mut n = 0;
        while n < most && pos + n < s.len() && set.contains(s[pos + n]) {
            n += 1;
        }
        loop {
            if n < least {
                return None;
            }
            if let Some(e) = go(groups, gi, ii + 1, s, pos + n, starts) {
                return Some(e);
            }
            if n == 0 {
                return None;
            }
            n -= 1;
        }
    }
    let mut ends = vec![];
    go(groups, 0, 0, s, 0, &mut ends)?;
    // (ends[k] is where group k ends; groups start where the one before ended)
    let mut out = vec![];
    let mut start = 0;
    for e in ends {
        out.push(e - start);
        start = e;
    }
    Some(out)
}

/// The match's end, with the groups' lengths.
fn match_end(lengths: &[usize]) -> usize {
    lengths.iter().sum()
}

impl Parser {
    fn error(&self, message: &str, ctx: &mut Ctx) -> Stop {
        let usage = self.format_usage(ctx);
        ctx.io.err.push_str(&usage);
        ctx.io.err.push_str(&format!("{}: error: {message}\n", self.prog));
        Stop(2)
    }

    /// parse_args(args): the namespace, or the exit
    pub fn parse_args(&self, args: &[String], ctx: &mut Ctx) -> Result<Namespace, Stop> {
        let mut ns = Namespace::default();
        let extras = self.parse_known_args(args, &mut ns, ctx)?;
        if !extras.is_empty() {
            return Err(self.error(&format!("unrecognized arguments: {}", extras.join(" ")), ctx));
        }
        Ok(ns)
    }

    fn parse_known_args(&self, args: &[String], ns: &mut Namespace, ctx: &mut Ctx) -> Result<Vec<String>, Stop> {
        for a in &self.actions {
            if let (Some(d), Default::Value(v)) = (&a.dest, &a.default) {
                if !ns.has(d) {
                    ns.set(d, v.clone());
                }
            }
        }
        for (k, v) in &self.defaults {
            if !ns.has(k) {
                ns.set(k, v.clone());
            }
        }
        let mut extras = match self.parse_inner(args, ns, ctx) {
            Ok(e) => e,
            Err(Fail::Arg(e)) => return Err(self.error(&e.text(), ctx)),
            Err(Fail::Stop(s)) => return Err(s),
        };
        if let Some(more) = ns.unrecognized.take() {
            extras.extend(more);
        }
        Ok(extras)
    }

    fn parse_optional(&self, arg: &str, ctx: &Ctx) -> Result<Option<Vec<OptionTuple>>, ArgError> {
        let chars: Vec<char> = arg.chars().collect();
        if chars.is_empty() || chars[0] != '-' {
            return Ok(None);
        }
        if let Some(i) = self.lookup(arg) {
            return Ok(Some(vec![(Some(i), arg.to_string(), None, None)]));
        }
        if chars.len() == 1 {
            return Ok(None);
        }
        if let Some((opt, explicit)) = arg.split_once('=') {
            if let Some(i) = self.lookup(opt) {
                return Ok(Some(vec![(Some(i), opt.to_string(), Some("=".into()), Some(explicit.to_string()))]));
            }
        }
        let tuples = self.option_tuples(arg, ctx.flavor);
        if !ctx.flavor.new_parse {
            if tuples.len() > 1 {
                let names: Vec<&str> = tuples.iter().map(|t| t.1.as_str()).collect();
                return Err(ArgError(
                    None,
                    format!("ambiguous option: {arg} could match {}", names.join(", ")),
                ));
            }
            if tuples.len() == 1 {
                return Ok(Some(tuples));
            }
        } else if !tuples.is_empty() {
            return Ok(Some(tuples));
        }
        if negative_number(arg) {
            // (no option of oncemore's looks like a negative number)
            return Ok(None);
        }
        if arg.contains(' ') {
            return Ok(None);
        }
        Ok(Some(vec![(None, arg.to_string(), None, None)]))
    }

    fn option_tuples(&self, arg: &str, flavor: Flavor) -> Vec<OptionTuple> {
        let mut out = vec![];
        let chars: Vec<char> = arg.chars().collect();
        if chars[1] == '-' {
            let (prefix, sep, explicit) = match arg.split_once('=') {
                Some((p, e)) => (p, Some("=".to_string()), Some(e.to_string())),
                None => (arg, None, None),
            };
            for (o, i) in self.option_strings() {
                if o.starts_with(prefix) {
                    out.push((Some(i), o.to_string(), sep.clone(), explicit.clone()));
                }
            }
        } else {
            let (prefix, sep, explicit) = if flavor.new_parse {
                match arg.split_once('=') {
                    Some((p, e)) => (p.to_string(), Some("=".to_string()), Some(e.to_string())),
                    None => (arg.to_string(), None, None),
                }
            } else {
                (arg.to_string(), None, None)
            };
            let short: String = chars[..2].iter().collect();
            let short_explicit: String = chars[2..].iter().collect();
            for (o, i) in self.option_strings() {
                if o == short {
                    out.push((Some(i), o.to_string(), Some(String::new()), Some(short_explicit.clone())));
                } else if o.starts_with(prefix.as_str()) {
                    out.push((Some(i), o.to_string(), sep.clone(), explicit.clone()));
                }
            }
        }
        out
    }

    fn match_argument(&self, a: &Action, pattern: &[char]) -> Result<usize, ArgError> {
        match match_groups(&[nargs_pattern(a, Flavor::default_flavor())], pattern) {
            Some(g) => Ok(g[0]),
            None => {
                let msg = match a.nargs {
                    Nargs::One => "expected one argument",
                    Nargs::Optional => "expected at most one argument",
                    Nargs::OneOrMore => "expected at least one argument",
                    Nargs::Zero => "expected 0 arguments",
                    Nargs::Parser => "expected A... argument",
                };
                Err(ArgError(action_name(a), msg.into()))
            }
        }
    }

    fn match_partial(&self, positionals: &[usize], pattern: &[char], flavor: Flavor) -> Vec<usize> {
        for i in (1..=positionals.len()).rev() {
            let groups: Vec<Vec<Item>> =
                positionals[..i].iter().map(|k| nargs_pattern(&self.actions[*k], flavor)).collect();
            if let Some(mut result) = match_groups(&groups, pattern) {
                if flavor.new_parse {
                    let end = match_end(&result);
                    if end < pattern.len() && pattern[end] == 'O' {
                        while result.last() == Some(&0) {
                            result.pop();
                        }
                    }
                }
                return result;
            }
        }
        vec![]
    }

    fn get_value(&self, a: &Action, s: &str) -> Result<Json, ArgError> {
        match &a.ty {
            None => Ok(Json::str(s)),
            Some(t) => match (t.call)(s) {
                Ok(v) => Ok(v),
                Err(TypeFail::ArgumentType(m)) => Err(ArgError(action_name(a), m)),
                Err(TypeFail::Value) => Err(ArgError(
                    action_name(a),
                    format!("invalid {} value: {}", t.name, py::repr_str(s)),
                )),
            },
        }
    }

    fn check_value(&self, a: &Action, v: &Json, flavor: Flavor) -> Result<(), ArgError> {
        if let Some(choices) = a.choice_names() {
            let s = v.to_str();
            if !choices.contains(&s) || !matches!(v, Json::Str(_)) {
                let listed: Vec<String> = choices
                    .iter()
                    .map(|c| if flavor.plain_choices { c.clone() } else { py::repr_str(c) })
                    .collect();
                return Err(ArgError(
                    action_name(a),
                    format!("invalid choice: {} (choose from {})", py::repr_str(&s), listed.join(", ")),
                ));
            }
        }
        Ok(())
    }

    /// _get_values: the value the action stores
    fn get_values(&self, a: &Action, strings: &[String], flavor: Flavor) -> Result<Json, ArgError> {
        let mut strings: Vec<String> = strings.to_vec();
        if !flavor.new_parse && !a.is_optional() && a.nargs != Nargs::Parser {
            if let Some(p) = strings.iter().position(|s| s == "--") {
                strings.remove(p);
            }
        }
        if strings.is_empty() && a.nargs == Nargs::Optional {
            let v = if a.is_optional() {
                Json::Null
            } else {
                match &a.default {
                    Default::Value(v) => v.clone(),
                    Default::Suppress => Json::Null,
                }
            };
            if let Json::Str(s) = &v {
                let v = self.get_value(a, s)?;
                self.check_value(a, &v, flavor)?;
                return Ok(v);
            }
            return Ok(v);
        }
        if strings.len() == 1 && matches!(a.nargs, Nargs::One | Nargs::Optional) {
            let v = self.get_value(a, &strings[0])?;
            self.check_value(a, &v, flavor)?;
            return Ok(v);
        }
        if a.nargs == Nargs::Parser {
            let vals = strings
                .iter()
                .map(|s| self.get_value(a, s))
                .collect::<Result<Vec<_>, _>>()?;
            self.check_value(a, &vals[0], flavor)?;
            return Ok(Json::Arr(vals));
        }
        let vals = strings
            .iter()
            .map(|s| self.get_value(a, s))
            .collect::<Result<Vec<_>, _>>()?;
        for v in &vals {
            self.check_value(a, v, flavor)?;
        }
        Ok(Json::Arr(vals))
    }

    fn take_action(&self, i: usize, strings: &[String], ns: &mut Namespace, ctx: &mut Ctx) -> Result<(), Fail> {
        let a = &self.actions[i];
        let values = self.get_values(a, strings, ctx.flavor)?;
        let dest = a.dest.clone().unwrap_or_default();
        match &a.kind {
            Kind::Store => ns.set(&dest, values),
            Kind::StoreTrue => ns.set(&dest, Json::Bool(true)),
            Kind::Append => {
                let mut items = match ns.get(&dest) {
                    Some(Json::Arr(v)) => v.clone(),
                    _ => vec![],
                };
                items.push(values);
                ns.set(&dest, Json::Arr(items));
            }
            Kind::Help => {
                let h = self.format_help(ctx);
                ctx.io.out.push_str(&h);
                return Err(Fail::Stop(Stop(0)));
            }
            Kind::Version(v) => {
                let mut f = Formatter::new(&self.prog, ctx);
                let text = f.format_text(v);
                ctx.io.out.push_str(&finish(&text));
                return Err(Fail::Stop(Stop(0)));
            }
            Kind::Parsers => {
                let vals = match values {
                    Json::Arr(v) => v,
                    _ => vec![],
                };
                let name = vals[0].to_str();
                ns.set(&dest, Json::Str(name.clone()));
                let sub = a.sub.as_ref().unwrap();
                let parser = match sub.parsers.iter().find(|(n, _)| *n == name) {
                    Some((_, p)) => p,
                    None => {
                        let names: Vec<&str> = sub.parsers.iter().map(|(n, _)| n.as_str()).collect();
                        return Err(Fail::Arg(ArgError(
                            action_name(a),
                            format!("unknown parser {} (choices: {})", py::repr_str(&name), names.join(", ")),
                        )));
                    }
                };
                let rest: Vec<String> = vals[1..].iter().map(Json::to_str).collect();
                let mut subns = Namespace::default();
                let extras = parser.parse_known_args(&rest, &mut subns, ctx)?;
                for (k, v) in subns.items {
                    ns.set(&k, v);
                }
                if !extras.is_empty() {
                    ns.unrecognized.get_or_insert_with(Vec::new).extend(extras);
                }
            }
        }
        Ok(())
    }

    fn parse_inner(&self, args: &[String], ns: &mut Namespace, ctx: &mut Ctx) -> Result<Vec<String>, Fail> {
        // the pattern: O an option, A an argument, - the "--"
        let mut options: Vec<(usize, Vec<OptionTuple>)> = vec![];
        let mut pattern: Vec<char> = vec![];
        let mut iter = args.iter().enumerate();
        while let Some((i, a)) = iter.next() {
            if a == "--" {
                pattern.push('-');
                for _ in iter.by_ref() {
                    pattern.push('A');
                }
                break;
            }
            match self.parse_optional(a, ctx)? {
                None => pattern.push('A'),
                Some(t) => {
                    options.push((i, t));
                    pattern.push('O');
                }
            }
        }
        let option_at = |i: usize| options.iter().find(|(k, _)| *k == i).map(|(_, t)| t.clone());
        let max_option = options.iter().map(|(i, _)| *i as i64).max().unwrap_or(-1);

        let mut seen: Vec<usize> = vec![];
        let mut extras: Vec<String> = vec![];
        let mut positionals: Vec<usize> =
            (0..self.actions.len()).filter(|i| !self.actions[*i].is_optional()).collect();

        let mut start: i64 = 0;
        while start <= max_option {
            let next = (start..=max_option).find(|i| option_at(*i as usize).is_some()).unwrap_or(max_option + 1);
            if start != next {
                let end = self.consume_positionals(start as usize, args, &pattern, &mut positionals, &mut seen, ns, ctx)?;
                if end as i64 > start {
                    start = end as i64;
                    continue;
                }
                start = end as i64;
            }
            if option_at(start as usize).is_none() {
                extras.extend(args[start as usize..next as usize].iter().cloned());
                start = next;
            }
            start = self.consume_optional(start as usize, args, &pattern, option_at(start as usize).unwrap(), &mut extras, &mut seen, ns, ctx)? as i64;
        }
        let stop = self.consume_positionals(start as usize, args, &pattern, &mut positionals, &mut seen, ns, ctx)?;
        extras.extend(args[stop..].iter().cloned());

        let mut required = vec![];
        for (i, a) in self.actions.iter().enumerate() {
            if seen.contains(&i) {
                continue;
            }
            if a.required {
                required.push(action_name(a).unwrap_or_default());
            } else if let (Default::Value(Json::Str(d)), Some(dest)) = (&a.default, &a.dest) {
                // (a default given as a str is converted, when it is still there)
                if ns.get(dest) == Some(&Json::Str(d.clone())) && a.ty.is_some() {
                    let v = self.get_value(a, d)?;
                    ns.set(dest, v);
                }
            }
        }
        if !required.is_empty() {
            return Err(Fail::Arg(ArgError(
                None,
                format!("the following arguments are required: {}", required.join(", ")),
            )));
        }
        Ok(extras)
    }

    #[allow(clippy::too_many_arguments)]
    fn consume_positionals(
        &self,
        start: usize,
        args: &[String],
        pattern: &[char],
        positionals: &mut Vec<usize>,
        seen: &mut Vec<usize>,
        ns: &mut Namespace,
        ctx: &mut Ctx,
    ) -> Result<usize, Fail> {
        let flavor = ctx.flavor;
        let counts = self.match_partial(positionals, &pattern[start.min(pattern.len())..], flavor);
        let mut at = start;
        let taken: Vec<usize> = positionals.iter().copied().take(counts.len()).collect();
        for (k, count) in taken.iter().zip(&counts) {
            let a = &self.actions[*k];
            let mut strings: Vec<String> = args[at..at + count].to_vec();
            if flavor.new_parse {
                if a.nargs == Nargs::Parser {
                    if pattern.get(at) == Some(&'-') {
                        strings.remove(0);
                    }
                } else if pattern[at..at + count].contains(&'-') {
                    if let Some(p) = strings.iter().position(|s| s == "--") {
                        strings.remove(p);
                    }
                }
            }
            at += count;
            seen.push(*k);
            self.take_action(*k, &strings, ns, ctx)?;
        }
        positionals.drain(..counts.len());
        Ok(at)
    }

    #[allow(clippy::too_many_arguments)]
    fn consume_optional(
        &self,
        start: usize,
        args: &[String],
        pattern: &[char],
        tuples: Vec<OptionTuple>,
        extras: &mut Vec<String>,
        seen: &mut Vec<usize>,
        ns: &mut Namespace,
        ctx: &mut Ctx,
    ) -> Result<usize, Fail> {
        if tuples.len() > 1 {
            let names: Vec<&str> = tuples.iter().map(|t| t.1.as_str()).collect();
            return Err(Fail::Arg(ArgError(
                None,
                format!("ambiguous option: {} could match {}", args[start], names.join(", ")),
            )));
        }
        let (mut action, mut option_string, mut sep, mut explicit) = tuples.into_iter().next().unwrap();
        let mut todo: Vec<(usize, Vec<String>)> = vec![];
        let stop;
        loop {
            let Some(ai) = action else {
                extras.push(args[start].clone());
                return Ok(start + 1);
            };
            let a = &self.actions[ai];
            if let Some(exp) = explicit.clone() {
                let count = self.match_argument(a, &['A'])?;
                let second: Option<char> = option_string.chars().nth(1);
                if count == 0 && second != Some('-') && !exp.is_empty() {
                    if sep.as_deref().is_some_and(|s| !s.is_empty()) || exp.starts_with('-') {
                        return Err(Fail::Arg(ArgError(
                            action_name(a),
                            format!("ignored explicit argument {}", py::repr_str(&exp)),
                        )));
                    }
                    todo.push((ai, vec![]));
                    let first = option_string.chars().next().unwrap();
                    let mut e = exp.chars();
                    let c = e.next().unwrap();
                    option_string = format!("{first}{c}");
                    if let Some(next) = self.lookup(&option_string) {
                        action = Some(next);
                        let tail: String = e.collect();
                        if tail.is_empty() {
                            sep = None;
                            explicit = None;
                        } else if let Some(t) = tail.strip_prefix('=') {
                            sep = Some("=".into());
                            explicit = Some(t.to_string());
                        } else {
                            sep = Some(String::new());
                            explicit = Some(tail);
                        }
                    } else {
                        extras.push(format!("{first}{exp}"));
                        stop = start + 1;
                        break;
                    }
                } else if count == 1 {
                    stop = start + 1;
                    todo.push((ai, vec![exp]));
                    break;
                } else {
                    return Err(Fail::Arg(ArgError(
                        action_name(a),
                        format!("ignored explicit argument {}", py::repr_str(&exp)),
                    )));
                }
            } else {
                let from = start + 1;
                let count = self.match_argument(a, &pattern[from.min(pattern.len())..])?;
                stop = from + count;
                todo.push((ai, args[from..stop].to_vec()));
                break;
            }
        }
        for (ai, strings) in todo {
            seen.push(ai);
            self.take_action(ai, &strings, ns, ctx)?;
        }
        Ok(stop)
    }
}

// -- help -------------------------------------------------------------------------

/// format_help's last steps: "\n\n\n+" made "\n\n", the ends' newlines
/// taken off and one put back.
fn finish(text: &str) -> String {
    let mut s = String::new();
    let mut nl = 0;
    for c in text.chars() {
        if c == '\n' {
            nl += 1;
            continue;
        }
        if nl > 0 {
            s.push_str(if nl >= 2 { "\n\n" } else { "\n" });
            nl = 0;
        }
        s.push(c);
    }
    if nl > 0 {
        s.push_str(if nl >= 2 { "\n\n" } else { "\n" });
    }
    let t = s.trim_matches('\n');
    if t.is_empty() {
        return String::new();
    }
    format!("{t}\n")
}

/// re.sub(r'\s+', ' ', text, flags=re.ASCII).strip()
fn squeeze(text: &str) -> String {
    let mut out = String::new();
    let mut in_ws = false;
    for c in text.chars() {
        if matches!(c, ' ' | '\t' | '\n' | '\r' | '\x0b' | '\x0c') {
            if !in_ws {
                out.push(' ');
            }
            in_ws = true;
        } else {
            out.push(c);
            in_ws = false;
        }
    }
    unicode::strip(&out).to_string()
}

fn len(s: &str) -> i64 {
    s.chars().count() as i64
}

fn pad(n: i64) -> String {
    " ".repeat(n.max(0) as usize)
}

struct Formatter {
    prog: String,
    width: i64,
    max_help_position: i64,
    indent: i64,
    action_max_length: i64,
    flavor: Flavor,
}

/// A line of help: an action, or a sub-command's (name, help) under one.
enum Entry<'a> {
    Action(&'a Action),
    Choice(&'a str, &'a str),
}

impl Formatter {
    fn new(prog: &str, ctx: &Ctx) -> Formatter {
        let width = ctx.columns - 2;
        Formatter {
            prog: prog.into(),
            width,
            max_help_position: 24.min((width - 20).max(4)),
            indent: 0,
            action_max_length: 0,
            flavor: ctx.flavor,
        }
    }

    fn metavar(&self, a: &Action, default: &str) -> String {
        if let Some(m) = &a.metavar {
            m.clone()
        } else if let Some(c) = a.choice_names() {
            format!("{{{}}}", c.join(","))
        } else {
            default.to_string()
        }
    }

    fn format_args(&self, a: &Action, default: &str) -> String {
        let m = self.metavar(a, default);
        match a.nargs {
            Nargs::One => m,
            Nargs::Optional => format!("[{m}]"),
            Nargs::OneOrMore => format!("{m} [{m} ...]"),
            Nargs::Parser => format!("{m} ..."),
            Nargs::Zero => String::new(),
        }
    }

    fn default_optional(a: &Action) -> String {
        a.dest.clone().unwrap_or_default().to_uppercase()
    }

    fn invocation(&self, e: &Entry) -> String {
        match e {
            Entry::Choice(name, _) => name.to_string(),
            Entry::Action(a) => {
                if !a.is_optional() {
                    return self.metavar(a, a.dest.as_deref().unwrap_or(""));
                }
                if a.nargs == Nargs::Zero {
                    return a.option_strings.join(", ");
                }
                let args = self.format_args(a, &Formatter::default_optional(a));
                if self.flavor.v313 {
                    format!("{} {args}", a.option_strings.join(", "))
                } else {
                    a.option_strings.iter().map(|o| format!("{o} {args}")).collect::<Vec<_>>().join(", ")
                }
            }
        }
    }

    fn add_argument(&mut self, a: &Action) {
        let mut lengths = vec![len(&self.invocation(&Entry::Action(a))) + self.indent];
        if let Some(sub) = &a.sub {
            self.indent += 2;
            for (n, h) in &sub.choices_actions {
                lengths.push(len(&self.invocation(&Entry::Choice(n, h))) + self.indent);
            }
            self.indent -= 2;
        }
        self.action_max_length = self.action_max_length.max(*lengths.iter().max().unwrap());
    }

    fn format_text(&mut self, text: &str) -> String {
        let width = (self.width - self.indent).max(11);
        let indent = pad(self.indent);
        format!("{}\n\n", textwrap::fill(&squeeze(text), width, &indent, self.flavor.wrap_keeps_space))
    }

    fn format_action(&mut self, e: &Entry) -> String {
        let help_position = (self.action_max_length + 2).min(self.max_help_position);
        let help_width = (self.width - help_position).max(11);
        let action_width = help_position - self.indent - 2;
        let header = self.invocation(e);
        let help: Option<&str> = match e {
            Entry::Action(a) => a.help.as_deref(),
            Entry::Choice(_, h) => Some(h),
        };
        let mut out = String::new();
        let mut indent_first = 0;
        let has_help = help.is_some_and(|h| !h.is_empty());
        if !has_help {
            out.push_str(&format!("{}{header}\n", pad(self.indent)));
        } else if len(&header) <= action_width {
            let w = action_width as usize;
            out.push_str(&format!("{}{header:<w$}  ", pad(self.indent)));
        } else {
            out.push_str(&format!("{}{header}\n", pad(self.indent)));
            indent_first = help_position;
        }
        let h = help.unwrap_or("");
        if has_help && !unicode::strip(h).is_empty() {
            let lines = textwrap::wrap(&squeeze(h), help_width, self.flavor.wrap_keeps_space);
            if let Some(first) = lines.first() {
                out.push_str(&format!("{}{first}\n", pad(indent_first)));
            }
            for l in lines.iter().skip(1) {
                out.push_str(&format!("{}{l}\n", pad(help_position)));
            }
        } else if !out.ends_with('\n') {
            out.push('\n');
        }
        if let Entry::Action(a) = e {
            if let Some(sub) = &a.sub {
                self.indent += 2;
                for (n, h) in &sub.choices_actions {
                    let s = self.format_action(&Entry::Choice(n, h));
                    out.push_str(&s);
                }
                self.indent -= 2;
            }
        }
        out
    }

    /// The usage's parts: each action's, in the order given.
    fn usage_parts(&self, actions: &[&Action]) -> Vec<String> {
        actions
            .iter()
            .map(|a| {
                if !a.is_optional() {
                    self.format_args(a, a.dest.as_deref().unwrap_or(""))
                } else {
                    let part = if a.nargs == Nargs::Zero {
                        a.option_strings[0].clone()
                    } else {
                        format!("{} {}", a.option_strings[0], self.format_args(a, &Formatter::default_optional(a)))
                    };
                    if a.required {
                        part
                    } else {
                        format!("[{part}]")
                    }
                }
            })
            .collect()
    }

    fn format_usage(&self, parser: &Parser) -> String {
        let prefix = "usage: ";
        let prog = self.prog.clone();
        let optionals: Vec<&Action> = parser.actions.iter().filter(|a| a.is_optional()).collect();
        let positionals: Vec<&Action> = parser.actions.iter().filter(|a| !a.is_optional()).collect();
        let mut all = optionals.clone();
        all.extend(&positionals);
        let action_usage = self.usage_parts(&all).join(" ");
        let mut usage = if action_usage.is_empty() { prog.clone() } else { format!("{prog} {action_usage}") };
        let text_width = self.width - self.indent;
        if len(prefix) + len(&usage) > text_width {
            let (opt_parts, pos_parts) = if self.flavor.v313 {
                (self.usage_parts(&optionals), self.usage_parts(&positionals))
            } else {
                (
                    usage_split(&self.usage_parts(&optionals).join(" ")),
                    usage_split(&self.usage_parts(&positionals).join(" ")),
                )
            };
            let get_lines = |parts: &[String], indent: &str, prefix: Option<&str>| -> Vec<String> {
                let mut lines: Vec<String> = vec![];
                let mut line: Vec<&str> = vec![];
                let indent_length = len(indent);
                let mut line_len = match prefix {
                    Some(p) => len(p) - 1,
                    None => indent_length - 1,
                };
                for part in parts {
                    if line_len + 1 + len(part) > text_width && !line.is_empty() {
                        lines.push(format!("{indent}{}", line.join(" ")));
                        line.clear();
                        line_len = indent_length - 1;
                    }
                    line.push(part);
                    line_len += len(part) + 1;
                }
                if !line.is_empty() {
                    lines.push(format!("{indent}{}", line.join(" ")));
                }
                if prefix.is_some() {
                    lines[0] = lines[0].chars().skip(indent_length as usize).collect();
                }
                lines
            };
            let lines: Vec<String> = if (len(prefix) + len(&prog)) as f64 <= 0.75 * text_width as f64 {
                let indent = pad(len(prefix) + len(&prog) + 1);
                if !opt_parts.is_empty() {
                    let mut first = vec![prog.clone()];
                    first.extend(opt_parts.iter().cloned());
                    let mut l = get_lines(&first, &indent, Some(prefix));
                    l.extend(get_lines(&pos_parts, &indent, None));
                    l
                } else if !pos_parts.is_empty() {
                    let mut first = vec![prog.clone()];
                    first.extend(pos_parts.iter().cloned());
                    get_lines(&first, &indent, Some(prefix))
                } else {
                    vec![prog.clone()]
                }
            } else {
                let indent = pad(len(prefix));
                let mut parts = opt_parts.clone();
                parts.extend(pos_parts.iter().cloned());
                let mut l = get_lines(&parts, &indent, None);
                if l.len() > 1 {
                    l = get_lines(&opt_parts, &indent, None);
                    l.extend(get_lines(&pos_parts, &indent, None));
                }
                let mut out = vec![prog.clone()];
                out.extend(l);
                out
            };
            usage = lines.join("\n");
        }
        format!("{prefix}{usage}\n\n")
    }
}

/// re.findall(r'\(.*?\)+(?=\s|$)|\[.*?\]+(?=\s|$)|\S+', text): the usage
/// in parts as Python before 3.13 cuts it to wrap it.
fn usage_split(text: &str) -> Vec<String> {
    let t: Vec<char> = text.chars().collect();
    let n = t.len();
    let end_ok = |k: usize| k == n || unicode::space(t[k]) || (k + 1 == n && t[k] == '\n');
    let bracketed = |i: usize, open: char, close: char| -> Option<usize> {
        if t[i] != open {
            return None;
        }
        // (.*? lazily, then a run of closers, longest first, then the look-ahead)
        let mut j = i + 1;
        loop {
            if j > n {
                return None;
            }
            let mut k = j;
            while k < n && t[k] == close {
                k += 1;
            }
            let mut m = k;
            while m > j {
                if end_ok(m) {
                    return Some(m);
                }
                m -= 1;
            }
            if j >= n || t[j] == '\n' {
                return None;
            }
            j += 1;
        }
    };
    let mut out = vec![];
    let mut i = 0;
    while i < n {
        if let Some(e) = bracketed(i, '(', ')').or_else(|| bracketed(i, '[', ']')) {
            out.push(t[i..e].iter().collect());
            i = e;
        } else if !unicode::space(t[i]) {
            let mut j = i;
            while j < n && !unicode::space(t[j]) {
                j += 1;
            }
            out.push(t[i..j].iter().collect());
            i = j;
        } else {
            i += 1;
        }
    }
    out
}

impl Parser {
    pub fn format_usage(&self, ctx: &Ctx) -> String {
        let f = Formatter::new(&self.prog, ctx);
        finish(&format!("\n{}\n", f.format_usage(self)))
    }

    pub fn format_help(&self, ctx: &Ctx) -> String {
        let mut f = Formatter::new(&self.prog, ctx);
        let positionals: Vec<&Action> = self.actions.iter().filter(|a| !a.is_optional()).collect();
        let optionals: Vec<&Action> = self.actions.iter().filter(|a| a.is_optional()).collect();
        let sections = [("positional arguments", positionals), ("options", optionals)];
        // (the widths are taken from every action before any is written)
        f.indent += 2;
        for (_, actions) in &sections {
            for a in actions {
                f.add_argument(a);
            }
        }
        f.indent -= 2;
        let mut text = String::from("\n");
        text.push_str(&f.format_usage(self));
        if let Some(d) = &self.description {
            text.push_str(&f.format_text(d));
        }
        for (title, actions) in &sections {
            f.indent += 2;
            let mut items = String::new();
            for a in actions {
                items.push_str(&f.format_action(&Entry::Action(a)));
            }
            f.indent -= 2;
            if !items.is_empty() {
                text.push_str(&format!("\n{}{title}:\n{items}\n", pad(f.indent)));
            }
        }
        text.push('\n');
        finish(&text)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn patterns() {
        let one = vec![("-", 0, MANY), ("A", 1, 1), ("-", 0, MANY)];
        let opt = vec![("-", 0, MANY), ("A", 0, 1), ("-", 0, MANY)];
        let s: Vec<char> = "AOA".chars().collect();
        assert_eq!(match_groups(&[one.clone(), opt], &s), Some(vec![1, 0]));
        let s: Vec<char> = "-AA".chars().collect();
        assert_eq!(match_groups(&[one], &s), Some(vec![2]));
        assert!(negative_number("-5") && negative_number("-.5") && !negative_number("-1e5"));
        assert_eq!(usage_split("[-h] [--x {a,b}] p"), ["[-h]", "[--x {a,b}]", "p"]);
    }
}
