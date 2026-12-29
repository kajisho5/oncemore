//! `oncemore mcp` (oncemore/mcp.py, DECISIONS §422): the MCP server AI
//! assistants author discs through, in Rust.
//!
//! JSON-RPC 2.0 messages, one per line, on stdin and stdout, read and
//! written as the Python server reads and writes them: the line decoded as
//! UTF-8 (a byte that is not stops the server, as it stops Python's), its
//! ends "\n", "\r\n" or "\r", stripped of Python's whitespace, read by
//! json.loads's rules, and the answer written by json.dumps with
//! ensure_ascii=False. Both protocol eras, the same errors and codes, the
//! same tool list (mcp_tools.json, the Python server's own, with the
//! presets' ids put in from the Rust presets) and the same schema checks
//! of a call's arguments.
//!
//! Every tool runs here (step 10c, DECISIONS §437), the commands behind
//! them as the command line runs them and a build as the app's server runs
//! it, with the menu font found as the command line finds it. A module that
//! still says it is not ported is answered as a tool error with `code:
//! "not_ported"`.

use std::collections::HashMap;
use std::io::{Read, Write};
use std::sync::Arc;

use crate::argparse::Namespace;
use crate::clirun::{self, Env};
use crate::errors::PyErr;
use crate::gui;
use crate::json::{self, Json};
use crate::{graph, presets, project, pyjson, pyos, pypath, unicode};

const MODERN: [&str; 1] = ["2026-07-28"];
const LEGACY: [&str; 4] = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
const META: &str = "io.modelcontextprotocol/";
const PROJECT_FILENAME: &str = "project.oncemore.json";
/// the tools as mcp.Server.tool_list() gives them
const TOOLS: &str = include_str!("mcp_tools.json");
/// The tools 2.0 added, which the Python engine does not have (DECISIONS §491)
const TOOLS_2: &str = include_str!("mcp_tools_2.json");
const SCHEMA: &str = include_str!("../../oncemore/project.schema.json");

const INSTRUCTIONS: &str = "\
oncemore authors DVD-Video and Blu-ray discs with menus, chapters, playlists and
subtitles from video files. A project is a folder holding project.oncemore.json
and the media it uses (usually in media/). Every tool names the folder.

Typical flow: create_project (or read_project on an existing folder) ->
import_media for the user's videos -> edit the project JSON (write_project or
edit_project; call project_format first for the schema: titles[], menus[] with
buttons whose action is title:<id>, menu:<id>, chapter:<id>:<n>, playall ...)
-> validate -> preview_menu to look at a menu -> simulate to press remote keys
-> build (runs in the background; poll build_status). Times are seconds or
\"HH:MM:SS\". Menus are laid out on a 720-wide grid (480 high NTSC, 576 PAL).
A project needs at least one title to be valid: add the first title (and its
menu) in one write. Invalid projects are never written; the issues come back.";

/// (2.0, §492)
const PICTURE_2: &str = "
A title's own picture and what stands over it are keys of the title: rotate (90, 180, 270), flip, adjust
({brightness, warmth, tint: 0 leaves it; contrast, saturation: 1 leaves it; crop: {x, y, w, h} in fractions}) and overlays, for example
{\"overlays\": [{\"text\": \"Summer\", \"x\": 90, \"y\": 370, \"size\": 36, \"start\": 2, \"end\": 7, \"fade_in\": 0.5},
{\"file\": \"media/logo.png\", \"x\": 600, \"y\": 40, \"w\": 80}]}. The title is encoded for them.";

fn instructions() -> String {
    if crate::contract::as_1_6() { INSTRUCTIONS.to_string() } else { format!("{INSTRUCTIONS}{PICTURE_2}") }
}

/// What the tools need that is not ported yet: nothing (DECISIONS §437).
pub const NOT_PORTED_TOOLS: [(&str, &str); 0] = [];

// -- how a call ends ----------------------------------------------------------------

/// What stops a tool: a ToolError (or an OncemoreError, OSError or
/// ValueError, which call() says the same way), work not ported yet, or an
/// exception call() does not catch (answered as an internal error).
enum Stop {
    Tool(String),
    NotPorted(String, String),
    Internal(String, String),
}

const ONCEMORE: [&str; 9] = [
    "OncemoreError",
    "ProjectError",
    "MissingToolsError",
    "ToolFailedError",
    "DiscFaultsError",
    "Cancelled",
    "PsdError",
    "SaveConflict",
    "NotPorted",
];
const CAUGHT: [&str; 13] = [
    "OSError",
    "FileNotFoundError",
    "PermissionError",
    "IsADirectoryError",
    "NotADirectoryError",
    "FileExistsError",
    "ValueError",
    "JSONDecodeError",
    "UnicodeDecodeError",
    "UnicodeEncodeError",
    "ScriptError",
    "SimError",
    "FontError",
];

/// An exception's message and what it carries (hint, issues, code, params)
fn parts(e: &PyErr) -> (String, Vec<(String, Json)>) {
    if let Some((m, x)) = e.message.split_once("\0\0") {
        let extra = match json::parse(x) {
            Ok(Json::Obj(items)) => items,
            _ => vec![],
        };
        (m.to_string(), extra)
    } else if let Some((m, h)) = e.message.split_once('\0') {
        (m.to_string(), vec![("hint".to_string(), Json::str(h))])
    } else {
        (e.message.clone(), vec![])
    }
}

fn extra(x: &[(String, Json)], k: &str) -> Json {
    x.iter().find(|(n, _)| n == k).map(|(_, v)| v.clone()).unwrap_or(Json::Null)
}

impl From<PyErr> for Stop {
    fn from(e: PyErr) -> Stop {
        let (message, _) = parts(&e);
        if e.kind == "NotPorted" {
            let needs = message.split_once(": it needs ").map_or("modules not ported yet", |x| x.1);
            return Stop::NotPorted(String::new(), needs.to_string());
        }
        if ONCEMORE.contains(&e.kind.as_str()) || CAUGHT.contains(&e.kind.as_str()) {
            Stop::Tool(message)
        } else {
            Stop::Internal(e.kind, message)
        }
    }
}

type Done<T> = std::result::Result<T, Stop>;

fn tool<T>(text: impl Into<String>) -> Done<T> {
    Err(Stop::Tool(text.into()))
}

/// _issues_text(message, issues)
fn issues_text(message: &str, issues: &Json) -> Done<String> {
    let mut lines = vec![message.to_string()];
    if issues.truthy() {
        for i in issues.as_arr().cloned().unwrap_or_default() {
            let path = match i.get("path") {
                Some(p) if p.truthy() => p.to_str(),
                _ => String::new(),
            };
            let Some(m) = i.get("message") else {
                return Err(Stop::Internal("KeyError".into(), "'message'".into()));
            };
            lines.push(format!("- {path}: {}", m.to_str()));
        }
    }
    Ok(lines.join("\n"))
}

/// ToolError(e.message + "\n" + e.hint) of an OncemoreError, the issues of a ProjectError
fn said(e: PyErr) -> Stop {
    let (message, x) = parts(&e);
    match e.kind.as_str() {
        "ProjectError" => match issues_text(&message, &extra(&x, "issues")) {
            Ok(t) => Stop::Tool(t),
            Err(s) => s,
        },
        "NotPorted" => Stop::from(e),
        k if ONCEMORE.contains(&k) => {
            let hint = extra(&x, "hint");
            Stop::Tool(if hint.truthy() { format!("{message}\n{}", hint.to_str()) } else { message })
        }
        _ => Stop::from(e),
    }
}

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn s(v: &str) -> Json {
    Json::str(v)
}

/// A JSON-RPC error: its code, message and data
struct Rpc(i64, String, Option<Json>);

enum Fault {
    Rpc(Rpc),
    /// an exception the server does not expect: its class and message
    Internal(String, String),
}

fn rpc<T>(code: i64, message: impl Into<String>) -> std::result::Result<T, Fault> {
    Err(Fault::Rpc(Rpc(code, message.into(), None)))
}

fn error(rid: Json, code: i64, message: &str, data: Option<Json>) -> Json {
    let mut err = vec![("code".to_string(), Json::Int(code)), ("message".to_string(), s(message))];
    if let Some(d) = data {
        err.push(("data".into(), d));
    }
    obj(vec![("jsonrpc", s("2.0")), ("id", rid), ("error", Json::Obj(err))])
}

/// merge_patch(target, patch): RFC 7386 JSON Merge Patch
pub fn merge_patch(target: &Json, patch: &Json) -> Json {
    let Json::Obj(p) = patch else { return patch.clone() };
    let mut out = match target {
        Json::Obj(t) => t.clone(),
        _ => vec![],
    };
    for (k, v) in p {
        if matches!(v, Json::Null) {
            out.retain(|(x, _)| x != k);
        } else {
            let old = out.iter().find(|(x, _)| x == k).map(|(_, v)| v.clone()).unwrap_or(Json::Null);
            json::set(&mut out, k, merge_patch(&old, v));
        }
    }
    Json::Obj(out)
}

/// The home folder of a user, as pwd.getpwnam gives it
#[cfg(unix)]
fn home_of(name: &str) -> Option<String> {
    use std::ffi::{c_char, CStr, CString};
    #[repr(C)]
    struct Passwd {
        pw_name: *mut c_char,
        pw_passwd: *mut c_char,
        pw_uid: u32,
        pw_gid: u32,
        #[cfg(target_os = "macos")]
        pw_change: std::ffi::c_long,
        #[cfg(target_os = "macos")]
        pw_class: *mut c_char,
        pw_gecos: *mut c_char,
        pw_dir: *mut c_char,
        pw_shell: *mut c_char,
        #[cfg(target_os = "macos")]
        pw_expire: std::ffi::c_long,
    }
    extern "C" {
        fn getpwnam(name: *const c_char) -> *mut Passwd;
    }
    let c = CString::new(name).ok()?;
    let p = unsafe { getpwnam(c.as_ptr()) };
    if p.is_null() {
        return None;
    }
    let dir = unsafe { (*p).pw_dir };
    if dir.is_null() {
        return None;
    }
    Some(unsafe { CStr::from_ptr(dir) }.to_string_lossy().into_owned())
}

#[cfg(not(unix))]
fn home_of(_name: &str) -> Option<String> {
    None
}

// -- the server -------------------------------------------------------------------------

pub struct Server<'a> {
    env: &'a Env,
    roots: Vec<String>,
    /// the protocol version an `initialize` chose
    legacy: Option<String>,
    /// name -> the tool as tools/list gives it
    tools: Vec<(String, Json)>,
    /// folder -> the app's state of it (its media list, its backups)
    apps: HashMap<String, Arc<gui::App>>,
}

/// The formats the tool `build` takes
fn build_formats() -> Vec<&'static str> {
    if crate::contract::as_1_6() {
        vec!["dvd", "bluray", "web"]
    } else {
        vec!["dvd", "bluray", "uhd", "avchd", "web"]
    }
}

/// What `build` says of itself in 2.0
const BUILD_2: &str = "Encode and author the disc in the background (minutes; a 4K disc: hours): a DVD, Blu-ray or 4K Blu-ray (uhd, \
     experimental: not every player reads one) image (.iso) or folder (VIDEO_TS / BDMV) in <folder>/output; (format avchd) an image to burn on \
     a Blu-ray disc, or with output folder the files for a memory card or USB stick; or (format web) a folder a browser plays as the disc. \
     Returns a job id; follow it with build_status.";

/// A tool's value at a path of keys, set
fn set_at(tool: &mut Json, path: &[&str], v: Json) {
    let (last, first) = path.split_last().expect("a path");
    let mut node = tool;
    for k in first {
        let Json::Obj(items) = node else { return };
        node = &mut items.iter_mut().find(|(x, _)| x == k).expect("the tool's schema").1;
    }
    if let Json::Obj(items) = node {
        json::set(items, last, v);
    }
}

/// The tool list, the presets' ids from the Rust presets
pub fn tool_list() -> Json {
    let mut tools = json::parse(TOOLS).expect("mcp_tools.json");
    if let (Json::Arr(ts), Ok(Json::Arr(more)), false) = (&mut tools, json::parse(TOOLS_2), crate::contract::as_1_6()) {
        // (2.0's formats: the list above is the Python server's own)
        for t in ts.iter_mut().filter(|t| t.get("name").and_then(Json::as_str) == Some("build")) {
            set_at(t, &["description"], s(BUILD_2));
            set_at(t, &["inputSchema", "properties", "format", "enum"], Json::Arr(build_formats().into_iter().map(s).collect()));
            set_at(t, &["inputSchema", "properties", "format", "description"], s("Default: the project's disc.format."));
        }
        ts.extend(more);
    }
    let ids = Json::Arr(
        presets::list_presets(None)
            .as_arr()
            .cloned()
            .unwrap_or_default()
            .iter()
            .map(|x| x.get("id").cloned().unwrap_or(Json::Null))
            .collect(),
    );
    if let Json::Arr(ts) = &mut tools {
        for t in ts.iter_mut() {
            if t.get("name").and_then(Json::as_str) != Some("create_project") {
                continue;
            }
            set_at(t, &["inputSchema", "properties", "preset", "enum"], ids.clone());
        }
    }
    tools
}

fn server_info() -> Json {
    obj(vec![("name", s("oncemore")), ("title", s("oncemore disc authoring")), ("version", Json::Str(crate::cli::version()))])
}

fn capabilities() -> Json {
    obj(vec![("tools", obj(vec![("listChanged", Json::Bool(false))]))])
}

fn supported() -> Json {
    Json::Arr(MODERN.iter().chain(LEGACY.iter()).map(|v| s(v)).collect())
}

impl<'a> Server<'a> {
    pub fn new(roots: Option<Vec<String>>, env: &'a Env) -> Server<'a> {
        let mut me = Server { env, roots: vec![], legacy: None, tools: vec![], apps: HashMap::new() };
        let given = roots.filter(|r| !r.is_empty()).unwrap_or_else(|| vec!["~".into()]);
        me.roots = given.iter().map(|r| gui::sys::realpath(&me.expanduser(r))).collect();
        for t in tool_list().as_arr().cloned().unwrap_or_default() {
            let name = t.get("name").map(Json::to_str).unwrap_or_default();
            me.tools.push((name, t));
        }
        me
    }

    /// os.path.expanduser, ~user too
    fn expanduser(&self, p: &str) -> String {
        if !p.starts_with('~') {
            return p.to_string();
        }
        let i = p[1..].find('/').map_or(p.len(), |k| k + 1);
        if i == 1 {
            return pypath::expanduser(p, &self.env.home);
        }
        match home_of(&p[1..i]) {
            None => p.to_string(),
            Some(h) => {
                let out = format!("{}{}", h.trim_end_matches('/'), &p[i..]);
                if out.is_empty() {
                    "/".into()
                } else {
                    out
                }
            }
        }
    }

    // -- paths ---------------------------------------------------------------------------

    fn path(&self, value: &Json, what: &str) -> Done<String> {
        let v = match value {
            Json::Str(v) if !unicode::strip(v).is_empty() => v,
            _ => return tool(format!("{what}: give an absolute path")),
        };
        let p = self.expanduser(unicode::strip(v));
        if !p.starts_with('/') {
            return tool(format!("{what}: {} is not an absolute path", value.repr()));
        }
        if p.contains('\0') {
            // (os.lstat refuses it in realpath: a ValueError, said as one)
            return tool(if self.env.flavor.minor >= 12 {
                "lstat: embedded null character in path"
            } else {
                "embedded null byte"
            });
        }
        let p = gui::sys::realpath(&p);
        let inside = self.roots.iter().any(|r| p == *r || p.starts_with(&format!("{}/", r.trim_end_matches('/'))));
        if !inside {
            return tool(format!(
                "{what}: {p} is outside the folders this server may use ({}; see `oncemore mcp --root`)",
                self.roots.join(", ")
            ));
        }
        Ok(p)
    }

    fn project_dir(&self, args: &Json) -> Done<String> {
        let d = self.path(args.get("folder").unwrap_or(&Json::Null), "folder")?;
        if !pyos::isfile(&pypath_join(&d, PROJECT_FILENAME)) {
            return tool(format!("no project in {d} (create_project makes one)"));
        }
        Ok(d)
    }

    fn app(&mut self, d: &str) -> &Arc<gui::App> {
        let minor = self.env.flavor.minor;
        self.apps.entry(d.to_string()).or_insert_with(|| {
            let mut app = gui::App::new(d);
            app.py = gui::http::Py { minor: minor as u32 };
            Arc::new(app)
        })
    }

    // -- the project ---------------------------------------------------------------------

    /// App.load()
    fn load(&self, d: &str) -> Done<Option<Json>> {
        let path = pypath_join(d, PROJECT_FILENAME);
        if !pyos::isfile(&path) {
            return Ok(None);
        }
        match project::read_json(&path, self.env.flavor.v313)? {
            Ok(v) => Ok(Some(v)),
            Err(r) => Err(Stop::from(crate::convertmenu::refused::<()>(&r).unwrap_err())),
        }
    }

    /// App.output_dir()
    fn output_dir(&self, d: &str) -> Done<String> {
        let saved = self.load(d)?.filter(Json::truthy).unwrap_or(Json::Obj(vec![]));
        let disc = match &saved {
            Json::Obj(_) => saved.get("disc").cloned().filter(Json::truthy).unwrap_or(Json::Obj(vec![])),
            other => {
                return Err(Stop::Internal(
                    "AttributeError".into(),
                    format!("'{}' object has no attribute 'get'", other.class()),
                ))
            }
        };
        let folder = match &disc {
            Json::Obj(_) => disc.get("output_folder").cloned().unwrap_or(Json::Null),
            _ => Json::Null,
        };
        if !folder.truthy() {
            return Ok(pypath_join(d, "output"));
        }
        match folder {
            Json::Str(f) => Ok(gui::sys::normpath(&pypath_join(d, &self.expanduser(&f)))),
            other => Err(Stop::Internal(
                "TypeError".into(),
                format!("expected str, bytes or os.PathLike object, not {}", other.class()),
            )),
        }
    }

    /// App.media()
    fn media(&mut self, d: &str) -> Done<Json> {
        let built = gui::sys::realpath(&self.output_dir(d)?);
        let app = self.app(d);
        let mut out = vec![];
        gui::api::walk(app, d, d, &built, &mut out);
        Ok(Json::Arr(out))
    }

    /// App.check(data): never refuses a project, says what is wrong with it
    fn check(&self, d: &str, data: &Json) -> Done<Json> {
        let path = pypath_join(d, PROJECT_FILENAME);
        match clirun::build_for_mcp(self.env, data, &path, true) {
            Ok(p) => {
                let nav = graph::check(&p, true)?;
                let mut warnings: Vec<Json> = p.warnings.iter().map(|w| s(w)).collect();
                for n in nav.as_arr().cloned().unwrap_or_default() {
                    if n.get("level").and_then(Json::as_str) == Some("warning") {
                        let g = |k: &str| n.get(k).map(Json::to_str).unwrap_or_default();
                        warnings.push(Json::Str(format!("{}: {}", g("path"), g("message"))));
                    }
                }
                Ok(obj(vec![
                    ("valid", Json::Bool(true)),
                    ("issues", Json::Arr(vec![])),
                    ("navigation", nav),
                    ("warnings", Json::Arr(warnings)),
                ]))
            }
            Err(e) if e.kind == "ProjectError" => {
                let (message, x) = parts(&e);
                let issues = extra(&x, "issues");
                let issues = if issues.truthy() {
                    issues
                } else {
                    let mut one = vec![("path".to_string(), s("")), ("message".to_string(), Json::Str(message))];
                    if let Json::Obj(c) = crate::errors::coded(&extra(&x, "code"), &extra(&x, "params")) {
                        one.extend(c);
                    }
                    Json::Arr(vec![Json::Obj(one)])
                };
                Ok(obj(vec![("valid", Json::Bool(false)), ("issues", issues), ("warnings", Json::Arr(vec![]))]))
            }
            Err(e) => Err(Stop::from(e)),
        }
    }

    /// Server.read(d)
    fn read(&mut self, d: &str) -> Done<Vec<(String, Json)>> {
        let data = self.load(d)?;
        let media = self.media(d)?;
        let check = match &data {
            Some(v) => self.check(d, v)?,
            None => Json::Null,
        };
        Ok(vec![
            ("folder".into(), s(d)),
            ("project".into(), data.unwrap_or(Json::Null)),
            ("media".into(), media),
            ("check".into(), check),
        ])
    }

    /// Server.save(d, data, check)
    fn save(&mut self, d: &str, data: &Json, check: bool) -> Done<()> {
        let path = pypath_join(d, PROJECT_FILENAME);
        if check {
            if let Err(e) = clirun::build_for_mcp(self.env, data, &path, true) {
                if e.kind != "ProjectError" {
                    return Err(Stop::from(e));
                }
                let (message, x) = parts(&e);
                return tool(issues_text(&format!("not written: {message}"), &extra(&x, "issues"))?);
            }
        }
        // App.save(data): a backup kept, the file written through a temporary one
        let app = self.app(d);
        let _guard = app.save_lock.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let _alone = crate::writes::alone(&path);
        let _ = gui::api::backup(app, false);
        crate::writes::put(&path, data)?;
        Ok(())
    }

    /// Server.run_cli(fn, **kw): the command's result, its warnings beside it
    fn run_cli(&self, func: &str, items: Vec<(&str, Json)>) -> Done<Json> {
        let mut ns = Namespace::default();
        for (k, v) in items {
            ns.set(k, v);
        }
        let (out, done) = clirun::run_for_mcp(func, ns, self.env);
        if let Err(e) = done {
            return Err(said(e));
        }
        let events: Vec<Json> = out.lines().filter_map(|l| json::parse(l).ok()).collect();
        let Some(result) = events.iter().rev().find(|e| e.get("event") == Some(&s("result"))) else {
            return tool("no result");
        };
        let warnings: Vec<Json> = events
            .iter()
            .filter(|e| e.get("event") == Some(&s("log")) && e.get("level") == Some(&s("warn")))
            .map(|e| e.get("message").cloned().unwrap_or(Json::Null))
            .collect();
        let Json::Obj(items) = result else { return tool("no result") };
        let mut out: Vec<(String, Json)> = items.iter().filter(|(k, _)| k != "event" && k != "ok").cloned().collect();
        if !warnings.is_empty() {
            json::set(&mut out, "warnings", Json::Arr(warnings));
        }
        Ok(Json::Obj(out))
    }

    // -- the tools -----------------------------------------------------------------------

    fn run_tool(&mut self, name: &str, args: &Json) -> Done<Json> {
        let get = |k: &str| args.get(k).cloned().unwrap_or(Json::Null);
        let flag = |k: &str| args.get(k).is_some_and(Json::truthy);
        match name {
            "project_format" => {
                let schema = json::parse(SCHEMA)?;
                Ok(obj(vec![("schema", schema), ("notes", s(&instructions()))]))
            }
            "create_project" => {
                let d = self.path(&get("folder"), "folder")?;
                if pyos::exists(&pypath_join(&d, PROJECT_FILENAME)) && !flag("overwrite") {
                    return tool(format!("{d} already has a project (read_project, or overwrite: true)"));
                }
                let or = |k: &str, dflt: &str| args.get(k).cloned().unwrap_or_else(|| s(dflt));
                let (standard, aspect) = (or("standard", "NTSC"), or("aspect", "16:9"));
                if flag("preset") {
                    let pid = get("preset").to_str();
                    let res = match presets::new(&pid, &d, &get("label"), &get("standard"), &get("aspect"), true) {
                        Ok(r) => r,
                        Err(e) if ONCEMORE.contains(&e.kind.as_str()) && e.kind != "NotPorted" => {
                            let (message, x) = parts(&e);
                            let hint = extra(&x, "hint");
                            return tool(if hint.truthy() { format!("{message}\n{}", hint.to_str()) } else { message });
                        }
                        Err(e) => return Err(Stop::from(e)),
                    };
                    let mut out = self.read(&d)?;
                    json::set(&mut out, "slots", res.get("slots").cloned().unwrap_or(Json::Null));
                    return Ok(Json::Obj(out));
                }
                if flag("test_disc") || flag("sample") {
                    let test = flag("test_disc");
                    let mut ns = Namespace::default();
                    for (k, v) in [("dir", s(&d)), ("format", get("test_disc")), ("standard", standard), ("aspect", aspect), ("force", Json::Bool(true))] {
                        ns.set(k, v);
                    }
                    let (made, done) = clirun::run_for_mcp(if test { "cmd_testdisc" } else { "cmd_init" }, ns, self.env);
                    done?;
                    let mut out = self.read(&d)?;
                    if test {
                        let res = made.lines().filter_map(|l| json::parse(l).ok()).find(|e| e.get("event") == Some(&s("result")));
                        json::set(&mut out, "checklist", res.and_then(|r| r.get("checklist").cloned()).unwrap_or(Json::Null));
                    }
                    return Ok(Json::Obj(out));
                }
                pyos::makedirs(&pypath_join(&d, "media"), true)?;
                let label = match get("label") {
                    Json::Str(l) if !unicode::strip(&l).is_empty() => unicode::strip(&l).to_string(),
                    _ => "MY_DISC".into(),
                };
                let data = obj(vec![
                    ("version", Json::Int(1)),
                    (
                        "disc",
                        obj(vec![("label", Json::Str(label)), ("standard", standard), ("aspect", aspect), ("target", s("DVD5"))]),
                    ),
                    ("titles", Json::Arr(vec![])),
                    ("menus", Json::Arr(vec![])),
                ]);
                self.save(&d, &data, false)?;
                Ok(Json::Obj(self.read(&d)?))
            }
            "read_project" => {
                let d = self.project_dir(args)?;
                Ok(Json::Obj(self.read(&d)?))
            }
            "write_project" => {
                let d = self.project_dir(args)?;
                let data = get("project");
                if !matches!(data, Json::Obj(_)) {
                    return tool("project must be an object");
                }
                self.save(&d, &data, true)?;
                Ok(Json::Obj(self.read(&d)?))
            }
            "edit_project" => {
                let d = self.project_dir(args)?;
                let patch = get("patch");
                if !matches!(patch, Json::Obj(_)) {
                    return tool("patch must be an object");
                }
                let path = pypath_join(&d, PROJECT_FILENAME);
                let _alone = crate::writes::alone(&path); // (no change of another's in between)
                let now = match project::read_json(&path, self.env.flavor.v313)? {
                    Ok(v) => v,
                    Err(r) => return Err(Stop::from(crate::convertmenu::refused::<()>(&r).unwrap_err())),
                };
                let data = merge_patch(&now, &patch);
                self.save(&d, &data, true)?;
                Ok(Json::Obj(self.read(&d)?))
            }
            "import_media" => self.import_media(args),
            "validate" => {
                let d = self.project_dir(args)?;
                let media = args.get("media").is_none_or(Json::truthy);
                self.run_cli("cmd_validate", vec![("project", s(&d)), ("no_media", Json::Bool(!media))])
            }
            // (2.0 reopen)
            "import_disc" => {
                let (disc, list) = (self.path(&get("disc"), "disc")?, flag("list"));
                let d = if list { ".".to_string() } else { self.path(&get("folder"), "folder")? };
                let titles = if get("titles").truthy() { get("titles") } else { Json::Null };
                self.run_cli("cmd_import_disc",
                             vec![("disc", s(&disc)), ("project", s(&d)), ("title", titles), ("list", Json::Bool(list)), ("menus", Json::Bool(flag("menus")))])
            }
            "disc_image" => {
                let disc = self.path(&get("disc"), "disc")?;
                let output = if get("output").truthy() { s(&self.path(&get("output"), "output")?) } else { Json::Null };
                self.run_cli("cmd_disc_image",
                             vec![("disc", s(&disc)), ("output", output), ("label", get("label")), ("check", Json::Bool(flag("check")))])
            }
            // (step 9c: as `oncemore template import`; DECISIONS §430)
            "import_from_template" => {
                let d = self.project_dir(args)?;
                let menus = args.get("menus").is_none_or(Json::truthy);
                self.run_cli(
                    "cmd_template",
                    vec![
                        ("template_command", s("import")),
                        ("project", s(&d)),
                        ("name", get("template")),
                        ("menus", Json::Bool(menus)),
                        ("disc", Json::Bool(flag("disc"))),
                        ("titles", Json::Bool(flag("titles"))),
                    ],
                )
            }
            "preview_menu" => {
                let d = self.project_dir(args)?;
                let tmp = pyos::mkdtemp("oncemore-mcp-")?;
                let png = pypath_join(&tmp, "menu.png");
                let res = self.run_cli(
                    "cmd_preview",
                    vec![
                        ("project", s(&d)),
                        ("menu", get("menu")),
                        ("output", s(&png)),
                        ("button", get("button")),
                        ("state", args.get("state").cloned().unwrap_or_else(|| s("highlight"))),
                        ("outline", Json::Bool(false)),
                        ("keep_work", Json::Bool(false)),
                    ],
                );
                let data = res.and_then(|r| Ok((r, std::fs::read(&png).map_err(|e| pypath::os_error(&e, &png))?)));
                let _ = std::fs::remove_dir_all(&tmp);
                let (res, data) = data?;
                let mut out = vec![("_image".to_string(), Json::Str(gui::run::base64(&data)))];
                if let Json::Obj(items) = res {
                    out.extend(items.into_iter().filter(|(k, _)| k != "path"));
                }
                Ok(Json::Obj(out))
            }
            "build" => {
                let d = self.project_dir(args)?;
                let (fmt, kind) = (get("format"), args.get("output").cloned().unwrap_or_else(|| s("iso")));
                let known = matches!(fmt, Json::Null) || build_formats().into_iter().any(|f| fmt == s(f));
                if !known || (kind != s("iso") && kind != s("folder")) {
                    return tool(format!("format: {}, output: iso | folder", build_formats().join(" | ")));
                }
                let fmt = fmt.as_str().map(str::to_string);
                let job = self
                    .app(&d)
                    .start_build(&kind.to_str(), flag("fast"), true, Json::Null, fmt, false, Json::Null, &Json::Null, true)
                    .map_err(gui::run::py_of)?;
                Ok(obj(vec![("job", s(&job.id)), ("folder", s(&d)), ("output", Json::Str(pypath_join(&d, "output")))]))
            }
            "simulate" => {
                let d = self.project_dir(args)?;
                let keys: Vec<String> = match get("keys") {
                    k if k.truthy() => k.as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect(),
                    _ => vec![],
                };
                if keys.iter().any(|k| k.contains(',')) {
                    return tool("keys: one key per item");
                }
                let drawtext = gui::sys::find("ffmpeg").is_some_and(|f| gui::sys::has_drawtext(&f));
                let res = self.run_cli(
                    "cmd_simulate",
                    vec![("project", s(&d)), ("keys", Json::Str(keys.join(","))), ("simple_layout", Json::Bool(!drawtext))],
                );
                let mut res = res?;
                if let Json::Obj(items) = &mut res {
                    items.retain(|(k, _)| k != "state");
                }
                Ok(res)
            }
            // check
            "try_disc" => {
                use crate::tried::{job, report, run};
                let d = self.project_dir(args)?;
                let disc = get("disc").to_str();
                let disc = if self.expanduser(&disc).starts_with('/') { disc } else { pypath_join(&d, &disc) };
                let disc = run::disc_path(&self.path(&Json::Str(disc), "disc")?);
                if !std::path::Path::new(&disc).exists() {
                    return tool(format!("disc: {disc} not found"));
                }
                if !flag("compare") && !flag("every_picture") {
                    if let Some((r, _)) = job::find(&disc, Some(&d))? {
                        return Ok(obj(vec![("tried", job::brief(&r)), ("report", Json::Str(report::lines(&r, "en")))]));
                    }
                }
                let job = self.app(&d).start_try(&disc, None, flag("compare"), flag("every_picture")).map_err(gui::run::py_of)?;
                Ok(obj(vec![("job", s(&job.id)), ("folder", s(&d)), ("disc", s(&disc))]))
            }
            "chapters_from_names" => self.chapters_from_names(args),
            "import_psd" => {
                let d = self.project_dir(args)?;
                let psd = get("psd").to_str();
                let full = if self.expanduser(&psd).starts_with('/') { psd } else { pypath_join(&d, &psd) };
                let psd = self.path(&Json::Str(full), "psd")?;
                self.run_cli(
                    "cmd_import_psd",
                    vec![("project", s(&d)), ("psd", s(&psd)), ("menu", get("menu")), ("first_play", Json::Bool(flag("first_play")))],
                )
            }
            "list_menu_designs" => self.run_cli("cmd_design", vec![("what", s("list"))]),
            "make_menus" => {
                let d = self.project_dir(args)?;
                let mut a = vec![("what", s(if flag("change") { "change" } else { "make" })), ("project", s(&d))];
                for k in ["design", "occasion", "heading", "sub", "lang", "menu"] {
                    if get(k).truthy() {
                        a.push((k, Json::Str(get(k).to_str())));
                    }
                }
                self.run_cli("cmd_design", a)
            }
            "convert_chapter_menu" => {
                let d = self.project_dir(args)?;
                self.run_cli("cmd_convert_chapter_menu", vec![("project", s(&d)), ("title", Json::Str(get("title").to_str()))])
            }
            "project_templates" => {
                let home = self.env.home.clone();
                let env = |k: &str| if k == "HOME" { Some(home.clone()) } else { std::env::var(k).ok() };
                let root = crate::projecttemplates::library(&crate::usertemplates::library(&env, &self.env.home));
                let list = crate::projecttemplates::list_templates(&root, self.env.flavor.v313)?;
                Ok(obj(vec![("templates", list), ("folder", Json::Str(root)), ("presets", crate::presets::list_presets(None))]))
            }
            "doctor" => match self.run_cli("cmd_doctor", vec![]) {
                Err(Stop::Tool(problem)) => Ok(obj(vec![("ok", Json::Bool(false)), ("problem", Json::Str(problem))])),
                other => other,
            },
            "build_status" => {
                let d = self.path(&get("folder"), "folder")?;
                let id = get("job").to_str();
                let job = self.apps.get(&d).and_then(|a| a.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner).get(&id));
                match job {
                    Some(job) => Ok(build_status(&job)),
                    None => tool("no such build (the server may have restarted: start it again)"),
                }
            }
            _ => Err(Stop::Internal("KeyError".into(), json::Json::str(name).repr())),
        }
    }

    fn import_media(&mut self, args: &Json) -> Done<Json> {
        let d = self.project_dir(args)?;
        let mut out = vec![];
        let files = match args.get("files") {
            Some(f) if f.truthy() => f.as_arr().cloned().unwrap_or_default(),
            _ => vec![],
        };
        for f in files {
            let src = self.path(&f, "file")?;
            if !pyos::isfile(&src) {
                return tool(format!("file: {src} not found"));
            }
            if gui::api::media_kind(&src).is_none() {
                return tool(format!(
                    "file: {} is not a kind of file a disc uses (video, audio, picture, subtitles, font, .psd)",
                    pypath::basename(&src)
                ));
            }
            let media = pypath_join(&d, "media");
            pyos::makedirs(&media, true)?;
            if src.starts_with(&format!("{media}/")) {
                out.push(s(&pypath::relpath(&src, &d)));
                continue;
            }
            let (stem, ext) = pypath::splitext(&gui::api::safe_name(&pypath::basename(&src)));
            let mut dest = crate::writes::numbered(&media, &stem, &ext, 1);
            let mut n = 2;
            while pyos::exists(&dest) {
                dest = crate::writes::numbered(&media, &stem, &ext, n);
                n += 1;
            }
            let size = std::fs::metadata(&src).map_err(|e| pypath::os_error(&e, &src))?.len();
            crate::space::check_here(&media, size as i64, "the imported file")?;
            pyos::copy(&src, &dest, true)?;
            out.push(s(&pypath::relpath(&dest, &d)));
        }
        Ok(obj(vec![("imported", Json::Arr(out))]))
    }

    fn chapters_from_names(&mut self, args: &Json) -> Done<Json> {
        let d = self.project_dir(args)?;
        let tmp = pyos::mkdtemp("oncemore-mcp-")?;
        let res = self.chapters_in(args, &d, &tmp);
        let _ = std::fs::remove_dir_all(&tmp);
        res
    }

    fn chapters_in(&self, args: &Json, d: &str, tmp: &str) -> Done<Json> {
        let get = |k: &str| args.get(k).cloned().unwrap_or(Json::Null);
        let flag = |k: &str| Json::Bool(args.get(k).is_some_and(Json::truthy));
        let inside = |p: &str| -> Done<Json> {
            let full = if self.expanduser(p).starts_with('/') { p.to_string() } else { pypath_join(d, p) };
            Ok(Json::Str(self.path(&Json::Str(full), "folder")?))
        };
        let names = get("names");
        let list = if names.truthy() {
            let all = names.as_arr().cloned().unwrap_or_default();
            if !all.iter().all(|n| !unicode::strip(&n.to_str()).is_empty()) {
                return tool("a name is empty: give each name, or take the empty one out");
            }
            let path = pypath_join(tmp, "names.csv");
            let mut text = "チーム名\r\n".to_string();
            for n in &all {
                text += &csv_field(&n.to_str());
                text += "\r\n";
            }
            std::fs::write(&path, text).map_err(|e| pypath::os_error(&e, &path))?;
            Json::Str(path)
        } else if get("names_file").truthy() {
            inside(&get("names_file").to_str())?
        } else {
            return tool("give names or names_file");
        };
        // the arguments as the command is called with them, in their order
        let float = |k: &str, dflt: f64| -> Done<f64> {
            match args.get(k) {
                None => Ok(dflt),
                Some(v) => as_float(v),
            }
        };
        let (silence, noise) = (float("silence", 5.0)?, float("noise", -40.0)?);
        // (_preroll: what float() refuses is said as the preroll's rule)
        let preroll = match float("preroll", 1.0) {
            Err(Stop::Internal(k, _)) if k == "TypeError" => f64::NAN,
            other => other?,
        };
        if !(0.0..f64::INFINITY).contains(&preroll) {
            return tool("preroll is a number of seconds from 0");
        }
        let marker = if get("marker").truthy() { inside(&get("marker").to_str())? } else { Json::Null };
        let (matched, length, edge) = (float("match", 0.6)?, float("marker_length", 8.0)?, float("edge", 1.0)?);
        let or_none = |k: &str| -> Done<Json> {
            Ok(if matches!(get(k), Json::Null) { Json::Null } else { Json::Float(float(k, 0.0)?) })
        };
        let (edge_start, edge_end) = (or_none("edge_start")?, or_none("edge_end")?);
        let options = match get("menu") {
            Json::Obj(items) => items.iter().map(|(k, v)| Json::Str(format!("{k}={}", v.to_str()))).collect(),
            _ => vec![],
        };
        self.run_cli(
            "cmd_chapters",
            vec![
                ("project", s(d)),
                ("names", list),
                ("title", get("title")),
                ("silence", Json::Float(silence)),
                ("noise", Json::Float(noise)),
                ("preroll", Json::Float(preroll)),
                ("marker", marker),
                ("match", Json::Float(matched)),
                ("marker_at", args.get("marker_at").cloned().unwrap_or_else(|| s("start"))),
                ("marker_from", get("marker_from")),
                ("marker_length", Json::Float(length)),
                ("menu_id", Json::Null),
                ("write", flag("write")),
                ("template", Json::Null),
                ("no_menu", flag("no_menu")),
                ("first_at_play", flag("first_at_play")),
                ("edge", Json::Float(edge)),
                ("edge_start", edge_start),
                ("edge_end", edge_end),
                ("menu_option", Json::Arr(options)),
            ],
        )
    }

    // -- the protocol --------------------------------------------------------------------

    fn call(&mut self, params: &Json) -> std::result::Result<Json, Fault> {
        let name = params.get("name").cloned().unwrap_or(Json::Null);
        if matches!(name, Json::Arr(_) | Json::Obj(_)) {
            return Err(Fault::Internal("TypeError".into(), format!("unhashable type: '{}'", name.class())));
        }
        let Some(schema) = name.as_str().and_then(|n| self.tools.iter().find(|(x, _)| x == n)).map(|(_, t)| t.clone())
        else {
            return rpc(-32602, format!("Unknown tool: {}", name.to_str()));
        };
        let name = name.to_str();
        let args = match params.get("arguments") {
            Some(a) if a.truthy() => a.clone(),
            _ => Json::Obj(vec![]),
        };
        if !matches!(args, Json::Obj(_)) {
            return rpc(-32602, "arguments must be an object");
        }
        let input = schema.get("inputSchema").cloned().unwrap_or(Json::Null);
        let wrong = crate::schemalite::validate(&args, &input).map_err(|e| Fault::Internal(e.kind, e.message))?;
        let wrong = wrong.as_arr().cloned().unwrap_or_default();
        let text = |t: String| obj(vec![("type", s("text")), ("text", Json::Str(t))]);
        if !wrong.is_empty() {
            let said: Vec<String> = wrong
                .iter()
                .map(|w| {
                    let a = w.as_arr().cloned().unwrap_or_default();
                    format!("{}: {}", a[0].to_str(), a[1].to_str())
                })
                .collect();
            return Ok(obj(vec![("content", Json::Arr(vec![text(said.join("; "))])), ("isError", Json::Bool(true))]));
        }
        match self.run_tool(&name, &args) {
            Ok(mut out) => {
                let mut content = vec![];
                if let Json::Obj(items) = &mut out {
                    if let Some(k) = items.iter().position(|(k, _)| k == "_image") {
                        let data = items.remove(k).1;
                        if data.truthy() {
                            content.push(obj(vec![("type", s("image")), ("data", data), ("mimeType", s("image/png"))]));
                        }
                    }
                }
                content.push(text(gui::api::dumps_indent(&out, 1)));
                Ok(obj(vec![("content", Json::Arr(content)), ("structuredContent", out), ("isError", Json::Bool(false))]))
            }
            Err(Stop::Tool(t)) => Ok(obj(vec![("content", Json::Arr(vec![text(t)])), ("isError", Json::Bool(true))])),
            Err(Stop::NotPorted(tool_name, needs)) => {
                let tool_name = if tool_name.is_empty() { name.clone() } else { tool_name };
                let message = format!("{tool_name} is not in the Rust core yet: it needs {needs}");
                Ok(obj(vec![
                    (
                        "content",
                        Json::Arr(vec![text(format!(
                            "{message}\nRun it with the Python oncemore for now (python -m oncemore mcp)."
                        ))]),
                    ),
                    (
                        "structuredContent",
                        obj(vec![
                            ("error", Json::Str(message)),
                            ("code", s("not_ported")),
                            ("params", obj(vec![("tool", Json::Str(tool_name))])),
                        ]),
                    ),
                    ("isError", Json::Bool(true)),
                ]))
            }
            Err(Stop::Internal(k, m)) => Err(Fault::Internal(k, m)),
        }
    }

    fn dispatch(&mut self, method: &Json, params: &Json) -> std::result::Result<Json, Fault> {
        if !matches!(params, Json::Obj(_)) {
            return rpc(-32602, "params must be an object");
        }
        if method.as_str() == Some("initialize") {
            let asked = params.get("protocolVersion").and_then(Json::as_str);
            let v = asked.filter(|a| LEGACY.contains(a)).unwrap_or(LEGACY[0]).to_string();
            self.legacy = Some(v.clone());
            return Ok(obj(vec![
                ("protocolVersion", Json::Str(v)),
                ("capabilities", capabilities()),
                ("serverInfo", server_info()),
                ("instructions", s(&instructions())),
            ]));
        }
        let meta = match params.get("_meta") {
            Some(m) if m.truthy() => m.clone(),
            _ => Json::Obj(vec![]),
        };
        if !matches!(meta, Json::Obj(_)) {
            return Err(Fault::Internal("AttributeError".into(), format!("'{}' object has no attribute 'get'", meta.class())));
        }
        let version = meta.get(&format!("{META}protocolVersion")).cloned().unwrap_or(Json::Null);
        let modern = !matches!(version, Json::Null);
        if modern {
            if !version.as_str().is_some_and(|v| MODERN.contains(&v)) {
                let data = obj(vec![("supported", supported()), ("requested", version)]);
                return Err(Fault::Rpc(Rpc(-32022, "Unsupported protocol version".into(), Some(data))));
            }
            if !meta.has(&format!("{META}clientCapabilities")) {
                return rpc(-32602, format!("missing _meta {META}clientCapabilities"));
            }
        } else if self.legacy.is_none() && method.as_str() != Some("ping") {
            let all: Vec<&str> = MODERN.iter().chain(LEGACY.iter()).copied().collect();
            return rpc(-32602, format!("missing _meta {META}protocolVersion (supported: {})", all.join(", ")));
        }
        let result = match method.as_str() {
            Some("ping") => Json::Obj(vec![]),
            Some("server/discover") => obj(vec![
                ("supportedVersions", supported()),
                ("capabilities", capabilities()),
                ("instructions", s(&instructions())),
            ]),
            Some("tools/list") => obj(vec![("tools", Json::Arr(self.tools.iter().map(|(_, t)| t.clone()).collect()))]),
            Some("tools/call") => self.call(params)?,
            _ => return rpc(-32601, format!("Method not found: {}", method.to_str())),
        };
        if !modern {
            return Ok(result);
        }
        let mut out = vec![("resultType".to_string(), s("complete"))];
        if let Json::Obj(items) = result {
            for (k, v) in items {
                json::set(&mut out, &k, v);
            }
        }
        json::set(&mut out, "_meta", obj(vec![(&format!("{META}serverInfo"), server_info())]));
        Ok(Json::Obj(out))
    }

    /// One JSON-RPC message in; the response (None for a notification)
    pub fn handle(&mut self, msg: &Json) -> Option<Json> {
        let dict = matches!(msg, Json::Obj(_));
        if !dict || msg.get("jsonrpc") != Some(&s("2.0")) || !msg.has("method") {
            if dict && (msg.has("result") || msg.has("error")) {
                return None;
            }
            let rid = if dict { msg.get("id").cloned().unwrap_or(Json::Null) } else { Json::Null };
            return Some(error(rid, -32600, "Invalid Request", None));
        }
        let method = msg.get("method").cloned().unwrap_or(Json::Null);
        let params = match msg.get("params") {
            Some(p) if p.truthy() => p.clone(),
            _ => Json::Obj(vec![]),
        };
        let rid = msg.get("id").cloned().unwrap_or(Json::Null);
        if !msg.has("id") {
            return None;
        }
        Some(match self.dispatch(&method, &params) {
            Ok(result) => obj(vec![("jsonrpc", s("2.0")), ("id", rid), ("result", result)]),
            Err(Fault::Rpc(Rpc(code, message, data))) => error(rid, code, &message, data),
            Err(Fault::Internal(kind, message)) => {
                eprintln!("Traceback (most recent call last):\n  (oncemore-core mcp)\n{kind}: {message}");
                error(rid, -32603, &format!("Internal error: {message}"), None)
            }
        })
    }
}

/// A field as csv.writer writes it (QUOTE_MINIMAL)
fn csv_field(x: &str) -> String {
    if x.contains([',', '"', '\r', '\n']) {
        format!("\"{}\"", x.replace('"', "\"\""))
    } else {
        x.to_string()
    }
}

/// What build_status says of a job
fn build_status(job: &gui::jobs::Job) -> Json {
    build_status_as(job, || ())
}

fn build_status_as(job: &gui::jobs::Job, between: impl FnOnce()) -> Json {
    // As in Job::state, a final answer must include the last event (§574).
    let done = job.is_done();
    between();
    let events = job.reporter.lock().unwrap_or_else(|e| e.into_inner()).events.clone();
    let is = |e: &Json, kind: &str| e.get("event") == Some(&s(kind));
    let message = |e: &Json| e.get("message").cloned().unwrap_or(Json::Null);
    let steps: Vec<Json> = events.iter().filter(|e| is(e, "step")).map(message).collect();
    let progress = events.iter().rev().find(|e| is(e, "progress"));
    let ok = job.out.lock().unwrap_or_else(|e| e.into_inner()).ok;
    let mut out = vec![
        ("done", Json::Bool(done)),
        ("ok", ok.map_or(Json::Null, Json::Bool)),
        ("steps", Json::Arr(steps.clone())),
        ("current", steps.last().cloned().unwrap_or(Json::Null)),
    ];
    if let Some(p) = progress.filter(|_| !done) {
        out.push(("progress", p.get("fraction").cloned().unwrap_or(Json::Null)));
    }
    if let Some(end) = events.iter().rev().find(|e| is(e, "result") || is(e, "error")) {
        let items = match end {
            Json::Obj(items) => items.iter().filter(|(k, _)| k != "event" && k != "time").cloned().collect(),
            _ => vec![],
        };
        out.push((if is(end, "result") { "result" } else { "error" }, Json::Obj(items)));
    }
    let warned = events.iter().filter(|e| is(e, "log") && e.get("level") == Some(&s("warn"))).map(message).collect();
    out.push(("warnings", Json::Arr(warned)));
    obj(out)
}

fn pypath_join(a: &str, b: &str) -> String {
    gui::sys::join(a, b)
}

/// float(v) of a JSON number (a bool too); an int too large is OverflowError
fn as_float(v: &Json) -> Done<f64> {
    match v {
        Json::Big(t) => match t.parse::<f64>() {
            Ok(x) if x.is_finite() => Ok(x),
            _ => Err(Stop::Internal("OverflowError".into(), "int too large to convert to float".into())),
        },
        Json::Int(_) | Json::Float(_) | Json::Bool(_) => Ok(v.f()),
        other => Err(Stop::Internal(
            "TypeError".into(),
            format!("float() argument must be a string or a real number, not '{}'", other.class()),
        )),
    }
}

// -- stdio ------------------------------------------------------------------------------

/// How deep json.loads nests before Python's RecursionError
/// ends the server, as measured on each Python (DECISIONS §422).
fn nesting_limit(minor: i64) -> usize {
    match minor {
        ..=11 => 988,
        12 => 9994,
        _ => 9995,
    }
}

/// The deepest nesting of arrays and objects in a JSON text (outside strings)
fn depth(text: &str) -> usize {
    let (mut d, mut most, mut in_str, mut esc) = (0usize, 0usize, false, false);
    for c in text.bytes() {
        if in_str {
            if esc {
                esc = false;
            } else if c == b'\\' {
                esc = true;
            } else if c == b'"' {
                in_str = false;
            }
            continue;
        }
        match c {
            b'"' => in_str = true,
            b'[' | b'{' => {
                d += 1;
                most = most.max(d);
            }
            b']' | b'}' => d = d.saturating_sub(1),
            _ => {}
        }
    }
    most
}

/// The server crashes as Python's does on an exception serve() does not
/// catch: a traceback on stderr, exit status 1.
fn crash(kind: &str, message: &str) -> i32 {
    eprintln!("Traceback (most recent call last):\n  (oncemore-core mcp)\n{kind}: {message}");
    1
}

/// Server.serve on this process's stdin and stdout: its exit status.
pub fn serve(roots: Option<Vec<String>>, env: &Env) -> i32 {
    crate::children::keep_input();
    crate::children::on_signals(|sig| {
        crate::children::end_all();
        std::process::exit(128 + sig);
    });
    // (a large stack: json nests up to Python's own limits)
    let code = std::thread::scope(|scope| {
        let worker = std::thread::Builder::new().stack_size(256 << 20).spawn_scoped(scope, || run(roots, env));
        match worker.map(|h| h.join()) {
            Ok(Ok(code)) => code,
            _ => crash("SystemError", "the server's thread failed"),
        }
    });
    // (its input ended: who asked is gone, and a build it began ends too; DECISIONS §498)
    crate::children::end_all();
    code
}

fn run(roots: Option<Vec<String>>, env: &Env) -> i32 {
    clirun::keep_fonts();
    let mut server = Server::new(roots, env);
    let stdin = std::io::stdin();
    let mut input = stdin.lock();
    let stdout = std::io::stdout();
    let mut text = String::new(); // decoded, its line ends made "\n"
    let mut raw: Vec<u8> = vec![]; // bytes of a character not complete yet
    let mut cr = false; // a "\r" whose "\n" may come in the next chunk
    let mut chunk = vec![0u8; 8192];
    let limit = nesting_limit(env.flavor.minor);
    loop {
        let n = match input.read(&mut chunk) {
            Ok(n) => n,
            Err(e) if e.kind() == std::io::ErrorKind::Interrupted => continue,
            Err(_) => 0,
        };
        let eof = n == 0;
        raw.extend_from_slice(&chunk[..n]);
        // the chunk decoded as a whole (an error before any of its lines are read)
        let good = match std::str::from_utf8(&raw) {
            Ok(_) => raw.len(),
            Err(e) => {
                if e.error_len().is_some() || eof {
                    let at = e.valid_up_to();
                    let b = raw[at];
                    let why = if e.error_len().is_none() {
                        "unexpected end of data"
                    } else if (0x80..0xc2).contains(&b) || b >= 0xf5 {
                        "invalid start byte"
                    } else {
                        "invalid continuation byte"
                    };
                    return crash(
                        "UnicodeDecodeError",
                        &format!("'utf-8' codec can't decode byte 0x{b:02x} in position {at}: {why}"),
                    );
                }
                e.valid_up_to()
            }
        };
        let decoded = String::from_utf8(raw[..good].to_vec()).unwrap_or_default();
        raw.drain(..good);
        for c in decoded.chars() {
            if cr {
                cr = false;
                text.push('\n');
                if c == '\n' {
                    continue;
                }
            }
            if c == '\r' {
                cr = true;
            } else {
                text.push(c);
            }
        }
        if eof && cr {
            cr = false;
            text.push('\n');
        }
        // every whole line (and at the end, what is left)
        loop {
            let line = match text.find('\n') {
                Some(i) => {
                    let l = text[..i].to_string();
                    text.drain(..=i);
                    l
                }
                None if eof && !text.is_empty() => std::mem::take(&mut text),
                None => break,
            };
            let line = unicode::strip(&line);
            if line.is_empty() {
                continue;
            }
            if depth(line) > limit {
                return crash("RecursionError", "maximum recursion depth exceeded while decoding a JSON array from a unicode string");
            }
            let reply = match pyjson::loads(line, env.flavor.v313) {
                Ok(Ok(msg)) => server.handle(&msg),
                // (a lone surrogate, which this port does not read, is a parse error here)
                _ => Some(error(Json::Null, -32700, "Parse error", None)),
            };
            if let Some(r) = reply {
                let mut out = stdout.lock();
                let _ = out.write_all(json::dumps_with(&r, false, false).as_bytes());
                let _ = out.write_all(b"\n");
                let _ = out.flush();
            }
        }
        if eof {
            return 0;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_finished_build_reports_its_outcome() {
        for kind in ["result", "error"] {
            let job = gui::jobs::Job::new("j".into(), "build", false);
            let during = build_status_as(&job, || {
                job.emit(vec![("event".into(), s(kind)), ("message".into(), s("end"))]);
                job.out.lock().unwrap().ok = Some(kind == "result");
                job.done.store(true, std::sync::atomic::Ordering::SeqCst);
            });
            assert!(during.get("done") == Some(&Json::Bool(false)) || during.get(kind).is_some());
            let after = build_status(&job);
            assert_eq!(after.get("done"), Some(&Json::Bool(true)));
            assert_eq!(after.get("ok"), Some(&Json::Bool(kind == "result")));
            assert_eq!(after.get(kind).and_then(|r| r.get("message")), Some(&s("end")));
        }
    }

    #[test]
    fn merge_patch_as_rfc_7386() {
        let p = |t: &str| json::parse(t).unwrap();
        let out = merge_patch(&p(r#"{"a": "b", "c": {"d": "e", "f": "g"}}"#), &p(r#"{"a": "z", "c": {"f": null}, "n": [1]}"#));
        assert_eq!(json::dumps(&out), r#"{"a": "z", "c": {"d": "e"}, "n": [1]}"#);
        assert_eq!(json::dumps(&merge_patch(&p("[1]"), &p(r#"{"a": {"b": null}}"#))), r#"{"a": {}}"#);
        assert_eq!(json::dumps(&merge_patch(&p(r#"{"a": 1}"#), &p("[2]"))), "[2]");
    }

    #[test]
    fn the_tools_and_their_presets() {
        let tools = tool_list();
        let since_2 = json::parse(TOOLS_2).unwrap();
        assert_eq!(tools.as_arr().map(Vec::len), Some(17 + since_2.as_arr().unwrap().len()));
        let ids = presets::list_presets(None);
        let preset = tools.as_arr().unwrap()[1]
            .get("inputSchema")
            .and_then(|s| s.get("properties"))
            .and_then(|p| p.get("preset"))
            .and_then(|p| p.get("enum"))
            .cloned()
            .unwrap();
        assert_eq!(preset.as_arr().map(Vec::len), ids.as_arr().map(Vec::len));
    }

    #[test]
    fn nesting() {
        assert_eq!(depth(r#"[{"a": "[[[["}, [[]]]"#), 3);
    }
}
