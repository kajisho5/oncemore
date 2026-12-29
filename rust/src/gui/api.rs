//! The API's endpoints (gui/server.py's Handler.api_*) that need no program;
//! those that read recordings, draw or build are in `media`.

use std::sync::Arc;

use super::jobs::{self, EARLY_STOPS_MAX, EARLY_STOP_KEEP};
use super::sys::{self, join};
use super::{App, Ctx, Fail, Res, PROJECT_FILENAME};
use crate::json::{self, Json};
use crate::py::repr_str;
use crate::writes::{beside, numbered};

// -- Python's ways with values ----------------------------------------------------------

/// str(v)
pub fn py_str(v: &Json) -> String {
    match v {
        Json::Str(s) => s.clone(),
        other => other.repr(),
    }
}

/// d.get(key) of a request's body (None: missing)
pub(super) fn get(body: &[(String, Json)], key: &str) -> Json {
    body.iter()
        .find(|(k, _)| k == key)
        .map(|(_, v)| v.clone())
        .unwrap_or(Json::Null)
}

pub(super) fn has(body: &[(String, Json)], key: &str) -> bool {
    body.iter().any(|(k, _)| k == key)
}

/// d[key]: KeyError when missing
pub(super) fn item(body: &[(String, Json)], key: &str) -> Res<Json> {
    match body.iter().find(|(k, _)| k == key) {
        Some((_, v)) => Ok(v.clone()),
        None => Err(Fail::Bad(repr_str(key))),
    }
}

/// v.get(key) where v may be any value: AttributeError when not a dict
pub(super) fn dict_get(v: &Json, key: &str) -> Res<Json> {
    match v {
        Json::Obj(_) => Ok(v.get(key).cloned().unwrap_or(Json::Null)),
        other => Err(Fail::Bad(format!(
            "'{}' object has no attribute 'get'",
            other.class()
        ))),
    }
}

/// x or y
pub(super) fn or(x: Json, y: Json) -> Json {
    if x.truthy() {
        x
    } else {
        y
    }
}

/// len(v)
fn py_len(v: &Json) -> Res<i64> {
    Ok(match v {
        Json::Arr(a) => a.len() as i64,
        Json::Obj(o) => o.len() as i64,
        Json::Str(s) => s.chars().count() as i64,
        other => {
            return Err(Fail::Bad(format!(
                "object of type '{}' has no len()",
                other.class()
            )))
        }
    })
}

/// int(v) of a JSON value
pub(super) fn py_int(v: &Json) -> Res<i64> {
    match v {
        Json::Bool(b) => Ok(*b as i64),
        Json::Int(i) => Ok(*i),
        Json::Float(f) if f.is_finite() => Ok(f.trunc() as i64),
        Json::Float(f) if f.is_nan() => Err(Fail::Bad("cannot convert float NaN to integer".into())),
        Json::Float(_) => Err(Fail::Bad("cannot convert float infinity to integer".into())),
        Json::Big(t) => Ok(if t.starts_with('-') { i64::MIN } else { i64::MAX }),
        Json::Str(s) => {
            let t = crate::py::int_text(s)?;
            Ok(t.parse()
                .unwrap_or(if t.starts_with('-') { i64::MIN } else { i64::MAX }))
        }
        other => Err(Fail::Bad(format!(
            "int() argument must be a string, a bytes-like object or a real number, not '{}'",
            other.class()
        ))),
    }
}

pub(super) fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

pub(super) fn strs(v: &[String]) -> Json {
    Json::Arr(v.iter().map(|s| Json::str(s)).collect())
}

/// An OSError of `path` as Python raises it, by its class
pub(super) fn os_fail(e: &std::io::Error, path: &str) -> Fail {
    if e.kind() == std::io::ErrorKind::NotFound {
        return Fail::NotFound(path.to_string());
    }
    Fail::from(crate::pypath::os_error(e, path))
}

/// json.dumps(v, indent=n, ensure_ascii=False)
pub fn dumps_indent(v: &Json, indent: usize) -> String {
    fn w(v: &Json, level: usize, indent: usize, out: &mut String) {
        let pad = |n: usize| " ".repeat(n * indent);
        match v {
            Json::Arr(items) if !items.is_empty() => {
                out.push('[');
                for (i, x) in items.iter().enumerate() {
                    out.push_str(if i > 0 { ",\n" } else { "\n" });
                    out.push_str(&pad(level + 1));
                    w(x, level + 1, indent, out);
                }
                out.push('\n');
                out.push_str(&pad(level));
                out.push(']');
            }
            Json::Obj(items) if !items.is_empty() => {
                out.push('{');
                for (i, (k, x)) in items.iter().enumerate() {
                    out.push_str(if i > 0 { ",\n" } else { "\n" });
                    out.push_str(&pad(level + 1));
                    out.push_str(&json::dumps_with(&Json::str(k), false, false));
                    out.push_str(": ");
                    w(x, level + 1, indent, out);
                }
                out.push('\n');
                out.push_str(&pad(level));
                out.push('}');
            }
            other => out.push_str(&json::dumps_with(other, false, false)),
        }
    }
    let mut out = String::new();
    w(v, 0, indent, &mut out);
    out
}

// -- media ------------------------------------------------------------------------------

const MEDIA_EXT: [(&str, &[&str]); 6] = [
    (
        "video",
        &[
            ".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mpg", ".mpeg", ".mts", ".m2ts", ".ts", ".webm", ".wmv",
            ".dv", ".vob", ".mxf", ".m2v",
        ],
    ),
    (
        "audio",
        &[
            ".wav", ".aif", ".aiff", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".ac3", ".dts", ".opus",
            ".mp2", ".mpa", ".wma",
        ],
    ),
    (
        "image",
        &[
            ".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".tga",
        ],
    ),
    ("subtitle", &[".srt", ".vtt", ".ass", ".ssa", ".txt", ".scc"]),
    ("font", &[".ttf", ".otf", ".ttc"]),
    ("design", &[".psd", ".psb"]),
];
const UNDRAWN_IMAGES: [&str; 3] = [".tif", ".tiff", ".tga"];
const SKIP_DIRS: [&str; 5] = ["output", "exports", ".work", "__pycache__", "node_modules"];
const REMOVED_DIR: &str = "removed";
pub const BACKUP_DIR: &str = ".oncemore-backup";
const BACKUP_EVERY: f64 = 300.0;
const BACKUP_KEEP: usize = 30;
pub const RECENT_KEEP: usize = 10;

/// media_kind(name)
pub fn media_kind(name: &str) -> Option<&'static str> {
    let ext = crate::pypath::splitext(name).1.to_lowercase();
    MEDIA_EXT
        .iter()
        .find(|(_, exts)| exts.contains(&ext.as_str()))
        .map(|(k, _)| *k)
}

/// safe_name(name)
pub fn safe_name(name: &str) -> String {
    let base = crate::unicode::whole(&sys::basename(&name.replace('\\', "/")));
    let kept = |c: char| {
        crate::unicode::word(c)
            || matches!(c, '.' | '-' | ' ' | '(' | ')')
            || ('\u{3040}'..='\u{30ff}').contains(&c)
            || ('\u{4e00}'..='\u{9fff}').contains(&c)
    };
    let s: String = base.chars().map(|c| if kept(c) { c } else { '_' }).collect();
    let s = s.trim_matches([' ', '.']);
    if s.is_empty() {
        "file".into()
    } else {
        s.to_string()
    }
}

/// BACKUP_RE: project-YYYYMMDD-HHMMSS(-n).json, with its -n
fn backup_match(name: &str) -> Option<Option<i64>> {
    let d =
        |s: &str, n: usize| s.chars().count() == n && s.chars().all(|c| crate::unicode::decimal(c).is_some());
    let rest = name.strip_prefix("project-")?.strip_suffix(".json")?;
    let parts: Vec<&str> = rest.split('-').collect();
    match parts.as_slice() {
        [a, b] if d(a, 8) && d(b, 6) => Some(None),
        [a, b, n]
            if d(a, 8)
                && d(b, 6)
                && !n.is_empty()
                && n.chars().all(|c| crate::unicode::decimal(c).is_some()) =>
        {
            Some(Some(crate::py::int_text(n).ok()?.parse().unwrap_or(i64::MAX)))
        }
        _ => None,
    }
}

/// backup_order(name): oldest first
fn backup_order(name: &str) -> (String, i64) {
    (
        name.chars().take(23).collect(),
        backup_match(name).flatten().unwrap_or(1),
    )
}

// -- the project --------------------------------------------------------------------------

/// App.load(): the project file's JSON, or None without a file
pub fn load(app: &App) -> Res<Option<Json>> {
    let path = app.path();
    if !sys::isfile(&path) {
        return Ok(None);
    }
    match crate::project::read_json(&path, app.py.v313())? {
        Ok(v) => Ok(Some(v)),
        Err(r) => Err(Fail::refused(&r)),
    }
}

/// App.rev(): the first 20 hex digits of the file's SHA-256, "" without it
pub fn rev(app: &App) -> String {
    crate::writes::rev(&app.path())
}

/// App.load_rev()
pub(super) fn load_rev(app: &App) -> Res<(Option<Json>, String)> {
    let mut out = (None, String::new());
    for _ in 0..3 {
        let before = rev(app);
        let data = load(app)?;
        let same = rev(app) == before;
        out = (data, before);
        if same {
            break;
        }
    }
    Ok(out)
}

/// App.output_dir(): disc.output_folder, else output/ (§200)
pub(super) fn output_dir(app: &App) -> Res<String> {
    let saved = or(load(app)?.unwrap_or(Json::Null), Json::Obj(vec![]));
    let disc = or(dict_get(&saved, "disc")?, Json::Obj(vec![]));
    let dir = app.dir();
    let folder = match &disc {
        Json::Obj(_) => disc.get("output_folder").cloned().unwrap_or(Json::Null),
        _ => Json::Null,
    };
    if !folder.truthy() {
        return Ok(join(&dir, "output"));
    }
    match folder {
        Json::Str(f) => Ok(sys::normpath(&join(&dir, &sys::expanduser(&f)))),
        other => Err(Fail::Bad(format!(
            "expected str, bytes or os.PathLike object, not {}",
            other.class()
        ))),
    }
}

/// App.rel(full)
pub(super) fn rel(app: &App, full: &str) -> String {
    crate::pypath::relpath(full, &app.dir())
}

/// App.media(): the media files in the project folder
pub fn media(app: &App) -> Res<Json> {
    let top = app.dir();
    let built = sys::realpath(&output_dir(app)?);
    let mut out = vec![];
    walk(app, &top, &top, &built, &mut out);
    Ok(Json::Arr(out))
}

pub fn walk(app: &App, root: &str, top: &str, built: &str, out: &mut Vec<Json>) {
    let Ok(entries) = std::fs::read_dir(root) else {
        return;
    };
    let (mut dirs, mut files) = (vec![], vec![]);
    for e in entries.flatten() {
        let name = e.file_name().to_string_lossy().into_owned();
        if std::fs::metadata(e.path()).is_ok_and(|m| m.is_dir()) {
            dirs.push(name);
        } else {
            files.push(name);
        }
    }
    let mut dirs: Vec<String> = dirs
        .into_iter()
        .filter(|d| {
            !SKIP_DIRS.contains(&d.as_str())
                && !d.starts_with('.')
                && !(root == top && d == REMOVED_DIR)
                && sys::realpath(&join(root, d)) != built
        })
        .collect();
    dirs.sort();
    if root[top.len()..].matches('/').count() > 3 {
        dirs.clear();
    }
    files.sort();
    for f in files {
        let Some(kind) = media_kind(&f) else { continue };
        let full = join(root, &f);
        let Ok(m) = std::fs::metadata(&full) else { continue };
        let mut item = vec![
            ("path".to_string(), Json::Str(rel(app, &full))),
            ("kind".to_string(), Json::str(kind)),
            ("bytes".to_string(), Json::Int(m.len() as i64)),
        ];
        if sys::islink(&full) {
            item.push(("linked".into(), Json::Str(sys::realpath(&full))));
        }
        out.push(Json::Obj(item));
    }
    for d in dirs {
        let sub = join(root, &d);
        if !sys::islink(&sub) {
            walk(app, &sub, top, built, out);
        }
    }
}

/// App.resolve(rel): a path inside the project folder (or its media cache,
/// or a link in it to a file kept elsewhere, §200)
pub fn resolve(app: &App, rel: Option<&str>) -> Res<String> {
    let rel = match rel {
        Some(r) if !r.is_empty() => r,
        _ => return Err(Fail::Bad("missing path".into())),
    };
    let dir = app.dir();
    let full = sys::realpath(&join(&dir, rel));
    for root in [dir.clone(), sys::realpath(&sys::cache_dir(&dir))] {
        if full == root || full.starts_with(&format!("{root}/")) {
            return Ok(full);
        }
    }
    let link = sys::normpath(&join(&dir, rel));
    if link.starts_with(&format!("{dir}/"))
        && sys::islink(&link)
        && sys::realpath(&sys::dirname(&link)).starts_with(&dir)
    {
        return Ok(full);
    }
    Err(Fail::Permission("path outside the project folder".into()))
}

/// App.check(data): the project checked with its files; never refuses
fn check(app: &App, data: &Json) -> Res<Json> {
    match app.build(data, true, false, None) {
        Ok(p) => {
            let nav = crate::graph::check(&p, true)?;
            let mut warnings: Vec<Json> = p.warnings.iter().map(|w| Json::str(w)).collect();
            for n in nav.as_arr().cloned().unwrap_or_default() {
                if n.get("level").and_then(Json::as_str) == Some("warning") {
                    warnings.push(Json::Str(format!(
                        "{}: {}",
                        n.get("path").map(py_str).unwrap_or_default(),
                        n.get("message").map(py_str).unwrap_or_default()
                    )));
                }
            }
            Ok(obj(vec![
                ("valid", Json::Bool(true)),
                ("issues", Json::Arr(vec![])),
                ("navigation", nav),
                ("warnings", Json::Arr(warnings)),
            ]))
        }
        Err(Fail::Project {
            message,
            issues,
            code,
            params,
        }) => {
            let issues = if issues.truthy() {
                issues
            } else {
                let mut one = vec![
                    ("path".to_string(), Json::str("")),
                    ("message".to_string(), Json::Str(message)),
                ];
                if let Json::Obj(c) = crate::errors::coded(&code, &params) {
                    one.extend(c);
                }
                Json::Arr(vec![Json::Obj(one)])
            };
            Ok(obj(vec![
                ("valid", Json::Bool(false)),
                ("issues", issues),
                ("warnings", Json::Arr(vec![])),
            ]))
        }
        Err(e) => Err(e),
    }
}

/// App.backup(force): the project file kept as it is now, at most every
/// BACKUP_EVERY seconds; the newest BACKUP_KEEP kept
pub fn backup(app: &App, force: bool) -> std::io::Result<Option<String>> {
    backup_of(&app.path(), if force { 0.0 } else { BACKUP_EVERY })
}

/// writes.backup(path, every)
pub fn backup_of(path: &str, every: f64) -> std::io::Result<Option<String>> {
    if !sys::isfile(path) {
        return Ok(None);
    }
    let force = every == 0.0;
    let d = join(&crate::pypath::dirname(path), BACKUP_DIR);
    std::fs::create_dir_all(&d)?;
    let mut names: Vec<String> = std::fs::read_dir(&d)?
        .flatten()
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .filter(|n| backup_match(n).is_some())
        .collect();
    names.sort_by_key(|n| backup_order(n));
    let now = sys::now();
    if let Some(last) = names.last() {
        let at = std::fs::metadata(join(&d, last)).map(|m| sys::mtime_of(&m))?;
        if !force && now - at < every {
            return Ok(None);
        }
    }
    let (y, mo, da, h, mi, s) = sys::localtime(now);
    let stamp = format!("{y:04}{mo:02}{da:02}-{h:02}{mi:02}{s:02}");
    let mut name = format!("project-{stamp}.json");
    if force {
        let mut n = 2;
        while sys::exists(&join(&d, &name)) {
            name = format!("project-{stamp}-{n}.json");
            n += 1;
        }
    }
    let target = join(&d, &name);
    std::fs::copy(path, &target)?;
    let t = std::time::UNIX_EPOCH + std::time::Duration::from_secs_f64(now);
    std::fs::File::options()
        .write(true)
        .open(&target)?
        .set_times(std::fs::FileTimes::new().set_accessed(t).set_modified(t))?;
    let mut all: Vec<String> = names.clone();
    if !all.contains(&name) {
        all.push(name.clone());
    }
    all.sort_by_key(|n| backup_order(n));
    let drop = all.len().saturating_sub(BACKUP_KEEP);
    for old in &all[..drop] {
        std::fs::remove_file(join(&d, old))?;
    }
    Ok(Some(name))
}

/// App.save(data) as the engine's own writes call it
pub fn save_plain(app: &App, data: &Json) -> crate::errors::Result<String> {
    save(app, data, None, None, None, false).map_err(|_| crate::errors::PyErr {
        kind: "OSError".into(),
        message: format!("{} could not be written", app.path()),
    })
}

/// App.save(data, rev, tag, follows, force): the file written, its new revision
pub(super) fn save(
    app: &App,
    data: &Json,
    rev_read: Option<String>,
    tag: Option<String>,
    follows: Option<String>,
    force: bool,
) -> Res<String> {
    let mut last = app.save_lock.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    let _alone = crate::writes::alone(&app.path());
    let now = rev(app);
    if now.is_empty() && !std::path::Path::new(&app.dir()).is_dir() {
        return Err(Fail::Conflict {
            message: format!("the project's folder is not there any more: {}", app.dir()),
            code: Json::str("project_gone"),
            params: obj(vec![("dir", Json::Str(app.dir()))]),
        });
    }
    let rev_read = if force { None } else { rev_read };
    if let Some(r) = rev_read {
        let followed = follows.is_some_and(|f| *last == Some((f, now.clone())));
        if r != now && !followed {
            return Err(Fail::Conflict {
                message: "the project was changed elsewhere since this window read it".into(),
                code: Json::str("save_conflict"),
                params: Json::Null,
            });
        }
    }
    let _ = backup(app, force && !now.is_empty());
    let path = app.path();
    let new = crate::writes::put_io(&path, data).map_err(|e| os_fail(&e, &path))?;
    *last = tag.filter(|t| !t.is_empty()).map(|t| (t, new.clone()));
    Ok(new)
}

// -- what the page reads of a project ---------------------------------------------------

fn job_brief(j: &jobs::Job, device: bool) -> Json {
    let mut o = vec![
        ("id".to_string(), Json::str(&j.id)),
        ("kind".to_string(), Json::str(&j.kind)),
    ];
    if let Some(p) = &j.path {
        o.push(("path".into(), Json::str(p)));
    }
    if device {
        if let Some(d) = &j.device {
            o.push(("device".into(), Json::str(d)));
        }
        for (k, v) in j.run.lock().unwrap_or_else(std::sync::PoisonError::into_inner).iter() {
            json::set(&mut o, k, v.clone());
        }
    } else if let Some(q) = &j.queue {
        o.push(("queue".into(), Json::str(q)));
    }
    Json::Obj(o)
}

/// Handler._state_of(at): what the page reads of a project, the one open
/// (`at` is `app`) or a folder not opened yet
pub(super) fn state_of(app: &App, at: &App) -> Res<Json> {
    let (data, rev) = load_rev(at)?;
    let ffmpeg = sys::find("ffmpeg");
    {
        let mut dt = app.drawtext.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        if dt.is_none() {
            if let Some(f) = &ffmpeg {
                *dt = Some(sys::drawtext_ok(f));
            }
        }
    }
    let dr = app.drawtext.lock().unwrap_or_else(std::sync::PoisonError::into_inner).map_or(Json::Null, Json::Bool);
    let dir = at.dir();
    let media = media(at)?;
    let checked = match &data {
        Some(d) => check(at, d)?,
        None => Json::Null,
    };
    let (running, all) = {
        let j = app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        (j.running(), j.running_all())
    };
    let mut o = obj(vec![
        ("version", Json::str(&app.version)),
        ("dir", Json::str(&dir)),
        ("path", Json::Str(at.path())),
        ("project", data.unwrap_or(Json::Null)),
        ("rev", Json::Str(rev)),
        ("media", media),
        ("check", checked),
        (
            "tools",
            obj(vec![
                ("ffmpeg", Json::Bool(ffmpeg.is_some())),
                ("drawtext", dr),
                ("iso", Json::str(sys::iso_tool())),
                ("install", Json::Str(sys::install_hint())),
            ]),
        ),
        (
            "platform",
            Json::str(if cfg!(target_os = "macos") {
                "darwin"
            } else {
                "linux"
            }),
        ),
        ("limits", crate::project::input_limits(&app.schema)?),
        ("job", running.map_or(Json::Null, |j| job_brief(&j, false))),
        (
            "jobs",
            Json::Arr(all.iter().map(|j| job_brief(j, true)).collect()),
        ),
    ]);
    // (how the page knows that what 2.0 added can be used: §491)
    if let (Json::Obj(o), false) = (&mut o, crate::contract::as_1_6()) {
        o.push(("engine".into(), Json::str("rust")));
    }
    Ok(o)
}

/// recent_projects(): File > Open recent, newest first
pub fn recent_projects() -> Vec<Json> {
    let items = match sys::load_json(&join(&sys::config_dir(), "recent.json")) {
        Some(Json::Arr(a)) => a,
        _ => vec![],
    };
    let mut out: Vec<Json> = vec![];
    for p in items {
        let Json::Str(p) = p else { continue };
        if !p.starts_with('/')
            || out
                .iter()
                .any(|x| x.get("path").and_then(Json::as_str) == Some(p.as_str()))
        {
            continue;
        }
        let name = sys::basename(&p);
        out.push(obj(vec![
            ("path", Json::str(&p)),
            ("name", Json::Str(if name.is_empty() { p.clone() } else { name })),
            ("exists", Json::Bool(sys::isfile(&join(&p, PROJECT_FILENAME)))),
        ]));
    }
    out.truncate(RECENT_KEEP);
    out
}

// -- the endpoints ----------------------------------------------------------------------

/// The endpoints not ported yet: none since step 10c (§437)
pub const NOT_PORTED: [&str; 0] = [];

/// The endpoints wired to the Rust ports (and jobs/<id>)
pub const PORTED: [&str; 100] = [
    "get_state",
    "put_project",
    "post_new",
    "post_stop",
    "post_script_check",
    "post_upload",
    "post_link_media",
    "post_names",
    "post_chapters_plan_cancel",
    "post_convert_chapter_menu",
    "post_graph",
    "get_templates",
    "post_template",
    "get_file",
    "post_job_cancel",
    "post_job_pause",
    "get_queue",
    "post_queue_move",
    "post_queue_remove",
    "post_queue_cancel",
    "post_queue_clear",
    "post_media_remove",
    "post_media_restore",
    "get_backups",
    "get_backup",
    "get_stat",
    "get_recent",
    "get_dirs",
    "get_settings",
    "put_settings",
    "get_prefs",
    "post_prefs",
    "get_user_templates",
    "post_save_template",
    "post_apply_template",
    "post_delete_template",
    "get_project_templates",
    "post_save_project_template",
    "post_rename_project_template",
    "post_delete_project_template",
    "post_import_template",
    "get_user_styles",
    "post_save_style",
    "post_apply_style",
    "post_delete_style",
    "get_encode_presets",
    "post_save_encode_preset",
    "post_import_encode_preset",
    "post_delete_encode_preset",
    "get_update_prefs",
    "post_update_prefs",
    "get_update_status",
    "post_paste",
    "post_update_reveal",
    "post_chapter_file",
    "get_font_faces",
    "post_menu_check",
    "post_validate",
    "post_split_disc",
    "post_scenes",
    "post_sound_levels",
    "post_chapter_rename",
    "post_names_menu_remake",
    "post_chapters_plan",
    "post_names_menu_preview",
    "get_probe",
    "get_adjusted",
    "get_frame",
    "get_subtitles",
    "put_subtitles",
    "post_slideshow",
    "post_clips",
    "post_join",
    "post_sim",
    "post_routing",
    "post_sim_menu",
    "post_import_psd",
    "post_proxy",
    "get_proxy",
    "post_preview",
    "post_build",
    "post_transcode",
    "post_slideshows",
    "post_encode_status",
    "post_copy_check",
    "get_waveform",
    "post_queue",
    "post_reveal",
    "post_update_check",
    "post_update_download",
    "post_update_start_check",
    "post_open",
    "get_drives",
    "get_disc_titles",
    "post_import_disc",
    "get_disc_image",
    "post_burn_image",
    "post_switch",
    "post_save_as",
    "post_export",
];

/// The endpoints 2.0 added, which the Python server does not have (DECISIONS §491)
pub const NEW_IN_2: &[&str] = &[
    // picture
    "get_title_frame",
    "get_black_bars",
    "get_overlay",
    // sound
    "post_speech",
    "post_mix_levels",
    "post_menu_sound",
    "post_sound_preview",
    "get_sound_preview",
    "post_sound_preview_end",
    "post_voice",
    // menus
    "get_designs",
    "get_design_font",
    "post_stills",
    "get_still",
    "post_designs_fill",
    "post_designs_look",
    "post_designs_make",
    "post_designs_change",
    "post_design_font_use",
    "post_autolink",
    "post_resolve_menu",
    // look
    // check
    "get_try",
    "post_try",
    "get_try_picture",
    "post_try_save",
    "get_try_places",
    "get_final_check",
    "post_final_check",
    "post_spots",
    // reopen
    "get_reopen_dirs",
    "get_reopen_disc",
    "post_reopen_disc",
    "get_reopen_titles",
    "post_reopen_pictures",
    "get_reopen_picture",
    "post_reopen_import",
    // encode
    // avchd
    // uhd
    "get_uhd_time",
    // speed
];

/// The handler of `name` for `method`: None when there is none (answered 404)
pub fn dispatch(ctx: &mut Ctx, method: &str, name: &str) -> Option<Res<()>> {
    if let Some(id) = name.strip_prefix("jobs/") {
        return Some(api_job(ctx, id));
    }
    let key = match (name, method) {
        ("job/cancel", "POST") => "post_job_cancel".to_string(),
        ("job/pause", "POST") => "post_job_pause".to_string(),
        _ => format!("{}_{name}", method.to_lowercase()),
    };
    Some(match key.as_str() {
        "get_state" => state_of(ctx.app, ctx.app).map(|s| ctx.json(&s)),
        "put_project" => put_project(ctx),
        "post_new" => post_new(ctx),
        "post_stop" => post_stop(ctx),
        "post_script_check" => post_script_check(ctx),
        "post_upload" => post_upload(ctx),
        "post_link_media" => post_link_media(ctx),
        "post_names" => post_names(ctx),
        "post_chapters_plan_cancel" => post_chapters_plan_cancel(ctx),
        "post_convert_chapter_menu" => post_convert_chapter_menu(ctx),
        "post_graph" => post_graph(ctx),
        "get_templates" => get_templates(ctx),
        "post_template" => post_template(ctx),
        "get_file" => get_file(ctx),
        "post_job_cancel" => post_job_cancel(ctx),
        "post_job_pause" => post_job_pause(ctx),
        "get_queue" => {
            let q = queue_state(ctx.app);
            ctx.json(&obj(vec![("queue", q)]));
            Ok(())
        }
        "post_queue_move" => post_queue(ctx, "move"),
        "post_queue_remove" => post_queue(ctx, "remove"),
        "post_queue_cancel" => post_queue(ctx, "cancel"),
        "post_queue_clear" => post_queue(ctx, "clear"),
        "post_media_remove" => post_media_remove(ctx),
        "post_media_restore" => post_media_restore(ctx),
        "get_backups" => get_backups(ctx),
        "get_backup" => get_backup(ctx),
        "get_stat" => get_stat(ctx),
        "get_recent" => {
            let r = obj(vec![
                ("recent", Json::Arr(recent_projects())),
                ("current", Json::Str(ctx.app.dir())),
            ]);
            ctx.json(&r);
            Ok(())
        }
        "get_dirs" => get_dirs(ctx),
        "get_settings" => get_settings(ctx),
        "put_settings" => put_settings(ctx),
        "get_prefs" => get_prefs(ctx),
        "post_prefs" => post_prefs(ctx),
        "get_user_templates" => get_user_templates(ctx),
        "post_save_template" => post_save_template(ctx),
        "post_apply_template" => post_apply_template(ctx),
        "post_delete_template" => post_delete_template(ctx),
        "get_project_templates" => get_project_templates(ctx),
        "post_save_project_template" => post_save_project_template(ctx),
        "post_rename_project_template" => post_rename_project_template(ctx),
        "post_delete_project_template" => post_delete_project_template(ctx),
        "post_import_template" => post_import_template(ctx),
        "get_user_styles" => get_user_styles(ctx),
        "post_save_style" => post_save_style(ctx),
        "post_apply_style" => post_apply_style(ctx),
        "post_delete_style" => post_delete_style(ctx),
        "get_encode_presets" => get_encode_presets(ctx),
        "post_save_encode_preset" => post_save_encode_preset(ctx),
        "post_import_encode_preset" => post_import_encode_preset(ctx),
        "post_delete_encode_preset" => post_delete_encode_preset(ctx),
        "post_update_prefs" => post_update_prefs(ctx),
        "post_paste" => post_paste(ctx),
        "post_chapter_file" => post_chapter_file(ctx),
        "get_update_prefs" => update_prefs_of().map(|p| ctx.json(&p)),
        k if NOT_PORTED.contains(&k) => Err(Fail::NotPorted(format!("{method} /api/{name}"))),
        k => {
            type Part = fn(&mut Ctx, &str) -> Option<Res<()>>;
            let parts: &[Part] = &[
                super::media::dispatch,
                // what 2.0 added, each part's in a file of its own (§491)
                // picture
                super::picture::dispatch,
                // sound
                super::sound::dispatch,
                // menus
                super::menus::dispatch,
                super::autolink::dispatch,
                super::resolvemenu::dispatch,
                // look
                // check
                super::check::dispatch,
                super::finalcheck::dispatch,
                // reopen
                super::reopen::dispatch,
                // encode
                // avchd
                // uhd
                super::uhd::dispatch,
                // speed
            ];
            for part in parts {
                if let Some(r) = part(ctx, k) {
                    return Some(r);
                }
            }
            ctx.fail(
                404,
                "no such endpoint",
                vec![("code".into(), Json::str("no_endpoint"))],
            );
            return None;
        }
    })
}

/// GET /api/<anything not /api/>: the page's files (Handler.static)
pub fn static_file(ctx: &mut Ctx, path: &str) {
    let path = if path.is_empty() || path == "/" {
        "/index.html"
    } else {
        path
    };
    let root = sys::realpath(&ctx.app.static_dir);
    let full = sys::realpath(&join(&root, path.trim_start_matches('/')));
    if !full.starts_with(&format!("{root}/")) || !sys::isfile(&full) {
        return ctx.fail(404, "not found", vec![]);
    }
    let mut ctype =
        super::mime::guess_type(&full, ctx.app.py.minor).unwrap_or_else(|| "application/octet-stream".into());
    if ctype.starts_with("text/") || ctype == "application/javascript" {
        ctype.push_str("; charset=utf-8");
    }
    let Ok(body) = std::fs::read(&full) else {
        return ctx.answer(Fail::Drop(format!("cannot read {full}")));
    };
    ctx.send(
        200,
        &body,
        &ctype,
        &[(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'".into(),
        )],
    );
}

fn opt_str(body: &[(String, Json)], key: &str) -> Res<Option<String>> {
    match get(body, key) {
        Json::Null => Ok(None),
        Json::Str(s) => Ok(Some(s)),
        _ => Err(Fail::Bad(format!("{key} must be a string"))),
    }
}

fn put_project(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let data = get(&body, "project");
    if !matches!(data, Json::Obj(_)) {
        return Err(Fail::Bad("project must be an object".into()));
    }
    let dir = opt_str(&body, "dir")?;
    let rev_read = opt_str(&body, "rev")?;
    let tag = opt_str(&body, "tag")?;
    let follows = opt_str(&body, "follows")?;
    let app = ctx.app;
    if let Some(d) = dir {
        if sys::realpath(&d) != app.dir() {
            return Err(Fail::Conflict {
                message: "this window shows another project than the one open now".into(),
                code: Json::str("save_other_project"),
                params: obj(vec![("dir", Json::Str(app.dir()))]),
            });
        }
    }
    let new = save(app, &data, rev_read, tag, follows, get(&body, "force").truthy())?;
    let checked = check(app, &data)?;
    ctx.json(&obj(vec![
        ("saved", Json::Bool(true)),
        ("rev", Json::Str(new)),
        ("check", checked),
    ]));
    Ok(())
}

fn post_new(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    if sys::exists(&app.path()) && !get(&body, "force").truthy() {
        return Err(Fail::oncemore(
            "a project already exists in this folder",
            "project_exists",
            Json::Null,
        ));
    }
    let pick = |k: &str, d: &str| {
        if has(&body, k) {
            get(&body, k)
        } else {
            Json::str(d)
        }
    };
    let (standard, aspect, fmt) = (
        pick("standard", "NTSC"),
        pick("aspect", "16:9"),
        pick("format", "dvd"),
    );
    let is = |v: &Json, opts: &[&str]| v.as_str().is_some_and(|s| opts.contains(&s));
    if !is(&standard, &["NTSC", "PAL"]) || !is(&aspect, &["4:3", "16:9"]) || !(is(&fmt, &["dvd", "bluray"]) || (is(&fmt, &["uhd"]) && !crate::contract::as_1_6())) {
        return Err(Fail::Bad("bad standard/aspect/format".into()));
    }
    if get(&body, "preset").truthy() {
        let pid = py_str(&get(&body, "preset"));
        crate::presets::new(&pid, &app.dir(), &get(&body, "label"), &standard, &aspect, true)?;
    } else if get(&body, "template").truthy() || get(&body, "sample").truthy() {
        super::media::new_from(app, &body, &standard, &aspect, fmt.as_str().unwrap_or("dvd"))?;
    } else {
        let dir = app.dir();
        std::fs::create_dir_all(join(&dir, "media")).map_err(|e| os_fail(&e, &join(&dir, "media")))?;
        let mut disc = vec![
            ("label".to_string(), or(get(&body, "label"), Json::str("MY_DISC"))),
            ("standard".to_string(), standard),
            ("aspect".to_string(), aspect),
            ("target".to_string(), Json::str("DVD5")),
        ];
        if is(&fmt, &["bluray", "uhd"]) {
            disc.push(("format".into(), fmt.clone()));
        }
        let data = obj(vec![
            ("version", Json::Int(1)),
            ("disc", Json::Obj(disc)),
            ("titles", Json::Arr(vec![])),
            ("menus", Json::Arr(vec![])),
        ]);
        save(app, &data, None, None, None, false)?;
    }
    if get(&body, "bluray_fit").as_str() == Some("disc") {
        super::encode::whole_disc(app)?;
    }
    let s = state_of(app, app)?;
    ctx.json(&s);
    Ok(())
}

fn post_stop(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let stop_id = py_str(&or(get(&body, "stop_id"), Json::str("")));
    let token = {
        let mut j = ctx.app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let token = if stop_id.is_empty() {
            None
        } else {
            j.plans
                .iter()
                .find(|(k, _)| *k == stop_id)
                .map(|(_, t)| t.clone())
        };
        if token.is_none() && !stop_id.is_empty() {
            let now = jobs::clock();
            j.early_stops.retain(|(_, at)| now - at < EARLY_STOP_KEEP);
            match j.early_stops.iter_mut().find(|(k, _)| *k == stop_id) {
                Some(e) => e.1 = now,
                None => j.early_stops.push((stop_id.clone(), now)),
            }
            while j.early_stops.len() > EARLY_STOPS_MAX {
                j.early_stops.remove(0);
            }
        }
        token
    };
    if let Some(t) = &token {
        t.cancel();
    }
    ctx.json(&obj(vec![("cancelled", Json::Bool(token.is_some()))]));
    Ok(())
}

fn post_chapters_plan_cancel(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let plan_id = py_str(&or(get(&body, "plan"), Json::str("")));
    let token = ctx
        .app
        .jobs
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner)
        .plans
        .iter()
        .find(|(k, _)| *k == plan_id)
        .map(|(_, t)| t.clone());
    if let Some(t) = &token {
        t.cancel();
    }
    ctx.json(&obj(vec![("cancelled", Json::Bool(token.is_some()))]));
    Ok(())
}

fn post_script_check(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let text = py_str(&if has(&body, "text") {
        get(&body, "text")
    } else {
        Json::str("")
    });
    match crate::navscript::parse(&text) {
        Err(e) if e.kind == "ScriptError" => {
            ctx.json(&obj(vec![
                ("ok", Json::Bool(false)),
                ("error", Json::Str(e.message)),
            ]));
        }
        Err(e) => return Err(e.into()),
        Ok(stmts) => {
            let mut actions: Vec<String> = vec![];
            for a in crate::navscript::actions(&stmts) {
                if !actions.contains(&a) {
                    actions.push(a);
                }
            }
            ctx.json(&obj(vec![
                ("ok", Json::Bool(true)),
                ("variables", strs(&crate::navscript::variables(&stmts))),
                ("actions", strs(&actions)),
            ]));
        }
    }
    Ok(())
}

/// a file no part of a disc is made of (§510)
fn file_type(name: &str) -> Fail {
    Fail::refusal(
        format!("This kind of file cannot be used: {name}"),
        "file_type",
        obj(vec![("file", Json::str(name))]),
    )
}

fn post_upload(ctx: &mut Ctx) -> Res<()> {
    let name = safe_name(ctx.q("name").unwrap_or("upload"));
    if media_kind(&name).is_none() {
        return Err(file_type(&name));
    }
    let app = ctx.app;
    let target = resolve(app, Some("media"))?;
    std::fs::create_dir_all(&target).map_err(|e| os_fail(&e, &target))?;
    let (stem, ext) = crate::pypath::splitext(&name);
    let mut remaining = ctx.content_length()?;
    if let Err(e) = crate::space::check_here(&target, remaining, "the imported file") {
        // (read, not kept: the page then gets the answer; §188)
        let mut buf = vec![0u8; 1 << 20];
        while remaining > 0 {
            let want = (remaining as usize).min(buf.len());
            match std::io::Read::read(&mut ctx.conn.reader, &mut buf[..want]) {
                Ok(got) if got > 0 => remaining -= got as i64,
                _ => break,
            }
        }
        return Err(e.into());
    }
    // Reserve a distinct name even while another request is writing its first bytes.
    // Do not expose a partial recording to the media list, or truncate a stale part.
    let mut n = 0;
    let (dest, part, mut f) = loop {
        n += 1;
        let dest = numbered(&target, &stem, &ext, n);
        let part = beside(&dest, ".part");
        let f = match std::fs::File::create_new(&part) {
            Ok(f) => f,
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => continue,
            Err(e) => return Err(os_fail(&e, &part)),
        };
        // A previous writer may have published the file just before create_new.
        if std::fs::symlink_metadata(&dest).is_ok() {
            drop(f);
            let _ = std::fs::remove_file(&part);
            continue;
        }
        break (dest, part, f);
    };
    let write = (|| -> Res<()> {
        use std::io::{Read, Write};
        let mut buf = vec![0u8; 1 << 20];
        while remaining > 0 {
            let want = (remaining as usize).min(buf.len());
            let got = ctx.conn.reader.read(&mut buf[..want]).unwrap_or(0);
            if got == 0 {
                break;
            }
            f.write_all(&buf[..got]).map_err(|e| os_fail(&e, &part))?;
            remaining -= got as i64;
        }
        if remaining > 0 {
            return Err(Fail::Bad("upload interrupted".into()));
        }
        drop(f);
        std::fs::rename(&part, &dest).map_err(|e| os_fail(&e, &dest))?;
        Ok(())
    })();
    if write.is_err() {
        let _ = std::fs::remove_file(&part);
    }
    write?;
    let m = media(app)?;
    ctx.json(&obj(vec![
        ("path", Json::Str(rel(app, &dest))),
        ("kind", media_kind(&dest).map_or(Json::Null, Json::str)),
        ("media", m),
    ]));
    Ok(())
}

/// App.link_media(path): Import > Link (§200, §208)
fn link_media(app: &App, path: &str) -> Res<String> {
    if !path.starts_with('/') {
        return Err(Fail::Bad("give the file's full path".into()));
    }
    let full = sys::realpath(path);
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(path.to_string()));
    }
    if media_kind(&full).is_none() {
        return Err(file_type(&sys::basename(&full)));
    }
    let target = join(&app.dir(), "media");
    std::fs::create_dir_all(&target).map_err(|e| os_fail(&e, &target))?;
    let (stem, ext) = crate::pypath::splitext(&safe_name(&sys::basename(&full)));
    let (mut dest, mut n) = (numbered(&target, &stem, &ext, 1), 2);
    while sys::lexists(&dest)
        && !(sys::islink(&dest) && (!sys::exists(&dest) || sys::realpath(&dest) == full))
    {
        dest = numbered(&target, &stem, &ext, n);
        n += 1;
    }
    if sys::islink(&dest) && sys::realpath(&dest) == full {
        return Ok(dest);
    }
    let made = if sys::islink(&dest) {
        let tmp = beside(&dest, &format!(".{}.tmp", sys::token_hex(6)));
        std::os::unix::fs::symlink(&full, &tmp).and_then(|_| {
            std::fs::rename(&tmp, &dest).inspect_err(|_| {
                let _ = std::fs::remove_file(&tmp);
            })
        })
    } else {
        std::os::unix::fs::symlink(&full, &dest)
    };
    if let Err(e) = made {
        return Err(Fail::Oncemore {
            message: format!("cannot link {}: {}", sys::basename(&full), sys::strerror(&e)),
            hint: Json::str("Import the file instead (it is copied)."),
            details: vec![],
            code: Json::str("cannot_link"),
            params: Json::Null,
        });
    }
    Ok(dest)
}

fn post_link_media(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let path = match get(&body, "path") {
        Json::Str(p) if !crate::unicode::strip(&p).is_empty() => p,
        _ => return Err(Fail::Bad("missing path".into())),
    };
    let app = ctx.app;
    let dest = link_media(app, &sys::expanduser(crate::unicode::strip(&path)))?;
    let m = media(app)?;
    ctx.json(&obj(vec![
        ("path", Json::Str(rel(app, &dest))),
        ("kind", media_kind(&dest).map_or(Json::Null, Json::str)),
        ("linked", Json::Bool(true)),
        ("media", m),
    ]));
    Ok(())
}

const NAMES_MAX: i64 = 10 << 20;
fn too_large() -> Fail {
    Fail::refusal(
        "This file is larger than 10 MB. Choose the list of names or chapters.",
        "file_large",
        Json::Null,
    )
}

fn post_names(ctx: &mut Ctx) -> Res<()> {
    let shown = ctx.q("name").unwrap_or("").to_string();
    let ext = crate::pypath::splitext(&shown).1.to_lowercase();
    if ![".xlsx", ".xlsm", ".csv", ".txt"].contains(&ext.as_str()) {
        return Err(Fail::Bad("a name list is an .xlsx or .csv file".into()));
    }
    let n = ctx.content_length()?;
    if n > NAMES_MAX {
        return Err(too_large());
    }
    let tmpdir = std::env::var("TMPDIR")
        .ok()
        .filter(|t| !t.is_empty())
        .unwrap_or_else(|| "/tmp".into());
    let tmp = join(&tmpdir, &format!("oncemore-names-{}{ext}", sys::token_hex(6)));
    let data = ctx.read(n)?;
    std::fs::write(&tmp, data).map_err(|e| os_fail(&e, &tmp))?;
    let out = (|| -> Res<Json> {
        let names = crate::namelist::read(&tmp, Some(&sys::basename(&shown)))?;
        let sheet = if ext == ".xlsx" || ext == ".xlsm" {
            crate::namelist::sheet_name(&tmp)?.map_or(Json::Null, Json::Str)
        } else {
            Json::Null
        };
        Ok(obj(vec![("names", strs(&names)), ("sheet", sheet)]))
    })();
    let _ = std::fs::remove_file(&tmp);
    ctx.json(&out?);
    Ok(())
}

/// body.get("project") or self.app.load()
pub(super) fn project_or_saved(app: &App, body: &[(String, Json)]) -> Res<Json> {
    let p = get(body, "project");
    if p.truthy() {
        return Ok(p);
    }
    Ok(load(app)?.unwrap_or(Json::Null))
}

fn post_convert_chapter_menu(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let title = py_str(&if has(&body, "title") {
        get(&body, "title")
    } else {
        Json::str("")
    });
    let build = |d: &Json, p: &str, check: bool| -> crate::errors::Result<Box<crate::model::Project>> {
        match crate::build::build_project(d, p, check, false, None, &app.schema, &app.host(d))? {
            crate::build::Built::Project(p) => Ok(p),
            crate::build::Built::Invalid {
                message,
                code,
                issues,
            } => crate::convertmenu::refused(&obj(vec![
                ("error", Json::Str(message)),
                ("code", Json::Str(code)),
                ("params", Json::Obj(vec![])),
                ("issues", Json::Arr(issues)),
            ])),
        }
    };
    let (out, report) = crate::convertmenu::convert(&data, &title, &app.path(), &build)?;
    ctx.json(&obj(vec![
        ("project", out),
        ("menus", report.get("menus").cloned().unwrap_or(Json::Null)),
        ("kept", report.get("kept").cloned().unwrap_or(Json::Null)),
    ]));
    Ok(())
}

fn post_graph(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let mut p = app.build(&data, false, false, None)?;
    // (chapters of titles made of clips; not measured: as they are)
    if let Err(e) = app.cx().apply_clips(&mut p) {
        match Fail::from(e) {
            Fail::Oncemore { .. } | Fail::Project { .. } => {}
            f => return Err(f),
        }
    }
    let g = crate::graph::build(&p)?;
    let seen = crate::graph::reachable(&g);
    let unused: Vec<Json> = g
        .get("nodes")
        .and_then(Json::as_arr)
        .map(|ns| {
            ns.iter()
                .filter(|n| {
                    matches!(
                        n.get("kind").and_then(Json::as_str),
                        Some("menu" | "title" | "playlist")
                    )
                })
                .filter_map(|n| n.get("id").cloned())
                .filter(|id| !seen.iter().any(|s| Some(s.as_str()) == id.as_str()))
                .collect()
        })
        .unwrap_or_default();
    let notes = crate::graph::check(&p, true)?;
    ctx.json(&obj(vec![
        ("graph", g),
        ("notes", notes),
        ("unused", Json::Arr(unused)),
    ]));
    Ok(())
}

/// templates.TEMPLATES
const TEMPLATE_NAMES: [(&str, &str, &str); 4] = [
    (
        "classic",
        "Classic — title and a column of buttons on a panel",
        "クラシック — タイトルとパネル上の縦並びボタン",
    ),
    (
        "banner",
        "Banner — buttons in a bar along the bottom",
        "バナー — 下部の帯に横並びのボタン",
    ),
    (
        "minimal",
        "Minimal — centred title, buttons below",
        "ミニマル — 中央のタイトルと下のボタン",
    ),
    (
        "setup",
        "Setup — audio and subtitle choices with a BACK button",
        "設定 — 音声・字幕の切り替えと BACK ボタン",
    ),
];

fn get_templates(ctx: &mut Ctx) -> Res<()> {
    let t: Vec<Json> = TEMPLATE_NAMES
        .iter()
        .map(|(id, en, ja)| {
            obj(vec![
                ("id", Json::str(id)),
                ("en", Json::str(en)),
                ("ja", Json::str(ja)),
            ])
        })
        .collect();
    ctx.json(&obj(vec![("templates", Json::Arr(t))]));
    Ok(())
}

fn post_template(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let project = project_or_saved(app, &body)?;
    let template = item(&body, "template")?;
    let id = item(&body, "id")?;
    let template = match template {
        Json::Str(t) => t,
        v @ (Json::Arr(_) | Json::Obj(_)) => {
            return Err(Fail::Bad(format!("unhashable type: '{}'", v.class())))
        }
        v => return Err(Fail::Bad(format!("unknown template {}", v.repr()))),
    };
    if !crate::templates::TEMPLATES.contains(&template.as_str()) {
        return Err(Fail::Bad(format!("unknown template {}", repr_str(&template))));
    }
    match &project {
        Json::Obj(_) => {}
        Json::Arr(_) => {
            return Err(Fail::Bad(
                "list indices must be integers or slices, not str".into(),
            ))
        }
        Json::Str(_) => return Err(Fail::Bad("string indices must be integers, not 'str'".into())),
        other => {
            return Err(Fail::Bad(format!(
                "'{}' object is not subscriptable",
                other.class()
            )))
        }
    }
    let menu = crate::templates::make_menu(
        &template,
        &project,
        &id,
        &get(&body, "back"),
        app.py.compensated(),
    )?;
    ctx.json(&obj(vec![("menu", menu)]));
    Ok(())
}

fn get_file(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let full = resolve(app, ctx.q("path"))?;
    if !matches!(media_kind(&full), Some("image" | "subtitle" | "font")) {
        return Err(Fail::Permission(
            "only images, subtitles and fonts are served".into(),
        ));
    }
    let ext = crate::pypath::splitext(&full).1.to_lowercase();
    if UNDRAWN_IMAGES.contains(&ext.as_str()) {
        // (App.picture: the picture made PNG by ffmpeg)
        let data = app.picture(&full)?;
        ctx.send(200, &data, "image/png", &[]);
        return Ok(());
    }
    let ctype =
        super::mime::guess_type(&full, app.py.minor).unwrap_or_else(|| "application/octet-stream".into());
    std::fs::File::open(&full).map_err(|e| os_fail(&e, &full))?;
    Ok(ctx.send_file(&full, &ctype)?)
}

// -- jobs and the queue -----------------------------------------------------------------

fn api_job(ctx: &mut Ctx, id: &str) -> Res<()> {
    let job = ctx.app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner).get(id);
    let Some(job) = job else {
        ctx.fail(404, "no such job", vec![]);
        return Ok(());
    };
    let since = match ctx.q("since") {
        None => 0,
        Some(s) => py_int(&Json::str(s))?,
    };
    let total = job.reporter.lock().unwrap_or_else(std::sync::PoisonError::into_inner).events.len() as i64;
    // (events[since:], a negative since counting from the end)
    let from = if since < 0 {
        (total + since).max(0)
    } else {
        since.min(total)
    };
    let state = job.state(from as usize);
    ctx.json(&state);
    Ok(())
}

fn post_job_cancel(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let job_id = match get(&body, "job") {
        Json::Null => None,
        Json::Str(s) => Some(s),
        _ => return Err(Fail::Bad("job must be a job id".into())),
    };
    let job = {
        let j = ctx.app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        match job_id.filter(|s| !s.is_empty()) {
            Some(id) => j.get(&id),
            None => j.running(),
        }
    };
    let Some(job) = job.filter(|j| !j.is_done()) else {
        return Err(Fail::oncemore("nothing is running", "", Json::Null));
    };
    job.token.cancel();
    ctx.json(&obj(vec![
        ("job", Json::str(&job.id)),
        ("cancelling", Json::Bool(true)),
    ]));
    Ok(())
}

fn post_job_pause(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let pause = get(&body, "pause") != Json::Bool(false);
    let Some(job) = ctx.app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner).running() else {
        return Err(Fail::oncemore("nothing is running", "", Json::Null));
    };
    if !pause {
        job.token.resume();
    } else if job.kind == "burn_image" || !job.token.pause() {
        if job.token.cancelled() {
            return Err(Fail::oncemore("the job is stopping", "", Json::Null));
        }
        return Err(Fail::oncemore(
            "a burn cannot be paused: a disc whose writing is stopped half way is spoiled",
            "pause_burn",
            Json::Null,
        ));
    }
    ctx.json(&obj(vec![
        ("job", Json::str(&job.id)),
        ("paused", Json::Bool(job.token.paused())),
    ]));
    Ok(())
}

/// App.queue_state()
pub fn queue_state(app: &App) -> Json {
    let (entries, jobs) = {
        let j = app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        (j.queue.clone(), j.jobs.clone())
    };
    let mut out = vec![];
    for mut e in entries {
        let running = e
            .iter()
            .any(|(k, v)| k == "state" && v.as_str() == Some("running"));
        let id = e
            .iter()
            .find(|(k, _)| k == "job")
            .and_then(|(_, v)| v.as_str().map(String::from));
        let job: Option<Arc<jobs::Job>> = if running {
            id.and_then(|id| jobs.iter().find(|j| j.id == id).cloned())
        } else {
            None
        };
        if let Some(job) = job {
            let evs = job.reporter.lock().unwrap_or_else(std::sync::PoisonError::into_inner).events.clone();
            let ev = |kind: &str| {
                evs.iter()
                    .rev()
                    .find(|x| x.get("event").and_then(Json::as_str) == Some(kind))
                    .cloned()
            };
            let (step, prog) = (ev("step"), ev("progress"));
            let left = job.remaining();
            let pick = |s: &Json| {
                Json::Obj(
                    ["step", "item", "message"]
                        .iter()
                        .map(|k| (k.to_string(), s.get(k).cloned().unwrap_or(Json::Null)))
                        .collect(),
                )
            };
            let fraction = match (&prog, &step) {
                (Some(p), Some(s)) if p.get("step") == s.get("step") => {
                    p.get("fraction").cloned().unwrap_or(Json::Null)
                }
                _ => Json::Null,
            };
            json::set(&mut e, "step", step.as_ref().map_or(Json::Null, pick));
            json::set(&mut e, "fraction", fraction);
            json::set(
                &mut e,
                "elapsed",
                Json::Float(crate::py::round_to(job.token.monotonic() - job.started, 1)),
            );
            json::set(
                &mut e,
                "remaining",
                left.map_or(Json::Null, |l| crate::py::round(l).unwrap_or(Json::Null)),
            );
            json::set(&mut e, "cancelling", Json::Bool(job.token.cancelled()));
        }
        out.push(Json::Obj(e));
    }
    Json::Arr(out)
}

fn queue_fail(message: &str, code: &str) -> Fail {
    Fail::oncemore(message, code, Json::Null)
}

fn post_queue(ctx: &mut Ctx, what: &str) -> Res<()> {
    if what != "clear" {
        let body = ctx.body_json()?;
        let id = match get(&body, "id") {
            Json::Str(s) if !s.is_empty() => s,
            _ => return Err(Fail::Bad("missing id".into())),
        };
        let step = if what == "move" {
            py_int(&if has(&body, "step") {
                get(&body, "step")
            } else {
                Json::Int(0)
            })?
        } else {
            0
        };
        let mut j = ctx.app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let at = j
            .queue
            .iter()
            .position(|e| {
                e.iter()
                    .any(|(k, v)| k == "id" && v.as_str() == Some(id.as_str()))
            })
            .ok_or_else(|| queue_fail("that build is no longer in the queue", "queue_gone"))?;
        let state = j.queue[at]
            .iter()
            .find(|(k, _)| k == "state")
            .and_then(|(_, v)| v.as_str().map(String::from));
        match what {
            "move" => {
                if state.as_deref() != Some("waiting") {
                    return Err(queue_fail(
                        "only a waiting build can be moved",
                        "queue_not_waiting",
                    ));
                }
                let waiting: Vec<usize> = (0..j.queue.len())
                    .filter(|&i| {
                        j.queue[i]
                            .iter()
                            .any(|(k, v)| k == "state" && v.as_str() == Some("waiting"))
                    })
                    .collect();
                let k = waiting.iter().position(|&i| i == at).unwrap() as i64;
                let to = k + if step > 0 { 1 } else { -1 };
                if 0 <= to && (to as usize) < waiting.len() {
                    j.queue.swap(waiting[k as usize], waiting[to as usize]);
                }
            }
            "remove" => {
                if state.as_deref() == Some("running") {
                    return Err(queue_fail(
                        "the build running is cancelled, not removed",
                        "queue_running",
                    ));
                }
                j.queue.remove(at);
            }
            _ => {
                let job_id = j.queue[at]
                    .iter()
                    .find(|(k, _)| k == "job")
                    .and_then(|(_, v)| v.as_str().map(String::from));
                let job = if state.as_deref() == Some("running") {
                    job_id.and_then(|id| j.get(&id))
                } else {
                    None
                };
                match job.filter(|x| !x.is_done()) {
                    Some(job) => job.token.cancel(),
                    None => return Err(queue_fail("that build is not running", "queue_not_running")),
                }
            }
        }
    } else {
        let mut j = ctx.app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        j.queue.retain(|e| {
            e.iter()
                .any(|(k, v)| k == "state" && matches!(v.as_str(), Some("waiting" | "running")))
        });
    }
    let q = queue_state(ctx.app);
    ctx.json(&obj(vec![("queue", q)]));
    Ok(())
}

// -- files ------------------------------------------------------------------------------

fn post_media_remove(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let Json::Str(given) = get(&body, "path") else {
        return Err(Fail::Bad("path must be a string".into()));
    };
    let app = ctx.app;
    let mut full = resolve(app, Some(&given))?;
    let link = sys::normpath(&join(&app.dir(), &given));
    if sys::islink(&link) {
        full = link; // (a recording linked: the link goes, the file stays; §510)
    }
    let r = rel(app, &full);
    let inside = full.starts_with(&format!("{}/", app.dir()));
    if !inside
        || !media(app)?.as_arr().is_some_and(|m| {
            m.iter()
                .any(|x| x.get("path").and_then(Json::as_str) == Some(r.as_str()))
        })
    {
        return Err(Fail::Permission("not a media file of the project".into()));
    }
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(full));
    }
    fn walk(v: &Json, r: &str, uses: &mut i64) {
        match v {
            Json::Str(s) => *uses += i64::from(sys::normpath(s) == r),
            Json::Arr(a) => a.iter().for_each(|x| walk(x, r, uses)),
            Json::Obj(o) => o.iter().for_each(|(_, x)| walk(x, r, uses)),
            _ => {}
        }
    }
    let mut uses = 0;
    walk(&load(app)?.unwrap_or(Json::Null), &r, &mut uses);
    if uses > 0 {
        return Err(Fail::Bad(format!(
            "{r} is used {uses} time(s) in the project; replace it first (File > Replace asset)"
        )));
    }
    if app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner).running().is_some() {
        return Err(Fail::refusal("wait for the build or transcode to finish first", "wait_job", Json::Null));
    }
    let target = join(&app.dir(), REMOVED_DIR);
    std::fs::create_dir_all(&target).map_err(|e| os_fail(&e, &target))?;
    let name = sys::basename(&full);
    let (stem, ext) = crate::pypath::splitext(&name);
    let (mut dest, mut n) = (join(&target, &name), 2);
    while sys::exists(&dest) {
        dest = join(&target, &format!("{stem} {n}{ext}"));
        n += 1;
    }
    move_file(&full, &dest)?;
    // (2.0 reopen: what lies beside a clip of a disc goes with it)
    let _ = crate::reopen::ready::follow(&full, &dest, true);
    let m = media(app)?;
    ctx.json(&obj(vec![
        ("removed", Json::Str(r)),
        ("to", Json::Str(rel(app, &dest))),
        ("media", m),
    ]));
    Ok(())
}

/// shutil.move(full, dest)
fn move_file(full: &str, dest: &str) -> Res<()> {
    if std::fs::rename(full, dest).is_err() {
        // (across file systems: a copy, then the file removed)
        std::fs::copy(full, dest).map_err(|e| os_fail(&e, dest))?;
        std::fs::remove_file(full).map_err(|e| os_fail(&e, full))?;
    }
    Ok(())
}

/// Undo of a removal (§510): the file in removed/ moved back to where it was
fn post_media_restore(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let (Json::Str(r), Json::Str(to)) = (get(&body, "path"), get(&body, "to")) else {
        return Err(Fail::Bad("path and to must be strings".into()));
    };
    let app = ctx.app;
    let (name, back) = (sys::basename(&r), sys::basename(&to));
    let full = join(&join(&app.dir(), REMOVED_DIR), &name);
    if r != format!("{REMOVED_DIR}/{name}") || media_kind(&name).is_none() || media_kind(&back).is_none() {
        return Err(Fail::Permission("not a file taken out of the project".into()));
    }
    if !sys::lexists(&full) {
        return Err(Fail::NotFound(full));
    }
    let place = sys::dirname(&to);
    let target = resolve(app, Some(if place.is_empty() { "." } else { &place }))?;
    std::fs::create_dir_all(&target).map_err(|e| os_fail(&e, &target))?;
    let (stem, ext) = crate::pypath::splitext(&back);
    let (mut dest, mut n) = (numbered(&target, &stem, &ext, 1), 2);
    while sys::lexists(&dest) {
        dest = numbered(&target, &stem, &ext, n);
        n += 1;
    }
    move_file(&full, &dest)?;
    // (2.0 reopen: with what lies beside a clip of a disc)
    let _ = crate::reopen::ready::follow(&full, &dest, true);
    let m = media(app)?;
    ctx.json(&obj(vec![
        ("restored", Json::Str(r)),
        ("to", Json::Str(rel(app, &dest))),
        ("media", m),
    ]));
    Ok(())
}

fn get_backups(ctx: &mut Ctx) -> Res<()> {
    let d = join(&ctx.app.dir(), BACKUP_DIR);
    let mut out = vec![];
    if sys::isdir(&d) {
        let mut names: Vec<String> = std::fs::read_dir(&d)
            .map_err(|e| os_fail(&e, &d))?
            .flatten()
            .map(|e| e.file_name().to_string_lossy().into_owned())
            .filter(|n| backup_match(n).is_some())
            .collect();
        names.sort_by_key(|n| std::cmp::Reverse(backup_order(n)));
        for n in names {
            let full = join(&d, &n);
            let Some(data) = sys::load_json(&full) else {
                continue;
            };
            let m = std::fs::metadata(&full).map_err(|e| os_fail(&e, &full))?;
            let disc = or(dict_get(&data, "disc")?, Json::Obj(vec![]));
            let label = dict_get(&disc, "label")?;
            let titles = py_len(&or(dict_get(&data, "titles")?, Json::Arr(vec![])))?;
            let menus = py_len(&or(dict_get(&data, "menus")?, Json::Arr(vec![])))?;
            let mut summary = vec![
                ("name", Json::Str(n)),
                ("time", Json::Float(sys::mtime_of(&m))),
                ("bytes", Json::Int(m.len() as i64)),
                ("label", label),
                ("titles", Json::Int(titles)),
                ("menus", Json::Int(menus)),
            ];
            if ctx.q("details") == Some("1") {
                // Only return the outline, never a copy of every full project.
                let names = data.get("titles").and_then(Json::as_arr).into_iter().flatten().map(|t| {
                    let id = t.get("id").and_then(Json::as_str).unwrap_or("");
                    let name = t.get("name").and_then(Json::as_str).filter(|s| !s.is_empty()).unwrap_or(id);
                    Json::Arr(vec![Json::str(id), Json::str(name)])
                }).collect();
                summary.push(("title_names", Json::Arr(names)));
            }
            out.push(obj(summary));
        }
    }
    ctx.json(&obj(vec![
        ("backups", Json::Arr(out)),
        ("every", Json::Int(BACKUP_EVERY as i64)),
    ]));
    Ok(())
}

fn get_backup(ctx: &mut Ctx) -> Res<()> {
    let name = ctx.q("name").unwrap_or("").to_string();
    if backup_match(&name).is_none() {
        return Err(Fail::Bad("bad backup name".into()));
    }
    let path = join(&join(&ctx.app.dir(), BACKUP_DIR), &name);
    let data = match crate::project::read_json(&path, ctx.app.py.v313())? {
        Ok(v) => v,
        Err(r) => return Err(Fail::refused(&r)),
    };
    ctx.json(&obj(vec![("project", data)]));
    Ok(())
}

fn get_stat(ctx: &mut Ctx) -> Res<()> {
    let full = resolve(ctx.app, ctx.q("path"))?;
    let out = match std::fs::metadata(&full) {
        Err(_) => obj(vec![
            ("exists", Json::Bool(false)),
            ("mtime", Json::Null),
            ("bytes", Json::Null),
        ]),
        Ok(m) => obj(vec![
            ("exists", Json::Bool(true)),
            ("mtime", Json::Float(sys::mtime_of(&m))),
            ("bytes", Json::Int(m.len() as i64)),
        ]),
    };
    ctx.json(&out);
    Ok(())
}

/// Handler._folder_arg(value)
pub(super) fn folder_arg(value: Option<&str>) -> Res<String> {
    let path = sys::expanduser(crate::unicode::strip(value.unwrap_or("")));
    if !path.starts_with('/') {
        return Err(Fail::refusal(
            "Choose a folder in the list, or type its whole path (it begins with /).",
            "folder_path",
            Json::Null,
        ));
    }
    Ok(sys::realpath(&path))
}

fn get_dirs(ctx: &mut Ctx) -> Res<()> {
    let parent_of_project = sys::dirname(&ctx.app.dir());
    let given = ctx
        .q("path")
        .filter(|p| !p.is_empty())
        .map(String::from)
        .unwrap_or(parent_of_project);
    let mut path = folder_arg(Some(&given))?;
    // (a file's own path, typed or pasted: its folder, and which file it is; §514)
    let mut named = None;
    if sys::isfile(&path) {
        named = Some(sys::basename(&path));
        path = sys::dirname(&path);
    }
    if !sys::isdir(&path) {
        return Err(Fail::NotFound(path));
    }
    let files_q = ctx.q("files").map(String::from);
    if !matches!(
        files_q.as_deref(),
        None | Some("" | "iso" | "media" | "any")
    ) {
        return Err(Fail::Bad("files is iso, media or any".into()));
    }
    let mut names: Vec<String> = match std::fs::read_dir(&path) {
        Ok(r) => r
            .flatten()
            .map(|e| e.file_name().to_string_lossy().into_owned())
            .collect(),
        Err(e) if e.kind() == std::io::ErrorKind::PermissionDenied => vec![],
        Err(e) => return Err(os_fail(&e, &path)),
    };
    names.sort_by_key(|n| n.to_lowercase());
    let (mut dirs, mut files) = (vec![], vec![]);
    let want_files = files_q.as_deref().is_some_and(|f| !f.is_empty());
    for n in names {
        let full = join(&path, &n);
        let want = match files_q.as_deref() {
            Some("iso") => n.to_lowercase().ends_with(".iso"),
            Some("any") => true, // (File > DVD-ROM content; §515)
            _ => media_kind(&n).is_some(),
        };
        if want_files && !n.starts_with('.') && want && sys::isfile(&full) && files.len() < 500 {
            let size = std::fs::metadata(&full).map(|m| m.len() as i64).unwrap_or(0);
            files.push(obj(vec![("name", Json::str(&n)), ("bytes", Json::Int(size))]));
        }
        if n.starts_with('.') || !sys::isdir(&full) {
            continue;
        }
        dirs.push(obj(vec![
            ("name", Json::str(&n)),
            ("project", Json::Bool(sys::isfile(&join(&full, PROJECT_FILENAME)))),
        ]));
        if dirs.len() >= 500 {
            break;
        }
    }
    let parent = sys::dirname(&path);
    let mut out = vec![
        ("path".to_string(), Json::str(&path)),
        (
            "parent".to_string(),
            if parent != path {
                Json::Str(parent)
            } else {
                Json::Null
            },
        ),
        ("dirs".to_string(), Json::Arr(dirs)),
        (
            "project".to_string(),
            Json::Bool(sys::isfile(&join(&path, PROJECT_FILENAME))),
        ),
        ("home".to_string(), Json::Str(sys::expanduser("~"))),
    ];
    if want_files {
        out.push(("files".into(), Json::Arr(files)));
    }
    if let Some(n) = named {
        out.push(("named".into(), Json::Str(n)));
    }
    ctx.json(&Json::Obj(out));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn names_and_kinds() {
        assert_eq!(safe_name("../a b/c?d.MP4"), "c_d.MP4");
        assert_eq!(safe_name(" . "), "file");
        assert_eq!(safe_name("日本語ファイル.mov"), "日本語ファイル.mov");
        // (as a Mac gives the names on a USB stick: the marks by themselves; §546)
        assert_eq!(safe_name("タ\u{3099}ンス Cafe\u{301}.mov"), "ダンス Café.mov");
        assert_eq!(media_kind("x.MP4"), Some("video"));
        assert_eq!(media_kind("x.psd"), Some("design"));
        assert_eq!(media_kind("x"), None);
        assert_eq!(backup_match("project-20261219-101010.json"), Some(None));
        assert_eq!(backup_match("project-20261219-101010-3.json"), Some(Some(3)));
        assert_eq!(backup_match("project-2026121-101010.json"), None);
    }

    #[test]
    fn indented_json() {
        let v = crate::json::parse(r#"{"a": [1, {"b": []}], "c": {}, "d": "é"}"#).unwrap();
        assert_eq!(
            dumps_indent(&v, 2),
            "{\n  \"a\": [\n    1,\n    {\n      \"b\": []\n    }\n  ],\n  \"c\": {},\n  \"d\": \"é\"\n}"
        );
    }

    #[test]
    fn the_endpoint_lists_cover_the_python_server() {
        let text = include_str!("../../../oncemore/gui/server.py");
        for line in text.lines() {
            let Some(rest) = line.trim_start().strip_prefix("def api_") else {
                continue;
            };
            let name = rest.split('(').next().unwrap();
            if name == "job" {
                continue;
            }
            assert!(
                PORTED.contains(&name) || NOT_PORTED.contains(&name),
                "the Python server's api_{name} is neither ported nor listed as not ported"
            );
        }
    }
}

// -- the libraries of the user's own things (step 9c, DECISIONS §430) ---------------------

fn env_get(k: &str) -> Option<String> {
    std::env::var(k).ok()
}

fn templates_lib() -> String {
    crate::usertemplates::library(&env_get, &sys::home())
}

fn styles_lib() -> String {
    crate::userstyles::library(&env_get, &sys::home())
}

pub(super) fn presets_lib(app: &App) -> crate::encodepresets::Library<'_> {
    crate::encodepresets::Library {
        root: crate::encodepresets::library(&env_get, &sys::home()),
        schema: &app.schema,
        v313: app.py.v313(),
    }
}

/// `project or self.app.load()`, then `or {}`
pub(super) fn project_or_empty(app: &App, body: &[(String, Json)]) -> Res<Json> {
    let p = project_or_saved(app, body)?;
    Ok(if p.truthy() { p } else { Json::Obj(vec![]) })
}

fn get_user_templates(ctx: &mut Ctx) -> Res<()> {
    let root = templates_lib();
    let list = crate::usertemplates::list_templates(&root, ctx.app.py.v313())?;
    ctx.json(&obj(vec![("templates", list), ("folder", Json::Str(root))]));
    Ok(())
}

fn post_save_template(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let root = templates_lib();
    let tid = crate::usertemplates::save(&root, &get(&body, "menu"), &get(&body, "name"), &ctx.app.dir())?;
    let list = crate::usertemplates::list_templates(&root, ctx.app.py.v313())?;
    ctx.json(&obj(vec![("id", Json::Str(tid)), ("templates", list)]));
    Ok(())
}

fn post_apply_template(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let project = project_or_empty(app, &body)?;
    let id = item(&body, "id")?;
    let menu = crate::usertemplates::apply(
        &templates_lib(),
        &get(&body, "template"),
        &project,
        &app.dir(),
        &id,
        app.py.v313(),
    )?;
    let m = media(app)?;
    ctx.json(&obj(vec![("menu", menu), ("media", m)]));
    Ok(())
}

fn post_delete_template(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let root = templates_lib();
    crate::usertemplates::delete(&root, &get(&body, "template"))?;
    let list = crate::usertemplates::list_templates(&root, ctx.app.py.v313())?;
    ctx.json(&obj(vec![("templates", list)]));
    Ok(())
}

pub(super) fn project_templates_lib() -> String {
    crate::projecttemplates::library(&templates_lib())
}

fn project_templates_list(app: &App) -> Res<Json> {
    Ok(crate::projecttemplates::list_templates(&project_templates_lib(), app.py.v313())?)
}

fn get_project_templates(ctx: &mut Ctx) -> Res<()> {
    let list = project_templates_list(ctx.app)?;
    ctx.json(&obj(vec![
        ("templates", list),
        ("folder", Json::Str(project_templates_lib())),
        ("presets", crate::presets::list_presets(None)),
    ]));
    Ok(())
}

fn post_save_project_template(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let tid = crate::projecttemplates::save(
        &project_templates_lib(),
        &data,
        &get(&body, "name"),
        &app.dir(),
        &sys::home(),
        &app.version,
        &sys::now_iso(),
    )?;
    let list = project_templates_list(app)?;
    ctx.json(&obj(vec![("id", Json::Str(tid)), ("templates", list)]));
    Ok(())
}

fn post_rename_project_template(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    crate::projecttemplates::rename(
        &project_templates_lib(),
        &get(&body, "template"),
        &get(&body, "name"),
        app.py.v313(),
    )?;
    let list = project_templates_list(app)?;
    ctx.json(&obj(vec![("templates", list)]));
    Ok(())
}

fn post_delete_project_template(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    crate::projecttemplates::delete(&project_templates_lib(), &get(&body, "template"))?;
    let list = project_templates_list(ctx.app)?;
    ctx.json(&obj(vec![("templates", list)]));
    Ok(())
}

fn post_import_template(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let parts = crate::projecttemplates::Parts {
        menus: if has(&body, "menus") { get(&body, "menus").truthy() } else { true },
        disc: get(&body, "disc").truthy(),
        titles: get(&body, "titles").truthy(),
        write: get(&body, "write").truthy(),
    };
    let (out, report) = crate::projecttemplates::import_parts(
        &project_templates_lib(),
        &get(&body, "template"),
        &data,
        &app.dir(),
        &parts,
        &app.host(&data),
        app.py.v313(),
    )?;
    let m = media(app)?;
    ctx.json(&obj(vec![("project", out), ("report", report), ("media", m)]));
    Ok(())
}

fn get_user_styles(ctx: &mut Ctx) -> Res<()> {
    let root = styles_lib();
    let list = crate::userstyles::list_styles(&root, ctx.app.py.v313())?;
    ctx.json(&obj(vec![("styles", list), ("folder", Json::Str(root))]));
    Ok(())
}

fn post_save_style(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let root = styles_lib();
    let sid = crate::userstyles::save(&root, &get(&body, "props"), &get(&body, "name"), &ctx.app.dir(), &sys::SysFc)?;
    let list = crate::userstyles::list_styles(&root, ctx.app.py.v313())?;
    ctx.json(&obj(vec![("id", Json::Str(sid)), ("styles", list)]));
    Ok(())
}

fn post_apply_style(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let props = crate::userstyles::apply(&styles_lib(), &get(&body, "style"), &app.dir(), app.py.v313())?;
    let m = media(app)?;
    ctx.json(&obj(vec![("props", props), ("media", m)]));
    Ok(())
}

fn post_delete_style(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let root = styles_lib();
    crate::userstyles::delete(&root, &get(&body, "style"))?;
    let list = crate::userstyles::list_styles(&root, ctx.app.py.v313())?;
    ctx.json(&obj(vec![("styles", list)]));
    Ok(())
}

/// a preset id as `_ID_RE.match(pid or "")` takes it
fn preset_id(v: &Json) -> Res<String> {
    match v {
        Json::Str(s) => Ok(s.clone()),
        v if !v.truthy() => Err(Fail::Bad(format!("bad preset id {}", v.repr()))),
        v => Err(Fail::Bad(format!("expected string or bytes-like object, got '{}'", v.class()))),
    }
}

fn get_encode_presets(ctx: &mut Ctx) -> Res<()> {
    let lib = presets_lib(ctx.app);
    let list = lib.list()?;
    let folder = Json::Str(lib.root.clone());
    ctx.json(&obj(vec![("presets", list), ("folder", folder)]));
    Ok(())
}

fn post_save_encode_preset(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let lib = presets_lib(ctx.app);
    let settings = if has(&body, "settings") {
        get(&body, "settings")
    } else {
        crate::encodepresets::settings_of(&get(&body, "title"))?
    };
    let pid = lib.save(&settings, &get(&body, "name"))?;
    let list = lib.list()?;
    ctx.json(&obj(vec![("id", Json::Str(pid)), ("presets", list)]));
    Ok(())
}

fn post_import_encode_preset(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let lib = presets_lib(ctx.app);
    let text = match get(&body, "text") {
        Json::Str(s) => s,
        v if !v.truthy() => String::new(),
        v => {
            return Err(Fail::Bad(format!(
                "the JSON object must be str, bytes or bytearray, not {}",
                v.class()
            )))
        }
    };
    let pid = lib.import_text(&text)?;
    let list = lib.list()?;
    ctx.json(&obj(vec![("id", Json::Str(pid)), ("presets", list)]));
    Ok(())
}

fn post_delete_encode_preset(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let lib = presets_lib(ctx.app);
    lib.delete(&preset_id(&get(&body, "preset"))?)?;
    let list = lib.list()?;
    ctx.json(&obj(vec![("presets", list)]));
    Ok(())
}

// -- settings and preferences ------------------------------------------------------------

fn get_settings(ctx: &mut Ctx) -> Res<()> {
    use crate::settings as s;
    let env = s::ProcessEnv;
    let app = ctx.app;
    let project_cache = s::cache_dir(&env, &app.dir())?;
    let store = join(&project_cache, "encode");
    let bytes: i64 = crate::buildflow::cache_entries(&store).iter().map(|e| e.1).sum();
    let nonempty = |k: &str| std::env::var(k).is_ok_and(|v| !v.is_empty());
    let out = obj(vec![
        ("cache_dir", s::load(&env).get("cache_dir").cloned().unwrap_or(Json::Null)),
        ("env", Json::Bool(nonempty("ONCEMORE_CACHE"))),
        ("project_cache", Json::Str(project_cache)),
        ("cache_limit_gb", s::cache_limit_gb(&env)?),
        ("cache_limit_default_gb", Json::Int(s::CACHE_LIMIT_DEFAULT_GB)),
        ("cache_limit_env", Json::Bool(s::cache_limit_env(&env)?.0 != Json::Null)),
        ("encode_cache_bytes", Json::Int(bytes)),
        ("encoder_threads", s::encoder_threads(&env)?),
        ("threads_env", Json::Bool(nonempty("ONCEMORE_THREADS"))),
        ("cpus", Json::Int(sys::cpu_count())),
        ("low_priority", Json::Bool(s::low_priority(&env))),
    ]);
    ctx.json(&out);
    Ok(())
}

fn put_settings(ctx: &mut Ctx) -> Res<()> {
    use crate::settings as s;
    let env = s::ProcessEnv;
    let body = ctx.body_json()?;
    if has(&body, "cache_limit_gb") {
        s::set_cache_limit(&env, &get(&body, "cache_limit_gb"))?;
    }
    if has(&body, "encoder_threads") {
        s::set_encoder_threads(&env, &get(&body, "encoder_threads"))?;
    }
    if has(&body, "low_priority") {
        s::set_low_priority(&env, &get(&body, "low_priority"))?;
        let running = ctx.app.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner).running();
        if let Some(j) = running.filter(|j| j.kind != "burn_image") {
            j.token.set_low(get(&body, "low_priority").truthy()); // (the job running too)
        }
    }
    if has(&body, "cache_dir") {
        let path = get(&body, "cache_dir");
        if !matches!(path, Json::Null | Json::Str(_)) {
            return Err(Fail::Bad("cache_dir must be a string or null".into()));
        }
        s::set_cache_folder(&env, &sys::writable, &path)?;
    }
    get_settings(ctx)
}

fn get_prefs(ctx: &mut Ctx) -> Res<()> {
    let p = crate::settings::load_prefs(&crate::settings::ProcessEnv);
    ctx.json(&p);
    Ok(())
}

fn post_prefs(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let p = crate::settings::update_prefs(&crate::settings::ProcessEnv, &Json::Obj(body))?;
    ctx.json(&p);
    Ok(())
}

fn update_prefs_of() -> Res<Json> {
    use crate::settings as s;
    let env = s::ProcessEnv;
    let opt = |v: Option<bool>| v.map(Json::Bool).unwrap_or(Json::Null);
    Ok(obj(vec![
        ("at_start", opt(s::update_at_start(&env))),
        ("env", Json::Bool(s::update_at_start_env(&env).is_some())),
        ("skipped", s::update_skipped(&env).map(Json::Str).unwrap_or(Json::Null)),
        ("last_check", s::update_last_check(&env)?.map(Json::Float).unwrap_or(Json::Null)),
    ]))
}

fn post_update_prefs(ctx: &mut Ctx) -> Res<()> {
    let env = crate::settings::ProcessEnv;
    let body = ctx.body_json()?;
    if has(&body, "at_start") {
        crate::settings::set_update_at_start(&env, &get(&body, "at_start"))?;
    }
    if has(&body, "skip") {
        crate::settings::set_update_skipped(&env, &get(&body, "skip"))?;
    }
    let p = update_prefs_of()?;
    ctx.json(&p);
    Ok(())
}

// -- Edit > Paste (DECISIONS §205) --------------------------------------------------------

fn post_paste(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let write = !has(&body, "write") || get(&body, "write") != Json::Bool(false);
    let (out, report) = crate::clipboard::paste(
        &get(&body, "payload"),
        &data,
        &app.dir(),
        &get(&body, "menu"),
        &get(&body, "page"),
        write,
        &sys::home(),
        &app.host(&data),
    )?;
    let m = media(app)?;
    ctx.json(&obj(vec![("project", out), ("report", report), ("media", m)]));
    Ok(())
}

// -- a chapter file (DECISIONS §249) -------------------------------------------------------

/// _chapter_fps(data, tid): the rate the title's chapters fall on frames at,
/// from the project as the page has it (or saved)
pub(super) fn chapter_fps(app: &App, data: &Json, tid: &str) -> Res<Vec<Json>> {
    let data = match data {
        d if d.truthy() => d.clone(),
        _ => or(load(app)?.unwrap_or(Json::Null), Json::Obj(vec![])),
    };
    let p = app.build(&data, false, false, None)?;
    let Some(t) = p.titles.iter().find(|t| t.id == tid) else {
        return Err(Fail::Bad(format!("no title {}", repr_str(tid))));
    };
    let mut fps = crate::clips::title_fps(t.video_mode.as_deref(), &p);
    if p.disc.format.as_str() == Some("bluray")
        && p.disc.bluray_video.as_str().unwrap_or("1080") == "720"
        && (fps == (25, 1) || fps == (30000, 1001))
    {
        fps = (2 * fps.0, fps.1);
    }
    Ok(vec![Json::Int(fps.0), Json::Int(fps.1)])
}

/// The markers of an EDL, from the beginning of the title's video (DECISIONS §572). `start`: the timecode it begins with,
/// where the person gave one; `length`: how long the page knows the title to be.
fn post_edl(ctx: &mut Ctx, text: &str) -> Res<()> {
    use crate::edl;
    let marks = edl::marks(text)?;
    let tid = ctx.q("title").unwrap_or("").to_string();
    let fps = chapter_fps(ctx.app, &Json::Null, &tid)?;
    let given = match ctx.q("start").filter(|s| !s.trim().is_empty()) {
        None => None,
        Some(s) => match edl::Timecode::read(s) {
            Some(t) => Some(t),
            None => {
                let s = s.to_string();
                return Err(crate::errors::oncemore::<()>(
                    "OncemoreError",
                    format!("{} is not a timecode (HH:MM:SS:FF)", repr_str(&s)),
                    vec![("code", Json::str("edl_start")), ("params", obj(vec![("value", Json::Str(s))]))],
                )
                .unwrap_err()
                .into());
            }
        },
    };
    let length = ctx.q("length").and_then(|v| v.parse::<f64>().ok()).filter(|v| v.is_finite()).unwrap_or(0.0);
    let p = ctx.app.build(&load(ctx.app)?.unwrap_or(Json::Null), false, false, None)?;
    // (a title of joined clips begins with no one video's timecode)
    let source = p.titles.iter().find(|t| t.id == tid && t.clips.is_empty()).and_then(|t| t.source.clone());
    let (own, video) = match source.and_then(|s| resolve(ctx.app, Some(s.as_str())).ok()) {
        Some(full) => {
            let rate = ctx.app.probe(&full).ok().map_or(0.0, |i| edl::fraction(i.get("fps")));
            (ctx.app.cx().tools(|t| edl::of_video(t, &full))?, rate)
        }
        None => (None, 0.0),
    };
    let disc = fps[0].f() / fps[1].f();
    let placed = edl::place(&marks, given, own, if video > 0.0 { video } else { disc }, length);
    let mut out = vec![];
    for (m, t) in marks.iter().zip(&placed.times) {
        out.push(obj(vec![
            ("time", Json::Float(if *t < 0.0 { *t } else { crate::chapterfile::keep_frame(*t, &fps)? })),
            ("name", Json::str(&m.name)),
            ("color", Json::str(&m.color)),
        ]));
    }
    ctx.json(&obj(vec![
        ("format", Json::str("edl")),
        ("start", Json::Str(placed.start.text())),
        ("from", Json::str(placed.from)),
        ("chapters", Json::Arr(out)),
    ]));
    Ok(())
}

fn post_chapter_file(ctx: &mut Ctx) -> Res<()> {
    let n = ctx.content_length()?;
    if n > NAMES_MAX {
        return Err(too_large());
    }
    let raw = ctx.read(n)?;
    let text = crate::chapterfile::decode(&raw)?;
    if crate::edl::is(&text) {
        return post_edl(ctx, &text);
    }
    let (found, fmt) = crate::chapterfile::parse(&text, None)?;
    let tid = ctx.q("title").unwrap_or("").to_string();
    let fps = chapter_fps(ctx.app, &Json::Null, &tid)?;
    let mut out = vec![];
    for (t, name) in &found {
        out.push(obj(vec![
            ("time", Json::Float(crate::chapterfile::keep_frame(*t, &fps)?)),
            ("name", Json::Str(name.clone().unwrap_or_default())),
        ]));
    }
    ctx.json(&obj(vec![("format", Json::Str(fmt)), ("chapters", Json::Arr(out))]));
    Ok(())
}
