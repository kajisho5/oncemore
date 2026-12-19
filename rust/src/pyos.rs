//! The os and shutil calls the step 6 modules make, with Python's errors:
//! the class by the error number and "[Errno n] what: 'path'" (or
//! "'src' -> 'dst'" for the calls of two paths).

use crate::errors::{PyErr, Result};
use crate::py::repr_str;
use crate::pypath::{join, os_error};

fn os_error2(e: &std::io::Error, src: &str, dst: &str) -> PyErr {
    let mut err = os_error(e, src);
    err.message = format!("{} -> {}", err.message, repr_str(dst));
    err
}

pub fn isdir(p: &str) -> bool {
    std::fs::metadata(p).is_ok_and(|m| m.is_dir())
}

pub fn isfile(p: &str) -> bool {
    std::fs::metadata(p).is_ok_and(|m| m.is_file())
}

pub fn exists(p: &str) -> bool {
    std::fs::metadata(p).is_ok()
}

/// os.path.lexists
pub fn lexists(p: &str) -> bool {
    std::fs::symlink_metadata(p).is_ok()
}

/// os.path.getsize
pub fn getsize(p: &str) -> Result<i64> {
    std::fs::metadata(p).map(|m| m.len() as i64).map_err(|e| os_error(&e, p))
}

/// os.makedirs(p, exist_ok=...): each missing folder made in turn, so a
/// failure names the folder that could not be made, as Python's does
pub fn makedirs(p: &str, exist_ok: bool) -> Result<()> {
    let (mut head, mut tail) = split(p);
    if tail.is_empty() {
        (head, tail) = split(&head);
    }
    if !head.is_empty() && !tail.is_empty() && !exists(&head) {
        match makedirs(&head, exist_ok) {
            Err(e) if e.kind != "FileExistsError" => return Err(e),
            _ => {}
        }
        if tail == "." {
            return Ok(());
        }
    }
    match std::fs::create_dir(p) {
        Ok(()) => Ok(()),
        Err(e) => {
            if !exist_ok || !isdir(p) {
                let mut err = os_error(&e, p);
                if e.raw_os_error() == Some(17) {
                    err.kind = "FileExistsError".into();
                }
                Err(err)
            } else {
                Ok(())
            }
        }
    }
}

/// os.path.split(p)
fn split(p: &str) -> (String, String) {
    let i = p.rfind('/').map_or(0, |i| i + 1);
    let (head, tail) = (&p[..i], &p[i..]);
    let trimmed = head.trim_end_matches('/');
    let head = if trimmed.is_empty() { head } else { trimmed };
    (head.to_string(), tail.to_string())
}

/// os.replace(src, dst)
pub fn replace(src: &str, dst: &str) -> Result<()> {
    std::fs::rename(src, dst).map_err(|e| os_error2(&e, src, dst))
}

/// os.remove(p)
pub fn remove(p: &str) -> Result<()> {
    std::fs::remove_file(p).map_err(|e| os_error(&e, p))
}

/// os.link(src, dst)
pub fn link(src: &str, dst: &str) -> Result<()> {
    std::fs::hard_link(src, dst).map_err(|e| os_error2(&e, src, dst))
}

/// os.symlink(src, dst)
pub fn symlink(src: &str, dst: &str) -> Result<()> {
    std::os::unix::fs::symlink(src, dst).map_err(|e| os_error2(&e, src, dst))
}

/// shutil.copyfile / copy2 (the bytes; copy2's times are kept too)
pub fn copy(src: &str, dst: &str, times: bool) -> Result<()> {
    std::fs::copy(src, dst).map_err(|e| os_error2(&e, src, dst))?;
    if times {
        if let Ok(m) = std::fs::metadata(src) {
            let t = std::fs::FileTimes::new();
            let t = match m.accessed() {
                Ok(a) => t.set_accessed(a),
                Err(_) => t,
            };
            let t = match m.modified() {
                Ok(a) => t.set_modified(a),
                Err(_) => t,
            };
            if let Ok(f) = std::fs::File::options().write(true).open(dst) {
                let _ = f.set_times(t);
            }
        }
    }
    Ok(())
}

/// shutil.rmtree(p, ignore_errors=True)
pub fn rmtree(p: &str) {
    if std::fs::symlink_metadata(p).is_ok_and(|m| m.is_dir()) {
        let _ = std::fs::remove_dir_all(p);
    }
}

/// os.listdir(p) (in the order the names sort, which the callers do)
pub fn listdir(p: &str) -> Result<Vec<String>> {
    let mut out = vec![];
    for e in std::fs::read_dir(p).map_err(|e| os_error(&e, p))? {
        let e = e.map_err(|e| os_error(&e, p))?;
        out.push(e.file_name().to_string_lossy().into_owned());
    }
    out.sort();
    Ok(out)
}

/// Every file under `root` (os.walk's files, any order).
pub fn walk_files(root: &str) -> Vec<String> {
    let mut out = vec![];
    let mut stack = vec![root.to_string()];
    while let Some(d) = stack.pop() {
        if let Ok(names) = listdir(&d) {
            for n in names {
                let p = join(&d, &n);
                match std::fs::symlink_metadata(&p) {
                    Ok(m) if m.is_dir() => stack.push(p),
                    Ok(_) => out.push(p),
                    Err(_) => {}
                }
            }
        }
    }
    out
}

/// open(p, "wb").write(data)
pub fn write(p: &str, data: &[u8]) -> Result<()> {
    std::fs::write(p, data).map_err(|e| os_error(&e, p))
}

/// os.getpid() and threading.get_ident() as a temporary file names them;
/// the parity driver takes the pair out of what it records.
pub fn pid_tid() -> String {
    format!("{}-1", std::process::id())
}

pub fn pid() -> String {
    std::process::id().to_string()
}

/// tempfile.mkdtemp(prefix=...)
pub fn mkdtemp(prefix: &str) -> Result<String> {
    let base = std::env::var("TMPDIR").unwrap_or_else(|_| "/tmp".into());
    let seed = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos());
    for k in 0..1000u128 {
        let mut x = seed.wrapping_add(k).wrapping_mul(6364136223846793005) ^ std::process::id() as u128;
        let mut name = String::new();
        for _ in 0..8 {
            name.push(b"abcdefghijklmnopqrstuvwxyz0123456789_"[(x % 37) as usize] as char);
            x /= 37;
        }
        let p = join(&base, &format!("{prefix}{name}"));
        if std::fs::create_dir(&p).is_ok() {
            return Ok(p);
        }
    }
    Err(PyErr { kind: "FileExistsError".into(), message: "No usable temporary directory name found".into() })
}
