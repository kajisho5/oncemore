//! What a build put on the disc, noted at the moment the encoded files go into it: the project as it was built, its
//! menus' buttons, and a few packs of each file. The check afterwards finds the same packs on the disc, at the title
//! the project has there: the numbers in the disc's navigation cannot vouch for themselves.
//!
//! The note is left on the thread that builds (the build's functions hand on what a build's result is, and that is
//! shared with Python). It never stops a build: what cannot be read is not noted, and is then "not looked at".

use std::cell::RefCell;
use std::fs::File;
use std::io::{Read, Seek, SeekFrom};

use crate::json::Json;
use crate::menu::ButtonGeom;
use crate::model::Project;

/// How many packs of a file are kept.
const SAMPLES: u64 = 64;

/// One pack (2048 bytes, a DVD) or packet (192 bytes, a Blu-ray) of an encoded file.
#[derive(Clone, Debug, PartialEq)]
pub struct Sample {
    /// a DVD: the pack's clock (SCR and rate, 7 bytes); a Blu-ray: which packet of the clip it is
    pub key: u64,
    pub sum: u64,
}

#[derive(Clone, Debug, Default)]
pub struct Encoded {
    pub samples: Vec<Sample>,
    pub bytes: u64,
}

#[derive(Clone)]
pub struct Made {
    pub project: Project,
    /// (menu, its buttons as the DVD has them)
    pub layouts: Vec<(String, Vec<ButtonGeom>)>,
    /// (title, 0 for the title itself or the number of its angle, the file)
    pub titles: Vec<(String, usize, Encoded)>,
    /// (title, the clips of a disc it is made of as they are: 2.0 reopen)
    pub ready: Vec<(String, Vec<Encoded>)>,
    pub menus: Vec<(String, Encoded)>,
}

thread_local! {
    static LAST: RefCell<Option<Made>> = const { RefCell::new(None) };
}

thread_local! {
    static READ: RefCell<Option<(String, String)>> = const { RefCell::new(None) };
}

/// A job read this project file: its text is what the job builds, whatever is changed in the app meanwhile.
pub fn began(path: &str) {
    let text = std::fs::read_to_string(path).ok();
    READ.with(|r| *r.borrow_mut() = text.map(|t| (path.to_string(), t)));
}

/// The text of a project file, as it was when this thread's job read it.
pub fn text_of(path: &str) -> Option<String> {
    let kept = READ.with(|r| r.borrow().as_ref().filter(|r| r.0 == path).map(|r| r.1.clone()));
    kept.or_else(|| std::fs::read_to_string(path).ok())
}

/// The note of the build this thread made last; it is gone then.
pub fn take() -> Option<Made> {
    LAST.with(|l| l.borrow_mut().take())
}

fn sum(d: &[u8]) -> u64 {
    super::streams::number_of(d)
}

/// The clock of a DVD's pack, as `Sample::key`.
pub fn clock_of(pack: &[u8]) -> u64 {
    pack[4..10].iter().fold(0, |n, b| n << 8 | *b as u64)
}

fn is_nav(pack: &[u8]) -> bool {
    pack[14..18] == [0, 0, 1, 0xBB] && pack[38..42] == [0, 0, 1, 0xBF]
}

/// packs spread over a program stream: pictures' alone, for the others may be muxed again
pub(super) fn of_dvd(path: &str) -> Option<Encoded> {
    let mut f = File::open(path).ok()?;
    let bytes = f.metadata().ok()?.len();
    let n = bytes / 2048;
    let mut out: Vec<Sample> = vec![];
    let mut pack = [0u8; 2048];
    for k in 0..SAMPLES {
        let from = k * n.saturating_sub(1) / (SAMPLES - 1);
        for at in from..n.min(from + 200) {
            f.seek(SeekFrom::Start(at * 2048)).ok()?;
            f.read_exact(&mut pack).ok()?;
            if pack[..4] == [0, 0, 1, 0xBA] && !is_nav(&pack) && pack[14..18] == [0, 0, 1, 0xE0] {
                let s = Sample { key: clock_of(&pack), sum: sum(&pack) };
                if !out.contains(&s) {
                    out.push(s);
                }
                break;
            }
        }
    }
    Some(Encoded { samples: out, bytes })
}

/// packets of the picture spread over a clip
pub(super) fn of_clip(path: &str) -> Option<Encoded> {
    let mut f = File::open(path).ok()?;
    let bytes = f.metadata().ok()?.len();
    let n = bytes / 192;
    let mut out: Vec<Sample> = vec![];
    let mut piece = vec![0u8; 192 * 400];
    for k in 0..SAMPLES {
        let from = k * n.saturating_sub(1) / (SAMPLES - 1);
        f.seek(SeekFrom::Start(from * 192)).ok()?;
        let got = crate::bluray::read_up_to(&mut (&mut f).take(piece.len() as u64), piece.len()).ok()?;
        piece[..got.len()].copy_from_slice(&got);
        let found = got.chunks_exact(192).position(|p| p[4] == 0x47 && (p[5] as u16 & 0x1F) << 8 | p[6] as u16 == 0x1011);
        if let Some(i) = found {
            let s = Sample { key: from + i as u64, sum: sum(&got[i * 192..(i + 1) * 192]) };
            if !out.contains(&s) {
                out.push(s);
            }
        }
    }
    Some(Encoded { samples: out, bytes })
}

fn files(v: &Json) -> Vec<(String, Vec<String>)> {
    let Json::Obj(o) = v else { return vec![] };
    o.iter().map(|(k, v)| (k.clone(), match v { Json::Arr(a) => a.iter().map(Json::to_str).collect(), v => vec![v.to_str()] })).collect()
}

fn keep(m: Made) {
    LAST.with(|l| *l.borrow_mut() = Some(m));
}

/// Before VIDEO_TS is written.
pub fn dvd(p: &Project, layouts: &[(String, (Vec<ButtonGeom>, crate::png4::Canvas))], titles: &Json, angles: &Json, menus: &Json) {
    if crate::contract::as_1_6() {
        return;
    }
    let mut list = vec![];
    for (id, paths) in files(titles) {
        list.extend(paths.first().and_then(|f| of_dvd(f)).map(|e| (id, 0, e)));
    }
    for (id, paths) in files(angles) {
        list.extend(paths.iter().enumerate().filter_map(|(k, f)| Some((id.clone(), k + 1, of_dvd(f)?))));
    }
    let menus = files(menus).into_iter().filter_map(|(id, f)| Some((id, of_dvd(f.last()?)?))).collect();
    keep(Made { project: p.clone(), layouts: layouts.iter().map(|(k, v)| (k.clone(), v.0.clone())).collect(), titles: list, ready: vec![], menus });
}

/// Before the BDMV folder is written (the clips are moved into it).
pub fn bluray(p: &Project, parts: &crate::bluray::Parts) {
    if crate::contract::as_1_6() {
        return;
    }
    let mut list: Vec<(String, usize, Encoded)> = vec![];
    for (id, f) in &parts.clips {
        list.extend(of_clip(f).map(|e| (id.clone(), 0, e)));
    }
    for (id, fs) in &parts.angles {
        list.extend(fs.iter().enumerate().filter_map(|(k, f)| Some((id.clone(), k + 1, of_clip(f)?))));
    }
    let ready = parts.ready.iter().map(|(id, v)| (id.clone(), v.iter().filter_map(|x| of_clip(&x.clip)).collect())).collect();
    let menus = parts.menus.iter().filter_map(|(id, v)| Some((id.clone(), of_clip(v.get("m2ts")?.as_str()?)?))).collect();
    keep(Made { project: p.clone(), layouts: vec![], titles: list, ready, menus });
}
