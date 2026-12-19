//! oncemore.videots's calculations (DECISIONS §409): the colours of a
//! menu's buttons as the subpicture takes them, the times vtskit counts,
//! how many buttons a menu can have, a still menu's hold, and the
//! vtskit.lang.Disc of the project, made with the vtskit crate (vendored in
//! rust/vendor, DECISIONS §415). The writer itself (titleset and vmg) is
//! not ported; the parity tests replay its calls on the crate.

use crate::errors::Result;
use crate::json::Json;
use crate::model::{Menu, Project};
use crate::{png4, py};

/// MAX_MENU_SECONDS of oncemore.menu: a DVD menu's longest loop
pub const MAX_MENU_SECONDS: f64 = 1800.0;

/// ycc(colour): (Y, Cr, Cb, contrast), BT.601 as spumux converts them
pub fn ycc(colour: &str) -> Result<[i64; 4]> {
    let [r, g, b, a] = png4::parse_color(colour)?;
    let (r, g, b) = (r as f64, g as f64, b as f64);
    let clamp = |v: f64| 0.max(255.min(py::round_i(v)));
    let y = 16.0 + (65.738 * r + 129.057 * g + 25.064 * b) / 256.0;
    let cr = 128.0 + (112.439 * r - 94.154 * g - 18.285 * b) / 256.0;
    let cb = 128.0 + (-37.945 * r - 74.494 * g + 112.439 * b) / 256.0;
    Ok([clamp(y), clamp(cr), clamp(cb), a >> 4])
}

/// clock(seconds, fps): a time of the recording in vtskit's nominal frames
pub fn clock(seconds: f64, fps: (i64, i64)) -> f64 {
    let (num, den) = fps;
    let nominal = py::round_i(num as f64 / den as f64);
    seconds * num as f64 / (den * nominal) as f64
}

/// menu_buttons_most(project): 36, or 18 on a 16:9 disc (wide and
/// letterbox groups): 36 shared between vtskit.menu.groups(wide, True,
/// not wide)
pub fn menu_buttons_most(p: &Project) -> i64 {
    let wide = p.disc.aspect == "16:9";
    let kinds = vtskit::menu::groups(wide, true, !wide);
    if kinds.is_empty() {
        36
    } else {
        36 / kinds.len() as i64
    }
}

/// menu.menu_seconds(menu, probe, longest): `probe(path)` is encode.probe
/// (ffprobe's answer as a dict), given by the caller.
pub fn menu_seconds(m: &Menu, probe: &mut dyn FnMut(&Json) -> Result<Json>, longest: Option<f64>) -> Result<f64> {
    if let Some(d) = m.duration.filter(|d| *d != 0.0) {
        return Ok(d);
    }
    for path in [&m.background_video, &m.audio].into_iter().flatten() {
        if path.is_empty() {
            continue;
        }
        let d = probe(&Json::str(path))?.get("duration").cloned().unwrap_or(Json::Null);
        if d.truthy() {
            let d = py::max2(d.f(), 1.0);
            return Ok(match longest {
                None => d,
                Some(l) => py::min2(d, l),
            });
        }
    }
    Ok(5.0)
}

/// still_time(menu): None (it loops), "infinite", or its hold in seconds
pub fn still_time(m: &Menu, probe: &mut dyn FnMut(&Json) -> Result<Json>) -> Result<Json> {
    if !m.still {
        return Ok(Json::Null);
    }
    if matches!(m.loop_, Json::Null) {
        return Ok(Json::str("infinite"));
    }
    let seconds = match m.duration.filter(|d| *d != 0.0) {
        Some(d) => d,
        None if m.background_video.as_deref().is_some_and(|s| !s.is_empty())
            || m.audio.as_deref().is_some_and(|s| !s.is_empty()) =>
        {
            menu_seconds(m, probe, Some(MAX_MENU_SECONDS))?
        }
        None => 5.0,
    };
    let r = match py::round(seconds)? {
        Json::Int(i) => i,
        _ if seconds < 0.0 => i64::MIN,
        _ => i64::MAX,
    };
    Ok(Json::Int(1.max(254.min(r))))
}

/// disc_of(project): {(titleset, number): global number}, the video
/// manager's (count, entries) and each titleset's.
pub struct LangDisc {
    pub titles: Vec<((i64, i64), i64)>,
    pub vmgm: (i64, Vec<(String, i64)>),
    pub sets: Vec<(i64, i64, Vec<(String, i64)>)>,
}

impl LangDisc {
    /// The vtskit.lang.Disc itself, which compiles the project's command
    /// texts (lang.Disc(titles, vmgm, sets) as disc_of makes it)
    pub fn lang(&self) -> vtskit::lang::Disc {
        let menus = |count: i64, entries: &[(String, i64)]| vtskit::lang::Menus { count, entries: entries.to_vec() };
        vtskit::lang::Disc::new(
            &self.titles,
            Some(menus(self.vmgm.0, &self.vmgm.1)),
            self.sets.iter().map(|(ts, count, entries)| (*ts, menus(*count, entries))).collect(),
        )
    }
}

pub fn disc_of(p: &Project) -> LangDisc {
    let mut titles: Vec<((i64, i64), i64)> = vec![];
    for t in &p.titles {
        let k = (t.titleset, t.number);
        match titles.iter_mut().find(|(x, _)| *x == k) {
            Some(e) => e.1 = t.global_number,
            None => titles.push((k, t.global_number)),
        }
    }
    let vmgm = if p.menus.is_empty() { (0, vec![]) } else { (1, vec![("title".to_string(), 1)]) };
    let mut sets = vec![];
    for ts in 1..=p.titleset_count().unwrap_or(0) {
        sets.push(if p.menus.is_empty() {
            (ts, 0, vec![])
        } else if ts == 1 {
            let count = p.menus.iter().map(|m| m.loop_pgc).max().unwrap_or(0) + p.link_transitions().len() as i64;
            (ts, count, vec![("root".to_string(), 1)])
        } else {
            (ts, 1, vec![("root".to_string(), 1)])
        });
    }
    LangDisc { titles, vmgm, sets }
}
