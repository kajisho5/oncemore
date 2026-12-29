//! oncemore.build, the DVD side (DECISIONS §423): the media check of every
//! source (`inspect`, with its Blu-ray, AVCHD and web branches), the
//! summary and budget, the encode cache (keys, entries, pruning, the job's
//! mark), the build of a VIDEO_TS folder (`build`), the image around it
//! (`build_iso`, the layer break, the lock), `transcode` and
//! `encode_status`. (`project.build_project` is build.rs, step 2.)
//!
//! What the build asks of the modules not ported yet (menu's MenuBuilder
//! and fonts, the subtitle renderer and muxer, bluray, titlebuttons.mux,
//! videots.write, slideshow rendering) and of the programs (ffprobe and
//! ffmpeg through encode, the ISO tools) goes through `Env::call`, by the
//! Python name of the function and its arguments as JSON: the parity
//! drivers record each call and answer it from the case. Ported modules
//! are called as they are: encode's planning, clips, slideshow, avchd,
//! author, iso, layerbreak, space and lpcmfix, and the libraries' crates
//! (captions through dvdcc, discimage through udfkit, the scripts'
//! compiler and picture count through vtskit).

use crate::captions::{self, Dvdcc};
use crate::discimage::{self, Udf};
use crate::encode::{self, EDisc, ETitle, PlanItem};
use crate::errors::{issue, oncemore, raise, PyErr, Result};
use crate::json::{self, py_eq, Json};
use crate::model::{with_look, Clip, Disc, Menu, Project, Title};
use crate::py;
use crate::pyos;
use crate::pypath::{abspath, basename, dirname, join};
use crate::sha256::Sha256;

pub mod auto;
pub mod bd;
pub mod fit;
mod pictures;
pub use bd::FlowInspect;

pub const DVD_DTS_MAX: i64 = 1_536_000;
pub const DVD_CHAPTERS: usize = 99;
pub const SHORT_TITLE: f64 = 1.0;
pub const CACHE_VERSION: i64 = 2;
pub const RUNNING_DIR: &str = ".running";
pub const REF_SUFFIX: &str = ".ref";
pub const MAX_MENU_SECONDS: f64 = 1800.0;
pub const STILL_SECONDS: f64 = 1.0;
/// vtskit.titleset.VOB_FILE_SECTORS
pub const VOB_FILE_SECTORS: i64 = 524_287;
const DTS_PLAIN: [&str; 3] = ["DTS", "DTS-ES", "DTS 96/24"];
const HW_ENCODER: &str = "h264_videotoolbox";

fn dts_hd_kind(profile: &Json) -> Option<&'static str> {
    match profile.as_str()? {
        "DTS-HD MA" | "DTS-HD MA + DTS:X" | "DTS-HD MA + DTS:X IMAX" => Some("dtshd_ma"),
        "DTS-HD HRA" => Some("dtshd"),
        _ => None,
    }
}

/// What the build asks of the computer and of the modules not ported yet.
pub trait Env {
    /// A function of another module (or a program behind one), by its
    /// Python name, with its arguments as JSON; its answer.
    fn call(&mut self, name: &str, args: Json) -> Result<Json>;
    /// reporter.<what>(*args)
    fn report(&mut self, what: &str, args: Vec<Json>);
    /// build._code_signature(): the first 16 hex digits of the SHA-256 of
    /// the encoding modules' own text
    fn code_signature(&mut self) -> String;
    /// slideshow._code(): what slideshow.output_path keys its file with
    fn slideshow_code(&mut self) -> String;
    /// settings.cache_dir(base_dir)
    fn cache_dir(&mut self, base: &str) -> String;
    /// (settings.cache_limit_bytes(), settings.cache_limit_gb())
    fn cache_limit(&mut self) -> (Json, Json);
    /// tempfile.mkdtemp(prefix=...)
    fn mkdtemp(&mut self, prefix: &str) -> Result<String>;
    /// tempfile.gettempdir()
    fn gettempdir(&mut self) -> String;
    /// (os.getpid(), threading.get_ident())
    fn ids(&self) -> (i64, i64);
    /// shutil.disk_usage(path).free (None: OSError)
    fn free_space(&mut self, path: &str) -> Option<i64>;
    /// udfkit (discimage)
    fn udf(&self) -> &dyn Udf;
    /// dvdcc (captions)
    fn dvdcc(&mut self) -> &mut dyn Dvdcc;
    /// whether this is Python 3.11 (sum() of floats not compensated;
    /// author's 3.11 words)
    fn py311(&self) -> bool;
    /// The project as the build has it now, its work folder and the
    /// probes of its plan (step 10a: the production Env, which answers
    /// the calls itself, reads them; DECISIONS §435)
    fn sees(&mut self, _p: &Project, _work: Option<&str>, _probes: &[(String, Json)]) {}
    /// The plan of a Blu-ray build, once made (step 10b: its font, cues
    /// and peak rate; DECISIONS §436)
    fn sees_plan(&mut self, _plan: &Plan) {}
    /// The project a link transition is drawn from (the HD one for a
    /// Blu-ray), before linkfx.render (step 10b)
    fn link_effects(&mut self, _drawn: &Project) {}
    /// The subtitle font subtitle_fit measures with (its `face`)
    fn subtitle_font(&mut self, _font: &Json) {}
}

// -- small things ------------------------------------------------------------------------

fn s(x: &str) -> Json {
    Json::str(x)
}

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn os_(v: &Option<String>) -> Json {
    v.as_deref().map_or(Json::Null, Json::str)
}

fn get<'a>(v: &'a Json, k: &str) -> &'a Json {
    v.get(k).unwrap_or(&Json::Null)
}

fn set(v: &mut Json, k: &str, x: Json) {
    if let Json::Obj(items) = v {
        json::set(items, k, x);
    }
}

fn truthy(v: &Json, k: &str) -> bool {
    v.get(k).is_some_and(Json::truthy)
}

fn fixed(x: f64, n: usize) -> String {
    py::fixed(x, n)
}

/// f"{x:g}"
fn g(x: f64) -> String {
    crate::pyfmt::g(x)
}

/// round(x, 3) (a float)
fn r3(x: f64) -> Json {
    Json::Float(py::round_to(x, 3))
}

/// round(x): an int
fn round_i(x: f64) -> Json {
    py::round(x).unwrap_or(Json::Int(0))
}


fn cmp_gt(a: &Json, b: &Json) -> bool {
    py::json_cmp(a, b) == Some(std::cmp::Ordering::Greater)
}

fn ge(a: &Json, b: &Json) -> bool {
    matches!(py::json_cmp(a, b), Some(std::cmp::Ordering::Greater | std::cmp::Ordering::Equal))
}

fn int(v: i64) -> Json {
    Json::Int(v)
}

fn strs(v: &[String]) -> Json {
    Json::Arr(v.iter().map(|x| s(x)).collect())
}

/// An oncemore error with what it carries (hint, code, params, details, issues).
pub fn err<T>(class: &str, message: impl Into<String>, extra: Vec<(&str, Json)>) -> Result<T> {
    oncemore(class, message, extra)
}

fn media_check<T>(issues: Vec<Json>) -> Result<T> {
    err("ProjectError", "media check failed", vec![("issues", Json::Arr(issues)), ("code", s("media_check"))])
}

fn menu_check<T>(issues: Vec<Json>) -> Result<T> {
    err("ProjectError", "menu check failed", vec![("issues", Json::Arr(issues)), ("code", s("menu_check"))])
}

/// An error's message and what it carries, apart.
pub fn parts(e: &PyErr) -> (String, Json) {
    // errors::oncemore puts "\0\0" before the extras; splitdisc's errors put one "\0"
    match e.message.split_once("\0\0").or_else(|| e.message.split_once('\0')) {
        Some((m, rest)) => (m.to_string(), json::parse(rest).unwrap_or(Json::Obj(vec![]))),
        None => (e.message.clone(), Json::Obj(vec![])),
    }
}

fn plain_issue(path: String, message: String) -> Json {
    obj(vec![("path", Json::Str(path)), ("message", Json::Str(message))])
}

fn coded(path: String, message: String, code: &str, params: Vec<(&str, Json)>) -> Json {
    issue(Json::Str(path), Json::Str(message), s(code), params.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// project.disc_for(title): the disc with the title's aspect
pub fn disc_for(p: &Project, t: &Title) -> Disc {
    let mut d = p.disc.clone();
    if let Some(a) = &t.aspect {
        d.aspect = a.clone();
    }
    d
}

pub fn edisc(d: &Disc) -> EDisc {
    EDisc {
        standard: d.standard.clone(),
        width: d.width(),
        height: d.height(),
        fps: d.fps(),
        dar: d.dar().unwrap_or(4.0 / 3.0),
        aspect: d.aspect.clone(),
        matrix: None, range: None,
    }
}

/// The title as encode reads it (its build fields too).
pub fn etitle(t: &Title) -> ETitle {
    let tracks = t
        .audio_tracks
        .iter()
        .map(|a| obj(vec![("source", os_(&a.source)), ("stream", a.stream.clone())]))
        .collect();
    let clips = t
        .clips
        .iter()
        .map(|c| {
            with_look(&c.look, obj(vec![
                ("source", os_(&c.source)),
                ("start", Json::Float(c.start)),
                ("duration", c.duration.map_or(Json::Null, Json::Float)),
                ("hold", c.hold.map_or(Json::Null, Json::Float)),
                ("fit", c.fit.clone()),
                ("transition", c.transition.clone()),
                ("transition_duration", Json::Float(c.transition_duration)),
            ]))
        })
        .collect();
    let buttons = t
        .buttons
        .iter()
        .map(|b| obj(vec![("start", Json::Float(b.start)), ("end", b.end.map_or(Json::Null, Json::Float))]))
        .collect();
    let mut e = ETitle::from_json(&with_look(&t.look, obj(vec![
        ("id", s(&t.id)),
        ("source", os_(&t.source)),
        ("chapters", Json::Arr(t.chapters.iter().map(|c| Json::Float(*c)).collect())),
        ("audio_codec", t.audio_codec.clone()),
        ("audio_bitrate", t.audio_bitrate.clone()),
        ("audio_channels", t.audio_channels.clone()),
        ("audio_tracks", Json::Arr(tracks)),
        ("audio_passthrough", Json::Bool(t.audio_passthrough)),
        ("scan", t.scan.clone()),
        ("transcode", t.transcode.clone()),
        ("picture", os_(&t.picture)),
        ("clips", Json::Arr(clips)),
        ("video_mode", os_(&t.video_mode)),
        ("captions", os_(&t.captions)),
        ("captions_offset", Json::Float(t.captions_offset)),
        ("buttons", Json::Arr(buttons)),
        ("fit", t.fit.clone()),
        ("background_color", t.background_color.clone()),
        ("audio_delay", t.audio_delay.clone()),
        ("audio_gain", Json::Float(t.audio_gain)),
        ("loudness", t.loudness.map_or(Json::Null, Json::Float)),
        ("tone_map", t.tone_map.clone()),
        ("lpcm_bits", t.lpcm_bits.clone()),
        ("dither", t.dither.clone()),
        ("lpcm_depth", Json::Int(t.lpcm_depth)),
        ("lpcm_dither", os_(&t.lpcm_dither)),
        ("mix", t.mix.clone()),
        ("fade", t.fade.clone()),
    ])));
    e.overlays = t.overlays.clone();
    e
}

/// The titles of a Blu-ray's plan: the rates of those whose picture is copied, and each one's length and sound (and that
/// rate)
#[allow(clippy::type_complexity)]
fn bd_items(p: &Project, infos: &[(String, Json)]) -> Result<(Vec<(String, Json)>, Vec<Json>)> {
    let mut copied: Vec<(String, Json)> = vec![];
    for t in p.titles.iter().filter(|t| t.bd_copy) {
        copied.push((t.id.clone(), encode::source_video_bps(pair(infos, &t.id).unwrap_or(&Json::Null), true)?));
    }
    // (2.0 reopen: all the bits of its clips but those the plan counts as its sound)
    for t in p.titles.iter().filter(|t| !t.ready.is_empty()) {
        copied.push((t.id.clone(), int((crate::reopen::ready::bps(&t.ready) - audio_bps(t).f()).max(0.0) as i64)));
    }
    let items = p
        .titles
        .iter()
        .map(|t| {
            let mut it = vec![get(pair(infos, &t.id).unwrap_or(&Json::Null), "duration").clone(), audio_bps(t)];
            if let Some((_, c)) = copied.iter().find(|(k, _)| k == &t.id) {
                it.push(c.clone());
            }
            Json::Arr(it)
        })
        .collect();
    Ok((copied, items))
}

/// What the build has made of a title, as the drivers record it.
pub fn title_state(t: &Title) -> Json {
    let v = obj(vec![
        ("id", s(&t.id)),
        ("source", os_(&t.source)),
        ("chapters", Json::Arr(t.chapters.iter().map(|c| Json::Float(*c)).collect())),
        ("video_mode", os_(&t.video_mode)),
        ("audio_bitrate", t.audio_bitrate.clone()),
        ("lpcm_depth", Json::Int(t.lpcm_depth)),
        ("lpcm_dither", os_(&t.lpcm_dither)),
        ("dts_hd", Json::Arr(t.dts_hd.clone())),
        ("audio_peak_bps", t.audio_peak_bps.clone()),
        ("bd_copy", Json::Bool(t.bd_copy)),
        ("bd_headers", Json::Bool(t.bd_headers)),
    ]);
    crate::model::plus(v, t.settled())
}

fn title_fps(t: &Title, p: &Project) -> (i64, i64) {
    if let Some(m) = &t.uhd {
        return m.rate;
    }
    crate::clips::title_fps(t.video_mode.as_deref(), p)
}

fn track_bps(t: &Title) -> Json {
    if t.audio_codec == s("lpcm") {
        Json::Int(96_000 * t.lpcm_depth)
    } else {
        t.audio_bitrate.clone()
    }
}

fn audio_bps(t: &Title) -> Json {
    let k = t.audio_tracks.len().max(1) as i64;
    match track_bps(t) {
        Json::Int(v) => Json::Int(v * k),
        Json::Float(v) => Json::Float(v * k as f64),
        other => other,
    }
}

/// menu.animated(menu)
pub fn animated(m: &Menu) -> bool {
    m.images.iter().any(|x| x.animate.is_some()) || m.texts.iter().any(|x| x.animate.is_some())
}

/// menu.held_picture(menu)
pub fn held_picture(m: &Menu) -> bool {
    m.still
        && !(m.background_video.as_deref().is_some_and(|x| !x.is_empty())
            || m.audio.as_deref().is_some_and(|x| !x.is_empty())
            || m.fade_in != 0.0
            || m.fade_out != 0.0
            || animated(m))
}

fn nonempty(v: &Option<String>) -> Option<&str> {
    v.as_deref().filter(|x| !x.is_empty())
}

/// A subtitle cue (subtitles.Cue) as JSON: {start, end, lines, position,
/// color, style_color, image, area}.
pub fn shifted(cues: Vec<Json>, offset: f64) -> Vec<Json> {
    if offset == 0.0 {
        return cues;
    }
    let mut out = vec![];
    for mut c in cues {
        let (start, end) = (get(&c, "start").f(), get(&c, "end").f());
        if end - offset > 0.0 {
            let st = start - offset;
            set(&mut c, "start", Json::Float(if st > 0.0 { st } else { 0.0 }));
            set(&mut c, "end", Json::Float(end - offset));
            out.push(c);
        }
    }
    out
}

/// subtitles.palette_size(tracks_cues, style)
pub fn palette_size(tracks: &[(Json, Vec<Json>)], style: &Json) -> i64 {
    let mut fills: Vec<String> = vec![];
    for (color, cues) in tracks {
        for c in cues {
            let pick = [get(c, "color"), color, get(c, "style_color"), get(style, "color")]
                .into_iter()
                .find(|x| x.truthy())
                .cloned()
                .unwrap_or(Json::Null);
            let up = pick.as_str().map(|x| x.to_uppercase()).unwrap_or_default();
            if !fills.contains(&up) {
                fills.push(up);
            }
        }
    }
    2 + 2 * fills.len() as i64
}

/// subtitles._ts(t)
pub fn ts(t: f64) -> String {
    let h = (t / 3600.0).floor();
    let rem = t - h * 3600.0;
    let m = (rem / 60.0).floor();
    let sec = rem - m * 60.0;
    format!("{}:{:02}:{}", h as i64, m as i64, py::fixed_w(sec, 3, 6).replace(' ', "0"))
}

// -- the build ------------------------------------------------------------------------------

/// inspect's plan: the dict, and what it keeps for the build (_probes, _cues).
#[derive(Clone, Debug)]
pub struct Plan {
    pub d: Json,
    pub probes: Vec<(String, Json)>,
    pub cues: Vec<((String, usize), Vec<Json>)>,
}

impl Plan {
    pub fn get(&self, k: &str) -> &Json {
        get(&self.d, k)
    }
    pub fn cues_of(&self, tid: &str, j: usize) -> Option<&Vec<Json>> {
        self.cues.iter().find(|(k, _)| k.0 == tid && k.1 == j).map(|(_, v)| v)
    }
}

pub struct Build<'e> {
    pub env: &'e mut dyn Env,
    probes: Vec<(String, Json)>,
    versions: Vec<(String, Json)>,
    /// (while a name is asked as an older version would give it: that version's signature; §531)
    as_if: Option<&'static str>,
    /// the cache entries a job used (_job.used), when one runs
    used: Option<Vec<String>>,
    serial: i64,
    /// the title just made has the picture of one made before (`encode_or_mux`)
    muxed: bool,
    /// what the build still needs room for (§499)
    room: Option<crate::space::Room>,
    // 2.0 encode
    /// the titles of a Blu-ray that uses the whole disc (§501)
    fit: Option<fit::Run>,
    /// what the plan of a status says besides, for the page (`told`)
    told: Json,
}

impl<'e> Build<'e> {
    pub fn new(env: &'e mut dyn Env) -> Build<'e> {
        Build { env, probes: vec![], versions: vec![], as_if: None, used: None, serial: 0, muxed: false, room: None, fit: None, told: Json::Null }
    }

    fn call(&mut self, name: &str, args: Vec<(&str, Json)>) -> Result<Json> {
        self.env.call(name, obj(args))
    }

    fn step(&mut self, step: &str, message: String, item: Option<&str>) -> Result<()> {
        // (a stopped job ends here: DECISIONS §188)
        crate::tools::check_cancelled()?;
        let mut a = vec![s(step), Json::Str(message)];
        if let Some(i) = item {
            a.push(s(i));
        }
        self.env.report("step", a);
        Ok(())
    }

    fn info(&mut self, message: String) {
        self.env.report("info", vec![Json::Str(message)]);
    }

    fn warn(&mut self, message: &str) {
        self.env.report("warn", vec![s(message)]);
    }

    /// inspect's probe(path): once each, the job's stop checked first
    fn probe(&mut self, path: &str) -> Result<Json> {
        if let Some((_, v)) = self.probes.iter().find(|(k, _)| k == path) {
            return Ok(v.clone());
        }
        self.call("tools.check_cancelled", vec![])?;
        let v = self.call("encode.probe", vec![("path", s(path))])?;
        self.probes.push((path.to_string(), v.clone()));
        Ok(v)
    }

    fn probe_j(&mut self, path: &Json) -> Result<Json> {
        self.probe(path.as_str().unwrap_or(""))
    }

    fn has_filter(&mut self, name: &str) -> Result<bool> {
        Ok(self.call("tools.has_filter", vec![("name", s(name))])?.truthy())
    }

    fn compensated(&self) -> bool {
        !self.env.py311()
    }

    // -- script_issues, source_notes, the sound ------------------------------------------

    /// script_issues(project, bd)
    pub fn script_issues(&mut self, p: &Project, bd: bool) -> Result<Vec<Json>> {
        let used = p.actions(false)?.into_iter().any(|a| a.starts_with("commands:"));
        if !used {
            return Ok(vec![]);
        }
        if bd {
            return Ok(vec![plain_issue(
                "scripts".into(),
                "navigation scripts (commands:...) are for DVD; a Blu-ray and the web version have none yet".into(),
            )]);
        }
        let mut disc = crate::videots::disc_of(p).lang();
        let mut out = vec![];
        let mut compile = |where_: String, text: Result<String>, domain: &str, vts: i64| -> Result<()> {
            let text = text?;
            match disc.compile(&text, domain, vts) {
                Ok(_) => {}
                Err(vtskit::errors::Error::Vts(m)) | Err(vtskit::errors::Error::Uncaught("ValueError", m)) => {
                    out.push(plain_issue(where_, format!("the script does not compile: {m}")));
                }
                Err(vtskit::errors::Error::Os(m)) => return raise("OSError", m),
                Err(vtskit::errors::Error::Uncaught(k, m)) => return raise(k, m),
            }
            Ok(())
        };
        for m in &p.menus {
            for (j, b) in m.buttons.iter().enumerate() {
                if b.action.starts_with("commands:") {
                    compile(
                        format!("menu {}.buttons[{j}]", py::repr_str(&m.id)),
                        crate::author::menu_button_command(p, m, b),
                        "vtsm",
                        1,
                    )?;
                }
            }
            if !matches!(m.loop_, Json::Null) && m.end_action.starts_with("commands:") {
                compile(format!("menu {}.end_action", py::repr_str(&m.id)), crate::author::menu_post(p, m), "vtsm", 1)?;
            }
        }
        for (i, t) in p.titles.iter().enumerate() {
            let mut ends = vec![t.end_action.clone()];
            for pl in &p.playlists {
                if pl.items.iter().any(|it| it.title_id == t.id) {
                    ends.push(pl.end_action.clone());
                }
            }
            if ends.iter().any(|a| a.starts_with("commands:")) {
                compile(
                    format!("titles[{i}].end_action"),
                    crate::author::end_command(p, &t.end_action, Some(t)),
                    "vts",
                    t.titleset,
                )?;
            }
            for (j, b) in t.buttons.iter().enumerate() {
                if b.action.starts_with("commands:") {
                    compile(
                        format!("titles[{i}].buttons[{j}]"),
                        crate::author::title_button_command(p, t, &b.action),
                        "vts",
                        t.titleset,
                    )?;
                }
            }
        }
        Ok(out)
    }

    /// source_notes(t, info, probe, where): [(warning, its code)]
    fn source_notes(&mut self, t: &Title, info: &Json, where_: &str) -> Result<Vec<(String, Json)>> {
        let mut out = vec![];
        let name = if t.name.truthy() { t.name.clone() } else { s(&t.id) };
        let d = get(info, "duration");
        if !matches!(d, Json::Null) && d.f() < SHORT_TITLE && t.slideshow.is_none() {
            let sec = fixed(d.f(), 2);
            out.push((
                format!("{where_}: the title is {sec} s long; it is over before it can be seen"),
                obj(vec![("code", s("title_very_short")), ("params", obj(vec![("title", name.clone()), ("seconds", Json::Str(sec))]))]),
            ));
        }
        out.extend(crate::titleoverlay::notes(t, d));
        if t.audio_codec == s("ac3")
            && py_eq(&t.audio_channels, &Json::Int(2))
            && !t.audio_channels_given
            && !t.audio_passthrough
            && !(!t.clips.is_empty() || t.slideshow.is_some())
        {
            for tr in &t.audio_tracks {
                let src = tr.source.clone().unwrap_or_default();
                let streams = self.probe(&src)?;
                let streams = get(&streams, "audio").as_arr().cloned().unwrap_or_default();
                let k = tr.stream.f() as i64;
                let n = if k >= 0 && (k as usize) < streams.len() {
                    streams[k as usize].get("channels").cloned().unwrap_or(Json::Int(0))
                } else {
                    Json::Int(0)
                };
                if cmp_gt(&n, &Json::Int(2)) {
                    out.push((
                        format!(
                            "{where_}: {} has surround sound ({} channels); it is mixed to stereo (set {where_}.audio.channels to 6 for 5.1, or to 2 for stereo)",
                            basename(&src),
                            n.to_str()
                        ),
                        obj(vec![("code", s("surround_to_stereo")), ("params", obj(vec![("title", name.clone()), ("n", n)]))]),
                    ));
                    break;
                }
            }
        }
        Ok(out)
    }

    /// Whether a title of clips has sound where its moved sound is read (§558)
    fn clips_heard(&mut self, t: &Title) -> Result<bool> {
        if crate::contract::as_1_6() {
            return Ok(false);
        }
        let shift = t.audio_delay.f() / 1000.0;
        for c in t.clips.iter().filter(|c| c.hold.is_none()) {
            let info = self.probe(c.source.as_deref().unwrap_or(""))?;
            let ((read, before), have) = (encode::clip_reads(&info, c.start, shift), info.get("duration").map_or(0.0, Json::f));
            let long = c.duration.unwrap_or(have - c.start);
            if cmp_gt(info.get("audio_streams").unwrap_or(&Json::Int(0)), &Json::Int(0)) && before < long && read < have {
                return Ok(true);
            }
        }
        Ok(false)
    }

    /// _sound_notes(t, where, probe, codes, length)
    fn sound_notes(&mut self, t: &Title, where_: &str, codes: &mut Vec<(String, Json)>, length: &Json) -> Result<Vec<String>> {
        let mut out = vec![];
        let mut keys = vec![];
        if t.audio_delay.truthy() {
            keys.push("delay_ms");
        }
        if t.loudness.is_some() && !t.loudness_from_disc {
            keys.push("loudness");
        }
        if t.audio_gain != 0.0 {
            keys.push("gain_db");
        }
        if keys.is_empty() || t.audio_passthrough {
            return Ok(out);
        }
        let sound = if !t.clips.is_empty() {
            let mut any = false;
            for c in &t.clips {
                if c.hold.is_some() {
                    continue;
                }
                let info = self.probe(c.source.as_deref().unwrap_or(""))?;
                if cmp_gt(info.get("audio_streams").unwrap_or(&Json::Int(0)), &Json::Int(0)) {
                    any = true;
                    break;
                }
            }
            any
        } else {
            let mut any = false;
            for tr in &t.audio_tracks {
                let info = self.probe(tr.source.as_deref().unwrap_or(""))?;
                if py::json_lt(&tr.stream, info.get("audio_streams").unwrap_or(&Json::Int(0))) {
                    any = true;
                    break;
                }
            }
            any
        };
        let name = if t.name.truthy() { t.name.clone() } else { s(&t.id) };
        if !sound && !["music", "voice"].iter().any(|k| t.mix.get(k).is_some_and(|v| v.truthy())) {
            let w = format!(
                "{where_}.audio: the title has no sound, so {} {} nothing",
                keys.join(", "),
                if keys.len() == 1 { "does" } else { "do" }
            );
            codes.push((w.clone(), obj(vec![("code", s("sound_none")), ("params", obj(vec![("title", name), ("keys", Json::Str(keys.join(", ")))]))])));
            out.push(w);
        } else if length.truthy() && (t.audio_delay.f().abs() / 1000.0) >= length.f() && !self.clips_heard(t)? {
            let w = format!(
                "{where_}.audio.delay_ms: {} ms moves the sound out of the title ({}s long), so it has no sound",
                t.audio_delay.to_str(),
                fixed(length.f(), 2)
            );
            codes.push((w.clone(), obj(vec![("code", s("sound_shifted_out")), ("params", obj(vec![("title", name), ("ms", t.audio_delay.clone())]))])));
            out.push(w);
        } else if t.loudness.is_some() && t.audio_gain > -encode::LOUDNESS_TP {
            let gain = g(t.audio_gain);
            let w = format!(
                "{where_}.audio.gain_db: {gain} dB after the loudness takes the peaks past full scale, so a limiter holds them under -1 dBFS (the loudest moments come out a little quieter); for a louder title without that, raise audio.loudness instead"
            );
            codes.push((w.clone(), obj(vec![("code", s("sound_limited")), ("params", obj(vec![("title", name), ("gain", Json::Str(gain))]))])));
            out.push(w);
        }
        Ok(out)
    }

    /// What is to be said of the music, the voices and the fades of a title (2.0)
    fn mix_notes(&mut self, t: &Title, where_: &str, codes: &mut Vec<(String, Json)>, issues: &mut Vec<Json>, length: &Json) -> Result<Vec<String>> {
        let (mut out, long) = (vec![], length.f());
        let name = if t.name.truthy() { t.name.clone() } else { s(&t.id) };
        let title = name.to_str();
        let mut say = |code: &str, text: String, more: Vec<(&str, Json)>| {
            let mut params = vec![("title", name.clone())];
            params.extend(more);
            codes.push((text.clone(), obj(vec![("code", s(code)), ("params", obj(params))])));
            out.push(text);
        };
        let fade = crate::soundmix::Fade::read(Some(&t.fade));
        if long > 0.0 && fade.fin + fade.fout > long + 1e-6 {
            say("fades_long", format!("Title \"{title}\": its fades are longer than it is, so they share its length."), vec![]);
        }
        let Some(mix) = crate::soundmix::Mix::read(Some(&t.mix)) else { return Ok(out) };
        if std::iter::once(mix.denoise).chain(mix.voice.iter().map(|p| p.denoise)).any(|d| d > 30.0) {
            say("denoise_strong", format!("Title \"{title}\": this much less noise makes voices sound hollow. 12 is usual."), vec![]);
        }
        for (key, pieces) in [("music", &mix.music), ("voice", &mix.voice)] {
            for (j, x) in pieces.iter().enumerate() {
                let (at, file) = (format!("{where_}.audio.{key}[{j}]"), basename(&x.file));
                let info = self.probe(&x.file)?;
                let f = |more: Vec<(&'static str, Json)>| [vec![("file", s(&file))], more].concat();
                if get(&info, "audio_streams").f() <= x.stream as f64 {
                    issues.push(coded(at, format!("{file} has no sound."), "piece_no_sound", vec![("file", s(&file))]));
                    continue;
                }
                let have = get(&info, "duration").f();
                if long <= 0.0 || have <= 0.0 {
                    continue;
                }
                if x.start >= long {
                    say("piece_outside", format!("Title \"{title}\": {file} starts after the end, so it is not heard."), f(vec![]));
                    continue;
                }
                let span = x.to.unwrap_or(have).min(have) - x.from;
                if span <= 0.0 {
                    let clock = crate::chapterfile::clock(have, 1)?;
                    issues.push(coded(at, format!("{file} is only {clock} long."), "piece_short", vec![("file", s(&file)), ("time", Json::Str(clock))]));
                    continue;
                }
                // (a song that is longer than its title is no surprise; a voice cut off is)
                let end = x.end.unwrap_or(if x.voice { x.start + span } else { 0.0 });
                if end > long + 0.1 {
                    say("piece_cut", format!("Title \"{title}\": {file} goes on past the end and is cut there."), f(vec![]));
                }
                if !x.repeat && x.end.is_some_and(|e| e.min(long) - x.start > span + 0.1) {
                    let time = crate::chapterfile::clock(x.start + span, 1)?;
                    let text = format!("Title \"{title}\": {file} ends at {time}, before the piece does. Tick Repeat, or shorten it.");
                    say("song_short", text, f(vec![("time", Json::Str(time))]));
                }
            }
        }
        Ok(out)
    }

    fn streams(&mut self, t: &Title) -> Result<Vec<Json>> {
        let et = etitle(t);
        let mut probes: Vec<(String, Result<Json>)> = vec![];
        // (title_streams asks in order; each once through the probe)
        let pairs: Vec<String> = if !et.clips.is_empty() {
            et.clips.iter().filter(|c| !c.still()).map(|c| c.source.clone()).collect()
        } else {
            et.audio_tracks.iter().map(|(src, _)| src.clone()).collect()
        };
        for p in pairs {
            let r = self.probe(&p);
            probes.push((p, r));
        }
        let mut k = 0;
        encode::title_streams(&et, &mut |_p: &str| {
            let r = probes[k].1.clone();
            k += 1;
            r
        })
    }

    /// _lpcm_to_16(t, where, probe, codes, code)
    fn lpcm_to_16(&mut self, p: &mut Project, ti: usize, where_: &str, codes: &mut Vec<(String, Json)>, code: &str) -> Result<String> {
        p.titles[ti].lpcm_depth = 16;
        let streams = self.streams(&p.titles[ti])?;
        let t = &mut p.titles[ti];
        t.lpcm_dither = encode::lpcm_dither(&etitle(t), &streams, 16);
        let why = if code == "lpcm_fit_16" {
            "24-bit LPCM would not let the titles fit on the disc"
        } else {
            "24-bit LPCM would leave the picture less than the DVD needs of its rate"
        };
        let w = format!("{where_}.audio: {why}, so the sound is written at 16 bits (dithered unless audio.dither is none)");
        let name = if t.name.truthy() { t.name.clone() } else { s(&t.id) };
        codes.push((w.clone(), obj(vec![("code", s(code)), ("params", obj(vec![("title", name)]))])));
        Ok(w)
    }

    /// _lpcm_notes(t, where, probe, bd, codes, issues)
    fn lpcm_notes(
        &mut self,
        p: &mut Project,
        ti: usize,
        where_: &str,
        bd: bool,
        codes: &mut Vec<(String, Json)>,
        issues: &mut Vec<Json>,
    ) -> Result<Vec<String>> {
        let streams = self.streams(&p.titles[ti])?;
        {
            let t = &mut p.titles[ti];
            let planned = encode::lpcm_plan(&etitle(t), &streams);
            let a = planned.as_arr().cloned().unwrap_or_default();
            t.lpcm_depth = a[0].f() as i64;
            t.lpcm_dither = a[1].as_str().map(String::from);
        }
        let t = &p.titles[ti];
        let room = encode::MAX_TOTAL_BPS - encode::MIN_VIDEO_BPS;
        let abps = audio_bps(t);
        if bd || t.lpcm_depth != 24 || !cmp_gt(&abps, &Json::Int(room)) {
            return Ok(vec![]);
        }
        if py_eq(&t.lpcm_bits, &Json::Int(24)) {
            let rate = fixed(abps.f() / 1e6, 2);
            issues.push(coded(
                format!("{where_}.audio.lpcm_bits"),
                format!(
                    "{} 24-bit LPCM tracks need {rate} Mbit/s; a DVD allows 9.8 Mbit/s in total and video needs at least 1 (set lpcm_bits to 16 or auto)",
                    t.audio_tracks.len()
                ),
                "lpcm_rate",
                vec![("n", int(t.audio_tracks.len() as i64)), ("rate", Json::Str(rate))],
            ));
            return Ok(vec![]);
        }
        Ok(vec![self.lpcm_to_16(p, ti, where_, codes, "lpcm_rate_16")?])
    }

    /// _clip_info(project, t, probe, issues, where)
    fn clip_info(&mut self, p: &mut Project, ti: usize, issues: &mut Vec<Json>, where_: &str) -> Result<Json> {
        let mut modes: Vec<String> = vec![];
        let ed = edisc(&p.disc);
        let clips = p.titles[ti].clips.clone();
        for (j, c) in clips.iter().enumerate() {
            let info = self.probe(c.source.as_deref().unwrap_or(""))?;
            let cw = format!("{where_}.clips[{j}]");
            let dur = match get(&info, "duration") {
                d if d.truthy() => d.f(),
                _ => 0.0,
            };
            if !truthy(&info, "has_video") {
                issues.push(plain_issue(format!("{cw}.source"), "no video stream".into()));
            } else if c.hold.is_some() {
                continue;
            } else if c.start >= dur && dur > 0.0 {
                issues.push(plain_issue(format!("{cw}.in"), format!("starts after the end of the file ({}s)", fixed(dur, 3))));
            }
            if truthy(&info, "has_video") && truthy(&info, "fps") {
                let m = encode::video_mode(&etitle(&p.titles[ti]), &info, &ed)?;
                if !modes.contains(&m) {
                    modes.push(m);
                }
            }
        }
        p.titles[ti].video_mode = Some(if modes.len() == 1 { modes.pop().unwrap() } else { "progressive".into() });
        let mode = p.titles[ti].video_mode.clone();
        let probes = std::cell::RefCell::new(&mut *self);
        let total = crate::clips::apply(p, ti, mode.as_deref(), &mut |path: &Json| probes.borrow_mut().probe_j(path))?;
        let t = p.titles[ti].clone();
        let first = t.clips.iter().find(|c| c.hold.is_none()).unwrap_or(&t.clips[0]);
        let mut out = self.probe(first.source.as_deref().unwrap_or(""))?;
        if !matches!(out, Json::Obj(_)) {
            out = Json::Obj(vec![]);
        }
        let (mut all, mut any) = (true, false);
        for c in &t.clips {
            if !truthy(&self.probe(c.source.as_deref().unwrap_or(""))?, "has_video") {
                all = false;
                break;
            }
        }
        for c in &t.clips {
            if truthy(&self.probe(c.source.as_deref().unwrap_or(""))?, "has_audio") {
                any = true;
                break;
            }
        }
        set(&mut out, "duration", Json::Float(total));
        set(&mut out, "path", Json::Null);
        set(&mut out, "has_video", Json::Bool(all));
        set(&mut out, "has_audio", Json::Bool(any));
        Ok(out)
    }

    // -- inspect ------------------------------------------------------------------------------

    /// unreadable(project, probe, angles): an issue for each file ffprobe cannot
    /// read, at its place, all of them at once (DECISIONS §514)
    fn unreadable(&mut self, p: &Project, angles: bool) -> Result<Vec<Json>> {
        let mut places: Vec<(String, String)> = vec![];
        for (i, t) in p.titles.iter().enumerate() {
            let where_ = format!("titles[{i}]");
            let source = t.source.clone().unwrap_or_default();
            let mut have = vec![source.clone()];
            if let Some(show) = &t.slideshow {
                let show = crate::slideshow::Show::from_model(show);
                for a in if t.slideshow.as_ref().unwrap().fit_to_audio { show.music()? } else { vec![] } {
                    places.push((format!("{where_}.slideshow.audio"), a.to_str()));
                    have.push(a.to_str());
                }
            } else if !t.clips.is_empty() {
                for (j, c) in t.clips.iter().enumerate() {
                    let file = c.source.clone().unwrap_or_default();
                    places.push((format!("{where_}.clips[{j}].source"), file.clone()));
                    have.push(file);
                }
            } else {
                places.push((format!("{where_}.source"), source));
            }
            for (j, tr) in t.audio_tracks.iter().enumerate() {
                let file = tr.source.clone().unwrap_or_default();
                if !have.contains(&file) {
                    places.push((format!("{where_}.audio_tracks[{j}].source"), file));
                }
            }
            for (j, a) in t.angles.iter().enumerate().filter(|_| angles) {
                places.push((format!("{where_}.angles[{j}]"), a.clone().unwrap_or_default()));
            }
        }
        let mut told: Vec<(String, String)> = vec![];
        for m in &p.menus {
            // (the pages of a menu share its files, which are told once)
            let id = m.id.split('~').next().unwrap_or("").to_string();
            let mut files = vec![
                (".background".to_string(), m.background.clone()),
                (".audio".to_string(), m.audio.clone()),
                (".background_video".to_string(), m.background_video.clone()),
            ];
            files.extend(m.buttons.iter().map(|b| (format!(" button {}.transition", py::repr_str(&b.id)), b.transition.clone())));
            for (what, path) in files {
                let Some(path) = nonempty(&path).map(str::to_string) else { continue };
                if !told.contains(&(id.clone(), path.clone())) {
                    told.push((id.clone(), path.clone()));
                    places.push((format!("menu {}{what}", py::repr_str(&m.id)), path));
                }
            }
        }
        let mut out = vec![];
        for (where_, path) in places {
            let Err(e) = self.probe(&path) else { continue };
            let (message, extra) = parts(&e);
            if e.kind != "ToolFailedError" || get(&extra, "code") != &s("cannot_read") {
                return Err(e);
            }
            let params = match extra.get("params") {
                Some(Json::Obj(v)) => v.clone(),
                _ => vec![],
            };
            let message = format!("{message} (a copy or a recording that was cut off? copy it again, or use another file)");
            out.push(issue(Json::Str(where_), Json::Str(message), s("cannot_read"), params));
        }
        Ok(out)
    }

    /// inspect(project, reporter, prepare, bd, web, avchd, capacity):
    /// (infos, plan); the titles are changed as Python changes them.
    #[allow(clippy::too_many_arguments)]
    pub fn inspect(
        &mut self,
        p: &mut Project,
        prepare: bool,
        bd: bool,
        web: bool,
        avchd: bool,
        capacity: Option<f64>,
    ) -> Result<(Vec<(String, Json)>, Plan)> {
        self.env.sees(p, None, &[]);
        self.call("tools.require", vec![("names", strs(&["ffprobe".into()]))])?;
        self.probes.clear();
        let mut issues: Vec<Json> = vec![];
        let mut infos: Vec<(String, Json)> = vec![];
        let mut cues: Vec<((String, usize), Vec<Json>)> = vec![];
        let mut warnings: Vec<String> = vec![];
        let mut codes: Vec<(String, Json)> = vec![];
        let compensated = self.compensated();
        issues.extend(self.script_issues(p, bd)?);
        auto::begin(p);
        let unread = self.unreadable(p, !(bd && !web && avchd))?;
        if !unread.is_empty() {
            issues.extend(unread);
            return media_check(issues);
        }
        if !bd {
            for (i, pl) in p.playlists.iter().enumerate() {
                if pl.order != s("sequential") {
                    warnings.push(format!(
                        "playlists[{i}].order: a DVD plays the items as listed ({} is for Blu-ray and the web version)",
                        pl.order.to_str()
                    ));
                }
            }
        }
        for ti in 0..p.titles.len() {
            let where_ = format!("titles[{ti}]");
            if p.titles[ti].slideshow.is_some() {
                let d = disc_for(p, &p.titles[ti]);
                let code = self.env.slideshow_code();
                let me = std::cell::RefCell::new(&mut *self);
                crate::slideshow::apply(&mut p.titles[ti], &d, &mut |path: &Json| me.borrow_mut().probe_j(path), compensated, &code)?;
                crate::clips::retime_thumbs(p, ti, None)?;
                let show = crate::slideshow::Show::from_model(p.titles[ti].slideshow.as_ref().unwrap());
                if crate::slideshow::overrun(&show, compensated)?.truthy() {
                    let dur = show.duration(compensated)?.f();
                    warnings.push(format!(
                        "{where_}.slideshow: {} pictures need at least {}s; the music ({}s) ends before them",
                        show.slides.len(),
                        fixed(dur, 1),
                        fixed(show.music_length.f(), 1)
                    ));
                }
            }
            // (before anything asks for its rate)
            let as_4k = if bd && !web && p.disc.uhd.is_some() {
                Some(self.uhd_picture(p, ti, &where_, &mut issues, &mut warnings, &mut codes)?)
            } else {
                None
            };
            let n = p.titles[ti].chapters.len();
            if !bd && n > DVD_CHAPTERS {
                let manual = p.titles[ti].slideshow.as_ref().is_some_and(|sh| sh.advance == s("manual"));
                if manual {
                    issues.push(plain_issue(
                        format!("{where_}.slideshow"),
                        format!("a slideshow advanced by hand has at most {DVD_CHAPTERS} pictures on a DVD (this one has {n}; a Blu-ray takes 999)"),
                    ));
                } else {
                    warnings.push(format!(
                        "{where_}: a DVD title has at most {DVD_CHAPTERS} chapters; chapters {}-{n} are part of chapter {DVD_CHAPTERS}",
                        DVD_CHAPTERS + 1
                    ));
                    let t = &mut p.titles[ti];
                    t.chapters.truncate(DVD_CHAPTERS);
                    t.chapter_names.truncate(DVD_CHAPTERS);
                    t.chapter_posters.truncate(DVD_CHAPTERS);
                }
            }
            let source = p.titles[ti].source.clone().unwrap_or_default();
            if p.titles[ti].slideshow.is_some() && !prepare && !pyos::isfile(&source) {
                let d = disc_for(p, &p.titles[ti]);
                let (w, h) = crate::slideshow::canvas(&d);
                let (fnum, fden) = p.disc.fps();
                let show = crate::slideshow::Show::from_model(p.titles[ti].slideshow.as_ref().unwrap());
                let audio = p.titles[ti].slideshow.as_ref().unwrap().audio.truthy();
                infos.push((
                    p.titles[ti].id.clone(),
                    obj(vec![
                        ("duration", show.duration(compensated)?),
                        ("has_video", Json::Bool(true)),
                        ("width", int(w)),
                        ("height", int(h)),
                        ("sar", int(1)),
                        ("fps", Json::Float(fnum as f64 / fden as f64)),
                        ("unrendered", Json::Bool(true)),
                        ("audio_streams", int(if audio { 1 } else { 0 })),
                    ]),
                ));
                continue;
            }
            if p.titles[ti].slideshow.is_some() {
                let id = p.titles[ti].id.clone();
                let log = join(&dirname(&source), &format!("{id}.log"));
                self.env.sees(p, None, &[]);
                self.call("slideshow.ensure", vec![("title", s(&id)), ("source", s(&source)), ("log", Json::Str(log))])?;
            }
            let mut info;
            if !p.titles[ti].clips.is_empty() {
                info = self.clip_info(p, ti, &mut issues, &where_)?;
            } else {
                info = self.probe(&source)?;
                if truthy(&info, "duration") {
                    let end = py::Num::from_json(get(&info, "duration"));
                    crate::clips::retime_thumbs(p, ti, end)?;
                }
                if !truthy(&info, "has_video") && truthy(&info, "has_audio") {
                    let t = &p.titles[ti];
                    let d = edisc(&disc_for(p, t));
                    let pic = match nonempty(&t.picture) {
                        // (encode.sound_only probes it itself: not the check's probe)
                        Some(pp) => Some(self.env.call("encode.probe", obj(vec![("path", s(pp))]))?),
                        None => None,
                    };
                    info = encode::sound_only_with(&info, &etitle(t), &d, pic.as_ref());
                    if nonempty(&t.picture).is_none() {
                        let w = format!(
                            "{where_}: {} has sound and no picture; the title shows a black picture (give it a still: {where_}.picture, or make it a slideshow)",
                            basename(&source)
                        );
                        let name = if t.name.truthy() { t.name.clone() } else { s(&t.id) };
                        warnings.push(w.clone());
                        codes.push((w, obj(vec![("code", s("sound_only_black")), ("params", obj(vec![("title", name)]))])));
                    }
                } else if nonempty(&p.titles[ti].picture).is_some() {
                    warnings.push(format!("{where_}.picture: the source has a picture of its own; the still is not used"));
                }
                if truthy(&info, "has_video") && truthy(&info, "fps") {
                    let m = encode::video_mode(&etitle(&p.titles[ti]), &info, &edisc(&p.disc))?;
                    p.titles[ti].video_mode = Some(m);
                }
            }
            if as_4k.is_some() {
                p.titles[ti].video_mode = as_4k;
            }
            json_set_pair(&mut infos, &p.titles[ti].id.clone(), info.clone());
            if avchd {
                self.avchd_picture(p, ti, &info, &mut warnings, &mut codes)?;
            }
            let t = p.titles[ti].clone();
            for (w, c) in self.source_notes(&t, &info, &where_)? {
                warnings.push(w.clone());
                codes.push((w, c));
            }
            // (an HDR recording)
            let mut hdr: Vec<String> = vec![];
            if t.slideshow.is_none() {
                let srcs: Vec<String> = {
                    let v: Vec<String> =
                        t.clips.iter().filter(|c| c.hold.is_none()).map(|c| c.source.clone().unwrap_or_default()).collect();
                    if v.is_empty() {
                        vec![source.clone()]
                    } else {
                        v
                    }
                };
                for x in srcs {
                    if truthy(&self.probe(&x)?, "hdr") {
                        hdr.push(x);
                    }
                }
            }
            if !hdr.is_empty() && t.uhd.is_none() && t.tone_map.truthy() && !self.has_filter("zscale")? {
                warnings.push(format!(
                    "{where_}: {} is HDR video; this ffmpeg has no zscale filter (zimg), so it cannot be tone-mapped and will look flat on the disc. Install an ffmpeg built with zimg.",
                    basename(&hdr[0])
                ));
            }
            let most = crate::project::audio_track_limit(if avchd {
                "avchd"
            } else if bd && !web {
                "bluray"
            } else {
                "dvd"
            });
            if t.audio_tracks.len() as i64 > most && !(web || !t.clips.is_empty()) {
                issues.push(plain_issue(
                    format!("{where_}.audio_tracks"),
                    format!(
                        "{} audio tracks; {} title has at most {most} (a Blu-ray {})",
                        t.audio_tracks.len(),
                        if avchd { "an AVCHD" } else { "a DVD" },
                        crate::project::BD_AUDIO_TRACKS
                    ),
                ));
            }
            p.titles[ti].dts_hd = vec![Json::Null; t.audio_tracks.len()];
            p.titles[ti].audio_peak_bps = Json::Int(0);
            let mut peaks: Vec<Json> = vec![Json::Null; t.audio_tracks.len()];
            // (2.0 reopen: a title of a disc's own clips goes as it is: nothing of it is encoded)
            let ready = bd && !web && !avchd && p.disc.uhd.is_none() && self.settle_ready(p, ti, &mut info, &mut infos, &where_, &mut warnings, &mut codes)?;
            let t = p.titles[ti].clone();
            for (j, tr) in t.audio_tracks.iter().enumerate().filter(|_| !ready) {
                let src = tr.source.clone().unwrap_or_default();
                let pr = self.probe(&src)?;
                let have = pr.get("audio_streams").cloned().unwrap_or(Json::Int(0));
                let stream = tr.stream.f() as i64;
                let at = format!("{where_}.audio_tracks[{j}]");
                let codec = p.titles[ti].audio_codec.clone();
                if ge(&tr.stream, &have) && !(src == source && stream == 0) {
                    issues.push(plain_issue(
                        at,
                        format!("{} has {} audio stream(s); stream {} does not exist", basename(&src), have.to_str(), tr.stream.to_str()),
                    ));
                } else if t.audio_passthrough {
                    let streams = pr.get("audio").filter(|a| a.truthy()).and_then(Json::as_arr).cloned();
                    let a = match streams {
                        Some(v) => match v.get(stream as usize) {
                            Some(x) => x.clone(),
                            None => return raise("IndexError", "list index out of range"),
                        },
                        None => Json::Obj(vec![]),
                    };
                    let is_dts = codec == s("dts");
                    let name = if is_dts { "DTS" } else { "AC-3" };
                    let hd = if bd && is_dts { dts_hd_kind(get(&a, "profile")) } else { None };
                    let rate = get(&a, "rate");
                    let rate_ok = if hd.is_some() {
                        [48000, 96000, 192000].iter().any(|r| py_eq(rate, &Json::Int(*r)))
                    } else {
                        py_eq(rate, &Json::Int(48000))
                    };
                    let channels = get(&a, "channels");
                    let ch_n = if channels.truthy() { channels.clone() } else { Json::Int(0) };
                    if !truthy(&a, "codec") {
                        issues.push(plain_issue(
                            at,
                            format!("{} has no audio stream to copy (turn off audio.passthrough)", basename(&src)),
                        ));
                    } else if is_dts && get(&a, "profile") == &s("DTS Express") {
                        issues.push(plain_issue(
                            at,
                            format!(
                                "{} audio stream {} is DTS Express, which has no DTS core to copy (choose AC-3 or LPCM to encode it)",
                                basename(&src),
                                tr.stream.to_str()
                            ),
                        ));
                    } else if !py_eq(get(&a, "codec"), &codec) || !rate_ok {
                        let tail = if is_dts {
                            " (DTS-HD at 96 or 192 kHz too, on a Blu-ray; choose AC-3 or LPCM to encode it)"
                        } else {
                            " (turn off audio.passthrough)"
                        };
                        issues.push(plain_issue(
                            at,
                            format!(
                                "{} audio stream {} is {} {} Hz; only 48 kHz {name} can be copied{tail}",
                                basename(&src),
                                tr.stream.to_str(),
                                get(&a, "codec").to_str(),
                                rate.to_str()
                            ),
                        ));
                    } else if if !is_dts {
                        !py_eq(channels, &p.titles[ti].audio_channels)
                    } else {
                        cmp_gt(&ch_n, &Json::Int(2)) != cmp_gt(&p.titles[ti].audio_channels, &Json::Int(2))
                    } {
                        let want = if !is_dts {
                            channels.clone()
                        } else {
                            Json::Int(if cmp_gt(&ch_n, &Json::Int(2)) { 6 } else { 2 })
                        };
                        issues.push(plain_issue(
                            format!("{where_}.audio.channels"),
                            format!(
                                "the {name} source has {} channel(s); set audio.channels to {} to copy it",
                                channels.to_str(),
                                want.to_str()
                            ),
                        ));
                    } else if let Some(hd) = hd {
                        let rates = self.call("encode.audio_rates", vec![("path", s(&src)), ("stream", tr.stream.clone())])?;
                        let Some(rv) = rates.as_arr().filter(|r| !r.is_empty()).cloned() else {
                            issues.push(plain_issue(
                                at,
                                format!("{}: the DTS-HD stream's packets cannot be read", basename(&src)),
                            ));
                            continue;
                        };
                        p.titles[ti].dts_hd[j] = Json::Arr(vec![s(hd), rate.clone()]);
                        let ab = p.titles[ti].audio_bitrate.clone();
                        p.titles[ti].audio_bitrate = if cmp_gt(&rv[0], &ab) { rv[0].clone() } else { ab };
                        peaks[j] = rv[1].clone();
                    } else if is_dts {
                        if truthy(&a, "bit_rate") {
                            let prof = get(&a, "profile");
                            let prof = if prof.truthy() { prof.as_str().unwrap_or("") } else { "DTS" };
                            if DTS_PLAIN.contains(&prof) {
                                p.titles[ti].audio_bitrate = get(&a, "bit_rate").clone();
                            }
                        }
                        let ab = p.titles[ti].audio_bitrate.clone();
                        if !bd && cmp_gt(&ab, &Json::Int(DVD_DTS_MAX)) {
                            issues.push(plain_issue(
                                at,
                                format!("{}: DTS at {}k; a DVD takes DTS up to 1536k", basename(&src), (ab.f() as i64).div_euclid(1000)),
                            ));
                        }
                    } else if truthy(&a, "bit_rate") {
                        let ab = p.titles[ti].audio_bitrate.clone();
                        let br = get(&a, "bit_rate").clone();
                        p.titles[ti].audio_bitrate = if cmp_gt(&br, &ab) { br } else { ab };
                    }
                } else if py_eq(&p.titles[ti].audio_channels, &Json::Int(6)) && stream == 0 {
                    let ch = pr.get("audio_channels").cloned().unwrap_or(Json::Int(0));
                    if cmp_gt(&ch, &Json::Int(0)) && py::json_lt(&ch, &Json::Int(6)) {
                        warnings.push(format!(
                            "{at}: {} has {} channel(s); the 5.1 track will only use the front speakers",
                            basename(&src),
                            ch.to_str()
                        ));
                    }
                }
            }
            if p.titles[ti].dts_hd.iter().any(Json::truthy) {
                let ab = p.titles[ti].audio_bitrate.clone();
                let mut total = 0i64;
                for pk in &peaks {
                    total += if pk.truthy() { pk.f() as i64 } else { ab.f() as i64 };
                }
                p.titles[ti].audio_peak_bps = Json::Int(total);
            }
            if p.titles[ti].audio_codec == s("lpcm") {
                let w = self.lpcm_notes(p, ti, &where_, bd, &mut codes, &mut issues)?;
                warnings.extend(w);
            }
            let t = p.titles[ti].clone();
            if nonempty(&t.captions).is_some() && bd {
                warnings.push(format!("{where_}.captions: closed captions are for DVD and are left out here"));
            } else if let Some(cap) = nonempty(&t.captions) {
                let film = t.video_mode.as_deref() == Some("pulldown")
                    || (!t.transcode.truthy() && truthy(&info, "has_video") && encode::is_film(&info, &edisc(&disc_for(p, &t)))?);
                if film {
                    issues.push(plain_issue(
                        format!("{where_}.captions"),
                        "closed captions need 29.97 fps video; this title is film with 3:2 pulldown (set scan to interlaced)".into(),
                    ));
                } else {
                    let r = captions::load(self.env.dvdcc(), cap, &Json::Float(t.captions_offset), &s("bottom"), &s("NTSC"));
                    match r {
                        Ok(v) => {
                            for note in v.as_arr().and_then(|a| a.get(1)).and_then(Json::as_arr).cloned().unwrap_or_default() {
                                warnings.push(format!("{where_}.captions: {}", note.to_str()));
                            }
                        }
                        Err(e) if e.kind == "ProjectError" => {
                            issues.push(plain_issue(format!("{where_}.captions"), parts(&e).0));
                        }
                        Err(e) => return Err(e),
                    }
                }
            }
            if t.audio_codec == s("dts") && !bd {
                warnings.push(format!(
                    "{where_}.audio.codec: DTS only: a DVD player without a DTS decoder plays no sound unless it passes DTS on to an amplifier (DVDs normally carry an AC-3 or LPCM track too)"
                ));
            }
            let drop = !t.angles.is_empty() && bd && !web && avchd;
            if drop {
                warnings.push(format!("{where_}.angles: an AVCHD card leaves angles out"));
            } else if !t.angles.is_empty() && !web {
                let most = crate::project::angle_limit(if bd { "bluray" } else { "dvd" });
                let n = t.angles.len() as i64;
                if n > most {
                    issues.push(coded(
                        format!("{where_}.angles"),
                        format!(
                            "{n} angles besides the source; {} title has at most {most} ({} with the source): remove {}",
                            if bd { "a Blu-ray" } else { "a DVD" },
                            most + 1,
                            n - most
                        ),
                        "too_many_angles",
                        vec![("n", int(n)), ("max", int(most))],
                    ));
                }
                if bd {
                    if let Some(rm) = nonempty(&t.remote_menu) {
                        issues.push(coded(
                            format!("{where_}.angles"),
                            format!(
                                "a Blu-ray title with angles cannot have a pop-up menu (its buttons would be in angle 1's picture alone): clear the title's Menu-key menu ({rm}) or its angles"
                            ),
                            "bd_angles_popup",
                            vec![("title", s(&t.id)), ("menu", s(rm))],
                        ));
                    }
                }
            }
            if !drop {
                for (j, path) in t.angles.iter().enumerate() {
                    let path = path.clone().unwrap_or_default();
                    let a = self.probe(&path)?;
                    let novideo = !truthy(&a, "has_video") || !truthy(&a, "duration");
                    if web {
                        if novideo {
                            issues.push(coded(format!("{where_}.angles[{j}]"), "no video stream".into(), "no_video", vec![]));
                        }
                        continue;
                    }
                    if novideo {
                        issues.push(coded(format!("{where_}.angles[{j}]"), "no video stream".into(), "no_video", vec![]));
                    } else if truthy(&info, "duration") && get(&a, "duration").f() < get(&info, "duration").f() - 0.05 {
                        issues.push(plain_issue(
                            format!("{where_}.angles[{j}]"),
                            format!(
                                "{} is {}s, shorter than the title ({}s); every angle plays as long as the source",
                                basename(&path),
                                fixed(get(&a, "duration").f(), 2),
                                fixed(get(&info, "duration").f(), 2)
                            ),
                        ));
                    }
                }
            }
            let mn = self.mix_notes(&t, &where_, &mut codes, &mut issues, get(&info, "duration"))?;
            warnings.extend(mn);
            let sn = self.sound_notes(&t, &where_, &mut codes, get(&info, "duration"))?;
            warnings.extend(sn);
            let mut sources: Vec<&Option<String>> = vec![];
            for x in if t.clips.is_empty() { vec![&t.source] } else { t.clips.iter().map(|c| &c.source).collect() } {
                if !sources.contains(&x) {
                    sources.push(x);
                }
            }
            for path in sources.into_iter().filter_map(nonempty) {
                if crate::encode::cut_off(path) != 0 {
                    let file = basename(path);
                    let w = format!(
                        "{where_}.source: {file} is cut off (a copy or a download that stopped): what it lacks will be \
                         missing on the disc. Copy the file again"
                    );
                    let name = if t.name.truthy() { t.name.clone() } else { s(&t.id) };
                    let params = obj(vec![("title", name), ("file", s(&file))]);
                    codes.push((w.clone(), obj(vec![("code", s("source_cut_off")), ("params", params)])));
                    warnings.push(w);
                }
            }
            for (j, sub) in t.subtitles.iter().enumerate() {
                let file = sub.file.clone().unwrap_or_default();
                if sub.stream.is_some() {
                    // (2.0 reopen: pictures, not words; none are read for a title that is used as it is)
                    let list = if t.ready.is_empty() { self.call("reopen.pictures", vec![("title", s(&t.id)), ("track", int(j as i64)), ("bluray", Json::Bool(bd))])? } else { Json::Arr(vec![]) };
                    cues.push(((t.id.clone(), j), shifted(list.as_arr().cloned().unwrap_or_default(), sub.offset)));
                    continue;
                }
                let loaded = match self.call("subtitles.load_subtitles", vec![("path", s(&file)), ("standard", s(&p.disc.standard))]) {
                    Err(e) if e.kind == "ProjectError" => {
                        // (not a subtitle file it can read; §514)
                        issues.push(plain_issue(format!("{where_}.subtitles[{j}].file"), parts(&e).0));
                        cues.push(((t.id.clone(), j), vec![]));
                        continue;
                    }
                    r => r?,
                };
                let list = shifted(loaded.as_arr().cloned().unwrap_or_default(), sub.offset);
                if list.is_empty() {
                    warnings.push(format!("{where_}.subtitles[{j}]: {} has no cues", basename(&file)));
                }
                cues.push(((t.id.clone(), j), list));
            }
            if !t.subtitles.is_empty() && !bd {
                let tracks: Vec<(Json, Vec<Json>)> = t
                    .subtitles
                    .iter()
                    .enumerate()
                    .map(|(j, sub)| {
                        let c = cues.iter().rev().find(|(k, _)| k.0 == t.id && k.1 == j).map(|(_, v)| v.clone()).unwrap_or_default();
                        (sub.color.clone(), c)
                    })
                    .collect();
                let need = palette_size(&tracks, &p.disc.subtitle_style);
                if need > 16 {
                    issues.push(coded(
                        format!("{where_}.subtitles"),
                        format!("the subtitles use too many text colours ({need} subpicture colours; a DVD title has 16): use fewer"),
                        "subtitle_colours",
                        vec![("n", int(need))],
                    ));
                }
            }
            if !truthy(&info, "has_video") {
                issues.push(coded(format!("{where_}.source"), "no video stream".into(), "no_video", vec![]));
                continue;
            }
            if !truthy(&info, "duration") {
                issues.push(coded(format!("{where_}.source"), "cannot determine duration".into(), "no_duration", vec![]));
                continue;
            }
            let duration = get(&info, "duration").f();
            if !ready && !t.auto {
                self.copied_picture(p, ti, &mut info, (bd, web, avchd), &mut issues, &mut warnings, &mut codes)?;
            }
            let t = p.titles[ti].clone();
            for j in 0..t.subtitles.len() {
                let c = cues.iter().rev().find(|(k, _)| k.0 == t.id && k.1 == j).map(|(_, v)| v.clone()).unwrap_or_default();
                let back = t.subtitles[j].file.as_deref().map(crate::subtitles::backwards).unwrap_or_default();
                if let Some(first) = back.iter().copied().reduce(f64::min) {
                    warnings.push(format!(
                        "{where_}.subtitles[{j}]: {} cue(s) end before or as they start (the first at {}) and will not show",
                        back.len(),
                        ts(first)
                    ));
                }
                let late = c.iter().filter(|x| get(x, "start").f() >= duration).count();
                if late > 0 {
                    warnings.push(format!(
                        "{where_}.subtitles[{j}]: {late} cue(s) start after the end of the video and will not show"
                    ));
                }
            }
            for (j, c) in t.chapters.iter().enumerate() {
                if *c >= duration {
                    issues.push(coded(
                        format!("{where_}.chapters[{j}]"),
                        format!("chapter at {}s is beyond the end ({}s)", fixed(*c, 3), fixed(duration, 3)),
                        "chapter_past_end",
                        vec![("at", r3(*c)), ("end", r3(duration))],
                    ));
                }
            }
            for (j, b) in t.buttons.iter().enumerate() {
                if bd {
                    if !web {
                        issues.push(plain_issue(
                            format!("{where_}.buttons"),
                            "buttons over a title are for DVD; a Blu-ray title has none yet".into(),
                        ));
                    }
                    break;
                }
                if b.start >= duration {
                    issues.push(coded(
                        format!("{where_}.buttons[{j}].start"),
                        format!("the button starts at {}s, after the end ({}s)", fixed(b.start, 3), fixed(duration, 3)),
                        "button_past_end",
                        vec![("at", r3(b.start)), ("end", r3(duration))],
                    ));
                } else if let Some(e) = b.end.filter(|e| *e > duration) {
                    warnings.push(format!(
                        "{where_}.buttons[{j}]: ends at {}s, after the title ({}s); shown to its end",
                        fixed(e, 3),
                        fixed(duration, 3)
                    ));
                }
            }
            json_set_pair(&mut infos, &t.id, info);
        }
        let menus = p.menus.clone();
        for m in &menus {
            for (what, path) in [("background", &m.background), ("audio", &m.audio), ("background_video", &m.background_video)] {
                let Some(path) = nonempty(path) else { continue };
                let info = self.probe(path)?;
                if what == "audio" && m.audio_start > 0.0 && truthy(&info, "duration") && m.audio_start >= get(&info, "duration").f() {
                    issues.push(coded(
                        format!("menu {}.audio_start", py::repr_str(&m.id)),
                        "music starts beyond the end of its file".into(),
                        "music_past_end",
                        vec![],
                    ));
                }
                if what == "audio" && !truthy(&info, "has_audio") {
                    issues.push(coded(format!("menu {}.audio", py::repr_str(&m.id)), "no audio stream".into(), "no_audio", vec![]));
                }
                if what == "background_video" && !(truthy(&info, "has_video") && truthy(&info, "duration")) {
                    issues.push(coded(
                        format!("menu {}.background_video", py::repr_str(&m.id)),
                        "not a video with a known duration".into(),
                        "not_video",
                        vec![],
                    ));
                }
            }
        }
        if !bd {
            let most = crate::videots::menu_buttons_most(p);
            for m in &menus {
                if m.buttons.len() as i64 > most {
                    let w = format!(
                        "menu {}: {} buttons, more than the {most} a 16:9 DVD menu has with highlights for the letterboxed picture, so on a 4:3 TV its highlights will be off the buttons; {most} or fewer buttons a page fixes it",
                        py::repr_str(&m.id),
                        m.buttons.len()
                    );
                    codes.push((
                        w.clone(),
                        obj(vec![
                            ("code", s("wide_menu_buttons")),
                            ("params", obj(vec![("menu", s(&m.id)), ("n", int(m.buttons.len() as i64)), ("max", int(most))])),
                        ]),
                    ));
                    warnings.push(w);
                }
            }
        }
        for (mid, bid) in p.link_effects() {
            let b = p.menu(&mid).and_then(|m| m.buttons.iter().find(|b| b.id == bid)).cloned().unwrap();
            if !(bd || web) && b.transition_duration > MAX_MENU_SECONDS {
                issues.push(coded(
                    format!("menu {} button {}.transition_duration", py::repr_str(&mid), py::repr_str(&bid)),
                    format!("a DVD's link transition is at most {} s, as a menu is", g(MAX_MENU_SECONDS)),
                    "dvd_menu_too_long",
                    vec![("menu", s(&bid)), ("seconds", r3(b.transition_duration))],
                ));
            }
        }
        let mut paths: Vec<String> = p.link_transitions().iter().map(|k| k.as_arr().unwrap()[0].to_str()).collect();
        paths.sort();
        paths.dedup();
        for path in &paths {
            let info = self.probe(path)?;
            if !(truthy(&info, "has_video") && truthy(&info, "duration")) {
                issues.push(coded(
                    format!("transition {}", py::repr_str(&basename(path))),
                    "a link transition must be a video with a known duration".into(),
                    "not_video",
                    vec![],
                ));
            }
        }
        let longest = if bd || web { None } else { Some(MAX_MENU_SECONDS) };
        for m in &menus {
            if let (Some(l), Some(d)) = (longest, m.duration.filter(|d| *d != 0.0)) {
                if d > l {
                    issues.push(coded(
                        format!("menu {}.duration", py::repr_str(&m.id)),
                        format!(
                            "a DVD menu is at most {} s ({} s): every menu goes in one file that must stay under 1 GiB; a Blu-ray's menus can be longer",
                            g(l),
                            g(d)
                        ),
                        "dvd_menu_too_long",
                        vec![("menu", s(&m.id)), ("seconds", r3(d))],
                    ));
                    continue;
                }
            }
            if m.loop_point != 0.0 && m.loop_point >= self.menu_seconds(m, longest)? - 0.5 {
                let what = if m.fade_in == m.loop_point { "fade_in" } else { "loop_point" };
                let name = if what == "fade_in" { "the fade-in ending at" } else { "loop point" };
                let ms = self.menu_seconds(m, longest)?;
                issues.push(plain_issue(
                    format!("menu {}.{what}", py::repr_str(&m.id)),
                    format!(
                        "{name} {}s must be at least 0.5 s before the end of the menu ({}s)",
                        fixed(m.loop_point, 2),
                        fixed(ms, 2)
                    ),
                ));
            }
            if m.fade_out != 0.0 && self.menu_seconds(m, longest)? - m.fade_out < m.loop_point {
                let ms = self.menu_seconds(m, longest)?;
                issues.push(plain_issue(
                    format!("menu {}.fade_out", py::repr_str(&m.id)),
                    format!(
                        "the fade-out of {}s starts before the loop point {}s: the menu is {}s long",
                        fixed(m.fade_out, 2),
                        fixed(m.loop_point, 2),
                        fixed(ms, 2)
                    ),
                ));
            }
        }
        if !issues.is_empty() {
            return media_check(issues);
        }
        // (every title is known: which of the pictures left to themselves are used as they are; §502)
        let mut whys = self.auto_titles(p, &infos, bd, web, avchd)?;
        let mut tr_parts = vec![];
        for k in p.link_transitions() {
            let info = self.probe(&k.as_arr().unwrap()[0].to_str())?;
            match info.get("duration") {
                Some(d) => tr_parts.push(d.f()),
                None => return raise("KeyError", "'duration'"),
            }
        }
        let mut transitions = crate::labels::py_sum(tr_parts.into_iter(), compensated);
        let effects: Vec<f64> = p
            .link_effects()
            .iter()
            .map(|(mid, bid)| p.menu(mid).unwrap().buttons.iter().find(|b| &b.id == bid).unwrap().transition_duration)
            .collect();
        transitions += crate::labels::py_sum(effects.into_iter(), compensated);
        let mut ms = vec![];
        let mut motion = vec![];
        for m in &menus {
            let x = self.menu_seconds(m, longest)?;
            ms.push(x);
            if nonempty(&m.background_video).is_some() || animated(m) {
                motion.push(x);
            }
        }
        let menu_total = crate::labels::py_sum(ms.into_iter(), compensated) + transitions;
        let motion_total = crate::labels::py_sum(motion.into_iter(), compensated) + transitions;
        let rom = rom_bytes(p);
        let mut cue_text = String::new();
        for (_, cs) in &cues {
            for c in cs {
                for line in get(c, "lines").as_arr().cloned().unwrap_or_default() {
                    cue_text.push_str(&line.to_str());
                }
            }
        }
        let own = get(&p.disc.subtitle_style, "font").clone();
        let own_given = own.truthy();
        let mut font = Json::Null;
        let mut sub_font = Json::Null;
        if !p.menus.is_empty() || !cues.is_empty() {
            font = self.call("menu.disc_font", vec![("cue_text", Json::Str(if own_given { String::new() } else { cue_text.clone() }))])?;
        }
        if own_given && !cues.is_empty() {
            match self.call("menu.find_font", vec![("explicit", own.clone()), ("text", Json::Str(cue_text.clone()))]) {
                Ok(f) => sub_font = f,
                Err(e) if e.message.contains("\0\0") => {
                    let (m, extra) = parts(&e);
                    let hint = if get(&extra, "hint").truthy() {
                        s("drawtext would draw them as empty boxes. Choose a font that covers these characters.")
                    } else {
                        get(&extra, "hint").clone()
                    };
                    return err(
                        "OncemoreError",
                        format!("disc.subtitle_style.font: {m}"),
                        vec![("hint", hint), ("code", get(&extra, "code").clone()), ("params", get(&extra, "params").clone())],
                    );
                }
                Err(e) => return Err(e),
            }
        }
        self.call("menu.check_element_fonts", vec![("font", font.clone())])?;
        if prepare && !p.link_effects().is_empty() {
            self.make_link_effects(p, &font, bd)?;
        }
        if !cues.is_empty() && !web {
            let sf = if sub_font.truthy() { sub_font.clone() } else { font.clone() };
            let w = self.subtitle_fit(p, &cues, &sf, bd)?;
            warnings.extend(w);
        }
        if !bd {
            if let Some(big) = self.menus_estimate(p)? {
                return menu_check(vec![big]);
            }
            let long = self.still_holds(p)?;
            if !long.is_empty() {
                return menu_check(long);
            }
        }
        if prepare {
            let r = self.call("build.menu_checks", vec![("font", font.clone())])?;
            let a = r.as_arr().cloned().unwrap_or_default();
            let overlapping = a.first().and_then(Json::as_arr).cloned().unwrap_or_default();
            if !overlapping.is_empty() {
                return menu_check(overlapping);
            }
            for w in a.get(1).and_then(Json::as_arr).cloned().unwrap_or_default() {
                warnings.push(w.to_str());
            }
        }
        // (an AVCHD for a disc has that disc's room; a card has as much as it has)
        let folder = web || (avchd && capacity.is_none());
        let mut bd_menus = int(0);
        if bd {
            let mut bd_parts = vec![];
            for m in &menus {
                bd_parts.push(if crate::bdmenu::plays_still(m) { STILL_SECONDS } else { self.menu_seconds(m, longest)? });
            }
            // (an int 0 when there is nothing to add up, as sum() of nothing)
            let nothing = bd_parts.is_empty() && p.link_transitions().is_empty() && p.link_effects().is_empty();
            if !nothing {
                bd_menus = Json::Float(transitions + crate::labels::py_sum(bd_parts.into_iter(), compensated));
            }
        }
        let target = p.disc.bluray_target.clone();
        self.auto_room(p, &infos, bd, &mut whys, &mut |b, q| {
            let (mut w, mut c) = (vec![], vec![]);
            if bd {
                let (copied, items) = bd_items(q, &infos)?;
                let most = if avchd { crate::avchd::most(q)? } else { Json::Null };
                b.lpcm_fit_bd(q, &items, folder, bd_menus.clone(), rom, &target, &most, &mut w, &mut c, &infos, &copied)
            } else {
                b.lpcm_fit_dvd(q, &infos, capacity, menu_total, motion_total, rom, &mut w)
            }
        })?;
        self.unready(p, &mut infos);
        if bd && !web && p.disc.bluray_hardware {
            let w = self.hardware_notes(p, &mut codes)?;
            warnings.extend(w);
        }
        let mut plan;
        if bd {
            let (copied, items) = bd_items(p, &infos)?;
            if avchd {
                let refused = crate::avchd::issues(p, &copied)?;
                if refused.as_arr().is_some_and(|r| !r.is_empty()) {
                    return media_check(refused.as_arr().cloned().unwrap());
                }
                self.avchd_players(p, &mut warnings, &mut codes)?;
            }
            let max_bps = if avchd { crate::avchd::most(p)? } else { Json::Null };
            let uhd = !web && p.disc.uhd.is_some();
            plan = self.lpcm_fit_bd(p, &items, folder, bd_menus, rom, &target, &max_bps, &mut warnings, &mut codes, &infos, &copied)?;
            let max = get(&plan, "max_bps").clone();
            set(&mut plan, "video_bps", max.clone());
            let per: Vec<Json> =
                p.titles.iter().map(|t| copied.iter().find(|(k, _)| k == &t.id).map_or_else(
                    || t.bd_max_bps.filter(|m| (*m as f64) < max.f()).map_or(max.clone(), Json::Int), |(_, c)| c.clone())).collect();
            set(&mut plan, "per_title", Json::Arr(per));
            if uhd {
                self.uhd_notes(p, &max, &mut warnings, &mut codes)?;
            }
            if folder {
                let e = get(&plan, "estimated_bytes").clone();
                set(&mut plan, "capacity", e);
            } else if p.disc.bluray_fit && !avchd {
                fit::fill(&mut plan);
            }
        } else {
            plan = self.lpcm_fit_dvd(p, &infos, capacity, menu_total, motion_total, rom, &mut warnings)?;
        }
        if let Some(v) = auto::told(p, &infos, &whys)? {
            set(&mut plan, "auto", v);
        }
        if let Some((w, code)) = auto::moved_chapters(p) {
            codes.push((w.clone(), code));
            warnings.push(w);
        }
        set(&mut plan, "font", font.clone());
        set(&mut plan, "subtitle_font", if sub_font.truthy() { sub_font } else { font });
        let mut all = warnings.iter().map(|w| s(w)).collect::<Vec<_>>();
        all.extend(get(&plan, "warnings").as_arr().cloned().unwrap_or_default());
        set(&mut plan, "warnings", Json::Arr(all));
        let mut wc: Vec<(String, Json)> = vec![];
        for (k, v) in codes {
            json::set(&mut wc, &k, v);
        }
        if let Json::Obj(extra) = get(&plan, "warning_codes").clone() {
            for (k, v) in extra {
                json::set(&mut wc, &k, v);
            }
        }
        set(&mut plan, "warning_codes", Json::Obj(wc));
        Ok((infos, Plan { d: plan, probes: self.probes.clone(), cues }))
    }

    /// What `transcode: false` comes to: the picture is copied (bd_copy, bd_headers), encoded anyway, or it cannot be
    #[allow(clippy::too_many_arguments)]
    fn copied_picture(
        &mut self,
        p: &mut Project,
        ti: usize,
        info: &mut Json,
        (bd, web, avchd): (bool, bool, bool),
        issues: &mut Vec<Json>,
        warnings: &mut Vec<String>,
        codes: &mut Vec<(String, Json)>,
    ) -> Result<()> {
        let where_ = format!("titles[{ti}]");
        let t = p.titles[ti].clone();
        if !t.transcode.truthy() && bd {
            let (why, whole) = self.bd_copy_reasons(p, &t, info, !web && !avchd)?;
            p.titles[ti].bd_copy = why.is_empty();
            p.titles[ti].bd_headers = why.is_empty() && whole;
            let room = self.call("bluray.title_max_bps", vec![("title", title_state(&p.titles[ti]))])?;
            if p.titles[ti].bd_copy && p.titles[ti].audio_peak_bps.truthy() {
                let sv = encode::source_video_bps(info, true)?;
                if cmp_gt(&sv, &room) {
                    warnings.push(format!(
                        "{where_}.audio: the copied picture ({} Mbit/s) and the DTS-HD sound (up to {}) may be more than a player reads; set transcode to encode the picture at up to {} Mbit/s",
                        fixed(sv.f() / 1e6, 1),
                        fixed(p.titles[ti].audio_peak_bps.f() / 1e6, 1),
                        fixed(room.f() / 1e6, 1)
                    ));
                }
            }
            if !why.is_empty() {
                warnings.push(format!("{where_}.transcode: the picture is encoded for the Blu-ray anyway: {}", why.join("; ")));
            }
        } else if !t.transcode.truthy() {
            let t = p.titles[ti].clone();
            let abps = self.dvd_audio_bps(&t)?;
            let gop = self.call("encode.longest_gop", vec![("path", os_(&t.source))])?;
            set(info, "gop", gop);
            let ed = edisc(&disc_for(p, &t));
            let mut reasons = encode::dvd_compliance(info, &ed, abps)?;
            let also = auto::also(&t);
            if !reasons.is_empty()
                && t.audio_codec == s("lpcm")
                && t.lpcm_depth == 24
                && t.lpcm_bits == s("auto")
                && encode::dvd_compliance(info, &ed, abps.div_euclid(24) * 16)?.is_empty()
            {
                reasons = vec![];
                let w = self.lpcm_to_16(p, ti, &where_, codes, "lpcm_rate_16")?;
                warnings.push(w);
            }
            for why in reasons {
                issues.push(plain_issue(format!("{where_}.transcode"), format!("cannot use the picture as it is: {why}")));
            }
            for (code, why) in also {
                // (a fade can be the sound's alone: the page says so at the fade)
                let (at, code) = if code == "fades" { ("fade", "fade_copied") } else { ("transcode", "copy_changed") };
                issues.push(coded(format!("{where_}.{at}"), format!("cannot use the picture as it is: {why}"), code, vec![]));
            }
        }
        Ok(())
    }

    fn menu_seconds(&mut self, m: &Menu, longest: Option<f64>) -> Result<f64> {
        crate::videots::menu_seconds(m, &mut |path: &Json| self.probe_j(path), longest)
    }

    /// _lpcm_fit for a DVD's encode.plan_bitrate
    #[allow(clippy::too_many_arguments)]
    fn lpcm_fit_dvd(
        &mut self,
        p: &mut Project,
        infos: &[(String, Json)],
        capacity: Option<f64>,
        menu_total: f64,
        motion_total: f64,
        rom: i64,
        warnings: &mut Vec<String>,
    ) -> Result<Json> {
        let compensated = !self.env.py311();
        let plan_once = |p: &Project| -> Result<Json> {
            let mut items = vec![];
            for t in &p.titles {
                let info = pair(infos, &t.id).cloned().unwrap_or(Json::Null);
                let d = get(&info, "duration");
                let own = if t.transcode.truthy() {
                    t.video_bitrate.clone()
                } else {
                    encode::source_video_bps(&info, false)?
                };
                items.push(PlanItem {
                    duration: d.f(),
                    whole: matches!(d, Json::Int(_) | Json::Bool(_)),
                    audio: audio_bps(t).f() as i64,
                    own: if matches!(own, Json::Null) { None } else { Some(own.f()) },
                    copied: !t.transcode.truthy(),
                });
            }
            let cap = match capacity {
                Some(c) if c != 0.0 => c,
                _ => disc_capacity(&p.disc)? as f64,
            };
            let vb = &p.disc.video_bitrate;
            encode::plan_bitrate(
                &items,
                cap,
                menu_total,
                if matches!(vb, Json::Null) { None } else { Some(vb.f()) },
                motion_total,
                rom as f64,
                if p.disc.target == s("DVD9") { None } else { Some("DVD9") },
                compensated,
            )
        };
        match plan_once(p) {
            Ok(v) => Ok(v),
            Err(e) => {
                let auto: Vec<usize> = (0..p.titles.len())
                    .filter(|&i| {
                        let t = &p.titles[i];
                        t.audio_codec == s("lpcm") && t.lpcm_bits == s("auto") && t.lpcm_depth == 24
                    })
                    .collect();
                let code = get(&parts(&e).1, "code").clone();
                if ![s("not_fit"), s("not_fit_full"), s("not_fit_copy")].contains(&code) || auto.is_empty() {
                    return Err(e);
                }
                let mut codes = vec![];
                for i in auto {
                    let w = self.lpcm_to_16(p, i, &format!("titles[{i}]"), &mut codes, "lpcm_fit_16")?;
                    warnings.push(w);
                }
                let mut out = plan_once(p)?;
                let mut wc: Vec<(String, Json)> = vec![];
                for (k, v) in codes {
                    json::set(&mut wc, &k, v);
                }
                if let Json::Obj(extra) = get(&out, "warning_codes").clone() {
                    for (k, v) in extra {
                        json::set(&mut wc, &k, v);
                    }
                }
                set(&mut out, "warning_codes", Json::Obj(wc));
                Ok(out)
            }
        }
    }

    /// _bd_plan: bluray.plan (asked), 24-bit LPCM going to 16 bits
    #[allow(clippy::too_many_arguments)]
    fn lpcm_fit_bd(
        &mut self,
        p: &mut Project,
        items: &[Json],
        folder: bool,
        bd_menus: Json,
        rom: i64,
        target: &Json,
        max_bps: &Json,
        warnings: &mut Vec<String>,
        codes: &mut Vec<(String, Json)>,
        infos: &[(String, Json)],
        copied: &[(String, Json)],
    ) -> Result<Json> {
        let black = if folder { 0 } else { crate::bluray::black_bytes(p, &bd::bd_titles(p), None)? };
        let big = bd_bigger(target, p.disc.uhd.is_some());
        let uhd = p.disc.uhd.is_some();
        let ask = |b: &mut Build, items: Vec<Json>| {
            let mut args = vec![
                ("items", Json::Arr(items)),
                ("capacity", if folder { s("inf") } else { int(bd_capacity(target)?) }),
                ("menu_seconds", if folder { int(0) } else { bd_menus.clone() }),
                ("other_bytes", int(if folder { 0 } else { rom + black })),
                ("bigger", big.clone()),
                ("max_bps", max_bps.clone()),
            ];
            if uhd {
                args.push(("uhd", Json::Bool(true)));
            }
            b.call("bluray.plan", args)
        };
        let mut out = match ask(self, items.to_vec()) {
            Ok(v) => v,
            Err(e) => {
                let auto: Vec<usize> = (0..p.titles.len())
                    .filter(|&i| {
                        let t = &p.titles[i];
                        t.audio_codec == s("lpcm") && t.lpcm_bits == s("auto") && t.lpcm_depth == 24
                    })
                    .collect();
                let code = get(&parts(&e).1, "code").clone();
                if ![s("not_fit"), s("not_fit_full"), s("not_fit_copy")].contains(&code) || auto.is_empty() {
                    return Err(e);
                }
                let mut c2 = vec![];
                for i in auto {
                    let w = self.lpcm_to_16(p, i, &format!("titles[{i}]"), &mut c2, "lpcm_fit_16")?;
                    warnings.push(w);
                }
                let items: Vec<Json> = p
                    .titles
                    .iter()
                    .map(|t| {
                        let mut it = vec![get(pair(infos, &t.id).unwrap_or(&Json::Null), "duration").clone(), audio_bps(t)];
                        if let Some((_, c)) = copied.iter().find(|(k, _)| k == &t.id) {
                            it.push(c.clone());
                        }
                        Json::Arr(it)
                    })
                    .collect();
                let mut o = ask(self, items)?;
                let mut wc: Vec<(String, Json)> = vec![];
                for (k, v) in c2 {
                    json::set(&mut wc, &k, v);
                }
                if let Json::Obj(extra) = get(&o, "warning_codes").clone() {
                    for (k, v) in extra {
                        json::set(&mut wc, &k, v);
                    }
                }
                set(&mut o, "warning_codes", Json::Obj(wc));
                o
            }
        };
        if let Json::Obj(items) = &mut out {
            if let Some(k) = items.iter().position(|(k, _)| k == "warning_codes") {
                let (_, v) = items.remove(k);
                if let Json::Obj(extra) = v {
                    for (k, v) in extra {
                        if let Some(e) = codes.iter_mut().find(|(x, _)| *x == k) {
                            e.1 = v;
                        } else {
                            codes.push((k, v));
                        }
                    }
                }
            }
        }
        Ok(out)
    }

    /// _hardware_notes(project, codes)
    fn hardware_notes(&mut self, p: &Project, codes: &mut Vec<(String, Json)>) -> Result<Vec<String>> {
        if p.disc.uhd.is_some() {
            return self.uhd_hardware_notes(p, codes);
        }
        if !self.call("tools.has_encoder", vec![("name", s(HW_ENCODER))])?.truthy() {
            let w = format!(
                "disc.bluray.hardware_encoder: this ffmpeg has no hardware H.264 encoder ({HW_ENCODER}, a Mac's ffmpeg), so the titles are encoded with x264"
            );
            codes.push((w.clone(), obj(vec![("code", s("bd_hw_missing")), ("params", Json::Obj(vec![]))])));
            return Ok(vec![w]);
        }
        let mut out = vec![];
        for (i, t) in p.titles.iter().enumerate() {
            if !t.bd_copy && t.ready.is_empty() && self.call("bluray.hardware_blocked", vec![("title", title_state(t))])? == s("interlaced") {
                let w = format!(
                    "titles[{i}]: goes on the disc as 1080i, which the hardware encoder cannot make, so it is encoded with x264"
                );
                let name = if t.name.truthy() { t.name.clone() } else { s(&t.id) };
                codes.push((w.clone(), obj(vec![("code", s("bd_hw_interlaced")), ("params", obj(vec![("title", name)]))])));
                out.push(w);
            }
        }
        Ok(out)
    }

    /// _make_link_effects(project, font, bd, probe, reporter)
    fn make_link_effects(&mut self, p: &mut Project, font: &Json, bd: bool) -> Result<()> {
        // (bd: drawn on the HD frame, bdmenu.hd_project with inspect's probe)
        // (on a DVD the project itself, whose buttons take their transition
        // as the loop goes: a later button's key sees an earlier one's)
        let hd = if bd {
            let me = std::cell::RefCell::new(&mut *self);
            Some(crate::bdmenu::hd_project(p, &mut |path: &str| me.borrow_mut().probe(path))?)
        } else {
            None
        };
        let base = p.base_dir.clone();
        let store = join(&self.env.cache_dir(&base), "linkfx");
        for mi in 0..p.menus.len() {
            for bi in 0..p.menus[mi].buttons.len() {
                let b = p.menus[mi].buttons[bi].clone();
                if !b.transition_effect.truthy() {
                    continue;
                }
                let m = p.menus[mi].clone();
                let drawn = hd.clone().unwrap_or_else(|| p.clone());
                let Some(hm) = drawn.menu(&m.id).cloned() else { return raise("KeyError", py::repr_str(&m.id)) };
                let Some(hb) = hm.buttons.iter().find(|x| x.id == b.id).cloned() else {
                    return raise("StopIteration", "");
                };
                let to = crate::linkfx::target_menu(&drawn, &hb)?.cloned();
                let from = self.menu_cache_key(&drawn, &hm, font)?;
                let to_key = match &to {
                    Some(t) => Json::Str(self.menu_cache_key(&drawn, t, font)?),
                    None => Json::Null,
                };
                let key = self.cache_key(
                    "linkfx",
                    vec![
                        ("effect", b.transition_effect.clone()),
                        ("duration", Json::Float(b.transition_duration)),
                        ("hd", Json::Bool(bd)),
                        ("frame", if bd { p.disc.bluray_video.clone() } else { Json::Null }),
                        ("from", Json::Str(from)),
                        ("to", to_key),
                    ],
                )?;
                let out = join(&store, &format!("{key}.mkv"));
                if !pyos::isfile(&out) {
                    self.step(
                        "menu",
                        format!("Making transition {} of menu '{}' button '{}'", b.transition_effect.to_str(), m.id, b.id),
                        Some(&m.id.clone()),
                    )?;
                    self.env.link_effects(&drawn);
                    self.call("linkfx.render", vec![("menu", s(&m.id)), ("button", s(&b.id)), ("out", s(&out)), ("font", font.clone())])?;
                }
                p.menus[mi].buttons[bi].transition = Some(out);
            }
        }
        Ok(())
    }

    /// subtitle_fit(project, cues, font, bd)
    fn subtitle_fit(&mut self, p: &Project, cues: &[((String, usize), Vec<Json>)], font: &Json, bd: bool) -> Result<Vec<String>> {
        self.env.subtitle_font(font);
        let (mut height, mut dw, mut k) = (p.disc.height(), crate::linkfx::display_width(&p.disc), 1.0);
        if bd {
            // (bluray.hd_frame: the disc on the Blu-ray's frame; asked)
            let hd = self.call("bluray.hd_frame", vec![])?;
            let h = get(&hd, "height").f() as i64;
            height = h;
            dw = py::round_i(h as f64 * get(&hd, "dar").f() / 2.0) * 2;
            k = h as f64 / p.disc.height() as f64;
        }
        let mut out = vec![];
        for (i, t) in p.titles.iter().enumerate() {
            for (j, sub) in t.subtitles.iter().enumerate() {
                let style = track_style(p, &sub.style, k)?;
                let list = cues.iter().rev().find(|(x, _)| x.0 == t.id && x.1 == j).map(|(_, v)| v.clone()).unwrap_or_default();
                let small = self.call(
                    "subtitles.unfit",
                    vec![
                        ("cues", Json::Arr(list.clone())),
                        ("style", style),
                        ("height", int(height)),
                        ("width", int(dw)),
                        ("position", sub.position.clone()),
                    ],
                )?;
                let small: Vec<usize> = small.as_arr().cloned().unwrap_or_default().iter().map(|x| x.f() as usize).collect();
                if !small.is_empty() {
                    let size = get(&track_style(p, &sub.style, 1.0)?, "size").to_str();
                    out.push(format!(
                        "titles[{i}].subtitles[{j}]: {} cue(s) do not fit on the picture at size {size} (the first at {}); they are drawn smaller",
                        small.len(),
                        ts(get(&list[small[0]], "start").f())
                    ));
                }
            }
        }
        Ok(out)
    }

    /// menus_estimate(project, probe)
    fn menus_estimate(&mut self, p: &Project) -> Result<Option<Json>> {
        let rate = (1.0 + encode::MUX_OVERHEAD) / 8.0;
        let mut d = vec![];
        for k in p.link_transitions() {
            let info = self.probe(&k.as_arr().unwrap()[0].to_str())?;
            d.push(get(&info, "duration").f());
        }
        let mut total = crate::labels::py_sum(d.into_iter(), self.compensated())
            * (encode::MOTION_MENU_VIDEO_BPS + encode::MENU_AUDIO_BPS) as f64
            * rate;
        for m in &p.menus.clone() {
            let motion = nonempty(&m.background_video).is_some() || animated(m);
            let bps = encode::MENU_AUDIO_BPS + if motion { encode::MOTION_MENU_VIDEO_BPS } else { 0 };
            let secs = if held_picture(m) { STILL_SECONDS } else { self.menu_seconds(m, Some(MAX_MENU_SECONDS))? };
            total += secs * bps as f64 * rate;
        }
        let limit = (VOB_FILE_SECTORS * 2048) as f64;
        if total <= limit {
            return Ok(None);
        }
        let mib = |x: f64| fixed(x / 1048576.0, 0);
        Ok(Some(coded(
            "menus".into(),
            format!(
                "the menus and link transitions would be about {} MiB; a DVD keeps them in one file of at most {} MiB (make the motion menus shorter, or give a long piece of music to a still menu)",
                mib(total),
                mib(limit)
            ),
            "menus_too_big",
            vec![("mib", round_i(total / 1048576.0)), ("max", round_i(limit / 1048576.0))],
        )))
    }

    /// still_holds(project, probe)
    fn still_holds(&mut self, p: &Project) -> Result<Vec<Json>> {
        let mut out = vec![];
        for m in &p.menus.clone() {
            if m.still
                && !matches!(m.loop_, Json::Null)
                && m.duration.filter(|d| *d != 0.0).is_none()
                && m.page_of.as_deref().filter(|x| !x.is_empty()).is_none()
                && (nonempty(&m.background_video).is_some() || nonempty(&m.audio).is_some())
            {
                let seconds = self.menu_seconds(m, Some(MAX_MENU_SECONDS))?;
                if py::round_i(seconds) > 254 {
                    out.push(coded(
                        "menus".into(),
                        format!(
                            "menu {}: a still menu that times out holds at most 254 s at a time ({} s); give it more plays (loop), or a shorter duration, instead",
                            py::repr_str(&m.id),
                            g(seconds)
                        ),
                        "still_too_long",
                        vec![("seconds", r3(seconds))],
                    ));
                }
            }
        }
        Ok(out)
    }

    // -- the cache ---------------------------------------------------------------------------

    fn tool_version(&mut self, name: &str) -> Result<Json> {
        if let Some((_, v)) = self.versions.iter().find(|(k, _)| k == name) {
            return Ok(v.clone());
        }
        let v = self.call("tools.version", vec![("name", s(name))])?;
        self.versions.push((name.to_string(), v.clone()));
        Ok(v)
    }

    /// _cache_key(kind, payload)
    pub fn cache_key(&mut self, kind: &str, payload: Vec<(&str, Json)>) -> Result<String> {
        let code = match self.as_if {
            Some(older) => older.to_string(),
            None => self.env.code_signature(),
        };
        let ffmpeg = self.tool_version("ffmpeg")?;
        let mut items = vec![
            ("v".to_string(), int(CACHE_VERSION)),
            ("code".to_string(), Json::Str(code)),
            ("kind".to_string(), s(kind)),
            ("ffmpeg".to_string(), ffmpeg),
            ("vtskit".to_string(), s(CACHE_VTSKIT)),
        ];
        for (k, v) in payload {
            json::set(&mut items, k, v);
        }
        let blob = json::dumps_with(&default_str(&Json::Obj(items)), true, true);
        let mut h = Sha256::new();
        h.update(blob.as_bytes());
        Ok(h.hex()[..32].to_string())
    }

    /// title_cache_key(project, title, info, vbps, fast)
    pub fn title_cache_key(&mut self, p: &Project, t: &Title, info: &Json, vbps: &Json, fast: bool) -> Result<String> {
        self.kept_as(p, |b| b.title_key_of(p, t, info, vbps, fast, false))
    }

    /// The name `name` gives an entry of the cache, or the one that an older oncemore which encoded the same gave
    /// it, when only that is there: an update throws no encoded video away (§531)
    pub(crate) fn kept_as(&mut self, p: &Project, name: impl Fn(&mut Self) -> Result<String>) -> Result<String> {
        let key = name(self)?;
        if crate::contract::as_1_6() {
            return Ok(key);
        }
        let cache = self.encode_cache_dir(p);
        let there = |k: &str| pyos::isfile(&join(&cache, &format!("{k}.mpg")));
        if there(&key) {
            return Ok(key);
        }
        for older in crate::prodenv::SAME_ENCODES {
            self.as_if = Some(older);
            let named = name(self);
            self.as_if = None;
            let named = named?;
            if there(&named) {
                return Ok(named);
            }
        }
        Ok(key)
    }

    /// The same, or (`picture`) of its picture alone: without what changes nothing but its sound (§493)
    pub(crate) fn title_key_of(&mut self, p: &Project, t: &Title, info: &Json, vbps: &Json, fast: bool, picture: bool) -> Result<String> {
        let d = disc_for(p, t);
        let mut payload: Vec<(&str, Json)> = vec![
            ("source", file_sig(t.source.as_deref())),
            ("clips", Json::Arr(t.clips.iter().map(|c| crate::look::clip_key(c, file_sig(c.source.as_deref()))).collect())),
        ];
        let pk = crate::clips::picture_key(t);
        let pk: Vec<(String, Json)> = pk;
        let keys = ["width", "height", "sar", "fps", "duration", "interlaced", "field_order", "frames"];
        let mut payload2: Vec<(String, Json)> = pk;
        payload2.push((
            "info".into(),
            Json::Obj(keys.iter().map(|k| (k.to_string(), get(info, k).clone())).collect()),
        ));
        payload2.push((
            "tracks".into(),
            Json::Arr(
                t.audio_tracks
                    .iter()
                    .map(|tr| Json::Arr(vec![file_sig(tr.source.as_deref()), tr.stream.clone()]))
                    .collect(),
            ),
        ));
        payload2.push(("disc".into(), Json::Arr(vec![s(&d.standard), s(&d.aspect), int(d.width()), int(d.height())])));
        payload2.push(("chapters".into(), Json::Arr(t.chapters.iter().map(|c| Json::Float(*c)).collect())));
        payload2.push(("vbps".into(), vbps.clone()));
        payload2.push(("fast".into(), Json::Bool(fast)));
        payload2.push(("scan".into(), os_(&t.video_mode)));
        if !t.buttons.is_empty() {
            let shown: Vec<crate::project::Shown> =
                t.buttons.iter().map(|b| crate::project::Shown { start: b.start, end: b.end }).collect();
            payload2.push((
                "button_times".into(),
                Json::Arr(crate::project::button_times(&shown).into_iter().map(Json::Float).collect()),
            ));
        }
        payload2.push(("ivtc".into(), Json::Bool(encode::is_ivtc(&etitle(t)))));
        payload2.push((
            "audio".into(),
            Json::Arr(vec![t.audio_codec.clone(), t.audio_bitrate.clone(), t.audio_channels.clone(), Json::Bool(t.audio_passthrough)]),
        ));
        if t.dts_hd.iter().any(Json::truthy) {
            payload2.push(("dts_hd".into(), Json::Arr(t.dts_hd.clone())));
        }
        if t.audio_codec == s("lpcm") && (t.lpcm_depth != 16 || t.lpcm_dither.as_deref().is_some_and(|x| !x.is_empty())) {
            payload2.push(("lpcm".into(), Json::Arr(vec![int(t.lpcm_depth), os_(&t.lpcm_dither)])));
        }
        if !picture && (t.audio_delay.truthy() || t.audio_gain != 0.0 || t.loudness.is_some()) {
            payload2.push((
                "sound".into(),
                Json::Arr(vec![t.audio_delay.clone(), Json::Float(t.audio_gain), t.loudness.map_or(Json::Null, Json::Float)]),
            ));
        }
        // (each clip's own sound where its picture is, §558, §559: what was kept before is made again)
        let moved = |c: &Clip, me: &mut Self| -> Result<bool> {
            let info = me.probe(c.source.as_deref().unwrap_or(""))?;
            Ok(c.hold.is_none() && (t.audio_delay.truthy() || encode::clip_reads(&info, c.start, 0.0) != (c.start, 0.0)))
        };
        if !picture && !crate::contract::as_1_6() {
            for c in &t.clips {
                if moved(c, self)? {
                    payload2.push(("clip_sound".into(), int(2)));
                    break;
                }
            }
        }
        payload2.extend(crate::soundmix::cache_part(&t.mix, &t.fade, picture).into_iter().map(|(k, v)| (k.to_string(), v)));
        if truthy(info, "hdr") {
            let z = self.has_filter("zscale")?;
            payload2.push(("hdr".into(), Json::Arr(vec![get(info, "hdr").clone(), t.tone_map.clone(), Json::Bool(z)])));
        }
        if nonempty(&t.captions).is_some() {
            payload2.push(("captions".into(), Json::Arr(vec![file_sig(t.captions.as_deref()), Json::Float(t.captions_offset)])));
        }
        if !t.transcode.truthy() {
            // (2: a DVD's copied picture has a time for every picture, §541)
            payload2.push(("copy".into(), if p.disc.format == s("bluray") { Json::Bool(true) } else { int(2) }));
        }
        if t.bd_headers {
            payload2.push(("headers".into(), int(1)));
        }
        // (a title used as it is keeps the source's numbers, so it stays as it was)
        let copied = !t.transcode.truthy() && (t.bd_copy || p.disc.format != s("bluray"));
        if !copied && self.names_no_colours(info, t.clips.iter().map(|c| os_(&c.source))) {
            payload2.push(("colours".into(), s("709")));
        }
        if let Some(still) = info.get("still") {
            payload2.push(("still".into(), if still.truthy() { file_sig(still.as_str()) } else { s("black") }));
        }
        if let Some(look) = crate::look::title_key(t) {
            payload2.push(("look".into(), look));
        }
        if let Some(over) = crate::titleoverlay::title_key(t) {
            payload2.push(("overlays".into(), over));
        }
        // (4K: one recording in HDR10 and in ordinary colours is two)
        if let Some(made) = &t.uhd {
            payload2.push(("uhd".into(), made.json()));
        }
        let mut all: Vec<(&str, Json)> = payload.drain(..).collect();
        for (k, v) in &payload2 {
            all.push((k.as_str(), v.clone()));
        }
        self.cache_key(if picture { "title-picture" } else { "title" }, all)
    }

    /// Whether an HD video among these does not say its colours: what was made of it before §500 is not used again
    fn names_no_colours(&mut self, info: &Json, more: impl Iterator<Item = Json>) -> bool {
        if crate::contract::as_1_6() {
            return false;
        }
        let videos: Vec<Json> = more.filter(|x| x.truthy() && !x.as_str().is_some_and(crate::build::is_image)).collect();
        truthy(info, "untagged_hd") || videos.iter().any(|x| self.probe_j(x).is_ok_and(|i| truthy(&i, "untagged_hd")))
    }

    /// menu_cache_key(project, menu, font)
    pub fn menu_cache_key(&mut self, p: &Project, m: &Menu, font: &Json) -> Result<String> {
        let mut files: Vec<Json> = vec![os_(&m.background), os_(&m.background_video), os_(&m.audio), font.clone()];
        files.extend(m.buttons.iter().map(|b| os_(&b.image)));
        files.extend(m.buttons.iter().map(|b| os_(&b.highlight_image)));
        files.extend(m.images.iter().map(|x| os_(&x.file)));
        files.extend(m.texts.iter().map(|x| os_(&x.style.font)));
        files.extend(m.buttons.iter().map(|b| os_(&b.style.font)));
        let mut thumbs = vec![];
        for b in &m.buttons {
            if let Some(th) = &b.thumb {
                let Some(t) = p.title(&th.title_id) else {
                    return raise("AttributeError", "'NoneType' object has no attribute 'source'");
                };
                files.push(os_(&t.source));
            }
        }
        for b in &m.buttons {
            if let Some(th) = &b.thumb {
                if let Some(mi) = th.mask_image.as_deref().filter(|x| !x.is_empty()) {
                    files.push(s(mi));
                }
            }
        }
        for b in &m.buttons {
            if let Some(th) = &b.thumb {
                let t = p.title(&th.title_id).unwrap();
                let mut x = vec![
                    Json::Arr(t.clips.iter().map(|c| crate::look::clip_key(c, file_sig(c.source.as_deref()))).collect()),
                    match nonempty(&t.picture) {
                        Some(pic) => file_sig(Some(pic)),
                        None => Json::Null,
                    },
                ];
                let pk = crate::clips::picture_key(t);
                if !pk.is_empty() {
                    x.push(Json::Obj(pk));
                }
                if let Some(look) = crate::look::title_key(t) {
                    x.push(Json::Arr(vec![s("look"), look]));
                }
                thumbs.push(Json::Arr(x));
            }
        }
        let mut shown = m.to_json();
        if let Json::Obj(items) = &mut shown {
            if let Some((_, Json::Arr(bs))) = items.iter_mut().find(|(k, _)| k == "buttons") {
                for b in bs.iter_mut() {
                    if let Json::Obj(bi) = b {
                        if bi.iter().any(|(k, v)| k == "transition_effect" && v.truthy()) {
                            bi.retain(|(k, _)| k != "transition");
                        }
                    }
                }
            }
            items.retain(|(k, _)| k != "return_to");
            if !m.still {
                items.retain(|(k, _)| k != "still");
            }
            if !m.even_frames {
                items.retain(|(k, _)| k != "even_frames");
            }
        }
        let sigs: Vec<Json> = files.iter().filter(|f| f.truthy()).map(|f| file_sig(f.as_str())).collect();
        let titles = Json::Obj(
            p.titles.iter().map(|t| (t.id.clone(), Json::Arr(vec![os_(&t.aspect), int(t.titleset)]))).collect(),
        );
        let mut kv = vec![
            ("thumbs", Json::Arr(thumbs)),
            ("menu", shown),
            ("files", Json::Arr(sigs)),
            ("disc", Json::Arr(vec![s(&p.disc.standard), s(&p.disc.aspect)])),
            ("titles", titles),
        ];
        if p.disc.uhd.is_some() {
            kv.push(("uhd", s(crate::uhd::menu_range(&p.disc, m).name())));
        }
        let mut videos = vec![os_(&m.background), os_(&m.background_video)];
        videos.extend(m.images.iter().map(|x| os_(&x.file)));
        for t in m.buttons.iter().filter_map(|b| b.thumb.as_ref()).filter_map(|th| p.title(&th.title_id)) {
            videos.push(os_(&t.source));
            videos.extend(t.clips.iter().map(|c| os_(&c.source)));
        }
        if self.names_no_colours(&Json::Null, videos.into_iter()) {
            kv.push(("colours", s("709")));
        }
        // (one of before 2.5 had what is at an odd place a pixel away; §579)
        if crate::menu::odd_places(&p.disc, m) && !crate::contract::as_1_6() {
            kv.push(("placed", s("odd")));
        }
        self.cache_key("menu", kv)
    }

    fn job_use(&mut self, path: &str) {
        if let Some(u) = self.used.as_mut() {
            let b = basename(path);
            if !u.contains(&b) {
                u.push(b);
            }
        }
        // (last used: os.utime(path))
        if let Ok(f) = std::fs::File::options().write(true).open(path) {
            let _ = f.set_modified(std::time::SystemTime::now());
        }
    }

    fn cache_get(&mut self, cache: Option<&str>, key: &str, dest: &str) -> Result<bool> {
        let Some(cache) = cache else { return Ok(false) };
        let src = join(cache, &format!("{key}.mpg"));
        if !pyos::isfile(&src) {
            return Ok(false);
        }
        link_or_copy(&src, dest)?;
        self.job_use(&src);
        Ok(true)
    }

    /// encode.check_end(t, info, out): stop when what was encoded ends before
    /// the title does (§489)
    fn check_end(&mut self, t: &Title, info: &Json, out: &str) -> Result<()> {
        let args = vec![("title", s(&t.id)), ("source", os_(&t.source)), ("info", info.clone()), ("out", s(out))];
        self.call("encode.check_end", args).map(|_| ())
    }

    fn cache_put(&mut self, cache: Option<&str>, key: &str, path: &str) -> Result<()> {
        let Some(cache) = cache else { return Ok(()) };
        pyos::makedirs(cache, true)?;
        let (pid, tid) = self.env.ids();
        let tmp = join(cache, &format!("{key}.{pid}-{tid}.part"));
        let r = (|| -> Result<()> {
            link_or_copy(path, &tmp)?;
            pyos::replace(&tmp, &join(cache, &format!("{key}.mpg")))?;
            self.job_use(&join(cache, &format!("{key}.mpg")));
            Ok(())
        })();
        if std::fs::symlink_metadata(&tmp).is_ok() {
            pyos::remove(&tmp)?;
        }
        r
    }

    // -- a title whose sound alone changed (§493): the picture of the one encoded before is used again

    /// What names the picture of a title on a DVD; None for one whose picture is not taken out of a finished file:
    /// one used as it is, a film whose pictures are repeated by the player, closed captions written into the picture
    fn picture_key(&mut self, p: &Project, t: &Title, info: &Json, vbps: &Json, fast: bool) -> Result<Option<String>> {
        if t.video_mode.as_deref() == Some("pulldown") || !Self::picture_again(t) {
            return Ok(None);
        }
        self.title_key_of(p, t, info, vbps, fast, true).map(Some)
    }

    fn picture_again(t: &Title) -> bool {
        !crate::contract::as_1_6() && t.transcode.truthy() && !t.bd_copy && nonempty(&t.captions).is_none()
    }

    /// The title is encoded, or its new sound put beside the picture made before. What comes of that is looked at:
    /// as long as before and as far from its sound; else, and when it fails, the title is encoded.
    fn encode_or_mux(&mut self, how: &str, args: Vec<(&str, Json)>, cache: Option<&str>, picture: Option<&str>) -> Result<Json> {
        self.muxed = false;
        let made = cache.zip(picture).and_then(|(c, k)| {
            let name = std::fs::read_to_string(picture_note(c, k)).ok()?;
            // (the size it had: a file that was cut short since is not the title. A Blu-ray's is the disc's own file too,
            // and was filled up to a whole number of its 6144 bytes there)
            let (name, size) = name.trim().split_once(' ')?;
            Some(join(c, &format!("{}.mpg", basename(name)))).filter(|f| pyos::getsize(f).is_ok_and(|n| size.parse().is_ok_and(|was: i64| (was..was + 6144).contains(&n))))
        });
        if let Some(made) = made {
            let mut again = args.clone();
            again.push(("picture", s(&made)));
            match self.call(how, again) {
                Ok(r) => {
                    let out = args.iter().find(|(k, _)| *k == "out").map_or(Json::Null, |(_, v)| v.clone());
                    if self.call("encode.same_picture", vec![("made", s(&made)), ("out", out)])?.truthy() {
                        self.job_use(&made);
                        self.env.report("debug", vec![s("only the sound changed: the picture made before is used again")]);
                        self.muxed = true;
                        return Ok(r);
                    }
                }
                Err(e) if e.kind == "ToolFailedError" => {}
                Err(e) => return Err(e),
            }
        }
        self.call(how, args)
    }

    fn note_picture(&self, store: &str, picture: Option<&str>, key: &str) {
        if let Some(k) = picture {
            // (what is only a hint: without it the title is encoded)
            let Ok(size) = pyos::getsize(&join(store, &format!("{key}.mpg"))) else { return };
            let _ = crate::soundmix::keep(&picture_note(store, k), format!("{key} {size}").as_bytes());
        }
    }

    /// `with cache_job(store, reporter):` around `f`
    pub fn cache_job<T>(&mut self, store: &str, f: impl FnOnce(&mut Self) -> Result<T>) -> Result<T> {
        let outer = self.used.is_some();
        if outer {
            return f(self);
        }
        self.used = Some(vec![]);
        let d = join(store, RUNNING_DIR);
        let mut mark: Option<String> = None;
        if pyos::makedirs(&d, true).is_ok() {
            self.serial += 1;
            let (pid, tid) = self.env.ids();
            let m = format!("{pid}-{tid}-{}", self.serial);
            if std::fs::write(join(&d, &m), b"").is_ok() {
                mark = Some(m);
            }
        }
        let r = f(self);
        let used = self.used.take().unwrap_or_default();
        if let Some(m) = &mark {
            let _ = std::fs::remove_file(join(&d, m));
        }
        if !others_running(store, mark.as_deref(), self.env.ids().0) {
            let (limit, gb) = self.env.cache_limit();
            let (n, size) = prune_cache(store, &limit, &used);
            prune_refs(store);
            if n > 0 {
                self.info(format!(
                    "Encode cache: removed {n} entr{} used longest ago ({} GB) to keep it under {} GB",
                    if n == 1 { "y" } else { "ies" },
                    fixed(size as f64 / 1e9, 1),
                    g(gb.f())
                ));
            }
        }
        r
    }
}

// -- what needs no Build --------------------------------------------------------------------

/// What the cache's names say of vtskit: the version it had when RECIPE began, whatever library is here. An update of
/// the library throws no encoded video away either (§531, §567).
pub const CACHE_VTSKIT: &str = "0.7.3";

fn pair<'a>(v: &'a [(String, Json)], k: &str) -> Option<&'a Json> {
    v.iter().find(|(x, _)| x == k).map(|(_, v)| v)
}

fn json_set_pair(v: &mut Vec<(String, Json)>, k: &str, x: Json) {
    match v.iter_mut().find(|(y, _)| y == k) {
        Some(e) => e.1 = x,
        None => v.push((k.to_string(), x)),
    }
}

/// json.dumps(default=str): a Fraction ({"$frac": [n, d]}) as its text
pub fn default_str(v: &Json) -> Json {
    match v {
        Json::Obj(items) => {
            if items.len() == 1 && items[0].0 == "$frac" {
                if let Some([n, d]) = items[0].1.as_arr().map(|a| a.as_slice()) {
                    return Json::Str(if d.f() == 1.0 { n.to_str() } else { format!("{}/{}", n.to_str(), d.to_str()) });
                }
            }
            Json::Obj(items.iter().map(|(k, x)| (k.clone(), default_str(x))).collect())
        }
        Json::Arr(a) => Json::Arr(a.iter().map(default_str).collect()),
        other => other.clone(),
    }
}

/// bluray.CAPACITY[target]
pub fn bd_capacity(target: &Json) -> Result<i64> {
    // (a small disc for the tests of one that is too full: §501)
    if let Some(n) = std::env::var("ONCEMORE_TEST_BD_CAPACITY").ok().and_then(|v| v.trim().parse().ok()) {
        return Ok(n);
    }
    match target.as_str() {
        Some("BD25") => Ok(25_025_314_816),
        Some("BD50") => Ok(50_050_629_632),
        Some("BD100") => Ok(crate::uhd::BD100),
        _ => raise("KeyError", target.repr()),
    }
}

/// The next bigger blank than `target`, None when there is none
pub fn bd_bigger(target: &Json, uhd: bool) -> Json {
    match (target.as_str(), uhd) {
        (Some("BD50"), false) | (Some("BD100"), _) => Json::Null,
        (Some("BD50"), true) => s("BD100"),
        _ => s("BD50"),
    }
}

/// CAPACITY[disc.target]
pub fn disc_capacity(d: &Disc) -> Result<i64> {
    match d.target.as_str() {
        Some("DVD5") => Ok(2_295_104 * 2048),
        Some("DVD9") => Ok(4_171_712 * 2048),
        _ => raise("KeyError", d.target.repr()),
    }
}

/// _file_sig(path): [realpath, size, int(mtime)], or [path, None, None]
pub fn file_sig(path: Option<&str>) -> Json {
    let Some(p) = path else {
        return Json::Arr(vec![Json::Null, Json::Null, Json::Null]);
    };
    match std::fs::metadata(p) {
        Ok(m) => {
            use std::os::unix::fs::MetadataExt;
            Json::Arr(vec![Json::Str(std::fs::canonicalize(p).map_or_else(|_| abspath(p), |x| x.to_string_lossy().into_owned())), int(m.len() as i64), int(m.mtime())])
        }
        Err(_) => Json::Arr(vec![s(p), Json::Null, Json::Null]),
    }
}

/// track_style(project, sub, k)
pub fn track_style(p: &Project, own: &Json, k: f64) -> Result<Json> {
    let mut style = match &p.disc.subtitle_style {
        Json::Obj(o) => o.clone(),
        _ => vec![],
    };
    if let Json::Obj(o) = own {
        for (a, b) in o {
            json::set(&mut style, a, b.clone());
        }
    }
    if k != 1.0 {
        for key in ["size", "margin", "outline_width"] {
            let Some((_, v)) = style.iter().find(|(x, _)| x == key) else {
                return raise("KeyError", py::repr_str(key));
            };
            let v = round_i(v.f() * k);
            json::set(&mut style, key, v);
        }
    }
    Ok(Json::Obj(style))
}

fn link_or_copy(src: &str, dst: &str) -> Result<()> {
    if std::fs::symlink_metadata(dst).is_ok() {
        pyos::remove(dst)?;
    }
    if std::fs::hard_link(src, dst).is_err() {
        if let Err(e) = std::fs::copy(src, dst) {
            return crate::lpcmfix::os_error(e, src);
        }
    }
    Ok(())
}

/// rom_bytes(project)
pub fn rom_bytes(p: &Project) -> i64 {
    let mut total = 0i64;
    for src in &p.disc.rom_files {
        if pyos::isdir(src) {
            total += walk_size(src);
        } else if pyos::isfile(src) {
            total += std::fs::metadata(src).map_or(0, |m| m.len() as i64);
        }
    }
    total
}

fn walk_size(dir: &str) -> i64 {
    let mut t = 0;
    if let Ok(rd) = std::fs::read_dir(dir) {
        for e in rd.flatten() {
            let p = e.path();
            match std::fs::metadata(&p) {
                Ok(m) if m.is_dir() => t += walk_size(&p.to_string_lossy()),
                Ok(m) => t += m.len() as i64,
                Err(_) => {}
            }
        }
    }
    t
}

fn copy_tree(src: &str, dst: &str) -> Result<()> {
    pyos::makedirs(dst, false)?;
    let mut names: Vec<_> = std::fs::read_dir(src)
        .map_err(|e| crate::lpcmfix::os_error::<()>(e, src).unwrap_err())?
        .flatten()
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .collect();
    names.sort();
    for n in names {
        let (a, b) = (join(src, &n), join(dst, &n));
        if pyos::isdir(&a) {
            copy_tree(&a, &b)?;
        } else if let Err(e) = std::fs::copy(&a, &b) {
            return crate::lpcmfix::os_error(e, &a);
        }
    }
    Ok(())
}

/// copy_rom_files(project, out_dir)
pub fn copy_rom_files(p: &Project, out_dir: &str) -> Result<i64> {
    let mut total = 0;
    for src in &p.disc.rom_files {
        let dst = join(out_dir, &basename(src.trim_end_matches('/')));
        if pyos::isdir(&dst) {
            pyos::rmtree(&dst);
        } else if pyos::exists(&dst) {
            pyos::remove(&dst)?;
        }
        if pyos::isdir(src) {
            copy_tree(src, &dst)?;
            total += walk_size(&dst);
        } else {
            if let Err(e) = std::fs::copy(src, &dst) {
                return crate::lpcmfix::os_error(e, src);
            }
            total += std::fs::metadata(&dst).map_or(0, |m| m.len() as i64);
        }
    }
    Ok(total)
}

/// author.video_ts_size(dvd_dir)
pub fn video_ts_size(dvd_dir: &str) -> Result<i64> {
    let vts = join(dvd_dir, "VIDEO_TS");
    let rd = std::fs::read_dir(&vts).or_else(|e| crate::lpcmfix::os_error(e, &vts))?;
    let mut total = 0;
    for e in rd.flatten() {
        total += std::fs::metadata(e.path()).map_or(0, |m| m.len() as i64);
    }
    Ok(total)
}

fn listdir(d: &str) -> Option<Vec<String>> {
    let rd = std::fs::read_dir(d).ok()?;
    Some(rd.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect())
}

fn pid_alive(pid: i64, me: i64) -> bool {
    if pid == me {
        return true;
    }
    // os.kill(pid, 0): only "no such process" (ESRCH) means it is gone; a
    // process that is there, or one not ours (EPERM), holds it. /proc is not
    // on macOS, so ask the system as Python does (§425).
    extern "C" {
        fn kill(pid: i32, sig: i32) -> i32;
    }
    let Ok(pid) = i32::try_from(pid) else { return true };
    // SAFETY: signal 0 sends nothing; it only asks whether pid can be signalled.
    if unsafe { kill(pid, 0) } == 0 {
        return true;
    }
    std::io::Error::last_os_error().raw_os_error() != Some(3)
}

fn others_running(store: &str, mine: Option<&str>, me: i64) -> bool {
    let d = join(store, RUNNING_DIR);
    let Some(names) = listdir(&d) else { return false };
    let mut busy = false;
    for n in names {
        if Some(n.as_str()) == mine {
            continue;
        }
        let Ok(pid) = n.split('-').next().unwrap_or("").parse::<i64>() else { continue };
        // (a mark of this process that it does not hold now is stale)
        let held = if pid == me { false } else { pid_alive(pid, me) };
        if held {
            busy = true;
        } else {
            let _ = std::fs::remove_file(join(&d, &n));
        }
    }
    busy
}

/// Which finished title has the picture `key` (§493)
fn picture_note(store: &str, key: &str) -> String {
    join(&join(&dirname(store), "sound"), &format!("picture-{key}.txt"))
}

/// The folders beside the encoded titles that count to the cache too, and how many files each may hold at the most: under
/// one limit with the titles, what was used longest ago first (§501). A new one is one line here.
const CACHE_FOLDERS: [(&str, usize); 4] = [("sound", usize::MAX), ("stills", usize::MAX), ("tried", 20), ("overlays", usize::MAX)];
/// what was used so short ago (seconds) may be in use: a player, a build of another app
const JUST_USED: f64 = 600.0;

/// cache_entries(store): [(name, bytes, mtime)]: the encoded titles and menus, and of 2.0 what a title's first pass left
/// for a second one (as its ".fit"), and the files of CACHE_FOLDERS (as "../sound/...")
pub fn cache_entries(store: &str) -> Vec<(String, i64, f64)> {
    use std::os::unix::fs::MetadataExt;
    let mtime = |m: &std::fs::Metadata| m.mtime() as f64 + m.mtime_nsec() as f64 / 1e9;
    let mut out: Vec<(String, i64, f64)> = vec![];
    for n in listdir(store).unwrap_or_default() {
        let notes = crate::bdfit::entry_of(&n).filter(|_| !n.ends_with(".mpg")).map(|k| format!("{k}.fit"));
        if notes.is_none() && !n.ends_with(".mpg") {
            continue;
        }
        if let Ok(m) = std::fs::metadata(join(store, &n)) {
            let name = notes.unwrap_or(n);
            match out.iter_mut().find(|e| e.0 == name) {
                Some(e) => *e = (name, e.1 + m.len() as i64, e.2.max(mtime(&m))),
                None => out.push((name, m.len() as i64, mtime(&m))),
            }
        }
    }
    let mut folders: Vec<String> = CACHE_FOLDERS.iter().map(|(n, _)| format!("../{n}")).collect();
    while let Some(d) = folders.pop() {
        for n in listdir(&join(store, &d)).unwrap_or_default() {
            let name = format!("{d}/{n}");
            match std::fs::symlink_metadata(join(store, &name)) {
                Ok(m) if m.is_dir() => folders.push(name),
                Ok(m) => out.push((name, m.len() as i64, mtime(&m))),
                Err(_) => {}
            }
        }
    }
    out
}

/// prune_cache(store, limit, keep): (entries, bytes) removed
pub fn prune_cache(store: &str, limit: &Json, keep: &[String]) -> (i64, i64) {
    let mut entries = cache_entries(store);
    let mut total: i64 = entries.iter().map(|e| e.1).sum();
    entries.sort_by(|a, b| a.2.partial_cmp(&b.2).unwrap_or(std::cmp::Ordering::Equal));
    let folder = |name: &str| CACHE_FOLDERS.iter().position(|(d, _)| name.strip_prefix("../").is_some_and(|x| x.split('/').next() == Some(*d)));
    let mut held = [0usize; CACHE_FOLDERS.len()];
    for f in entries.iter().filter_map(|e| folder(&e.0)) {
        held[f] += 1;
    }
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64());
    let (mut n, mut size) = (0, 0);
    for (name, sz, used) in entries {
        let f = folder(&name);
        let many = f.is_some_and(|f| held[f] > CACHE_FOLDERS[f].1);
        if !many && (!limit.truthy() || total as f64 <= limit.f()) {
            continue;
        }
        // (a build knows which titles it used; who plays the others' files is not known here)
        if keep.contains(&name) || !name.ends_with(".mpg") && now - used < JUST_USED {
            continue;
        }
        match name.strip_suffix(".fit").filter(|_| f.is_none()) {
            Some(key) => crate::bdfit::notes(key).iter().for_each(|x| {
                let _ = std::fs::remove_file(join(store, x));
            }),
            None if std::fs::remove_file(join(store, &name)).is_err() => continue,
            None => {}
        }
        if let Some(f) = f {
            held[f] -= 1;
        }
        total -= sz;
        n += 1;
        size += sz;
    }
    (n, size)
}

fn prune_refs(store: &str) {
    let Some(names) = listdir(store) else { return };
    for n in names {
        if let Some(r) = n.strip_suffix(REF_SUFFIX) {
            let target = std::fs::read_to_string(join(store, &format!("{r}{REF_SUFFIX}"))).ok().and_then(|k| {
                let k = k.trim().to_string();
                (k.len() == 32 && k.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))
                    && pyos::isfile(&join(store, &format!("{k}.mpg"))))
                .then_some(k)
            });
            if target.is_none() {
                let _ = std::fs::remove_file(join(store, &n));
            }
        }
    }
}

/// partial_image(out_iso)
pub fn partial_image(out_iso: &str) -> String {
    let (d, name) = (dirname(out_iso), basename(out_iso));
    join(&d, &format!(".{}.part.iso", crate::pypath::splitext(&name).0))
}


// -- the build of a VIDEO_TS folder and its image ------------------------------------------

/// float() of a probe's value: a Fraction ({"$frac": [n, d]}) as n / d
pub fn frac_f(v: &Json) -> f64 {
    if let Some(Json::Arr(nd)) = v.get("$frac") {
        if nd.len() == 2 {
            return nd[0].f() / nd[1].f();
        }
    }
    v.f()
}

/// x * k as Python multiplies an int or a float by an int
fn mul(x: &Json, k: i64) -> Json {
    match x {
        Json::Int(i) => Json::Int(i * k),
        Json::Bool(b) => Json::Int(*b as i64 * k),
        other => Json::Float(other.f() * k as f64),
    }
}

/// sum() of ints and floats (an int while all are ints)
fn add_all(items: impl Iterator<Item = Json>, compensated: bool) -> Json {
    let items: Vec<Json> = items.collect();
    if items.iter().all(|x| matches!(x, Json::Int(_) | Json::Bool(_))) {
        return Json::Int(items.iter().map(|x| x.f() as i64).sum());
    }
    Json::Float(crate::labels::py_sum(items.iter().map(Json::f), compensated))
}

fn gib(x: f64) -> String {
    fixed(x / 1073741824.0, 2)
}

/// The files the build hands the author (a menu's file, or its intro and loop).
struct BuiltFiles<'a> {
    menus: &'a [(String, Json)],
    titles: &'a [(String, Json)],
    transitions: &'a [(String, Json)],
}

impl crate::author::Files for BuiltFiles<'_> {
    fn menu(&self, m: &Menu) -> Result<(String, Option<String>)> {
        match pair(self.menus, &m.id) {
            Some(Json::Arr(two)) => Ok((two[0].to_str(), Some(two[1].to_str()))),
            Some(v) => Ok((v.to_str(), None)),
            None => raise("KeyError", py::repr_str(&m.id)),
        }
    }
    fn title(&self, t: &Title) -> Result<String> {
        pair(self.titles, &t.id).map(Json::to_str).map_or_else(|| raise("KeyError", py::repr_str(&t.id)), Ok)
    }
    fn transition(&self, video: &Json) -> Result<String> {
        pair(self.transitions, &video.to_str()).map(Json::to_str).map_or_else(|| raise("KeyError", video.repr()), Ok)
    }
}

/// space.check's computer: the disks' devices, and the free space the
/// build's Env gives.
struct SpaceHost<'a> {
    env: std::cell::RefCell<&'a mut dyn Env>,
}

impl crate::build::Host for SpaceHost<'_> {
    fn is_file(&self, path: &str) -> bool {
        pyos::isfile(path)
    }
    fn exists(&self, path: &str) -> bool {
        pyos::exists(path)
    }
    fn home(&self) -> String {
        String::new()
    }
    fn font(&self) -> Option<&crate::labels::Font> {
        None
    }
    fn slideshow_path(&self, _base: &str, _show: &crate::model::Slideshow, _disc: &Disc) -> String {
        String::new()
    }
    fn free_space(&self, path: &str) -> Option<i64> {
        self.env.borrow_mut().free_space(path)
    }
}

/// iso.make_iso's computer: the tools asked through the build's Env, the
/// image written by udfkit (discimage::Crate).
struct IsoBridge<'b, 'e> {
    b: &'b mut Build<'e>,
}

impl crate::iso::IsoHost for IsoBridge<'_, '_> {
    fn require(&mut self, preference: &str) {
        let _ = self.b.call(
            "tools.require",
            vec![("names", Json::Arr(vec![])), ("need_iso", Json::Bool(true)), ("iso_preference", s(preference))],
        );
    }
    fn iso_tool(&mut self, preference: &str) -> (String, Json) {
        let v = self.b.call("tools.iso_tool", vec![("preference", s(preference))]).unwrap_or(Json::Null);
        let a = v.as_arr().cloned().unwrap_or_default();
        (a.first().map(Json::to_str).unwrap_or_default(), a.get(1).cloned().unwrap_or(Json::Null))
    }
    fn run(&mut self, cmd: &[Json], what: &str) -> Result<()> {
        self.b.call("tools.run", vec![("cmd", Json::Arr(cmd.to_vec())), ("what", s(what))]).map(|_| ())
    }
    fn write_dvd(&mut self, src: &str, out: &str, label: &str, shift: i64, udf_label: &Json, progress: bool) -> Result<()> {
        let seen = std::cell::RefCell::new(vec![]);
        let note = |f: f64| seen.borrow_mut().push(f);
        let kw = obj(vec![("shift", int(shift)), ("udf_label", udf_label.clone())]);
        let r = discimage::write_dvd(self.b.env.udf(), src, out, label, &kw, if progress { Some(&note) } else { None });
        for f in seen.into_inner() {
            self.b.env.report("progress", vec![s("iso"), Json::Float(f)]);
        }
        r.map(|_| ())
    }
    fn volume_names(&mut self, path: &str) -> Result<Json> {
        discimage::volume_names(self.b.env.udf(), path)
    }
    fn warn(&mut self, message: &str) {
        self.b.warn(message);
    }
    fn has_reporter(&self) -> bool {
        true
    }
}

impl<'e> Build<'e> {
    /// encode_cache_dir(project)
    pub fn encode_cache_dir(&mut self, p: &Project) -> String {
        join(&self.env.cache_dir(&p.base_dir), "encode")
    }

    /// summary(project, infos, plan)
    pub fn summary(&mut self, p: &Project, infos: &[(String, Json)], plan: &Plan) -> Result<Json> {
        let per = plan.get("per_title").as_arr().cloned().unwrap_or_default();
        let mut titles = vec![];
        for t in &p.titles {
            let Some(info) = pair(infos, &t.id) else { return raise("KeyError", py::repr_str(&t.id)) };
            let fps = get(info, "fps");
            let fps = if fps.truthy() { frac_f(fps) } else { 0.0 };
            let vbps = p.titles.iter().zip(per.iter()).rev().find(|(x, _)| x.id == t.id).map_or(Json::Null, |(_, v)| v.clone());
            titles.push(obj(vec![
                ("id", s(&t.id)),
                ("number", int(t.number)),
                ("name", t.name.clone()),
                ("source", os_(&t.source)),
                ("duration", r3(get(info, "duration").f())),
                ("input", Json::Str(format!("{}x{}@{}", get(info, "width").to_str(), get(info, "height").to_str(), fixed(fps, 3)))),
                ("chapters", Json::Arr(t.chapters.iter().map(|c| Json::Float(*c)).collect())),
                ("audio", t.audio_codec.clone()),
                ("audio_channels", t.audio_channels.clone()),
                ("aspect", os_(&t.aspect)),
                ("scan", os_(&t.video_mode)),
                ("titleset", int(t.titleset)),
                ("global_number", int(t.global_number)),
                ("video_bps", vbps),
                ("audio_bps", audio_bps(t)),
                ("end_action", s(&t.end_action)),
                (
                    "audio_tracks",
                    Json::Arr(
                        t.audio_tracks
                            .iter()
                            .map(|a| obj(vec![("source", os_(&a.source)), ("stream", a.stream.clone()), ("lang", a.lang.clone())]))
                            .collect(),
                    ),
                ),
                (
                    "clips",
                    Json::Arr(
                        t.clips
                            .iter()
                            .map(|c| {
                                obj(vec![
                                    ("source", os_(&c.source)),
                                    ("in", Json::Float(c.start)),
                                    ("out", c.end.map_or(Json::Null, Json::Float)),
                                    ("duration", Json::Float(py::round_to(c.duration.unwrap_or(0.0), 6))),
                                ])
                            })
                            .collect(),
                    ),
                ),
                (
                    "subtitles",
                    Json::Arr(
                        t.subtitles
                            .iter()
                            .enumerate()
                            .map(|(j, u)| {
                                obj(vec![
                                    ("file", os_(&u.file)),
                                    ("lang", u.lang.clone()),
                                    ("default", Json::Bool(u.default)),
                                    ("cues", int(plan.cues_of(&t.id, j).map_or(0, Vec::len) as i64)),
                                ])
                            })
                            .collect(),
                    ),
                ),
            ]));
        }
        let menus = p
            .menus
            .iter()
            .map(|m| {
                obj(vec![
                    ("id", s(&m.id)),
                    ("number", int(m.number)),
                    ("generated", Json::Bool(m.generated)),
                    (
                        "buttons",
                        Json::Arr(m.buttons.iter().map(|b| obj(vec![("id", s(&b.id)), ("label", b.label.clone()), ("action", s(&b.action))])).collect()),
                    ),
                ])
            })
            .collect();
        let need = |k: &str| plan.d.get(k).cloned().map_or_else(|| raise("KeyError", py::repr_str(k)), Ok);
        let mut warnings: Vec<Json> = p.warnings.iter().map(|w| s(w)).collect();
        warnings.extend(need("warnings")?.as_arr().cloned().unwrap_or_default());
        let wc = match plan.get("warning_codes") {
            Json::Obj(o) => Json::Obj(o.clone()),
            _ => Json::Obj(vec![]),
        };
        let mut out = obj(vec![
            (
                "disc",
                obj(vec![
                    ("label", s(&p.disc.label)),
                    ("standard", s(&p.disc.standard)),
                    ("aspect", s(&p.disc.aspect)),
                    ("target", p.disc.target.clone()),
                    ("first_play", os_(&p.disc.first_play)),
                ]),
            ),
            ("titles", Json::Arr(titles)),
            ("menus", Json::Arr(menus)),
            ("font", plan.get("font").clone()),
            ("video_bps", need("video_bps")?),
            ("estimated_bytes", need("estimated_bytes")?),
            ("capacity_bytes", need("capacity")?),
            ("total_seconds", r3(need("total_seconds")?.f())),
            ("warnings", Json::Arr(warnings)),
            ("warning_codes", wc),
            ("budget", self.budget(p, infos, plan)?),
        ]);
        for k in ["title_peak", "auto"] {
            if let Some(v) = plan.d.get(k) {
                set(&mut out, k, v.clone());
            }
        }
        Ok(out)
    }

    /// budget(project, infos, plan)
    pub fn budget(&mut self, p: &Project, infos: &[(String, Json)], plan: &Plan) -> Result<Json> {
        let b = match plan.get("budget") {
            v if v.truthy() => v.clone(),
            _ => obj(vec![("titles", Json::Arr(vec![int(0); p.titles.len()])), ("menus", int(0)), ("other", int(0))]),
        };
        let rates = match plan.get("per_title") {
            v if v.truthy() => v.as_arr().cloned().unwrap_or_default(),
            _ => vec![plan.get("video_bps").clone(); p.titles.len()],
        };
        let bt = get(&b, "titles").as_arr().cloned().unwrap_or_default();
        let (mut titles, mut start) = (vec![], 0.0);
        for ((t, v), n) in p.titles.iter().zip(rates.iter()).zip(bt.iter()) {
            let d = get(pair(infos, &t.id).unwrap_or(&Json::Null), "duration").f();
            let mut row = vec![
                ("id", s(&t.id)),
                ("name", t.name.clone()),
                ("seconds", r3(d)),
                ("start", r3(start)),
                ("video_bps", v.clone()),
                ("audio_bps", audio_bps(t)),
                ("bytes", n.clone()),
            ];
            if let Some(m) = &t.uhd {
                let fps = fixed(m.rate.0 as f64 / m.rate.1 as f64, 3);
                row.push(("fps", s(fps.trim_end_matches('0').trim_end_matches('.'))));
            }
            titles.push(obj(row));
            start += d;
        }
        let used = add_all(bt.iter().cloned().chain([get(&b, "menus").clone(), get(&b, "other").clone()]), self.compensated());
        let cap = plan.get("capacity").clone();
        let free = if cmp_gt(&Json::Float(cap.f() - used.f()), &Json::Int(0)) {
            if matches!((&cap, &used), (Json::Int(_), Json::Int(_))) {
                Json::Int(cap.f() as i64 - used.f() as i64)
            } else {
                Json::Float(cap.f() - used.f())
            }
        } else {
            int(0)
        };
        Ok(obj(vec![
            ("titles", Json::Arr(titles)),
            ("menus", get(&b, "menus").clone()),
            ("other", get(&b, "other").clone()),
            ("free", free),
            ("capacity", cap),
        ]))
    }

    /// add_subtitles(project, title, mpg, plan, work, reporter, cues_id):
    /// (the muxed .mpg, the palette)
    fn add_subtitles(&mut self, p: &Project, t: &Title, mpg: &str, plan: &Plan, work: &str, cues_id: &str) -> Result<(String, Json)> {
        let subdir = join(&join(work, "subs"), &t.id);
        pyos::makedirs(&subdir, true)?;
        let f = plan.get("subtitle_font");
        let f = if f.truthy() { f.clone() } else { plan.get("font").clone() };
        let font = self.call("menu.link_font", vec![("font", f), ("folder", s(&subdir))])?;
        self.call(
            "subtitles.renderer",
            vec![("folder", s(&subdir)), ("font", font), ("width", int(crate::linkfx::display_width(&p.disc)))],
        )?;
        let mut xmls = vec![];
        for (j, sub) in t.subtitles.iter().enumerate() {
            let Some(cues) = plan.cues_of(cues_id, j) else {
                return raise("KeyError", format!("({}, {j})", py::repr_str(cues_id)));
            };
            let cues = cues.clone();
            let lang = if sub.lang.truthy() { format!(", {}", sub.lang.to_str()) } else { String::new() };
            self.step("subtitles", format!("Rendering {} subtitle(s) for '{}' (stream {}{lang})", cues.len(), t.id, j + 1), Some(&t.id))?;
            let style = track_style(p, &sub.style, 1.0)?;
            let x = self.call(
                "subtitles.stream_xml",
                vec![
                    ("cues", Json::Arr(cues)),
                    ("lang", if sub.lang.truthy() { sub.lang.clone() } else { s("xx") }),
                    ("index", int(j as i64)),
                    ("position", sub.position.clone()),
                    ("color", sub.color.clone()),
                    ("forced", Json::Bool(sub.forced)),
                    ("style", style),
                ],
            )?;
            xmls.push(x);
        }
        let n = self.call("subtitles.colours", vec![])?.f() as i64;
        if n > 15 {
            let i = p.titles.iter().position(|x| x.id == t.id).unwrap_or(0);
            return media_check_plain(vec![plain_issue(
                format!("titles[{i}].subtitles"),
                format!("the subtitles use {} subpicture colours (a DVD title has 16): use fewer colours in the subtitle pictures", n + 1),
            )]);
        }
        let r = self.call(
            "subtitles.mux_streams",
            vec![("mpg", s(mpg)), ("xmls", Json::Arr(xmls)), ("folder", s(&subdir)), ("standard", s(&p.disc.standard))],
        )?;
        let a = r.as_arr().cloned().unwrap_or_default();
        Ok((a.first().map(Json::to_str).unwrap_or_default(), a.get(1).cloned().unwrap_or(Json::Null)))
    }

    /// _title_bytes(project, infos, plan)
    fn title_bytes(&self, p: &Project, infos: &[(String, Json)], plan: &Plan) -> Vec<(String, Json)> {
        let b = get(plan.get("budget"), "titles");
        if let Some(b) = b.as_arr().filter(|b| !b.is_empty() && b.len() == p.titles.len()) {
            return p.titles.iter().zip(b).map(|(t, n)| (t.id.clone(), n.clone())).collect();
        }
        let ds: Vec<Json> = p.titles.iter().map(|t| get(pair(infos, &t.id).unwrap_or(&Json::Null), "duration").clone()).collect();
        let total = add_all(ds.iter().cloned(), self.compensated());
        let total = if total.truthy() { total.f() } else { 1.0 };
        let est = plan.get("estimated_bytes").f();
        p.titles.iter().zip(ds).map(|(t, d)| (t.id.clone(), int((est * d.f() / total) as i64))).collect()
    }

    /// _to_encode(project, infos, title_bps, fast, cache, titles)
    fn to_encode(
        &mut self,
        p: &Project,
        infos: &[(String, Json)],
        title_bps: &[(String, Json)],
        fast: bool,
        cache: Option<&str>,
        titles: Option<&[usize]>,
    ) -> Result<Vec<usize>> {
        let all: Vec<usize> = (0..p.titles.len()).collect();
        let mut out = vec![];
        for &i in titles.unwrap_or(&all) {
            let t = &p.titles[i];
            if let Some(c) = cache {
                let info = pair(infos, &t.id).cloned().unwrap_or(Json::Null);
                let vb = pair(title_bps, &t.id).cloned().unwrap_or(Json::Null);
                let key = self.title_cache_key(p, t, &info, &vb, fast)?;
                if pyos::isfile(&join(c, &format!("{key}.mpg"))) {
                    continue;
                }
            }
            out.push(i);
        }
        Ok(out)
    }

    fn space_check(&mut self, needs: Vec<(String, Json, String)>) -> Result<Json> {
        let host = SpaceHost { env: std::cell::RefCell::new(&mut *self.env) };
        let mut warnings = vec![];
        let r = crate::space::check(&needs, &host, &mut warnings);
        for w in warnings {
            self.warn(&w);
        }
        r
    }

    /// _plan_job(project, infos, plan, reporter, todo, store, out_dir, image_dir)
    #[allow(clippy::too_many_arguments)]
    fn plan_job(
        &mut self,
        p: &Project,
        infos: &[(String, Json)],
        plan: &Plan,
        todo: &[usize],
        store: &str,
        out_dir: Option<&str>,
        image_dir: Option<&str>,
    ) -> Result<()> {
        let sizes = self.title_bytes(p, infos, plan);
        let work: Vec<(String, Json)> = todo
            .iter()
            // (their second pass is told when it comes)
            .filter(|&&i| !self.fit.as_ref().is_some_and(|f| f.needs_file(&p.titles[i].id)))
            .map(|&i| {
                let t = &p.titles[i];
                (t.id.clone(), mul(get(pair(infos, &t.id).unwrap_or(&Json::Null), "duration"), 1 + t.angles.len() as i64))
            })
            .collect();
        self.env.report("work", vec![s("encode"), Json::Obj(dedup(work))]);
        if !crate::contract::as_1_6() {
            let bd = plan.d.get("max_bps").is_some();
            let titles: Vec<crate::space::TitleRoom> = p
                .titles
                .iter()
                .enumerate()
                .map(|(i, t)| crate::space::TitleRoom {
                    bytes: pair(&sizes, &t.id).map_or(0, |n| n.f() as i64),
                    angles: t.angles.len() as i64,
                    cached: !todo.contains(&i),
                    done: false,
                    copies: if bd { 0 } else { !t.subtitles.is_empty() as i64 + !t.buttons.is_empty() as i64 },
                })
                .collect();
            // (the build's work folder, on the disk of the disc's own folder)
            let linked = out_dir.filter(|o| !o.is_empty()).is_none_or(|o| crate::space::links(store, o));
            let room = crate::space::Room {
                titles,
                disc: plan.get("estimated_bytes").f() as i64,
                linked,
                moved: bd,
                store: store.into(),
                out: out_dir.map(String::from),
                image: image_dir.map(String::from),
            };
            let mut needs = room.needs();
            let notes = self.fit_notes(p, infos, todo);
            if notes > 0 {
                needs.push((store.to_string(), int(notes), "the notes for a second pass".into()));
            }
            if let Some(sound) = crate::soundmix::folder(&p.base_dir) {
                let mixed: Vec<_> = todo.iter().map(|&i| &p.titles[i]).filter_map(|t| {
                    let long = get(pair(infos, &t.id).unwrap_or(&Json::Null), "duration").f();
                    crate::soundmix::Mix::read(Some(&t.mix)).map(|m| (m, long))
                }).collect();
                let loops = crate::soundmix::loops_room(&mixed, &sound, &mut |f| Ok(get(&self.probe(f)?, "duration").f()))?;
                if loops > 0 {
                    needs.push((sound, int(loops), "the songs that repeat".into()));
                }
            }
            self.space_check(needs)?;
            self.room = Some(room);
            return Ok(());
        }
        let n = add_all(
            todo.iter().map(|&i| mul(pair(&sizes, &p.titles[i].id).unwrap_or(&Json::Int(0)), 1 + p.titles[i].angles.len() as i64)),
            self.compensated(),
        );
        let mut needs = vec![(store.to_string(), n, "the encoded titles".to_string())];
        if let Some(o) = out_dir.filter(|o| !o.is_empty()) {
            needs.push((o.to_string(), plan.get("estimated_bytes").clone(), "the disc folder".into()));
        }
        if let Some(o) = image_dir.filter(|o| !o.is_empty()) {
            needs.push((o.to_string(), plan.get("estimated_bytes").clone(), "the disc image".into()));
        }
        self.space_check(needs)?;
        Ok(())
    }

    /// Title `i` is made: is there room for the rest? (Something else may have filled the disk meanwhile.)
    fn room_left(&mut self, i: usize) -> Result<()> {
        let Some(room) = self.room.as_mut() else { return Ok(()) };
        if let Some(t) = room.titles.get_mut(i) {
            t.done = true;
        }
        let needs = room.needs();
        self.space_check(needs).map(|_| ())
    }

    /// The room for titles encoded ahead: the cache's, and the biggest one's where it is made, unless that is linked into
    /// the cache (§499)
    fn room_ahead(&mut self, store: &str, total: Json, most: Json) -> Result<()> {
        let tmp = self.env.gettempdir();
        let mut needs = vec![(store.to_string(), total, "the encoded titles".to_string())];
        if crate::contract::as_1_6() || !crate::space::links(&tmp, store) {
            needs.push((tmp, most, "the title being encoded".into()));
        }
        self.space_check(needs).map(|_| ())
    }

    /// _remove_on_failure(path, err): the error, its log moved out of `path`
    fn remove_on_failure(&mut self, path: &str, e: PyErr) -> PyErr {
        let mut e = e;
        let (message, mut extra) = parts(&e);
        let log = get(get(&extra, "details"), "log").clone();
        if let Some(log) = log.as_str().filter(|l| !l.is_empty()) {
            let inside = format!("{}/", abspath(path));
            if abspath(log).starts_with(&inside) && pyos::isfile(log) {
                let moved = self.env.mkdtemp("oncemore-log-").and_then(|keep| {
                    let dest = join(&keep, &basename(log));
                    std::fs::copy(log, &dest).map(|_| dest).or_else(|x| crate::lpcmfix::os_error(x, log))
                });
                if let Json::Obj(items) = &mut extra {
                    if let Some((_, Json::Obj(d))) = items.iter_mut().find(|(k, _)| k == "details") {
                        match moved {
                            Ok(dest) => json::set(d, "log", Json::Str(dest)),
                            Err(_) => d.retain(|(k, _)| k != "log"),
                        }
                    }
                }
                e = PyErr { kind: e.kind.clone(), message: format!("{message}\0\0{}", json::dumps(&extra)) };
            }
        }
        pyos::rmtree(path);
        e
    }

    /// build(project, out_dir, reporter, fast, keep_work, work, cache, image_dir)
    #[allow(clippy::too_many_arguments)]
    pub fn build(
        &mut self,
        p: &mut Project,
        out_dir: &str,
        fast: bool,
        keep_work: bool,
        work: Option<&str>,
        cache: bool,
        image_dir: Option<&str>,
    ) -> Result<Json> {
        crate::writes::output(out_dir, "dvd", Some(p), &[], "")?;
        let drawtext = !p.menus.is_empty() || p.titles.iter().any(|t| !t.subtitles.is_empty());
        self.call(
            "tools.require",
            vec![("names", strs(&crate::tools::REQUIRED.map(String::from))), ("need_drawtext", Json::Bool(drawtext))],
        )?;
        let out_dir = abspath(out_dir);
        let own_work = work.is_none();
        let work = work.map_or_else(|| join(&out_dir, ".work"), String::from);
        pyos::makedirs(&work, true)?;
        let store = self.encode_cache_dir(p);
        let r = self.cache_job(&store, |b| b.build_inner(p, &out_dir, fast, keep_work, &work, cache, image_dir));
        match r {
            Err(e) if e.kind == "Cancelled" || e.kind == "KeyboardInterrupt" => {
                pyos::rmtree(&work);
                Err(e)
            }
            Err(e) if own_work && !keep_work => Err(self.remove_on_failure(&work, e)),
            r => r,
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn build_inner(
        &mut self,
        p: &mut Project,
        out_dir: &str,
        fast: bool,
        keep_work: bool,
        work: &str,
        cache: bool,
        image_dir: Option<&str>,
    ) -> Result<Json> {
        self.step("probe", "Checking sources".into(), None)?;
        let (infos, plan) = self.inspect(p, true, false, false, false, None)?;
        let mut all: Vec<String> = p.warnings.clone();
        all.extend(plan.get("warnings").as_arr().cloned().unwrap_or_default().iter().map(Json::to_str));
        for w in &all {
            self.warn(w);
        }
        let vbps = plan.get("video_bps").clone();
        let per = plan.get("per_title").as_arr().cloned().unwrap_or_default();
        let title_bps: Vec<(String, Json)> = dedup(p.titles.iter().zip(per).map(|(t, v)| (t.id.clone(), v)).collect());
        let store = self.encode_cache_dir(p);
        let cache = if cache { Some(store.clone()) } else { None };
        self.info(format!(
            "    video {} Mbit/s average, estimated {} of {} GiB",
            fixed(vbps.f() / 1e6, 2),
            gib(plan.get("estimated_bytes").f()),
            gib(plan.get("capacity").f())
        ));
        let todo = self.to_encode(p, &infos, &title_bps, fast, cache.as_deref(), None)?;
        self.plan_job(p, &infos, &plan, &todo, &store, Some(out_dir), image_dir)?;
        self.env.sees(p, Some(work), &plan.probes);

        let mut menu_files: Vec<(String, Json)> = vec![];
        let mut layouts: Vec<(String, Json)> = vec![];
        let mbwork = join(work, "menus");
        let font = plan.get("font").clone();
        if !p.menus.is_empty() {
            let a = self.call("menu.builder", vec![("font", font.clone())])?;
            pyos::makedirs(&mbwork, true)?;
            let shown = if get(&a, "font").truthy() { get(&a, "font_source").clone() } else { get(&a, "font").clone() };
            self.info(format!("    menu font: {}", shown.to_str()));
            for m in p.menus.clone() {
                let key = self.menu_cache_key(p, &m, &font)?;
                let out = join(&mbwork, &format!("{}.mpg", m.id));
                let intro = join(&mbwork, &format!("{}.intro.mpg", m.id));
                if self.cache_get(cache.as_deref(), &key, &out)?
                    && (!m.buttons_at_loop || self.cache_get(cache.as_deref(), &format!("{key}-intro"), &intro)?)
                {
                    self.step("menu", format!("Menu '{}' unchanged (cached)", m.id), Some(&m.id))?;
                    menu_files.push((m.id.clone(), if m.buttons_at_loop { Json::Arr(vec![s(&intro), s(&out)]) } else { s(&out) }));
                    let geoms = self.call("menu.layout", vec![("menu", s(&m.id))])?;
                    let canvas = self.call("menu.highlight_canvas", vec![("geoms", geoms.clone())])?;
                    json_set_pair(&mut layouts, &m.id, Json::Arr(vec![geoms.clone(), canvas]));
                    self.call(
                        "menu.buttons_json",
                        vec![("menu", s(&m.id)), ("geoms", geoms), ("normal_png", m.normal_color.clone())],
                    )?;
                    continue;
                }
                self.step("menu", format!("Rendering menu '{}'", m.id), Some(&m.id))?;
                let assets = self.call("menu.prepare", vec![("menu", s(&m.id)), ("work", s(&mbwork))])?;
                self.call("menu.encode", vec![("menu", s(&m.id))])?;
                let geoms = get(&assets, "buttons").clone();
                let canvas = self.call("menu.highlight_canvas", vec![("geoms", geoms.clone())])?;
                json_set_pair(&mut layouts, &m.id, Json::Arr(vec![geoms, canvas]));
                let mpg = get(&assets, "mpg").to_str();
                self.cache_put(Some(&store), &key, &mpg)?;
                let im = get(&assets, "intro_mpg");
                if im.truthy() {
                    self.cache_put(Some(&store), &format!("{key}-intro"), &im.to_str())?;
                    json_set_pair(&mut menu_files, &m.id, Json::Arr(vec![im.clone(), s(&mpg)]));
                } else {
                    json_set_pair(&mut menu_files, &m.id, s(&mpg));
                }
            }
        }

        let mut transition_files: Vec<(String, Json)> = vec![];
        let mut paths: Vec<String> = p.link_transitions().iter().map(|k| k.as_arr().unwrap()[0].to_str()).collect();
        paths.sort();
        paths.dedup();
        for (k, path) in paths.iter().enumerate() {
            let out = join(&mbwork, &format!("transition{}.mpg", k + 1));
            let mut kv = vec![("file", file_sig(Some(path))), ("disc", Json::Arr(vec![s(&p.disc.standard), s(&p.disc.aspect)]))];
            if self.names_no_colours(&Json::Null, [s(path)].into_iter()) {
                kv.push(("colours", s("709")));
            }
            let key = self.cache_key("transition", kv)?;
            let name = basename(path);
            if self.cache_get(cache.as_deref(), &key, &out)? {
                self.step("menu", format!("Transition '{name}' unchanged (cached)"), Some(&name))?;
            } else {
                self.step("menu", format!("Encoding transition '{name}'"), Some(&name))?;
                self.call("menu.encode_transition", vec![("path", s(path)), ("out", s(&out))])?;
                self.cache_put(Some(&store), &key, &out)?;
            }
            transition_files.push((path.clone(), s(&out)));
        }
        menu_vob_fits(&menu_files, &transition_files)?;

        let mut title_files: Vec<(String, Json)> = vec![];
        let mut angle_files: Vec<(String, Json)> = vec![];
        let mut palettes: Vec<(String, Json)> = vec![];
        pyos::makedirs(&join(work, "titles"), true)?;
        for (i, t) in p.titles.clone().into_iter().enumerate() {
            let tinfo = pair(&infos, &t.id).cloned().unwrap_or(Json::Null);
            let mut versions = vec![(t.clone(), tinfo.clone())];
            for (k, path) in t.angles.iter().enumerate() {
                let path = path.clone().unwrap_or_default();
                let mut v = t.clone();
                v.id = format!("{}-angle{}", t.id, k + 2);
                v.source = Some(path.clone());
                v.look = t.angle_look(k);
                let pr = plan.probes.iter().find(|(x, _)| *x == path).map(|(_, v)| v.clone()).filter(Json::truthy);
                let mut info = match pr {
                    Some(v) => v,
                    None => self.call("encode.probe", vec![("path", s(&path))])?,
                };
                set(&mut info, "duration", get(&tinfo, "duration").clone());
                versions.push((v, info));
            }
            let bps = pair(&title_bps, &t.id).cloned().unwrap_or(Json::Null);
            let mut frames: Option<i64> = None;
            for (vi, (v, info)) in versions.into_iter().enumerate() {
                let mut out = join(&join(work, "titles"), &format!("{}.mpg", v.id));
                let mut info = info;
                if let Some(f) = frames {
                    set(&mut info, "frames", int(f));
                }
                let key = self.title_cache_key(p, &v, &info, &bps, fast)?;
                if self.cache_get(cache.as_deref(), &key, &out)? {
                    self.step("encode", format!("Title '{}' unchanged (cached)", v.id), Some(&t.id))?;
                } else {
                    let d = match info.get("duration") {
                        Some(d) => d.f(),
                        None => return raise("KeyError", "'duration'"),
                    };
                    self.step(
                        "encode",
                        format!(
                            "Encoding title '{}' ({}s, {} Mbit/s, {})",
                            v.id,
                            fixed(d, 1),
                            fixed(bps.f() / 1e6, 2),
                            if fast { "1-pass" } else { "2-pass" }
                        ),
                        Some(&t.id),
                    )?;
                    let picture = self.picture_key(p, &v, &info, &bps, fast)?;
                    self.encode_or_mux(
                        "encode.encode_title",
                        vec![
                            ("title", s(&v.id)),
                            ("source", os_(&v.source)),
                            ("info", info.clone()),
                            ("bps", bps.clone()),
                            ("out", s(&out)),
                            ("two_pass", Json::Bool(!fast)),
                            ("frames", get(&info, "frames").clone()),
                        ],
                        cache.as_deref(),
                        picture.as_deref(),
                    )?;
                    if t.audio_codec == s("lpcm") {
                        let n = crate::lpcmfix::fix_file(&out, 2048 * 512)?;
                        self.env.report("debug", vec![Json::Str(format!("fixed {n} LPCM packet headers in {}", v.id))]);
                    }
                    self.check_end(&v, &info, &out)?;
                    self.cache_put(Some(&store), &key, &out)?;
                    self.note_picture(&store, picture.as_deref(), &key);
                }
                if !t.subtitles.is_empty() {
                    let (o, pal) = self.add_subtitles(p, &v, &out, &plan, work, &t.id)?;
                    out = o;
                    json_set_pair(&mut palettes, &t.id, pal);
                }
                if !t.buttons.is_empty() {
                    self.step("subtitles", format!("Adding the buttons over '{}'", v.id), Some(&t.id))?;
                    let (fnum, fden) = title_fps(&t, p);
                    out = self
                        .call(
                            "titlebuttons.mux",
                            vec![
                                ("title", s(&v.id)),
                                ("mpg", s(&out)),
                                ("fps", Json::Arr(vec![int(fnum), int(fden)])),
                                ("duration", get(&tinfo, "duration").clone()),
                                ("width", int(p.disc.width())),
                                ("height", int(p.disc.height())),
                            ],
                        )?
                        .to_str();
                }
                if vi == 0 {
                    json_set_pair(&mut title_files, &t.id, s(&out));
                    if !t.angles.is_empty() {
                        frames = Some(picture_count(&out)?);
                    }
                } else {
                    match angle_files.iter_mut().find(|(k, _)| *k == t.id) {
                        Some((_, Json::Arr(a))) => a.push(s(&out)),
                        _ => angle_files.push((t.id.clone(), Json::Arr(vec![s(&out)]))),
                    }
                }
            }
            self.room_left(i)?;
        }

        self.step("author", "Writing VIDEO_TS (vtskit)".into(), None)?;
        for sub in ["VIDEO_TS", "AUDIO_TS"] {
            let d = join(out_dir, sub);
            if pyos::isdir(&d) {
                pyos::rmtree(&d);
            }
        }
        let files = BuiltFiles { menus: &menu_files, titles: &title_files, transitions: &transition_files };
        let xml = crate::author::build_xml(p, &files, out_dir, self.env.py311())?;
        pyos::write(&join(work, "navigation.xml"), xml.as_bytes())?;
        self.env.sees(p, Some(work), &plan.probes);
        let wrote = self.call(
            "videots.write",
            vec![
                ("menu_files", Json::Obj(menu_files.clone())),
                ("title_files", Json::Obj(title_files.clone())),
                ("out_dir", s(out_dir)),
                ("transition_files", Json::Obj(transition_files.clone())),
                ("layouts", Json::Obj(layouts)),
                ("palettes", Json::Obj(palettes)),
                ("angle_files", Json::Obj(angle_files)),
            ],
        );
        if let Err(e) = wrote {
            if e.kind == "VtsError" {
                let m = parts(&e).0;
                return err(
                    "OncemoreError",
                    format!("writing VIDEO_TS: {m}"),
                    vec![("code", s("library_failed")), ("params", obj(vec![("library", s("vtskit")), ("detail", Json::Str(m))]))],
                );
            }
            return Err(e);
        }
        pyos::makedirs(&join(out_dir, "AUDIO_TS"), true)?;
        let rom = copy_rom_files(p, out_dir)?;
        let size = video_ts_size(out_dir)? + rom;
        let cap = disc_capacity(&p.disc)?;
        if size > cap {
            let target = p.disc.target.to_str();
            return err(
                "OncemoreError",
                format!(
                    "VIDEO_TS and the DVD-ROM files are {} GiB, larger than {target} ({} GiB)",
                    gib(size as f64),
                    gib(cap as f64)
                ),
                vec![
                    ("hint", Json::Str(format!("Set disc.video_bitrate lower{}", if target != "DVD9" { " or use DVD9." } else { "." }))),
                    ("code", s("disc_too_full")),
                    ("params", obj(vec![("gib", Json::Str(gib(size as f64))), ("target", p.disc.target.clone()), ("max", Json::Str(gib(cap as f64)))])),
                ],
            );
        }
        let mut result = self.summary(p, &infos, &plan)?;
        let mut names = pyos::listdir(&join(out_dir, "VIDEO_TS"))?;
        names.sort();
        set(&mut result, "video_ts", Json::Str(join(out_dir, "VIDEO_TS")));
        set(&mut result, "bytes", int(size));
        set(&mut result, "files", strs(&names));
        pyos::write(&join(work, "build.json"), crate::settings::dump_indent(&result, 2, false).as_bytes())?;
        if keep_work {
            set(&mut result, "work_dir", s(work));
        } else {
            pyos::rmtree(work);
        }
        Ok(result)
    }

    /// _layer_break_shift(project, disc_dir, iso_tool)
    fn layer_break_shift(&mut self, p: &Project, disc_dir: &str, iso_tool: &str) -> Result<i64> {
        let tool = self.call("tools.iso_tool", vec![("preference", s(iso_tool))])?;
        if tool.as_arr().and_then(|a| a.first()).map(Json::to_str).as_deref() != Some("builtin") {
            return Ok(0);
        }
        let want = layer_break_want(p)?;
        layer_break_shift_of(self.env.udf(), disc_dir, want.as_deref())
    }

    /// layer_break(project, image, reporter, warnings)
    fn layer_break(&mut self, p: &Project, image: &str, warnings: &mut Vec<String>) -> Result<Json> {
        let (chapters, total) = crate::layerbreak::iso_chapters(image)?;
        if !crate::layerbreak::needed(total) {
            return Ok(Json::Null);
        }
        let want = layer_break_want(p)?;
        let list: Vec<Vec<Json>> = chapters.iter().map(|c| c.iter().map(|x| int(*x)).collect()).collect();
        let (c, sector) = match crate::layerbreak::pick(&list, total, want.as_deref(), false) {
            Ok((c, sector, _)) => (c, sector),
            Err(e) if e.message.contains("\0\0") => {
                let m = parts(&e).0;
                if want.is_some() {
                    return err(
                        "OncemoreError",
                        m,
                        vec![(
                            "hint",
                            s("Choose a chapter nearer the middle of the disc (Disc > Layer break), or \"auto\". The built-in ISO writer puts any chapter on an ECC block; other ISO tools may not."),
                        )],
                    );
                }
                let msg = format!("{m}; the disc writer will put the layer break in the middle of the disc");
                warnings.push(msg.clone());
                self.warn(&msg);
                return Ok(Json::Null);
            }
            Err(e) => return Err(e),
        };
        let ca = c.as_arr().cloned().unwrap_or_default();
        let Some(t) = p.titles.iter().find(|t| py_eq(&int(t.titleset), &ca[0]) && py_eq(&int(t.number), &ca[1])) else {
            return raise("StopIteration", "");
        };
        Ok(obj(vec![
            ("sector", int(sector)),
            ("title", s(&t.id)),
            ("chapter", ca[2].clone()),
            ("layer0_sectors", int(sector)),
            ("layer1_sectors", int(total - sector)),
        ]))
    }

    /// _build_iso(project, out_iso, reporter, fast, keep_work, iso_tool, build_dir, cache)
    #[allow(clippy::too_many_arguments)]
    fn build_iso_inner(
        &mut self,
        p: &mut Project,
        out_iso: &str,
        fast: bool,
        keep_work: bool,
        iso_tool: &str,
        build_dir: Option<&str>,
        cache: bool,
    ) -> Result<Json> {
        self.call(
            "tools.require",
            vec![("names", Json::Arr(vec![])), ("need_iso", Json::Bool(true)), ("iso_preference", s(iso_tool))],
        )?;
        let out_iso = abspath(out_iso);
        let own_dir = build_dir.is_none();
        let build_dir = abspath(&build_dir.map_or_else(
            || {
                let stem = crate::pypath::splitext(&basename(&out_iso)).0;
                join(&dirname(&out_iso), &format!(".{stem}.oncemore-build"))
            },
            String::from,
        ));
        let disc_dir = join(&build_dir, "disc");
        let work = join(&build_dir, ".work");
        let part = partial_image(&out_iso);
        if own_dir {
            pyos::rmtree(&build_dir);
            if std::fs::symlink_metadata(&part).is_ok() {
                let _ = std::fs::remove_file(&part);
            }
        }
        let dual = p.disc.target == s("DVD9");
        let r = (|| -> Result<(Json, Json, Json)> {
            let result = self.build(p, &disc_dir, fast, true, Some(&work), cache, Some(&dirname(&out_iso)))?;
            self.step("iso", format!("Writing {}", basename(&out_iso)), None)?;
            let shift = if dual { self.layer_break_shift(p, &disc_dir, iso_tool)? } else { 0 };
            let label = p.disc.label.clone();
            let udf_name = os_(&p.disc.name);
            let mut info = {
                let mut host = IsoBridge { b: self };
                crate::iso::make_iso(&disc_dir, &part, &label, iso_tool, &mut host, shift, &udf_name)?
            };
            let mut lb = Json::Null;
            if dual {
                let mut ws: Vec<String> = get(&info, "warnings").as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect();
                let r = self.layer_break(p, &part, &mut ws);
                set(&mut info, "warnings", strs(&ws));
                lb = r?;
            }
            pyos::replace(&part, &out_iso)?;
            Ok((result, info, lb))
        })();
        let r = match r {
            Err(e) if e.kind == "Cancelled" || e.kind == "KeyboardInterrupt" => {
                pyos::rmtree(&build_dir);
                Err(e)
            }
            Err(e) if !keep_work => Err(self.remove_on_failure(&build_dir, e)),
            r => r,
        };
        if pyos::exists(&part) {
            pyos::remove(&part)?;
        }
        let (mut result, info, lb) = r?;
        set(&mut result, "iso", s(&out_iso));
        set(&mut result, "iso_bytes", get(&info, "bytes").clone());
        set(&mut result, "iso_tool", get(&info, "tool").clone());
        set(&mut result, "iso_udf", get(&info, "udf").clone());
        set(&mut result, "volume_names", get(&info, "volume_names").clone());
        let mut ws = get(&result, "warnings").as_arr().cloned().unwrap_or_default();
        ws.extend(get(&info, "warnings").as_arr().cloned().unwrap_or_default());
        set(&mut result, "warnings", Json::Arr(ws));
        if dual {
            set(&mut result, "layer_break", lb);
        }
        if let Json::Obj(items) = &mut result {
            items.retain(|(k, _)| k != "work_dir");
        }
        if !keep_work {
            pyos::rmtree(&build_dir);
        }
        let cap = disc_capacity(&p.disc)?;
        let bytes = get(&info, "bytes").f();
        if bytes > cap as f64 {
            return err(
                "OncemoreError",
                format!("ISO is {} GiB, larger than {}", gib(bytes), p.disc.target.to_str()),
                vec![("code", s("image_too_big")), ("params", obj(vec![("gib", Json::Str(gib(bytes))), ("target", p.disc.target.clone())]))],
            );
        }
        if keep_work {
            set(&mut result, "build_dir", s(&build_dir));
        }
        Ok(result)
    }

    /// build_iso(project, out_iso, reporter, **kw): one build of an image at a time
    #[allow(clippy::too_many_arguments)]
    pub fn build_iso(
        &mut self,
        p: &mut Project,
        out_iso: &str,
        fast: bool,
        keep_work: bool,
        iso_tool: &str,
        build_dir: Option<&str>,
        cache: bool,
    ) -> Result<Json> {
        crate::writes::output(out_iso, "file", Some(p), &[], &format!("{}.iso", crate::buildqueue::output_name(&p.disc)))?;
        let full = abspath(out_iso);
        let lock = join(&dirname(&full), &format!(".{}.oncemore-lock", crate::pypath::splitext(&basename(&full)).0));
        let mine = image_lock(&lock, self.env.ids().0)?;
        let r = self.build_iso_inner(p, out_iso, fast, keep_work, iso_tool, build_dir, cache);
        if mine {
            let _ = std::fs::remove_file(&lock);
        }
        r
    }

    /// transcode(project, reporter, title_ids, fast)
    pub fn transcode(&mut self, p: &mut Project, title_ids: Option<&[String]>, fast: bool) -> Result<Json> {
        unknown_title(p, title_ids)?;
        let store = self.encode_cache_dir(p);
        self.cache_job(&store, |b| {
            if p.disc.format == s("bluray") || p.disc.format == s("uhd") {
                return b.transcode_bluray(p, title_ids, fast);
            }
            b.transcode_inner(p, title_ids, fast)
        })
    }

    fn transcode_inner(&mut self, p: &mut Project, title_ids: Option<&[String]>, fast: bool) -> Result<Json> {
        self.call("tools.require", vec![("names", strs(&["ffmpeg".into(), "ffprobe".into()]))])?;
        self.step("probe", "Checking sources".into(), None)?;
        let (infos, plan) = self.inspect(p, true, false, false, false, None)?;
        let cache = self.encode_cache_dir(p);
        let per = plan.get("per_title").as_arr().cloned().unwrap_or_default();
        let title_bps: Vec<(String, Json)> = dedup(p.titles.iter().zip(per).map(|(t, v)| (t.id.clone(), v)).collect());
        let wanted: Vec<usize> =
            (0..p.titles.len()).filter(|&i| title_ids.is_none_or(|ids| ids.contains(&p.titles[i].id))).collect();
        unknown_title(p, title_ids)?;
        let todo = self.to_encode(p, &infos, &title_bps, fast, Some(&cache), Some(&wanted))?;
        let work: Vec<(String, Json)> = todo
            .iter()
            .map(|&i| (p.titles[i].id.clone(), get(pair(&infos, &p.titles[i].id).unwrap_or(&Json::Null), "duration").clone()))
            .collect();
        self.env.report("work", vec![s("encode"), Json::Obj(dedup(work))]);
        let sizes = self.title_bytes(p, &infos, &plan);
        let of = |i: &usize| pair(&sizes, &p.titles[*i].id).cloned().unwrap_or(Json::Int(0));
        let total = add_all(todo.iter().map(of), self.compensated());
        let most = todo.iter().map(of).fold(None, |m: Option<Json>, x| match m {
            Some(m) if !cmp_gt(&x, &m) => Some(m),
            _ => Some(x),
        });
        self.room_ahead(&cache, total, most.unwrap_or(int(0)))?;
        let mut done: Vec<(String, Json)> = vec![];
        let work = self.env.mkdtemp("oncemore-transcode-")?;
        self.env.sees(p, Some(&work), &plan.probes);
        let r = (|| -> Result<()> {
            pyos::makedirs(&join(&work, "logs"), false)?;
            for &i in &wanted {
                let t = p.titles[i].clone();
                let info = pair(&infos, &t.id).cloned().unwrap_or(Json::Null);
                let bps = pair(&title_bps, &t.id).cloned().unwrap_or(Json::Null);
                let key = self.title_cache_key(p, &t, &info, &bps, fast)?;
                let entry = join(&cache, &format!("{key}.mpg"));
                if pyos::isfile(&entry) {
                    self.job_use(&entry);
                    self.step("encode", format!("Title '{}' already transcoded", t.id), Some(&t.id))?;
                    json_set_pair(&mut done, &t.id, s("cached"));
                    continue;
                }
                let d = match info.get("duration") {
                    Some(d) => d.f(),
                    None => return raise("KeyError", "'duration'"),
                };
                self.step(
                    "encode",
                    format!("Transcoding title '{}' ({}s, {} Mbit/s)", t.id, fixed(d, 1), fixed(bps.f() / 1e6, 2)),
                    Some(&t.id),
                )?;
                let out = join(&work, &format!("{}.mpg", t.id));
                let picture = self.picture_key(p, &t, &info, &bps, fast)?;
                self.encode_or_mux(
                    "encode.encode_title",
                    vec![
                        ("title", s(&t.id)),
                        ("source", os_(&t.source)),
                        ("info", info.clone()),
                        ("bps", bps.clone()),
                        ("out", s(&out)),
                        ("two_pass", Json::Bool(!fast)),
                        ("frames", Json::Null),
                    ],
                    Some(&cache),
                    picture.as_deref(),
                )?;
                if t.audio_codec == s("lpcm") {
                    crate::lpcmfix::fix_file(&out, 2048 * 512)?;
                }
                self.check_end(&t, &info, &out)?;
                self.cache_put(Some(&cache), &key, &out)?;
                self.note_picture(&cache, picture.as_deref(), &key);
                pyos::remove(&out)?;
                json_set_pair(&mut done, &t.id, s("transcoded"));
            }
            Ok(())
        })();
        pyos::rmtree(&work);
        r?;
        Ok(obj(vec![("titles", Json::Obj(done)), ("cache", s(&cache))]))
    }

    /// bd_copy_reasons(project, title, info, angles)
    fn bd_copy_reasons(&mut self, p: &Project, t: &Title, info: &Json, angles: bool) -> Result<(Vec<String>, bool)> {
        let mut src = info.clone();
        let source = s(t.source.as_deref().unwrap_or(""));
        let (fnum, fden) = title_fps(t, p);
        let fps = Json::Arr(vec![int(fnum), int(fden)]);
        let gop = self.call("encode.longest_gop", vec![("path", source.clone())])?;
        set(&mut src, "gop", gop);
        if t.uhd.is_some() {
            let peak = self.call("uhd.peak", vec![("path", source.clone())])?;
            set(&mut src, "peak", peak);
            if let Some(why) = self.uhd_changed(t, info)? {
                set(&mut src, "changed", s(&why));
            }
        } else if get(&src, "codec") == &s("h264") {
            let f = self.call("bluray.coded_for_fields", vec![("path", source.clone())])?;
            set(&mut src, "fields", f);
            if get(&src, "fields") == &Json::Bool(false) {
                let h = self.call("bluray.headers_problem", vec![("path", source), ("fps", fps.clone())])?;
                set(&mut src, "headers", h);
            }
        }
        let whole = get(&src, "fields") == &Json::Bool(false) && !truthy(&src, "headers");
        let mut args = vec![("info", src), ("fps", fps)];
        if let Some(v) = &t.bd_video {
            args.push(("video", s(v)));
        }
        let why = self.call("bluray.copy_compliance", args)?;
        let mut why: Vec<String> = why.as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect();
        if !t.angles.is_empty() && angles {
            why.push("its angles need their key pictures in the same places".into());
        }
        why.extend(auto::also(t).into_iter().map(|(_, said)| said.to_string()));
        Ok((why, whole))
    }

    /// 2.0 reopen: whether a title is made of a disc's clips as they are; then they are kept in it, and its length and
    /// chapters are theirs. A title that is not says why, when its files came from a disc.
    #[allow(clippy::too_many_arguments)]
    fn settle_ready(&mut self, p: &mut Project, ti: usize, info: &mut Json, infos: &mut Vec<(String, Json)>, where_: &str,
                    warnings: &mut Vec<String>, codes: &mut Vec<(String, Json)>) -> Result<bool> {
        p.titles[ti].ready.clear();
        let t = p.titles[ti].clone();
        if t.transcode.truthy() && !t.auto {
            return Ok(false);
        }
        match crate::reopen::ready::pieces(p, &t)? {
            None => Ok(false),
            Some(Ok(pieces)) => {
                if t.auto {
                    // (it may turn out that there is no room for it: `unready`)
                    let own = vec![("duration", get(info, "duration").clone()), ("copied", Json::Bool(t.audio_passthrough))];
                    set(info, "encoded", obj(own));
                }
                set(info, "duration", Json::Float(crate::reopen::ready::measure(&pieces).0));
                json_set_pair(infos, &t.id, info.clone());
                let title = &mut p.titles[ti];
                title.ready = pieces;
                title.audio_passthrough = true;
                title.transcode = Json::Bool(false);
                Ok(true)
            }
            Some(Err(why)) => {
                let name = if t.name.truthy() { t.name.to_str() } else { t.id.clone() };
                // (one that is left to itself says so in the plan)
                for x in why.iter().filter(|_| !t.auto) {
                    let w = format!("{where_}: '{name}' is not used as it is: {}", get(x, "message").to_str());
                    let mut params = get(x, "params").clone();
                    set(&mut params, "title", s(&name));
                    codes.push((w.clone(), obj(vec![("code", get(x, "code").clone()), ("params", params)])));
                    warnings.push(w);
                }
                // (tracks that cannot all be copied are encoded)
                if t.audio_passthrough && t.clips.is_empty() {
                    let mut alike = true;
                    for tr in &t.audio_tracks {
                        let pr = self.probe(tr.source.as_deref().unwrap_or(""))?;
                        let a = pr.get("audio").and_then(Json::as_arr).and_then(|v| v.get(tr.stream.f() as usize)).cloned().unwrap_or(Json::Null);
                        alike &= get(&a, "codec") == &t.audio_codec && py_eq(get(&a, "rate"), &int(48000))
                            && (t.audio_codec == s("dts") || py_eq(get(&a, "channels"), &t.audio_channels));
                    }
                    if !alike {
                        p.titles[ti].audio_passthrough = false;
                        p.titles[ti].audio_codec = s("ac3");
                    }
                }
                Ok(false)
            }
        }
    }

    /// 2.0 reopen: the titles left to themselves that could go on as they are and have no room so: encoded, as any other
    fn unready(&mut self, p: &mut Project, infos: &mut [(String, Json)]) {
        for t in p.titles.iter_mut().filter(|t| t.auto) {
            let Some((_, info)) = infos.iter_mut().find(|(k, _)| *k == t.id) else { continue };
            let own = get(info, "encoded").clone();
            if let Json::Obj(o) = info {
                o.retain(|(k, _)| k != "encoded");
            }
            if own.truthy() && t.ready.is_empty() {
                set(info, "duration", get(&own, "duration").clone());
                t.audio_passthrough = truthy(&own, "copied");
            }
        }
    }

    /// 2.0 reopen: what the title's page says of such a title: {ready, copy, why, reasons, bps}; None for any other.
    fn ready_check(&mut self, p: &Project, id: &Json) -> Result<Option<Json>> {
        let Some(t) = p.titles.iter().find(|t| *id == s(&t.id)) else { return Ok(None) };
        if p.disc.format != s("bluray") {
            return Ok(None);
        }
        Ok(match crate::reopen::ready::pieces(p, t)? {
            Some(Ok(pieces)) => {
                Some(obj(vec![("ready", Json::Bool(true)), ("copy", Json::Bool(true)), ("why", Json::Arr(vec![])),
                              ("reasons", Json::Arr(vec![])), ("bps", int(crate::reopen::ready::bps(&pieces) as i64))]))
            }
            Some(Err(why)) if !t.clips.is_empty() || why.iter().any(|x| get(x, "code") != &s("ready_no_companion")) => {
                let words = why.iter().map(|x| get(x, "message").clone()).collect();
                Some(obj(vec![("ready", Json::Bool(false)), ("copy", Json::Bool(false)), ("why", Json::Arr(words)),
                              ("reasons", Json::Arr(why)), ("bps", Json::Null)]))
            }
            _ => None,
        })
    }

    /// copy_check(project, title_id). `auto` (§502): for every kind of disc, with the settings of the title that need an
    /// encode, and "code"
    pub fn copy_check(&mut self, p: &Project, id: &Json, auto: bool) -> Result<Json> {
        // (2.0 reopen: a title of a disc's own clips; not usable so, it may still be copied as any recording)
        if let Some(own) = self.ready_check(p, id)? {
            let mut said = if get(&own, "ready").truthy() { Json::Null } else { self.copy_check_file(p, id, auto)? };
            if !matches!(said, Json::Obj(_)) {
                return Ok(own);
            }
            set(&mut said, "ready", Json::Bool(false));
            set(&mut said, "reasons", get(&own, "reasons").clone());
            return Ok(said);
        }
        self.copy_check_file(p, id, auto)
    }

    fn copy_check_file(&mut self, p: &Project, id: &Json, auto: bool) -> Result<Json> {
        let Some(t) = p.titles.iter().find(|t| *id == s(&t.id)) else {
            return oncemore("OncemoreError", format!("no title {}", id.repr()), vec![]);
        };
        if auto {
            return self.auto_check(p, t);
        }
        if (p.disc.format != s("bluray") && p.disc.format != s("uhd")) || !t.clips.is_empty() || t.slideshow.is_some() {
            return Ok(Json::Null);
        }
        let info = self.probe(t.source.as_deref().unwrap_or(""))?;
        if !truthy(&info, "has_video") || !truthy(&info, "duration") {
            return Ok(Json::Null);
        }
        let mut t = Title { transcode: Json::Bool(false), ..t.clone() };
        t.video_mode = Some(encode::video_mode(&etitle(&t), &info, &edisc(&p.disc))?);
        if p.disc.uhd.is_some() {
            let mut own = p.clone();
            let Some(ti) = own.titles.iter().position(|x| x.id == t.id) else { return Ok(Json::Null) };
            self.uhd_picture(&mut own, ti, "", &mut vec![], &mut vec![], &mut vec![])?;
            (t.uhd, t.bd_video) = (own.titles[ti].uhd.clone(), own.titles[ti].bd_video.clone());
        }
        let why = self.bd_copy_reasons(p, &t, &info, true)?.0;
        Ok(obj(vec![
            ("copy", Json::Bool(why.is_empty())),
            ("why", Json::Arr(why.iter().map(|x| s(x)).collect())),
            ("bps", encode::source_video_bps(&info, true)?),
        ]))
    }

    /// What the page shows of the plan beside each title's status: the picture's rate, the most a scene may have where
    /// the whole disc is used (§501), and the titles set to `transcode: false` whose picture does go on as it is
    fn tell(&mut self, p: &Project, plan: &Plan) {
        let bd = p.disc.format == s("bluray");
        let kept = p.titles.iter().filter(|t| !t.auto && !t.transcode.truthy() && (t.bd_copy || !t.ready.is_empty() || !bd));
        let mut told = vec![("video_bps", plan.get("video_bps").clone()), ("as_it_is", Json::Arr(kept.map(|t| s(&t.id)).collect()))];
        for k in ["title_peak", "auto"] {
            if let Some(v) = plan.d.get(k) {
                told.push((k, v.clone()));
            }
        }
        self.told = obj(told);
    }

    pub fn told(&self) -> Json {
        self.told.clone()
    }

    /// encode_status(project, fast)
    pub fn encode_status(&mut self, p: &mut Project, fast: bool) -> Result<Json> {
        if p.disc.format == s("bluray") || p.disc.format == s("uhd") {
            return self.bd_status(p, fast, None);
        }
        let (infos, plan) = self.inspect(p, false, false, false, false, None)?;
        self.tell(p, &plan);
        let cache = self.encode_cache_dir(p);
        let per = plan.get("per_title").as_arr().cloned().unwrap_or_default();
        let mut out: Vec<(String, Json)> = vec![];
        for (t, vbps) in p.titles.clone().iter().zip(per) {
            let info = pair(&infos, &t.id).cloned().unwrap_or(Json::Null);
            if truthy(&info, "unrendered") {
                json_set_pair(&mut out, &t.id, Json::Bool(false));
                continue;
            }
            let key = self.title_cache_key(p, t, &info, &vbps, fast)?;
            json_set_pair(&mut out, &t.id, Json::Bool(pyos::isfile(&join(&cache, &format!("{key}.mpg")))));
        }
        Ok(Json::Obj(out))
    }
}

fn dedup(v: Vec<(String, Json)>) -> Vec<(String, Json)> {
    let mut out = vec![];
    for (k, x) in v {
        json_set_pair(&mut out, &k, x);
    }
    out
}

fn media_check_plain<T>(issues: Vec<Json>) -> Result<T> {
    err("ProjectError", "media check failed", vec![("issues", Json::Arr(issues))])
}

fn unknown_title(p: &Project, ids: Option<&[String]>) -> Result<()> {
    let mut unknown: Vec<&String> = ids.unwrap_or(&[]).iter().filter(|i| !p.titles.iter().any(|t| &t.id == *i)).collect();
    unknown.sort();
    if let Some(u) = unknown.first() {
        return err("OncemoreError", format!("no title {}", py::repr_str(u)), vec![]);
    }
    Ok(())
}

/// _layer_break_want(project): [titleset, number, chapter], or None
fn layer_break_want(p: &Project) -> Result<Option<Vec<Json>>> {
    let Some((tid, ch)) = &p.disc.layer_break else { return Ok(None) };
    let Some(t) = p.title(tid) else {
        return raise("AttributeError", "'NoneType' object has no attribute 'titleset'");
    };
    Ok(Some(vec![int(t.titleset), int(t.number), ch.clone()]))
}

/// menu_vob_fits(project, menu_files, transition_files)
fn menu_vob_fits(menu_files: &[(String, Json)], transitions: &[(String, Json)]) -> Result<()> {
    let mut paths: Vec<String> = vec![];
    for (_, f) in menu_files {
        match f {
            Json::Arr(a) => paths.extend(a.iter().map(Json::to_str)),
            v => paths.push(v.to_str()),
        }
    }
    paths.extend(transitions.iter().map(|(_, v)| v.to_str()));
    let mut size = 0i64;
    for p in &paths {
        if pyos::exists(p) {
            size += pyos::getsize(p)?;
        }
    }
    let limit = VOB_FILE_SECTORS * 2048;
    if size > limit {
        let mib = |x: i64| fixed(x as f64 / 1048576.0, 0);
        return err(
            "OncemoreError",
            format!("the menus and link transitions are {} MiB; a DVD keeps them in one file of at most {} MiB", mib(size), mib(limit)),
            vec![
                ("hint", s("Make the motion menus (a background video, or objects that come in) shorter, or give a long piece of music to a still menu.")),
                ("code", s("menus_too_big")),
                ("params", obj(vec![("mib", round_i(size as f64 / 1048576.0)), ("max", round_i(limit as f64 / 1048576.0))])),
            ],
        );
    }
    Ok(())
}

/// picture_count(mpg): the pictures of an encoded title's program stream
pub fn picture_count(mpg: &str) -> Result<i64> {
    // (mapped: a title is gigabytes, §505; what cannot be, as an empty file, is read)
    let data = match vtskit::mapped::Buffer::map(mpg) {
        Ok(m) => m,
        Err(_) => vtskit::mapped::Buffer::Mem(std::fs::read(mpg).or_else(|e| crate::lpcmfix::os_error(e, mpg))?),
    };
    match vtskit::ps::scan(data.base()) {
        Ok(st) => Ok(st.pictures.len() as i64),
        Err(e) => raise("VtsError", format!("{e:?}")),
    }
}

/// _ImageLock.__enter__: whether the mark is this build's
fn image_lock(path: &str, me: i64) -> Result<bool> {
    for _ in 0..2 {
        match std::fs::OpenOptions::new().write(true).create_new(true).open(path) {
            Ok(mut f) => {
                use std::io::Write;
                let _ = f.write_all(me.to_string().as_bytes());
                return Ok(true);
            }
            Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {
                let pid = std::fs::read_to_string(path).ok().and_then(|t| {
                    let t = t.trim();
                    if t.is_empty() {
                        Some(0)
                    } else {
                        t.parse::<i64>().ok()
                    }
                });
                let pid = pid.unwrap_or(0);
                if pid != 0 && pid != me && pid_alive(pid, me) {
                    let b = basename(path);
                    let name = b[1..b.len() - ".oncemore-lock".len()].to_string();
                    return err(
                        "OncemoreError",
                        format!("{name} is being built already (another window or command line)"),
                        vec![("code", s("image_busy")), ("params", obj(vec![("name", Json::Str(name))]))],
                    );
                }
                let _ = std::fs::remove_file(path);
            }
            Err(_) => return Ok(false),
        }
    }
    Ok(false)
}

/// How many sectors a dual-layer DVD's files start later, so that the layer break falls on the start of a chapter
/// (`want`: the one asked for, else the best): 0 for a single-layer disc or when no chapter can be one.
pub fn layer_break_shift_of(udf: &dyn discimage::Udf, disc_dir: &str, want: Option<&[Json]>) -> Result<i64> {
    let plan = discimage::plan_dvd(udf, disc_dir)?;
    let total = get(&plan, "total").f() as i64;
    if !crate::layerbreak::needed(total) {
        return Ok(0);
    }
    let found = crate::layerbreak::chapters(&crate::layerbreak::read_folder(&join(disc_dir, "VIDEO_TS"))?)?;
    let base = get(&plan, "video_ts").f() as i64;
    let list: Vec<Vec<Json>> = found.iter().map(|[v, t, c, sec]| vec![int(*v), int(*t), int(*c), int(base + sec)]).collect();
    match crate::layerbreak::pick(&list, total, want, true) {
        Ok((_, _, shift)) => Ok(shift),
        Err(e) if e.message.contains("\0\0") => Ok(0),
        Err(e) => Err(e),
    }
}
