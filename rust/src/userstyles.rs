//! userstyles: the user's own styles (Library > My styles), the look of a
//! text, a button or a shape saved under a name with a copy of its font
//! (step 7b, DECISIONS §414).

use crate::errors::{oncemore, raise, value_error, Result};
use crate::fontfaces::{self, Fc};
use crate::json::{self, Json};
use crate::pyos;
use crate::pypath::{basename, dirname, join, splitext};
use crate::usertemplates::{dump, get_or, id_ok, join_any, load_json, no_attr, or, realpath, same, slug};

/// What a style carries (a shape uses its colour only).
pub const PROPS: [&str; 16] = [
    "font",
    "size",
    "color",
    "outline",
    "outline_width",
    "shadow",
    "shadow_offset",
    "shadow_blur",
    "glow",
    "gradient",
    "bold",
    "italic",
    "letter_spacing",
    "kerning",
    "underline",
    "strikethrough",
];

/// library(): ONCEMORE_STYLES, else "styles" beside the template library
pub fn library(env: &dyn Fn(&str) -> Option<String>, home: &str) -> String {
    if let Some(v) = env("ONCEMORE_STYLES").filter(|v| !v.is_empty()) {
        return v;
    }
    join(&dirname(&crate::usertemplates::library(env, home)), "styles")
}

fn folder(root: &str, sid: &Json) -> Result<String> {
    let ok = match sid {
        Json::Str(s) => id_ok(s),
        other if !other.truthy() => false,
        other => {
            return raise(
                "TypeError",
                format!("expected string or bytes-like object, got '{}'", other.class()),
            )
        }
    };
    if !ok {
        return value_error(format!("bad style id {}", sid.repr()));
    }
    Ok(join(root, sid.as_str().unwrap()))
}

/// list_styles(): [{"id", "name", "props"}]
pub fn list_styles(root: &str, v313: bool) -> Result<Json> {
    let mut out = vec![];
    if pyos::isdir(root) {
        for sid in pyos::listdir(root)? {
            let Ok(data) = load_json(&join(&join(root, &sid), "style.json"), v313)? else {
                continue;
            };
            let name = or(&get_or(&data, "name", Json::Null)?, Json::Str(sid.clone()));
            let props = or(&get_or(&data, "props", Json::Null)?, Json::Obj(vec![]));
            out.push(Json::Obj(vec![
                ("id".into(), Json::Str(sid)),
                ("name".into(), name),
                ("props".into(), props),
            ]));
        }
    }
    Ok(Json::Arr(out))
}

/// x.startswith(prefix) of any value
fn starts(v: &Json, prefix: &str) -> Result<bool> {
    match v {
        Json::Str(s) => Ok(s.starts_with(prefix)),
        other => no_attr(other, "startswith"),
    }
}

/// save(props, name, project_dir): the new style's id
pub fn save(root: &str, props: &Json, name: &Json, project_dir: &str, fc: &dyn Fc) -> Result<String> {
    let Json::Obj(given) = props else {
        return value_error("props must be an object");
    };
    let mut props: Vec<(String, Json)> = vec![];
    for k in PROPS {
        if let Some((_, v)) = given.iter().find(|(n, v)| n == k && !matches!(v, Json::Null)) {
            props.push((k.to_string(), v.clone()));
        }
    }
    if props.is_empty() {
        return value_error("nothing to save: the element has no style of its own");
    }
    let mut name: String = crate::usertemplates::stripped(&or(name, Json::str("style")), 80)?;
    if name.is_empty() {
        name = "style".into();
    }
    pyos::makedirs(root, true)?;
    let base = slug(&name);
    let (mut sid, mut n) = (base.clone(), 1);
    while pyos::exists(&join(root, &sid)) {
        n += 1;
        sid = format!("{base}_{n}");
    }
    let folder = join(root, &sid);
    let files = join(&folder, "files");
    pyos::makedirs(&files, false)?;
    let get =
        |props: &Vec<(String, Json)>, k: &str| props.iter().find(|(n, _)| n == k).map(|(_, v)| v.clone());
    let font = get(&props, "font").unwrap_or(Json::Null);
    if font.truthy() {
        let project_dir = realpath(project_dir);
        let full = realpath(&join_any(&project_dir, &font)?);
        if full.starts_with(&format!("{project_dir}/")) && pyos::isfile(&full) {
            pyos::copy(&full, &join(&files, &basename(&full)), true)?;
            json::set(
                &mut props,
                "font",
                Json::Str(format!("files/{}", basename(&full))),
            );
            let bold = get(&props, "bold").is_some_and(|v| v.truthy());
            let italic = get(&props, "italic").is_some_and(|v| v.truthy());
            if bold || italic {
                let face = match fontfaces::face(&full, bold, italic, fc) {
                    Ok(f) => f,
                    Err(e) if e.kind == "FontError" || is_os(&e.kind) => None,
                    Err(e) => return Err(e),
                };
                if let Some(face) = face.filter(|f| *f != full) {
                    pyos::copy(&face, &join(&files, &basename(&face)), true)?;
                }
            }
        }
    }
    dump(
        &join(&folder, "style.json"),
        &Json::Obj(vec![
            ("name".into(), Json::Str(name)),
            ("props".into(), Json::Obj(props)),
        ]),
    )?;
    Ok(sid)
}

fn is_os(kind: &str) -> bool {
    matches!(
        kind,
        "OSError" | "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "NotADirectoryError"
    )
}

/// A dict's key as json.dumps writes it, and the value it is to Python's
/// dict (1, 1.0 and True are one key).
fn key_of(v: &Json) -> Result<(String, String)> {
    Ok(match v {
        Json::Str(s) => (s.clone(), format!("s{s}")),
        Json::Null => ("null".into(), "n".into()),
        Json::Bool(b) => (
            if *b { "true" } else { "false" }.into(),
            format!("i{}", *b as i64),
        ),
        Json::Int(i) => (i.to_string(), format!("i{i}")),
        Json::Big(s) => (s.clone(), format!("i{s}")),
        Json::Float(x) => {
            let text = json::dumps(v);
            if x.fract() == 0.0 && x.abs() < 1e18 {
                (text, format!("i{}", *x as i64))
            } else {
                (text.clone(), format!("f{text}"))
            }
        }
        other => return raise("TypeError", format!("unhashable type: '{}'", other.class())),
    })
}

/// dict(x): a dict as it is; a list of pairs (or of two-character strings)
/// made one, with Python's errors for anything else
fn to_dict(v: &Json) -> Result<Vec<(String, Json)>> {
    let seq = match v {
        Json::Obj(items) => return Ok(items.clone()),
        Json::Arr(a) => a.clone(),
        Json::Str(s) => s.chars().map(|c| Json::Str(c.to_string())).collect(),
        other => return raise("TypeError", format!("'{}' object is not iterable", other.class())),
    };
    let mut out: Vec<(String, String, Json)> = vec![];
    for (i, x) in seq.iter().enumerate() {
        let pair: Vec<Json> = match x {
            Json::Arr(p) => p.clone(),
            Json::Str(s) => s.chars().map(|c| Json::Str(c.to_string())).collect(),
            Json::Obj(o) => o.iter().map(|(k, _)| Json::Str(k.clone())).collect(),
            _ => {
                return raise(
                    "TypeError",
                    format!("cannot convert dictionary update sequence element #{i} to a sequence"),
                )
            }
        };
        if pair.len() != 2 {
            return value_error(format!(
                "dictionary update sequence element #{i} has length {}; 2 is required",
                pair.len()
            ));
        }
        let (shown, id) = key_of(&pair[0])?;
        match out.iter_mut().find(|(_, k, _)| *k == id) {
            Some(item) => item.2 = pair[1].clone(),
            None => out.push((shown, id, pair[1].clone())),
        }
    }
    Ok(out.into_iter().map(|(k, _, v)| (k, v)).collect())
}

/// apply(sid, project_dir): the style's properties, its font copied into
/// the project's media/ folder
pub fn apply(root: &str, sid: &Json, project_dir: &str, v313: bool) -> Result<Json> {
    let folder = folder(root, sid)?;
    let damaged = || {
        oncemore(
            "OncemoreError",
            format!("style {} is damaged", sid.repr()),
            vec![],
        )
    };
    let data = match load_json(&join(&folder, "style.json"), v313)? {
        Ok(d) => d,
        Err("OSError") => return raise("FileNotFoundError", folder),
        Err(_) => return damaged(),
    };
    let mut props = match to_dict(&or(&get_or(&data, "props", Json::Null)?, Json::Obj(vec![]))) {
        Ok(p) => p,
        Err(e) if e.kind == "ValueError" => return damaged(),
        Err(e) => return Err(e),
    };
    let font = props
        .iter()
        .find(|(k, _)| k == "font")
        .map(|(_, v)| v.clone())
        .unwrap_or(Json::Null);
    if font.truthy() && starts(&font, "files/")? {
        let font = font.as_str().unwrap().to_string();
        let tail: String = font.chars().skip(6).collect();
        let src = join(&folder, &font);
        if !tail.contains('/') && pyos::isfile(&src) {
            let media = join(project_dir, "media");
            pyos::makedirs(&media, true)?;
            let (stem, ext) = splitext(&basename(&font));
            let mut dst = join(&media, &basename(&font));
            let mut k = 1;
            while pyos::exists(&dst) && !same(&src, &dst)? {
                k += 1;
                dst = join(&media, &format!("{stem}_{k}{ext}"));
            }
            if !pyos::exists(&dst) {
                pyos::copy(&src, &dst, true)?;
            }
            json::set(&mut props, "font", Json::Str(format!("media/{}", basename(&dst))));
            let files = join(&folder, "files");
            for other in pyos::listdir(&files)? {
                let path = join(&files, &other);
                let there = join(&media, &other);
                if other != basename(&font) && !pyos::exists(&there) {
                    pyos::copy(&path, &there, true)?;
                }
            }
        }
    }
    Ok(Json::Obj(props))
}

/// delete(sid)
pub fn delete(root: &str, sid: &Json) -> Result<()> {
    let folder = folder(root, sid)?;
    if !pyos::isdir(&folder) {
        return raise("FileNotFoundError", folder);
    }
    pyos::rmtree(&folder);
    Ok(())
}
