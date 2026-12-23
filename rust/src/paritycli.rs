//! The command line's entry points (DECISIONS §417): `oncemore-core cli
//! ARGS` runs it as `oncemore ARGS` (and so does the binary when it is
//! named `oncemore`); `oncemore-core cli-as X.Y.Z ARGS` copies the
//! argparse of that Python (for the parity test); and the parity driver's
//! "cli.parse" and "cli.run" cases.

use std::io::Write;

use oncemore_core::argparse::{Flavor, Io};
use oncemore_core::cli;
use oncemore_core::clirun::{self, Env};

/// shutil.get_terminal_size().columns: $COLUMNS when it is a number above
/// 0, else the terminal's, else 80.
pub fn columns() -> i64 {
    if let Ok(c) = std::env::var("COLUMNS") {
        if let Ok(n) = oncemore_core::py::int_text(&c) {
            if let Ok(n) = n.parse::<i64>() {
                if n > 0 {
                    return n;
                }
            }
        }
    }
    terminal_columns().unwrap_or(80)
}

#[cfg(unix)]
fn terminal_columns() -> Option<i64> {
    #[repr(C)]
    struct Winsize {
        rows: u16,
        cols: u16,
        x: u16,
        y: u16,
    }
    extern "C" {
        fn ioctl(fd: i32, request: std::ffi::c_ulong, ...) -> i32;
    }
    #[cfg(target_os = "macos")]
    const TIOCGWINSZ: std::ffi::c_ulong = 0x4008_7468;
    #[cfg(not(target_os = "macos"))]
    const TIOCGWINSZ: std::ffi::c_ulong = 0x5413;
    let mut w = Winsize { rows: 0, cols: 0, x: 0, y: 0 };
    // (sys.__stdout__'s terminal, as shutil asks it)
    let r = unsafe { ioctl(1, TIOCGWINSZ, &mut w as *mut Winsize) };
    if r == 0 && w.cols > 0 {
        Some(w.cols as i64)
    } else {
        None
    }
}

#[cfg(not(unix))]
fn terminal_columns() -> Option<i64> {
    None
}

fn tty(fd: i32) -> bool {
    extern "C" {
        fn isatty(fd: i32) -> i32;
    }
    unsafe { isatty(fd) == 1 }
}

/// The command line on this process's own arguments, environment and
/// streams: its exit status.
pub fn main(args: &[String], flavor: Flavor, python: &str) -> i32 {
    let mut env = Env::from_process(flavor, columns(), tty(2));
    env.live = true;
    env.python = python.into();
    let mut io = Io::default();
    let code = clirun::run(args, &env, &mut io);
    let _ = std::io::stdout().write_all(io.out.as_bytes());
    let _ = std::io::stdout().flush();
    let _ = std::io::stderr().write_all(io.err.as_bytes());
    code
}

fn flavor_of(v: &str) -> Flavor {
    let v: Vec<i64> = v.split('.').map(|x| x.parse().unwrap_or(0)).collect();
    let g = |i: usize| v.get(i).copied().unwrap_or(0);
    Flavor::of(g(0), g(1), g(2))
}

/// Runs the command line when the process is asked to: `cli ARGS`,
/// `cli-as X.Y.Z ARGS`, or a binary named `oncemore`. `ONCEMORE_SEED`
/// (the parity test's) seeds the random numbers.
pub fn entry(argv: &[String]) -> Option<i32> {
    let name = argv.first().map(|a| oncemore_core::pypath::basename(a)).unwrap_or_default();
    if name == cli::PROG {
        return Some(main(&argv[1..], Flavor::default_flavor(), "none"));
    }
    match argv.get(1).map(String::as_str) {
        Some("cli") => Some(main(&argv[2..], Flavor::default_flavor(), "none")),
        Some("cli-as") if argv.len() >= 3 => Some(main(&argv[3..], flavor_of(&argv[2]), &argv[2])),
        _ => None,
    }
}

// -- the parity driver's cases --------------------------------------------------------

use oncemore_core::errors::Result;
use oncemore_core::json::Json;

fn version(v: &Json) -> Flavor {
    let n = |i: usize| v.as_arr().and_then(|a| a.get(i)).map_or(0, |x| x.f() as i64);
    Flavor::of(n(0), n(1), n(2))
}

fn strings(v: &Json) -> Vec<String> {
    v.as_arr().map(|a| a.iter().map(Json::to_str).collect()).unwrap_or_default()
}

fn copytree(src: &str, dst: &str) -> std::io::Result<()> {
    std::fs::create_dir_all(dst)?;
    let mut names: Vec<_> = std::fs::read_dir(src)?.filter_map(|e| e.ok()).collect();
    names.sort_by_key(|e| e.file_name());
    for e in names {
        let from = e.path();
        let to = std::path::Path::new(dst).join(e.file_name());
        let kind = std::fs::symlink_metadata(&from)?.file_type();
        if kind.is_symlink() {
            std::os::unix::fs::symlink(std::fs::read_link(&from)?, &to)?;
        } else if kind.is_dir() {
            copytree(&from.to_string_lossy(), &to.to_string_lossy())?;
        } else {
            std::fs::copy(&from, &to)?;
        }
    }
    Ok(())
}

/// {relative path: sha256 of the file, or "dir"}, sorted
/// re.sub(rb'"created": "[^"]*"', b'"created": "TIME"', data)
fn created_said(data: &[u8]) -> Vec<u8> {
    let key = b"\"created\": \"";
    let mut out = vec![];
    let mut i = 0;
    while i < data.len() {
        if data[i..].starts_with(key) {
            if let Some(end) = data[i + key.len()..].iter().position(|&c| c == b'"') {
                out.extend_from_slice(b"\"created\": \"TIME\"");
                i += key.len() + end + 1;
                continue;
            }
        }
        out.push(data[i]);
        i += 1;
    }
    out
}

fn listing(root: &str) -> Json {
    fn walk(root: &std::path::Path, rel: &str, out: &mut Vec<(String, Json)>) {
        let dir = root.join(rel);
        let mut names: Vec<String> = std::fs::read_dir(&dir)
            .map(|r| r.filter_map(|e| e.ok()).map(|e| e.file_name().to_string_lossy().into_owned()).collect())
            .unwrap_or_default();
        names.sort();
        for n in names {
            let mut r = if rel.is_empty() { n.clone() } else { format!("{rel}/{n}") };
            let p = root.join(&r);
            // (a project kept before it is written: the time in its name is the clock's)
            if rel.rsplit('/').next() == Some(".oncemore-backup") && n.starts_with("project-") && n.len() > 23 {
                r = format!("{rel}/project-TIME{}", &n[23..]);
            }
            let meta = std::fs::symlink_metadata(&p);
            if meta.as_ref().is_ok_and(|m| m.is_dir()) {
                out.push((r.clone(), Json::str("dir")));
                walk(root, &r, out);
            } else {
                if n == "manifest.json" {
                    // (a project template's: the time it was saved, the clock's; step 9c)
                    let mut h = oncemore_core::sha256::Sha256::new();
                    h.update(&created_said(&std::fs::read(&p).unwrap_or_default()));
                    out.push((r, Json::Str(h.hex())));
                } else {
                    let hex = oncemore_core::sha256::file_hex(&p).unwrap_or_else(|_| oncemore_core::sha256::hex_of(b""));
                    out.push((r, Json::Str(hex)));
                }
            }
        }
    }
    let mut out = vec![];
    walk(std::path::Path::new(root), "", &mut out);
    out.sort_by(|a, b| a.0.cmp(&b.0));
    Json::Obj(out)
}

/// "cli.parse" (argv, columns, python) and "cli.run" (argv, env)
pub fn call(f: &str, args: &[Json]) -> Result<Json> {
    let a = |i: usize| args.get(i).cloned().unwrap_or(Json::Null);
    let mut io = Io::default();
    let field = |pairs: Vec<(&str, Json)>| Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect());
    match f {
        "cli.parse" => {
            let (code, ns) = match cli::parse(&strings(&a(0)), version(&a(2)), a(1).f() as i64, &mut io) {
                Ok(ns) => (0, Json::Obj(ns.items)),
                Err(s) => (s.0, Json::Null),
            };
            Ok(field(vec![("code", Json::Int(code as i64)), ("out", Json::Str(io.out)), ("err", Json::Str(io.err)), ("ns", ns)]))
        }
        "cli.run" => {
            let e = a(1);
            let g = |k: &str| e.get(k).cloned().unwrap_or(Json::Null);
            let s = |k: &str| g(k).as_str().map(String::from);
            let cwd = s("cwd").unwrap_or_default();
            let _ = std::fs::remove_dir_all(&cwd);
            copytree(&s("template").unwrap_or_default(), &cwd).map_err(|x| oncemore_core::pypath::os_error(&x, &cwd))?;
            let env = Env {
                flavor: version(&g("python")),
                columns: g("columns").f() as i64,
                home: s("home").unwrap_or_default(),
                font: s("font").filter(|f| !f.is_empty()),
                cache: s("cache").filter(|f| !f.is_empty()),
                config_dir: s("config_dir").unwrap_or_default(),
                seed: g("seed").f() as i64,
                stderr_tty: false,
                live: false,
                python: "none".into(),
            };
            let old = std::env::current_dir().ok();
            std::env::set_current_dir(&cwd).map_err(|x| oncemore_core::pypath::os_error(&x, &cwd))?;
            let code = clirun::run(&strings(&a(0)), &env, &mut io);
            if let Some(o) = old {
                let _ = std::env::set_current_dir(o);
            }
            Ok(field(vec![
                ("code", Json::Int(code as i64)),
                ("out", Json::Str(io.out)),
                ("err", Json::Str(io.err)),
                ("files", listing(&cwd)),
            ]))
        }
        _ => oncemore_core::errors::raise("KeyError", oncemore_core::py::repr_str(f)),
    }
}
