//! The endpoints that read recordings, draw or build (step 10c, DECISIONS
//! §437): what the Python server's Handler.api_* does with ffmpeg, a disc,
//! a writer or another folder. The work behind them is in `run`.

use std::sync::Arc;

use super::api::*;
use super::run::{lock, py_of, Preview};
use super::sys::{self, join};
use super::{jobs, note_recent, App, Ctx, Fail, Res};
use crate::json::{self, Json};
use crate::model::Project;
use crate::py::{self, repr_str};
use crate::report::Reporter;
use crate::tools;
use crate::work::WorkFonts;
use crate::writes::{beside, numbered};
use crate::{burn, chapterfile, clips, discread, pyos, silencechapters as sc, simulate, subtitles};

type Body = [(String, Json)];

/// SAVE_AS_SKIP: what the build makes again
const SAVE_AS_SKIP: [&str; 5] = ["output", ".work", ".oncemore-cache", ".oncemore-backup", "__pycache__"];
const EXPORT_DIR: &str = "exports";
/// NOT_ITS_PICTURE: what a title made of clips or pictures is not drawn from (§512)
const NOT_ITS_PICTURE: [&str; 26] = [
    "menus", "playlists", "scripts", "flowchart", "first_play", "title_key", "layer_break", "rom_files", "font",
    "subtitle_style", "theme", "chapter_menu", "output_folder", "end_action", "remote_menu", "prohibit", "buttons",
    "button_colors", "chapters", "auto_chapter_menu", "audio_tracks", "angles", "subtitles", "captions", "in", "out",
];
const SYSFS: &str = "/sys/block";

fn s(x: &str) -> Json {
    Json::str(x)
}

fn bad<T>(m: impl Into<String>) -> Res<T> {
    Err(Fail::Bad(m.into()))
}

/// body.get(key, default)
fn get_or(body: &Body, key: &str, d: Json) -> Json {
    if has(body, key) {
        get(body, key)
    } else {
        d
    }
}

/// str(body.get(key) or "")
pub(super) fn text_or(body: &Body, key: &str) -> String {
    py_str(&or(get(body, key), s("")))
}

/// float(v)
fn float(v: &Json) -> Res<f64> {
    Ok(py::float_call(v)?)
}

/// float(q.get(key, d))
pub(super) fn qf(ctx: &Ctx, key: &str, d: f64) -> Res<f64> {
    ctx.q(key).map_or(Ok(d), |v| float(&s(v)))
}

/// int(q.get(key, d))
pub(super) fn qi(ctx: &Ctx, key: &str, d: i64) -> Res<i64> {
    ctx.q(key).map_or(Ok(d), |v| py_int(&s(v)))
}

/// `x or None` which must be a string
fn opt(body: &Body, key: &str, message: &str) -> Res<Option<String>> {
    match get(body, key) {
        Json::Str(x) if !x.is_empty() => Ok(Some(x)),
        x if !x.truthy() => Ok(None),
        _ => bad(message),
    }
}

/// App.resolve of a request's value
pub(super) fn resolve_j(app: &App, v: &Json) -> Res<String> {
    match v {
        Json::Str(x) => resolve(app, Some(x)),
        x if !x.truthy() => resolve(app, None),
        x => bad(format!("join() argument must be str, bytes, or os.PathLike object, not '{}'", x.class())),
    }
}

/// The items of `v or []` as a for loop takes them
fn iterate(v: &Json) -> Res<Vec<Json>> {
    match v {
        Json::Arr(a) => Ok(a.clone()),
        Json::Str(x) => Ok(x.chars().map(|c| Json::Str(c.to_string())).collect()),
        Json::Obj(o) => Ok(o.iter().map(|(k, _)| s(k)).collect()),
        x if !x.truthy() => Ok(vec![]),
        x => bad(format!("'{}' object is not iterable", x.class())),
    }
}

/// Which titles of a job: None (all) or a list of ids
fn title_ids(body: &Body) -> Res<Option<Vec<String>>> {
    let refused = || Fail::Bad("titles must be a list of title ids".into());
    match get(body, "titles") {
        Json::Null => Ok(None),
        Json::Arr(a) => a.iter().map(|x| x.as_str().map(str::to_string).ok_or_else(refused)).collect::<Res<_>>().map(Some),
        _ => Err(refused()),
    }
}

/// Handler._project_from(body, check_files)
fn project_from(app: &App, body: &Body, check_files: bool) -> Res<Box<Project>> {
    app.build(&project_or_saved(app, body)?, check_files, false, None)
}

/// Handler._title_alone(body): the project with one title of it, for that
/// title's picture: a fault elsewhere does not take it away (§512)
fn title_alone(app: &App, body: &Body) -> Res<Box<Project>> {
    fn less(o: &Body) -> Vec<(String, Json)> {
        o.iter().filter(|(k, _)| !NOT_ITS_PICTURE.contains(&k.as_str())).cloned().collect()
    }
    let mut data = project_or_saved(app, body)?;
    let title = get(body, "title");
    let is_it = |t: &&Json| title.as_str().is_some() && t.get("id") == Some(&title);
    if let (Json::Obj(all), Some(Json::Obj(disc)), Some(Json::Arr(titles))) = (&data, data.get("disc"), data.get("titles")) {
        if let Some(Json::Obj(mine)) = titles.iter().find(is_it) {
            let mut alone = less(all);
            json::set(&mut alone, "disc", Json::Obj(less(disc)));
            json::set(&mut alone, "titles", Json::Arr(vec![Json::Obj(less(mine))]));
            data = Json::Obj(alone);
        }
    }
    app.build(&data, true, false, None)
}

/// Popen of a program that shows something, not waited for. (The window it opens is the person's: it stays when
/// oncemore ends, §498; so std's own Command, not children::spawn.)
fn show(cmd: Vec<String>) {
    use std::process::Stdio;
    std::thread::spawn(move || {
        let mut c = std::process::Command::new(&cmd[0]);
        let _ = c.args(&cmd[1..]).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).status();
    });
}

const MAC: bool = cfg!(target_os = "macos");

/// Handler._stoppable: `f` with a token kept under the page's `stop_id`
pub(super) fn stoppable<T>(app: &App, body: &Body, f: impl FnOnce() -> Res<T>) -> Res<T> {
    let stop_id = text_or(body, "stop_id");
    let token = jobs::token(false);
    if !stop_id.is_empty() {
        let mut j = lock(&app.jobs);
        j.plans.retain(|(k, _)| *k != stop_id);
        j.plans.push((stop_id.clone(), token.clone()));
        if let Some(i) = j.early_stops.iter().position(|(k, _)| *k == stop_id) {
            let (_, at) = j.early_stops.remove(i);
            if jobs::clock() - at < jobs::EARLY_STOP_KEEP {
                token.cancel();
            }
        }
    }
    let r = match token.check() {
        Ok(()) => tools::cancellable(Some(token.clone()), f),
        Err(e) => Err(e.into()),
    };
    if !stop_id.is_empty() {
        lock(&app.jobs).plans.retain(|(k, t)| !(*k == stop_id && Arc::ptr_eq(t, &token)));
    }
    r
}

/// The handlers of this file, by their name (None: not one of them)
pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "get_font_faces" => font_faces(ctx),
        "post_menu_check" => menu_check(ctx),
        "post_validate" => validate(ctx),
        "post_split_disc" => split_disc(ctx),
        "post_scenes" => scenes(ctx),
        "post_sound_levels" => sound_levels(ctx),
        "post_chapter_rename" => chapter_rename(ctx),
        "post_names_menu_remake" => names_menu_remake(ctx),
        "post_chapters_plan" => chapters_plan(ctx),
        "post_names_menu_preview" => names_menu_preview(ctx),
        "get_probe" => probe(ctx),
        "get_adjusted" => adjusted(ctx),
        "get_frame" => frame(ctx),
        "get_subtitles" => get_subtitles(ctx),
        "put_subtitles" => put_subtitles(ctx),
        "post_slideshow" => post_slideshow(ctx),
        "post_clips" => post_clips(ctx),
        "post_join" => join_files(ctx),
        "post_sim" => sim(ctx),
        "post_routing" => routing(ctx),
        "post_sim_menu" => sim_menu(ctx),
        "post_import_psd" => import_psd(ctx),
        "post_proxy" => post_proxy(ctx),
        "get_proxy" => get_proxy(ctx),
        "post_preview" => preview(ctx),
        "post_build" => build(ctx),
        "post_transcode" => transcode(ctx),
        "post_slideshows" => slideshows(ctx),
        "post_encode_status" => encode_status(ctx),
        "post_copy_check" => copy_check(ctx),
        "get_waveform" => waveform(ctx),
        "post_queue" => queue(ctx),
        "post_reveal" => reveal(ctx),
        "post_update_check" => update_check(ctx),
        "post_update_download" => update_download(ctx),
        "post_update_start_check" => update_start_check(ctx),
        "get_update_status" => {
            let state = Json::Obj(lock(&ctx.app.update).state.clone());
            ctx.json(&state);
            Ok(())
        }
        "post_update_reveal" => update_reveal(ctx),
        "post_open" => open(ctx),
        "get_drives" => drives(ctx),
        "get_disc_titles" => disc_titles(ctx),
        "post_import_disc" => import_disc(ctx),
        "get_disc_image" => disc_image(ctx),
        "post_burn_image" => burn_image(ctx),
        "post_switch" => switch(ctx),
        "post_save_as" => save_as(ctx),
        "post_export" => export(ctx),
        _ => return None,
    })
}

// -- fonts and checks ---------------------------------------------------------------------

fn font_faces(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let full = match ctx.q("path").filter(|p| !p.is_empty()) {
        Some(p) => resolve(app, Some(p))?,
        None => {
            let data = load(app)?.unwrap_or(Json::Null);
            let font = dict_get(&or(dict_get(&data, "disc")?, Json::Obj(vec![])), "font")?;
            let found = if font.truthy() { resolve_j(app, &font) } else { app.cx().find_font(None, "Ag").map_err(Fail::from) };
            match found {
                Err(Fail::Oncemore { .. }) => {
                    ctx.json(&obj(vec![("family", Json::Null), ("faces", Json::Obj(vec![]))]));
                    return Ok(());
                }
                r => r?,
            }
        }
    };
    // (its faces, and how far apart its lines are, in sizes; §511)
    let read = crate::fontfaces::faces(&full, &sys::SysFc).and_then(|f| {
        let font = crate::fontfaces::Font::open(&full)?;
        let line = font.line_height()?;
        Ok((f, font.family, line))
    });
    let (found, family, line) = match read {
        Ok(x) => x,
        Err(e) if matches!(e.kind.as_str(), "FontError" | "OSError" | "FileNotFoundError" | "PermissionError" | "IsADirectoryError") => {
            return bad(format!("cannot read the font: {}", e.message))
        }
        Err(e) => return Err(e.into()),
    };
    let inside = format!("{}/", app.dir());
    let mut faces = vec![];
    for (key, name) in
        [((false, false), "regular"), ((true, false), "bold"), ((false, true), "italic"), ((true, true), "bold_italic")]
    {
        if let Some((_, path)) = found.iter().rev().find(|(k, _)| *k == key) {
            let real = sys::realpath(path);
            let path = if real.starts_with(&inside) { Json::Str(rel(app, &real)) } else { Json::Null };
            faces.push((name, obj(vec![("path", path)])));
        }
    }
    ctx.json(&obj(vec![("family", Json::Str(family)), ("faces", obj(faces)), ("line", Json::Float(line))]));
    Ok(())
}

fn menu_check(ctx: &mut Ctx) -> Res<()> {
    let (data, rev) = load_rev(ctx.app)?;
    let mut out = ctx.app.menu_check(data.as_ref(), &rev);
    json::set(&mut out, "rev", Json::Str(rev));
    ctx.json(&Json::Obj(out));
    Ok(())
}

fn validate(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let id = text_or(&body, "stop_id");
    let mode = if crate::contract::as_1_6() { String::new() } else { text_or(&body, "check_mode") };
    if mode == "progress" {
        let event = lock(&app.jobs).check_events.iter().find(|(k, _)| k == &id).map(|(_, e)| e.clone());
        ctx.json(&obj(vec![("progress", event.unwrap_or(Json::Null))]));
        return Ok(());
    }
    let fmt = match get(&body, "format") {
        x if !x.truthy() => None,
        Json::Str(x) if x == "mp4" => Some("web".to_string()), // (made as the web version's titles are; §200)
        Json::Str(x) if ["dvd", "bluray", "web"].contains(&x.as_str()) => Some(x),
        Json::Str(x) if (x == "avchd" || x == "uhd") && !crate::contract::as_1_6() => Some(x),
        _ => return bad("format must be dvd, bluray or web"),
    };
    let summary = stoppable(app, &body, || {
        let mut data = load(app)?.unwrap_or(Json::Null);
        super::run::for_output(&mut data, get(&body, "format").as_str(), &get(&body, "choices"))?;
        let mut p = app.build(&data, true, false, fmt.as_deref())?;
        let fmt = fmt.unwrap_or_else(|| p.disc.format.to_str());
        let mut rep = Reporter::new(true, true, false);
        let watch = mode == "watch" && !id.is_empty();
        if watch {
            let (owner, key) = (Arc::clone(app), id.clone());
            rep.sink = Some(Box::new(move |event| {
                if get(&event, "step").as_str() == Some("slideshow") {
                    json::set(&mut lock(&owner.jobs).check_events, &key, Json::Obj(event));
                }
            }));
        }
        // The existing planning pass estimates duration and rate without
        // rendering any missing slideshows. Only a full check certifies it.
        let result = app.cx().inspect(&mut rep, &mut p, mode != "estimate", &fmt);
        if watch {
            lock(&app.jobs).check_events.retain(|(key, _)| *key != id);
        }
        Ok(result?.summary)
    })?;
    ctx.json(&obj(vec![("valid", Json::Bool(true)), ("summary", summary)]));
    Ok(())
}

fn split_disc(ctx: &mut Ctx) -> Res<()> {
    use crate::splitdisc;
    let body = ctx.body_json()?;
    let app = ctx.app;
    let mut texts = vec![];
    match or(get(&body, "texts"), Json::Obj(vec![])) {
        Json::Obj(o) => {
            for (k, v) in o {
                let v = or(v, s(""));
                if ["next", "prev", "back"].contains(&k.as_str()) && !crate::unicode::strip(&py_str(&v)).is_empty() {
                    texts.push((k, Json::Str(py_str(&v))));
                }
            }
        }
        x => return bad(format!("'{}' object has no attribute 'items'", x.class())),
    }
    let cx = app.cx();
    // (read for the labels' font alone; split reads it again and says what
    // is wrong with it)
    let data = load(app).ok().flatten().unwrap_or(Json::Null);
    let host = app.host(&data);
    let mut rep = Reporter::new(true, true, false);
    let res = cx.flows(&mut rep, None, |b| {
        let inspect = crate::buildflow::bd::FlowInspect { build: std::cell::RefCell::new(b) };
        let sp = splitdisc::Split { host: &host, inspect: &inspect, schema: &app.schema, compensated: !cx.py311, v313: cx.v313 };
        splitdisc::split_with_media(&sp, &app.path(), None, &Json::Obj(texts), get(&body, "force").truthy(), true)
    })?;
    ctx.json(&res);
    Ok(())
}

fn scenes(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let full = resolve_j(app, &get(&body, "path"))?;
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(py_str(&get(&body, "path"))));
    }
    let level = get_or(&body, "sensitivity", s("medium"));
    if matches!(level, Json::Arr(_) | Json::Obj(_)) {
        return bad(format!("unhashable type: '{}'", level.class()));
    }
    if !matches!(level.as_str(), Some("low" | "medium" | "high")) {
        return bad("sensitivity is low, medium or high");
    }
    let (threshold, gap) =
        crate::scenes::settings(&level, &get(&body, "threshold"), &get_or(&body, "min_gap", Json::Int(10)))?;
    let start = float(&or(get(&body, "start"), Json::Int(0)))?;
    let times = stoppable(app, &body, || {
        let end = match get(&body, "end") {
            Json::Null => None,
            e => Some(float(&e)?),
        };
        Ok(app.cx().scenes(&full, threshold, gap, start, end)?)
    })?;
    ctx.json(&obj(vec![("times", Json::Arr(times.into_iter().map(Json::Float).collect()))]));
    Ok(())
}

/// Handler.api_post_sound_levels (§480)
fn sound_levels(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let full = resolve_j(app, &get(&body, "path"))?;
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(py_str(&get(&body, "path"))));
    }
    let stream = match get_or(&body, "stream", Json::Int(0)) {
        Json::Int(n) if (0..100).contains(&n) => n,
        _ => return bad("stream is a number from 0"),
    };
    let key = (full.clone(), pyos::getsize(&full).unwrap_or(0), crate::encode::mtime_ns(&full), stream);
    let kept = lock(&app.jobs).levels.iter().find(|(k, _)| *k == key).map(|(_, v)| v.clone());
    let got = match kept {
        Some(v) => v,
        None => {
            let v = stoppable(app, &body, || Ok(app.cx().sound_levels(&full, stream)?))?;
            let levels = &mut lock(&app.jobs).levels;
            // (the last 200 files' are kept: §505)
            if levels.len() >= 200 {
                levels.remove(0);
            }
            levels.push((key, v.clone()));
            v
        }
    };
    ctx.json(&got);
    Ok(())
}

// -- the names dialog -----------------------------------------------------------------------

fn chapter_rename(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let mut data = project_or_empty(app, &body)?;
    let title = Json::Str(py_str(&get_or(&body, "title", s(""))));
    let k = py_int(&get_or(&body, "chapter", Json::Int(0)))?;
    let (old, new) = (Json::Str(text_or(&body, "old")), Json::Str(text_or(&body, "name")));
    let cx = app.cx();
    let mut fonts = crate::clirun::NameFonts::new(&cx, &data, std::slice::from_ref(&new), &Json::Null);
    let mut changed = sc::relabel(&mut fonts, &mut data, &title, &Json::Int(k), &old, &new, !cx.py311)?;
    let broken = text_or(&body, "broken");
    let shown = if broken.is_empty() { new.to_str() } else { broken };
    changed.extend(sc::relabel_pictures(&mut fonts, &mut data, &title, &Json::Int(k), &old.to_str(), &shown, !cx.py311)?);
    let labels = changed.iter().map(|x| {
        let at = |i: usize| x.as_arr().and_then(|a| a.get(i)).cloned().unwrap_or(Json::Null);
        obj(vec![("menu", at(0)), ("button", at(1)), ("label", at(2))])
    });
    ctx.json(&obj(vec![("labels", Json::Arr(labels.collect()))]));
    Ok(())
}

fn names_menu_remake(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let mut data = project_or_empty(app, &body)?;
    let title = Json::Str(py_str(&get_or(&body, "title", s(""))));
    let options = get(&body, "menu_options");
    let names = data
        .get("titles")
        .and_then(Json::as_arr)
        .and_then(|a| a.iter().find(|t| t.get("id") == Some(&title)))
        .map_or(vec![], |t| sc::chapter_names(t).0);
    let cx = app.cx();
    let mut fonts = crate::clirun::NameFonts::new(&cx, &data, &names, &options);
    let menu_id = sc::remake(&mut fonts, &mut data, &title, &options, !cx.py311)?;
    ctx.json(&obj(vec![("project", data), ("menu_id", menu_id)]));
    Ok(())
}

/// The title `title` of the project a names dialog is on: its place
fn dialog_title(data: &Json, body: &Body) -> Res<usize> {
    let wanted = get(body, "title");
    for (i, t) in iterate(&or(dict_get(data, "titles")?, Json::Arr(vec![])))?.iter().enumerate() {
        if json::py_eq(&dict_get(t, "id")?, &wanted) {
            return Ok(i);
        }
    }
    bad(format!("no title {}", wanted.repr()))
}

fn dialog_names(body: &Body) -> Res<Vec<Json>> {
    let mut names = vec![];
    for n in iterate(&get(body, "names"))? {
        let n = py_str(&n);
        let n = crate::unicode::strip(&n);
        if !n.is_empty() {
            names.push(s(n));
        }
    }
    if names.is_empty() {
        return bad("no names");
    }
    Ok(names)
}

fn title_at(data: &Json, i: usize) -> Json {
    data.get("titles").and_then(Json::as_arr).and_then(|a| a.get(i)).cloned().unwrap_or(Json::Null)
}

fn told(message: &str, hint: &str) -> Fail {
    Fail::Oncemore { message: message.into(), hint: s(hint), details: vec![], code: Json::Null, params: Json::Null }
}

fn chapters_plan(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let mut data = project_or_empty(app, &body)?;
    let ti = dialog_title(&data, &body)?;
    let title = title_at(&data, ti);
    let at = |v: &Json, k: &str| v.get(k).cloned().unwrap_or(Json::Null);
    if !at(&title, "source").truthy() || at(&title, "clips").truthy() || at(&title, "slideshow").truthy() {
        return Err(told("this title is not one video file", "Chapters from pauses need a title made of one recording."));
    }
    let names = dialog_names(&body)?;
    let options = Json::Obj(sc::menu_options(&get(&body, "menu_options"))?);
    let cx = app.cx();
    let mut fonts = crate::clirun::NameFonts::new(&cx, &data, &names, &options);
    sc::check_names(&mut fonts, &data, &names, options.get("heading").and_then(Json::as_str))?;
    let (edge_start, edge_end) = sc::edges(
        &get_or(&body, "edge", Json::Float(sc::EDGE)),
        &get(&body, "edge_start"),
        &get(&body, "edge_end"),
    )?;
    let preroll = get_or(&body, "preroll", Json::Int(1));
    let seconds = match &preroll {
        Json::Int(_) | Json::Float(_) | Json::Big(_) => preroll.f(),
        _ => f64::NAN,
    };
    if !(0.0..f64::INFINITY).contains(&seconds) {
        return Err(told(
            "the preroll is a number of seconds from 0",
            "How long before the act's sound its chapter starts (default 1).",
        ));
    }
    let sound = sc::sound_of(&title)?;
    let video = resolve_j(app, &sound)?;
    if !sys::isfile(&video) {
        return Err(Fail::NotFound(py_str(&sound)));
    }
    let given = get(&body, "marker");
    let mut marker = None;
    if given.truthy() {
        let m = resolve_j(app, &given)?;
        if !sys::isfile(&m) {
            return Err(Fail::NotFound(py_str(&given)));
        }
        marker = Some(m);
    }
    let marker_at = match get_or(&body, "marker_at", s("start")) {
        Json::Str(x) if x == "start" || x == "end" => x,
        _ => return bad("marker_at is start or end"),
    };
    let from = get(&body, "marker_from");
    if from != Json::Null && crate::unicode::strip(&py_str(&from)).is_empty() {
        return Err(told(
            "give the time the jingle starts in the recording",
            "Play the recording to the jingle, then press Playhead.",
        ));
    }
    let no_attack = or(get(&body, "no_attack"), Json::Arr(vec![]));
    if !no_attack.as_arr().is_some_and(|a| a.iter().all(|x| matches!(x, Json::Int(_) | Json::Big(_)))) {
        return bad("no_attack is a list of name indexes");
    }
    let Json::Bool(first_at_play) = get_or(&body, "first_at_play", Json::Bool(false)) else {
        return bad("first_at_play is true or false");
    };
    // (stopped by /api/chapters_plan_cancel with the same `plan` id; §204)
    let plan_id = text_or(&body, "plan");
    let token = jobs::token(false);
    if !plan_id.is_empty() {
        let mut j = lock(&app.jobs);
        j.plans.retain(|(k, _)| *k != plan_id);
        j.plans.push((plan_id.clone(), token.clone()));
    }
    let result = tools::cancellable(Some(token), || -> Res<Json> {
        let f = |k: &str, d: f64| float(&get_or(&body, k, Json::Float(d)));
        let args = sc::PlanArgs {
            seconds: f("silence", 5.0)?,
            noise: f("noise", -40.0)?,
            preroll: seconds,
            marker,
            match_: f("match", 0.6)?,
            marker_at,
            marker_from: match &from {
                Json::Null => None,
                t => Some(Json::Float(crate::project::parse_time(t)?)),
            },
            marker_length: Json::Float(f("marker_length", 8.0)?),
            stream: sc::stream_of(&title)?,
            edge_start: Json::Float(edge_start),
            edge_end: Json::Float(edge_end),
            no_attack,
            first_at_play,
            ..Default::default()
        };
        Ok(cx.tools(|t| sc::plan(t, &video, &names, &args))?)
    });
    if !plan_id.is_empty() {
        lock(&app.jobs).plans.retain(|(k, _)| *k != plan_id);
    }
    let mut result = result?;
    let before = data.clone();
    let id = dict_item(&title, "id")?;
    let (menu_id, names_menu) = (get(&body, "menu_id"), !get(&body, "no_menu").truthy());
    sc::apply(&mut fonts, &mut data, &id, &mut result, &menu_id, &Json::Null, &options, names_menu, !cx.py311)?;
    let menu_id = at(&result, "menu_id");
    let effects = sc::effects(&before, &data, &id, &menu_id)?;
    let title = title_at(&data, ti);
    let menus = data.get("menus").and_then(Json::as_arr).cloned().unwrap_or_default();
    let mut pages = vec![];
    if let Some(mid) = menu_id.as_str().filter(|m| !m.is_empty()) {
        for m in &menus {
            if sc::is_page(&py_str(&or(at(m, "id"), s(""))), mid, sc::MAX_PAGES) && sc::names_of(m, &id)? {
                pages.push(m.clone());
            }
        }
    }
    let r = |k: &str| at(&result, k);
    let disc = or(at(&data, "disc"), Json::Obj(vec![]));
    let menu = menus.iter().find(|m| at(m, "id") == menu_id).cloned().unwrap_or(Json::Null);
    let none = || Json::Arr(vec![]);
    let out = obj(vec![
        ("menu_id", menu_id.clone()),
        ("chapters", at(&title, "chapters")),
        ("end_action", at(&title, "end_action")),
        ("menu", menu),
        ("menus", Json::Arr(pages)),
        ("first_play", at(&disc, "first_play")),
        ("found", or(or(r("silences"), r("markers")), none())),
        ("unplaced", or(r("unplaced"), none())),
        ("head", Json::Bool(r("head").truthy())),
        ("edge", r("edge")),
        ("edge_start", r("edge_start")),
        ("edge_end", r("edge_end")),
        ("effects", Json::Arr(effects)),
    ]);
    let mut all = vec![("project".to_string(), data)];
    if let Json::Obj(o) = out {
        all.extend(o);
    }
    ctx.json(&Json::Obj(all));
    Ok(())
}

fn dict_item(v: &Json, key: &str) -> Res<Json> {
    v.get(key).cloned().ok_or_else(|| Fail::Bad(repr_str(key)))
}

fn names_menu_preview(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let mut data = project_or_empty(app, &body)?;
    let title = title_at(&data, dialog_title(&data, &body)?);
    let names = dialog_names(&body)?;
    let options = Json::Obj(sc::menu_options(&get(&body, "menu_options"))?);
    let cx = app.cx();
    let mut fonts = crate::clirun::NameFonts::new(&cx, &data, &names, &options);
    sc::check_names(&mut fonts, &data, &names, options.get("heading").and_then(Json::as_str))?;
    // (a chapter a name, a second apart: the pages' buttons need them)
    let times = (0..names.len()).map(|i| Json::Float(i as f64)).collect();
    let mut result = obj(vec![("chapters", Json::Arr(times)), ("names", Json::Arr(names))]);
    let id = dict_item(&title, "id")?;
    sc::apply(&mut fonts, &mut data, &id, &mut result, &Json::Null, &Json::Null, &options, true, !cx.py311)?;
    let menu_id = result.get("menu_id").cloned().unwrap_or(Json::Null);
    let res = app.render_preview(&data, &menu_id, &asked(&body))?;
    ctx.json(&res);
    Ok(())
}

// -- pictures and sound --------------------------------------------------------------------

fn probe(ctx: &mut Ctx) -> Res<()> {
    let full = resolve(ctx.app, ctx.q("path"))?;
    let info = ctx.app.probe(&full)?;
    ctx.json(&info);
    Ok(())
}

pub(super) fn picture(ctx: &mut Ctx, data: &[u8], ctype: &str) -> Res<()> {
    ctx.send(200, data, ctype, &[("Cache-Control", "private, max-age=600".into())]);
    Ok(())
}

fn adjusted(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let full = resolve(app, ctx.q("path"))?;
    let width = qi(ctx, "w", 480)?.min(1920).max(16);
    let mut crop = None;
    if let Some(given) = ctx.q("crop").filter(|c| !c.is_empty()) {
        let mut v = vec![];
        for x in given.split(',').take(5) {
            v.push(py::min2(1.0, py::max2(0.0, float(&s(x))?)));
        }
        match v.len() {
            4 => {}
            5 => return bad("too many values to unpack (expected 4)"),
            n => return bad(format!("not enough values to unpack (expected 4, got {n})")),
        }
        let (x, y) = (v[0], v[1]);
        let (w, h) = (py::max2(0.01, py::min2(v[2], 1.0 - x)), py::max2(0.01, py::min2(v[3], 1.0 - y)));
        crop = Some([x, y, w, h].into_iter().map(Json::Float).collect());
    }
    let within = |v: f64, lo: f64, hi: f64| Json::Float(py::min2(hi, py::max2(lo, v)));
    let a = crate::model::Adjust {
        crop,
        brightness: within(qf(ctx, "b", 0.0)?, -1.0, 1.0),
        contrast: within(qf(ctx, "c", 1.0)?, -1000.0, 1000.0),
        saturation: within(qf(ctx, "s", 1.0)?, 0.0, 3.0),
        // (2.0, §492)
        warmth: within(qf(ctx, "wm", 0.0)?, -5.0, 5.0).f(),
        tint: within(qf(ctx, "tn", 0.0)?, -5.0, 5.0).f(),
        // (in pixels of the picture answered; its edges are the page's to draw)
        blur: qf(ctx, "bl", 0.0)?.clamp(0.0, 1024.0),
        fade: [0.0; 4],
    };
    let data = app.adjusted(&full, qf(ctx, "t", 0.0)?, &a, width)?;
    picture(ctx, &data, "image/png")
}

fn frame(ctx: &mut Ctx) -> Res<()> {
    let full = resolve(ctx.app, ctx.q("path"))?;
    let width = qi(ctx, "w", 480)?.min(1920).max(64);
    let data = ctx.app.frame(&full, qf(ctx, "t", 0.0)?, width)?;
    picture(ctx, &data, "image/jpeg")
}

fn waveform(ctx: &mut Ctx) -> Res<()> {
    let full = resolve(ctx.app, ctx.q("path"))?;
    if !matches!(media_kind(&full), Some("video" | "audio")) {
        return Err(Fail::Permission("only videos and sound files have a waveform".into()));
    }
    let w = qi(ctx, "w", 800)?.min(4000).max(64);
    let h = qi(ctx, "h", 40)?.min(200).max(16);
    let stream = qi(ctx, "s", 0)?.min(31).max(0);
    let data = ctx.app.waveform(&full, w, h, stream)?;
    picture(ctx, &data, "image/png")
}

fn post_proxy(ctx: &mut Ctx) -> Res<()> {
    let full = resolve(ctx.app, ctx.q("path"))?;
    if media_kind(&full) != Some("video") {
        return Err(Fail::Permission("only videos have previews".into()));
    }
    let fmt = ctx.q("format").unwrap_or("mp4").to_string();
    let (st, _) = match part_of(ctx)? {
        Some(part) => ctx.app.part_status(&full, &fmt, part, true)?,
        None => ctx.app.proxy_status(&full, &fmt, true)?,
    };
    ctx.json(&st);
    Ok(())
}

/// The part of a recording asked for (`from`, `to`), None for all of it (§549)
fn part_of(ctx: &Ctx) -> Res<Option<(f64, f64)>> {
    if ctx.q("from").is_none() && ctx.q("to").is_none() {
        return Ok(None);
    }
    let (a, b) = (qf(ctx, "from", 0.0)?, qf(ctx, "to", 0.0)?);
    if !(a >= 0.0 && b > a && b - a <= 120.0) {
        return bad("a part is from a time to a later one, at most 120 seconds");
    }
    Ok(Some((a, b)))
}

/// The bytes a Range header asks of a file: (its first, its last), None for
/// all of it (re.fullmatch(r"bytes=(\d*)-(\d*)"))
pub(super) fn range_of(header: &str, size: i64) -> Option<(i64, i64)> {
    let (a, b) = crate::unicode::strip(header).strip_prefix("bytes=")?.split_once('-')?;
    let digits = |x: &str| x.bytes().all(|c| c.is_ascii_digit());
    if !digits(a) || !digits(b) || (a.is_empty() && b.is_empty()) {
        return None;
    }
    let n = |x: &str| x.parse::<i64>().unwrap_or(i64::MAX);
    Some(if a.is_empty() {
        ((size - n(b)).max(0), size - 1) // bytes=-N: the last N bytes
    } else {
        (n(a), if b.is_empty() { size - 1 } else { n(b).min(size - 1) })
    })
}

fn get_proxy(ctx: &mut Ctx) -> Res<()> {
    use std::io::{Seek, SeekFrom};
    let full = resolve(ctx.app, ctx.q("path"))?;
    let fmt = ctx.q("format").unwrap_or("mp4").to_string();
    let (st, out) = match part_of(ctx)? {
        Some(part) => ctx.app.part_status(&full, &fmt, part, false)?,
        None => ctx.app.proxy_status(&full, &fmt, false)?,
    };
    let ctype = if fmt == "mp4" { "video/mp4" } else { "video/webm" };
    if st.get("state").and_then(Json::as_str) != Some("ready") {
        return Err(Fail::NotFound(out));
    }
    let size = pyos::getsize(&out)?;
    let asked = range_of(ctx.req.header("Range").unwrap_or(""), size);
    let (start, end) = asked.unwrap_or((0, size - 1));
    if asked.is_some() && (start > end || start >= size) {
        ctx.send(416, b"", ctype, &[("Content-Range", format!("bytes */{size}"))]);
        return Ok(());
    }
    let left = end - start + 1;
    let mut h = vec![
        ("Content-Type", ctype.to_string()),
        ("Content-Length", left.to_string()),
        ("Accept-Ranges", "bytes".into()),
        ("Cache-Control", "no-store".into()),
        ("X-Content-Type-Options", "nosniff".into()),
    ];
    if asked.is_some() {
        h.push(("Content-Range", format!("bytes {start}-{end}/{size}")));
    }
    let head = ctx.conn.respond_head(if asked.is_some() { 206 } else { 200 }, &h);
    if head.is_err() || ctx.method == "HEAD" {
        return Ok(());
    }
    let Ok(mut f) = std::fs::File::open(&out) else { return Ok(()) };
    let _ = f.seek(SeekFrom::Start(start as u64));
    ctx.pieces(&mut f, left.max(0) as u64); // (or the player dropped this range)
    Ok(())
}

// -- the subtitle editor --------------------------------------------------------------------

fn subtitle_path(app: &App, path: &Json, must_exist: bool) -> Res<String> {
    let full = resolve_j(app, path)?;
    if media_kind(&full) != Some("subtitle") {
        return Err(Fail::Permission("not a subtitle file".into()));
    }
    if must_exist && !sys::isfile(&full) {
        return Err(Fail::NotFound(full));
    }
    Ok(full)
}

fn standard(app: &App) -> Res<String> {
    let data = or(load(app)?.unwrap_or(Json::Null), Json::Obj(vec![]));
    let disc = or(dict_get(&data, "disc")?, Json::Obj(vec![]));
    Ok(match dict_get(&disc, "standard")? {
        Json::Null if disc.get("standard").is_none() => "NTSC".into(),
        x => py_str(&x),
    })
}

/// Handler._subtitle_cues(full, offset): the cues, and whether the track's
/// offset is taken off
fn subtitle_cues(app: &App, full: &str, offset: &Json) -> Res<(Vec<subtitles::Cue>, bool)> {
    let standard = standard(app)?;
    let cues = subtitles::load_subtitles(full, &standard)?;
    let off = py_str(&or(offset.clone(), s("")));
    let off = crate::unicode::strip(&off);
    let off = if off.is_empty() {
        0.0
    } else {
        subtitles::offset_seconds(&s(off), &standard)?
    };
    Ok((subtitles::shifted(cues, off), off != 0.0))
}

fn get_subtitles(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let q = |k: &str| ctx.q(k).map_or(Json::Null, s);
    let full = subtitle_path(app, &q("path"), true)?;
    let (cues, shifted) = subtitle_cues(app, &full, &q("offset"))?;
    let o = |x: &Option<String>| x.as_deref().map_or(Json::Null, s);
    let cues = cues.iter().map(|c| {
        let mut v = vec![
            ("start", Json::Float(c.start)),
            ("end", Json::Float(c.end)),
            ("text", Json::Str(c.lines.join("\n"))),
            ("position", o(&c.position)),
            ("color", o(&c.color)),
        ];
        // (an image script's picture: shown by its file name)
        if let Some(i) = c.image.as_deref().filter(|i| !i.is_empty()) {
            v.push(("image", Json::Str(rel(app, i))));
        }
        obj(v)
    });
    let editable = full.to_lowercase().ends_with(".srt") && !shifted;
    let out = obj(vec![("editable", Json::Bool(editable)), ("cues", Json::Arr(cues.collect()))]);
    ctx.json(&out);
    Ok(())
}

/// shutil.copy2: the bytes, the permissions and the times
fn copy2(from: &str, to: &str) -> std::io::Result<()> {
    std::fs::copy(from, to)?;
    let m = std::fs::metadata(from)?;
    let t = std::fs::FileTimes::new().set_modified(m.modified()?).set_accessed(m.accessed()?);
    // (a copy that is read-only, or a disk that keeps no times: as it is)
    if let Ok(f) = std::fs::File::open(to) {
        let _ = f.set_times(t);
    }
    Ok(())
}

fn put_subtitles(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let full = subtitle_path(app, &ctx.q("path").map_or(Json::Null, s), false)?;
    if !full.to_lowercase().ends_with(".srt") {
        return bad("only .srt files are written; save as a new .srt");
    }
    let body = ctx.body_json()?;
    let given = match get_or(&body, "cues", Json::Arr(vec![])) {
        Json::Null => return bad("'NoneType' object is not iterable"),
        x @ (Json::Bool(_) | Json::Int(_) | Json::Float(_) | Json::Big(_)) => {
            return bad(format!("'{}' object is not iterable", x.class()))
        }
        x => iterate(&x)?,
    };
    let mut cues = vec![];
    for (i, c) in given.iter().enumerate() {
        let i = i + 1;
        let Json::Obj(o) = c else { return bad(format!("cue {i}: not a cue")) };
        let text = py_str(&get_or(o, "text", s("")));
        let lines: Vec<String> =
            text.split('\n').filter(|l| !crate::unicode::strip(l).is_empty()).map(str::to_string).collect();
        let time = |k: &str| c.get(k).and_then(|v| py::float_call(v).ok());
        let (Some(start), Some(end)) = (time("start"), time("end")) else {
            return bad(format!("cue {i}: its start and end must be times"));
        };
        // (an empty or zero-length cue is dropped)
        if !lines.is_empty() && end > start && start >= 0.0 {
            let mut cue = subtitles::Cue::new(start, end, lines);
            let own = |k: &str| Some(get(o, k)).filter(Json::truthy).map(|v| py_str(&v));
            cue.position = own("position");
            cue.color = own("color");
            cues.push(cue);
        }
    }
    cues.sort_by(|a, b| a.start.total_cmp(&b.start));
    let folder = sys::dirname(&full);
    std::fs::create_dir_all(&folder).map_err(|e| os_fail(&e, &folder))?;
    // the first time the editor rewrites a file in a session, the file as it
    // was is kept beside it; a .bak already there is never replaced (§192)
    let mut kept = None;
    if !lock(&app.subtitles_kept).contains(&full) {
        let bak = beside(&full, ".bak");
        if sys::isfile(&full) && !sys::lexists(&bak) {
            copy2(&full, &bak).map_err(|e| os_fail(&e, &full))?;
            kept = Some(rel(app, &bak));
        }
        lock(&app.subtitles_kept).push(full.clone());
    }
    let tmp = beside(&full, &format!(".{}-{}.tmp", std::process::id(), sys::token_hex(6)));
    let written = (|| {
        use std::io::Write;
        std::fs::File::options().write(true).create_new(true).open(&tmp)?.write_all(subtitles::to_srt(&cues).as_bytes())?;
        std::fs::rename(&tmp, &full)
    })();
    if let Err(e) = written {
        let _ = std::fs::remove_file(&tmp);
        return Err(os_fail(&e, &tmp));
    }
    let mut out = vec![("saved", Json::Bool(true)), ("cues", Json::Int(cues.len() as i64)), ("media", media(app)?)];
    if let Some(k) = kept {
        out.push(("backup", Json::Str(k)));
    }
    ctx.json(&obj(out));
    Ok(())
}

// -- slideshows and clips ------------------------------------------------------------------

/// project.title(body["title"]) with what `want` asks of it: its place
fn title_of(p: &Project, body: &Body, want: impl Fn(&crate::model::Title) -> bool, message: &str) -> Res<usize> {
    let id = item(body, "title")?;
    match p.titles.iter().position(|t| Some(t.id.as_str()) == id.as_str()) {
        Some(i) if want(&p.titles[i]) => Ok(i),
        _ => bad(message),
    }
}

fn post_slideshow(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let mut p = title_alone(app, &body)?;
    let ti = title_of(&p, &body, |t| t.slideshow.is_some(), "not a slideshow title")?;
    let cx = app.cx();
    cx.fit_slideshow(&mut p, ti)?; // (fitted to its music)
    cx.ensure_slideshow(&p, ti, None)?;
    let t = &p.titles[ti];
    let show = crate::slideshow::Show::from_model(t.slideshow.as_ref().unwrap());
    ctx.json(&obj(vec![
        ("path", Json::Str(rel(app, t.source.as_deref().unwrap_or("")))),
        ("duration", show.duration(!cx.py311)?),
        ("starts", Json::Arr(show.starts()?.into_iter().map(Json::Float).collect())),
        ("durations", Json::Arr(show.slides.iter().map(|x| x.duration.clone()).collect())),
    ]));
    Ok(())
}

fn post_clips(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let mut p = title_alone(ctx.app, &body)?;
    let ti = title_of(&p, &body, |t| !t.clips.is_empty(), "not a title made of clips")?;
    let out = ctx.app.clips_of(&mut p, ti)?;
    ctx.json(&out);
    Ok(())
}

fn join_files(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let paths = get(&body, "paths");
    let given: Option<Vec<&str>> = paths.as_arr().and_then(|a| a.iter().map(Json::as_str).collect());
    let Some(given) = given else { return bad("paths must be a list of project paths") };
    let mut full: Vec<(String, String)> = vec![];
    for p in given {
        if !full.iter().any(|(k, _)| k == p) {
            full.push((p.to_string(), resolve(app, Some(p))?));
        }
    }
    if let Some((p, _)) = full.iter().find(|(_, f)| !sys::isfile(f)) {
        return Err(Fail::NotFound(p.clone()));
    }
    let res = clips::join_check(&paths, &mut |p| {
        let f = full.iter().find(|(k, _)| Some(k.as_str()) == p.as_str()).map_or("", |(_, f)| f);
        app.probe(f).map_err(py_of)
    })?;
    ctx.json(&res);
    Ok(())
}

// -- the disc simulator ---------------------------------------------------------------------

/// a + b of two numbers
fn plus(a: &Json, b: &Json) -> Json {
    match (a, b) {
        (Json::Int(a), Json::Int(b)) => Json::Int(a + b),
        _ => Json::Float(a.f() + b.f()),
    }
}

fn sim(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let mut p = project_from(app, &body, false)?;
    let cx = app.cx();
    let mut layouts = vec![];
    for m in &p.menus {
        layouts.push((m.id.clone(), app.sim_menu(&p, m, false)?.geoms.clone()));
    }
    cx.apply_clips(&mut p)?;
    for ti in 0..p.titles.len() {
        // (one fitted to its music: its chapters and its render; music that is gone: said when that title plays; §513)
        if p.titles[ti].slideshow.is_none() {
            continue;
        }
        if let Err(e) = cx.fit_slideshow(&mut p, ti) {
            match Fail::from(e) {
                Fail::Oncemore { .. } | Fail::Project { .. } => {}
                f => return Err(f),
            }
        }
    }
    let mut sim = simulate::Simulator::new(&p, app.env().seed, cx.py311);
    sim.layouts = layouts;
    let given = get(&body, "state");
    let mut state: simulate::S;
    if given.truthy() {
        let g = |k: &str| given.get(k).cloned().unwrap_or(Json::Null);
        let there = |k: &str| match k {
            "title" => g(k).as_str().is_some_and(|x| p.title(x).is_some()),
            _ => g(k).as_str().is_some_and(|x| p.menu(x).is_some()),
        };
        let domain = g("domain");
        let gone = ["title", "menu"].iter().any(|d| domain.as_str() == Some(d) && !there(d));
        match given {
            Json::Obj(ref o) if !gone => state = o.clone(),
            _ => {
                return Err(Fail::refusal(
                    "The title or menu shown is no longer in the project. Start the preview again.",
                    "player_gone",
                    Json::Null,
                ))
            }
        }
        let key = get(&body, "key");
        if key.truthy() {
            sim.press(&mut state, &py_str(&key))?;
        }
    } else {
        state = sim.start()?;
        let from = get(&body, "from_menu");
        if from.truthy() {
            // preview from the menu being edited
            json::set(&mut state, "log", Json::Arr(vec![]));
            sim.enter_menu(&mut state, &from, &Json::Null)?;
        }
    }
    let view = sim.view(&state)?;
    let mut out = vec![("state".to_string(), Json::Obj(state.clone())), ("view".to_string(), view)];
    if item(&state, "domain")?.as_str() == Some("title") {
        let t = item(&state, "title")?.as_str().and_then(|x| p.title(x));
        let Some(t) = t else { return bad("'NoneType' object has no attribute 'chapters'") };
        json::set(&mut out, "title", sim_title(app, &p, &sim, &state, t)?);
    }
    ctx.json(&Json::Obj(out));
    Ok(())
}

fn sim_title(app: &App, p: &Project, sim: &simulate::Simulator, state: &simulate::S, t: &crate::model::Title) -> Res<Json> {
    // a picture from the chapter: the file playing then, and where in it
    let chapter = item(state, "chapter")?;
    let k = py_int(&chapter)?;
    let start = if 0 < k && k <= t.chapters.len() as i64 { t.chapters[k as usize - 1] } else { 0.0 };
    // (where seek: put it; else half a second into the chapter)
    let now = get_or(state, "time", Json::Float(start));
    let near = (now.f() - start).abs() < 1e-6;
    let when = if near { now.f() + 0.5 } else { now.f() };
    let slide = crate::menu::slide_at(t, when);
    let (mut path, at) = slide.map_or_else(|| crate::menu::source_at(t, when), |x| (x.image.clone(), 0.0));
    let at = match &now {
        _ if slide.is_some() => Json::Float(at),
        Json::Int(i) if !near && t.clips.is_empty() => Json::Int(*i),
        _ => Json::Float(py::round_to(at, 3)),
    };
    // (the angle playing: its own video, at the same time; §403)
    let angle = simulate::angle_of(state, t);
    if angle > 1 {
        path = t.angles[angle as usize - 2].clone();
    }
    let r = |x: &Option<String>| Json::Str(rel(app, x.as_deref().unwrap_or("")));
    let floats = |v: &[f64]| Json::Arr(v.iter().map(|x| Json::Float(*x)).collect());
    let mut out = vec![
        ("id", s(&t.id)),
        ("name", t.name.clone()),
        ("source", r(&t.source)),
        ("chapters", floats(&t.chapters)),
        ("chapter", chapter),
        ("names", Json::Arr(t.chapter_names.clone())),
        ("frame", obj(vec![("path", r(&path)), ("t", at)])),
        ("time", now.clone()),
        ("angle", Json::Int(angle)),
        ("angles", Json::Int(1 + t.angles.len() as i64)),
    ];
    if !t.buttons.is_empty() {
        // the buttons over the title shown then, on the disc's pixels
        let mut duration = Json::Null;
        if let Some(src) = t.source.as_deref().filter(|x| t.clips.is_empty() && sys::isfile(x)) {
            duration = app.probe(src)?.get("duration").cloned().unwrap_or(Json::Null);
        }
        let shown = |b: &&crate::model::TitleButton| b.start <= now.f() && b.end.is_none_or(|e| now.f() < e);
        let buttons = sim.title_buttons(t, now.f()).into_iter().map(|g| {
            // (rects is a dict by id: a repeated id has the last button's)
            let b = t.buttons.iter().filter(shown).rfind(|b| json::py_eq(&b.id, &g.id)).unwrap();
            let rect = vec![b.x.clone(), b.y.clone(), plus(&b.x, &b.width), plus(&b.y, &b.height)];
            obj(vec![("id", g.id), ("rect", Json::Arr(rect)), ("nav", g.nav), ("action", Json::Str(g.action))])
        });
        let mut times = vec![0.0];
        times.extend(t.buttons.iter().map(|b| b.start));
        times.extend(t.buttons.iter().filter_map(|b| b.end));
        times.sort_by(f64::total_cmp);
        times.dedup();
        out.extend([
            ("buttons", Json::Arr(buttons.collect())),
            ("duration", duration),
            ("size", Json::Arr(vec![Json::Int(p.disc.width()), Json::Int(p.disc.height())])),
            ("colors", Json::Arr(vec![t.button_highlight.clone(), t.button_select.clone()])),
            ("times", floats(&times)),
        ]);
    }
    Ok(obj(out))
}

fn menu_of<'p>(p: &'p Project, id: &Json) -> Res<&'p crate::model::Menu> {
    match id.as_str().and_then(|x| p.menu(x)) {
        Some(m) => Ok(m),
        None => bad(format!("no menu {}", id.repr())),
    }
}

fn routing(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let p = project_from(ctx.app, &body, false)?;
    let m = menu_of(&p, &get(&body, "menu"))?;
    let lay = Json::Obj(ctx.app.sim_menu(&p, m, false)?.json.clone());
    let mut manual = vec![];
    for b in &m.buttons {
        let mut keys: Vec<String> = b.nav.iter().map(|(k, _)| k.clone()).collect();
        keys.sort();
        json::set(&mut manual, &b.id, strs(&keys));
    }
    let g = |k: &str| lay.get(k).cloned().unwrap_or(Json::Null);
    ctx.json(&obj(vec![("buttons", g("buttons")), ("storage", g("storage")), ("manual", Json::Obj(manual))]));
    Ok(())
}

fn sim_menu(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let p = project_from(ctx.app, &body, false)?;
    let m = menu_of(&p, &get(&body, "menu"))?;
    let out = ctx.app.sim_menu(&p, m, true)?;
    ctx.json(&Json::Obj(out.json.clone()));
    Ok(())
}

fn import_psd(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let full = resolve_j(app, &get(&body, "path"))?;
    if media_kind(&full) != Some("design") {
        return Err(Fail::Permission("not a Photoshop file".into()));
    }
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(full));
    }
    let mid = match or(get(&body, "menu"), s("")) {
        Json::Str(m) => m,
        x => return bad(format!("expected string or bytes-like object, got '{}'", x.class())),
    };
    if !(1..=100).contains(&mid.len()) || !mid.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'_' || c == b'-') {
        return bad("bad menu id");
    }
    let data = project_or_saved(app, &body)?;
    let (menu, notes) = app.cx().import_psd(&full, &data, &mid, &join(&app.dir(), "media/psd"), &app.dir())?;
    let m = media(app)?;
    ctx.json(&obj(vec![("menu", menu), ("notes", Json::Arr(notes)), ("media", m)]));
    Ok(())
}

/// How the page asks for a menu's preview
pub(super) fn asked(body: &Body) -> Preview {
    Preview {
        button: Some(get(body, "button")).filter(Json::truthy).map(|b| py_str(&b)),
        state: py_str(&get_or(body, "state", s("highlight"))),
        outline: get(body, "outline").truthy(),
        every: get(body, "every").truthy(),
    }
}

fn preview(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let res = stoppable(app, &body, || {
        Ok(app.render_preview(&project_or_saved(app, &body)?, &get(&body, "menu"), &asked(&body))?)
    })?;
    ctx.json(&res);
    Ok(())
}

// -- builds ----------------------------------------------------------------------------------

/// body.get("at") or None: a time, HH:MM
fn at_of(body: &Body) -> Res<Json> {
    Ok(opt(body, "at", "at must be a time, HH:MM")?.map_or(Json::Null, Json::Str))
}

/// false said of what is on otherwise
fn off(body: &Body, key: &str) -> bool {
    get(body, key) == Json::Bool(false)
}

fn job_answer(ctx: &mut Ctx, id: &str) -> Res<()> {
    ctx.json(&obj(vec![("job", s(id))]));
    Ok(())
}

fn build(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let mut kind = match get_or(&body, "kind", s("iso")) {
        Json::Str(k) if ["iso", "folder", "disc"].contains(&k.as_str()) => k,
        _ => return bad("kind must be iso, folder or disc"),
    };
    let fmt = match get(&body, "format") {
        Json::Null => None, // (the project's disc.format)
        Json::Str(f) if crate::buildqueue::formats().contains(&f.as_str()) => Some(f),
        _ => return bad(super::run::format_words()),
    };
    if matches!(fmt.as_deref(), Some("web" | "mp4")) {
        kind = "folder".into();
    }
    let device = opt(&body, "device", "device must be a string")?.map_or(Json::Null, Json::Str);
    let at = at_of(&body)?;
    let on = |k: &str| get(&body, k).truthy();
    let job = ctx.app.start_build(&kind, on("fast"), !on("no_cache"), device, fmt, on("joined"), get(&body, "choices"), &at, !off(&body, "try"))?;
    job_answer(ctx, &job.id)
}

fn transcode(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let job = ctx.app.start_transcode(title_ids(&body)?, get(&body, "fast").truthy())?;
    job_answer(ctx, &job.id)
}

fn slideshows(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let job = ctx.app.start_slideshows(title_ids(&body)?)?;
    job_answer(ctx, &job.id)
}

fn encode_status(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    // (no project: the one saved; none for a page of another project; §297)
    let dir = get(&body, "dir");
    if !get(&body, "project").truthy() && dir != Json::Null {
        let Some(d) = dir.as_str() else {
            return bad(format!("expected str, bytes or os.PathLike object, not {}", dir.class()));
        };
        if sys::realpath(d) != app.dir() {
            ctx.json(&obj(vec![("titles", Json::Null)]));
            return Ok(());
        }
    }
    let mut p = project_from(app, &body, true)?;
    let mut rep = Reporter::new(true, true, false);
    let mut told = Json::Null;
    let st = app.cx().flow(&mut rep, &mut p, |b, p| {
        let st = b.encode_status(p, get(&body, "fast").truthy())?;
        told = b.told();
        Ok(st)
    })?;
    let mut out = vec![("titles", st)];
    if !crate::contract::as_1_6() {
        out.push(("plan", told));
    }
    ctx.json(&obj(out));
    Ok(())
}

fn copy_check(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let mut p = project_from(app, &body, true)?;
    let mut rep = Reporter::new(true, true, false);
    let r = app.cx().flow(&mut rep, &mut p, |b, p| b.copy_check(p, &get(&body, "title"), get(&body, "auto").truthy()))?;
    ctx.json(&obj(vec![("check", r)]));
    Ok(())
}

fn queue(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let path = get(&body, "path");
    let folder = if path.truthy() { folder_arg(path.as_str())? } else { app.dir() };
    let fmt = match get(&body, "format") {
        Json::Null => None,
        Json::Str(f) => Some(f),
        _ => return bad("format must be a string"),
    };
    let on = |k: &str| get(&body, k).truthy();
    let kind = get_or(&body, "kind", s("iso"));
    let id = app.queue_add(&folder, &kind, fmt.as_deref(), on("fast"), on("no_cache"), on("joined"), !off(&body, "try"), get(&body, "choices"))?;
    let q = queue_state(app);
    ctx.json(&obj(vec![("entry", Json::Str(id)), ("queue", q)]));
    Ok(())
}

// -- shown in other programs ---------------------------------------------------------------

fn reveal(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let given = get(&body, "path");
    let out = sys::realpath(&output_dir(app)?);
    // (a build in disc.output_folder outside the project: that folder only; §200. And what the queue built of any
    // project; §514)
    let built = lock(&app.jobs).queue.iter().any(|e| e.iter().any(|(k, v)| k == "output" && *v == given));
    let own = given.as_str().filter(|p| p.starts_with('/')).map(sys::realpath);
    let own = own.filter(|f| *f == out || f.starts_with(&format!("{out}/")) || built);
    let full = match own {
        Some(f) => f,
        None => resolve_j(app, &given)?,
    };
    if !sys::exists(&full) {
        return Err(Fail::NotFound(full));
    }
    let done = if MAC {
        show(vec!["open".into(), "-R".into(), full.clone()]);
        true
    } else if sys::which("xdg-open").is_some() {
        show(vec!["xdg-open".into(), sys::dirname(&full)]);
        true
    } else {
        false
    };
    ctx.json(&obj(vec![("revealed", Json::Bool(done)), ("path", Json::Str(full))]));
    Ok(())
}

fn open(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let full = resolve_j(ctx.app, &get(&body, "path"))?;
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(full));
    }
    let program = if MAC { "open" } else { "xdg-open" };
    let done = MAC || sys::which(program).is_some();
    if done {
        show(vec![program.into(), full.clone()]);
    }
    ctx.json(&obj(vec![("opened", Json::Bool(done)), ("path", Json::Str(full))]));
    Ok(())
}

// -- Help > Check for Updates: the network only when asked (DECISIONS §145) -----------------

/// update.check(), its asset kept when it is newer
fn checked(app: &App) -> Res<Vec<(String, Json)>> {
    let Json::Obj(info) = crate::update::check(&crate::update::Curl, None, app.py.v313())? else {
        return Err(Fail::Drop("update.check".into()));
    };
    let newer = item(&info, "newer")?.truthy();
    lock(&app.update).asset = if newer { get(&info, "asset") } else { Json::Null };
    Ok(info)
}

fn platform() -> Json {
    s(if MAC { "darwin" } else { "linux" })
}

fn update_check(ctx: &mut Ctx) -> Res<()> {
    let mut info = checked(ctx.app)?;
    json::set(&mut info, "platform", platform());
    ctx.json(&Json::Obj(info));
    Ok(())
}

fn update_download(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let asset = {
        let mut u = lock(&app.update);
        if u.asset == Json::Null {
            return bad("check for updates first: there is nothing newer to download");
        }
        if get(&u.state, "state").as_str() == Some("running") {
            return Err(Fail::oncemore("the download is already running", "", Json::Null));
        }
        let asset = u.asset.clone();
        let g = |k: &str| asset.get(k).cloned().unwrap_or(Json::Null);
        u.state = vec![
            ("state".into(), s("running")),
            ("received".into(), Json::Int(0)),
            ("total".into(), or(g("size"), Json::Int(0))),
            ("name".into(), g("name")),
        ];
        asset
    };
    let app = app.clone();
    std::thread::spawn(move || {
        let _working = crate::children::Working::begin();
        let mut progress = |got: i64, total: i64| {
            let mut u = lock(&app.update);
            json::set(&mut u.state, "received", Json::Int(got));
            json::set(&mut u.state, "total", Json::Int(total));
        };
        let name = asset.get("name").cloned().unwrap_or(Json::Null);
        let state = match crate::update::download(&crate::update::Curl, &asset, None, &sys::home(), &mut progress) {
            Ok(path) => {
                if MAC {
                    show(vec!["open".into(), "-R".into(), path.clone()]);
                }
                vec![("state", s("done")), ("path", Json::Str(path)), ("name", name)]
            }
            Err(e) => match Fail::from(e) {
                Fail::Oncemore { message, hint, .. } => {
                    vec![("state", s("error")), ("error", Json::Str(message)), ("hint", hint)]
                }
                f => vec![("state", s("error")), ("error", Json::Str(py_of(f).message))],
            },
        };
        let Json::Obj(state) = obj(state) else { return };
        lock(&app.update).state = state;
    });
    ctx.json(&obj(vec![("started", Json::Bool(true))]));
    Ok(())
}

fn update_start_check(ctx: &mut Ctx) -> Res<()> {
    use crate::settings as st;
    let env = st::ProcessEnv;
    let app = ctx.app;
    let why = {
        let mut u = lock(&app.update);
        if st::update_at_start(&env) != Some(true) {
            Some("off")
        } else if u.start_done {
            Some("launch")
        } else if !st::update_check_due(&env, sys::now())? {
            Some("day")
        } else {
            u.start_done = true;
            st::note_update_check(&env, &Json::Float(sys::now()))?;
            None
        }
    };
    if let Some(why) = why {
        ctx.json(&obj(vec![("checked", Json::Bool(false)), ("why", s(why))]));
        return Ok(());
    }
    // (offline, GitHub down: nothing to say at start)
    let Ok(mut info) = checked(app) else {
        ctx.json(&obj(vec![("checked", Json::Bool(true)), ("failed", Json::Bool(true))]));
        return Ok(());
    };
    let skipped = st::update_skipped(&env).map_or(Json::Null, Json::Str);
    let same = get(&info, "latest") == skipped;
    json::set(&mut info, "checked", Json::Bool(true));
    json::set(&mut info, "platform", platform());
    json::set(&mut info, "skipped", Json::Bool(same));
    ctx.json(&Json::Obj(info));
    Ok(())
}

fn update_reveal(ctx: &mut Ctx) -> Res<()> {
    let path = get(&lock(&ctx.app.update).state, "path");
    let Some(path) = path.as_str().filter(|p| !p.is_empty() && sys::exists(p)) else {
        return Err(Fail::NotFound("no downloaded update".into()));
    };
    if MAC {
        show(vec!["open".into(), "-R".into(), path.into()]);
    }
    ctx.json(&obj(vec![("path", s(path))]));
    Ok(())
}

// -- discs ------------------------------------------------------------------------------------

/// Handler._image_arg
pub(super) fn image_arg(app: &App, value: &Json) -> Res<String> {
    let which = || Fail::refusal("Choose a disc image (a file that ends in .iso).", "image_path", Json::Null);
    let value = match value.as_str().map(crate::unicode::strip) {
        Some(v) if !v.is_empty() => v,
        _ => return Err(which()),
    };
    let full = if sys::expanduser(value).starts_with('/') { folder_arg(Some(value))? } else { resolve(app, Some(value))? };
    if crate::pypath::splitext(&full).1.to_lowercase() != ".iso" {
        return Err(which());
    }
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(full));
    }
    Ok(full)
}

fn drives(ctx: &mut Ctx) -> Res<()> {
    let found = ctx.app.cx().tools(|t| burn::drives(t, &burn::RealSys, SYSFS))?;
    ctx.json(&obj(vec![("drives", found)]));
    Ok(())
}

/// Handler._disc_arg
fn disc_arg(value: Option<&str>) -> Res<String> {
    let full = folder_arg(value)?;
    if sys::isfile(&full) && crate::pypath::splitext(&full).1.to_lowercase() != ".iso" {
        return Err(Fail::refusal("Choose a VIDEO_TS folder or a disc image (.iso).", "import_path", Json::Null));
    }
    if !sys::exists(&full) {
        return Err(Fail::NotFound(full));
    }
    Ok(full)
}

fn disc_titles(ctx: &mut Ctx) -> Res<()> {
    let path = disc_arg(ctx.q("path"))?;
    let titles = discread::read_disc(&path)?;
    let label = discread::disc_label(&path)?;
    let keys = ["number", "duration", "chapters", "standard", "aspect", "audio", "bytes", "angles"];
    let titles = titles.iter().map(|t| obj(keys.iter().map(|k| (*k, t.get(k).cloned().unwrap_or(Json::Null))).collect()));
    ctx.json(&obj(vec![("path", s(&path)), ("label", Json::Str(label)), ("titles", Json::Arr(titles.collect()))]));
    Ok(())
}

fn import_disc(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let path = disc_arg(get(&body, "path").as_str())?;
    let numbers = or(get(&body, "titles"), Json::Null);
    let ints = |a: &Vec<Json>| a.iter().all(|n| matches!(n, Json::Int(_) | Json::Big(_) | Json::Bool(_)));
    if numbers.truthy() && !numbers.as_arr().is_some_and(ints) {
        return bad("titles is a list of numbers");
    }
    let data = project_or_empty(app, &body)?;
    let (out, report) = app.cx().import_titles(&path, &data, &app.dir(), &numbers, true, &mut |_, _| (), &mut vec![])?;
    let m = media(app)?;
    ctx.json(&obj(vec![("project", out), ("report", report), ("media", m)]));
    Ok(())
}

fn disc_image(ctx: &mut Ctx) -> Res<()> {
    let iso = image_arg(ctx.app, &ctx.q("path").map_or(Json::Null, s))?;
    let info = burn::image_info(&iso)?;
    ctx.json(&info);
    Ok(())
}

fn burn_image(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let iso = image_arg(ctx.app, &get(&body, "path"))?;
    let device = opt(&body, "device", "device must be a string")?;
    let at = at_of(&body)?;
    // (the copies this writer burned before this one, and how many are
    // wanted: kept with the job for a page opened again; §279)
    let mut kept = vec![];
    for key in ["copies", "target"] {
        match get(&body, key) {
            Json::Null => {}
            Json::Int(v) if (0..1_000_000).contains(&v) => kept.push((key.to_string(), Json::Int(v))),
            _ => return bad(format!("{key} must be a whole number from 0")),
        }
    }
    let on = |k: &str| get(&body, k).truthy();
    if on("test") {
        kept.push(("test".into(), Json::Bool(true)));
    }
    let accepted = opt(&body, "accepted", "accepted must be a string")?;
    let tries = (!off(&body, "try")).then_some(accepted);
    let job = ctx.app.start_burn(&iso, device, &get(&body, "speed"), on("test"), on("wait_blank"), &at, kept, tries)?;
    let Json::Obj(mut info) = burn::image_info(&iso)? else { return Err(Fail::Drop("image_info".into())) };
    json::set(&mut info, "job", s(&job.id));
    ctx.json(&Json::Obj(info));
    Ok(())
}

// -- another folder ----------------------------------------------------------------------------

fn not_busy(app: &App) -> Res<()> {
    if lock(&app.jobs).running().is_some() {
        return Err(Fail::oncemore("wait for the build or transcode to finish first", "wait_job", Json::Null));
    }
    Ok(())
}

fn switch(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let path = folder_arg(get(&body, "path").as_str())?;
    not_busy(app)?;
    if !sys::isdir(&path) {
        if !get(&body, "create").truthy() {
            return Err(Fail::NotFound(path));
        }
        std::fs::create_dir_all(&path).map_err(|e| os_fail(&e, &path))?;
    }
    // all or nothing: the folder is read and checked before the app works on
    // it (§192)
    let state = state_of(app, &App::new(&path))?;
    not_busy(app)?;
    app.open(&path);
    note_recent(&app.dir());
    ctx.json(&state);
    Ok(())
}

/// shutil.copytree(src, dest, ignore, symlinks=True, dirs_exist_ok=True)
fn copy_tree(src: &str, dest: &str, skip: &dyn Fn(&str, &str) -> bool) -> Res<()> {
    std::fs::create_dir_all(dest).map_err(|e| os_fail(&e, dest))?;
    for e in std::fs::read_dir(src).map_err(|e| os_fail(&e, src))?.flatten() {
        let name = e.file_name().to_string_lossy().into_owned();
        if skip(src, &name) {
            continue;
        }
        let (a, b) = (join(src, &name), join(dest, &name));
        if sys::islink(&a) {
            let to = std::fs::read_link(&a).map_err(|e| os_fail(&e, &a))?;
            std::os::unix::fs::symlink(to, &b).map_err(|e| os_fail(&e, &b))?;
        } else if sys::isdir(&a) {
            copy_tree(&a, &b, skip)?;
        } else {
            copy2(&a, &b).map_err(|e| os_fail(&e, &a))?;
        }
    }
    if let (Ok(m), Ok(f)) = (std::fs::metadata(src), std::fs::File::open(dest)) {
        let _ = f.set_permissions(m.permissions());
        if let (Ok(t), Ok(a)) = (m.modified(), m.accessed()) {
            let _ = f.set_times(std::fs::FileTimes::new().set_modified(t).set_accessed(a));
        }
    }
    Ok(())
}

/// The bytes copy_tree copies.
fn size_of(src: &str, skip: &dyn Fn(&str, &str) -> bool) -> i64 {
    let mut sum = 0;
    for e in std::fs::read_dir(src).into_iter().flatten().flatten() {
        let name = e.file_name().to_string_lossy().into_owned();
        if !skip(src, &name) {
            let a = join(src, &name);
            sum += match std::fs::symlink_metadata(&a) {
                Ok(m) if m.is_dir() => size_of(&a, skip),
                Ok(m) => m.len() as i64,
                Err(_) => 0,
            };
        }
    }
    sum
}

fn save_as(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let dest = folder_arg(get(&body, "path").as_str())?;
    not_busy(app)?;
    let src = app.dir();
    if dest == src || dest.starts_with(&format!("{src}/")) {
        return Err(Fail::refusal(
            "This is the project's own folder, or one in it. Type another name, or choose a folder outside the project.",
            "save_as_inside",
            Json::Null,
        ));
    }
    let empty = std::fs::read_dir(&dest).is_ok_and(|mut d| d.next().is_none());
    if sys::exists(&dest) && !(sys::isdir(&dest) && empty) {
        return Err(Fail::oncemore(
            format!("There is something in {dest} already. Type another name, or choose an empty folder."),
            "save_as_exists",
            obj(vec![("path", s(&dest))]),
        ));
    }
    let built = sys::realpath(&output_dir(app)?); // (disc.output_folder; §206)
    let skip = |d: &str, n: &str| (d == src && SAVE_AS_SKIP.contains(&n)) || sys::realpath(&join(d, n)) == built;
    crate::space::check_here(&dest, size_of(&src, &skip), "the copy of the project")?;
    let there = sys::isdir(&dest);
    let made = (|| {
        copy_tree(&src, &dest, &skip)?;
        // (as a switch: the copy is written and read before the app moves to it)
        let copy = App::new(&dest);
        let page = get(&body, "project");
        if matches!(page, Json::Obj(_)) {
            save(&copy, &page, None, None, None, false)?;
        }
        state_of(app, &copy)
    })();
    // (half a copy would be "something in it already" at the next try; the folder was
    // empty or not there: all that is in it was made here; DECISIONS §552)
    let state = made.inspect_err(|_| {
        let _ = std::fs::remove_dir_all(&dest);
        if there {
            let _ = std::fs::create_dir_all(&dest);
        }
    })?;
    app.open(&dest);
    note_recent(&app.dir());
    ctx.json(&state);
    Ok(())
}

// -- exports: frames, menus and subtitles as files -------------------------------------------

/// Handler._export_path(name): a name not taken yet in exports/
fn export_path(app: &App, name: &str) -> Res<String> {
    let d = join(&app.dir(), EXPORT_DIR);
    std::fs::create_dir_all(&d).map_err(|e| os_fail(&e, &d))?;
    let (stem, ext) = crate::pypath::splitext(&safe_name(name));
    let (mut full, mut n) = (numbered(&d, &stem, &ext, 1), 2);
    while sys::exists(&full) {
        full = numbered(&d, &stem, &ext, n);
        n += 1;
    }
    Ok(full)
}

fn write(path: &str, text: &str) -> Res<()> {
    std::fs::write(path, text).map_err(|e| os_fail(&e, path))
}

fn stem_of(path: &str) -> String {
    crate::pypath::splitext(&sys::basename(path)).0
}

fn export(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let cx = app.cx();
    let kind = get(&body, "kind");
    let out = match kind.as_str().unwrap_or("") {
        "frame" => {
            let src = resolve_j(app, &get(&body, "path"))?;
            let t = py::max2(0.0, float(&get_or(&body, "t", Json::Int(0)))?);
            if !t.is_finite() {
                // (int() of it)
                return bad(format!("cannot convert float {} to integer", if t.is_nan() { "NaN" } else { "infinity" }));
            }
            cx.tools(|x| x.require(&["ffmpeg"], false, false, "auto"))?;
            let (h, m) = ((t / 3600.0).floor() as i64, (t % 3600.0 / 60.0).floor() as i64);
            let stamp = format!("{h:02}-{m:02}-{:0>6}", py::fixed(t % 60.0, 3)).replace('.', "_");
            let out = export_path(app, &format!("{}-{stamp}.png", stem_of(&src)))?;
            let vf = format!("{}scale=trunc(iw*sar/2)*2:ih,setsar=1", app.untagged(&src));
            cx.tools(|x| {
                let mut cmd = vec![x.find("ffmpeg").unwrap_or_default()];
                cmd.extend(["-hide_banner", "-nostdin", "-y", "-ss"].map(String::from));
                cmd.extend([py::fixed(t, 3), "-i".into(), src]);
                cmd.extend(["-frames:v", "1", "-vf", &vf, "-update", "1"].map(String::from));
                cmd.push(out.clone());
                tools::run(x, &cmd, tools::RunOpts { what: Some("ffmpeg (frame)".into()), ..Default::default() }).map(|_| ())
            })?;
            out
        }
        "menu" => {
            let mut p = project_from(app, &body, true)?;
            let id = get(&body, "menu");
            menu_of(&p, &id)?;
            let state = match get_or(&body, "state", s("highlight")) {
                Json::Str(x) if ["normal", "highlight", "select"].contains(&x.as_str()) => x,
                _ => return bad("bad state"),
            };
            cx.tools(|t| t.require(&["ffmpeg", "ffprobe"], true, false, "auto"))?;
            cx.thumbnail_times(&mut p)?; // (as the disc's: §171)
            let m = menu_of(&p, &id)?;
            let out = export_path(app, &format!("{}.png", m.id))?;
            let work = pyos::mkdtemp("oncemore-gui-")?;
            let r = cx.preview(None, &p, m, &out, m.default_button.as_str(), &state, false, false, &work);
            pyos::rmtree(&work);
            r?;
            out
        }
        "subtitles" => {
            // SubRip, or a text script (number, timecodes in the disc's standard, text)
            let src = subtitle_path(app, &get(&body, "path"), true)?;
            let (cues, _) = subtitle_cues(app, &src, &get(&body, "offset"))?;
            let script = get(&body, "format").as_str() == Some("script");
            let out = export_path(app, &format!("{}{}", stem_of(&src), if script { ".txt" } else { ".srt" }))?;
            let text = if script { subtitles::to_text_script(&cues, &standard(app)?) } else { subtitles::to_srt(&cues) };
            write(&out, &text)?;
            out
        }
        "chapters" => {
            // Timeline > Export chapters: as the page has them (§249)
            let fmt = py_str(&or(get(&body, "format"), s("text")));
            let tid = py_str(&get_or(&body, "title", s("")));
            let fps = chapter_fps(app, &get(&body, "project"), &tid)?;
            let mut items = vec![];
            for c in iterate(&get(&body, "chapters"))? {
                let time = match c.get("time") {
                    Some(t) => t.clone(),
                    None => {
                        dict_get(&c, "time")?;
                        Json::Int(0)
                    }
                };
                let at = chapterfile::keep_frame(crate::project::parse_time(&time)?, &fps)?;
                items.push((at, Some(dict_get(&c, "name")?).filter(Json::truthy).map(|n| py_str(&n))));
            }
            let text = chapterfile::write(&items, &fmt)?;
            let ext = if fmt == "xml" { ".xml" } else { ".txt" };
            let out = export_path(app, &format!("{tid}-chapters{}{ext}", if fmt == "ogm" { "-ogm" } else { "" }))?;
            write(&out, &text)?;
            out
        }
        "names_template" => crate::namelist::write_template(&export_path(app, "チーム名テンプレート.xlsx")?)?,
        "check_sheet" => {
            // the final check's list, to print and use beside the television (§549): the page draws it
            let Json::Str(html) = get(&body, "html") else { return bad("html is the sheet's page") };
            let out = export_path(app, &format!("{}.html", text_or(&body, "name")))?;
            write(&out, &html)?;
            out
        }
        part @ ("jacket" | "label") => {
            // File > Print files: the case insert or the disc label, a PDF (§239)
            let p = app.build(&project_or_saved(app, &body)?, true, true, None)?;
            let case = match get(&body, "case") {
                Json::Null => None,
                Json::Str(c) if c == "dvd" || c == "bluray" => Some(c),
                _ => return bad("case is dvd or bluray"),
            };
            let paper = match or(get(&body, "paper"), s("a4")) {
                Json::Str(x) if x == "a4" || x == "letter" => x,
                _ => return bad("paper is a4 or letter"),
            };
            let made = cx.print_files(&p, &join(&app.dir(), EXPORT_DIR), &[part.to_string()], case.as_deref(), &paper)?;
            made.into_iter().find(|(k, _)| k == part).map(|(_, v)| v).unwrap_or_default()
        }
        "encode_preset" => {
            // (the preset's own file, which Import reads back: §255)
            let pr = presets_lib(app).get(&py_str(&get(&body, "preset")))?;
            let (name, settings) = (dict_item(&pr, "name")?, dict_item(&pr, "settings")?);
            let out = export_path(app, &format!("{}.oncemore-preset.json", crate::encodepresets::slug(&py_str(&name))))?;
            write(&out, &dumps_indent(&crate::encodepresets::document(&name, &settings), 2))?;
            out
        }
        _ => {
            return bad(
                "kind must be frame, menu, subtitles, chapters, names_template, jacket, label or encode_preset",
            )
        }
    };
    let m = media(app)?;
    ctx.json(&obj(vec![("path", Json::Str(rel(app, &out))), ("media", m)]));
    Ok(())
}

/// The start of a project from a template, a sample or the player test disc
/// (what api_post_new does with the programs)
pub fn new_from(app: &App, body: &Body, standard: &Json, aspect: &Json, fmt: &str) -> Res<()> {
    let cx = app.cx();
    let dir = app.dir();
    let edit = |f: &dyn Fn(&mut Vec<(String, Json)>)| -> Res<()> {
        let Some(Json::Obj(mut data)) = load(app)? else { return bad("'NoneType' object is not subscriptable") };
        let was = data.clone();
        if let Some((_, Json::Obj(disc))) = data.iter_mut().find(|(k, _)| k == "disc") {
            f(disc);
        }
        if data == was {
            return Ok(());
        }
        save(app, &Json::Obj(data), None, None, None, false).map(|_| ())
    };
    if get(body, "template").truthy() {
        // File > New project, from a project template (§184): its titles are
        // empty slots until their recordings are added
        crate::projecttemplates::new(&project_templates_lib(), &get(body, "template"), &dir, true, cx.v313)?;
        // the name typed in the dialog is this disc's, not the template's
        let label = text_or(body, "label");
        let label = crate::unicode::strip(&label);
        // (and what is chosen above it: the template's own, unless changed there; §510)
        let other = |d: &[(String, Json)], k: &str, usual: &str, v: &Json| {
            has(body, k) && d.iter().find(|(x, _)| x == k).map_or(&s(usual), |(_, x)| x) != v
        };
        edit(&|d| {
            if !label.is_empty() {
                json::set(d, "label", s(label));
            }
            if other(d, "standard", "NTSC", standard) {
                json::set(d, "standard", standard.clone());
            }
            if other(d, "aspect", "16:9", aspect) {
                json::set(d, "aspect", aspect.clone());
            }
            if other(d, "format", "dvd", &s(fmt)) {
                json::set(d, "format", s(fmt));
                d.retain(|(k, v)| k != "format" || *v != s("dvd"));
            }
        })?;
    } else if get(body, "sample").as_str() == Some("testdisc") {
        // the player test disc (its checklist beside the project)
        let (st, asp) = (py_str(standard), py_str(aspect));
        cx.tools(|t| crate::testdisc::init(t, &mut WorkFonts(&cx), &dir, fmt, &st, &asp, true, &app.version, None))?;
    } else {
        cx.tools(|t| crate::scaffold::init(t, &mut WorkFonts(&cx), &dir, standard, aspect, true, None))?;
        if fmt == "bluray" || fmt == "uhd" {
            edit(&|d| json::set(d, "format", s(fmt)))?;
        }
    }
    Ok(())
}
