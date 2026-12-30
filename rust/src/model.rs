//! The project model of oncemore.project (Disc, Title, Menu, Button and
//! the rest) as build_project makes it, and the properties the build
//! reads off it. A value written in the project and passed on as it is
//! stays a Json (its int or float, as Python keeps it); what the builder
//! works out has its own type. `to_json` gives each object's fields in the
//! dataclass's order, as the parity driver writes Python's.

use crate::json::Json;
use crate::look::Look;
use crate::navscript::{self, Stmt};
use crate::project::parse_action;

pub fn s(v: &str) -> Json {
    Json::str(v)
}

pub fn os(v: &Option<String>) -> Json {
    v.as_ref().map(|x| Json::str(x)).unwrap_or(Json::Null)
}

pub fn of(v: Option<f64>) -> Json {
    v.map(Json::Float).unwrap_or(Json::Null)
}

fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn arr<T>(items: &[T], f: impl Fn(&T) -> Json) -> Json {
    Json::Arr(items.iter().map(f).collect())
}

fn opt<T>(v: &Option<T>, f: impl Fn(&T) -> Json) -> Json {
    v.as_ref().map(f).unwrap_or(Json::Null)
}

/// (width, height, frame rate) of a standard ("NTSC", "PAL").
pub fn standard(name: &str) -> Option<(i64, i64, (i64, i64))> {
    match name {
        "NTSC" => Some((720, 480, (30000, 1001))),
        "PAL" => Some((720, 576, (25, 1))),
        _ => None,
    }
}

trait With {
    fn with(self, more: Option<(&str, Json)>) -> Json;
}

impl With for Json {
    /// One thing more in an object, when there is one
    fn with(mut self, more: Option<(&str, Json)>) -> Json {
        if let (Some((k, v)), Json::Obj(o)) = (more, &mut self) {
            o.push((k.into(), v));
        }
        self
    }
}

#[derive(Clone, Debug)]
pub struct Disc {
    pub label: String,
    pub standard: String,
    pub aspect: String,
    pub target: Json,
    pub first_play: Option<String>,
    pub name: Option<String>,
    pub written: Option<String>,
    pub font: Option<String>,
    pub video_bitrate: Json,
    pub subtitle_style: Json,
    pub title_key: Option<String>,
    pub rom_files: Vec<String>,
    pub bluray_target: Json,
    pub bluray_video: Json,
    pub bluray_quality: Json,
    pub bluray_hardware: bool,
    pub bluray_end_black: Json,
    pub web_height: Json,
    pub web_quality: Json,
    pub web_audio_bitrate: Json,
    pub subtitles_off: bool,
    pub format: Json,
    pub layer_break: Option<(String, Json)>,
    pub thumbnail_offset: f64,
    pub output_folder: Json,
    pub burn_speed: Json,
    /// bdmenu.HDDisc (step 10b, §436): the HD frame's (width, height) and
    /// the nav_scale (kx, ky) a menu drawn on it is laid out with
    pub hd: Option<(i64, i64, f64, f64)>,
    // 2.0 avchd
    /// disc.avchd.video: "usual" or "progressive" (1080 at 50 or 59.94p)
    pub avchd_video: String,
    // 2.0 uhd
    /// a 4K Blu-ray is being made (as_uhd): its settings beside those the
    /// bluray_ fields then hold
    pub uhd: Option<crate::uhd::Uhd>,
    // 2.0 encode
    /// disc.bluray.fit is "disc" (§501)
    pub bluray_fit: bool,
}

impl Disc {
    /// The disc of a 4K build (2.0): disc.uhd's settings where the Blu-ray's
    /// stand, so that the Blu-ray's way through the build is its way too
    pub fn as_uhd(&mut self, set: &Json) {
        let g = |k: &str, d: Json| set.get(k).cloned().unwrap_or(d);
        self.bluray_video = s("2160");
        self.bluray_target = g("target", s("BD25"));
        self.bluray_quality = g("quality", Json::Int(18));
        self.bluray_fit = false;
        self.bluray_hardware = g("hardware_encoder", Json::Bool(false)).truthy();
        self.bluray_end_black = g("end_black", Json::Int(8));
        self.uhd = Some(crate::uhd::Uhd { range: g("dynamic_range", s("auto")).to_str(), aacs: g("aacs_folder", Json::Bool(false)).truthy() });
    }

    pub fn width(&self) -> i64 {
        if let Some(h) = self.hd {
            return h.0;
        }
        standard(&self.standard).map(|s| s.0).unwrap_or(0)
    }
    pub fn height(&self) -> i64 {
        if let Some(h) = self.hd {
            return h.1;
        }
        standard(&self.standard).map(|s| s.1).unwrap_or(0)
    }
    pub fn fps(&self) -> (i64, i64) {
        standard(&self.standard).map(|s| s.2).unwrap_or((0, 1))
    }
    /// The display aspect as a number ("16:9" -> 1.777...), None when the
    /// aspect is not two numbers (the schema allows only 4:3 and 16:9).
    pub fn dar(&self) -> Option<f64> {
        let (a, b) = self.aspect.split_once(':')?;
        let (a, b) = (a.parse::<i64>().ok()?, b.parse::<i64>().ok()?);
        if b == 0 {
            return None;
        }
        Some(a as f64 / b as f64)
    }

    pub fn to_json(&self) -> Json {
        let mut v = obj(vec![
            ("label", s(&self.label)),
            ("standard", s(&self.standard)),
            ("aspect", s(&self.aspect)),
            ("target", self.target.clone()),
            ("first_play", os(&self.first_play)),
            ("name", os(&self.name)),
            ("written", os(&self.written)),
            ("font", os(&self.font)),
            ("video_bitrate", self.video_bitrate.clone()),
            ("subtitle_style", self.subtitle_style.clone()),
            ("title_key", os(&self.title_key)),
            ("rom_files", arr(&self.rom_files, |x| s(x))),
            ("bluray_target", self.bluray_target.clone()),
            ("bluray_video", self.bluray_video.clone()),
            ("bluray_quality", self.bluray_quality.clone()),
            ("bluray_hardware", Json::Bool(self.bluray_hardware)),
            ("bluray_end_black", self.bluray_end_black.clone()),
            ("web_height", self.web_height.clone()),
            ("web_quality", self.web_quality.clone()),
            ("web_audio_bitrate", self.web_audio_bitrate.clone()),
            ("subtitles_off", Json::Bool(self.subtitles_off)),
            ("format", self.format.clone()),
            (
                "layer_break",
                opt(&self.layer_break, |(t, c)| Json::Arr(vec![s(t), c.clone()])),
            ),
            ("thumbnail_offset", Json::Float(self.thumbnail_offset)),
            ("output_folder", self.output_folder.clone()),
            ("burn_speed", self.burn_speed.clone()),
        ])
        .with(self.uhd.as_ref().map(|u| ("uhd", Json::Arr(vec![s(&u.range), Json::Bool(u.aacs)]))));
        if let (true, Json::Obj(items)) = (self.bluray_fit, &mut v) {
            items.push(("bluray_fit".into(), Json::Bool(true)));
        }
        v
    }
}

#[derive(Clone, Debug)]
pub struct AudioTrack {
    pub source: Option<String>,
    pub stream: Json,
    pub lang: Json,
    pub default: bool,
}

#[derive(Clone, Debug)]
pub struct SubtitleTrack {
    pub file: Option<String>,
    pub lang: Json,
    pub default: bool,
    pub position: Json,
    pub color: Json,
    pub offset: f64,
    pub forced: bool,
    pub style: Json,
    // 2.0 reopen
    /// the k-th picture subtitle (from 1) in `file`, and the 16 colours of a DVD's
    pub stream: Option<i64>,
    pub palette: Vec<String>,
    /// its pictures moved in time or taken out: [{number, start, end, removed}]
    pub pictures: Json,
}

/// An object with the look beside it, when there is one (none: as in 1.6).
pub fn with_look(look: &Look, mut v: Json) -> Json {
    if let (false, Json::Obj(o)) = (look.plain(), &mut v) {
        o.push(("look".into(), look.to_json()));
    }
    v
}

#[derive(Clone, Debug)]
pub struct Clip {
    pub source: Option<String>,
    pub start: f64,
    pub end: Option<f64>,
    /// resolved from the file (clips.resolve); None until then
    pub duration: Option<f64>,
    pub hold: Option<f64>,
    pub fit: Json,
    pub transition: Json,
    pub transition_duration: f64,
    /// its own over its title's (2.0, §492)
    pub look: Look,
}

#[derive(Clone, Debug)]
pub struct TitleButton {
    pub id: Json,
    pub start: f64,
    pub end: Option<f64>,
    pub x: Json,
    pub y: Json,
    pub width: Json,
    pub height: Json,
    pub action: String,
}

#[derive(Clone, Debug)]
pub struct Slide {
    pub image: Option<String>,
    pub duration: f64,
    pub fit: Json,
    pub transition: Json,
    pub transition_duration: Json,
    pub pan_zoom: Json,
}

#[derive(Clone, Debug)]
pub struct Slideshow {
    pub slides: Vec<Slide>,
    pub transition: Json,
    pub transition_duration: f64,
    pub pan_zoom: Json,
    pub audio_fade: f64,
    pub audio: Json,
    pub background_color: Json,
    pub fit: Json,
    pub fit_to_audio: bool,
    pub advance: Json,
    pub auto_chapters: bool,
    /// fitted to its music: the music's length, once probed
    pub music_length: Json,
}

/// slideshow.TRANSITIONS's names (each is a transition, not a cut).
const TRANSITIONS: [&str; 16] = [
    "crossfade",
    "dissolve",
    "fadeblack",
    "fadewhite",
    "wipeleft",
    "wiperight",
    "wipeup",
    "wipedown",
    "slideleft",
    "slideright",
    "slideup",
    "slidedown",
    "circleopen",
    "circleclose",
    "radial",
    "pixelize",
];

impl Slideshow {
    /// The music files, in order (Slideshow.music).
    pub fn music(&self) -> Vec<Json> {
        match &self.audio {
            a if !a.truthy() => vec![],
            Json::Str(_) => vec![self.audio.clone()],
            Json::Arr(items) => items.clone(),
            other => vec![other.clone()],
        }
    }

    /// Start of every slide (round(t, 3)).
    pub fn starts(&self) -> Vec<f64> {
        let mut out = Vec::new();
        let mut t = 0.0;
        for sl in &self.slides {
            out.push(crate::py::round_to(t, 3));
            t += sl.duration;
        }
        out
    }

    /// Slideshow.chapter_times: where each slide is all there, the transition into it over (§542)
    pub fn chapter_times(&self) -> Vec<f64> {
        let at = |(k, t): (usize, f64)| crate::py::round_to(t + if k > 0 { self.fade_after(k - 1) } else { 0.0 }, 3);
        self.starts().into_iter().enumerate().map(at).collect()
    }

    /// Seconds of the transition from slide `k` to the next, 0 for a cut. (A random
    /// transition is always one of TRANSITIONS, so which does not matter.)
    fn fade_after(&self, k: usize) -> f64 {
        let own = &self.slides[k].transition;
        match if own.truthy() { own } else { &self.transition } {
            Json::Str(n) if n == "random" || TRANSITIONS.contains(&n.as_str()) => self.transition_duration,
            _ => 0.0,
        }
    }

    /// Slideshow.fade: the longest transition, 0 with only cuts.
    pub fn fade(&self) -> f64 {
        // (max() of floats: the first of equal ones; NaN never wins)
        (0..self.slides.len().saturating_sub(1)).map(|k| self.fade_after(k)).fold(0.0, |best, f| if f > best { f } else { best })
    }

    pub fn to_json(&self) -> Json {
        obj(vec![
            (
                "slides",
                arr(&self.slides, |x| {
                    let mut fields = vec![
                        ("image", os(&x.image)),
                        ("duration", Json::Float(x.duration)),
                        ("fit", x.fit.clone()),
                        ("transition", x.transition.clone()),
                        ("pan_zoom", x.pan_zoom.clone()),
                    ];
                    if x.transition_duration != Json::Null {
                        fields.push(("transition_duration", x.transition_duration.clone()));
                    }
                    obj(fields)
                }),
            ),
            ("transition", self.transition.clone()),
            ("transition_duration", Json::Float(self.transition_duration)),
            ("pan_zoom", self.pan_zoom.clone()),
            ("audio_fade", Json::Float(self.audio_fade)),
            ("audio", self.audio.clone()),
            ("background_color", self.background_color.clone()),
            ("fit", self.fit.clone()),
            ("fit_to_audio", Json::Bool(self.fit_to_audio)),
            ("advance", self.advance.clone()),
            ("auto_chapters", Json::Bool(self.auto_chapters)),
            ("music_length", self.music_length.clone()),
            ("extra", Json::Obj(vec![])),
        ])
    }
}

#[derive(Clone, Debug)]
pub struct Title {
    pub id: String,
    pub name: Json,
    pub source: Option<String>,
    pub chapters: Vec<f64>,
    pub audio_codec: Json,
    pub audio_bitrate: Json,
    pub audio_channels: Json,
    pub audio_channels_given: bool,
    pub end_action: String,
    pub number: i64,
    pub audio_tracks: Vec<AudioTrack>,
    pub subtitles: Vec<SubtitleTrack>,
    pub aspect: Option<String>,
    pub titleset: i64,
    pub global_number: i64,
    pub remote_menu: Option<String>,
    pub slideshow: Option<Slideshow>,
    pub video_bitrate: Json,
    pub web_quality: Json,
    pub audio_passthrough: bool,
    pub chapter_names: Vec<Json>,
    pub chapter_breaks: Vec<Json>,
    pub chapter_posters: Vec<Option<f64>>,
    pub scan: Json,
    pub transcode: Json,
    pub picture: Option<String>,
    pub clips: Vec<Clip>,
    pub clip_chapters: bool,
    pub captions: Option<String>,
    pub captions_offset: f64,
    pub prohibit: Vec<String>,
    pub angles: Vec<Option<String>>,
    pub buttons: Vec<TitleButton>,
    pub button_highlight: Json,
    pub button_select: Json,
    pub fit: Json,
    pub background_color: Json,
    pub audio_delay: Json,
    pub audio_gain: f64,
    pub loudness: Option<f64>,
    pub loudness_from_disc: bool,
    pub tone_map: Json,
    pub lpcm_bits: Json,
    pub dither: Json,
    // step 8f (DECISIONS §423): what a build sets (build.inspect)
    pub video_mode: Option<String>,
    pub bd_copy: bool,
    pub bd_headers: bool,
    pub dts_hd: Vec<Json>,
    pub audio_peak_bps: Json,
    pub lpcm_depth: i64,
    pub lpcm_dither: Option<String>,
    // 2.0 (DECISIONS §492)
    pub look: Look,
    // 2.0 sound (soundmix.rs): Null for a title without them
    pub mix: Json,
    pub fade: Json,
    /// that of each of `angles`, over the title's
    pub angle_looks: Vec<Look>,
    /// 2.0 picture: text and pictures over it (hidden ones left out)
    pub overlays: Vec<crate::titleoverlay::TitleOverlay>,
    // 2.0 avchd
    /// titles[].avchd_video: this title's own
    pub avchd_video: Option<String>,
    /// its kind of picture when it is not the disc's (bdkind), and the most
    /// its picture may take; both set by build.inspect
    pub bd_video: Option<String>,
    pub bd_max_bps: Option<i64>,
    // 2.0 uhd
    /// titles[].dynamic_range: "hdr10", "sdr" or None (the disc's)
    pub dynamic_range: Option<String>,
    /// what a 4K disc gets of it, set by build.inspect
    pub uhd: Option<crate::uhd::Made>,
    // 2.0 encode
    /// `transcode` is "auto" in the file: buildflow/auto.rs settles it (§502)
    pub auto: bool,
    // 2.0 reopen
    /// the clips of a disc this title is made of as they are (reopen::ready); empty: it is encoded or copied
    pub ready: Vec<bdmvkit::program::ReadyPiece>,
}

impl Title {
    /// The look of angle `k` + 2 (2.0, §492).
    pub fn angle_look(&self, k: usize) -> Look {
        self.angle_looks.get(k).cloned().unwrap_or_else(|| self.look.clone())
    }

    /// Its picture on the disc is not the recording's own (2.0, §492).
    pub fn changed(&self) -> bool {
        !self.look.plain() || !self.overlays.is_empty() || self.clips.iter().any(|c| !c.look.plain())
    }

    /// What 2.0 has settled about its picture, for the calls and the keys:
    /// nothing of an old project
    pub fn settled(&self) -> Vec<(String, Json)> {
        let mut out = vec![];
        if let Some(v) = &self.bd_video {
            out.push(("bd_video".to_string(), s(v)));
        }
        if let Some(v) = self.bd_max_bps {
            out.push(("bd_max_bps".to_string(), Json::Int(v)));
        }
        if let Some(m) = &self.uhd {
            out.push(("uhd".to_string(), m.json()));
        }
        out
    }

    /// One track's bits a second (LPCM: 96000 x the depth, 16 until a build
    /// measures the source; else the bitrate).
    pub fn track_bps(&self) -> Json {
        if self.audio_codec == s("lpcm") {
            Json::Int(96_000 * self.lpcm_depth)
        } else {
            self.audio_bitrate.clone()
        }
    }

    /// All its sound tracks together (an int, or None for no sound... never:
    /// at least one track counts).
    pub fn audio_bps(&self) -> Json {
        let k = self.audio_tracks.len().max(1) as i128;
        match self.track_bps() {
            Json::Int(v) => int128(v as i128 * k),
            Json::Big(t) => match t.parse::<i128>() {
                Ok(v) => int128(v.saturating_mul(k)),
                Err(_) => Json::Big(t),
            },
            other => other,
        }
    }

    pub fn to_json(&self) -> Json {
        let audio_tracks = arr(&self.audio_tracks, |a| {
            obj(vec![
                ("source", os(&a.source)),
                ("stream", a.stream.clone()),
                ("lang", a.lang.clone()),
                ("default", Json::Bool(a.default)),
            ])
        });
        let subtitles = arr(&self.subtitles, |x| {
            let mut v = obj(vec![
                ("file", os(&x.file)),
                ("lang", x.lang.clone()),
                ("default", Json::Bool(x.default)),
                ("position", x.position.clone()),
                ("color", x.color.clone()),
                ("offset", Json::Float(x.offset)),
                ("forced", Json::Bool(x.forced)),
                ("style", x.style.clone()),
            ]);
            // 2.0 reopen
            if let (Json::Obj(o), Some(n)) = (&mut v, x.stream) {
                o.push(("stream".into(), Json::Int(n)));
                o.push(("palette".into(), Json::Arr(x.palette.iter().map(|c| s(c)).collect())));
                o.push(("pictures".into(), x.pictures.clone()));
            }
            v
        });
        let clips = arr(&self.clips, |c| {
            with_look(&c.look, obj(vec![
                ("source", os(&c.source)),
                ("start", Json::Float(c.start)),
                ("end", of(c.end)),
                ("duration", of(c.duration)),
                ("hold", of(c.hold)),
                ("fit", c.fit.clone()),
                ("transition", c.transition.clone()),
                ("transition_duration", Json::Float(c.transition_duration)),
            ]))
        });
        let buttons = arr(&self.buttons, |b| {
            obj(vec![
                ("id", b.id.clone()),
                ("start", Json::Float(b.start)),
                ("end", of(b.end)),
                ("x", b.x.clone()),
                ("y", b.y.clone()),
                ("width", b.width.clone()),
                ("height", b.height.clone()),
                ("action", s(&b.action)),
            ])
        });
        let v = with_look(&self.look, obj(vec![
            ("id", s(&self.id)),
            ("name", self.name.clone()),
            ("source", os(&self.source)),
            ("chapters", arr(&self.chapters, |x| Json::Float(*x))),
            ("audio_codec", self.audio_codec.clone()),
            ("audio_bitrate", self.audio_bitrate.clone()),
            ("audio_channels", self.audio_channels.clone()),
            ("audio_channels_given", Json::Bool(self.audio_channels_given)),
            ("end_action", s(&self.end_action)),
            ("number", Json::Int(self.number)),
            ("audio_tracks", audio_tracks),
            ("subtitles", subtitles),
            ("aspect", os(&self.aspect)),
            ("titleset", Json::Int(self.titleset)),
            ("global_number", Json::Int(self.global_number)),
            ("remote_menu", os(&self.remote_menu)),
            ("slideshow", opt(&self.slideshow, |x| x.to_json())),
            ("video_bitrate", self.video_bitrate.clone()),
            ("web_quality", self.web_quality.clone()),
            ("audio_passthrough", Json::Bool(self.audio_passthrough)),
            ("chapter_names", Json::Arr(self.chapter_names.clone())),
            ("chapter_breaks", Json::Arr(self.chapter_breaks.clone())),
            ("chapter_posters", arr(&self.chapter_posters, |x| of(*x))),
            ("scan", self.scan.clone()),
            ("transcode", self.transcode.clone()),
            ("picture", os(&self.picture)),
            ("clips", clips),
            ("clip_chapters", Json::Bool(self.clip_chapters)),
            ("video_mode", os(&self.video_mode)),
            ("bd_copy", Json::Bool(self.bd_copy)),
            ("bd_headers", Json::Bool(self.bd_headers)),
            ("dts_hd", Json::Arr(self.dts_hd.clone())),
            ("audio_peak_bps", self.audio_peak_bps.clone()),
            ("captions", os(&self.captions)),
            ("captions_offset", Json::Float(self.captions_offset)),
            ("prohibit", arr(&self.prohibit, |x| s(x))),
            ("angles", arr(&self.angles, os)),
            ("buttons", buttons),
            ("button_highlight", self.button_highlight.clone()),
            ("button_select", self.button_select.clone()),
            ("fit", self.fit.clone()),
            ("background_color", self.background_color.clone()),
            ("audio_delay", self.audio_delay.clone()),
            ("audio_gain", Json::Float(self.audio_gain)),
            ("loudness", of(self.loudness)),
            ("loudness_from_disc", Json::Bool(self.loudness_from_disc)),
            ("tone_map", self.tone_map.clone()),
            ("lpcm_bits", self.lpcm_bits.clone()),
            ("dither", self.dither.clone()),
            ("lpcm_depth", Json::Int(self.lpcm_depth)),
            ("lpcm_dither", os(&self.lpcm_dither)),
        ]));
        let sound = [("mix", &self.mix), ("fade", &self.fade)].into_iter().filter(|(_, v)| v.truthy()).map(|(k, v)| (k.into(), v.clone())).collect();
        plus(plus(v, sound), self.settled())
    }
}

/// An object with more keys at its end
pub fn plus(v: Json, more: Vec<(String, Json)>) -> Json {
    match v {
        Json::Obj(mut o) => {
            o.extend(more);
            Json::Obj(o)
        }
        v => v,
    }
}

pub fn int128(v: i128) -> Json {
    if let Ok(i) = i64::try_from(v) {
        Json::Int(i)
    } else {
        Json::Big(v.to_string())
    }
}

#[derive(Clone, Debug)]
pub struct Animate {
    pub start: f64,
    pub duration: f64,
    pub dx: Json,
    pub dy: Json,
    pub scale: f64,
    pub fade: bool,
    pub keys: Option<Vec<(f64, Json, Json, f64)>>,
}

impl Animate {
    pub fn end(&self) -> f64 {
        self.start + self.duration
    }
    fn to_json(&self) -> Json {
        obj(vec![
            ("start", Json::Float(self.start)),
            ("duration", Json::Float(self.duration)),
            ("dx", self.dx.clone()),
            ("dy", self.dy.clone()),
            ("scale", Json::Float(self.scale)),
            ("fade", Json::Bool(self.fade)),
            (
                "keys",
                opt(&self.keys, |k| {
                    arr(k, |(t, x, y, o)| {
                        Json::Arr(vec![Json::Float(*t), x.clone(), y.clone(), Json::Float(*o)])
                    })
                }),
            ),
        ])
    }
}

/// A light round the letters (DECISIONS §600)
#[derive(Clone, Debug, PartialEq)]
pub struct Glow {
    pub color: String,
    /// how far it reaches, in lines of the menu's height
    pub size: f64,
    /// 0 to 1
    pub strength: f64,
}

/// The text style of a Text and a Button (`style()` of the builder).
#[derive(Clone, Debug)]
pub struct Style {
    pub font: Option<String>,
    pub outline: Json,
    pub outline_width: Json,
    pub shadow: Json,
    pub shadow_offset: Json,
    /// 2.6 (DECISIONS §600): 0, None and none leave the text as drawtext draws it
    pub shadow_blur: f64,
    pub glow: Option<Glow>,
    pub gradient: Vec<String>,
    pub bold: bool,
    pub italic: bool,
    pub letter_spacing: Json,
    pub kerning: bool,
    pub rotate: f64,
    pub flip: Json,
}

impl Style {
    /// Whether the engine draws its letters itself (textfx.rs), not ffmpeg's drawtext
    pub fn effects(&self) -> bool {
        self.glow.is_some() || !self.gradient.is_empty() || (self.shadow.truthy() && self.shadow_blur > 0.0)
    }

    /// (only when set: what the menus made before are kept under stays)
    fn effects_json(&self, out: &mut Json) {
        let Json::Obj(o) = out else { return };
        if self.shadow_blur > 0.0 {
            o.push(("shadow_blur".into(), Json::Float(self.shadow_blur)));
        }
        if let Some(g) = &self.glow {
            o.push(("glow".into(), Json::Arr(vec![s(&g.color), Json::Float(g.size), Json::Float(g.strength)])));
        }
        if !self.gradient.is_empty() {
            o.push(("gradient".into(), arr(&self.gradient, |c| s(c))));
        }
    }
}

impl Default for Style {
    fn default() -> Self {
        Style {
            font: None,
            outline: Json::Null,
            outline_width: Json::Int(2),
            shadow: Json::Null,
            shadow_offset: Json::Int(3),
            shadow_blur: 0.0,
            glow: None,
            gradient: vec![],
            bold: false,
            italic: false,
            letter_spacing: Json::Int(0),
            kerning: true,
            rotate: 0.0,
            flip: Json::Null,
        }
    }
}

#[derive(Clone, Debug)]
pub struct Text {
    pub text: Json,
    pub x: Json,
    pub y: Json,
    pub size: Json,
    pub color: Json,
    pub style: Style,
    pub align: Json,
    pub line_spacing: Json,
    pub page: Json,
    pub width: Json,
    pub height: Json,
    pub vertical: bool,
    pub underline: bool,
    pub strikethrough: bool,
    pub animate: Option<Animate>,
}

impl Text {
    pub fn plain(text: Json, x: Json, y: Json, size: Json, color: Json) -> Text {
        Text {
            text,
            x,
            y,
            size,
            color,
            style: Style::default(),
            align: s("left"),
            line_spacing: Json::Int(0),
            page: Json::Int(0),
            width: Json::Null,
            height: Json::Null,
            vertical: false,
            underline: false,
            strikethrough: false,
            animate: None,
        }
    }

    fn to_json(&self) -> Json {
        let st = &self.style;
        let mut out = obj(vec![
            ("text", self.text.clone()),
            ("x", self.x.clone()),
            ("y", self.y.clone()),
            ("size", self.size.clone()),
            ("color", self.color.clone()),
            ("font", os(&st.font)),
            ("outline", st.outline.clone()),
            ("outline_width", st.outline_width.clone()),
            ("shadow", st.shadow.clone()),
            ("shadow_offset", st.shadow_offset.clone()),
            ("bold", Json::Bool(st.bold)),
            ("italic", Json::Bool(st.italic)),
            ("letter_spacing", st.letter_spacing.clone()),
            ("kerning", Json::Bool(st.kerning)),
            ("rotate", Json::Float(st.rotate)),
            ("flip", st.flip.clone()),
            ("align", self.align.clone()),
            ("line_spacing", self.line_spacing.clone()),
            ("page", self.page.clone()),
            ("width", self.width.clone()),
            ("height", self.height.clone()),
            ("vertical", Json::Bool(self.vertical)),
            ("underline", Json::Bool(self.underline)),
            ("strikethrough", Json::Bool(self.strikethrough)),
            ("animate", opt(&self.animate, |a| a.to_json())),
        ]);
        st.effects_json(&mut out);
        out
    }
}

#[derive(Clone, Debug)]
pub struct Shape {
    pub x: Json,
    pub y: Json,
    pub w: Json,
    pub h: Json,
    pub color: Json,
    pub rotate: f64,
    pub flip: Json,
    pub page: Json,
    /// the side its colour ends at, and the part that stays whole (§494)
    pub above_images: bool,
    pub fade: Option<(String, f64)>,
    /// its line alone when not, and that line (§579)
    pub filled: bool,
    pub border: Option<crate::lines::Border>,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Adjust {
    pub crop: Option<Vec<Json>>,
    pub brightness: Json,
    pub contrast: Json,
    pub saturation: Json,
    /// 2.0 (DECISIONS §492): 0 leaves the picture's white as it is
    pub warmth: f64,
    pub tint: f64,
    /// sigma in lines of the menu's height; 0 leaves it (§494)
    pub blur: f64,
    /// the parts over which the left, right, upper and lower edge go out (§494)
    pub fade: [f64; 4],
}

impl Adjust {
    /// Whether the picture's edges go out
    pub fn fades(&self) -> bool {
        self.fade.iter().any(|x| *x > 0.0)
    }

    fn to_json(&self) -> Json {
        let mut out = obj(vec![
            ("crop", opt(&self.crop, |c| Json::Arr(c.clone()))),
            ("brightness", self.brightness.clone()),
            ("contrast", self.contrast.clone()),
            ("saturation", self.saturation.clone()),
        ]);
        // (only when set: what the menus of 1.6 are kept under stays)
        if let Json::Obj(o) = &mut out {
            if self.warmth != 0.0 || self.tint != 0.0 {
                o.push(("warmth".into(), Json::Float(self.warmth)));
                o.push(("tint".into(), Json::Float(self.tint)));
            }
            if self.blur > 0.0 {
                o.push(("blur".into(), Json::Float(self.blur)));
            }
            if self.fades() {
                o.push(("fade".into(), Json::Arr(self.fade.iter().map(|x| Json::Float(*x)).collect())));
            }
        }
        out
    }
}

#[derive(Clone, Debug)]
pub struct Picture {
    pub file: Option<String>,
    pub x: Json,
    pub y: Json,
    pub w: Json,
    pub h: Json,
    pub opacity: Json,
    pub rotate: f64,
    pub flip: Json,
    pub page: Json,
    pub adjust: Option<Adjust>,
    pub animate: Option<Animate>,
}

#[derive(Clone, Debug)]
pub struct PlaylistItem {
    pub title_id: String,
    pub first: i64,
    pub last: Option<i64>,
}

#[derive(Clone, Debug)]
pub struct Playlist {
    pub id: String,
    pub name: Json,
    pub items: Vec<PlaylistItem>,
    pub end_action: String,
    pub order: Json,
}

#[derive(Clone, Debug)]
pub struct Thumb {
    pub title_id: String,
    pub time: f64,
    pub x: Json,
    pub y: Json,
    pub w: Json,
    pub h: Json,
    pub animated: bool,
    pub chapter: Option<i64>,
    pub mask: Json,
    pub mask_image: Option<String>,
    pub offset: f64,
    /// the line round it (§579)
    pub border: Option<crate::lines::Border>,
}

#[derive(Clone, Debug)]
pub struct HighlightArea {
    pub x: Json,
    pub y: Json,
    pub w: Json,
    pub h: Json,
    pub form: Json,
    pub filled: Json,
}

#[derive(Clone, Debug)]
pub struct Button {
    pub id: String,
    pub label: Json,
    pub x: Json,
    pub y: Json,
    pub action: String,
    pub size: Json,
    pub color: Json,
    pub nav: Vec<(String, Json)>,
    pub thumb: Option<Thumb>,
    pub image: Option<String>,
    pub auto_activate: bool,
    pub hide_normal: bool,
    pub state_colors: Json,
    /// An export of a DVD project to Web can still use its saved colours.
    pub web_state_colors: Json,
    pub style: Style,
    /// lines of its own under or through its words (DECISIONS §484)
    pub underline: bool,
    pub strikethrough: bool,
    pub highlight_image: Option<String>,
    pub width: Json,
    pub highlight: Json,
    pub area: Option<HighlightArea>,
    pub override_: Option<String>,
    pub audio: Json,
    pub subtitle: Json,
    pub transition: Option<String>,
    pub transition_effect: Json,
    pub transition_duration: f64,
    pub page: Json,
}

impl Button {
    /// Button(id, label, x, y, action, size, color) with every other field
    /// its default.
    pub fn plain(id: &str, label: Json, x: Json, y: Json, action: &str, size: Json, color: Json) -> Button {
        Button {
            id: id.to_string(),
            label,
            x,
            y,
            action: action.to_string(),
            size,
            color,
            nav: vec![],
            thumb: None,
            image: None,
            auto_activate: false,
            hide_normal: false,
            state_colors: Json::Null,
            web_state_colors: Json::Null,
            style: Style::default(),
            underline: false,
            strikethrough: false,
            highlight_image: None,
            width: Json::Null,
            highlight: s("frame"),
            area: None,
            override_: None,
            audio: Json::Null,
            subtitle: Json::Null,
            transition: None,
            transition_effect: Json::Null,
            transition_duration: 1.0,
            page: Json::Int(0),
        }
    }

    fn to_json(&self) -> Json {
        let st = &self.style;
        let mut out = obj(vec![
            ("id", s(&self.id)),
            ("label", self.label.clone()),
            ("x", self.x.clone()),
            ("y", self.y.clone()),
            ("action", s(&self.action)),
            ("size", self.size.clone()),
            ("color", self.color.clone()),
            ("nav", Json::Obj(self.nav.clone())),
            (
                "thumb",
                opt(&self.thumb, |t| {
                    let mut o = obj(vec![
                        ("title_id", s(&t.title_id)),
                        ("time", Json::Float(t.time)),
                        ("x", t.x.clone()),
                        ("y", t.y.clone()),
                        ("w", t.w.clone()),
                        ("h", t.h.clone()),
                        ("animated", Json::Bool(t.animated)),
                        ("chapter", opt(&t.chapter, |c| Json::Int(*c))),
                        ("mask", t.mask.clone()),
                        ("mask_image", os(&t.mask_image)),
                        ("offset", Json::Float(t.offset)),
                    ]);
                    crate::lines::put(&mut o, &t.border);
                    o
                }),
            ),
            ("image", os(&self.image)),
            ("auto_activate", Json::Bool(self.auto_activate)),
            ("font", os(&st.font)),
            ("outline", st.outline.clone()),
            ("outline_width", st.outline_width.clone()),
            ("shadow", st.shadow.clone()),
            ("shadow_offset", st.shadow_offset.clone()),
            ("bold", Json::Bool(st.bold)),
            ("italic", Json::Bool(st.italic)),
            ("letter_spacing", st.letter_spacing.clone()),
            ("kerning", Json::Bool(st.kerning)),
            ("underline", Json::Bool(self.underline)),
            ("strikethrough", Json::Bool(self.strikethrough)),
            ("highlight_image", os(&self.highlight_image)),
            ("width", self.width.clone()),
            ("highlight", self.highlight.clone()),
            (
                "area",
                opt(&self.area, |a| {
                    obj(vec![
                        ("x", a.x.clone()),
                        ("y", a.y.clone()),
                        ("w", a.w.clone()),
                        ("h", a.h.clone()),
                        ("form", a.form.clone()),
                        ("filled", a.filled.clone()),
                    ])
                }),
            ),
            ("override", os(&self.override_)),
            ("audio", self.audio.clone()),
            ("subtitle", self.subtitle.clone()),
            ("transition", os(&self.transition)),
            ("transition_effect", self.transition_effect.clone()),
            ("transition_duration", Json::Float(self.transition_duration)),
            ("rotate", Json::Float(st.rotate)),
            ("flip", st.flip.clone()),
            ("page", self.page.clone()),
        ]);
        if self.state_colors.truthy() {
            if let Json::Obj(o) = &mut out {
                o.push(("state_colors".into(), self.state_colors.clone()));
            }
        }
        if self.hide_normal {
            if let Json::Obj(o) = &mut out {
                o.push(("hide_normal".into(), Json::Bool(true)));
            }
        }
        st.effects_json(&mut out);
        out
    }
}

#[derive(Clone, Debug)]
pub struct Menu {
    pub id: String,
    pub background: Option<String>,
    pub background_color: Json,
    pub audio: Option<String>,
    pub audio_start: f64,
    pub audio_gain_db: f64,
    pub duration: Option<f64>,
    pub highlight_color: Json,
    pub select_color: Json,
    pub texts: Vec<Text>,
    pub buttons: Vec<Button>,
    pub generated: bool,
    pub number: i64,
    pub background_video: Option<String>,
    pub background_adjust: Option<Adjust>,
    pub loop_: Json,
    pub loop_point: f64,
    pub end_action: String,
    pub default_button: Json,
    pub remember_button: Json,
    pub shapes: Vec<Shape>,
    pub images: Vec<Picture>,
    pub normal_color: Json,
    pub fade_in: f64,
    pub fade_out: f64,
    pub highlight_width: Json,
    pub themed_width: bool,
    /// the colour a chosen button's letters take (Null: the highlight has no colour of its own for them; §581)
    pub highlight_text_color: Json,
    /// how thick the frames and lines are while their button is not chosen (Null: as thick as when it is; §581)
    pub normal_width: Json,
    pub themed_normal: bool,
    /// how far the light round the lit button reaches, in lines of the menu's height; 0: none (§600)
    pub highlight_glow: f64,
    pub buttons_at_loop: bool,
    pub loop_pgc: i64,
    pub prohibit: Vec<String>,
    pub button_offset: Json,
    pub pages: i64,
    pub page_of: Option<String>,
    pub page: i64,
    pub still: bool,
    pub return_to: Json,
    pub even_frames: bool,
    pub uniform_frames: bool,
    pub align_thumbnail_frames: bool,
    pub popup_shows: Json,
    // 2.0 uhd
    /// menus[].dynamic_range: "hdr10", "sdr" or None (the disc's)
    pub dynamic_range: Option<String>,
}

impl Menu {
    pub fn to_json(&self) -> Json {
        let shapes = arr(&self.shapes, |x| {
            let mut o = obj(vec![
                ("x", x.x.clone()),
                ("y", x.y.clone()),
                ("w", x.w.clone()),
                ("h", x.h.clone()),
                ("color", x.color.clone()),
                ("rotate", Json::Float(x.rotate)),
                ("flip", x.flip.clone()),
                ("page", x.page.clone()),
            ]);
            if let (Json::Obj(o), true) = (&mut o, x.above_images) {
                o.push(("above_images".into(), Json::Bool(true)));
            }
            if let (Json::Obj(o), Some((to, hold))) = (&mut o, &x.fade) {
                o.push(("fade".into(), Json::Arr(vec![s(to), Json::Float(*hold)])));
            }
            if let (Json::Obj(o), false) = (&mut o, x.filled) {
                o.push(("filled".into(), Json::Bool(false)));
            }
            crate::lines::put(&mut o, &x.border);
            o
        });
        let images = arr(&self.images, |p| {
            obj(vec![
                ("file", os(&p.file)),
                ("x", p.x.clone()),
                ("y", p.y.clone()),
                ("w", p.w.clone()),
                ("h", p.h.clone()),
                ("opacity", p.opacity.clone()),
                ("rotate", Json::Float(p.rotate)),
                ("flip", p.flip.clone()),
                ("page", p.page.clone()),
                ("adjust", opt(&p.adjust, |a| a.to_json())),
                ("animate", opt(&p.animate, |a| a.to_json())),
            ])
        });
        let mut made = obj(vec![
            ("id", s(&self.id)),
            ("background", os(&self.background)),
            ("background_color", self.background_color.clone()),
            ("audio", os(&self.audio)),
            ("duration", of(self.duration)),
            ("highlight_color", self.highlight_color.clone()),
            ("select_color", self.select_color.clone()),
            ("texts", arr(&self.texts, |t| t.to_json())),
            ("buttons", arr(&self.buttons, |b| b.to_json())),
            ("generated", Json::Bool(self.generated)),
            ("number", Json::Int(self.number)),
            ("background_video", os(&self.background_video)),
            ("background_adjust", opt(&self.background_adjust, |a| a.to_json())),
            ("loop", self.loop_.clone()),
            ("loop_point", Json::Float(self.loop_point)),
            ("end_action", s(&self.end_action)),
            ("default_button", self.default_button.clone()),
            ("remember_button", self.remember_button.clone()),
            ("shapes", shapes),
            ("images", images),
            ("normal_color", self.normal_color.clone()),
            ("fade_in", Json::Float(self.fade_in)),
            ("fade_out", Json::Float(self.fade_out)),
            ("highlight_width", self.highlight_width.clone()),
            ("themed_width", Json::Bool(self.themed_width)),
            ("buttons_at_loop", Json::Bool(self.buttons_at_loop)),
            ("loop_pgc", Json::Int(self.loop_pgc)),
            ("prohibit", arr(&self.prohibit, |x| s(x))),
            ("button_offset", self.button_offset.clone()),
            ("pages", Json::Int(self.pages)),
            ("page_of", os(&self.page_of)),
            ("page", Json::Int(self.page)),
            ("still", Json::Bool(self.still)),
            ("return_to", self.return_to.clone()),
            ("even_frames", Json::Bool(self.even_frames)),
            ("popup_shows", self.popup_shows.clone()),
        ]);
        if let Json::Obj(o) = &mut made {
            if self.highlight_glow > 0.0 {
                o.push(("highlight_glow".into(), Json::Float(self.highlight_glow)));
            }
            if self.uniform_frames {
                o.push(("uniform_frames".into(), Json::Bool(true)));
                o.push(("align_thumbnail_frames".into(), Json::Bool(self.align_thumbnail_frames)));
            }
            if self.highlight_text_color.truthy() {
                o.push(("highlight_text_color".into(), self.highlight_text_color.clone()));
            }
            if self.audio_start != 0.0 {
                o.push(("audio_start".into(), Json::Float(self.audio_start)));
            }
            if self.audio_gain_db != 0.0 {
                o.push(("audio_gain_db".into(), Json::Float(self.audio_gain_db)));
            }
            if self.normal_width.truthy() {
                o.push(("normal_width".into(), self.normal_width.clone()));
                o.push(("themed_normal".into(), Json::Bool(self.themed_normal)));
            }
        }
        made
    }
}

#[derive(Clone, Debug)]
pub struct Project {
    pub path: String,
    pub base_dir: String,
    pub disc: Disc,
    pub titles: Vec<Title>,
    pub menus: Vec<Menu>,
    pub warnings: Vec<String>,
    pub playlists: Vec<Playlist>,
    pub scripts: Vec<(String, Vec<Stmt>)>,
    /// every file it names, by its full path, which no output may replace (§517)
    pub files: Vec<String>,
}

/// parse_action's kind, target and number as Rust values.
pub struct Action {
    pub kind: String,
    pub target: Option<String>,
    pub num: Json,
}

pub fn action(a: &str) -> crate::errors::Result<Action> {
    let parts = match parse_action(a)? {
        Json::Arr(p) => p,
        _ => unreachable!(),
    };
    Ok(Action {
        kind: parts[0].as_str().unwrap_or("").to_string(),
        target: parts[1].as_str().map(|x| x.to_string()),
        num: parts[2].clone(),
    })
}

impl Project {
    pub fn title(&self, tid: &str) -> Option<&Title> {
        self.titles.iter().find(|t| t.id == tid)
    }
    pub fn playlist(&self, pid: &str) -> Option<&Playlist> {
        self.playlists.iter().find(|p| p.id == pid)
    }
    pub fn menu(&self, mid: &str) -> Option<&Menu> {
        self.menus.iter().find(|m| m.id == mid)
    }
    pub fn script(&self, sid: &str) -> Option<&Vec<Stmt>> {
        self.scripts.iter().find(|(k, _)| k == sid).map(|(_, v)| v)
    }
    pub fn uses_playlists(&self) -> bool {
        !self.playlists.is_empty()
    }
    pub fn titleset_titles(&self, n: i64) -> Vec<&Title> {
        let mut out: Vec<&Title> = self.titles.iter().filter(|t| t.titleset == n).collect();
        out.sort_by_key(|t| t.number);
        out
    }
    pub fn titleset_count(&self) -> Option<i64> {
        self.titles.iter().map(|t| t.titleset).max()
    }
    pub fn uses_remote_menu(&self) -> bool {
        self.titles
            .iter()
            .any(|t| t.remote_menu.as_deref().is_some_and(|m| !m.is_empty()))
    }
    pub fn uses_playall(&self) -> crate::errors::Result<bool> {
        Ok(self.actions(true)?.iter().any(|a| a == "playall"))
    }
    /// The end-action overrides used by buttons, sorted.
    pub fn overrides(&self) -> Vec<String> {
        let mut out: Vec<String> = Vec::new();
        for m in &self.menus {
            for b in &m.buttons {
                if let Some(o) = b.override_.as_ref().filter(|o| !o.is_empty()) {
                    if !out.contains(o) {
                        out.push(o.clone());
                    }
                }
            }
        }
        out.sort();
        out
    }
    /// [(menu id, button id)] of the link transitions made here and not made yet.
    pub fn link_effects(&self) -> Vec<(String, String)> {
        let mut out = Vec::new();
        for m in &self.menus {
            for b in &m.buttons {
                if b.transition_effect.truthy() && b.transition.as_deref().map_or(true, |t| t.is_empty()) {
                    out.push((m.id.clone(), b.id.clone()));
                }
            }
        }
        out
    }
    /// transition_key of each button with a transition video, once each.
    pub fn link_transitions(&self) -> Vec<Json> {
        let mut out: Vec<Json> = Vec::new();
        for m in &self.menus {
            for b in &m.buttons {
                if b.transition.as_deref().is_some_and(|t| !t.is_empty()) {
                    let k = Json::Arr(vec![
                        os(&b.transition),
                        s(&b.action),
                        os(&b.override_),
                        b.audio.clone(),
                        b.subtitle.clone(),
                    ]);
                    if !out.iter().any(|x| crate::json::py_eq(x, &k)) {
                        out.push(k);
                    }
                }
            }
        }
        out
    }
    pub fn uses_last_menu(&self) -> crate::errors::Result<bool> {
        let mut ends: Vec<String> = Vec::new();
        ends.extend(self.titles.iter().map(|t| t.end_action.clone()));
        ends.extend(self.playlists.iter().map(|p| p.end_action.clone()));
        for m in &self.menus {
            for b in &m.buttons {
                if let Some(o) = b.override_.as_ref().filter(|o| !o.is_empty()) {
                    ends.push(o.clone());
                }
            }
        }
        for t in &self.titles {
            ends.extend(t.buttons.iter().map(|b| b.action.clone()));
        }
        let mut any = false;
        for a in &ends {
            if self
                .plays(Some(a))
                .iter()
                .any(|x| x.as_deref() == Some("lastmenu"))
            {
                any = true;
            }
        }
        Ok(any && !self.menus.is_empty())
    }
    /// Project.plays: a script's actions (commands:<id>), else the action itself.
    pub fn plays(&self, action: Option<&str>) -> Vec<Option<String>> {
        if let Some(a) = action {
            if let Some(sid) = a.strip_prefix("commands:") {
                if let Some(st) = self.script(sid) {
                    if a.len() >= 9 {
                        return navscript::actions(st).into_iter().map(Some).collect();
                    }
                }
            }
        }
        vec![action.map(|x| x.to_string())]
    }
    /// Project.actions(scripts): every action of the disc.
    pub fn actions(&self, scripts: bool) -> crate::errors::Result<Vec<String>> {
        let mut out: Vec<Option<String>> = vec![self.disc.first_play.clone(), self.disc.title_key.clone()];
        for m in &self.menus {
            out.extend(m.buttons.iter().map(|b| Some(b.action.clone())));
            out.extend(m.buttons.iter().map(|b| b.override_.clone()));
            if !matches!(m.loop_, Json::Null) {
                out.push(Some(m.end_action.clone()));
            }
        }
        out.extend(self.titles.iter().map(|t| Some(t.end_action.clone())));
        out.extend(self.playlists.iter().map(|p| Some(p.end_action.clone())));
        for t in &self.titles {
            out.extend(t.buttons.iter().map(|b| Some(b.action.clone())));
        }
        let mut res = Vec::new();
        for a in out.into_iter().flatten().filter(|a| !a.is_empty()) {
            if scripts {
                res.extend(self.plays(Some(&a)).into_iter().flatten());
            } else {
                res.push(a);
            }
        }
        Ok(res)
    }
    /// {menu id: [button ids]} that links open with that button highlighted
    /// (the ids in sorted order, as the driver writes a set).
    pub fn entry_buttons(&self) -> crate::errors::Result<Vec<(String, Vec<String>)>> {
        let mut out: Vec<(String, Vec<String>)> = Vec::new();
        for a in self.actions(true)? {
            let p = action(&a)?;
            if p.kind == "menu" {
                if let Json::Str(b) = &p.num {
                    if b.is_empty() {
                        continue;
                    }
                    let mid = p.target.unwrap_or_default();
                    match out.iter_mut().find(|(k, _)| *k == mid) {
                        Some((_, v)) => {
                            if !v.contains(b) {
                                v.push(b.clone())
                            }
                        }
                        None => out.push((mid, vec![b.clone()])),
                    }
                }
            }
        }
        for (_, v) in out.iter_mut() {
            v.sort();
        }
        Ok(out)
    }
    pub fn uses_resume(&self) -> bool {
        self.menus
            .iter()
            .any(|m| m.buttons.iter().any(|b| b.action == "resume"))
    }
    pub fn audio_langs(&self) -> Vec<Json> {
        stream_langs(
            self.titles
                .iter()
                .map(|t| t.audio_tracks.iter().map(|a| a.lang.clone()).collect()),
        )
    }
    pub fn subtitle_langs(&self) -> Vec<Json> {
        stream_langs(
            self.titles
                .iter()
                .map(|t| t.subtitles.iter().map(|a| a.lang.clone()).collect()),
        )
    }
    pub fn forced_streams(&self) -> Vec<i64> {
        let n = self.titles.iter().map(|t| t.subtitles.len()).max().unwrap_or(0);
        (0..n)
            .filter(|&j| {
                self.titles
                    .iter()
                    .filter(|t| j < t.subtitles.len())
                    .all(|t| t.subtitles[j].forced)
            })
            .map(|j| j as i64)
            .collect()
    }

    pub fn to_json(&self) -> Json {
        obj(vec![
            ("path", s(&self.path)),
            ("base_dir", s(&self.base_dir)),
            ("disc", self.disc.to_json()),
            ("titles", arr(&self.titles, |t| t.to_json())),
            ("menus", arr(&self.menus, |m| m.to_json())),
            ("warnings", arr(&self.warnings, |w| s(w))),
            (
                "playlists",
                arr(&self.playlists, |p| {
                    obj(vec![
                        ("id", s(&p.id)),
                        ("name", p.name.clone()),
                        (
                            "items",
                            arr(&p.items, |it| {
                                obj(vec![
                                    ("title_id", s(&it.title_id)),
                                    ("first", Json::Int(it.first)),
                                    ("last", opt(&it.last, |l| Json::Int(*l))),
                                ])
                            }),
                        ),
                        ("end_action", s(&p.end_action)),
                        ("order", p.order.clone()),
                    ])
                }),
            ),
            (
                "scripts",
                Json::Obj(
                    self.scripts
                        .iter()
                        .map(|(k, v)| (k.clone(), s(&navscript::repr_list(v))))
                        .collect(),
                ),
            ),
        ])
    }
}

fn stream_langs(per_title: impl Iterator<Item = Vec<Json>>) -> Vec<Json> {
    let mut out: Vec<Json> = Vec::new();
    for tracks in per_title {
        for (i, lang) in tracks.into_iter().enumerate() {
            if i >= out.len() {
                out.push(lang);
            } else if matches!(out[i], Json::Null) {
                out[i] = lang;
            }
        }
    }
    out
}
