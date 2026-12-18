//! oncemore.linkfx (DECISIONS §409): a button's link transition made from
//! the pictures of its menu and the menu it links to. The pictures (the
//! menu renderer, MenuBuilder.render_base) and the ffmpeg run are the
//! caller's (LinkHost); what is asked of them, the files and the filter
//! graph are computed here.

use crate::errors::{oncemore, Result};
use crate::json::Json;
use crate::model::{Button, Disc, Menu, Project};
use crate::project::parse_action;
use crate::py;
use crate::pyos;
use crate::pypath::{basename, dirname, join};

/// slideshow.TRANSITIONS: a transition's name and ffmpeg's xfade name
pub const TRANSITIONS: [(&str, &str); 16] = [
    ("crossfade", "fade"),
    ("dissolve", "dissolve"),
    ("fadeblack", "fadeblack"),
    ("fadewhite", "fadewhite"),
    ("wipeleft", "wipeleft"),
    ("wiperight", "wiperight"),
    ("wipeup", "wipeup"),
    ("wipedown", "wipedown"),
    ("slideleft", "slideleft"),
    ("slideright", "slideright"),
    ("slideup", "slideup"),
    ("slidedown", "slidedown"),
    ("circleopen", "circleopen"),
    ("circleclose", "circleclose"),
    ("radial", "radial"),
    ("pixelize", "pixelize"),
];

pub fn transition(name: &Json) -> Option<&'static str> {
    let n = name.as_str()?;
    TRANSITIONS.iter().find(|(k, _)| *k == n).map(|(_, v)| *v)
}

/// menu.display_width(disc): the square-pixel width of the frame
pub fn display_width(d: &Disc) -> i64 {
    py::round_i(d.height() as f64 * d.dar().unwrap_or(0.0) / 2.0) * 2
}

/// What render asks of the computer: the menu renderer and ffmpeg.
pub trait LinkHost {
    /// MenuBuilder(project, work, font): (the work folder made) its
    /// display width
    fn builder(&mut self, work: &str, font: &str) -> Result<i64>;
    /// MenuBuilder.render_base(menu): the path of the menu's picture
    fn render_base(&mut self, work: &str, menu: &Menu) -> Result<String>;
    /// encode.run_ffmpeg(args, duration, log, None, what=...)
    fn run_ffmpeg(&mut self, args: &[String], duration: f64, log: &str, what: &str) -> Result<()>;
}

/// target_menu(project, button): the menu the button links to
pub fn target_menu<'a>(p: &'a Project, b: &Button) -> Result<Option<&'a Menu>> {
    let a = parse_action(&b.action)?;
    let arr = a.as_arr().cloned().unwrap_or_default();
    if arr.first().and_then(Json::as_str) == Some("menu") {
        let id = arr.get(1).map(Json::to_str).unwrap_or_default();
        return Ok(p.menus.iter().find(|m| m.id == id));
    }
    Ok(None)
}

/// render(project, menu, button, out, font, log_dir)
pub fn render(
    p: &Project,
    menu: &Menu,
    b: &Button,
    out: &str,
    font: &str,
    log_dir: Option<&str>,
    host: &mut dyn LinkHost,
) -> Result<String> {
    let Some(effect) = transition(&b.transition_effect) else {
        return oncemore(
            "OncemoreError",
            format!(
                "menu {} button {}: no transition {}",
                py::repr_str(&menu.id),
                py::repr_str(&b.id),
                b.transition_effect.repr()
            ),
            vec![],
        );
    };
    pyos::makedirs(&dirname(out), true)?;
    let work = format!("{out}.{}.work", pyos::pid());
    let r = (|| -> Result<()> {
        let dw = host.builder(&work, font)?;
        let mut pictures = vec![];
        let target = target_menu(p, b)?;
        for (k, m) in [Some(menu), target].into_iter().enumerate() {
            let Some(m) = m else { continue };
            let path = join(&work, &format!("picture{k}.png"));
            let base = host.render_base(&work, m)?;
            pyos::copy(&base, &path, false)?;
            pictures.push(path);
        }
        let (num, den) = p.disc.fps();
        let dur = b.transition_duration;
        let (h, w) = (p.disc.height(), dw);
        let d3 = py::fixed(dur, 3);
        let mut args: Vec<String> = vec![];
        for pic in &pictures {
            for x in ["-loop", "1", "-framerate", &format!("{num}/{den}"), "-t", &d3, "-i", pic] {
                args.push(x.to_string());
            }
        }
        if pictures.len() == 1 {
            for x in ["-f", "lavfi", "-i", &format!("color=c=black:s={w}x{h}:r={num}/{den}:d={d3}")] {
                args.push(x.to_string());
            }
        }
        let fit = format!("scale={w}:{h},setsar=1,fps={num}/{den},format=yuv420p");
        let graph = format!("[0:v]{fit}[a];[1:v]{fit}[b];[a][b]xfade=transition={effect}:duration={d3}:offset=0[v]");
        let tmp = format!("{out}.{}.part", pyos::pid());
        for x in ["-filter_complex", &graph, "-map", "[v]", "-c:v", "ffv1", "-level", "3", "-t", &d3, "-f", "matroska", &tmp] {
            args.push(x.to_string());
        }
        let log = join(log_dir.unwrap_or(&work), &format!("linkfx-{}.log", basename(out)));
        host.run_ffmpeg(&args, dur, &log, &format!("ffmpeg (transition {})", b.transition_effect.to_str()))?;
        pyos::replace(&tmp, out)
    })();
    pyos::rmtree(&work);
    r?;
    Ok(out.to_string())
}
