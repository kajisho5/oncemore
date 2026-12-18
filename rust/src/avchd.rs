//! oncemore.avchd: AVCHD on a memory card. The picture's cap (24 Mbit/s
//! in all, with a margin, less the loudest title's sound), what an AVCHD
//! output refuses, the 8.3 names of a BDMV folder's files, and the folder
//! laid out under PRIVATE/AVCHD/BDMV with them.

use crate::errors::{raise, Result};
use crate::json::Json;
use crate::model::Project;
use crate::py::{self, Num};
use crate::pyos;
use crate::pypath::{join, relpath, splitext};

const SYSTEM_BPS: f64 = 24_000_000.0;
const MARGIN: f64 = 0.9;
const FAT32_MAX: i64 = 4 * (1 << 30) - 1;
const MIN_VIDEO_BPS: i64 = 4_000_000;

/// video_cap(project): int(SYSTEM_BPS * MARGIN - the loudest title's sound).
pub fn video_cap(p: &Project) -> Result<Json> {
    let mut audio: Option<Num> = None;
    for t in &p.titles {
        let v = match Num::from_json(&t.audio_bps()) {
            Some(n) => n,
            None => return raise("TypeError", "the sound's rate is not a number"),
        };
        audio = Some(match audio {
            None => v,
            Some(a) if py::num_cmp(v, a) == Some(std::cmp::Ordering::Greater) => v,
            Some(a) => a,
        });
    }
    let audio = match audio {
        None => 0.0,
        Some(n) => py::to_float(&n.json())?,
    };
    py::float_to_int(SYSTEM_BPS * MARGIN - audio)
}

fn cap_f(cap: &Json) -> f64 {
    cap.f()
}

/// issues(project, copied): DTS sound, a picture used as it is above the
/// cap ({title id: its bps}), and a cap below MIN_VIDEO_BPS.
pub fn issues(p: &Project, copied: &[(String, Json)]) -> Result<Json> {
    let cap = video_cap(p)?;
    let capf = cap_f(&cap);
    let mut out = vec![];
    let issue = |path: String, message: String| {
        Json::Obj(vec![("path".into(), Json::Str(path)), ("message".into(), Json::Str(message))])
    };
    for (i, t) in p.titles.iter().enumerate() {
        let at = format!("titles[{i}]");
        if t.audio_codec == Json::str("dts") {
            out.push(issue(format!("{at}.audio.codec"), "AVCHD sound is AC-3 or LPCM, not DTS".into()));
        }
        if let Some((_, rate)) = copied.iter().rev().find(|(k, _)| *k == t.id) {
            if rate.f() > capf {
                out.push(issue(
                    format!("{at}.transcode"),
                    format!(
                        "the picture is used as it is at {} Mbit/s; AVCHD allows {} with this sound",
                        py::fixed(rate.f() / 1e6, 1),
                        py::fixed(capf / 1e6, 1)
                    ),
                ));
            }
        }
    }
    if capf < MIN_VIDEO_BPS as f64 {
        out.push(issue(
            "titles".into(),
            format!(
                "the sound leaves {} Mbit/s for the picture (AVCHD's 24 Mbit/s in all)",
                py::fixed(py::max2(0.0, capf) / 1e6, 1)
            ),
        ));
    }
    Ok(Json::Arr(out))
}

const TOP: [(&str, &str); 2] = [("index.bdmv", "INDEX.BDM"), ("MovieObject.bdmv", "MOVIEOBJ.BDM")];
const FOLDERS: [&str; 3] = ["PLAYLIST", "CLIPINF", "STREAM"];

fn ext_of(ext: &str) -> Option<&'static str> {
    match ext {
        ".mpls" => Some(".MPL"),
        ".clpi" => Some(".CPI"),
        ".m2ts" => Some(".MTS"),
        _ => None,
    }
}

fn lower(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        crate::unicode::push_lower(c, &mut out);
    }
    out
}

fn upper(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        crate::unicode::push_upper(c, &mut out);
    }
    out
}

/// name_of(name): a BDMV file's AVCHD (8.3) name (KeyError for an
/// extension AVCHD has no name for).
pub fn name_of(name: &str) -> Result<String> {
    if let Some((_, n)) = TOP.iter().find(|(k, _)| *k == name) {
        return Ok(n.to_string());
    }
    let (base, ext) = splitext(name);
    let low = lower(&ext);
    match ext_of(&low) {
        Some(e) => Ok(upper(&base) + e),
        None => raise("KeyError", py::repr_str(&low)),
    }
}

/// lay_out(bdmv, out_dir): the files moved to out_dir/PRIVATE/AVCHD/BDMV
/// with their AVCHD names: (that folder, its bytes, the clips over FAT32's
/// largest file).
pub fn lay_out(bdmv: &str, out_dir: &str) -> Result<(String, i64, Vec<String>)> {
    let dest = join(out_dir, "PRIVATE/AVCHD/BDMV");
    if pyos::isdir(&dest) {
        pyos::rmtree(&dest);
    }
    let mut big = vec![];
    for sub in ["", "BACKUP"] {
        pyos::makedirs(&join(&dest, sub), true)?;
        for (name, _) in TOP {
            let src = join(&join(bdmv, sub), name);
            if pyos::isfile(&src) {
                pyos::replace(&src, &join(&join(&dest, sub), &name_of(name)?))?;
            }
        }
        for folder in FOLDERS {
            let src_dir = join(&join(bdmv, sub), folder);
            if !pyos::isdir(&src_dir) {
                continue;
            }
            pyos::makedirs(&join(&join(&dest, sub), folder), true)?;
            for name in pyos::listdir(&src_dir)? {
                if ext_of(&lower(&splitext(&name).1)).is_none() {
                    continue;
                }
                let to = join(&join(&join(&dest, sub), folder), &name_of(&name)?);
                pyos::replace(&join(&src_dir, &name), &to)?;
                if pyos::getsize(&to)? > FAT32_MAX {
                    big.push(relpath(&to, out_dir));
                }
            }
        }
    }
    let mut total = 0;
    for f in pyos::walk_files(&dest) {
        total += pyos::getsize(&f)?;
    }
    Ok((dest, total, big))
}
