//! The files of a disc, from an image (UDF 1.02 to 2.50 with a metadata partition, ISO 9660 with or without Joliet
//! names), from a folder, or from a mounted disc.
//!
//! Every path is relative to the disc's root, with "/" between its parts, in any case ("video_ts/video_ts.ifo" finds
//! VIDEO_TS/VIDEO_TS.IFO). A folder that is itself VIDEO_TS or BDMV is given as that one folder of a disc.
//! ECMA-167 (3/10, 4/14) and UDF 2.50 (2.2, 2.3) for UDF, ECMA-119 (8, 9) for ISO 9660.

use std::collections::HashSet;
use std::fs::File;
use std::io::{Seek, SeekFrom};
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};

use super::{damaged, fault, no_file, not_known, unreadable, words_of};
use crate::errors::Result;
use crate::json::Json;

pub const SECTOR: u64 = 2048;
/// More than any disc has: a directory that says more is damaged, and is not followed.
const MAX_ENTRIES: usize = 200_000;
const MAX_DEPTH: usize = 40;
const MAX_FOLDER_BYTES: u64 = 64 << 20;
const MAX_EXTENTS: usize = 100_000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum System {
    Folder,
    Iso9660,
    Udf,
}

/// What kind of disc a folder of these files makes.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Dvd,
    Bluray,
    /// a camera's folder or card: BDMV with short names, in PRIVATE/AVCHD or by itself
    Avchd,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Entry {
    pub name: String,
    pub folder: bool,
    /// 0 for a folder
    pub size: u64,
}

/// Bytes of a file that lie together in an image. `at` is None where nothing was recorded (it reads as zeros).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Extent {
    /// the first byte, from the start of the image
    pub at: Option<u64>,
    pub bytes: u64,
}

enum Source {
    File(File, String),
    Memory(Vec<u8>),
}

struct Image {
    source: Source,
    size: u64,
}

impl Image {
    fn name(&self) -> &str {
        match &self.source {
            Source::File(_, n) => n,
            Source::Memory(_) => "the image",
        }
    }

    /// what is there of `buf.len()` bytes from `at` (fewer only at the end)
    fn read(&self, at: u64, buf: &mut [u8]) -> Result<usize> {
        match &self.source {
            Source::File(f, name) => read_file(f, name, at, buf),
            Source::Memory(d) => {
                let from = (at.min(d.len() as u64)) as usize;
                let n = buf.len().min(d.len() - from);
                buf[..n].copy_from_slice(&d[from..from + n]);
                Ok(n)
            }
        }
    }

    fn sector(&self, n: u64) -> Result<Vec<u8>> {
        let mut b = vec![0; SECTOR as usize];
        let at = n.checked_mul(SECTOR).unwrap_or(u64::MAX);
        if at >= self.size || self.read(at, &mut b)? < SECTOR as usize {
            return damaged(self.name(), format!("it ends before sector {n}"));
        }
        Ok(b)
    }
}

fn read_file(f: &File, name: &str, at: u64, buf: &mut [u8]) -> Result<usize> {
    let mut done = 0;
    while done < buf.len() {
        match f.read_at(&mut buf[done..], at + done as u64) {
            Ok(0) => break,
            Ok(n) => done += n,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => {}
            Err(e) => return unreadable(name, at + done as u64, &e),
        }
    }
    Ok(done)
}

enum Data {
    Extents(Vec<Extent>),
    /// in the file entry itself
    Inside(Vec<u8>),
}

struct Node {
    name: String,
    folder: bool,
    size: u64,
    data: Data,
    children: Vec<usize>,
}

enum Store {
    /// the folder that is the disc's root, and the only folder of it that is seen (chosen by itself)
    Folder { root: PathBuf, only: Option<String> },
    Image { image: Image, nodes: Vec<Node> },
    Memory(Vec<(String, Vec<u8>)>),
}

/// The files of one disc. It can be shared between threads.
pub struct Files {
    store: Store,
    system: System,
    revision: u16,
    label: String,
    notes: Vec<String>,
}

fn upper(s: &str) -> String {
    s.to_uppercase()
}

fn parts(path: &str) -> Vec<&str> {
    path.split('/').filter(|p| !p.is_empty() && *p != ".").collect()
}

impl Files {
    /// An image (its UDF file system, else its ISO 9660 one), or a folder: a disc's, VIDEO_TS or BDMV itself, or a
    /// mounted disc.
    pub fn open(path: &str) -> Result<Files> {
        let meta = match std::fs::metadata(path) {
            Ok(m) => m,
            Err(_) => return fault("disc_not_found", format!("not found: {path}"), vec![("path", Json::str(path))]),
        };
        if meta.is_dir() {
            return Ok(Files::folder(Path::new(path)));
        }
        Files::first_of(|| image_at(path))
    }

    /// One file system of an image, when both are to be looked at.
    pub fn open_as(path: &str, system: System) -> Result<Files> {
        match system {
            System::Folder => Ok(Files::folder(Path::new(path))),
            _ => Files::mount(image_at(path)?, system),
        }
    }

    /// An image held in memory.
    pub fn from_image(bytes: Vec<u8>) -> Result<Files> {
        let make = || Ok(Image { size: bytes.len() as u64, source: Source::Memory(bytes.clone()) });
        Files::first_of(make)
    }

    /// Files held in memory, by their paths.
    pub fn from_memory(files: Vec<(String, Vec<u8>)>) -> Files {
        Files { store: Store::Memory(files), system: System::Folder, revision: 0, label: String::new(), notes: vec![] }
    }

    /// The files of `from_memory`, given back.
    pub fn into_memory(self) -> Vec<(String, Vec<u8>)> {
        match self.store {
            Store::Memory(f) => f,
            _ => vec![],
        }
    }

    fn first_of(image: impl Fn() -> Result<Image>) -> Result<Files> {
        let first = image()?;
        let name = first.name().to_string();
        match Files::mount(first, System::Udf) {
            Ok(f) => Ok(f),
            Err(udf) => match Files::mount(image()?, System::Iso9660) {
                Ok(mut f) => {
                    if super::code_of(&udf) != "disc_no_file_system" {
                        f.notes.push(words_of(&udf));
                    }
                    Ok(f)
                }
                Err(iso) if super::code_of(&udf) == "disc_no_file_system" => {
                    if super::code_of(&iso) == "disc_no_file_system" {
                        return no_file_system(&name);
                    }
                    Err(iso)
                }
                Err(_) => Err(udf),
            },
        }
    }

    fn mount(image: Image, system: System) -> Result<Files> {
        let m = if system == System::Udf { udf(&image)? } else { iso(&image)? };
        Ok(Files {
            store: Store::Image { image, nodes: m.nodes },
            system,
            revision: m.revision,
            label: m.label,
            notes: m.notes,
        })
    }

    fn folder(path: &Path) -> Files {
        let full = std::fs::canonicalize(path).unwrap_or_else(|_| path.to_path_buf());
        let name = full.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
        let has = |n: &str| find_in(&full, n).is_some_and(|p| p.is_file());
        let is_dvd = has("VIDEO_TS.IFO");
        let is_bluray = has("index.bdmv") || has("INDEX.BDM");
        let only = (is_dvd && upper(&name) == "VIDEO_TS" || is_bluray && upper(&name) == "BDMV").then_some(name);
        let root = match (&only, full.parent()) {
            (Some(_), Some(p)) => p.to_path_buf(),
            _ => full.clone(),
        };
        let label = root.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
        Files { store: Store::Folder { root, only }, system: System::Folder, revision: 0, label, notes: vec![] }
    }

    pub fn system(&self) -> System {
        self.system
    }

    /// The UDF revision in hexadecimal digits (0x0102, 0x0250); 0 without UDF.
    pub fn revision(&self) -> u16 {
        self.revision
    }

    /// The volume's name; a folder's own name.
    pub fn label(&self) -> &str {
        &self.label
    }

    /// What was wrong and could be read all the same (a spare copy was used, a file system was passed over).
    pub fn notes(&self) -> &[String] {
        &self.notes
    }

    /// The image's size in bytes; None for a folder.
    pub fn image_size(&self) -> Option<u64> {
        match &self.store {
            Store::Image { image, .. } => Some(image.size),
            _ => None,
        }
    }

    /// Bytes of the image itself (fewer at its end); an error for a folder.
    pub fn read_image(&self, at: u64, n: usize) -> Result<Vec<u8>> {
        match &self.store {
            Store::Image { image, .. } => {
                let mut b = vec![0; n.min(image.size.saturating_sub(at) as usize)];
                let got = image.read(at, &mut b)?;
                b.truncate(got);
                Ok(b)
            }
            _ => fault("disc_no_image", "a folder has no image".into(), vec![]),
        }
    }

    /// Which discs these files are, each with the folder that says so ("VIDEO_TS", "BDMV", "PRIVATE/AVCHD/BDMV").
    pub fn discs(&self) -> Vec<(Kind, String)> {
        let mut out = vec![];
        let there = |p: &str| self.real(p).ok().flatten();
        if let Some(p) = there("VIDEO_TS/VIDEO_TS.IFO") {
            out.push((Kind::Dvd, folder_of(&p)));
        }
        if let Some(p) = there("BDMV/index.bdmv") {
            out.push((Kind::Bluray, folder_of(&p)));
        }
        for p in ["BDMV/INDEX.BDM", "AVCHD/BDMV/INDEX.BDM", "PRIVATE/AVCHD/BDMV/INDEX.BDM", "PRIVATE/AVCHD/BDMV/index.bdmv",
                  "AVCHD/BDMV/index.bdmv"] {
            if let Some(p) = there(p) {
                out.push((Kind::Avchd, folder_of(&p)));
                break;
            }
        }
        out
    }

    /// The path as it is written on the disc, None when nothing is there.
    pub fn real(&self, path: &str) -> Result<Option<String>> {
        let ask = parts(path);
        match &self.store {
            Store::Folder { root, only } => {
                let (mut at, mut out) = (root.clone(), String::new());
                for (k, p) in ask.iter().enumerate() {
                    if *p == ".." || (k == 0 && only.as_ref().is_some_and(|o| upper(o) != upper(p))) {
                        return Ok(None);
                    }
                    let Some(next) = find_in(&at, p) else { return Ok(None) };
                    let name = next.file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_default();
                    join(&mut out, &name);
                    at = next;
                }
                Ok(Some(out))
            }
            Store::Image { nodes, .. } => {
                let (mut at, mut out) = (0, String::new());
                for p in ask {
                    let Some(next) = child(nodes, at, p) else { return Ok(None) };
                    join(&mut out, &nodes[next].name);
                    at = next;
                }
                Ok(Some(out))
            }
            Store::Memory(files) => {
                let ask = ask.join("/");
                if ask.is_empty() {
                    return Ok(Some(ask));
                }
                if let Some((n, _)) = files.iter().find(|(n, _)| *n == ask).or_else(|| {
                    files.iter().find(|(n, _)| upper(n) == upper(&ask))
                }) {
                    return Ok(Some(n.clone()));
                }
                let folder = format!("{}/", upper(&ask));
                Ok(files.iter().find(|(n, _)| upper(n).starts_with(&folder)).and_then(|(n, _)| n.get(..ask.len())).map(str::to_string))
            }
        }
    }

    pub fn has(&self, path: &str) -> bool {
        matches!(self.entry(path), Ok(Some(e)) if !e.folder)
    }

    /// The file or folder at a path.
    pub fn entry(&self, path: &str) -> Result<Option<Entry>> {
        let Some(real) = self.real(path)? else { return Ok(None) };
        let name = real.rsplit('/').next().unwrap_or("").to_string();
        Ok(match &self.store {
            Store::Folder { root, .. } => {
                let p = root.join(&real);
                match std::fs::metadata(&p) {
                    Ok(m) => Some(Entry { name, folder: m.is_dir(), size: if m.is_dir() { 0 } else { m.len() } }),
                    Err(_) => None,
                }
            }
            Store::Image { nodes, .. } => node_at(nodes, &real).map(|n| nodes[n].entry()),
            Store::Memory(files) => Some(match files.iter().find(|(n, _)| *n == real) {
                Some((_, d)) => Entry { name, folder: false, size: d.len() as u64 },
                None => Entry { name, folder: true, size: 0 },
            }),
        })
    }

    /// What is in a folder ("" is the root), by name. An error when there is no such folder.
    pub fn list(&self, folder: &str) -> Result<Vec<Entry>> {
        let real = match self.entry(folder)? {
            Some(e) if e.folder => self.real(folder)?.unwrap_or_default(),
            _ => return no_file(folder),
        };
        let mut out = vec![];
        match &self.store {
            Store::Folder { root, only } => {
                let p = root.join(&real);
                let shown = p.to_string_lossy().into_owned();
                let items = match std::fs::read_dir(&p) {
                    Ok(i) => i,
                    Err(e) => return unreadable(&shown, 0, &e),
                };
                for item in items {
                    let item = match item {
                        Ok(i) => i,
                        Err(e) => return unreadable(&shown, 0, &e),
                    };
                    let name = item.file_name().to_string_lossy().into_owned();
                    if real.is_empty() && only.as_ref().is_some_and(|o| *o != name) {
                        continue;
                    }
                    // (a link that leads nowhere, a socket: not a file of a disc)
                    let Ok(m) = std::fs::metadata(item.path()) else { continue };
                    if m.is_dir() || m.is_file() {
                        out.push(Entry { name, folder: m.is_dir(), size: if m.is_dir() { 0 } else { m.len() } });
                    }
                    if out.len() > MAX_ENTRIES {
                        return damaged(&shown, "it holds too many files for a disc");
                    }
                }
            }
            Store::Image { nodes, .. } => {
                if let Some(n) = node_at(nodes, &real) {
                    out.extend(nodes[n].children.iter().map(|&c| nodes[c].entry()));
                }
            }
            Store::Memory(files) => {
                let start = if real.is_empty() { String::new() } else { format!("{real}/") };
                for (n, d) in files {
                    let Some(rest) = n.strip_prefix(&start) else { continue };
                    let e = match rest.split_once('/') {
                        Some((f, _)) => Entry { name: f.to_string(), folder: true, size: 0 },
                        None => Entry { name: rest.to_string(), folder: false, size: d.len() as u64 },
                    };
                    if !out.contains(&e) {
                        out.push(e);
                    }
                }
            }
        }
        out.sort_by(|a, b| a.name.cmp(&b.name));
        Ok(out)
    }

    /// Every file below a folder ("" for the disc): its path and size, sorted.
    pub fn all(&self, folder: &str) -> Result<Vec<(String, u64)>> {
        let mut out = vec![];
        let start = self.real(folder)?.unwrap_or_else(|| folder.to_string());
        let mut todo = vec![(start, 0)];
        while let Some((dir, depth)) = todo.pop() {
            for e in self.list(&dir)? {
                let mut p = dir.clone();
                join(&mut p, &e.name);
                if e.folder {
                    if depth >= MAX_DEPTH {
                        return damaged(&p, "folders lie too deep in each other");
                    }
                    todo.push((p, depth + 1));
                } else {
                    out.push((p, e.size));
                }
                if out.len() + todo.len() > MAX_ENTRIES {
                    return damaged(&dir, "there are too many files for a disc");
                }
            }
        }
        out.sort();
        Ok(out)
    }

    pub fn size(&self, path: &str) -> Result<u64> {
        match self.entry(path)? {
            Some(e) if !e.folder => Ok(e.size),
            _ => no_file(path),
        }
    }

    /// Fill `buf` from byte `at` of a file; how many bytes there were (fewer only at the file's end). An image that ends
    /// before the file does is `disc_damaged`.
    pub fn read_into(&self, path: &str, at: u64, buf: &mut [u8]) -> Result<usize> {
        let Some(real) = self.real(path)? else { return no_file(path) };
        match &self.store {
            Store::Folder { root, .. } => {
                let p = root.join(&real);
                let f = match File::open(&p) {
                    Ok(f) if p.is_file() => f,
                    Ok(_) => return no_file(path),
                    Err(e) => return unreadable(&real, 0, &e),
                };
                read_file(&f, &real, at, buf)
            }
            Store::Memory(files) => {
                let Some((_, d)) = files.iter().find(|(n, _)| *n == real) else { return no_file(path) };
                let from = at.min(d.len() as u64) as usize;
                let n = buf.len().min(d.len() - from);
                buf[..n].copy_from_slice(&d[from..from + n]);
                Ok(n)
            }
            Store::Image { image, nodes } => {
                let node = match node_at(nodes, &real) {
                    Some(n) if !nodes[n].folder => &nodes[n],
                    _ => return no_file(path),
                };
                let want = (buf.len() as u64).min(node.size.saturating_sub(at)) as usize;
                read_data(image, &node.data, &real, at, &mut buf[..want])?;
                Ok(want)
            }
        }
    }

    /// Up to `n` bytes from byte `at` of a file.
    pub fn read(&self, path: &str, at: u64, n: usize) -> Result<Vec<u8>> {
        let mut b = vec![0; (n as u64).min(self.size(path)?.saturating_sub(at)) as usize];
        let got = self.read_into(path, at, &mut b)?;
        b.truncate(got);
        Ok(b)
    }

    /// A whole file that is known to be small; more than `most` bytes is `disc_damaged`.
    pub fn whole(&self, path: &str, most: u64) -> Result<Vec<u8>> {
        let n = self.size(path)?;
        if n > most {
            return damaged(path, format!("it is {n} bytes long, far more than such a file has"));
        }
        self.read(path, 0, n as usize)
    }

    /// Where a file lies in the image, in order; None for a folder's file, and for one kept in its own file entry.
    pub fn extents(&self, path: &str) -> Result<Option<Vec<Extent>>> {
        match (&self.store, self.real(path)?) {
            (Store::Image { nodes, .. }, Some(real)) => match node_at(nodes, &real) {
                Some(n) if !nodes[n].folder => Ok(match &nodes[n].data {
                    Data::Extents(e) => Some(e.clone()),
                    Data::Inside(_) => None,
                }),
                _ => no_file(path),
            },
            (_, Some(_)) => Ok(None),
            (_, None) => no_file(path),
        }
    }

    /// The file on the person's computer, when the disc is a folder (to copy or clone it as it is).
    pub fn local(&self, path: &str) -> Option<PathBuf> {
        match &self.store {
            Store::Folder { root, .. } => self.real(path).ok().flatten().map(|r| root.join(r)),
            _ => None,
        }
    }
}

// -- copy protection -------------------------------------------------------------------------------------------------------

/// Six kilobytes: what a Blu-ray's stream is scrambled by.
pub const UNIT: usize = 6144;
/// Places looked at in every stream, and packs or units at the start of the longest one.
const PLACES: u64 = 16;
const AT_START: usize = 64;

/// Whether a DVD's pack says that its contents are scrambled.
pub fn scrambled_pack(pack: &[u8]) -> bool {
    pack.len() > 20
        && pack[..4] == [0, 0, 1, 0xBA]
        && pack[14..17] == [0, 0, 1]
        // (a system header, padding and the navigation packets have no such bits)
        && matches!(pack[17], 0xBD | 0xC0..=0xEF)
        && pack[20] & 0x30 != 0
}

/// Whether a unit of a Blu-ray's stream (6144 bytes, fewer at the end of a file) is scrambled: its packets do not begin
/// as packets do, or say so themselves. Nothing but zeros is an empty place, not a scrambled one.
pub fn scrambled_unit(unit: &[u8]) -> bool {
    unit.iter().any(|&b| b != 0) && unit.chunks_exact(192).any(|p| p[4] != 0x47 || p[7] & 0xC0 != 0)
}

impl Files {
    /// Whether the disc is copy-protected: files in a folder of keys, or scrambled streams (a sample of each). An empty
    /// folder of keys protects nothing.
    pub fn protected(&self) -> Result<bool> {
        if let Store::Folder { root, only: Some(_) } = &self.store {
            // (the folder of the films was chosen: the keys lie beside it)
            if ["AACS", "BDSVM"].iter().any(|n| find_in(root, n).is_some_and(|p| holds_files(&p, 0))) {
                return Ok(true);
            }
        }
        for (kind, folder) in self.discs() {
            let beside = folder.rsplit_once('/').map_or("", |f| f.0);
            for name in ["AACS", "BDSVM"] {
                for keys in [name.to_string(), format!("{beside}/{name}")] {
                    let keys = keys.trim_start_matches('/');
                    if self.entry(keys)?.is_some_and(|e| e.folder) && !self.all(keys)?.is_empty() {
                        return Ok(true);
                    }
                }
            }
            let dvd = kind == Kind::Dvd;
            let streams = if dvd { folder } else { format!("{folder}/STREAM") };
            if self.entry(&streams)?.is_none() {
                continue;
            }
            let mut list: Vec<(String, u64)> = self.all(&streams)?;
            list.retain(|f| {
                let name = f.0.to_ascii_uppercase();
                if dvd { name.ends_with(".VOB") } else { [".M2TS", ".MTS", ".SSIF"].iter().any(|e| name.ends_with(e)) }
            });
            let step = if dvd { SECTOR as usize } else { UNIT };
            let longest = list.iter().map(|f| f.1).max().unwrap_or(0);
            for (path, size) in &list {
                let units = size.div_ceil(step as u64);
                // (a DVD scrambles some packs and not others: more of them at a place)
                let n = if dvd { 32 } else { 1 };
                let mut places: Vec<(u64, usize)> = (0..PLACES).map(|k| (units * k / PLACES, n)).collect();
                if *size == longest {
                    places.push((0, AT_START));
                }
                for (first, n) in places {
                    let d = self.read(path, first * step as u64, n * step)?;
                    if d.chunks(step).any(|u| if dvd { scrambled_pack(u) } else { scrambled_unit(u) }) {
                        return Ok(true);
                    }
                }
            }
        }
        Ok(false)
    }

    /// `disc_protected` for a protected disc: what every way to open, copy or burn one begins with.
    pub fn refuse_protected(&self) -> Result<()> {
        if self.protected()? { protected() } else { Ok(()) }
    }
}

/// The one refusal, for a pack or unit met later too.
pub fn protected<T>() -> Result<T> {
    fault("disc_protected", "this disc is copy-protected, so oncemore does not open it".into(), vec![])
}

/// whether a folder on the computer has a file in it, at any depth
fn holds_files(folder: &Path, depth: usize) -> bool {
    depth < 8
        && std::fs::read_dir(folder).is_ok_and(|l| {
            l.flatten().any(|e| if e.path().is_dir() { holds_files(&e.path(), depth + 1) } else { true })
        })
}

fn no_file_system<T>(name: &str) -> Result<T> {
    fault("disc_no_file_system", format!("{name} is not a disc image: it has neither a UDF nor an ISO 9660 file system"),
          vec![("file", Json::str(name))])
}

fn image_at(path: &str) -> Result<Image> {
    let name = Path::new(path).file_name().map(|n| n.to_string_lossy().into_owned()).unwrap_or_else(|| path.to_string());
    let mut f = match File::open(path) {
        Ok(f) => f,
        Err(e) => return unreadable(&name, 0, &e),
    };
    // (a drive's own file says 0 in its metadata)
    match f.seek(SeekFrom::End(0)) {
        Ok(size) => Ok(Image { source: Source::File(f, name), size }),
        Err(e) => unreadable(&name, 0, &e),
    }
}

fn folder_of(path: &str) -> String {
    path.rsplit_once('/').map_or(String::new(), |(f, _)| f.to_string())
}

fn join(path: &mut String, name: &str) {
    if !path.is_empty() {
        path.push('/');
    }
    path.push_str(name);
}

/// the item `name` of a folder: as it is written, else in another case
fn find_in(dir: &Path, name: &str) -> Option<PathBuf> {
    let names: Vec<_> = std::fs::read_dir(dir).ok()?.flatten().map(|e| e.file_name()).collect();
    names
        .iter()
        .find(|n| n.to_string_lossy() == name)
        .or_else(|| names.iter().find(|n| upper(&n.to_string_lossy()) == upper(name)))
        .map(|n| dir.join(n))
}

impl Node {
    fn entry(&self) -> Entry {
        Entry { name: self.name.clone(), folder: self.folder, size: if self.folder { 0 } else { self.size } }
    }
}

fn child(nodes: &[Node], at: usize, name: &str) -> Option<usize> {
    let kids = &nodes[at].children;
    kids.iter()
        .find(|&&c| nodes[c].name == name)
        .or_else(|| kids.iter().find(|&&c| upper(&nodes[c].name) == upper(name)))
        .copied()
}

fn node_at(nodes: &[Node], real: &str) -> Option<usize> {
    parts(real).into_iter().try_fold(0, |at, p| child(nodes, at, p))
}

/// `buf` from byte `at` of data that is long enough
fn read_data(image: &Image, data: &Data, name: &str, at: u64, buf: &mut [u8]) -> Result<()> {
    let extents = match data {
        Data::Inside(d) => {
            let from = at as usize;
            return match d.get(from..from + buf.len()) {
                Some(s) => {
                    buf.copy_from_slice(s);
                    Ok(())
                }
                None => damaged(name, "it is shorter than its size says"),
            };
        }
        Data::Extents(e) => e,
    };
    let (mut start, mut done) = (0u64, 0usize);
    for e in extents {
        if done == buf.len() {
            break;
        }
        let want = at + done as u64;
        if want < start + e.bytes {
            let skip = want - start;
            let n = ((e.bytes - skip).min((buf.len() - done) as u64)) as usize;
            let piece = &mut buf[done..done + n];
            match e.at {
                None => piece.fill(0),
                Some(p) => {
                    if image.read(p + skip, piece)? < n {
                        return damaged(name, "the image ends before the file does");
                    }
                }
            }
            done += n;
        }
        start += e.bytes;
    }
    if done < buf.len() {
        return damaged(name, "it is shorter than its size says");
    }
    Ok(())
}

struct Mounted {
    nodes: Vec<Node>,
    label: String,
    revision: u16,
    notes: Vec<String>,
}

fn root_node() -> Node {
    Node { name: String::new(), folder: true, size: 0, data: Data::Extents(vec![]), children: vec![] }
}

/// a name that can be a name in a path
fn usable(name: &str) -> bool {
    !name.is_empty() && name != "." && name != ".." && !name.contains(['/', '\0'])
}

fn add(nodes: &mut Vec<Node>, parent: usize, node: Node, image: &str) -> Result<usize> {
    if nodes.len() >= MAX_ENTRIES {
        return damaged(image, "it lists too many files for a disc");
    }
    let n = nodes.len();
    nodes.push(node);
    nodes[parent].children.push(n);
    Ok(n)
}

// -- ISO 9660 (ECMA-119) ---------------------------------------------------------------------------------------------

fn le16(d: &[u8], at: usize) -> u32 {
    d.get(at..at + 2).map_or(0, |b| u16::from_le_bytes([b[0], b[1]]) as u32)
}

fn le32(d: &[u8], at: usize) -> u32 {
    d.get(at..at + 4).map_or(0, |b| u32::from_le_bytes([b[0], b[1], b[2], b[3]]))
}

fn be32(d: &[u8], at: usize) -> u32 {
    d.get(at..at + 4).map_or(0, |b| u32::from_be_bytes([b[0], b[1], b[2], b[3]]))
}

fn wide(b: &[u8]) -> String {
    let units: Vec<u16> = b.chunks_exact(2).map(|c| u16::from_be_bytes([c[0], c[1]])).collect();
    String::from_utf16_lossy(&units)
}

fn iso(image: &Image) -> Result<Mounted> {
    let (mut plain, mut joliet) = (None, None);
    for n in 16..80 {
        let Ok(d) = image.sector(n) else { break };
        // (the UDF volume structure may stand between ISO 9660's own descriptors)
        if &d[1..6] != b"CD001" {
            if matches!(&d[1..6], b"BEA01" | b"NSR02" | b"NSR03" | b"TEA01") {
                continue;
            }
            break;
        }
        match d[0] {
            1 if plain.is_none() => plain = Some(d),
            2 if joliet.is_none() && matches!(&d[88..91], b"%/@" | b"%/C" | b"%/E") => joliet = Some(d),
            255 => break,
            _ => {}
        }
    }
    let Some(plain) = plain else { return no_file_system(image.name()) };
    let mut notes = vec![];
    if let Some(d) = &joliet {
        match iso_tree(image, d, true) {
            Ok(m) => return Ok(m),
            Err(e) => notes.push(words_of(&e)),
        }
    }
    let mut m = iso_tree(image, &plain, false)?;
    m.notes.splice(0..0, notes);
    Ok(m)
}

fn iso_tree(image: &Image, volume: &[u8], joliet: bool) -> Result<Mounted> {
    let name = image.name();
    let block = le16(volume, 128);
    if block as u64 != SECTOR {
        return not_known(name, format!("ISO 9660 blocks of {block} bytes"));
    }
    let label = if joliet { wide(&volume[40..72]) } else { String::from_utf8_lossy(&volume[40..72]).into_owned() };
    let mut m = Mounted {
        nodes: vec![root_node()],
        label: label.trim_end_matches([' ', '\0']).to_string(),
        revision: 0,
        notes: vec![],
    };
    let root = &volume[156..190];
    let mut seen = HashSet::from([le32(root, 2)]);
    let mut todo = vec![(0usize, le32(root, 2) as u64, le32(root, 10) as u64, 0usize)];
    let mut unequal = false;
    while let Some((parent, sector, size, depth)) = todo.pop() {
        if size > MAX_FOLDER_BYTES {
            return damaged(name, "a folder's list is far too long");
        }
        let mut d = vec![0; size as usize];
        read_data(image, &Data::Extents(vec![Extent { at: Some(sector * SECTOR), bytes: size }]), name, 0, &mut d)?;
        let mut at = 0;
        let mut open: Option<usize> = None; // (a file whose next record goes on with it)
        while at < d.len() {
            let n = d[at] as usize;
            if n == 0 {
                at = (at / SECTOR as usize + 1) * SECTOR as usize;
                continue;
            }
            let rec = match d.get(at..at + n) {
                Some(r) if n >= 34 && r.len() >= 33 + r[32] as usize => r,
                _ => return damaged(name, "a record of a folder's list is cut off"),
            };
            at += n;
            let raw = &rec[33..33 + rec[32] as usize];
            if raw == [0] || raw == [1] {
                continue;
            }
            unequal |= le32(rec, 2) != be32(rec, 6) || le32(rec, 10) != be32(rec, 14);
            if rec[26] != 0 || rec[27] != 0 {
                return not_known(name, "a file laid out in alternating pieces");
            }
            let text = if joliet { wide(raw) } else { raw.iter().map(|&c| c as char).collect() };
            let text = text.split(';').next().unwrap_or("").trim_end_matches('.').to_string();
            if !usable(&text) {
                return damaged(name, "a file has a name that cannot be");
            }
            let (flags, bytes) = (rec[25], le32(rec, 10) as u64);
            let start = le32(rec, 2) as u64 + rec[1] as u64;
            let extent = Extent { at: Some(start * SECTOR), bytes };
            if flags & 2 != 0 {
                if depth >= MAX_DEPTH || !seen.insert(start as u32) {
                    return damaged(name, "a folder holds itself");
                }
                let k = add(&mut m.nodes, parent, Node { name: text, folder: true, ..root_node() }, name)?;
                todo.push((k, start, bytes, depth + 1));
                continue;
            }
            let k = match open {
                Some(k) if m.nodes[k].name == text => k,
                Some(_) => return damaged(name, "a file's next piece is missing"),
                None => add(&mut m.nodes, parent, Node { name: text, folder: false, ..root_node() }, name)?,
            };
            m.nodes[k].size += bytes;
            if let Data::Extents(e) = &mut m.nodes[k].data {
                e.push(extent);
            }
            open = (flags & 0x80 != 0).then_some(k);
        }
        if open.is_some() {
            return damaged(name, "a file's next piece is missing");
        }
    }
    if unequal {
        m.notes.push(format!("{name}: numbers written twice in the ISO 9660 file system are not the same"));
    }
    Ok(m)
}

// -- UDF (ECMA-167, UDF 1.02 to 2.50) ---------------------------------------------------------------------------------

/// CRC-ITU-T (x^16 + x^12 + x^5 + 1, from 0), as ECMA-167 7.2.6 asks
fn crc(data: &[u8]) -> u16 {
    data.iter().fold(0u16, |mut c, &b| {
        c ^= (b as u16) << 8;
        for _ in 0..8 {
            c = if c & 0x8000 != 0 { c << 1 ^ 0x1021 } else { c << 1 };
        }
        c
    })
}

/// Why the descriptor at the start of `d` is not one (None: its tag, checksum and CRC are right). `at` is the block it
/// must say it stands in.
fn bad_tag(d: &[u8], at: Option<u32>) -> Option<&'static str> {
    if d.len() < 16 {
        return Some("is cut off");
    }
    let sum = (0..16).filter(|&i| i != 4).fold(0u8, |s, i| s.wrapping_add(d[i]));
    if le16(d, 0) == 0 || sum != d[4] {
        return Some("has a wrong checksum");
    }
    let n = le16(d, 10) as usize;
    match d.get(16..16 + n) {
        None => return Some("is cut off"),
        Some(body) if n > 0 && crc(body) as u32 != le16(d, 8) => return Some("has a wrong CRC"),
        _ => {}
    }
    if at.is_some_and(|a| a != le32(d, 12)) {
        return Some("stands in the wrong place");
    }
    None
}

/// A name or label: one byte that says how it is written (8 or 16 bits a character), then the characters.
fn cs0(d: &[u8]) -> Option<String> {
    match d.split_first() {
        None => Some(String::new()),
        Some((8, rest)) => Some(rest.iter().map(|&c| c as char).collect()),
        Some((16, rest)) if rest.len() % 2 == 0 => Some(wide(rest)),
        _ => None,
    }
}

/// a dstring: a field of fixed size whose last byte is the length used
fn dstring(d: &[u8]) -> String {
    let n = d.last().map_or(0, |&n| n as usize);
    d.get(..n).filter(|_| n < d.len()).and_then(cs0).unwrap_or_default().trim_end_matches('\0').to_string()
}

enum Map {
    /// first sector and number of blocks
    Plain(u64, u64),
    /// the metadata file's extents, in sectors of the image
    Metadata(Vec<(u64, u64)>),
}

struct Udf<'a> {
    image: &'a Image,
    maps: Vec<Map>,
}

struct Volume {
    label: String,
    revision: u16,
    /// partition number -> first sector, blocks
    partitions: Vec<(u32, u64, u64)>,
    maps: Vec<Vec<u8>>,
    root_set: (u32, u32),
}

struct FileEntry {
    folder: bool,
    kind: u8,
    size: u64,
    data: Data,
}

fn udf(image: &Image) -> Result<Mounted> {
    let name = image.name();
    let sectors = image.size / SECTOR;
    let mut anchor = None;
    let mut notes = vec![];
    for at in [256, sectors.wrapping_sub(1), sectors.wrapping_sub(257), 512] {
        if at < 257 && at != 256 || at >= sectors {
            continue;
        }
        let d = image.sector(at)?;
        if le16(&d, 0) == 2 && bad_tag(&d, Some(at as u32)).is_none() {
            anchor = Some(d);
            break;
        }
        if at == 256 && le16(&d, 0) == 2 {
            notes.push(format!("{name}: the first UDF anchor {}; a spare one was used", bad_tag(&d, Some(256)).unwrap_or("")));
        }
    }
    let Some(anchor) = anchor else {
        // (a volume that says it is UDF but has no anchor is damaged, not of another kind)
        for n in 16..80 {
            match image.sector(n) {
                Ok(d) if matches!(&d[1..6], b"NSR02" | b"NSR03") => return damaged(name, "its UDF anchor cannot be read"),
                Ok(d) if d[1..6].iter().all(|c| c.is_ascii_alphanumeric()) => {}
                _ => break,
            }
        }
        return no_file_system(name);
    };
    let volume = match volume(image, le32(&anchor, 20), le32(&anchor, 16)) {
        Ok(v) => v,
        Err(first) => {
            let v = match volume(image, le32(&anchor, 28), le32(&anchor, 24)) {
                Ok(v) => v,
                Err(_) => return Err(first),
            };
            notes.push(format!("{}; the spare copy was used", words_of(&first)));
            v
        }
    };
    let mut result = tree(image, &volume, false);
    if let Err(first) = &result {
        if volume.maps.iter().any(|m| m[0] == 2) {
            if let Ok(second) = tree(image, &volume, true) {
                notes.push(format!("{}; the spare copy of the metadata was used", words_of(first)));
                result = Ok(second);
            }
        }
    }
    let nodes = result?;
    Ok(Mounted { nodes, label: volume.label, revision: volume.revision, notes })
}

fn volume(image: &Image, start: u32, bytes: u32) -> Result<Volume> {
    let name = image.name();
    let (mut start, mut count) = (start as u64, (bytes as u64 / SECTOR).min(256));
    let (mut primary, mut logical): (Option<Vec<u8>>, Option<Vec<u8>>) = (None, None);
    let mut partitions: Vec<(u32, Vec<u8>)> = vec![];
    let mut turns = 0;
    'sequence: loop {
        let mut next = None;
        for k in 0..count {
            let d = image.sector(start + k)?;
            if d[..16].iter().all(|&b| b == 0) {
                break; // (an unrecorded sector ends the sequence as a terminator does)
            }
            if let Some(why) = bad_tag(&d, Some((start + k) as u32)) {
                return damaged(name, format!("a UDF volume descriptor {why}"));
            }
            // of descriptors of the same kind the one with the highest sequence number holds
            let newer = |old: &Option<Vec<u8>>| old.as_ref().is_none_or(|o| le32(o, 16) <= le32(&d, 16));
            match le16(&d, 0) {
                1 if newer(&primary) => primary = Some(d),
                3 => next = Some((le32(&d, 24) as u64, le32(&d, 20) as u64 / SECTOR)),
                5 => {
                    let number = le16(&d, 22);
                    match partitions.iter_mut().find(|(n, _)| *n == number) {
                        Some((_, o)) if le32(o, 16) > le32(&d, 16) => {}
                        Some((_, o)) => *o = d,
                        None => partitions.push((number, d)),
                    }
                }
                6 if newer(&logical) => logical = Some(d),
                8 => break 'sequence,
                _ => {}
            }
        }
        turns += 1;
        match next {
            Some((s, n)) if turns < 16 => (start, count) = (s, n.min(256)),
            _ => break,
        }
    }
    let Some(lv) = logical else { return damaged(name, "it has no UDF logical volume") };
    if le32(&lv, 212) as u64 != SECTOR {
        return not_known(name, format!("UDF blocks of {} bytes", le32(&lv, 212)));
    }
    if &lv[217..236] != b"*OSTA UDF Compliant" {
        return not_known(name, "a logical volume that is not UDF");
    }
    let revision = le16(&lv, 240) as u16;
    let mut maps = vec![];
    let mut at = 440;
    for _ in 0..le32(&lv, 268).min(100) {
        match lv.get(at..).filter(|r| r.len() >= 6).and_then(|r| r.get(..(r[1] as usize).max(6))) {
            Some(m) => maps.push(m.to_vec()),
            None => return damaged(name, "its list of UDF partitions is cut off"),
        }
        at += lv[at + 1].max(6) as usize;
    }
    let label = match dstring(&lv[84..212]) {
        l if l.is_empty() => primary.map_or(String::new(), |p| dstring(&p[24..56])),
        l => l,
    };
    Ok(Volume {
        label,
        revision,
        partitions: partitions.iter().map(|(n, d)| (*n, le32(d, 188) as u64, le32(d, 192) as u64)).collect(),
        maps,
        root_set: (le32(&lv, 252), le16(&lv, 256)),
    })
}

fn tree(image: &Image, volume: &Volume, mirror: bool) -> Result<Vec<Node>> {
    let name = image.name();
    let mut u = Udf { image, maps: vec![] };
    for m in &volume.maps {
        let number = match m[0] {
            1 => le16(m, 4),
            2 if m.len() >= 64 => le16(m, 38),
            k => return not_known(name, format!("a UDF partition of kind {k}")),
        };
        let Some(&(_, start, blocks)) = volume.partitions.iter().find(|p| p.0 == number) else {
            return damaged(name, format!("UDF partition {number} is missing"));
        };
        if m[0] == 1 {
            u.maps.push(Map::Plain(start, blocks));
            continue;
        }
        if &m[5..28] != b"*UDF Metadata Partition" {
            let id: String = m[5..28].iter().take_while(|&&c| c != 0).map(|&c| c as char).collect();
            return not_known(name, format!("a UDF partition of the kind \"{id}\""));
        }
        // the metadata file's own entry stands in the plain partition its map names
        let k = volume.maps.iter().position(|o| o[0] == 1 && le16(o, 4) == number);
        let within = match k {
            Some(k) if k < u.maps.len() => k,
            _ => return not_known(name, "a metadata partition before its own partition"),
        };
        let block = le32(m, if mirror { 44 } else { 40 });
        let e = u.entry(block, within as u32)?;
        if e.kind != if mirror { 251 } else { 250 } {
            return damaged(name, "the UDF metadata file is not one");
        }
        let Data::Extents(extents) = e.data else { return damaged(name, "the UDF metadata file is not one") };
        let mut runs = vec![];
        for x in extents {
            match x.at {
                Some(at) if x.bytes % SECTOR == 0 => runs.push((at / SECTOR, x.bytes / SECTOR)),
                _ => return damaged(name, "the UDF metadata file has holes"),
            }
        }
        u.maps.push(Map::Metadata(runs));
    }
    let set = u.block(volume.root_set.0, volume.root_set.1)?;
    if let Some(why) = bad_tag(&set, Some(volume.root_set.0)) {
        return damaged(name, format!("the UDF file set descriptor {why}"));
    }
    if le16(&set, 0) != 256 {
        return damaged(name, "the UDF file set descriptor is not one");
    }
    let root = (le32(&set, 404), le16(&set, 408));
    let mut nodes = vec![root_node()];
    let mut seen = HashSet::from([root]);
    let mut todo = vec![(0usize, root, 0usize)];
    while let Some((parent, icb, depth)) = todo.pop() {
        let e = u.entry(icb.0, icb.1)?;
        if !e.folder {
            return damaged(name, "a UDF folder is not one");
        }
        if e.size > MAX_FOLDER_BYTES {
            return damaged(name, "a folder's list is far too long");
        }
        let mut d = vec![0; e.size as usize];
        read_data(image, &e.data, name, 0, &mut d)?;
        let mut at = 0;
        while at < d.len() {
            let rest = &d[at..];
            if rest.len() < 38 {
                return damaged(name, "a UDF folder's list is cut off");
            }
            let (chars, len, own) = (rest[18], rest[19] as usize, le16(rest, 36) as usize);
            let n = (38 + own + len).div_ceil(4) * 4;
            if le16(rest, 0) != 257 || n > rest.len() {
                return damaged(name, "a UDF folder's list is cut off");
            }
            // (the tag's location is not looked at: some programs number it otherwise)
            if let Some(why) = bad_tag(&rest[..n], None) {
                return damaged(name, format!("an item of a UDF folder {why}"));
            }
            at += n;
            // deleted, or the way back to the folder above
            if chars & 0x0C != 0 {
                continue;
            }
            let text = match cs0(&rest[38 + own..38 + own + len]) {
                Some(t) if usable(&t) => t,
                _ => return damaged(name, "a file has a name that cannot be"),
            };
            let icb = (le32(rest, 24), le16(rest, 28));
            if chars & 2 != 0 {
                if depth >= MAX_DEPTH || !seen.insert(icb) {
                    return damaged(name, "a folder holds itself");
                }
                let k = add(&mut nodes, parent, Node { name: text, folder: true, ..root_node() }, name)?;
                todo.push((k, icb, depth + 1));
                continue;
            }
            let f = match u.entry(icb.0, icb.1) {
                Ok(f) => f,
                Err(e) => return damaged(name, format!("the entry of the file {text}: {}", words_of(&e))),
            };
            if f.folder || !matches!(f.kind, 0 | 5 | 249) {
                return not_known(name, format!("the file {text} of UDF kind {}", f.kind));
            }
            add(&mut nodes, parent, Node { name: text, folder: false, size: f.size, data: f.data, children: vec![] }, name)?;
        }
    }
    Ok(nodes)
}

impl Udf<'_> {
    /// Where `bytes` from block `block` of a partition lie in the image: more than one piece only in a metadata partition.
    fn place(&self, block: u32, partition: u32, bytes: u64) -> Result<Vec<Extent>> {
        let name = self.image.name();
        let past = || damaged(name, "a UDF address lies outside its partition");
        match self.maps.get(partition as usize) {
            None => damaged(name, format!("UDF partition {partition} is missing")),
            Some(Map::Plain(start, blocks)) => {
                if block as u64 + bytes.div_ceil(SECTOR) > *blocks {
                    return past();
                }
                Ok(vec![Extent { at: Some((start + block as u64) * SECTOR), bytes }])
            }
            Some(Map::Metadata(runs)) => {
                let (mut skip, mut left, mut out) = (block as u64, bytes, vec![]);
                for &(at, n) in runs {
                    if skip >= n {
                        skip -= n;
                        continue;
                    }
                    let take = left.min((n - skip) * SECTOR);
                    out.push(Extent { at: Some((at + skip) * SECTOR), bytes: take });
                    (left, skip) = (left - take, 0);
                    if left == 0 {
                        return Ok(out);
                    }
                }
                past()
            }
        }
    }

    fn block(&self, block: u32, partition: u32) -> Result<Vec<u8>> {
        match self.place(block, partition, SECTOR)?.first() {
            Some(Extent { at: Some(at), .. }) => self.image.sector(at / SECTOR),
            _ => damaged(self.image.name(), "a UDF address lies outside its partition"),
        }
    }

    /// The file entry (or extended file entry) in a block.
    fn entry(&self, block: u32, partition: u32) -> Result<FileEntry> {
        let name = self.image.name();
        let d = self.block(block, partition)?;
        if let Some(why) = bad_tag(&d, Some(block)) {
            return damaged(name, format!("a UDF file entry {why}"));
        }
        // the fixed part's length, and where the lengths of the two parts after it stand
        let (fixed, lengths) = match le16(&d, 0) {
            261 => (176, 168),
            266 => (216, 208),
            k => return damaged(name, format!("a UDF file entry is of kind {k}")),
        };
        if le16(&d, 20) != 4 {
            return not_known(name, format!("UDF files written with strategy {}", le16(&d, 20)));
        }
        let (kind, flags, size) = (d[27], le16(&d, 34), le32(&d, 56) as u64 | (le32(&d, 60) as u64) << 32);
        let start = fixed + le32(&d, lengths) as usize;
        let end = start.checked_add(le32(&d, lengths + 4) as usize).filter(|&e| e <= d.len());
        let Some(end) = end else { return damaged(name, "a UDF file entry is longer than its block") };
        let mut data = d[start..end].to_vec();
        let folder = kind == 4;
        let step = match flags & 7 {
            0 => 8,
            1 => 16,
            3 => {
                if size > data.len() as u64 {
                    return damaged(name, "a UDF file is longer than its entry");
                }
                data.truncate(size as usize);
                return Ok(FileEntry { folder, kind, size, data: Data::Inside(data) });
            }
            k => return not_known(name, format!("UDF addresses of kind {k}")),
        };
        let (mut out, mut total, mut at, mut turns): (Vec<Extent>, u64, usize, usize) = (vec![], 0, 0, 0);
        while at + step <= data.len() && total < size {
            let word = le32(&data, at);
            let (how, bytes) = (word >> 30, (word & 0x3FFF_FFFF) as u64);
            let block = le32(&data, at + 4);
            let part = if step == 8 { partition } else { le16(&data, at + 8) };
            at += step;
            if bytes == 0 {
                break;
            }
            match how {
                0 => out.extend(self.place(block, part, bytes)?),
                // allocated or not, nothing was written there
                1 | 2 => out.push(Extent { at: None, bytes }),
                _ => {
                    // the list goes on in a block of its own
                    turns += 1;
                    let next = self.block(block, part)?;
                    if le16(&next, 0) != 258 || bad_tag(&next, Some(block)).is_some() || turns > 10_000 {
                        return damaged(name, "a UDF file's list of places does not go on");
                    }
                    let n = le32(&next, 20) as usize;
                    match next.get(24..).and_then(|r| r.get(..n)) {
                        Some(r) => data = r.to_vec(),
                        None => return damaged(name, "a UDF file's list of places is cut off"),
                    }
                    at = 0;
                    continue;
                }
            }
            total += bytes;
            if out.len() > MAX_EXTENTS {
                return damaged(name, "a UDF file lies in too many pieces");
            }
        }
        if total < size {
            return damaged(name, "a UDF file's places are fewer than its size");
        }
        // (the last piece may be longer than the file)
        let mut over = total - size;
        while let Some(last) = out.last_mut() {
            let cut = over.min(last.bytes);
            last.bytes -= cut;
            over -= cut;
            if last.bytes > 0 {
                break;
            }
            out.pop();
        }
        Ok(FileEntry { folder, kind, size, data: Data::Extents(out) })
    }
}
