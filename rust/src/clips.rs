//! oncemore.clips's calculations (DECISIONS §409): the clips' lengths in
//! whole frames, the chapter at each clip, the thumbnails' times, the cache
//! keys of the joined preview, and the check of recordings joined into one
//! title. `probe(path)` is encode.probe (ffprobe), given by the caller; the
//! preview itself (render_preview, an ffmpeg run of encode.clip_graph) is
//! left out.

use crate::errors::{raise, value_error, Result};
use crate::json::{self, Json};
use crate::model::{Clip, Project, Title};
use crate::py::{self, Num};
use crate::pypath::{abspath, basename, join};
use crate::sha256::Sha256;

pub const CACHE_VERSION: i64 = 1;
pub const FILM_FPS: (i64, i64) = (24000, 1001);
pub const CACHE_NAME: &str = ".oncemore-cache";

/// encode.probe as the caller answers it: the probe's dict
pub type Probe<'a> = &'a mut dyn FnMut(&Json) -> Result<Json>;

/// project.title_fps: 23.976 for soft pulldown, else the disc's
pub fn title_fps(mode: Option<&str>, p: &Project) -> (i64, i64) {
    if mode == Some("pulldown") {
        FILM_FPS
    } else {
        p.disc.fps()
    }
}

fn source(c: &Clip) -> Json {
    c.source.as_deref().map_or(Json::Null, Json::str)
}

fn ceil_int(x: f64) -> Result<f64> {
    if x.is_nan() {
        return value_error("cannot convert float NaN to integer");
    }
    if x.is_infinite() {
        return raise("OverflowError", "cannot convert float infinity to integer");
    }
    Ok(x.ceil() + 0.0)
}

/// resolve(title, disc, probe): every clip's length from its file, in whole
/// frames of the title; the total.
pub fn resolve(t: &mut Title, fps: (i64, i64), probe: Probe) -> Result<f64> {
    let (num, den) = (fps.0 as f64, fps.1 as f64);
    let mut total = 0.0;
    for c in t.clips.iter_mut() {
        let length = match c.hold {
            Some(h) => h,
            None => {
                let info = probe(&source(c))?;
                let d = info.get("duration").cloned().unwrap_or(Json::Null);
                let dur = if d.truthy() { d.f() } else { 0.0 };
                let end = match c.end {
                    Some(e) => py::min2(e, dur),
                    None => dur,
                };
                py::max2(0.0, end - c.start)
            }
        };
        let frames = ceil_int(length * num / den - 1e-6)?;
        let d = frames * den / num;
        c.duration = Some(d);
        total += d;
    }
    Ok(total)
}

/// project.retime_thumbs(project, title, end)
pub fn retime_thumbs(p: &mut Project, ti: usize, end: Option<Num>) -> Result<()> {
    let id = p.titles[ti].id.clone();
    let chapters: Vec<Num> = p.titles[ti].chapters.iter().map(|c| Num::Float(*c)).collect();
    for m in p.menus.iter_mut() {
        for b in m.buttons.iter_mut() {
            if let Some(th) = b.thumb.as_mut() {
                if th.title_id == id {
                    if let Some(k) = th.chapter {
                        if k < chapters.len() as i64 {
                            th.time = crate::project::thumb_time(&chapters, k, Num::Float(th.offset), end)?.f();
                        }
                    }
                }
            }
        }
    }
    Ok(())
}

/// apply(project, title, probe): resolve() and, unless the title gives its
/// own, a chapter at every clip; the title's length.
pub fn apply(p: &mut Project, ti: usize, mode: Option<&str>, probe: Probe) -> Result<f64> {
    let fps = p.titles[ti].uhd.as_ref().map_or_else(|| title_fps(mode, p), |m| m.rate);
    let total = resolve(&mut p.titles[ti], fps, probe)?;
    let t = &mut p.titles[ti];
    if t.clip_chapters {
        let durations: Vec<Json> = t.clips.iter().map(|c| c.duration.map_or(Json::Null, Json::Float)).collect();
        let mut starts: Vec<f64> = vec![];
        for s in crate::project::clip_starts(&durations) {
            if s < total && starts.last().is_none_or(|l| s > *l) {
                starts.push(s);
            }
        }
        t.chapters = if starts.is_empty() { vec![0.0] } else { starts };
        t.chapter_names = vec![Json::Null; t.chapters.len()];
        t.chapter_posters = vec![None; t.chapters.len()];
    }
    retime_thumbs(p, ti, Some(Num::Float(total)))?;
    Ok(total)
}

/// apply_all(project, probe)
pub fn apply_all(p: &mut Project, modes: &dyn Fn(&str) -> Option<String>, probe: Probe) -> Result<()> {
    for ti in 0..p.titles.len() {
        if !p.titles[ti].clips.is_empty() {
            let mode = modes(&p.titles[ti].id);
            apply(p, ti, mode.as_deref(), probe)?;
        }
    }
    Ok(())
}

/// thumbnail_times(project, probe): clips measured, and the last chapter
/// of a recording ending with it. `is_file` is os.path.isfile.
pub fn thumbnail_times(
    p: &mut Project,
    modes: &dyn Fn(&str) -> Option<String>,
    is_file: &dyn Fn(&str) -> bool,
    probe: Probe,
) -> Result<()> {
    for ti in 0..p.titles.len() {
        let t = &p.titles[ti];
        if !t.clips.is_empty() {
            let mode = modes(&t.id);
            apply(p, ti, mode.as_deref(), probe)?;
        } else if t.slideshow.is_none() && t.source.as_deref().is_some_and(|s| !s.is_empty() && is_file(s)) {
            let src = Json::str(t.source.as_deref().unwrap_or(""));
            let end = match probe(&src) {
                Ok(info) => info.get("duration").cloned().unwrap_or(Json::Null),
                Err(_) => continue,
            };
            if end.truthy() {
                let end = match end {
                    Json::Int(i) => Num::Int(i),
                    other => Num::Float(other.f()),
                };
                retime_thumbs(p, ti, Some(end))?;
            }
        }
    }
    Ok(())
}

/// _sig(path): [path, size, whole seconds of its time], or nulls
pub fn sig(path: &Json) -> Result<Json> {
    let Json::Str(p) = path else {
        return raise(
            "TypeError",
            format!("stat: path should be string, bytes, os.PathLike or integer, not {}", path.class()),
        );
    };
    Ok(match std::fs::metadata(p) {
        Ok(m) => {
            use std::os::unix::fs::MetadataExt;
            let secs = m.mtime() as f64 + m.mtime_nsec() as f64 / 1e9;
            Json::Arr(vec![path.clone(), Json::Int(m.len() as i64), Json::Int(secs.trunc() as i64)])
        }
        Err(_) => Json::Arr(vec![path.clone(), Json::Null, Json::Null]),
    })
}

/// clip_key(c, sig)
pub fn clip_key(c: &Clip, sig: Json) -> Json {
    let opt = |x: Option<f64>| x.map_or(Json::Null, Json::Float);
    let mut out = vec![sig, Json::Float(c.start), opt(c.end)];
    if c.hold.is_some() {
        out.push(opt(c.hold));
        out.push(if c.fit.truthy() { c.fit.clone() } else { Json::str("fit") });
    }
    if c.transition != Json::str("cut") {
        out.push(c.transition.clone());
        out.push(Json::Float(c.transition_duration));
    }
    Json::Arr(out)
}

/// picture_key(title): its own fit and background colour
pub fn picture_key(t: &Title) -> Vec<(String, Json)> {
    let mut out = vec![];
    if t.fit != Json::str("fit") {
        out.push(("fit".to_string(), t.fit.clone()));
        out.push(("own_fits".to_string(), Json::Arr(t.clips.iter().map(|c| c.fit.clone()).collect())));
    }
    if t.background_color.truthy() {
        out.push(("background_color".to_string(), t.background_color.clone()));
    }
    out
}

/// settings.cache_dir(base_dir), with the chosen cache folder `root`
pub fn cache_dir(base_dir: &str, root: Option<&str>) -> String {
    let Some(root) = root.filter(|r| !r.is_empty()) else {
        return join(base_dir, CACHE_NAME);
    };
    let full = abspath(base_dir);
    let mut name = String::new();
    let mut run = false;
    for ch in basename(&full).chars() {
        if ch.is_ascii_alphanumeric() || matches!(ch, '.' | '_' | '-') {
            name.push(ch);
            run = false;
        } else if !run {
            name.push('_');
            run = true;
        }
    }
    let name = name.trim_matches(|c| c == '.' || c == '_');
    let name: String = if name.is_empty() { "project".into() } else { name.chars().take(40).collect() };
    let mut h = Sha256::new();
    h.update(full.as_bytes());
    join(root, &format!("{name}-{}", &h.hex()[..10]))
}

/// preview_path(base_dir, title, disc)
pub fn preview_path(p: &Project, t: &Title, mode: Option<&str>, cache: Option<&str>) -> Result<String> {
    let keys: Result<Vec<Json>> = t.clips.iter().map(|c| Ok(clip_key(c, sig(&source(c))?))).collect();
    let (num, den) = p.disc.fps();
    let mut key = vec![
        ("v".to_string(), Json::Int(CACHE_VERSION)),
        ("clips".to_string(), Json::Arr(keys?)),
        (
            "disc".to_string(),
            Json::Arr(vec![
                Json::str(&p.disc.standard),
                t.aspect.as_deref().map_or(Json::Null, Json::str),
                Json::Int(p.disc.width()),
                Json::Int(p.disc.height()),
                Json::Arr(vec![Json::Int(num), Json::Int(den)]),
            ]),
        ),
        ("mode".to_string(), mode.map_or(Json::Null, Json::str)),
    ];
    for (k, v) in picture_key(t) {
        match key.iter_mut().find(|(x, _)| *x == k) {
            Some(e) => e.1 = v,
            None => key.push((k, v)),
        }
    }
    let text = json::dumps_with(&Json::Obj(key), true, true);
    let mut h = Sha256::new();
    h.update(text.as_bytes());
    let name = format!("{}.mkv", &h.hex()[..24]);
    Ok(join(&join(&cache_dir(&p.base_dir, cache), "clips"), &name))
}

fn int_part(text: &str) -> Option<f64> {
    match py::int_of(text).ok()? {
        Json::Int(i) => Some(i as f64),
        Json::Big(b) => b.parse::<f64>().ok(),
        _ => None,
    }
}

/// _rate(info): the frame rate as a number to 3 places, or None
pub fn rate(info: &Json) -> Option<f64> {
    let fps = info.get("fps").cloned().unwrap_or(Json::Null);
    let v = match &fps {
        Json::Str(s) if s.contains('/') => {
            let parts: Vec<&str> = s.split('/').collect();
            if parts.len() != 2 {
                return None;
            }
            let (a, b) = (int_part(parts[0])?, int_part(parts[1])?);
            if b == 0.0 {
                return None;
            }
            Json::Float(a / b)
        }
        other => other.clone(),
    };
    if !v.truthy() {
        return None;
    }
    let x = match &v {
        Json::Str(s) => py::float_of(s).ok()?,
        Json::Int(_) | Json::Float(_) | Json::Bool(_) | Json::Big(_) => v.f(),
        _ => return None,
    };
    Some(py::round_to(x, 3))
}

/// join_check(paths, probe): {"clips", "notes", "ok"}
pub fn join_check(paths: &Json, probe: Probe) -> Result<Json> {
    let paths = match paths {
        Json::Arr(p) if p.len() >= 2 => p,
        _ => return value_error("choose two recordings or more to join"),
    };
    let mut notes: Vec<Json> = vec![];
    let mut first: Option<(String, Option<f64>)> = None;
    let obj = |pairs: Vec<(&str, Json)>| Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect());
    let opt = |x: Option<f64>| x.map_or(Json::Null, Json::Float);
    for path in paths {
        let info = probe(path)?;
        let g = |k: &str| info.get(k).cloned().unwrap_or(Json::Null);
        if !g("has_video").truthy() {
            notes.push(obj(vec![("code", Json::str("join_no_video")), ("file", path.clone())]));
            continue;
        }
        let size = format!("{}x{}", g("width").to_str(), g("height").to_str());
        let r = rate(&info);
        match &first {
            None => first = Some((size.clone(), r)),
            Some((s0, r0)) => {
                if !(*s0 == size && *r0 == r) {
                    notes.push(obj(vec![
                        ("code", Json::str("join_converted")),
                        ("file", path.clone()),
                        ("size", Json::Str(size.clone())),
                        ("fps", opt(r)),
                        ("to_size", Json::str(s0)),
                        ("to_fps", opt(*r0)),
                    ]));
                }
            }
        }
        if !g("audio_streams").truthy() && !g("has_audio").truthy() {
            notes.push(obj(vec![("code", Json::str("join_silent")), ("file", path.clone())]));
        }
    }
    let ok = !notes.iter().any(|n| n.get("code").and_then(Json::as_str) == Some("join_no_video"));
    Ok(obj(vec![
        ("clips", Json::Arr(paths.iter().map(|p| obj(vec![("source", p.clone())])).collect())),
        ("notes", Json::Arr(notes)),
        ("ok", Json::Bool(ok)),
    ]))
}
