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
