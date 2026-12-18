//! oncemore.captions: the time of a cue as its notes write it. Reading
//! .scc files and subtitles as captions and writing them into the video
//! (`load`, `inject_file`) are dvdcc's, a vendored library of its own
//! repository, and are not ported.

use crate::errors::{raise, Result};
use crate::json::Json;
use crate::py;

/// captions._clock(t): "HH:MM:SS.mmm" of round(t * 1000) milliseconds,
/// with Python's floor division (a negative time counts back from -1 h).
pub fn clock(t: f64) -> Result<String> {
    let ms = match py::round(t * 1000.0)? {
        Json::Int(i) => i as i128,
        Json::Big(s) => match s.parse::<i128>() {
            Ok(v) => v,
            Err(_) => return raise("OverflowError", "the time is too large for this port"),
        },
        _ => unreachable!(),
    };
    let h = ms.div_euclid(3_600_000);
    let m = ms.div_euclid(60_000).rem_euclid(60);
    let s = ms.div_euclid(1000).rem_euclid(60);
    let f = ms.rem_euclid(1000);
    Ok(format!("{h:02}:{m:02}:{s:02}.{f:03}"))
}
