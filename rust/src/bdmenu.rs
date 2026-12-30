//! oncemore.bdmenu's calculations (DECISIONS §409): which menus play as a
//! still, the map from a DVD menu's coordinates to the HD frame, a menu laid
//! out on it, what the Blu-ray menus leave out, and the pop-up menus'
//! pictures (each button's states, the drawn parts outside the buttons).
//! The interactive stream (bdmvkit's igs) and the encoding (ffmpeg) are
//! left to the vendored library and the program.

use crate::errors::{key_error, raise, Result};
use crate::json::Json;
use crate::model::{Animate, Disc, Menu, Project};
use crate::{png4, py};

/// plays_still(menu): nothing on the menu moves or sounds
pub fn plays_still(m: &Menu) -> bool {
    let animated = m.images.iter().any(|x| x.animate.is_some()) || m.texts.iter().any(|x| x.animate.is_some());
    !(m.background_video.as_deref().is_some_and(|s| !s.is_empty())
        || m.audio.as_deref().is_some_and(|s| !s.is_empty())
        || m.fade_in != 0.0
        || m.fade_out != 0.0
        || animated)
}

/// bluray.frame_size(disc): (width, height) of the Blu-ray picture
pub fn frame_size(d: &Disc) -> Result<(i64, i64)> {
    match d.bluray_video.as_str() {
        // (a 4K disc's menus, buttons and subtitles are drawn at 1920x1080; its picture is made larger)
        Some("1080" | "2160") => Ok((1920, 1080)),
        Some("720") => Ok((1280, 720)),
        _ if matches!(d.bluray_video, Json::Null) => Ok((1920, 1080)),
        _ => key_error(&d.bluray_video),
    }
}

/// frame_map(disc): (kx, ox, ky)
pub fn frame_map(d: &Disc) -> Result<(f64, i64, f64)> {
    let (fw, fh) = frame_size(d)?;
    let ky = fh as f64 / d.height() as f64;
    if d.aspect == "4:3" {
        let kx = fh as f64 * 4.0 / 3.0 / 720.0;
        return Ok((kx, py::round_i((fw as f64 - 720.0 * kx) / 2.0), ky));
    }
    Ok((fw as f64 / 720.0, 0, ky))
}

fn num(v: &Json, k: f64) -> Result<f64> {
    match v {
        Json::Int(_) | Json::Float(_) | Json::Bool(_) | Json::Big(_) => Ok(v.f() * k),
        _ => raise("TypeError", format!("unsupported operand type(s) for *: '{}' and 'float'", v.class())),
    }
}

fn rnd(x: f64) -> Result<Json> {
    py::round(x)
}

fn at_least(n: i64, v: Json) -> Json {
    match v {
        Json::Int(i) if i < n => Json::Int(n),
        other => other,
    }
}

struct Map {
    kx: f64,
    ox: i64,
    ky: f64,
}

impl Map {
    fn x(&self, x: &Json) -> Result<Json> {
        let v = num(x, self.kx)?;
        rnd(self.ox as f64 + v)
    }
    fn w(&self, w: &Json) -> Result<Json> {
        Ok(at_least(1, rnd(num(w, self.kx)?)?))
    }
    fn y(&self, y: &Json) -> Result<Json> {
        rnd(num(y, self.ky)?)
    }
    fn moved(&self, a: &Option<Animate>) -> Result<Option<Animate>> {
        let Some(a) = a else { return Ok(None) };
        let mut a = a.clone();
        a.dx = rnd(num(&a.dx, self.kx)?)?;
        a.dy = rnd(num(&a.dy, self.ky)?)?;
        if let Some(keys) = a.keys.as_mut() {
            for k in keys.iter_mut() {
                k.1 = rnd(num(&k.1, self.kx)?)?;
                k.2 = rnd(num(&k.2, self.ky)?)?;
            }
        }
        Ok(Some(a))
    }
    fn styled(&self, size: &mut Json, st: &mut crate::model::Style) -> Result<()> {
        *size = at_least(4, rnd(num(size, self.ky)?)?);
        if st.outline.truthy() {
            st.outline_width = at_least(1, rnd(num(&st.outline_width, self.ky)?)?);
        }
        st.shadow_offset =
            if st.shadow_offset.truthy() { at_least(1, rnd(num(&st.shadow_offset, self.ky)?)?) } else { Json::Int(0) };
        st.letter_spacing = rnd(num(&st.letter_spacing, self.ky)?)?;
        st.shadow_blur *= self.ky;
        if let Some(g) = st.glow.as_mut() {
            g.size *= self.ky;
        }
        Ok(())
    }
}

/// scale_menu(menu, disc, probe): a copy of the menu laid out on the HD
/// frame; `probe(path)` reads a picture's size ({"width"}).
pub fn scale_menu(m: &Menu, d: &Disc, probe: &mut dyn FnMut(&str) -> Result<Json>) -> Result<Menu> {
    let (kx, ox, ky) = frame_map(d)?;
    let map = Map { kx, ox, ky };
    let sx_dvd = (py::round_i(d.height() as f64 * d.dar().unwrap_or(0.0) / 2.0) * 2) as f64 / d.width() as f64;
    let mut out = m.clone();
    for b in out.buttons.iter_mut() {
        let mut width = b.width.clone();
        let picture = b.image.clone().filter(|s| !s.is_empty()).or_else(|| b.highlight_image.clone().filter(|s| !s.is_empty()));
        if matches!(width, Json::Null) {
            if let Some(pic) = picture {
                // probe(picture) or {}: a picture whose size cannot be read is
                // said as the DVD menu builder says it (MenuBuilder.image_box; §411)
                let info = probe(&pic)?;
                let info = if info.truthy() { info } else { Json::Obj(vec![]) };
                if !matches!(info, Json::Obj(_)) {
                    return raise(
                        "AttributeError",
                        format!("'{}' object has no attribute 'get'", info.class()),
                    );
                }
                let known = |k: &str| info.get(k).is_some_and(Json::truthy);
                if !(known("width") && known("height")) {
                    return raise(
                        "ProjectError",
                        format!(
                            "menu {}: button {}: cannot read {} as a picture",
                            py::repr_str(&m.id),
                            py::repr_str(&b.id),
                            crate::pypath::basename(&pic)
                        ),
                    );
                }
                let w = info.get("width").unwrap();
                let w = match w {
                    Json::Int(_) | Json::Float(_) | Json::Bool(_) => w.f() / sx_dvd,
                    other => {
                        return raise(
                            "TypeError",
                            format!("unsupported operand type(s) for /: '{}' and 'float'", other.class()),
                        )
                    }
                };
                width = at_least(8, rnd(w)?);
            }
        }
        if let Some(th) = b.thumb.as_mut() {
            th.x = map.x(&th.x)?;
            th.y = map.y(&th.y)?;
            th.w = map.w(&th.w)?;
            th.h = map.y(&th.h)?;
            if let Some(l) = th.border.as_mut() {
                l.scale(kx, ky);
            }
        }
        if let Some(a) = b.area.as_mut() {
            a.x = map.x(&a.x)?;
            a.y = map.y(&a.y)?;
            a.w = map.w(&a.w)?;
            a.h = map.y(&a.h)?;
        }
        map.styled(&mut b.size, &mut b.style)?;
        b.x = map.x(&b.x)?;
        b.y = map.y(&b.y)?;
        b.width = if width.truthy() { map.w(&width)? } else { Json::Null };
    }
    for t in out.texts.iter_mut() {
        map.styled(&mut t.size, &mut t.style)?;
        t.x = map.x(&t.x)?;
        t.y = map.y(&t.y)?;
        t.line_spacing = rnd(num(&t.line_spacing, ky)?)?;
        if t.width.truthy() {
            t.width = map.w(&t.width)?;
        }
        if t.height.truthy() {
            t.height = map.y(&t.height)?;
        }
        t.animate = map.moved(&t.animate)?;
    }
    for s in out.shapes.iter_mut() {
        s.x = map.x(&s.x)?;
        s.y = map.y(&s.y)?;
        s.w = map.w(&s.w)?;
        s.h = map.y(&s.h)?;
        if let Some(l) = s.border.as_mut() {
            l.scale(kx, ky);
        }
    }
    // (a blur is as wide a part of the HD picture as of the DVD's; §494)
    if let Some(a) = out.background_adjust.as_mut() {
        a.blur *= ky;
    }
    for p in out.images.iter_mut() {
        p.x = map.x(&p.x)?;
        p.y = map.y(&p.y)?;
        p.w = map.w(&p.w)?;
        p.h = map.y(&p.h)?;
        p.animate = map.moved(&p.animate)?;
        if let Some(a) = p.adjust.as_mut() {
            a.blur *= ky;
        }
    }
    Ok(out)
}

/// hd_project(project, probe): the project with the HD disc (hd_disc: the
/// aspect 16:9) and every menu scaled to it (scale_menu, from the project's
/// own disc). HDDisc's width and height (the HD frame) and its nav_scale
/// are not fields here: what draws on the HD frame reads frame_size.
pub fn hd_project(p: &Project, probe: &mut dyn FnMut(&str) -> Result<Json>) -> Result<Project> {
    let mut out = p.clone();
    out.disc.aspect = "16:9".into();
    // (HDDisc, made first as Python makes it: the frame's size, and the
    // arrow keys worked out with the map's kx, ky as nav_scale; step 10b, §436)
    let (fw, fh) = frame_size(&p.disc)?;
    let (kx, _, ky) = frame_map(&p.disc)?;
    out.disc.hd = Some((fw, fh, kx, ky));
    out.menus = p.menus.iter().map(|m| scale_menu(m, &p.disc, probe)).collect::<Result<Vec<_>>>()?;
    Ok(out)
}

/// unsupported(project): what the Blu-ray menus leave out
pub fn unsupported(p: &Project) -> Vec<String> {
    let mut out: Vec<String> = p
        .menus
        .iter()
        .filter(|m| m.return_to.truthy() && m.page <= 1)
        .map(|m| {
            format!(
                "menu {}: return_to is for a DVD; a Blu-ray remote's Return key cannot be given a menu, \
                 so give the menu a back button instead",
                py::repr_str(&m.id)
            )
        })
        .collect();
    // (a Blu-ray's angles change with the remote's Angle key only: bdmvkit
    // has no navigation command that sets the angle; §403, §410)
    for m in &p.menus {
        for b in &m.buttons {
            if b.action.starts_with("angle:") {
                out.push(format!(
                    "menu {}, button {}: {} picks an angle, which a Blu-ray button cannot do (bdmvkit has \
                     no command that changes angle; the remote's Angle key does); the button does nothing there",
                    py::repr_str(&m.id),
                    py::repr_str(&b.id),
                    b.action
                ));
            }
            // (tried on the disc with libbluray; §533. In a pop-up menu, over the film, the last two do what they say)
            let over = p.titles.iter().any(|t| t.remote_menu.as_deref() == Some(m.id.as_str()));
            let (menu, button) = (py::repr_str(&m.id), py::repr_str(&b.id));
            if crate::contract::as_1_6() {
                continue;
            }
            if b.action == "stop" {
                out.push(format!("menu {menu}, button {button}: stop does nothing on a Blu-ray: a button there cannot stop the disc"));
            } else if b.action == "resume" && !over {
                out.push(format!(
                    "menu {menu}, button {button}: resume does nothing on a Blu-ray: a film left with the Menu key cannot be gone on with"
                ));
            } else if b.action.starts_with("subtitle:") && !over {
                let action = &b.action;
                out.push(format!(
                    "menu {menu}, button {button}: {action} alone has no effect on a Blu-ray: a film sets its own subtitles when it starts; choose them in the button that plays the film"
                ));
            }
        }
    }
    out
}

/// straight(px): a pixel drawn over transparent black with its colour
/// restored
pub fn straight(px: &[u8]) -> Result<Vec<u8>> {
    if px.len() != 4 {
        return raise(
            "ValueError",
            format!("{} values to unpack (expected 4)", if px.len() < 4 { "not enough" } else { "too many" }),
        );
    }
    let a = px[3];
    if 0 < a && a < 255 {
        let f = |c: u8| 255.min(py::round_i(c as f64 * 255.0 / a as f64)) as u8;
        return Ok(vec![f(px[0]), f(px[1]), f(px[2]), a]);
    }
    Ok(px.to_vec())
}

/// _over(top, look): `top` painted over the pixel `look`
pub fn over(top: &[i64], look: &[u8]) -> Vec<i64> {
    let a = top[3] as f64 / 255.0;
    let la = look[3] as f64 / 255.0;
    let out_a = a + la * (1.0 - a);
    if out_a <= 0.0 {
        return vec![0, 0, 0, 0];
    }
    let mut out: Vec<i64> =
        (0..3).map(|i| py::round_i((top[i] as f64 * a + look[i] as f64 * la * (1.0 - a)) / out_a)).collect();
    out.push(py::round_i(out_a * 255.0));
    out
}

/// popup_states(menu, geoms, canvas, look): each button's (normal,
/// selected, activated) RGBA bytes
pub fn popup_states(
    highlight: &str,
    select: &str,
    rects: &[[i64; 4]],
    width: i64,
    pixels: &[u8],
    look: &[u8],
) -> Result<Vec<[Vec<u8>; 3]>> {
    let hl = png4::parse_color(highlight)?;
    let sel = png4::parse_color(select)?;
    let slice = |b: &[u8], s: i64, e: i64| -> Vec<u8> {
        let n = b.len() as i64;
        let (s, e) = (s.clamp(0, n), e.clamp(0, n));
        if s >= e {
            vec![]
        } else {
            b[s as usize..e as usize].to_vec()
        }
    };
    let mut out = vec![];
    for r in rects {
        let [x0, y0, x1, y1] = *r;
        let w = x1 - x0 + 1;
        let (mut normal, mut selected, mut activated) = (vec![], vec![], vec![]);
        for yy in y0..=y1 {
            let row = slice(look, (yy * width + x0) * 4, (yy * width + x1 + 1) * 4);
            let shape = slice(pixels, yy * width + x0, yy * width + x0 + w);
            for i in 0..w.max(0) as usize {
                let px = straight(&row[(4 * i).min(row.len())..(4 * i + 4).min(row.len())])?;
                normal.extend_from_slice(&px);
                let Some(&s) = shape.get(i) else {
                    return raise("IndexError", "index out of range");
                };
                if s != 0 {
                    selected.extend(over(&hl, &px).iter().map(|v| *v as u8));
                    activated.extend(over(&sel, &px).iter().map(|v| *v as u8));
                } else {
                    selected.extend_from_slice(&px);
                    activated.extend_from_slice(&px);
                }
            }
        }
        out.push([normal, selected, activated]);
    }
    Ok(out)
}

/// decorations(look, rects, width, height): the drawn parts outside the
/// buttons, none overlapping a button or each other
pub fn decorations(look: &[u8], rects: &[[i64; 4]], width: i64, height: i64) -> Vec<[i64; 4]> {
    let alpha: Vec<u8> = look.iter().skip(3).step_by(4).copied().collect();
    let mut edges: Vec<i64> = vec![0, height];
    for r in rects {
        edges.push(r[1]);
        edges.push(r[3] + 1);
    }
    edges.sort();
    edges.dedup();
    let mut out = vec![];
    for k in 0..edges.len().saturating_sub(1) {
        let (ya, yb) = (edges[k], edges[k + 1]);
        if ya >= yb || ya >= height {
            continue;
        }
        let mut taken: Vec<(i64, i64)> =
            rects.iter().filter(|r| r[1] <= ya && r[3] >= yb - 1).map(|r| (r[0], r[2] + 1)).collect();
        taken.sort();
        let mut free = vec![];
        let mut x = 0;
        for (a, b) in taken {
            if a > x {
                free.push((x, a));
            }
            x = x.max(b);
        }
        if x < width {
            free.push((x, width));
        }
        for (xa, xb) in free {
            let mut piece: Option<[i64; 4]> = None;
            for y in ya..yb {
                let n = alpha.len() as i64;
                let (s, e) = ((y * width + xa).clamp(0, n), (y * width + xb).clamp(0, n));
                let row: &[u8] = if s < e { &alpha[s as usize..e as usize] } else { &[] };
                let lead = row.iter().take_while(|c| **c == 0).count() as i64;
                if lead == row.len() as i64 {
                    if let Some(p) = piece.take() {
                        out.push(p);
                    }
                    continue;
                }
                let trail = row.iter().rev().take_while(|c| **c == 0).count() as i64;
                let (left, right) = (xa + lead, xb - 1 - trail);
                piece = Some(match piece {
                    None => [left, y, right, y],
                    Some(p) => [p[0].min(left), p[1], p[2].max(right), y],
                });
            }
            if let Some(p) = piece {
                out.push(p);
            }
        }
    }
    out
}

/// decoration_buttons(look, rects, width, height, home): each drawn part
/// as a bdmvkit igs.Button (the crate's, §415) that cannot be chosen: the
/// same picture in every state, no commands, every arrow key back to `home`
pub fn decoration_buttons(
    look: &[u8],
    rects: &[[i64; 4]],
    width: i64,
    height: i64,
    home: &str,
) -> Result<Vec<bdmvkit::igs::Button>> {
    let mut out = vec![];
    for (k, [x0, y0, x1, y1]) in decorations(look, rects, width, height).into_iter().enumerate() {
        let mut pic = vec![];
        for y in y0..=y1 {
            for px in x0..=x1 {
                let s = ((y * width + px) * 4) as usize;
                let e = (s + 4).min(look.len());
                pic.extend(straight(&look[s.min(look.len())..e])?);
            }
        }
        out.push(bdmvkit::igs::Button {
            id: format!("~decoration{k}"),
            x: x0,
            y: y0,
            w: x1 - x0 + 1,
            h: y1 - y0 + 1,
            selected: pic.clone(),
            activated: Some(pic.clone()),
            normal: Some(pic),
            commands: vec![],
            nav: ["up", "down", "left", "right"].iter().map(|d| (d.to_string(), home.to_string())).collect(),
            auto: false,
        });
    }
    Ok(out)
}

// -- the Interactive Graphics stream and the menu clip (step 10b, §436) --------------

/// STILL_SECONDS: a still menu's clip; the playlist holds its last picture
pub const STILL_SECONDS: f64 = 1.0;
/// ACQUISITION_POINT: composition_state of the buttons repeated for a player that comes in there
const ACQUISITION_POINT: u8 = 0x40;

/// The commands a menu's button runs (bluray.Nav's `button`, or a pop-up's own).
pub type Commands<'c> = &'c mut dyn FnMut(&crate::model::Button) -> Result<Vec<Vec<u8>>>;

fn shape_in(c: &Json, shape: &[u8]) -> Result<Option<Vec<u8>>> {
    if !c.truthy() {
        return Ok(None);
    }
    let rgba = png4::parse_color(&c.to_str())?;
    let px: Vec<u8> = rgba.iter().map(|v| *v as u8).collect();
    let mut out = Vec::with_capacity(shape.len() * 4);
    for p in shape {
        if *p != 0 {
            out.extend_from_slice(&px);
        } else {
            out.extend_from_slice(&[0, 0, 0, 0]);
        }
    }
    Ok(Some(out))
}

/// again_at(sup, seconds): the buttons `sup` (igs.ig_stream) once more,
/// `seconds` into the clip, as an acquisition point: all of them again for a
/// player that comes in there, and nothing new for one that plays on
pub(crate) fn again_at(sup: &[u8], seconds: f64) -> Vec<u8> {
    let pts = (py::round_i(seconds * 90000.0) as u32).to_be_bytes();
    let (mut out, mut i) = (Vec::with_capacity(sup.len()), 0);
    while i < sup.len() {
        // ("PG", its two times, its kind, its length)
        let end = i + 13 + u16::from_be_bytes([sup[i + 11], sup[i + 12]]) as usize;
        let mut segment = sup[i..end].to_vec();
        segment[2..6].copy_from_slice(&pts);
        if segment[10] == bdmvkit::igs::ICS {
            segment[13 + 7] = ACQUISITION_POINT; // (after the frame's size and rate, and the composition's number)
        }
        out.extend(segment);
        i = end;
    }
    out
}

/// loop_start(menu, rate): when the buttons of a menu that repeats from its
/// loop point come (again): half a picture after its key frame, the first
/// picture at or after the loop point (encode.key_frame_list). A repeat
/// reads the clip from that key frame on, so what lies before it is not seen
/// again (§519)
fn loop_start(menu: &Menu, (num, den): (i64, i64)) -> f64 {
    let at = crate::encode::key_frame_list(&[menu.loop_point]).parse::<f64>().unwrap_or(0.0);
    let us = py::round_i(at * 1_000_000.0);
    let picture = -((-us * num).div_euclid(den * 1_000_000));
    (picture as f64 + 0.5) * den as f64 / num as f64
}

/// The buttons' three states, not chosen, chosen and pressed, each a picture of them all and its colours: for
/// menus whose states are more than one shape in another colour (§581), and for a pop-up menu's frames that are
/// always there, which the disc left out until 2.5
pub type States = [(crate::png4::Canvas, Vec<[i64; 4]>); 3];

fn states(mb: &crate::menu::MenuBuilder, menu: &Menu, geoms: &[crate::menu::ButtonGeom], popup: bool) -> Result<Option<States>> {
    let more = geoms.iter().any(|g| g.light.1 > 0.0) || menu.highlight_text_color.truthy() || menu.buttons.iter().any(|b| b.state_colors.truthy()) || geoms.iter().any(|g| g.idle.is_some());
    if !more && !(popup && menu.normal_color.truthy()) {
        return Ok(None);
    }
    let one = |state: &str| Ok((mb.state_canvas(menu, geoms, state, None, true, false)?, mb.state_palette(menu, geoms, state)?));
    Ok(Some([one("normal")?, one("highlight")?, one("select")?]))
}

/// One of them in a button's area, over the menu's own picture there (a pop-up menu's `look`)
fn state_in((canvas, colours): &(crate::png4::Canvas, Vec<[i64; 4]>), rect: [i64; 4], look: Option<&[u8]>) -> Result<Vec<u8>> {
    let [x0, y0, x1, y1] = rect;
    let mut out = Vec::with_capacity(((x1 - x0 + 1) * (y1 - y0 + 1) * 4).max(0) as usize);
    for y in y0..=y1 {
        for x in x0..=x1 {
            let at = (y * canvas.width + x) as usize;
            let lit = colours[canvas.pixels.get(at).copied().unwrap_or(0) as usize];
            match look.and_then(|l| l.get(at * 4..at * 4 + 4)) {
                Some(px) => {
                    let px = straight(px)?;
                    out.extend(if lit[3] == 0 { px } else { over(&lit, &px).iter().map(|v| *v as u8).collect() });
                }
                None if lit[3] == 0 => out.extend([0; 4]),
                None => out.extend(lit.map(|v| v as u8)),
            }
        }
    }
    Ok(out)
}

/// ig_stream(menu, geoms, canvas, commands, frame_rate, follow_selection,
/// look, again): the menu's buttons as an IG stream (.sup layout), made by
/// bdmvkit's igs.ig_stream from each button's state pictures
#[allow(clippy::too_many_arguments)]
pub fn ig_stream(
    menu: &Menu,
    geoms: &[crate::menu::ButtonGeom],
    canvas: &crate::png4::Canvas,
    lights: Option<&States>,
    commands: Commands,
    frame_rate: i64,
    follow_selection: bool,
    look: Option<&[u8]>,
    again: Option<f64>,
) -> Result<Vec<u8>> {
    use bdmvkit::igs;
    let ids: Vec<&str> = geoms.iter().map(|g| g.id.as_str()).collect();
    let w_canvas = canvas.width;
    let crops = match look {
        Some(l) => {
            let rects: Vec<[i64; 4]> = geoms.iter().map(|g| g.rect).collect();
            Some(popup_states(&menu.highlight_color.to_str(), &menu.select_color.to_str(), &rects, w_canvas, &canvas.pixels, l)?)
        }
        None => None,
    };
    let mut buttons: Vec<igs::Button> = vec![];
    for (k, g) in geoms.iter().enumerate() {
        let [x0, y0, x1, y1] = g.rect;
        let (w, h) = (x1 - x0 + 1, y1 - y0 + 1);
        let (normal, selected, activated) = match (lights, &crops) {
            (Some([n, s, a]), _) => {
                let shown = look.is_some() || menu.normal_color.truthy() || menu.buttons.get(k).is_some_and(|b| b.state_colors.truthy());
                (if shown { Some(state_in(n, g.rect, look)?) } else { None }, Some(state_in(s, g.rect, look)?), Some(state_in(a, g.rect, look)?))
            }
            (None, Some(c)) if !c.is_empty() => {
                let [n, s, a] = c[k].clone();
                (Some(n), Some(s), Some(a))
            }
            _ => {
                let mut shape = vec![];
                for yy in 0..h {
                    let s = ((y0 + yy) * w_canvas + x0).max(0) as usize;
                    let e = (s + w.max(0) as usize).min(canvas.pixels.len());
                    shape.extend_from_slice(&canvas.pixels[s.min(e)..e]);
                }
                (
                    shape_in(&menu.normal_color, &shape)?,
                    shape_in(&menu.highlight_color, &shape)?,
                    shape_in(&menu.select_color, &shape)?,
                )
            }
        };
        let nav: Vec<(String, String)> = ["up", "down", "left", "right"]
            .iter()
            .map(|d| {
                let to = g.nav.get(d).and_then(Json::as_str).filter(|t| ids.contains(t));
                (d.to_string(), to.map_or_else(|| g.id.clone(), str::to_string))
            })
            .collect();
        let Some(b) = menu.buttons.iter().find(|b| b.id == g.id) else {
            return raise("KeyError", py::repr_str(&g.id));
        };
        let cmds = commands(b)?;
        buttons.push(igs::Button {
            id: g.id.clone(),
            x: x0,
            y: y0,
            w,
            h,
            selected: selected.unwrap_or_default(),
            activated,
            normal,
            commands: cmds,
            nav,
            auto: g.auto,
        });
    }
    let default = menu.default_button.as_str().filter(|d| ids.contains(d)).map(str::to_string);
    if let Some(l) = look {
        if menu.popup_shows.as_str().unwrap_or("buttons") == "all" && !buttons.is_empty() {
            let rects: Vec<[i64; 4]> = geoms.iter().map(|g| g.rect).collect();
            let home = default.clone().unwrap_or_else(|| buttons[0].id.clone());
            buttons.extend(decoration_buttons(l, &rects, canvas.width, canvas.height, &home)?);
        }
    }
    let made = |follow_selection| {
        let o = igs::Options {
            frame_rate,
            default: default.as_deref(),
            popup: look.is_some(),
            button_offset: menu.button_offset.f() as i64,
            follow_selection,
            size: (canvas.width, canvas.height),
        };
        igs::ig_stream(&buttons, &o)
    };
    let both = made(follow_selection).and_then(|mut first| {
        if let Some(t) = again {
            first.extend(again_at(&made(true)?, t));
        }
        Ok(first)
    });
    match both {
        Ok(v) => Ok(v),
        Err(e) => {
            let e = crate::bluray::bd_error(e);
            if e.kind == "BdmvError" {
                return crate::errors::oncemore("OncemoreError", format!("menu {}: {}", py::repr_str(&menu.id), e.message), vec![]);
            }
            Err(e)
        }
    }
}

/// popup_stream(project, menu, work, font, commands, frame_rate): `menu`
/// (of the HD project, which `mb` was made with) as a pop-up menu: drawn
/// without its background, its buttons an IG stream with a pop-up
/// composition (.sup)
pub fn popup_stream(mb: &mut crate::menu::MenuBuilder, menu: &Menu, commands: Commands, frame_rate: i64) -> Result<String> {
    use crate::pypath::join;
    let geoms = mb.layout(menu, None)?;
    let canvas = mb.highlight_canvas(&geoms, None, false, &|_| 1)?;
    let lights = states(mb, menu, &geoms, true)?;
    let (inputs, graph) = mb.compose(menu, true, false)?;
    let raw = join(&mb.work, &format!("{}.popup.rgba", menu.id));
    let mut cmd: Vec<String> = vec![mb.ff(), "-hide_banner".into(), "-nostdin".into(), "-y".into()];
    cmd.extend(inputs);
    for x in ["-filter_complex", &graph, "-map", "[out]", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", &raw] {
        cmd.push(x.to_string());
    }
    mb.run(
        &cmd,
        crate::tools::RunOpts {
            cwd: Some(mb.work.clone()),
            log: Some(join(&mb.logs, &format!("menu-{}-popup.log", menu.id))),
            what: Some(format!("ffmpeg (pop-up menu {})", menu.id)),
            timeout: Some(Json::Int(600)),
            ..Default::default()
        },
    )?;
    let look = std::fs::read(&raw).map_err(|e| crate::pypath::os_error(&e, &raw))?;
    if look.len() as i64 != canvas.width * canvas.height * 4 {
        return crate::errors::oncemore(
            "OncemoreError",
            format!("menu {}: the pop-up picture has the wrong size", py::repr_str(&menu.id)),
            vec![],
        );
    }
    let sup = join(&mb.work, &format!("{}.popup.sup", menu.id));
    let data = ig_stream(menu, &geoms, &canvas, lights.as_ref(), commands, frame_rate, false, Some(&look), None)?;
    crate::pyos::write(&sup, &data)?;
    Ok(sup)
}

/// encode_menu(project, menu, work, font, commands, max_bps, fast,
/// on_progress): one menu drawn and encoded as a Blu-ray menu clip; `mb`
/// made with the HD project. {"m2ts", "still", "loop_point", "audio"}
/// (and "still_time")
pub fn encode_menu(
    mb: &mut crate::menu::MenuBuilder,
    menu: &Menu,
    work: &str,
    commands: Commands,
    max_bps: &Json,
    fast: bool,
    on_progress: &mut dyn FnMut(f64),
) -> Result<Json> {
    use crate::bluray;
    use crate::pypath::join;
    use bdmvkit::formats::{AUDIO_PID, IG_PID, VIDEO_PID};
    let fixed = |x: f64| py::fixed(x, 3);
    mb.longest = None;
    let geoms = mb.layout(menu, None)?;
    let canvas = mb.highlight_canvas(&geoms, None, false, &|_| 1)?;
    let lights = states(mb, menu, &geoms, false)?;
    let disc = mb.p.disc.clone();
    let fps = disc.fps();
    let video = disc.bluray_video.as_str().map_or_else(|| disc.bluray_video.to_str(), str::to_string);
    let (_, frame_rate) = bluray::bd_format(fps, &video)?;
    let (num, den) = bluray::bd_fps(fps, &video);
    let still = plays_still(menu);
    let held = still || menu.still;
    // a repeat from the loop point reads the clip from there: the buttons come
    // there again, or there only (buttons_at_loop)
    let again = (menu.loop_point != 0.0 && !held).then(|| loop_start(menu, (num, den)));
    let sup = join(&mb.work, &format!("{}.ig.sup", menu.id));
    // (a repeat reads the buttons again: they take the lit one from the player, or it would be the first each time; §533)
    let follow = mb.p.entry_buttons()?.iter().any(|(k, _)| *k == menu.id) || (!held && !crate::contract::as_1_6());
    let data = ig_stream(menu, &geoms, &canvas, lights.as_ref(), commands, frame_rate, follow, None, again.filter(|_| !menu.buttons_at_loop))?;
    crate::pyos::write(&sup, &data)?;
    let some = |p: &Option<String>| p.as_deref().filter(|x| !x.is_empty()).map(str::to_string);
    let music = match some(&menu.audio) {
        Some(a) => Some(a),
        None => match some(&menu.background_video) {
            Some(bv) if mb.probe(&bv)?.get("has_audio").is_some_and(Json::truthy) => Some(bv),
            _ => None,
        },
    };
    let dur = if still { STILL_SECONDS } else { mb.menu_duration(menu)? };
    let made = disc.uhd.as_ref().map(|_| crate::uhd::Made::plain((num, den), crate::uhd::menu_range(&disc, menu)));
    let mut finish = match &made {
        None => "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1".to_string(),
        Some(m) => crate::uhd::menu_steps(m.range),
    };
    if menu.fade_in != 0.0 && !still {
        finish = format!("fade=t=in:st=0:d={},", fixed(menu.fade_in)) + &finish;
    }
    let mut aout = String::new();
    if menu.fade_out != 0.0 && !still {
        let (vout, a) = crate::menu::fade_out_filters(menu, dur);
        aout = a;
        finish = vout + &finish;
    }
    let (mut inputs, mut graph);
    if some(&menu.background_video).is_some() || crate::menu::animated(menu) {
        let (i, g) = mb.compose(menu, false, true)?;
        inputs = i;
        graph = g.replace("[out]", "[menu]") + &format!(";[menu]{finish}[v]");
    } else {
        let base = mb.render_base(menu)?;
        inputs = vec!["-loop".into(), "1".into(), "-framerate".into(), format!("{num}/{den}"), "-t".into(), fixed(dur), "-i".into(), base];
        graph = format!("[0:v]{finish}[v]");
    }
    let mut n = inputs.iter().filter(|x| *x == "-i").count();
    let mut maps: Vec<String> = vec!["-map".into(), "[v]".into()];
    let mut audio: Vec<String> = vec![];
    if music.is_some() {
        let src = if let Some(a) = some(&menu.audio) {
            inputs.push("-i".into());
            inputs.push(a);
            let s = format!("[{n}:a:0]");
            n += 1;
            s
        } else {
            "[0:a:0]".to_string()
        };
        let mut afade = if menu.fade_in != 0.0 { format!(",afade=t=in:st=0:d={}", fixed(menu.fade_in)) } else { String::new() };
        if menu.fade_out != 0.0 {
            afade += &aout;
        }
        graph += &format!(";{src}aresample=48000{}{afade},apad[a]", crate::menu::music_filters(menu));
        maps.extend(["-map".into(), "[a]".into()]);
        audio = vec!["-c:a".into(), "ac3".into(), "-b:a".into(), "192000".into(), "-ac".into(), "2".into(), "-streamid".into(),
                     format!("1:{AUDIO_PID}")];
    }
    if let Some(t) = again.filter(|_| menu.buttons_at_loop) {
        inputs.extend(["-itsoffset".into(), py::fixed(t, 4)]);
    }
    inputs.extend(["-f".into(), "sup".into(), "-i".into(), sup.clone()]);
    maps.extend(["-map".into(), format!("{n}:0")]);
    let keys: Vec<f64> = if menu.loop_point != 0.0 && !still { vec![menu.loop_point] } else { vec![] };
    let vargs = match &made {
        Some(m) => crate::uhd::x265_args(m, max_bps, fast, &keys, None, false),
        None => bluray::stream_video_args(fps, max_bps, fast, &keys, &video, None, false, false)?,
    };
    let m2ts = join(&mb.work, &format!("{}.m2ts", menu.id));
    let ig_index = if music.is_some() { 2 } else { 1 };
    let mut args = inputs;
    args.extend(["-filter_complex".into(), graph]);
    args.extend(maps);
    args.extend(vargs);
    args.extend(audio);
    args.extend(["-c:s".into(), "copy".into(), "-streamid".into(), format!("0:{VIDEO_PID}"), "-streamid".into(),
                 format!("{ig_index}:{IG_PID}"), "-t".into(), fixed(dur)]);
    args.extend(bluray::m2ts_args_of(&video, &m2ts));
    let log = join(&join(work, "logs"), &format!("menu-{}-bd.log", menu.id));
    let cwd = mb.work.clone();
    let what = format!("ffmpeg (menu {})", menu.id);
    let mut through = bluray::through_nulls();
    mb.encoder(|e| {
        let th: crate::encode::Through = &mut through;
        e.run_ffmpeg(&args, dur, &log, Some(on_progress), Some(&cwd), &what, Some(th))
    })?;
    if made.is_some() {
        crate::uhd::rules_kept(&log)?;
    }
    bdmvkit::encode::patch_ig_stream_type(&m2ts).map_err(bluray::bd_error)?;
    let mut out = vec![
        ("m2ts".to_string(), Json::Str(m2ts)),
        ("still".to_string(), Json::Bool(held)),
        ("loop_point".to_string(), if held { Json::Int(0) } else { Json::Float(menu.loop_point) }),
        ("audio".to_string(), Json::Bool(music.is_some())),
    ];
    if held && !matches!(menu.loop_, Json::Null) {
        let d = mb.menu_duration(menu)?;
        out.push(("still_time".into(), Json::Int(py::round_i(d).clamp(1, 65535))));
    }
    Ok(Json::Obj(out))
}
