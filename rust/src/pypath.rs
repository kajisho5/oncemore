//! posixpath as Python's os.path has it on a Unix: the functions step 4
//! needs beyond build.rs's join, normpath and dirname.

pub use crate::build::{dirname, join, normpath};

pub fn isabs(p: &str) -> bool {
    p.starts_with('/')
}

/// os.getcwd()
pub fn cwd() -> String {
    std::env::current_dir().map(|p| p.to_string_lossy().into_owned()).unwrap_or_else(|_| "/".into())
}

/// os.path.abspath
pub fn abspath(p: &str) -> String {
    if isabs(p) {
        normpath(p)
    } else {
        normpath(&join(&cwd(), p))
    }
}

pub fn basename(p: &str) -> String {
    p.rsplit('/').next().unwrap_or(p).to_string()
}

/// os.path.splitext: (root, ext), a leading dot of the name not counted
pub fn splitext(p: &str) -> (String, String) {
    let sep = p.rfind('/').map_or(0, |i| i + 1);
    let name = &p[sep..];
    let dot = name.rfind('.');
    match dot {
        Some(d) if name[..d].chars().any(|c| c != '.') => {
            (p[..sep + d].to_string(), name[d..].to_string())
        }
        _ => (p.to_string(), String::new()),
    }
}

/// os.path.relpath(path, start) of two absolute or relative paths
pub fn relpath(path: &str, start: &str) -> String {
    let a = abspath(path);
    let b = abspath(start);
    let pa: Vec<&str> = a.split('/').filter(|x| !x.is_empty()).collect();
    let pb: Vec<&str> = b.split('/').filter(|x| !x.is_empty()).collect();
    let common = pa.iter().zip(&pb).take_while(|(x, y)| x == y).count();
    let mut parts: Vec<&str> = vec![".."; pb.len() - common];
    parts.extend(&pa[common..]);
    if parts.is_empty() {
        ".".into()
    } else {
        parts.join("/")
    }
}

/// os.path.expanduser with `home` for "~"
pub fn expanduser(p: &str, home: &str) -> String {
    if p.starts_with('~') && (p.len() == 1 || p.as_bytes()[1] == b'/') {
        let out = home.trim_end_matches('/').to_string() + &p[1..];
        if out.is_empty() {
            "/".into()
        } else {
            out
        }
    } else {
        p.to_string()
    }
}

/// The OSError Python raises for an I/O error on `path`: its class by the
/// error number, "[Errno n] what: 'path'".
pub fn os_error(e: &std::io::Error, path: &str) -> crate::errors::PyErr {
    let n = e.raw_os_error().unwrap_or(0);
    let kind = match n {
        2 => "FileNotFoundError",
        13 | 1 => "PermissionError",
        20 => "NotADirectoryError",
        21 => "IsADirectoryError",
        _ => "OSError",
    };
    let text = e.to_string();
    let what = text.split(" (os error").next().unwrap_or(&text).to_string();
    crate::errors::PyErr {
        kind: kind.into(),
        message: format!("[Errno {n}] {what}: {}", crate::py::repr_str(path)),
    }
}

/// open(path, "rb"): a folder is refused as Python refuses it
pub fn open_rb(path: &str) -> crate::errors::Result<std::fs::File> {
    if std::fs::metadata(path).is_ok_and(|m| m.is_dir()) {
        return Err(crate::errors::PyErr {
            kind: "IsADirectoryError".into(),
            message: format!("[Errno 21] Is a directory: {}", crate::py::repr_str(path)),
        });
    }
    std::fs::File::open(path).map_err(|e| os_error(&e, path))
}

/// f.seek(at); f.read(size): fewer bytes at the end of the file
pub fn read_at(f: &mut std::fs::File, at: u64, size: u64) -> crate::errors::Result<Vec<u8>> {
    use std::io::{Read, Seek, SeekFrom};
    let mut out = vec![];
    f.seek(SeekFrom::Start(at)).map_err(|e| os_error(&e, ""))?;
    f.take(size).read_to_end(&mut out).map_err(|e| os_error(&e, ""))?;
    Ok(out)
}
