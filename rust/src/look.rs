//! A title's own picture (2.0, DECISIONS §492): the part of the recording
//! that is used, mirrored and turned, and its colours. One order for every
//! disc: crop, flip, turn, fit, colour, then the bars. A clip of a title has
//! its own, value by value over the title's.
//!
//! Without any of its keys every function here gives nothing, so an old
//! project has the filters, the cache names and the disc it had.

use crate::encode::{fl, frac, frac_parts};
use crate::errors::Result;
use crate::json::{self, Json};
use crate::py;

/// Where the picture's lines stand among the filters, for a picture that
/// must have its lines in their old places until its fields are apart.
#[derive(Clone, Debug)]
pub struct Steps {
    /// before everything: the crop, when no fields are in the way
    pub first: Vec<String>,
    /// after the fields and the rate: the crop else, the flip and the turn
    pub turned: Vec<String>,
    /// after the scale, before the bars
    pub colour: Vec<String>,
    /// the probe of the picture the fit then sees
    pub info: Json,
}

/// The pixels of a disc's picture, where its colours are changed and what is
/// laid over it is laid on (a disc of more bits: another here).
pub const PIX: &str = "yuv420p";

#[derive(Clone, Debug, PartialEq)]
pub struct Look {
    /// x, y, w, h as fractions of the recording as it is seen
    pub crop: Option<[f64; 4]>,
    pub brightness: f64,
    pub contrast: f64,
    pub saturation: f64,
    pub warmth: f64,
    pub tint: f64,
    /// 0, 90, 180 or 270 degrees clockwise
    pub turn: i64,
    /// mirrored left-right, top-bottom (before the turn)
    pub flip: (bool, bool),
}

impl Default for Look {
    fn default() -> Look {
        Look {
            crop: None,
            brightness: 0.0,
            contrast: 1.0,
            saturation: 1.0,
            warmth: 0.0,
            tint: 0.0,
            turn: 0,
            flip: (false, false),
        }
    }
}

fn number(v: Option<&Json>) -> Option<f64> {
    match v {
        Some(x @ (Json::Int(_) | Json::Float(_) | Json::Big(_))) => Some(x.f()),
        _ => None,
    }
}

impl Look {
    pub fn plain(&self) -> bool {
        *self == Look::default()
    }

    pub fn has_colour(&self) -> bool {
        self.balanced() || self.levels()
    }

    fn balanced(&self) -> bool {
        self.warmth != 0.0 || self.tint != 0.0
    }

    fn levels(&self) -> bool {
        self.brightness != 0.0 || self.contrast != 1.0 || self.saturation != 1.0
    }

    /// What a title or a clip of the project says of it (`adjust`, `rotate`,
    /// `flip`), over `self`: what it leaves out stays.
    pub fn over(&self, spec: &Json) -> Look {
        let mut l = self.clone();
        if let Some(a) = spec.get("adjust") {
            if let Some(c) = a.get("crop") {
                let g = |k: &str| number(c.get(k)).unwrap_or(0.0);
                let all = [g("x"), g("y"), g("w"), g("h")];
                l.crop = (all != [0.0, 0.0, 1.0, 1.0]).then_some(all);
            }
            for (k, to) in [
                ("brightness", &mut l.brightness),
                ("contrast", &mut l.contrast),
                ("saturation", &mut l.saturation),
                ("warmth", &mut l.warmth),
                ("tint", &mut l.tint),
            ] {
                if let Some(v) = number(a.get(k)) {
                    *to = v;
                }
            }
        }
        if let Some(r) = number(spec.get("rotate")) {
            l.turn = (r as i64).rem_euclid(360);
        }
        match spec.get("flip").and_then(Json::as_str) {
            Some("horizontal") => l.flip = (true, false),
            Some("vertical") => l.flip = (false, true),
            Some("both") => l.flip = (true, true),
            Some("none") => l.flip = (false, false),
            _ => {}
        }
        l
    }

    /// As a title or a clip carries it (encode reads it back, a cache key
    /// holds it).
    pub fn to_json(&self) -> Json {
        let b = |v: bool| Json::Int(v as i64);
        Json::Arr(vec![
            self.crop.map_or(Json::Null, |c| Json::Arr(c.iter().map(|x| Json::Float(*x)).collect())),
            Json::Float(self.brightness),
            Json::Float(self.contrast),
            Json::Float(self.saturation),
            Json::Float(self.warmth),
            Json::Float(self.tint),
            Json::Int(self.turn),
            b(self.flip.0),
            b(self.flip.1),
        ])
    }

    pub fn from_json(v: Option<&Json>) -> Look {
        let Some(a) = v.and_then(Json::as_arr).filter(|a| a.len() == 9) else { return Look::default() };
        let crop = a[0].as_arr().filter(|c| c.len() == 4).map(|c| [c[0].f(), c[1].f(), c[2].f(), c[3].f()]);
        Look {
            crop,
            brightness: a[1].f(),
            contrast: a[2].f(),
            saturation: a[3].f(),
            warmth: a[4].f(),
            tint: a[5].f(),
            turn: a[6].f() as i64,
            flip: (a[7].truthy(), a[8].truthy()),
        }
    }

    /// The filters of it for the picture `info`; `fields`: its lines are of
    /// two moments (telecined film the probe does not know of among them).
    pub fn steps(&self, info: &Json, fields: bool, pix: &str) -> Result<Steps> {
        // (a black picture made for a title of sound only has no look)
        let made = info.get("still").is_some_and(|s| !s.truthy());
        let mut out = Steps { first: vec![], turned: vec![], colour: vec![], info: info.clone() };
        if self.plain() || made {
            return Ok(out);
        }
        let mut now = match info {
            Json::Obj(o) => o.clone(),
            _ => vec![],
        };
        let side = |k: &str| -> Result<i64> { info.get(k).map_or(Ok(0), |v| Ok(fl(v)? as i64)) };
        let (mut w, mut h) = (side("width")?, side("height")?);
        if let Some([x, y, cw, ch]) = self.crop.and_then(|c| crop_px(w, h, c)) {
            let crop = format!("crop={cw}:{ch}:{x}:{y}");
            if fields || info.get("interlaced").is_some_and(Json::truthy) {
                out.turned.push(crop);
            } else {
                out.first.push(crop);
            }
            (w, h) = (cw, ch);
        }
        let half = self.turn == 180;
        // (two mirrors are a half turn: the ones that undo each other are left out)
        if self.flip.0 != half {
            out.turned.push("hflip".into());
        }
        if self.flip.1 != half {
            out.turned.push("vflip".into());
        }
        if self.turn == 90 || self.turn == 270 {
            out.turned.push(format!("transpose=dir={}", if self.turn == 90 { "clock" } else { "cclock" }));
            (w, h) = (h, w);
            if let Some(sar) = info.get("sar").filter(|s| s.truthy()) {
                let over = match frac_parts(sar) {
                    Some((n, d)) => frac(d, n),
                    None => Json::Float(1.0 / fl(sar)?),
                };
                json::set(&mut now, "sar", over);
            }
        }
        json::set(&mut now, "width", Json::Int(w));
        json::set(&mut now, "height", Json::Int(h));
        out.info = Json::Obj(now);
        out.colour = self.colour(pix);
        Ok(out)
    }

    /// White balance, then brightness, contrast and saturation. Both want 8-bit
    /// Y, U and V.
    fn colour(&self, pix: &str) -> Vec<String> {
        let mut out = vec![];
        if self.has_colour() {
            out.push(format!("format={pix}"));
        }
        out.extend(balance(self.warmth, self.tint));
        if self.levels() && pix != PIX {
            // (eq keeps 8 bits: the same sums on 10)
            let (b, c, s) = (py::fixed(self.brightness * 1020.0, 2), py::fixed(self.contrast, 3), py::fixed(self.saturation, 3));
            let uv = format!("'clip({s}*(val-512)+512,0,1023)'");
            out.push(format!("lutyuv=y='clip({c}*(val-510)+510+{b},0,1023)':u={uv}:v={uv}"));
        } else if self.levels() {
            out.push(format!(
                "eq=brightness={}:contrast={}:saturation={}",
                py::fixed(self.brightness, 3),
                py::fixed(self.contrast, 3),
                py::fixed(self.saturation, 3)
            ));
        }
        out
    }
}

/// warmth and tint as a filter: at white, red goes up by a fifth of their
/// sum and blue by a fifth of tint less warmth; black stays black (video's
/// black is 16 of 255, so the shadows are pulled by 16/239 of it the other way).
pub fn balance(warmth: f64, tint: f64) -> Option<String> {
    if warmth == 0.0 && tint == 0.0 {
        return None;
    }
    let r = (0.2 * (tint + warmth)).clamp(-1.0, 1.0);
    let b = (0.2 * (tint - warmth)).clamp(-1.0, 1.0);
    let k = 16.0 / 239.0;
    // (no "-0.00000" for nothing)
    let f = |v: f64| py::fixed(if v == 0.0 { 0.0 } else { v }, 5);
    Some(format!("colorcorrect=rl={}:bl={}:rh={}:bh={}", f(-r * k), f(-b * k), f(r), f(b)))
}

/// The crop in the picture's own pixels, even and inside it; None when it is
/// all of it.
pub fn crop_px(w: i64, h: i64, crop: [f64; 4]) -> Option<[i64; 4]> {
    let along = |side: i64, at: f64, size: f64| -> (i64, i64) {
        // (from the even line nearest its start to the one nearest its end)
        let even = |v: f64| (v / 2.0).round() as i64 * 2;
        let last = side - side % 2;
        let a = even(at * side as f64).clamp(0, (last - 2).max(0));
        let b = even((at + size) * side as f64).clamp(a + 2, last.max(a + 2));
        (a, b - a)
    };
    if w < 2 || h < 2 {
        return None;
    }
    let ((x, cw), (y, ch)) = (along(w, crop[0], crop[2]), along(h, crop[1], crop[3]));
    ((cw, ch) != (w - w % 2, h - h % 2)).then_some([x, y, cw, ch])
}

/// clips.clip_key, with the clip's look when it has one (the joined preview
/// is made without it, and keeps clip_key)
pub fn clip_key(c: &crate::model::Clip, sig: Json) -> Json {
    let mut key = crate::clips::clip_key(c, sig);
    if let (false, Json::Arr(a)) = (c.look.plain(), &mut key) {
        a.push(Json::str("look"));
        a.push(c.look.to_json());
    }
    key
}

/// The title's own look as a cache key has it: nothing when it is plain, or
/// when the clips carry it.
pub fn title_key(t: &crate::model::Title) -> Option<Json> {
    (t.clips.is_empty() && !t.look.plain()).then(|| t.look.to_json())
}

// -- black bars ---------------------------------------------------------------------

/// How many places of a recording are looked at for its black bars
const BAR_PLACES: usize = 12;

/// The command that reads where the picture begins and ends at twelve places
/// between `start` and `end`, each its own opening of the file.
pub fn bars_command(ffmpeg: &str, path: &str, start: f64, end: f64) -> Vec<String> {
    let mut cmd: Vec<String> = ["-hide_banner", "-nostdin", "-v", "error"].iter().map(|x| x.to_string()).collect();
    cmd.insert(0, ffmpeg.into());
    let (mut graph, mut all) = (String::new(), String::new());
    for k in 0..BAR_PLACES {
        let at = start + (end - start) * (0.05 + 0.9 * k as f64 / (BAR_PLACES - 1) as f64);
        cmd.extend(["-ss".into(), py::fixed(at.max(0.0), 3), "-i".into(), path.into()]);
        graph += &format!("[{k}:v:0]trim=end_frame=1,setpts={k}/TB[v{k}];");
        all += &format!("[v{k}]");
    }
    // (concat of nothing for a place past the end: the others are still read)
    graph += &format!(
        "{all}concat=n={BAR_PLACES},format=yuv420p,cropdetect=limit=24:round=2:skip=0:reset=1,metadata=print:file=-"
    );
    cmd.extend(["-filter_complex".into(), graph, "-f".into(), "null".into(), "-".into()]);
    cmd
}

/// The part of a `w` x `h` picture inside its black bars, from what
/// bars_command printed: all that is not black in any of the places, so a
/// dark scene can only make the cut smaller. None: no bars, or too few
/// places with a picture to say so.
pub fn read_bars(printed: &str, w: i64, h: i64, interlaced: bool) -> Option<[i64; 4]> {
    let mut seen: Vec<[i64; 4]> = vec![];
    let mut now = [None; 4];
    for line in printed.lines() {
        if line.starts_with("frame:") {
            now = [None; 4];
        }
        let Some((key, v)) = line.strip_prefix("lavfi.cropdetect.").and_then(|l| l.split_once('=')) else { continue };
        let Some(i) = ["x1", "x2", "y1", "y2"].iter().position(|k| *k == key) else { continue };
        now[i] = v.trim().parse::<i64>().ok();
        if let [Some(x1), Some(x2), Some(y1), Some(y2)] = now {
            // (a dark picture has its edges the wrong way round)
            if x1 < x2 && y1 < y2 {
                seen.push([x1, x2, y1, y2]);
            }
            now = [None; 4];
        }
    }
    if seen.len() < 3 {
        return None;
    }
    let lo = |i: usize| seen.iter().map(|s| s[i]).min().unwrap_or(0);
    let hi = |i: usize| seen.iter().map(|s| s[i]).max().unwrap_or(0) + 1;
    let step = if interlaced { 4 } else { 2 };
    // (inwards to an even place: half a black line stays out)
    let (up, down) = (|v: i64, n: i64| (v + n - 1) / n * n, |v: i64, n: i64| v / n * n);
    let small = |v: i64, side: i64| (v as f64) < side as f64 * 0.01;
    let (mut x1, mut x2, mut y1, mut y2) = (up(lo(0), 2), down(hi(1), 2), up(lo(2), step), down(hi(3), step));
    // (a line or two at an edge is no bar)
    if small(x1, w) {
        x1 = 0;
    }
    if small(w - x2, w) {
        x2 = w;
    }
    if small(y1, h) {
        y1 = 0;
    }
    if small(h - y2, h) {
        y2 = h;
    }
    ((x1, y1, x2, y2) != (0, 0, w, h) && x2 > x1 && y2 > y1).then_some([x1, y1, x2 - x1, y2 - y1])
}

#[cfg(test)]
mod tests {
    use super::*;

    fn spec(text: &str) -> Look {
        Look::default().over(&json::parse(text).unwrap())
    }

    fn info(text: &str) -> Json {
        json::parse(text).unwrap()
    }

    #[test]
    fn neutral_is_nothing() {
        let l = spec(r#"{"adjust": {"crop": {"x": 0, "y": 0, "w": 1, "h": 1}, "brightness": 0, "contrast": 1, "saturation": 1.0,
                         "warmth": 0, "tint": 0}, "rotate": 360}"#);
        assert!(l.plain());
        let i = info(r#"{"width": 1920, "height": 1080, "sar": 1}"#);
        let s = l.steps(&i, false, PIX).unwrap();
        assert!(s.first.is_empty() && s.turned.is_empty() && s.colour.is_empty());
        assert_eq!(json::dumps(&s.info), json::dumps(&i));
        assert_eq!(balance(0.0, 0.0), None);
    }

    #[test]
    fn a_clip_over_its_title() {
        let title = spec(r#"{"adjust": {"brightness": 0.2, "warmth": 0.5, "crop": {"x": 0.1, "y": 0, "w": 0.5, "h": 1}}, "rotate": 90,
                             "flip": "both"}"#);
        let clip = title.over(&json::parse(r#"{"adjust": {"brightness": 0, "crop": {"x": 0, "y": 0, "w": 1, "h": 1}}, "flip": "none"}"#).unwrap());
        assert_eq!(clip, Look { warmth: 0.5, turn: 90, ..Default::default() });
        assert_eq!(title.over(&json::parse("{}").unwrap()), title);
        assert_eq!(Look::from_json(Some(&title.to_json())), title);
        assert_eq!(Look::from_json(None), Look::default());
    }

    #[test]
    fn the_order() {
        let l = spec(r#"{"adjust": {"crop": {"x": 0, "y": 0.1283, "w": 1, "h": 0.7444}, "warmth": 0.5, "contrast": 1.1}, "rotate": -90,
                         "flip": "horizontal"}"#);
        let mut i = info(r#"{"width": 720, "height": 480}"#);
        if let Json::Obj(o) = &mut i {
            json::set(o, "sar", frac(32, 27));
        }
        let s = l.steps(&i, false, PIX).unwrap();
        assert_eq!(s.first, ["crop=720:356:0:62"]);
        assert_eq!(s.turned, ["hflip", "transpose=dir=cclock"]);
        assert_eq!(s.colour, ["format=yuv420p", "colorcorrect=rl=-0.00669:bl=0.00669:rh=0.10000:bh=-0.10000",
                              "eq=brightness=0.000:contrast=1.100:saturation=1.000"]);
        assert_eq!(frac_parts(s.info.get("sar").unwrap()), Some((27, 32)));
        assert_eq!((s.info.get("width").unwrap().f(), s.info.get("height").unwrap().f()), (356.0, 720.0));
        // fields: whole lines until they are apart
        let s = l.steps(&i, true, PIX).unwrap();
        assert!(s.first.is_empty());
        assert_eq!(s.turned[0], "crop=720:356:0:62");
        // a half turn of a mirrored picture is the other mirror
        assert_eq!(spec(r#"{"rotate": 180, "flip": "horizontal"}"#).steps(&i, false, PIX).unwrap().turned, ["vflip"]);
        assert!(spec(r#"{"rotate": 180, "flip": "both"}"#).steps(&i, false, PIX).unwrap().turned.is_empty());
    }

    #[test]
    fn a_crop_is_even_and_inside() {
        assert_eq!(crop_px(1920, 1080, [0.0, 0.0, 1.0, 1.0]), None);
        assert_eq!(crop_px(1921, 1081, [0.0, 0.0, 1.0, 1.0]), None);
        assert_eq!(crop_px(1920, 1080, [0.0, 138.0 / 1080.0, 1.0, 804.0 / 1080.0]), Some([0, 138, 1920, 804]));
        assert_eq!(crop_px(16, 16, [0.99, 0.99, 0.01, 0.01]), Some([14, 14, 2, 2]));
        assert_eq!(crop_px(3, 3, [0.5, 0.5, 0.5, 0.5]), None);
        for k in 0..200 {
            let x = k as f64 / 200.0;
            let [a, b, c, d] = crop_px(853, 479, [x, x / 2.0, 1.0 - x, 0.3]).unwrap();
            assert!(a % 2 == 0 && b % 2 == 0 && c % 2 == 0 && d % 2 == 0 && c >= 2 && d >= 2 && a + c <= 853 && b + d <= 479);
        }
    }

    #[test]
    fn bars_from_what_was_printed() {
        let f = |n: i64, x1: i64, x2: i64, y1: i64, y2: i64| {
            format!("frame:{n} pts:{n}\nlavfi.cropdetect.x1={x1}\nlavfi.cropdetect.x2={x2}\nlavfi.cropdetect.y1={y1}\nlavfi.cropdetect.y2={y2}\nlavfi.cropdetect.w=9\n")
        };
        let bar = f(0, 0, 1919, 138, 941);
        assert_eq!(read_bars(&(bar.clone() + &bar + &bar), 1920, 1080, false), Some([0, 138, 1920, 804]));
        // a dark scene, seen smaller, and one that is black
        let dark = f(1, 300, 800, 400, 500) + &f(2, 1919, 0, 1079, 0);
        assert_eq!(read_bars(&(bar.clone() + &dark + &bar), 1920, 1080, false), Some([0, 138, 1920, 804]));
        // too few pictures, and none to cut
        assert_eq!(read_bars(&(bar.clone() + &bar), 1920, 1080, false), None);
        let full = f(0, 2, 1919, 0, 1075);
        assert_eq!(read_bars(&(full.clone() + &full + &full), 1920, 1080, false), None);
        // fields are cut four lines at a time
        assert_eq!(read_bars(&(f(0, 0, 719, 74, 501).repeat(3)), 720, 576, true), Some([0, 76, 720, 424]));
    }
}
