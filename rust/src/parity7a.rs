//! The parity driver's functions of step 7a (DECISIONS §413): tools,
//! settings, captions, encode, later, contract and silencechapters, as
//! tests/rust_parity_cli7a.py runs them for the Python package.
//!
//! A case that touches the computer is given a world: its folder, its
//! variables, the platform, the programs there and their answers in order.
//! The World host records how each program is started (command line,
//! folder, changed variables, streams, text mode, time limit) and gives the
//! case's answer, as the Python driver's stand-in for subprocess.Popen
//! does. dvdcc (captions) and the menu fonts (silencechapters) are the
//! case's too.

use std::cell::RefCell;
use std::collections::VecDeque;
use std::sync::{Arc, Mutex};

use oncemore_core::captions::{self, Dvdcc};
use oncemore_core::encode::{self, EDisc, ETitle, Encoder, Fit, FitOpts, PlanItem};
use oncemore_core::errors::{oncemore, raise, PyErr, Result};
use oncemore_core::json::{self, Json};
use oncemore_core::labels::Font;
use oncemore_core::pypath::join;
use oncemore_core::silencechapters::{self as sc, Fonts, PlanArgs};
use oncemore_core::tools::{self, CancelToken, Io, Ran, RunOpts, Spawn, Tools};
use oncemore_core::{contract, later, py, pyos, settings};

use crate::parity6::{caught, obj, oerr, write_files};

/// the parity7a driver's modules
pub const STEP7A: [&str; 7] = ["tools.", "settings.", "captions.", "encode.", "later.", "contract.", "silencechapters."];

fn a(args: &[Json], i: usize) -> Json {
    args.get(i).cloned().unwrap_or(Json::Null)
}

fn s(v: &Json) -> String {
    v.as_str().map(str::to_string).unwrap_or_else(|| v.to_str())
}

fn opt_s(v: &Json) -> Option<String> {
    v.as_str().map(str::to_string)
}

fn arr(v: &Json) -> Vec<Json> {
    v.as_arr().cloned().unwrap_or_default()
}

fn strings(v: &Json) -> Vec<String> {
    arr(v).iter().map(s).collect()
}

fn fl(x: f64) -> Json {
    Json::Float(x)
}

fn opt_f(x: Option<f64>) -> Json {
    x.map_or(Json::Null, Json::Float)
}

fn i(v: &Json) -> i64 {
    match v {
        Json::Int(x) => *x,
        other => other.f() as i64,
    }
}

fn strs<S: AsRef<str>>(v: &[S]) -> Json {
    Json::Arr(v.iter().map(|x| Json::str(x.as_ref())).collect())
}

// -- the world -----------------------------------------------------------------------

pub(crate) struct World {
    pub(crate) root: String,
    env: Vec<(String, String)>,
    pub(crate) platform: String,
    files: Vec<String>,
    exec: Vec<String>,
    writable: Vec<String>,
    which: Vec<(String, String)>,
    bundled: String,
    uname: [String; 4],
    answers: VecDeque<Json>,
    runs: Vec<Json>,
    n: usize,
    minor: i64,
}

impl World {
    pub(crate) fn new(spec: &Json) -> World {
        let root = spec.get("root").map_or(String::new(), s);
        let mut env = vec![
            ("HOME".to_string(), join(&root, "home")),
            ("ONCEMORE_CONFIG".to_string(), join(&root, "config")),
            ("PATH".to_string(), "/usr/bin:/bin".to_string()),
        ];
        if let Some(Json::Obj(items)) = spec.get("env") {
            for (k, v) in items {
                env.retain(|(n, _)| n != k);
                if let Json::Str(v) = v {
                    env.push((k.clone(), v.clone()));
                }
            }
        }
        let list = |k: &str| strings(&spec.get(k).cloned().unwrap_or(Json::Null));
        let which = match spec.get("which") {
            Some(Json::Obj(items)) => items.iter().map(|(k, v)| (k.clone(), s(v))).collect(),
            _ => vec![],
        };
        let u = list("uname");
        let uname = if u.len() == 4 {
            [u[0].clone(), u[1].clone(), u[2].clone(), u[3].clone()]
        } else {
            ["Linux".into(), "6.1".into(), "x86_64".into(), "3.11.9".into()]
        };
        World {
            root,
            env,
            platform: spec.get("platform").and_then(|p| p.as_str()).unwrap_or("linux").to_string(),
            files: list("files"),
            exec: list("exec"),
            writable: list("writable"),
            which,
            bundled: spec
                .get("bundled")
                .and_then(|b| b.as_str())
                .unwrap_or("/Applications/Oncemore.app/Contents/Resources/ffmpeg")
                .to_string(),
            uname,
            answers: arr(&spec.get("answers").cloned().unwrap_or(Json::Null)).into(),
            runs: vec![],
            n: 0,
            minor: spec.get("minor").map_or(13, i),
        }
    }

    fn comp(&self) -> bool {
        self.minor >= 12
    }
}

impl settings::Env for World {
    fn getenv(&self, name: &str) -> Option<String> {
        self.env.iter().find(|(k, _)| k == name).map(|(_, v)| v.clone())
    }

    fn platform(&self) -> String {
        self.platform.clone()
    }
}

fn io_json(x: &Io) -> Json {
    match x {
        Io::Inherit => Json::str("inherit"),
        Io::Pipe => Json::str("pipe"),
        Io::DevNull => Json::str("devnull"),
        Io::Stdout => Json::str("stdout"),
        Io::File(p) => obj(vec![("file", Json::str(p))]),
    }
}

fn not_there(p: &str) -> PyErr {
    PyErr {
        kind: "FileNotFoundError".into(),
        message: format!("[Errno 2] No such file or directory: {}", py::repr_str(p)),
    }
}

fn append(p: &str, data: &[u8]) {
    use std::io::Write;
    if let Ok(mut f) = std::fs::OpenOptions::new().append(true).create(true).open(p) {
        let _ = f.write_all(String::from_utf8_lossy(data).as_bytes());
    }
}

impl tools::Host for World {
    fn isfile(&self, p: &str) -> bool {
        self.files.iter().any(|f| f == p) || pyos::isfile(p)
    }

    fn executable(&self, p: &str) -> bool {
        self.exec.iter().any(|f| f == p)
    }

    fn writable(&self, p: &str) -> bool {
        self.writable.iter().any(|f| f == p)
    }

    fn which(&self, name: &str) -> Option<String> {
        self.which.iter().find(|(k, _)| k == name).map(|(_, v)| v.clone())
    }

    fn bundled_dir(&self) -> String {
        self.bundled.clone()
    }

    fn uname(&self) -> [String; 4] {
        self.uname.clone()
    }

    fn spawn(&mut self, sp: &Spawn, each: Option<&mut dyn FnMut(&[u8])>) -> Result<Ran> {
        let env = if sp.env.is_empty() {
            Json::Null
        } else {
            let mut d: Vec<(String, String)> = sp
                .env
                .iter()
                .filter(|(k, v)| settings::Env::getenv(self, k).as_deref() != Some(v.as_str()))
                .cloned()
                .collect();
            d.sort();
            Json::Arr(d.into_iter().map(|(k, v)| Json::Arr(vec![Json::Str(k), Json::Str(v)])).collect())
        };
        let ans = self.answers.pop_front().unwrap_or(Json::Obj(vec![]));
        let cwd_bad = sp.cwd.as_deref().is_some_and(|d| !pyos::isdir(d));
        let missing = ans.get("missing").is_some_and(|m| m.truthy());
        let timeout = if cwd_bad || missing { Json::Null } else { sp.timeout.clone().unwrap_or(Json::Null) };
        self.runs.push(obj(vec![
            ("cmd", strs(&sp.cmd)),
            ("cwd", sp.cwd.as_deref().map_or(Json::Null, Json::str)),
            ("env", env),
            ("stdin", io_json(&sp.stdin)),
            ("stdout", io_json(&sp.stdout)),
            ("stderr", io_json(&sp.stderr)),
            ("text", Json::Bool(sp.text)),
            ("timeout", timeout),
        ]));
        if cwd_bad {
            return Err(not_there(sp.cwd.as_deref().unwrap_or("")));
        }
        if missing {
            return Err(not_there(&sp.cmd[0]));
        }
        let last = sp.cmd.last().cloned().unwrap_or_default();
        let abs = oncemore_core::pypath::isabs(&last);
        let w_ans = ans.get("write").filter(|_| abs || sp.cwd.as_deref().is_some_and(|c| !c.is_empty()));
        if let Some(w) = w_ans {
            let p = if abs { last } else { join(sp.cwd.as_deref().unwrap(), &last) };
            if let Ok(f) = std::fs::File::create(&p) {
                match w {
                    Json::Obj(_) => {
                        let _ = f.set_len(w.get("size").map_or(0, i) as u64);
                    }
                    other => {
                        use std::io::Write;
                        let mut f = f;
                        let _ = f.write_all(s(other).as_bytes());
                    }
                }
            }
        }
        let mut out = ans.get("out").map(|o| s(o).into_bytes()).unwrap_or_default();
        if let Some(Json::Arr(v)) = ans.get("out_f32") {
            out = v.iter().flat_map(|x| (x.f() as f32).to_le_bytes()).collect();
        }
        if let Some(Json::Str(h)) = ans.get("out_hex") {
            // (bytes, step 8b: an H.264 stream; DECISIONS §420)
            out = (0..h.len() / 2).filter_map(|k| u8::from_str_radix(&h[2 * k..2 * k + 2], 16).ok()).collect();
        }
        let mut err = ans.get("err").map(|o| s(o).into_bytes()).unwrap_or_default();
        if sp.stderr == Io::Stdout {
            out.extend(std::mem::take(&mut err));
        }
        for (dest, data) in [(&sp.stdout, &out), (&sp.stderr, &err)] {
            if let Io::File(p) = dest {
                append(p, data);
            }
        }
        let out = if sp.stdout == Io::Pipe { out } else { vec![] };
        let err = if sp.stderr == Io::Pipe { err } else { vec![] };
        if let Some(cb) = each {
            if !out.is_empty() {
                cb(&out);
            }
        }
        let timed = ans.get("timeout").is_some_and(|t| t.truthy());
        let rc = if timed && sp.timeout.is_some() { None } else { Some(ans.get("rc").map_or(0, i)) };
        Ok(Ran { rc, out, err, stalled: false })
    }

    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        self.n += 1;
        let p = join(&self.root, &format!("{prefix}{}", self.n));
        std::fs::create_dir(&p).map_err(|e| oncemore_core::pypath::os_error(&e, &p))?;
        Ok(p)
    }

    fn monotonic(&self) -> f64 {
        0.0
    }

    fn compensated(&self) -> bool {
        self.comp()
    }

    fn py313(&self) -> bool {
        self.minor >= 13
    }
}

/// Every file (its size, and its text when short UTF-8) and folder under root.
pub(crate) fn listing(root: &str) -> Json {
    let mut out: Vec<(String, Json, Json)> = vec![];
    fn walk(root: &str, rel: &str, out: &mut Vec<(String, Json, Json)>) {
        let dir = if rel.is_empty() { root.to_string() } else { join(root, rel) };
        let Ok(rd) = std::fs::read_dir(&dir) else { return };
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().into_owned();
            let r = if rel.is_empty() { name.clone() } else { join(rel, &name) };
            let p = join(&dir, &name);
            if std::fs::metadata(&p).map(|m| m.is_dir()).unwrap_or(false) {
                out.push((r.clone(), Json::Null, Json::Null));
                walk(root, &r, out);
            } else {
                let size = std::fs::metadata(&p).map(|m| m.len()).unwrap_or(0);
                let text = if size <= 4096 {
                    std::fs::read(&p).ok().and_then(|b| String::from_utf8(b).ok()).map_or(Json::Null, Json::Str)
                } else {
                    Json::Null
                };
                out.push((r, Json::Int(size as i64), text));
            }
        }
    }
    walk(root, "", &mut out);
    out.sort_by(|x, y| x.0.cmp(&y.0));
    Json::Arr(out.into_iter().map(|(r, sz, t)| Json::Arr(vec![Json::Str(r), sz, t])).collect())
}

pub(crate) fn free(v: Json, root: &str) -> Json {
    let text = json::dumps(&v);
    let r = json::dumps(&Json::str(root));
    json::parse(&text.replace(&r[1..r.len() - 1], "{folder}")).unwrap_or(Json::Null)
}

/// A function of a world: (world, files, *args); the result, the
/// programs run, and the folder afterwards.
pub(crate) fn on_world(args: &[Json], f: impl FnOnce(&mut World, &[Json]) -> Result<Json>) -> Result<Json> {
    let spec = a(args, 0);
    let mut w = World::new(&spec);
    write_files(&w.root, &a(args, 1))?;
    let r = f(&mut w, &args[2.min(args.len())..])?;
    let out = obj(vec![("result", r), ("runs", Json::Arr(std::mem::take(&mut w.runs))), ("files", listing(&w.root))]);
    Ok(free(out, &w.root))
}

// -- tools -------------------------------------------------------------------------------

fn tools_one(t: &mut Tools, name: &str, args: &[Json]) -> Result<Json> {
    let opt = |v: &Json| opt_s(v);
    Ok(match name {
        "find" => t.find(&s(&a(args, 0))).map_or(Json::Null, Json::Str),
        "version" => t.version(&s(&a(args, 0))).map_or(Json::Null, Json::Str),
        "has_filter" => Json::Bool(t.has_filter(&s(&a(args, 0)), opt(&a(args, 1)).as_deref())),
        "has_encoder" => Json::Bool(t.has_encoder(&s(&a(args, 0)), opt(&a(args, 1)).as_deref())),
        "drawtext_option" => Json::Bool(t.drawtext_option(&s(&a(args, 0)), opt(&a(args, 1)).as_deref())),
        "has_drawtext" => Json::Bool(t.has_drawtext(opt(&a(args, 0)).as_deref())),
        "iso_tool" => {
            let (n, p) = t.iso_tool(&s(&a(args, 0)));
            Json::Arr(vec![n.map_or(Json::Null, Json::Str), p.map_or(Json::Null, Json::Str)])
        }
        "require" => {
            let names = strings(&a(args, 0));
            let names: Vec<&str> = names.iter().map(String::as_str).collect();
            t.require(&names, a(args, 1).truthy(), a(args, 2).truthy(), &s(&a(args, 3)))?;
            Json::Null
        }
        "doctor" => t.doctor(),
        "is_macos" => Json::Bool(t.is_macos()),
        "install_hint" => Json::Str(t.install_hint(&strings(&a(args, 0)))),
        "reset_cache" => {
            t.reset_cache();
            Json::Null
        }
        "still_input" => strs(&tools::still_input(&s(&a(args, 0)))),
        "tail" => {
            let n = i(&a(args, 1));
            let text = opt_s(&a(args, 0)).unwrap_or_default();
            if n <= 0 {
                // (parts[-0:] is every line; parts[-2:] of a negative count: all but the first two)
                let parts = oncemore_core::chapterfile::splitlines(oncemore_core::unicode::strip(&text));
                let k = (-n) as usize;
                let from = if n == 0 { 0 } else { k.min(parts.len()) };
                Json::Str(parts[from..].join("\n"))
            } else {
                Json::Str(tools::tail(&text, n as usize))
            }
        }
        "quote" => Json::Str(tools::quote(&s(&a(args, 0)))),
        "failed" => {
            let details = match a(args, 3) {
                Json::Obj(items) => items,
                _ => vec![],
            };
            oerr(&tools::failed(&s(&a(args, 0)), &s(&a(args, 1)), opt_s(&a(args, 2)).as_deref(), details))
        }
        "os_failure" => {
            match tools::os_failure(&*t.host, i(&a(args, 0)), opt_s(&a(args, 1)).as_deref()) {
                Some(e) => oerr(&e),
                None => Json::Null,
            }
        }
        _ => return raise("ValueError", name.to_string()),
    })
}

fn tools_calls(w: &mut World, args: &[Json]) -> Result<Json> {
    let mut t = Tools::new(w);
    let mut out = vec![];
    for c in arr(&a(args, 0)) {
        let c = arr(&c);
        let name = s(&c[0]);
        out.push(caught(tools_one(&mut t, &name, &c[1..])));
    }
    Ok(Json::Arr(out))
}

fn tools_run(w: &mut World, args: &[Json]) -> Result<Json> {
    let cmd = strings(&a(args, 0));
    let o = a(args, 1);
    let token = a(args, 2);
    let got: RefCell<Vec<Json>> = RefCell::new(vec![]);
    let mut on = |p: &str| got.borrow_mut().push(Json::str(p));
    let dev = |k: &str| (o.get(k).and_then(|x| x.as_str()) == Some("devnull")).then_some(Io::DevNull);
    let env = match o.get("env") {
        Some(Json::Obj(items)) => items.iter().map(|(k, v)| (k.clone(), s(v))).collect(),
        _ => vec![],
    };
    let opts = RunOpts {
        cwd: o.get("cwd").and_then(opt_s_ref),
        env,
        stdin: dev("stdin"),
        stdout: dev("stdout"),
        log: o.get("log").and_then(opt_s_ref),
        what: o.get("what").and_then(opt_s_ref),
        timeout: o.get("timeout").cloned(),
        on_output: if o.get("on_output").is_some_and(|x| x.truthy()) { Some(&mut on) } else { None },
    };
    let mut t = Tools::new(w);
    let go = |t: &mut Tools, opts: RunOpts| -> Result<Json> {
        let p = tools::run(t, &cmd, opts)?;
        let text = |b: &Option<Vec<u8>>| b.as_ref().map_or(Json::Null, |b| Json::Str(String::from_utf8_lossy(b).into_owned()));
        Ok(obj(vec![
            ("returncode", Json::Int(p.returncode)),
            ("stdout", text(&p.stdout)),
            ("stderr", text(&p.stderr)),
        ]))
    };
    let r = if token.truthy() {
        let tok = Arc::new(CancelToken::new(false, Box::new(|| 0.0)));
        if token.as_str() == Some("cancelled") {
            tok.cancel();
        }
        caught(tools::cancellable(Some(tok), || go(&mut t, opts)))
    } else {
        caught(go(&mut t, opts))
    };
    drop(t);
    Ok(obj(vec![("run", r), ("output", Json::Arr(got.into_inner()))]))
}

fn opt_s_ref(v: &Json) -> Option<String> {
    opt_s(v)
}

fn tools_token(args: &[Json]) -> Result<Json> {
    let now = Arc::new(Mutex::new(0.0f64));
    let n2 = now.clone();
    let tok = Arc::new(CancelToken::new(a(args, 1).truthy(), Box::new(move || *n2.lock().unwrap_or_else(std::sync::PoisonError::into_inner))));
    let mut out = vec![];
    for op in arr(&a(args, 0)) {
        let op = arr(&op);
        let k = s(&op[0]);
        let r: Result<Json> = (|| {
            Ok(match k.as_str() {
                "at" => {
                    *now.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = op[1].f();
                    Json::Null
                }
                "clock" => fl(tok.clock(op.get(1).map(|x| x.f()))),
                "pause" => Json::Bool(tok.pause()),
                "resume" => {
                    tok.resume();
                    Json::Null
                }
                "cancel" => {
                    tok.cancel();
                    Json::Null
                }
                "check" => {
                    tok.check()?;
                    Json::Null
                }
                "set_low" => {
                    tok.set_low(op[1].truthy());
                    Json::Null
                }
                "paused" => Json::Bool(tok.paused()),
                "pausable" => Json::Bool(tok.pausable()),
                "low" => Json::Bool(tok.low()),
                "cancelled" => Json::Bool(tok.cancelled()),
                "check_cancelled" => {
                    tools::cancellable(Some(tok.clone()), tools::check_cancelled)?;
                    Json::Null
                }
                "outside" => {
                    tools::check_cancelled()?;
                    Json::Arr(vec![Json::Bool(tools::current_token().is_none()), Json::Null])
                }
                "enter" => {
                    tok.enter_unpausable()?;
                    Json::Null
                }
                "exit" => {
                    tok.exit_unpausable();
                    Json::Null
                }
                other => return raise("ValueError", other.to_string()),
            })
        })();
        out.push(caught(r));
    }
    Ok(Json::Arr(out))
}

// -- settings ---------------------------------------------------------------------------------

fn settings_one(w: &World, name: &str, args: &[Json]) -> Result<Json> {
    let env: &dyn settings::Env = w;
    let x = a(args, 0);
    Ok(match name {
        "config_dir" => Json::Str(settings::config_dir(env)),
        "load" => settings::load(env),
        "save" => {
            settings::save(env, &x)?;
            Json::Null
        }
        "cache_folder" => settings::cache_folder(env),
        "set_cache_folder" => {
            settings::set_cache_folder(env, &|p: &str| w.writable.iter().any(|f| f == p), &x)?;
            Json::Null
        }
        "cache_limit_env" => {
            let (p, q) = settings::cache_limit_env(env)?;
            Json::Arr(vec![p, q])
        }
        "cache_limit_gb" => settings::cache_limit_gb(env)?,
        "cache_limit_bytes" => settings::cache_limit_bytes(env)?,
        "set_cache_limit" => {
            settings::set_cache_limit(env, &x)?;
            Json::Null
        }
        "encoder_threads" => settings::encoder_threads(env)?,
        "set_encoder_threads" => {
            settings::set_encoder_threads(env, &x)?;
            Json::Null
        }
        "low_priority" => Json::Bool(settings::low_priority(env)),
        "set_low_priority" => {
            settings::set_low_priority(env, &x)?;
            Json::Null
        }
        "update_at_start_env" => settings::update_at_start_env(env).map_or(Json::Null, Json::Bool),
        "update_at_start" => settings::update_at_start(env).map_or(Json::Null, Json::Bool),
        "set_update_at_start" => {
            settings::set_update_at_start(env, &x)?;
            Json::Null
        }
        "update_last_check" => opt_f(settings::update_last_check(env)?),
        "update_check_due" => Json::Bool(settings::update_check_due(env, x.f())?),
        "note_update_check" => {
            settings::note_update_check(env, &x)?;
            Json::Null
        }
        "update_skipped" => settings::update_skipped(env).map_or(Json::Null, Json::Str),
        "set_update_skipped" => {
            settings::set_update_skipped(env, &x)?;
            Json::Null
        }
        "cache_dir" => Json::Str(settings::cache_dir(env, &s(&x))?),
        "load_prefs" => settings::load_prefs(env),
        "update_prefs" => settings::update_prefs(env, &x)?,
        "pref_value_ok" => Json::Bool(settings::pref_value_ok(&x)),
        "pref_key_ok" => Json::Bool(settings::pref_key_ok(&s(&x))),
        other => return raise("ValueError", other.to_string()),
    })
}

fn settings_calls(w: &mut World, args: &[Json]) -> Result<Json> {
    let mut out = vec![];
    for c in arr(&a(args, 0)) {
        let c = arr(&c);
        out.push(caught(settings_one(w, &s(&c[0]), &c[1..])));
    }
    Ok(Json::Arr(out))
}

// -- captions -----------------------------------------------------------------------------------

/// dvdcc as the case says: what each call is given, and CaptionError (or
/// ValueError) from the one named in `fail`.
struct FakeCc {
    spec: Json,
    calls: Vec<Json>,
}

impl FakeCc {
    fn new(spec: Json) -> FakeCc {
        FakeCc { spec, calls: vec![] }
    }

    fn step(&mut self, name: &str, value: Json, given: Vec<Json>) -> Result<Json> {
        let mut call = vec![Json::str(name)];
        call.extend(given);
        self.calls.push(Json::Arr(call));
        if self.spec.get("fail").and_then(|f| f.as_str()) == Some(name) {
            let message = self.spec.get("message").map_or("bad".to_string(), s);
            let kind = if self.spec.get("plain").is_some_and(|p| p.truthy()) { "ValueError" } else { "CaptionError" };
            return raise(kind, message);
        }
        Ok(value)
    }
}

impl Dvdcc for FakeCc {
    fn load_scc(&mut self, path: &str, offset: &Json, position: &Json, standard: &Json) -> Result<Json> {
        let v = Json::Arr(vec![
            Json::Arr(vec![obj(vec![
                ("scc", Json::str(path)),
                ("offset", offset.clone()),
                ("position", position.clone()),
                ("standard", standard.clone()),
            ])]),
            Json::Arr(vec![Json::str("n1")]),
        ]);
        self.step("scc", v, vec![Json::str(path), offset.clone(), position.clone(), standard.clone()])
    }

    fn load_subtitles(&mut self, path: &str, standard: &Json) -> Result<Json> {
        let v = Json::Arr(vec![obj(vec![("cue", Json::str(path)), ("standard", standard.clone())])]);
        self.step("subs", v, vec![Json::str(path), standard.clone()])
    }

    fn shifted(&mut self, cues: Json, offset: &Json) -> Result<Json> {
        let mut v = arr(&cues);
        v.push(obj(vec![("shift", offset.clone())]));
        self.step("shift", Json::Arr(v), vec![cues, offset.clone()])
    }

    fn from_cues(&mut self, cues: Json, position: &Json) -> Result<Json> {
        let v = Json::Arr(vec![cues.clone(), Json::Arr(vec![position.clone()])]);
        self.step("cues", v, vec![cues, position.clone()])
    }

    fn inject_file(&mut self, path: &str, schedule: &Json) -> Result<Json> {
        let v = obj(vec![("injected", Json::str(path)), ("schedule", schedule.clone())]);
        self.step("inject", v, vec![Json::str(path), schedule.clone()])
    }
}

fn captions_case(f: &str, args: &[Json]) -> Result<Json> {
    if f == "captions.load" {
        let mut cc = FakeCc::new(a(args, 4));
        let r = caught(captions::load(&mut cc, &s(&a(args, 0)), &a(args, 1), &a(args, 2), &a(args, 3)));
        Ok(obj(vec![("result", r), ("calls", Json::Arr(cc.calls))]))
    } else {
        let mut cc = FakeCc::new(a(args, 2));
        let r = caught(captions::inject_file(&mut cc, &s(&a(args, 0)), &a(args, 1)));
        Ok(obj(vec![("result", r), ("calls", Json::Arr(cc.calls))]))
    }
}

// -- later ---------------------------------------------------------------------------------------

fn dt(v: &Json) -> later::DateTime {
    let p: Vec<i64> = arr(v).iter().map(i).collect();
    let g = |k: usize| p.get(k).copied().unwrap_or(0);
    later::DateTime { year: g(0), month: g(1), day: g(2), hour: g(3), minute: g(4), second: g(5), micro: g(6) }
}

fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let mp = (m + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe - 719468
}

/// datetime.timestamp() of a naive time in UTC
fn timestamp(w: &later::DateTime) -> f64 {
    let secs = days_from_civil(w.year, w.month, w.day) * 86400 + w.hour * 3600 + w.minute * 60 + w.second;
    secs as f64 + w.micro as f64 / 1e6
}

fn later_case(f: &str, args: &[Json]) -> Result<Json> {
    if f == "later.parse_at" {
        let r = later::parse_at(&a(args, 0), &dt(&a(args, 1))).map(|w| w.map_or(Json::Null, |w| Json::Str(w.isoformat())));
        return Ok(caught(r));
    }
    let t = RefCell::new(a(args, 1).f());
    let cancel_after = i(&a(args, 2));
    let sleeps: RefCell<Vec<Json>> = RefCell::new(vec![]);
    let steps: RefCell<Vec<Json>> = RefCell::new(vec![]);
    let tok = Arc::new(CancelToken::new(false, Box::new(|| 0.0)));
    let mut clock = || *t.borrow();
    let mut sleep = |x: f64| {
        sleeps.borrow_mut().push(fl(x));
        *t.borrow_mut() += x;
        if sleeps.borrow().len() as i64 == cancel_after {
            tok.cancel();
        }
    };
    let r = tools::cancellable(Some(tok.clone()), || {
        if f == "later.pause" {
            later::pause(a(args, 0).f(), &mut clock, &mut sleep)
        } else {
            let when = match a(args, 0) {
                Json::Null => None,
                v => Some(dt(&v)),
            };
            let mut step = |name: &str, text: &str, item: &str| {
                steps.borrow_mut().push(strs(&[name, text, item]));
            };
            later::wait_until(when.as_ref(), &mut step, &timestamp, &mut clock, &mut sleep)
        }
    });
    Ok(obj(vec![
        ("result", caught(r.map(|_| Json::Null))),
        ("sleeps", Json::Arr(sleeps.into_inner())),
        ("steps", Json::Arr(steps.into_inner())),
    ]))
}

// -- encode ---------------------------------------------------------------------------------------

fn title(v: &Json) -> ETitle {
    let mut v = v.clone();
    if let Json::Obj(items) = &mut v {
        for (k, d) in [("id", Json::str("t1")), ("source", Json::str("/m/a.mp4")), ("chapters", Json::Arr(vec![]))] {
            if !items.iter().any(|(n, _)| n == k) {
                items.push((k.to_string(), d));
            }
        }
    }
    ETitle::from_json(&v)
}

fn disc(v: &Json) -> EDisc {
    let standard = v.get("standard").map_or("NTSC".to_string(), s);
    let aspect = v.get("aspect").map_or("4:3".to_string(), s);
    let (h, fps) = if standard == "PAL" { (576, (25, 1)) } else { (480, (30000, 1001)) };
    let (n, d) = aspect.split_once(':').unwrap_or(("4", "3"));
    let dar = n.parse::<i64>().unwrap_or(4) as f64 / d.parse::<i64>().unwrap_or(3) as f64;
    EDisc::from_json(&obj(vec![
        ("standard", Json::Str(standard)),
        ("width", Json::Int(720)),
        ("height", Json::Int(h)),
        ("fps", Json::Arr(vec![Json::Int(fps.0), Json::Int(fps.1)])),
        ("dar", fl(dar)),
        ("aspect", Json::Str(aspect)),
    ]))
}

fn pair(v: &Json) -> (i64, i64) {
    let p = arr(v);
    (p.first().map_or(0, i), p.get(1).map_or(0, i))
}

fn fit_of(v: &Json) -> Fit {
    let mut f = Fit::default();
    if let Some(x) = v.get("fill") {
        f.fill = x.truthy();
    }
    if let Some(x) = v.get("pad_color") {
        f.pad_color = s(x);
    }
    if let Some(x) = v.get("tone_map") {
        f.tone_map = x.truthy();
    }
    f
}

fn graph_json(g: (Vec<String>, String, Vec<String>)) -> Json {
    Json::Arr(vec![strs(&g.0), Json::Str(g.1), strs(&g.2)])
}

fn encode_call(name: &str, w: &mut World, args: &[Json]) -> Result<Json> {
    let comp = w.comp();
    let root = w.root.clone();
    let mut cc = FakeCc::new(Json::Obj(vec![]));
    let mut caches = encode::Caches::default();
    let mut side: Vec<(&str, Json)> = vec![];
    let x = |k: usize| a(args, k);
    let r = {
        let mut t = Tools::new(w);
        let mut e = Encoder::new(&mut t, &mut cc, &mut caches);
        let r: Result<Json> = (|| {
            Ok(match name {
                "probe" => e.probe(&s(&x(0)))?,
                "hdr" => e.hdr(&s(&x(0)), &x(1))?.map_or(Json::Null, Json::str),
                "stream_length" => opt_f(e.stream_length(&s(&x(0)), &s(&x(1)))?),
                "cut_off" => Json::Int(encode::cut_off(&join(&root, &s(&x(0)))) as i64),
                "picture_length" => opt_f(e.picture_length(&s(&x(0)))?),
                "last_picture" => opt_f(e.last_picture(&s(&x(0)), x(1).f(), x(2).f())?),
                "check_end" => {
                    let mut t = title(&x(0));
                    t.source = join(&root, &t.source);
                    for c in &mut t.clips {
                        c.source = join(&root, &c.source);
                    }
                    let name = x(0).get("name").filter(|n| n.truthy()).map_or(t.id.clone(), s);
                    e.check_end(&t, &name, &x(1), &s(&x(2)))?;
                    Json::Null
                }
                "rotation" => Json::Int(encode::rotation(&x(0))?),
                "chapters" => encode::chapters_of(&x(0))?,
                "float" => opt_f(encode::float_pos(Some(&x(0)))?),
                "ratio" => encode::ratio(Some(&x(0)))?.map_or(Json::Null, |(n, d)| encode::frac(n, d)),
                "fit_geometry" => {
                    let (p, q, r, u) = encode::fit_geometry(x(0).f(), x(1).f(), x(2).f(), i(&x(3)), i(&x(4)), x(5).f())?;
                    Json::Arr(vec![Json::Int(p), Json::Int(q), Json::Int(r), Json::Int(u)])
                }
                "video_mode" => Json::Str(encode::video_mode(&title(&x(0)), &x(1), &disc(&x(2)))?),
                "is_ivtc" => Json::Bool(encode::is_ivtc(&title(&x(0)))),
                "fill_crop" => {
                    let (p, q) = encode::fill_crop(&x(0), x(1).f())?;
                    Json::Arr(vec![Json::Str(p), q])
                }
                "pad_color" => Json::Str(encode::pad_color(x(0).as_str())),
                "title_fit" => encode::title_fit(&title(&x(0))).json(),
                "tone_map_filter" => Json::Str(encode::tone_map_filter(e.t, &x(0))?),
                "fit_filter" => {
                    let o = x(2);
                    let mut f = FitOpts::default();
                    if let Some(v) = o.get("pad_color") {
                        f.pad_color = s(v);
                    }
                    if let Some(v) = o.get("fps") {
                        f.fps = v.truthy();
                    }
                    if let Some(v) = o.get("mode") {
                        f.mode = s(v);
                    }
                    if let Some(v) = o.get("ivtc") {
                        f.ivtc = v.truthy();
                    }
                    if let Some(v) = o.get("fill") {
                        f.fill = v.truthy();
                    }
                    if let Some(v) = o.get("tone_map") {
                        f.tone_map = v.truthy();
                    }
                    Json::Str(encode::fit_filter(e.t, &x(0), &disc(&x(1)), &f)?)
                }
                "plan_bitrate" => {
                    let items: Vec<PlanItem> = arr(&x(0))
                        .iter()
                        .map(|it| {
                            let it = arr(it);
                            PlanItem {
                                duration: it[0].f(),
                                whole: matches!(it[0], Json::Int(_) | Json::Bool(_)),
                                audio: i(&it[1]),
                                own: it.get(2).filter(|v| !matches!(v, Json::Null)).map(|v| v.f()),
                                copied: it.get(3).is_some_and(|v| v.truthy()),
                            }
                        })
                        .collect();
                    let kw = x(2);
                    let g = |k: &str| kw.get(k).cloned().unwrap_or(Json::Null);
                    encode::plan_bitrate(
                        &items,
                        i(&x(1)) as f64,
                        kw.get("menu_seconds").map_or(0.0, |v| v.f()),
                        kw.get("fixed").filter(|v| !matches!(v, Json::Null)).map(|v| v.f()),
                        kw.get("motion_seconds").map_or(0.0, |v| v.f()),
                        kw.get("other_bytes").map_or(0.0, |v| v.f()),
                        g("bigger").as_str(),
                        comp,
                    )?
                }
                "peak_bitrate" => Json::Int(encode::peak_bitrate(i(&x(0)))),
                "thread_args" => strs(&encode::thread_args(&strings(&x(0)), &x(1))?),
                "color_args" => strs(&encode::color_args(&disc(&x(0)))),
                "stream_bits" => encode::stream_bits(&x(0)),
                "title_streams" => {
                    let answers = x(1);
                    let asked: RefCell<Vec<Json>> = RefCell::new(vec![]);
                    let mut probe = |p: &str| -> Result<Json> {
                        asked.borrow_mut().push(Json::str(p));
                        match answers.get(p) {
                            Some(Json::Str(e)) if e == "error" => {
                                oncemore("ToolFailedError", format!("ffprobe cannot read {p}"), vec![])
                            }
                            Some(v) => Ok(v.clone()),
                            None => Ok(Json::Obj(vec![])),
                        }
                    };
                    let r = encode::title_streams(&title(&x(0)), &mut probe);
                    side.push(("asked", Json::Arr(asked.into_inner())));
                    Json::Arr(r?)
                }
                "lpcm_reduces" => Json::Bool(encode::lpcm_reduces(&title(&x(0)), &arr(&x(1)), i(&x(2)))),
                "lpcm_plan" => encode::lpcm_plan(&title(&x(0)), &arr(&x(1))),
                "lpcm_dither" => {
                    Json::Arr(vec![encode::lpcm_dither(&title(&x(0)), &arr(&x(1)), i(&x(2))).map_or(Json::Null, Json::Str)])
                }
                "lpcm_filter" => Json::Str(encode::lpcm_filter(&title(&x(0)), x(1).truthy())),
                "copy_args" => strs(&encode::copy_args(&title(&x(0)))),
                "audio_args" => strs(&encode::audio_args(&s(&x(0)), &x(1), x(2).truthy(), i(&x(3)), i(&x(4)))),
                "limiter" => Json::Str(encode::limiter(x(0).as_str())),
                "shift_filter" => Json::Str(encode::shift_filter(&x(0))?),
                "loudnorm" => {
                    let m = x(1);
                    Json::Str(encode::loudnorm(&x(0), (!matches!(m, Json::Null)).then_some(&m))?)
                }
                "measure_loudness" => {
                    e.measure_loudness(&strings(&x(0)), &s(&x(1)), &s(&x(2)), &x(3))?.unwrap_or(Json::Null)
                }
                "sound_filters" => {
                    let spec = x(1);
                    let count = RefCell::new(0i64);
                    let mut measure = || -> Result<Option<Json>> {
                        *count.borrow_mut() += 1;
                        if spec.as_str() == Some("fail") {
                            return oncemore("ToolFailedError", "loudnorm failed", vec![]);
                        }
                        Ok((!matches!(spec, Json::Null)).then(|| spec.clone()))
                    };
                    let r = if spec.as_str() == Some("none") {
                        encode::sound_filters(&title(&x(0)), None)
                    } else {
                        encode::sound_filters(&title(&x(0)), Some(&mut measure))
                    };
                    if *count.borrow() > 0 {
                        side.push(("measured", Json::Int(*count.borrow())));
                    }
                    Json::Str(r?)
                }
                "limited" => Json::Bool(encode::limited(&title(&x(0)))),
                "audio_graph" => graph_json(e.audio_graph(&title(&x(0)), &x(1), x(2).truthy())?),
                "clip_fades" => Json::Arr(
                    encode::clip_fades(&title(&x(0))).into_iter().map(|(p, q)| Json::Arr(vec![fl(p), fl(q)])).collect(),
                ),
                "clip_graph" => graph_json(e.clip_graph(
                    &title(&x(0)),
                    &x(1),
                    &disc(&x(2)),
                    &s(&x(3)),
                    x(4).truthy(),
                    x(5).truthy(),
                    x(6).truthy(),
                )?),
                "measure_clips" => e.measure_clips(&title(&x(0)), &x(1), &disc(&x(2)), &s(&x(3)))?.unwrap_or(Json::Null),
                "sound_only" => e.sound_only(&x(0), &title(&x(1)), &disc(&x(2)))?,
                "still_input" => strs(&encode::still_input(&x(0), pair(&x(1)), x(2).f(), pair(&x(3)))?),
                "is_film" => Json::Bool(encode::is_film(&x(0), &disc(&x(1)))?),
                "key_frame_list" => Json::Str(encode::key_frame_list(&arr(&x(0)).iter().map(|v| v.f()).collect::<Vec<_>>())),
                "longest_gop" => e.longest_gop(&s(&x(0)), &x(1))?.map_or(Json::Null, Json::Int),
                "audio_rates" => e
                    .audio_rates(&s(&x(0)), i(&x(1)))?
                    .map_or(Json::Null, |(p, q)| Json::Arr(vec![Json::Int(p), Json::Int(q)])),
                "dvd_compliance" => strs(&encode::dvd_compliance(&x(0), &disc(&x(1)), i(&x(2)))?),
                "source_video_bps" => encode::source_video_bps(&x(0), x(1).truthy())?,
                "run_ffmpeg" => {
                    let progress: RefCell<Vec<Json>> = RefCell::new(vec![]);
                    let mut on = |f: f64| progress.borrow_mut().push(fl(f));
                    let kind = opt_s(&x(6));
                    let mut through = |rd: &mut dyn std::io::Read, wr: &mut dyn std::io::Write| -> Result<()> {
                        let mut data = vec![];
                        rd.read_to_end(&mut data).map_err(|e| PyErr { kind: "OSError".into(), message: e.to_string() })?;
                        if kind.as_deref() == Some("fail") {
                            return raise("ValueError", "through failed");
                        }
                        if kind.as_deref() == Some("upper") {
                            data.make_ascii_uppercase();
                        }
                        wr.write_all(&data).map_err(|e| PyErr { kind: "OSError".into(), message: e.to_string() })
                    };
                    let cwd = opt_s(&x(4));
                    let r = e.run_ffmpeg(
                        &strings(&x(0)),
                        if matches!(x(1), Json::Null) { 0.0 } else { x(1).f() },
                        &s(&x(2)),
                        if x(3).truthy() { Some(&mut on) } else { None },
                        cwd.as_deref(),
                        &s(&x(5)),
                        if kind.is_some() { Some(&mut through) } else { None },
                    );
                    if x(3).truthy() {
                        side.push(("progress", Json::Arr(progress.into_inner())));
                    }
                    r?;
                    Json::Null
                }
                "encode_title" => {
                    let progress: RefCell<Vec<Json>> = RefCell::new(vec![]);
                    let mut on = |f: f64| progress.borrow_mut().push(fl(f));
                    let probes = x(8);
                    let r = e.encode_title(
                        &title(&x(0)),
                        &x(1),
                        &disc(&x(2)),
                        &x(3),
                        &s(&x(4)),
                        &s(&x(5)),
                        x(6).truthy(),
                        if x(7).truthy() { Some(&mut on) } else { None },
                        (!matches!(probes, Json::Null)).then_some(&probes),
                        (!matches!(x(9), Json::Null)).then(|| i(&x(9))),
                    );
                    if x(7).truthy() {
                        side.push(("progress", Json::Arr(progress.into_inner())));
                    }
                    Json::Str(r?)
                }
                "video_args" => strs(&e.video_args(&title(&x(0)), &disc(&x(1)), &x(2), &s(&x(3)), &s(&x(4)))?),
                "extract_thumbnail" => {
                    let fit = (!matches!(x(7), Json::Null)).then(|| fit_of(&x(7)));
                    Json::Str(e.extract_thumbnail(
                        &s(&x(0)),
                        &x(1),
                        &disc(&x(2)),
                        x(3).f(),
                        pair(&x(4)),
                        &s(&x(5)),
                        &s(&x(6)),
                        fit.as_ref(),
                        &Default::default(),
                    )?)
                }
                other => return raise("ValueError", other.to_string()),
            })
        })();
        r
    };
    let mut out = vec![("result", caught(r))];
    out.extend(side);
    if !cc.calls.is_empty() {
        out.push(("captions", Json::Arr(cc.calls)));
    }
    Ok(obj(out))
}

// -- silencechapters -----------------------------------------------------------------------------

/// menu.find_font and fontfaces.font as the case says.
struct FakeFonts {
    spec: Json,
}

impl Fonts for FakeFonts {
    fn find_font(&mut self, explicit: &Json, text: &str) -> Result<String> {
        if self.spec.get("none").is_some_and(|x| x.truthy()) {
            return oncemore("OncemoreError", "no usable font found", vec![]);
        }
        if self.spec.get("missing").is_some_and(|x| x.truthy()) {
            return oncemore("OncemoreError", format!("font file not found: {}", explicit.to_str()), vec![]);
        }
        let bad = self.spec.get("bad").map_or(String::new(), s);
        if let Some(c) = text.chars().find(|c| bad.contains(*c)) {
            return oncemore("OncemoreError", format!("no font draws {c}"), vec![]);
        }
        Ok("/fonts/menu.ttf".into())
    }

    fn font(&mut self, _path: &str) -> Result<Font> {
        match self.spec.get("font") {
            None | Some(Json::Null) => raise("FontError", "cannot read the font"),
            Some(f) => Ok(Font::from_json(f).expect("a font")),
        }
    }
}

fn pairs_f(v: &Json) -> Vec<(f64, f64)> {
    arr(v).iter().map(|p| (a(&arr(p), 0).f(), a(&arr(p), 1).f())).collect()
}

fn env_of(v: &Json) -> Vec<Vec<f64>> {
    arr(v).iter().map(|r| arr(r).iter().map(|x| x.f()).collect()).collect()
}

fn env_json(v: &[Vec<f64>]) -> Json {
    Json::Arr(v.iter().map(|r| Json::Arr(r.iter().map(|x| fl(*x)).collect())).collect())
}

fn opt_num(v: &Json) -> Option<f64> {
    (!matches!(v, Json::Null)).then(|| v.f())
}

fn plan_args(kw: &Json) -> PlanArgs {
    let mut p = PlanArgs::default();
    let g = |k: &str| kw.get(k).cloned();
    if let Some(v) = g("seconds") {
        p.seconds = v.f();
    }
    if let Some(v) = g("noise") {
        p.noise = v.f();
    }
    if let Some(v) = g("preroll") {
        p.preroll = v.f();
    }
    if let Some(v) = g("marker") {
        p.marker = opt_s(&v);
    }
    if let Some(v) = g("match") {
        p.match_ = v.f();
    }
    if let Some(v) = g("marker_at") {
        p.marker_at = s(&v);
    }
    if let Some(v) = g("marker_from") {
        p.marker_from = (!matches!(v, Json::Null)).then_some(v);
    }
    if let Some(v) = g("marker_length") {
        p.marker_length = v;
    }
    if let Some(v) = g("stream") {
        p.stream = v;
    }
    if let Some(v) = g("edge") {
        p.edge = v;
    }
    if let Some(v) = g("edge_start") {
        p.edge_start = v;
    }
    if let Some(v) = g("edge_end") {
        p.edge_end = v;
    }
    if let Some(v) = g("no_attack") {
        p.no_attack = v;
    }
    if let Some(v) = g("first_at_play") {
        p.first_at_play = v.truthy();
    }
    p
}

fn sc_call(name: &str, w: &mut World, args: &[Json]) -> Result<Json> {
    let comp = w.comp();
    let mut fonts = FakeFonts { spec: a(args, 0) };
    let mut x: Vec<Json> = args[1.min(args.len())..].to_vec();
    let g = |x: &[Json], k: usize| a(x, k);
    let mut data: Option<Json> = None;
    let mut t = Tools::new(w);
    let r: Result<Json> = (|| {
        Ok(match name {
            "silences" => {
                let (found, d) = sc::silences(&mut t, &s(&g(&x, 0)), g(&x, 1).f(), g(&x, 2).f(), &g(&x, 3))?;
                Json::Arr(vec![Json::Arr(found.into_iter().map(|(p, q)| Json::Arr(vec![fl(p), fl(q)])).collect()), opt_f(d)])
            }
            "check_edge" => fl(sc::check_edge(&g(&x, 0), &s(&g(&x, 1)))?),
            "edges" => {
                let (p, q) = sc::edges(&g(&x, 0), &g(&x, 1), &g(&x, 2))?;
                Json::Arr(vec![fl(p), fl(q)])
            }
            "ends_said" => Json::Str(sc::ends_said(g(&x, 0).f(), g(&x, 1).f())),
            "act_starts" => Json::Arr(
                sc::act_starts(&pairs_f(&g(&x, 0)), opt_num(&g(&x, 1)), g(&x, 2).f(), g(&x, 3).f(), opt_num(&g(&x, 4)))
                    .into_iter()
                    .map(fl)
                    .collect(),
            ),
            "envelope" => env_json(&sc::envelope(&mut t, &s(&g(&x, 0)), g(&x, 1).truthy(), &g(&x, 2), g(&x, 3).truthy())?),
            "correlate" => Json::Arr(
                sc::correlate(&env_of(&g(&x, 0)), &env_of(&g(&x, 1)), i(&g(&x, 2)) as usize, comp)?.into_iter().map(fl).collect(),
            ),
            "average" => env_json(&sc::average(&env_of(&g(&x, 0)), comp)),
            "marker_plays" => {
                let shown = opt_s(&g(&x, 5));
                let (plays, p, q) =
                    sc::marker_plays(&mut t, &s(&g(&x, 0)), &s(&g(&x, 1)), g(&x, 2).f(), &g(&x, 3), g(&x, 4).truthy(), shown.as_deref())?;
                Json::Arr(vec![Json::Arr(plays.into_iter().map(|(p, q)| Json::Arr(vec![fl(p), fl(q)])).collect()), fl(p), fl(q)])
            }
            "clock" => Json::Str(sc::clock(g(&x, 0).f())?),
            "cut_marker" => Json::Str(sc::cut_marker(&mut t, &s(&g(&x, 0)), g(&x, 1).f(), g(&x, 2).f(), &s(&g(&x, 3)), &g(&x, 4))?),
            "clean" => strs(&sc::clean(&arr(&g(&x, 0)))?),
            "sound_of" => sc::sound_of(&g(&x, 0))?,
            "stream_of" => sc::stream_of(&g(&x, 0))?,
            "check_no_attack" => Json::Arr(
                sc::check_no_attack(&g(&x, 0), &strings(&g(&x, 1)), g(&x, 2).truthy())?.into_iter().map(Json::Int).collect(),
            ),
            "check_sound" => {
                sc::check_sound(&mut t, &s(&g(&x, 0)), &g(&x, 1))?;
                Json::Null
            }
            "plan" => sc::plan(&mut t, &s(&g(&x, 0)), &arr(&g(&x, 1)), &plan_args(&g(&x, 2)))?,
            "label_font" => sc::label_font(&mut fonts, &strings(&g(&x, 0)), &s(&g(&x, 1)), &g(&x, 2))?
                .map_or(Json::Null, |_| Json::str("font")),
            "heading_of" => Json::Str(sc::heading_of(&g(&x, 0))?),
            "check_names" => {
                let h = opt_s(&g(&x, 2));
                sc::check_names(&mut fonts, &g(&x, 0), &arr(&g(&x, 1)), h.as_deref())?;
                Json::Null
            }
            "page_ids" => strs(&sc::page_ids(&s(&g(&x, 0)), i(&g(&x, 1)))),
            "is_page" => Json::Bool(sc::is_page(&s(&g(&x, 0)), &s(&g(&x, 1)), i(&g(&x, 2)))),
            "menu_options" => Json::Obj(sc::menu_options(&g(&x, 0))?),
            "grid" => sc::grid(i(&g(&x, 0)), i(&g(&x, 1)), g(&x, 2).f()),
            "menu" => {
                let font = Font::from_json(&g(&x, 6));
                Json::Arr(sc::menu(
                    &s(&g(&x, 0)),
                    &g(&x, 1),
                    &strings(&g(&x, 2)),
                    &g(&x, 3),
                    i(&g(&x, 4)),
                    &s(&g(&x, 5)),
                    font.as_ref(),
                    &g(&x, 7),
                    &g(&x, 8),
                    i(&g(&x, 9)),
                    comp,
                )?)
            }
            "retheme" => {
                let (theme, old, asked) = (g(&x, 1), g(&x, 2), strings(&g(&x, 3)));
                sc::retheme(&mut x[0], &theme, &old, &asked);
                x[0].clone()
            }
            "retheme_all" => {
                let old = g(&x, 1);
                sc::retheme_all(&mut x[0], &old)?;
                x[0].clone()
            }
            "names_of" => Json::Bool(sc::names_of(&g(&x, 0), &g(&x, 1))?),
            "relabel" => {
                let (tid, k, old, new) = (g(&x, 1), g(&x, 2), g(&x, 3), g(&x, 4));
                Json::Arr(sc::relabel(&mut fonts, &mut x[0], &tid, &k, &old, &new, comp)?)
            }
            "added" => {
                let old = g(&x, 0);
                sc::added(&old, &mut x[1])?;
                Json::Null
            }
            "heading_kept" => {
                let label = opt_s(&g(&x, 1));
                sc::heading_kept(&arr(&g(&x, 0)), label.as_deref(), g(&x, 2).f(), &s(&g(&x, 3)))
            }
            "route" => {
                let mut b = arr(&g(&x, 0));
                let r = sc::route(&mut b, g(&x, 1).truthy(), i(&g(&x, 2)), i(&g(&x, 3)));
                x[0] = Json::Arr(b);
                r?;
                Json::Null
            }
            "menu_id_for" => Json::Str(sc::menu_id_for(&g(&x, 0), &g(&x, 1), i(&g(&x, 2)))?),
            "effects" => Json::Arr(sc::effects(&g(&x, 0), &g(&x, 1), &g(&x, 2), &g(&x, 3))?),
            "set_chapters" => {
                let result = g(&x, 1);
                sc::set_chapters(&mut x[0], &result)?;
                Json::Null
            }
            "apply" => {
                let (tid, menu_id, heading, options, names_menu) = (g(&x, 1), g(&x, 3), g(&x, 4), g(&x, 5), g(&x, 6).truthy());
                let mut result = g(&x, 2);
                let r = sc::apply(&mut fonts, &mut x[0], &tid, &mut result, &menu_id, &heading, &options, names_menu, comp);
                x[2] = result;
                r?;
                x[0].clone()
            }
            other => return raise("ValueError", other.to_string()),
        })
    })();
    drop(t);
    match name {
        "retheme" | "retheme_all" | "relabel" | "route" | "set_chapters" => data = Some(a(&x, 0)),
        "added" => data = Some(a(&x, 1)),
        "apply" => data = Some(Json::Arr(vec![a(&x, 0), a(&x, 2)])),
        _ => {}
    }
    let mut out = vec![("result", caught(r))];
    if let Some(d) = data {
        out.push(("data", d));
    }
    Ok(obj(out))
}

// -- the table -------------------------------------------------------------------------------------

pub fn call(f: &str, args: &[Json]) -> Result<Json> {
    match f {
        "tools.calls" => on_world(args, tools_calls),
        "tools.run" => on_world(args, tools_run),
        "tools.token" => tools_token(args),
        "settings.calls" => on_world(args, settings_calls),
        "captions.load" | "captions.inject_file" => captions_case(f, args),
        "later.parse_at" | "later.wait_until" | "later.pause" => later_case(f, args),
        "contract.contract" => Ok(contract::contract()),
        _ => {
            if let Some(name) = f.strip_prefix("encode.") {
                let name = name.to_string();
                return on_world(args, |w, rest| encode_call(&name, w, rest));
            }
            if let Some(name) = f.strip_prefix("silencechapters.") {
                let name = name.to_string();
                return on_world(args, |w, rest| sc_call(&name, w, rest));
            }
            raise("KeyError", format!("'{f}'"))
        }
    }
}

// -- step 8c (DECISIONS §421): this world, for the 8c driver ------------------------------

/// `f` run in the world of `spec` (its folder made): its result and the
/// programs run.
pub(crate) fn world8c<R>(spec: &Json, f: impl FnOnce(&mut dyn tools::Host, &mut dyn Dvdcc) -> R) -> (R, Json) {
    let mut w = World::new(spec);
    let _ = std::fs::create_dir_all(&w.root);
    let mut cc = FakeCc::new(Json::Obj(vec![]));
    let r = f(&mut w, &mut cc);
    (r, Json::Arr(std::mem::take(&mut w.runs)))
}
