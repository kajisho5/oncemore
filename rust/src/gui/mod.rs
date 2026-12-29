//! `oncemore gui`'s server in Rust (DECISIONS §416): the frame of
//! oncemore/gui/server.py. It listens on 127.0.0.1, prints the address with
//! its per-launch token as the Python server does (the Mac app reads it),
//! checks the Host header and the token (X-Oncemore-Token, or `?token=` for
//! the pictures an <img> asks for), serves the page from oncemore/gui/static
//! with the same headers, and answers the API with the same JSON, the same
//! errors (an error's class to an HTTP status and a `code`) and the same
//! jobs and queue.
//!
//! Every endpoint calls the Rust ports (§437): `api` has those that need no
//! program, `media` those that measure, draw or encode, and `run` the work
//! behind them and the jobs (App's methods).

pub mod api;
pub mod http;
pub mod jobs;
pub mod media;
pub mod mime;
pub mod run;
pub mod sys;
// what 2.0 added (§491)
// picture
pub mod picture;
// sound
pub mod sound;
// menus
pub mod menus;
// look
// check
pub mod check;
pub mod autolink;
pub mod resolvemenu;
pub mod finalcheck;
// reopen
pub mod reopen;
// encode
pub mod encode;
// avchd
// uhd
pub mod uhd;
// speed

use std::cell::OnceCell;
use std::net::TcpListener;
use std::sync::{Arc, Mutex};

use crate::build::{self, Built, Host};
use crate::errors::PyErr;
use crate::json::{self, Json};
use crate::labels::Font;
use crate::model::{Disc, Project, Slideshow};

use http::{Conn, Py, Request};
use jobs::Jobs;
use run::Kept;

/// oncemore.__version__, from the Python package this server copies
pub fn version() -> String {
    let text = include_str!("../../../oncemore/__init__.py");
    text.lines()
        .find_map(|l| l.strip_prefix("__version__ = \""))
        .and_then(|l| l.strip_suffix('"'))
        .unwrap_or("0")
        .to_string()
}

pub const PROJECT_FILENAME: &str = "project.oncemore.json";

/// What a handler answers when it cannot do what it was asked: the
/// Python server's exceptions, each to its HTTP status (Handler.route).
#[derive(Debug)]
pub enum Fail {
    /// PermissionError: 403, code forbidden
    Permission(String),
    /// ValueError, KeyError, JSONDecodeError, TypeError, AttributeError,
    /// IndexError: 400 "bad request: ...", code bad_request
    Bad(String),
    /// Refused, a ValueError in a sentence for the person: 400 with its own code (§510)
    Refused {
        message: String,
        code: &'static str,
        params: Json,
    },
    /// FileNotFoundError: 404 "not found: ...", code not_found
    NotFound(String),
    /// SaveConflict: 409
    Conflict {
        message: String,
        code: Json,
        params: Json,
    },
    /// ProjectError: 422 with its issues
    Project {
        message: String,
        issues: Json,
        code: Json,
        params: Json,
    },
    /// OncemoreError: 422 with its hint and details
    Oncemore {
        message: String,
        hint: Json,
        details: Vec<(String, Json)>,
        code: Json,
        params: Json,
    },
    /// OSError: 500, code io_error
    Io(String),
    /// A body larger than the server reads (a limit the Python server does
    /// not have): 413
    TooLarge(usize),
    /// An endpoint whose modules are not ported yet: 501
    NotPorted(String),
    /// An exception the Python server does not catch: the connection is
    /// closed without an answer, as socketserver does after its traceback
    Drop(String),
}

impl Fail {
    pub fn refusal(message: impl Into<String>, code: &'static str, params: Json) -> Fail {
        Fail::Refused { message: message.into(), code, params }
    }

    pub fn oncemore(message: impl Into<String>, code: &str, params: Json) -> Fail {
        Fail::Oncemore {
            message: message.into(),
            hint: Json::Null,
            details: vec![],
            code: if code.is_empty() {
                Json::Null
            } else {
                Json::str(code)
            },
            params,
        }
    }

    /// A ProjectError given as read_json's {"error", "code", "params", "issues"}
    pub fn refused(r: &Json) -> Fail {
        let g = |k: &str| r.get(k).cloned().unwrap_or(Json::Null);
        Fail::Project {
            message: g("error").to_str(),
            issues: g("issues"),
            code: g("code"),
            params: g("params"),
        }
    }
}

/// An exception of a ported module, by its class, as route() catches it
impl From<PyErr> for Fail {
    fn from(e: PyErr) -> Fail {
        let (message, extra) = match e.message.split_once('\0') {
            // (after the NUL, the exception's attributes as JSON, or the
            // hint alone as some ports carry it: namelist, psd)
            Some((m, x)) => (
                m.to_string(),
                match json::parse(x.trim_start_matches('\0')) {
                    Ok(v @ Json::Obj(_)) => v,
                    _ => Json::Obj(vec![("hint".to_string(), Json::Str(x.to_string()))]),
                },
            ),
            None => (e.message.clone(), Json::Obj(vec![])),
        };
        let g = |k: &str| extra.get(k).cloned().unwrap_or(Json::Null);
        match e.kind.as_str() {
            "PermissionError" => Fail::Permission(message),
            "FileNotFoundError" => Fail::NotFound(message),
            "ValueError" | "KeyError" | "JSONDecodeError" | "UnicodeDecodeError" | "TypeError"
            | "AttributeError" | "IndexError" | "ScriptError" | "SimError" | "FontError" => {
                Fail::Bad(message)
            }
            "SaveConflict" => Fail::Conflict {
                message,
                code: g("code"),
                params: g("params"),
            },
            "ProjectError" => Fail::Project {
                message,
                issues: match g("issues") {
                    Json::Null => Json::Arr(vec![]),
                    v => v,
                },
                code: g("code"),
                params: g("params"),
            },
            "OncemoreError" | "PsdError" | "MissingToolsError" | "ToolFailedError" | "DiscFaultsError" | "Cancelled" => {
                let details = match g("details") {
                    Json::Obj(d) => d,
                    _ => vec![],
                };
                Fail::Oncemore {
                    message,
                    hint: g("hint"),
                    details,
                    code: g("code"),
                    params: g("params"),
                }
            }
            "OSError" | "IsADirectoryError" | "NotADirectoryError" | "FileExistsError" => {
                // ("[Errno n] what: 'path'": its strerror)
                let what = message
                    .strip_prefix("[Errno ")
                    .and_then(|m| m.split_once("] "))
                    .map(|(_, w)| w.rsplit_once(": ").map_or(w, |(a, _)| a).to_string())
                    .unwrap_or(message);
                Fail::Io(what)
            }
            _ => Fail::Drop(format!("{}: {}", e.kind, message)),
        }
    }
}

pub type Res<T> = std::result::Result<T, Fail>;

/// errors.coded(e) as the keys it adds: code and params, when it has a code
fn coded(code: &Json, params: &Json) -> Vec<(String, Json)> {
    match crate::errors::coded(code, params) {
        Json::Obj(o) => o,
        _ => vec![],
    }
}

/// The open project: its folder and file (App.open)
pub struct Proj {
    pub dir: String,
    pub path: String,
}

/// State shared by the requests (gui/server.py's App)
pub struct App {
    pub token: String,
    pub port: Mutex<u16>,
    pub py: Py,
    pub version: String,
    pub schema: Json,
    pub static_dir: String,
    pub proj: Mutex<Proj>,
    /// (tag, revision) of the save written last; held while one saves (§192)
    pub save_lock: Mutex<Option<(String, String)>>,
    /// menu.drawtext_probe()["ok"], once asked
    pub drawtext: Mutex<Option<bool>>,
    pub jobs: Mutex<Jobs>,
    /// subtitle files whose first rewrite kept a copy
    pub subtitles_kept: Mutex<Vec<String>>,
    /// what is kept about the open project, dropped when another is opened
    pub kept: Mutex<Arc<Kept>>,
    /// previews made at the same time (App.proxy_slots)
    pub slots: run::Slots,
    /// Help > Check for Updates (DECISIONS §145, §372)
    pub update: Mutex<run::Update>,
}

/// The folder the page is served from: ONCEMORE_GUI_STATIC, else
/// oncemore/gui/static of the source this server was built from.
pub fn static_dir() -> String {
    match std::env::var("ONCEMORE_GUI_STATIC") {
        Ok(d) if !d.is_empty() => d,
        // (the source tree's, where the program is not installed)
        _ => sys::resources().map_or_else(|| concat!(env!("CARGO_MANIFEST_DIR"), "/../oncemore/gui/static").to_string(),
                                          |d| sys::join(&d, "app/oncemore/gui/static")),
    }
}

impl App {
    pub fn new(project_dir: &str) -> App {
        let dir = sys::realpath(project_dir);
        App {
            token: sys::token_urlsafe(18),
            port: Mutex::new(0),
            py: Py::from_env(),
            version: version(),
            schema: json::parse(include_str!("../../../oncemore/project.schema.json"))
                .expect("the project schema"),
            static_dir: static_dir(),
            proj: Mutex::new(Proj {
                path: sys::join(&dir, PROJECT_FILENAME),
                dir,
            }),
            save_lock: Mutex::new(None),
            drawtext: Mutex::new(None),
            jobs: Mutex::new(Jobs::default()),
            subtitles_kept: Mutex::new(vec![]),
            kept: Mutex::default(),
            slots: run::Slots::default(),
            update: Mutex::default(),
        }
    }

    /// App.open(project_dir): work on the project in this folder;
    /// everything kept about the last one is dropped
    pub fn open(&self, project_dir: &str) {
        let dir = sys::realpath(project_dir);
        *self.save_lock.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = None;
        *self.proj.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Proj { path: sys::join(&dir, PROJECT_FILENAME), dir };
        *self.drawtext.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = None;
        *self.kept.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = Arc::default();
    }

    pub fn dir(&self) -> String {
        self.proj.lock().unwrap_or_else(std::sync::PoisonError::into_inner).dir.clone()
    }

    pub fn path(&self) -> String {
        self.proj.lock().unwrap_or_else(std::sync::PoisonError::into_inner).path.clone()
    }

    /// The process as the command line's modules ask for it
    pub fn env(&self) -> crate::clirun::Env {
        crate::clirun::Env::from_process(crate::argparse::Flavor::of(3, self.py.minor as i64, 99), 80, false)
    }

    /// The computer as build_project asks it, for the project `data`
    pub fn host(&self, data: &Json) -> ServerHost {
        ServerHost {
            env: self.env(),
            data: data.clone(),
            path: self.path(),
            compensated: self.py.compensated(),
            cache: sys::cache_folder(),
            font: OnceCell::new(),
        }
    }

    /// build_project(data, self.path, ...): the project, or its ProjectError
    pub fn build(&self, data: &Json, check_files: bool, slots: bool, fmt: Option<&str>) -> Res<Box<Project>> {
        self.build_at(data, &self.path(), check_files, slots, fmt)
    }

    pub fn build_at(
        &self,
        data: &Json,
        path: &str,
        check_files: bool,
        slots: bool,
        fmt: Option<&str>,
    ) -> Res<Box<Project>> {
        let mut host = self.host(data);
        host.path = path.to_string();
        match build::build_project(data, path, check_files, slots, fmt, &self.schema, &host)? {
            Built::Project(p) => Ok(p),
            Built::Invalid {
                message,
                code,
                issues,
            } => Err(Fail::Project {
                message,
                issues: Json::Arr(issues),
                code: Json::Str(code),
                params: Json::Obj(vec![]),
            }),
        }
    }
}

/// The computer as build_project asks it in the server: its files, $HOME,
/// where a slideshow's render is cached, the menu font the labels are
/// measured with (found and measured as the command line does; §437).
pub struct ServerHost {
    env: crate::clirun::Env,
    data: Json,
    path: String,
    pub compensated: bool,
    pub cache: Option<String>,
    font: OnceCell<Option<Font>>,
}

impl Host for ServerHost {
    fn is_file(&self, path: &str) -> bool {
        sys::isfile(path)
    }
    fn exists(&self, path: &str) -> bool {
        sys::exists(path)
    }
    fn home(&self) -> String {
        sys::home()
    }
    fn font(&self) -> Option<&Font> {
        self.font.get_or_init(|| crate::clirun::label_font(&self.env, &self.data, &self.path)).as_ref()
    }
    fn slideshow_path(&self, base: &str, show: &Slideshow, disc: &Disc) -> String {
        // (slideshow.output_path: its key has slideshow.py's own hash)
        let code = crate::prodenv::slideshow_code();
        crate::slideshow::output_path(
            base,
            &crate::slideshow::Show::from_model(show),
            disc,
            self.cache.as_deref(),
            &code,
        )
        .unwrap_or_else(|_| base.to_string())
    }
    fn compensated_sum(&self) -> bool {
        self.compensated
    }
}

// -- one request ----------------------------------------------------------------------

/// A request being answered: the app, the request, its query and the
/// connection the answer goes to.
pub struct Ctx<'a> {
    pub app: &'a Arc<App>,
    pub req: &'a Request,
    pub conn: &'a mut Conn,
    pub query: Vec<(String, String)>,
    pub method: String,
}

/// The largest JSON body read (the Python server reads any length; a
/// project is far smaller)
pub const BODY_MAX: usize = 64 << 20;

impl Ctx<'_> {
    pub fn q(&self, name: &str) -> Option<&str> {
        self.query
            .iter()
            .find(|(k, _)| k == name)
            .map(|(_, v)| v.as_str())
    }

    /// int(self.headers.get("Content-Length") or 0)
    pub fn content_length(&self) -> Res<i64> {
        match self.req.header("Content-Length") {
            None | Some("") => Ok(0),
            Some(v) => {
                let t = crate::py::int_text(v)?;
                Ok(t.parse::<i64>()
                    .unwrap_or(if t.starts_with('-') { i64::MIN } else { i64::MAX }))
            }
        }
    }

    /// rfile.read(n), n bytes at most BODY_MAX
    pub fn read(&mut self, n: i64) -> Res<Vec<u8>> {
        if n < 0 {
            // (rfile.read(-1) waits for the client to close: refused here)
            return Err(Fail::Bad("negative Content-Length".into()));
        }
        if n as u64 > BODY_MAX as u64 {
            return Err(Fail::TooLarge(BODY_MAX));
        }
        self.conn
            .read_body(n as usize)
            .map_err(|e| Fail::Io(sys::strerror(&e)))
    }

    /// Handler.body_json(): the body as a JSON object
    pub fn body_json(&mut self) -> Res<Vec<(String, Json)>> {
        let n = self.content_length()?;
        let mut raw = self.read(n)?;
        if raw.is_empty() {
            raw = b"{}".to_vec();
        }
        // (json.loads of bytes: UTF-8, its BOM taken off)
        if raw.starts_with(b"\xef\xbb\xbf") {
            raw.drain(..3);
        }
        let text = crate::zip::utf8(&raw)?;
        let (body, long) = match crate::pyjson::loads_long(&text, self.app.py.v313())? {
            Ok(x) => x,
            Err(f) => {
                return Err(Fail::Bad(match f.located(&text) {
                    Ok((msg, line, col)) => {
                        let pos = match &f {
                            crate::pyjson::Fail::Decode(_, p) => *p,
                            _ => 0,
                        };
                        format!("{msg}: line {line} column {col} (char {pos})")
                    }
                    Err(m) => m,
                }))
            }
        };
        if !long.is_empty() {
            return Err(Fail::Project {
                message: "the request has a number too large".into(),
                issues: Json::Arr(
                    long.into_iter()
                        .map(|(p, m)| {
                            Json::Obj(vec![
                                ("path".into(), Json::Str(p)),
                                ("message".into(), Json::Str(m)),
                            ])
                        })
                        .collect(),
                ),
                code: Json::str("schema_invalid"),
                params: Json::Null,
            });
        }
        match body {
            Json::Obj(o) => Ok(o),
            _ => Err(Fail::Bad("the request body must be a JSON object".into())),
        }
    }

    /// Handler._send: the answer with the headers every answer has
    pub fn send(&mut self, status: u16, body: &[u8], ctype: &str, extra: &[(&str, String)]) {
        let mut h: Vec<(&str, String)> = vec![
            ("Content-Type", ctype.to_string()),
            ("Content-Length", body.len().to_string()),
            ("Cache-Control", "no-store".into()),
            ("X-Content-Type-Options", "nosniff".into()),
        ];
        h.extend(extra.iter().cloned());
        let _ = self.conn.respond(status, &h, body);
    }

    /// A file as the answer, read and written in pieces, as `send` answers its bytes
    pub fn send_file(&mut self, path: &str, ctype: &str) -> crate::errors::Result<()> {
        let mut f = crate::pypath::open_rb(path)?;
        let size = f.metadata().map_err(|e| crate::pypath::os_error(&e, path))?.len();
        let head = [
            ("Content-Type", ctype.to_string()),
            ("Content-Length", size.to_string()),
            ("Cache-Control", "no-store".to_string()),
            ("X-Content-Type-Options", "nosniff".to_string()),
        ];
        if self.conn.respond_head(200, &head).is_ok() && self.method != "HEAD" {
            self.pieces(&mut f, size);
        }
        Ok(())
    }

    /// The next `left` bytes of a file, 64 KB at a time (the page may leave them)
    pub fn pieces(&mut self, f: &mut std::fs::File, mut left: u64) {
        let mut buf = vec![0u8; 1 << 16];
        while left > 0 {
            let want = left.min(buf.len() as u64) as usize;
            match std::io::Read::read(f, &mut buf[..want]) {
                Ok(n) if n > 0 && self.conn.write_more(&buf[..n]).is_ok() => left -= n as u64,
                _ => break,
            }
        }
    }

    /// Handler.json
    pub fn json(&mut self, obj: &Json) {
        self.json_status(obj, 200);
    }

    pub fn json_status(&mut self, obj: &Json, status: u16) {
        let body = json::dumps_with(obj, false, false);
        self.send(status, body.as_bytes(), "application/json; charset=utf-8", &[]);
    }

    /// Handler.fail
    pub fn fail(&mut self, status: u16, message: &str, extra: Vec<(String, Json)>) {
        let mut o = vec![("error".to_string(), Json::str(message))];
        for (k, v) in extra {
            json::set(&mut o, &k, v);
        }
        self.json_status(&Json::Obj(o), status);
    }

    /// The answer to a Fail, as route()'s except clauses give it
    pub fn answer(&mut self, f: Fail) {
        let detail = |d: &str| vec![("detail".to_string(), Json::str(d))];
        match f {
            Fail::Permission(m) => self.fail(
                403,
                &m,
                vec![
                    ("code".into(), Json::str("forbidden")),
                    ("params".into(), Json::Obj(detail(&m))),
                ],
            ),
            Fail::Bad(m) => self.fail(
                400,
                &format!("bad request: {m}"),
                vec![
                    ("code".into(), Json::str("bad_request")),
                    ("params".into(), Json::Obj(detail(&m))),
                ],
            ),
            Fail::Refused { message, code, params } => self.fail(400, &message, coded(&Json::str(code), &params)),
            Fail::NotFound(file) => self.fail(
                404,
                &format!("not found: {file}"),
                vec![
                    ("code".into(), Json::str("not_found")),
                    (
                        "params".into(),
                        Json::Obj(vec![("file".into(), Json::str(&file))]),
                    ),
                ],
            ),
            Fail::Conflict {
                message,
                code,
                params,
            } => self.fail(409, &message, coded(&code, &params)),
            Fail::Project {
                message,
                issues,
                code,
                params,
            } => {
                let mut extra = vec![("issues".to_string(), issues)];
                extra.extend(coded(&code, &params));
                self.fail(422, &message, extra)
            }
            Fail::Oncemore {
                message,
                hint,
                details,
                code,
                params,
            } => {
                let mut extra = vec![("hint".to_string(), hint)];
                let mut d = details;
                for (k, v) in coded(&code, &params) {
                    json::set(&mut d, &k, v);
                }
                extra.extend(d);
                self.fail(422, &message, extra)
            }
            Fail::Io(d) => self.fail(
                500,
                &format!("cannot read or write: {d}"),
                vec![
                    ("code".into(), Json::str("io_error")),
                    ("params".into(), Json::Obj(detail(&d))),
                ],
            ),
            Fail::TooLarge(n) => self.fail(
                413,
                &format!("the request is larger than {n} bytes"),
                vec![
                    ("code".into(), Json::str("too_large")),
                    (
                        "params".into(),
                        Json::Obj(vec![("limit".into(), Json::Int(n as i64))]),
                    ),
                ],
            ),
            Fail::NotPorted(what) => self.fail(
                501,
                &format!("{what} is not ported to the Rust server yet"),
                vec![
                    ("code".into(), Json::str("not_ported")),
                    (
                        "params".into(),
                        Json::Obj(vec![("endpoint".into(), Json::str(&what))]),
                    ),
                ],
            ),
            Fail::Drop(why) => {
                eprintln!("error answering {} {}: {why}", self.req.command, self.req.path);
            }
        }
    }
}

/// secrets.compare_digest(a, b) of two str: refused (TypeError) when
/// either has a character outside ASCII
fn compare_digest(a: &str, b: &str) -> Option<bool> {
    if !a.is_ascii() || !b.is_ascii() {
        return None;
    }
    let (a, b) = (a.as_bytes(), b.as_bytes());
    let mut diff = (a.len() != b.len()) as u8;
    for i in 0..a.len().max(b.len()) {
        diff |= a.get(i).unwrap_or(&0) ^ b.get(i).unwrap_or(&1);
    }
    Some(diff == 0)
}

/// Handler.route(method)
fn route(app: &Arc<App>, conn: &mut Conn, req: &Request) {
    let method = req.command.clone();
    let port = *app.port.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
    let mut ctx = Ctx {
        app,
        req,
        conn,
        query: vec![],
        method: method.clone(),
    };
    let host = req.header("Host").unwrap_or("").to_lowercase();
    if host != format!("127.0.0.1:{port}") && host != format!("localhost:{port}") {
        return ctx.fail(403, "bad host", vec![]);
    }
    let (path, query) = http::urlsplit(&req.path);
    ctx.query = http::parse_qs_dict(&query);
    if !path.starts_with("/api/") {
        if method == "GET" || method == "HEAD" {
            return api::static_file(&mut ctx, &path);
        }
        return ctx.fail(405, "method not allowed", vec![]);
    }
    // <img> cannot send headers: frames and images may carry ?token=
    let mut token = req.header("X-Oncemore-Token").unwrap_or("").to_string();
    if token.is_empty()
        && !ctx.query.is_empty()
        && (method == "GET" || method == "HEAD")
        && ["/api/frame?", "/api/adjusted?", "/api/file?", "/api/proxy?", "/api/waveform?", "/api/sound_preview?", "/api/title_frame?", "/api/still?", "/api/design_font?", "/api/try_picture?", "/api/reopen_picture?"]
            .iter()
            .any(|p| req.path.starts_with(p))
    {
        token = ctx.q("token").unwrap_or("").to_string();
    }
    match compare_digest(&token, &app.token) {
        None => {
            return ctx.answer(Fail::Drop(
                "TypeError: comparing strings with non-ASCII characters is not supported".into(),
            ))
        }
        Some(false) => return ctx.fail(401, "missing or wrong token", vec![]),
        Some(true) => {}
    }
    let name = path["/api/".len()..].to_string();
    if let Some(Err(f)) = api::dispatch(&mut ctx, &method, &name) {
        ctx.answer(f);
    }
}

/// A request whose answer panics (a fault of oncemore's) is answered as one,
/// 500 with the code `internal`, and the server goes on: every lock is taken
/// whatever became of the one who held it last (DECISIONS §440).
fn guarded(conn: &mut Conn, answer: impl FnOnce(&mut Conn)) {
    let ran = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| answer(conn)));
    if let Err(why) = ran {
        if conn.answered {
            return; // (part of an answer is out already: the connection is closed on it)
        }
        let text = why
            .downcast_ref::<String>()
            .cloned()
            .or_else(|| why.downcast_ref::<&str>().map(|x| x.to_string()))
            .unwrap_or_default();
        let body = Json::Obj(vec![
            ("error".into(), Json::Str(format!("internal error: {text}"))),
            ("code".into(), Json::str("internal")),
            ("params".into(), Json::Obj(vec![("detail".into(), Json::Str(text))])),
        ]);
        let body = json::dumps_with(&body, false, false).into_bytes();
        let headers = [
            ("Content-Type", "application/json; charset=utf-8".to_string()),
            ("Content-Length", body.len().to_string()),
        ];
        let _ = conn.respond(500, &headers, &body);
    }
}

/// One connection: one request read and answered (the Python server's
/// protocol is HTTP/1.0: it never keeps a connection open).
fn handle(app: &Arc<App>, stream: std::net::TcpStream) {
    let server = format!("oncemore/{}", app.version);
    let Ok(mut conn) = Conn::new(stream, app.py, server) else {
        return;
    };
    if let Ok(Some(req)) = conn.read_request() {
        match req.command.as_str() {
            "GET" | "HEAD" | "POST" | "PUT" => guarded(&mut conn, |c| route(app, c, &req)),
            other => {
                let _ = conn.send_error(
                    501,
                    Some(&format!("Unsupported method ({})", crate::py::repr_str(other))),
                    None,
                );
            }
        }
    }
    conn.finish();
}

/// make_server: the app and a listener on 127.0.0.1 (port 0: any free one)
pub fn make_server(project_dir: &str, port: u16) -> std::io::Result<(Arc<App>, TcpListener)> {
    // (the menu fonts found and measured are kept, as Python keeps them)
    crate::clirun::keep_fonts();
    let app = App::new(project_dir);
    let listener = TcpListener::bind(("127.0.0.1", port))?;
    *app.port.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = listener.local_addr()?.port();
    Ok((Arc::new(app), listener))
}

/// serve_forever: a thread for each connection
pub fn serve_forever(app: Arc<App>, listener: TcpListener) {
    for stream in listener.incoming() {
        let Ok(stream) = stream else { continue };
        let app = app.clone();
        std::thread::spawn(move || handle(&app, stream));
    }
}

/// note_recent(path): this folder first in File > Open recent
pub fn note_recent(path: &str) {
    let mut items = vec![Json::str(path)];
    for x in api::recent_projects() {
        if let Some(p) = x.get("path").and_then(Json::as_str) {
            if p != path {
                items.push(Json::str(p));
            }
        }
    }
    items.truncate(api::RECENT_KEEP);
    let dir = sys::config_dir();
    let tmp = sys::join(&dir, "recent.json.tmp");
    let _ = std::fs::create_dir_all(&dir)
        .and_then(|_| std::fs::write(&tmp, api::dumps_indent(&Json::Arr(items), 1)))
        .and_then(|_| std::fs::rename(&tmp, sys::join(&dir, "recent.json")));
}

/// `oncemore-core gui [project] [--port N] [--no-browser] [--json] [-v]`,
/// as `oncemore gui` takes them; the exit status.
pub fn main(args: &[String]) -> i32 {
    let usage = "usage: oncemore-core gui [-h] [--json] [-v] [--port PORT] [--no-browser] [--lifeline] [project]";
    let (mut project, mut port, mut browser, mut json_mode, mut lifeline) = (None::<String>, 0u16, true, false, false);
    let mut i = 0;
    while i < args.len() {
        let a = &args[i];
        let value = |i: &mut usize| -> Option<String> {
            if let Some((_, v)) = a.split_once('=') {
                return Some(v.to_string());
            }
            *i += 1;
            args.get(*i).cloned()
        };
        match a.as_str() {
            "-h" | "--help" => {
                println!("{usage}");
                return 0;
            }
            "--no-browser" => browser = false,
            "--json" => json_mode = true,
            // (the app: its engine ends when its input does; DECISIONS §498)
            "--lifeline" => lifeline = true,
            "-v" | "--verbose" => {}
            _ if a == "--port" || a.starts_with("--port=") => {
                let Some(v) = value(&mut i) else {
                    eprintln!("{usage}\noncemore-core gui: error: argument --port: expected one argument");
                    return 2;
                };
                match crate::py::int_text(&v).ok().and_then(|t| t.parse::<i64>().ok()) {
                    Some(p) if (0..=65535).contains(&p) => port = p as u16,
                    _ => {
                        eprintln!(
                            "{usage}\noncemore-core gui: error: argument --port: invalid int value: {}",
                            crate::py::repr_str(&v)
                        );
                        return 2;
                    }
                }
            }
            _ if a.starts_with('-') && a.len() > 1 => {
                eprintln!("{usage}\noncemore-core gui: error: unrecognized arguments: {a}");
                return 2;
            }
            _ if project.is_none() => project = Some(a.clone()),
            _ => {
                eprintln!("{usage}\noncemore-core gui: error: unrecognized arguments: {a}");
                return 2;
            }
        }
        i += 1;
    }
    if lifeline {
        crate::children::lifeline();
    }
    crate::children::on_signals(|sig| {
        crate::children::end_all();
        std::process::exit(128 + sig);
    });
    let mut path = crate::pypath::abspath(project.as_deref().unwrap_or("."));
    if sys::isfile(&path) {
        path = sys::dirname(&path);
    }
    if let Err(e) = std::fs::create_dir_all(&path) {
        eprintln!("error: cannot make {path}: {}", sys::strerror(&e));
        return 1;
    }
    let (app, listener) = match make_server(&path, port) {
        Ok(x) => x,
        Err(e) => {
            eprintln!("error: {}", sys::strerror(&e));
            return 1;
        }
    };
    let dir = app.dir();
    note_recent(&dir);
    let url = format!(
        "http://127.0.0.1:{}/#token={}",
        *app.port.lock().unwrap_or_else(std::sync::PoisonError::into_inner),
        app.token
    );
    let msg = format!("oncemore GUI for {dir}\n  {url}\n  (Ctrl+C to quit)");
    if json_mode {
        let ev = Json::Obj(vec![
            ("event".into(), Json::str("log")),
            ("level".into(), Json::str("info")),
            ("message".into(), Json::Str(msg)),
        ]);
        println!("{}", json::dumps_with(&ev, false, false));
    } else {
        eprintln!("{msg}");
    }
    if browser {
        let opener = if cfg!(target_os = "macos") {
            "open"
        } else {
            "xdg-open"
        };
        let url = url.clone();
        std::thread::spawn(move || {
            std::thread::sleep(std::time::Duration::from_millis(500));
            // (the browser is the person's: it stays when oncemore ends, §498)
            let _ = std::process::Command::new(opener)
                .arg(url)
                .stdout(std::process::Stdio::null())
                .stderr(std::process::Stdio::null())
                .spawn();
        });
    }
    serve_forever(app, listener);
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};

    fn ask(app: &Arc<App>, listener: &TcpListener, head: &str) -> String {
        let mut c = std::net::TcpStream::connect(listener.local_addr().unwrap()).unwrap();
        let (served, _) = listener.accept().unwrap();
        c.write_all(head.as_bytes()).unwrap();
        handle(app, served);
        let mut got = String::new();
        let _ = c.read_to_string(&mut got);
        got
    }

    /// §440: a panic in an answer is a 500 that says so, and what the one
    /// who panicked held can still be used by the next request
    #[test]
    fn a_panic_is_answered_and_leaves_the_server_working() {
        let dir = std::env::temp_dir().join(format!("oncemore-guard-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let (app, listener) = make_server(dir.to_str().unwrap(), 0).unwrap();
        let mut c = std::net::TcpStream::connect(listener.local_addr().unwrap()).unwrap();
        let (served, _) = listener.accept().unwrap();
        let mut conn = Conn::new(served, app.py, "oncemore/test".into()).unwrap();
        c.write_all(b"GET /api/jobs HTTP/1.0\r\n\r\n").unwrap();
        conn.read_request().unwrap().unwrap();
        guarded(&mut conn, |_| {
            let _held = (
                app.save_lock.lock().unwrap(),
                app.jobs.lock().unwrap(),
                app.proj.lock().unwrap(),
                app.drawtext.lock().unwrap(),
            );
            panic!("on purpose");
        });
        conn.finish();
        let mut got = String::new();
        let _ = c.read_to_string(&mut got);
        assert!(got.contains(" 500 "), "{got}");
        assert!(got.contains("\"code\": \"internal\"") && got.contains("on purpose"), "{got}");
        assert!(app.jobs.is_poisoned());
        let port = listener.local_addr().unwrap().port();
        let head = |path: &str| {
            format!("GET {path} HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nX-Oncemore-Token: {}\r\n\r\n", app.token)
        };
        for path in ["/api/project", "/api/settings", "/api/tools"] {
            let got = ask(&app, &listener, &head(path));
            assert!(!got.is_empty() && !got.contains("\"internal\""), "{path}: {got}");
        }
        let _ = std::fs::remove_dir_all(&dir);
    }
}
