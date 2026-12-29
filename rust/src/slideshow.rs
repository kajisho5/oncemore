//! oncemore.slideshow (DECISIONS §409): a slideshow's timings, its random
//! transitions, the ffmpeg filter graph that draws it, the cache name of the
//! render, the fit to its music and the render's runs of ffmpeg (which the
//! caller makes: SlideHost). The values are kept as Python has them (an int
//! duration stays an int), as the Slideshow a case gives is not checked.

use crate::errors::{oncemore, raise, Result};
use crate::json::{self, Json};
use crate::model::Disc;
use crate::pypath::{basename, dirname, join, splitext};
use crate::pyrandom::Random;
use crate::sha256::Sha256;
use crate::{clips, linkfx, py, pyos};


pub const CACHE_VERSION: i64 = 1;
pub const CHUNK: usize = 60;

#[derive(Clone, Debug)]
pub struct Slide {
    pub image: Json,
    pub duration: Json,
    pub fit: Json,
    pub transition: Json,
    pub transition_duration: Json,
    pub pan_zoom: Json,
}

#[derive(Clone, Debug)]
pub struct Show {
    pub slides: Vec<Slide>,
    pub transition: Json,
    pub transition_duration: Json,
    pub pan_zoom: Json,
    pub audio_fade: Json,
    pub audio: Json,
    pub background_color: Json,
    pub fit: Json,
    pub fit_to_audio: Json,
    pub advance: Json,
    pub auto_chapters: Json,
    pub music_length: Json,
}

fn g(v: &Json, k: &str, d: Json) -> Json {
    v.get(k).cloned().unwrap_or(d)
}

impl Show {
    /// Slideshow(slides=[Slide(**s)], **d)
    pub fn from_json(d: &Json) -> Show {
        let slides = d
            .get("slides")
            .and_then(Json::as_arr)
            .cloned()
            .unwrap_or_default()
            .iter()
            .map(|s| Slide {
                image: g(s, "image", Json::Null),
                duration: g(s, "duration", Json::Float(5.0)),
                fit: g(s, "fit", Json::Null),
                transition: g(s, "transition", Json::Null),
                transition_duration: g(s, "transition_duration", Json::Null),
                pan_zoom: g(s, "pan_zoom", Json::Null),
            })
            .collect();
        Show {
            slides,
            transition: g(d, "transition", Json::str("crossfade")),
            transition_duration: g(d, "transition_duration", Json::Float(1.0)),
            pan_zoom: g(d, "pan_zoom", Json::Bool(false)),
            audio_fade: g(d, "audio_fade", Json::Float(2.0)),
            audio: g(d, "audio", Json::Null),
            background_color: g(d, "background_color", Json::str("#000000")),
            fit: g(d, "fit", Json::str("fit")),
            fit_to_audio: g(d, "fit_to_audio", Json::Bool(false)),
            advance: g(d, "advance", Json::str("auto")),
            auto_chapters: g(d, "auto_chapters", Json::Bool(true)),
            music_length: g(d, "music_length", Json::Null),
        }
    }

    /// The project's slideshow (model) as Python has it
    pub fn from_model(m: &crate::model::Slideshow) -> Show {
        Show {
            slides: m
                .slides
                .iter()
                .map(|s| Slide {
                    image: s.image.as_deref().map_or(Json::Null, Json::str),
                    duration: Json::Float(s.duration),
                    fit: s.fit.clone(),
                    transition: s.transition.clone(),
                    transition_duration: s.transition_duration.clone(),
                    pan_zoom: s.pan_zoom.clone(),
                })
                .collect(),
            transition: m.transition.clone(),
            transition_duration: Json::Float(m.transition_duration),
            pan_zoom: m.pan_zoom.clone(),
            audio_fade: Json::Float(m.audio_fade),
            audio: m.audio.clone(),
            background_color: m.background_color.clone(),
            fit: m.fit.clone(),
            fit_to_audio: Json::Bool(m.fit_to_audio),
            advance: m.advance.clone(),
            auto_chapters: Json::Bool(m.auto_chapters),
            music_length: m.music_length.clone(),
        }
    }

    /// Slideshow.music
    pub fn music(&self) -> Result<Vec<Json>> {
        match &self.audio {
            a if !a.truthy() => Ok(vec![]),
            Json::Str(_) => Ok(vec![self.audio.clone()]),
            Json::Arr(items) => Ok(items.clone()),
            Json::Obj(o) => Ok(o.iter().map(|(k, _)| Json::str(k)).collect()),
            other => raise("TypeError", format!("'{}' object is not iterable", other.class())),
        }
    }

    /// Slideshow.duration
    pub fn duration(&self, compensated: bool) -> Result<Json> {
        py_sum(self.slides.iter().map(|s| s.duration.clone()), compensated)
    }

    fn slide(&self, k: i64) -> Result<&Slide> {
        let n = self.slides.len() as i64;
        let i = if k < 0 { k + n } else { k };
        if i < 0 || i >= n {
            return raise("IndexError", "list index out of range");
        }
        Ok(&self.slides[i as usize])
    }

    /// pan_zoom_of(k)
    pub fn pan_zoom_of(&self, k: i64) -> Result<Json> {
        let own = &self.slide(k)?.pan_zoom;
        if matches!(own, Json::Null) {
            return Ok(self.pan_zoom.clone());
        }
        if *own == Json::Bool(false) {
            return Ok(Json::Bool(false));
        }
        let mut base = match &self.pan_zoom {
            Json::Obj(o) => o.clone(),
            _ => vec![],
        };
        if let Json::Obj(o) = own {
            for (k, v) in o {
                json::set(&mut base, k, v.clone());
            }
        }
        Ok(if base.is_empty() { Json::Bool(true) } else { Json::Obj(base) })
    }

    /// zoom(k, frames)
    pub fn zoom(&self, k: i64, frames: &Json) -> Result<String> {
        let mine = self.pan_zoom_of(k)?;
        let pz = if let Json::Obj(_) = mine { mine } else { Json::Obj(vec![]) };
        let a = g(&pz, "amount", Json::Float(0.10));
        let way = g(&pz, "direction", Json::str("alternate"));
        let grow = if way == Json::str("alternate") { k.rem_euclid(2) == 0 } else { way == Json::str("in") };
        let af = num(&a)?;
        let two = match &a {
            Json::Int(_) | Json::Bool(_) => true,
            _ => py::round_to(af, 2) == af,
        };
        let p = if two { 2 } else { 3 };
        let (a_s, top) = (py::fixed(af, p), py::fixed(1.0 + af, p));
        let frames = frames.to_str();
        Ok(if grow { format!("1+{a_s}*on/{frames}") } else { format!("{top}-{a_s}*on/{frames}") })
    }

    /// starts(): the slides' start times
    pub fn starts(&self) -> Result<Vec<f64>> {
        let mut out = vec![];
        let mut t = 0.0;
        for s in &self.slides {
            out.push(py::round_to(t, 3));
            t += num(&s.duration)?;
        }
        Ok(out)
    }

    /// chapter_times(): where each slide is all there, the transition into it over (§542)
    pub fn chapter_times(&self) -> Result<Vec<f64>> {
        let fades = self.fades();
        let at = |(k, t): (usize, f64)| Ok(py::round_to(t + if k > 0 { num(&fades[k - 1])? } else { 0.0 }, 3));
        self.starts()?.into_iter().enumerate().map(at).collect()
    }

    /// changes(): each picture's xfade into the next (None: a cut)
    pub fn changes(&self) -> Vec<Json> {
        let n = self.slides.len();
        let mut out = vec![];
        for (k, s) in self.slides.iter().take(n.saturating_sub(1)).enumerate() {
            let mut name = if s.transition.truthy() { s.transition.clone() } else { self.transition.clone() };
            if name == Json::str("random") {
                let mut names: Vec<&str> = linkfx::TRANSITIONS.iter().map(|(k, _)| *k).collect();
                names.sort();
                let mut r = Random::from_str(&format!("{n}:{k}"));
                name = Json::str(names[r.randint(0, names.len() as i64 - 1) as usize]);
            }
            out.push(linkfx::transition(&name).map_or(Json::Null, Json::str));
        }
        out
    }

    /// fades()
    pub fn fades(&self) -> Vec<Json> {
        let mut out: Vec<Json> = self
            .changes()
            .iter()
            .zip(&self.slides)
            .map(|(c, slide)| {
                if !c.truthy() {
                    Json::Float(0.0)
                } else if slide.transition_duration != Json::Null {
                    slide.transition_duration.clone()
                } else {
                    self.transition_duration.clone()
                }
            })
            .collect();
        out.push(Json::Float(0.0));
        out
    }

    /// fade: the longest transition
    pub fn fade(&self) -> Result<Json> {
        if self.slides.is_empty() {
            return Ok(Json::Float(0.0));
        }
        let mut best: Option<Json> = None;
        for f in self.fades() {
            best = Some(match best {
                None => f,
                Some(b) => {
                    if num(&f)? > num(&b)? {
                        f
                    } else {
                        b
                    }
                }
            });
        }
        Ok(best.unwrap_or(Json::Float(0.0)))
    }
}

fn num(v: &Json) -> Result<f64> {
    match v {
        Json::Int(_) | Json::Float(_) | Json::Bool(_) | Json::Big(_) => Ok(v.f()),
        other => raise("TypeError", format!("unsupported operand type(s) for +: 'float' and '{}'", other.class())),
    }
}

/// sum() of ints and floats as Python adds them: ints exactly while they
/// last, then floats (compensated on 3.12 and later; an int after a float
/// added plainly).
pub fn py_sum(values: impl Iterator<Item = Json>, compensated: bool) -> Result<Json> {
    let mut i: i64 = 0;
    let mut values = values.peekable();
    while let Some(Json::Int(x)) = values.peek() {
        i += *x;
        values.next();
    }
    let Some(first) = values.next() else { return Ok(Json::Int(i)) };
    let mut f = i as f64 + num(&first)?;
    let mut c = 0.0f64;
    for v in values {
        match v {
            Json::Float(x) => {
                if compensated {
                    let t = f + x;
                    if f.abs() >= x.abs() {
                        c += (f - t) + x;
                    } else {
                        c += (x - t) + f;
                    }
                    f = t;
                } else {
                    f += x;
                }
            }
            other => f += num(&other)?,
        }
    }
    if compensated && c != 0.0 && c.is_finite() {
        f += c;
    }
    Ok(Json::Float(f))
}

/// canvas(disc): the square-pixel canvas
pub fn canvas(d: &Disc) -> (i64, i64) {
    if d.uhd.is_some() {
        return (3840, 2160); // (a 4K disc's, from the photos' own size)
    }
    (linkfx::display_width(d), d.height())
}

/// _hex(color)
pub fn hex(color: &Json) -> Result<String> {
    let Json::Str(c) = color else {
        return raise("AttributeError", format!("'{}' object has no attribute 'lstrip'", color.class()));
    };
    let c: String = c.trim_start_matches('#').chars().take(6).collect();
    Ok(format!("0x{}", c.to_uppercase()))
}

fn framed(w: i64, h: i64, fit: &Json, bg: &str) -> String {
    if *fit == Json::str("fill") {
        return format!("scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1");
    }
    format!("scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color={bg},setsar=1")
}

/// tools.still_input(path)
pub fn still_input(path: &str) -> Vec<String> {
    if splitext(path).1.to_lowercase() == ".gif" {
        return ["-f", "image2", "-c:v", "gif"].iter().map(|s| s.to_string()).collect();
    }
    vec![]
}

fn round_int(x: f64) -> Result<i64> {
    match py::round(x)? {
        Json::Int(i) => Ok(i),
        _ => raise("OverflowError", "the number is too large"),
    }
}

/// graph(show, disc, part): (input args, filter_complex, has_audio)
pub fn graph(show: &Show, d: &Disc, part: Option<(usize, usize)>, compensated: bool) -> Result<(Vec<String>, String, bool)> {
    let (w, h) = canvas(d);
    let (num_, den) = d.fps();
    let (nf, df) = (num_ as f64, den as f64);
    let fades = show.fades();
    let changes = show.changes();
    let bg = hex(&show.background_color)?;
    let mut args: Vec<String> = vec![];
    let mut chains: Vec<String> = vec![];
    let n = show.slides.len();
    let (a, b) = part.unwrap_or((0, n));
    let mut times = vec![0.0];
    for sl in &show.slides {
        times.push(times.last().unwrap() + num(&sl.duration)?);
    }
    let at: Vec<i64> = times.iter().map(|t| round_int(t * nf / df)).collect::<Result<_>>()?;
    let mut fade_frames = vec![];
    for (k, f) in fades.iter().enumerate() {
        fade_frames.push(if f.truthy() { round_int((times[k + 1] + num(f)?) * nf / df)? - at[k + 1] } else { 0 });
    }
    let idx = |v: &[i64], i: i64| -> Result<i64> {
        let n = v.len() as i64;
        let j = if i < 0 { i + n } else { i };
        if j < 0 || j >= n {
            return raise("IndexError", "list index out of range");
        }
        Ok(v[j as usize])
    };
    let head = if a > 0 { idx(&fade_frames, a as i64 - 1)? } else { 0 };
    let mut shown: Vec<usize> = (a..b).collect();
    if b < n && changes[b - 1].truthy() {
        shown.push(b);
    }
    for (i, &k) in shown.iter().enumerate() {
        let sl = &show.slides[k];
        let frames = 1.max(at[k + 1] - at[k] + fade_frames[k]);
        let length = frames as f64 * df / nf;
        let zoomed = show.pan_zoom_of(k as i64)?.truthy();
        let image = sl.image.to_str();
        let fit = if sl.fit.truthy() { &sl.fit } else { &show.fit };
        let chain;
        args.extend(still_input(&image));
        if zoomed {
            args.push("-i".into());
            args.push(image.clone());
            let z = show.zoom(k as i64, &Json::Int(frames))?;
            let origin = |axis: &str, span: &str| match sl.pan_zoom.get(axis) {
                Some(v) => format!("({span}-{span}/zoom)*{}", v.f().clamp(0.0, 1.0)),
                None => format!("{span}/2-({span}/zoom/2)"),
            };
            let (x, y) = (origin("focus_x", "iw"), origin("focus_y", "ih"));
            chain = format!(
                "[{i}:v]{},zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={num_}/{den}",
                framed(2 * w, 2 * h, fit, &bg)
            );
        } else {
            for x in ["-loop".to_string(), "1".into(), "-framerate".into(), format!("{num_}/{den}"), "-t".into()] {
                args.push(x);
            }
            args.push(py::fixed(length + 2.0 * df / nf, 3));
            args.push("-i".into());
            args.push(image.clone());
            chain = format!("[{i}:v]{}", framed(w, h, fit, &bg));
        }
        let first = if k == a { head } else { 0 };
        let last = if k == b { fade_frames[b - 1] } else { frames };
        // (no setpts here: after it ffmpeg 7.1 knows no frame rate, and its xfade refuses a picture without one;
        // DECISIONS §537)
        let trim = if first != 0 {
            format!("trim=start_frame={first}:end_frame={last}")
        } else {
            format!("trim=end_frame={last}")
        };
        let rate = if zoomed { String::new() } else { format!(",fps={num_}/{den}") };
        chains.push(format!("{chain}{rate},format=yuv420p,{trim},settb=AVTB[s{i}]"));
    }
    if shown.len() == 1 {
        chains.push("[s0]null[v]".into());
    } else if changes.iter().any(Json::truthy) {
        let mut cur = "s0".to_string();
        for i in 1..shown.len() {
            let k = shown[i];
            let out = if i == shown.len() - 1 { "v".to_string() } else { format!("x{i}") };
            let kind = &changes[k - 1];
            if kind.truthy() {
                chains.push(format!(
                    "[{cur}][s{i}]xfade=transition={}:duration={}:offset={}[{out}]",
                    kind.to_str(),
                    py::fixed(fade_frames[k - 1] as f64 * df / nf, 6),
                    py::fixed((at[k] - at[a] - head) as f64 * df / nf, 6)
                ));
            } else {
                chains.push(format!("[{cur}][s{i}]concat=n=2:v=1:a=0[{out}]"));
            }
            cur = out;
        }
    } else {
        let ins: String = (0..shown.len()).map(|i| format!("[s{i}]")).collect();
        chains.push(format!("{ins}concat=n={}:v=1:a=0[v]", shown.len()));
    }
    if head != 0 {
        // (a piece whose first picture is cut at its start: its time begins at 0)
        if let Some(end) = chains.last_mut() {
            end.truncate(end.len() - "[v]".len());
            end.push_str(",setpts=PTS-STARTPTS[v]");
        }
    }
    if part.is_some() {
        return Ok((args, chains.join(";"), false));
    }
    let (m_args, m_chains) = music_graph(show, n, compensated)?;
    let has = !m_args.is_empty();
    args.extend(m_args);
    chains.extend(m_chains);
    Ok((args, chains.join(";"), has))
}

/// music_graph(show, first): (input args, filter chains -> [a])
pub fn music_graph(show: &Show, first: usize, compensated: bool) -> Result<(Vec<String>, Vec<String>)> {
    let music = show.music()?;
    if music.is_empty() {
        return Ok((vec![], vec![]));
    }
    let total = num(&show.duration(compensated)?)?;
    let fade = num(&show.audio_fade)?;
    let quarter = total / 4.0;
    let f = if quarter < fade { quarter } else { fade };
    let tail = format!(
        "atrim=duration={},{}apad[a]",
        py::fixed(total, 3),
        if f > 0.0 {
            format!("afade=t=out:st={}:d={},", py::fixed(py::max2(0.0, total - f), 3), py::fixed(f, 3))
        } else {
            String::new()
        }
    );
    if music.len() == 1 {
        return Ok((vec!["-i".into(), music[0].to_str()], vec![format!("[{first}:a]aresample=48000,{tail}")]));
    }
    let (mut args, mut chains) = (vec![], vec![]);
    for (k, path) in music.iter().enumerate() {
        args.push("-i".to_string());
        args.push(path.to_str());
        chains.push(format!(
            "[{}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[m{k}]",
            first + k
        ));
    }
    let ins: String = (0..music.len()).map(|k| format!("[m{k}]")).collect();
    chains.push(format!("{ins}concat=n={}:v=0:a=1,{tail}", music.len()));
    Ok((args, chains))
}

fn max_json(a: Json, b: Json) -> Result<Json> {
    Ok(if num(&b)? > num(&a)? { b } else { a })
}

/// fit_to(show, seconds): the durations scaled to add up to `seconds`
pub fn fit_to(show: &mut Show, seconds: &Json, compensated: bool) -> Result<()> {
    let total = num(&show.duration(compensated)?)?;
    let secs = num(seconds)?;
    if secs <= 0.0 || total <= 0.0 {
        return Ok(());
    }
    let least = max_json(Json::Float(0.5), Json::Float(num(&show.fade()?)? + 0.1))?;
    let scale = secs / total;
    for s in show.slides.iter_mut() {
        s.duration = max_json(least.clone(), Json::Float(py::round_to(num(&s.duration)? * scale, 3)))?;
    }
    let dur = num(&show.duration(compensated)?)?;
    let last = show.slides.last_mut().unwrap();
    last.duration = max_json(least, Json::Float(py::round_to(num(&last.duration)? + secs - dur, 3)))?;
    Ok(())
}

/// overrun(show): seconds the pictures run past the music
pub fn overrun(show: &Show, compensated: bool) -> Result<Json> {
    if !show.music_length.truthy() {
        return Ok(Json::Float(0.0));
    }
    let over = sub(&show.duration(compensated)?, &show.music_length)?;
    Ok(if num(&over)? > 0.5 { over } else { Json::Float(0.0) })
}

fn sub(a: &Json, b: &Json) -> Result<Json> {
    Ok(match (a, b) {
        (Json::Int(x), Json::Int(y)) => Json::Int(x - y),
        _ => Json::Float(num(a)? - num(b)?),
    })
}

/// _sig(path)
fn sig(path: &Json) -> Result<Json> {
    clips::sig(path)
}

/// _code(): the first 12 hex digits of the SHA-256 of the Python module's
/// text (`source`, the file oncemore/slideshow.py)
pub fn code(source: &str) -> Result<String> {
    let hex = crate::sha256::file_hex(source).map_err(|e| crate::pypath::os_error(&e, source))?;
    Ok(hex[..12].to_string())
}

/// output_path(base_dir, show, disc): where the render lives, with the
/// chosen cache folder `cache` and _code() `code`
pub fn output_path(base: &str, show: &Show, d: &Disc, cache: Option<&str>, code: &str) -> Result<String> {
    let mut slides = vec![];
    for s in &show.slides {
        let mut e = vec![sig(&s.image)?, s.duration.clone()];
        if s.fit.truthy() {
            e.push(s.fit.clone());
        }
        if s.transition.truthy() {
            e.push(s.transition.clone());
        }
        if s.transition_duration != Json::Null {
            e.push(Json::Obj(vec![("transition_duration".into(), s.transition_duration.clone())]));
        }
        if !matches!(s.pan_zoom, Json::Null) {
            e.push(Json::Obj(vec![("pz".into(), s.pan_zoom.clone())]));
        }
        slides.push(Json::Arr(e));
    }
    let mut t = vec![
        show.transition.clone(),
        show.transition_duration.clone(),
        show.pan_zoom.clone(),
        show.background_color.clone(),
    ];
    if num(&show.audio_fade)? != 2.0 {
        t.push(show.audio_fade.clone());
    }
    let music = show.music()?;
    let audio = match music.len() {
        0 => Json::Null,
        1 => sig(&music[0])?,
        _ => Json::Arr(music.iter().map(sig).collect::<Result<_>>()?),
    };
    let (cw, ch) = canvas(d);
    let (fnum, fden) = d.fps();
    let mut key = vec![
        ("v".to_string(), Json::Int(CACHE_VERSION)),
        ("code".to_string(), Json::str(code)),
        ("slides".to_string(), Json::Arr(slides)),
        ("t".to_string(), Json::Arr(t)),
        ("audio".to_string(), audio),
    ];
    if show.fit != Json::str("fit") {
        key.push(("fit".into(), show.fit.clone()));
    }
    key.push((
        "disc".into(),
        Json::Arr(vec![
            Json::str(&d.standard),
            Json::str(&d.aspect),
            Json::Arr(vec![Json::Int(cw), Json::Int(ch)]),
            Json::Arr(vec![Json::Int(fnum), Json::Int(fden)]),
        ]),
    ));
    let text = json::dumps_with(&Json::Obj(key), true, true);
    let mut h = Sha256::new();
    h.update(text.as_bytes());
    let name = format!("{}.mkv", &h.hex()[..24]);
    Ok(join(&join(&clips::cache_dir(base, cache), "slideshow"), &name))
}

/// How much is rendered, 0 to 1 (None: not asked)
pub type OnProgress<'p> = Option<&'p mut dyn FnMut(f64)>;

/// encode.run_ffmpeg as render calls it
pub trait SlideHost {
    fn run_ffmpeg(&mut self, args: &[String], duration: Json, log: &str, what: &str, on_progress: OnProgress) -> Result<()>;
}

fn strings(v: &[&str]) -> Vec<String> {
    v.iter().map(|s| s.to_string()).collect()
}

/// render(show, disc, out, log): FFV1 and PCM in Matroska, a long show in
/// pieces of CHUNK pictures
pub fn render(show: &Show, d: &Disc, out: &str, log: &str, compensated: bool, host: &mut dyn SlideHost, mut on_progress: OnProgress) -> Result<String> {
    if show.slides.is_empty() {
        return oncemore("OncemoreError", "a slideshow needs at least one picture", vec![]);
    }
    pyos::makedirs(&dirname(out), true)?;
    let tmp = format!("{out}.{}.part", pyos::pid_tid());
    let n = show.slides.len();
    let duration = show.duration(compensated)?;
    let d3 = py::fixed(num(&duration)?, 3);
    if n <= CHUNK {
        let (args, fc, has_audio) = graph(show, d, None, compensated)?;
        let mut cmd = args;
        cmd.extend(["-filter_complex".to_string(), fc, "-map".into(), "[v]".into()]);
        if has_audio {
            cmd.extend(strings(&["-map", "[a]", "-c:a", "pcm_s16le"]));
        }
        cmd.extend(strings(&["-c:v", "ffv1", "-level", "3", "-t"]));
        cmd.push(d3);
        cmd.extend(strings(&["-f", "matroska"]));
        cmd.push(tmp.clone());
        host.run_ffmpeg(&cmd, duration, log, "ffmpeg (slideshow)", on_progress)?;
        pyos::replace(&tmp, out)?;
        return Ok(out.to_string());
    }
    let parts: Vec<(usize, usize)> = (0..n).step_by(CHUNK).map(|a| (a, n.min(a + CHUNK))).collect();
    let mut files: Vec<String> = vec![];
    let whole = (parts.len() + 1) as f64;
    let r = (|| -> Result<()> {
        for (j, &(a, b)) in parts.iter().enumerate() {
            let (args, fc, _) = graph(show, d, Some((a, b)), compensated)?;
            files.push(format!("{tmp}.{j}.mkv"));
            let share = py_sum(show.slides[a..b].iter().map(|s| s.duration.clone()), compensated)?;
            let mut cmd = args;
            cmd.extend(["-filter_complex".to_string(), fc]);
            cmd.extend(strings(&["-map", "[v]", "-c:v", "ffv1", "-level", "3", "-f", "matroska"]));
            cmd.push(files.last().unwrap().clone());
            let what = format!("ffmpeg (slideshow pictures {}-{b})", a + 1);
            let mut part = |f: f64| {
                if let Some(p) = on_progress.as_deref_mut() {
                    p((j as f64 + f) / whole);
                }
            };
            host.run_ffmpeg(&cmd, share, &format!("{log}.{j}"), &what, Some(&mut part))?;
        }
        let (m_args, m_chains) = music_graph(show, files.len(), compensated)?;
        let mut cmd: Vec<String> = vec![];
        for p in &files {
            cmd.push("-i".into());
            cmd.push(p.clone());
        }
        let has = !m_args.is_empty();
        cmd.extend(m_args);
        let ins: String = (0..files.len()).map(|j| format!("[{j}:v]")).collect();
        let mut fcs = vec![format!("{ins}concat=n={}:v=1:a=0[v]", files.len())];
        fcs.extend(m_chains);
        cmd.extend(["-filter_complex".to_string(), fcs.join(";"), "-map".into(), "[v]".into()]);
        if has {
            cmd.extend(strings(&["-map", "[a]", "-c:a", "pcm_s16le"]));
        }
        cmd.extend(strings(&["-c:v", "ffv1", "-level", "3", "-t"]));
        cmd.push(d3.clone());
        cmd.extend(strings(&["-f", "matroska"]));
        cmd.push(tmp.clone());
        let n = parts.len() as f64;
        let mut last = on_progress.map(|p| move |f: f64| p((n + f) / whole));
        host.run_ffmpeg(&cmd, duration.clone(), log, "ffmpeg (slideshow)", last.as_mut().map(|p| p as &mut dyn FnMut(f64)))?;
        pyos::replace(&tmp, out)
    })();
    for p in &files {
        let _ = std::fs::remove_file(p);
    }
    r?;
    Ok(out.to_string())
}

/// What ensure tells its reporter.
pub trait SlideReporter {
    fn step(&mut self, step: &str, message: &str, item: &str);
    fn progress(&mut self, step: &str, fraction: f64, item: &str);
}

/// ensure(title, disc, log, reporter): render unless the file is there
pub fn ensure(
    id: &str,
    source: &str,
    show: &Show,
    d: &Disc,
    log: &str,
    compensated: bool,
    host: &mut dyn SlideHost,
    reporter: Option<&mut dyn SlideReporter>,
) -> Result<bool> {
    if pyos::isfile(source) {
        return Ok(false);
    }
    let mut reporter = reporter;
    if let Some(r) = reporter.as_deref_mut() {
        let message = format!(
            "Rendering slideshow '{id}' ({} pictures, {}s)",
            show.slides.len(),
            py::fixed(num(&show.duration(compensated)?)?, 1)
        );
        r.step("slideshow", &message, id);
    }
    let mut progress = reporter.map(|r| move |f: f64| r.progress("slideshow", f, id));
    render(show, d, source, log, compensated, host, progress.as_mut().map(|p| p as &mut dyn FnMut(f64)))?;
    Ok(true)
}

/// apply(title, disc, probe) for a slideshow fitted to its music: the
/// durations scaled to it, the title's source the matching render, its
/// chapters the new starts. `probe(path)` is encode.probe (a dict).
pub fn apply(
    t: &mut crate::model::Title,
    d: &Disc,
    probe: &mut dyn FnMut(&Json) -> Result<Json>,
    compensated: bool,
    code: &str,
) -> Result<()> {
    let Some(m) = &t.slideshow else { return Ok(()) };
    let mut show = Show::from_model(m);
    let music = show.music()?;
    if !(show.fit_to_audio.truthy() && !music.is_empty()) {
        return Ok(());
    }
    let mut lengths = vec![];
    for a in &music {
        let info = probe(a)?;
        let v = info.get("duration").cloned().unwrap_or(Json::Null);
        lengths.push(if v.truthy() { v } else { Json::Float(0.0) });
    }
    let seconds = py_sum(lengths.into_iter(), compensated)?;
    let r = fit_to(&mut show, &seconds, compensated);
    // (what fit_to changed is kept, as Python's objects are, when it fails)
    let mm = t.slideshow.as_mut().unwrap();
    for (s, n) in mm.slides.iter_mut().zip(&show.slides) {
        s.duration = n.duration.f();
    }
    r?;
    mm.music_length = seconds.clone();
    show.music_length = seconds;
    let old = t.source.clone().unwrap_or_default();
    let name = basename(&output_path("", &show, d, None, code)?);
    let new = join(&dirname(&old), &name);
    for tr in t.audio_tracks.iter_mut() {
        if tr.source.as_deref() == Some(old.as_str()) {
            tr.source = Some(new.clone());
        }
    }
    t.source = Some(new);
    if show.auto_chapters.truthy() {
        t.chapters = show.chapter_times()?;
        t.chapter_names = vec![Json::Null; t.chapters.len()];
        t.chapter_posters = vec![None; t.chapters.len()];
    }
    Ok(())
}
