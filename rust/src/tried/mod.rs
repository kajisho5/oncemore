//! A finished disc read back from its bytes (2.0, DECISIONS §491): an image or a folder, a DVD's or a Blu-ray's
//! navigation. `files` gives the files, `dvdnav` and `bdnav` what a player reads in them.
//!
//! The layouts come from the public descriptions (ECMA-119, ECMA-167 and UDF 1.02 to 2.50; the dvdinfo pages and
//! Wikibooks "Inside DVD-Video"; the published patents of the Blu-ray formats), not from the crates that write these
//! files: a number wrong in both would never be seen. Discs of other programs are read too, so a place in a file is
//! never used before it is checked, and what is damaged or not known is an error that names the file, not a guess.

pub mod bdnav;
pub mod bdpair;
pub mod bdplay;
pub mod bdrun;
pub mod dvdnav;
pub mod dvdplay;
pub mod every;
pub mod expect;
pub mod files;
pub mod job;
pub mod judge;
pub mod made;
pub mod pictures;
pub mod report;
pub mod run;
pub mod show;
pub mod streams;
pub mod walk;
pub mod words;

use crate::errors::{oncemore, Result};
use crate::json::Json;

fn fault<T>(code: &str, message: String, params: Vec<(&str, Json)>) -> Result<T> {
    let params = Json::Obj(params.into_iter().map(|(k, v)| (k.to_string(), v)).collect());
    oncemore("OncemoreError", message, vec![("code", Json::str(code)), ("params", params)])
}

/// `disc_damaged`: the bytes of `file` break the rules of its format.
pub fn damaged<T>(file: &str, what: impl AsRef<str>) -> Result<T> {
    let what = what.as_ref();
    fault("disc_damaged", format!("{file} is damaged: {what}"), vec![("file", Json::str(file)), ("what", Json::str(what))])
}

/// `disc_not_known`: `file` uses something of the format that is not read here.
pub fn not_known<T>(file: &str, what: impl AsRef<str>) -> Result<T> {
    let what = what.as_ref();
    fault("disc_not_known", format!("{file} uses something oncemore does not know: {what}"),
          vec![("file", Json::str(file)), ("what", Json::str(what))])
}

/// `disc_no_file`: a file the disc needs is not there.
pub fn no_file<T>(file: &str) -> Result<T> {
    fault("disc_no_file", format!("{file} is not on the disc"), vec![("file", Json::str(file))])
}

/// `disc_unreadable`: the system could not read at this byte of the file or image.
pub fn unreadable<T>(file: &str, at: u64, why: &std::io::Error) -> Result<T> {
    fault("disc_unreadable", format!("{file} cannot be read at {:.1} MB: {why}", at as f64 / 1e6),
          vec![("file", Json::str(file)), ("at", Json::Int(at as i64)), ("why", Json::Str(why.to_string()))])
}

/// The code of an error of this module (or any with one), "" without.
pub fn code_of(e: &crate::errors::PyErr) -> String {
    e.message
        .split_once("\0\0")
        .and_then(|(_, extra)| crate::json::parse(extra).ok())
        .and_then(|x| x.get("code").and_then(Json::as_str).map(str::to_string))
        .unwrap_or_default()
}

/// The words of an error, without what is carried behind them.
pub fn words_of(e: &crate::errors::PyErr) -> String {
    e.message.split("\0\0").next().unwrap_or("").to_string()
}

/// A piece of a file whose every reading is checked; `file` and `what` go into the error. Numbers are big-endian, as in
/// both formats' navigation files.
#[derive(Clone, Copy)]
pub(crate) struct Part<'a> {
    pub file: &'a str,
    pub what: &'a str,
    pub d: &'a [u8],
}

impl<'a> Part<'a> {
    pub fn new(file: &'a str, what: &'a str, d: &'a [u8]) -> Part<'a> {
        Part { file, what, d }
    }

    pub fn len(&self) -> usize {
        self.d.len()
    }

    pub fn bytes(&self, at: usize, n: usize) -> Result<&'a [u8]> {
        match at.checked_add(n).and_then(|end| self.d.get(at..end)) {
            Some(d) => Ok(d),
            None => damaged(self.file, format!("{} ends too early", self.what)),
        }
    }

    /// `n` bytes from `at` as a piece of their own
    pub fn part(&self, at: usize, n: usize, what: &'a str) -> Result<Part<'a>> {
        match self.bytes(at, n) {
            Ok(d) => Ok(Part { file: self.file, what, d }),
            Err(_) => damaged(self.file, format!("{what} goes past the end of {}", self.what)),
        }
    }

    /// everything from `at` on
    pub fn from(&self, at: usize, what: &'a str) -> Result<Part<'a>> {
        match self.d.get(at..) {
            Some(d) if !d.is_empty() => Ok(Part { file: self.file, what, d }),
            _ => damaged(self.file, format!("{what} starts past the end of {}", self.what)),
        }
    }

    pub fn u8(&self, at: usize) -> Result<u8> {
        Ok(self.bytes(at, 1)?[0])
    }

    pub fn u16(&self, at: usize) -> Result<u16> {
        let b = self.bytes(at, 2)?;
        Ok(u16::from_be_bytes([b[0], b[1]]))
    }

    pub fn u24(&self, at: usize) -> Result<u32> {
        let b = self.bytes(at, 3)?;
        Ok(u32::from_be_bytes([0, b[0], b[1], b[2]]))
    }

    pub fn u32(&self, at: usize) -> Result<u32> {
        let b = self.bytes(at, 4)?;
        Ok(u32::from_be_bytes([b[0], b[1], b[2], b[3]]))
    }

    pub fn u64(&self, at: usize) -> Result<u64> {
        Ok((self.u32(at)? as u64) << 32 | self.u32(at + 4)? as u64)
    }

    /// `n` characters of a code (a language, a clip's name): "" when they are not printable ASCII
    pub fn code(&self, at: usize, n: usize) -> Result<String> {
        let b = self.bytes(at, n)?;
        Ok(if b.iter().all(|c| (0x21..0x7f).contains(c)) { String::from_utf8_lossy(b).into_owned() } else { String::new() })
    }
}
