//! The markers of an editing program's timeline, from its EDL (DECISIONS §572): DaVinci Resolve writes each as an event of
//! one frame with a line of its colour, its name and its length under it. An EDL has timecodes and no frame rate, and does
//! not say where the video begins: that is asked of the video, or of the person.

use crate::errors::{oncemore, Result};
use crate::json::Json;
use crate::{subtitles, unicode};

#[derive(Clone, Debug, PartialEq)]
pub struct Mark {
    pub at: Timecode,
    pub color: String,
    pub name: String,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Timecode {
    pub h: i64,
    pub m: i64,
    pub s: i64,
    pub f: i64,
    pub drop: bool,
}

impl Timecode {
    pub fn read(text: &str) -> Option<Timecode> {
        let (h, s1, m, s2, s, s3, f) = subtitles::timecode(unicode::strip(text))?;
        let n = |d: &[char]| d.iter().fold(0, |a, &c| a * 10 + unicode::decimal(c).unwrap_or(0) as i64);
        let t = Timecode { h: n(&h), m: n(&m), s: n(&s), f: n(&f), drop: [s1, s2, s3].contains(&';') };
        (s3 != ',' && s3 != '.' && t.h < 24 && t.m < 60 && t.s < 60 && t.f < 120).then_some(t)
    }

    pub fn text(&self) -> String {
        format!("{:02}:{:02}:{:02}{}{:02}", self.h, self.m, self.s, if self.drop { ';' } else { ':' }, self.f)
    }

    /// Seconds from midnight, at `base` frames a second as the timecode counts them
    fn seconds(&self, base: i64, exact: f64) -> f64 {
        let minutes = self.h * 60 + self.m;
        let left_out = if self.drop { base / 30 * 2 * (minutes - minutes / 10) } else { 0 };
        ((minutes * 60 + self.s) * base + self.f - left_out) as f64 / exact
    }
}

/// The timecode a line of an event begins at on the timeline (the third of its four), None for another line
fn event(line: &str) -> Option<Timecode> {
    let w: Vec<&str> = line.split_whitespace().collect();
    if w.len() < 7 || !w[0].chars().all(|c| c.is_ascii_digit()) {
        return None;
    }
    let t: Option<Vec<Timecode>> = w[w.len() - 4..].iter().map(|x| Timecode::read(x)).collect();
    t.map(|t| t[2])
}

/// Is this text an EDL?
pub fn is(text: &str) -> bool {
    text.lines().any(|l| event(l).is_some())
}

/// Its markers, in the timeline's order
pub fn marks(text: &str) -> Result<Vec<Mark>> {
    let mut out: Vec<Mark> = vec![];
    let mut at = None;
    for line in text.lines() {
        if let Some(t) = event(line) {
            at = Some(t);
        } else if let (Some(t), Some(rest)) = (at, line.trim_start().strip_prefix('|')) {
            // (a name may have a | of its own: it ends at the length, which comes last)
            let Some((before, after)) = rest.split_once("|M:").or_else(|| rest.strip_prefix("M:").map(|r| ("", r))) else { continue };
            let name = after.rsplit_once("|D:").map_or(after, |(n, _)| n).trim();
            let color = before.trim().strip_prefix("C:").unwrap_or("").trim();
            out.push(Mark { at: t, color: color.strip_prefix("ResolveColor").unwrap_or(color).to_string(), name: name.to_string() });
            at = None;
        }
    }
    if out.is_empty() {
        return oncemore("OncemoreError", "the EDL has no markers: export the timeline's markers", vec![("code", Json::str("edl_no_markers"))]);
    }
    Ok(out)
}

/// The frames a second the timecodes count, and as they pass. `video`: the video's own, taken unless the frames say another.
fn rate(marks: &[Mark], start: Option<Timecode>, video: f64) -> (i64, f64) {
    let all = || marks.iter().map(|m| m.at).chain(start);
    let (top, drop) = (all().map(|t| t.f).max().unwrap_or(0), all().any(|t| t.drop));
    let near = video.round() as i64;
    let base = if drop {
        if near == 60 || top >= 30 { 60 } else { 30 }
    } else {
        [near, 24, 25, 30, 48, 50, 60, 120].into_iter().find(|&b| b > top && b >= 24).unwrap_or(120)
    };
    let slow = drop || (video - near as f64).abs() > 0.005 && base % 25 != 0;
    (base, if slow { base as f64 * 1000.0 / 1001.0 } else { base as f64 })
}

pub struct Placed {
    pub start: Timecode,
    /// Where the start is from: "given", "video", "hour" (the whole hour a timeline begins at) or "first" (the first marker)
    pub from: &'static str,
    /// Each marker's seconds from the video's beginning; below 0: before it
    pub times: Vec<f64>,
}

/// Each marker from the video's beginning. `length`: the title's, 0 when it is not known.
pub fn place(marks: &[Mark], given: Option<Timecode>, own: Option<Timecode>, video: f64, length: f64) -> Placed {
    let from = |start: Timecode| -> Vec<f64> {
        let (base, exact) = rate(marks, Some(start), video);
        let zero = start.seconds(base, exact);
        let day = Timecode { h: 24, m: 0, s: 0, f: 0, drop: start.drop }.seconds(base, exact);
        marks
            .iter()
            .map(|m| {
                let t = m.at.seconds(base, exact) - zero;
                let t = if t < -43200.0 { t + day } else { t }; // (past midnight)
                if t.abs() < 1e-6 { 0.0 } else { t }
            })
            .collect()
    };
    if let Some(start) = given {
        return Placed { start, from: "given", times: from(start) };
    }
    if let Some(start) = own {
        let times = from(start);
        // (a video that kept its camera's timecode, not the timeline's: not one marker falls in it)
        if length <= 0.0 || times.iter().any(|&t| t >= 0.0 && t < length) {
            return Placed { start, from: "video", times };
        }
    }
    let first = marks[0].at;
    let hour = Timecode { m: 0, s: 0, f: 0, ..first };
    let times = from(hour);
    if length > 0.0 && times.iter().all(|&t| t >= 0.0 && t < length) {
        return Placed { start: hour, from: "hour", times };
    }
    Placed { start: first, from: "first", times: from(first) }
}

/// "30000/1001", as a probe has a rate; 0 when it has none
pub fn fraction(rate: Option<&Json>) -> f64 {
    let Some(Json::Str(s)) = rate else { return rate.map_or(0.0, |r| if matches!(r, Json::Int(_) | Json::Float(_)) { r.f() } else { 0.0 }) };
    let (n, d) = s.split_once('/').unwrap_or((s, "1"));
    match (n.parse::<f64>(), d.parse::<f64>()) {
        (Ok(n), Ok(d)) if d > 0.0 => n / d,
        _ => 0.0,
    }
}

/// The timecode the video begins with, as its file has it
pub fn of_video(ffprobe: &str, path: &str) -> Option<Timecode> {
    let out = std::process::Command::new(ffprobe)
        .args(["-v", "error", "-show_entries", "stream_tags=timecode:format_tags=timecode", "-of", "default=nw=1:nk=1", path])
        .stdin(std::process::Stdio::null())
        .output()
        .ok()?;
    String::from_utf8_lossy(&out.stdout).lines().find_map(Timecode::read)
}

/// A video's first timecode, frames a second and length, asked of ffprobe alone; None and 0 where it does not say
pub fn file(path: &str) -> (Option<Timecode>, f64, f64) {
    let Some(tool) = crate::gui::sys::find("ffprobe") else { return (None, 0.0, 0.0) };
    let out = std::process::Command::new(&tool)
        .args(["-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate:format=duration", "-of", "default=nw=1", path])
        .stdin(std::process::Stdio::null())
        .output();
    let said = out.map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default();
    let of = |key: &str| said.lines().find_map(|l| l.strip_prefix(key)).map_or(0.0, |v| fraction(Some(&Json::str(v))));
    (of_video(&tool, path), of("r_frame_rate="), of("duration="))
}

#[cfg(test)]
mod tests {
    use super::*;

    const EDL: &str = "TITLE: SHOW\nFCM: DROP FRAME\n\n001  001      V     C        14:03:20;12 14:03:20;13 14:03:20;12 14:03:20;13  \n |C:ResolveColorBlue |M:Opening |D:1\n\n002  001      V     C        14:10:00;04 14:10:00;05 14:10:00;04 14:10:00;05  \n |C:ResolveColorRed |M:A | B |D:56\n\n003  001      V     C        14:10:01;58 14:10:01;59 14:10:01;58 14:10:01;59  \n |C:ResolveColorRed |M: |D:1\n";

    #[test]
    fn what_resolve_writes() {
        let m = marks(EDL).unwrap();
        let said: Vec<_> = m.iter().map(|m| (m.color.as_str(), m.name.as_str())).collect();
        assert_eq!(said, [("Blue", "Opening"), ("Red", "A | B"), ("Red", "")]);
        let p = place(&m, None, Timecode::read("14:00:00;00"), 60000.0 / 1001.0, 600.0);
        // (counted frame by frame: four numbers left out at each minute but the tenth)
        let frames = |n: i64| n as f64 * 1001.0 / 60000.0;
        for (t, n) in p.times.iter().zip([200 * 60 + 12 - 12, 600 * 60 + 4 - 36, 601 * 60 + 58 - 36]) {
            assert!((t - frames(n)).abs() < 1e-6, "{t} {n}");
        }
        // the same timecodes over a video of half the frames
        assert_eq!(place(&m, None, Timecode::read("14:00:00;00"), 30000.0 / 1001.0, 0.0).times, p.times);
    }

    #[test]
    fn where_the_video_begins() {
        let m = marks(EDL).unwrap();
        assert_eq!(place(&m, None, None, 59.94, 900.0).from, "hour");
        let p = place(&m, None, None, 59.94, 300.0);
        assert_eq!((p.from, p.times[0], p.start.text().as_str()), ("first", 0.0, "14:03:20;12"));
        let late = marks(&EDL.replace("14:10:0", "00:01:0")).unwrap();
        let p = place(&late[1..], Timecode::read("23:59:00;00"), None, 59.94, 0.0);
        assert!(p.times[0] > 119.0 && p.times[0] < 121.0, "{:?}", p.times);
    }

    #[test]
    fn frames_that_are_not_left_out() {
        let text = EDL.replace(';', ":").replace(":58 ", ":20 ").replace(":59 ", ":21 ");
        let m = marks(&text).unwrap();
        let at = |video: f64| place(&m, Timecode::read("14:03:19:12"), None, video, 0.0).times[0];
        assert!((at(25.0) - 1.0).abs() < 1e-9 && (at(24000.0 / 1001.0) - 1.001).abs() < 1e-9);
    }

    #[test]
    fn an_edl_of_cuts_alone() {
        let cuts = "TITLE: X\n001  AX       V     C        00:00:00:00 00:00:05:00 01:00:00:00 01:00:05:00\n* FROM CLIP NAME: a.mov\n";
        assert!(is(cuts) && marks(cuts).is_err());
        assert!(!is("00:00:01.000 A\n") && !is("CHAPTER01=00:00:00.000\n"));
    }
}
