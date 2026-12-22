//! oncemore.soundlevels: how loud a file's sound is, as ffmpeg's ebur128
//! says it (§480): the command, and the three values of its summary. ffmpeg
//! itself is the caller's, as for `scenes`.

use crate::chapterfile::splitlines;
use crate::json::Json;
use crate::{py, unicode};

const KEYS: [(&str, &str, &str); 3] = [("loudness", "I:", "LUFS"), ("range", "LRA:", "LU"), ("peak", "Peak:", "dBFS")];
/// R128's absolute gate: nothing at all was louder
const SILENCE: f64 = -70.0;

/// command(path, stream), after the program's name
pub fn command(path: &str, stream: i64) -> Vec<String> {
    let map = format!("0:a:{stream}");
    ["-hide_banner", "-nostdin", "-i", path, "-map", &map, "-vn", "-sn", "-dn", "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"]
        .iter()
        .map(|x| x.to_string())
        .collect()
}

/// `^\s+<name>\s+(\S+) <unit>\s*$`: the word between them
fn value<'a>(line: &'a str, name: &str, unit: &str) -> Option<&'a str> {
    let rest = line.trim_start_matches(unicode::space);
    if rest.len() == line.len() {
        return None;
    }
    let rest = rest.strip_prefix(name)?;
    let word = rest.trim_start_matches(unicode::space);
    if word.len() == rest.len() {
        return None;
    }
    let end = word.find(unicode::space)?;
    let after = word[end..].strip_prefix(' ')?.strip_prefix(unit)?;
    after.chars().all(unicode::space).then_some(&word[..end])
}

/// read(text): {"loudness", "range", "peak"} of the last summary
pub fn read(text: &str) -> Json {
    let mut out = [None; 3];
    if let Some(at) = text.rfind("Summary:") {
        for line in splitlines(&text[at..]) {
            for (k, (_, name, unit)) in KEYS.iter().enumerate() {
                if let Some(v) = value(&line, name, unit).and_then(|w| py::float_call(&Json::str(w)).ok()) {
                    out[k] = (v.abs() < 1e6).then_some(v);
                }
            }
        }
    }
    if out[0].is_none_or(|v| v <= SILENCE) {
        out = [None; 3];
    }
    Json::Obj(KEYS.iter().zip(out).map(|((key, _, _), v)| (key.to_string(), v.map_or(Json::Null, Json::Float))).collect())
}
