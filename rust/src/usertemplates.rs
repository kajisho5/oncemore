//! usertemplates: menus saved as templates in the user's template library
//! (Menu > Save menu as template), each a folder with its menu's JSON and
//! a copy of every file it uses (step 7b, DECISIONS §414).
//!
//! The library's place is given to each function (`library` works it out
//! from the environment as Python does); the files are the computer's.

use crate::errors::{oncemore, raise, value_error, PyErr, Result};
use crate::json::{self, Json};
use crate::py::repr_str;
use crate::pyos;
use crate::pypath::{abspath, basename, dirname, join, splitext};

/// _ID_RE.match(tid): ^[a-z0-9][a-z0-9_-]{0,63}\Z
pub use crate::encodepresets::id_ok;
/// _slug(name)
pub use crate::encodepresets::slug;

/// library(): ONCEMORE_TEMPLATES, else macOS's Application Support (the
/// platform this is built for, as sys.platform tells Python), else XDG's
/// data folder.
pub fn library(env: &dyn Fn(&str) -> Option<String>, home: &str) -> String {
    if let Some(v) = env("ONCEMORE_TEMPLATES").filter(|v| !v.is_empty()) {
        return v;
    }
    if cfg!(target_os = "macos") {
        return crate::pypath::expanduser("~/Library/Application Support/oncemore/templates", home);
    }
    let base = env("XDG_DATA_HOME")
        .filter(|v| !v.is_empty())
        .unwrap_or_else(|| crate::pypath::expanduser("~/.local/share", home));
    join(&join(&base, "oncemore"), "templates")
}

/// The letters of a case-insensitive match (re.I, Unicode): the ASCII
/// letter in either case, and the few other characters Python's re folds
/// to it.
fn same_letter(c: char, p: char) -> bool {
    c.to_ascii_lowercase() == p
        || (p == 'i' && (c == '\u{130}' || c == '\u{131}'))
        || (p == 'k' && c == '\u{212a}')
        || (p == 's' && c == '\u{17f}')
}

const EXTENSIONS: [&str; 34] = [
    "mp4", "m4v", "mov", "mkv", "avi", "mpg", "mpeg", "m2ts", "mts", "ts", "vob", "webm", "dv", "wav", "aif",
    "aiff", "mp3", "m4a", "aac", "ac3", "flac", "png", "jpg", "jpeg", "bmp", "tif", "tiff", "gif", "webp",
    "psd", "psb", "ttf", "otf", "ttc",
];

/// _FILE_RE.search(s): a name ending in one of the media extensions ($:
/// at the end, or before a last newline)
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
                && chars[end - n..end]
                    .iter()
                    .zip(ext.chars())
                    .all(|(&c, p)| same_letter(c, p))
        })
    })
}

/// os.path.realpath(p) (not strict): symbolic links resolved, the rest
/// taken as written
pub fn realpath(p: &str) -> String {
    fn walk(mut path: String, rest: &str, seen: &mut Vec<(String, Option<String>)>) -> (String, bool) {
        let mut rest = rest.to_string();
        if rest.starts_with('/') {
            rest = rest[1..].to_string();
            path = "/".into();
        }
        while !rest.is_empty() {
            let (name, after) = match rest.find('/') {
                Some(i) => (rest[..i].to_string(), rest[i + 1..].to_string()),
                None => (rest.clone(), String::new()),
            };
            rest = after;
            if name.is_empty() || name == "." {
                continue;
            }
            if name == ".." {
                if !path.is_empty() {
                    let head = dirname(&path);
                    let tail = basename(&path);
                    path = head;
                    if tail == ".." {
                        path = join(&join(&path, ".."), "..");
                    }
                } else {
                    path = "..".into();
                }
                continue;
            }
            let newpath = join(&path, &name);
            let is_link = std::fs::symlink_metadata(&newpath).is_ok_and(|m| m.file_type().is_symlink());
            if !is_link {
                path = newpath;
                continue;
            }
            if let Some((_, known)) = seen.iter().find(|(k, _)| *k == newpath) {
                match known {
                    Some(k) => {
                        path = k.clone();
                        continue;
                    }
                    None => return (join(&newpath, &rest), false),
                }
            }
            seen.push((newpath.clone(), None));
            let target = std::fs::read_link(&newpath)
                .map(|t| t.to_string_lossy().into_owned())
                .unwrap_or_default();
            let (p, ok) = walk(path, &target, seen);
            if !ok {
                return (join(&p, &rest), false);
            }
            path = p.clone();
            if let Some(item) = seen.iter_mut().find(|(k, _)| *k == newpath) {
                item.1 = Some(p);
            }
        }
        (path, true)
    }
    abspath(&walk(String::new(), p, &mut vec![]).0)
}

/// os.path.join(a, b) of a value that may not be a str: TypeError as
/// posixpath words it
pub fn join_any(a: &str, b: &Json) -> Result<String> {
    match b {
        Json::Str(s) => Ok(join(a, s)),
        other => raise(
            "TypeError",
            format!(
                "join() argument must be str, bytes, or os.PathLike object, not '{}'",
                other.class()
            ),
        ),
    }
}

/// _same(a, b): the two files hold the same bytes
pub fn same(a: &str, b: &str) -> Result<bool> {
    if pyos::getsize(a)? != pyos::getsize(b)? {
        return Ok(false);
    }
    // (a piece at a time: a menu's background may be a recording, §505)
    let (mut x, mut y) = (crate::pypath::open_rb(a)?, crate::pypath::open_rb(b)?);
    let mut at = 0;
    loop {
        let (p, q) = (crate::pypath::read_at(&mut x, at, 1 << 20)?, crate::pypath::read_at(&mut y, at, 1 << 20)?);
        if p != q || p.is_empty() {
            return Ok(p == q);
        }
        at += p.len() as u64;
    }
}

/// open(path, encoding="utf-8") and json.load: the value, or the class of
/// what was raised (an OSError, or a ValueError: not UTF-8, not JSON, an
/// int too long)
pub fn load_json(path: &str, v313: bool) -> Result<std::result::Result<Json, &'static str>> {
    let raw = match std::fs::read(path) {
        Ok(r) => r,
        Err(_) => return Ok(Err("OSError")),
    };
    let Ok(text) = crate::zip::utf8(&raw) else {
        return Ok(Err("ValueError"));
    };
    let text = text.replace("\r\n", "\n").replace('\r', "\n");
    Ok(match crate::pyjson::loads(&text, v313)? {
        Ok(v) => Ok(v),
        Err(_) => Err("ValueError"),
    })
}

/// json.dump(v, f, indent=2, ensure_ascii=False)
pub fn dump(path: &str, v: &Json) -> Result<()> {
    let mut text = String::new();
    crate::presets::indented(v, 0, &mut text);
    pyos::write(path, text.as_bytes())
}

/// AttributeError: 'x' object has no attribute 'name'
pub fn no_attr<T>(v: &Json, name: &str) -> Result<T> {
    raise(
        "AttributeError",
        format!("'{}' object has no attribute '{name}'", v.class()),
    )
}

/// x.get(key, default) on what a file or the caller gave
pub fn get_or(v: &Json, key: &str, default: Json) -> Result<Json> {
    match v {
        Json::Obj(_) => Ok(v.get(key).cloned().unwrap_or(default)),
        other => no_attr(other, "get"),
    }
}

/// len(x)
pub fn length(v: &Json) -> Result<i64> {
    match v {
        Json::Str(s) => Ok(s.chars().count() as i64),
        Json::Arr(a) => Ok(a.len() as i64),
        Json::Obj(o) => Ok(o.len() as i64),
        other => raise(
            "TypeError",
            format!("object of type '{}' has no len()", other.class()),
        ),
    }
}

/// (x or default).strip()[:80], x any value
pub fn stripped(v: &Json, max: usize) -> Result<String> {
    match v {
        Json::Str(s) => Ok(crate::unicode::strip(s).chars().take(max).collect()),
        other => no_attr(other, "strip"),
    }
}

/// x or y
pub fn or(a: &Json, b: Json) -> Json {
    if a.truthy() {
        a.clone()
    } else {
        b
    }
}

/// _walk(value, fn): fn applied to every string, in order
pub fn walk(v: &Json, f: &mut dyn FnMut(&str) -> Result<String>) -> Result<Json> {
    Ok(match v {
        Json::Obj(items) => {
            let mut out = vec![];
            for (k, x) in items {
                out.push((k.clone(), walk(x, f)?));
            }
            Json::Obj(out)
        }
        Json::Arr(xs) => {
            let mut out = vec![];
            for x in xs {
                out.push(walk(x, f)?);
            }
            Json::Arr(out)
        }
        Json::Str(s) => Json::Str(f(s)?),
        other => other.clone(),
    })
}

/// _folder(tid): its folder in the library; ValueError for a bad id
pub fn folder(root: &str, tid: &Json) -> Result<String> {
    let ok = match tid {
        Json::Str(s) => id_ok(s) && s != "projects",
        other if !other.truthy() => false,
        other => {
            return raise(
                "TypeError",
                format!("expected string or bytes-like object, got '{}'", other.class()),
            )
        }
    };
    if !ok {
        return value_error(format!("bad template id {}", tid.repr()));
    }
    Ok(join(root, tid.as_str().unwrap()))
}

/// list_templates(): [{"id", "name", "buttons"}] of the library's
/// readable templates
pub fn list_templates(root: &str, v313: bool) -> Result<Json> {
    let mut out = vec![];
    if pyos::isdir(root) {
        for tid in pyos::listdir(root)? {
            let path = join(&join(root, &tid), "template.json");
            let Ok(data) = load_json(&path, v313)? else {
                continue;
            };
            let name = or(&get_or(&data, "name", Json::Null)?, Json::Str(tid.clone()));
            let menu = get_or(&data, "menu", Json::Obj(vec![]))?;
            let buttons = get_or(&menu, "buttons", Json::Arr(vec![]))?;
            out.push(Json::Obj(vec![
                ("id".into(), Json::Str(tid)),
                ("name".into(), name),
                ("buttons".into(), Json::Int(length(&buttons)?)),
            ]));
        }
    }
    Ok(Json::Arr(out))
}

/// save(menu, name, project_dir): the new template's id
pub fn save(root: &str, menu: &Json, name: &Json, project_dir: &str) -> Result<String> {
    if !matches!(menu, Json::Obj(_)) || !matches!(menu.get("buttons"), Some(Json::Arr(_))) {
        return value_error("menu must be a menu object");
    }
    let given = or(name, or(menu.get("id").unwrap_or(&Json::Null), Json::str("menu")));
    let name = stripped(&given, 80)?;
    pyos::makedirs(root, true)?;
    let base = slug(&name);
    let (mut tid, mut n) = (base.clone(), 1);
    while pyos::exists(&join(root, &tid)) {
        n += 1;
        tid = format!("{base}_{n}");
    }
    let folder = join(root, &tid);
    let files = join(&folder, "files");
    pyos::makedirs(&files, false)?;
    let project_dir = realpath(project_dir);
    let mut copied: Vec<(String, String)> = vec![];
    let mut keep = |s: &str| -> Result<String> {
        if !file_like(s) {
            return Ok(s.to_string());
        }
        if let Some((_, v)) = copied.iter().find(|(k, _)| k == s) {
            return Ok(v.clone());
        }
        let full = realpath(&join(&project_dir, s));
        if !full.starts_with(&format!("{project_dir}/")) || !pyos::isfile(&full) {
            return Ok(s.to_string());
        }
        let (mut stored, mut k) = (basename(&full), 1);
        while copied.iter().any(|(_, v)| *v == stored) || pyos::exists(&join(&files, &stored)) {
            k += 1;
            let (stem, ext) = splitext(&basename(&full));
            stored = format!("{stem}_{k}{ext}");
        }
        pyos::copy(&full, &join(&files, &stored), true)?;
        let v = format!("files/{stored}");
        copied.push((s.to_string(), v.clone()));
        Ok(v)
    };
    let menu = walk(menu, &mut keep)?;
    dump(
        &join(&folder, "template.json"),
        &Json::Obj(vec![("name".into(), Json::Str(name)), ("menu".into(), menu)]),
    )?;
    Ok(tid)
}

/// delete(tid)
pub fn delete(root: &str, tid: &Json) -> Result<()> {
    let folder = folder(root, tid)?;
    if !pyos::isdir(&folder) {
        return raise("FileNotFoundError", folder);
    }
    pyos::rmtree(&folder);
    Ok(())
}

/// f"{x}"
fn fmt(v: &Json) -> String {
    v.to_str()
}

/// d[key] on a value from the project (KeyError, or the TypeError of a
/// value that is not a dict)
fn item<'j>(v: &'j Json, key: &str) -> Result<&'j Json> {
    match v {
        Json::Obj(_) => v.get(key).ok_or_else(|| PyErr {
            kind: "KeyError".into(),
            message: repr_str(key),
        }),
        Json::Arr(_) | Json::Str(_) => raise(
            "TypeError",
            format!(
                "{} indices must be integers or slices, not str",
                if matches!(v, Json::Arr(_)) {
                    "list"
                } else {
                    "string"
                }
            ),
        ),
        other => raise(
            "TypeError",
            format!("'{}' object is not subscriptable", other.class()),
        ),
    }
}

/// for x in v: the items of a list, the keys of a dict, the characters of
/// a str
pub fn iterate(v: &Json) -> Result<Vec<Json>> {
    match v {
        Json::Arr(a) => Ok(a.clone()),
        Json::Obj(o) => Ok(o.iter().map(|(k, _)| Json::Str(k.clone())).collect()),
        Json::Str(s) => Ok(s.chars().map(|c| Json::Str(c.to_string())).collect()),
        other => raise("TypeError", format!("'{}' object is not iterable", other.class())),
    }
}

/// _targets(project): every link target in the project
pub fn targets(project: &Json) -> Result<Vec<String>> {
    let mut out = vec!["playall".to_string(), "stop".to_string()];
    for t in iterate(&get_or(project, "titles", Json::Arr(vec![]))?)? {
        out.push(format!("title:{}", fmt(item(&t, "id")?)));
        let cm = get_or(&t, "auto_chapter_menu", Json::Null)?;
        if cm.truthy() {
            let id = match &cm {
                Json::Obj(_) => cm.get("id").cloned().unwrap_or(Json::Null),
                _ => Json::Null,
            };
            let id = or(&id, Json::Str(format!("chapters_{}", fmt(item(&t, "id")?))));
            match id {
                Json::Str(s) => out.push(format!("menu:{s}")),
                other => {
                    return raise(
                        "TypeError",
                        format!("can only concatenate str (not \"{}\") to str", other.class()),
                    )
                }
            }
        }
    }
    for m in iterate(&get_or(project, "menus", Json::Arr(vec![]))?)? {
        out.push(format!("menu:{}", fmt(item(&m, "id")?)));
    }
    for p in iterate(&get_or(project, "playlists", Json::Arr(vec![]))?)? {
        out.push(format!("playlist:{}", fmt(item(&p, "id")?)));
    }
    let scripts = or(&get_or(project, "scripts", Json::Null)?, Json::Obj(vec![]));
    for sid in iterate(&scripts)? {
        out.push(format!("commands:{}", fmt(&sid)));
    }
    Ok(out)
}

/// _link_ok(action, targets)
pub fn link_ok(action: &Json, targets: &[String]) -> Result<bool> {
    let Json::Str(action) = action else {
        return Ok(true);
    };
    let parts: Vec<&str> = action.split(':').collect();
    let kind = parts[0];
    if kind == "chapter" {
        let Some(t) = parts.get(1) else {
            return raise("IndexError", "list index out of range");
        };
        return Ok(targets.contains(&format!("title:{t}")));
    }
    if ["title", "menu", "playlist", "commands"].contains(&kind) {
        let two = parts[..parts.len().min(2)].join(":");
        return Ok(targets.contains(&two));
    }
    Ok(true)
}

/// d[key] = value on what json.load gave (TypeError where it is no dict)
fn set_item(v: &mut Json, key: &str, value: Json) -> Result<()> {
    match v {
        Json::Obj(items) => {
            json::set(items, key, value);
            Ok(())
        }
        Json::Arr(_) => raise("TypeError", "list indices must be integers or slices, not str"),
        other => raise(
            "TypeError",
            format!("'{}' object does not support item assignment", other.class()),
        ),
    }
}

fn pop(v: &mut Json, key: &str) {
    if let Json::Obj(items) = v {
        items.retain(|(k, _)| k != key);
    }
}

/// apply(tid, project, project_dir, menu_id): the template's menu for the
/// project, its files copied into media/, links to what the project does
/// not have made "stop"
pub fn apply(
    root: &str,
    tid: &Json,
    project: &Json,
    project_dir: &str,
    menu_id: &Json,
    v313: bool,
) -> Result<Json> {
    let folder = folder(root, tid)?;
    let data = match load_json(&join(&folder, "template.json"), v313)? {
        Ok(d) => d,
        Err("OSError") => return raise("FileNotFoundError", folder),
        Err(_) => {
            return oncemore(
                "OncemoreError",
                format!("template {} is damaged", tid.repr()),
                vec![],
            )
        }
    };
    let media = join(project_dir, "media");
    pyos::makedirs(&media, true)?;
    let mut placed: Vec<(String, String)> = vec![];
    let mut place = |s: &str| -> Result<String> {
        let tail: String = s.chars().skip(6).collect();
        let known = placed.iter().find(|(k, _)| k == s).map(|(_, v)| v.clone());
        if !s.starts_with("files/") || tail.contains('/') || known.is_some() {
            return Ok(known.unwrap_or_else(|| s.to_string()));
        }
        let src = join(&folder, s);
        if !pyos::isfile(&src) {
            return Ok(s.to_string());
        }
        let mut k = 1;
        let mut dst = join(&media, &basename(s));
        while pyos::exists(&dst) && !same(&src, &dst)? {
            k += 1;
            let (stem, ext) = splitext(&basename(s));
            dst = join(&media, &format!("{stem}_{k}{ext}"));
        }
        if !pyos::exists(&dst) {
            pyos::copy(&src, &dst, true)?;
        }
        let v = format!("media/{}", basename(&dst));
        placed.push((s.to_string(), v.clone()));
        Ok(v)
    };
    let mut menu = walk(item(&data, "menu")?, &mut place)?;
    set_item(&mut menu, "id", menu_id.clone())?;
    let mut targets = targets(project)?;
    targets.push(format!("menu:{}", fmt(menu_id)));
    let buttons = get_or(&menu, "buttons", Json::Arr(vec![]))?;
    let mut new_buttons = vec![];
    let is_list = matches!(buttons, Json::Arr(_));
    for mut b in iterate(&buttons)? {
        if !link_ok(&get_or(&b, "action", Json::Null)?, &targets)? {
            set_item(&mut b, "action", Json::str("stop"))?;
            pop(&mut b, "override");
            pop(&mut b, "transition");
        }
        if !link_ok(&get_or(&b, "override", Json::Null)?, &targets)? {
            pop(&mut b, "override");
        }
        new_buttons.push(b);
    }
    if is_list {
        set_item(&mut menu, "buttons", Json::Arr(new_buttons))?;
    }
    if !link_ok(&get_or(&menu, "end_action", Json::Null)?, &targets)? {
        pop(&mut menu, "end_action");
    }
    Ok(menu)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn files_by_their_names() {
        assert!(file_like("a.PNG"));
        assert!(file_like("a.png\n"));
        assert!(!file_like("a.png\n\n"));
        assert!(file_like("a.mpeg"));
        assert!(file_like("x.p\u{17f}d"));
        assert!(file_like("x.\u{130}\u{17f}o.\u{212a}ts.webp"));
        assert!(!file_like(".png") || file_like(".png"));
        assert!(!file_like("png"));
        assert!(!file_like("a.pngx"));
    }

    #[test]
    fn links() {
        let t = vec!["title:t1".to_string(), "menu:m".to_string()];
        assert!(link_ok(&Json::str("chapter:t1:2"), &t).unwrap());
        assert!(!link_ok(&Json::str("menu:x:b"), &t).unwrap());
        assert!(link_ok(&Json::str("menu:m:b"), &t).unwrap());
        assert!(link_ok(&Json::Int(3), &t).unwrap());
        assert_eq!(link_ok(&Json::str("chapter"), &t).unwrap_err().kind, "IndexError");
    }
}
