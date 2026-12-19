//! oncemore.captions: closed captions on a DVD (DECISIONS §107). All of the
//! work is dvdcc's, a vendored library of its own repository: what is
//! oncemore's is which of dvdcc's readers a file goes to (.scc, or
//! subtitles sent as pop-on captions) and dvdcc's CaptionError said as a
//! ProjectError. dvdcc itself is the `Dvdcc` given (its crate is vendored
//! apart; DECISIONS §413).

use crate::errors::{oncemore, Result};
use crate::json::Json;
use crate::unicode;

/// dvdcc's calls captions makes: captions.load, subtitles.load_subtitles,
/// subtitles.shifted, captions.from_cues and captions.inject_file. A
/// CaptionError is an Err of kind "CaptionError".
pub trait Dvdcc {
    fn load_scc(&mut self, path: &str, offset: &Json, position: &Json, standard: &Json) -> Result<Json>;
    fn load_subtitles(&mut self, path: &str, standard: &Json) -> Result<Json>;
    fn shifted(&mut self, cues: Json, offset: &Json) -> Result<Json>;
    fn from_cues(&mut self, cues: Json, position: &Json) -> Result<Json>;
    fn inject_file(&mut self, path: &str, schedule: &Json) -> Result<Json>;
}

fn lower(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        unicode::push_lower(c, &mut out);
    }
    out
}

/// load(path, offset, position, standard): (schedule, notes)
pub fn load(cc: &mut dyn Dvdcc, path: &str, offset: &Json, position: &Json, standard: &Json) -> Result<Json> {
    let r = (|| {
        if lower(path).ends_with(".scc") {
            return cc.load_scc(path, offset, position, standard);
        }
        let cues = cc.load_subtitles(path, standard)?;
        let cues = cc.shifted(cues, offset)?;
        cc.from_cues(cues, position)
    })();
    match r {
        Err(e) if e.kind == "CaptionError" => oncemore("ProjectError", e.message, vec![]),
        other => other,
    }
}

/// inject_file(path, schedule)
pub fn inject_file(cc: &mut dyn Dvdcc, path: &str, schedule: &Json) -> Result<Json> {
    cc.inject_file(path, schedule)
}

// -- the dvdcc crate (rust/vendor/dvdcc, DECISIONS §415, §423) ----------------------------

/// dvdcc itself: the vendored crate answers each call, as the vendored
/// package does for the Python. A schedule is JSON as the trait passes it,
/// `[[frame, a, b], ...]` in frame order; the cues between load_subtitles,
/// shifted and from_cues stay the crate's own (`{"$cues": n}` names them).
#[derive(Default)]
pub struct Crate {
    cues: Vec<Vec<dvdcc::subtitles::Cue>>,
}

/// dvdcc's error as Python raises it: CaptionError, ValueError, an OSError
/// of its kind ("[Errno n] reason: 'file'"), or what it lets through.
pub fn dvdcc_error(e: dvdcc::Error) -> crate::errors::PyErr {
    use crate::py::repr_str;
    let (kind, message) = match e {
        dvdcc::Error::Caption(m) => ("CaptionError".to_string(), m),
        dvdcc::Error::Value(m) => ("ValueError".to_string(), m),
        dvdcc::Error::Os { filename, strerror } => {
            let reason = strerror.unwrap_or_else(|| "None".into());
            let (kind, errno) = match reason.as_str() {
                "No such file or directory" => ("FileNotFoundError", Some(2)),
                "Permission denied" => ("PermissionError", Some(13)),
                "Is a directory" => ("IsADirectoryError", Some(21)),
                "Not a directory" => ("NotADirectoryError", Some(20)),
                _ => ("OSError", None),
            };
            let message = match (errno, filename) {
                (Some(n), Some(f)) => format!("[Errno {n}] {reason}: {}", repr_str(&f)),
                (_, f) => format!("{}: {reason}", f.unwrap_or_else(|| "None".into())),
            };
            (kind.to_string(), message)
        }
        dvdcc::Error::Uncaught { kind, message } => (kind.to_string(), message),
    };
    crate::errors::PyErr { kind, message }
}

fn cc<T>(r: dvdcc::Result<T>) -> Result<T> {
    r.map_err(dvdcc_error)
}

fn position(v: &Json) -> dvdcc::subtitles::Position {
    if v.as_str() == Some("top") {
        dvdcc::subtitles::Position::Top
    } else {
        dvdcc::subtitles::Position::Bottom
    }
}

fn seconds(v: &Json) -> f64 {
    match v {
        Json::Int(i) => *i as f64,
        Json::Float(f) => *f,
        Json::Bool(b) => *b as i64 as f64,
        _ => 0.0,
    }
}

/// A schedule as JSON: [[frame, a, b], ...] by frame.
pub fn schedule_json(s: &dvdcc::captions::Schedule) -> Json {
    let mut frames: Vec<_> = s.frames.iter().collect();
    frames.sort();
    Json::Arr(
        frames
            .into_iter()
            .map(|(f, (a, b))| Json::Arr(vec![Json::Int(*f), Json::Int(*a as i64), Json::Int(*b as i64)]))
            .collect(),
    )
}

/// ... and back.
pub fn schedule_of(v: &Json) -> dvdcc::captions::Schedule {
    let mut s = dvdcc::captions::Schedule::new();
    for x in v.as_arr().map(|a| a.as_slice()).unwrap_or(&[]) {
        if let Some([f, a, b]) = x.as_arr().map(|a| a.as_slice()) {
            s.frames.insert(f.f() as i64, (a.f() as u32, b.f() as u32));
        }
    }
    s
}

fn loaded((s, notes): (dvdcc::captions::Schedule, Vec<String>)) -> Json {
    Json::Arr(vec![schedule_json(&s), Json::Arr(notes.into_iter().map(Json::Str).collect())])
}

impl Crate {
    fn keep(&mut self, cues: Vec<dvdcc::subtitles::Cue>) -> Json {
        self.cues.push(cues);
        Json::Obj(vec![("$cues".into(), Json::Int(self.cues.len() as i64 - 1))])
    }

    fn take(&mut self, v: &Json) -> Vec<dvdcc::subtitles::Cue> {
        let k = v.get("$cues").map_or(usize::MAX, |n| n.f() as usize);
        self.cues.get(k).cloned().unwrap_or_default()
    }
}

impl Dvdcc for Crate {
    fn load_scc(&mut self, path: &str, offset: &Json, pos: &Json, standard: &Json) -> Result<Json> {
        let standard = standard.as_str().unwrap_or("NTSC");
        cc(dvdcc::captions::load(path, seconds(offset), position(pos), standard)).map(loaded)
    }
    fn load_subtitles(&mut self, path: &str, standard: &Json) -> Result<Json> {
        let cues = cc(dvdcc::subtitles::load_subtitles(path, standard.as_str().unwrap_or("NTSC")))?;
        Ok(self.keep(cues))
    }
    fn shifted(&mut self, cues: Json, offset: &Json) -> Result<Json> {
        let cues = self.take(&cues);
        Ok(self.keep(dvdcc::subtitles::shifted(cues, seconds(offset))))
    }
    fn from_cues(&mut self, cues: Json, pos: &Json) -> Result<Json> {
        let cues = self.take(&cues);
        cc(dvdcc::captions::from_cues(&cues, position(pos))).map(loaded)
    }
    fn inject_file(&mut self, path: &str, schedule: &Json) -> Result<Json> {
        cc(dvdcc::captions::inject_file(path, &schedule_of(schedule))).map(Json::Int)
    }
}
