//! oncemore.encode: ffmpeg/ffprobe: probing, geometry, bitrate planning and
//! MPEG-2 encoding (DECISIONS §413). The programs are run through tools'
//! Host, so a parity host records each command line and gives back what
//! the case says the program did.
//!
//! A probe's result (Python's dict) is a Json object here; its two
//! Fractions (sar, fps) are `{"$frac": [n, d]}`, as the parity driver
//! writes Python's.

use crate::captions::{self, Dvdcc};
use crate::clips::FILM_FPS;
use crate::errors::{oncemore, raise, PyErr, Result};
use crate::json::{self, Json};
use crate::look::{Look, PIX};
use crate::project::{self, Shown};
use crate::py;
use crate::pypath;
use crate::pyos;
use crate::settings;
use crate::soundmix;
use crate::titleoverlay::{self, EOverlay, TitleOverlay};
use crate::tools::{self, Io, Spawn, Tools};
use crate::unicode;

pub const MAX_VIDEO_BPS: i64 = 8_000_000;
pub const MAX_TOTAL_BPS: i64 = 9_800_000;
pub const MAX_VIDEO_PEAK_BPS: i64 = 9_000_000;
pub const MIN_VIDEO_BPS: i64 = 1_000_000;
pub const LOW_QUALITY_BPS: i64 = 3_000_000;
pub const WATCHABLE_BPS: i64 = 4_500_000;
pub const MUX_OVERHEAD: f64 = 0.03;
pub const DISC_SAFETY: f64 = 0.02;
pub const IFO_RESERVE: i64 = 4 * 1024 * 1024;
pub const MENU_VIDEO_BPS: i64 = 4_000_000;
pub const MOTION_MENU_VIDEO_BPS: i64 = 6_000_000;
pub const MENU_AUDIO_BPS: i64 = 192_000;
pub const RAW_VIDEO: [&str; 5] = ["mpegvideo", "mpeg1video", "h264", "hevc", "m4v"];
pub const STALL_SECONDS: i64 = 300;
pub const LPCM_FRAME_FILTER: &str =
    "aresample=48000,aformat=sample_fmts=s16:channel_layouts=stereo,asetnsamples=n=80:p=0";
pub const DEFAULT_DITHER: &str = "triangular";
pub const DTS_CORE: [&str; 2] = ["-bsf:a", "dca_core"];
pub const LOUDNESS_TP: f64 = -1.5;
pub const LOUDNESS_LRA: i64 = 20;
pub const LIMIT_DB_DEFAULT: f64 = -2.0;
pub const DVD_MAX_VIDEO_BPS: i64 = 9_800_000;
pub const DVD_MAX_MUX_BPS: i64 = 10_080_000;
pub const DEVNULL: &str = "/dev/null";

// -- what encode is given -----------------------------------------------------

/// A clip of a title (project.Clip).
#[derive(Clone, Debug)]
pub struct EClip {
    pub source: String,
    pub start: f64,
    pub duration: Option<f64>,
    pub hold: Option<f64>,
    pub fit: Option<String>,
    pub transition: String,
    pub transition_duration: f64,
    /// its own over its title's (2.0, §492)
    pub look: Look,
}

impl EClip {
    pub fn still(&self) -> bool {
        self.hold.is_some()
    }
}

/// The parts of a project.Title encode reads.
#[derive(Clone, Debug)]
pub struct ETitle {
    pub id: String,
    pub source: String,
    pub chapters: Vec<Json>,
    pub audio_codec: String,
    pub audio_bitrate: Json,
    pub audio_channels: i64,
    /// (source, stream) of each sound track
    pub audio_tracks: Vec<(String, i64)>,
    pub audio_passthrough: bool,
    pub scan: Option<String>,
    pub transcode: bool,
    pub picture: Option<String>,
    pub clips: Vec<EClip>,
    pub video_mode: Option<String>,
    pub captions: Option<String>,
    pub captions_offset: Json,
    pub buttons: Vec<Shown>,
    pub fit: String,
    pub background_color: Option<String>,
    pub audio_delay: Json,
    pub audio_gain: Json,
    pub loudness: Option<Json>,
    pub tone_map: bool,
    pub lpcm_bits: Json,
    pub dither: Option<String>,
    pub lpcm_depth: i64,
    pub lpcm_dither: Option<String>,
    /// the look of a title of one recording (2.0, §492)
    pub look: Look,
    // what 2.0 added (soundmix.rs)
    /// music, a voice, less noise: None for a title without them
    pub mix: Option<soundmix::Mix>,
    pub fade: soundmix::Fade,
    /// the title's length, which the mix and the fades go by (set by what encodes)
    pub length: f64,
    /// what is made begins here (the preview; 0 for a disc)
    pub from: f64,
    /// its loudness is being measured: as it is before the loudness is set
    pub measuring: bool,
    /// text and pictures over it, drawn when it is encoded (2.0, §492)
    pub overlays: Vec<TitleOverlay>,
}

fn opt_str(v: Option<&Json>) -> Option<String> {
    v.and_then(|x| x.as_str()).map(str::to_string)
}

fn opt_f(v: Option<&Json>) -> Option<f64> {
    v.filter(|x| !matches!(x, Json::Null)).map(|x| x.f())
}

impl ETitle {
    /// A title from its fields as JSON (project.Title's names; what is
    /// left out has the dataclass's default).
    pub fn from_json(v: &Json) -> ETitle {
        let s = |k: &str, d: &str| opt_str(v.get(k)).unwrap_or_else(|| d.to_string());
        let b = |k: &str, d: bool| v.get(k).map_or(d, |x| x.truthy());
        let clips = v.get("clips").and_then(|c| c.as_arr()).cloned().unwrap_or_default();
        let tracks = v.get("audio_tracks").and_then(|c| c.as_arr()).cloned().unwrap_or_default();
        let buttons = v.get("buttons").and_then(|c| c.as_arr()).cloned().unwrap_or_default();
        ETitle {
            id: s("id", ""),
            source: s("source", ""),
            chapters: v.get("chapters").and_then(|c| c.as_arr()).cloned().unwrap_or_default(),
            audio_codec: s("audio_codec", "ac3"),
            audio_bitrate: v.get("audio_bitrate").cloned().unwrap_or(Json::Int(192_000)),
            audio_channels: v.get("audio_channels").map_or(2, |x| x.f() as i64),
            audio_tracks: tracks
                .iter()
                .map(|t| (opt_str(t.get("source")).unwrap_or_default(), t.get("stream").map_or(0, |x| x.f() as i64)))
                .collect(),
            audio_passthrough: b("audio_passthrough", false),
            scan: v.get("scan").map_or(Some("auto".into()), |x| x.as_str().map(str::to_string)),
            transcode: b("transcode", true),
            picture: opt_str(v.get("picture")),
            clips: clips
                .iter()
                .map(|c| EClip {
                    source: opt_str(c.get("source")).unwrap_or_default(),
                    start: c.get("start").map_or(0.0, |x| x.f()),
                    duration: opt_f(c.get("duration")),
                    hold: opt_f(c.get("hold")),
                    fit: opt_str(c.get("fit")),
                    transition: opt_str(c.get("transition")).unwrap_or_else(|| "cut".into()),
                    transition_duration: c.get("transition_duration").map_or(0.5, |x| x.f()),
                    look: Look::from_json(c.get("look")),
                })
                .collect(),
            video_mode: opt_str(v.get("video_mode")),
            captions: opt_str(v.get("captions")),
            captions_offset: v.get("captions_offset").cloned().unwrap_or(Json::Float(0.0)),
            buttons: buttons
                .iter()
                .map(|x| Shown { start: x.get("start").map_or(0.0, |s| s.f()), end: opt_f(x.get("end")) })
                .collect(),
            fit: s("fit", "fit"),
            background_color: opt_str(v.get("background_color")),
            audio_delay: v.get("audio_delay").cloned().unwrap_or(Json::Int(0)),
            audio_gain: v.get("audio_gain").cloned().unwrap_or(Json::Float(0.0)),
            loudness: v.get("loudness").filter(|x| !matches!(x, Json::Null)).cloned(),
            tone_map: b("tone_map", true),
            lpcm_bits: v.get("lpcm_bits").cloned().unwrap_or(Json::str("auto")),
            dither: opt_str(v.get("dither")),
            lpcm_depth: v.get("lpcm_depth").map_or(16, |x| x.f() as i64),
            lpcm_dither: opt_str(v.get("lpcm_dither")),
            look: Look::from_json(v.get("look")),
            mix: soundmix::Mix::read(v.get("mix")),
            fade: soundmix::Fade::read(v.get("fade")),
            length: 0.0,
            from: 0.0,
            measuring: false,
            overlays: vec![],
        }
    }

    /// The title, its length known (a file that says none: 0, which fades and mixes nothing)
    pub fn of_length(&self, seconds: f64) -> ETitle {
        ETitle { length: if seconds.is_finite() { seconds } else { 0.0 }, ..self.clone() }
    }

    /// Whether anything is mixed into it or done to its own sound before the loudness
    pub fn mixes(&self) -> bool {
        self.mix.as_ref().is_some_and(|m| m.wanted())
    }

    pub fn track_bps(&self) -> i64 {
        if self.audio_codec == "lpcm" {
            96_000 * self.lpcm_depth
        } else {
            self.audio_bitrate.f() as i64
        }
    }

    pub fn audio_bps(&self) -> i64 {
        self.track_bps() * (self.audio_tracks.len().max(1) as i64)
    }

    fn gain(&self) -> f64 {
        self.audio_gain.f()
    }
}

/// The parts of a project.Disc encode reads (`matrix`: the title's colour
/// matrix when it is given one, else BT.601).
#[derive(Clone, Debug)]
pub struct EDisc {
    pub standard: String,
    pub width: i64,
    pub height: i64,
    pub fps: (i64, i64),
    pub dar: f64,
    pub aspect: String,
    pub matrix: Option<String>,
    // 2.0 uhd
    /// the range a 4K disc's picture has, in 10 bits; None: 8 bits, SDR
    pub range: Option<crate::uhd::Range>,
}

impl EDisc {
    /// The pixels its picture is made in
    pub fn pix(&self) -> &'static str {
        if self.range.is_some() { crate::uhd::PIX10 } else { PIX }
    }

    pub fn from_json(v: &Json) -> EDisc {
        let fps = v.get("fps").and_then(|f| f.as_arr()).cloned().unwrap_or_default();
        EDisc {
            standard: opt_str(v.get("standard")).unwrap_or_default(),
            width: v.get("width").map_or(720, |x| x.f() as i64),
            height: v.get("height").map_or(480, |x| x.f() as i64),
            fps: (fps.first().map_or(30000, |x| x.f() as i64), fps.get(1).map_or(1001, |x| x.f() as i64)),
            dar: v.get("dar").map_or(4.0 / 3.0, |x| x.f()),
            aspect: opt_str(v.get("aspect")).unwrap_or_else(|| "4:3".into()),
            matrix: opt_str(v.get("matrix")),
            range: None,
        }
    }

    fn fps_json(&self) -> [Json; 2] {
        [Json::Int(self.fps.0), Json::Int(self.fps.1)]
    }
}

/// title_fps(title, disc)
pub fn title_fps(title: &ETitle, disc: &EDisc) -> (i64, i64) {
    if title.video_mode.as_deref() == Some("pulldown") {
        FILM_FPS
    } else {
        disc.fps
    }
}

// -- Python's numbers ------------------------------------------------------------

fn gcd(a: i64, b: i64) -> i64 {
    let (mut a, mut b) = (a.abs(), b.abs());
    while b != 0 {
        (a, b) = (b, a % b);
    }
    a
}

/// Fraction(n, d) as JSON
pub fn frac(n: i64, d: i64) -> Json {
    let g = gcd(n, d).max(1);
    let (mut n, mut d) = (n / g, d / g);
    if d < 0 {
        n = -n;
        d = -d;
    }
    Json::Obj(vec![("$frac".into(), Json::Arr(vec![Json::Int(n), Json::Int(d)]))])
}

/// (n, d) of a Fraction
pub fn frac_parts(v: &Json) -> Option<(i64, i64)> {
    let a = v.get("$frac")?.as_arr()?;
    Some((a[0].f() as i64, a[1].f() as i64))
}

/// float(v) of a number, a Fraction among them
pub fn fl(v: &Json) -> Result<f64> {
    match frac_parts(v) {
        Some((n, d)) => Ok(n as f64 / d as f64),
        None => py::float_call(v),
    }
}

/// float(v or 0)
fn fl_or0(v: Option<&Json>) -> Result<f64> {
    match v {
        Some(x) if x.truthy() => fl(x),
        _ => Ok(0.0),
    }
}

/// int(v) of a value json.load makes
pub fn py_int(v: &Json) -> Result<Json> {
    match v {
        Json::Str(s) => py::int_of(s),
        Json::Bool(b) => Ok(Json::Int(*b as i64)),
        Json::Int(_) | Json::Big(_) => Ok(v.clone()),
        Json::Float(x) => {
            if x.is_nan() {
                raise("ValueError", "cannot convert float NaN to integer")
            } else if x.is_infinite() {
                raise("OverflowError", "cannot convert float infinity to integer")
            } else {
                py::float_to_int(x.trunc())
            }
        }
        other => raise(
            "TypeError",
            format!(
                "int() argument must be a string, a bytes-like object or a real number, not '{}'",
                other.class()
            ),
        ),
    }
}

/// int(d.get(k, 0) or 0)
fn int0(d: &Json, k: &str) -> Result<Json> {
    match d.get(k) {
        Some(v) if v.truthy() => py_int(v),
        _ => Ok(Json::Int(0)),
    }
}

fn i(v: &Json) -> i64 {
    match v {
        Json::Int(x) => *x,
        other => other.f() as i64,
    }
}

fn get<'a>(d: &'a Json, k: &str) -> &'a Json {
    static NULL: Json = Json::Null;
    d.get(k).unwrap_or(&NULL)
}

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|s| s.to_string()).collect()
}

fn key_error<T>(k: &str) -> Result<T> {
    raise("KeyError", py::repr_str(k))
}

/// f"{x:.Nf}"
fn fx(x: f64, n: usize) -> String {
    py::fixed(x, n)
}

/// Python's float % 360
fn mod360(x: f64) -> f64 {
    let mut r = x % 360.0;
    if r != 0.0 && r < 0.0 {
        r += 360.0;
    } else if r == 0.0 {
        r = 0.0;
    }
    r
}

/// (rc, stdout) of subprocess.run(cmd, capture_output=True, text=True,
/// timeout=t); None when it timed out
pub(crate) fn run_text(t: &mut Tools, cmd: &[String], timeout: i64) -> Result<Option<(i64, String, String)>> {
    match tools::capture(t.host, cmd, true, Some(Json::Int(timeout))) {
        Ok((rc, out, err)) => Ok(Some((
            rc,
            String::from_utf8_lossy(&out).replace("\r\n", "\n").replace('\r', "\n"),
            String::from_utf8_lossy(&err).replace("\r\n", "\n").replace('\r', "\n"),
        ))),
        Err(e) if e.kind == "TimeoutExpired" => Ok(None),
        Err(e) => Err(e),
    }
}

pub(crate) fn program(t: &mut Tools, name: &str) -> Result<String> {
    match t.find(name) {
        Some(p) => Ok(p),
        None => raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType"),
    }
}

/// json.loads(text) with Python's error
fn loads(t: &Tools, text: &str) -> Result<Json> {
    match crate::pyjson::loads(text, t.host.py313())? {
        Ok(v) => Ok(v),
        Err(f) => match f.located(text) {
            Ok((msg, line, col)) => {
                let pos = match f {
                    crate::pyjson::Fail::Decode(_, p) => p,
                    _ => 0,
                };
                raise("JSONDecodeError", format!("{msg}: line {line} column {col} (char {pos})"))
            }
            Err(m) => raise("ValueError", m),
        },
    }
}

fn attr_get<'a>(v: &'a Json, k: &str) -> Result<Option<&'a Json>> {
    match v {
        Json::Obj(_) => Ok(v.get(k)),
        other => raise("AttributeError", format!("'{}' object has no attribute 'get'", other.class())),
    }
}

// -- the caches ------------------------------------------------------------------

/// encode's per-process caches (_LOUDNESS and _RATES).
#[derive(Default)]
pub struct Caches {
    loudness: Vec<(String, Option<Json>)>,
    rates: Vec<(String, Option<(i64, i64)>)>,
    /// the folder where what is found of sounds is kept (soundmix.rs); None: not kept
    pub sound: Option<String>,
    /// the lengths of songs and voices
    pub lengths: Vec<(String, f64)>,
    /// a loudness that is not known yet is not measured now, only noted in `missed` (the preview)
    pub only_known: bool,
    pub missed: bool,
}

/// tools, dvdcc (for the captions) and encode's caches.
pub struct Encoder<'a, 'h> {
    pub t: &'a mut Tools<'h>,
    pub cc: &'a mut dyn Dvdcc,
    pub caches: &'a mut Caches,
    /// 2.0 picture: where drawn texts and pictures are kept (None: only
    /// for this encode), those of the title being encoded, and the ones no
    /// part of which is on the disc's frame
    pub drawn: Option<String>,
    pub over: Vec<EOverlay>,
    pub outside: Vec<String>,
    /// 2.0 sound: the title encoded before, of which the sound alone changed (its picture is used again)
    pub picture: Option<String>,
}

/// What ffmpeg's output passes through on its way to its file
/// (run_ffmpeg's `through`).
pub type Through<'f> = &'f mut (dyn FnMut(&mut dyn std::io::Read, &mut dyn std::io::Write) -> Result<()> + Send);

pub fn mtime_ns(p: &str) -> i128 {
    std::fs::metadata(p)
        .ok()
        .and_then(|m| m.modified().ok())
        .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
        .map_or(0, |d| d.as_nanos() as i128)
}

// -- probing ---------------------------------------------------------------------

/// _float(s): float(s) when it is above 0, else None
pub fn float_pos(s: Option<&Json>) -> Result<Option<f64>> {
    let Some(s) = s else { return Ok(None) };
    match py::float_call(s) {
        Ok(f) => Ok((f > 0.0).then_some(f)),
        Err(e) if e.kind == "TypeError" || e.kind == "ValueError" => Ok(None),
        Err(e) => Err(e),
    }
}

/// _ratio(s): "a:b" or "a/b" as a Fraction, None for none or a zero
pub fn ratio(s: Option<&Json>) -> Result<Option<(i64, i64)>> {
    let Some(s) = s.filter(|s| s.truthy()) else { return Ok(None) };
    let Json::Str(s) = s else {
        return raise("TypeError", format!("argument of type '{}' is not iterable", s.class()));
    };
    if ["N/A", "0:1", "0/0", "0/1"].contains(&s.as_str()) {
        return Ok(None);
    }
    let sep = if s.contains(':') { ':' } else { '/' };
    let parts: Vec<&str> = s.split(sep).collect();
    if parts.len() != 2 {
        return if parts.len() > 2 {
            raise("ValueError", "too many values to unpack (expected 2)")
        } else {
            raise("ValueError", "not enough values to unpack (expected 2, got 1)")
        };
    }
    let num = |t: &str| -> Option<i64> { py::int_text(t).ok().and_then(|x| x.parse::<i64>().ok()) };
    let Some(b) = num(parts[1]) else { return Ok(None) };
    if b == 0 {
        return Ok(None);
    }
    let Some(a) = num(parts[0]) else { return Ok(None) };
    if a == 0 {
        return Ok(None);
    }
    let g = gcd(a, b).max(1);
    let (mut a, mut b) = (a / g, b / g);
    if b < 0 {
        a = -a;
        b = -b;
    }
    Ok(Some((a, b)))
}

pub const HDR_TRANSFERS: [(&str, &str); 2] = [("smpte2084", "pq"), ("arib-std-b67", "hlg")];
pub const HDR_SIDE_DATA: [&str; 2] = ["Mastering display metadata", "Content light level metadata"];

fn hdr_of(trc: &Json) -> Option<&'static str> {
    let t = trc.as_str()?;
    HDR_TRANSFERS.iter().find(|(k, _)| *k == t).map(|(_, v)| *v)
}

fn side_types(list: Option<&Json>, into: &mut Vec<Json>) -> Result<()> {
    if let Some(l) = list.filter(|l| l.truthy()) {
        for sd in l.as_arr().cloned().unwrap_or_default() {
            let v = attr_get(&sd, "side_data_type")?.cloned().unwrap_or(Json::Null);
            if !into.iter().any(|x| json::py_eq(x, &v)) {
                into.push(v);
            }
        }
    }
    Ok(())
}

/// _rotation(stream)
pub fn rotation(stream: &Json) -> Result<i64> {
    let mut turn: Option<f64> = None;
    if let Some(l) = stream.get("side_data_list").filter(|l| l.truthy()) {
        for sd in l.as_arr().cloned().unwrap_or_default() {
            if let Some(r) = sd.get("rotation") {
                match py::float_call(r) {
                    Ok(f) => turn = Some(-f),
                    Err(e) if e.kind == "TypeError" || e.kind == "ValueError" => {}
                    Err(e) => return Err(e),
                }
            }
        }
    }
    let turn = match turn {
        Some(t) => t,
        None => {
            let tags = stream.get("tags").filter(|t| t.truthy()).cloned().unwrap_or(Json::Obj(vec![]));
            let rot = attr_get(&tags, "rotate")?.cloned().unwrap_or(Json::Null);
            match py::float_call(&rot) {
                Ok(f) => f,
                Err(e) if e.kind == "TypeError" || e.kind == "ValueError" => return Ok(0),
                Err(e) => return Err(e),
            }
        }
    };
    let turn = mod360(turn);
    Ok([90, 180, 270].into_iter().find(|q| (turn - *q as f64).abs() < 1.0).unwrap_or(0))
}

/// _chapters(info)
pub fn chapters_of(info: &Json) -> Result<Json> {
    let mut out: Vec<(f64, Json)> = vec![];
    for c in info.get("chapters").and_then(|c| c.as_arr()).cloned().unwrap_or_default() {
        let st = attr_get(&c, "start_time")?.cloned().unwrap_or(Json::Null);
        let t = match py::float_call(&st) {
            Ok(t) => t,
            Err(e) if e.kind == "TypeError" || e.kind == "ValueError" => continue,
            Err(e) => return Err(e),
        };
        if t >= 0.0 {
            let tags = c.get("tags").filter(|t| t.truthy()).cloned().unwrap_or(Json::Obj(vec![]));
            let name = attr_get(&tags, "title")?.cloned().unwrap_or(Json::str(""));
            out.push((py::round_to(t, 6), name));
        }
    }
    out.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
    Ok(Json::Arr(
        out.into_iter()
            .map(|(t, n)| Json::Obj(vec![("time".into(), Json::Float(t)), ("name".into(), n)]))
            .collect(),
    ))
}

impl<'a, 'h> Encoder<'a, 'h> {
    pub fn new(t: &'a mut Tools<'h>, cc: &'a mut dyn Dvdcc, caches: &'a mut Caches) -> Self {
        Encoder { t, cc, caches, drawn: None, over: vec![], outside: vec![], picture: None }
    }

    /// Before a title is encoded: what is laid over it, drawn for `disc`
    pub fn overlays(&mut self, title: &ETitle, disc: &EDisc, work: &str) -> Result<()> {
        let (over, outside) = titleoverlay::ready(self.t, &title.overlays, disc, work, self.drawn.as_deref())?;
        self.over = over;
        self.outside.extend(outside);
        Ok(())
    }

    /// probe(path): the first video and audio stream of a file
    pub fn probe(&mut self, path: &str) -> Result<Json> {
        self.t.require(&["ffprobe"], false, false, "auto")?;
        let mut cmd = vec![program(self.t, "ffprobe")?];
        cmd.extend(strs(&["-v", "error", "-print_format", "json", "-show_format", "-show_streams", "-show_chapters", path]));
        let Some((rc, out, err)) = run_text(self.t, &cmd, 120)? else {
            return oncemore("ToolFailedError", format!("ffprobe timed out on {path}"), vec![]);
        };
        if rc != 0 {
            return oncemore(
                "ToolFailedError",
                format!("ffprobe cannot read {path}"),
                vec![
                    ("details", Json::Obj(vec![("output".into(), Json::Str(tools::tail(&err, 25)))])),
                    ("code", Json::str("cannot_read")),
                    ("params", Json::Obj(vec![("file".into(), Json::Str(pypath::basename(path)))])),
                ],
            );
        }
        let info = loads(self.t, if out.is_empty() { "{}" } else { &out })?;
        let streams = attr_get(&info, "streams")?.cloned().unwrap_or(Json::Arr(vec![]));
        let streams = streams.as_arr().cloned().unwrap_or_default();
        let kind = |s: &Json, k: &str| -> bool { s.get("codec_type").and_then(|c| c.as_str()) == Some(k) };
        let mut v: Option<Json> = None;
        for s in &streams {
            if kind(s, "video") {
                let disp = s.get("disposition").cloned().unwrap_or(Json::Obj(vec![]));
                if !attr_get(&disp, "attached_pic")?.is_some_and(|x| x.truthy()) {
                    v = Some(s.clone());
                    break;
                }
            }
        }
        let a = streams.iter().find(|s| kind(s, "audio")).cloned();
        let fmt = attr_get(&info, "format")?.cloned().unwrap_or(Json::Obj(vec![]));
        let mut audio = vec![];
        for s in streams.iter().filter(|s| kind(s, "audio")) {
            let (rate, channels, bit_rate) = (int0(s, "sample_rate")?, int0(s, "channels")?, int0(s, "bit_rate")?);
            let bits = int0(s, "bits_per_raw_sample")?;
            let bits = if bits.truthy() { bits } else { int0(s, "bits_per_sample")? };
            let tags = s.get("tags").filter(|t| t.truthy()).cloned().unwrap_or(Json::Obj(vec![]));
            let lang = attr_get(&tags, "language")?.cloned().unwrap_or(Json::Null);
            audio.push(Json::Obj(vec![
                ("codec".into(), get(s, "codec_name").clone()),
                ("rate".into(), rate),
                ("channels".into(), channels),
                ("bit_rate".into(), bit_rate),
                ("profile".into(), get(s, "profile").clone()),
                ("sample_fmt".into(), get(s, "sample_fmt").clone()),
                ("bits".into(), bits),
                ("lang".into(), lang),
            ]));
        }
        if !crate::contract::as_1_6() {
            noted_rates(&streams, int0(&fmt, "bit_rate")?.f(), &mut audio);
        }
        let duration = match float_pos(fmt.get("duration"))? {
            Some(d) => Some(d),
            None => match &v {
                Some(v) => float_pos(v.get("duration"))?,
                None => None,
            },
        };
        let mut out: Vec<(String, Json)> = vec![
            ("path".into(), Json::str(path)),
            ("has_video".into(), Json::Bool(v.is_some())),
            ("has_audio".into(), Json::Bool(a.is_some())),
            ("audio_streams".into(), Json::Int(audio.len() as i64)),
            ("audio".into(), Json::Arr(audio)),
            ("duration".into(), duration.map_or(Json::Null, Json::Float)),
            ("bit_rate".into(), int0(&fmt, "bit_rate")?),
            ("format".into(), get(&fmt, "format_name").clone()),
            ("chapters".into(), chapters_of(&info)?),
        ];
        if !crate::contract::as_1_6() {
            if let (Some(v), Some(a)) = (&v, &a) {
                // (one of them begins later than the file by more than half a picture: [the picture, the sound]; §559)
                let at = |x: &Json| x.get("start_time").and_then(|t| t.as_str()?.parse::<f64>().ok());
                if let (Some(v), Some(a)) = (at(v), at(a)) {
                    let first = at(&fmt).unwrap_or(v.min(a));
                    let (v, a) = (py::round_to((v - first).max(0.0), 6), py::round_to((a - first).max(0.0), 6));
                    if v.max(a) > 0.02 {
                        out.push(("starts".into(), Json::Arr(vec![Json::Float(v), Json::Float(a)])));
                    }
                }
            }
        }
        if let Some(v) = &v {
            let sar = ratio(v.get("sample_aspect_ratio"))?.unwrap_or((1, 1));
            let width = py_int(v.get("width").map_or_else(|| key_error("width"), Ok)?)?;
            let height = py_int(v.get("height").map_or_else(|| key_error("height"), Ok)?)?;
            let raw = fmt.get("format_name").and_then(|f| f.as_str()).is_some_and(|f| RAW_VIDEO.contains(&f));
            let mut fps = if raw { ratio(v.get("r_frame_rate"))? } else { None };
            if fps.is_none() {
                fps = ratio(v.get("avg_frame_rate"))?;
            }
            if fps.is_none() {
                fps = ratio(v.get("r_frame_rate"))?;
            }
            let fo = get(v, "field_order").clone();
            let interlaced = fo.as_str().is_some_and(|f| ["tt", "bb", "tb", "bt"].contains(&f));
            for (k, val) in [
                ("width", width.clone()),
                ("height", height.clone()),
                ("sar", frac(sar.0, sar.1)),
                ("fps", fps.map_or(Json::Null, |(n, d)| frac(n, d))),
                ("codec", get(v, "codec_name").clone()),
                ("pix_fmt", get(v, "pix_fmt").clone()),
                ("video_bit_rate", int0(v, "bit_rate")?),
                ("profile", get(v, "profile").clone()),
                ("level", int0(v, "level")?),
                ("interlaced", Json::Bool(interlaced)),
                ("field_order", fo),
            ] {
                json::set(&mut out, k, val);
            }
            let hdr = self.hdr(path, v)?;
            json::set(&mut out, "hdr", hdr.map_or(Json::Null, Json::str));
            if hdr.is_some() && v.get("color_range").and_then(|c| c.as_str()) == Some("pc") {
                json::set(&mut out, "hdr_full", Json::Bool(true));
            }
            if hdr.is_none() && !crate::contract::as_1_6() && untagged_hd(path, v, width.f(), height.f()) {
                json::set(&mut out, "untagged_hd", Json::Bool(true));
            }
            let turn = rotation(v)?;
            if turn != 0 {
                json::set(&mut out, "rotation", Json::Int(turn));
                if turn == 90 || turn == 270 {
                    json::set(&mut out, "width", height);
                    json::set(&mut out, "height", width);
                    json::set(&mut out, "sar", frac(sar.1, sar.0));
                }
            }
        }
        if let Some(a) = &a {
            json::set(&mut out, "audio_codec", get(a, "codec_name").clone());
            json::set(&mut out, "audio_rate", int0(a, "sample_rate")?);
            json::set(&mut out, "audio_channels", int0(a, "channels")?);
        }
        if duration.is_none() && (v.is_some() || a.is_some()) {
            let d = self.stream_length(path, if v.is_some() { "v:0" } else { "a:0" })?;
            json::set(&mut out, "duration", d.map_or(Json::Null, Json::Float));
        }
        Ok(Json::Obj(out))
    }

    /// _hdr(path, stream): "pq", "hlg" or None
    pub fn hdr(&mut self, path: &str, stream: &Json) -> Result<Option<&'static str>> {
        let trc = get(stream, "color_transfer").clone();
        if let Some(h) = hdr_of(&trc) {
            return Ok(Some(h));
        }
        if !matches!(&trc, Json::Null) && !matches!(trc.as_str(), Some("" | "unknown" | "reserved")) {
            return Ok(None);
        }
        let pix = stream.get("pix_fmt").filter(|p| p.truthy()).and_then(|p| p.as_str()).unwrap_or("").to_string();
        let deep = pix.contains("p10") || pix.contains("p12");
        if !(deep || stream.get("color_primaries").and_then(|c| c.as_str()) == Some("bt2020")) {
            return Ok(None);
        }
        let mut side: Vec<Json> = vec![];
        side_types(stream.get("side_data_list"), &mut side)?;
        let index = stream.get("index").cloned().unwrap_or(Json::Int(0)).to_str();
        let mut cmd = vec![program(self.t, "ffprobe")?];
        cmd.extend(strs(&[
            "-v",
            "error",
            "-select_streams",
            &index,
            "-read_intervals",
            "%+#1",
            "-show_entries",
            "frame=color_transfer:frame_side_data=side_data_type",
            "-of",
            "json",
            path,
        ]));
        let frames = match run_text(self.t, &cmd, 60)? {
            None => vec![],
            Some((_, out, _)) => {
                match crate::pyjson::loads(if out.is_empty() { "{}" } else { &out }, self.t.host.py313())? {
                    Err(_) => vec![],
                    Ok(v) => {
                        let f = attr_get(&v, "frames")?.cloned().unwrap_or(Json::Null);
                        if f.truthy() {
                            f.as_arr().cloned().unwrap_or_default()
                        } else {
                            vec![]
                        }
                    }
                }
            }
        };
        if let Some(f) = frames.first() {
            if let Some(h) = hdr_of(&attr_get(f, "color_transfer")?.cloned().unwrap_or(Json::Null)) {
                return Ok(Some(h));
            }
            side_types(f.get("side_data_list"), &mut side)?;
        }
        Ok(side.iter().any(|s| s.as_str().is_some_and(|s| HDR_SIDE_DATA.contains(&s))).then_some("pq"))
    }

    /// _stream_length(path, stream): the end of a stream's last packet
    pub fn stream_length(&mut self, path: &str, stream: &str) -> Result<Option<f64>> {
        let mut cmd = vec![program(self.t, "ffprobe")?];
        cmd.extend(strs(&[
            "-v",
            "error",
            "-select_streams",
            stream,
            "-show_entries",
            "packet=pts_time,dts_time,duration_time",
            "-of",
            "csv=p=0",
            path,
        ]));
        let Some((_, out, _)) = run_text(self.t, &cmd, 600)? else { return Ok(None) };
        let mut end: Option<f64> = None;
        for line in crate::chapterfile::splitlines(&out) {
            let mut f = vec![];
            for x in line.split(',').take(3) {
                f.push(float_pos(Some(&Json::str(x)))?.unwrap_or(0.0));
            }
            if f.len() == 3 {
                let e = py::max2(f[0], f[1]) + f[2];
                end = Some(match end {
                    None => e,
                    Some(p) => {
                        if e > p {
                            e
                        } else {
                            p
                        }
                    }
                });
            }
        }
        Ok(end.filter(|e| *e != 0.0))
    }

    // -- what was encoded, against what was asked (DECISIONS §489) ---------------

    /// The first value of each line ffprobe prints for `args` on `path`
    fn first_values(&mut self, path: &str, args: &[&str]) -> Result<Vec<Option<f64>>> {
        let mut cmd = vec![program(self.t, "ffprobe")?];
        cmd.extend(strs(&["-v", "error"]));
        cmd.extend(strs(args));
        cmd.extend(strs(&["-of", "csv=p=0", path]));
        let (_, out, _) = tools::capture(self.t.host, &cmd, true, None)?;
        String::from_utf8_lossy(&out)
            .split_whitespace()
            .map(|x| float_pos(Some(&Json::str(x.split(',').next().unwrap_or("")))))
            .collect()
    }

    /// picture_length(path): seconds from the first picture of an encoded
    /// title to the end of its last
    pub fn picture_length(&mut self, path: &str) -> Result<Option<f64>> {
        let v = self.first_values(path, &["-select_streams", "v:0", "-show_entries", "stream=duration"])?;
        Ok(v.first().copied().flatten())
    }

    /// _last_picture(path, start, end): when the last picture between them begins
    pub fn last_picture(&mut self, path: &str, start: f64, end: f64) -> Result<Option<f64>> {
        // (the file's own clock may start anywhere)
        let first = self.first_values(path, &["-show_entries", "format=start_time"])?;
        let first = first.first().copied().flatten().unwrap_or(0.0);
        let mut back = 10.0;
        loop {
            let at = py::max2(start, end - back);
            let span = format!("{}%{}", f3(first + at)?, f3(first + end)?);
            let times =
                self.first_values(path, &["-select_streams", "v:0", "-read_intervals", &span, "-show_entries", "packet=pts_time"])?;
            let times: Vec<f64> =
                times.into_iter().flatten().map(|x| x - first).filter(|x| start <= *x && *x < end).collect();
            if !times.is_empty() || at <= start {
                return Ok(times.into_iter().reduce(f64::max));
            }
            back *= 4.0;
        }
    }

    /// check_end(title, info, out_path): stop when the encoded title ends
    /// before the title does and its files have more (name: the title's)
    pub fn check_end(&mut self, title: &ETitle, name: &str, info: &Json, out_path: &str) -> Result<()> {
        let want = need(info, "duration")?.f();
        let Some(got) = self.picture_length(out_path)? else { return Ok(()) };
        if want - got <= END_SLACK {
            return Ok(());
        }
        let parts: Vec<(&str, f64, f64)> = if !title.clips.is_empty() {
            let moving = title.clips.iter().filter(|c| !c.still());
            moving.map(|c| (c.source.as_str(), c.start, c.duration.unwrap_or(f64::NAN))).collect()
        } else if info.get("still").is_some() {
            vec![]
        } else {
            vec![(title.source.as_str(), 0.0, want)]
        };
        let (at, end) = (crate::chapterfile::clock(got, 1)?, crate::chapterfile::clock(want, 1)?);
        let id = py::repr_str(&title.id);
        let facts = |file: Option<&str>| {
            let mut v = vec![("title".to_string(), Json::str(name)), ("at".into(), Json::str(&at)), ("end".into(), Json::str(&end))];
            v.extend(file.map(|f| ("file".to_string(), Json::str(f))));
            Json::Obj(v)
        };
        for (path, _, _) in &parts {
            if cut_off(path) != 0 {
                let file = crate::pypath::basename(path);
                return oncemore(
                    "OncemoreError",
                    format!(
                        "title {id}: {file} is cut off (a copy or a download that stopped), so its picture ends at {at} \
                         and not at {end}"
                    ),
                    vec![
                        ("hint", Json::str("Copy the file again, or set where the title ends before the missing part.")),
                        ("code", Json::str("source_cut_off")),
                        ("params", facts(Some(&file))),
                    ],
                );
            }
        }
        let mut missing = 0.0;
        for (path, start, length) in &parts {
            let last = self.last_picture(path, *start, start + length)?;
            missing += length - last.map_or(0.0, |x| x - start);
        }
        if want - got - missing > END_SLACK {
            return oncemore(
                "OncemoreError",
                format!(
                    "title {id}: its picture was encoded up to {at} and its file goes on to {end}, so the end would be \
                     missing on the disc"
                ),
                vec![
                    (
                        "hint",
                        Json::str(
                            "Build it again. When it stops at the same place, the file cannot be read there: play that \
                             place, and export the file again.",
                        ),
                    ),
                    ("code", Json::str("title_cut_short")),
                    ("params", facts(None)),
                ],
            );
        }
        Ok(())
    }
}

/// Seconds a title's picture may end early (a few pictures; a rounded time)
pub const END_SLACK: f64 = 0.5;
const MP4_BOXES: [&[u8; 4]; 9] = [b"ftyp", b"moov", b"mdat", b"moof", b"wide", b"free", b"skip", b"pnot", b"uuid"];

/// cut_off(path): how many bytes the file lacks by its own account (an MP4's
/// or MOV's boxes, or a Matroska file's segment, go past its end)
pub fn cut_off(path: &str) -> i128 {
    lacking(path).unwrap_or(0)
}

fn lacking(path: &str) -> Option<i128> {
    use std::io::{Read, Seek, SeekFrom};
    let number = |b: &[u8]| b.iter().fold(0i128, |n, x| (n << 8) | i128::from(*x));
    let size = i128::from(std::fs::metadata(path).ok()?.len());
    let mut f = std::fs::File::open(path).ok()?;
    let mut read = |at: i128, n: u64| -> Option<Vec<u8>> {
        let mut out = vec![];
        f.seek(SeekFrom::Start(u64::try_from(at).ok()?)).ok()?;
        f.by_ref().take(n).read_to_end(&mut out).ok()?;
        Some(out)
    };
    let head = read(0, 64)?;
    let known = |kind: &[u8]| MP4_BOXES.iter().any(|k| kind == &k[..]);
    if head.get(4..8).is_some_and(known) {
        let (mut at, mut kind) = (0, vec![]);
        while at + 8 <= size {
            let b = read(at, 16)?;
            let mut n = number(b.get(..4)?);
            kind = b.get(4..8)?.to_vec();
            if n == 1 && b.len() == 16 {
                n = number(&b[8..]);
            }
            if n < 8 {
                return None; // (0: up to the end of the file)
            }
            at += n;
        }
        // (some cameras add data of their own at the end, which is no box)
        return Some(if known(&kind) { (at - size).max(0) } else { 0 });
    }
    if head.starts_with(b"\x1a\x45\xdf\xa3") {
        // (an EBML length at `at`, None when unknown; where it ends)
        let length = |at: usize| -> Option<(Option<i128>, usize)> {
            let width = 1 + head.get(at)?.leading_zeros() as usize;
            let all = (1i128 << (7 * width)) - 1;
            let value = number(&head[at..(at + width).min(head.len())]) & all;
            Some(((value != all).then_some(value), at + width))
        };
        let (n, at) = length(4)?;
        let at = at + usize::try_from(n?).ok()?;
        if head.get(at..at + 4) == Some(b"\x18\x53\x80\x67") {
            let (n, at) = length(at + 4)?;
            return Some((at as i128 + n? - size).max(0));
        }
    }
    None
}

// -- geometry --------------------------------------------------------------------

fn even(v: f64) -> i64 {
    (py::round_i(v / 2.0) * 2).max(2)
}

/// fit_geometry: (scaled_w, scaled_h, pad_x, pad_y)
pub fn fit_geometry(src_w: f64, src_h: f64, src_sar: f64, width: i64, height: i64, dar: f64) -> Result<(i64, i64, i64, i64)> {
    if src_h == 0.0 {
        return raise("ZeroDivisionError", "float division by zero");
    }
    let src_dar = src_w * src_sar / src_h;
    let (w, h) = if (src_dar - dar).abs() < 0.01 {
        (width, height)
    } else if src_dar > dar {
        (width, even(height as f64 * dar / src_dar))
    } else {
        (even(width as f64 * src_dar / dar), height)
    };
    let (w, h) = (w.min(width), h.min(height));
    Ok((w, h, (width - w).div_euclid(4) * 2, (height - h).div_euclid(4) * 2))
}

/// video_mode(title, info, disc)
pub fn video_mode(title: &ETitle, info: &Json, disc: &EDisc) -> Result<String> {
    let want = title.scan.clone().filter(|s| !s.is_empty()).unwrap_or_else(|| "auto".into());
    if want == "ivtc" {
        return Ok("pulldown".into());
    }
    if want != "auto" {
        return Ok(want);
    }
    let rate = disc.fps.0 as f64 / disc.fps.1 as f64;
    let src = fl_or0(info.get("fps"))?;
    if info.get("interlaced").is_some_and(|x| x.truthy()) {
        let same = (src - rate).abs() < 0.05 || (src - 2.0 * rate).abs() < 0.1;
        return Ok(if same { "interlaced" } else { "progressive" }.into());
    }
    if disc.standard == "NTSC" && (src - FILM_FPS.0 as f64 / FILM_FPS.1 as f64).abs() < 0.01 {
        return Ok("pulldown".into());
    }
    if (src - 2.0 * rate).abs() < 0.1 {
        return Ok("interlaced".into());
    }
    Ok("progressive".into())
}

pub fn is_ivtc(title: &ETitle) -> bool {
    title.scan.as_deref() == Some("ivtc")
}

fn need<'a>(info: &'a Json, k: &str) -> Result<&'a Json> {
    match info.get(k) {
        Some(v) => Ok(v),
        None => key_error(k),
    }
}

/// fill_crop(info, dar): (crop filter + ",", the cropped picture's info)
pub fn fill_crop(info: &Json, dar: f64) -> Result<(String, Json)> {
    let (wj, hj) = (need(info, "width")?, need(info, "height")?);
    let (w, h) = (i(wj), i(hj));
    let sar = match info.get("sar").cloned().unwrap_or(Json::Int(1)) {
        x if x.truthy() => fl(&x)?,
        _ => 1.0,
    };
    let (cw, ch) = if w as f64 * sar / h as f64 > dar {
        (w.min(py::round_i(h as f64 * dar / sar / 2.0) * 2), h)
    } else {
        (w, h.min(py::round_i(w as f64 * sar / dar / 2.0) * 2))
    };
    let mut out = match info {
        Json::Obj(o) => o.clone(),
        _ => vec![],
    };
    json::set(&mut out, "width", Json::Int(cw));
    json::set(&mut out, "height", Json::Int(ch));
    let crop = if (cw, ch) != (w, h) { format!("crop={cw}:{ch},") } else { String::new() };
    Ok((crop, Json::Obj(out)))
}

/// pad_color(color)
pub fn pad_color(color: Option<&str>) -> String {
    match color.filter(|c| !c.is_empty()) {
        Some(c) => format!("0x{}", c.chars().skip(1).take(6).collect::<String>()),
        None => "black".into(),
    }
}

/// title_fit(title): fit_filter's fill, pad_color and tone_map
#[derive(Clone, Debug)]
pub struct Fit {
    pub fill: bool,
    pub pad_color: String,
    pub tone_map: bool,
}

impl Default for Fit {
    fn default() -> Fit {
        Fit { fill: false, pad_color: "black".into(), tone_map: true }
    }
}

impl Fit {
    pub fn json(&self) -> Json {
        Json::Obj(vec![
            ("fill".into(), Json::Bool(self.fill)),
            ("pad_color".into(), Json::Str(self.pad_color.clone())),
            ("tone_map".into(), Json::Bool(self.tone_map)),
        ])
    }
}

pub fn title_fit(title: &ETitle) -> Fit {
    Fit {
        fill: title.fit == "fill",
        pad_color: pad_color(title.background_color.as_deref()),
        tone_map: title.tone_map,
    }
}

/// tone_map_filter(info)
pub fn tone_map_filter(t: &mut Tools, info: &Json) -> Result<String> {
    let rng = if info.get("hdr_full").is_some_and(|x| x.truthy()) { "pc" } else { "tv" };
    if t.has_filter("zscale", None) {
        let tin = if need(info, "hdr")?.as_str() == Some("pq") { "smpte2084" } else { "arib-std-b67" };
        return Ok(format!(
            "setparams=color_primaries=bt2020:color_trc={tin}:colorspace=bt2020nc,\
             zscale=tin={tin}:pin=bt2020:min=bt2020nc:rin={rng}:t=linear:npl=100,\
             format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,\
             zscale=t=bt709:m=bt709:r=tv,format=yuv420p"
        ));
    }
    Ok(format!("scale=in_color_matrix=bt2020:out_color_matrix=bt709:in_range={rng}:out_range=tv,format=yuv420p"))
}

/// fit_filter's keyword arguments.
#[derive(Clone, Debug)]
pub struct FitOpts {
    pub pad_color: String,
    pub fps: bool,
    pub mode: String,
    pub ivtc: bool,
    pub fill: bool,
    pub tone_map: bool,
    pub look: Look,
    /// drawn over the picture, and how long that is (2.0, §492)
    pub over: Vec<EOverlay>,
    pub length: f64,
}

impl Default for FitOpts {
    fn default() -> FitOpts {
        FitOpts { pad_color: "black".into(), fps: true, mode: "progressive".into(), ivtc: false, fill: false, tone_map: true, look: Look::default(), over: vec![], length: 0.0 }
    }
}

impl FitOpts {
    pub fn with_over(mut self, over: &[EOverlay], length: f64) -> FitOpts {
        (self.over, self.length) = (over.to_vec(), length);
        self
    }

    pub fn with_look(mut self, look: &Look) -> FitOpts {
        self.look = look.clone();
        self
    }

    fn with_fit(mut self, f: &Fit) -> FitOpts {
        self.fill = f.fill;
        self.pad_color = f.pad_color.clone();
        self.tone_map = f.tone_map;
        self
    }
}

/// fit_filter(info, disc, ...): the -vf chain to the disc's format
pub fn fit_filter(t: &mut Tools, info: &Json, disc: &EDisc, o: &FitOpts) -> Result<String> {
    let (mut head, tail) = fit_parts(t, info, disc, o)?;
    head.extend(overlay_part(disc, o, ""));
    head.extend(tail);
    Ok(head.join(","))
}

/// The overlays of a title over the picture as fit_parts' head leaves it:
/// nothing without any (2.0, §492).
fn overlay_part(disc: &EDisc, o: &FitOpts, from: &str) -> Option<String> {
    if o.over.is_empty() {
        return None;
    }
    let (n, d) = disc.fps;
    let (rate, step) = match o.mode.as_str() {
        "interlaced" => ((2 * n, d), 2),
        "pulldown" => (FILM_FPS, 1),
        _ if o.ivtc => (FILM_FPS, 1),
        _ => ((n, d), 1),
    };
    if let Some(r) = disc.range {
        return Some(titleoverlay::graph_in(&o.over, from, rate, step, o.length, &r.overlay(), disc.pix()));
    }
    Some(titleoverlay::graph(&o.over, from, rate, step, o.length, disc.matrix.as_deref().unwrap_or("bt601"), PIX))
}

/// fit_filter in two: up to the picture on the disc's frame, and what comes
/// after all that is laid over it (its fields woven, its shape said).
pub fn fit_parts(t: &mut Tools, info: &Json, disc: &EDisc, o: &FitOpts) -> Result<(Vec<String>, Vec<String>)> {
    let look = o.look.steps(info, o.ivtc, disc.pix())?;
    let mut crop = String::new();
    let mut info = look.info;
    if o.fill {
        let (c, i2) = fill_crop(&info, disc.dar)?;
        crop = c;
        info = i2;
    }
    let sar = fl(&info.get("sar").cloned().unwrap_or(Json::Int(1)))?;
    let (iw, ih) = (need(&info, "width")?.clone(), need(&info, "height")?.clone());
    let (w, h, px, py_) = fit_geometry(fl(&iw)?, fl(&ih)?, sar, disc.width, disc.height, disc.dar)?;
    let (num, den) = disc.fps;
    let mut parts: Vec<String> = vec![];
    // (first: every filter after it is told the right colours)
    if !untagged(&info).is_empty() {
        parts.push(untagged(&info).trim_end_matches(',').into());
    }
    parts.extend(look.first);
    let interlaced = info.get("interlaced").is_some_and(|x| x.truthy());
    // (a 4K disc's range; of fields once they are pictures, as it changes the colours' lines)
    let ranged = match disc.range {
        Some(r) => crate::uhd::range_step(t, &info, r)?,
        None => vec![],
    };
    if disc.range.is_some() {
        if !(interlaced || o.ivtc) {
            parts.extend(ranged.iter().cloned());
        }
    } else if o.tone_map && info.get("hdr").is_some_and(|x| x.truthy()) {
        parts.push(tone_map_filter(t, &info)?);
    }
    if o.mode == "interlaced" {
        if interlaced {
            parts.push("bwdif=mode=send_field".into());
        }
        parts.push(format!("fps={}/{den}", 2 * num));
    } else if o.ivtc {
        parts.extend(strs(&["fieldmatch=order=auto:combmatch=full", "yadif=deint=interlaced", "decimate"]));
        if o.fps {
            parts.push(format!("fps={}/{}", FILM_FPS.0, FILM_FPS.1));
        }
    } else {
        if interlaced {
            parts.push(if o.mode == "fields" { "bwdif=mode=send_field" } else { "bwdif" }.into());
        }
        if o.fps {
            let (n, d) = if o.mode == "pulldown" { FILM_FPS } else { (num, den) };
            parts.push(format!("fps={n}/{d}"));
        }
    }
    if interlaced || o.ivtc {
        parts.extend(ranged);
    }
    parts.extend(look.turned);
    if !crop.is_empty() {
        parts.push(crop.trim_end_matches(',').to_string());
    }
    let matrix = disc.matrix.clone().unwrap_or_else(|| "bt601".into());
    // (4K that is HDR already is not scaled at all: not one of its values changes)
    let whole = disc.range == Some(crate::uhd::Range::Hdr10) && json::py_eq(&iw, &Json::Int(w)) && json::py_eq(&ih, &Json::Int(h));
    if !whole {
        parts.push(format!("scale={w}:{h}:flags=bicubic:out_color_matrix={matrix}:out_range=tv"));
    }
    if disc.range.is_some() {
        parts.push(format!("format={}", disc.pix()));
    }
    parts.extend(look.colour);
    if (w, h) != (disc.width, disc.height) {
        parts.push(format!("pad={}:{}:{px}:{py_}:color={}", disc.width, disc.height, o.pad_color));
    }
    let head = std::mem::take(&mut parts);
    if o.mode == "interlaced" {
        let same = json::py_eq(&iw, &Json::Int(w)) && json::py_eq(&ih, &Json::Int(h));
        let lowpass = if !same || !o.over.is_empty() { "complex" } else { "off" };
        parts.push(format!("interlace=scan=tff:lowpass={lowpass},setfield=tff"));
    }
    let ab: Vec<&str> = disc.aspect.split(':').collect();
    if ab.len() != 2 {
        return raise("ValueError", format!("not enough values to unpack (expected 2, got {})", ab.len()));
    }
    parts.push(format!("setdar={}/{}", ab[0], ab[1]));
    if let Some(r) = disc.range {
        parts.push(r.tags());
    }
    Ok((head, parts))
}

// -- bitrate planning -----------------------------------------------------------

/// One title of plan_bitrate: (duration, audio_bps, title_bps, copied).
#[derive(Clone, Debug)]
pub struct PlanItem {
    pub duration: f64,
    /// the duration was given as an int (a sum of ints is an int in Python)
    pub whole: bool,
    pub audio: i64,
    pub own: Option<f64>,
    pub copied: bool,
}

fn fmt_rate(x: f64, n: usize) -> String {
    fx(x, n)
}

/// plan_bitrate(items, capacity, ...)
#[allow(clippy::too_many_arguments)]
pub fn plan_bitrate(
    items: &[PlanItem],
    capacity: f64,
    menu_seconds: f64,
    fixed: Option<f64>,
    motion_seconds: f64,
    other_bytes: f64,
    bigger: Option<&str>,
    compensated: bool,
) -> Result<Json> {
    let sum = |v: Vec<f64>| -> f64 { crate::labels::py_sum(v.into_iter(), compensated) };
    let total = sum(items.iter().map(|it| it.duration).collect());
    if total <= 0.0 {
        return oncemore("ProjectError", "titles have zero total duration", vec![]);
    }
    let max_audio = items.iter().map(|it| it.audio).max().unwrap_or(0);
    let cap = MAX_VIDEO_BPS.min(MAX_TOTAL_BPS - max_audio);
    let own = |f: f64, copied: bool| -> f64 {
        if copied {
            f
        } else {
            py::min2(f, cap as f64)
        }
    };
    let motion_seconds = py::min2(motion_seconds, menu_seconds);
    let menu_bytes = ((menu_seconds - motion_seconds) * MENU_VIDEO_BPS as f64
        + motion_seconds * MOTION_MENU_VIDEO_BPS as f64
        + menu_seconds * MENU_AUDIO_BPS as f64)
        / 8.0
        * (1.0 + MUX_OVERHEAD);
    let usable = capacity * (1.0 - DISC_SAFETY) - IFO_RESERVE as f64 - menu_bytes - other_bytes;
    let audio_bits = sum(items.iter().map(|it| it.duration * it.audio as f64).collect());
    let owned: Vec<f64> = items
        .iter()
        .filter_map(|it| it.own.filter(|f| *f != 0.0).map(|f| it.duration * own(f, it.copied)))
        .collect();
    let own_bits = if owned.is_empty() { 0.0 } else { sum(owned) };
    let shares: Vec<f64> = items.iter().filter(|it| it.own.is_none_or(|f| f == 0.0)).map(|it| it.duration).collect();
    let shared_any = !shares.is_empty();
    let shared = if shared_any { sum(shares) } else { 0.0 };
    let left = usable * 8.0 / (1.0 + MUX_OVERHEAD) - audio_bits - own_bits;
    let fit = if shared != 0.0 { left / shared } else { f64::INFINITY };
    let shared_t = shared != 0.0;
    let use_ = match bigger {
        Some(b) if !b.is_empty() => format!("Use {b}, shorter titles"),
        _ => "Use shorter titles".into(),
    };
    let mut warnings: Vec<Json> = vec![];
    let fixed = fixed.filter(|f| *f != 0.0);
    let video: i64 = if let Some(fx_) = fixed {
        let v = (fx_.trunc() as i64).min(cap);
        if (v as f64) < fx_ {
            warnings.push(Json::Str(format!("video bitrate limited to {}k by the DVD rate limit", v.div_euclid(1000))));
        }
        v
    } else if shared_t {
        py::min2(cap as f64, fit).trunc() as i64
    } else {
        cap
    };
    let per_title: Vec<i64> = items
        .iter()
        .map(|it| match it.own.filter(|f| *f != 0.0) {
            Some(f) => own(f, it.copied).trunc() as i64,
            None => video,
        })
        .collect();
    let est = (sum(items.iter().zip(&per_title).map(|(it, v)| it.duration * (v + it.audio) as f64).collect()) / 8.0)
        * (1.0 + MUX_OVERHEAD)
        + menu_bytes
        + IFO_RESERVE as f64
        + other_bytes;
    if fixed.is_none() && shared_t && left <= 0.0 {
        return oncemore(
            "ProjectError",
            format!(
                "content does not fit: the sound, the menus and the titles with their own video \
                 bitrate (or their picture used as it is) already take the whole disc. \
                 {use_} or AC-3 instead of LPCM."
            ),
            vec![("code", Json::str("not_fit_full"))],
        );
    }
    if fixed.is_none() && fit < MIN_VIDEO_BPS as f64 {
        let minutes = fmt_rate(shared / 60.0, 1);
        let rate = fmt_rate(py::max2(fit, 0.0) / 1e6, 2);
        let min = fmt_rate(MIN_VIDEO_BPS as f64 / 1e6, 1);
        return oncemore(
            "ProjectError",
            format!(
                "content does not fit: {minutes} min would need a video bitrate of \
                 {rate} Mbit/s (minimum {min}). {use_} or AC-3 instead of LPCM."
            ),
            vec![
                ("code", Json::str("not_fit")),
                (
                    "params",
                    Json::Obj(vec![
                        ("minutes".into(), Json::Str(minutes)),
                        ("rate".into(), Json::Str(rate)),
                        ("min".into(), Json::Str(min)),
                    ]),
                ),
            ],
        );
    }
    let gib = (1i64 << 30) as f64;
    if (fixed.is_some() || !shared_t) && est > capacity {
        let how = if fixed.is_some() {
            "the fixed video bitrate"
        } else {
            "every title's own video bitrate (or its picture used as it is)"
        };
        let (g, m) = (fmt_rate(est / gib, 2), fmt_rate(capacity / gib, 2));
        return oncemore(
            "ProjectError",
            format!("estimated size {g} GiB exceeds the {m} GiB disc with {how}"),
            vec![
                ("code", Json::str("estimate_too_big")),
                ("params", Json::Obj(vec![("gib".into(), Json::Str(g)), ("max".into(), Json::Str(m))])),
            ],
        );
    }
    let mut codes: Vec<(String, Json)> = vec![];
    if video < LOW_QUALITY_BPS {
        warnings.push(Json::Str(format!(
            "average video bitrate is only {} Mbit/s; expect visible compression artefacts",
            fmt_rate(video as f64 / 1e6, 2)
        )));
    } else if fixed.is_none() && shared_t && video < WATCHABLE_BPS {
        let rate = fmt_rate(video as f64 / 1e6, 2);
        let big = bigger.filter(|b| !b.is_empty());
        let fix = match big {
            Some(b) => format!("use a {b} disc or split the show over two discs"),
            None => "split the show over two discs".into(),
        };
        let hours = fmt_rate(total / 3600.0, 1);
        let min = fmt_rate(WATCHABLE_BPS as f64 / 1e6, 1);
        let w = format!(
            "the picture gets {rate} Mbit/s on average ({hours} hours of video \
             on one disc). Below about {min} Mbit/s, fast movement can \
             look blocky on a TV. For a clearer picture, {fix}."
        );
        warnings.push(Json::Str(w.clone()));
        json::set(
            &mut codes,
            &w,
            Json::Obj(vec![
                ("code".into(), Json::str(if big.is_some() { "low_rate_bigger" } else { "low_rate" })),
                (
                    "params".into(),
                    Json::Obj(vec![
                        ("rate".into(), Json::Str(rate)),
                        ("hours".into(), Json::Str(hours)),
                        ("min".into(), Json::Str(min)),
                        ("bigger".into(), Json::str(big.unwrap_or(""))),
                    ]),
                ),
            ]),
        );
    }
    let titles: Vec<Json> = items
        .iter()
        .zip(&per_title)
        .map(|(it, v)| Json::Int((it.duration * (v + it.audio) as f64 / 8.0 * (1.0 + MUX_OVERHEAD)).trunc() as i64))
        .collect();
    let budget = Json::Obj(vec![
        ("titles".into(), Json::Arr(titles)),
        ("menus".into(), Json::Int(menu_bytes.trunc() as i64)),
        ("other".into(), Json::Int(IFO_RESERVE + other_bytes.trunc() as i64)),
    ]);
    Ok(Json::Obj(vec![
        ("video_bps".into(), Json::Int(video)),
        ("per_title".into(), Json::Arr(per_title.iter().map(|v| Json::Int(*v)).collect())),
        ("estimated_bytes".into(), Json::Int(est.trunc() as i64)),
        // (a disc of no size, split-disc's inspection: float("inf"), "inf" here)
        ("capacity".into(), if capacity.is_infinite() { Json::str("inf") } else { Json::Int(capacity as i64) }),
        ("total_seconds".into(), if items.iter().all(|it| it.whole) { Json::Int(total as i64) } else { Json::Float(total) }),
        ("warnings".into(), Json::Arr(warnings)),
        ("warning_codes".into(), Json::Obj(codes)),
        ("budget".into(), budget),
    ]))
}

pub fn peak_bitrate(audio_bps: i64) -> i64 {
    MAX_VIDEO_PEAK_BPS.min(MAX_TOTAL_BPS - audio_bps)
}

// -- running ffmpeg --------------------------------------------------------------

/// thread_args(args, threads)
pub fn thread_args(args: &[String], threads: &Json) -> Result<Vec<String>> {
    if !threads.truthy() {
        return Ok(args.to_vec());
    }
    let n = py_int(threads)?.to_str();
    let mut out = strs(&["-filter_threads", &n, "-filter_complex_threads", &n]);
    for a in &args[..args.len().saturating_sub(1)] {
        if a == "-i" {
            out.push("-threads".into());
            out.push(n.clone());
        }
        out.push(a.clone());
    }
    out.push("-threads".into());
    out.push(n);
    out.extend(args.last().cloned());
    Ok(out)
}

/// _color_args(disc)
pub fn color_args(disc: &EDisc) -> Vec<String> {
    if disc.standard == "PAL" {
        strs(&["-color_primaries", "bt470bg", "-color_trc", "gamma28", "-colorspace", "bt470bg"])
    } else {
        strs(&["-color_primaries", "smpte170m", "-color_trc", "smpte170m", "-colorspace", "smpte170m"])
    }
}

/// A progress callback (a fraction from 0 to 1).
pub type Progress<'f> = Option<&'f mut dyn FnMut(f64)>;

impl<'a, 'h> Encoder<'a, 'h> {
    /// run_ffmpeg(args, duration, log, on_progress, cwd, what, through)
    pub fn run_ffmpeg(
        &mut self,
        args: &[String],
        duration: f64,
        log: &str,
        on_progress: Progress,
        cwd: Option<&str>,
        what: &str,
        through: Option<Through>,
    ) -> Result<()> {
        if let Some(func) = through {
            let last = args.last().cloned().unwrap_or_default();
            let out = match cwd {
                Some(c) if !pypath::isabs(&last) => pypath::join(c, &last),
                _ => last,
            };
            let tmp = self.t.host.mkdtemp("oncemore-pipe-")?;
            if !crate::contract::as_1_6() {
                let fifo = pypath::join(&tmp, &pypath::basename(&out));
                if let Some((read, held)) = crate::pipe::fifo(&fifo) {
                    let mut a2 = args[..args.len() - 1].to_vec();
                    a2.push(fifo.clone());
                    let r = crate::pipe::run((&fifo, read, held), &out, what, func, || {
                        self.run_ffmpeg(&a2, duration, log, on_progress, cwd, what, None)
                    });
                    pyos::rmtree(&tmp);
                    return r;
                }
            }
            // (no named pipes on this disk: the output is written whole
            // first, then passed through)
            pyos::rmtree(&tmp);
            let part = format!("{out}.part");
            let mut a2 = args[..args.len() - 1].to_vec();
            a2.push(part.clone());
            self.run_ffmpeg(&a2, duration, log, on_progress, cwd, what, None)?;
            let mut src = std::fs::File::open(&part).map_err(|e| pypath::os_error(&e, &part))?;
            let mut dst = std::fs::File::create(&out).map_err(|e| pypath::os_error(&e, &out))?;
            func(&mut src, &mut dst)?;
            drop(dst);
            pyos::remove(&part)?;
            return Ok(());
        }
        // (no ffmpeg: the log is begun with "None" for it, then Popen
        // refuses the None; step 8a, DECISIONS §419)
        let found = self.t.find("ffmpeg");
        let mut cmd = vec![found.clone().unwrap_or_else(|| "None".into())];
        cmd.extend(strs(&["-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats"]));
        let threads = {
            let env: &dyn settings::Env = &*self.t.host;
            settings::encoder_threads(env)?
        };
        cmd.extend(thread_args(args, &threads)?);
        pyos::makedirs(&pypath::dirname(log), true)?;
        pyos::write(log, tools::command_line(&cmd).as_bytes())?;
        if found.is_none() {
            return raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType");
        }
        let mut s = Spawn::new(cmd.clone());
        s.cwd = cwd.map(str::to_string);
        s.stdin = Io::DevNull;
        s.stdout = Io::Pipe;
        s.stderr = Io::File(log.to_string());
        s.text = true;
        s.stall = Some(STALL_SECONDS as f64);
        let mut on_progress = on_progress;
        let mut bad: Option<PyErr> = None;
        let mut pieces = tools::Pieces::new();
        let r = {
            let mut line = |l: String| {
                if bad.is_some() {
                    return;
                }
                let l = unicode::strip(&l).to_string();
                let (key, val) = match l.find('=') {
                    Some(k) => (&l[..k], &l[k + 1..]),
                    None => (l.as_str(), ""),
                };
                if (key == "out_time_us" || key == "out_time_ms") && on_progress.is_some() && duration != 0.0 && !duration.is_nan() {
                    let Ok(v) = py::int_of(val) else { return };
                    match py::to_float(&v) {
                        Ok(x) => {
                            let t = x / 1e6;
                            if let Some(cb) = on_progress.as_deref_mut() {
                                cb(py::min2(1.0, t / duration));
                            }
                        }
                        Err(e) => bad = Some(e),
                    }
                }
            };
            let mut each = |chunk: &[u8]| pieces.feed(chunk, &mut line);
            let r = tools::popen(self.t.host, &s, Some(&mut each));
            pieces.end(&mut line);
            r
        };
        let r = match r {
            Err(e) if e.kind == "FileNotFoundError" => {
                let hint = self.t.install_hint(&[]);
                return oncemore(
                    "MissingToolsError",
                    format!("Cannot execute ffmpeg: {}", e.message),
                    vec![("hint", Json::Str(hint))],
                );
            }
            other => other?,
        };
        if let Some(e) = bad {
            return Err(e);
        }
        tools::finished()?;
        let rc = r.rc.unwrap_or(-9);
        if rc != 0 {
            let out = tools::read_text(log)?;
            if r.stalled {
                return oncemore(
                    "ToolFailedError",
                    format!("{what} made no progress for {STALL_SECONDS} s"),
                    vec![(
                        "details",
                        Json::Obj(vec![("log".into(), Json::str(log)), ("output".into(), Json::Str(tools::tail(&out, 25)))]),
                    )],
                );
            }
            return Err(tools::failed(what, &format!("failed (exit {rc})"), Some(&out), vec![("log".into(), Json::str(log))]));
        }
        if let Some(cb) = on_progress.as_deref_mut() {
            cb(1.0);
        }
        Ok(())
    }
}

// -- titles ------------------------------------------------------------------------

/// stream_bits(a)
pub fn stream_bits(a: &Json) -> Json {
    if let Some(b) = a.get("bits").filter(|b| b.truthy()) {
        return b.clone();
    }
    let fmt = a.get("sample_fmt").and_then(|f| f.as_str()).unwrap_or("");
    Json::Int(if ["flt", "dbl", "s32", "s64"].iter().any(|p| fmt.starts_with(p)) { 32 } else { 16 })
}

/// title_streams(title, probe)
pub fn title_streams(title: &ETitle, probe: &mut dyn FnMut(&str) -> Result<Json>) -> Result<Vec<Json>> {
    let pairs: Vec<(String, i64)> = if !title.clips.is_empty() {
        title.clips.iter().filter(|c| !c.still()).map(|c| (c.source.clone(), 0)).collect()
    } else {
        title.audio_tracks.clone()
    };
    let mut out = vec![];
    for (src, k) in pairs {
        let p = probe(&src)?;
        let streams = p.get("audio").filter(|a| a.truthy()).and_then(|a| a.as_arr()).cloned().unwrap_or_default();
        if k >= 0 && (k as usize) < streams.len() {
            out.push(streams[k as usize].clone());
        }
    }
    Ok(out)
}

fn gt(a: &Json, b: i64) -> bool {
    py::json_cmp(a, &Json::Int(b)) == Some(std::cmp::Ordering::Greater)
}

/// lpcm_reduces(title, streams, bits)
pub fn lpcm_reduces(title: &ETitle, streams: &[Json], bits: i64) -> bool {
    let n = title.clips.len();
    let changed = title.audio_gain.truthy()
        || title.loudness.is_some()
        || title.mixes()
        || title.fade.of_sound()
        || title.clips[..n.saturating_sub(1)].iter().any(|c| c.transition == "fade");
    changed
        || streams.iter().any(|a| {
            gt(&stream_bits(a), bits)
                || !a.get("rate").is_some_and(|r| json::py_eq(r, &Json::Int(48000)))
                || gt(a.get("channels").filter(|c| c.truthy()).unwrap_or(&Json::Int(2)), 2)
        })
}

/// lpcm_plan(title, streams, bd): [bits, dither or None, deep]
pub fn lpcm_plan(title: &ETitle, streams: &[Json]) -> Json {
    let deep = streams.iter().any(|a| gt(a.get("bits").unwrap_or(&Json::Int(0)), 16));
    let want = &title.lpcm_bits;
    let bits = if json::py_eq(want, &Json::Int(24)) || (want.as_str() == Some("auto") && deep) { 24 } else { 16 };
    let d = lpcm_dither(title, streams, bits);
    Json::Arr(vec![Json::Int(bits), d.map_or(Json::Null, Json::Str), Json::Bool(deep)])
}

/// lpcm_dither(title, streams, bits): the dither_method, None when
/// nothing is reduced
pub fn lpcm_dither(title: &ETitle, streams: &[Json], bits: i64) -> Option<String> {
    let method = title.dither.clone().filter(|d| !d.is_empty()).unwrap_or_else(|| DEFAULT_DITHER.into());
    lpcm_reduces(title, streams, bits).then_some(method)
}

/// lpcm_filter(title, bd)
pub fn lpcm_filter(title: &ETitle, bd: bool) -> String {
    let bits = title.lpcm_depth;
    let dither = title.lpcm_dither.as_deref().filter(|d| !d.is_empty());
    if bits == 16 && dither.is_none() {
        return if bd { String::new() } else { LPCM_FRAME_FILTER.into() };
    }
    let head = match dither {
        Some("none") => "aformat=sample_fmts=flt,aresample=48000".to_string(),
        None => "aresample=48000".to_string(),
        Some(d) => format!("aformat=sample_fmts=fltp,aresample=48000:dither_method={d}"),
    };
    let tail = format!(
        "{head},aformat=sample_fmts={}:channel_layouts=stereo",
        if bits == 24 { "s32" } else { "s16" }
    );
    if bd || bits == 24 {
        tail
    } else {
        tail + ",asetnsamples=n=80:p=0"
    }
}

/// copy_args(title)
pub fn copy_args(title: &ETitle) -> Vec<String> {
    let mut out = strs(&["-c:a", "copy"]);
    if title.audio_codec == "dts" {
        out.extend(strs(&DTS_CORE));
    }
    out
}

/// audio_args(codec, bitrate, framing, channels, bits)
pub fn audio_args(codec: &str, bitrate: &Json, framing: bool, channels: i64, bits: i64) -> Vec<String> {
    if codec == "lpcm" && bits == 24 {
        return strs(&["-c:a", "pcm_dvd", "-sample_fmt", "s32", "-ar", "48000", "-ac", "2"]);
    }
    if codec == "lpcm" {
        let mut out = strs(&["-c:a", "pcm_s16be", "-ar", "48000", "-ac", "2"]);
        if framing {
            out.extend(strs(&["-af", LPCM_FRAME_FILTER]));
        }
        return out;
    }
    strs(&["-c:a", "ac3", "-b:a", &bitrate.to_str(), "-ar", "48000", "-ac", &channels.to_string()])
}

/// limiter(codec)
pub fn limiter(codec: Option<&str>) -> String {
    let db = if codec == Some("aac") { -2.5 } else { LIMIT_DB_DEFAULT };
    format!("alimiter=limit={}:level=0:latency=1", fx(10f64.powf(db / 20.0), 6))
}

/// Where in its file a clip that begins at `start` is read for its own sound, which comes `shift` seconds later than
/// it was recorded, and how long it is silent before that. The clip's first picture is where its time 0 is: in some
/// recordings the picture or the sound begins later than the file (§558, §559)
pub fn clip_reads(info: &Json, start: f64, shift: f64) -> (f64, f64) {
    let starts = info.get("starts").and_then(Json::as_arr).filter(|_| !crate::contract::as_1_6());
    let at = |k: usize| starts.and_then(|s| s.get(k)).map_or(0.0, Json::f);
    let from = start.max(at(0)) - shift;
    let read = from.max(at(1));
    (read, read - from)
}

/// shift_filter(ms)
pub fn shift_filter(ms: &Json) -> Result<String> {
    if !matches!(ms, Json::Bool(_) | Json::Int(_) | Json::Big(_) | Json::Float(_)) {
        return raise("TypeError", format!("'>' not supported between instances of '{}' and 'int'", ms.class()));
    }
    let m = ms.f();
    if m > 0.0 {
        return Ok(format!("adelay=delays={}:all=1", py_int(ms)?.to_str()));
    }
    if m < 0.0 {
        return Ok(format!("atrim=start={},asetpts=PTS-STARTPTS", fx(-m / 1000.0, 3)));
    }
    Ok(String::new())
}

/// _loudnorm(target, measured)
pub fn loudnorm(target: &Json, measured: Option<&Json>) -> Result<String> {
    let shown = match target {
        Json::Bool(b) => (*b as i64).to_string(),
        Json::Int(_) | Json::Big(_) | Json::Float(_) => py::g_any(target.f()),
        Json::Str(_) => return raise("ValueError", "Unknown format code 'g' for object of type 'str'"),
        other => return raise("TypeError", format!("unsupported format string passed to {}.__format__", other.class())),
    };
    let out = format!("loudnorm=I={shown}:TP={}:LRA={LOUDNESS_LRA}", py::g_any(LOUDNESS_TP));
    let Some(m) = measured else { return Ok(out + ":print_format=json") };
    let k = |key: &str| -> Result<String> { Ok(need(m, key)?.to_str()) };
    Ok(format!(
        "{out}:measured_I={}:measured_TP={}:measured_LRA={}:measured_thresh={}:offset={}:linear=true",
        k("input_i")?,
        k("input_tp")?,
        k("input_lra")?,
        k("input_thresh")?,
        k("target_offset")?
    ))
}

fn subscript<'v>(m: &'v Json, k: &str) -> Result<Option<&'v Json>> {
    match m {
        Json::Obj(_) => Ok(m.get(k)),
        Json::Arr(_) => raise("TypeError", "list indices must be integers or slices, not str"),
        Json::Str(_) => raise("TypeError", "string indices must be integers, not 'str'"),
        other => raise("TypeError", format!("'{}' object is not subscriptable", other.class())),
    }
}

/// err[a:b] of a str, by Python's slicing
fn slice(chars: &[char], a: i64, b: i64) -> String {
    let n = chars.len() as i64;
    let norm = |x: i64| -> i64 {
        if x < 0 {
            (x + n).max(0)
        } else {
            x.min(n)
        }
    };
    let (a, b) = (norm(a), norm(b));
    if a >= b {
        return String::new();
    }
    chars[a as usize..b as usize].iter().collect()
}

fn rfind(chars: &[char], c: char) -> i64 {
    chars.iter().rposition(|x| *x == c).map_or(-1, |k| k as i64)
}

/// sound_filters(title, measure)
pub fn sound_filters(title: &ETitle, measure: Option<&mut dyn FnMut() -> Result<Option<Json>>>) -> Result<String> {
    let mut parts: Vec<String> = vec![];
    if title.measuring {
        return Ok(String::new());
    }
    // (in a mix it is the title's own sound alone that is moved)
    if title.audio_delay.truthy() && title.mix.is_none() {
        parts.push(shift_filter(&title.audio_delay)?);
    }
    let gain = title.gain();
    let mut rate = 48000;
    if let (Some(target), Some(m)) = (&title.loudness, measure) {
        if let Some(measured) = m()? {
            parts.push(loudnorm(target, Some(&measured))?);
            rate = 192000;
        }
    }
    if gain != 0.0 {
        parts.push(format!("volume={}dB", py::g_any(gain)));
    }
    parts.extend(soundmix::sound_fade(title));
    if limited(title) {
        if rate != 192000 {
            parts.push("aresample=192000".into());
        }
        parts.push(limiter(Some(&title.audio_codec)));
        parts.push("aresample=48000".into());
    }
    Ok(parts.iter().map(|x| format!(",{x}")).collect())
}

/// limited(title)
pub fn limited(title: &ETitle) -> bool {
    title.loudness.is_some() || title.gain() > 0.0 || title.mixes()
}

/// clip_fades(title)
pub fn clip_fades(title: &ETitle) -> Vec<(f64, f64)> {
    let clips = &title.clips;
    let mut out = vec![[0.0f64, 0.0f64]; clips.len()];
    for k in 0..clips.len().saturating_sub(1) {
        if clips[k].transition == "fade" {
            let half = clips[k].transition_duration / 2.0;
            out[k][1] = half;
            out[k + 1][0] = half;
        }
    }
    for (c, f) in clips.iter().zip(out.iter_mut()) {
        let (total, dur) = (f[0] + f[1], c.duration.filter(|d| *d != 0.0).unwrap_or(0.0));
        if total > dur {
            if total != 0.0 {
                *f = [f[0] * dur / total, f[1] * dur / total];
            } else {
                *f = [0.0, 0.0];
            }
        }
    }
    out.into_iter().map(|f| (f[0], f[1])).collect()
}

/// key_frame_list(times)
pub fn key_frame_list(times: &[f64]) -> String {
    times
        .iter()
        .map(|t| {
            let mut us = py::round_i(t * 1_000_000.0);
            if us as f64 / 1_000_000.0 > *t {
                us -= 1;
            }
            format!("{}.{:06}", us.div_euclid(1_000_000), us.rem_euclid(1_000_000))
        })
        .collect::<Vec<_>>()
        .join(",")
}

/// is_film(info, disc)
pub fn is_film(info: &Json, disc: &EDisc) -> Result<bool> {
    Ok(disc.standard == "NTSC" && (fl_or0(info.get("fps"))? - FILM_FPS.0 as f64 / FILM_FPS.1 as f64).abs() < 0.01)
}

/// f"{duration:.3f}" of a title's duration (NaN: None, which a probe
/// gives for a file that says none)
fn f3(duration: f64) -> Result<String> {
    if duration.is_nan() {
        return raise("TypeError", "unsupported format string passed to NoneType.__format__");
    }
    Ok(fx(duration, 3))
}

/// still_input(info, fps, duration, size)
pub fn still_input(info: &Json, fps: (i64, i64), duration: f64, size: (i64, i64)) -> Result<Vec<String>> {
    let (num, den) = fps;
    if let Some(still) = info.get("still").filter(|s| s.truthy()) {
        let still = still.to_str();
        let mut out = tools::still_input(&still);
        out.extend(strs(&["-loop", "1", "-framerate", &format!("{num}/{den}"), "-t", &f3(duration)?, "-i", &still]));
        return Ok(out);
    }
    let (w, h) = size;
    Ok(strs(&["-f", "lavfi", "-i", &format!("color=c=black:s={w}x{h}:r={num}/{den}:d={}", f3(duration)?)]))
}

fn fmt_val(v: Option<&Json>) -> String {
    v.map_or("None".into(), |x| x.to_str())
}

/// dvd_compliance(info, disc, audio_bps)
pub fn dvd_compliance(info: &Json, disc: &EDisc, audio_bps: i64) -> Result<Vec<String>> {
    let mut out = vec![];
    if info.get("codec").and_then(|c| c.as_str()) != Some("mpeg2video") {
        out.push(format!("the video is {}, not MPEG-2", fmt_val(info.get("codec"))));
    }
    if let Some(r) = info.get("rotation").filter(|r| r.truthy()) {
        out.push(format!("the picture is turned {} degrees by its metadata", r.to_str()));
    }
    if let Some(p) = info.get("pix_fmt").filter(|p| p.truthy()) {
        if p.as_str() != Some("yuv420p") {
            out.push(format!("the picture is {}, not 4:2:0 (yuv420p)", p.to_str()));
        }
    }
    let (w, h) = (info.get("width").cloned().unwrap_or(Json::Null), info.get("height").cloned().unwrap_or(Json::Null));
    let ok = [(disc.width, disc.height), (704, disc.height), (352, disc.height)]
        .iter()
        .any(|(a, b)| json::py_eq(&w, &Json::Int(*a)) && json::py_eq(&h, &Json::Int(*b)));
    if !ok {
        out.push(format!(
            "the frame is {}x{}, not {}x{}",
            fmt_val(info.get("width")),
            fmt_val(info.get("height")),
            disc.width,
            disc.height
        ));
    }
    let (num, den) = disc.fps;
    let mut rates = vec![num as f64 / den as f64];
    if disc.standard == "NTSC" {
        rates.push(FILM_FPS.0 as f64 / FILM_FPS.1 as f64);
    }
    let fps = fl_or0(info.get("fps"))?;
    if !rates.iter().any(|r| (fps - r).abs() < 0.01) {
        out.push(format!("the frame rate is {}, not {}", fx(fps, 3), fx(num as f64 / den as f64, 3)));
    }
    let w = if w.truthy() { fl(&w)? } else { 0.0 };
    let h = if h.truthy() { fl(&h)? } else { 1.0 };
    let sar = match info.get("sar").filter(|s| s.truthy()) {
        Some(s) => fl(s)?,
        None => 1.0,
    };
    if h == 0.0 {
        return raise("ZeroDivisionError", "float division by zero");
    }
    let dar = w * sar / h;
    if (dar - disc.dar).abs() > 0.05 * disc.dar {
        out.push(format!("the picture is {}:1, not {}", fx(dar, 2), disc.aspect));
    }
    let film = is_film(info, disc)?;
    let fpsj = if film { [Json::Int(FILM_FPS.0), Json::Int(FILM_FPS.1)] } else { disc.fps_json() };
    let most = project::gop_limits(&fpsj)?.0;
    if let Some(gop) = info.get("gop").filter(|g| g.truthy()) {
        if gt(gop, most) {
            out.push(format!("a group of pictures is {} frames long (at most {most} on a DVD)", gop.to_str()));
        }
    }
    let vbps = match info.get("video_bit_rate").filter(|v| v.truthy()) {
        Some(v) => i(v),
        None => {
            let br = info.get("bit_rate").filter(|v| v.truthy()).map_or(0, i);
            let audio: i64 = info
                .get("audio")
                .and_then(|a| a.as_arr())
                .map_or(0, |a| a.iter().map(|s| s.get("bit_rate").filter(|v| v.truthy()).map_or(0, i)).sum());
            (br - audio).max(0)
        }
    };
    if vbps > DVD_MAX_VIDEO_BPS {
        out.push(format!("the video bitrate is {} Mbit/s (at most 9.8)", fx(vbps as f64 / 1e6, 1)));
    } else if vbps != 0 && audio_bps != 0 && vbps + audio_bps > DVD_MAX_MUX_BPS {
        out.push(format!(
            "the video ({} Mbit/s) and the sound ({} Mbit/s) are more than the 10.08 Mbit/s a DVD reads",
            fx(vbps as f64 / 1e6, 2),
            fx(audio_bps as f64 / 1e6, 2)
        ));
    }
    Ok(out)
}

/// source_video_bps(info, bd)
pub fn source_video_bps(info: &Json, bd: bool) -> Result<Json> {
    if let Some(b) = info.get("video_bit_rate").filter(|b| b.truthy()) {
        return Ok(b.clone());
    }
    if let Some(b) = info.get("bit_rate").filter(|b| b.truthy()) {
        return Ok(if crate::contract::as_1_6() { b.clone() } else { without_sound(info, b) });
    }
    let path = info.get("path").filter(|p| p.truthy()).and_then(|p| p.as_str());
    let duration = info.get("duration").filter(|d| d.truthy());
    if let (Some(path), Some(d)) = (path, duration) {
        if pyos::isfile(path) {
            return py::float_to_int((pyos::getsize(path)? as f64 * 8.0 / fl(d)?).trunc());
        }
    }
    Ok(Json::Int(if bd { 40_000_000 } else { DVD_MAX_VIDEO_BPS }))
}

/// Whether an HD video leaves open which colours its numbers are: no colour matrix is named, and they are not RGB or
/// grey. (By the size it was coded in; a still picture is not a video.) What is made of it is then BT.709, as every
/// player takes it; ffmpeg takes it for BT.601 (§500).
fn untagged_hd(path: &str, v: &Json, width: f64, height: f64) -> bool {
    let word = |k: &str| v.get(k).and_then(Json::as_str).unwrap_or("");
    let yuv = |p: &str| ["yuv", "yuyv422", "uyvy422", "nv", "p0"].iter().any(|k| p.starts_with(k));
    matches!(word("color_space"), "" | "unknown" | "unspecified" | "reserved")
        && yuv(word("pix_fmt"))
        && (width >= 1280.0 || height > 576.0)
        && !crate::build::is_image(path)
}

/// The filter that every chain that makes pictures from a video begins with: what an HD video's colours are when it does
/// not say it; nothing for any other. `info`: `probe`'s answer. (The one place that knows, §500.)
pub fn untagged(info: &Json) -> &'static str {
    if info.get("untagged_hd").is_some_and(Json::truthy) {
        "setparams=colorspace=bt709,"
    } else {
        ""
    }
}

/// The picture's part of `all`, the rate of a whole file that names none for its picture (Matroska): what its sound
/// leaves, when every track of it says how much it is, itself or by the statistics a Matroska writer notes. Never
/// under half the file's, so that a wrong note does no harm (§499).
fn without_sound(info: &Json, all: &Json) -> Json {
    let tracks = info.get("audio").and_then(Json::as_arr).cloned().unwrap_or_default();
    let mut sound = 0.0;
    for t in &tracks {
        match t.get("bit_rate").filter(|b| b.truthy()).or_else(|| t.get("noted_bps")) {
            Some(b) => sound += b.f(),
            None => return all.clone(),
        }
    }
    if tracks.is_empty() || sound <= 0.0 {
        return all.clone();
    }
    Json::Int((all.f() - sound).max(all.f() / 2.0) as i64)
}

/// The rates a Matroska writer noted for its tracks ("BPS", "BPS-eng"), put with the sound that names none; only when
/// all the notes together are the file's own rate within a tenth (they stay behind when a file is encoded again).
fn noted_rates(streams: &[Json], all: f64, audio: &mut [Json]) {
    let note = |s: &Json| -> Option<f64> {
        let Some(Json::Obj(tags)) = s.get("tags") else { return None };
        let (_, v) = tags.iter().find(|(k, _)| k == "BPS" || k.starts_with("BPS-"))?;
        v.as_str()?.parse::<f64>().ok().filter(|b| b.is_finite() && *b > 0.0)
    };
    let kind = |s: &Json, k: &str| s.get("codec_type").and_then(Json::as_str) == Some(k);
    let media: Vec<&Json> = streams.iter().filter(|s| kind(s, "video") || kind(s, "audio")).collect();
    let Some(sum) = media.iter().map(|s| note(s)).sum::<Option<f64>>() else { return };
    if all <= 0.0 || (sum - all).abs() > all * 0.1 {
        return;
    }
    let sound = streams.iter().filter(|s| kind(s, "audio"));
    for (s, a) in sound.zip(audio) {
        if let (Some(b), Json::Obj(a)) = (note(s), a) {
            if !a.iter().any(|(k, v)| k == "bit_rate" && v.truthy()) {
                json::set(a, "noted_bps", Json::Int(b as i64));
            }
        }
    }
}

/// sound_only(info, title, disc)'s part that needs no probe: `pic`, the
/// picture's probe (None: black)
pub fn sound_only_with(info: &Json, title: &ETitle, disc: &EDisc, pic: Option<&Json>) -> Json {
    let (num, den) = disc.fps;
    let mut out = match info {
        Json::Obj(o) => o.clone(),
        _ => vec![],
    };
    json::set(&mut out, "has_video", Json::Bool(true));
    json::set(&mut out, "fps", Json::Float(num as f64 / den as f64));
    json::set(&mut out, "interlaced", Json::Bool(false));
    json::set(&mut out, "still", title.picture.as_deref().map_or(Json::Null, Json::str));
    json::set(&mut out, "codec", Json::Null);
    match pic {
        Some(p) => {
            json::set(&mut out, "width", get(p, "width").clone());
            json::set(&mut out, "height", get(p, "height").clone());
            json::set(&mut out, "sar", p.get("sar").filter(|s| s.truthy()).cloned().unwrap_or(Json::Int(1)));
        }
        None => {
            json::set(&mut out, "width", Json::Int(disc.width));
            json::set(&mut out, "height", Json::Int(disc.height));
            json::set(&mut out, "sar", Json::Float(disc.dar * disc.height as f64 / disc.width as f64));
        }
    }
    Json::Obj(out)
}

/// The graph's inputs, filter_complex and output labels.
pub type Graph = (Vec<String>, String, Vec<String>);

impl<'a, 'h> Encoder<'a, 'h> {
    /// measure_loudness(inputs, graph, label, target)
    pub fn measure_loudness(&mut self, inputs: &[String], graph: &str, label: &str, target: &Json) -> Result<Option<Json>> {
        let files: Vec<Json> = inputs
            .iter()
            .filter(|x| pyos::isfile(x))
            .map(|x| {
                // (a curve is named after what is in it: when it was written says nothing)
                if self.caches.sound.as_deref().is_some_and(|d| pypath::dirname(x) == d) {
                    return Json::Str(pypath::basename(x));
                }
                Json::Arr(vec![
                    Json::Str(pypath::abspath(x)),
                    Json::Int(pyos::getsize(x).unwrap_or(0)),
                    Json::Str(mtime_ns(x).to_string()),
                ])
            })
            .collect();
        let key = json::dumps(&Json::Arr(vec![
            Json::Arr(inputs.iter().map(|s| Json::str(s)).collect()),
            Json::str(graph),
            Json::str(label),
            Json::Float(target.f()),
            Json::Arr(files),
        ]));
        if let Some((_, v)) = self.caches.loudness.iter().find(|(k, _)| *k == key) {
            return Ok(v.clone());
        }
        let kept = self.loudness_file(&key);
        if let Some(v) = kept.as_ref().and_then(|p| std::fs::read_to_string(p).ok()).and_then(|t| json::parse(&t).ok()) {
            let v = Some(v).filter(|v| v.truthy());
            self.caches.loudness.push((key, v.clone()));
            return Ok(v);
        }
        if self.caches.only_known {
            self.caches.missed = true;
            return Ok(None);
        }
        let fc = format!("{}{label}{}[lm]", if graph.is_empty() { String::new() } else { format!("{graph};") }, loudnorm(target, None)?);
        let mut cmd = vec![program(self.t, "ffmpeg")?, "-hide_banner".into(), "-nostdin".into()];
        cmd.extend(inputs.iter().cloned());
        cmd.extend(strs(&["-filter_complex", &fc, "-map", "[lm]", "-f", "null", "-"]));
        let p = tools::run(
            self.t,
            &cmd,
            tools::RunOpts { what: Some("ffmpeg (measuring the loudness)".into()), ..Default::default() },
        )?;
        let err = String::from_utf8_lossy(&p.stderr.unwrap_or_default()).into_owned();
        let chars: Vec<char> = err.chars().collect();
        let start = rfind(&chars, '{');
        let text = slice(&chars, start, rfind(&chars, '}') + 1);
        let mut m: Option<Json> = None;
        if let Ok(Ok(v)) = crate::pyjson::loads(&text, self.t.host.py313()) {
            let mut ok = true;
            for k in ["input_i", "input_tp", "input_lra", "input_thresh", "target_offset"] {
                match subscript(&v, k)? {
                    None => {
                        ok = false;
                        break;
                    }
                    Some(x) => match py::float_call(x) {
                        Ok(_) => {}
                        Err(e) if e.kind == "ValueError" => {
                            ok = false;
                            break;
                        }
                        Err(e) => return Err(e),
                    },
                }
            }
            if ok {
                m = Some(v);
            }
        }
        if let Some(v) = &m {
            let small = |k: &str| py::float_call(v.get(k).unwrap()).map(|x| x.abs() < 1e6);
            if !(small("input_i")? && small("input_tp")?) {
                m = None;
            }
        }
        if let Some(p) = kept {
            // (kept for the next build and the preview; that it cannot be is no reason to stop)
            let _ = soundmix::keep(&p, json::dumps(m.as_ref().unwrap_or(&Json::Null)).as_bytes());
        }
        self.caches.loudness.push((key, m.clone()));
        Ok(m)
    }

    /// audio_graph(title, probes, bd)
    pub fn audio_graph(&mut self, title: &ETitle, probes: &Json, bd: bool) -> Result<Graph> {
        if title.mix.is_some() && !title.audio_passthrough {
            return self.mix_graph(title, probes, bd, None);
        }
        let mut sources = vec![title.source.clone()];
        for (s, _) in &title.audio_tracks {
            if !sources.contains(s) {
                sources.push(s.clone());
            }
        }
        let mut extra = vec![];
        for s in &sources[1..] {
            extra.push("-i".to_string());
            extra.push(s.clone());
        }
        let (mut chains, mut labels) = (vec![], vec![]);
        for (k, (src, stream)) in title.audio_tracks.iter().enumerate() {
            let idx = sources.iter().position(|s| s == src).unwrap();
            let p = need(probes, src)?;
            let have = p.get("audio_streams").cloned().unwrap_or(Json::Int(0));
            let mut chain = if gt(&have, *stream) {
                let target = title.loudness.clone().unwrap_or(Json::Null);
                let (src, stream) = (src.clone(), *stream);
                let mut measure = || self.measure_loudness(&["-i".into(), src.clone()], "", &format!("[0:a:{stream}]"), &target);
                let fx_ = sound_filters(title, Some(&mut measure))?;
                format!("[{idx}:a:{stream}]aresample=48000{fx_},apad")
            } else {
                let layout = if title.audio_channels == 6 { "5.1" } else { "stereo" };
                format!("anullsrc=channel_layout={layout}:sample_rate=48000")
            };
            if title.audio_codec == "lpcm" && !lpcm_filter(title, bd).is_empty() {
                chain += &format!(",{}", lpcm_filter(title, bd));
            }
            chains.push(format!("{chain}[a{k}]"));
            labels.push(format!("[a{k}]"));
        }
        Ok((extra, chains.join(";"), labels))
    }

    /// clip_graph(title, probes, disc, mode, video, audio, bd): the clips joined, and what is mixed into their sound
    #[allow(clippy::too_many_arguments)]
    pub fn clip_graph(&mut self, title: &ETitle, probes: &Json, disc: &EDisc, mode: &str, video: bool, audio: bool, bd: bool) -> Result<Graph> {
        let (mut inputs, mut chains, mut pieces): (Vec<String>, Vec<String>, Vec<String>) = (vec![], vec![], vec![]);
        let layout = if title.audio_channels == 6 && title.audio_codec != "lpcm" { "5.1" } else { "stereo" };
        let fmt = format!("aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts={layout}");
        let (num, den) = title_fps(title, disc);
        let tf = title_fit(title);
        let whole = title.of_length(title.clips.iter().map(|c| c.duration.unwrap_or(0.0)).sum());
        // (each clip's own sound is read as much earlier as it is to come later: what lies before the cut is heard then,
        // not silence, and the next clip begins with its own; §558)
        let shift = soundmix::clip_shift(title);
        let mut placed = whole.clone();
        if shift != 0.0 {
            placed.audio_delay = Json::Int(0);
        }
        let (title, fades, lead, wait) = soundmix::clips_from(&placed);
        let title = &title;
        let mut sounds: Vec<Vec<String>> = vec![];
        // (its own sound muted: not read)
        let mixing = audio && title.mix.is_some();
        let own = audio && !(mixing && title.mix.as_ref().is_some_and(|m| m.own_db.is_none()));
        let audio_wanted = audio;
        let audio = own;
        // the joined picture is [cv]; what is laid over it gives [pv]; its fade is the last
        let fading = video && title.fade.of_picture();
        let mut after = None;
        for (k, c) in title.clips.iter().enumerate() {
            let info = need(probes, &c.source)?.clone();
            let Some(dur) = c.duration else {
                return raise("TypeError", "unsupported format string passed to NoneType.__format__");
            };
            let (fin, fout) = fades[k];
            if c.still() {
                inputs.extend(tools::still_input(&c.source));
                inputs.extend(strs(&["-loop", "1", "-framerate", &format!("{num}/{den}"), "-t", &fx(dur, 6), "-i", &c.source]));
            } else {
                inputs.extend(strs(&["-ss", &fx(c.start, 6), "-t", &fx(dur, 6), "-i", &c.source]));
            }
            if video {
                let mut frames = py::round_i(dur * num as f64 / den as f64);
                let fit = if c.still() && !c.look.plain() {
                    // (a look of its own is cut and turned before it is filled)
                    let fill = c.fit.clone().filter(|f| !f.is_empty()).unwrap_or_else(|| title.fit.clone()) == "fill";
                    let o = FitOpts { mode: mode.into(), pad_color: tf.pad_color.clone(), fill, look: c.look.clone(), ..Default::default() };
                    fit_filter(self.t, &info, disc, &o)?
                } else if c.still() {
                    let fill = c.fit.clone().filter(|f| !f.is_empty()).unwrap_or_else(|| title.fit.clone()) == "fill";
                    let (crop, pic) = if fill { fill_crop(&info, disc.dar)? } else { (String::new(), info.clone()) };
                    let o = FitOpts { mode: mode.into(), pad_color: tf.pad_color.clone(), ..Default::default() };
                    crop + &fit_filter(self.t, &pic, disc, &o)?
                } else {
                    let o = FitOpts { mode: mode.into(), ivtc: is_ivtc(title), look: c.look.clone(), ..Default::default() }.with_fit(&tf);
                    fit_filter(self.t, &info, disc, &o)?
                };
                let fit = if self.over.is_empty() {
                    fit
                } else {
                    // (woven once, after what is laid over the joined clips)
                    let fill = c.still().then(|| c.fit.clone().filter(|f| !f.is_empty())).flatten().unwrap_or_else(|| title.fit.clone()) == "fill";
                    let mut o = FitOpts { mode: mode.into(), ivtc: !c.still() && is_ivtc(title), look: c.look.clone(), ..Default::default() }.with_fit(&tf);
                    (o.fill, o.tone_map) = (fill, o.tone_map || c.still());
                    let whole = title.clips.iter().map(|c| c.duration.unwrap_or(0.0)).sum();
                    let o = o.with_over(&self.over, whole);
                    let (head, tail) = fit_parts(self.t, &info, disc, &o)?;
                    after = overlay_part(disc, &o, "[cv]").map(|p| format!("{p},{}{}", tail.join(","), if fading { "[pv]" } else { "[v]" }));
                    if mode == "interlaced" {
                        frames *= 2;
                    }
                    head.join(",") + ",setsar=1"
                };
                let mut fade = String::new();
                if fin != 0.0 {
                    fade += &format!("fade=t=in:st=0:d={},", fx(fin, 6));
                }
                if fout != 0.0 {
                    fade += &format!("fade=t=out:st={}:d={},", fx(dur - fout, 6), fx(fout, 6));
                }
                chains.push(format!(
                    "[{k}:v:0]setpts=PTS-STARTPTS,{fit},tpad=stop_mode=clone:stop_duration=1,trim=end_frame={frames},\
                     setpts=PTS-STARTPTS,{fade}format={}[v{k}]",
                    disc.pix()
                ));
                pieces.push(format!("[v{k}]"));
            }
            if audio {
                let has = gt(info.get("audio_streams").unwrap_or(&Json::Int(0)), 0);
                let mut own = if has { self.clip_sound(title, k)? } else { None };
                let (mut stream, mut late) = (k, String::new());
                let (read, before) = clip_reads(&info, c.start, shift);
                if (read != c.start || before > 0.0) && own.is_some() {
                    if before < dur && info.get("duration").is_none_or(|d| read < d.f() - 0.02) {
                        stream = title.clips.len() + sounds.len();
                        sounds.push(strs(&["-ss", &fx(read, 6), "-t", &fx(dur - before, 6), "-i", &c.source]));
                        if before > 0.0 {
                            late = format!(",adelay=delays={}S:all=1", py::round_i(before * 48000.0));
                        }
                    } else {
                        own = None;
                    }
                }
                let chain = match own {
                    Some(own) => format!("[{stream}:a:0]aresample=48000,asetpts=PTS-STARTPTS,{fmt}{own}{late},apad"),
                    None => format!("anullsrc=channel_layout={layout}:sample_rate=48000,{fmt}"),
                };
                let mut afade = String::new();
                if fin != 0.0 {
                    afade += &format!(",afade=t=in:st=0:d={}", fx(fin, 6));
                }
                if fout != 0.0 {
                    afade += &format!(",afade=t=out:st={}:d={}", fx(dur - fout, 6), fx(fout, 6));
                }
                chains.push(format!("{chain},atrim=end={},asetpts=PTS-STARTPTS{afade}[s{k}]", fx(dur, 6)));
                pieces.push(format!("[s{k}]"));
            }
        }
        inputs.extend(sounds.into_iter().flatten());
        let mut outs = String::new();
        if video {
            outs += if after.is_some() || fading { "[cv]" } else { "[v]" };
        }
        if audio {
            outs += "[cat]";
        }
        // (a muted title's sound alone: nothing to join, the mix is all of it)
        if video || audio || !mixing {
            chains.push(format!(
                "{}concat=n={}:v={}:a={}{outs}",
                pieces.concat(),
                title.clips.len(),
                video as i64,
                audio as i64
            ));
        }
        let joined = if after.is_some() { "[pv]" } else { "[cv]" };
        chains.extend(after);
        if fading {
            chains.push(format!("{joined}null{}[v]", soundmix::picture_fade(&title.fade, title.length, (num, den), false)));
        }
        let mut labels = if video { vec!["[v]".to_string()] } else { vec![] };
        if audio_wanted {
            let mut cat = "[cat]";
            if mixing {
                let first = inputs.iter().filter(|x| *x == "-i").count();
                let bed = self.bed(title, probes, first, None)?;
                inputs.extend(bed.inputs.iter().cloned());
                chains.extend(bed.chains.iter().cloned());
                chains.extend(self.mixed(title, probes, 0, own.then(|| format!("[cat]{lead}")), wait, &bed)?);
                cat = "[mix0]";
            }
            let tail = if title.audio_codec == "lpcm" { lpcm_filter(title, bd) } else { String::new() };
            let tail = if tail.is_empty() { tail } else { format!(",{tail}") };
            let mut measure = || self.measure_clips(&whole, probes, disc, mode);
            let fx_ = sound_filters(title, Some(&mut measure))?;
            chains.push(format!("{cat}anull{fx_}{tail}[a0]"));
            labels.push("[a0]".into());
        }
        Ok((inputs, chains.join(";"), labels))
    }

    /// _measure_clips(title, probes, disc, mode)
    pub fn measure_clips(&mut self, title: &ETitle, probes: &Json, disc: &EDisc, mode: &str) -> Result<Option<Json>> {
        let mut plain = title.clone();
        plain.audio_codec = "ac3".into();
        plain.from = 0.0;
        if title.mixes() {
            plain.measuring = true;             // (where the own sound lies is part of the mix)
        } else {
            plain.audio_delay = Json::Int(0);
            plain.mix = None;
        }
        plain.fade = soundmix::Fade::default();
        plain.audio_gain = Json::Float(0.0);
        plain.loudness = None;
        let (inputs, graph, _) = self.clip_graph(&plain, probes, disc, mode, false, true, false)?;
        let target = title.loudness.clone().unwrap_or(Json::Null);
        self.measure_loudness(&inputs, &graph, "[a0]", &target)
    }

    /// sound_only(info, title, disc)
    pub fn sound_only(&mut self, info: &Json, title: &ETitle, disc: &EDisc) -> Result<Json> {
        let pic = match title.picture.as_deref().filter(|p| !p.is_empty()) {
            Some(p) => Some(self.probe(p)?),
            None => None,
        };
        Ok(sound_only_with(info, title, disc, pic.as_ref()))
    }

    /// longest_gop(path, seconds)
    pub fn longest_gop(&mut self, path: &str, seconds: &Json) -> Result<Option<i64>> {
        let mut cmd = vec![program(self.t, "ffprobe")?];
        cmd.extend(strs(&[
            "-v",
            "error",
            "-read_intervals",
            &format!("%+{}", seconds.to_str()),
            "-select_streams",
            "v:0",
            "-show_entries",
            "packet=flags",
            "-of",
            "csv=p=0",
            path,
        ]));
        let Some((rc, out, _)) = run_text(self.t, &cmd, 120)? else { return Ok(None) };
        let flags: Vec<String> = crate::chapterfile::splitlines(&out)
            .iter()
            .map(|l| unicode::strip(l).to_string())
            .filter(|l| !l.is_empty())
            .collect();
        let keys: Vec<i64> = flags.iter().enumerate().filter(|(_, f)| f.contains('K')).map(|(i, _)| i as i64).collect();
        if rc != 0 || keys.is_empty() {
            return Ok(None);
        }
        let gaps: Vec<i64> = keys.windows(2).map(|w| w[1] - w[0]).collect();
        Ok(Some(if gaps.is_empty() { flags.len() as i64 - keys[0] } else { *gaps.iter().max().unwrap() }))
    }

    /// audio_rates(path, stream): (average, highest over a second)
    pub fn audio_rates(&mut self, path: &str, stream: i64) -> Result<Option<(i64, i64)>> {
        let meta = std::fs::metadata(path).map_err(|e| pypath::os_error(&e, path))?;
        let key = format!("{}\0{}\0{}\0{stream}", pypath::abspath(path), meta.len(), mtime_ns(path));
        if let Some((_, v)) = self.caches.rates.iter().find(|(k, _)| *k == key) {
            return Ok(*v);
        }
        let mut cmd = vec![program(self.t, "ffprobe")?];
        cmd.extend(strs(&[
            "-v",
            "error",
            "-select_streams",
            &format!("a:{stream}"),
            "-show_entries",
            "packet=pts_time,size",
            "-of",
            "csv=p=0",
            path,
        ]));
        let Some((rc, out, _)) = run_text(self.t, &cmd, 3600)? else { return Ok(None) };
        let mut seconds: Vec<(i64, i64)> = vec![];
        let (mut first, mut last): (Option<f64>, Option<f64>) = (None, None);
        for line in crate::chapterfile::splitlines(&out) {
            let f: Vec<&str> = line.split(',').collect();
            let ok = f.len() >= 2 && {
                let s = unicode::strip(f[1]);
                !s.is_empty() && s.chars().all(unicode::digit)
            };
            let (t, size) = if ok {
                let t = float_pos(Some(&Json::str(f[0])))?;
                (t, i(&py::int_of(f[1])?))
            } else {
                (None, 0)
            };
            let Some(t) = t else { continue };
            let sec = py::float_to_int(t.trunc())?;
            let sec = i(&sec);
            match seconds.iter_mut().find(|(k, _)| *k == sec) {
                Some(e) => e.1 += size * 8,
                None => seconds.push((sec, size * 8)),
            }
            first = Some(first.map_or(t, |f| py::min2(f, t)));
            last = Some(last.map_or(t, |l| py::max2(l, t)));
        }
        if rc != 0 || seconds.is_empty() || last.unwrap() <= first.unwrap() {
            return Ok(None);
        }
        let total: i64 = seconds.iter().map(|(_, v)| v).sum();
        let out = Some(((total as f64 / (last.unwrap() - first.unwrap())).trunc() as i64, seconds.iter().map(|(_, v)| *v).max().unwrap()));
        self.caches.rates.push((key, out));
        Ok(out)
    }

    /// encode_title(title, info, disc, video_bps, out_path, work, ...)
    #[allow(clippy::too_many_arguments)]
    pub fn encode_title(
        &mut self,
        title: &ETitle,
        info: &Json,
        disc: &EDisc,
        video_bps: &Json,
        out_path: &str,
        work: &str,
        two_pass: bool,
        on_progress: Progress,
        probes: Option<&Json>,
        frames: Option<i64>,
    ) -> Result<String> {
        self.overlays(title, disc, work)?;
        self.encode_title_inner(title, info, disc, video_bps, out_path, work, two_pass, on_progress, probes, frames)?;
        if title.transcode {
            // (pulldown.rs raises the message alone, which its own parity
            // cases compare; the Python's OncemoreError has this hint too)
            crate::pulldown::progressive_program_stream(out_path).map_err(|mut e| {
                if e.kind == "OncemoreError" && !e.message.contains("\0\0") {
                    let hint = Json::Obj(vec![(
                        "hint".into(),
                        Json::str("Build again: the stream is written anew; if it is damaged again, the encoder is at fault."),
                    )]);
                    e.message = format!("{}\0\0{}", e.message, crate::json::dumps(&hint));
                }
                e
            })?;
        }
        Ok(out_path.into())
    }

    #[allow(clippy::too_many_arguments)]
    fn encode_title_inner(
        &mut self,
        title: &ETitle,
        info: &Json,
        disc: &EDisc,
        video_bps: &Json,
        out_path: &str,
        work: &str,
        two_pass: bool,
        mut on_progress: Progress,
        probes: Option<&Json>,
        frames: Option<i64>,
    ) -> Result<()> {
        if !info.get("has_video").is_some_and(|x| x.truthy()) {
            return oncemore(
                "OncemoreError",
                format!("title {}: {} has no video stream", py::repr_str(&title.id), title.source),
                vec![
                    ("code", Json::str("title_no_video")),
                    ("params", Json::Obj(vec![("title".into(), Json::Str(title.id.clone()))])),
                ],
            );
        }
        let duration = match need(info, "duration")? {
            Json::Null => f64::NAN,
            d => fl(d)?,
        };
        let target = if disc.standard == "NTSC" { "ntsc-dvd" } else { "pal-dvd" };
        let title = &title.of_length(duration);
        let mut probes: Vec<(String, Json)> = match probes {
            Some(Json::Obj(o)) => o.clone(),
            _ => vec![],
        };
        if !probes.iter().any(|(k, _)| *k == title.source) {
            probes.push((title.source.clone(), info.clone()));
        }
        let mode = title.video_mode.clone().filter(|m| !m.is_empty()).unwrap_or_else(|| "progressive".into());
        if !title.clips.is_empty() {
            for c in &title.clips {
                // (every clip is probed, even one already in `probes`:
                // setdefault's value is worked out first)
                let p = self.probe(&c.source)?;
                if !probes.iter().any(|(k, _)| *k == c.source) {
                    probes.push((c.source.clone(), p));
                }
            }
        }
        if let Some(made) = self.picture.take() {
            let (mut args, maps, _) = self.new_sound(title, &Json::Obj(probes), disc, &mode, false, &made)?;
            args.extend(maps);
            args.extend(strs(&["-c:v", "copy"]));
            args.extend(audio_args(&title.audio_codec, &title.audio_bitrate, false, title.audio_channels, title.lpcm_depth));
            args.extend(strs(&["-f", "dvd", "-muxrate", "10080000", "-packetsize", "2048", "-t", &f3(duration)?, out_path]));
            let log = pypath::join(&pypath::join(work, "logs"), &format!("title-{}.log", title.id));
            return self.run_ffmpeg(&args, duration, &log, on_progress, Some(work), &format!("ffmpeg (title {}, its sound)", title.id), None);
        }
        if !title.clips.is_empty() {
            return self.encode_clips(title, disc, video_bps, out_path, work, two_pass, on_progress, &Json::Obj(probes), duration, target, &mode);
        }
        let probes = Json::Obj(probes);
        let (extra, graph, labels) = self.audio_graph(title, &probes, false)?;
        let mut inputs = strs(&["-i", &title.source]);
        inputs.extend(extra.iter().cloned());
        let (amap, acodec) = if title.audio_passthrough {
            let mut sources = vec![title.source.clone()];
            sources.extend(extra.iter().skip(1).step_by(2).cloned());
            let mut amap = vec![];
            for (src, stream) in &title.audio_tracks {
                let k = sources.iter().position(|s| s == src).unwrap();
                amap.push("-map".to_string());
                amap.push(format!("{k}:a:{stream}"));
            }
            (amap, copy_args(title))
        } else {
            let mut amap = strs(&["-filter_complex", &graph]);
            for lab in &labels {
                amap.push("-map".into());
                amap.push(lab.clone());
            }
            (amap, audio_args(&title.audio_codec, &title.audio_bitrate, false, title.audio_channels, title.lpcm_depth))
        };
        let logdir = pypath::join(work, "logs");
        if !title.transcode {
            let film = is_film(info, disc)?;
            let vcopy = strs(&["-map", "0:v:0", "-c:v", "copy"]);
            if film || title.captions.as_deref().is_some_and(|c| !c.is_empty()) {
                return self.pulldown_mux(title, &inputs, &vcopy, &amap, &acodec, duration, out_path, work, on_progress, film);
            }
            // (pictures without a time of their own, in an .m2v or several to a packet, get one: the DVD muxer starts no
            // navigation pack at one without; §541)
            let mut args = strs(&["-fflags", "+genpts"]);
            args.extend(inputs.iter().cloned());
            args.extend(vcopy);
            args.extend(amap);
            args.extend(acodec);
            args.extend(strs(&["-f", "dvd", "-muxrate", "10080000", "-packetsize", "2048", "-t", &f3(duration)?, out_path]));
            return self.run_ffmpeg(
                &args,
                duration,
                &pypath::join(&logdir, &format!("title-{}.log", title.id)),
                on_progress,
                Some(work),
                &format!("ffmpeg (title {}, picture copied)", title.id),
                None,
            );
        }
        let mut vin = "0:v:0".to_string();
        if info.get("still").is_some() {
            inputs.extend(still_input(info, disc.fps, duration, (disc.width, disc.height))?);
            vin = format!("{}:v:0", inputs.iter().filter(|a| *a == "-i").count() - 1);
        }
        let o = FitOpts { mode: mode.clone(), ivtc: is_ivtc(title), look: title.look.clone(), ..Default::default() }.with_fit(&title_fit(title)).with_over(&self.over, duration);
        let fade = soundmix::picture_fade(&title.fade, title.length, title_fps(title, disc), true);
        let mut video = vec!["-map".to_string(), vin, "-vf".into(), fit_filter(self.t, info, disc, &o)? + &fade];
        video.extend(self.video_args(title, disc, video_bps, target, &mode)?);
        if let Some(f) = frames.filter(|f| *f != 0) {
            video.push("-frames:v".into());
            video.push(f.to_string());
        }
        let passlog = pypath::join(work, &format!("{}-pass", title.id));
        let passes = if two_pass { 2.0 } else { 1.0 };
        if two_pass {
            let mut args = inputs.clone();
            args.extend(video.iter().cloned());
            args.extend(strs(&["-pass", "1", "-passlogfile", &passlog, "-an", "-f", "null", DEVNULL]));
            let mut p0 = on_progress.as_deref_mut().map(|cb| move |f: f64| cb(f / passes));
            self.run_ffmpeg(
                &args,
                duration,
                &pypath::join(&logdir, &format!("title-{}-pass1.log", title.id)),
                p0.as_mut().map(|c| c as &mut dyn FnMut(f64)),
                Some(work),
                &format!("ffmpeg (title {}, pass 1)", title.id),
                None,
            )?;
            video.extend(strs(&["-pass", "2", "-passlogfile", &passlog]));
        }
        let lastp = passes - 1.0;
        let mut pl = on_progress.as_deref_mut().map(|cb| move |f: f64| cb((lastp + f) / passes));
        let pl = pl.as_mut().map(|c| c as &mut dyn FnMut(f64));
        if mode == "pulldown" || title.captions.as_deref().is_some_and(|c| !c.is_empty()) {
            return self.pulldown_mux(title, &inputs, &video, &amap, &acodec, duration, out_path, work, pl, mode == "pulldown");
        }
        let mut args = inputs.clone();
        args.extend(video);
        args.extend(amap);
        args.extend(acodec);
        args.extend(strs(&["-t", &f3(duration)?, out_path]));
        self.run_ffmpeg(
            &args,
            duration,
            &pypath::join(&logdir, &format!("title-{}.log", title.id)),
            pl,
            Some(work),
            &format!("ffmpeg (title {})", title.id),
            None,
        )
    }

    #[allow(clippy::too_many_arguments)]
    fn encode_clips(
        &mut self,
        title: &ETitle,
        disc: &EDisc,
        video_bps: &Json,
        out_path: &str,
        work: &str,
        two_pass: bool,
        mut on_progress: Progress,
        probes: &Json,
        duration: f64,
        target: &str,
        mode: &str,
    ) -> Result<()> {
        let (inputs, graph, _) = self.clip_graph(title, probes, disc, mode, true, true, false)?;
        let (_, vgraph, _) = self.clip_graph(title, probes, disc, mode, true, false, false)?;
        let (_, agraph, _) = self.clip_graph(title, probes, disc, mode, false, true, false)?;
        let acodec = audio_args(&title.audio_codec, &title.audio_bitrate, false, title.audio_channels, title.lpcm_depth);
        let mut venc = self.video_args(title, disc, video_bps, target, mode)?;
        let mut vonly = strs(&["-filter_complex", &vgraph, "-map", "[v]"]);
        vonly.extend(venc.iter().cloned());
        let passlog = pypath::join(work, &format!("{}-pass", title.id));
        let logdir = pypath::join(work, "logs");
        let passes = if two_pass { 2.0 } else { 1.0 };
        if two_pass {
            let mut args = inputs.clone();
            args.extend(vonly.iter().cloned());
            args.extend(strs(&["-pass", "1", "-passlogfile", &passlog, "-f", "null", DEVNULL]));
            let mut p0 = on_progress.as_deref_mut().map(|cb| move |f: f64| cb(f / passes));
            self.run_ffmpeg(
                &args,
                duration,
                &pypath::join(&logdir, &format!("title-{}-pass1.log", title.id)),
                p0.as_mut().map(|c| c as &mut dyn FnMut(f64)),
                Some(work),
                &format!("ffmpeg (title {}, pass 1)", title.id),
                None,
            )?;
            venc.extend(strs(&["-pass", "2", "-passlogfile", &passlog]));
            vonly.extend(strs(&["-pass", "2", "-passlogfile", &passlog]));
        }
        let lastp = passes - 1.0;
        let mut pl = on_progress.as_deref_mut().map(|cb| move |f: f64| cb((lastp + f) / passes));
        let pl = pl.as_mut().map(|c| c as &mut dyn FnMut(f64));
        if mode == "pulldown" || title.captions.as_deref().is_some_and(|c| !c.is_empty()) {
            let amap = strs(&["-filter_complex", &agraph, "-map", "[a0]"]);
            return self.pulldown_mux(title, &inputs, &vonly, &amap, &acodec, duration, out_path, work, pl, mode == "pulldown");
        }
        let mut args = inputs.clone();
        args.extend(strs(&["-filter_complex", &graph, "-map", "[v]", "-map", "[a0]"]));
        args.extend(venc);
        args.extend(acodec);
        args.extend(strs(&["-t", &f3(duration)?, out_path]));
        self.run_ffmpeg(
            &args,
            duration,
            &pypath::join(&logdir, &format!("title-{}.log", title.id)),
            pl,
            Some(work),
            &format!("ffmpeg (title {})", title.id),
            None,
        )
    }

    /// _video_args(title, disc, video_bps, target, mode)
    pub fn video_args(&mut self, title: &ETitle, disc: &EDisc, video_bps: &Json, target: &str, mode: &str) -> Result<Vec<String>> {
        let fps = title_fps(title, disc);
        let fpsj = [Json::Int(fps.0), Json::Int(fps.1)];
        let mut times: Vec<Json> = vec![];
        let bt: Vec<Json> = project::button_times(&title.buttons).into_iter().map(Json::Float).collect();
        for t in title.chapters.iter().chain(bt.iter()) {
            if !times.iter().any(|x| json::py_eq(x, t)) {
                times.push(t.clone());
            }
        }
        times.sort_by(|a, b| py::json_cmp(a, b).unwrap_or(std::cmp::Ordering::Equal));
        let (keys, _) = project::chapter_points(&times, &fpsj)?;
        let keyframes = key_frame_list(&keys);
        let mut video = strs(&[
            "-target",
            target,
            "-aspect",
            &disc.aspect,
            "-b:v",
            &video_bps.to_str(),
            "-maxrate",
            &peak_bitrate(title.audio_bps()).to_string(),
            "-bufsize",
            "1835008",
            "-g",
            &project::gop_limits(&fpsj)?.0.to_string(),
            "-sc_threshold",
            "1000000000",
        ]);
        if mode == "interlaced" {
            video.extend(strs(&["-flags", "+ilme+ildct", "-alternate_scan", "1"]));
        } else if mode == "pulldown" {
            video.extend(strs(&["-r", &format!("{}/{}", fps.0, fps.1)]));
        }
        if !keyframes.is_empty() {
            video.extend(strs(&["-force_key_frames", &keyframes]));
        }
        video.extend(color_args(disc));
        Ok(video)
    }

    /// _pulldown_mux(title, inputs, video, amap, acodec, duration, ...)
    #[allow(clippy::too_many_arguments)]
    fn pulldown_mux(
        &mut self,
        title: &ETitle,
        inputs: &[String],
        video: &[String],
        amap: &[String],
        acodec: &[String],
        duration: f64,
        out_path: &str,
        work: &str,
        progress: Progress,
        pulldown_flags: bool,
    ) -> Result<()> {
        let n = inputs.iter().filter(|a| *a == "-i").count();
        let logdir = pypath::join(work, "logs");
        let m2v = pypath::join(work, &format!("{}.m2v", title.id));
        let mut args = inputs.to_vec();
        args.extend(video.iter().cloned());
        args.extend(strs(&["-an", "-t", &f3(duration)?, "-f", "mpeg2video", &m2v]));
        self.run_ffmpeg(
            &args,
            duration,
            &pypath::join(&logdir, &format!("title-{}.log", title.id)),
            progress,
            Some(work),
            &format!("ffmpeg (title {})", title.id),
            None,
        )?;
        if pulldown_flags {
            crate::pulldown::patch_file(&m2v)?;
        }
        if let Some(cc) = title.captions.as_deref().filter(|c| !c.is_empty()) {
            let loaded = captions::load(self.cc, cc, &title.captions_offset, &Json::str("bottom"), &Json::str("NTSC"))?;
            let schedule = match &loaded {
                Json::Arr(a) if !a.is_empty() => a[0].clone(),
                other => other.clone(),
            };
            captions::inject_file(self.cc, &m2v, &schedule)?;
        }
        let mut args = inputs.to_vec();
        args.extend(strs(&["-fflags", "+genpts", "-i", &m2v, "-map", &format!("{n}:v:0"), "-c:v", "copy"]));
        args.extend(amap.iter().cloned());
        args.extend(acodec.iter().cloned());
        args.extend(strs(&["-f", "dvd", "-muxrate", "10080000", "-packetsize", "2048", "-t", &f3(duration)?, out_path]));
        self.run_ffmpeg(
            &args,
            duration,
            &pypath::join(&logdir, &format!("title-{}-mux.log", title.id)),
            None,
            Some(work),
            &format!("ffmpeg (title {}, mux)", title.id),
            None,
        )?;
        pyos::remove(&m2v)
    }

    /// extract_thumbnail(source, info, disc, time, size, out_path, log, fit)
    #[allow(clippy::too_many_arguments)]
    pub fn extract_thumbnail(
        &mut self,
        source: &str,
        info: &Json,
        disc: &EDisc,
        time: f64,
        size: (i64, i64),
        out_path: &str,
        log: &str,
        fit: Option<&Fit>,
        look: &Look,
    ) -> Result<String> {
        let end = match info.get("duration").filter(|d| d.truthy()) {
            Some(d) => fl(d)?,
            None => time + 1.0,
        };
        let t = py::max2(0.0, py::min2(time, end - 0.2));
        let (w, h) = size;
        let mut o = FitOpts { fps: false, look: look.clone(), ..Default::default() };
        if let Some(f) = fit {
            o = o.with_fit(f);
        }
        let vf = fit_filter(self.t, info, disc, &o)?
            + &format!(
                ",scale=iw*sar:ih,setsar=1,scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
            );
        let ffmpeg = self.t.find("ffmpeg");
        let cmd = vec![
            ffmpeg.clone().unwrap_or_else(|| "None".into()),
            "-hide_banner".into(),
            "-nostdin".into(),
            "-y".into(),
            "-ss".into(),
            fx(t, 3),
            "-i".into(),
            source.into(),
            "-frames:v".into(),
            "1".into(),
            "-vf".into(),
            vf,
            out_path.into(),
        ];
        if ffmpeg.is_none() {
            // (as Python's goes: the log begun with the command line, then
            // Popen's TypeError for its None)
            if !log.is_empty() {
                pyos::makedirs(&pypath::dirname(log), true)?;
                pyos::write(log, tools::command_line(&cmd).as_bytes())?;
            }
            return raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType");
        }
        tools::run(
            self.t,
            &cmd,
            tools::RunOpts {
                log: Some(log.into()),
                what: Some("ffmpeg (thumbnail)".into()),
                timeout: Some(Json::Int(600)),
                ..Default::default()
            },
        )?;
        Ok(out_path.into())
    }
}
