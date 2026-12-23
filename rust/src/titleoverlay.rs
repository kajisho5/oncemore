//! Text and pictures over a title (2.0, DECISIONS §492): each is drawn once
//! on the disc's frame by the menus' own drawer, kept as a PNG with its
//! alpha, and laid over the title's picture while it is encoded.

use crate::encode::EDisc;
use crate::errors::{oncemore, raise, Result};
use crate::json::Json;
use crate::menu::{self, Candidates, El, MenuBuilder, Piv, Turn};
use crate::model::{Disc, Picture, Project, Text};
use crate::py;
use crate::pypath::{basename, join};
use crate::tools::{RunOpts, Tools};

#[derive(Clone, Debug)]
pub enum What {
    Text(Text),
    Picture(Picture),
}

/// One text or picture over a title, on the grid of the menus: 720 wide and
/// `grid` high in the title's own `aspect`.
#[derive(Clone, Debug)]
pub struct TitleOverlay {
    pub what: What,
    pub start: f64,
    pub end: Option<f64>,
    pub fade_in: f64,
    pub fade_out: f64,
    pub opacity: f64,
    /// the disc's font, for a text without its own
    pub font: Option<String>,
    pub grid: i64,
    pub aspect: String,
    /// where it stands in the project, for what is said about it
    pub at: String,
}

/// One drawn: a PNG beside the encode's other files and where it goes.
#[derive(Clone, Debug, PartialEq)]
pub struct EOverlay {
    pub file: String,
    pub x: i64,
    pub y: i64,
    pub w: i64,
    pub h: i64,
    pub start: f64,
    pub end: Option<f64>,
    pub fade_in: f64,
    pub fade_out: f64,
}

/// The grid laid on a canvas of square pixels.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Map {
    pub kx: f64,
    pub ox: f64,
    pub ky: f64,
    pub oy: f64,
}

fn aspect(a: &str) -> f64 {
    let p: Vec<f64> = a.split(':').filter_map(|x| x.parse().ok()).collect();
    if p.len() == 2 && p[1] > 0.0 { p[0] / p[1] } else { 16.0 / 9.0 }
}

/// The canvas's width for a frame: its height by its shape
pub fn canvas_width(d: &EDisc) -> i64 {
    py::round_i(d.height as f64 * aspect(&d.aspect) / 2.0) * 2
}

/// A title of another shape than the frame (4:3 on a Blu-ray) keeps to its
/// own picture between the bars.
pub fn map(d: &EDisc, grid: i64, title: &str) -> Map {
    let (w, h, of, own) = (canvas_width(d) as f64, d.height as f64, aspect(&d.aspect), aspect(title));
    let (cw, ch) = if (own - of).abs() < 1e-6 {
        (w, h)
    } else if own < of {
        (h * own, h)
    } else {
        (w, w / own)
    };
    Map { kx: cw / 720.0, ox: (w - cw) / 2.0, ky: ch / grid.max(1) as f64, oy: (h - ch) / 2.0 }
}

impl Map {
    fn x(&self, v: &Json) -> Json {
        Json::Int(py::round_i(self.ox + v.f() * self.kx))
    }
    fn y(&self, v: &Json) -> Json {
        Json::Int(py::round_i(self.oy + v.f() * self.ky))
    }
    fn wide(&self, v: &Json) -> Json {
        if v.truthy() { Json::Int(py::round_i(v.f() * self.kx).max(1)) } else { Json::Null }
    }
    fn high(&self, v: &Json) -> Json {
        if v.truthy() { Json::Int(py::round_i(v.f() * self.ky).max(1)) } else { Json::Null }
    }
    fn len(&self, v: &Json, least: i64) -> Json {
        Json::Int(py::round_i(v.f() * self.ky).max(least))
    }

    fn text(&self, t: &Text) -> Text {
        let mut t = t.clone();
        (t.x, t.y, t.width, t.height) = (self.x(&t.x), self.y(&t.y), self.wide(&t.width), self.high(&t.height));
        t.size = self.len(&t.size, 2);
        t.line_spacing = self.len(&t.line_spacing, i64::MIN);
        let st = &mut t.style;
        if st.outline.truthy() {
            st.outline_width = self.len(&st.outline_width, 1);
        }
        st.shadow_offset = if st.shadow_offset.truthy() { self.len(&st.shadow_offset, 1) } else { Json::Int(0) };
        st.letter_spacing = self.len(&st.letter_spacing, i64::MIN);
        t
    }
}

fn plain_disc(name: &str, w: i64, h: i64) -> Disc {
    Disc {
        label: "TITLE".into(), standard: "NTSC".into(), aspect: name.into(), target: Json::Null, first_play: None, name: None,
        written: None, font: None, video_bitrate: Json::Null, subtitle_style: Json::Null, title_key: None, rom_files: vec![],
        bluray_target: Json::Null, bluray_video: Json::Null, bluray_quality: Json::Null, bluray_hardware: false,
        bluray_end_black: Json::Null, web_height: Json::Null, web_quality: Json::Null, web_audio_bitrate: Json::Null,
        subtitles_off: false, format: Json::str("dvd"), layer_break: None, thumbnail_offset: 0.0, output_folder: Json::Null,
        burn_speed: Json::Null, hd: Some((w, h, 1.0, 1.0)), avchd_video: "usual".into(), uhd: None,
    }
}

fn sig(path: Option<&str>) -> Json {
    path.map_or(Json::Null, |p| crate::buildflow::file_sig(Some(p)))
}

impl TitleOverlay {
    /// What its picture is made of, without when it is shown: a bar moved in
    /// the timeline draws nothing again.
    fn drawn_from(&self) -> Json {
        let (body, files) = match &self.what {
            What::Text(t) => (format!("{t:?}"), vec![sig(t.style.font.as_deref().or(self.font.as_deref()))]),
            What::Picture(p) => (format!("{p:?}"), vec![sig(p.file.as_deref())]),
        };
        Json::Arr(vec![Json::Str(body), Json::Arr(files), Json::Float(self.opacity), Json::Int(self.grid), Json::str(&self.aspect)])
    }

    /// The name of its picture on this frame, less its place
    fn name(&self, d: &EDisc) -> String {
        let mut h = crate::sha256::Sha256::new();
        let frame = format!("1 {}x{} {}", d.width, d.height, d.aspect);
        h.update(crate::json::dumps(&Json::Arr(vec![self.drawn_from(), Json::Str(frame)])).as_bytes());
        format!("ov-{}", &h.hex()[..16])
    }

    fn placed(&self, file: String, b: [i64; 4]) -> EOverlay {
        EOverlay {
            file, x: b[0], y: b[1], w: b[2], h: b[3],
            start: self.start, end: self.end, fade_in: self.fade_in, fade_out: self.fade_out,
        }
    }
}

/// What names its picture on a frame: the same name, the same picture
pub fn name_of(o: &TitleOverlay, d: &EDisc) -> String {
    o.name(d)
}

/// What a title's cache key holds of its overlays: nothing without any.
pub fn title_key(t: &crate::model::Title) -> Option<Json> {
    (!t.overlays.is_empty()).then(|| {
        Json::Arr(
            t.overlays
                .iter()
                .map(|o| {
                    let end = o.end.map_or(Json::Null, Json::Float);
                    Json::Arr(vec![o.drawn_from(), Json::Float(o.start), end, Json::Float(o.fade_in), Json::Float(o.fade_out)])
                })
                .collect(),
        )
    })
}

/// What is said of a title's overlays once its length is known.
pub fn notes(t: &crate::model::Title, length: &Json) -> Vec<(String, Json)> {
    if matches!(length, Json::Null) {
        return vec![];
    }
    t.overlays.iter().filter(|o| o.start >= length.f()).map(|o| (outside_time(&o.at), Json::Obj(vec![("code".into(), Json::str("overlay_outside_time"))]))).collect()
}

/// The sentence for one that is never shown
pub fn outside_time(at: &str) -> String {
    format!("{at}: it is outside the part of the title that plays, so it is not shown")
}

/// The files a title's overlays need: pictures and fonts (to copy them with
/// a title, or to say that one is missing).
pub fn files(t: &crate::model::Title) -> Vec<String> {
    t.overlays
        .iter()
        .filter_map(|o| match &o.what {
            What::Text(x) => x.style.font.clone(),
            What::Picture(p) => p.file.clone(),
        })
        .collect()
}

/// The font a text is drawn with: its own, else the disc's, else one of this
/// computer's that has its letters. Refused as the menus refuse it.
fn font_of(o: &TitleOverlay, t: &Text, env: Option<&str>, candidates: &Candidates) -> Result<String> {
    let own = t.style.font.as_deref();
    let r = menu::find_font(own.or(o.font.as_deref()), &t.text.to_str(), if own.is_some() { None } else { env }, candidates)
        .and_then(|f| {
            let face = menu::face_of(&f, t.style.bold, t.style.italic, &crate::gui::sys::SysFc)?;
            let lack = crate::fontcheck::missing(&face, &t.text.to_str())?;
            if !lack.is_empty() {
                let chars: String = lack.iter().take(12).collect();
                return oncemore(
                    "OncemoreError",
                    format!("font {} has no glyphs for: {chars}", basename(&face)),
                    vec![
                        ("hint", Json::str("Pick a font that covers these characters.")),
                        ("code", Json::str("font_lacks")),
                        ("params", Json::Obj(vec![("font".into(), Json::Str(basename(&face))), ("chars".into(), Json::Str(chars))])),
                    ],
                );
            }
            Ok(f)
        });
    r.map_err(|e| said_at(&o.at, e))
}

/// `{at}: ` before what the menus' drawer says, its code and hint kept
fn said_at(at: &str, mut e: crate::errors::PyErr) -> crate::errors::PyErr {
    if !e.message.starts_with(at) {
        e.message = format!("{at}: {}", e.message);
    }
    e
}

/// Every text's font looked for before anything is encoded
pub fn check_fonts(p: &Project, env: Option<&str>, candidates: &Candidates) -> Result<()> {
    for o in p.titles.iter().flat_map(|t| &t.overlays) {
        if let What::Text(t) = &o.what {
            font_of(o, t, env, candidates)?;
        }
    }
    Ok(())
}

fn size_of(b: &mut MenuBuilder, path: &str, at: &str) -> Result<(f64, f64)> {
    let info = b.probe(path)?;
    let (w, h) = (info.get("width").map_or(0.0, Json::f), info.get("height").map_or(0.0, Json::f));
    if w > 0.0 && h > 0.0 {
        return Ok((w, h));
    }
    oncemore(
        "ProjectError",
        format!("{at}: cannot read {} as a picture", basename(path)),
        vec![("code", Json::str("overlay_picture")), ("params", Json::Obj(vec![("file".into(), Json::Str(basename(path)))]))],
    )
}

/// The part of ffmpeg's graph that draws one overlay over a plain colour, on
/// the whole frame: from `[k:v]` for a picture. None: nothing of it is there.
fn drawing(b: &mut MenuBuilder, o: &TitleOverlay, k: usize, input: usize, m: &Map, d: &EDisc) -> Result<Option<String>> {
    let (w, h) = (canvas_width(d), d.height);
    let to_frame = if w == d.width { ",format=rgb24".to_string() } else { format!(",format=gbrp,scale={}:{h}:flags=bilinear,format=rgb24", d.width) };
    let mut out = vec![];
    let colours = ["0x000000", "0xFFFFFF"];
    match &o.what {
        What::Text(t) => {
            let t = m.text(t);
            let draw = b.title_text(&format!("over{k}"), &t)?;
            let turn = El::Text(&t).turn();
            let pivot = if turn.on() {
                match b.pivot(&format!("over{k}"), Piv::El(El::Text(&t), 0)) {
                    Ok(p) => Some(p),
                    // (a turned text wholly outside the frame)
                    Err(e) if e.kind == "ProjectError" => return Ok(None),
                    Err(e) => return Err(e),
                }
            } else {
                None
            };
            for (i, c) in colours.iter().enumerate() {
                let flat = format!("color=c={c}:s={w}x{h}:r=1:d=1,format=rgb24");
                out.push(match pivot {
                    None => format!("{flat},{draw}{to_frame}[d{k}_{i}]"),
                    Some((cx, cy, r)) => format!(
                        "{flat},{draw},pad={}:{}:{r}:{r}:color={c},crop={}:{}:{cx}:{cy},{},format=rgb24[l{k}_{i}];{flat}[c{k}_{i}];\
                         [c{k}_{i}][l{k}_{i}]overlay={}:{}:format=rgb{to_frame}[d{k}_{i}]",
                        w + 2 * r, h + 2 * r, 2 * r, 2 * r, turn.filters(c), cx - r, cy - r
                    ),
                });
            }
        }
        What::Picture(p) => {
            let file = p.file.clone().unwrap_or_default();
            let wide = (p.w.f() * m.kx).max(1.0);
            let high = if p.h.truthy() {
                p.h.f() * m.ky
            } else {
                let (iw, ih) = size_of(b, &file, &o.at)?;
                let (cw, ch) = p.adjust.as_ref().and_then(|a| a.crop.as_ref()).map_or((1.0, 1.0), |c| (c[2].f(), c[3].f()));
                wide * (ih * ch) / (iw * cw)
            }
            .max(1.0);
            let (x, y) = (m.ox + p.x.f() * m.kx, m.oy + p.y.f() * m.ky);
            let (pw, ph) = (py::round_i(wide).max(1), py::round_i(high).max(1));
            let turn = Turn { rotate: p.rotate, flip: p.flip.clone() };
            let (mut px, mut py_, mut r) = (py::round_i(x), py::round_i(y), 0);
            if turn.on() {
                r = (wide.hypot(high) / 2.0).ceil() as i64 + 4;
                (px, py_) = (py::round_i(x + wide / 2.0) - r, py::round_i(y + high / 2.0) - r);
            }
            out.push(format!("[{input}:v]{}format=rgba,split[s{k}_0][s{k}_1]", menu::adjust_filter(p.adjust.as_ref(), ",")));
            for (i, c) in colours.iter().enumerate() {
                // (laid on its colour before it is made smaller: no dark edge
                // comes out of its clear parts)
                let mut fit = format!("format=gbrp,scale={pw}:{ph}");
                if turn.on() {
                    fit += &format!(",pad={}:{}:(ow-iw)/2:(oh-ih)/2:color={c},{}", 2 * r, 2 * r, turn.filters(c));
                }
                out.push(format!(
                    "[s{k}_{i}]split[a{k}_{i}][b{k}_{i}];[a{k}_{i}]format=rgb24,drawbox=x=0:y=0:w=iw:h=ih:color={c}:t=fill[k{k}_{i}];\
                     [k{k}_{i}][b{k}_{i}]overlay=0:0:format=rgb,{fit},format=rgb24[l{k}_{i}];color=c={c}:s={w}x{h}:r=1:d=1,format=rgb24[c{k}_{i}];\
                     [c{k}_{i}][l{k}_{i}]overlay={px}:{py_}:format=rgb{to_frame}[d{k}_{i}]"
                ));
            }
        }
    }
    out.push(format!("[d{k}_0][d{k}_1]vstack[z{k}]"));
    Ok(Some(out.join(";")))
}

/// One frame drawn on black and on white (RGB, one under the other) as RGBA:
/// white less black is what shows through. Cut to what is there, at an even
/// place; None: nothing is there.
pub fn from_two(rgb: &[u8], w: usize, h: usize, opacity: f64) -> Option<([i64; 4], Vec<u8>)> {
    let (black, white) = rgb.split_at(w * h * 3);
    let mut px = vec![0u8; w * h * 4];
    let (mut x0, mut y0, mut x1, mut y1) = (w, h, 0, 0);
    for (i, (b, v)) in black.chunks_exact(3).zip(white.chunks_exact(3)).enumerate() {
        let through: i32 = (0..3).map(|c| v[c] as i32 - b[c] as i32).sum();
        let a = (255.0 - through as f64 / 3.0).clamp(0.0, 255.0);
        // (one step of 255 is what rounding leaves on a clear place)
        if a < 1.5 {
            continue;
        }
        let o = &mut px[i * 4..i * 4 + 4];
        for c in 0..3 {
            o[c] = (b[c] as f64 * 255.0 / a).round().min(255.0) as u8;
        }
        o[3] = (a * opacity).round().clamp(0.0, 255.0) as u8;
        if o[3] == 0 {
            continue;
        }
        let (x, y) = (i % w, i / w);
        (x0, y0, x1, y1) = (x0.min(x), y0.min(y), x1.max(x + 1), y1.max(y + 1));
    }
    if x1 <= x0 {
        return None;
    }
    (x0, y0) = (x0 & !1, y0 & !1);
    (x1, y1) = ((x1 + 1 & !1).min(w), (y1 + 1 & !1).min(h));
    let mut cut = Vec::with_capacity((x1 - x0) * (y1 - y0) * 4);
    for y in y0..y1 {
        cut.extend_from_slice(&px[(y * w + x0) * 4..(y * w + x1) * 4]);
    }
    Some(([x0 as i64, y0 as i64, (x1 - x0) as i64, (y1 - y0) as i64], cut))
}

/// A picture drawn before: its name holds its place (`…_x_y_w_h.png`;
/// `…_none`: it is outside the frame).
fn found(folder: &str, name: &str) -> Option<Option<(String, [i64; 4])>> {
    for e in std::fs::read_dir(folder).ok()?.flatten() {
        let f = e.file_name().to_string_lossy().into_owned();
        let Some(rest) = f.strip_prefix(name) else { continue };
        if rest == "_none" {
            return Some(None);
        }
        let n: Vec<i64> = rest.strip_suffix(".png").unwrap_or("").split('_').skip(1).filter_map(|x| x.parse().ok()).collect();
        if let [x, y, w, h] = n[..] {
            return Some(Some((f, [x, y, w, h])));
        }
    }
    None
}

/// Every overlay's picture for this frame, in `folder` (each drawn once), in
/// the project's order; None for one that is wholly outside the frame.
pub fn draw(t: &mut Tools, overlays: &[TitleOverlay], d: &EDisc, work: &str, folder: &str) -> Result<Vec<Option<EOverlay>>> {
    crate::pyos::makedirs(folder, true)?;
    let names: Vec<String> = overlays.iter().map(|o| o.name(d)).collect();
    let todo: Vec<usize> = (0..overlays.len())
        .filter(|i| !names[..*i].contains(&names[*i]) && found(folder, &names[*i]).is_none())
        .collect();
    if !todo.is_empty() {
        let bytes = (d.width * d.height * 6) as usize;
        let env = crate::settings::Env::getenv(&*t.host, "ONCEMORE_FONT");
        let home = crate::settings::Env::getenv(&*t.host, "HOME").unwrap_or_default();
        let candidates = crate::clirun::font_candidates(&home);
        for group in todo.chunks((48_000_000 / bytes).max(1)) {
            let disc = plain_disc(&d.aspect, canvas_width(d), d.height);
            let p = Project {
                path: String::new(), base_dir: work.into(), disc, titles: vec![], menus: vec![], warnings: vec![], playlists: vec![], scripts: vec![],
            };
            let fc = crate::gui::sys::SysFc;
            let mut b = MenuBuilder::new(&p, &join(work, "overlays"), false, None, t, &fc, candidates.clone())?;
            let (mut cmd, mut graphs, mut drawn) = (vec![b.ff(), "-hide_banner".into(), "-nostdin".into(), "-y".into()], vec![], vec![]);
            let mut inputs = 0;
            for &i in group {
                let mut o = overlays[i].clone();
                if let What::Text(x) = &mut o.what {
                    let font = font_of(&overlays[i], x, env.as_deref(), &candidates)?;
                    x.style.font = Some(font);
                }
                let m = map(d, o.grid, &o.aspect);
                match drawing(&mut b, &o, i, inputs, &m, d).map_err(|e| said_at(&o.at, e))? {
                    None => none(folder, &names[i])?,
                    Some(g) => {
                        if let What::Picture(x) = &o.what {
                            cmd.extend(["-i".to_string(), x.file.clone().unwrap_or_default()]);
                            inputs += 1;
                        }
                        graphs.push(g);
                        drawn.push(i);
                    }
                }
            }
            if drawn.is_empty() {
                continue;
            }
            let all: String = drawn.iter().map(|i| format!("[z{i}]")).collect();
            graphs.push(format!("{all}concat=n={}[out]", drawn.len()));
            let raw = join(&b.work, "drawn.rgb");
            cmd.extend(["-filter_complex".to_string(), graphs.join(";"), "-map".into(), "[out]".into(), "-frames:v".into(), drawn.len().to_string()]);
            cmd.extend(["-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo"].map(String::from));
            cmd.push(raw.clone());
            let (cwd, log) = (Some(b.work.clone()), Some(join(&b.logs, "overlays.log")));
            crate::tools::run(b.t, &cmd, RunOpts { cwd, log, what: Some("ffmpeg (text and pictures over a title)".into()), timeout: Some(Json::Int(600)), ..Default::default() })?;
            let data = std::fs::read(&raw).map_err(|e| crate::pypath::os_error(&e, &raw))?;
            let _ = std::fs::remove_file(&raw);
            if data.len() != bytes * drawn.len() {
                return raise("OncemoreError", format!("ffmpeg drew {} bytes of text and pictures, not {}", data.len(), bytes * drawn.len()));
            }
            for (part, &i) in data.chunks_exact(bytes).zip(&drawn) {
                match from_two(part, d.width as usize, d.height as usize, overlays[i].opacity) {
                    None => none(folder, &names[i])?,
                    Some(([x, y, w, h], px)) => {
                        let png = crate::psd::png_bytes(w, h, &px)?;
                        put(folder, &format!("{}_{x}_{y}_{w}_{h}.png", names[i]), &png)?;
                    }
                }
            }
        }
    }
    Ok(overlays.iter().zip(&names).map(|(o, n)| found(folder, n).flatten().map(|(f, b)| o.placed(f, b))).collect())
}

fn none(folder: &str, name: &str) -> Result<()> {
    put(folder, &format!("{name}_none"), b"")
}

/// Written beside its place and then named: another build may read it
fn put(folder: &str, name: &str, data: &[u8]) -> Result<()> {
    let (to, tmp) = (join(folder, name), join(folder, &format!(".{name}.{}", std::process::id())));
    std::fs::write(&tmp, data).and_then(|_| std::fs::rename(&tmp, &to)).map_err(|e| crate::pypath::os_error(&e, &to))
}

/// The pictures for an encode: drawn (or found) in `folder`, and beside the
/// encode's own files, where ffmpeg runs, under names nothing has to quote;
/// and what is said of those that are not on the frame.
pub fn ready(t: &mut Tools, overlays: &[TitleOverlay], d: &EDisc, work: &str, folder: Option<&str>) -> Result<(Vec<EOverlay>, Vec<String>)> {
    if overlays.is_empty() {
        return Ok((vec![], vec![]));
    }
    let own = join(work, "overlays");
    let folder = folder.unwrap_or(&own);
    let (mut out, mut outside) = (vec![], vec![]);
    for (o, e) in overlays.iter().zip(draw(t, overlays, d, work, folder)?) {
        match e {
            Some(e) => out.push(e),
            None => outside.push(format!("{}: it is outside the picture, so it is not seen", o.at)),
        }
    }
    for o in &out {
        let (from, to) = (join(folder, &o.file), join(work, &o.file));
        if !crate::pyos::isfile(&to) {
            std::fs::copy(&from, &to).map_err(|e| crate::pypath::os_error(&e, &to))?;
        }
    }
    Ok((out, outside))
}

/// The filters that lay the overlays over a picture running at `rate`:
/// after `[from]` (nothing: the chain goes on), the last one unlabelled so
/// that the chain can go on. `step`: the pictures of one frame of the disc
/// (2 while fields are still to be woven). The first of the list lies under
/// the others.
pub fn graph(list: &[EOverlay], from: &str, rate: (i64, i64), step: i64, length: f64, matrix: &str, pix: &str) -> String {
    let own = format!("scale=out_color_matrix={matrix}:out_range=tv,format=yuva{}", &pix[3..]);
    graph_in(list, from, rate, step, length, &own, pix)
}

/// ... `own`: the filters from an overlay's colours to the picture's
pub fn graph_in(list: &[EOverlay], from: &str, rate: (i64, i64), step: i64, length: f64, own: &str, pix: &str) -> String {
    let (n, d) = rate;
    let at = |t: f64| py::round_i(t * n as f64 / d as f64 / step as f64) * step;
    let total = at(length).max(step);
    let blend = pix.trim_end_matches("p10le").trim_end_matches('p').to_string() + if pix.ends_with("10le") { "p10" } else { "" };
    let mut out = vec![];
    let mut cur = from.to_string();
    let shown: Vec<(&EOverlay, i64, i64)> = list
        .iter()
        .map(|o| {
            let a = at(o.start);
            (o, a, o.end.map_or(total.max(a + step), at).max(a + step))
        })
        .filter(|(_, a, b)| *b > 0 && *a < total)
        .collect();
    if shown.is_empty() {
        return format!("{from}null");
    }
    for (k, (o, a, b)) in shown.iter().enumerate() {
        let (a, b) = (*a, *b);
        let mut pic = format!("movie={},{own}", o.file);
        let long = b - a;
        let frames = |s: f64| s.max(0.0) * n as f64 / d as f64;
        let (mut fi, mut fo) = (frames(o.fade_in), frames(o.fade_out));
        if fi + fo > long as f64 {
            let k = long as f64 / (fi + fo);
            (fi, fo) = (fi * k, fo * k);
        }
        let (fi, fo) = (fi.floor() as i64, fo.floor() as i64);
        let mut opts = String::new();
        if fi > 0 || fo > 0 {
            pic += &format!(",loop=loop=-1:size=1,setpts=N/({n}/{d})/TB,trim=end_frame={long}");
            if fi > 0 {
                pic += &format!(",fade=t=in:s=0:n={fi}:alpha=1");
            }
            if fo > 0 {
                pic += &format!(",fade=t=out:s={}:n={fo}:alpha=1", long - fo);
            }
            if a < 0 {
                pic += &format!(",trim=start_frame={}", -a);
            }
            pic += &format!(",setpts=PTS-STARTPTS+{}/({n}/{d})/TB", a.max(0));
            opts += ":eof_action=pass";
        } else if a > 0 || b < total {
            opts += &format!(":enable='between(n,{},{})'", a.max(0), b - 1);
        }
        let into = format!("[ovp{k}]");
        if k == 0 && from.is_empty() {
            out.push(format!("null{into}"));
            cur = into;
        } else if k > 0 {
            let last = out.len() - 1;
            out[last] += &into;
            cur = into;
        }
        out.push(format!("{pic}[ovi{k}]"));
        out.push(format!("{cur}[ovi{k}]overlay={}:{}{opts}:format={blend}", o.x, o.y));
    }
    out.join(";")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn frame(w: i64, h: i64, a: &str) -> EDisc {
        EDisc { standard: "NTSC".into(), width: w, height: h, fps: (30000, 1001), dar: aspect(a), aspect: a.into(), matrix: None, range: None }
    }

    #[test]
    fn the_grid_on_each_frame() {
        let m = map(&frame(1920, 1080, "16:9"), 480, "16:9");
        assert_eq!((m.ox, m.ky, (m.kx * 720.0).round()), (0.0, 2.25, 1920.0));
        let m = map(&frame(1920, 1080, "16:9"), 576, "4:3");
        assert_eq!((m.kx, m.ox, m.ky), (2.0, 240.0, 1.875));
        let m = map(&frame(720, 480, "16:9"), 480, "16:9");
        assert_eq!((m.kx * 720.0, m.ox, m.ky), (854.0, 0.0, 1.0));
    }

    #[test]
    fn what_shows_through_is_its_alpha() {
        // (4 x 2: one half-clear red at (3, 1), one that is not there)
        let (mut b, mut w) = (vec![0u8; 24], vec![255u8; 24]);
        (b[21], w[21], w[22], w[23]) = (128, 255, 127, 127);
        let mut both = b;
        both.extend(w);
        let (at, px) = from_two(&both, 4, 2, 1.0).unwrap();
        assert_eq!(at, [2, 0, 2, 2]);
        assert!((px[15] as i32 - 85 * 2).abs() <= 1 || px[15] == 170 || px[15] == 128, "{px:?}");
        assert!(from_two(&[&[0u8; 24][..], &[255u8; 24][..]].concat(), 4, 2, 1.0).is_none());
    }

    fn one(start: f64, end: Option<f64>, fi: f64, fo: f64) -> EOverlay {
        EOverlay { file: "ov-1.png".into(), x: 4, y: -2, w: 10, h: 10, start, end, fade_in: fi, fade_out: fo }
    }

    #[test]
    fn three_forms() {
        let g = |o: EOverlay, step| graph(&[o], "[cv]", (30 * step, 1), step, 10.0, "bt601", "yuv420p");
        let pic = "movie=ov-1.png,scale=out_color_matrix=bt601:out_range=tv,format=yuva420p";
        assert_eq!(g(one(0.0, None, 0.0, 0.0), 1), format!("{pic}[ovi0];[cv][ovi0]overlay=4:-2:format=yuv420"));
        assert_eq!(g(one(2.0, Some(4.0), 0.0, 0.0), 1), format!("{pic}[ovi0];[cv][ovi0]overlay=4:-2:enable='between(n,60,119)':format=yuv420"));
        assert_eq!(
            g(one(-1.0, Some(2.0), 2.0, 2.0), 2),
            format!("{pic},loop=loop=-1:size=1,setpts=N/(60/1)/TB,trim=end_frame=180,fade=t=in:s=0:n=90:alpha=1,fade=t=out:s=90:n=90:alpha=1,\
                     trim=start_frame=60,setpts=PTS-STARTPTS+0/(60/1)/TB[ovi0];[cv][ovi0]overlay=4:-2:eof_action=pass:format=yuv420")
        );
        assert_eq!(g(one(11.0, None, 0.0, 0.0), 1), "[cv]null");
        let two = graph(&[one(0.0, None, 0.0, 0.0), one(0.0, None, 0.0, 0.0)], "", (25, 1), 1, 1.0, "bt709", "yuv420p10le");
        assert!(two.starts_with("null[ovp0];movie=") && two.contains("[ovp0][ovi0]overlay=4:-2:format=yuv420p10[ovp1];") && two.ends_with("format=yuv420p10"), "{two}");
        assert!(two.contains("format=yuva420p10le"), "{two}");
    }
}
