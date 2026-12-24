//! Writing where a person's work is (DECISIONS §517): oncemore/writes.py.
//!
//! A project file is changed by one at a time (the commands, the app and the
//! MCP server), from what is in it now, in one step, and where a link to it
//! leads. An output never takes the place of one of the files its project
//! uses, nor of a folder with something else in it: `output` is asked before
//! anything is made.

use crate::errors::{oncemore, Result};
use crate::gui::sys::{realpath, token_hex};
use crate::json::Json;
use crate::model::Project;
use crate::pyos;
use crate::pypath::{abspath, basename, dirname, join, os_error};
use std::cell::RefCell;
use std::io::Write;
use std::os::fd::AsRawFd;
use std::os::unix::fs::MetadataExt;
use std::time::{Duration, Instant};

extern "C" {
    fn flock(fd: i32, op: i32) -> i32;
}

/// how long one waits for another to be done
const WAIT: Duration = Duration::from_secs(10);

thread_local! {
    static MINE: RefCell<Vec<String>> = const { RefCell::new(Vec::new()) };
}

// -- the project file ---------------------------------------------------------------------

/// rev(path): the first 20 hex digits of the file's SHA-256, "" without it
pub fn rev(path: &str) -> String {
    std::fs::read(path).map_or_else(|_| String::new(), |b| rev_of(&b))
}

fn rev_of(b: &[u8]) -> String {
    let mut h = crate::sha256::Sha256::new();
    h.update(b);
    h.hex()[..20].to_string()
}

/// alone(path): held, until it is dropped, while a project file is read,
/// changed and written; the others wait. The folder the file is in is locked
/// (nothing is left in it; the system lets go when a program ends). After
/// WAIT, and on a disk without such locks, the work goes on: the revision is
/// compared before the file is replaced.
pub struct Alone(Option<(std::fs::File, String)>);

impl Drop for Alone {
    fn drop(&mut self) {
        if let Some((_, folder)) = &self.0 {
            MINE.with(|m| m.borrow_mut().retain(|x| x != folder));
        }
    }
}

pub fn alone(path: &str) -> Alone {
    let folder = dirname(&realpath(path));
    if MINE.with(|m| m.borrow().contains(&folder)) {
        return Alone(None);
    }
    let Ok(f) = std::fs::File::open(&folder) else { return Alone(None) };
    let end = Instant::now() + WAIT;
    // SAFETY: the descriptor is open for as long as `f` lives
    while unsafe { flock(f.as_raw_fd(), 2 | 4) } != 0 {
        if std::io::Error::last_os_error().kind() != std::io::ErrorKind::WouldBlock || Instant::now() > end {
            break;
        }
        std::thread::sleep(Duration::from_millis(20));
    }
    MINE.with(|m| m.borrow_mut().push(folder.clone()));
    Alone(Some((f, folder)))
}

/// fits(path): whether the disk takes so long a name (it is asked: a Mac's
/// count 255 letters, others 255 bytes; DECISIONS §551)
fn fits(path: &str) -> bool {
    !matches!(std::fs::symlink_metadata(path), Err(e) if e.raw_os_error().map(i64::from) == Some(crate::tools::ENAMETOOLONG))
}

/// beside(path, suffix): a file of ours beside `path`, its name and `suffix`,
/// or, where that is longer than the disk takes, a short one, the same each time
pub fn beside(path: &str, suffix: &str) -> String {
    let full = format!("{path}{suffix}");
    if fits(&full) {
        return full;
    }
    join(&dirname(path), &format!("{:08x}{suffix}", crate::zlib::crc32(basename(path).as_bytes())))
}

/// numbered(folder, stem, ext, n): stem.ext in `folder`, stem-2.ext for `n` = 2
/// and so on; the stem is cut where the whole is longer than the disk takes
pub fn numbered(folder: &str, stem: &str, ext: &str, n: i64) -> String {
    let tail = if n < 2 { ext.to_string() } else { format!("-{n}{ext}") };
    let mut stem = stem.to_string();
    loop {
        let full = join(folder, &format!("{stem}{tail}"));
        if stem.is_empty() || fits(&full) {
            return full;
        }
        stem.pop();
    }
}

/// put(path, data), the error as the system gives it
pub fn put_io(path: &str, data: &Json) -> std::io::Result<String> {
    let mut text = String::new();
    crate::presets::indented(data, 0, &mut text);
    text.push('\n');
    let real = realpath(path);
    let tmp = format!("{real}.{}-{}.tmp", std::process::id(), token_hex(6));
    let written = (|| {
        let mut f = std::fs::File::options().write(true).create_new(true).open(&tmp)?;
        f.write_all(text.as_bytes())?;
        f.sync_all()?;
        std::fs::rename(&tmp, &real)
    })();
    if let Err(e) = written {
        let _ = std::fs::remove_file(&tmp);
        return Err(e);
    }
    Ok(rev_of(text.as_bytes()))
}

/// put(path, data): the project file written whole to a temporary file of
/// its own beside the file (the one a link leads to), which then takes its
/// place; what could not be written is taken away. Its revision.
pub fn put(path: &str, data: &Json) -> Result<String> {
    put_io(path, data).map_err(|e| os_error(&e, path))
}

/// replace(path, data): the version it replaces kept first; its name in
/// .oncemore-backup, or None
pub fn replace(path: &str, data: &Json) -> Result<Option<String>> {
    let _alone = alone(path);
    // (one that cannot be written never stops a write)
    let kept = crate::gui::api::backup_of(path, 0.0).ok().flatten();
    put(path, data)?;
    Ok(kept)
}

/// change(path, make): make(what is in the project now) gives what is to be
/// in it and a report; a change somebody else made meanwhile is read and
/// done again. The report and what `replace` kept. `new`: a project that is
/// not there yet is begun with {}.
pub fn change<T>(
    path: &str,
    v313: bool,
    new: bool,
    mut make: impl FnMut(Json) -> Result<(Json, T)>,
) -> Result<(T, Option<String>)> {
    let _alone = alone(path);
    for _ in 0..3 {
        let was = rev(path);
        let now = if new && !pyos::exists(path) {
            Json::Obj(vec![])
        } else {
            match crate::project::read_json(path, v313)? {
                Ok(d) => d,
                Err(e) => return crate::convertmenu::refused(&e),
            }
        };
        let (data, out) = make(now)?;
        if rev(path) == was {
            return Ok((out, replace(path, &data)?));
        }
    }
    oncemore(
        "OncemoreError",
        format!("{path} is being changed by another program, so nothing was written"),
        vec![
            ("hint", Json::str("Close the program that has it open, then try again.")),
            ("code", Json::str("save_conflict")),
        ],
    )
}

// -- an output ----------------------------------------------------------------------------

/// what a web version writes (WEB)
const WEB: [&str; 9] =
    ["disc.js", "index.html", "player.css", "player.js", "menus", "titles", "transitions", ".work", ".DS_Store"];

fn same(a: &str, b: &str) -> bool {
    match (std::fs::metadata(a), std::fs::metadata(b)) {
        (Ok(x), Ok(y)) => x.dev() == y.dev() && x.ino() == y.ino(),
        _ => realpath(a) == realpath(b),
    }
}

/// Whether `path` is `folder` or in it, by any spelling and through links.
fn inside(path: &str, folder: &str) -> bool {
    let mut at = realpath(path);
    while !same(&at, folder) {
        let up = dirname(&at);
        if up == at {
            return false;
        }
        at = up;
    }
    true
}

fn refuse<T>(message: String, hint: String, code: &str, params: Vec<(&str, &str)>) -> Result<T> {
    let params = params.into_iter().map(|(k, v)| (k.to_string(), Json::str(v))).collect();
    oncemore(
        "OncemoreError",
        message,
        vec![("hint", Json::Str(hint)), ("code", Json::str(code)), ("params", Json::Obj(params))],
    )
}

/// folder(path): refuse a folder that cannot be made, a part of its path is a file
pub fn folder(path: &str) -> Result<()> {
    let mut at = abspath(path);
    while !pyos::lexists(&at) && dirname(&at) != at {
        at = dirname(&at);
    }
    if pyos::isdir(&at) {
        return Ok(());
    }
    refuse(format!("{at} is a file, not a folder"), "Choose a folder, then try again.".into(), "not_a_folder", vec![("path", &at)])
}

/// output() of a file made from the disc `disc` (its image or its folder): never over a part of that disc. (2.0 only)
pub fn output_of_disc(path: &str, disc: &str, name: &str) -> Result<()> {
    output(path, "file", None, &[], name)?;
    let own = basename(disc.trim_end_matches('/')).to_uppercase();
    let top = if matches!(own.as_str(), "VIDEO_TS" | "BDMV") { dirname(&abspath(disc)) } else { disc.to_string() };
    let parts = ["VIDEO_TS", "AUDIO_TS", "BDMV", "CERTIFICATE", "PRIVATE"];
    let part = |n: &String| parts.contains(&n.to_uppercase().as_str()) && inside(path, &join(&top, n));
    if same(path, disc) || pyos::isdir(&top) && pyos::listdir(&top)?.iter().any(part) {
        return refuse(
            format!("{path} is part of the disc, so it is not written over"),
            "Choose another name or folder, then try again.".into(),
            "disc_file",
            vec![("path", path)],
        );
    }
    Ok(())
}

/// output(path, what, project, takes, name): whether `path` may be written
/// as an output (of `project`), asked before anything is made. `what`:
/// "file", or into a folder "dvd", "bluray", "avchd", "web" or "folder";
/// `takes`: the names of the files written there; `name`: the file name
/// proposed when a folder was given for a file.
pub fn output(path: &str, what: &str, project: Option<&Project>, takes: &[String], name: &str) -> Result<()> {
    let mut taken: Vec<String> = vec![];
    if what == "file" {
        if pyos::isdir(path) || path.ends_with('/') {
            let name = if name.is_empty() { "disc" } else { name };
            return refuse(
                format!("{path} is a folder, and one file is written"),
                format!("Give the file a name too: {}", join(path, name)),
                "is_a_folder",
                vec![("path", path)],
            );
        }
        folder(&dirname(&abspath(path)))?;
        taken.push(path.to_string());
    } else {
        folder(path)?;
        let own: &[&str] = match what {
            "dvd" => &["VIDEO_TS", "AUDIO_TS"],
            "bluray" | "uhd" => &["BDMV", "CERTIFICATE"],
            "avchd" => &["PRIVATE/AVCHD/BDMV"],
            "web" => &[""],
            _ => &[],
        };
        taken.extend(own.iter().map(|n| if n.is_empty() { path.to_string() } else { join(path, n) }));
        taken.extend(takes.iter().map(|n| join(path, n)));
        if let (Some(p), "dvd" | "bluray" | "uhd") = (project, what) {
            // (copied beside the disc's folders)
            taken.extend(p.disc.rom_files.iter().map(|r| join(path, &basename(r.trim_end_matches('/')))));
        }
    }
    let own: Vec<&String> = project
        .map_or(vec![], |p| std::iter::once(&p.path).chain(&p.files).filter(|f| pyos::exists(f)).collect());
    // (and as it is written later: "no such folder/../media" leads there all the same)
    let written: Vec<String> = taken.iter().map(|t| abspath(t)).collect();
    for t in taken.iter().chain(&written) {
        if !pyos::lexists(t) {
            continue;
        }
        for f in &own {
            if same(f, t) {
                return refuse(
                    format!("{t} is a file this project uses, so it is not written over"),
                    "Choose another name or folder, then try again.".into(),
                    "own_file",
                    vec![("path", t)],
                );
            }
            if what != "file" && inside(f, t) {
                return refuse(
                    format!("{t} would be replaced, and {f} in it is a file this project uses"),
                    "Choose another folder, then try again.".into(),
                    "own_file_in",
                    vec![("path", t), ("file", f)],
                );
            }
        }
    }
    if what == "avchd" && pyos::isdir(&taken[0]) {
        // (a camera writes another version into its index than bdmvkit: its recordings are not ours to remove)
        let head = std::fs::read(join(&taken[0], "INDEX.BDM")).unwrap_or_default();
        if !head.starts_with(b"INDX0200") {
            return refuse(
                format!("{} holds recordings oncemore did not make, and they would be deleted", taken[0]),
                "Copy them to this computer and empty the card first, or choose another folder, then try again.".into(),
                "recordings_there",
                vec![("path", &taken[0])],
            );
        }
    }
    if what == "web" && pyos::isdir(path) {
        let other = pyos::listdir(path)?.into_iter().find(|n| !WEB.contains(&n.as_str()) && !n.starts_with("._"));
        if let Some(n) = other {
            return refuse(
                format!("{path} has other files in it ({n}), and a web version takes the place of its whole folder"),
                "Choose a new folder, then try again.".into(),
                "folder_in_use",
                vec![("path", path), ("file", &n)],
            );
        }
    }
    Ok(())
}
