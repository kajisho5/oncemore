//! oncemore.encodepresets: a title's encode settings as a preset keeps
//! them, and a preset's settings checked against the project format
//! (DECISIONS §255). The preset library's files are not ported.

use crate::errors::{value_error, Result};
use crate::json::{self, Json};
use crate::project::parse_bitrate;
use crate::py::json_cmp;
use crate::schemalite::Validator;

pub const FORMAT: i64 = 1;
pub const KEYS: [&str; 4] = ["video_bitrate", "scan", "fit", "tone_map"];
pub const AUDIO_KEYS: [&str; 7] = [
    "codec",
    "bitrate",
    "channels",
    "passthrough",
    "lpcm_bits",
    "dither",
    "loudness",
];

fn picked(v: &Json, keys: &[&str]) -> Vec<(String, Json)> {
    keys.iter()
        .filter_map(|k| match v.get(k) {
            Some(Json::Null) | None => None,
            Some(x) => Some((k.to_string(), x.clone())),
        })
        .collect()
}

/// settings_of(title).
pub fn settings_of(title: &Json) -> Result<Json> {
    let Json::Obj(_) = title else {
        return value_error("title must be an object");
    };
    let mut out = picked(title, &KEYS);
    if let Some(audio @ Json::Obj(_)) = title.get("audio") {
        let a = picked(audio, &AUDIO_KEYS);
        if !a.is_empty() {
            out.push(("audio".into(), Json::Obj(a)));
        }
    }
    Ok(Json::Obj(out))
}

/// check(settings): the settings, or ValueError naming what is wrong.
/// `root`: the project schema.
pub fn check(settings: &Json, root: &Json) -> Result<Json> {
    let Json::Obj(items) = settings else {
        return value_error("settings must be an object");
    };
    let props = root
        .get("$defs")
        .and_then(|d| d.get("title"))
        .and_then(|t| t.get("properties"))
        .expect("the project schema has $defs.title.properties");
    let mut wrong: Vec<String> = items
        .iter()
        .map(|(k, _)| k.clone())
        .filter(|k| !KEYS.contains(&k.as_str()) && k != "audio")
        .collect();
    let empty = Json::Obj(vec![]);
    let audio = settings.get("audio").unwrap_or(&empty);
    let Json::Obj(audio_items) = audio else {
        return value_error("settings.audio must be an object");
    };
    wrong.extend(
        audio_items
            .iter()
            .filter(|(k, _)| !AUDIO_KEYS.contains(&k.as_str()))
            .map(|(k, _)| format!("audio.{k}")),
    );
    if !wrong.is_empty() {
        wrong.sort();
        return value_error(format!("not an encode setting: {}", wrong.join(", ")));
    }
    let v = Validator::new(root);
    let mut issues = vec![];
    for k in KEYS {
        if let Some(x) = settings.get(k) {
            issues.extend(v.validate_at(x, props.get(k).unwrap(), &[k])?);
        }
    }
    let audio_props = props.get("audio").and_then(|a| a.get("properties")).unwrap();
    for (k, x) in audio_items {
        issues.extend(v.validate_at(x, audio_props.get(k).unwrap(), &["audio", k])?);
    }
    if let (Some(b), true) = (settings.get("video_bitrate"), issues.is_empty()) {
        let rate = parse_bitrate(b)?;
        let lo = json_cmp(&Json::Int(1_000_000), &rate).is_some_and(|o| o.is_le());
        let hi = json_cmp(&rate, &Json::Int(8_000_000)).is_some_and(|o| o.is_le());
        if !(lo && hi) {
            issues.push(("video_bitrate".into(), "must be between 1M and 8M".into()));
        }
    }
    if !issues.is_empty() {
        let text: Vec<String> = issues.iter().map(|(p, m)| format!("{p}: {m}")).collect();
        return value_error(text.join("; "));
    }
    Ok(settings.clone())
}

/// document(name, settings).
pub fn document(name: &Json, settings: &Json) -> Json {
    let mut d = vec![];
    json::set(&mut d, "oncemore_encode_preset", Json::Int(FORMAT));
    json::set(&mut d, "name", name.clone());
    json::set(&mut d, "settings", settings.clone());
    Json::Obj(d)
}

// -- the library's files (step 4, DECISIONS §402) ---------------------------------

/// usertemplates._ID_RE.match(pid): ^[a-z0-9][a-z0-9_-]{0,63}\Z
pub fn id_ok(pid: &str) -> bool {
    let b = pid.as_bytes();
    !b.is_empty()
        && b.len() <= 64
        && (b[0].is_ascii_lowercase() || b[0].is_ascii_digit())
        && b[1..]
            .iter()
            .all(|&c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_' || c == b'-')
}

/// usertemplates._slug(name)
pub fn slug(name: &str) -> String {
    let mut lower = String::new();
    for c in name.chars() {
        crate::unicode::push_lower(c, &mut lower);
    }
    let mut s = String::new();
    let mut run = false;
    for c in lower.chars() {
        if c.is_ascii_lowercase() || c.is_ascii_digit() {
            s.push(c);
            run = false;
        } else if !run {
            s.push('_');
            run = true;
        }
    }
    let s: String = s.trim_matches('_').chars().take(40).collect();
    if s.is_empty() {
        "menu".into()
    } else {
        s
    }
}

/// library(): ONCEMORE_ENCODE_PRESETS, else encode-presets beside the
/// templates' library (macOS's Application Support, else XDG), from the
/// environment given
pub fn library(env: &dyn Fn(&str) -> Option<String>, home: &str) -> String {
    if let Some(v) = env("ONCEMORE_ENCODE_PRESETS").filter(|v| !v.is_empty()) {
        return v;
    }
    let templates = match env("ONCEMORE_TEMPLATES").filter(|v| !v.is_empty()) {
        Some(t) => t,
        // (sys.platform == "darwin": the platform this runs on, as Python decides)
        None if cfg!(target_os = "macos") => {
            crate::pypath::expanduser("~/Library/Application Support/oncemore/templates", home)
        }
        None => {
            let base = env("XDG_DATA_HOME")
                .filter(|v| !v.is_empty())
                .unwrap_or_else(|| crate::pypath::expanduser("~/.local/share", home));
            crate::pypath::join(&crate::pypath::join(&base, "oncemore"), "templates")
        }
    };
    crate::pypath::join(&crate::pypath::dirname(&templates), "encode-presets")
}

/// The library at `root`, the project schema to check settings against,
/// and which Python's json.loads words a refusal (3.13 or not).
pub struct Library<'a> {
    pub root: String,
    pub schema: &'a Json,
    pub v313: bool,
}

fn os_error<T>(e: std::io::Error) -> Result<T> {
    crate::errors::raise("OSError", e.to_string())
}

/// open(path, encoding="utf-8").read(): newlines made "\n"
fn read_text(path: &str) -> Result<std::result::Result<String, crate::errors::PyErr>> {
    let raw = match std::fs::read(path) {
        Ok(r) => r,
        Err(e) => {
            return Ok(Err(crate::errors::PyErr {
                kind: "OSError".into(),
                message: e.to_string(),
            }))
        }
    };
    let text = crate::zip::utf8(&raw)?;
    Ok(Ok(text.replace("\r\n", "\n").replace('\r', "\n")))
}

/// json.loads(text), its JSONDecodeError in Python's words
fn loads(text: &str, v313: bool) -> Result<Json> {
    match crate::pyjson::loads(text, v313)? {
        Ok(v) => Ok(v),
        Err(f) => match f.located(text) {
            Ok((msg, line, col)) => {
                let pos = match f {
                    crate::pyjson::Fail::Decode(_, p) => p,
                    _ => 0,
                };
                crate::errors::raise(
                    "JSONDecodeError",
                    format!("{msg}: line {line} column {col} (char {pos})"),
                )
            }
            Err(m) => value_error(m),
        },
    }
}

/// data.get(key) on what a file holds: AttributeError if it is no object
fn get<'j>(data: &'j Json, key: &str) -> Result<Option<&'j Json>> {
    match data {
        Json::Obj(_) => Ok(data.get(key)),
        other => crate::errors::raise(
            "AttributeError",
            format!("'{}' object has no attribute 'get'", other.class()),
        ),
    }
}

/// x or {}
fn or_empty(v: Option<&Json>) -> Json {
    match v {
        Some(x) if x.truthy() => x.clone(),
        _ => Json::Obj(vec![]),
    }
}

fn named(data: &Json, pid: &str) -> Result<Json> {
    Ok(match get(data, "name")? {
        Some(x) if x.truthy() => x.clone(),
        _ => Json::str(pid),
    })
}

/// str(x)
fn py_str(x: &Json) -> String {
    match x {
        Json::Str(s) => s.clone(),
        other => other.to_str(),
    }
}

impl Library<'_> {
    fn path(&self, pid: &str) -> Result<String> {
        if !id_ok(pid) {
            return value_error(format!("bad preset id {}", crate::py::repr_str(pid)));
        }
        Ok(crate::pypath::join(&self.root, &format!("{pid}.json")))
    }

    /// list_presets()
    pub fn list(&self) -> Result<Json> {
        let mut out = vec![];
        if !std::path::Path::new(&self.root).is_dir() {
            return Ok(Json::Arr(out));
        }
        let mut names: Vec<String> = std::fs::read_dir(&self.root)
            .or_else(os_error)?
            .filter_map(|e| e.ok().map(|e| e.file_name().to_string_lossy().into_owned()))
            .collect();
        names.sort();
        for fname in names {
            let (pid, ext) = crate::pypath::splitext(&fname);
            if ext != ".json" || !id_ok(&pid) {
                continue;
            }
            let found = (|| -> Result<(Json, Json)> {
                let text = match read_text(&crate::pypath::join(&self.root, &fname))? {
                    Ok(t) => t,
                    Err(e) => return Err(e),
                };
                let data = loads(&text, self.v313)?;
                let settings = check(&or_empty(get(&data, "settings")?), self.schema)?;
                Ok((data, settings))
            })();
            let (data, settings) = match found {
                Ok(x) => x,
                // (OSError, ValueError, AttributeError: a damaged file is not offered)
                Err(e)
                    if matches!(
                        e.kind.as_str(),
                        "OSError"
                            | "ValueError"
                            | "AttributeError"
                            | "JSONDecodeError"
                            | "UnicodeDecodeError"
                    ) =>
                {
                    continue
                }
                Err(e) => return Err(e),
            };
            out.push(Json::Obj(vec![
                ("id".into(), Json::str(&pid)),
                ("name".into(), named(&data, &pid)?),
                ("settings".into(), settings),
            ]));
        }
        Ok(Json::Arr(out))
    }

    /// save(settings, name): the new preset's id
    pub fn save(&self, settings: &Json, name: &Json) -> Result<String> {
        let settings = check(settings, self.schema)?;
        let given = if name.truthy() {
            py_str(name)
        } else {
            String::new()
        };
        let mut name: String = crate::unicode::strip(&given).chars().take(80).collect();
        if name.is_empty() {
            name = "preset".into();
        }
        std::fs::create_dir_all(&self.root).or_else(os_error)?;
        let base = slug(&name);
        let (mut pid, mut n) = (base.clone(), 1);
        while std::path::Path::new(&crate::pypath::join(&self.root, &format!("{pid}.json"))).exists() {
            n += 1;
            pid = format!("{base}_{n}");
        }
        let mut text = String::new();
        crate::presets::indented(&document(&Json::Str(name), &settings), 0, &mut text);
        std::fs::write(crate::pypath::join(&self.root, &format!("{pid}.json")), text).or_else(os_error)?;
        Ok(pid)
    }

    /// get(pid): a file that is not JSON (or not UTF-8), holds no preset or
    /// fails the check is said to be damaged (§405); a bad id is a
    /// ValueError inside the same try, so it is said the same way
    pub fn get(&self, pid: &str) -> Result<Json> {
        let damaged = |why: &str| value_error(format!("the encode preset {pid} is damaged ({why})"));
        let is_value = |e: &crate::errors::PyErr| {
            matches!(
                e.kind.as_str(),
                "ValueError" | "JSONDecodeError" | "UnicodeDecodeError"
            )
        };
        let path = match self.path(pid) {
            Ok(p) => p,
            Err(e) if is_value(&e) => return damaged("it is not JSON"),
            Err(e) => return Err(e),
        };
        let text = match read_text(&path) {
            Ok(Ok(t)) => t,
            Ok(Err(_)) => return crate::errors::raise("FileNotFoundError", path),
            Err(e) if is_value(&e) => return damaged("it is not JSON"),
            Err(e) => return Err(e),
        };
        let data = match loads(&text, self.v313) {
            Ok(d) => d,
            Err(e) if is_value(&e) => return damaged("it is not JSON"),
            Err(e) => return Err(e),
        };
        if !matches!(data, Json::Obj(_)) {
            return damaged("it holds no preset");
        }
        let settings = match check(&or_empty(get(&data, "settings")?), self.schema) {
            Ok(s) => s,
            Err(e) if e.kind == "ValueError" => return damaged(&e.message),
            Err(e) => return Err(e),
        };
        Ok(Json::Obj(vec![
            ("id".into(), Json::str(pid)),
            ("name".into(), named(&data, pid)?),
            ("settings".into(), settings),
        ]))
    }

    /// import_text(text): the id it is saved under
    pub fn import_text(&self, text: &str) -> Result<String> {
        let data = match loads(text, self.v313) {
            Ok(d) => d,
            Err(e) if matches!(e.kind.as_str(), "JSONDecodeError" | "ValueError") => {
                return value_error("not an encode preset file (it is not JSON)")
            }
            Err(e) => return Err(e),
        };
        let ok = match &data {
            Json::Obj(_) => data
                .get("oncemore_encode_preset")
                .is_some_and(|v| json_cmp_eq(v, FORMAT)),
            _ => false,
        };
        if !ok {
            return value_error("not an encode preset file");
        }
        self.save(
            &or_empty(data.get("settings")),
            data.get("name").unwrap_or(&Json::Null),
        )
    }

    /// delete(pid)
    pub fn delete(&self, pid: &str) -> Result<()> {
        let path = self.path(pid)?;
        if !std::path::Path::new(&path).is_file() {
            return crate::errors::raise("FileNotFoundError", path);
        }
        std::fs::remove_file(&path).or_else(os_error)
    }
}

/// v == 1 as Python compares (True and 1.0 are 1)
fn json_cmp_eq(v: &Json, n: i64) -> bool {
    match v {
        Json::Int(i) => *i == n,
        Json::Bool(b) => *b as i64 == n,
        Json::Float(f) => *f == n as f64,
        _ => false,
    }
}
