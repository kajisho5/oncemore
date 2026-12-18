//! oncemore.titlebuttons's calculations (DECISIONS §409): the stretches of
//! a title over which the same buttons show, their colours, and the
//! buttons of each stretch (their areas, commands and arrow keys) as
//! vtskit.menu takes them. Compiling the commands (vtskit.lang) and muxing
//! the overlays (vtskit's subtitles) are left to the vendored library.

use crate::errors::Result;
use crate::json::Json;
use crate::model::{Title, TitleButton};
use crate::navigation;
use crate::project::{self, Shown};
use crate::videots::ycc;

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

/// A vtskit.menu.Button: its rectangle, its command and the numbers of the
/// buttons up, down, left and right.
pub struct VtsButton {
    pub rect: [Json; 4],
    pub command: Json,
    pub nav: [i64; 4],
}

/// A vtskit.menu.TitleButtons: a stretch's buttons and the contrasts of the
/// highlight (colour 0) and the selection (colour 1).
pub struct VtsStretch {
    pub start: f64,
    pub end: Option<f64>,
    pub buttons: Vec<VtsButton>,
    pub highlight: (i64, i64),
    pub select: (i64, i64),
}

/// vts_buttons(title, fps, commands)
pub fn vts_buttons(t: &Title, fps: (i64, i64), commands: &[Json]) -> Result<Vec<VtsStretch>> {
    let (_, (hl, sel)) = colours(t)?;
    let command = |id: &Json| {
        let mut found = Json::Null;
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
                VtsButton { rect: rect(b), command: command(&b.id), nav: to }
            })
            .collect();
        out.push(VtsStretch { start, end, buttons, highlight: (0, hl), select: (1, sel) });
    }
    Ok(out)
}
