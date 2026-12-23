//! A disc opened again (2.0, DECISIONS §497): a finished folder or image looked at, burned or made into an image as it
//! is (`whole`), its titles put into a project and used without an encode (`titles`), and its menus (`menus`).
//!
//! What is on a disc is read by `tried` (its files and navigation). A copy-protected disc is refused before anything
//! else is done with it, always and with one sentence.

pub mod menus;
pub mod pictures;
pub mod ready;
pub mod titles;
pub mod whole;

use crate::errors::{oncemore, Result};
use crate::json::Json;
use crate::pypath::{basename, dirname, splitext};
use crate::tried::files::{Files, Kind, SECTOR};

pub(crate) fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

pub(crate) fn s(x: &str) -> Json {
    Json::str(x)
}

/// An error of these modules: its code and what its words name.
pub(crate) fn refuse<T>(code: &str, message: impl Into<String>, params: Vec<(&str, Json)>) -> Result<T> {
    oncemore("OncemoreError", message.into(), vec![("code", s(code)), ("params", obj(params))])
}

/// Something said about a disc, as the page and the command line show it: {code, params, message}.
pub(crate) fn said(code: &str, message: impl Into<String>, params: Vec<(&str, Json)>) -> Json {
    obj(vec![("code", s(code)), ("params", obj(params)), ("message", Json::Str(message.into()))])
}

/// The words of an error of another module as `said` gives them.
pub(crate) fn said_error(e: &crate::errors::PyErr) -> Json {
    let extra = e.message.split_once("\0\0").and_then(|(_, x)| crate::json::parse(x).ok()).unwrap_or(Json::Null);
    let of = |k: &str| extra.get(k).cloned().unwrap_or(Json::Null);
    obj(vec![("code", of("code")), ("params", of("params")), ("message", Json::Str(crate::tried::words_of(e)))])
}

/// A disc that may be opened: no copy protection, and its films are there.
pub struct Disc {
    pub path: String,
    pub files: Files,
    pub kind: Kind,
    /// the folder of the films as it is written: "VIDEO_TS", "BDMV", "PRIVATE/AVCHD/BDMV"
    pub folder: String,
}

/// A disc by its folder (also VIDEO_TS or BDMV itself, or a folder with one of them in it) or its image.
pub fn open(path: &str) -> Result<Disc> {
    // (an image copied by half: its folders may be in the half that is missing; §517)
    crate::burn::whole_if_image(path)?;
    let files = Files::open(path)?;
    let Some((kind, folder)) = files.discs().into_iter().next() else {
        // (half a disc: which file it lacks is the better answer)
        for (name, file) in [("VIDEO_TS", "VIDEO_TS.IFO"), ("BDMV", "index.bdmv")] {
            if files.entry(name)?.is_some_and(|e| e.folder) {
                return refuse("folder_not_complete", format!("this disc is not complete: {name}/{file} is missing"),
                              vec![("what", Json::Str(format!("{name}/{file}")))]);
            }
        }
        return refuse("disc_not_a_disc", format!("there is no VIDEO_TS or BDMV folder in {}", basename(path)),
                      vec![("name", Json::Str(basename(path)))]);
    };
    files.refuse_protected()?;
    Ok(Disc { path: path.to_string(), files, kind, folder })
}

/// What a folder holds, told by the names in it alone (for a list of folders): "dvd", "bluray" or None.
pub fn quick(dir: &str) -> Option<&'static str> {
    let at = std::path::Path::new(dir);
    let there = |folder: &str, file: &str| [folder.to_string(), folder.to_lowercase()].iter().any(|f| {
        [file.to_string(), file.to_lowercase(), file.to_uppercase()].iter().any(|n| at.join(f).join(n).is_file())
    });
    let own = basename(dir).to_uppercase();
    if there("VIDEO_TS", "VIDEO_TS.IFO") || (own == "VIDEO_TS" && there(".", "VIDEO_TS.IFO")) {
        Some("dvd")
    } else if there("BDMV", "index.bdmv") || (own == "BDMV" && there(".", "index.bdmv")) {
        Some("bluray")
    } else {
        None
    }
}

/// The mounted discs with films on them: [{name, path, disc}]. (ONCEMORE_TEST_VOLUMES: other folders, for the tests)
pub fn volumes() -> Vec<Json> {
    let mut tops: Vec<String> = match std::env::var("ONCEMORE_TEST_VOLUMES") {
        Ok(v) => v.split(':').filter(|x| !x.is_empty()).map(String::from).collect(),
        _ if cfg!(target_os = "macos") => vec!["/Volumes".into()],
        _ => {
            let mut v = vec!["/media".to_string(), "/mnt".to_string()];
            for up in ["/media", "/run/media"] {
                if let Ok(l) = std::fs::read_dir(up) {
                    v.extend(l.flatten().map(|e| e.path().to_string_lossy().into_owned()));
                }
            }
            v
        }
    };
    tops.dedup();
    let mut out = vec![];
    for top in tops {
        let Ok(list) = std::fs::read_dir(&top) else { continue };
        let mut names: Vec<_> = list.flatten().map(|e| e.path().to_string_lossy().into_owned()).collect();
        names.sort();
        for path in names {
            if let Some(kind) = quick(&path) {
                out.push(obj(vec![("name", Json::Str(basename(&path))), ("path", Json::Str(path.clone())), ("disc", s(kind))]));
            }
        }
    }
    out
}

impl Disc {
    pub fn is_image(&self) -> bool {
        self.files.image_size().is_some()
    }

    /// "dvd" or "bluray"
    pub fn kind_name(&self) -> &'static str {
        if self.kind == Kind::Dvd { "dvd" } else { "bluray" }
    }

    /// A 4K Blu-ray: its index says so.
    pub fn is_4k(&self) -> bool {
        self.kind == Kind::Bluray && self.files.whole(&format!("{}/index.bdmv", self.folder), 1 << 20).is_ok_and(|d| d.starts_with(b"INDX0300"))
    }

    /// The disc's name: the image's volume name, else the folder's.
    pub fn label(&self) -> String {
        let label = self.files.label().trim();
        if self.is_image() {
            return if label.is_empty() { splitext(&basename(&self.path)).0 } else { label.to_string() };
        }
        let path = crate::pypath::abspath(&self.path);
        let own = basename(&path).to_uppercase();
        let path = if own == "VIDEO_TS" || own == "BDMV" { dirname(&path) } else { path };
        let name = basename(&path);
        if name.is_empty() { "DISC".into() } else { name }
    }

    /// The bytes the disc takes: the image's, or whole sectors of every file that goes along.
    pub fn bytes(&self) -> Result<i64> {
        if let Some(n) = self.files.image_size() {
            return Ok(n as i64);
        }
        let all = self.files.all("")?;
        Ok(all.iter().filter(|(p, _)| !hidden(p)).map(|(_, n)| (n.div_ceil(SECTOR) * SECTOR) as i64).sum())
    }
}

/// a file, or one in a folder, that the computer hides
pub(crate) fn hidden(path: &str) -> bool {
    path.split('/').any(|p| p.starts_with('.'))
}
