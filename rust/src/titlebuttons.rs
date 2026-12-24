//! oncemore.titlebuttons's calculations (DECISIONS §409): the stretches of
//! a title over which the same buttons show, their colours, and the
//! buttons of each stretch (their areas, commands and arrow keys) as
//! vtskit.menu takes them, made with the vtskit crate (DECISIONS §415).
//! The buttons' commands compiled (vtskit.lang) and the overlays muxed
//! into the title's stream (vtskit's subtitles) are on the crate too (step
//! 9a, DECISIONS §428).

use crate::errors::Result;
use crate::json::Json;
use crate::model::{Title, TitleButton};
use crate::navigation;
use crate::project::{self, Shown};
use crate::videots::ycc;
use vtskit::menu::{Button, TitleButtons};
use vtskit::py::{Num, Val};

/// _snap(t, fps): a time at the start of its frame
pub fn snap(t: f64, fps: (i64, i64)) -> Result<f64> {
    let (num, den) = fps;
    let f = project::frame_at(&Json::Float(t), &[Json::Int(num), Json::Int(den)])?;
    Ok(f.f() * den as f64 / num as f64)
}

/// stretches(title, fps): [(start, end or None, [buttons])], times on frames
pub fn stretches(t: &Title, fps: (i64, i64)) -> Result<Vec<(f64, Option<f64>, Vec<&TitleButton>)>> {
    let shown: Vec<Shown> = t.buttons.iter().map(|b| Shown { start: b.start, end: b.end }).collect();
    let mut out = vec![];
    for (a, b) in project::button_stretches(&shown) {
        let on: Vec<&TitleButton> = t
            .buttons
            .iter()
            .filter(|x| {
                x.start <= a
                    && match (x.end, b) {
                        (None, _) => true,
                        (Some(e), Some(b)) => e >= b,
                        _ => false,
                    }
            })
            .collect();
        let end = match b {
            None => None,
            Some(b) => Some(snap(b, fps)?),
        };
        out.push((snap(a, fps)?, end, on));
    }
    Ok(out)
}

/// colours(title): ((highlight YCrCb, select YCrCb), (their contrasts))
pub fn colours(t: &Title) -> Result<(([i64; 3], [i64; 3]), (i64, i64))> {
    let hl = ycc(&t.button_highlight.to_str())?;
    let sel = ycc(&t.button_select.to_str())?;
    Ok((([hl[0], hl[1], hl[2]], [sel[0], sel[1], sel[2]]), (hl[3], sel[3])))
}

fn add(a: &Json, b: &Json) -> Json {
    match (a, b) {
        (Json::Int(x), Json::Int(y)) => Json::Int(x + y),
        _ => Json::Float(a.f() + b.f()),
    }
}

/// A coordinate of a button's rectangle (the schema's integers)
fn coord(v: &Json) -> Result<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        _ => crate::errors::raise("TypeError", format!("a button's rectangle holds {}", v.repr())),
    }
}

/// vts_buttons(title, fps, commands)
/// (each a vtskit.menu.TitleButtons: its buttons' rectangles, commands
/// and arrow keys, the highlight as colour 0 and the selection as colour 1
/// with their contrasts)
pub fn vts_buttons(t: &Title, fps: (i64, i64), commands: &[Vec<u8>]) -> Result<Vec<TitleButtons>> {
    let (_, (hl, sel)) = colours(t)?;
    let command = |id: &Json| {
        let mut found = vec![];
        for (b, c) in t.buttons.iter().zip(commands) {
            if b.id == *id {
                found = c.clone();
            }
        }
        found
    };
    let mut out = vec![];
    for (start, end, shown) in stretches(t, fps)? {
        let rect = |b: &TitleButton| [b.x.clone(), b.y.clone(), add(&b.x, &b.width), add(&b.y, &b.height)];
        let geo: Vec<(Json, navigation::Rect, Json)> = shown
            .iter()
            .map(|b| {
                let r = rect(b);
                (b.id.clone(), [r[0].f(), r[1].f(), r[2].f(), r[3].f()], Json::Null)
            })
            .collect();
        let nav = navigation::compute(&geo);
        let number = |id: &Json| shown.iter().rposition(|b| b.id == *id).map_or(0, |k| k as i64 + 1);
        let buttons = shown
            .iter()
            .map(|b| {
                let n = nav.get(&b.id.to_str()).cloned().unwrap_or(Json::Null);
                let mut to = [0i64; 4];
                for (k, d) in navigation::DIRECTIONS.iter().enumerate() {
                    to[k] = number(n.get(d).unwrap_or(&Json::Null));
                }
                let r = rect(b);
                Ok(Button {
                    rect: (coord(&r[0])?, coord(&r[1])?, coord(&r[2])?, coord(&r[3])?),
                    command: command(&b.id),
                    up: to[0],
                    down: to[1],
                    left: to[2],
                    right: to[3],
                    auto: false,
                })
            })
            .collect::<Result<Vec<_>>>()?;
        let pair = |a: i64, b: i64| vec![Val::Int(a), Val::Int(b)];
        out.push(TitleButtons {
            start: Num::Float(start),
            end: end.map(Num::Float),
            buttons,
            highlight: pair(0, hl),
            select: pair(1, sel),
            normal: None,
            overlay: None,
            first_button: 0,
            button_offset: 0,
        });
    }
    Ok(out)
}

/// compile_buttons(project, disc, title, post): (the command of each
/// button, the title's post commands), in the title's domain.
pub fn compile_buttons(p: &crate::model::Project, disc: &mut vtskit::lang::Disc, t: &Title, post: &str)
                       -> Result<(Vec<[u8; 8]>, Vec<[u8; 8]>)> {
    let texts = t
        .buttons
        .iter()
        .map(|b| crate::author::title_button_command(p, t, &b.action))
        .collect::<Result<Vec<_>>>()?;
    crate::videots::vt(disc.menu(&texts, post, "vts", t.titleset))
}

/// mux(title, mpg, fps, length, width, height): the title's stream with
/// the buttons' overlays in its subpicture streams, the same in each of
/// `streams` (one forced subpicture a stretch), written beside it as
/// <name>.buttons.mpg; its path.
pub fn mux(t: &Title, mpg: &str, fps: (i64, i64), length: Option<Num>, width: i64, height: i64, streams: usize) -> Result<String> {
    use crate::videots::vt;
    let blank = vec![vec![0u8; 8]; t.buttons.len()];
    let cues = vts_buttons(t, fps, &blank)?
        .iter()
        .map(|b| vt(b.cue(width, height, length)))
        .collect::<Result<Vec<_>>>()?;
    let out = crate::pypath::splitext(mpg).0 + ".buttons.mpg";
    let data = vt(vtskit::mapped::read(mpg))?;
    let f = std::fs::File::create(&out).map_err(|e| crate::videots::os_err(&e, &out))?;
    let mut w = std::io::BufWriter::new(f);
    let all: Vec<_> = (0..streams.clamp(1, 32) as i64).map(|n| (n, cues.clone())).collect();
    vt(vtskit::subtitles::mux(&data, &all, Num::Float(vtskit::subtitles::LEAD),
                              &mut vtskit::subtitles::Out::File(&mut w, &out)))?;
    std::io::Write::flush(&mut w).map_err(|e| crate::videots::os_err(&e, &out))?;
    Ok(out)
}
