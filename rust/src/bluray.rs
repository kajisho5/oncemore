//! oncemore.bluray: the Blu-ray build around bdmvkit (DECISIONS §53, §108),
//! ported with Python's behaviour (DECISIONS §420): the picture's formats
//! and rates, the bitrate plan, a source's H.264 used as it is (its
//! parameter set read, the checks), the x264 and hardware encoder's
//! options, the encode of a title or a link transition into a BDAV stream
//! (ffmpeg run through encode's `run_ffmpeg`, its null packets left out by
//! `drop_nulls`), the hardware encoder's output read back, and the project
//! as a bdmvkit `Program`, its navigation and the BDMV folder written by
//! the bdmvkit crate (rust/vendor, §415).
//!
//! What the Python reads off a project.Title duck-typed is a `BdTitle`:
//! encode's `ETitle` and the fields build.inspect sets (bd_copy, dts_hd,
//! audio_peak_bps), the tracks' languages, the subtitles, the end action,
//! the keys it does not allow and whether it is a slideshow advanced by
//! hand. Programs are run through `tools::Host` as encode runs them.

use bdmvkit::formats::{AUDIO_PID, CODING_AC3, CODING_DTS, CODING_DTSHD, CODING_DTSHD_MA, CODING_LPCM, IG_PID, PG_PID, PMT_PID, TS_RATE, VIDEO_PID};
use bdmvkit::program::{self as bp, Program};
use bdmvkit::py::Num;

use crate::bdfit;
use crate::h264disc;
use crate::encode::{self, EDisc, ETitle, Encoder, FitOpts, Progress, Through};
use crate::errors::{oncemore, raise, PyErr, Result};
use crate::json::{self, Json};
use crate::model::{self, Project};
use crate::bdkind::{kind, known};
use crate::uhd::{self, Made};
use crate::py;
use crate::pypath;
use crate::tools::{self, Tools};
use crate::unicode;

pub const CAPACITY: [(&str, i64); 2] = [("BD25", 25_025_314_816), ("BD50", 50_050_629_632)];
pub const MIN_VIDEO_BPS: i64 = 4_000_000;
pub const MENU_AUDIO_BPS: i64 = 192_000;
pub const DISC_SAFETY: f64 = 0.03;
pub const CRF: i64 = 19;
pub const MAX_VIDEO_BPS: i64 = bdmvkit::formats::MAX_VIDEO_BPS;
/// formats.VBV_BUFFER: the coded picture buffer at level 4.1
pub const VBV_BUFFER: i64 = 30_000_000;
pub const WIDTH: i64 = 1920;
pub const HEIGHT: i64 = 1080;
pub const HIGH_PROFILES: [i64; 13] = [100, 110, 122, 244, 44, 83, 86, 118, 128, 138, 139, 134, 135];
pub const COPY_BSF: &str = "h264_mp4toannexb,filter_units=remove_types=9,dump_extra=freq=keyframe";
pub const MUX_RATE: i64 = TS_RATE * 8;
pub const NULL_PID: usize = 0x1FFF;
pub const HW_ENCODER: &str = "h264_videotoolbox";
pub const HW_AVERAGE: f64 = 0.75;
/// what of a player's 48 Mbit/s the streams themselves may take
pub const STREAMS_BPS: i64 = TS_RATE * 8 * 184 / 192 * 99 / 100;

/// formats.LANGS: ISO 639-1 to the disc's ISO 639-2/B
const LANGS: [(&str, &str); 40] = [
    ("ar", "ara"), ("bg", "bul"), ("ca", "cat"), ("cs", "cze"), ("da", "dan"), ("de", "ger"),
    ("el", "gre"), ("en", "eng"), ("es", "spa"), ("et", "est"), ("fa", "per"), ("fi", "fin"),
    ("fr", "fre"), ("he", "heb"), ("hi", "hin"), ("hr", "hrv"), ("hu", "hun"), ("id", "ind"),
    ("is", "ice"), ("it", "ita"), ("ja", "jpn"), ("ko", "kor"), ("lt", "lit"), ("lv", "lav"),
    ("ms", "may"), ("nl", "dut"), ("no", "nor"), ("pl", "pol"), ("pt", "por"), ("ro", "rum"),
    ("ru", "rus"), ("sk", "slo"), ("sl", "slv"), ("sr", "srp"), ("sv", "swe"), ("th", "tha"),
    ("tr", "tur"), ("uk", "ukr"), ("vi", "vie"), ("zh", "chi"),
];

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|s| s.to_string()).collect()
}

fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// An OncemoreError's message, without what it carries after it.
pub fn message_of(e: &PyErr) -> String {
    e.message.split('\0').next().unwrap_or("").to_string()
}

/// formats.lang3(code)
pub fn lang3(code: &Json) -> Result<String> {
    let code = match code {
        Json::Str(s) => s.to_lowercase(),
        c if !c.truthy() => String::new(),
        c => return raise("AttributeError", format!("'{}' object has no attribute 'lower'", c.class())),
    };
    Ok(LANGS.iter().find(|l| l.0 == code).map_or("und", |l| l.1).to_string())
}

/// formats.CODECS[name]
fn codec(name: &str) -> Result<i64> {
    match name {
        "ac3" => Ok(CODING_AC3),
        "lpcm" => Ok(CODING_LPCM),
        "dts" => Ok(CODING_DTS),
        "dtshd" => Ok(CODING_DTSHD),
        "dtshd_ma" => Ok(CODING_DTSHD_MA),
        other => raise("KeyError", py::repr_str(other)),
    }
}

// -- what the Python reads off the disc and the titles -----------------------------

/// The parts of a project.Disc the Blu-ray build reads.
#[derive(Clone, Debug)]
pub struct BdDisc {
    pub standard: String,
    pub fps: (i64, i64),
    /// disc.bluray_video: "1080" or "720"
    pub video: String,
    /// disc.bluray_quality (x264's CRF)
    pub quality: Json,
    pub hardware: bool,
    /// disc.bluray_end_black: seconds of black after a title (§488)
    pub end_black: i64,
    // 2.0 uhd
    /// what this picture is written as on a 4K disc (for_title sets it)
    pub made: Option<Made>,
}

impl BdDisc {
    pub fn from_json(v: &Json) -> BdDisc {
        let fps = v.get("fps").and_then(|f| f.as_arr()).cloned().unwrap_or_default();
        BdDisc {
            standard: v.get("standard").and_then(|x| x.as_str()).unwrap_or("NTSC").to_string(),
            fps: (fps.first().map_or(30000, |x| x.f() as i64), fps.get(1).map_or(1001, |x| x.f() as i64)),
            video: v.get("bluray_video").map_or("1080".into(), |x| x.to_str()),
            quality: v.get("bluray_quality").cloned().unwrap_or(Json::Int(CRF)),
            hardware: v.get("bluray_hardware").is_some_and(|x| x.truthy()),
            end_black: v.get("bluray_end_black").map_or(8, |x| x.f() as i64),
            made: None,
        }
    }

    pub fn of(d: &model::Disc) -> BdDisc {
        BdDisc {
            standard: d.standard.clone(),
            fps: d.fps(),
            video: d.bluray_video.as_str().map_or_else(|| d.bluray_video.to_str(), str::to_string),
            quality: d.bluray_quality.clone(),
            hardware: d.bluray_hardware,
            end_black: d.bluray_end_black.f() as i64,
            made: None,
        }
    }

    /// The disc as this title's picture sees it: its own kind (bdkind), if it
    /// has one
    pub fn for_title(&self, t: &BdTitle) -> BdDisc {
        let mut d = BdDisc { video: t.video.clone().unwrap_or_else(|| self.video.clone()), ..self.clone() };
        if let Some(m) = &t.uhd {
            d.fps = m.rate;
            d.made = Some(m.clone());
        }
        d
    }
}

/// The parts of a project.Title the Blu-ray build reads.
#[derive(Clone, Debug)]
pub struct BdTitle {
    pub e: ETitle,
    pub bd_copy: bool,
    /// ... with its headers written as a Blu-ray's (h264disc, §478)
    pub bd_headers: bool,
    /// per sound track, (kind, rate) of a DTS-HD stream kept whole, or None
    pub dts_hd: Vec<Json>,
    pub audio_peak_bps: Json,
    /// each sound track's (lang, default)
    pub tracks: Vec<(Json, Json)>,
    /// each subtitle track's (lang, default, forced)
    pub subtitles: Vec<(Json, Json, Json)>,
    pub end_action: Option<String>,
    pub prohibit: Vec<String>,
    /// a slideshow advanced by hand
    pub hold: bool,
    // 2.0 avchd
    /// its own kind of picture (bdkind), and the most its picture may take
    pub video: Option<String>,
    pub max_bps: Option<i64>,
    // 2.0 uhd
    pub uhd: Option<Made>,
}

impl BdTitle {
    /// A title from its fields as JSON (project.Title's names).
    pub fn from_json(v: &Json) -> BdTitle {
        let list = |k: &str| v.get(k).and_then(|x| x.as_arr()).cloned().unwrap_or_default();
        let field = |x: &Json, k: &str, d: Json| x.get(k).cloned().unwrap_or(d);
        BdTitle {
            e: ETitle::from_json(v),
            bd_copy: v.get("bd_copy").is_some_and(|x| x.truthy()),
            bd_headers: v.get("bd_headers").is_some_and(|x| x.truthy()),
            dts_hd: list("dts_hd"),
            audio_peak_bps: v.get("audio_peak_bps").cloned().unwrap_or(Json::Int(0)),
            tracks: list("audio_tracks")
                .iter()
                .map(|t| (field(t, "lang", Json::Null), field(t, "default", Json::Bool(false))))
                .collect(),
            subtitles: list("subtitles")
                .iter()
                .map(|s| {
                    (field(s, "lang", Json::Null), field(s, "default", Json::Bool(false)), field(s, "forced", Json::Bool(false)))
                })
                .collect(),
            end_action: match v.get("end_action") {
                None => Some("stop".into()),
                Some(x) => x.as_str().map(str::to_string),
            },
            prohibit: list("prohibit").iter().map(|x| x.to_str()).collect(),
            hold: v
                .get("slideshow")
                .is_some_and(|s| s.truthy() && s.get("advance").and_then(|a| a.as_str()) == Some("manual")),
            video: v.get("bd_video").and_then(Json::as_str).map(str::to_string),
            max_bps: match v.get("bd_max_bps") {
                Some(Json::Int(i)) => Some(*i),
                _ => None,
            },
            uhd: v.get("uhd").and_then(Made::from_json),
        }
    }

    /// A built project's title, with what build.inspect sets (`extra`:
    /// video_mode, bd_copy, dts_hd, audio_peak_bps, lpcm_depth...).
    pub fn of(t: &model::Title, extra: &Json) -> BdTitle {
        let mut v = t.to_json();
        if let (Json::Obj(items), Json::Obj(more)) = (&mut v, extra) {
            for (k, x) in more {
                json::set(items, k, x.clone());
            }
        }
        let mut b = BdTitle::from_json(&v);
        // (drawn when it is encoded, not said in the call; §492)
        b.e.overlays = t.overlays.clone();
        b
    }

    /// What its picture is besides its rate: titles alike in it share the
    /// black after them
    pub fn like(&self) -> String {
        let range = self.uhd.as_ref().map_or("", |m| m.range.name());
        self.video.clone().unwrap_or_default() + range
    }

    /// title.audio_bps
    pub fn audio_bps(&self) -> i64 {
        self.e.audio_bps()
    }
}

// -- the picture --------------------------------------------------------------------

/// frame_size(disc): (width, height) of the disc's picture
pub fn frame_size(video: &str) -> Result<(i64, i64)> {
    let k = kind(video)?;
    Ok((k.width, k.height))
}

/// bd_fps(fps, disc): 720p doubles 25 and 29.97
pub fn bd_fps(fps: (i64, i64), video: &str) -> (i64, i64) {
    known(video).fps(fps)
}

fn lookup(video: &str, rate: (i64, i64)) -> Option<(i64, i64)> {
    known(video).codes(rate)
}

/// bd_format(fps, disc): (video_format, frame_rate) codes
pub fn bd_format(fps: (i64, i64), video: &str) -> Result<(i64, i64)> {
    let rate = bd_fps(fps, video);
    match lookup(video, rate) {
        Some(c) => Ok(c),
        None => oncemore("OncemoreError", format!("{}/{} fps has no Blu-ray format", rate.0, rate.1), vec![]),
    }
}

/// interlaced_format(fps, disc): 1080i
pub fn interlaced_format(fps: (i64, i64), video: &str) -> Result<bool> {
    Ok(bd_format(fps, video)?.0 == 4)
}

/// hd_frame(disc, fps): the HD picture as encode's disc
pub fn hd_frame(disc: &BdDisc, fps: Option<(i64, i64)>) -> Result<EDisc> {
    let (w, h) = frame_size(&disc.video)?;
    let range = known(&disc.video).hevc.then(|| disc.made.as_ref().map_or(uhd::Range::Sdr, |m| m.range));
    Ok(EDisc {
        standard: disc.standard.clone(),
        width: w,
        height: h,
        fps: bd_fps(fps.unwrap_or(disc.fps), &disc.video),
        dar: 16.0 / 9.0,
        aspect: "16:9".into(),
        matrix: Some(range.map_or("bt709", |r| r.matrix()).into()),
        range,
    })
}

// -- the plan -----------------------------------------------------------------------

/// A number as Python keeps it (an int stays one until a float meets it).
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum N {
    I(i64),
    F(f64),
}

impl N {
    pub fn of(v: &Json) -> Result<N> {
        match v {
            Json::Int(i) => Ok(N::I(*i)),
            Json::Bool(b) => Ok(N::I(*b as i64)),
            Json::Float(x) => Ok(N::F(*x)),
            other => raise("TypeError", format!("unsupported operand type(s): '{}'", other.class())),
        }
    }

    pub fn f(self) -> f64 {
        match self {
            N::I(i) => i as f64,
            N::F(x) => x,
        }
    }

    pub fn json(self) -> Json {
        match self {
            N::I(i) => Json::Int(i),
            N::F(x) => Json::Float(x),
        }
    }

    fn add(self, o: N) -> N {
        match (self, o) {
            (N::I(a), N::I(b)) => N::I(a + b),
            _ => N::F(self.f() + o.f()),
        }
    }

    fn mul(self, o: N) -> N {
        match (self, o) {
            (N::I(a), N::I(b)) => N::I(a * b),
            _ => N::F(self.f() * o.f()),
        }
    }

    fn truthy(self) -> bool {
        self.f() != 0.0
    }
}

/// int(x) of a float
fn trunc(x: f64) -> Result<i64> {
    match py::float_to_int(x)? {
        Json::Int(i) => Ok(i),
        other => raise("NotPorted", format!("an int too large: {}", other.to_str())),
    }
}

/// One title of the plan: (duration, audio bps, its own video bps)
pub type PlanItem = (Json, Json, Option<Json>);

/// What a plan keeps to besides the disc's room (2.0): the least and the
/// most a picture may take
#[derive(Clone, Copy, Debug)]
pub struct PlanOpts {
    pub min: i64,
    pub max: i64,
}

impl PlanOpts {
    pub fn of(video: &str) -> PlanOpts {
        PlanOpts { min: known(video).min_bps, max: known(video).max_bps }
    }
}

/// plan(items, capacity, menu_seconds, other_bytes, bigger, max_bps)
pub fn plan(
    items: &[PlanItem],
    capacity: i64,
    menu_seconds: &Json,
    other_bytes: i64,
    bigger: Option<&str>,
    max_bps: Option<i64>,
    compensated: bool,
) -> Result<Json> {
    plan_of(items, capacity, menu_seconds, other_bytes, bigger, max_bps, &PlanOpts { min: MIN_VIDEO_BPS, max: MAX_VIDEO_BPS }, compensated)
}

/// ... for a kind of picture
#[allow(clippy::too_many_arguments)]
pub fn plan_of(
    items: &[PlanItem],
    capacity: i64,
    menu_seconds: &Json,
    other_bytes: i64,
    bigger: Option<&str>,
    max_bps: Option<i64>,
    o: &PlanOpts,
    compensated: bool,
) -> Result<Json> {
    let sum = |v: Vec<Json>| crate::slideshow::py_sum(v.into_iter(), compensated);
    let all = sum(items.iter().map(|(d, _, _)| d.clone()).collect())?;
    if all.f() <= 0.0 {
        return oncemore("ProjectError", "titles have zero total duration", vec![]);
    }
    let total = sum(items.iter().filter(|(_, _, v)| v.is_none()).map(|(d, _, _)| d.clone()).collect())?;
    let ms = N::of(menu_seconds)?;
    let shared = N::of(&total)?.add(ms);
    let mut each = vec![];
    for (d, a, v) in items {
        let av = match v {
            Some(v) if N::of(v)?.truthy() => N::of(a)?.add(N::of(v)?),
            _ => N::of(a)?.add(N::I(0)),
        };
        each.push(N::of(d)?.mul(av).json());
    }
    let s1 = sum(each)?;
    let usable = (capacity as f64 * (1.0 - DISC_SAFETY) * 8.0) - s1.f() - ms.mul(N::I(MENU_AUDIO_BPS)).f() - (other_bytes * 8) as f64;
    let use_ = match bigger {
        Some(b) if !b.is_empty() => format!("Use {b} or shorter titles."),
        _ => "Use shorter titles.".to_string(),
    };
    let mut own = vec![];
    for (d, a, v) in items {
        if let Some(v) = v {
            if N::of(v)?.truthy() {
                own.push(N::of(d)?.mul(N::of(a)?.add(N::of(v)?)).json());
            }
        }
    }
    let copied = sum(own)?.f() / 8.0;
    if copied != 0.0 && (usable <= 0.0 || shared.truthy() && usable / shared.f() < o.min as f64) {
        let (size, disc) = (py::fixed(copied / 1e9, 1), py::fixed(capacity as f64 / 1e9, 1));
        return oncemore(
            "ProjectError",
            format!(
                "content does not fit: the titles whose picture is used as it is take {size} of the disc's {disc} GB. \
                 Set transcode to encode them, or export them at a lower bitrate. {use_}"
            ),
            vec![
                ("code", Json::str("not_fit_copy")),
                ("params", obj(vec![("size", Json::Str(size)), ("disc", Json::Str(disc))])),
            ],
        );
    }
    if usable <= 0.0 {
        return oncemore(
            "ProjectError",
            format!(
                "content does not fit: the sound, the files beside BDMV and the titles whose picture is used as it is already take the whole disc. {use_}"
            ),
            vec![("code", Json::str("not_fit_full"))],
        );
    }
    let fit = if shared.truthy() { N::F(usable / shared.f()) } else { N::I(o.max) };
    if fit.f() < o.min as f64 {
        let minutes = py::fixed(shared.f() / 60.0, 1);
        let rate = py::fixed(fit.f() / 1e6, 2);
        let min = py::fixed(o.min as f64 / 1e6, 0);
        return oncemore(
            "ProjectError",
            format!("content does not fit: {minutes} min would need a video bitrate of {rate} Mbit/s (minimum {min}). {use_}"),
            vec![
                ("code", Json::str("not_fit")),
                ("params", obj(vec![("minutes", Json::Str(minutes)), ("rate", Json::Str(rate)), ("min", Json::Str(min))])),
            ],
        );
    }
    let cap = max_bps.filter(|m| *m != 0).unwrap_or(o.max);
    // (min(cap, fit): fit only when it is less)
    let peak = match fit {
        N::F(x) if x < cap as f64 => trunc(x)?,
        N::I(x) if x < cap => x,
        _ => cap,
    };
    let mut titles = vec![];
    for (d, a, v) in items {
        let rate = match v {
            None => N::I(peak),
            Some(v) => N::of(v)?,
        }
        .add(N::of(a)?);
        let x = N::of(d)?.mul(rate).f() / 8.0 * (1.0 + DISC_SAFETY);
        titles.push(trunc(x)?);
    }
    let menus = trunc(ms.mul(N::I(peak + MENU_AUDIO_BPS)).f() / 8.0 * (1.0 + DISC_SAFETY))?;
    let est = titles.iter().sum::<i64>() + menus + other_bytes;
    Ok(obj(vec![
        ("max_bps", Json::Int(peak)),
        ("estimated_bytes", Json::Int(est.min(capacity))),
        ("capacity", Json::Int(capacity)),
        ("total_seconds", total),
        ("warnings", Json::Arr(vec![])),
        (
            "budget",
            obj(vec![
                ("titles", Json::Arr(titles.into_iter().map(Json::Int).collect())),
                ("menus", Json::Int(menus)),
                ("other", Json::Int(other_bytes)),
            ]),
        ),
    ]))
}

// -- a source's H.264 picture used as it is ------------------------------------------

/// _Bits: an H.264 parameter set read bit by bit
struct Bits<'a> {
    data: &'a [u8],
    pos: usize,
}

impl Bits<'_> {
    fn u(&mut self, n: u32) -> i64 {
        let mut v: i64 = 0;
        for _ in 0..n {
            let byte = if self.pos >> 3 < self.data.len() { self.data[self.pos >> 3] } else { 0 };
            v = (v << 1) | ((byte >> (7 - (self.pos & 7))) & 1) as i64;
            self.pos += 1;
        }
        v
    }

    fn ue(&mut self) -> Result<i64> {
        let mut zeros = 0u32;
        while self.u(1) == 0 {
            zeros += 1;
            if zeros > 31 {
                return raise("ValueError", "bad exp-Golomb code");
            }
        }
        Ok((1i64 << zeros) - 1 + self.u(zeros))
    }

    fn se(&mut self) -> Result<i64> {
        let k = self.ue()?;
        Ok(if k & 1 != 0 { (k + 1) / 2 } else { -(k / 2) })
    }
}

/// bytes.replace(old, new)
fn replace_bytes(data: &[u8], old: &[u8], new: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(data.len());
    let mut i = 0;
    while i < data.len() {
        if data[i..].starts_with(old) {
            out.extend_from_slice(new);
            i += old.len();
        } else {
            out.push(data[i]);
            i += 1;
        }
    }
    out
}

/// sps_frame_mbs_only(sps): frame_mbs_only_flag of a sequence parameter set
pub fn sps_frame_mbs_only(sps: &[u8]) -> Result<i64> {
    let rbsp = replace_bytes(sps.get(1..).unwrap_or(&[]), b"\0\0\x03", b"\0\0");
    let mut b = Bits { data: &rbsp, pos: 0 };
    let profile = b.u(8);
    b.u(16);
    b.ue()?;
    if HIGH_PROFILES.contains(&profile) {
        if b.ue()? == 3 {
            b.u(1);
        }
        b.ue()?;
        b.ue()?;
        b.u(1);
        if b.u(1) != 0 {
            for k in 0..8 {
                if b.u(1) != 0 {
                    let (mut last, mut nxt) = (8i64, 8i64);
                    for _ in 0..(if k < 6 { 16 } else { 64 }) {
                        if nxt != 0 {
                            nxt = (last + b.se()?).rem_euclid(256);
                        }
                        last = if nxt != 0 { nxt } else { last };
                    }
                }
            }
        }
    }
    b.ue()?;
    let poc = b.ue()?;
    if poc == 0 {
        b.ue()?;
    } else if poc == 1 {
        b.u(1);
        b.se()?;
        b.se()?;
        for _ in 0..b.ue()? {
            b.se()?;
        }
    }
    b.ue()?;
    b.u(1);
    b.ue()?;
    b.ue()?;
    Ok(b.u(1))
}

/// The NAL units of an Annex B stream: data.replace(4-byte start codes,
/// 3-byte ones).split(3-byte start code)[1:]
fn nal_units(data: &[u8]) -> Vec<Vec<u8>> {
    let data = replace_bytes(data, b"\0\0\0\x01", b"\0\0\x01");
    let mut parts: Vec<Vec<u8>> = vec![];
    let mut cur = vec![];
    let mut i = 0;
    while i < data.len() {
        if data[i..].starts_with(b"\0\0\x01") {
            parts.push(std::mem::take(&mut cur));
            i += 3;
        } else {
            cur.push(data[i]);
            i += 1;
        }
    }
    parts.push(cur);
    parts.into_iter().skip(1).collect()
}

fn ffmpeg_of(t: &mut Tools) -> Result<String> {
    match t.find("ffmpeg") {
        Some(p) => Ok(p),
        None => raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType"),
    }
}

fn first_picture_cmd(t: &mut Tools, path: &str) -> Result<Vec<String>> {
    let mut cmd = vec![ffmpeg_of(t)?];
    cmd.extend(strs(&[
        "-v", "error", "-i", path, "-map", "0:v:0", "-c:v", "copy", "-bsf:v", "h264_mp4toannexb", "-frames:v", "1", "-f",
        "h264", "-",
    ]));
    Ok(cmd)
}

/// first_picture(path): the first picture's H.264 as it is (Annex B)
fn first_picture(t: &mut Tools, path: &str) -> Result<Vec<u8>> {
    let cmd = first_picture_cmd(t, path)?;
    match tools::capture(t.host, &cmd, false, Some(Json::Int(120))) {
        Ok((_, out, _)) => Ok(out),
        Err(e) if e.kind == "TimeoutExpired" => Ok(vec![]),
        Err(e) => Err(e),
    }
}

/// headers_problem(path, fps, disc): why the headers of a video of whole
/// frames cannot be written as a Blu-ray's; None when they can
pub fn headers_problem(t: &mut Tools, path: &str, fps: (i64, i64), video: &str) -> Result<Option<String>> {
    let data = first_picture(t, path)?;
    if data.is_empty() {
        return Ok(Some("they cannot be read".into()));
    }
    let fields = match interlaced_format(fps, video) {
        Ok(f) => f,
        Err(e) if e.kind == "OncemoreError" => return Ok(Some(e.message)),
        Err(e) => return Err(e),
    };
    Ok(h264disc::why_not(&data, bd_fps(fps, video), fields))
}

/// coded_for_fields(path): whether the H.264 of `path` may hold fields
pub fn coded_for_fields(t: &mut Tools, path: &str) -> Result<Option<bool>> {
    let data = first_picture(t, path)?;
    for nal in nal_units(&data) {
        if !nal.is_empty() && nal[0] & 0x1F == 7 {
            return match sps_frame_mbs_only(&nal) {
                Ok(v) => Ok(Some(v == 0)),
                Err(e) if e.kind == "ValueError" || e.kind == "IndexError" => Ok(None),
                Err(e) => Err(e),
            };
        }
    }
    Ok(None)
}

/// idr_slices(path): the slices of the first key picture
pub fn idr_slices(t: &mut Tools, path: &str) -> Result<Option<i64>> {
    let cmd = first_picture_cmd(t, path)?;
    let data = match tools::capture(t.host, &cmd, false, Some(Json::Int(120))) {
        Ok((_, out, _)) => out,
        Err(e) if is_os_error(&e.kind) || e.kind == "TimeoutExpired" => return Ok(None),
        Err(e) => return Err(e),
    };
    let n = nal_units(&data).iter().filter(|n| !n.is_empty() && n[0] & 0x1F == 5).count() as i64;
    Ok(if n == 0 { None } else { Some(n) })
}

fn is_os_error(kind: &str) -> bool {
    matches!(
        kind,
        "OSError"
            | "FileNotFoundError"
            | "PermissionError"
            | "IsADirectoryError"
            | "NotADirectoryError"
            | "FileExistsError"
            | "BlockingIOError"
            | "ChildProcessError"
    )
}

/// `a > b` of two values as Python compares them (numbers only)
fn gt(a: &Json, b: &Json) -> Result<bool> {
    match py::json_cmp(a, b) {
        Some(o) => Ok(o == std::cmp::Ordering::Greater),
        None if a.is_number() && b.is_number() || matches!(a, Json::Bool(_)) || matches!(b, Json::Bool(_)) => Ok(false),
        None => raise(
            "TypeError",
            format!("'>' not supported between instances of '{}' and '{}'", a.class(), b.class()),
        ),
    }
}

/// x / 10 (or / 1e6) of a number, for a format
fn div(v: &Json, by: f64) -> Result<f64> {
    match v {
        Json::Int(_) | Json::Float(_) | Json::Bool(_) | Json::Big(_) => Ok(v.f() / by),
        other => raise(
            "TypeError",
            format!(
                "unsupported operand type(s) for /: '{}' and '{}'",
                other.class(),
                if by == 10.0 { "int" } else { "float" }
            ),
        ),
    }
}

fn opt_get<'a>(info: &'a Json, k: &str) -> &'a Json {
    static NULL: Json = Json::Null;
    info.get(k).unwrap_or(&NULL)
}

fn upper(v: &Json) -> Result<String> {
    match v {
        Json::Str(s) => Ok(s.to_uppercase()),
        other => raise("AttributeError", format!("'{}' object has no attribute 'upper'", other.class())),
    }
}

/// The video's rate: info["video_bit_rate"] or what the file's rate
/// leaves after its sound
fn video_rate(info: &Json) -> Result<Json> {
    let v = opt_get(info, "video_bit_rate");
    if v.truthy() {
        return Ok(v.clone());
    }
    let total = opt_get(info, "bit_rate");
    let mut left = if total.truthy() { N::of(total)? } else { N::I(0) };
    let audio = info.get("audio").cloned().unwrap_or(Json::Arr(vec![]));
    let Some(list) = audio.as_arr() else {
        return raise("TypeError", format!("'{}' object is not iterable", audio.class()));
    };
    let mut sum = N::I(0);
    for a in list {
        let b = a.get("bit_rate").cloned().unwrap_or(Json::Null);
        sum = sum.add(if b.truthy() { N::of(&b)? } else { N::I(0) });
    }
    left = match (left, sum) {
        (N::I(x), N::I(y)) => N::I(x - y),
        (x, y) => N::F(x.f() - y.f()),
    };
    Ok(if left.f() > 0.0 { left.json() } else { Json::Int(0) })
}

/// copy_compliance(info, fps, disc): why the picture cannot go on as it is
pub fn copy_compliance(info: &Json, fps: (i64, i64), video: &str) -> Result<Vec<String>> {
    if known(video).hevc {
        return uhd::copy_problems(info, fps);
    }
    let mut out = vec![];
    let codec = opt_get(info, "codec");
    if codec.as_str() != Some("h264") {
        return Ok(vec![format!("the video is {}, not H.264", codec.to_str())]);
    }
    let profile = opt_get(info, "profile");
    if !matches!(profile.as_str(), Some("High" | "Main")) {
        out.push(format!("the H.264 profile is {}, not High or Main", profile.to_str()));
    }
    let level = info.get("level").cloned().unwrap_or(Json::Int(0));
    let k = kind(video)?;
    if gt(&level, &Json::Int(k.level))? {
        out.push(format!("the H.264 level is {} (at most {})", py::fixed(div(&level, 10.0)?, 1), k.level_name()));
    }
    let pix = opt_get(info, "pix_fmt");
    if pix.truthy() && pix.as_str() != Some("yuv420p") {
        out.push(format!("the picture is {}, not 4:2:0 (yuv420p)", pix.to_str()));
    }
    let rot = opt_get(info, "rotation");
    if rot.truthy() {
        out.push(format!("the picture is turned {} degrees by its metadata", rot.to_str()));
    }
    let hdr = opt_get(info, "hdr");
    if hdr.truthy() {
        out.push(format!("the picture is HDR ({}), and a Blu-ray is SDR", upper(hdr)?));
    }
    let (w, h) = frame_size(video)?;
    let (sw, sh) = (opt_get(info, "width").clone(), opt_get(info, "height").clone());
    let sar_v = opt_get(info, "sar");
    let sar = if sar_v.truthy() { encode::fl(sar_v)? } else { 1.0 };
    let same = |a: &Json, b: i64| json::py_eq(a, &Json::Int(b));
    if !((same(&sw, w) && same(&sh, h) && sar == 1.0) || (h == 1080 && same(&sw, 1440) && same(&sh, 1080) && (sar - 4.0 / 3.0).abs() < 0.01)) {
        out.push(format!(
            "the frame is {}x{}, not {w}x{h} with square pixels{}",
            sw.to_str(),
            sh.to_str(),
            if h == 1080 { " or 1440x1080 with 4:3 pixels" } else { "" }
        ));
    }
    let (num, den) = bd_fps(fps, video);
    let fv = opt_get(info, "fps");
    let src = if fv.truthy() { encode::fl(fv)? } else { 0.0 };
    let found = k.codes((num, den));
    let rate = num as f64 / den as f64;
    if found.is_none() || (src - rate).abs() > 0.01 {
        out.push(format!("the frame rate is {}, not {}", py::fixed(src, 3), py::fixed(rate, 3)));
    } else if found.unwrap().0 == 4 && *opt_get(info, "fields") != Json::Bool(true) {
        let why = opt_get(info, "headers");
        if matches!(opt_get(info, "fields"), Json::Null) || why.truthy() {
            out.push(format!(
                "{} fps goes on a Blu-ray as 1080i, and the video's headers cannot say so ({})",
                py::fixed(rate, 3),
                if why.truthy() { why.to_str() } else { "they cannot be read".into() }
            ));
        }
    }
    let gop = opt_get(info, "gop");
    if !gop.truthy() {
        out.push("its key frames cannot be found".into());
    } else if gt(gop, &Json::Int(py::round_i(rate)))? {
        out.push(format!("a group of pictures is {} frames long (a key frame at least every second)", gop.to_str()));
    }
    let vbps = video_rate(info)?;
    if gt(&vbps, &Json::Int(MAX_VIDEO_BPS))? {
        out.push(format!("the video bitrate is {} Mbit/s (at most 40)", py::fixed(div(&vbps, 1e6)?, 1)));
    }
    Ok(out)
}

/// dts_hd(title, k): the DTS-HD kept of sound track k, or None
pub fn dts_hd(title: &BdTitle, k: usize) -> Json {
    title.dts_hd.get(k).cloned().unwrap_or(Json::Null)
}

/// audio_codec_args(title, k)
pub fn audio_codec_args(title: &BdTitle, k: usize) -> Vec<String> {
    let e = &title.e;
    if e.audio_passthrough {
        let core = e.audio_codec == "dts" && !dts_hd(title, k).truthy();
        let mut out = vec![format!("-c:a:{k}"), "copy".into()];
        if core {
            out.extend([format!("-bsf:a:{k}"), "dca_core".into()]);
        }
        return out;
    }
    if e.audio_codec == "lpcm" {
        let fmt = if e.lpcm_depth == 24 { "s32" } else { "s16" };
        return vec![
            format!("-c:a:{k}"),
            "pcm_bluray".into(),
            format!("-sample_fmt:a:{k}"),
            fmt.into(),
            format!("-ar:a:{k}"),
            "48000".into(),
            format!("-ac:a:{k}"),
            "2".into(),
        ];
    }
    vec![
        format!("-c:a:{k}"),
        "ac3".into(),
        format!("-b:a:{k}"),
        e.audio_bitrate.to_str(),
        format!("-ar:a:{k}"),
        "48000".into(),
        format!("-ac:a:{k}"),
        e.audio_channels.to_string(),
    ]
}

/// m2ts_args(out_path): ffmpeg's output options for a BDAV stream
pub fn m2ts_args(out_path: &str) -> Vec<String> {
    m2ts_args_of("1080", out_path)
}

/// ... for a kind of picture, at the rate its stream is read at
pub fn m2ts_args_of(video: &str, out_path: &str) -> Vec<String> {
    m2ts_args_at(known(video).mux_bps, out_path)
}

fn m2ts_args_at(mux_bps: i64, out_path: &str) -> Vec<String> {
    vec![
        "-f".into(),
        "mpegts".into(),
        "-mpegts_m2ts_mode".into(),
        "1".into(),
        "-muxrate".into(),
        mux_bps.to_string(),
        "-mpegts_pmt_start_pid".into(),
        PMT_PID.to_string(),
        out_path.into(),
    ]
}

pub(crate) fn read_up_to(src: &mut dyn std::io::Read, n: usize) -> Result<Vec<u8>> {
    let mut buf = vec![0u8; n];
    let mut got = 0;
    while got < n {
        match src.read(&mut buf[got..]) {
            Ok(0) => break,
            Ok(k) => got += k,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(e) => return raise("OSError", e.to_string()),
        }
    }
    buf.truncate(got);
    Ok(buf)
}

/// drop_nulls(src, dst, chunk): a BDAV stream copied without its null packets
pub fn drop_nulls(src: &mut dyn std::io::Read, dst: &mut dyn std::io::Write, chunk: usize) -> Result<()> {
    let write = |dst: &mut dyn std::io::Write, d: &[u8]| -> Result<()> {
        dst.write_all(d).map_err(|e| PyErr { kind: "OSError".into(), message: e.to_string() })
    };
    let mut rest: Vec<u8> = vec![];
    loop {
        let data = read_up_to(src, chunk)?;
        if data.is_empty() {
            break;
        }
        let mut buf = std::mem::take(&mut rest);
        buf.extend_from_slice(&data);
        let end = buf.len() - buf.len() % 192;
        let mut keep: Vec<u8> = vec![];
        let mut start = 0;
        let mut off = 0;
        while off < end {
            if buf[off + 5] as usize & 0x1F == NULL_PID >> 8 && buf[off + 6] as usize == NULL_PID & 0xFF {
                if start < off {
                    keep.extend_from_slice(&buf[start..off]);
                }
                start = off + 192;
            }
            off += 192;
        }
        if start < end {
            keep.extend_from_slice(&buf[start..end]);
        }
        write(dst, &keep)?;
        rest = buf[end..].to_vec();
    }
    write(dst, &rest)
}

/// key_times(chapters, fps): chapter starts snapped to frames
pub fn key_times(chapters: &[Json], fps: (i64, i64)) -> Result<Vec<f64>> {
    let (num, den) = fps;
    let rate = [Json::Int(num), Json::Int(den)];
    let mut frames: Vec<i64> = vec![];
    for t in chapters {
        if gt(t, &Json::Int(0))? {
            match crate::project::frame_at(t, &rate)? {
                Json::Int(f) => {
                    if !frames.contains(&f) {
                        frames.push(f);
                    }
                }
                other => return raise("NotPorted", format!("a frame number too large: {}", other.to_str())),
            }
        }
    }
    frames.sort();
    Ok(frames.iter().map(|f| (f * den) as f64 / num as f64).collect())
}

/// picture_mode(title, disc)
pub fn picture_mode(title: &BdTitle, disc: &BdDisc) -> Result<String> {
    if disc.made.is_some() {
        // (each field a picture: 4K has no interlaced ones)
        let fields = title.e.video_mode.as_deref() == Some("interlaced");
        return Ok(if fields { "fields" } else { "progressive" }.into());
    }
    if title.e.video_mode.as_deref() == Some("pulldown") {
        return Ok("pulldown".into());
    }
    let mode = if bd_fps(disc.fps, &disc.video) != disc.fps { "fields" } else { "progressive" };
    if mode == "progressive" && title.e.video_mode.as_deref() == Some("interlaced") && interlaced_format(disc.fps, &disc.video)? {
        return Ok("interlaced".into());
    }
    Ok(mode.into())
}

/// stream_video_args(fps, max_bps, fast, keys, disc, crf, fields, filled)
#[allow(clippy::too_many_arguments)]
pub fn stream_video_args(
    fps: (i64, i64),
    max_bps: &Json,
    fast: bool,
    keys: &[f64],
    video: &str,
    crf: Option<&Json>,
    fields: bool,
    filled: bool,
) -> Result<Vec<String>> {
    let interlaced = interlaced_format(fps, video)?;
    let k = known(video);
    let fps = bd_fps(fps, video);
    if k.hevc {
        return Ok(uhd::x265_args(&Made::plain(fps, uhd::Range::Sdr), max_bps, fast, keys, crf, filled));
    }
    let gop = py::round_i(fps.0 as f64 / fps.1 as f64);
    let mut x264 = format!("bluray-compat=1:slices=4:aud=1:nal-hrd=vbr:keyint={gop}:min-keyint=1:force-cfr=1");
    if interlaced && fields {
        x264 += ":interlaced=1:tff=1:pic-struct=1";
    } else if interlaced {
        x264 += ":fake-interlaced=1:pic-struct=1";
    }
    // (filled: at max_bps throughout instead of a quality; encode_black)
    let rate = if filled {
        // (High profile, which ultrafast alone is not; one thread, as several
        // share out a fixed rate by who is ahead: no two runs were the same)
        x264 += ":cabac=1:8x8dct=1:threads=1";
        ["-b:v".to_string(), max_bps.to_str()]
    } else {
        let crf = match crf {
            _ if fast => "24".to_string(),
            None | Some(Json::Null) => CRF.to_string(),
            Some(c) => c.to_str(),
        };
        ["-crf".to_string(), crf]
    };
    let mut args = vec![
        "-c:v".to_string(),
        "libx264".into(),
        "-preset".into(),
        if fast { "ultrafast" } else { "medium" }.into(),
    ];
    args.extend(rate);
    args.extend([
        "-profile:v".to_string(),
        "high".into(),
        "-level".into(),
        k.level_name(),
        "-maxrate".into(),
        max_bps.to_str(),
        "-bufsize".into(),
        k.buffer.to_string(),
        "-x264-params".into(),
        x264,
        "-r".into(),
        format!("{}/{}", fps.0, fps.1),
    ]);
    args.extend(strs(&[
        "-pix_fmt", "yuv420p", "-aspect", "16:9", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace",
        "bt709", "-forced-idr", "1",
    ]));
    if !keys.is_empty() {
        args.push("-force_key_frames".into());
        args.push(encode::key_frame_list(keys));
    }
    Ok(args)
}

/// title_fps(title, disc)
pub fn title_fps(title: &BdTitle, disc: &BdDisc) -> (i64, i64) {
    if let Some(m) = &title.uhd {
        return m.rate;
    }
    if title.e.video_mode.as_deref() == Some("pulldown") {
        crate::clips::FILM_FPS
    } else {
        disc.fps
    }
}

/// video_args(title, disc, max_bps, fast)
pub fn video_args(title: &BdTitle, disc: &BdDisc, max_bps: &Json, fast: bool) -> Result<Vec<String>> {
    let disc = &disc.for_title(title);
    let fps = title_fps(title, disc);
    if let Err(e) = bd_format(fps, &disc.video) {
        return oncemore("OncemoreError", format!("title {}: {}", py::repr_str(&title.e.id), message_of(&e)), vec![]);
    }
    let rate = bd_fps(fps, &disc.video);
    let keys = key_times(&title.e.chapters, rate)?;
    if let Some(m) = &disc.made {
        return Ok(uhd::x265_args(m, max_bps, fast, &keys, Some(&disc.quality), false));
    }
    let fields = picture_mode(title, disc)? == "interlaced";
    stream_video_args(fps, max_bps, fast, &keys, &disc.video, Some(&disc.quality), fields, false)
}

// -- the Mac's hardware encoder -------------------------------------------------------

pub fn hardware_asked(disc: &BdDisc) -> bool {
    disc.hardware
}

/// hardware_blocked(title, disc): "copy", "interlaced" or None
pub fn hardware_blocked(title: &BdTitle, disc: &BdDisc) -> Result<Option<&'static str>> {
    let disc = &disc.for_title(title);
    if title.bd_copy {
        return Ok(Some("copy"));
    }
    if let Some(m) = &disc.made {
        return Ok((m.range == uhd::Range::Hdr10).then_some("hdr"));
    }
    if interlaced_format(title_fps(title, disc), &disc.video)? {
        return Ok(Some("interlaced"));
    }
    Ok(None)
}

/// hardware_for(title, disc)
pub fn hardware_for(t: &mut Tools, title: &BdTitle, disc: &BdDisc) -> Result<bool> {
    if !hardware_asked(disc) || hardware_blocked(title, disc)?.is_some() {
        return Ok(false);
    }
    if disc.for_title(title).made.is_some() {
        return uhd::hardware_works(t);
    }
    Ok(t.has_encoder(HW_ENCODER, None))
}

/// int(max_bps * HW_AVERAGE)
fn times(v: &Json, k: f64) -> Result<i64> {
    trunc(N::of(v)?.f() * k)
}

/// hardware_video_args(title, disc, max_bps)
pub fn hardware_video_args(title: &BdTitle, disc: &BdDisc, max_bps: &Json) -> Result<Vec<String>> {
    let disc = &disc.for_title(title);
    let k = kind(&disc.video)?;
    let fps = title_fps(title, disc);
    let rate = bd_fps(fps, &disc.video);
    if let Some(m) = &disc.made {
        return Ok(uhd::hardware_args(m, max_bps, HW_AVERAGE, &key_times(&title.e.chapters, rate)?));
    }
    let gop = py::round_i(rate.0 as f64 / rate.1 as f64);
    let mut args = vec![
        "-c:v".to_string(),
        HW_ENCODER.into(),
        "-profile:v".into(),
        "high".into(),
        "-level".into(),
        k.level.to_string(),
        "-b:v".into(),
        times(max_bps, HW_AVERAGE)?.to_string(),
        "-maxrate".into(),
        max_bps.to_str(),
        "-bufsize".into(),
        k.buffer.to_string(),
        "-g".into(),
        gop.to_string(),
        "-bf".into(),
        "0".into(),
        "-r".into(),
        format!("{}/{}", rate.0, rate.1),
    ];
    args.extend(strs(&[
        "-pix_fmt", "yuv420p", "-aspect", "16:9", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    ]));
    let keys = key_times(&title.e.chapters, rate)?;
    if !keys.is_empty() {
        args.push("-force_key_frames".into());
        args.push(encode::key_frame_list(&keys));
    }
    Ok(args)
}

/// hardware_problems(info, gop, max_bps, fps, disc)
pub fn hardware_problems(info: &Json, gop: &Json, max_bps: &Json, fps: (i64, i64), video: &str) -> Result<Vec<String>> {
    let mut out = vec![];
    let codec = opt_get(info, "codec");
    if codec.as_str() != Some("h264") {
        out.push(format!("the video is {}, not H.264", codec.to_str()));
    }
    let profile = opt_get(info, "profile");
    if !matches!(profile.as_str(), Some("High" | "Main")) {
        out.push(format!("the H.264 profile is {}, not High", profile.to_str()));
    }
    let level = opt_get(info, "level");
    let lv = if level.truthy() { level.clone() } else { Json::Int(0) };
    let k = kind(video)?;
    if gt(&lv, &Json::Int(k.level))? {
        out.push(format!("the H.264 level is {} (at most {})", py::fixed(div(level, 10.0)?, 1), k.level_name()));
    }
    let pix = opt_get(info, "pix_fmt");
    if pix.truthy() && pix.as_str() != Some("yuv420p") {
        out.push(format!("the picture is {}, not 4:2:0", pix.to_str()));
    }
    let (w, h) = frame_size(video)?;
    let (iw, ih) = (opt_get(info, "width"), opt_get(info, "height"));
    if !(json::py_eq(iw, &Json::Int(w)) && json::py_eq(ih, &Json::Int(h))) {
        out.push(format!("the frame is {}x{}, not {w}x{h}", iw.to_str(), ih.to_str()));
    }
    let rate = bd_fps(fps, video);
    if !gop.truthy() {
        out.push("its key frames cannot be found".into());
    } else if gt(gop, &Json::Int(py::round_i(rate.0 as f64 / rate.1 as f64)))? {
        out.push(format!("a group of pictures is {} frames long (a key frame at least every second)", gop.to_str()));
    }
    let v = opt_get(info, "video_bit_rate");
    let vbps = if v.truthy() { v.clone() } else { Json::Int(0) };
    let limit = N::of(max_bps)?.f() * 1.05;
    if gt(&vbps, &Json::Float(limit))? {
        out.push(format!(
            "the video averages {} Mbit/s, over the {} it was given",
            py::fixed(div(&vbps, 1e6)?, 1),
            py::fixed(N::of(max_bps)?.f() / 1e6, 1)
        ));
    }
    Ok(out)
}

/// The probe, the longest group of pictures and the slices of a file,
/// each given or else worked out (check_hardware_output's probe, gop,
/// slices).
pub struct ReadBack {
    pub probe: Option<Json>,
    pub gop: Option<Json>,
    pub slices: Option<Json>,
}

/// check_hardware_output(title, path, disc, max_bps, probe, gop, slices)
pub fn check_hardware_output(enc: &mut Encoder, title: &BdTitle, path: &str, disc: &BdDisc, max_bps: &Json, given: ReadBack) -> Result<Json> {
    let disc = &disc.for_title(title);
    let info = match given.probe {
        Some(p) => p,
        None => enc.probe(path)?,
    };
    let gop = match given.gop {
        Some(g) if !matches!(g, Json::Null) => g,
        _ => enc.longest_gop(path, &Json::Int(60))?.map_or(Json::Null, Json::Int),
    };
    let bad = match &disc.made {
        Some(m) => uhd::hardware_problems(&info, &gop, max_bps, m),
        None => hardware_problems(&info, &gop, max_bps, title_fps(title, disc), &disc.video)?,
    };
    if !bad.is_empty() {
        let why = bad.join("; ");
        return oncemore(
            "OncemoreError",
            format!("title {}: the hardware encoder's picture is not Blu-ray video: {why}", py::repr_str(&title.e.id)),
            vec![
                ("hint", Json::str(if disc.made.is_some() {
                    "Turn off the Mac's encoder (disc.uhd.hardware_encoder) to encode it with x265."
                } else {
                    "Turn off the hardware encoder (disc.bluray.hardware_encoder) to encode it with x264."
                })),
                ("code", Json::str("bd_hw_bad")),
                ("params", obj(vec![("title", Json::str(&title.e.id)), ("why", Json::Str(why))])),
            ],
        );
    }
    if disc.made.is_some() {
        return Ok(Json::Null);
    }
    match given.slices {
        Some(s) if !matches!(s, Json::Null) => Ok(s),
        _ => Ok(idr_slices(enc.t, path)?.map_or(Json::Null, Json::Int)),
    }
}

// -- encoding ---------------------------------------------------------------------------

/// f"{duration:.3f}" (None: TypeError, as Python's format of None)
fn f3(duration: f64) -> Result<String> {
    if duration.is_nan() {
        return raise("TypeError", "unsupported format string passed to NoneType.__format__");
    }
    Ok(py::fixed(duration, 3))
}

/// info["duration"]: NaN for None
fn duration_of(info: &Json) -> Result<f64> {
    match info.get("duration") {
        None => raise("KeyError", "'duration'"),
        Some(Json::Null) => Ok(f64::NAN),
        Some(d) => encode::fl(d),
    }
}

fn count_i(list: &[String]) -> usize {
    list.iter().filter(|x| *x == "-i").count()
}

/// What encode_title is given besides the title (its keyword arguments).
#[derive(Default)]
pub struct TitleOpts<'a> {
    pub fast: bool,
    pub probes: Option<Json>,
    pub sups: Vec<String>,
    pub popup: Option<String>,
    pub frames: Option<i64>,
    pub on_progress: Progress<'a>,
    /// warn(message)
    pub warn: Option<&'a mut Vec<String>>,
    /// one pass, or which of two (§501)
    pub pass: bdfit::Pass<'a>,
}

/// drop_nulls as encode's `through`
pub(crate) fn through_nulls() -> impl FnMut(&mut dyn std::io::Read, &mut dyn std::io::Write) -> Result<()> + Send {
    |r: &mut dyn std::io::Read, w: &mut dyn std::io::Write| drop_nulls(r, w, 192 * 8192)
}

/// encode_title(title, info, disc, max_bps, out_path, work, ...): one
/// title to a Blu-ray transport stream
#[allow(clippy::too_many_arguments)]
pub fn encode_title(
    enc: &mut Encoder,
    title: &BdTitle,
    info: &Json,
    disc: &BdDisc,
    max_bps: &Json,
    out_path: &str,
    work: &str,
    o: TitleOpts,
) -> Result<String> {
    let t = &title.e;
    let disc = &disc.for_title(title);
    let k = kind(&disc.video)?;
    if !info.get("has_video").is_some_and(|x| x.truthy()) {
        return oncemore(
            "OncemoreError",
            format!("title {}: {} has no video stream", py::repr_str(&t.id), t.source),
            vec![("code", Json::str("title_no_video")), ("params", obj(vec![("title", Json::str(&t.id))]))],
        );
    }
    let duration = duration_of(info)?;
    let hd = hd_frame(disc, None)?;
    let mode = picture_mode(title, disc)?;
    let mut probes: Vec<(String, Json)> = match &o.probes {
        Some(Json::Obj(items)) => items.clone(),
        _ => vec![],
    };
    if !probes.iter().any(|(k, _)| *k == t.source) {
        probes.push((t.source.clone(), info.clone()));
    }
    enc.overlays(t, &hd, work)?;
    let mut plain = t.of_length(duration);
    if t.audio_codec != "lpcm" {
        plain.audio_codec = "ac3".into();
    }
    let (mut inputs, mut maps, tracks);
    for c in &t.clips {
        let p = enc.probe(&c.source)?;
        if !probes.iter().any(|(k, _)| *k == c.source) {
            probes.push((c.source.clone(), p));
        }
    }
    let made = enc.picture.take();
    if let Some(made) = &made {
        // (only its sound changed: the picture encoded before is used again, §493)
        (inputs, maps, tracks) = enc.new_sound(&plain, &Json::Obj(probes), &hd, &mode, true, made)?;
    } else if !t.clips.is_empty() {
        let (ins, graph, labels) = enc.clip_graph(&plain, &Json::Obj(probes), &hd, &mode, true, true, true)?;
        inputs = ins;
        maps = vec!["-filter_complex".to_string(), graph];
        for lab in labels {
            maps.push("-map".into());
            maps.push(lab);
        }
        tracks = 1;
    } else {
        let probes = Json::Obj(probes);
        let (extra, agraph, alabels) = enc.audio_graph(&plain, &probes, true)?;
        inputs = vec!["-i".to_string(), t.source.clone()];
        inputs.extend(extra.iter().cloned());
        let fit = encode::title_fit(t);
        let fo = FitOpts {
            pad_color: fit.pad_color,
            fps: true,
            mode: mode.clone(),
            ivtc: encode::is_ivtc(t),
            fill: fit.fill,
            tone_map: fit.tone_map,
            look: t.look.clone(),
            over: enc.over.clone(),
            length: duration,
        };
        let mut vf = encode::fit_filter(enc.t, info, &hd, &fo)?;
        if o.frames.is_some_and(|f| f != 0) {
            vf += ",tpad=stop_mode=clone:stop_duration=1";
        }
        let shown = bd_fps(title_fps(title, disc), &disc.video);
        vf += &crate::soundmix::picture_fade(&plain.fade, plain.length, shown, true);
        let mut vin = "0:v:0".to_string();
        if info.get("still").is_some() {
            inputs.extend(encode::still_input(info, hd.fps, duration, (hd.width, hd.height))?);
            vin = format!("{}:v:0", count_i(&inputs) - 1);
        }
        if t.audio_passthrough {
            let mut sources = vec![t.source.clone()];
            sources.extend(extra.iter().skip(1).step_by(2).cloned());
            maps = vec!["-map".to_string(), vin.clone()];
            if !title.bd_copy {
                maps.extend(["-vf".to_string(), vf]);
            }
            for (src, stream) in &t.audio_tracks {
                let Some(k) = sources.iter().position(|s| s == src) else {
                    return raise("ValueError", format!("{} is not in list", py::repr_str(src)));
                };
                maps.push("-map".into());
                maps.push(format!("{k}:a:{stream}"));
            }
        } else if title.bd_copy {
            maps = vec!["-filter_complex".to_string(), agraph, "-map".into(), vin];
            for lab in alabels {
                maps.push("-map".into());
                maps.push(lab);
            }
        } else {
            maps = vec!["-filter_complex".to_string(), format!("[{vin}]{vf}[v];{agraph}"), "-map".into(), "[v]".into()];
            for lab in alabels {
                maps.push("-map".into());
                maps.push(lab);
            }
        }
        tracks = t.audio_tracks.len();
    }
    let mut acodec = vec![];
    for k in 0..tracks {
        acodec.extend(audio_codec_args(title, k));
    }
    let mut pids = vec!["-streamid".to_string(), format!("0:{VIDEO_PID}")];
    for k in 0..tracks {
        pids.push("-streamid".into());
        pids.push(format!("{}:{}", k + 1, AUDIO_PID + k as i64));
    }
    let n_inputs = count_i(&inputs);
    for (k, sup) in o.sups.iter().enumerate() {
        inputs.extend(["-i".to_string(), sup.clone()]);
        maps.extend(["-map".to_string(), format!("{}:s:0", n_inputs + k)]);
        pids.extend(["-streamid".to_string(), format!("{}:{}", 1 + tracks + k, PG_PID + k as i64)]);
    }
    if let Some(popup) = o.popup.as_ref().filter(|p| !p.is_empty()) {
        let n = count_i(&inputs);
        inputs.extend(strs(&["-f", "sup", "-i", popup]));
        maps.extend(["-map".to_string(), format!("{n}:0")]);
        pids.extend(["-streamid".to_string(), format!("{}:{IG_PID}", 1 + tracks + o.sups.len())]);
    }
    if !o.sups.is_empty() || o.popup.as_ref().is_some_and(|p| !p.is_empty()) {
        acodec.extend(strs(&["-c:s", "copy"]));
    }
    let hw = made.is_none() && !title.bd_copy && hardware_for(enc.t, title, disc)?;
    let mut video = if made.is_some() {
        strs(&["-c:v", "copy"])
    } else if title.bd_copy {
        strs(&["-c:v", "copy", "-bsf:v", if k.hevc { uhd::COPY_BSF } else { COPY_BSF }])
    } else if hw {
        hardware_video_args(title, disc, max_bps)?
    } else {
        video_args(title, disc, max_bps, o.fast)?
    };
    bdfit::options(&mut video, &o.pass);
    if let Some(f) = o.frames.filter(|f| *f != 0 && made.is_none()) {
        video.extend(["-frames:v".to_string(), f.to_string()]);
    }
    let mut args = inputs;
    args.extend(maps);
    args.extend(video);
    args.extend(acodec);
    args.extend(pids);
    args.extend(["-t".to_string(), f3(duration)?]);
    match disc.made.as_ref().filter(|m| m.quick) {
        Some(m) => args.extend(m2ts_args_at(m.mux_bps(), out_path)),
        None => args.extend(m2ts_args_of(&disc.video, out_path)),
    }
    let log = pypath::join(&pypath::join(work, "logs"), &format!("title-{}-bd.log", t.id));
    let what = format!("ffmpeg (title {})", t.id);
    if let bdfit::Pass::First { limit, wrote, .. } = o.pass {
        let mut through = bdfit::through(wrote, limit, out_path);
        enc.run_ffmpeg(&args, duration, &log, o.on_progress, Some(work), &what, Some(&mut through))?;
        return Ok(out_path.into());
    }
    if !title.bd_headers {
        let mut through = through_nulls();
        let th: Through = &mut through;
        enc.run_ffmpeg(&args, duration, &log, o.on_progress, Some(work), &what, Some(th))?;
        // (what the encoder says; a picture that was made before said it then)
        if k.hevc && made.is_none() && !title.bd_copy && !hw {
            uhd::rules_kept(&log)?;
        }
        return Ok(out_path.into());
    }
    // a copied picture: its headers a Blu-ray's own (§478), said to be read
    // at up to 24 Mbit/s when that is enough for it, at 40 when it is not
    let mut on_progress = o.on_progress;
    let rate = title_fps(title, disc);
    let (fps, fields) = (bd_fps(rate, &disc.video), interlaced_format(rate, &disc.video)?);
    let mut copy = |level: u32| -> Result<i64> {
        let mut pictures = h264disc::Pictures::new(fps, fields, level);
        let mut rewriter = h264disc::Rewriter::new(&mut pictures);
        let mut through = |r: &mut dyn std::io::Read, w: &mut dyn std::io::Write| rewriter.run(r, w, 192 * 8192);
        let th: Through = &mut through;
        let again: Progress = match &mut on_progress {
            Some(f) => Some(&mut **f),
            None => None,
        };
        enc.run_ffmpeg(&args, duration, &log, again, Some(work), &what, Some(th))?;
        Ok(pictures.late)
    };
    if k.level == 41 && encode::source_video_bps(info, true)?.f() <= h264disc::rate_of(40) as f64 * 0.7 {
        match copy(40) {
            Ok(_) => return Ok(out_path.into()),
            Err(e) if e.kind == "TooFast" => {}
            Err(e) => return Err(e),
        }
    }
    let late = copy(k.level as u32)?;
    if let Some(said) = o.warn.filter(|_| late > 0) {
        said.push(format!(
            "title '{}': the copied picture has {late} picture(s) bigger than a player reads in time; \
             one may stop for a moment there. Set transcode to encode it",
            t.id
        ));
    }
    Ok(out_path.into())
}

/// encode_transition(path, info, disc, max_bps, out_path, work, fast, on_progress)
#[allow(clippy::too_many_arguments)]
pub fn encode_transition(
    enc: &mut Encoder,
    path: &str,
    info: &Json,
    disc: &BdDisc,
    max_bps: &Json,
    out_path: &str,
    work: &str,
    fast: bool,
    on_progress: Progress,
) -> Result<String> {
    let duration = duration_of(info)?;
    let vf = encode::fit_filter(enc.t, info, &hd_frame(disc, None)?, &FitOpts::default())?;
    let sound = if info.get("has_audio").is_some_and(|x| x.truthy()) {
        "[0:a:0]aresample=48000,apad[a]"
    } else {
        "anullsrc=channel_layout=stereo:sample_rate=48000[a]"
    };
    let graph = format!("[0:v:0]{vf}[v];{sound}");
    let mut args = vec!["-i".to_string(), path.into(), "-filter_complex".into(), graph, "-map".into(), "[v]".into(), "-map".into(), "[a]".into()];
    args.extend(match &disc.made {
        Some(m) => uhd::x265_args(m, max_bps, fast, &[], None, false),
        None => stream_video_args(disc.fps, max_bps, fast, &[], &disc.video, None, false, false)?,
    });
    args.extend(strs(&["-c:a", "ac3", "-b:a", "192000", "-ar", "48000", "-ac", "2"]));
    args.extend(["-streamid".to_string(), format!("0:{VIDEO_PID}"), "-streamid".into(), format!("1:{AUDIO_PID}")]);
    args.extend(["-t".to_string(), f3(duration)?]);
    args.extend(m2ts_args_of(&disc.video, out_path));
    let log = pypath::join(&pypath::join(work, "logs"), &format!("transition-{}.log", pypath::basename(out_path)));
    let mut through = through_nulls();
    let th: Through = &mut through;
    enc.run_ffmpeg(
        &args,
        duration,
        &log,
        on_progress,
        Some(work),
        &format!("ffmpeg (transition {})", pypath::basename(path)),
        Some(th),
    )?;
    if disc.made.is_some() {
        uhd::rules_kept(&log)?;
    }
    Ok(out_path.into())
}

// -- the black after a title (disc.bluray.end_black, DECISIONS §488) -------------------
//
// What it is for, and why it is black with a little noise: oncemore/bluray.py.

/// The black after a title (§488): much data, little to see
pub const BLACK_BPS: i64 = 36_000_000;
const BLACK_4K_BPS: i64 = 48_000_000;

/// {title id: (rate, languages)} of black_titles
pub type BlackTitles = Vec<(String, (i64, i64), Vec<String>)>;

/// black_titles(project): the titles that get the black after them, each
/// with its rate and its sound tracks' languages
pub fn black_titles(project: &Project, titles: &[BdTitle]) -> Result<BlackTitles> {
    let disc = BdDisc::of(&project.disc);
    if disc.end_black == 0 {
        return Ok(vec![]);
    }
    let ids = bdmvkit::nav::tailed(&program(project, titles, &Parts::default())?).map_err(library)?;
    titles
        .iter()
        .filter(|t| ids.contains(&t.e.id))
        .map(|t| {
            let mut langs: Vec<String> = audio_streams(t)?.into_iter().map(|(_, _, lang, _)| lang).collect();
            if let Some(piece) = project.titles.iter().find(|x| x.id == t.e.id).and_then(|x| x.ready.first()) {
                // (2.0 reopen: as many tracks as the clip itself has)
                langs = piece.streams.iter().filter(|x| x.kind() == Some("audio")).map(|_| "und".to_string()).collect();
            }
            let own = disc.for_title(t);
            Ok((t.e.id.clone(), bd_fps(title_fps(t, &own), &own.video), langs))
        })
        .collect()
}

/// black_bps(tracks, cap): the rate of its picture beside its sound tracks
pub fn black_bps(tracks: i64, cap: Option<i64>) -> i64 {
    cap.map_or(BLACK_BPS, |c| BLACK_BPS.min(c - tracks * MENU_AUDIO_BPS).max(1_000_000))
}

/// ... for a kind of picture
pub fn black_bps_of(video: &str, tracks: i64, cap: Option<i64>) -> i64 {
    if known(video).hevc { BLACK_4K_BPS } else { black_bps(tracks, cap) }
}

/// black_bytes(project, cap): what the disc's black clips take at most
pub fn black_bytes(project: &Project, titles: &[BdTitle], cap: Option<i64>) -> Result<i64> {
    let mut clips: Vec<(String, (i64, i64), Vec<String>)> = vec![];
    for (id, rate, langs) in black_titles(project, titles)? {
        let kind = titles.iter().find(|t| t.e.id == id).map_or_else(String::new, |t| t.like());
        if !clips.contains(&(kind.clone(), rate, langs.clone())) {
            clips.push((kind, rate, langs));
        }
    }
    let seconds = BdDisc::of(&project.disc).end_black;
    let bits: i64 = clips
        .iter()
        .map(|(kind, _, langs)| (if kind.starts_with("2160") { "2160" } else { "1080" }, langs.len() as i64))
        .map(|(v, n)| (black_bps_of(v, n, cap) + n * MENU_AUDIO_BPS) * seconds + if v == "2160" { known(v).buffer } else { VBV_BUFFER })
        .sum();
    Ok((bits as f64 / 8.0 * (1.0 + 2.0 * DISC_SAFETY)) as i64)
}

/// encode_black(fps, tracks, disc, out_path, work, cap, on_progress): the
/// clip played after a title
#[allow(clippy::too_many_arguments)]
pub fn encode_black(
    enc: &mut Encoder,
    fps: (i64, i64),
    tracks: i64,
    disc: &BdDisc,
    out_path: &str,
    work: &str,
    cap: Option<i64>,
    on_progress: Progress,
) -> Result<String> {
    let (w, h) = frame_size(&disc.video)?;
    let rate = bd_fps(fps, &disc.video);
    let mut args = strs(&["-f", "lavfi", "-i"]);
    // (tagged: a newer ffmpeg converts a picture without tags to the colours
    // it is to be coded in, and the noise is gone)
    let made = disc.made.as_ref().map(|m| Made::plain(rate, m.range));
    let tags = match &made {
        Some(m) => format!("format={},{}", uhd::PIX10, m.range.tags()),
        None => "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709".into(),
    };
    args.push(format!(
        "color=c=black:s={w}x{h}:r={}/{},format=yuv420p,noise=c0_seed=1:c0_strength=2:c0_flags=t+u,{tags}",
        rate.0, rate.1
    ));
    args.extend(strs(&["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000", "-map", "0:v"]));
    args.extend(["-streamid".to_string(), format!("0:{VIDEO_PID}")]);
    for k in 0..tracks {
        args.extend(["-map".to_string(), "1:a".into(), "-streamid".into(), format!("{}:{}", k + 1, AUDIO_PID + k)]);
    }
    let bps = Json::Int(black_bps_of(&disc.video, tracks, cap));
    args.extend(match &made {
        Some(m) => uhd::x265_args(m, &bps, true, &[], None, true),
        None => stream_video_args(fps, &bps, true, &[], &disc.video, None, false, true)?,
    });
    args.extend(["-c:a".to_string(), "ac3".into(), "-b:a".into(), MENU_AUDIO_BPS.to_string()]);
    args.extend(strs(&["-ar", "48000", "-ac", "2"]));
    args.extend(["-t".to_string(), disc.end_black.to_string()]);
    args.extend(m2ts_args_of(&disc.video, out_path));
    let log = pypath::join(&pypath::join(work, "logs"), &format!("{}.log", pypath::basename(out_path)));
    let mut through = through_nulls();
    let th: Through = &mut through;
    enc.run_ffmpeg(
        &args,
        disc.end_black as f64,
        &log,
        on_progress,
        Some(work),
        "ffmpeg (the black after a title)",
        Some(th),
    )?;
    if made.is_some() {
        uhd::rules_kept(&log)?;
    }
    Ok(out_path.into())
}

// -- the disc ------------------------------------------------------------------------

/// audio_streams(title): [(coding, channels, lang3, rate)]
pub fn audio_streams(title: &BdTitle) -> Result<Vec<(i64, i64, String, i64)>> {
    let e = &title.e;
    let (coding, channels) = if e.audio_codec == "lpcm" && !e.audio_passthrough {
        (CODING_LPCM, 2)
    } else if e.audio_codec == "dts" {
        (CODING_DTS, e.audio_channels)
    } else {
        (CODING_AC3, e.audio_channels)
    };
    let n = if !e.clips.is_empty() { 1 } else { e.audio_tracks.len() };
    let mut out = vec![];
    for k in 0..n {
        let hd = dts_hd(title, k);
        let lang = if title.tracks.is_empty() {
            Json::Null
        } else {
            match title.tracks.get(k) {
                Some((l, _)) => l.clone(),
                None => return raise("IndexError", "list index out of range"),
            }
        };
        let (c, rate) = if hd.truthy() {
            let parts = hd.as_arr().cloned().unwrap_or_default();
            let name = parts.first().map_or(String::new(), |x| x.to_str());
            (codec(&name)?, parts.get(1).map_or(0, |x| x.f() as i64))
        } else {
            (coding, 48000)
        };
        out.push((c, channels, lang3(&lang)?, rate));
    }
    Ok(out)
}

/// title_max_bps(title, max_bps)
pub fn title_max_bps(title: &BdTitle, max_bps: &Json) -> Result<Json> {
    let own = title.max_bps.filter(|m| (*m as f64) < max_bps.f()).map(Json::Int);
    let max_bps = own.as_ref().unwrap_or(max_bps);
    let peak = if title.audio_peak_bps.truthy() {
        N::of(&title.audio_peak_bps)?
    } else if title.e.lpcm_depth > 16 && title.e.audio_codec == "lpcm" {
        N::I(title.audio_bps())
    } else {
        N::I(0)
    };
    if !peak.truthy() {
        return Ok(max_bps.clone());
    }
    let streams = match &title.uhd {
        Some(_) => known("2160").streams_bps(),
        None => STREAMS_BPS,
    };
    let room = match peak {
        N::I(p) => N::I(streams - p),
        N::F(p) => N::F(streams as f64 - p),
    };
    // (min(max_bps, room): room only when it is less)
    Ok(if room.f() < N::of(max_bps)?.f() { room.json() } else { max_bps.clone() })
}

/// The crate's error as Python's: BdmvError, an OSError by its number, or
/// what Python would not catch.
pub fn bd_error(e: bdmvkit::errors::Error) -> PyErr {
    use bdmvkit::errors::Error;
    match e {
        Error::Bdmv(m) => PyErr { kind: "BdmvError".into(), message: m },
        Error::Os(m) => {
            let kind = match m.split_once(']').map(|(a, _)| a.trim_start_matches("[Errno ")) {
                Some("2") => "FileNotFoundError",
                Some("13") | Some("1") => "PermissionError",
                Some("21") => "IsADirectoryError",
                Some("20") => "NotADirectoryError",
                Some("17") => "FileExistsError",
                _ => "OSError",
            };
            PyErr { kind: kind.into(), message: m }
        }
        Error::Uncaught(k, m) => PyErr { kind: k.into(), message: m },
    }
}

/// A BdmvError as oncemore says it (library_failed); other errors as they are.
fn library(e: bdmvkit::errors::Error) -> PyErr {
    let e = bd_error(e);
    if e.kind != "BdmvError" {
        return e;
    }
    let extra = obj(vec![
        ("code", Json::str("library_failed")),
        ("params", obj(vec![("library", Json::str("bdmvkit")), ("detail", Json::Str(e.message.clone()))])),
    ]);
    PyErr { kind: "OncemoreError".into(), message: format!("{}\0\0{}", e.message, json::dumps(&extra)) }
}

/// scan_m2ts(path, video_pid): the key frames and times of a clip
pub fn scan_m2ts(path: &str, video_pid: i64) -> Result<bdmvkit::m2ts::ClipScan> {
    bdmvkit::m2ts::scan_m2ts(path, video_pid).map_err(library)
}

/// str.split() of whitespace
fn split_ws(s: &str) -> Vec<String> {
    let mut out = vec![];
    let mut cur = String::new();
    for c in s.chars() {
        if unicode::space(c) {
            if !cur.is_empty() {
                out.push(std::mem::take(&mut cur));
            }
        } else {
            cur.push(c);
        }
    }
    if !cur.is_empty() {
        out.push(cur);
    }
    out
}

/// picture_count(path): the pictures of an encoded .m2ts
pub fn picture_count(t: &mut Tools, path: &str) -> Result<Json> {
    let ffprobe = match t.find("ffprobe") {
        Some(p) => p,
        None => return raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType"),
    };
    let mut cmd = vec![ffprobe];
    cmd.extend(strs(&[
        "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0",
        path,
    ]));
    let (_, out, err) = tools::capture(t.host, &cmd, true, None)?;
    let text = |b: &[u8]| String::from_utf8_lossy(b).replace("\r\n", "\n").replace('\r', "\n");
    let words = split_ws(&text(&out));
    let n = match words.first() {
        Some(w) => py::int_of(w).ok(),
        None => None,
    };
    match n {
        Some(n) => Ok(n),
        None => {
            let e = text(&err);
            let cut: String = unicode::strip(&e).chars().take(200).collect();
            oncemore("OncemoreError", format!("{}: its pictures cannot be counted ({cut})", pypath::basename(path)), vec![])
        }
    }
}

/// What a menu's clip is (bdmenu.encode_menu): {"m2ts", "still",
/// "still_time", "loop_point", "audio"}.
pub type MenuClips = Json;

fn opt_i(v: Option<&Json>) -> Result<Option<i64>> {
    match v {
        None | Some(Json::Null) => Ok(None),
        Some(Json::Int(i)) => Ok(Some(*i)),
        Some(Json::Bool(b)) => Ok(Some(*b as i64)),
        Some(other) => raise("NotPorted", format!("an int expected, not {}", other.repr())),
    }
}

fn opt_num(v: Option<&Json>) -> Result<Option<Num>> {
    match v {
        None | Some(Json::Null) => Ok(None),
        Some(Json::Int(i)) => Ok(Some(Num::Int(*i))),
        Some(Json::Float(x)) => Ok(Some(Num::Float(*x))),
        Some(other) => raise("NotPorted", format!("a number expected, not {}", other.repr())),
    }
}

fn opt_str(v: &Json) -> Option<String> {
    match v {
        Json::Null => None,
        other => Some(other.to_str()),
    }
}

/// no_angles(menu): a menu's buttons for a Blu-ray (a button that picks an
/// angle opens its menu again with itself selected)
pub fn no_angles(menu: &model::Menu) -> Result<Vec<bp::Button>> {
    menu.buttons
        .iter()
        .map(|b| {
            let action = if b.action.starts_with("angle:") { format!("menu:{}:{}", menu.id, b.id) } else { b.action.clone() };
            Ok(bp::Button {
                id: b.id.clone(),
                action: Some(action),
                audio: opt_i(Some(&b.audio))?,
                subtitle: opt_i(Some(&b.subtitle))?,
                transition: b.transition.clone(),
                override_: b.override_.clone(),
            })
        })
        .collect()
}

/// A menu's button as bluray.Nav's `button` reads it (the button itself,
/// an angle button too; step 10b, §436)
pub fn nav_button(b: &model::Button) -> Result<bp::Button> {
    Ok(bp::Button {
        id: b.id.clone(),
        action: Some(b.action.clone()),
        audio: opt_i(Some(&b.audio))?,
        subtitle: opt_i(Some(&b.subtitle))?,
        transition: b.transition.clone(),
        override_: b.override_.clone(),
    })
}

/// What `program` is given besides the project.
#[derive(Default, Clone)]
pub struct Parts {
    /// {title id: encoded .m2ts}
    pub clips: Vec<(String, String)>,
    /// {menu id: {"m2ts", "still", "still_time", "loop_point", "audio"}}
    pub menus: Vec<(String, Json)>,
    /// the titles whose clip carries a pop-up menu
    pub popups: Vec<String>,
    /// {link transition video: encoded .m2ts}
    pub transitions: Vec<(String, String)>,
    /// {title id: [the .m2ts of its angles 2, 3 ...]}
    pub angles: Vec<(String, Vec<String>)>,
    /// {title id: the .m2ts of the black after it} (encode_black)
    pub tails: Vec<(String, String)>,
    // 2.0 reopen
    /// {title id: the clips of a disc it is made of as they are}
    pub ready: Vec<(String, Vec<bp::ReadyPiece>)>,
}

fn find<'a, T>(list: &'a [(String, T)], k: &str) -> Option<&'a T> {
    list.iter().find(|(x, _)| x == k).map(|(_, v)| v)
}

/// program(project, clips, menus, popups, transitions, angles, tails): the
/// project as a bdmvkit Program (titles: each title's BdTitle)
pub fn program(project: &Project, titles: &[BdTitle], parts: &Parts) -> Result<Program> {
    let own = BdDisc::of(&project.disc);
    let mut out_titles = vec![];
    for t in titles {
        let disc = own.for_title(t);
        let fps = title_fps(t, &disc);
        let audio = audio_streams(t)?
            .into_iter()
            .enumerate()
            .map(|(k, (coding, channels, lang, rate))| bp::Audio {
                coding,
                channels,
                lang,
                default: k < t.tracks.len() && t.tracks[k].1.truthy(),
                rate,
            })
            .collect();
        let subtitles = t
            .subtitles
            .iter()
            .map(|(lang, default, forced)| {
                Ok(bp::Subtitle { lang: lang3(lang)?, default: default.truthy(), forced: forced.truthy() })
            })
            .collect::<Result<Vec<_>>>()?;
        let chapters = t
            .e
            .chapters
            .iter()
            .map(|c| match c {
                Json::Int(i) => Ok(Num::Int(*i)),
                Json::Float(x) => Ok(Num::Float(*x)),
                other => raise("NotPorted", format!("a chapter time {}", other.repr())),
            })
            .collect::<Result<Vec<_>>>()?;
        out_titles.push(bp::Title {
            id: t.e.id.clone(),
            clip: find(&parts.clips, &t.e.id).cloned().unwrap_or_default(),
            fps: (Num::Int(fps.0), Num::Int(fps.1)),
            chapters,
            audio,
            subtitles,
            end: t.end_action.clone(),
            prohibit: t.prohibit.clone(),
            popup: parts.popups.contains(&t.e.id),
            popup_buttons: vec![],
            hold: t.hold,
            angles: find(&parts.angles, &t.e.id).cloned().unwrap_or_default(),
            tail_audio: match find(&parts.tails, &t.e.id) {
                Some(_) => Some(
                    audio_streams(t)?
                        .into_iter()
                        .map(|(_, _, lang, _)| bp::Audio {
                            coding: CODING_AC3,
                            channels: 2,
                            lang,
                            default: false,
                            rate: 48000,
                        })
                        .collect(),
                ),
                None => None,
            },
            tail: find(&parts.tails, &t.e.id).cloned(),
            video: t.video.clone(),
            ts_rate: match &t.uhd {
                Some(m) => Some(m.mux_bps() / 8),
                None => t.video.as_deref().map(|v| known(v).mux_bps / 8),
            },
            dynamic_range: t.uhd.as_ref().map_or("sdr", |m| m.range.on_disc().0).into(),
            color_space: t.uhd.as_ref().and_then(|m| m.range.on_disc().1),
            ready: vec![],
        });
        // 2.0 reopen
        if let (Some(pieces), Some(title)) = (find(&parts.ready, &t.e.id), out_titles.last_mut()) {
            as_it_is(title, pieces, t)?;
        }
    }
    let mut menus = vec![];
    for m in &project.menus {
        let info = find(&parts.menus, &m.id).cloned().unwrap_or(Json::Obj(vec![]));
        menus.push(bp::Menu {
            id: m.id.clone(),
            clip: info.get("m2ts").and_then(|x| x.as_str()).unwrap_or("").to_string(),
            buttons: no_angles(m)?,
            fps: None,
            default: opt_str(&m.default_button),
            still: info.get("still").is_none_or(|x| x.truthy()),
            still_time: opt_i(info.get("still_time"))?,
            loop_point: opt_num(info.get("loop_point"))?,
            loop_: opt_i(Some(&m.loop_))?,
            end: Some(m.end_action.clone()),
            music: info.get("audio").is_some_and(|x| x.truthy()),
            prohibit: m.prohibit.clone(),
            dynamic_range: if project.disc.uhd.is_some() { uhd::menu_range(&project.disc, m).on_disc().0 } else { "sdr" }.into(),
        });
    }
    let playlists = project
        .playlists
        .iter()
        .map(|x| bp::Playlist {
            id: x.id.clone(),
            items: x
                .items
                .iter()
                .map(|it| bp::PlaylistItem { title: it.title_id.clone(), first: it.first, last: it.last })
                .collect(),
            order: x.order.to_str(),
            end: Some(x.end_action.clone()),
        })
        .collect();
    let mut made = Program {
        titles: out_titles,
        playlists,
        menus,
        first_play: project.disc.first_play.clone(),
        title_key: project.disc.title_key.clone(),
        fps: Some((Num::Int(own.fps.0), Num::Int(own.fps.1))),
        video: own.video.clone(),
        transitions: parts.transitions.clone(),
    };
    if !crate::contract::as_1_6() {
        keep_lit(project, &mut made);
    }
    Ok(made)
}

/// A menu that repeats reads its buttons again each time, which take the lit one from the player (bdmenu.encode_menu);
/// so it has to be told the first one when the menu opens, as it is as soon as one link to the menu names its button (§533)
fn keep_lit(project: &Project, made: &mut Program) {
    for m in project.menus.iter().filter(|m| !m.still && !crate::bdmenu::plays_still(m) && m.buttons.len() > 1) {
        let button = m.default_button.as_str().filter(|b| !b.is_empty()).map_or_else(|| m.buttons[0].id.clone(), str::to_string);
        let (plain, named) = (format!("menu:{}", m.id), format!("menu:{}:{button}", m.id));
        let mut links: Vec<&mut String> = made.first_play.iter_mut().collect();
        links.extend(made.titles.iter_mut().filter_map(|t| t.end.as_mut()));
        links.extend(made.playlists.iter_mut().filter_map(|t| t.end.as_mut()));
        for menu in made.menus.iter_mut() {
            links.extend(menu.end.as_mut());
            links.extend(menu.buttons.iter_mut().filter_map(|b| b.action.as_mut()));
        }
        if let Some(link) = links.into_iter().find(|x| **x == plain) {
            *link = named;
        }
    }
}

/// write_bdmv(project, clips, out_dir, ...): the BDMV folder (the streams
/// moved into BDMV/STREAM)
pub fn write_bdmv(project: &Project, titles: &[BdTitle], parts: &Parts, out_dir: &str) -> Result<Json> {
    let p = program(project, titles, parts)?;
    // a title or menu with no stream: the Program holds None there, which
    // write_program finds after its check, before it makes a folder (os.stat)
    let none = titles.iter().any(|t| find(&parts.clips, &t.e.id).is_none() && find(&parts.ready, &t.e.id).is_none())
        || project.menus.iter().any(|m| {
            find(&parts.menus, &m.id).and_then(|i| i.get("m2ts").and_then(|x| x.as_str()).map(|_| ())).is_none()
        });
    if none {
        p.check().map_err(library)?;
        return raise("TypeError", "stat: path should be string, bytes, os.PathLike or integer, not NoneType");
    }
    let out = bdmvkit::nav::write_program(&p, out_dir, true).map_err(library)?;
    Ok(obj(vec![
        ("titles", Json::Int(out.titles as i64)),
        ("playlists", Json::Arr(out.playlists.iter().map(|s| Json::str(s)).collect())),
    ]))
}

/// _parts(program, nav, kind, ident, pieces): (piece, first, last) of one
/// Blu-ray title's playlist (bdmvkit's own, which its crate keeps to
/// itself)
pub fn parts_of<'a>(
    p: &Program,
    nav: &bdmvkit::nav::Navigation,
    kind: &str,
    ident: &Json,
    pieces: &'a [(String, bdmvkit::nav::Piece)],
) -> Result<Vec<(&'a bdmvkit::nav::Piece, i64, Option<i64>)>> {
    let piece = |k: &Json| -> Result<&'a bdmvkit::nav::Piece> {
        let key = match k {
            Json::Str(s) => s.clone(),
            other => return raise("KeyError", other.repr()),
        };
        match pieces.iter().find(|(x, _)| *x == key) {
            Some((_, v)) => Ok(v),
            None => raise("KeyError", py::repr_str(&key)),
        }
    };
    match kind {
        "title" => Ok(vec![(piece(ident)?, 1, None)]),
        "playlist" => {
            let Some(pl) = p.playlists.iter().find(|x| Json::Str(x.id.clone()) == *ident) else {
                return raise("StopIteration", "");
            };
            pl.items.iter().map(|it| Ok((piece(&Json::Str(it.title.clone()))?, it.first, it.last))).collect()
        }
        "menu" => Ok(vec![(piece(&Json::Str(format!("menu:{}", ident.to_str())))?, 1, None)]),
        "transition" => {
            let k = match ident {
                Json::Int(i) => *i - 1,
                other => {
                    return raise("TypeError", format!("unsupported operand type(s) for -: '{}' and 'int'", other.class()))
                }
            };
            let n = nav.transitions.len() as i64;
            let at = if k < 0 { k + n } else { k };
            if at < 0 || at >= n {
                return raise("IndexError", "list index out of range");
            }
            let key = nav.transitions[at as usize].0.clone().map_or(Json::Null, Json::Str);
            Ok(vec![(piece(&key)?, 1, None)])
        }
        _ => p.titles.iter().map(|t| Ok((piece(&Json::Str(t.id.clone()))?, 1, None))).collect(),
    }
}

/// One of Navigation's titles: (kind, ident, end), ident a str, an int
/// (a link transition's number) or None (play all).
pub type NavTitle = (String, Json, Option<String>);

/// disc_titles(project): the Blu-ray titles in order and {action: number}
pub fn disc_titles(project: &Project, titles: &[BdTitle]) -> Result<(Vec<NavTitle>, Vec<(String, i64)>)> {
    let p = program(project, titles, &Parts::default())?;
    let nav = bdmvkit::nav::Navigation::new(&p).map_err(bd_error)?;
    let list = nav
        .titles
        .iter()
        .map(|(k, i, e)| {
            let i = match i {
                bdmvkit::nav::Ident::None => Json::Null,
                bdmvkit::nav::Ident::Str(s) => Json::str(s),
                bdmvkit::nav::Ident::Int(n) => Json::Int(*n),
            };
            (k.to_string(), i, e.clone())
        })
        .collect();
    Ok((list, nav.numbers.clone()))
}

/// navigation(project, menus): (objects, first play object, top menu object)
pub fn navigation(
    project: &Project,
    titles: &[BdTitle],
    menus: &[(String, (bool, i64))],
) -> Result<(Vec<Vec<bdmvkit::hdmv::Cmd>>, i64, i64)> {
    let p = program(project, titles, &Parts::default())?;
    let nav = bdmvkit::nav::Navigation::new(&p).map_err(bd_error)?;
    let objects = nav.objects(menus).map_err(bd_error)?;
    Ok((objects, nav.first_play, nav.top_menu))
}

/// playlist_items(project, kind, ident, pieces): (items, marks) of one
/// Blu-ray title's playlist
pub fn playlist_items(
    project: &Project,
    titles: &[BdTitle],
    kind: &str,
    ident: &Json,
    pieces: &[(String, bdmvkit::nav::Piece)],
) -> Result<(Vec<bdmvkit::playlist::Item>, Vec<(i64, i64)>)> {
    let p = program(project, titles, &Parts::default())?;
    let nav = bdmvkit::nav::Navigation::new(&p).map_err(bd_error)?;
    let parts = parts_of(&p, &nav, kind, ident, pieces)?;
    bdmvkit::nav::parts_items(&parts).map_err(bd_error)
}

// -- 2.0 reopen

/// A title made of clips of a disc as they are: its tracks are those its clips list, and its chapters count from where it
/// starts to play.
fn as_it_is(title: &mut bp::Title, pieces: &[bp::ReadyPiece], t: &BdTitle) -> Result<()> {
    title.ready = pieces.to_vec();
    title.clip = String::new();
    let first = &pieces[0];
    let lead = match bdmvkit::clip::read_clpi(&first.clpi) {
        Ok(info) if t.e.clips.is_empty() => (first.first - info.start) as f64 / 45_000.0,
        _ => 0.0,
    };
    if lead > 0.0 {
        title.chapters = title.chapters.iter().map(|c| Num::Float((c.f() - lead).max(0.0))).collect();
    }
    let of = |kind: &str| first.streams.iter().filter(|x| x.kind() == Some(kind)).cloned().collect::<Vec<_>>();
    let lang = |x: &bdmvkit::playlist::StreamEntry| String::from_utf8_lossy(x.lang()).into_owned();
    title.audio = of("audio")
        .iter()
        .enumerate()
        .map(|(k, x)| bp::Audio {
            coding: x.attributes[0] as i64,
            channels: if matches!(x.attributes[1] >> 4, 1 | 3) { 2 } else { 6 },
            lang: lang(x),
            default: t.tracks.get(k).is_some_and(|x| x.1.truthy()),
            rate: 48000,
        })
        .collect();
    if title.tail.is_some() {
        let like = |a: &bp::Audio| bp::Audio { coding: CODING_AC3, channels: 2, lang: a.lang.clone(), default: false, rate: 48000 };
        title.tail_audio = Some(title.audio.iter().map(like).collect());
    }
    title.subtitles = of("pg")
        .iter()
        .enumerate()
        .map(|(k, x)| bp::Subtitle {
            lang: lang(x),
            default: t.subtitles.get(k).is_some_and(|x| x.1.truthy()),
            forced: t.subtitles.get(k).is_some_and(|x| x.2.truthy()),
        })
        .collect();
    Ok(())
}

/// The project's two letters of a disc's three-letter language, None for one it has no name for.
pub fn lang2(three: &str) -> Option<&'static str> {
    LANGS.iter().find(|l| l.1 == three).map(|l| l.0)
}
