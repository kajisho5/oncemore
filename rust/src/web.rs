//! web: the disc for the web (a folder a browser plays as the disc does)
//! and the titles as MP4 to share (step 8c, DECISIONS §421).
//!
//! ffmpeg and ffprobe run through `encode` (and so `tools`). What the
//! Python asks of other modules not in the core is the caller's: the
//! sources' facts (build.inspect: `Inspect`), the menus' pictures
//! (web.MenuRenderer, which draws with menu.MenuBuilder: `Menus`) and the
//! reporter. The player's files are copied from the folder given.

use crate::encode::{self, EDisc, ETitle, Encoder, FitOpts, Progress};
use crate::errors::{key_error, oncemore, raise, PyErr, Result};
use crate::json::{self, py_eq, Json};
use crate::model::{Disc, Menu, Project, Title};
use crate::py;
use crate::pyos;
use crate::pypath::{abspath, basename, splitext};
use crate::build::{dirname, join};

pub const PLAYER_FILES: [&str; 3] = ["index.html", "player.js", "player.css"];
pub const HEIGHT: i64 = 720;
pub const QUALITY: i64 = 21;
pub const AUDIO_BPS: i64 = 160_000;
/// menu.STILL_SECONDS
pub const STILL_SECONDS: f64 = 1.0;
/// project.FILM_FPS
const FILM_FPS: (i64, i64) = (24000, 1001);

/// The parts of a project.Disc the web version reads.
#[derive(Clone, Debug)]
pub struct WebDisc {
    pub standard: String,
    pub aspect: String,
    pub fps: (i64, i64),
    pub web_height: Json,
    pub web_quality: Json,
    pub web_audio_bitrate: Json,
}

impl WebDisc {
    pub fn of(d: &Disc) -> WebDisc {
        WebDisc {
            standard: d.standard.clone(),
            aspect: d.aspect.clone(),
            fps: d.fps(),
            web_height: d.web_height.clone(),
            web_quality: d.web_quality.clone(),
            web_audio_bitrate: d.web_audio_bitrate.clone(),
        }
    }
}

/// The reporter the builds speak to (step, warn, work, progress).
pub trait Reporter {
    fn step(&mut self, step: &str, message: &str, item: Option<&str>);
    fn warn(&mut self, message: &str);
    fn work(&mut self, step: &str, weights: Json);
    fn progress(&mut self, step: &str, fraction: f64, item: &str);
}

/// build.inspect(project, reporter, bd=True, web=True): (infos by title
/// id, the plan: "warnings", "_probes" by path, "_cues" as
/// [[title id, track, cues], ...], "font")
pub trait Inspect {
    fn inspect(&mut self, p: &Project) -> Result<(Json, Json)>;
}

/// web.MenuRenderer: made with the plan's font when the project has menus,
/// then asked for each menu's entry.
pub trait Menus {
    fn start(&mut self, work: &str, out_dir: &str, font: &Json, fast: bool) -> Result<()>;
    fn render(&mut self, m: &Menu) -> Result<Json>;
}

fn s(x: &str) -> Json {
    Json::str(x)
}

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}

/// a value's number (an int's or a float's), else Python's TypeError for `what`
fn num(v: &Json) -> f64 {
    match encode::frac_parts(v) {
        Some((n, d)) => n as f64 / d as f64,
        None => v.f(),
    }
}

/// audio_args(disc)
pub fn audio_args(disc: &WebDisc) -> Vec<String> {
    let bps = &disc.web_audio_bitrate;
    let rate = match bps {
        Json::Int(b) if b.rem_euclid(1000) == 0 => format!("{}k", b.div_euclid(1000)),
        other => other.to_str(),
    };
    vec!["-c:a".into(), "aac".into(), "-b:a".into(), rate, "-ac".into(), "2".into(), "-ar".into(), "48000".into()]
}

/// height_for(disc, source_height)
pub fn height_for(disc: &WebDisc, source_height: &Json) -> Json {
    let h = disc.web_height.clone();
    if num(&h) > HEIGHT as f64 && source_height.truthy() && num(source_height) < num(&h) {
        return Json::Int(HEIGHT);
    }
    h
}

fn int_of(text: &str) -> Result<i64> {
    text.trim().parse::<i64>().map_err(|_| PyErr {
        kind: "ValueError".into(),
        message: format!("invalid literal for int() with base 10: {}", py::repr_str(text)),
    })
}

fn aspect_parts(aspect: &str) -> Result<(i64, i64)> {
    let p: Vec<&str> = aspect.split(':').collect();
    if p.len() != 2 {
        let what = if p.len() < 2 { "not enough" } else { "too many" };
        let tail = if p.len() < 2 { format!(" (expected 2, got {})", p.len()) } else { " (expected 2)".into() };
        return raise("ValueError", format!("{what} values to unpack{tail}"));
    }
    Ok((int_of(p[0])?, int_of(p[1])?))
}

/// frame_for(disc, aspect, height): the WebFrame (square pixels) as encode's disc
pub fn frame_for(disc: &WebDisc, aspect: Option<&str>, height: &Json) -> Result<EDisc> {
    let aspect = aspect.filter(|a| !a.is_empty()).unwrap_or(&disc.aspect).to_string();
    let (a, b) = aspect_parts(&aspect)?;
    let h = num(height);
    let width = py::round_i(h * a as f64 / b as f64 / 2.0) * 2;
    Ok(EDisc {
        standard: disc.standard.clone(),
        width,
        height: h as i64,
        fps: disc.fps,
        dar: a as f64 / b as f64,
        aspect,
        matrix: Some("bt709".into()), range: None,
    })
}

/// video_args(fast, crf)
pub fn video_args(fast: bool, crf: &Json) -> Vec<String> {
    let mut v = strs(&["-c:v", "libx264", "-preset", if fast { "ultrafast" } else { "medium" }, "-crf"]);
    v.push(if fast { "26".into() } else { crf.to_str() });
    v.extend(strs(&["-profile:v", "high", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]));
    v
}

fn get<'a>(v: &'a Json, key: &str) -> Result<&'a Json> {
    match v.get(key) {
        Some(x) => Ok(x),
        None => key_error(&s(key)),
    }
}

/// source_height(title, info, probes)
pub fn source_height(title: &ETitle, info: &Json, probes: &Json) -> Result<Json> {
    if !title.clips.is_empty() {
        let mut best = Json::Int(0);
        let mut first = true;
        for c in &title.clips {
            let h = get(probes, &c.source)?.get("height").filter(|x| x.truthy()).cloned().unwrap_or(Json::Int(0));
            if first || num(&h) > num(&best) {
                best = h;
                first = false;
            }
        }
        return Ok(if best.truthy() { best } else { Json::Null });
    }
    Ok(info.get("height").cloned().unwrap_or(Json::Null))
}

fn f3(d: &Json) -> Result<String> {
    if matches!(d, Json::Null) {
        return raise("TypeError", "unsupported format string passed to NoneType.__format__");
    }
    Ok(py::fixed(num(d), 3))
}

fn set_default(probes: &mut Json, key: &str, v: Json) {
    if let Json::Obj(items) = probes {
        if !items.iter().any(|(k, _)| k == key) {
            items.push((key.to_string(), v));
        }
    }
}

/// encode_title(title, info, disc, out, work, fast, probes, on_progress);
/// `aspect` and `web_quality`: the title's own.
#[allow(clippy::too_many_arguments)]
pub fn encode_title(
    e: &mut Encoder,
    title: &ETitle,
    aspect: Option<&str>,
    web_quality: &Json,
    info: &Json,
    disc: &WebDisc,
    out: &str,
    work: &str,
    fast: bool,
    probes: &Json,
    on_progress: Progress,
) -> Result<String> {
    let duration = get(info, "duration")?.clone();
    let mut probes = match probes {
        Json::Obj(_) => probes.clone(),
        _ => Json::Obj(vec![]),
    };
    set_default(&mut probes, &title.source, info.clone());
    for c in &title.clips {
        let p = e.probe(&c.source)?;
        set_default(&mut probes, &c.source, p);
    }
    let sh = source_height(title, info, &probes)?;
    let mut frame = frame_for(disc, aspect, &height_for(disc, &sh))?;
    let pulldown = title.video_mode.as_deref() == Some("pulldown");
    let mode = if pulldown { "pulldown" } else { "progressive" };
    if pulldown {
        frame.fps = FILM_FPS;
    }
    e.overlays(title, &frame, work)?;
    let mut plain = title.clone();
    plain.audio_codec = "aac".into();
    plain.audio_channels = 2;
    plain.audio_tracks.truncate(1);
    let plain = plain.of_length(num(&duration));
    let (mut inputs, maps);
    if !title.clips.is_empty() {
        let (i, graph, labels) = e.clip_graph(&plain, &probes, &frame, mode, true, true, false)?;
        inputs = i;
        let mut m = vec!["-filter_complex".to_string(), graph];
        for l in labels {
            m.push("-map".into());
            m.push(l);
        }
        maps = m;
    } else {
        let (extra, agraph, alabels) = e.audio_graph(&plain, &probes, false)?;
        inputs = vec!["-i".to_string(), title.source.clone()];
        inputs.extend(extra);
        let mut vin = "0:v:0".to_string();
        if info.get("still").is_some() {
            inputs.extend(encode::still_input(info, frame.fps, num(&duration), (frame.width, frame.height))?);
            vin = format!("{}:v:0", inputs.iter().filter(|x| *x == "-i").count() - 1);
        }
        let fit = encode::title_fit(title);
        let opts = FitOpts {
            mode: mode.into(),
            ivtc: encode::is_ivtc(title),
            fill: fit.fill,
            pad_color: fit.pad_color,
            tone_map: fit.tone_map,
            look: title.look.clone(),
            over: e.over.clone(),
            length: num(&duration),
            ..FitOpts::default()
        };
        let vf = encode::fit_filter(e.t, info, &frame, &opts)?;
        let fade = crate::soundmix::picture_fade(&plain.fade, plain.length, frame.fps, true);
        let Some(first) = alabels.first() else {
            return raise("IndexError", "list index out of range");
        };
        maps = vec![
            "-filter_complex".into(),
            format!("[{vin}]{vf}{fade},setsar=1,format=yuv420p[v];{agraph}"),
            "-map".into(),
            "[v]".into(),
            "-map".into(),
            first.clone(),
        ];
    }
    let crf = if matches!(web_quality, Json::Null) { disc.web_quality.clone() } else { web_quality.clone() };
    let mut args = inputs;
    args.extend(maps);
    args.extend(video_args(fast, &crf));
    args.extend(audio_args(disc));
    args.extend(["-t".to_string(), f3(&duration)?, out.to_string()]);
    e.run_ffmpeg(
        &args,
        num(&duration),
        &join(&join(work, "logs"), &format!("web-title-{}.log", title.id)),
        on_progress,
        Some(work),
        &format!("ffmpeg (title {} for the web)", title.id),
        None,
    )?;
    Ok(out.to_string())
}

/// encode_clip(path, info, disc, out, work, fast)
pub fn encode_clip(e: &mut Encoder, path: &str, info: &Json, disc: &WebDisc, out: &str, work: &str, fast: bool) -> Result<String> {
    let frame = frame_for(disc, None, &height_for(disc, &info.get("height").cloned().unwrap_or(Json::Null)))?;
    let vf = encode::fit_filter(e.t, info, &frame, &FitOpts::default())?;
    let sound = if info.get("has_audio").is_some_and(|x| x.truthy()) {
        "[0:a:0]aresample=48000,apad[a]"
    } else {
        "anullsrc=channel_layout=stereo:sample_rate=48000[a]"
    };
    let mut args = vec![
        "-i".to_string(),
        path.to_string(),
        "-filter_complex".into(),
        format!("[0:v:0]{vf},setsar=1,format=yuv420p[v];{sound}"),
        "-map".into(),
        "[v]".into(),
        "-map".into(),
        "[a]".into(),
    ];
    args.extend(video_args(fast, &disc.web_quality));
    args.extend(audio_args(disc));
    let duration = get(info, "duration")?.clone();
    args.extend(["-t".to_string(), f3(&duration)?, out.to_string()]);
    e.run_ffmpeg(
        &args,
        num(&duration),
        &join(&join(work, "logs"), &format!("web-{}.log", basename(out))),
        None,
        Some(work),
        &format!("ffmpeg (transition {} for the web)", basename(path)),
        None,
    )?;
    Ok(out.to_string())
}

/// _vtt_time(t)
pub fn vtt_time(t: f64) -> String {
    let ms = py::round_i(t * 1000.0);
    let (h, rem) = (ms.div_euclid(3_600_000), ms.rem_euclid(3_600_000));
    let (m, rem) = (rem.div_euclid(60_000), rem.rem_euclid(60_000));
    let (sec, ms) = (rem.div_euclid(1000), rem.rem_euclid(1000));
    format!("{h:02}:{m:02}:{sec:02}.{ms:03}")
}

/// A subtitle cue (subtitles.Cue): start, end, lines, position, image.
#[derive(Clone, Debug)]
pub struct Cue {
    pub start: f64,
    pub end: f64,
    pub lines: Vec<String>,
    pub position: Option<String>,
    pub image: Option<String>,
}

impl Cue {
    pub fn from_json(v: &Json) -> Cue {
        Cue {
            start: v.get("start").map_or(0.0, num),
            end: v.get("end").map_or(0.0, num),
            lines: v.get("lines").and_then(|l| l.as_arr()).map_or(vec![], |l| l.iter().map(|x| x.to_str()).collect()),
            position: v.get("position").and_then(|p| p.as_str()).map(str::to_string),
            image: v.get("image").and_then(|p| p.as_str()).map(str::to_string),
        }
    }
}

/// to_vtt(cues, position)
pub fn to_vtt(cues: &[Cue], position: &Json) -> String {
    styled_vtt(cues, position, None, None, 0.0)
}

// WebVTT owns placement, so individual cues can still override the track.
// A custom bottom margin is a request, not a fixed location on every player.
fn styled_vtt(cues: &[Cue], position: &Json, align: Option<&str>, margin: Option<(f64, f64)>, side: f64) -> String {
    let mut out = vec!["WEBVTT".to_string(), String::new()];
    for c in cues {
        if c.lines.is_empty() {
            continue;
        }
        let pos = match c.position.as_deref() {
            Some(p) if !p.is_empty() => Some(p.to_string()),
            _ => position.as_str().map(str::to_string),
        };
        let top = pos.as_deref() == Some("top");
        let mut timing = format!("{} --> {}", vtt_time(c.start), vtt_time(c.end));
        if top {
            timing.push_str(" line:0");
        } else if let Some((bottom, pitch)) = margin {
            // Chromium ignores line:...%,end. Place the top of the cue
            // explicitly, allowing for the browser's approximate line box.
            let start = 100.0 - bottom - pitch * c.lines.len() as f64;
            timing.push_str(&format!(" line:{:.2}%", start.clamp(0.0, 100.0)));
        }
        match align {
            Some("left") => timing.push_str(&format!(" position:{side:.2}% align:left")),
            Some("right") => timing.push_str(&format!(" position:{:.2}% align:right", 100.0 - side)),
            _ => {}
        }
        out.push(timing);
        out.extend(c.lines.iter().map(|l| l.replace("-->", "->")));
        out.push(String::new());
    }
    out.join("\n") + "\n"
}

fn chapter_name(names: &[Json], k: usize) -> Option<String> {
    names.get(k - 1).filter(|n| n.truthy()).map(|n| n.to_str())
}

/// chapters_vtt(title, duration): the title's chapters and their names
pub fn chapters_vtt(chapters: &[f64], names: &[Json], duration: f64) -> String {
    let mut out = vec!["WEBVTT".to_string(), String::new()];
    let mut starts = chapters.to_vec();
    starts.push(duration);
    for k in 1..starts.len() {
        let name = chapter_name(names, k).unwrap_or_else(|| format!("Chapter {k}"));
        out.extend([format!("{} --> {}", vtt_time(starts[k - 1]), vtt_time(starts[k])), name, String::new()]);
    }
    out.join("\n") + "\n"
}

/// menu.animated(menu)
pub fn animated(m: &Menu) -> bool {
    m.images.iter().any(|x| x.animate.is_some()) || m.texts.iter().any(|x| x.animate.is_some())
}

/// menu.held_picture(menu)
pub fn held_picture(m: &Menu) -> bool {
    m.still && !(m.background_video.is_some() || m.audio.is_some() || m.fade_in != 0.0 || m.fade_out != 0.0 || animated(m))
}

/// still_keys(menu, dur, video)
pub fn still_keys(m: &Menu, dur: f64, video: bool) -> Json {
    if !m.still {
        return Json::Obj(vec![]);
    }
    let mut keys = vec![("still".to_string(), Json::Bool(true))];
    if !matches!(m.loop_, Json::Null) {
        keys.push(("hold".into(), Json::Int(py::round_i(dur).clamp(1, 254))));
        if !video {
            let clip = if held_picture(m) { STILL_SECONDS } else { py::round_to(dur, 3) };
            keys.push(("clip".into(), Json::Float(clip)));
        }
    }
    Json::Obj(keys)
}

fn transition_paths(p: &Project) -> Vec<String> {
    let mut paths: Vec<String> = p.link_transitions().iter().filter_map(|k| k.as_arr()?.first()?.as_str().map(str::to_string)).collect();
    paths.sort();
    paths.dedup();
    paths
}

/// transition_file(project, button's transition)
pub fn transition_file(p: &Project, transition: &str) -> Result<String> {
    match transition_paths(p).iter().position(|x| x == transition) {
        Some(i) => Ok(format!("transitions/{}.mp4", i + 1)),
        None => raise("ValueError", format!("{} is not in list", py::repr_str(transition))),
    }
}

/// disc_title(disc)
pub fn disc_title(d: &Disc) -> String {
    [&d.written, &d.name]
        .into_iter()
        .flatten()
        .find(|x| !x.is_empty())
        .cloned()
        .unwrap_or_else(|| d.label.clone())
}

fn opt(v: &Option<String>) -> Json {
    v.as_ref().map_or(Json::Null, |x| s(x))
}

fn action(a: &str) -> Json {
    s(if a.is_empty() { "stop" } else { a })
}

/// dict(base, **more): the base's keys in place, the new ones after
fn with(base: &Json, more: Vec<(&str, Json)>) -> Json {
    let mut items = match base {
        Json::Obj(i) => i.clone(),
        _ => vec![],
    };
    for (k, v) in more {
        json::set(&mut items, k, v);
    }
    Json::Obj(items)
}

/// disc_data(project, titles, menus, chapters)
pub fn disc_data(p: &Project, titles: &Json, menus: &Json, chapters: &[(String, Vec<f64>)]) -> Result<Json> {
    let root = p.menus.first().map(|m| m.id.clone());
    let title_key = match (&p.disc.title_key, &root) {
        (Some(k), _) if !k.is_empty() => s(k),
        (_, Some(r)) => s(&format!("menu:{r}")),
        _ => Json::Null,
    };
    let mut ms = vec![];
    for m in &p.menus {
        let base = get(menus, &m.id)?;
        ms.push((
            m.id.clone(),
            with(
                base,
                vec![
                    ("loop", m.loop_.clone()),
                    ("loop_point", Json::Float(m.loop_point)),
                    ("end_action", action(&m.end_action)),
                    ("remember", m.remember_button.clone()),
                    ("default", m.default_button.clone()),
                    ("prohibit", Json::Arr(m.prohibit.iter().map(|x| s(x)).collect())),
                ],
            ),
        ));
    }
    let mut ts = vec![];
    for t in &p.titles {
        let base = get(titles, &t.id)?;
        let ch = chapters.iter().find(|(k, _)| *k == t.id).map(|(_, c)| c.clone());
        let Some(ch) = ch else { return key_error(&s(&t.id)) };
        let menu_key = match &t.remote_menu {
            Some(r) if !r.is_empty() => s(r),
            _ => opt(&root),
        };
        ts.push((
            t.id.clone(),
            with(
                base,
                vec![
                    ("chapters", Json::Arr(ch.iter().map(|c| Json::Float(py::round_to(*c, 3))).collect())),
                    ("end_action", action(&t.end_action)),
                    ("menu_key", menu_key),
                    ("prohibit", Json::Arr(t.prohibit.iter().map(|x| s(x)).collect())),
                ],
            ),
        ));
    }
    let pls = p
        .playlists
        .iter()
        .map(|pl| {
            let items = pl
                .items
                .iter()
                .map(|it| {
                    Json::Obj(vec![
                        ("title".into(), s(&it.title_id)),
                        ("first".into(), Json::Int(it.first)),
                        ("last".into(), it.last.map_or(Json::Null, Json::Int)),
                    ])
                })
                .collect();
            (
                pl.id.clone(),
                Json::Obj(vec![
                    ("items".into(), Json::Arr(items)),
                    ("end_action".into(), action(&pl.end_action)),
                    ("order".into(), pl.order.clone()),
                ]),
            )
        })
        .collect();
    Ok(Json::Obj(vec![
        ("label".into(), s(&p.disc.label)),
        ("name".into(), s(&disc_title(&p.disc))),
        ("first_play".into(), opt(&p.disc.first_play)),
        ("title_key".into(), title_key),
        ("root".into(), opt(&root)),
        ("menus".into(), Json::Obj(ms)),
        ("titles".into(), Json::Obj(ts)),
        ("order".into(), Json::Arr(p.titles.iter().map(|t| s(&t.id)).collect())),
        ("playlists".into(), Json::Obj(pls)),
    ]))
}

/// A title as encode's (project.Title's fields as JSON).
pub fn etitle(t: &Title) -> ETitle {
    let mut e = ETitle::from_json(&t.to_json());
    e.overlays = t.overlays.clone();
    e
}

/// build._remove_on_failure(path, err): a program's log in the folder is
/// kept in a temporary folder of its own, and the error points there.
pub fn remove_on_failure(mkdtemp: &mut dyn FnMut(&str) -> Result<String>, path: &str, err: &mut PyErr) {
    if let Some((msg, extra)) = err.message.split_once("\0\0") {
        if let Ok(mut extra) = json::parse(extra) {
            let log = extra.get("details").and_then(|d| d.get("log")).and_then(|l| l.as_str()).map(str::to_string);
            let inside = abspath(path) + "/";
            if let Some(log) = log {
                if abspath(&log).starts_with(&inside) && pyos::isfile(&log) {
                    let kept = mkdtemp("oncemore-log-")
                        .and_then(|keep| {
                            let dest = join(&keep, &basename(&log));
                            pyos::copy(&log, &dest, false).map(|_| dest)
                        });
                    if let Json::Obj(items) = &mut extra {
                        for (k, d) in items.iter_mut() {
                            if k == "details" {
                                if let Json::Obj(d) = d {
                                    match &kept {
                                        Ok(dest) => json::set(d, "log", s(dest)),
                                        Err(_) => d.retain(|(k, _)| k != "log"),
                                    }
                                }
                            }
                        }
                    }
                    err.message = format!("{msg}\0\0{}", json::dumps(&extra));
                }
            }
        }
    }
    pyos::rmtree(path);
}

/// build_web(project, out_dir, reporter, fast, keep_work): the web
/// version made in `.<name>.part` beside out_dir, which takes its place
/// when it is complete (DECISIONS §188).
#[allow(clippy::too_many_arguments)]
pub fn build_web(
    e: &mut Encoder,
    p: &Project,
    out_dir: &str,
    rep: &mut dyn Reporter,
    ins: &mut dyn Inspect,
    menus: &mut dyn Menus,
    player_dir: &str,
    fast: bool,
    keep_work: bool,
) -> Result<Json> {
    crate::writes::output(out_dir, "web", Some(p), &[], "")?;
    e.t.require(&["ffmpeg", "ffprobe"], !p.menus.is_empty(), false, "auto")?;
    let out_dir = abspath(out_dir);
    let (parent, base) = (dirname(&out_dir), basename(&out_dir));
    let stage = join(&parent, &format!(".{base}.part"));
    pyos::rmtree(&stage);
    let res = match build_stage(e, p, &stage, rep, ins, menus, player_dir, fast, keep_work) {
        Ok(r) => r,
        Err(err) if err.kind == "Cancelled" => {
            pyos::rmtree(&stage);
            return Err(err);
        }
        Err(mut err) => {
            if !keep_work {
                remove_on_failure(&mut |d| e.t.host.mkdtemp(d), &stage, &mut err);
            }
            return Err(err);
        }
    };
    let old = join(&parent, &format!(".{base}.old"));
    pyos::rmtree(&old);
    if pyos::exists(&out_dir) {
        pyos::replace(&out_dir, &old)?;
    }
    pyos::replace(&stage, &out_dir)?;
    pyos::rmtree(&old);
    Ok(with(&res, vec![("web", s(&out_dir)), ("index", s(&join(&out_dir, "index.html")))]))
}

fn dur_text1(d: &Json) -> Result<String> {
    if matches!(d, Json::Null) {
        return raise("TypeError", "unsupported format string passed to NoneType.__format__");
    }
    Ok(py::fixed(num(d), 1))
}

/// round(x, 3) of a duration (an int stays an int)
fn round3(d: &Json) -> Json {
    match d {
        Json::Int(_) => d.clone(),
        other => Json::Float(py::round_to(num(other), 3)),
    }
}

fn write_text(path: &str, text: &str) -> Result<()> {
    pyos::write(path, text.as_bytes())
}

fn walk_size(root: &str) -> i64 {
    pyos::walk_files(root).iter().map(|f| pyos::getsize(f).unwrap_or(0)).sum()
}

fn cues_of(plan: &Json, tid: &str, j: usize) -> Result<Vec<Cue>> {
    let list = plan.get("_cues").and_then(|c| c.as_arr()).cloned().unwrap_or_default();
    for x in list {
        let x = x.as_arr().cloned().unwrap_or_default();
        if x.first().and_then(|v| v.as_str()) == Some(tid) && x.get(1).is_some_and(|v| py_eq(v, &Json::Int(j as i64))) {
            return Ok(x.get(2).and_then(|c| c.as_arr()).map_or(vec![], |c| c.iter().map(Cue::from_json).collect()));
        }
    }
    raise("KeyError", format!("({}, {j})", py::repr_str(tid)))
}

fn probe_or(e: &mut Encoder, probes: &Json, path: &str) -> Result<Json> {
    match probes.get(path) {
        Some(x) if x.truthy() => Ok(x.clone()),
        _ => e.probe(path),
    }
}

#[allow(clippy::too_many_arguments)]
fn build_stage(
    e: &mut Encoder,
    p: &Project,
    out_dir: &str,
    rep: &mut dyn Reporter,
    ins: &mut dyn Inspect,
    menus: &mut dyn Menus,
    player_dir: &str,
    fast: bool,
    keep_work: bool,
) -> Result<Json> {
    let work = join(out_dir, ".work");
    for d in ["menus", "titles", ".work/logs"] {
        pyos::makedirs(&join(out_dir, d), true)?;
    }
    rep.step("probe", "Checking sources", None);
    let (infos, plan) = ins.inspect(p)?;
    let mut warnings: Vec<String> = p.warnings.clone();
    warnings.extend(plan.get("warnings").and_then(|w| w.as_arr()).map_or(vec![], |w| w.iter().map(|x| x.to_str()).collect()));
    for w in warnings {
        rep.warn(&w);
    }
    let probes = plan.get("_probes").cloned().unwrap_or(Json::Obj(vec![]));
    let mut weights = vec![];
    for t in &p.titles {
        let d = get(get(&infos, &t.id)?, "duration")?;
        let k = 1 + t.angles.len() as i64;
        weights.push((t.id.clone(), if let Json::Int(x) = d { Json::Int(x * k) } else { Json::Float(num(d) * k as f64) }));
    }
    rep.work("encode", Json::Obj(weights));
    let wd = WebDisc::of(&p.disc);
    let (mut titles, mut chapters) = (vec![], vec![]);
    for t in &p.titles {
        let info = get(&infos, &t.id)?.clone();
        let duration = get(&info, "duration")?.clone();
        rep.step("encode", &format!("Encoding title '{}' for the web ({}s)", t.id, dur_text1(&duration)?), Some(&t.id));
        let et = etitle(t);
        {
            let tid = t.id.clone();
            let mut on = |f: f64| rep.progress("encode", f, &tid);
            encode_title(
                e,
                &et,
                t.aspect.as_deref(),
                &t.web_quality,
                &info,
                &wd,
                &join(&join(out_dir, "titles"), &format!("{}.mp4", t.id)),
                &work,
                fast,
                &probes,
                Some(&mut on),
            )?;
        }
        let src = format!("titles/{}.mp4", t.id);
        let mut entry = vec![
            ("src".to_string(), s(&src)),
            ("duration".to_string(), round3(&duration)),
            ("subtitles".to_string(), Json::Arr(vec![])),
        ];
        if !crate::contract::as_1_6() && t.name.truthy() {
            entry.push(("name".to_string(), t.name.clone()));
        }
        let mut angles = vec![];
        if !t.angles.is_empty() {
            angles.push(s(&src));
        }
        for (i, path) in t.angles.iter().enumerate() {
            let k = i + 2;
            let path = path.clone().unwrap_or_default();
            let name = format!("titles/{}.angle{k}.mp4", t.id);
            rep.step("encode", &format!("Encoding angle {k} of title '{}' for the web", t.id), Some(&t.id));
            let mut et2 = et.clone();
            et2.source = path.clone();
            et2.look = t.angle_look(i);
            let ainfo = with(&probe_or(e, &probes, &path)?, vec![("duration", duration.clone())]);
            encode_title(e, &et2, t.aspect.as_deref(), &t.web_quality, &ainfo, &wd, &join(out_dir, &name), &work, fast, &probes, None)?;
            angles.push(s(&name));
        }
        if !t.angles.is_empty() {
            entry.push(("angles".into(), Json::Arr(angles)));
        }
        let mut ch: Vec<f64> = t.chapters.iter().copied().filter(|c| *c < num(&duration)).collect();
        if ch.is_empty() {
            ch = vec![0.0];
        }
        write_text(
            &join(&join(out_dir, "titles"), &format!("{}.chapters.vtt", t.id)),
            &chapters_vtt(&ch, &t.chapter_names, num(&duration)),
        )?;
        chapters.push((t.id.clone(), ch));
        entry.push(("chapters_vtt".into(), s(&format!("titles/{}.chapters.vtt", t.id))));
        let mut subs = vec![];
        for (j, sub) in t.subtitles.iter().enumerate() {
            let cues = cues_of(&plan, &t.id, j)?;
            if cues.iter().any(|c| c.image.as_deref().is_some_and(|x| !x.is_empty())) {
                rep.warn(&format!(
                    "title {} subtitles[{j}]: picture subtitles are left out of the web version",
                    py::repr_str(&t.id)
                ));
            }
            let name = format!("titles/{}.sub{}.vtt", t.id, j + 1);
            let mut look = Vec::new();
            let vtt = if crate::contract::as_1_6() {
                to_vtt(&cues, &sub.position)
            } else {
                let style = crate::buildflow::track_style(p, &sub.style, 1.0)?;
                let height = if p.disc.standard == "PAL" { 576.0 } else { 480.0 };
                let size = num(get(&style, "size")?);
                let margin = num(get(&style, "margin")?);
                let align = style.get("align").and_then(Json::as_str);
                let color = sub.color.as_str().or_else(|| style.get("color").and_then(Json::as_str));
                let edge = style.get("outline").and_then(Json::as_str).unwrap_or("#000000");
                let width = num(get(&style, "outline_width")?);
                // Leave ordinary browser captions alone when there is no custom look.
                if let Some(c) = color.filter(|c| !c.eq_ignore_ascii_case("#FFFFFF")) {
                    look.push(("color".into(), s(c)));
                }
                if size != height / 16.0 {
                    look.push(("size".into(), Json::Float(size / height)));
                }
                if width != 3.0 || edge != "#000000" {
                    look.push(("outline".into(), s(edge)));
                    look.push(("width".into(), Json::Float(width / height)));
                }
                let bottom = (margin != (height * 0.075_f64).round())
                    .then_some((margin * 100.0 / height, size * 125.0 / height));
                let (a, b) = aspect_parts(t.aspect.as_deref().unwrap_or(&wd.aspect))?;
                let side = margin.max(width) * 100.0 * b as f64 / (height * a as f64);
                styled_vtt(&cues, &sub.position, align, bottom, side.min(100.0))
            };
            write_text(&join(out_dir, &name), &vtt)?;
            let lang = if sub.lang.truthy() { sub.lang.clone() } else { s("") };
            let mut fields = vec![("src".into(), s(&name)), ("lang".into(), lang), ("default".into(), Json::Bool(sub.default))];
            if !crate::contract::as_1_6() {
                fields.push(("forced".into(), Json::Bool(sub.forced)));
                if !look.is_empty() {
                    fields.push(("look".into(), Json::Obj(look)));
                }
            }
            subs.push(Json::Obj(fields));
        }
        json::set(&mut entry, "subtitles", Json::Arr(subs));
        titles.push((t.id.clone(), Json::Obj(entry)));
        if !t.buttons.is_empty() {
            rep.warn(&format!(
                "title {}: its buttons over the picture are left out of the web version (it plays without them)",
                py::repr_str(&t.id)
            ));
        }
    }
    if p.titles.first().map_or(0, |t| t.audio_tracks.len()) > 1 || p.titles.iter().any(|t| t.audio_tracks.len() > 1) {
        rep.warn("the web version has the first sound track of each title only");
    }
    let mut ms = vec![];
    if !p.menus.is_empty() {
        menus.start(&work, out_dir, &plan.get("font").cloned().unwrap_or(Json::Null), fast)?;
        for m in &p.menus {
            rep.step("menu", &format!("Rendering menu '{}' for the web", m.id), Some(&m.id));
            ms.push((m.id.clone(), menus.render(m)?));
        }
    }
    for (i, path) in transition_paths(p).iter().enumerate() {
        pyos::makedirs(&join(out_dir, "transitions"), true)?;
        rep.step("menu", &format!("Encoding transition {} for the web", basename(path)), None);
        let info = probe_or(e, &probes, path)?;
        encode_clip(e, path, &info, &wd, &join(&join(out_dir, "transitions"), &format!("{}.mp4", i + 1)), &work, fast)?;
    }
    let data = disc_data(p, &Json::Obj(titles), &Json::Obj(ms), &chapters)?;
    write_text(&join(out_dir, "disc.js"), &format!("window.DISC = {};\n", crate::settings::dump_indent(&data, 1, false)))?;
    for name in PLAYER_FILES {
        pyos::copy(&join(player_dir, name), &join(out_dir, name), false)?;
    }
    let index = join(out_dir, "index.html");
    let page = std::fs::read_to_string(&index).map_err(|err| crate::pypath::os_error(&err, &index))?;
    let page = page.replacen("<title>Disc</title>", &format!("<title>{}</title>", html_escape(&disc_title(&p.disc))), 1);
    write_text(&index, &page)?;
    if !keep_work {
        pyos::rmtree(&work);
    }
    let size = walk_size(out_dir);
    Ok(Json::Obj(vec![
        ("web".into(), s(out_dir)),
        ("index".into(), s(&index)),
        ("bytes".into(), Json::Int(size)),
        ("titles".into(), Json::Int(p.titles.len() as i64)),
        ("menus".into(), Json::Int(p.menus.len() as i64)),
    ]))
}

/// html.escape(text)
pub fn html_escape(text: &str) -> String {
    text.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;").replace('\'', "&#x27;")
}

// -- one MP4 to share (DECISIONS §200) ----------------------------------------------

/// _meta_text(s)
pub fn meta_text(v: &Json) -> String {
    let mut out = v.to_str().replace('\\', "\\\\");
    for c in ["=", ";", "#"] {
        out = out.replace(c, &format!("\\{c}"));
    }
    out.replace('\n', " ")
}

/// ffmetadata(chapters, title): each chapter (start, end, name)
pub fn ffmetadata(chapters: &[(f64, f64, Json)], title: &Json) -> String {
    let mut out = vec![";FFMETADATA1".to_string()];
    if title.truthy() {
        out.push(format!("title={}", meta_text(title)));
    }
    for (start, end, name) in chapters {
        out.extend([
            String::new(),
            "[CHAPTER]".into(),
            "TIMEBASE=1/1000".into(),
            format!("START={}", py::round_i(start * 1000.0)),
            format!("END={}", py::round_i(end * 1000.0)),
            format!("title={}", meta_text(name)),
        ]);
    }
    out.join("\n") + "\n"
}

/// title_chapters(title, duration, offset, joined)
pub fn title_chapters(t: &Title, duration: f64, offset: f64, joined: bool) -> Vec<(f64, f64, Json)> {
    let mut starts: Vec<f64> = t.chapters.iter().copied().filter(|c| *c < duration).collect();
    if starts.is_empty() {
        starts = vec![0.0];
    }
    let mut ends = starts[1..].to_vec();
    ends.push(duration);
    let mut out = vec![];
    for (i, (a, b)) in starts.iter().zip(ends.iter()).enumerate() {
        let k = i + 1;
        let own = t.chapter_names.get(i).cloned().unwrap_or(Json::Null);
        let name = if own.truthy() {
            own
        } else if joined {
            if k == 1 {
                t.name.clone()
            } else {
                s(&format!("{} {k}", t.name.to_str()))
            }
        } else {
            s(&format!("Chapter {k}"))
        };
        out.push((offset + a, offset + b, name));
    }
    out
}

fn with_chapters(e: &mut Encoder, src: &str, meta: &str, out: &str, work: &str, what: &str) -> Result<()> {
    let tmp = format!("{out}.part.mp4");
    let args = strs(&[
        "-i", src, "-f", "ffmetadata", "-i", meta, "-map", "0", "-map_metadata", "1", "-map_chapters", "1", "-c", "copy",
        "-movflags", "+faststart", &tmp,
    ]);
    let r = e.run_ffmpeg(&args, 0.0, &join(&join(work, "logs"), &format!("{}-chapters.log", basename(out))), None, Some(work), what, None);
    if r.is_err() && pyos::exists(&tmp) {
        // (failed or stopped: no half of it beside the finished ones; §518)
        pyos::remove(&tmp)?;
    }
    r?;
    pyos::replace(&tmp, out)
}

/// Output choices for a single joined file, never part of the saved disc.
#[derive(Clone, Default)]
pub struct JoinFormat {
    angles: Vec<(String, usize)>,
    pub size: Option<(i64, i64)>,
    pub rate: Option<&'static str>,
}

impl JoinFormat {
    pub fn from_choices(opts: &Json) -> Result<Self> {
        let size = match opts.get("join_height") {
            None => None,
            Some(Json::Int(480)) => Some((854, 480)),
            Some(Json::Int(720)) => Some((1280, 720)),
            Some(Json::Int(1080)) => Some((1920, 1080)),
            _ => return raise("ValueError", "choose a joined MP4 height of 480, 720 or 1080"),
        };
        let rate = match opts.get("join_rate") {
            None => None,
            Some(v) => Some(["24000/1001", "25", "30000/1001"].into_iter().find(|r| Some(*r) == v.as_str())
                .ok_or_else(|| PyErr { kind: "ValueError".into(), message: "choose a joined MP4 rate of 23.976, 25 or 29.97".into() })?),
        };
        let mut angles = vec![];
        if let Some(Json::Obj(items)) = opts.get("angles") {
            for (id, item) in items {
                let Some(Json::Int(n)) = item.get("index") else { return raise("ValueError", "expected an angle number") };
                if *n < 1 || *n > 8 { return raise("ValueError", "choose a valid MP4 angle"); }
                angles.push((id.clone(), *n as usize - 1));
            }
        }
        Ok(Self { size, rate, angles })
    }
}

/// export_mp4(project, out, reporter, joined, title_ids, fast, keep_work)
#[allow(clippy::too_many_arguments)]
pub fn export_mp4(
    e: &mut Encoder,
    p: &Project,
    out: &str,
    rep: &mut dyn Reporter,
    ins: &mut dyn Inspect,
    joined: bool,
    title_ids: &[String],
    fast: bool,
    keep_work: bool,
) -> Result<Json> {
    export_with_format(e, p, out, rep, ins, joined, title_ids, fast, keep_work, JoinFormat::default())
}

#[allow(clippy::too_many_arguments)]
pub fn export_with_format(
    e: &mut Encoder,
    p: &Project,
    out: &str,
    rep: &mut dyn Reporter,
    ins: &mut dyn Inspect,
    joined: bool,
    title_ids: &[String],
    fast: bool,
    keep_work: bool,
    format: JoinFormat,
) -> Result<Json> {
    e.t.require(&["ffmpeg", "ffprobe"], false, false, "auto")?;
    let mut out = out.to_string();
    if joined {
        crate::writes::output(&out, "file", None, &[], &format!("{}.mp4", crate::buildqueue::output_name(&p.disc)))?;
        if splitext(&out).1.is_empty() {
            out += ".mp4";
        }
    }
    let ids: Vec<String> = if title_ids.is_empty() { p.titles.iter().map(|t| t.id.clone()).collect() } else { title_ids.to_vec() };
    if let Some(m) = ids.iter().find(|i| p.title(i).is_none()) {
        return oncemore(
            "OncemoreError",
            format!("no title {} in the project", py::repr_str(m)),
            vec![("code", s("no_such_title")), ("params", Json::Obj(vec![("title".into(), s(m))]))],
        );
    }
    let titles: Vec<&Title> = ids.iter().map(|i| p.title(i).unwrap()).collect();
    let takes: Vec<String> = if joined { vec![] } else { ids.iter().map(|i| format!("{i}.mp4")).collect() };
    crate::writes::output(&out, if joined { "file" } else { "folder" }, Some(p), &takes, "")?;
    let out = abspath(&out);
    let folder = if joined { dirname(&out) } else { out.clone() };
    pyos::makedirs(&folder, true)?;
    let work = join(&folder, &format!(".{}.work", basename(&out)));
    pyos::makedirs(&join(&work, "logs"), true)?;
    let r = export_steps(e, p, &out, rep, ins, joined, &titles, fast, &work, format);
    let files = match r {
        Ok(f) => f,
        Err(mut err) => {
            if err.kind == "Cancelled" {
                pyos::rmtree(&work);
            } else if !keep_work {
                // (as a disc's: a full disk would stay full of what nobody sees; §514)
                remove_on_failure(&mut |d| e.t.host.mkdtemp(d), &work, &mut err);
            }
            return Err(err);
        }
    };
    if !keep_work {
        pyos::rmtree(&work);
    }
    let mut bytes = 0;
    for f in &files {
        bytes += pyos::getsize(f)?;
    }
    Ok(Json::Obj(vec![
        ("mp4".into(), s(&out)),
        ("files".into(), Json::Arr(files.iter().map(|f| s(f)).collect())),
        ("titles".into(), Json::Int(titles.len() as i64)),
        ("joined".into(), Json::Bool(joined)),
        ("bytes".into(), Json::Int(bytes)),
    ]))
}

#[allow(clippy::too_many_arguments)]
fn export_steps(
    e: &mut Encoder,
    p: &Project,
    out: &str,
    rep: &mut dyn Reporter,
    ins: &mut dyn Inspect,
    joined: bool,
    titles: &[&Title],
    fast: bool,
    work: &str,
    format: JoinFormat,
) -> Result<Vec<String>> {
    rep.step("probe", "Checking sources", None);
    let (infos, plan) = ins.inspect(p)?;
    let mut warnings: Vec<String> = p.warnings.clone();
    warnings.extend(plan.get("warnings").and_then(|w| w.as_arr()).map_or(vec![], |w| w.iter().map(|x| x.to_str()).collect()));
    for w in warnings {
        rep.warn(&w);
    }
    let probes = plan.get("_probes").cloned().unwrap_or(Json::Obj(vec![]));
    let mut weights = vec![];
    for t in titles {
        weights.push((t.id.clone(), get(get(&infos, &t.id)?, "duration")?.clone()));
    }
    rep.work("encode", Json::Obj(weights));
    let wd = WebDisc::of(&p.disc);
    let mut parts: Vec<(&Title, String, Json)> = vec![];
    for t in titles {
        let info = get(&infos, &t.id)?.clone();
        let duration = get(&info, "duration")?.clone();
        rep.step("encode", &format!("Encoding title '{}' as MP4 ({}s)", t.id, dur_text1(&duration)?), Some(&t.id));
        let part = join(work, &format!("{}.mp4", t.id));
        {
            let tid = t.id.clone();
            let mut on = |f: f64| rep.progress("encode", f, &tid);
            // Change the picture at the same point as the Web angle encoder.
            // Keep the original title duration and the selected sound track.
            let mut et = etitle(t);
            let mut picture = info;
            if let Some((_, i)) = format.angles.iter().find(|(id, _)| id == &t.id) {
                let Some(Some(path)) = t.angles.get(*i) else {
                    return raise("ValueError", format!("{}: choose the MP4 angle again", t.id));
                };
                et.source = path.clone();
                et.look = t.angle_look(*i);
                picture = with(&probe_or(e, &probes, path)?, vec![("duration", duration)]);
            }
            encode_title(e, &et, t.aspect.as_deref(), &t.web_quality, &picture, &wd, &part, work, fast, &probes, Some(&mut on))?;
        }
        let pinfo = e.probe(&part)?;
        parts.push((t, part, pinfo));
    }
    if p.titles.first().map_or(0, |t| t.audio_tracks.len()) > 1 || titles.iter().any(|t| t.audio_tracks.len() > 1) {
        rep.warn("an MP4 has the first sound track of each title only");
    }
    rep.step("mux", "Writing the chapters", None);
    let mut files = vec![];
    if !joined {
        for (t, part, pinfo) in &parts {
            let meta = join(work, &format!("{}.ffmeta", t.id));
            let d = duration_of(pinfo)?;
            write_text(&meta, &ffmetadata(&title_chapters(t, d, 0.0, false), &t.name))?;
            let dest = join(out, &format!("{}.mp4", t.id));
            with_chapters(e, part, &meta, &dest, work, &format!("ffmpeg (chapters of title {})", t.id))?;
            files.push(dest);
        }
    } else {
        let (mut chapters, mut at) = (vec![], 0.0);
        for (t, _, pinfo) in &parts {
            let d = duration_of(pinfo)?;
            chapters.extend(title_chapters(t, d, at, true));
            at += d;
        }
        let whole = join(work, "joined.mp4");
        join_parts(e, &parts, &whole, work, &wd, fast, at, format)?;
        let meta = join(work, "joined.ffmeta");
        let name = match &p.disc.name {
            Some(n) if !n.is_empty() => s(n),
            _ => s(&p.disc.label),
        };
        write_text(&meta, &ffmetadata(&chapters, &name))?;
        with_chapters(e, &whole, &meta, out, work, "ffmpeg (chapters)")?;
        files.push(out.to_string());
    }
    Ok(files)
}

fn duration_of(pinfo: &Json) -> Result<f64> {
    match get(pinfo, "duration")? {
        Json::Null => raise("TypeError", "'<' not supported between instances of 'float' and 'NoneType'"),
        d => Ok(num(d)),
    }
}

/// round(float(p.get("fps") or 0), 3)
fn fps3(p: &Json) -> f64 {
    match p.get("fps") {
        Some(f) if f.truthy() => py::round_to(num(f), 3),
        _ => 0.0,
    }
}

fn same_shape(a: &Json, b: &Json) -> bool {
    let g = |p: &Json, k: &str| p.get(k).cloned().unwrap_or(Json::Null);
    py_eq(&g(a, "width"), &g(b, "width"))
        && py_eq(&g(a, "height"), &g(b, "height"))
        && fps3(a) == fps3(b)
        && py_eq(&g(a, "audio_rate"), &g(b, "audio_rate"))
}

/// _join(parts, out, work, disc, fast, total)
#[allow(clippy::too_many_arguments)]
fn join_parts(e: &mut Encoder, parts: &[(&Title, String, Json)], out: &str, work: &str, disc: &WebDisc, fast: bool, total: f64, format: JoinFormat) -> Result<()> {
    let first = &parts[0].2;
    let log = join(&join(work, "logs"), "join.log");
    if format.size.is_none() && format.rate.is_none() && parts.iter().all(|(_, _, p)| same_shape(p, first)) {
        let lst = join(work, "join.txt");
        let mut text = String::new();
        for (_, part, _) in parts {
            text += &format!("file '{}'\n", part.replace('\'', "'\\''"));
        }
        write_text(&lst, &text)?;
        let args = strs(&["-f", "concat", "-safe", "0", "-i", &lst, "-map", "0", "-c", "copy", out]);
        return e.run_ffmpeg(&args, total, &log, None, Some(work), "ffmpeg (joining the titles)", None);
    }
    let (w, h) = match format.size {
        Some((w, h)) => (w.to_string(), h.to_string()),
        None => (get(first, "width")?.to_str(), get(first, "height")?.to_str()),
    };
    let fps = first.get("fps").filter(|f| f.truthy()).cloned().unwrap_or(Json::Int(25));
    let rate = match &fps {
        Json::Float(x) => py::fixed(*x, 3),
        other => match encode::frac_parts(other) {
            Some((n, 1)) => n.to_string(),
            Some((n, d)) => format!("{n}/{d}"),
            None => other.to_str(),
        },
    };
    let rate = format.rate.unwrap_or(&rate);
    let (mut inputs, mut chains, mut pieces) = (vec![], vec![], String::new());
    for (k, (_, part, _)) in parts.iter().enumerate() {
        inputs.extend(["-i".to_string(), part.clone()]);
        chains.push(format!(
            "[{k}:v:0]scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={rate}[v{k}]"
        ));
        chains.push(format!("[{k}:a:0]aresample=48000[a{k}]"));
        pieces += &format!("[v{k}][a{k}]");
    }
    // concat advances to the end of the longer stream (often AAC).
    // Quantise the whole video too so a seam cannot hold for two frames.
    // Whichever title comes last, use the same total as the chapter
    // clock. A final partial frame may otherwise vanish in rate conversion.
    let tail = if crate::contract::as_1_6() {
        "[v][a]".to_string()
    } else {
        format!("[joined][a];[joined]fps={rate},tpad=stop_mode=clone:stop=2,trim=duration={total:.6}[v]")
    };
    let graph = format!("{};{pieces}concat=n={}:v=1:a=1{tail}", chains.join(";"), parts.len());
    let mut args = inputs;
    args.extend(strs(&["-filter_complex", &graph, "-map", "[v]", "-map", "[a]"]));
    args.extend(video_args(fast, &disc.web_quality));
    args.extend(audio_args(disc));
    args.push(out.to_string());
    e.run_ffmpeg(&args, total, &log, None, Some(work), "ffmpeg (joining the titles)", None)
}
