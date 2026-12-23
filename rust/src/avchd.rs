//! oncemore.avchd: AVCHD on a memory card. The picture's cap (24 Mbit/s
//! in all, with a margin, less the loudest title's sound), what an AVCHD
//! output refuses, the 8.3 names of a BDMV folder's files, and the folder
//! laid out under PRIVATE/AVCHD/BDMV with them.

use crate::errors::{raise, Result};
use crate::json::Json;
use crate::model::{Project, Title};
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

// -- AVCHD 2.0: 1080 at 50 or 59.94 full pictures a second (2.0) -----------------------

/// What an AVCHD stream may be in all with such a title in it
pub const PROGRESSIVE_BPS: i64 = 28_000_000;

/// The most such a title's picture may take beside its own sound
pub fn progressive_cap(t: &Title) -> i64 {
    (PROGRESSIVE_BPS as f64 * MARGIN - t.audio_bps().f()) as i64
}

/// The rate of the picture of a file that may go on as it is as one of those: its picture, its sound and a twentieth
/// for the stream around them
pub fn progressive_copy(t: &Title) -> f64 {
    PROGRESSIVE_BPS as f64 / 1.05 - t.audio_bps().f()
}

/// The most any title's picture may take: what the disc is planned with
pub fn most(p: &Project) -> Result<Json> {
    let usual = video_cap(p)?;
    let top = p.titles.iter().filter(|t| t.bd_video.is_some()).filter_map(|t| t.bd_max_bps).max();
    Ok(match top {
        Some(m) if p.titles.iter().all(|t| t.bd_video.is_some()) || m as f64 > usual.f() => Json::Int(m),
        _ => usual,
    })
}

fn issue(path: String, message: String) -> Json {
    Json::Obj(vec![("path".into(), Json::Str(path)), ("message".into(), Json::Str(message))])
}

/// A progressive title: its own rate is judged, not the loudest title's sound
fn progressive_issue(at: &str, t: &Title, copied: Option<&Json>) -> Option<Json> {
    let sound = t.audio_bps().f();
    if let Some(rate) = copied {
        // (a camera's own file fills the 28 Mbit/s: its picture, its sound and
        // a twentieth for the stream around them)
        let all = (rate.f() + sound) * 1.05;
        if all > PROGRESSIVE_BPS as f64 {
            let rate = py::fixed(all / 1e6, 1);
            return Some(Json::Obj(vec![
                ("path".into(), Json::Str(format!("{at}.transcode"))),
                (
                    "message".into(),
                    Json::Str(format!("title '{}': as it is it takes {rate} Mbit/s with its sound; AVCHD allows 28", t.id)),
                ),
                ("code".into(), Json::str("avchd_copy_fast")),
                (
                    "params".into(),
                    Json::Obj(vec![("title".into(), Json::str(&t.id)), ("rate".into(), Json::Str(rate))]),
                ),
            ]));
        }
    } else if progressive_cap(t) < MIN_VIDEO_BPS {
        return Some(issue(
            at.to_string(),
            format!(
                "the sound leaves {} Mbit/s for the picture (AVCHD's 28 Mbit/s in all)",
                py::fixed((progressive_cap(t) as f64).max(0.0) / 1e6, 1)
            ),
        ));
    }
    None
}

/// issues(project, copied): DTS sound, a picture used as it is above the
/// cap ({title id: its bps}), and a cap below MIN_VIDEO_BPS.
pub fn issues(p: &Project, copied: &[(String, Json)]) -> Result<Json> {
    let cap = video_cap(p)?;
    let capf = cap_f(&cap);
    let mut out = vec![];
    for (i, t) in p.titles.iter().enumerate() {
        let at = format!("titles[{i}]");
        if t.audio_codec == Json::str("dts") {
            out.push(issue(format!("{at}.audio.codec"), "AVCHD sound is AC-3 or LPCM, not DTS".into()));
        }
        let own = copied.iter().rev().find(|(k, _)| *k == t.id);
        if t.bd_video.is_some() {
            out.extend(progressive_issue(&at, t, own.map(|(_, r)| r)));
            continue;
        }
        if let Some((_, rate)) = own {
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
    if capf < MIN_VIDEO_BPS as f64 && p.titles.iter().any(|t| t.bd_video.is_none()) {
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
