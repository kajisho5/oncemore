//! clipboard: copy and paste between projects (Edit > Copy / Paste;
//! DECISIONS §205), step 8c (DECISIONS §421).
//!
//! The app puts the copied menus, titles, playlists or menu objects on the
//! system clipboard as a JSON payload of its own type; another project's
//! app sends that payload to the server, and `paste` brings it in the way
//! Import from template does (projecttemplates). The module never reads
//! the system clipboard itself: the payload is given.

use crate::build::{self, Host};
use crate::errors::{oncemore, raise, value_error, Result};
use crate::json::{py_eq, Json};
use crate::projecttemplates::{
    self as pt, fix_buttons_of, fix_links, item, key_text, pop, renamed_get, renamed_set, set, unhashable, Renamed, Set,
};
use crate::pyos;
use crate::pypath::{basename, expanduser, isabs, join, splitext};
use crate::usertemplates::{self as ut, get_or, iterate, no_attr, realpath, walk};

pub const TYPE: &str = "oncemore/clipboard";
pub const VERSION: i64 = 1;
pub const KINDS: [&str; 4] = ["menu", "title", "playlist", "elements"];

fn same_letter(c: char, p: char) -> bool {
    c.to_ascii_lowercase() == p
        || (p == 'i' && (c == '\u{130}' || c == '\u{131}'))
        || (p == 'k' && c == '\u{212a}')
        || (p == 's' && c == '\u{17f}')
}

const EXTENSIONS: [&str; 42] = [
    "mp4", "m4v", "mov", "mkv", "avi", "mpg", "mpeg", "m2ts", "mts", "ts", "vob", "webm", "dv", "wav", "aif", "aiff",
    "mp3", "m4a", "aac", "ac3", "flac", "png", "jpg", "jpeg", "bmp", "tif", "tiff", "gif", "webp", "psd", "psb",
    "ttf", "otf", "ttc", "srt", "vtt", "ass", "ssa", "scc", "sup", "txt", "m2v",
];

/// _FILE_RE.search(s): usertemplates' extensions and the subtitle files'
pub fn file_like(s: &str) -> bool {
    let chars: Vec<char> = s.chars().collect();
    let mut ends = vec![chars.len()];
    if chars.last() == Some(&'\n') {
        ends.push(chars.len() - 1);
    }
    ends.into_iter().any(|end| {
        EXTENSIONS.iter().any(|ext| {
            let n = ext.len();
            end > n
                && chars[end - n - 1] == '.'
                && chars[end - n..end].iter().zip(ext.chars()).all(|(&c, p)| same_letter(c, p))
        })
    })
}

fn is_dict(v: &Json) -> bool {
    matches!(v, Json::Obj(_))
}

/// read(payload): the payload, checked
pub fn read(payload: &Json) -> Result<Json> {
    if !is_dict(payload) || !matches!(payload.get("type"), Some(Json::Str(t)) if t == TYPE) {
        return oncemore(
            "OncemoreError",
            "the clipboard has nothing oncemore can paste",
            vec![("code", Json::str("paste_nothing"))],
        );
    }
    let g = |k: &str| payload.get(k).cloned().unwrap_or(Json::Null);
    let items = g("items");
    let titles = payload.get("titles").cloned().unwrap_or(Json::Arr(vec![]));
    let all_dicts = |v: &Json| v.as_arr().is_some_and(|a| a.iter().all(is_dict));
    let kind_ok = matches!(g("kind"), Json::Str(ref k) if KINDS.contains(&k.as_str()));
    let bad = !py_eq(&g("version"), &Json::Int(VERSION))
        || !kind_ok
        || !matches!(items, Json::Arr(ref a) if !a.is_empty())
        || !all_dicts(&items)
        || !matches!(g("from"), Json::Str(_))
        || !matches!(titles, Json::Arr(_))
        || !all_dicts(&titles)
        || (g("kind").as_str() == Some("playlist")
            && (!matches!(g("titles"), Json::Arr(_))
                || !items.as_arr().unwrap().iter().all(|x| matches!(x.get("items"), Some(Json::Arr(_))))));
    if bad {
        return oncemore(
            "OncemoreError",
            "what the clipboard holds is from another version of oncemore",
            vec![("code", Json::str("paste_version"))],
        );
    }
    Ok(payload.clone())
}

/// _source_dir(payload)
fn source_dir(payload: &Json, home: &str) -> Result<String> {
    let from = payload.get("from").and_then(|f| f.as_str()).unwrap_or("");
    let src = realpath(&expanduser(from, home));
    if !pyos::isfile(&join(&src, pt::PROJECT_FILENAME)) {
        return oncemore(
            "OncemoreError",
            format!("the project it was copied from is gone: {from}"),
            vec![("hint", Json::str("Open that project and copy again.")), ("code", Json::str("paste_source_gone"))],
        );
    }
    Ok(src)
}

fn items_of(v: Json) -> Result<Vec<Json>> {
    if !v.truthy() {
        return Ok(vec![]);
    }
    iterate(&v)
}

/// _recordings(titles): the recordings a title is made of (linked)
fn recordings(titles: &[Json]) -> Result<Vec<String>> {
    let mut rec = pt::recordings(&Json::Obj(vec![("titles".into(), Json::Arr(titles.to_vec()))]))?;
    let mut subs: Vec<String> = vec![];
    for t in titles {
        for s in items_of(get_or(t, "subtitles", Json::Null)?)? {
            // (2.0: a picture subtitle inside a recording is linked with it)
            if s.get("stream").is_some() {
                continue;
            }
            if let Json::Str(f) = get_or(&s, "file", Json::Null)? {
                subs.push(build::normpath(&f));
            }
        }
        let cap = get_or(t, "captions", Json::Null)?;
        let cap = if is_dict(&cap) { cap.get("file").cloned().unwrap_or(Json::Null) } else { cap };
        if let Json::Str(c) = cap {
            subs.push(build::normpath(&c));
        }
    }
    rec.extend(titles.iter().flat_map(crate::soundmix::files).map(|f| build::normpath(&f)));
    Ok(rec.into_iter().filter(|r| !build::is_image(r) && !subs.contains(r)).collect())
}

fn islink(p: &str) -> bool {
    std::fs::symlink_metadata(p).is_ok_and(|m| m.file_type().is_symlink())
}

fn dead(p: &str) -> bool {
    islink(p) && !pyos::exists(p)
}

/// _linker's link(s): a link in this project's media/ to the source's file
fn link(s: &str, src: &str, project_dir: &str, write: bool, linked: &mut Vec<(String, String)>) -> Result<String> {
    if let Some((_, v)) = linked.iter().find(|(k, _)| k == s) {
        return Ok(v.clone());
    }
    let media = join(project_dir, "media");
    let full = realpath(&join(src, s));
    let (stem, ext) = splitext(&basename(s));
    let (mut dest, mut n) = (crate::writes::numbered(&media, &stem, &ext, 1), 2);
    while pyos::lexists(&dest) && realpath(&dest) != full && !dead(&dest) {
        dest = crate::writes::numbered(&media, &stem, &ext, n);
        n += 1;
    }
    if write && dead(&dest) {
        pyos::remove(&dest)?;
    }
    if write && !pyos::lexists(&dest) {
        pyos::makedirs(&media, true)?;
        if pyos::symlink(&full, &dest).is_err() {
            linked.push((s.to_string(), full.clone()));
            return Ok(full);
        }
    }
    let v = format!("media/{}", basename(&dest));
    linked.push((s.to_string(), v.clone()));
    Ok(v)
}

/// re.sub(r"[^A-Za-z0-9_-]+", "_", s)
fn id_chars(s: &str) -> String {
    let mut out = String::new();
    let mut run = false;
    for c in s.chars() {
        if c.is_ascii_alphanumeric() || c == '_' || c == '-' {
            out.push(c);
            run = false;
        } else if !run {
            out.push('_');
            run = true;
        }
    }
    out
}

/// _free(want, taken, stem)
pub fn free(want: &Json, taken: &Set, stem: &str) -> Result<Json> {
    let w = if want.truthy() { want.to_str() } else { stem.to_string() };
    let mut w: String = id_chars(&w).chars().take(pt::MAX_ID).collect();
    if w.is_empty() {
        w = stem.to_string();
    }
    pt::free_id(&Json::Str(w), taken)
}

/// _follow(action, renamed)
fn follow(action: &Json, renamed: &Renamed) -> Json {
    let Json::Str(a) = action else {
        return action.clone();
    };
    let mut parts: Vec<String> = a.split(':').map(str::to_string).collect();
    if (parts[0] == "title" || parts[0] == "chapter") && parts.len() > 1 {
        if let Some(new) = renamed_get(renamed, &Json::Str(parts[1].clone())) {
            parts[1] = new.to_str();
        }
    }
    Json::Str(parts.join(":"))
}

/// int(x)
fn py_int(v: &Json) -> Result<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        Json::Bool(b) => Ok(*b as i64),
        Json::Float(x) if x.is_finite() => Ok(x.trunc() as i64),
        Json::Float(x) => raise(
            if x.is_nan() { "ValueError" } else { "OverflowError" },
            if x.is_nan() { "cannot convert float NaN to integer" } else { "cannot convert float infinity to integer" },
        ),
        Json::Str(s) => {
            let t = crate::unicode::strip(s).replace('_', "");
            t.parse::<i64>()
                .map_err(|_| crate::errors::PyErr {
                    kind: "ValueError".into(),
                    message: format!("invalid literal for int() with base 10: {}", crate::py::repr_str(s)),
                })
        }
        other => raise(
            "TypeError",
            format!("int() argument must be a string, a bytes-like object or a real number, not '{}'", other.class()),
        ),
    }
}

/// re.sub(r"\d+$", "", s)
fn strip_digits(s: &str) -> String {
    let chars: Vec<char> = s.chars().collect();
    let mut end = chars.len();
    let nl = chars.last() == Some(&'\n');
    // ($ matches at the end and before a last newline; the match before the
    // newline is found first and the one at the end cannot follow it)
    let mut k = end;
    while k > 0 && crate::unicode::digit(chars[k - 1]) {
        k -= 1;
    }
    if k < end {
        return chars[..k].iter().collect();
    }
    if nl {
        end -= 1;
        let mut k = end;
        while k > 0 && crate::unicode::digit(chars[k - 1]) {
            k -= 1;
        }
        if k < end {
            let mut out: String = chars[..k].iter().collect();
            out.push('\n');
            return out;
        }
    }
    s.to_string()
}

fn list_mut<'a>(v: &'a mut Json, key: &str) -> Option<&'a mut Vec<Json>> {
    match v {
        Json::Obj(items) => match items.iter_mut().find(|(k, _)| k == key).map(|(_, x)| x) {
            Some(Json::Arr(list)) => Some(list),
            _ => None,
        },
        _ => None,
    }
}

/// targets for _checker(out, project_dir)
fn checker(out: &Json, project_dir: &str, host: &dyn Host) -> Result<Vec<String>> {
    pt::checker_targets(out, project_dir, host)
}

/// paste(payload, data, project_dir, menu_id, page, write): (the new project
/// JSON, the report)
#[allow(clippy::too_many_arguments)]
pub fn paste(
    payload: &Json,
    data: &Json,
    project_dir: &str,
    menu_id: &Json,
    page: &Json,
    write: bool,
    home: &str,
    host: &dyn Host,
) -> Result<(Json, Json)> {
    let payload = read(payload)?;
    if !is_dict(data) || !is_dict(data.get("disc").unwrap_or(&Json::Null)) {
        return value_error("project must be a project object");
    }
    let src = source_dir(&payload, home)?;
    let project_dir = realpath(project_dir);
    let kind = payload.get("kind").and_then(|k| k.as_str()).unwrap_or("").to_string();
    let mut items = payload.get("items").and_then(|i| i.as_arr()).cloned().unwrap_or_default();
    let mut playlists = None;
    if kind == "playlist" {
        playlists = Some(items);
        items = items_of(payload.get("titles").cloned().unwrap_or(Json::Null))?;
    }
    let mut out = data.clone();
    let mut added_r: Vec<Json> = vec![];
    let mut renamed: Renamed = vec![];
    let mut unlinked: Vec<Json> = vec![];
    let same = src == project_dir;
    let never = recordings(if kind == "title" || kind == "playlist" { &items } else { &[] })?;
    let mut placed: Vec<(String, String)> = vec![];
    let mut linked: Vec<(String, String)> = vec![];
    let source_of = |s: &str| -> Option<String> {
        if same || isabs(s) || !file_like(s) {
            return None;
        }
        let full = build::normpath(&join(&src, s));
        if !full.starts_with(&format!("{src}/")) {
            return None;
        }
        Some(full)
    };
    let mut place = |s: &str| -> Result<String> {
        let full = source_of(s);
        if let Some(f) = &full {
            if never.contains(&build::normpath(s)) && pyos::isfile(f) {
                return link(s, &src, &project_dir, write, &mut linked);
            }
        }
        pt::place(s, full, &project_dir, write, &mut placed)
    };
    let mut titles_r: Option<Vec<Json>> = None;
    let mut pl_renamed: Option<Json> = None;
    if kind == "menu" {
        let mut taken = pt::taken_menu_ids(&out)?;
        for m in &items {
            let id = m.get("id").cloned().unwrap_or(Json::Null);
            let nid = free(&id, &taken, "menu")?;
            taken.add(&nid)?;
            if !py_eq(&nid, &id) {
                renamed_set(&mut renamed, id, nid)?;
            }
        }
        let mut added = vec![];
        for m in &items {
            let mut m = walk(&pt::relink(m, &renamed)?, &mut place)?;
            let id = get_or(&m, "id", Json::Null)?;
            if matches!(id, Json::Arr(_) | Json::Obj(_)) {
                return unhashable(&id);
            }
            set(&mut m, "id", renamed_get(&renamed, &id).unwrap_or(id))?;
            added.push(m);
        }
        let mut menus = items_of(get_or(&out, "menus", Json::Null)?)?;
        let n0 = menus.len();
        menus.extend(added);
        set(&mut out, "menus", Json::Arr(menus))?;
        let targets = checker(&out, &project_dir, host)?;
        let ok = |a: &Json| ut::link_ok(a, &targets);
        for m in list_mut(&mut out, "menus").unwrap()[n0..].iter_mut() {
            fix_buttons_of(m, &ok)?;
            if !ok(&get_or(m, "end_action", Json::Null)?)? {
                pop(m, "end_action")?;
            }
            added_r.push(item(m, "id")?);
        }
    } else if kind == "title" || kind == "playlist" {
        let mut tids = Set::new();
        for t in items_of(get_or(&out, "titles", Json::Null)?)? {
            tids.add(&get_or(&t, "id", Json::Null)?)?;
        }
        let mut taken = pt::taken_menu_ids(&out)?;
        let mut added = vec![];
        for t in &items {
            let old = t.get("id").cloned().unwrap_or(Json::Null);
            let nid = free(&old, &tids, "t")?;
            tids.add(&nid)?;
            if !py_eq(&nid, &old) {
                renamed_set(&mut renamed, old, nid.clone())?;
            }
            let mut t = walk(t, &mut place)?;
            set(&mut t, "id", nid.clone())?;
            let cm = t.get("auto_chapter_menu").cloned().unwrap_or(Json::Null);
            if cm.truthy() {
                let mut cmd = if is_dict(&cm) { cm } else { Json::Obj(vec![]) };
                let id = cmd.get("id").cloned().unwrap_or(Json::Null);
                let mut first = if id.truthy() { id } else { Json::Str(format!("chapters_{}", nid.to_str())) };
                if taken.has(&first)? {
                    first = free(&first, &taken, "chapters")?;
                    set(&mut cmd, "id", first.clone())?;
                    set(&mut t, "auto_chapter_menu", cmd)?;
                }
                taken.add(&first)?;
                pt::chapter_pages(&first, &mut taken);
            }
            added.push(t);
        }
        let mut titles = items_of(get_or(&out, "titles", Json::Null)?)?;
        let n0 = titles.len();
        titles.extend(added);
        set(&mut out, "titles", Json::Arr(titles))?;
        let targets = checker(&out, &project_dir, host)?;
        let ok = |a: &Json| ut::link_ok(a, &targets);
        let taken_now = pt::taken_menu_ids(&out)?;
        let mut menus: Vec<String> = taken_now.sorted_strs().iter().map(|m| format!("menu:{m}")).collect();
        menus.extend(taken_now.others().iter().map(|m| format!("menu:{}", m.to_str())));
        for t in list_mut(&mut out, "titles").unwrap()[n0..].iter_mut() {
            let tid = item(t, "id")?;
            if t.has("end_action") {
                let f = follow(t.get("end_action").unwrap(), &renamed);
                set(t, "end_action", f)?;
            }
            if !ok(&get_or(t, "end_action", Json::Null)?)? {
                let v = pt::pop_req(t, "end_action")?;
                unlinked.push(Json::Obj(vec![
                    ("title".into(), tid.clone()),
                    ("key".into(), Json::str("end_action")),
                    ("value".into(), v),
                ]));
            }
            let rm = get_or(t, "remote_menu", Json::Null)?;
            if rm.truthy() && !menus.contains(&format!("menu:{}", rm.to_str())) {
                let v = pt::pop_req(t, "remote_menu")?;
                unlinked.push(Json::Obj(vec![
                    ("title".into(), tid.clone()),
                    ("key".into(), Json::str("remote_menu")),
                    ("value".into(), v),
                ]));
            }
            if let Some(cm) = match t {
                Json::Obj(items) => items.iter_mut().find(|(k, _)| k == "auto_chapter_menu").map(|(_, v)| v),
                _ => None,
            } {
                if is_dict(cm) && !ok(&cm.get("back").cloned().unwrap_or(Json::Null))? {
                    let v = pt::pop_req(cm, "back")?;
                    unlinked.push(Json::Obj(vec![
                        ("title".into(), tid.clone()),
                        ("key".into(), Json::str("auto_chapter_menu.back")),
                        ("value".into(), v),
                    ]));
                }
            }
            fix_buttons_of(t, &ok)?;
            added_r.push(tid);
        }
        if let Some(pls) = playlists {
            titles_r = Some(std::mem::take(&mut added_r));
            pl_renamed = Some(paste_playlists(
                &mut out,
                &pls,
                &renamed,
                titles_r.as_ref().unwrap(),
                &mut added_r,
                &mut unlinked,
                &project_dir,
                host,
            )?);
        }
    } else {
        let menus = items_of(get_or(&out, "menus", Json::Null)?)?;
        let mut at = None;
        for (i, m) in menus.iter().enumerate() {
            if py_eq(&get_or(m, "id", Json::Null)?, menu_id) {
                at = Some(i);
                break;
            }
        }
        let Some(at) = at else {
            return oncemore(
                "OncemoreError",
                "open the menu to paste into first",
                vec![("code", Json::str("paste_no_menu"))],
            );
        };
        let mut mm = menus[at].clone();
        let mut ids = Set::new();
        for b in items_of(get_or(&mm, "buttons", Json::Null)?)? {
            ids.add(&get_or(&b, "id", Json::Null)?)?;
        }
        let lists = [("button", "buttons"), ("text", "texts"), ("shape", "shapes"), ("image", "images")];
        let mut adds: Vec<(String, usize)> = vec![];
        for el in &items {
            let k = el.get("kind").cloned().unwrap_or(Json::Null);
            if matches!(k, Json::Arr(_) | Json::Obj(_)) {
                return unhashable(&k);
            }
            let it = el.get("it").cloned().unwrap_or(Json::Null);
            let Some((kname, lname)) = lists.iter().find(|(n, _)| k.as_str() == Some(n)) else {
                continue;
            };
            if !is_dict(&it) {
                continue;
            }
            let mut it = walk(&it, &mut place)?;
            if *kname == "button" {
                let old = it.get("id").cloned().unwrap_or(Json::Null);
                let nid = if ids.has(&old)? || !old.truthy() {
                    let base = strip_digits(&(if old.truthy() { old.to_str() } else { String::new() }));
                    let base = if base.is_empty() { "button".to_string() } else { base };
                    free(&Json::Str(base), &ids, "button")?
                } else {
                    old.clone()
                };
                set(&mut it, "id", nid.clone())?;
                ids.add(&nid)?;
                if !py_eq(&nid, &old) {
                    renamed_set(&mut renamed, old, nid)?;
                }
                pop(&mut it, "nav")?;
            }
            let pages = get_or(&mm, "pages", Json::Null)?;
            let pages = if pages.truthy() { pages } else { Json::Int(1) };
            if py_int(&pages)? > 1 && page.truthy() {
                set(&mut it, "page", Json::Int(py_int(page)?))?;
            } else {
                pop(&mut it, "page")?;
            }
            if !mm.has(lname) {
                set(&mut mm, lname, Json::Arr(vec![]))?;
            }
            match list_mut(&mut mm, lname) {
                Some(list) => {
                    list.push(it);
                    adds.push((kname.to_string(), list.len() - 1));
                }
                None => return no_attr(mm.get(lname).unwrap(), "append"),
            }
            added_r.push(Json::Obj(vec![
                ("kind".into(), Json::str(kname)),
                ("i".into(), Json::Int(adds.last().unwrap().1 as i64)),
            ]));
        }
        let mut menus = menus;
        menus[at] = mm;
        set(&mut out, "menus", Json::Arr(menus))?;
        let targets = checker(&out, &project_dir, host)?;
        let ok = |a: &Json| ut::link_ok(a, &targets);
        let mm = &mut list_mut(&mut out, "menus").unwrap()[at];
        let mut picked: Vec<Json> = vec![];
        let buttons = item(mm, "buttons");
        for (k, i) in &adds {
            if k == "button" {
                let b = buttons.clone()?;
                picked.push(b.as_arr().and_then(|l| l.get(*i)).cloned().unwrap_or(Json::Null));
            }
        }
        fix_links(&mut picked, &ok)?;
        let mut n = 0;
        if let Some(list) = list_mut(mm, "buttons") {
            for (k, i) in &adds {
                if k == "button" {
                    list[*i] = picked[n].clone();
                    n += 1;
                }
            }
        }
    }
    let mut files: Vec<String> = placed.iter().map(|(_, v)| v.clone()).collect();
    files.sort();
    files.dedup();
    let mut links: Vec<String> = linked.iter().map(|(_, v)| v.clone()).collect();
    links.sort();
    links.dedup();
    let mut report = vec![
        ("kind".to_string(), Json::Str(kind)),
        ("added".to_string(), Json::Arr(added_r)),
        ("renamed".to_string(), pt::renamed_json(&renamed)),
        ("files".to_string(), Json::Arr(files.into_iter().map(Json::Str).collect())),
        ("linked".to_string(), Json::Arr(links.into_iter().map(Json::Str).collect())),
        ("unlinked".to_string(), Json::Arr(unlinked)),
    ];
    if let Some(t) = titles_r {
        report.push(("titles".into(), Json::Arr(t)));
    }
    if let Some(p) = pl_renamed {
        report.push(("playlists_renamed".into(), p));
    }
    Ok((out, Json::Obj(report)))
}

/// _paste_playlists: returns playlists_renamed
#[allow(clippy::too_many_arguments)]
fn paste_playlists(
    out: &mut Json,
    playlists: &[Json],
    renamed: &Renamed,
    came: &[Json],
    added_r: &mut Vec<Json>,
    unlinked: &mut Vec<Json>,
    project_dir: &str,
    host: &dyn Host,
) -> Result<Json> {
    let mut pids = Set::new();
    for p in items_of(get_or(out, "playlists", Json::Null)?)? {
        pids.add(&get_or(&p, "id", Json::Null)?)?;
    }
    let mut own: Renamed = vec![];
    let mut added = vec![];
    for pl in playlists {
        let old = pl.get("id").cloned().unwrap_or(Json::Null);
        let nid = free(&old, &pids, "playlist")?;
        pids.add(&nid)?;
        renamed_set(&mut own, old, nid.clone())?;
        let mut items = vec![];
        for it in items_of(pl.get("items").cloned().unwrap_or(Json::Null))? {
            let text = it.to_str();
            let (tid, sep, rest) = match text.find(':') {
                Some(i) => (text[..i].to_string(), ":", text[i + 1..].to_string()),
                None => (text.clone(), "", String::new()),
            };
            let tid = renamed_get(renamed, &Json::Str(tid.clone())).map(|v| v.to_str()).unwrap_or(tid);
            if came.iter().any(|c| py_eq(c, &Json::Str(tid.clone()))) {
                items.push(Json::Str(format!("{tid}{sep}{rest}")));
            }
        }
        if !items.is_empty() {
            let mut p = pl.clone();
            set(&mut p, "id", nid)?;
            set(&mut p, "items", Json::Arr(items))?;
            added.push(p);
        }
    }
    let changed = Json::Obj(own.iter().filter(|(k, v)| !py_eq(k, v)).map(|(k, v)| (key_text(k), v.clone())).collect());
    let mut pls = items_of(get_or(out, "playlists", Json::Null)?)?;
    let n0 = pls.len();
    pls.extend(added);
    set(out, "playlists", Json::Arr(pls))?;
    let targets = checker(out, project_dir, host)?;
    let ok = |a: &Json| ut::link_ok(a, &targets);
    for pl in list_mut(out, "playlists").unwrap()[n0..].iter_mut() {
        let mut end = follow(&pl.get("end_action").cloned().unwrap_or(Json::Null), renamed);
        if let Json::Str(e) = &end {
            if let Some(rest) = e.strip_prefix("playlist:") {
                if let Some(n) = renamed_get(&own, &Json::str(rest)) {
                    end = Json::Str(format!("playlist:{}", n.to_str()));
                }
            }
        }
        if !matches!(end, Json::Null) {
            set(pl, "end_action", end)?;
        }
        if !ok(&pl.get("end_action").cloned().unwrap_or(Json::Null))? {
            let v = pt::pop_req(pl, "end_action")?;
            unlinked.push(Json::Obj(vec![
                ("playlist".into(), item(pl, "id")?),
                ("key".into(), Json::str("end_action")),
                ("value".into(), v),
            ]));
        }
        added_r.push(item(pl, "id")?);
    }
    Ok(changed)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn names() {
        assert!(file_like("a.SRT"));
        assert!(file_like("x.m2v\n"));
        assert!(!file_like("a.srtx"));
        assert_eq!(strip_digits("button12"), "button");
        assert_eq!(strip_digits("b12\n"), "b\n");
        assert_eq!(id_chars("a b/c"), "a_b_c");
    }
}
