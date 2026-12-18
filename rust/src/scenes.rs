//! oncemore.scenes: the settings of a scene search (a sensitivity or a
//! threshold, and the least gap), the ffmpeg command it runs, and the cuts
//! read from ffmpeg's showinfo lines. ffmpeg itself is the caller's: it is
//! given the command and answers with its exit status and stderr.

use crate::chapterfile::splitlines;
use crate::errors::{oncemore, value_error, PyErr, Result};
use crate::json::Json;
use crate::{py, unicode};

const THRESHOLD: (f64, f64) = (0.05, 0.95);
const MIN_GAP: f64 = 1.0;

fn sensitivity(name: &str) -> Option<f64> {
    match name {
        "low" => Some(0.5),
        "medium" => Some(0.35),
        "high" => Some(0.2),
        _ => None,
    }
}

/// settings(sensitivity, threshold, min_gap): (threshold, min_gap), checked.
pub fn settings(sens: &Json, threshold: &Json, min_gap: &Json) -> Result<(f64, f64)> {
    let threshold = match threshold {
        Json::Null => match sens {
            // (a list or a dict is not a name: said, not TypeError; §411)
            Json::Str(s) if sensitivity(s).is_some() => Json::Float(sensitivity(s).unwrap()),
            other => {
                return oncemore(
                    "OncemoreError",
                    format!("sensitivity {} is not low, medium or high", other.repr()),
                    vec![],
                )
            }
        },
        t => t.clone(),
    };
    let number = |v: &Json| -> Result<f64> {
        match py::float_call(v) {
            // (OverflowError: an int too large for a float, such as 10**400; §411)
            Err(e) if e.kind == "TypeError" || e.kind == "ValueError" || e.kind == "OverflowError" => {
                oncemore("OncemoreError", "the threshold and the gap are numbers", vec![])
            }
            r => r,
        }
    };
    let threshold = number(&threshold)?;
    let min_gap = number(min_gap)?;
    if !(THRESHOLD.0 <= threshold && threshold <= THRESHOLD.1) {
        return oncemore(
            "OncemoreError",
            format!("threshold {} is not from 0.05 to 0.95", py::g_any(threshold)),
            vec![("hint", Json::str("Lower finds smaller changes (high is 0.2, low 0.5)."))],
        );
    }
    if !(MIN_GAP <= min_gap && min_gap < f64::INFINITY) {
        return oncemore(
            "OncemoreError",
            format!("the least gap {} s is not a number of seconds from 1", py::g_any(min_gap)),
            vec![],
        );
    }
    Ok((threshold, min_gap))
}

/// tools.tail(text, 25): the last 25 lines of the text, stripped.
pub fn tail(text: &str, lines: usize) -> String {
    let parts = splitlines(unicode::strip(text));
    parts[parts.len().saturating_sub(lines)..].join("\n")
}

/// The time of `pts_time:\s*([0-9]+(?:\.[0-9]+)?)`'s first match in a line.
fn pts_time(line: &str) -> Option<String> {
    let mut from = 0;
    while let Some(i) = line[from..].find("pts_time:") {
        let at = from + i + "pts_time:".len();
        let rest: Vec<char> = line[at..].chars().collect();
        let mut j = 0;
        while j < rest.len() && unicode::space(rest[j]) {
            j += 1;
        }
        let digits = |k: usize| rest[k..].iter().take_while(|c| c.is_ascii_digit()).count();
        let n = digits(j);
        if n > 0 {
            let mut end = j + n;
            if end < rest.len() && rest[end] == '.' {
                let m = digits(end + 1);
                if m > 0 {
                    end += 1 + m;
                }
            }
            return Some(rest[j..end].iter().collect());
        }
        from = at;
    }
    None
}

/// detect(path, threshold, min_gap, start, end): the cuts ffmpeg's answer
/// (`ffmpeg(cmd)` -> (exit status, stderr)) names, at least `min_gap`
/// apart and from the start.
pub fn detect(
    path: &str,
    threshold: f64,
    min_gap: f64,
    start: f64,
    end: Option<f64>,
    ffmpeg: &mut dyn FnMut(&[String]) -> (i64, String),
) -> Result<Vec<f64>> {
    if !(0.0 < threshold && threshold < 1.0) {
        return value_error("the scene threshold is between 0 and 1");
    }
    let mut cmd: Vec<String> = ["ffmpeg", "-hide_banner", "-nostdin"].iter().map(|s| s.to_string()).collect();
    if start != 0.0 {
        cmd.push("-ss".into());
        cmd.push(py::fixed(start, 3));
    }
    if let Some(end) = end {
        cmd.push("-t".into());
        cmd.push(py::fixed(py::max2(0.0, end - start), 3));
    }
    cmd.push("-i".into());
    cmd.push(path.into());
    for a in ["-an", "-sn", "-dn", "-vf"] {
        cmd.push(a.into());
    }
    cmd.push(format!("scale=320:-2,select='gt(scene\\,{})',showinfo", py::fixed(threshold, 3)));
    for a in ["-f", "null", "-"] {
        cmd.push(a.into());
    }
    let (rc, stderr) = ffmpeg(&cmd);
    if rc != 0 {
        return oncemore(
            "OncemoreError",
            format!("cannot read {path} for scene changes"),
            vec![("details", Json::Obj(vec![("output".into(), Json::Str(tail(&stderr, 25)))]))],
        );
    }
    let mut out = vec![];
    let mut last = start;
    for line in splitlines(&stderr) {
        if !line.contains("Parsed_showinfo") {
            continue;
        }
        let Some(m) = pts_time(&line) else { continue };
        let t = m.parse::<f64>().map_err(|_| PyErr { kind: "ValueError".into(), message: m.clone() })? + start;
        if t - last >= min_gap {
            out.push(py::round_to(t, 3));
            last = t;
        }
    }
    Ok(out)
}
