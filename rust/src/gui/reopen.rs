//! A disc opened again, for the page (2.0, DECISIONS §497): the folders and mounted discs to choose from, what a finished
//! disc is, its image and its burn, and its titles brought into the project.

use std::sync::{Arc, Mutex};

use super::api::*;
use super::jobs::Job;
use super::run::Start;
use super::sys::{self, join};
use super::{App, Ctx, Fail, Res, PROJECT_FILENAME};
use crate::json::{self, Json};
use crate::reopen::{self, whole};
use crate::{burn, discimage, tools, work};

fn s(x: &str) -> Json {
    Json::str(x)
}

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn text(body: &[(String, Json)], key: &str) -> Res<Option<String>> {
    match get(body, key) {
        Json::Null => Ok(None),
        Json::Str(x) => Ok(Some(x).filter(|x| !x.trim().is_empty())),
        _ => Err(Fail::Bad(format!("{key} must be a string"))),
    }
}

pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "get_reopen_dirs" => dirs(ctx),
        "get_reopen_disc" => disc(ctx),
        "post_reopen_disc" => make_or_burn(ctx),
        "get_reopen_titles" => titles(ctx),
        "post_reopen_import" => import(ctx),
        "post_reopen_pictures" => pictures(ctx),
        "get_reopen_picture" => one_picture(ctx),
        _ => return None,
    })
}

/// GET reopen_dirs?path=: a folder's folders (which are discs) and images, and the discs in the drives
fn dirs(ctx: &mut Ctx) -> Res<()> {
    let given = ctx.q("path").filter(|p| !p.is_empty()).map_or_else(|| sys::dirname(&ctx.app.dir()), String::from);
    let mut path = folder_arg(Some(&given))?;
    // (the path of a file: its folder, and which one it was; §514)
    let named = sys::isfile(&path).then(|| sys::basename(&path));
    if named.is_some() {
        path = sys::dirname(&path);
    }
    if !sys::isdir(&path) {
        return Err(Fail::NotFound(path));
    }
    let mut names: Vec<String> = match std::fs::read_dir(&path) {
        Ok(r) => r.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).filter(|n| !n.starts_with('.')).collect(),
        Err(e) if e.kind() == std::io::ErrorKind::PermissionDenied => vec![],
        Err(e) => return Err(Fail::Io(e.to_string())),
    };
    names.sort_by_key(|n| n.to_lowercase());
    let (mut dirs, mut files) = (vec![], vec![]);
    for n in names {
        let full = join(&path, &n);
        if sys::isdir(&full) {
            if dirs.len() < 500 {
                let disc = reopen::quick(&full).map_or(Json::Null, s);
                dirs.push(obj(vec![("name", s(&n)), ("disc", disc), ("project", Json::Bool(sys::isfile(&join(&full, PROJECT_FILENAME))))]));
            }
        } else if n.to_lowercase().ends_with(".iso") && files.len() < 500 {
            let size = std::fs::metadata(&full).map_or(0, |m| m.len() as i64);
            files.push(obj(vec![("name", s(&n)), ("bytes", Json::Int(size))]));
        }
    }
    let parent = sys::dirname(&path);
    let mut out = vec![
        ("path", s(&path)),
        ("parent", if parent != path { Json::Str(parent) } else { Json::Null }),
        ("home", Json::Str(sys::expanduser("~"))),
        ("disc", reopen::quick(&path).map_or(Json::Null, s)),
        ("dirs", Json::Arr(dirs)),
        ("files", Json::Arr(files)),
        ("volumes", Json::Arr(reopen::volumes())),
    ];
    if let Some(n) = named {
        out.push(("named", Json::Str(n)));
    }
    ctx.json(&obj(out));
    Ok(())
}

/// a folder, or a disc image
pub(super) fn disc_path(value: Option<&str>) -> Res<String> {
    let full = folder_arg(value)?;
    if sys::isfile(&full) && crate::pypath::splitext(&full).1.to_lowercase() != ".iso" {
        return Err(Fail::Bad("choose a disc's folder or a disc image (.iso)".into()));
    }
    if !sys::exists(&full) {
        return Err(Fail::NotFound(full));
    }
    Ok(full)
}

/// GET reopen_disc?path=: what the finished disc is, whether all of it is there and which blank disc it fits
fn disc(ctx: &mut Ctx) -> Res<()> {
    let path = disc_path(ctx.q("path"))?;
    let r = whole::report(&reopen::open(&path)?)?;
    ctx.json(&r);
    Ok(())
}

/// Several writers burn the image of one folder: the first makes it, the others wait for it and use it.
static MAKING: Mutex<()> = Mutex::new(());

fn image_of(app: &App, path: &str, label: Option<&str>, rep: &mut crate::report::Reporter) -> crate::errors::Result<Json> {
    let _one = loop {
        tools::check_cancelled()?;
        match MAKING.try_lock() {
            Ok(g) => break g,
            Err(std::sync::TryLockError::Poisoned(p)) => break p.into_inner(),
            Err(_) => std::thread::sleep(std::time::Duration::from_millis(200)),
        }
    };
    let out = output_dir(app).map_err(super::run::py_of)?;
    whole::make_image(&discimage::Crate, &reopen::open(path)?, &out, None, label, rep)
}

/// POST reopen_disc {path, label, burn, device, speed, test, wait_blank, at, copies, target, try, accepted}: the image of a finished folder
/// in the project's output folder, and burned when `burn` says so, in one job
fn make_or_burn(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let path = disc_path(get(&body, "path").as_str())?;
    let label = text(&body, "label")?;
    let found = whole::refuse_incomplete(&reopen::open(&path)?)?; // (refused now, before a job)
    let app = ctx.app;
    let on = |k: &str| get(&body, k).truthy();
    let job = if on("burn") {
        burn_folder(app, &path, label, &body)?
    } else {
        let (me, from) = (app.clone(), path.clone());
        app.start_job(Start {
            kind: "disc_image".into(),
            work: Box::new(move |_, _, rep| image_of(&me, &from, label.as_deref(), rep)),
            project: None,
            path: Some(path.clone()),
            device: None,
            entry: None,
            fmt: None,
            choices: Json::Null,
        })?
    };
    let Json::Obj(mut out) = found else { return Err(Fail::Drop("report".into())) };
    json::set(&mut out, "job", s(&job.id));
    ctx.json(&Json::Obj(out));
    Ok(())
}

fn burn_folder(app: &Arc<App>, path: &str, label: Option<String>, body: &[(String, Json)]) -> Res<Arc<Job>> {
    let device = text(body, "device")?;
    let on = |k: &str| get(body, k).truthy();
    let speed = burn::check_speed(&get(body, "speed"))?;
    let when = work::parse_at(&text(body, "at")?.map_or(Json::Null, Json::Str))?;
    let dvd = reopen::open(path)?.kind_name() == "dvd";
    let mut kept: Vec<(String, Json)> = vec![("folder".into(), s(path))];
    for key in ["copies", "target"] {
        match get(body, key) {
            Json::Null => {}
            Json::Int(v) if (0..1_000_000).contains(&v) => kept.push((key.into(), Json::Int(v))),
            _ => return Err(Fail::Bad(format!("{key} must be a whole number from 0"))),
        }
    }
    if on("test") {
        kept.push(("test".into(), Json::Bool(true)));
    }
    let opts = burn::BurnOpts {
        device: device.clone(),
        layer_break: if dvd { s("auto") } else { Json::Null },
        speed: speed.map_or(Json::Null, |x| x.json()),
        test: on("test"),
        wait_blank: if on("wait_blank") { Json::Float(burn::WAIT_BLANK) } else { Json::Null },
        ..Default::default()
    };
    // (tried first, as an image that is burned is; §496)
    let tries = (get(body, "try") != Json::Bool(false)).then_some(text(body, "accepted")?);
    let (me, from, name) = (app.clone(), path.to_string(), App::burn_log(device.as_deref()));
    let job = app.start_job(Start {
        // (a burn like that of an image: one a writer at a time, and no pause)
        kind: "burn_image".into(),
        work: Box::new(move |cx, _, rep| {
            let made = image_of(&me, &from, label.as_deref(), rep)?;
            let iso = made.get("iso").map(Json::to_str).unwrap_or_default();
            let tried = match &tries {
                Some(accepted) => crate::tried::job::before_burn(cx, rep, &iso, accepted.as_deref(), Some(&me.dir()))?,
                None => Json::Null,
            };
            work::wait_until(when.as_ref(), rep)?;
            let log = join(&output_dir(&me).map_err(super::run::py_of)?, &name);
            let mut r = cx.burn(rep, &iso, &burn::BurnOpts { log: Some(log), ..opts })?;
            if let Json::Obj(o) = &mut r {
                json::set(o, "image", s(&iso));
                json::set(o, "image_bytes", made.get("bytes").cloned().unwrap_or(Json::Null));
                if tried.truthy() {
                    json::set(o, "tried", tried);
                }
            }
            Ok(r)
        }),
        project: None,
        path: Some(path.into()),
        device,
        entry: None,
        fmt: None,
        choices: Json::Null,
    })?;
    *job.run.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = kept;
    Ok(job)
}

/// GET reopen_titles?path=&format=: the disc's titles, for the dialog they are chosen in
fn titles(ctx: &mut Ctx) -> Res<()> {
    let path = disc_path(ctx.q("path"))?;
    let format = ctx.q("format").unwrap_or("dvd").to_string();
    ctx.json(&reopen::titles::look(&reopen::open(&path)?, &format)?);
    Ok(())
}

/// POST reopen_import {path, titles: [{number, audio: [{n, lang}], subtitles: [{n, lang}]}], project}: a job whose result is
/// the project with the titles in it. The page puts them into the project as it then is, and saves it.
fn import(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let path = disc_path(get(&body, "path").as_str())?;
    let want = reopen::titles::wanted(&get(&body, "titles"))?;
    let menus = get(&body, "menus").truthy();
    if want.as_ref().is_some_and(|w| w.is_empty()) {
        return Err(Fail::Bad("no title is chosen".into()));
    }
    reopen::open(&path)?; // (refused now, before a job)
    let data = project_or_empty(app, &body)?;
    let (me, from) = (app.clone(), path.clone());
    let job = app.start_job(Start {
        kind: "import_disc".into(),
        work: Box::new(move |cx, _, rep| {
            let (project, report) = reopen::titles::import_all(cx, &reopen::open(&from)?, &data, &me.dir(), want.as_deref(), menus, rep)?;
            Ok(obj(vec![("project", project), ("report", report), ("media", media(&me).map_err(super::run::py_of)?)]))
        }),
        project: None,
        path: Some(path),
        device: None,
        entry: None,
        fmt: None,
        choices: Json::Null,
    })?;
    ctx.json(&obj(vec![("job", s(&job.id))]));
    Ok(())
}

/// POST reopen_pictures {track, clips}: the pictures of a picture subtitle, with their times in the title. `track` is the
/// project's own entry; `clips` ([{source, in, duration}]) when the title is made of several.
fn pictures(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let track = get(&body, "track");
    let of = |v: &Json, k: &str| v.get(k).cloned().unwrap_or(Json::Null);
    let file = resolve(app, of(&track, "file").as_str())?;
    let mut clips = vec![];
    for c in get(&body, "clips").as_arr().into_iter().flatten() {
        clips.push(crate::model::Clip {
            source: Some(resolve(app, of(c, "source").as_str())?), start: of(c, "in").f(), end: None, duration: Some(of(c, "duration").f()),
            hold: None, fit: Json::Null, transition: Json::Null, transition_duration: 0.0, look: Default::default(),
        });
    }
    let stream = of(&track, "stream").f() as i64;
    if !(1..=32).contains(&stream) {
        return Err(Fail::Bad("stream is 1 to 32".into()));
    }
    let sub = crate::model::SubtitleTrack {
        file: Some(file), lang: Json::Null, default: false, position: Json::Null, color: Json::Null, offset: 0.0, forced: false, style: Json::Null,
        stream: Some(stream), palette: of(&track, "palette").as_arr().into_iter().flatten().map(Json::to_str).collect(), pictures: of(&track, "pictures"),
    };
    let cache = crate::settings::cache_dir(&crate::settings::ProcessEnv, &app.dir())?;
    let cx = app.cx();
    let (about, rows) = cx.tools(|t| reopen::pictures::rows(t, &cache, &sub, &clips))?;
    let key = |x: &Json| {
        let path = x.get("image").and_then(Json::as_str).unwrap_or("").to_string();
        format!("{}/{}", sys::basename(&sys::dirname(&path)), sys::basename(&path))
    };
    let rows = rows.into_iter().map(|mut x| {
        let k = key(&x);
        if let Json::Obj(o) = &mut x { json::set(o, "image", s(&k)); }
        x
    }).collect();
    ctx.json(&obj(vec![("frame", of(&about, "frame")), ("pictures", Json::Arr(rows))]));
    Ok(())
}

/// GET reopen_picture?key=<folder>/<file>: one of them, as POST reopen_pictures named it
fn one_picture(ctx: &mut Ctx) -> Res<()> {
    let key = ctx.q("key").unwrap_or("").to_string();
    let good = key.split_once('/').is_some_and(|(a, b)| {
        a.len() == 24 && a.bytes().all(|c| c.is_ascii_hexdigit()) && b.strip_suffix(".png").is_some_and(|n| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit()))
    });
    let path = join(&join(&crate::settings::cache_dir(&crate::settings::ProcessEnv, &ctx.app.dir())?, "pictures"), &key);
    match std::fs::read(&path) {
        Ok(data) if good => ctx.send(200, &data, "image/png", &[("Cache-Control", "private, max-age=600".into())]),
        _ => return Err(Fail::NotFound(key)),
    }
    Ok(())
}
