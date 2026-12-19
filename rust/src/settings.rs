//! oncemore.settings: what oncemore keeps on this computer, not in a
//! project (the media cache folder and its limit, the encoder's threads,
//! the lower priority, the check for updates at start, the app's own
//! preferences), read from and written to settings.json and prefs.json in
//! the config folder, with Python's faults (DECISIONS §413).
//!
//! The environment (ONCEMORE_*, HOME, XDG_CONFIG_HOME) and the platform
//! are the host's (`Env`); the files are real. Python's lock (two changes
//! made one after the other) is a process-wide mutex here too.

use std::sync::Mutex;

use crate::errors::{raise, value_error, Result};
use crate::json::{self, Json};
use crate::py;
use crate::pyos;
use crate::pypath::{self, join};
use crate::regex::Regex;

pub const CACHE_NAME: &str = ".oncemore-cache";
pub const CACHE_LIMIT_DEFAULT_GB: i64 = 50;
pub const UPDATE_EVERY: i64 = 24 * 3600;
pub const PREFS_FILE: &str = "prefs.json";
pub const PREFS_MAX: usize = 64;
pub const PREF_TEXT_MAX: usize = 200;

static LOCK: Mutex<()> = Mutex::new(());

/// What settings reads of the computer: environment variables and
/// sys.platform.
pub trait Env {
    fn getenv(&self, name: &str) -> Option<String>;
    /// sys.platform ("darwin", "linux", "win32")
    fn platform(&self) -> String;
}

/// The process's own environment.
pub struct ProcessEnv;

impl Env for ProcessEnv {
    fn getenv(&self, name: &str) -> Option<String> {
        std::env::var(name).ok()
    }

    fn platform(&self) -> String {
        if cfg!(target_os = "macos") {
            "darwin".into()
        } else if cfg!(windows) {
            "win32".into()
        } else {
            "linux".into()
        }
    }
}

thread_local! {
    /// how deep this thread is in the lock (an RLock: a change saves
    /// through save(), which takes it again)
    static HELD: std::cell::Cell<usize> = const { std::cell::Cell::new(0) };
}

fn locked<T>(f: impl FnOnce() -> T) -> T {
    let _g = if HELD.with(|h| h.get()) == 0 { Some(LOCK.lock().unwrap_or_else(|e| e.into_inner())) } else { None };
    HELD.with(|h| h.set(h.get() + 1));
    let r = f();
    HELD.with(|h| h.set(h.get() - 1));
    r
}

/// os.path.expanduser with $HOME (the cases always give it)
fn expanduser(env: &dyn Env, p: &str) -> String {
    match env.getenv("HOME") {
        Some(h) => pypath::expanduser(p, &h),
        None => p.to_string(),
    }
}

/// config_dir(): ONCEMORE_CONFIG, else the platform's place
pub fn config_dir(env: &dyn Env) -> String {
    if let Some(v) = env.getenv("ONCEMORE_CONFIG").filter(|v| !v.is_empty()) {
        return v;
    }
    if env.platform() == "darwin" {
        return expanduser(env, "~/Library/Application Support/oncemore");
    }
    let base = env
        .getenv("XDG_CONFIG_HOME")
        .filter(|v| !v.is_empty())
        .unwrap_or_else(|| expanduser(env, "~/.config"));
    join(&base, "oncemore")
}

fn path(env: &dyn Env) -> String {
    join(&config_dir(env), "settings.json")
}

/// json.load of a file: None for an OSError or a ValueError (not UTF-8,
/// not JSON).
fn read_json(p: &str) -> Option<Json> {
    let bytes = std::fs::read(p).ok()?;
    let text = String::from_utf8(bytes).ok()?;
    json::parse(&text).ok()
}

/// load(): settings.json as a dict, {} when it is not one
pub fn load(env: &dyn Env) -> Json {
    match read_json(&path(env)) {
        Some(d @ Json::Obj(_)) => d,
        _ => Json::Obj(vec![]),
    }
}

/// json.dump(v, f, indent=..., ensure_ascii=False, sort_keys=...)'s text
pub fn dump_indent(v: &Json, indent: usize, sort: bool) -> String {
    fn w(v: &Json, level: usize, indent: usize, sort: bool, out: &mut String) {
        let pad = |n: usize| " ".repeat(n * indent);
        match v {
            Json::Arr(items) if !items.is_empty() => {
                out.push('[');
                for (i, x) in items.iter().enumerate() {
                    out.push_str(if i > 0 { ",\n" } else { "\n" });
                    out.push_str(&pad(level + 1));
                    w(x, level + 1, indent, sort, out);
                }
                out.push('\n');
                out.push_str(&pad(level));
                out.push(']');
            }
            Json::Obj(items) if !items.is_empty() => {
                let mut items: Vec<&(String, Json)> = items.iter().collect();
                if sort {
                    items.sort_by(|a, b| a.0.cmp(&b.0));
                }
                out.push('{');
                for (i, (k, x)) in items.into_iter().enumerate() {
                    out.push_str(if i > 0 { ",\n" } else { "\n" });
                    out.push_str(&pad(level + 1));
                    crate::request::quote_unescaped(k, out);
                    out.push_str(": ");
                    w(x, level + 1, indent, sort, out);
                }
                out.push('\n');
                out.push_str(&pad(level));
                out.push('}');
            }
            Json::Str(s) => crate::request::quote_unescaped(s, out),
            Json::Arr(_) => out.push_str("[]"),
            Json::Obj(_) => out.push_str("{}"),
            other => out.push_str(&json::dumps(other)),
        }
    }
    let mut out = String::new();
    w(v, 0, indent, sort, &mut out);
    out
}

fn write_replace(target: &str, text: &str) -> Result<()> {
    let tmp = format!("{target}.tmp");
    pyos::write(&tmp, text.as_bytes())?;
    pyos::replace(&tmp, target)
}

/// save(data)
pub fn save(env: &dyn Env, data: &Json) -> Result<()> {
    locked(|| {
        pyos::makedirs(&config_dir(env), true)?;
        write_replace(&path(env), &dump_indent(data, 2, false))
    })
}

fn get(d: &Json, k: &str) -> Json {
    d.get(k).cloned().unwrap_or(Json::Null)
}

fn pop(d: &mut Json, k: &str) {
    if let Json::Obj(items) = d {
        items.retain(|(x, _)| x != k);
    }
}

fn put(d: &mut Json, k: &str, v: Json) {
    if let Json::Obj(items) = d {
        json::set(items, k, v);
    }
}

/// cache_folder(): ONCEMORE_CACHE, else Preferences' cache_dir, else None
/// (a value of any type, as settings.json has it)
pub fn cache_folder(env: &dyn Env) -> Json {
    if let Some(v) = env.getenv("ONCEMORE_CACHE").filter(|v| !v.is_empty()) {
        return Json::Str(v);
    }
    let v = get(&load(env), "cache_dir");
    if v.truthy() {
        v
    } else {
        Json::Null
    }
}

/// set_cache_folder(path)
pub fn set_cache_folder(env: &dyn Env, writable: &dyn Fn(&str) -> bool, path_: &Json) -> Result<()> {
    locked(|| {
        let mut data = load(env);
        if !path_.truthy() {
            pop(&mut data, "cache_dir");
        } else {
            let Json::Str(p) = path_ else {
                return raise(
                    "TypeError",
                    format!("expected str, bytes or os.PathLike object, not {}", path_.class()),
                );
            };
            let p = expanduser(env, p);
            if !pypath::isabs(&p) {
                return value_error("the media cache folder must be an absolute path");
            }
            pyos::makedirs(&p, true)?;
            if !writable(&p) {
                return value_error(format!("cannot write to {p}"));
            }
            put(&mut data, "cache_dir", Json::Str(p));
        }
        save(env, &data)
    })
}

/// _limit_gb(v): a number from 1, or 0; None for anything else
fn limit_gb(v: &Json) -> Result<Json> {
    let x = match py::float_call(v) {
        Ok(x) => x,
        Err(e) if e.kind == "TypeError" || e.kind == "ValueError" => return Ok(Json::Null),
        Err(e) => return Err(e),
    };
    if !x.is_finite() || x < 0.0 || (0.0 < x && x < 1.0) {
        return Ok(Json::Null);
    }
    if x == x.trunc() {
        py::float_to_int(x)
    } else {
        Ok(Json::Float(x))
    }
}

/// cache_limit_env(): (the limit, or None; the text when it is not one)
pub fn cache_limit_env(env: &dyn Env) -> Result<(Json, Json)> {
    let raw = match env.getenv("ONCEMORE_CACHE_LIMIT") {
        Some(r) if !crate::unicode::strip(&r).is_empty() => r,
        _ => return Ok((Json::Null, Json::Null)),
    };
    let got = limit_gb(&Json::Str(raw.clone()))?;
    Ok(if matches!(got, Json::Null) { (Json::Null, Json::Str(raw)) } else { (got, Json::Null) })
}

fn none_or_empty(v: &Json) -> bool {
    matches!(v, Json::Null) || matches!(v, Json::Str(s) if s.is_empty())
}

/// cache_limit_gb(): ONCEMORE_CACHE_LIMIT, else Preferences, else 50
pub fn cache_limit_gb(env: &dyn Env) -> Result<Json> {
    let first = cache_limit_env(env)?.0;
    for v in [first, get(&load(env), "cache_limit_gb")] {
        if !none_or_empty(&v) {
            let got = limit_gb(&v)?;
            if !matches!(got, Json::Null) {
                return Ok(got);
            }
        }
    }
    Ok(Json::Int(CACHE_LIMIT_DEFAULT_GB))
}

/// cache_limit_bytes(): the limit in bytes, or None
pub fn cache_limit_bytes(env: &dyn Env) -> Result<Json> {
    let gb = cache_limit_gb(env)?;
    if !gb.truthy() {
        return Ok(Json::Null);
    }
    py::float_to_int(py::to_float(&gb)? * 1e9)
}

/// set_cache_limit(gb)
pub fn set_cache_limit(env: &dyn Env, gb: &Json) -> Result<()> {
    locked(|| {
        let mut data = load(env);
        if matches!(gb, Json::Null) {
            pop(&mut data, "cache_limit_gb");
        } else {
            if matches!(gb, Json::Bool(_)) || matches!(limit_gb(gb)?, Json::Null) {
                return value_error("the cache limit is a number of GB from 1, or 0 for none");
            }
            put(&mut data, "cache_limit_gb", limit_gb(gb)?);
        }
        save(env, &data)
    })
}

/// int(v) of a value json.load or the environment gives, with Python's errors
fn int_call(v: &Json) -> Result<Json> {
    match v {
        Json::Str(s) => py::int_of(s),
        Json::Bool(b) => Ok(Json::Int(*b as i64)),
        Json::Int(_) | Json::Big(_) => Ok(v.clone()),
        Json::Float(x) => py::float_to_int(*x),
        other => raise(
            "TypeError",
            format!(
                "int() argument must be a string, a bytes-like object or a real number, not '{}'",
                other.class()
            ),
        ),
    }
}

fn nonneg(v: &Json) -> bool {
    match v {
        Json::Int(i) => *i >= 0,
        Json::Big(t) => !t.starts_with('-'),
        _ => false,
    }
}

/// encoder_threads(): ONCEMORE_THREADS, else Preferences, else 0
pub fn encoder_threads(env: &dyn Env) -> Result<Json> {
    let first = env.getenv("ONCEMORE_THREADS").map(Json::Str).unwrap_or(Json::Null);
    for v in [first, get(&load(env), "encoder_threads")] {
        if none_or_empty(&v) {
            continue;
        }
        let n = match int_call(&v) {
            Ok(n) => n,
            Err(e) if e.kind == "TypeError" || e.kind == "ValueError" => continue,
            Err(e) => return Err(e),
        };
        if nonneg(&n) {
            return Ok(n);
        }
    }
    Ok(Json::Int(0))
}

/// set_encoder_threads(n)
pub fn set_encoder_threads(env: &dyn Env, n: &Json) -> Result<()> {
    locked(|| {
        let mut data = load(env);
        // (n in (None, 0): 0, 0.0 and False too)
        let zero = matches!(n, Json::Null) || matches!(n, Json::Int(0) | Json::Bool(false)) || matches!(n, Json::Float(x) if *x == 0.0);
        if zero {
            pop(&mut data, "encoder_threads");
        } else {
            let ok = match n {
                Json::Int(i) => *i >= 1,
                Json::Big(t) => !t.starts_with('-'),
                _ => false,
            };
            if !ok {
                return value_error("encoder threads is a whole number from 1, or 0 for no limit");
            }
            put(&mut data, "encoder_threads", n.clone());
        }
        save(env, &data)
    })
}

/// low_priority()
pub fn low_priority(env: &dyn Env) -> bool {
    matches!(get(&load(env), "low_priority"), Json::Bool(true))
}

/// set_low_priority(on)
pub fn set_low_priority(env: &dyn Env, on: &Json) -> Result<()> {
    locked(|| {
        let Json::Bool(on) = on else {
            return value_error("low_priority must be true or false");
        };
        let mut data = load(env);
        if *on {
            put(&mut data, "low_priority", Json::Bool(true));
        } else {
            pop(&mut data, "low_priority");
        }
        save(env, &data)
    })
}

/// update_at_start_env(): ONCEMORE_UPDATE_AT_START 1 or 0, else None
pub fn update_at_start_env(env: &dyn Env) -> Option<bool> {
    let raw = env.getenv("ONCEMORE_UPDATE_AT_START").unwrap_or_default();
    match crate::unicode::strip(&raw) {
        "1" => Some(true),
        "0" => Some(false),
        _ => None,
    }
}

/// update_at_start(): True or False once answered, None before
pub fn update_at_start(env: &dyn Env) -> Option<bool> {
    if let Some(v) = update_at_start_env(env) {
        return Some(v);
    }
    match get(&load(env), "update_at_start") {
        Json::Bool(b) => Some(b),
        _ => None,
    }
}

pub fn set_update_at_start(env: &dyn Env, on: &Json) -> Result<()> {
    locked(|| {
        let Json::Bool(_) = on else {
            return value_error("update_at_start must be true or false");
        };
        let mut data = load(env);
        put(&mut data, "update_at_start", on.clone());
        save(env, &data)
    })
}

/// update_last_check(): the time of the last check at start, or None.
/// (math.isfinite of an int too large for a float raises OverflowError,
/// as in Python.)
pub fn update_last_check(env: &dyn Env) -> Result<Option<f64>> {
    let v = get(&load(env), "update_last_check");
    match v {
        Json::Int(_) | Json::Big(_) | Json::Float(_) => {
            if py::isfinite(&v)? {
                Ok(Some(py::to_float(&v)?))
            } else {
                Ok(None)
            }
        }
        _ => Ok(None),
    }
}

/// update_check_due(now)
pub fn update_check_due(env: &dyn Env, now: f64) -> Result<bool> {
    if update_at_start(env) != Some(true) {
        return Ok(false);
    }
    let last = update_last_check(env)?;
    Ok(match last {
        None => true,
        Some(last) => {
            let d = now - last;
            !(0.0 <= d && d < UPDATE_EVERY as f64)
        }
    })
}

/// note_update_check(now)
pub fn note_update_check(env: &dyn Env, now: &Json) -> Result<()> {
    locked(|| {
        let mut data = load(env);
        put(&mut data, "update_last_check", Json::Float(py::float_call(now)?));
        save(env, &data)
    })
}

fn version_re() -> Regex {
    Regex::new(r"\d+(\.\d+){0,2}").unwrap()
}

/// update_skipped(): the version the person chose to skip, or None
pub fn update_skipped(env: &dyn Env) -> Option<String> {
    match get(&load(env), "update_skip") {
        Json::Str(s) if version_re().fullmatch(&s) => Some(s),
        _ => None,
    }
}

pub fn set_update_skipped(env: &dyn Env, version: &Json) -> Result<()> {
    locked(|| {
        let mut data = load(env);
        match version {
            Json::Null => pop(&mut data, "update_skip"),
            Json::Str(s) if version_re().fullmatch(s) => put(&mut data, "update_skip", version.clone()),
            _ => return value_error("skip takes a version such as 1.7.0"),
        }
        save(env, &data)
    })
}

/// cache_dir(base_dir): the media cache of the project in `base_dir`
pub fn cache_dir(env: &dyn Env, base_dir: &str) -> Result<String> {
    match cache_folder(env) {
        Json::Null => Ok(join(base_dir, CACHE_NAME)),
        Json::Str(root) => Ok(crate::clips::cache_dir(base_dir, Some(&root))),
        other => raise("TypeError", format!("expected str, bytes or os.PathLike object, not {}", other.class())),
    }
}

// -- the app's preferences ---------------------------------------------------

fn prefs_path(env: &dyn Env) -> String {
    join(&config_dir(env), PREFS_FILE)
}

/// PREF_KEY_RE: ^[a-z][a-z0-9_.-]{0,39}$ (re.match: a last "\n" is allowed)
pub fn pref_key_ok(k: &str) -> bool {
    let k = k.strip_suffix('\n').unwrap_or(k);
    let c: Vec<char> = k.chars().collect();
    !c.is_empty()
        && c.len() <= 40
        && c[0].is_ascii_lowercase()
        && c[1..].iter().all(|&x| x.is_ascii_lowercase() || x.is_ascii_digit() || matches!(x, '_' | '.' | '-'))
}

pub fn pref_value_ok(v: &Json) -> bool {
    match v {
        Json::Bool(_) | Json::Null => true,
        Json::Int(i) => i.unsigned_abs() < 1_000_000_000,
        Json::Big(_) => false,
        Json::Float(x) => !x.is_nan() && x.abs() < 1e9,
        Json::Str(s) => s.chars().count() <= PREF_TEXT_MAX,
        _ => false,
    }
}

/// load_prefs(): the preferences whose names and values are good ones
pub fn load_prefs(env: &dyn Env) -> Json {
    match read_json(&prefs_path(env)) {
        Some(Json::Obj(items)) => {
            Json::Obj(items.into_iter().filter(|(k, v)| pref_key_ok(k) && pref_value_ok(v)).collect())
        }
        _ => Json::Obj(vec![]),
    }
}

/// update_prefs(changes): merged, written (sorted, indent 1) and returned
pub fn update_prefs(env: &dyn Env, changes: &Json) -> Result<Json> {
    locked(|| {
        let Json::Obj(changes) = changes else {
            return value_error("preferences must be an object");
        };
        let mut prefs = load_prefs(env);
        for (k, v) in changes {
            if !pref_key_ok(k) {
                let short: String = k.chars().take(40).collect();
                return value_error(format!("bad preference name: {}", py::repr_str(&short)));
            }
            if !pref_value_ok(v) {
                return value_error(format!("bad value for preference {}", py::repr_str(k)));
            }
            if matches!(v, Json::Null) {
                pop(&mut prefs, k);
            } else {
                put(&mut prefs, k, v.clone());
            }
        }
        if let Json::Obj(items) = &prefs {
            if items.len() > PREFS_MAX {
                return value_error(format!("at most {PREFS_MAX} preferences"));
            }
        }
        pyos::makedirs(&config_dir(env), true)?;
        write_replace(&prefs_path(env), &dump_indent(&prefs, 1, true))?;
        Ok(prefs)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dumps_as_json_dump() {
        let v = json::parse(r#"{"b": [1, {"x": "é"}], "a": {}}"#).unwrap();
        assert_eq!(dump_indent(&v, 1, true), "{\n \"a\": {},\n \"b\": [\n  1,\n  {\n   \"x\": \"é\"\n  }\n ]\n}");
    }

    #[test]
    fn pref_keys() {
        assert!(pref_key_ok("lang"));
        assert!(pref_key_ok("lang\n"));
        assert!(!pref_key_ok("Lang"));
        assert!(!pref_key_ok(""));
    }
}
