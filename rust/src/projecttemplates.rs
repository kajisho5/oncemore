//! projecttemplates: projects saved as templates (File > Save project as
//! template, DECISIONS §184), their structure without the recordings, a
//! new project made from one, and parts of one brought into an open
//! project (step 8c, DECISIONS §421).
//!
//! The library's folder (`<templates>/projects`), the user's home (for
//! `~`), the version written in a manifest and its time are given to each
//! function; the files are the computer's.

use std::collections::HashSet;

use crate::build::{self, Host};
use crate::errors::{oncemore, raise, value_error, PyErr, Result};
use crate::json::{self, py_eq, Json};
use crate::project::BD_CHAPTERS;
use crate::pyos;
use crate::pypath::{basename, dirname, expanduser, isabs, join, relpath, splitext};
use crate::usertemplates::{self as ut, get_or, iterate, no_attr, realpath, same, walk};

pub const FOLDER: &str = "projects";
pub const PROJECT_FILENAME: &str = "project.oncemore.json";
/// what a title keeps: everything but what comes from its recording
pub const TITLE_DROP: [&str; 8] = ["source", "clips", "slideshow", "chapters", "subtitles", "captions", "angles", "angle_looks"];
/// what the disc loses
pub const DISC_DROP: [&str; 2] = ["rom_files", "layer_break"];
/// Import from template: the disc settings it brings
pub const DISC_KEYS: [&str; 9] = [
    "first_play",
    "title_key",
    "theme",
    "font",
    "thumbnail_offset",
    "subtitle_style",
    "subtitles_off",
    "audio",
    "chapter_menu",
];
/// ... and the title settings
pub const TITLE_KEYS: [&str; 5] = ["end_action", "remote_menu", "auto_chapter_menu", "prohibit", "web_quality"];
/// characters of an id (DECISIONS §310)
pub const MAX_ID: usize = 100;
/// pages of a chapter menu: a Blu-ray's 999 chapters, one a page
pub const MAX_PAGES: i64 = BD_CHAPTERS;

/// library(): `<usertemplates.library()>/projects`
pub fn library(templates: &str) -> String {
    join(templates, FOLDER)
}

/// _ID_RE.match(tid)
pub fn id_ok(tid: &str) -> bool {
    crate::encodepresets::id_ok(tid)
}

/// _folder(tid)
pub fn folder(root: &str, tid: &Json) -> Result<String> {
    match tid {
        Json::Str(s) if id_ok(s) => Ok(join(root, s)),
        other => value_error(format!("bad template id {}", other.repr())),
    }
}

fn damaged<T>(what: &str) -> Result<T> {
    oncemore("OncemoreError", format!("project template {} is damaged", crate::py::repr_str(what)), vec![])
}

/// _read(path, what)
pub fn read(path: &str, what: &str, v313: bool) -> Result<Json> {
    match ut::load_json(path, v313)? {
        Ok(v) => Ok(v),
        Err("OSError") => raise("FileNotFoundError", path.to_string()),
        Err(_) => damaged(what),
    }
}

pub fn manifest(root: &str, tid: &Json, v313: bool) -> Result<Json> {
    let f = folder(root, tid)?;
    read(&join(&f, "manifest.json"), tid.as_str().unwrap_or(""), v313)
}

pub fn project_of(root: &str, tid: &Json, v313: bool) -> Result<Json> {
    let f = folder(root, tid)?;
    read(&join(&f, PROJECT_FILENAME), tid.as_str().unwrap_or(""), v313)
}

fn or(a: Json, b: Json) -> Json {
    if a.truthy() {
        a
    } else {
        b
    }
}

/// x or [] iterated (`for x in v or []`)
fn items_of(v: Json) -> Result<Vec<Json>> {
    if !v.truthy() {
        return Ok(vec![]);
    }
    iterate(&v)
}

/// _made_for(tid): what the template's disc is (§510)
fn made_for(root: &str, tid: &str, v313: bool) -> [(String, Json); 3] {
    let disc = project_of(root, &Json::Str(tid.into()), v313).ok().and_then(|p| p.get("disc").cloned());
    let said = |k: &str, other: &str, usual: &str| {
        let is = disc.as_ref().and_then(|d| d.get(k)).and_then(Json::as_str) == Some(other);
        (k.to_string(), Json::str(if is { other } else { usual }))
    };
    [said("format", "bluray", "dvd"), said("standard", "PAL", "NTSC"), said("aspect", "4:3", "16:9")]
}

/// list_templates()
pub fn list_templates(root: &str, v313: bool) -> Result<Json> {
    let mut out = vec![];
    if pyos::isdir(root) {
        for tid in pyos::listdir(root)? {
            if !id_ok(&tid) {
                continue;
            }
            let m = match manifest(root, &Json::Str(tid.clone()), v313) {
                Ok(m) => m,
                Err(e) if is_os(&e.kind) || e.kind == "OncemoreError" => continue,
                Err(e) => return Err(e),
            };
            let mut item = vec![
                ("id".into(), Json::Str(tid.clone())),
                ("name".into(), or(get_or(&m, "name", Json::Null)?, Json::Str(tid.clone()))),
                ("created".into(), get_or(&m, "created", Json::Null)?),
                ("oncemore".into(), get_or(&m, "oncemore", Json::Null)?),
                ("titles".into(), or(get_or(&m, "titles", Json::Null)?, Json::Arr(vec![]))),
                ("menus".into(), or(get_or(&m, "menus", Json::Null)?, Json::Arr(vec![]))),
            ];
            item.extend(made_for(root, &tid, v313));
            out.push(Json::Obj(item));
        }
    }
    Ok(Json::Arr(out))
}

fn is_os(kind: &str) -> bool {
    matches!(
        kind,
        "OSError" | "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "NotADirectoryError" | "FileExistsError"
    )
}

// -- Python values as the module handles them ----------------------------------------

/// d[key]
pub fn item(v: &Json, key: &str) -> Result<Json> {
    match v {
        Json::Obj(_) => v.get(key).cloned().ok_or_else(|| PyErr { kind: "KeyError".into(), message: crate::py::repr_str(key) }),
        Json::Arr(_) => raise("TypeError", "list indices must be integers or slices, not str"),
        Json::Str(_) => raise("TypeError", "string indices must be integers, not 'str'"),
        other => raise("TypeError", format!("'{}' object is not subscriptable", other.class())),
    }
}

fn obj_mut(v: &mut Json) -> &mut Vec<(String, Json)> {
    match v {
        Json::Obj(items) => items,
        _ => unreachable!("checked to be a dict"),
    }
}

/// d[key] = value
pub fn set(v: &mut Json, key: &str, value: Json) -> Result<()> {
    match v {
        Json::Obj(items) => {
            json::set(items, key, value);
            Ok(())
        }
        Json::Arr(_) => raise("TypeError", "list indices must be integers or slices, not str"),
        other => raise("TypeError", format!("'{}' object does not support item assignment", other.class())),
    }
}

/// d.pop(key, None)
pub fn pop(v: &mut Json, key: &str) -> Result<Option<Json>> {
    match v {
        Json::Obj(items) => {
            let i = items.iter().position(|(k, _)| k == key);
            Ok(i.map(|i| items.remove(i).1))
        }
        other => no_attr(other, "pop"),
    }
}

/// d.pop(key): KeyError when it is not there
pub fn pop_req(v: &mut Json, key: &str) -> Result<Json> {
    pop(v, key)?.ok_or_else(|| PyErr { kind: "KeyError".into(), message: crate::py::repr_str(key) })
}

/// `key in d`
fn has(v: &Json, key: &str) -> Result<bool> {
    match v {
        Json::Obj(_) => Ok(v.has(key)),
        Json::Arr(a) => Ok(a.iter().any(|x| x.as_str() == Some(key))),
        Json::Str(s) => Ok(s.contains(key)),
        other => raise("TypeError", format!("argument of type '{}' is not iterable", other.class())),
    }
}

/// A set of Python values (str, None, numbers) as the module keeps them.
#[derive(Clone, Default, Debug)]
pub struct Set {
    strs: HashSet<String>,
    other: Vec<Json>,
}

impl Set {
    pub fn new() -> Set {
        Set::default()
    }

    pub fn add(&mut self, v: &Json) -> Result<()> {
        match v {
            Json::Str(s) => {
                self.strs.insert(s.clone());
            }
            Json::Arr(_) | Json::Obj(_) => return unhashable(v),
            other => {
                if !self.other.iter().any(|x| py_eq(x, other)) {
                    self.other.push(other.clone());
                }
            }
        }
        Ok(())
    }

    pub fn add_str(&mut self, s: &str) {
        self.strs.insert(s.to_string());
    }

    pub fn has(&self, v: &Json) -> Result<bool> {
        match v {
            Json::Str(s) => Ok(self.strs.contains(s)),
            Json::Arr(_) | Json::Obj(_) => unhashable(v),
            other => Ok(self.other.iter().any(|x| py_eq(x, other))),
        }
    }

    pub fn has_str(&self, s: &str) -> bool {
        self.strs.contains(s)
    }

    pub fn is_empty(&self) -> bool {
        self.strs.is_empty() && self.other.is_empty()
    }

    /// the strings, sorted
    pub fn sorted_strs(&self) -> Vec<String> {
        let mut v: Vec<String> = self.strs.iter().cloned().collect();
        v.sort();
        v
    }

    pub fn others(&self) -> &[Json] {
        &self.other
    }
}

pub fn unhashable<T>(v: &Json) -> Result<T> {
    raise("TypeError", format!("unhashable type: '{}'", v.class()))
}

/// sorted(keys, key=len, reverse=True) of the alternatives of a pattern:
/// TypeError for a key that has no len()
fn by_length(keys: &[Json]) -> Result<Vec<String>> {
    let mut out: Vec<String> = vec![];
    for k in keys {
        match k {
            Json::Str(s) => out.push(s.clone()),
            other => return raise("TypeError", format!("object of type '{}' has no len()", other.class())),
        }
    }
    // (stable, longest first; re.escape of equal-length alternatives
    // cannot both match at one place, so their order does not matter)
    out.sort_by_key(|s| std::cmp::Reverse(s.chars().count()));
    Ok(out)
}

fn id_char(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '_' || c == '-'
}

/// `pat.sub(repl, text)` for `(?<!id)menu:(alt|...)(?!id)` (`behind`: with
/// the look-behind; `tail`: then `(?::[A-Za-z0-9_-]+)?`, as structure()'s)
fn sub_links(text: &str, alts: &[String], behind: bool, tail: bool, repl: &dyn Fn(&str) -> String) -> String {
    let chars: Vec<char> = text.chars().collect();
    let mut out = String::new();
    let mut i = 0;
    let prefix: Vec<char> = "menu:".chars().collect();
    while i <= chars.len() {
        let mut found: Option<(usize, &str)> = None;
        let ok_behind = !behind || i == 0 || !id_char(chars[i - 1]);
        if ok_behind && chars.len() >= i + 5 && chars[i..i + 5] == prefix[..] {
            for alt in alts {
                let a: Vec<char> = alt.chars().collect();
                let start = i + 5;
                if chars.len() >= start + a.len() && chars[start..start + a.len()] == a[..] {
                    let end = start + a.len();
                    if end == chars.len() || !id_char(chars[end]) {
                        let mut stop = end;
                        if tail && end < chars.len() && chars[end] == ':' {
                            let mut k = end + 1;
                            while k < chars.len() && id_char(chars[k]) {
                                k += 1;
                            }
                            if k > end + 1 {
                                stop = k;
                            }
                        }
                        found = Some((stop, alt));
                        break;
                    }
                }
            }
        }
        match found {
            Some((stop, alt)) => {
                out.push_str(&repl(alt));
                // (an empty match cannot happen: "menu:" is five characters)
                i = stop;
            }
            None => {
                if i < chars.len() {
                    out.push(chars[i]);
                }
                i += 1;
            }
        }
    }
    out
}

// -- the structure ------------------------------------------------------------------

/// _names_menus(data): the ids of the menus of names
fn names_menus(d: &Json) -> Result<Vec<Json>> {
    let mut ids = vec![];
    for t in items_of(get_or(d, "titles", Json::Null)?)? {
        ids.push(get_or(&t, "id", Json::Null)?);
    }
    let mut out: Vec<Json> = vec![];
    for m in items_of(get_or(d, "menus", Json::Null)?)? {
        let mut any = false;
        for i in &ids {
            if !matches!(m, Json::Obj(_)) {
                return no_attr(&m, "get");
            }
            if crate::silencechapters::names_of(&m, i)? {
                any = true;
                break;
            }
        }
        if any {
            let id = m.get("id").cloned().unwrap_or(Json::Null);
            if matches!(id, Json::Arr(_) | Json::Obj(_)) {
                return unhashable(&id);
            }
            if !out.iter().any(|x| py_eq(x, &id)) {
                out.push(id);
            }
        }
    }
    Ok(out)
}

/// _menu_of(action)
fn menu_of(a: &Json) -> Json {
    match a {
        Json::Str(s) if s.starts_with("menu:") => Json::str(s.split(':').nth(1).unwrap_or("")),
        _ => Json::Null,
    }
}

fn in_list(v: &Json, list: &[Json]) -> bool {
    list.iter().any(|x| py_eq(x, v))
}

/// `v in gone` (a set: TypeError for an unhashable value)
fn in_set(v: &Json, list: &[Json]) -> Result<bool> {
    if matches!(v, Json::Arr(_) | Json::Obj(_)) {
        return unhashable(v);
    }
    Ok(in_list(v, list))
}

/// structure(data): the project JSON as a template keeps it
pub fn structure(data: &Json) -> Result<Json> {
    let mut d = data.clone();
    if !matches!(d, Json::Obj(_)) {
        return no_attr(&d, "get");
    }
    let gone = names_menus(&d)?;
    let dead = |a: &Json| in_list(&menu_of(a), &gone);
    let mut menus = vec![];
    for mut m in items_of(get_or(&d, "menus", Json::Null)?)? {
        // (the scenes of a design are this project's: the next one finds its own; §494)
        if let Json::Obj(o) = &mut m {
            if let Some((_, Json::Obj(design))) = o.iter_mut().find(|(k, _)| k == "design") {
                design.retain(|(k, _)| k != "pictures");
            }
        }
        if !in_set(&get_or(&m, "id", Json::Null)?, &gone)? {
            menus.push(m);
        }
    }
    set(&mut d, "menus", Json::Arr(menus))?;
    if !d.has("disc") {
        set(&mut d, "disc", Json::Obj(vec![]))?;
    }
    {
        let disc = obj_mut(&mut d).iter_mut().find(|(k, _)| k == "disc").map(|(_, v)| v).unwrap();
        for k in DISC_DROP {
            pop(disc, k)?;
        }
        for k in ["first_play", "title_key"] {
            if dead(&get_or(disc, k, Json::Null)?) {
                pop(disc, k)?;
            }
        }
    }
    fn buttons(items: Json, dead: &dyn Fn(&Json) -> bool) -> Result<Json> {
        let mut out = vec![];
        let list = matches!(items, Json::Arr(_));
        for mut b in items_of(items.clone())? {
            if dead(&get_or(&b, "action", Json::Null)?) {
                set(&mut b, "action", Json::str("stop"))?;
                pop(&mut b, "override")?;
                pop(&mut b, "transition")?;
            }
            if dead(&get_or(&b, "override", Json::Null)?) {
                pop_req(&mut b, "override")?;
            }
            out.push(b);
        }
        Ok(if list { Json::Arr(out) } else { items })
    }
    let titles = get_or(&d, "titles", Json::Null)?;
    if titles.truthy() {
        let mut new = vec![];
        let list = matches!(titles, Json::Arr(_));
        for mut t in iterate(&titles)? {
            for k in TITLE_DROP {
                pop(&mut t, k)?;
            }
            // (2.0: a song stays, as a menu's does; a voice was spoken for this title's picture)
            if let Json::Obj(mut audio) = get_or(&t, "audio", Json::Null)? {
                let n = audio.len();
                audio.retain(|(k, _)| !["voice", "speech", "mix_tracks"].contains(&k.as_str()));
                if audio.len() != n {
                    set(&mut t, "audio", Json::Obj(audio))?;
                }
            }
            let mut tracks = vec![];
            for a in items_of(get_or(&t, "audio_tracks", Json::Null)?)? {
                if !get_or(&a, "source", Json::Null)?.truthy() {
                    tracks.push(a);
                }
            }
            if !tracks.is_empty() {
                set(&mut t, "audio_tracks", Json::Arr(tracks))?;
            } else {
                pop(&mut t, "audio_tracks")?;
            }
            if dead(&get_or(&t, "end_action", Json::Null)?) {
                pop_req(&mut t, "end_action")?;
            }
            let rm = get_or(&t, "remote_menu", Json::Null)?;
            if in_set(&rm, &gone)? {
                pop_req(&mut t, "remote_menu")?;
            }
            let b = get_or(&t, "buttons", Json::Null)?;
            let b2 = buttons(b.clone(), &dead)?;
            if b.truthy() && matches!(b, Json::Arr(_)) {
                set(&mut t, "buttons", b2)?;
            }
            new.push(t);
        }
        if list {
            set(&mut d, "titles", Json::Arr(new))?;
        }
    }
    let menus = item(&d, "menus")?;
    let mut new = vec![];
    for mut m in iterate(&menus)? {
        let b = get_or(&m, "buttons", Json::Null)?;
        let b2 = buttons(b.clone(), &dead)?;
        if b.truthy() && matches!(b, Json::Arr(_)) {
            set(&mut m, "buttons", b2)?;
        }
        if dead(&get_or(&m, "end_action", Json::Null)?) {
            pop_req(&mut m, "end_action")?;
        }
        new.push(m);
    }
    set(&mut d, "menus", Json::Arr(new))?;
    let pls = get_or(&d, "playlists", Json::Null)?;
    if pls.truthy() {
        let list = matches!(pls, Json::Arr(_));
        let mut new = vec![];
        for mut pl in iterate(&pls)? {
            if dead(&get_or(&pl, "end_action", Json::Null)?) {
                pop_req(&mut pl, "end_action")?;
            }
            new.push(pl);
        }
        if list {
            set(&mut d, "playlists", Json::Arr(new))?;
        }
    }
    if !gone.is_empty() && get_or(&d, "scripts", Json::Null)?.truthy() {
        let alts = by_length(&gone)?;
        let menus = item(&d, "menus")?;
        let to = match menus.as_arr().and_then(|m| m.first()) {
            Some(first) => format!("menu:{}", item(first, "id")?.to_str()),
            None => "stop".to_string(),
        };
        let scripts = item(&d, "scripts")?;
        let Json::Obj(items) = &scripts else {
            return no_attr(&scripts, "items");
        };
        let new = items
            .iter()
            .map(|(k, v)| {
                let v = match v {
                    Json::Str(s) => Json::Str(sub_links(s, &alts, false, true, &|_| to.clone())),
                    other => other.clone(),
                };
                (k.clone(), v)
            })
            .collect();
        set(&mut d, "scripts", Json::Obj(new))?;
    }
    Ok(d)
}

/// normpath of each string among `vals` into `out` (the others left out;
/// TypeError for an unhashable one, as set.update raises)
fn add_paths(out: &mut Vec<String>, vals: &[Json]) -> Result<()> {
    for v in vals {
        match v {
            Json::Str(s) => {
                let p = build::normpath(s);
                if !out.contains(&p) {
                    out.push(p);
                }
            }
            Json::Arr(_) | Json::Obj(_) => return unhashable(v),
            _ => {}
        }
    }
    Ok(())
}

/// _recordings(data): the project paths of what a title is made of
pub fn recordings(data: &Json) -> Result<Vec<String>> {
    let mut out = vec![];
    for t in items_of(get_or(data, "titles", Json::Null)?)? {
        for k in ["source", "captions"] {
            let v = get_or(&t, k, Json::Null)?;
            let v = if matches!(v, Json::Obj(_)) { v.get("file").cloned().unwrap_or(Json::Null) } else { v };
            add_paths(&mut out, &[v])?;
        }
        let mut vals = vec![];
        for c in items_of(get_or(&t, "clips", Json::Null)?)? {
            vals.push(get_or(&c, "source", Json::Null)?);
        }
        add_paths(&mut out, &vals)?;
        let show = or(get_or(&t, "slideshow", Json::Null)?, Json::Obj(vec![]));
        let mut vals = vec![];
        for s in items_of(get_or(&show, "slides", Json::Null)?)? {
            vals.push(get_or(&s, "image", Json::Null)?);
        }
        add_paths(&mut out, &vals)?;
        let mut vals = vec![];
        for a in items_of(get_or(&t, "audio_tracks", Json::Null)?)? {
            vals.push(get_or(&a, "source", Json::Null)?);
        }
        add_paths(&mut out, &vals)?;
        let mut vals = vec![];
        for s in items_of(get_or(&t, "subtitles", Json::Null)?)? {
            vals.push(get_or(&s, "file", Json::Null)?);
        }
        add_paths(&mut out, &vals)?;
        add_paths(&mut out, &items_of(get_or(&t, "angles", Json::Null)?)?)?;
    }
    Ok(out)
}

/// _slug(name)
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
        "project".into()
    } else {
        s
    }
}

/// json.dump(v, f, indent=2, ensure_ascii=False); f.write("\n")
pub fn dump(path: &str, v: &Json) -> Result<()> {
    let mut text = String::new();
    crate::presets::indented(v, 0, &mut text);
    text.push('\n');
    pyos::write(path, text.as_bytes())
}

/// (name if isinstance(name, str) else "").strip()[:80]
fn name80(name: &Json) -> String {
    match name {
        Json::Str(s) => crate::unicode::strip(s).chars().take(80).collect(),
        _ => String::new(),
    }
}

fn not_project<T>() -> Result<T> {
    value_error("project must be a project object")
}

/// save(data, name, project_dir): the new template's id. `created`: the
/// manifest's time (datetime.now().astimezone().isoformat(timespec="seconds")).
pub fn save(root: &str, data: &Json, name: &Json, project_dir: &str, home: &str, version: &str, created: &str) -> Result<String> {
    if !matches!(data, Json::Obj(_)) || !matches!(data.get("disc"), Some(Json::Obj(_))) {
        return not_project();
    }
    let mut name = name80(name);
    if name.is_empty() {
        let label = data.get("disc").unwrap().get("label").cloned().unwrap_or(Json::Null);
        name = if label.truthy() { label.to_str() } else { "project".into() };
    }
    let keep = structure(data)?;
    let never = recordings(data)?;
    pyos::makedirs(root, true)?;
    let base = slug(&name);
    let (mut tid, mut n) = (base.clone(), 1);
    while pyos::exists(&join(root, &tid)) {
        n += 1;
        tid = format!("{base}_{n}");
    }
    let folder = join(root, &tid);
    pyos::makedirs(&join(&folder, "assets"), false)?;
    let project_dir = realpath(project_dir);
    let mut files: Vec<(String, String)> = vec![];
    let mut place = |s: &str| -> Result<String> {
        if !ut::file_like(s) {
            return Ok(s.to_string());
        }
        if let Some((_, v)) = files.iter().find(|(k, _)| k == s) {
            return Ok(v.clone());
        }
        let full = realpath(&join(&project_dir, &expanduser(s, home)));
        if !pyos::isfile(&full) {
            return Ok(s.to_string());
        }
        let rel = if full.starts_with(&format!("{project_dir}/")) {
            relpath(&full, &project_dir)
        } else {
            let (stem, ext) = splitext(&basename(&full));
            let (mut rel, mut k) = (format!("media/{stem}{ext}"), 1);
            while files.iter().any(|(_, v)| *v == rel) || pyos::exists(&join_parts(&project_dir, &rel)) {
                k += 1;
                rel = format!("media/{stem}_{k}{ext}");
            }
            rel
        };
        if (never.contains(&build::normpath(&rel)) || never.contains(&build::normpath(s))) && !build::is_image(&rel) {
            return Ok(s.to_string());
        }
        let dst = join_parts(&join(&folder, "assets"), &rel);
        pyos::makedirs(&dirname(&dst), true)?;
        if !pyos::exists(&dst) {
            pyos::copy(&full, &dst, true)?;
        }
        files.push((s.to_string(), rel.clone()));
        Ok(rel)
    };
    let keep = walk(&keep, &mut place)?;
    let mut titles = vec![];
    for t in items_of(get_or(&keep, "titles", Json::Null)?)? {
        let id = item(&t, "id")?;
        let n = or(get_or(&t, "name", Json::Null)?, id.clone());
        titles.push(Json::Obj(vec![("id".into(), id), ("name".into(), n)]));
    }
    let mut menus = vec![];
    for m in items_of(get_or(&keep, "menus", Json::Null)?)? {
        menus.push(item(&m, "id")?);
    }
    let mut stored: Vec<String> = files.iter().map(|(_, v)| v.clone()).collect();
    stored.sort();
    stored.dedup();
    let manifest = Json::Obj(vec![
        ("name".into(), Json::Str(name)),
        ("created".into(), Json::str(created)),
        ("oncemore".into(), Json::str(version)),
        ("titles".into(), Json::Arr(titles)),
        ("menus".into(), Json::Arr(menus)),
        ("files".into(), Json::Arr(stored.into_iter().map(Json::Str).collect())),
    ]);
    dump(&join(&folder, PROJECT_FILENAME), &keep)?;
    dump(&join(&folder, "manifest.json"), &manifest)?;
    Ok(tid)
}

/// os.path.join(a, *rel.split("/"))
fn join_parts(a: &str, rel: &str) -> String {
    let mut p = a.to_string();
    for part in rel.split('/') {
        p = join(&p, part);
    }
    p
}

/// rename(tid, name)
pub fn rename(root: &str, tid: &Json, name: &Json, v313: bool) -> Result<()> {
    let name = name80(name);
    if name.is_empty() {
        return value_error("give the template a name");
    }
    let mut m = manifest(root, tid, v313)?;
    set(&mut m, "name", Json::Str(name))?;
    let path = join(&folder(root, tid)?, "manifest.json");
    crate::writes::put(&path, &m).map(|_| ())
}

/// delete(tid)
pub fn delete(root: &str, tid: &Json) -> Result<()> {
    let f = folder(root, tid)?;
    if !pyos::isdir(&f) {
        return raise("FileNotFoundError", f);
    }
    pyos::rmtree(&f);
    Ok(())
}

/// _asset(tid, rel): the stored copy of project path `rel`
pub fn asset(root: &str, tid: &Json, rel: &Json) -> Result<String> {
    let Json::Str(rel) = rel else {
        return no_attr(rel, "split");
    };
    let parts: Vec<&str> = rel.split('/').collect();
    if rel.is_empty() || isabs(rel) || parts.contains(&"..") || rel.contains('\\') {
        return oncemore(
            "OncemoreError",
            format!("project template {} names a file outside it: {rel}", tid.repr()),
            vec![],
        );
    }
    Ok(join_parts(&join(&folder(root, tid)?, "assets"), rel))
}

/// slots(data): the ids of the titles with nothing to build from yet
pub fn slots(data: &Json) -> Result<Json> {
    let mut out = vec![];
    for t in items_of(get_or(data, "titles", Json::Null)?)? {
        let mut any = false;
        for k in ["source", "slideshow", "clips"] {
            if has(&t, k)? {
                any = true;
                break;
            }
        }
        if !any {
            out.push(item(&t, "id")?);
        }
    }
    Ok(Json::Arr(out))
}

/// new(tid, folder, force): {project, slots, files}
pub fn new(root: &str, tid: &Json, target: &str, force: bool, v313: bool) -> Result<Json> {
    let data = project_of(root, tid, v313)?;
    let man = manifest(root, tid, v313)?;
    let path = join(target, PROJECT_FILENAME);
    if pyos::exists(&path) && !force {
        return oncemore(
            "OncemoreError",
            format!("{target} already has a project"),
            vec![("hint", Json::str("Choose an empty folder for the new project."))],
        );
    }
    crate::writes::folder(&join(target, "media"))?;
    pyos::makedirs(&join(target, "media"), true)?;
    let real = realpath(target);
    let mut copied = vec![];
    for rel in items_of(get_or(&man, "files", Json::Null)?)? {
        let src = asset(root, tid, &rel)?;
        let r = rel.as_str().unwrap_or("");
        let dst = join_parts(&real, r);
        if !pyos::isfile(&src) {
            continue;
        }
        if pyos::exists(&dst) {
            if !same(&src, &dst)? {
                return oncemore(
                    "OncemoreError",
                    format!("{r} is already in {target} and is another file"),
                    vec![("hint", Json::str("Choose an empty folder for the new project."))],
                );
            }
            continue;
        }
        pyos::makedirs(&dirname(&dst), true)?;
        pyos::copy(&src, &dst, true)?;
        copied.push(rel.clone());
    }
    crate::writes::replace(&path, &data)?;
    Ok(Json::Obj(vec![
        ("project".into(), Json::Str(path)),
        ("slots".into(), slots(&data)?),
        ("files".into(), Json::Arr(copied)),
    ]))
}

// -- Import from template ---------------------------------------------------------------

/// _free_id(want, taken)
pub fn free_id(want: &Json, taken: &Set) -> Result<Json> {
    if !taken.has(want)? {
        return Ok(want.clone());
    }
    let Json::Str(w) = want else {
        return raise("TypeError", format!("'{}' object is not subscriptable", want.class()));
    };
    let mut n: usize = 2;
    loop {
        let keep = (MAX_ID as i64) - (n.to_string().len() as i64) - 1;
        let head: String = py_slice(w, keep);
        let cand = format!("{head}-{n}");
        if !taken.has_str(&cand) {
            return Ok(Json::Str(cand));
        }
        n += 1;
    }
}

/// s[:k] (k may be negative)
fn py_slice(s: &str, k: i64) -> String {
    let len = s.chars().count() as i64;
    let k = if k < 0 { (len + k).max(0) } else { k.min(len) };
    s.chars().take(k as usize).collect()
}

/// A renamed-ids map: (old id, new id) in order.
pub type Renamed = Vec<(Json, Json)>;

pub fn renamed_get(r: &Renamed, k: &Json) -> Option<Json> {
    r.iter().rev().find(|(a, _)| py_eq(a, k)).map(|(_, v)| v.clone())
}

pub fn renamed_set(r: &mut Renamed, k: Json, v: Json) -> Result<()> {
    if matches!(k, Json::Arr(_) | Json::Obj(_)) {
        return unhashable(&k);
    }
    match r.iter_mut().find(|(a, _)| py_eq(a, &k)) {
        Some(e) => e.1 = v,
        None => r.push((k, v)),
    }
    Ok(())
}

/// a dict with keys json.dumps would write (None as "null", numbers as text)
pub fn renamed_json(r: &Renamed) -> Json {
    Json::Obj(r.iter().map(|(k, v)| (key_text(k), v.clone())).collect())
}

pub fn key_text(k: &Json) -> String {
    match k {
        Json::Str(s) => s.clone(),
        Json::Null => "null".into(),
        Json::Bool(true) => "true".into(),
        Json::Bool(false) => "false".into(),
        other => json::dumps(other),
    }
}

/// _relink(value, renamed): menu:<old> to menu:<new> in every string
pub fn relink(value: &Json, renamed: &Renamed) -> Result<Json> {
    if renamed.is_empty() {
        return Ok(value.clone());
    }
    let keys: Vec<Json> = renamed.iter().map(|(k, _)| k.clone()).collect();
    let alts = by_length(&keys)?;
    let repl = |alt: &str| -> String {
        let to = renamed_get(renamed, &Json::str(alt)).unwrap_or(Json::Null);
        format!("menu:{}", to.as_str().unwrap_or(""))
    };
    walk(value, &mut |s: &str| Ok(sub_links(s, &alts, true, false, &repl)))
}

/// _made_menus(data, project_dir): menu:<id> of every menu the project
/// has once it is read, the ones it makes itself too; empty when it
/// cannot be read
pub fn made_menus(data: &Json, project_dir: &str, host: &dyn Host) -> Vec<String> {
    match build::made_menu_ids(data, &join(project_dir, PROJECT_FILENAME), project_dir, host) {
        Some(ids) => ids.into_iter().map(|i| format!("menu:{i}")).collect(),
        None => vec![],
    }
}

/// chapter_pages(first)
pub fn chapter_pages(first: &Json, taken: &mut Set) {
    let f = first.to_str();
    for n in 2..=MAX_PAGES {
        taken.add_str(&format!("{f}_{n}"));
    }
}

/// taken_menu_ids(data)
pub fn taken_menu_ids(data: &Json) -> Result<Set> {
    let mut taken = Set::new();
    for m in items_of(get_or(data, "menus", Json::Null)?)? {
        taken.add(&get_or(&m, "id", Json::Null)?)?;
    }
    for t in items_of(get_or(data, "titles", Json::Null)?)? {
        let cm = get_or(&t, "auto_chapter_menu", Json::Null)?;
        if cm.truthy() {
            let id = if matches!(cm, Json::Obj(_)) { cm.get("id").cloned().unwrap_or(Json::Null) } else { Json::Null };
            let first = if id.truthy() { id } else { Json::Str(format!("chapters_{}", item(&t, "id")?.to_str())) };
            taken.add(&first)?;
            chapter_pages(&first, &mut taken);
        }
    }
    Ok(taken)
}

/// placer(source_of, project_dir, write, placed): place(s)
pub fn place(
    s: &str,
    source: Option<String>,
    project_dir: &str,
    write: bool,
    placed: &mut Vec<(String, String)>,
) -> Result<String> {
    if let Some((_, v)) = placed.iter().find(|(k, _)| k == s) {
        return Ok(v.clone());
    }
    let Some(src) = source.filter(|p| !p.is_empty()) else {
        return Ok(s.to_string());
    };
    if !pyos::isfile(&src) {
        return Ok(s.to_string());
    }
    let media = join(project_dir, "media");
    let (stem, ext) = splitext(&basename(s));
    let (mut dst, mut k) = (join(&media, &format!("{stem}{ext}")), 1);
    loop {
        let taken = placed.iter().any(|(_, v)| *v == format!("media/{}", basename(&dst)));
        let other = pyos::exists(&dst) && !same(&src, &dst)?;
        if !(other || taken) {
            break;
        }
        k += 1;
        dst = join(&media, &format!("{stem}_{k}{ext}"));
    }
    if write && !pyos::exists(&dst) {
        pyos::makedirs(&media, true)?;
        pyos::copy(&src, &dst, true)?;
    }
    let v = format!("media/{}", basename(&dst));
    placed.push((s.to_string(), v.clone()));
    Ok(v)
}

/// fix_links(buttons, ok)
pub fn fix_links(buttons: &mut [Json], ok: &dyn Fn(&Json) -> Result<bool>) -> Result<()> {
    for b in buttons.iter_mut() {
        if !ok(&get_or(b, "action", Json::Null)?)? {
            set(b, "action", Json::str("stop"))?;
            pop(b, "override")?;
            pop(b, "transition")?;
            pop(b, "thumbnail")?;
        }
        if !ok(&get_or(b, "override", Json::Null)?)? {
            pop(b, "override")?;
        }
    }
    Ok(())
}

/// fix_links on `v.get("buttons") or []` of a dict, in place
pub fn fix_buttons_of(v: &mut Json, ok: &dyn Fn(&Json) -> Result<bool>) -> Result<()> {
    let b = get_or(v, "buttons", Json::Null)?;
    if !b.truthy() {
        return Ok(());
    }
    match v {
        Json::Obj(items) => match items.iter_mut().find(|(k, _)| k == "buttons").map(|(_, x)| x) {
            Some(Json::Arr(list)) => fix_links(list, ok),
            Some(other) => {
                let mut list = iterate(other)?;
                fix_links(&mut list, ok)
            }
            None => Ok(()),
        },
        _ => Ok(()),
    }
}

/// targets(out) | made_menus(out, project_dir), as a list of strings
pub fn checker_targets(out: &Json, project_dir: &str, host: &dyn Host) -> Result<Vec<String>> {
    let mut t = ut::targets(out)?;
    for m in made_menus(out, project_dir, host) {
        if !t.contains(&m) {
            t.push(m);
        }
    }
    Ok(t)
}

/// What import_parts is asked: the template and the parts.
pub struct Parts {
    pub menus: bool,
    pub disc: bool,
    pub titles: bool,
    pub write: bool,
}

/// import_parts(tid, data, project_dir, menus, disc, titles, write):
/// (the new project JSON, the report)
pub fn import_parts(
    root: &str,
    tid: &Json,
    data: &Json,
    project_dir: &str,
    parts: &Parts,
    host: &dyn Host,
    v313: bool,
) -> Result<(Json, Json)> {
    if !matches!(data, Json::Obj(_)) || !matches!(data.get("disc"), Some(Json::Obj(_))) {
        return not_project();
    }
    let tpl = project_of(root, tid, v313)?;
    let man = manifest(root, tid, v313)?;
    let mut out = data.clone();
    let mut r_menus: Vec<Json> = vec![];
    let mut r_disc: Vec<Json> = vec![];
    let mut r_titles: Vec<Json> = vec![];
    let mut skipped: Vec<Json> = vec![];
    let project_dir = realpath(project_dir);
    let mut stored = Set::new();
    for f in items_of(get_or(&man, "files", Json::Null)?)? {
        stored.add(&f)?;
    }
    let mut placed: Vec<(String, String)> = vec![];
    let place_s = |s: &str, placed: &mut Vec<(String, String)>| -> Result<String> {
        let src = if stored.has_str(s) { Some(asset(root, tid, &Json::str(s))?) } else { None };
        place(s, src, &project_dir, parts.write, placed)
    };
    let mut taken = taken_menu_ids(&out)?;
    let mut renamed: Renamed = vec![];
    let mut new_menus = vec![];
    if parts.menus {
        for m in items_of(get_or(&tpl, "menus", Json::Null)?)? {
            let id = item(&m, "id")?;
            let nid = free_id(&id, &taken)?;
            taken.add(&nid)?;
            if !py_eq(&nid, &id) {
                renamed_set(&mut renamed, id, nid)?;
            }
            new_menus.push(m);
        }
    }
    // the project's titles by id (the last of an id wins, as a dict)
    let titles_of = |out: &Json| -> Result<Vec<Json>> { items_of(get_or(out, "titles", Json::Null)?) };
    let mut mine: Vec<(Json, usize)> = vec![];
    for (i, t) in titles_of(&out)?.iter().enumerate() {
        let id = get_or(t, "id", Json::Null)?;
        if matches!(id, Json::Arr(_) | Json::Obj(_)) {
            return unhashable(&id);
        }
        match mine.iter_mut().find(|(k, _)| py_eq(k, &id)) {
            Some(e) => e.1 = i,
            None => mine.push((id, i)),
        }
    }
    let mut pending: Vec<(usize, &'static str, Json)> = vec![];
    if parts.titles {
        for tt in items_of(get_or(&tpl, "titles", Json::Null)?)? {
            let tid_ = get_or(&tt, "id", Json::Null)?;
            if matches!(tid_, Json::Arr(_) | Json::Obj(_)) {
                return unhashable(&tid_);
            }
            let Some((_, i)) = mine.iter().find(|(k, _)| py_eq(k, &tid_)) else {
                skipped.push(Json::Obj(vec![
                    ("title".into(), tid_),
                    ("why".into(), Json::str("not in this project")),
                ]));
                continue;
            };
            for k in TITLE_KEYS {
                if k == "remote_menu" && has(&tt, k)? {
                    let v = item(&tt, k)?;
                    if matches!(v, Json::Arr(_) | Json::Obj(_)) {
                        return unhashable(&v);
                    }
                    pending.push((*i, k, renamed_get(&renamed, &v).unwrap_or(v)));
                } else if has(&tt, k)? {
                    pending.push((*i, k, relink(&item(&tt, k)?, &renamed)?));
                }
            }
        }
    }
    fn title_mut(out: &mut Json, i: usize) -> &mut Json {
        match out {
            Json::Obj(items) => match items.iter_mut().find(|(k, _)| k == "titles").map(|(_, v)| v) {
                Some(Json::Arr(list)) => &mut list[i],
                _ => unreachable!(),
            },
            _ => unreachable!(),
        }
    }
    for (i, k, v) in &pending {
        if *k == "auto_chapter_menu" {
            let v = walk(v, &mut |s| place_s(s, &mut placed))?;
            let t = title_mut(&mut out, *i);
            set(t, k, v)?;
            let id = item(t, "id")?;
            if !in_list(&id, &r_titles) {
                r_titles.push(id);
            }
        }
    }
    let mut added = vec![];
    for m in new_menus {
        let mut m = walk(&relink(&m, &renamed)?, &mut |s| place_s(s, &mut placed))?;
        let id = item(&m, "id")?;
        let nid = renamed_get(&renamed, &id).unwrap_or(id);
        set(&mut m, "id", nid)?;
        added.push(m);
    }
    let mut menus = items_of(get_or(&out, "menus", Json::Null)?)?;
    let n_before = menus.len();
    menus.extend(added);
    set(&mut out, "menus", Json::Arr(menus))?;
    let targets = checker_targets(&out, &project_dir, host)?;
    let ok = |a: &Json| ut::link_ok(a, &targets);
    {
        let Json::Arr(menus) = obj_mut(&mut out).iter_mut().find(|(k, _)| k == "menus").map(|(_, v)| v).unwrap() else {
            unreachable!()
        };
        for m in menus[n_before..].iter_mut() {
            fix_buttons_of(m, &ok)?;
            if !ok(&get_or(m, "end_action", Json::Null)?)? {
                pop(m, "end_action")?;
            }
            r_menus.push(item(m, "id")?);
        }
    }
    for (i, k, v) in pending {
        if k == "auto_chapter_menu" {
            continue;
        }
        let good = match k {
            "remote_menu" => targets.contains(&format!("menu:{}", v.to_str())),
            "end_action" => ok(&v)?,
            _ => true,
        };
        let t = title_mut(&mut out, i);
        if good {
            set(t, k, v)?;
            let id = item(t, "id")?;
            if !in_list(&id, &r_titles) {
                r_titles.push(id);
            }
        } else {
            skipped.push(Json::Obj(vec![
                ("title".into(), item(t, "id")?),
                ("key".into(), Json::str(k)),
                ("value".into(), v),
                ("why".into(), Json::str("the project has no such link")),
            ]));
        }
    }
    if parts.disc {
        let tdisc = get_or(&tpl, "disc", Json::Obj(vec![]))?;
        let old_theme = or(get_or(&item(&out, "disc")?, "theme", Json::Null)?, Json::Obj(vec![]));
        for k in DISC_KEYS {
            if !has(&tdisc, k)? {
                continue;
            }
            let v = relink(&item(&tdisc, k)?, &renamed)?;
            if (k == "first_play" || k == "title_key") && !ok(&v)? {
                skipped.push(Json::Obj(vec![
                    ("disc".into(), Json::str(k)),
                    ("value".into(), v),
                    ("why".into(), Json::str("the project has no such link")),
                ]));
                continue;
            }
            let v = walk(&v, &mut |s| place_s(s, &mut placed))?;
            let d = obj_mut(&mut out).iter_mut().find(|(k, _)| k == "disc").map(|(_, v)| v).unwrap();
            set(d, k, v)?;
            r_disc.push(Json::str(k));
        }
        let now = or(get_or(&item(&out, "disc")?, "theme", Json::Null)?, Json::Obj(vec![]));
        if !py_eq(&now, &old_theme) {
            crate::silencechapters::retheme_all(&mut out, &old_theme)?;
        }
    }
    let mut files: Vec<String> = placed.iter().map(|(_, v)| v.clone()).collect();
    files.sort();
    files.dedup();
    let report = Json::Obj(vec![
        ("menus".into(), Json::Arr(r_menus)),
        ("renamed".into(), renamed_json(&renamed)),
        ("disc".into(), Json::Arr(r_disc)),
        ("titles".into(), Json::Arr(r_titles)),
        ("skipped".into(), Json::Arr(skipped)),
        ("files".into(), Json::Arr(files.into_iter().map(Json::Str).collect())),
    ]);
    Ok((out, report))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn links_renamed() {
        let r: Renamed = vec![(Json::str("main"), Json::str("main-2")), (Json::str("m"), Json::str("m-2"))];
        let v = relink(&Json::str("menu:main menu:m:b xmenu:m menu:main_x menu:m"), &r).unwrap();
        assert_eq!(v, Json::str("menu:main-2 menu:m-2:b xmenu:m menu:main_x menu:m-2"));
        let alts = vec!["a".to_string()];
        assert_eq!(sub_links("go menu:a:b2 menu:ab", &alts, false, true, &|_| "X".into()), "go X menu:ab");
    }

    #[test]
    fn ids() {
        let mut t = Set::new();
        t.add_str("x");
        t.add_str("x-2");
        assert_eq!(free_id(&Json::str("x"), &t).unwrap(), Json::str("x-3"));
        assert_eq!(slug("  Été 2026! "), "t_2026");
        assert_eq!(slug("!!"), "project");
    }
}
