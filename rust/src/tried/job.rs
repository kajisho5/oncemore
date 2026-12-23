//! The try as a step of the app's jobs: after a build, before a burn, or by itself. Every job that burns asks
//! `before_burn`, so that no way to a disc leaves it out.

use super::expect::Expect;
use super::words::{say, Say};
use super::{made, report, run};
use crate::errors::{oncemore, Result};
use crate::json::{self, Json};
use crate::model::Project;
use crate::report::Reporter;
use crate::work::Cx;

/// Whether a fault stops a burn. (False: it is shown, and the burn goes on.)
pub const FAULTS_STOP: bool = true;

/// `accepted` of a burn whose disc could not be tried, and that goes on all the same.
pub const UNTRIED: &str = "untried";

/// `accepted` of a burn that goes on whatever is found (the command line's --burn-anyway).
pub const ANYWAY: &str = "anyway";

fn s(v: &str) -> Json {
    Json::str(v)
}

fn now() -> f64 {
    static START: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    START.get_or_init(std::time::Instant::now).elapsed().as_secs_f64()
}

/// The app's cache folder, for a disc or a project in `base`.
pub fn cache(base: &str) -> String {
    crate::settings::cache_dir(&crate::settings::ProcessEnv, base).unwrap_or_else(|_| crate::pypath::join(base, ".oncemore-cache"))
}

fn cache_root() -> Option<String> {
    crate::settings::cache_folder(&crate::settings::ProcessEnv).as_str().map(str::to_string)
}

/// Reports of discs that belong to no project, where no cache folder was chosen: nothing is left beside a disc.
fn loose() -> String {
    std::env::temp_dir().join("oncemore-reports").to_string_lossy().to_string()
}

/// The folders a report of this disc can be in. `base`: the project that is open.
pub fn homes(path: &str, base: Option<&str>) -> Vec<String> {
    let dir = crate::pypath::dirname(&run::disc_path(path));
    let mut out: Vec<String> = base.map(cache).into_iter().collect();
    // (an image lies beside its project or in the project's output folder)
    out.extend([cache(&dir), cache(&crate::pypath::dirname(&dir))]);
    if let Some(root) = cache_root() {
        let more = std::fs::read_dir(root).into_iter().flatten().flatten().map(|e| e.path().to_string_lossy().to_string());
        out.extend(more);
    }
    out.push(loose());
    out
}

/// The report of a disc, when it was tried and has not changed since; and the folder its pictures are in.
pub fn find(path: &str, base: Option<&str>) -> Result<Option<(Json, String)>> {
    let path = run::disc_path(path);
    let key = run::key_of(&path)?;
    Ok(homes(&path, base).into_iter().find_map(|h| {
        let mut r = run::read(&h, &key)?;
        // (it may have been moved or renamed)
        if let Json::Obj(o) = &mut r {
            json::set(o, "path", s(&path));
        }
        Some((r, run::folder_of(&h, &key)))
    }))
}

/// What should come, from the project as it is now.
pub fn from_project(cx: &Cx, rep: &mut Reporter, mut p: Box<Project>, bluray: bool) -> Result<Expect> {
    let layouts = if bluray { vec![] } else { cx.layouts(&p)? };
    let c = cx.inspect(rep, &mut p, true, if bluray { "bluray" } else { "dvd" })?;
    Ok(Expect { project: *p, layouts, summary: c.summary, made: None })
}

/// What should come, from the build this thread has just made.
pub fn from_build(res: &Json) -> Option<Expect> {
    let m = made::take()?;
    let layouts = m.layouts.iter().map(|(id, g)| {
        (id.clone(), g.iter().map(|g| crate::simulate::Geom { id: Json::Str(g.id.clone()), nav: g.nav.clone(), auto: g.auto, action: g.action.clone() }).collect())
    }).collect();
    Some(Expect { project: m.project.clone(), layouts, summary: res.clone(), made: Some(m) })
}

/// The step. `every`: every picture is decoded.
pub fn try_disc(cx: &Cx, rep: &mut Reporter, path: &str, expect: Option<Expect>, every: bool, base: Option<&str>) -> Result<Json> {
    rep.step(&s("try"), &s("Trying the disc"), &Json::Null);
    let cache = match (&expect, base) {
        (Some(e), _) => cache(&e.project.base_dir),
        (None, Some(b)) => cache(b),
        (None, None) if cache_root().is_some() => cache(&crate::pypath::dirname(&run::disc_path(path))),
        _ => loose(),
    };
    let w = run::Want { path, expect, every, cache: &cache };
    cx.tools(|t| run::check(t, &w, &mut |f| {
        rep.progress(now(), &s("try"), f, &Json::Null, &Json::Null);
        Ok(())
    }))
}

/// What a job's result carries of a report.
pub fn brief(r: &Json) -> Json {
    let g = |k: &str| r.get(k).cloned().unwrap_or(Json::Null);
    let first = r.get("faults").and_then(Json::as_arr).and_then(|f| f.first()).and_then(|f| f.get("say")).cloned();
    Json::Obj(vec![
        ("report".into(), g("id")), ("path".into(), g("path")), ("faults".into(), Json::Int(report::faults(r))), ("line".into(), g("line")),
        ("first".into(), first.unwrap_or(Json::Null)),
    ])
}

/// What a build made, as the check opens it.
fn output(res: &Json) -> Option<String> {
    ["iso", "video_ts", "bdmv", "avchd"].iter().find_map(|k| res.get(k).and_then(Json::as_str)).map(run::disc_path)
}

fn not_tried(why: &str) -> Say {
    say(format!("The disc could not be tried: {why}"), format!("ディスクを試せませんでした：{why}"))
}

/// After a build: the disc is tried and the result says so (`tried`). It never makes a build fail.
pub fn after_build(cx: &Cx, rep: &mut Reporter, res: &mut Json) -> Result<()> {
    let expect = from_build(res);
    let (Some(path), Json::Obj(o)) = (output(res), &mut *res) else { return Ok(()) };
    let said = match try_disc(cx, rep, &path, expect, false, None) {
        Ok(r) => brief(&r),
        Err(e) if e.kind == "Cancelled" => return Err(e),
        Err(e) => {
            let line = not_tried(&super::words_of(&e));
            Json::Obj(vec![("report".into(), Json::Null), ("path".into(), s(&path)), ("faults".into(), Json::Int(0)), ("line".into(), line.json()), ("first".into(), Json::Null)])
        }
    };
    json::set(o, "tried", said);
    Ok(())
}

/// Before a burn: the image's report, made now when there is none. A fault stops the burn (`disc_faults`) unless
/// `accepted` names that very report; an image that could not be tried stops it once (`try_failed`).
pub fn before_burn(cx: &Cx, rep: &mut Reporter, image: &str, accepted: Option<&str>, base: Option<&str>) -> Result<Json> {
    if crate::contract::as_1_6() || accepted == Some(UNTRIED) {
        return Ok(Json::Null);
    }
    let known = find(image, base).ok().flatten().map(|f| f.0);
    let r = match known.map_or_else(|| try_disc(cx, rep, image, None, false, base), Ok) {
        Ok(r) => r,
        Err(e) if e.kind == "Cancelled" || super::code_of(&e) == "disc_protected" => return Err(e),
        // (another kind of image: there is nothing to try)
        Err(e) if super::code_of(&e) == "not_a_disc" => return Ok(Json::Null),
        Err(_) if accepted == Some(ANYWAY) => return Ok(Json::Null),
        Err(e) => {
            let why = super::words_of(&e);
            return oncemore("OncemoreError", format!("The disc could not be tried: {why}. Nothing was burned."), vec![
                ("code", s("try_failed")), ("params", Json::Obj(vec![("why".into(), s(&why)), ("image".into(), s(image)), ("report".into(), s(UNTRIED))])),
                ("details", Json::Obj(vec![("image".into(), s(image)), ("report".into(), s(UNTRIED))])),
            ]);
        }
    };
    let n = report::faults(&r);
    let id = r.get("id").and_then(Json::as_str).unwrap_or("").to_string();
    if n > 0 && FAULTS_STOP && accepted != Some(&id) && accepted != Some(ANYWAY) {
        let first = r.get("faults").and_then(Json::as_arr).and_then(|f| f.first()).and_then(|f| f.get("say")).cloned().unwrap_or(Json::Null);
        let more = vec![("report".to_string(), s(&id)), ("image".into(), s(image)), ("count".into(), Json::Int(n)), ("first".into(), first.clone())];
        return oncemore("DiscFaultsError", format!("{} found on the disc. Nothing was burned, and the image is kept. The first: {}",
                                                   report::count(n as usize, "fault was", "faults were"), report::said(Some(&first), "en")), vec![
            ("code", s("disc_faults")),
            ("params", Json::Obj(vec![("n".into(), Json::Int(n))])),
            ("details", Json::Obj(more)),
        ]);
    }
    Ok(brief(&r))
}
