//! The app's answers about a disc that is tried (2.0; DECISIONS §496): whether it was, its report and pictures, trying it
//! now, the discs in the drives.

use std::sync::Arc;

use super::api::{get, obj, resolve};
use super::jobs::Job;
use super::run::{py_of, Start};
use super::sys;
use super::{App, Ctx, Fail, Res};
use crate::errors::Result;
use crate::json::{self, Json};
use crate::tried::files::{Files, Kind};
use crate::tried::{job, report, run};

fn s(v: &str) -> Json {
    Json::str(v)
}

/// A disc named by the page: an image, or a folder with VIDEO_TS or BDMV (its full path, or one of the project's).
fn place(app: &App, v: &Json) -> Res<String> {
    let v = crate::unicode::strip(v.as_str().unwrap_or("")).to_string();
    if v.is_empty() {
        return Err(Fail::Bad("missing disc".into()));
    }
    let p = sys::expanduser(&v);
    let full = if p.starts_with('/') { sys::realpath(&p) } else { resolve(app, Some(&v))? };
    if !std::path::Path::new(&full).exists() {
        return Err(Fail::NotFound(full));
    }
    Ok(run::disc_path(&full))
}

/// GET try?path=: the disc's report, when it was tried and has not changed since. `changed`: the project was changed after
/// the disc was built; null when the disc is not the open project's.
fn known(ctx: &mut Ctx) -> Res<()> {
    let path = place(ctx.app, &ctx.q("path").map_or(Json::Null, s))?;
    let found = job::find(&path, Some(&ctx.app.dir()))?;
    let (r, changed) = match found {
        Some((r, folder)) => {
            let c = job::changed(&r, &folder, &ctx.app.path());
            (r, c.map_or(Json::Null, Json::Bool))
        }
        None => (Json::Null, Json::Null),
    };
    ctx.json(&obj(vec![("report", r), ("changed", changed)]));
    Ok(())
}

/// GET try_picture?path=&key=
fn picture(ctx: &mut Ctx) -> Res<()> {
    let path = place(ctx.app, &ctx.q("path").map_or(Json::Null, s))?;
    let key = ctx.q("key").unwrap_or("").to_string();
    if key.is_empty() || !key.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-') {
        return Err(Fail::Bad("no such picture".into()));
    }
    let Some((_, folder)) = job::find(&path, Some(&ctx.app.dir()))? else { return Err(Fail::NotFound(key)) };
    let file = format!("{folder}/{key}.jpg");
    if !sys::isfile(&file) {
        return Err(Fail::NotFound(key));
    }
    Ok(ctx.send_file(&file, "image/jpeg")?)
}

/// GET try_places: the discs in the drives
fn places(ctx: &mut Ctx) -> Res<()> {
    let list = job::discs().into_iter().map(|(p, n, k)| obj(vec![("path", s(&p)), ("name", s(&n)), ("kind", s(k))])).collect();
    ctx.json(&obj(vec![("discs", Json::Arr(list))]));
    Ok(())
}

/// POST try {path, image, compare, every}: a job
fn start(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let path = place(ctx.app, &get(&body, "path"))?;
    let image = match get(&body, "image") {
        Json::Null => None,
        v => Some(place(ctx.app, &v)?),
    };
    let on = |k: &str| get(&body, k).truthy();
    let job = ctx.app.try_with_source(&path, image, on("compare"), on("every"), on("standalone"))?;
    ctx.json(&obj(vec![("job", s(&job.id))]));
    Ok(())
}

/// POST try_save {path, lang}: the report as one HTML file beside the disc (a disc in a drive: in the output folder)
fn save(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let path = place(ctx.app, &get(&body, "path"))?;
    let lang = get(&body, "lang").as_str().unwrap_or("en").to_string();
    let Some((r, folder)) = job::find(&path, Some(&ctx.app.dir()))? else { return Err(Fail::NotFound(path)) };
    let text = report::html(&r, &folder, &lang);
    let name = path.rsplit('/').next().unwrap_or("disc");
    let name = name.strip_suffix(".iso").unwrap_or(name);
    let tail = if lang.starts_with("ja") { "試した結果" } else { "what was tried" };
    let out = super::api::output_dir(ctx.app)?;
    let mut last = None;
    for dir in [crate::pypath::dirname(&path), out] {
        if job::discs().iter().any(|d| path.starts_with(&d.0)) && path.starts_with(&dir) {
            continue;
        }
        if crate::pyos::makedirs(&dir, true).is_err() {
            continue;
        }
        let to = (1..1000).map(|n| if n == 1 { format!("{dir}/{name} - {tail}.html") } else { format!("{dir}/{name} - {tail} {n}.html") })
            .find(|p| !std::path::Path::new(p).exists());
        let Some(to) = to else { continue };
        match std::fs::write(&to, &text) {
            Ok(()) => {
                ctx.json(&obj(vec![("path", s(&to))]));
                return Ok(());
            }
            Err(e) => last = Some(super::api::os_fail(&e, &to)),
        }
    }
    Err(last.unwrap_or(Fail::Bad("nowhere to save it".into())))
}

impl App {
    /// A disc tried by itself. `image`: it was burned from this one, and is held against it. `compare`: with the open
    /// project; a disc whose report was made with its project is held against that again, as it was then.
    pub fn start_try(self: &Arc<App>, path: &str, image: Option<String>, compare: bool, every: bool) -> Res<Arc<Job>> {
        self.try_with_source(path, image, compare, every, false)
    }

    fn try_with_source(self: &Arc<App>, path: &str, image: Option<String>, compare: bool, every: bool, standalone: bool) -> Res<Arc<Job>> {
        let (me, disc) = (self.clone(), path.to_string());
        let base = self.dir();
        self.start_job(Start {
            kind: "try_disc".into(),
            work: Box::new(move |cx, _, rep| {
                if let Some(image) = image {
                    return Ok(brief(&job::try_burned(rep, &disc, &image, Some(&base))?));
                }
                let bluray = !Files::open(&disc)?.discs().iter().any(|d| d.0 == Kind::Dvd);
                let read = |p: &str| std::fs::read_to_string(p).ok();
                let from = if standalone {
                    None
                } else if compare {
                    let file = me.path();
                    let text = match std::fs::read_to_string(&file) {
                        Ok(t) => t,
                        Err(e) => return crate::errors::value_error(format!("{file}: {e}")),
                    };
                    Some((file, text))
                } else {
                    job::find(&disc, Some(&base))?.and_then(|(r, folder)| {
                        Some((r.get("project")?.as_str()?.to_string(), read(&format!("{folder}/project.json"))?))
                    })
                };
                let expect = match from {
                    Some((file, text)) => {
                        let mut made = || -> Result<_> {
                            let p = me.project(&json::parse(&text)?, &file, false, Some(if bluray { "bluray" } else { "dvd" }))?;
                            job::from_project(cx, rep, p, bluray, Some(text.clone()))
                        };
                        match made() {
                            Ok(e) => Some(e),
                            Err(e) if compare || e.kind == "Cancelled" => return Err(e),
                            // (its recordings are gone: the disc is tried by itself)
                            Err(_) => None,
                        }
                    }
                    None => None,
                };
                Ok(brief(&job::try_again(cx, rep, &disc, expect, every, Some(&base), if compare { "current" } else { "previous" })?))
            }),
            project: None,
            path: Some(path.into()),
            device: None,
            entry: None,
            fmt: None,
            choices: Json::Null,
        }).map_err(|f| Fail::from(py_of(f)))
    }
}

fn brief(r: &Json) -> Json {
    obj(vec![("tried", job::brief(r))])
}

pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "get_try" => known(ctx),
        "post_try" => start(ctx),
        "get_try_picture" => picture(ctx),
        "post_try_save" => save(ctx),
        "get_try_places" => places(ctx),
        _ => return None,
    })
}
