//! "Look at every picture": each title decoded from its first to its last picture.

use super::dvdnav::Area;
use super::files::{Files, Kind};
use super::judge::Judged;
use super::words::{say, Weight, Where};
use crate::errors::Result;
use crate::tools::{self, RunOpts, Tools};

/// The bytes of a list of files on the disc from one to another, as an address ffmpeg opens.
fn address(files: &Files, path: &str, names: &[(String, u64)], from: u64, to: u64) -> Option<String> {
    let mut out = vec![];
    let mut before = 0u64;
    for (name, size) in names {
        let (a, b) = (from.max(before), to.min(before + size));
        if a < b {
            let (a, b) = (a - before, b - before);
            match files.local(name) {
                Some(p) => out.push(format!("subfile,,start,{a},end,{b},,:{}", p.to_string_lossy())),
                None => {
                    let e = files.extents(name).ok()??;
                    let first = e.first()?.at?;
                    if e.windows(2).any(|w| w[0].at.map(|x| x + w[0].bytes) != w[1].at) {
                        return None;
                    }
                    out.push(format!("subfile,,start,{},end,{},,:{path}", first + a, first + b));
                }
            }
        }
        before += size;
    }
    match out.len() {
        0 => None,
        1 => out.pop(),
        _ => Some(format!("concat:{}", out.join("|"))),
    }
}

/// The words of a decoder among ffmpeg's: they alone speak of damage in a picture.
fn damage(text: &str) -> Option<&str> {
    text.lines().find(|l| ["[mpeg2video @", "[h264 @", "[hevc @", "[vc1 @"].iter().any(|k| l.starts_with(k)))
}

pub fn look(t: &mut Tools, files: &Files, path: &str, kind: Kind, j: &mut Judged, go_on: &mut dyn FnMut(f64) -> Result<()>) -> Result<()> {
    // (what to decode: name, place in the project, address, form)
    let mut list = vec![];
    if kind == Kind::Dvd {
        let nav = super::dvdnav::read(files)?;
        for (k, shown) in j.titles.iter().enumerate() {
            let at = Where { title: shown.id.clone(), ..Default::default() };
            let film = super::judge::film_of(&nav, k);
            let address = film.filter(|_| shown.angles < 2).and_then(|(set, first, last)| {
                let v = super::dvdnav::vob(files, Area::Titles(set)).ok()??;
                let names: Vec<(String, u64)> = v.files.iter().map(|(n, s)| (n.clone(), s * 2048)).collect();
                address(files, path, &names, first as u64 * 2048, (last as u64 + 1) * 2048)
            });
            list.push((shown.name.clone(), at, address, "mpeg"));
        }
    } else {
        for (name, size) in files.all("")? {
            let up = name.to_uppercase();
            if (up.ends_with(".M2TS") || up.ends_with(".MTS")) && !up.contains("BACKUP") {
                let a = address(files, path, &[(name.clone(), size)], 0, size);
                list.push((super::words::Say::same(name), Where::default(), a, "mpegts"));
            }
        }
    }
    let n = list.len();
    for (k, (name, at, address, form)) in list.into_iter().enumerate() {
        go_on(k as f64 / n as f64)?;
        let Some(address) = address else {
            j.unseen((&format!("every picture of {}", name.en), &format!("{} のすべての映像", name.ja)),
                     ("its film is not in one piece on the disc", "映像がディスクの上で続いていないため"));
            continue;
        };
        let ffmpeg = t.find("ffmpeg").unwrap_or_else(|| "ffmpeg".into());
        let cmd: Vec<String> = [&ffmpeg, "-v", "error", "-protocol_whitelist", "file,subfile,concat", "-f", form, "-i", &address, "-map", "0:v:0", "-f", "null", "-"]
            .map(|s| s.to_string()).to_vec();
        let r = tools::run(t, &cmd, RunOpts { stdout: Some(tools::Io::Pipe), ..Default::default() })?;
        let text = String::from_utf8_lossy(&r.stderr.unwrap_or_default()).to_string();
        if let Some(what) = damage(&text) {
            let what = what.split_once("] ").map_or(what, |w| w.1);
            j.add("try_broken", Weight::Fault, at, say(
                format!("{}: a picture is damaged ({what}).", super::words::capital(&name.en)), format!("{}：映像に傷みがあります（{what}）。", name.ja)));
        }
    }
    Ok(())
}
