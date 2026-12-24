//! The final check (DECISIONS §549): what only a person can judge before a disc is burned, shown to them one after
//! another. What they said of each is kept here, beside the project and not in it: it is no part of the disc, an
//! older oncemore opens the project as before, and undoing an edit does not undo having looked. The places worth a
//! look, where a recording is black, silent or stands still, are found here too.

use super::api::{get, obj, or};
use super::media::{resolve_j, stoppable};
use super::run::no_picture;
use super::sys::{self, join};
use super::{Ctx, Fail, Res};
use crate::json::{self, Json};
use crate::{py, tools, writes};

/// What was said of the project, beside its file
pub const CHECK_FILE: &str = "oncemore.check.json";
/// black for so many seconds, silent, standing still: shorter ones are cuts, breaths and held poses
const BLACK: f64 = 1.0;
const SILENT: f64 = 2.0;
const STILL: f64 = 3.0;
/// how little two pictures differ to be the same, of the whole: a person in the distance of a dark stage, 40 points of
/// 1920 wide, moves more than this, and a picture that stands still in an encoded recording differs less
const SAME: f64 = 0.0002;
/// one call reads at most this much of a recording: the page asks for the next, and shows how far it is
const LONGEST: f64 = 900.0;

pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "get_final_check" => read(ctx),
        "post_final_check" => write(ctx),
        "post_spots" => spots(ctx),
        _ => return None,
    })
}

fn read(ctx: &mut Ctx) -> Res<()> {
    // (none yet, or one that is no JSON: nothing was looked at)
    let kept = match sys::load_json(&join(&ctx.app.dir(), CHECK_FILE)) {
        Some(o @ Json::Obj(_)) => o,
        _ => Json::Obj(vec![]),
    };
    ctx.json(&kept);
    Ok(())
}

/// `marks`: {item: {"on": what it was made of, "is": "ok" or "fix", "note"}}; `names`: the list the words are
/// compared with, and `from`, where it came from; `spots`: {part of a recording: [[kind, from, to], …]}, what
/// `spots` answered of it
fn write(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let marks = match get(&body, "marks") {
        Json::Obj(all) => all,
        _ => return Err(Fail::Bad("marks is an object".into())),
    };
    let text = |v: &Json, k: &str| v.get(k).and_then(Json::as_str).map(str::to_string);
    let mut kept = vec![];
    for (id, m) in marks {
        let (Some(on), Some(is)) = (text(&m, "on"), text(&m, "is").filter(|x| x == "ok" || x == "fix")) else {
            return Err(Fail::Bad(format!("the mark of {} has no \"on\" or \"is\"", py::repr_str(&id))));
        };
        let mut one = vec![("on", Json::Str(on)), ("is", Json::Str(is))];
        if let Some(v) = text(&m, "note").filter(|v| !v.is_empty()) {
            one.push(("note", Json::Str(v)));
        }
        kept.push((id, obj(one)));
    }
    let names = match or(get(&body, "names"), Json::Arr(vec![])) {
        Json::Arr(l) if l.iter().all(|x| x.as_str().is_some()) => l,
        _ => return Err(Fail::Bad("names is a list of names".into())),
    };
    let from = or(get(&body, "from"), Json::Str(String::new())).to_str();
    let spot = |x: &Json| x.as_arr().is_some_and(|x| x.len() == 3 && x[0].as_str().is_some() && x[1..].iter().all(|n| matches!(n, Json::Int(_) | Json::Float(_))));
    let spots = match or(get(&body, "spots"), Json::Obj(vec![])) {
        Json::Obj(all) if all.iter().all(|(_, l)| l.as_arr().is_some_and(|l| l.iter().all(spot))) => all,
        _ => return Err(Fail::Bad("spots is {part: [[kind, from, to], …]}".into())),
    };
    let data = obj(vec![("version", Json::Int(1)), ("marks", Json::Obj(kept)), ("names", Json::Arr(names)), ("from", Json::Str(from)), ("spots", Json::Obj(spots))]);
    writes::put(&join(&ctx.app.dir(), CHECK_FILE), &data)?;
    ctx.json(&Json::Obj(vec![]));
    Ok(())
}

/// Where the recording `path` is black, silent or stands still between `start` and `end` (its own times)
fn spots(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let full = resolve_j(app, &get(&body, "path"))?;
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(get(&body, "path").to_str()));
    }
    let time = |k: &str| match get(&body, k) {
        Json::Int(_) | Json::Float(_) => Ok(get(&body, k).f()).and_then(|x: f64| if x.is_finite() && x >= 0.0 { Ok(x) } else { Err(()) }),
        _ => Err(()),
    };
    let (Ok(start), Ok(end)) = (time("start"), time("end")) else { return Err(Fail::Bad("start and end are seconds from 0".into())) };
    if end <= start || end - start > LONGEST {
        return Err(Fail::Bad(format!("a part is more than 0 and at most {LONGEST:.0} seconds long")));
    }
    let info = app.probe(&full)?;
    let picture = info.get("has_video").is_some_and(Json::truthy);
    let sound = info.get("audio").and_then(Json::as_arr).is_some_and(|a| !a.is_empty());
    let key = format!("spots1\0{full}\0{}\0{start}\0{end}", app.mtime(&full)?);
    let data = stoppable(app, &body, || {
        app.cached(key, || {
            let printed = app.cx().tools(|t| {
                t.require(&["ffmpeg"], false, false, "auto")?;
                let mut cmd = vec![t.find("ffmpeg").unwrap_or_else(|| "ffmpeg".into())];
                let mut add = |l: &[&str]| cmd.extend(l.iter().map(|x| x.to_string()));
                // (the length asked of the file, not of what comes out: the filters see the end, and say what goes on there)
                add(&["-hide_banner", "-nostdin", "-ss", &py::fixed(start, 3), "-t", &py::fixed(end - start, 3), "-i", &full]);
                // (small: what is looked for is seen at any size, and most of the time is the reading)
                if picture {
                    add(&["-map", "0:v:0", "-vf", &format!("scale=320:-2:flags=fast_bilinear,blackdetect=d={BLACK}:pix_th=0.08,freezedetect=n={SAME}:d={STILL}")]);
                }
                if sound {
                    add(&["-map", "0:a:0", "-af", &format!("silencedetect=noise=-55dB:d={SILENT}")]);
                }
                add(&["-f", "null", "-"]);
                let (rc, _, err) = tools::capture(t.host, &cmd, true, Some(Json::Int(3600)))?;
                Ok((rc, String::from_utf8_lossy(&err).into_owned()))
            })?;
            if printed.0 != 0 {
                return Ok(no_picture("the recording could not be read", &printed.1)?);
            }
            let found = found_in(&printed.1, end - start);
            let l = found.into_iter().map(|(kind, a, b)| obj(vec![("kind", Json::Str(kind.into())), ("start", Json::Float(py::round_to(start + a, 3))), ("end", Json::Float(py::round_to(start + b, 3)))]));
            Ok(json::dumps_with(&obj(vec![("spots", Json::Arr(l.collect()))]), false, false).into_bytes())
        })
    })?;
    ctx.send(200, &data, "application/json; charset=utf-8", &[]);
    Ok(())
}

/// What ffmpeg's filters printed: (kind, from, to), in the part's own times; one still going on at the end of the
/// part (`long` seconds) ends there
fn found_in(printed: &str, long: f64) -> Vec<(&'static str, f64, f64)> {
    let after = |line: &str, word: &str| -> Option<f64> {
        let at = line.find(word)? + word.len();
        line[at..].trim_start().split(|c: char| !(c.is_ascii_digit() || "+-.eE".contains(c))).next()?.parse().ok()
    };
    let mut out = vec![];
    let (mut silent, mut still) = (None, None);
    for line in printed.split(['\n', '\r']) {
        if let (Some(a), Some(b)) = (after(line, "black_start:"), after(line, "black_end:")) {
            out.push(("black", a, b));
        }
        for (word, end, kind, open) in [("silence_start:", "silence_end:", "silent", &mut silent), ("freeze_start:", "freeze_end:", "still", &mut still)] {
            if let Some(a) = after(line, word) {
                *open = Some(a);
            }
            if let Some(b) = after(line, end) {
                if let Some(a) = open.take() {
                    out.push((kind, a, b));
                }
            }
        }
    }
    for (kind, open) in [("silent", silent), ("still", still)] {
        if let Some(a) = open {
            out.push((kind, a, long));
        }
    }
    for x in &mut out {
        (x.1, x.2) = (x.1.clamp(0.0, long), x.2.clamp(0.0, long));
    }
    out.retain(|x| x.2 > x.1);
    out.sort_by(|a, b| a.1.total_cmp(&b.1));
    out
}

#[cfg(test)]
mod tests {
    use super::found_in;

    #[test]
    fn what_the_filters_print() {
        let text = "[blackdetect @ 0x1] black_start:12.5 black_end:14.6 black_duration:2.1\n\
            [silencedetect @ 0x2] silence_start: -0.01\n[silencedetect @ 0x2] silence_end: 3.25 | silence_duration: 3.26\n\
            [freezedetect @ 0x3] lavfi.freezedetect.freeze_start: 50.5\n[freezedetect @ 0x3] lavfi.freezedetect.freeze_duration: 4\n\
            [freezedetect @ 0x3] lavfi.freezedetect.freeze_end: 54.5\nsize=N/A time=00:01:00.00\r[silencedetect @ 0x2] silence_start: 58.75\n";
        assert_eq!(found_in(text, 60.0), vec![("silent", 0.0, 3.25), ("black", 12.5, 14.6), ("still", 50.5, 54.5), ("silent", 58.75, 60.0)]);
        assert_eq!(found_in("frame= 10", 60.0), vec![]);
    }
}
