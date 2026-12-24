//! The pictures of the report: short pieces cut out of the disc's film and opened by ffmpeg, sixteen at a time.

use super::dvdnav::{self, Area};
use super::files::Files;
use crate::errors::Result;
use crate::json;
use crate::tools::{self, RunOpts, Tools};

/// Chapters whose picture is shown, at most; the rest is spread evenly.
pub const MOST_CHAPTERS: usize = 300;
/// ffmpeg's inputs in one call.
const AT_ONCE: usize = 16;
/// the most of a piece that is cut out
const MOST_BYTES: u64 = 12 << 20;

/// A piece of film of which one picture is wanted: its first, or its last.
#[derive(Clone, Debug)]
pub struct Shot {
    /// the picture's file name without its end
    pub key: String,
    pub last: bool,
    pub wide: bool,
    pub colours: Colours,
    pub from: From,
}

/// What the numbers of a picture's colours mean on its disc. The film itself is not asked: many a video that was put on
/// a disc as it is names nothing, and ffmpeg takes that for a DVD's (§500).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Colours {
    /// BT.601: a DVD, or a Blu-ray's film of that size
    Dvd,
    /// BT.709
    Hd,
    /// a 4K disc's HDR10
    Hdr,
}

#[derive(Clone, Debug)]
pub enum From {
    /// sectors of a DVD's area
    Dvd(Area, u32, u32),
    /// bytes of a clip; its tables are put in front
    Clip(String, u64, u64),
}

impl Shot {
    pub fn dvd(key: String, area: Area, sector: u32, size: u32, last: bool, wide: bool) -> Shot {
        Shot { key, last, wide, colours: Colours::Dvd, from: From::Dvd(area, sector, size) }
    }
}

/// Fewer of the chapters' pictures when there are too many; how many were left out.
pub fn thin(shots: &mut Vec<Shot>) -> usize {
    let is = |s: &Shot| s.key.starts_with('t') && s.key.contains("-c") && !s.key.ends_with("-c1");
    let n = shots.iter().filter(|s| is(s)).count();
    if n <= MOST_CHAPTERS {
        return 0;
    }
    let mut k = 0;
    shots.retain(|s| {
        if !is(s) {
            return true;
        }
        k += 1;
        (k * MOST_CHAPTERS) / n != ((k - 1) * MOST_CHAPTERS) / n
    });
    n - MOST_CHAPTERS
}

fn cut(files: &Files, s: &Shot) -> Result<Vec<u8>> {
    match &s.from {
        From::Dvd(area, sector, size) => {
            let Some(vob) = dvdnav::vob(files, *area)? else { return super::no_file("VIDEO_TS") };
            // (a last picture is at the end of its piece)
            let most = (MOST_BYTES / 2048) as u32;
            let n = (*size).min(most);
            let first = if s.last { sector + size - n } else { *sector };
            vob.read(files, first as u64, n as usize)
        }
        From::Clip(path, at, n) => {
            // (of the clip's first packets only the tables, which stand below the film's number: the start of its first
            // picture would be taken for the picture wanted; §570)
            let tables = |p: &&[u8]| u16::from_be_bytes([p[5] & 0x1F, p[6]]) < 0x1011;
            let mut d: Vec<u8> = files.read(path, 0, 6144)?.chunks_exact(192).filter(tables).flatten().copied().collect();
            let n = (*n).min(MOST_BYTES);
            d.extend(files.read(path, *at, n as usize)?);
            Ok(d)
        }
    }
}

/// The pictures into `out`; the keys of those that could not be opened.
pub fn draw(t: &mut Tools, files: &Files, shots: &[Shot], out: &str, go_on: &mut dyn FnMut(f64) -> Result<()>) -> Result<Vec<String>> {
    crate::pyos::makedirs(out, true)?;
    let mut failed = vec![];
    for (k, group) in shots.chunks(AT_ONCE).enumerate() {
        go_on((k * AT_ONCE) as f64 / shots.len() as f64)?;
        let mut pieces = vec![];
        let ffmpeg = t.find("ffmpeg").unwrap_or_else(|| "ffmpeg".into());
        let mut cmd: Vec<String> = [ffmpeg.as_str(), "-v", "error", "-y"].map(String::from).to_vec();
        for s in group {
            let Ok(d) = cut(files, s) else {
                failed.push(s.key.clone());
                continue;
            };
            let name = format!("{out}/{}.piece", s.key);
            if let Err(e) = std::fs::write(&name, d) {
                return super::unreadable(&name, 0, &e);
            }
            pieces.push((s, name));
        }
        for (s, p) in &pieces {
            let form = if matches!(s.from, From::Dvd(..)) { "mpeg" } else { "mpegts" };
            cmd.extend(["-f", form, "-i", p].map(String::from));
        }
        for (n, (s, _)) in pieces.iter().enumerate() {
            let size = if s.wide { "480:270" } else { "480:360" };
            // (what opens a JPEG takes its colours for BT.601)
            let jpeg = "in_color_matrix=bt709:out_color_matrix=bt601,setsar=1";
            let look = match s.colours {
                Colours::Dvd => format!("scale={size},setsar=1"),
                Colours::Hd => format!("scale={size}:{jpeg}"),
                Colours::Hdr => format!("scale={size},{},scale={jpeg}", crate::encode::tone_map_filter(t, &json::parse(r#"{"hdr": "pq"}"#)?)?),
            };
            cmd.extend(["-map".into(), format!("{n}:v:0"), "-vf".into(), look]);
            if s.last {
                cmd.extend(["-fps_mode", "passthrough"].map(String::from));
            } else {
                cmd.extend(["-frames:v", "1"].map(String::from));
            }
            cmd.extend(["-q:v", "4", "-update", "1", "-f", "image2"].map(String::from));
            cmd.push(format!("{out}/{}.jpg", s.key));
        }
        let r = if pieces.is_empty() { Ok(()) } else { tools::run(t, &cmd, RunOpts::default()).map(|_| ()) };
        for (s, p) in &pieces {
            let _ = std::fs::remove_file(p);
            if std::fs::metadata(format!("{out}/{}.jpg", s.key)).map_or(0, |m| m.len()) == 0 {
                failed.push(s.key.clone());
            }
        }
        if let Err(e) = r {
            if e.kind == "Cancelled" {
                return Err(e);
            }
        }
    }
    Ok(failed)
}
