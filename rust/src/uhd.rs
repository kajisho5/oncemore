//! 4K Blu-ray (2.0, experimental): the layout of an Ultra HD Blu-ray, HEVC
//! Main 10 at 3840x2160. What a title is written as (its rate and its range
//! of light), the steps that make a picture of that range, x265's options and
//! the ones for a video used as it is. A build is one of these when
//! `Disc.uhd` is set; everything else of it is the Blu-ray's (bluray.rs).

use crate::errors::{oncemore, Result};
use crate::json::{self, Json};
use crate::model::{Disc, Menu, Project, Title};
use crate::tools::Tools;

/// The room of the three blanks
pub const BD100: i64 = 100_103_356_416;
/// Under this the page says that a bigger disc looks better
pub const LITTLE: f64 = 15_000_000.0;
/// What a player shows ordinary white at beside HDR (BT.2408), and the
/// brightest a HLG picture is read to go
const WHITE_NITS: i64 = 203;
const HLG_NITS: i64 = 1000;
/// The display HDR is made for when the recording names none: P3 in D65,
/// 1000 nits, black 0.005
const DISPLAY: &str = "G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50)";
/// A video used as it is may take more than the disc's own do
const QUICK_MUX: i64 = 108_288_000;
pub const PIX10: &str = "yuv420p10le";

/// disc.uhd, once the build is one
#[derive(Clone, Debug, PartialEq)]
pub struct Uhd {
    /// "auto", "hdr10" or "sdr"
    pub range: String,
    /// an empty AACS folder beside BDMV, for a player that looks for one
    pub aacs: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Range {
    Sdr,
    /// SDR in BT.2020's colours, as some cameras record: kept so
    Wide,
    Hdr10,
}

impl Range {
    pub fn name(self) -> &'static str {
        match self {
            Range::Sdr => "sdr",
            Range::Wide => "bt2020",
            Range::Hdr10 => "hdr10",
        }
    }

    pub fn of(name: &str) -> Range {
        match name {
            "hdr10" => Range::Hdr10,
            "bt2020" => Range::Wide,
            _ => Range::Sdr,
        }
    }

    /// As scale names its matrix
    pub fn matrix(self) -> &'static str {
        if self == Range::Sdr { "bt709" } else { "bt2020" }
    }

    /// (primaries, transfer, matrix) as ffmpeg names them
    fn colour(self) -> (&'static str, &'static str, &'static str) {
        match self {
            Range::Sdr => ("bt709", "bt709", "bt709"),
            Range::Wide => ("bt2020", "bt2020-10", "bt2020nc"),
            Range::Hdr10 => ("bt2020", "smpte2084", "bt2020nc"),
        }
    }

    pub fn tags(self) -> String {
        let (p, t, m) = self.colour();
        format!("setparams=range=tv:color_primaries={p}:color_trc={t}:colorspace={m}")
    }

    fn args(self) -> Vec<String> {
        let (p, t, m) = self.colour();
        strs(&["-color_primaries", p, "-color_trc", t, "-colorspace", m])
    }

    /// (dynamic range, colour space) as bdmvkit writes them
    pub fn on_disc(self) -> (&'static str, Option<String>) {
        (if self == Range::Hdr10 { "hdr10" } else { "sdr" }, (self == Range::Wide).then(|| "bt2020".into()))
    }

    /// From an overlay's own colours (ordinary RGB) to a picture of this
    /// range with its transparency: white becomes 203 nits, not the brightest
    pub fn overlay(self) -> String {
        match self {
            Range::Hdr10 => format!(
                "scale=out_color_matrix=bt709:out_range=tv,format=yuva444p10le,{},{},format=yuva420p10le",
                Range::Sdr.tags(),
                to_pq(WHITE_NITS)
            ),
            _ => format!("scale=out_color_matrix={}:out_range=tv,format=yuva420p10le", self.matrix()),
        }
    }
}

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|s| s.to_string()).collect()
}

fn to_pq(nits: i64) -> String {
    format!("zscale=t=smpte2084:p=bt2020:m=bt2020nc:r=tv:npl={nits}")
}

/// What a title or a menu is written as.
#[derive(Clone, Debug, PartialEq)]
pub struct Made {
    pub rate: (i64, i64),
    pub range: Range,
    /// what the recording says of the display it was made on and of its own
    /// light, as x265 takes them; None: it says nothing
    pub mastering: Option<String>,
    pub light: Option<String>,
    /// used as it is, and faster at times than the disc's own videos
    pub quick: bool,
}

impl Made {
    pub fn plain(rate: (i64, i64), range: Range) -> Made {
        let made = range == Range::Hdr10;
        Made { rate, range, mastering: made.then(|| DISPLAY.into()), light: made.then(|| "0,0".into()), quick: false }
    }

    pub fn json(&self) -> Json {
        let mut v = vec![
            ("rate".to_string(), Json::Arr(vec![Json::Int(self.rate.0), Json::Int(self.rate.1)])),
            ("range".to_string(), Json::str(self.range.name())),
        ];
        for (k, x) in [("mastering", &self.mastering), ("light", &self.light)] {
            if let Some(x) = x {
                v.push((k.into(), Json::str(x)));
            }
        }
        if self.quick {
            v.push(("quick".into(), Json::Bool(true)));
        }
        Json::Obj(v)
    }

    /// The transport stream's rate
    pub fn mux_bps(&self) -> i64 {
        if self.quick { QUICK_MUX } else { crate::bdkind::known("2160").mux_bps }
    }

    pub fn from_json(v: &Json) -> Option<Made> {
        let r = v.get("rate")?.as_arr()?;
        let text = |k: &str| v.get(k).and_then(Json::as_str).map(str::to_string);
        Some(Made {
            rate: (r.first()?.f() as i64, r.get(1)?.f() as i64),
            range: Range::of(v.get("range").and_then(Json::as_str).unwrap_or("sdr")),
            mastering: text("mastering"),
            light: text("light"),
            quick: v.get("quick").is_some_and(Json::truthy),
        })
    }
}

/// A menu's range: its own, else the disc's; "as each video is" is an
/// ordinary menu
pub fn menu_range(d: &Disc, m: &Menu) -> Range {
    let disc = d.uhd.as_ref().map_or("sdr", |u| u.range.as_str());
    Range::of(m.dynamic_range.as_deref().unwrap_or(disc))
}

/// ... of the menu a link transition belongs to (the first with it)
pub fn transition_range(p: &Project, path: &str) -> Range {
    p.menus.iter().find(|m| m.buttons.iter().any(|b| b.transition.as_deref() == Some(path))).map_or(Range::Sdr, |m| menu_range(&p.disc, m))
}

pub const FILM: (i64, i64) = (24000, 1001);
pub const FAST: (i64, i64) = (60000, 1001);

/// The rate a source of `fps` pictures a second goes on the disc at. There
/// is no 29.97 or 30: those are shown twice at 59.94. `fields`: each of its
/// fields is made a picture. Anything else: the next rate that is not under
/// it, 59.94 at most.
pub fn rate_of(fps: f64, fields: bool) -> (i64, i64) {
    let fps = if fields && fps < 31.0 { fps * 2.0 } else { fps };
    for r in [FILM, (24, 1), (25, 1)] {
        if (fps - r.0 as f64 / r.1 as f64).abs() < 0.0101 {
            return r;
        }
    }
    [FILM, (24, 1), (25, 1), (50, 1), FAST]
        .into_iter()
        // (29.97 and 30 have no half of 50 to be shown at)
        .filter(|r| *r != (50, 1) || !(fps - 30.0).abs().lt(&0.05))
        .find(|r| r.0 as f64 / r.1 as f64 + 0.01 >= fps)
        .unwrap_or(FAST)
}

pub fn rate_name(rate: (i64, i64)) -> String {
    let t = crate::py::fixed(rate.0 as f64 / rate.1 as f64, 3);
    t.trim_end_matches('0').trim_end_matches('.').to_string()
}

/// The steps that bring a source into the range its title has, before it is
/// scaled: nothing for an ordinary picture that stays one.
pub fn range_step(t: &mut Tools, info: &Json, to: Range) -> Result<Vec<String>> {
    let full = info.get("hdr_full").is_some_and(Json::truthy);
    let clean = || "sidedata=mode=delete".to_string();
    let wide = info.get("hdr").is_none_or(|h| !h.truthy())
        && match info.get("path").and_then(Json::as_str) {
            Some(p) => is_wide(&facts(t, p)?),
            None => false,
        };
    Ok(match (info.get("hdr").and_then(Json::as_str), to) {
        // (what a PQ picture carries beside itself is given once, to x265)
        (Some("pq"), Range::Hdr10) if full => vec![
            "scale=in_color_matrix=bt2020:out_color_matrix=bt2020:in_range=pc:out_range=tv".into(),
            format!("format={PIX10}"),
            to.tags(),
            clean(),
        ],
        (Some("pq"), Range::Hdr10) => vec![to.tags(), clean()],
        (Some(_), Range::Hdr10) => {
            let r = if full { "pc" } else { "tv" };
            vec![
                format!("setparams=range={r}:color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc"),
                to_pq(HLG_NITS),
                format!("format={PIX10}"),
                clean(),
            ]
        }
        (Some(_), _) => {
            let f = crate::encode::tone_map_filter(t, info)?;
            vec![f.trim_end_matches("format=yuv420p").to_string() + "format=" + PIX10, clean()]
        }
        (None, Range::Hdr10) if wide => vec![Range::Wide.tags(), to_pq(WHITE_NITS), format!("format={PIX10}")],
        (None, Range::Hdr10) => vec![
            "scale=out_color_matrix=bt709:out_range=tv".into(),
            format!("format={PIX10}"),
            Range::Sdr.tags(),
            to_pq(WHITE_NITS),
        ],
        (None, Range::Wide) => vec![to.tags()],
        (None, Range::Sdr) if wide => {
            vec![Range::Wide.tags(), "zscale=t=bt709:p=bt709:m=bt709:r=tv".into(), format!("format={PIX10}")]
        }
        (None, Range::Sdr) => vec![],
    })
}

/// Whether a source needs a step only zscale can do
pub fn needs_zscale(hdr: Option<&str>, wide: bool, to: Range) -> bool {
    match (hdr, to) {
        (Some("pq"), Range::Hdr10) => false,
        (None, Range::Sdr) => wide,
        (None, Range::Wide) => false,
        _ => true,
    }
}

/// SDR in BT.2020's colours
pub fn is_wide(facts: &Json) -> bool {
    facts.get("primaries").and_then(Json::as_str) == Some("bt2020")
        && !matches!(facts.get("transfer").and_then(Json::as_str), Some("smpte2084" | "arib-std-b67"))
}

/// From a menu drawn at 1920x1080 to its picture on the disc
pub fn menu_steps(to: Range) -> String {
    let mut s = format!("scale=3840:2160:flags=bicubic:out_color_matrix=bt709:out_range=tv,format={PIX10},setsar=1");
    if to == Range::Hdr10 {
        s += &format!(",{},{},format={PIX10}", Range::Sdr.tags(), to_pq(WHITE_NITS));
    }
    s + "," + &to.tags()
}

/// A HEVC video as it is: its headers before every key picture, and no
/// layer beside the picture
pub const COPY_BSF: &str =
    "hevc_mp4toannexb,filter_units=remove_types=35|62|63,dump_extra=freq=keyframe,hevc_metadata=aud=insert";

/// The most a HEVC video used as it is may take in a second
const QUICK_MAX: f64 = 100e6;

/// The most a video's picture takes in one second of its first ten minutes
pub fn peak_bps(t: &mut Tools, path: &str) -> Result<f64> {
    let Some(probe) = t.find("ffprobe") else { return Ok(0.0) };
    let mut cmd = vec![probe];
    cmd.extend(strs(&[
        "-v", "error", "-select_streams", "v:0", "-read_intervals", "%+600", "-show_entries", "packet=dts_time,size", "-of", "csv=p=0", path,
    ]));
    let Some((_, out, _)) = crate::encode::run_text(t, &cmd, 600)? else { return Ok(0.0) };
    let list: Vec<(f64, f64)> = out
        .lines()
        .filter_map(|l| {
            let mut x = l.split(',').filter_map(|v| v.trim().parse::<f64>().ok());
            Some((x.next()?, x.next()?))
        })
        .collect();
    let (mut most, mut sum, mut from) = (0.0f64, 0.0, 0);
    for (at, size) in &list {
        sum += size;
        while *at - list[from].0 >= 1.0 {
            sum -= list[from].1;
            from += 1;
        }
        most = most.max(sum);
    }
    Ok(most * 8.0)
}

/// Why a video cannot go on a 4K disc as it is
pub fn copy_problems(info: &Json, rate: (i64, i64)) -> Result<Vec<String>> {
    let get = |k: &str| info.get(k).cloned().unwrap_or(Json::Null);
    let codec = get("codec");
    if codec.as_str() != Some("hevc") {
        return Ok(vec![format!("the video is {}, not HEVC", codec.to_str())]);
    }
    let mut out = vec![];
    let k = crate::bdkind::known("2160");
    if !matches!(get("profile").as_str(), Some("Main 10" | "Main")) {
        out.push(format!("the HEVC profile is {}, not Main 10", get("profile").to_str()));
    }
    if get("level").f() > k.level as f64 {
        out.push(format!("the HEVC level is {} (at most {})", crate::py::fixed(get("level").f() / 30.0, 1), k.level_name()));
    }
    if !matches!(get("pix_fmt").as_str(), Some("yuv420p10le" | "yuv420p")) {
        out.push(format!("the picture is {}, not 4:2:0", get("pix_fmt").to_str()));
    }
    if get("rotation").truthy() {
        out.push(format!("the picture is turned {} degrees by its metadata", get("rotation").to_str()));
    }
    if get("interlaced").truthy() {
        out.push("the picture is interlaced".into());
    }
    if get("hdr").as_str() == Some("hlg") {
        out.push("the picture is HDR (HLG), and a 4K disc has HDR10".into());
    }
    let sar = if get("sar").truthy() { crate::encode::fl(&get("sar"))? } else { 1.0 };
    if (get("width").f() as i64, get("height").f() as i64) != (k.width, k.height) || sar != 1.0 {
        out.push(format!("the frame is {}x{}, not 3840x2160 with square pixels", get("width").to_str(), get("height").to_str()));
    }
    let fps = if get("fps").truthy() { crate::encode::fl(&get("fps"))? } else { 0.0 };
    let want = rate.0 as f64 / rate.1 as f64;
    if !((fps - want).abs() <= 0.01) {
        out.push(format!("the frame rate is {}, not {}", crate::py::fixed(fps, 3), crate::py::fixed(want, 3)));
    }
    let gop = get("gop");
    if !gop.truthy() {
        out.push("its key frames cannot be found".into());
    } else if gop.f() > (want * 1.1).ceil() {
        out.push(format!("a group of pictures is {} frames long (a key frame at least every second)", gop.to_str()));
    }
    if get("peak").f() > QUICK_MAX {
        out.push(format!("the video takes {} Mbit/s at times (at most 100)", crate::py::fixed(get("peak").f() / 1e6, 1)));
    }
    if let Some(why) = get("changed").as_str() {
        out.push(why.into());
    }
    Ok(out)
}

pub const HW_ENCODER: &str = "hevc_videotoolbox";
/// Its Main tier ends here at level 5.1
const HW_MAX: i64 = 40_000_000;

/// The Mac's encoder for a stream of the disc
pub fn hardware_args(made: &Made, max_bps: &Json, average: f64, keys: &[f64]) -> Vec<String> {
    let (n, d) = made.rate;
    let most = (max_bps.f() as i64).min(HW_MAX);
    let mut args = strs(&["-c:v", HW_ENCODER, "-allow_sw", "0", "-profile:v", "main10", "-pix_fmt", "p010le", "-b:v"]);
    args.push(((most as f64 * average) as i64).to_string());
    args.extend(["-maxrate".into(), most.to_string(), "-bufsize".into(), most.to_string(), "-g".into()]);
    args.push(crate::py::round_i(n as f64 / d as f64).to_string());
    args.extend(["-bf".into(), "0".into(), "-r".into(), format!("{n}/{d}"), "-aspect".into(), "16:9".into()]);
    args.extend(made.range.args());
    args.extend(strs(&["-bsf:v", "hevc_metadata=aud=insert"]));
    if !keys.is_empty() {
        args.push("-force_key_frames".into());
        args.push(crate::encode::key_frame_list(keys));
    }
    args
}

/// Whether the Mac's encoder makes 10-bit HEVC here (some Macs' do not):
/// five pictures, tried once
pub fn hardware_works(t: &mut Tools) -> Result<bool> {
    static TRIED: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if !t.has_encoder(HW_ENCODER, None) {
        return Ok(false);
    }
    if let Some(v) = TRIED.get() {
        return Ok(*v);
    }
    let Some(ff) = t.find("ffmpeg") else { return Ok(false) };
    let mut cmd = vec![ff];
    cmd.extend(strs(&["-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=3840x2160:r=24"]));
    cmd.extend(hardware_args(&Made::plain((24, 1), Range::Sdr), &Json::Int(HW_MAX), 0.75, &[]));
    cmd.extend(strs(&["-frames:v", "5", "-f", "null", "-"]));
    let ok = matches!(crate::encode::run_text(t, &cmd, 60)?, Some((0, _, _)));
    Ok(*TRIED.get_or_init(|| ok))
}

/// What the Mac's encoder wrote, held against what the disc needs
pub fn hardware_problems(info: &Json, gop: &Json, max_bps: &Json, made: &Made) -> Vec<String> {
    let get = |k: &str| info.get(k).cloned().unwrap_or(Json::Null);
    let mut out = vec![];
    if get("codec").as_str() != Some("hevc") || get("profile").as_str() != Some("Main 10") {
        out.push(format!("the video is {} {}, not HEVC Main 10", get("codec").to_str(), get("profile").to_str()));
    }
    if get("level").f() > 153.0 {
        out.push(format!("the HEVC level is {} (at most 5.1)", crate::py::fixed(get("level").f() / 30.0, 1)));
    }
    if get("pix_fmt").as_str() != Some(PIX10) {
        out.push(format!("the picture is {}, not 4:2:0 in 10 bits", get("pix_fmt").to_str()));
    }
    if (get("width").f() as i64, get("height").f() as i64) != (3840, 2160) {
        out.push(format!("the frame is {}x{}, not 3840x2160", get("width").to_str(), get("height").to_str()));
    }
    let want = made.rate.0 as f64 / made.rate.1 as f64;
    let rate = crate::encode::fl(&get("fps")).unwrap_or(0.0);
    if (rate - want).abs() >= 0.02 {
        out.push(format!("the frame rate is {}, not {}", crate::py::fixed(rate, 3), crate::py::fixed(want, 3)));
    }
    if !gop.truthy() {
        out.push("its key frames cannot be found".into());
    } else if gop.f() > want.round() {
        out.push(format!("a group of pictures is {} frames long (a key frame at least every second)", gop.to_str()));
    }
    let most = (max_bps.f()).min(HW_MAX as f64);
    if get("video_bit_rate").truthy() && get("video_bit_rate").f() > most * 1.05 {
        out.push(format!(
            "the video averages {} Mbit/s, over the {} it was given",
            crate::py::fixed(get("video_bit_rate").f() / 1e6, 1),
            crate::py::fixed(most / 1e6, 1)
        ));
    }
    out
}

/// x265's options for a stream of the disc: HEVC Main 10, High tier, level
/// 5.1, a key frame at least every second. `filled`: at `max_bps` throughout
/// (the black after a title), the same bytes at every run.
pub fn x265_args(made: &Made, max_bps: &Json, fast: bool, keys: &[f64], crf: Option<&Json>, filled: bool) -> Vec<String> {
    let (n, d) = made.rate;
    let gop = crate::py::round_i(n as f64 / d as f64);
    let buffer = (max_bps.f() as i64).min(crate::bdkind::known("2160").buffer);
    let mut x = format!(
        "uhd-bd=1:level-idc=5.1:high-tier=1:keyint={gop}:min-keyint=1:open-gop=0:hrd=1:aud=1:repeat-headers=1:slices=1:log-level=info"
    );
    let rate = if filled {
        x += ":frame-threads=1:pools=1";
        ["-b:v".to_string(), max_bps.to_str()]
    } else {
        let crf = match crf {
            _ if fast => "24".to_string(),
            None | Some(Json::Null) => "18".into(),
            Some(c) => c.to_str(),
        };
        ["-crf".to_string(), crf]
    };
    if made.range != Range::Sdr {
        x += ":chromaloc=2";
    }
    if made.range == Range::Hdr10 {
        x += ":hdr10=1:hdr10-opt=1";
        if let Some(m) = &made.mastering {
            x += &format!(":master-display={m}");
        }
        if let Some(l) = &made.light {
            x += &format!(":max-cll={l}");
        }
    }
    let mut args = strs(&["-c:v", "libx265", "-preset", if fast || filled { "ultrafast" } else { "medium" }]);
    args.extend(rate);
    args.extend(["-profile:v".into(), "main10".into(), "-maxrate".into(), max_bps.to_str(), "-bufsize".into(), buffer.to_string()]);
    args.extend(["-x265-params".into(), x, "-r".into(), format!("{n}/{d}")]);
    args.extend(strs(&["-pix_fmt", PIX10, "-aspect", "16:9"]));
    args.extend(made.range.args());
    args.extend(strs(&["-forced-idr", "1"]));
    if !keys.is_empty() {
        args.push("-force_key_frames".into());
        args.push(crate::encode::key_frame_list(keys));
    }
    args
}

/// x265 leaves its rules for these discs with one line in its log, and ends
/// well all the same: such a stream is not put on a disc.
pub fn rules_kept(log: &str) -> Result<()> {
    let text = std::fs::read(log).map(|b| String::from_utf8_lossy(&b).into_owned()).unwrap_or_default();
    if text.lines().any(|l| l.contains("uhd-bd") && l.contains("Disabled")) {
        return oncemore(
            "OncemoreError",
            "The encoder did not keep to the 4K disc rules, so the disc was not made. Please report this with the log.",
            vec![("code", Json::str("uhd_encoder_rules")), ("log", Json::str(log))],
        );
    }
    Ok(())
}

/// What ffprobe says of a source that only a 4K disc asks for: its colours,
/// the display it was made on and its light, a Dolby Vision profile.
pub fn facts(t: &mut Tools, path: &str) -> Result<Json> {
    let Some(probe) = t.find("ffprobe") else { return Ok(Json::Obj(vec![])) };
    let mut cmd = vec![probe];
    cmd.extend(strs(&[
        "-v", "error", "-select_streams", "v:0", "-read_intervals", "%+#1", "-show_streams", "-show_frames", "-of", "json", path,
    ]));
    let out = match crate::encode::run_text(t, &cmd, 120)? {
        Some((_, out, _)) => json::parse(&out).unwrap_or(Json::Null),
        None => Json::Null,
    };
    let first = |k: &str| out.get(k).and_then(Json::as_arr).and_then(|a| a.first()).cloned().unwrap_or(Json::Null);
    let (stream, frame) = (first("streams"), first("frames"));
    let sides = |v: &Json| v.get("side_data_list").and_then(Json::as_arr).cloned().unwrap_or_default();
    let mut all = sides(&frame);
    all.extend(sides(&stream));
    let kind = |s: &Json| s.get("side_data_type").map_or(String::new(), Json::to_str);
    let mut o: Vec<(String, Json)> = vec![];
    for k in ["color_primaries", "color_transfer", "color_space"] {
        let v = [&stream, &frame].iter().find_map(|x| x.get(k).filter(|v| v.truthy() && v.as_str() != Some("unknown")).cloned());
        o.push((k.trim_start_matches("color_").into(), v.unwrap_or(Json::Null)));
    }
    if let Some(m) = all.iter().find(|s| kind(s).contains("Mastering display")).and_then(master) {
        o.push(("mastering".into(), Json::Str(m)));
    }
    if let Some(l) = all.iter().find(|s| kind(s).contains("Content light")) {
        let n = |k: &str| l.get(k).map_or(0, |v| v.f() as i64);
        o.push(("light".into(), Json::Str(format!("{},{}", n("max_content"), n("max_average")))));
    }
    if let Some(p) = all.iter().find_map(|s| s.get("dv_profile").cloned()) {
        o.push(("dolby".into(), p));
    } else if all.iter().any(|s| kind(s).to_lowercase().contains("dolby")) {
        o.push(("dolby".into(), Json::Int(8)));
    }
    Ok(Json::Obj(o))
}

/// "34000/50000"
fn part(v: Option<&Json>, unit: f64) -> Option<i64> {
    let v = v?;
    let x = match v.as_str() {
        Some(s) => {
            let (a, b) = s.split_once('/').unwrap_or((s, "1"));
            a.trim().parse::<f64>().ok()? / b.trim().parse::<f64>().ok()?
        }
        None => v.f(),
    };
    x.is_finite().then(|| crate::py::round_i(x * unit))
}

/// Its display as x265 takes it, in 1/50000 and 1/10000 nit
fn master(s: &Json) -> Option<String> {
    let c = |k: &str| part(s.get(k), 50000.0);
    let l = |k: &str| part(s.get(k), 10000.0);
    Some(format!(
        "G({},{})B({},{})R({},{})WP({},{})L({},{})",
        c("green_x")?, c("green_y")?, c("blue_x")?, c("blue_y")?, c("red_x")?, c("red_y")?, c("white_point_x")?,
        c("white_point_y")?, l("max_luminance")?, l("min_luminance")?
    ))
}

/// The name a title is called by in what is said of it
pub fn called(t: &Title) -> String {
    if t.name.truthy() { t.name.to_str() } else { t.id.clone() }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rates() {
        let n = |f: f64| rate_name(rate_of(f, false));
        for (from, to) in [
            (24000.0 / 1001.0, "23.976"), (24.0, "24"), (25.0, "25"), (50.0, "50"), (59.94, "59.94"), (60.0, "59.94"), (29.97, "59.94"),
            (30.0, "59.94"), (12.0, "23.976"), (15.0, "23.976"), (48.0, "50"), (90.0, "59.94"), (120.0, "59.94"), (24.5, "25"), (35.0, "50"),
        ] {
            assert_eq!(n(from), to, "{from}");
        }
        assert_eq!((rate_of(25.0, true), rate_of(30000.0 / 1001.0, true)), ((50, 1), FAST));
        assert_eq!(rate_of(FAST.0 as f64 / FAST.1 as f64, true), FAST);
    }

    #[test]
    fn the_display_of_a_recording() {
        let s = json::parse(
            r#"{"red_x": "34000/50000", "red_y": "16000/50000", "green_x": "13250/50000", "green_y": "34500/50000", "blue_x": "7500/50000",
                "blue_y": "3000/50000", "white_point_x": "15635/50000", "white_point_y": "16450/50000", "min_luminance": "50/10000",
                "max_luminance": "10000000/10000"}"#,
        )
        .unwrap();
        assert_eq!(master(&s).unwrap(), DISPLAY);
        assert_eq!(master(&Json::Obj(vec![])), None);
    }

    #[test]
    fn made_goes_through_json() {
        let m = Made { rate: FILM, range: Range::Hdr10, mastering: Some("x".into()), light: None, quick: true };
        assert_eq!(Made::from_json(&m.json()), Some(m));
        assert_eq!(Made::from_json(&Json::Null), None);
    }
}

// -- how long it takes ----------------------------------------------------------------------

/// Fewer pictures than this say little: the start of a program is most of their time
const TELLING: f64 = 240.0;

/// The kinds of encode whose speeds are told apart
pub fn encoder_name(hw: bool, fast: bool) -> &'static str {
    match (hw, fast) {
        (true, _) => "mac",
        (_, true) => "x265-fast",
        _ => "x265",
    }
}

/// Seconds of work: a job's pauses are not counted
pub fn clock() -> f64 {
    static BEGUN: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    let now = BEGUN.get_or_init(std::time::Instant::now).elapsed().as_secs_f64();
    crate::tools::current_token().map_or(now, |t| t.clock(None))
}

fn speeds_file() -> String {
    crate::pypath::join(&crate::gui::sys::config_dir(), "uhd_speed.json")
}

/// What this computer took for its last 4K title is kept (pictures a second by encoder); a
/// title of a few seconds only until a longer one was made. Nothing depends on it but the
/// time that Build says, so that it cannot be written is no fault.
pub fn note_speed(kind: &str, pictures: f64, seconds: f64) {
    let speed = pictures / seconds.max(0.001);
    let mut all = match std::fs::read_to_string(speeds_file()).ok().and_then(|t| json::parse(&t).ok()) {
        Some(Json::Obj(o)) => o,
        _ => vec![],
    };
    let long = pictures >= TELLING;
    if !long && all.iter().any(|(k, v)| k == kind && v.get("long").is_some_and(Json::truthy)) {
        return;
    }
    json::set(&mut all, kind, Json::Obj(vec![("speed".into(), Json::Float(speed)), ("long".into(), Json::Bool(long))]));
    let path = speeds_file();
    let _ = std::fs::create_dir_all(crate::gui::sys::config_dir());
    let _ = std::fs::write(&path, json::dumps(&Json::Obj(all)));
}

/// Pictures a second of the last encode of the kind
pub fn speed_of(kind: &str) -> Option<f64> {
    let all = json::parse(&std::fs::read_to_string(speeds_file()).ok()?).ok()?;
    all.get(kind)?.get("speed").map(Json::f).filter(|x| *x > 0.0)
}
