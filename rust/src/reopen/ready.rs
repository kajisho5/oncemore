//! A clip that came from a disc, put on a new Blu-ray as it is (2.0, DECISIONS §497): what an import leaves beside it, and
//! whether a title can use it so. Nothing is encoded, and ffmpeg is not asked.
//!
//! Beside `title-01.m2ts` lie its companions, the disc's own kinds of file: `title-01.clpi`, its clip information, and
//! `title-01.mpls`, a playlist of this one clip with the part that plays (IN and OUT) and the streams it has.

use bdmvkit::clip::{read_clpi, ClipInfo};
use bdmvkit::playlist::StreamEntry;
use bdmvkit::program::ReadyPiece;

use super::*;
use crate::errors::raise;
use crate::model::{Project, Title};
use crate::pyos;
use crate::tried::bdnav;

/// 45 kHz ticks in a second, and in the longest picture.
pub const TICK: f64 = 45_000.0;
const PICTURE: i64 = 1900;

pub fn library<T>(r: bdmvkit::errors::Result<T>) -> Result<T> {
    r.map_err(|e| crate::errors::PyErr { kind: "OncemoreError".into(), message: format!("{e}") })
}

/// A clip with its companions.
#[derive(Clone, Debug)]
pub struct Companion {
    pub clpi: Vec<u8>,
    pub info: ClipInfo,
    /// 45 kHz on the clip's own time line
    pub first: i64,
    pub end: i64,
    pub streams: Vec<StreamEntry>,
    /// how the disc joined it to the clip before it (1, 5 or 6)
    pub connection: i64,
}

/// The files an import left beside a clip.
pub fn companions(source: &str) -> Vec<String> {
    let (stem, ext) = splitext(source);
    if !ext.eq_ignore_ascii_case(".m2ts") {
        return vec![];
    }
    let beside = |stem: &str| ["clpi", "mpls"].iter().map(|x| format!("{stem}.{x}")).filter(|p| pyos::isfile(p)).collect::<Vec<_>>();
    let found = beside(&stem);
    // (a clip that is only linked here, as a title pasted from another project is: they lie beside the clip itself)
    if found.is_empty() { beside(&splitext(&crate::usertemplates::realpath(source)).0) } else { found }
}

/// Whether a file is a companion of a clip beside it (hidden in the lists of files, moved and removed with it).
pub fn is_companion(path: &str) -> bool {
    let (stem, ext) = splitext(path);
    matches!(ext.to_lowercase().as_str(), ".clpi" | ".mpls") && pyos::isfile(&format!("{stem}.m2ts"))
}

pub fn companion(source: &str) -> Option<Companion> {
    let found = companions(source);
    let clpi = std::fs::read(found.iter().find(|p| p.ends_with(".clpi"))?).ok()?;
    let info = read_clpi(&clpi).ok()?;
    let mut c = Companion { first: info.start, end: info.end, streams: info.streams.clone(), connection: 1, clpi, info };
    if let Some(p) = found.iter().find(|p| p.ends_with(".mpls")) {
        let list = bdnav::parse_playlist(&basename(p), &std::fs::read(p).ok()?).ok()?;
        let item = list.items.first()?;
        (c.first, c.end, c.connection) = (item.start as i64, item.end as i64, item.connection as i64);
        c.streams = item
            .streams
            .iter()
            .filter(|x| x.sub_path.is_none())
            .map(|x| StreamEntry { pid: x.pid as i64, attributes: x.attributes[1..].to_vec() })
            .collect();
    }
    Some(c)
}

/// The sound streams of a clip in the order ffprobe numbers them: the program map's (a TrueHD stream has a second one, its
/// AC-3, in the same packets).
pub fn sounds(clip: &str) -> Result<Vec<i64>> {
    let mut out = vec![];
    for (pid, kind) in library(bdmvkit::m2ts::stream_pids(clip, 0x100))? {
        match kind {
            0x03 | 0x04 | 0x80..=0x82 | 0x84..=0x86 | 0xA1 | 0xA2 => out.push(pid),
            0x83 => out.extend([pid, pid]),
            _ => {}
        }
    }
    Ok(out)
}

/// The picture subtitles of a clip in the order ffprobe numbers them.
pub fn pictures(clip: &str) -> Result<Vec<i64>> {
    Ok(library(bdmvkit::m2ts::stream_pids(clip, 0x100))?.into_iter().filter(|(_, kind)| matches!(kind, 0x90 | 0x92)).map(|x| x.0).collect())
}

/// Whether a Blu-ray of 1080 or 720 lines has such a picture: (coding, format, rate) of its stream entry. In words, what it
/// is, when it has not.
pub fn no_disc_has(video: &StreamEntry) -> Option<String> {
    let (coding, format, rate) = (video.attributes[0], video.attributes[1] >> 4, video.attributes[1] & 15);
    let ok = matches!(coding, 0x02 | 0x1B | 0xEA)
        && match format {
            4 => matches!(rate, 3 | 4),
            6 => matches!(rate, 1 | 2),
            5 => matches!(rate, 1 | 2 | 6 | 7),
            1 => rate == 4,
            2 => rate == 3,
            _ => false,
        };
    (!ok).then(|| words_of_picture(coding, format, rate))
}

pub fn lines_of(format: u8) -> (i64, i64, &'static str) {
    match format {
        1 => (720, 480, "i"),
        2 => (720, 576, "i"),
        3 => (720, 480, "p"),
        4 => (1920, 1080, "i"),
        5 => (1280, 720, "p"),
        6 => (1920, 1080, "p"),
        7 => (720, 576, "p"),
        8 => (3840, 2160, "p"),
        _ => (0, 0, ""),
    }
}

pub fn rate_of(rate: u8) -> f64 {
    [0.0, 24000.0 / 1001.0, 24.0, 25.0, 30000.0 / 1001.0, 0.0, 50.0, 60000.0 / 1001.0].get(rate as usize).copied().unwrap_or(0.0)
}

pub fn coding_name(coding: u8) -> &'static str {
    match coding {
        0x02 => "MPEG-2",
        0x1B => "H.264",
        0xEA => "VC-1",
        0x24 => "HEVC",
        0x03 | 0x04 => "MPEG",
        0x80 => "LPCM",
        0x81 => "AC-3",
        0x82 => "DTS",
        0x83 => "TrueHD",
        0x84 | 0xA1 => "E-AC-3",
        0x85 => "DTS-HD",
        0x86 => "DTS-HD MA",
        0xA2 => "DTS Express",
        _ => "?",
    }
}

fn words_of_picture(coding: u8, format: u8, rate: u8) -> String {
    let (_, h, scan) = lines_of(format);
    let r = crate::py::fixed(rate_of(rate), 2);
    format!("{} {h}{scan} {}", coding_name(coding), r.trim_end_matches('0').trim_end_matches('.'))
}

/// Why a title cannot be used as it is: [{code, params, message}].
pub type Why = Vec<Json>;

/// The title's clips as they go on a Blu-ray of `video` ("1080"), or why they cannot. None: nothing it is made of came
/// from a disc.
#[allow(clippy::type_complexity)]
pub fn pieces(p: &Project, t: &Title) -> Result<Option<std::result::Result<Vec<ReadyPiece>, Why>>> {
    let sources: Vec<(String, f64, Option<f64>)> = if t.clips.is_empty() {
        vec![(t.source.clone().unwrap_or_default(), 0.0, None)]
    } else {
        t.clips.iter().map(|c| (c.source.clone().unwrap_or_default(), c.start, c.end)).collect()
    };
    if t.slideshow.is_some() || t.picture.is_some() || !sources.iter().any(|x| !companions(&x.0).is_empty()) {
        return Ok(None);
    }
    let mut why: Why = vec![];
    let mut no = |code: &str, message: String, params: Vec<(&str, Json)>| why.push(said(code, message, params));
    if t.clips.iter().any(|c| c.hold.is_some() || (c.transition.truthy() && c.transition != s("cut") && c.transition != s("none"))) {
        no("ready_joined", "its clips are joined with a transition".into(), vec![]);
    }
    if t.remote_menu.as_deref().is_some_and(|m| !m.is_empty()) {
        no("ready_popup", "its pop-up menu is written into the film".into(), vec![]);
    }
    if !t.buttons.is_empty() || !t.angles.is_empty() {
        no("ready_buttons", "it has buttons on the film, or angles".into(), vec![]);
    }
    for (code, said) in crate::buildflow::auto::of_a_clip(t) {
        no(&format!("ready_set_{code}"), said.into(), vec![]);
    }
    let gain = t.mix.truthy() || crate::soundmix::Fade::read(Some(&t.fade)).of_sound() || t.audio_gain != 0.0 || t.audio_delay.truthy() || (t.loudness.is_some() && !t.loudness_from_disc);
    let copied = t.audio_passthrough || t.audio_codec == s("lpcm") || !t.clips.is_empty();
    let own = t.source.clone().unwrap_or_default();
    if gain || !copied || (t.clips.is_empty() && t.audio_tracks.iter().any(|a| a.source.as_deref() != Some(&own))) {
        no("ready_sound", "its sound is changed, or is another file's".into(), vec![]);
    }
    if t.subtitles.iter().any(|x| x.stream.is_none() || x.file.as_deref() != Some(&own) || x.offset != 0.0 || x.pictures.truthy()) {
        no("ready_subtitles", "a subtitle comes from another file or is moved in time".into(), vec![]);
    }
    let mut out: Vec<ReadyPiece> = vec![];
    for (k, (source, from, to)) in sources.iter().enumerate() {
        let Some(c) = companion(source) else {
            no("ready_no_companion", format!("{} has lost the files beside it (.clpi and .mpls)", basename(source)),
               vec![("file", Json::Str(basename(source)))]);
            continue;
        };
        if pyos::getsize(source)? != c.info.packets * 192 {
            no("ready_changed", format!("{} is not the file that came from the disc any more", basename(source)),
               vec![("file", Json::Str(basename(source)))]);
            continue;
        }
        let Some(video) = c.streams.iter().find(|x| x.kind() == Some("video")).cloned() else {
            no("ready_format", "it has no picture".into(), vec![("what", s("-"))]);
            continue;
        };
        if let Some(what) = no_disc_has(&video) {
            no("ready_format", format!("a Blu-ray has no picture of this kind ({what})"), vec![("what", Json::Str(what))]);
        }
        let mut streams = vec![video];
        let listed = |kind: &str| c.streams.iter().filter(|x| x.kind() == Some(kind)).cloned().collect::<Vec<_>>();
        if t.clips.is_empty() {
            let (heard, seen) = (sounds(source)?, pictures(source)?);
            let mut take = |pid: Option<&i64>, lang: &Json| -> Result<bool> {
                let Some(e) = pid.and_then(|pid| c.streams.iter().chain(&c.info.streams).find(|x| x.pid == *pid)) else { return Ok(false) };
                let three = crate::bluray::lang3(lang)?;
                streams.push(if three == "und" { e.clone() } else { library(e.with_lang(&three))? });
                Ok(true)
            };
            for a in &t.audio_tracks {
                if !take(heard.get(a.stream.f() as usize), &a.lang)? {
                    no("ready_sound", "its sound is changed, or is another file's".into(), vec![]);
                }
            }
            for x in t.subtitles.iter().filter(|x| x.stream.is_some()) {
                let n = x.stream.unwrap_or(1);
                if !take(seen.get((n - 1).max(0) as usize), &x.lang)? {
                    no("picture_subtitle_missing", format!("{} has no picture subtitle {n}", basename(source)),
                       vec![("file", Json::Str(basename(source))), ("n", Json::Int(n))]);
                }
            }
        } else {
            streams.extend(listed("audio"));
            streams.extend(listed("pg"));
        }
        let at = |x: f64| c.info.start + (x * TICK).round() as i64;
        let near = |x: i64, y: i64| if (x - y).abs() <= PICTURE { y } else { x };
        let trimmed = *from > 0.0 || to.is_some();
        let (first, end) = if trimmed { (near(at(*from), c.first), to.map_or(c.end, |x| near(at(x), c.end)).min(c.info.end)) } else { (c.first, c.end) };
        if first >= end {
            return raise("OncemoreError", format!("{}: nothing of it is played", basename(source)));
        }
        // (a seamless join holds between the two clips the disc joined so, both whole)
        let joined = k > 0 && c.connection != 1 && follows(&sources[k - 1].0, source)
            && first == c.first && out.last().is_some_and(|x| Some(x.end) == companion(&sources[k - 1].0).map(|c| c.end));
        out.push(ReadyPiece { clip: source.clone(), clpi: c.clpi, streams, first, end, connection: if joined { c.connection } else { 1 } });
    }
    let kinds = |x: &ReadyPiece| x.streams.iter().map(|e| e.kind()).collect::<Vec<_>>();
    if out.windows(2).any(|w| kinds(&w[0]) != kinds(&w[1])) {
        no("ready_joined_unlike", "its clips have not the same sound tracks and subtitles".into(), vec![]);
    }
    let _ = p;
    if why.is_empty() {
        for x in &out {
            if let Err(e) = bdmvkit::nav::check_ready(x, "1080") {
                why.push(said("ready_library", format!("{e}"), vec![("what", Json::Str(format!("{e}")))]));
            }
        }
    }
    why.dedup();
    Ok(Some(if why.is_empty() { Ok(out) } else { Err(why) }))
}

/// Whether two files are neighbouring parts of one imported title ("title-01-1.m2ts", "title-01-2.m2ts").
fn follows(a: &str, b: &str) -> bool {
    let split = |p: &str| {
        let stem = splitext(p).0;
        stem.rsplit_once('-').and_then(|(s, n)| n.parse::<u32>().ok().map(|n| (s.to_string(), n)))
    };
    matches!((split(a), split(b)), (Some((x, m)), Some((y, n))) if x == y && n == m + 1)
}

/// How long the pieces play, in seconds, and how many bytes of the disc they take.
pub fn measure(pieces: &[ReadyPiece]) -> (f64, i64) {
    let (mut long, mut bytes) = (0, 0.0);
    for x in pieces {
        let Ok(info) = read_clpi(&x.clpi) else { continue };
        long += x.end - x.first;
        let part = if cut_needed(&info, x.first, x.end) { ((x.end - x.first) as f64 + 2.0 * TICK) / ((info.end - info.start).max(1) as f64) } else { 1.0 };
        bytes += info.packets as f64 * 192.0 * part.min(1.0);
    }
    (long as f64 / TICK, bytes as i64)
}

/// The bits a second of the pieces, all of their tracks.
pub fn bps(pieces: &[ReadyPiece]) -> f64 {
    let (long, bytes) = measure(pieces);
    bytes as f64 * 8.0 / long.max(1e-3)
}

/// Whether a part of the clip is so much less than all of it that cutting takes something away (cut_clip starts at the
/// key picture at or before IN and ends at the first one a second after OUT).
pub fn cut_needed(info: &ClipInfo, first: i64, end: i64) -> bool {
    info.packets % 32 != 0
        || info.entries.partition_point(|e| e.0 <= 2 * first + 1) > 1
        || info.entries.iter().any(|e| e.0 >= 2 * end + 90_000)
}

/// The pieces' clips put into the folder `work`, copied or cut, for the writer (which moves them onto the disc).
pub fn put(pieces: &[ReadyPiece], work: &str, name: &str, told: &mut dyn FnMut(f64) -> Result<()>) -> Result<Vec<ReadyPiece>> {
    let total = measure(pieces).1.max(1) as f64;
    let (mut before, mut out) = (0.0, vec![]);
    for (k, x) in pieces.iter().enumerate() {
        let info = library(read_clpi(&x.clpi))?;
        let to = crate::pypath::join(work, &format!("{name}-ready{}.m2ts", k + 1));
        let mut piece = ReadyPiece { clip: to.clone(), ..x.clone() };
        if cut_needed(&info, x.first, x.end) {
            let mut stop = None;
            let mut tell = |n: i64, _of: i64| match told(((before + n as f64 * 192.0) / total).min(1.0)) {
                Err(e) => { stop = Some(e); Err(bdmvkit::errors::Error::Bdmv("stopped".into())) }
                Ok(()) => Ok(()),
            };
            let made = bdmvkit::cut::cut_clip(&x.clip, &x.clpi, x.first, x.end, &to, &mut tell);
            if let Some(e) = stop {
                return Err(e);
            }
            piece.clpi = library(made)?.clpi;
        } else {
            told(before / total)?;
            // (on one APFS volume a clone: at once, and no room is taken)
            std::fs::copy(&x.clip, &to).or_else(|e| crate::lpcmfix::os_error(e, &x.clip))?;
        }
        before += info.packets as f64 * 192.0;
        out.push(piece);
    }
    told(1.0)?;
    Ok(out)
}

/// A clip was copied or moved: what lies beside it goes with it.
pub fn follow(from: &str, to: &str, moved: bool) -> Result<()> {
    let (stem, ext) = splitext(from);
    let (to, new) = splitext(to);
    if !ext.eq_ignore_ascii_case(".m2ts") || !new.eq_ignore_ascii_case(".m2ts") || stem == to {
        return Ok(());
    }
    for x in ["clpi", "mpls"] {
        let (a, b) = (format!("{stem}.{x}"), format!("{to}.{x}"));
        if pyos::isfile(&a) {
            std::fs::copy(&a, &b).or_else(|e| crate::lpcmfix::os_error(e, &b))?;
            if moved {
                let _ = std::fs::remove_file(&a);
            }
        }
    }
    Ok(())
}
