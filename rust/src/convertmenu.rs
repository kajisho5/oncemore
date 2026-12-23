//! oncemore.convertmenu (DECISIONS §409): a title's generated chapter menu
//! written as ordinary menus. `build(data, path, check_files)` is
//! project.build_project, given by the caller (it raises ProjectError).

use crate::errors::{oncemore, raise, Result};
use crate::build::page_spec;
use crate::json::{self, Json};
use crate::model::{Menu, Project};
use crate::{py, pyos, unicode};

pub const MAX_MENU_ID: usize = 100;
pub const DEFAULT_BG: &str = "#101820";

pub type Build<'a> = &'a dyn Fn(&Json, &str, bool) -> Result<Box<Project>>;

/// page_ids(base, project): <base>, <base>_2, ... while the project has them
pub fn page_ids(base: &str, p: &Project) -> Vec<String> {
    let mut ids = vec![];
    let mut n = 1;
    loop {
        let mid = if n == 1 { base.to_string() } else { format!("{base}_{n}") };
        match p.menu(&mid) {
            Some(m) if m.generated => ids.push(mid),
            _ => return ids,
        }
        n += 1;
    }
}

fn obj(pairs: Vec<(&str, Json)>) -> Vec<(String, Json)> {
    pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect()
}

/// dict.get on a value that may not be a dict
fn get(v: &Json, key: &str) -> Result<Json> {
    match v {
        Json::Obj(_) => Ok(v.get(key).cloned().unwrap_or(Json::Null)),
        other => raise("AttributeError", format!("'{}' object has no attribute 'get'", other.class())),
    }
}

/// iterating a value as Python does (a str or a dict gives its strs)
fn items(v: &Json) -> Result<Vec<Json>> {
    match v {
        Json::Arr(a) => Ok(a.clone()),
        Json::Str(s) => Ok(s.chars().map(|c| Json::Str(c.to_string())).collect()),
        Json::Obj(o) => Ok(o.iter().map(|(k, _)| Json::str(k)).collect()),
        other => raise("TypeError", format!("'{}' object is not iterable", other.class())),
    }
}

/// _menu_entry(m, spec, theme, disc_offset)
pub fn menu_entry(m: &Menu, spec: &[(String, Json)], theme: &Json, disc_offset: f64) -> Json {
    let sget = |k: &str| spec.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone());
    let mut out = obj(vec![("id", Json::str(&m.id))]);
    for k in ["background", "background_video", "audio"] {
        if let Some(v) = sget(k).filter(Json::truthy) {
            out.push((k.into(), v));
        }
    }
    if let Some(v) = sget("background_color") {
        out.push(("background_color".into(), v));
    } else if !theme.has("background_color") {
        out.push(("background_color".into(), Json::str(DEFAULT_BG)));
    }
    for k in ["duration", "highlight_color", "select_color", "normal_color", "text_color", "return_to"] {
        if let Some(v) = sget(k).filter(|v| !matches!(v, Json::Null)) {
            out.push((k.into(), v));
        }
    }
    if let Some(v) = sget("background_adjust").filter(|v| v.truthy() && m.background_adjust.is_some()) {
        out.push(("background_adjust".into(), v));
    }
    if m.still {
        out.push(("still".into(), Json::Bool(true)));
    }
    if m.even_frames {
        out.push(("even_frames".into(), Json::Bool(true)));
    }
    let texts: Vec<Json> = m
        .texts
        .iter()
        .filter(|t| !unicode::strip(&t.text.to_str()).is_empty())
        .map(|t| {
            let mut e = obj(vec![("text", t.text.clone()), ("x", t.x.clone()), ("y", t.y.clone()), ("size", t.size.clone())]);
            if t.style.font.is_some() {
                if let Some(f) = sget("heading_font").or_else(|| sget("font")).filter(Json::truthy) {
                    e.push(("font".into(), f));
                }
            }
            Json::Obj(e)
        })
        .collect();
    if !texts.is_empty() {
        out.push(("texts".into(), Json::Arr(texts)));
    }
    let mut buttons = vec![];
    for b in &m.buttons {
        let mut e = obj(vec![("id", Json::str(&b.id))]);
        if b.label.truthy() {
            e.push(("label".into(), b.label.clone()));
        }
        e.extend(obj(vec![
            ("x", b.x.clone()),
            ("y", b.y.clone()),
            ("action", Json::str(&b.action)),
            ("size", b.size.clone()),
            ("highlight", b.highlight.clone()),
        ]));
        if let Some(f) = sget("font").filter(|f| f.truthy() && b.style.font.is_some()) {
            e.push(("font".into(), f));
        }
        if let Some(a) = &b.area {
            let mut h = obj(vec![("x", a.x.clone()), ("y", a.y.clone()), ("w", a.w.clone()), ("h", a.h.clone())]);
            if a.form != Json::str("rectangle") {
                h.push(("form".into(), a.form.clone()));
            }
            if !a.filled.truthy() {
                h.push(("filled".into(), Json::Bool(false)));
            }
            e.push(("highlight_area".into(), Json::Obj(h)));
        }
        if !b.nav.is_empty() {
            e.push(("nav".into(), Json::Obj(b.nav.clone())));
        }
        if let Some(th) = &b.thumb {
            let mut pic = obj(vec![("x", th.x.clone()), ("y", th.y.clone()), ("w", th.w.clone()), ("h", th.h.clone())]);
            if th.chapter.is_none() {
                pic.push(("time".into(), Json::Float(py::round_to(th.time, 6))));
            }
            if th.offset != disc_offset {
                pic.push(("offset".into(), Json::Float(th.offset)));
            }
            if th.animated {
                pic.push(("animated".into(), Json::Bool(true)));
            }
            if th.mask.truthy() {
                pic.push(("mask".into(), th.mask.clone()));
            }
            e.push(("thumbnail".into(), Json::Obj(pic)));
        }
        buttons.push(Json::Obj(e));
    }
    out.push(("buttons".into(), Json::Arr(buttons)));
    Json::Obj(out)
}

/// convert(data, title_id, path): (the new data, its report)
pub fn convert(data: &Json, title_id: &str, path: &str, build: Build) -> Result<(Json, Json)> {
    // (a project whose titles are not a list of objects, such as a title
    // given as a list, is refused by the project check, not AttributeError;
    // §411)
    let listed = match data {
        Json::Obj(_) => match data.get("titles") {
            None => true,
            Some(Json::Arr(ts)) => ts.iter().all(|t| matches!(t, Json::Obj(_))),
            Some(_) => false,
        },
        _ => false,
    };
    if !listed {
        build(data, path, false)?;
        return oncemore("OncemoreError", format!("{path}: its titles are not a list of titles"), vec![]);
    }
    let mut data = data.clone();
    let titles = match get(&data, "titles")? {
        Json::Null if !data.has("titles") => Json::Arr(vec![]),
        t => t,
    };
    let mut ti_at = None;
    for (i, t) in items(&titles)?.iter().enumerate() {
        if json::py_eq(&get(t, "id")?, &Json::str(title_id)) {
            ti_at = Some(i);
            break;
        }
    }
    let tid = py::repr_str(title_id);
    let Some(ti_at) = ti_at else {
        let mut names = vec![];
        for t in items(&titles)? {
            // (str(): ids that are not strings are listed too; §411)
            match t.get("id") {
                None => names.push("?".to_string()),
                Some(other) => names.push(other.to_str()),
            }
        }
        return oncemore(
            "OncemoreError",
            format!("no title {tid}"),
            vec![
                ("hint", Json::Str(format!("the titles: {}", names.join(", ")))),
                ("code", Json::str("no_title")),
                ("params", Json::Obj(obj(vec![("id", Json::str(title_id))]))),
            ],
        );
    };
    let ti = titles.as_arr().map(|a| a[ti_at].clone()).unwrap_or(Json::Null);
    let spec = ti.get("auto_chapter_menu").cloned().unwrap_or(Json::Null);
    if !spec.truthy() {
        return oncemore(
            "OncemoreError",
            format!("title {tid} has no chapter menu (auto_chapter_menu)"),
            vec![("code", Json::str("no_chapter_menu")), ("params", Json::Obj(obj(vec![("id", Json::str(title_id))])))],
        );
    }
    let before = build(&data, path, false)?;
    let disc = match get(&data, "disc")? {
        d if d.truthy() => d,
        _ => Json::Obj(vec![]),
    };
    let own = if spec == Json::Bool(true) { Json::Obj(vec![]) } else { spec.clone() };
    let mut full: Vec<(String, Json)> = match get(&disc, "chapter_menu")? {
        Json::Obj(o) => o,
        _ => vec![],
    };
    if let Json::Obj(o) = &own {
        for (k, v) in o {
            json::set(&mut full, k, v.clone());
        }
    }
    let base = match own.get("id") {
        Some(v) if v.truthy() => v.to_str(),
        _ => format!("chapters_{title_id}"),
    };
    let ids = page_ids(&base, &before);
    if ids.is_empty() {
        return oncemore("OncemoreError", format!("title {tid}: its chapter menu made no page"), vec![]);
    }
    if let Some(long) = ids.iter().find(|m| m.chars().count() > MAX_MENU_ID) {
        return oncemore(
            "OncemoreError",
            format!(
                "title {tid}: its chapter menu's page {} would be a menu with an id of more than {MAX_MENU_ID} characters",
                py::repr_str(long)
            ),
            vec![
                ("hint", Json::str("give the title a shorter id first (the links to its chapter menu follow it)")),
                ("code", Json::str("convert_id_long")),
                (
                    "params",
                    Json::Obj(obj(vec![
                        ("id", Json::str(title_id)),
                        ("menu", Json::str(long)),
                        ("max", Json::Int(MAX_MENU_ID as i64)),
                    ])),
                ),
            ],
        );
    }
    let theme = match get(&disc, "theme")? {
        t if t.truthy() => t,
        _ => Json::Obj(vec![]),
    };
    let entries: Vec<Json> = ids
        .iter()
        .enumerate()
        .map(|(p, mid)| menu_entry(before.menu(mid).expect("a page"), &page_spec(&full, p), &theme, before.disc.thumbnail_offset))
        .collect();
    let had_menus = data.get("menus").is_some_and(Json::truthy);
    let Json::Obj(d) = &mut data else { unreachable!() };
    // del ti["auto_chapter_menu"]
    if let Some((_, Json::Arr(ts))) = d.iter_mut().find(|(k, _)| k == "titles") {
        if let Json::Obj(t) = &mut ts[ti_at] {
            t.retain(|(k, _)| k != "auto_chapter_menu");
        }
    }
    match d.iter_mut().find(|(k, _)| k == "menus") {
        Some((_, Json::Arr(ms))) => ms.extend(entries),
        Some((_, other)) => {
            return raise("AttributeError", format!("'{}' object has no attribute 'extend'", other.class()))
        }
        None => d.push(("menus".into(), Json::Arr(entries))),
    }
    let mut kept = vec![];
    if !had_menus {
        if !disc.has("first_play") || matches!(disc.get("first_play"), Some(Json::Null)) {
            match d.iter_mut().find(|(k, _)| k == "disc") {
                Some((_, Json::Obj(dd))) => {
                    json::set(dd, "first_play", before.disc.first_play.as_deref().map_or(Json::Null, Json::str))
                }
                Some(_) => return raise("TypeError", "the disc is not a dict"),
                None => return raise("KeyError", "'disc'"),
            }
            kept.push(Json::str("disc.first_play"));
        }
        if let Some((_, Json::Arr(ts))) = d.iter_mut().find(|(k, _)| k == "titles") {
            for (t, old) in ts.iter_mut().zip(before.titles.iter()) {
                if let Json::Obj(t) = t {
                    if !t.iter().any(|(k, _)| k == "end_action") {
                        t.push(("end_action".into(), Json::str(&old.end_action)));
                        let id = t.iter().find(|(k, _)| k == "id").map(|(_, v)| v.to_str()).unwrap_or_default();
                        kept.push(Json::Str(format!("titles.{id}.end_action")));
                    }
                }
            }
        }
    }
    build(&data, path, false)?;
    let report = Json::Obj(obj(vec![
        ("title", Json::str(title_id)),
        ("menus", Json::Arr(ids.iter().map(|s| Json::str(s)).collect())),
        ("kept", Json::Arr(kept)),
    ]));
    Ok((data, report))
}

/// convert_file(project, title_id): convert() on a project file or folder,
/// written back once it is checked with its files; the report.
pub fn convert_file(project: &str, title_id: &str, build: Build, v313: bool) -> Result<Json> {
    let path = crate::project::resolve_project_path(project);
    let data = match crate::project::read_json(&path, v313)? {
        Ok(d) => d,
        Err(e) => return refused(&e),
    };
    let (new, report) = convert(&data, title_id, &path, build)?;
    build(&new, &path, true)?;
    let tmp = format!("{path}.tmp");
    let mut text = String::new();
    crate::presets::indented(&new, 0, &mut text);
    text.push('\n');
    pyos::write(&tmp, text.as_bytes())?;
    pyos::replace(&tmp, &path)?;
    let mut r = match report {
        Json::Obj(o) => o,
        _ => vec![],
    };
    r.push(("project".into(), Json::Str(path)));
    Ok(Json::Obj(r))
}

/// A ProjectError given as {"error", "code", "params", "issues"} raised
pub fn refused<T>(e: &Json) -> Result<T> {
    let g = |k: &str| e.get(k).cloned().unwrap_or(Json::Null);
    oncemore(
        "ProjectError",
        g("error").to_str(),
        vec![("code", g("code")), ("params", g("params")), ("issues", g("issues"))],
    )
}
