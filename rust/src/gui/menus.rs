//! Menus made from the videos: the designs, the pictures found, and the menus filled with them (DECISIONS §494).

use std::sync::{Arc, Mutex};

use super::api::{get, has, obj, project_or_saved};
use super::media::{asked, picture, qf, qi, stoppable};
use super::run::lock;
use super::{App, Ctx, Fail, Res};
use crate::build::join;
use crate::designs::{self, Fonts, Picture, Words};
use crate::json::Json;
use crate::model::{Adjust, Project};
use crate::stills::{self, Played};
use crate::{pyos, tools};

pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "get_designs" => list(ctx),
        "get_design_font" => font(ctx),
        "post_stills" => find(ctx),
        "get_still" => still(ctx),
        "post_designs_fill" => fill(ctx),
        "post_designs_look" => look(ctx),
        "post_designs_make" => make(ctx),
        "post_designs_change" => change(ctx),
        "post_design_font_use" => use_font(ctx),
        _ => return None,
    })
}

fn list(ctx: &mut Ctx) -> Res<()> {
    let designs = designs::all()
        .iter()
        .map(|d| {
            let views = d.get("views").and_then(Json::as_arr).map(|v| v.iter().filter_map(|x| x.get("id").cloned()).collect()).unwrap_or_default();
            obj(vec![("id", d.get("id").cloned().unwrap_or(Json::Null)), ("name", d.get("name").cloned().unwrap_or(Json::Null)), ("for", d.get("for").cloned().unwrap_or(Json::Null)), ("views", Json::Arr(views))])
        })
        .collect();
    ctx.json(&obj(vec![
        ("designs", Json::Arr(designs)),
        ("occasions", Json::Arr(designs::OCCASIONS.iter().map(|o| Json::str(o)).collect())),
        ("fonts", Json::Arr(designs::font_names().iter().map(|f| Json::str(f)).collect())),
    ]));
    Ok(())
}

/// One of the shipped fonts, by its name only (no path is taken)
fn font(ctx: &mut Ctx) -> Res<()> {
    let name = ctx.q("name").unwrap_or("").to_string();
    if !designs::font_names().contains(&name) {
        return Err(Fail::NotFound(name));
    }
    let data = std::fs::read(join(&designs::fonts_dir(), &format!("{name}.ttf"))).map_err(|e| Fail::Io(super::sys::strerror(&e)))?;
    picture(ctx, &data, "font/ttf")
}

/// A shipped font chosen for something: its copy in the project, so that the project moves to another computer whole
fn use_font(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let name = get(&body, "name").as_str().unwrap_or("").to_string();
    if !designs::font_names().contains(&name) {
        return Err(Fail::NotFound(name));
    }
    let base = ctx.app.dir();
    designs::copy_fonts(&base, &[name.clone()])?;
    ctx.json(&obj(vec![("path", Json::Str(format!("media/fonts/{name}.ttf")))]));
    Ok(())
}

/// The titles the last searches were about, for the pictures the page then asks for one by one
static ASKED: Mutex<Vec<(String, Arc<Played>)>> = Mutex::new(vec![]);
const ASKED_MOST: usize = 400;

fn remember(app: &App, p: &Project) -> Vec<(String, String, Arc<Played>)> {
    let cx = app.cx();
    let mut out = vec![];
    for t in &p.titles {
        let key = stills::title_key(t);
        let there = lock(&ASKED).iter().find(|(k, _)| *k == key).map(|(_, t)| t.clone());
        let played = there.or_else(|| stills::played(&cx, p, t).map(Arc::new));
        if let Some(t2) = played {
            let mut a = lock(&ASKED);
            a.retain(|(k, _)| *k != key);
            if a.len() >= ASKED_MOST {
                a.remove(0);
            }
            a.push((key.clone(), t2.clone()));
            out.push((t.id.clone(), key, t2));
        }
    }
    out
}

fn texts(v: &Json) -> Vec<String> {
    v.as_arr().map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect()).unwrap_or_default()
}

fn find(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let found = stoppable(app, &body, || {
        // (its menus are not asked about: one that cannot be drawn yet must not keep the pictures away)
        let p = app.build(&designs::bare(&data), false, false, None)?;
        let titles = remember(app, &p);
        let v = stills::find(&app.cx(), &p, &texts(&get(&body, "titles")), get(&body, "quick").truthy())?;
        let list = v
            .iter()
            .map(|s| {
                let Json::Obj(mut o) = s.to_json() else { unreachable!() };
                let key = titles.iter().find(|t| t.0 == s.title).map_or("", |t| t.1.as_str());
                o.push(("key".into(), Json::str(key)));
                Json::Obj(o)
            })
            .collect();
        let without: Vec<Json> = p.titles.iter().filter(|t| !v.iter().any(|s| s.title == t.id)).map(|t| Json::str(&t.id)).collect();
        let keys = titles.iter().map(|t| (t.0.clone(), Json::str(&t.1))).collect();
        Ok(obj(vec![("stills", Json::Arr(list)), ("without", Json::Arr(without)), ("keys", Json::Obj(keys))]))
    })?;
    ctx.json(&found);
    Ok(())
}

/// A picture of a title for the page, before it is a file: cropped, blurred and darkened as a menu asks
fn still(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let (key, time) = (ctx.q("key").unwrap_or("").to_string(), qf(ctx, "time", 0.0)?);
    let width = qi(ctx, "w", 480)?.clamp(16, 1920);
    let Some(t) = lock(&ASKED).iter().find(|(k, _)| *k == key).map(|(_, t)| t.clone()) else {
        return Err(Fail::NotFound(key));
    };
    let dir = stills::folder(&app.dir());
    let file = join(&dir, &format!("{key}-{:.3}.jpg", time.max(0.0)));
    if !pyos::isfile(&file) {
        let data = stills::grab(&app.cx(), &t, time, "scale=w='min(960,iw)':h=-2:out_range=pc,setsar=1,format=yuvj420p", &["-q:v", "3", "-f", "image2", "-c:v", "mjpeg"])?;
        if data.is_empty() {
            return Err(Fail::NotFound(format!("{time}")));
        }
        stills::keep(&file, &data);
    }
    let mut crop = None;
    if let Some(c) = ctx.q("crop") {
        let v: Vec<f64> = c.split(',').filter_map(|x| x.parse::<f64>().ok()).map(|v| v.clamp(0.0, 1.0)).collect();
        if v.len() == 4 {
            crop = Some([v[0], v[1], v[2].min(1.0 - v[0]).max(0.01), v[3].min(1.0 - v[1]).max(0.01)].into_iter().map(Json::Float).collect());
        }
    }
    let a = Adjust {
        crop,
        brightness: Json::Float(qf(ctx, "b", 0.0)?.clamp(-1.0, 1.0)),
        contrast: Json::Float(qf(ctx, "c", 1.0)?.clamp(-1000.0, 1000.0)),
        saturation: Json::Float(qf(ctx, "s", 1.0)?.clamp(0.0, 3.0)),
        blur: qf(ctx, "bl", 0.0)?.clamp(0.0, 1024.0),
        fade: [0.0; 4],
        warmth: qf(ctx, "wm", 0.0)?.clamp(-5.0, 5.0),
        tint: qf(ctx, "tn", 0.0)?.clamp(-5.0, 5.0),
    };
    let data = app.adjusted(&file, 0.0, &a, width)?;
    picture(ctx, &data, "image/png")
}

/// The pictures the page names, with what is measured of each. Those of a title that is gone are left out.
fn pictures(app: &App, p: &Project, given: &Json) -> Res<Vec<Picture>> {
    let titles = remember(app, p);
    let mut out = vec![];
    for g in given.as_arr().cloned().unwrap_or_default() {
        let (title, time) = (g.get("title").and_then(Json::as_str).unwrap_or("").to_string(), g.get("time").map_or(0.0, Json::f));
        let Some(t) = titles.iter().find(|t| t.0 == title) else { continue };
        tools::check_cancelled()?;
        if let Some(look) = stills::look(&app.cx(), p, &t.2, time)? {
            out.push(Picture { title, time, score: g.get("score").map_or(0.5, Json::f), look, file: None });
        }
    }
    Ok(out)
}

fn words(data: &Json, body: &[(String, Json)]) -> Words {
    let w = get(body, "words");
    let t = |k: &str| crate::unicode::whole(w.get(k).and_then(Json::as_str).unwrap_or(""));
    Words {
        heading: if w.get("heading").is_some() { t("heading") } else { designs::heading_of(data) },
        sub: t("sub"),
        lang: t("lang"),
        chapters: w.get("chapters").is_none_or(Json::truthy),
        colors: match w.get("colors") {
            Some(Json::Obj(c)) => c.iter().filter_map(|(k, v)| Some((k.clone(), v.as_str()?.to_string()))).collect(),
            _ => vec![],
        },
        view: Some(t("view")).filter(|v| !v.is_empty()),
        picked: get(body, "picked").truthy(),
        ..Default::default()
    }
}

fn fill(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let answer = stoppable(app, &body, || {
        let p = app.build(&designs::bare(&data), false, false, None)?;
        let pictures = pictures(app, &p, &get(&body, "pictures"))?;
        let w = words(&data, &body);
        let fonts = Fonts::new();
        let one = get(&body, "design").as_str().map(String::from);
        let mut out = vec![];
        for d in designs::all() {
            let id = d.get("id").and_then(Json::as_str).unwrap_or("").to_string();
            if one.as_ref().is_some_and(|o| *o != id) {
                continue;
            }
            tools::check_cancelled()?;
            // (one that cannot be made says why on its card; the others are there)
            let set = match designs::fill(&d, &data, &pictures, &w, &fonts) {
                Ok(s) => s.to_json(),
                Err(e) => designs::told(&e),
            };
            out.push(obj(vec![("id", Json::Str(id)), ("set", set)]));
        }
        Ok(Json::Arr(out))
    })?;
    ctx.json(&obj(vec![("designs", answer)]));
    Ok(())
}

/// One menu of a design as the disc will have it, before anything of it is in the project: the answer of /api/preview
fn look(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let seen = stoppable(app, &body, || {
        let p = app.build(&designs::bare(&data), false, false, None)?;
        let pictures = pictures(app, &p, &get(&body, "pictures"))?;
        let d = designs::named(get(&body, "design").as_str().unwrap_or(""))?;
        let mut set = designs::fill(&d, &data, &pictures, &words(&data, &body), &Fonts::new())?;
        let project = designs::tried(&app.cx(), &p, &data, &mut set)?;
        let part = get(&body, "part").f().max(0.0) as usize;
        let menu = set.menus.get(part).or(set.menus.first()).and_then(|m| m.get("id").cloned()).unwrap_or(Json::Null);
        Ok(app.render_preview(&project, &menu, &asked(&body))?)
    })?;
    ctx.json(&seen);
    Ok(())
}

/// A set written, with the whole project it makes: the page puts that in its place as one change
fn with_project(set: Json, project: Json) -> Json {
    let Json::Obj(mut o) = set else { return set };
    o.push(("project".into(), project));
    Json::Obj(o)
}

/// The menus of one design, with their pictures and fonts written into the project; the page puts them in it
fn make(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let set = stoppable(app, &body, || {
        let p = app.build(&designs::bare(&data), false, false, None)?;
        let pictures = pictures(app, &p, &get(&body, "pictures"))?;
        let d = designs::named(get(&body, "design").as_str().unwrap_or(""))?;
        let mut set = designs::fill(&d, &data, &pictures, &words(&data, &body), &Fonts::new())?;
        designs::write(&app.cx(), &p, &mut set)?;
        Ok(with_project(set.to_json(), designs::put(&data, &set, get(&body, "first").truthy())))
    })?;
    ctx.json(&set);
    Ok(())
}

/// Menus that are there in another design, or in their own again with what the disc has now
fn change(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let data = project_or_saved(app, &body)?;
    let answer = stoppable(app, &body, || {
        let p = app.build(&designs::bare(&data), false, false, None)?;
        let t = |k: &str| get(&body, k).as_str().map(String::from).filter(|x| !x.is_empty());
        let given = if has(&body, "pictures") { Some(pictures(app, &p, &get(&body, "pictures"))?) } else { None };
        let mut how = designs::Change {
            menu: t("menu").unwrap_or_default(),
            design: t("design"),
            view: t("view"),
            only: get(&body, "only").truthy(),
            lang: get(&body, "words").get("lang").and_then(Json::as_str).unwrap_or("").to_string(),
            colors: words(&data, &body).colors,
            keep_colors: !get(&body, "reset_colors").truthy(),
            pictures: given,
            add: get(&body, "add").truthy(),
            popup: get(&body, "popup").truthy(),
        };
        let write = get(&body, "write").truthy();
        let fonts = Fonts::new();
        let one = |how: &designs::Change| -> crate::errors::Result<Json> {
            let mut set = designs::change(&app.cx(), &p, &data, how, &fonts)?;
            if write {
                designs::write(&app.cx(), &p, &mut set)?;
                return Ok(with_project(set.to_json(), designs::put(&data, &set, false)));
            }
            Ok(set.to_json())
        };
        if !get(&body, "all").truthy() {
            return Ok(one(&how)?);
        }
        let mut out = vec![];
        for d in designs::all() {
            tools::check_cancelled()?;
            let id = d.get("id").and_then(Json::as_str).unwrap_or("").to_string();
            how.design = Some(id.clone());
            let set = one(&how).unwrap_or_else(|e| designs::told(&e));
            out.push(obj(vec![("id", Json::Str(id)), ("set", set)]));
        }
        Ok(obj(vec![("designs", Json::Arr(out))]))
    })?;
    ctx.json(&answer);
    Ok(())
}
