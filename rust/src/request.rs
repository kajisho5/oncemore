//! oncemore.request: a build request read and checked, the project it
//! makes, and its confirmation token (the request's canonical JSON and the
//! size and modification time of every file it names, SHA-256). The file
//! and the files it names are read through `build::Host`.

use crate::build::{self, Host};
use crate::errors::{raise, Result};
use crate::json::Json;
use crate::{py, pyjson, schemalite, sha256};

pub const SCHEMA: &str = "oncemore/build-request@1";
const HEADING_Y: i64 = 60;
const TEXT_Y: i64 = 120;
const TEXT_STEP: i64 = 32;
const BUTTON_Y: i64 = 230;
const BUTTON_STEP: i64 = 42;
const LEFT: i64 = 80;

/// An OncemoreError or ProjectError of the request: its class, message
/// and issues.
#[derive(Debug)]
pub struct Refused {
    pub class: &'static str,
    pub message: String,
    pub issues: Vec<Json>,
}

pub type Outcome<T> = Result<std::result::Result<T, Refused>>;

fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn int(i: i64) -> Json {
    Json::Int(i)
}

/// read_request(path): the request (checked against `schema`) and its
/// absolute path. `v313`: Python 3.13's json messages.
pub fn read_request(path: &str, schema: &Json, host: &dyn Host, v313: bool) -> Outcome<(Json, String)> {
    if !path.starts_with('/') {
        return raise("NotPorted", "a relative request path");
    }
    let path = build::normpath(path);
    if host.is_dir(&path) {
        // (open() says IsADirectoryError; §401)
        return Ok(Err(Refused {
            class: "OncemoreError",
            message: format!("{path}: is a folder, not a build request file"),
            issues: vec![],
        }));
    }
    let Some(bytes) = host.read(&path) else {
        return Ok(Err(Refused {
            class: "OncemoreError",
            message: format!("{path}: file not found"),
            issues: vec![],
        }));
    };
    let bytes = bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&bytes);
    let Ok(text) = std::str::from_utf8(bytes) else {
        // (a request is JSON, which is UTF-8; §401)
        return Ok(Err(Refused {
            class: "ProjectError",
            message: format!("{path}: not UTF-8 text; a build request is JSON written in UTF-8"),
            issues: vec![],
        }));
    };
    // (read in text mode: universal newlines)
    let text = text.replace("\r\n", "\n").replace('\r', "\n");
    let (data, long) = match pyjson::loads_long(&text, v313)? {
        Ok(v) => v,
        Err(f) => {
            return match f.located(&text) {
                Ok((msg, line, col)) => Ok(Err(Refused {
                    class: "ProjectError",
                    message: format!("{path}: invalid JSON at line {line} column {col}: {msg}"),
                    issues: vec![],
                })),
                Err(m) => raise("ValueError", m),
            }
        }
    };
    // (an integer of more digits than Python reads is named, never read: §397)
    let found = if long.is_empty() {
        schemalite::validate(&data, schema)?
    } else {
        Json::Arr(
            long.into_iter()
                .map(|(p, m)| Json::Arr(vec![Json::str(&p), Json::str(&m)]))
                .collect(),
        )
    };
    let issues: Vec<Json> = found
        .as_arr()
        .unwrap()
        .iter()
        .map(|pm| {
            let pm = pm.as_arr().unwrap();
            obj(vec![("path", pm[0].clone()), ("message", pm[1].clone())])
        })
        .collect();
    if !issues.is_empty() {
        return Ok(Err(Refused {
            class: "ProjectError",
            message: format!("{path}: does not match the build request schema ({SCHEMA})"),
            issues,
        }));
    }
    Ok(Ok((data, path)))
}

fn seconds(t: &Json) -> Result<f64> {
    match t {
        Json::Int(i) => Ok(*i as f64),
        Json::Float(x) => Ok(*x),
        Json::Big(s) => {
            let x: f64 = s.parse().unwrap();
            if x.is_infinite() {
                raise("OverflowError", "int too large to convert to float")
            } else {
                Ok(x)
            }
        }
        Json::Str(s) => {
            let parts: Vec<&str> = s.split(':').collect();
            if parts.len() != 3 {
                return raise("NotPorted", "a time without two colons");
            }
            let n = |p: &str| p.parse::<i64>().ok();
            match (n(parts[0]), n(parts[1])) {
                (Some(h), Some(m)) => Ok((h * 3600 + m * 60) as f64 + py::float_of(parts[2])?),
                _ => raise("NotPorted", "a time that is not numbers"),
            }
        }
        _ => raise("NotPorted", "a time of another type"),
    }
}

/// _chapter_times(title): the chapters, with one at 0 first.
fn chapter_times(title: &Json) -> Result<Vec<Json>> {
    let mut chapters: Vec<Json> = match title.get("chapters") {
        Some(c) if c.truthy() => c.as_arr().unwrap().clone(),
        _ => vec![],
    };
    let first_late = match chapters.first() {
        None => true,
        Some(c) => seconds(c.get("time").unwrap())? > 0.0,
    };
    if first_late {
        chapters.insert(0, obj(vec![("time", int(0))]));
    }
    Ok(chapters)
}

fn got<'a>(v: &'a Json, k: &str) -> Option<&'a Json> {
    v.get(k).filter(|x| x.truthy())
}

/// to_project(request).
pub fn to_project(request: &Json) -> Result<Json> {
    let empty = Json::Obj(vec![]);
    let menu = got(request, "menu").unwrap_or(&empty);
    let req_titles = request.get("titles").unwrap().as_arr().unwrap();
    let many = req_titles.len() > 1;
    let mut titles = vec![];
    let mut buttons: Vec<Vec<(String, Json)>> = vec![];
    let label_or = |key: &str, default: &str| got(menu, key).cloned().unwrap_or_else(|| Json::str(default));
    let b = |id: String, label: Json, action: String| {
        vec![
            ("id".to_string(), Json::Str(id)),
            ("label".to_string(), label),
            ("action".to_string(), Json::Str(action)),
        ]
    };
    buttons.push(b(
        "play".into(),
        label_or("play_label", if many { "PLAY ALL" } else { "PLAY" }),
        if many { "playall".into() } else { "title:t1".into() },
    ));
    for (k, t) in req_titles.iter().enumerate() {
        let tid = format!("t{}", k + 1);
        let chapters = chapter_times(t)?;
        let n = chapters.len();
        let name = t.get("name").unwrap().clone();
        let mut title = vec![
            ("id", Json::str(&tid)),
            ("name", name.clone()),
            ("source", t.get("source").unwrap().clone()),
            ("chapters", Json::Arr(chapters)),
            ("end_action", Json::str("menu:main")),
        ];
        if let Some(s) = got(t, "subtitles") {
            title.push(("subtitles", s.clone()));
        }
        if n > 1 {
            title.push((
                "auto_chapter_menu",
                obj(vec![
                    ("id", Json::Str(format!("chapters_{tid}"))),
                    ("title", name.clone()),
                    ("back", Json::str("menu:main")),
                ]),
            ));
        }
        titles.push(obj(title));
        if many {
            let action = if n > 1 {
                format!("menu:chapters_{tid}")
            } else {
                format!("title:{tid}")
            };
            buttons.push(b(format!("title_{tid}"), name.clone(), action));
        }
        if n > 1 && !many {
            buttons.push(b(
                "chapters".into(),
                label_or("chapters_label", "CHAPTERS"),
                format!("menu:chapters_{tid}"),
            ));
        }
    }
    let heading = got(menu, "heading")
        .unwrap_or_else(|| request.get("label").unwrap())
        .clone();
    let mut texts = vec![obj(vec![
        ("text", heading),
        ("x", int(LEFT)),
        ("y", int(HEADING_Y)),
        ("size", int(36)),
    ])];
    if let Some(lines) = got(menu, "texts") {
        for (k, line) in lines.as_arr().unwrap().iter().enumerate() {
            texts.push(obj(vec![
                ("text", line.clone()),
                ("x", int(LEFT)),
                ("y", int(TEXT_Y + k as i64 * TEXT_STEP)),
                ("size", int(22)),
            ]));
        }
    }
    let buttons: Vec<Json> = buttons
        .into_iter()
        .enumerate()
        .map(|(k, mut b)| {
            b.push(("x".into(), int(LEFT)));
            b.push(("y".into(), int(BUTTON_Y + k as i64 * BUTTON_STEP)));
            Json::Obj(b)
        })
        .collect();
    let mut disc = vec![
        ("label", request.get("label").unwrap().clone()),
        (
            "standard",
            request
                .get("standard")
                .cloned()
                .unwrap_or_else(|| Json::str("NTSC")),
        ),
        (
            "aspect",
            request
                .get("aspect")
                .cloned()
                .unwrap_or_else(|| Json::str("16:9")),
        ),
        ("first_play", Json::str("menu:main")),
    ];
    if request.get("format").and_then(Json::as_str).unwrap_or("dvd") == "bluray" {
        disc.push(("format", Json::str("bluray")));
    }
    Ok(obj(vec![
        ("version", int(1)),
        ("disc", obj(disc)),
        ("titles", Json::Arr(titles)),
        (
            "menus",
            Json::Arr(vec![obj(vec![
                ("id", Json::str("main")),
                ("background", Json::Null),
                ("texts", Json::Arr(texts)),
                ("buttons", Json::Arr(buttons)),
            ])]),
        ),
    ]))
}

/// A str as json.dumps(ensure_ascii=False) writes it.
pub fn quote_unescaped(s: &str, out: &mut String) {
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
            '\0'..='\u{1f}' => out.push_str(&format!("\\u{:04x}", c as u32)),
            _ => out.push(c),
        }
    }
    out.push('"');
}

/// json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
pub fn canonical(v: &Json, out: &mut String) {
    match v {
        Json::Str(s) => quote_unescaped(s, out),
        Json::Arr(items) => {
            out.push('[');
            for (i, x) in items.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                canonical(x, out);
            }
            out.push(']');
        }
        Json::Obj(items) => {
            let mut sorted: Vec<&(String, Json)> = items.iter().collect();
            sorted.sort_by(|a, b| a.0.cmp(&b.0));
            out.push('{');
            for (i, (k, x)) in sorted.into_iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                quote_unescaped(k, out);
                out.push(':');
                canonical(x, out);
            }
            out.push('}');
        }
        other => out.push_str(&crate::json::dumps(other)),
    }
}

fn files(request: &Json) -> Vec<String> {
    let mut out = vec![];
    for t in request.get("titles").unwrap().as_arr().unwrap() {
        out.push(t.get("source").unwrap().as_str().unwrap().to_string());
        if let Some(subs) = got(t, "subtitles") {
            for s in subs.as_arr().unwrap() {
                out.push(s.get("file").unwrap().as_str().unwrap().to_string());
            }
        }
    }
    out
}

fn expanduser(p: &str, host: &dyn Host) -> Result<String> {
    if !p.starts_with('~') {
        return Ok(p.to_string());
    }
    if p.len() > 1 && !p[1..].starts_with('/') {
        return raise("NotPorted", "~user in a path");
    }
    let e = format!("{}{}", host.home().trim_end_matches('/'), &p[1..]);
    Ok(if e.is_empty() { "/".into() } else { e })
}

/// token(request, path).
pub fn token(request: &Json, path: &str, host: &dyn Host) -> Result<String> {
    let base = build::dirname(path);
    let mut text = String::new();
    canonical(request, &mut text);
    let mut h = sha256::Sha256::new();
    h.update(text.as_bytes());
    let mut names = files(request);
    names.sort();
    names.dedup();
    for name in names {
        let full = build::normpath(&build::join(&base, &expanduser(&name, host)?));
        let st = if host.is_file(&full) {
            host.stat(&full)
        } else {
            None
        };
        let (size, mtime) = match st {
            Some((s, m)) => (s.to_string(), m.to_string()),
            None => ("-1".into(), "-1".into()),
        };
        h.update(format!("\0{name}\0{size}\0{mtime}").as_bytes());
    }
    Ok(h.hex()[..16].to_string())
}

pub fn expected_chapters(request: &Json) -> Result<Vec<i64>> {
    request
        .get("titles")
        .unwrap()
        .as_arr()
        .unwrap()
        .iter()
        .map(|t| Ok(chapter_times(t)?.len() as i64))
        .collect()
}

/// The token check of confirmed(path, given): None when it matches.
pub fn confirm_refusal(path: &str, given: &Json, want: &str) -> Option<Refused> {
    let issue = |m: &str| {
        vec![obj(vec![
            ("path", Json::str("--confirm")),
            ("message", Json::str(m)),
        ])]
    };
    if !given.truthy() {
        return Some(Refused {
            class: "ProjectError",
            message: format!("{path}: a build request is built only once it is confirmed"),
            issues: issue(
                "run `oncemore request` on it, check what it would build, and pass its token with --confirm",
            ),
        });
    }
    if given.as_str() != Some(want) {
        return Some(Refused {
            class: "ProjectError",
            message: format!(
                "{path}: the token does not match the request (it or a file it names changed since it was confirmed)"
            ),
            issues: issue("run `oncemore request` again and confirm what it shows now"),
        });
    }
    None
}
