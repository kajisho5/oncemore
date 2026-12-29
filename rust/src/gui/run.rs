//! What the app's server runs (gui/server.py's App): its jobs and their
//! queue, and the frames, waveforms, previews and menu layouts it draws
//! with ffmpeg and keeps while a project is open (DECISIONS §437).

use std::collections::{HashMap, HashSet};
use std::sync::{Arc, Condvar, Mutex, MutexGuard};

use super::jobs::{self, Job, Jobs, JOBS_KEPT, QUEUE_MAX};
use super::sys::{self, join};
use super::{api, App, Fail, Res, PROJECT_FILENAME};
use crate::clips;
use crate::errors::{oncemore, raise, PyErr, Result};
use crate::json::{self, Json};
use crate::menu::MenuBuilder;
use crate::model::{Adjust, Menu, Project};
use crate::report::Reporter;
use crate::simulate::Geom;
use crate::tools::{self, CancelToken, Tools};
use crate::work::{self, Cx, Make};
use crate::{buildqueue, burn, convertmenu, menu, png4, prodenv, py, pyos};

// Only the in-memory build copy changes. Check the source values that
// the author agreed to omit or convert, including on a delayed queue run.
pub(super) fn for_output(data: &mut Json, fmt: Option<&str>, choices: &Json) -> Result<()> {
    let codec = choices.get("convert_dts").and_then(Json::as_str);
    if choices.get("convert_dts").is_some() && (fmt != Some("avchd") || !matches!(codec, Some("ac3" | "lpcm"))) {
        return raise("ValueError", "choose AC-3 or LPCM for AVCHD");
    }
    if codec.is_some() != choices.get("dts_titles").is_some() {
        return raise("ValueError", "select the DTS titles and conversion together");
    }
    for key in ["omit_buttons", "dts_titles", "angles"] {
        let Some(values) = choices.get(key) else { continue };
        let allowed = match key {
            "angles" => fmt == Some("mp4"),
            "omit_buttons" => matches!(fmt, Some("bluray" | "uhd" | "avchd")),
            _ => codec.is_some(),
        };
        let Json::Obj(items) = values else { return raise("ValueError", "expected title choices") };
        if !allowed { return raise("ValueError", "check the format of the export choices"); }
        let Json::Obj(project) = data else { return raise("ValueError", "expected a project") };
        let Some((_, Json::Arr(titles))) = project.iter_mut().find(|(k, _)| k == "titles") else {
            return raise("ValueError", "expected titles");
        };
        for (id, expected) in items {
            let Some(title) = titles.iter_mut().find(|t| t.get("id").and_then(Json::as_str) == Some(id)) else {
                return raise("ValueError", format!("choose the export titles again: {id}"));
            };
            let field = match key { "angles" => "angles", "omit_buttons" => "buttons", _ => "audio" };
            let expected = if key == "angles" {
                let files = expected.get("files").and_then(Json::as_arr);
                if !matches!(expected.get("index"), Some(Json::Int(k)) if *k >= 1 && *k <= 8 && files.is_some_and(|a| *k as usize <= a.len())) {
                    return raise("ValueError", format!("{id}: choose a valid MP4 angle"));
                }
                expected.get("files")
            } else { Some(expected) };
            if expected.is_none() || title.get(field) != expected {
                return raise("ValueError", format!("{id}: {field} changed; choose the export settings again"));
            }
            let Json::Obj(parts) = title else { unreachable!() };
            if key == "omit_buttons" {
                parts.retain(|(k, _)| k != "buttons");
            } else if key == "dts_titles" {
                let Some(Json::Obj(audio)) = parts.iter_mut().find(|(k, _)| k == "audio").map(|(_, v)| v) else {
                    return raise("ValueError", "expected DTS audio");
                };
                if !audio.iter().any(|(k, v)| k == "codec" && v.as_str() == Some("dts")) {
                    return raise("ValueError", "expected DTS audio");
                }
                audio.retain(|(k, _)| !matches!(k.as_str(), "passthrough" | "bitrate" | "dts_hd"));
                let stereo = codec == Some("lpcm") || audio.iter().any(|(k, v)| k == "channels" && *v == Json::Int(2));
                json::set(audio, "codec", s(codec.unwrap()));
                json::set(audio, "channels", Json::Int(if stereo { 2 } else { 6 }));
            }
        }
    }
    Ok(())
}

// Audio indices are relative to the track list at queue time. A reordered
// list must never cause a different recording to be silently exported.
fn selected_sources(data: &Json, choices: &Json) -> Json {
    let Some(Json::Obj(audio)) = choices.get("audio") else { return Json::Null };
    let mut sources = vec![];
    for t in data.get("titles").and_then(Json::as_arr).into_iter().flatten() {
        let Some(id) = t.get("id").and_then(Json::as_str) else { continue };
        let Some((_, Json::Int(k))) = audio.iter().find(|(key, _)| key == id) else { continue };
        let track = t.get("audio_tracks").and_then(Json::as_arr).and_then(|a| a.get(*k as usize));
        let source = track.and_then(|a| a.get("source")).or_else(|| t.get("source"));
        let stream = track.and_then(|a| a.get("stream")).cloned().unwrap_or(Json::Int(0));
        sources.push((id.to_owned(), Json::Arr(vec![source.cloned().unwrap_or(Json::Null), stream])));
    }
    sources.sort_by(|a, b| a.0.cmp(&b.0));
    Json::Obj(sources)
}

// Make an opt-in companion folder only after a successful AVCHD build.
// Never write to the card, the ISO tree or a previous companion folder.
fn finish_export(p: &Project, choices: &Json, mut result: Json) -> Result<Json> {
    use std::fs;
    use std::io::{Error, ErrorKind, Result as IoResult};
    use std::path::Path;

    fn copy(src: &Path, dst: &Path) -> IoResult<()> {
        let kind = fs::symlink_metadata(src)?.file_type();
        if kind.is_dir() {
            fs::create_dir(dst)?;
            for entry in fs::read_dir(src)? {
                let entry = entry?;
                copy(&entry.path(), &dst.join(entry.file_name()))?;
            }
        } else if kind.is_file() {
            let mut out = fs::File::create_new(dst)?;
            std::io::copy(&mut fs::File::open(src)?, &mut out)?;
        } else {
            return Err(Error::new(ErrorKind::InvalidInput, format!("not an ordinary file: {}", src.display())));
        }
        Ok(())
    }

    if choices.get("avchd_files").is_none() || result.get("avchd").is_none() && result.get("iso").is_none() { return Ok(result); }
    let Some(out) = result.get("iso").or_else(|| result.get("root")).and_then(Json::as_str) else {
        return raise("ValueError", "no AVCHD output for computer files");
    };
    let base = format!("{out}.files");
    let mut folder = base.clone();
    for i in 2.. {
        match fs::create_dir(&folder) {
            Ok(()) => break,
            Err(e) if e.kind() == ErrorKind::AlreadyExists => folder = format!("{base}-{i}"),
            Err(e) => return crate::lpcmfix::os_error(e, &folder),
        }
    }
    let write = || -> IoResult<()> {
        let dir = fs::canonicalize(&folder)?;
        for src in &p.disc.rom_files {
            let path = Path::new(src);
            let Some(name) = path.file_name() else { return Err(ErrorKind::InvalidInput.into()) };
            if dir.starts_with(path.canonicalize()?) {
                return Err(Error::new(ErrorKind::InvalidInput, "the source contains the output folder"));
            }
            copy(path, &dir.join(name))?;
        }
        Ok(())
    };
    if let Err(e) = write() {
        let _ = fs::remove_dir_all(&folder);
        return raise("ValueError", &format!("could not copy computer files to {folder}: {e}"));
    }
    if let Json::Obj(o) = &mut result { json::set(o, "computer_files", Json::Str(folder)); }
    Ok(result)
}

// A selection is an instruction for one export, never a project edit. Check
// again when a queued job starts: a removed title must not turn into "all".
fn export_choices(p: &mut Project, fmt: Option<&str>, choices: &Json, joined: bool) -> Result<Vec<String>> {
    let mut ids = Vec::new();
    if *choices == Json::Null {
        return Ok(ids);
    }
    if fmt == Some("avchd") && choices.get("avchd_files").is_some() {
        let files = choices.get("avchd_files").and_then(Json::as_arr).map(Vec::as_slice).unwrap_or_default();
        if files.is_empty() || files.len() != p.disc.rom_files.len() ||
            !files.iter().zip(&p.disc.rom_files).all(|(name, src)| {
                let Some(name) = name.as_str() else { return false };
                let input = std::path::Path::new(&p.base_dir).join(name);
                input.canonicalize().is_ok_and(|path| Some(path) == std::fs::canonicalize(src).ok())
            }) {
            return raise("ValueError", "computer files changed; choose the files again");
        }
        return Ok(ids);
    }
    if matches!(fmt, Some("avchd" | "uhd" | "bluray")) && choices.get("avchd_files").is_none()
        && (choices.get("omit_buttons").is_some() || choices.get("dts_titles").is_some()) {
        return Ok(ids);
    }
    if choices.get("avchd_files").is_some() || !matches!(fmt, Some("mp4" | "web")) || !matches!(choices, Json::Obj(_)) {
        return raise("ValueError", "export choices need Web or MP4");
    }
    if let Some(list) = choices.get("titles") {
        let Some(list) = list.as_arr() else { return raise("ValueError", "expected a list of title IDs") };
        if fmt != Some("mp4") || list.is_empty() {
            return raise("ValueError", "select at least one MP4 title");
        }
        for value in list {
            let id = value.as_str().unwrap_or("");
            if p.title(id).is_none() || ids.iter().any(|x| x == id) {
                return raise("ValueError", format!("check the MP4 title selection: {id}"));
            }
            ids.push(id.to_string());
        }
    }
    if joined && fmt == Some("mp4") && choices.get("prefix_chapters") == Some(&Json::Bool(true)) {
        for title in &mut p.titles {
            let prefix = title.name.to_str();
            for name in title.chapter_names.iter_mut().filter(|n| n.truthy()) {
                if !prefix.is_empty() && prefix != name.to_str() {
                    *name = s(&format!("{prefix} — {}", name.to_str()));
                }
            }
        }
    }
    if let Some(audio) = choices.get("audio") {
        let Json::Obj(tracks) = audio else { return raise("ValueError", "expected audio track numbers") };
        for (id, index) in tracks {
            let Some(t) = p.titles.iter_mut().find(|t| &t.id == id) else {
                return raise("ValueError", format!("no title {id} for the selected audio"));
            };
            let Json::Int(k) = index else { return raise("ValueError", "expected an audio track number") };
            let Some(track) = t.audio_tracks.get(*k as usize).cloned() else {
                return raise("ValueError", format!("{id}: choose the audio track again"));
            };
            // The shared file encodes its one selected stream as track 1.
            if let Some(Json::Arr(on)) = t.mix.get("mix_tracks") {
                let include = on.contains(&Json::Int(*k + 1));
                if let Json::Obj(mix) = &mut t.mix {
                    crate::json::set(mix, "mix_tracks", Json::Arr(if include { vec![Json::Int(1)] } else { vec![] }));
                }
            }
            t.audio_tracks = vec![track];
        }
    }
    Ok(ids)
}

fn s(x: &str) -> Json {
    Json::str(x)
}

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}

/// A lock whose holder may have stopped short: what it kept is still good
pub fn lock<T>(m: &Mutex<T>) -> MutexGuard<'_, T> {
    m.lock().unwrap_or_else(|e| e.into_inner())
}

/// App.FRAME_CACHE_BYTES: frames and waveforms kept in memory
const FRAME_CACHE_BYTES: usize = 64 << 20;
/// App.PROXIES_AT_ONCE: previews made at the same time (ffmpeg each)
const PROXIES_AT_ONCE: usize = 2;
const PROXY_HEIGHT: i64 = 360;

type ProxyState = Arc<Mutex<Vec<(String, Json)>>>;

/// The frames and waveforms kept, the oldest first, and their bytes
#[derive(Default)]
struct Frames(Vec<(String, Arc<Vec<u8>>)>, usize);

/// What the server keeps about the open project (App.open drops it)
#[derive(Default)]
pub struct Kept {
    probes: Mutex<HashMap<String, Json>>,
    frames: Mutex<Frames>,
    /// proxy file -> {"state", "fraction", "error"}
    proxies: Mutex<HashMap<String, ProxyState>>,
    encoders: Mutex<Option<HashSet<String>>>,
    /// a menu's definition -> its layout and pictures for the simulator
    sim: Mutex<HashMap<String, Arc<SimMenu>>>,
    /// the menus' definition -> what menu_check found (§364)
    menu_checked: Mutex<HashMap<String, Json>>,
    menu_check_lock: Mutex<()>,
    /// the newest check's token (§374)
    menu_check_latest: Mutex<Option<Arc<CancelToken>>>,
    pub clip_lock: Mutex<()>,
}

/// App.proxy_slots
#[derive(Default)]
pub struct Slots(Mutex<usize>, Condvar);

struct Slot<'a>(&'a Slots);

impl Slots {
    fn take(&self) -> Slot<'_> {
        let mut n = lock(&self.0);
        while *n >= PROXIES_AT_ONCE {
            n = self.1.wait(n).unwrap_or_else(|e| e.into_inner());
        }
        *n += 1;
        Slot(self)
    }
}

impl Drop for Slot<'_> {
    fn drop(&mut self) {
        *lock(&self.0 .0) -= 1;
        self.0 .1.notify_one();
    }
}

/// Help > Check for Updates: the release last seen, the download of its
/// zip, and whether the check at start was made this launch
pub struct Update {
    pub asset: Json,
    pub state: Vec<(String, Json)>,
    pub start_done: bool,
}

impl Default for Update {
    fn default() -> Update {
        Update { asset: Json::Null, state: vec![("state".into(), s("idle"))], start_done: false }
    }
}

/// What a job does: work(project, reporter)
pub type Work = Box<dyn FnOnce(&Cx, Option<Box<Project>>, &mut Reporter) -> Result<Json> + Send>;

/// App.start_job's arguments
pub struct Start {
    pub kind: String,
    pub work: Work,
    /// the project file to build (None: work(None, reporter))
    pub project: Option<String>,
    pub path: Option<String>,
    pub device: Option<String>,
    /// the queue's entry the job builds (§237)
    pub entry: Option<String>,
    /// the format it is built as, whose limits the project is checked against
    pub fmt: Option<String>,
    pub choices: Json,
}

/// A refusal of the server's as the job it stops says it
pub fn py_of(f: Fail) -> PyErr {
    let e = |kind: &str, message: String| PyErr { kind: kind.into(), message };
    let class = |class: &str, message: String, extra: Vec<(&str, Json)>| oncemore::<()>(class, message, extra).unwrap_err();
    match f {
        Fail::Permission(m) => e("PermissionError", m),
        Fail::Bad(m) => e("ValueError", m),
        Fail::Refused { message, .. } => e("ValueError", message),
        Fail::NotFound(m) => e("FileNotFoundError", m),
        Fail::Project { message, issues, code, params } => {
            class("ProjectError", message, vec![("issues", issues), ("code", code), ("params", params)])
        }
        Fail::Oncemore { message, hint, details, code, params } => class(
            "OncemoreError",
            message,
            vec![("hint", hint), ("details", Json::Obj(details)), ("code", code), ("params", params)],
        ),
        Fail::Conflict { message, code, params } => class("OncemoreError", message, vec![("code", code), ("params", params)]),
        Fail::Io(m) => e("OSError", m),
        Fail::TooLarge(n) => e("ValueError", format!("the request is larger than {n} bytes")),
        Fail::NotPorted(m) | Fail::Drop(m) => e("RuntimeError", m),
    }
}

/// The error of a job, said by its reporter as start_job's except clauses
/// say it; whether it was stopped
fn say_error(rep: &mut Reporter, e: PyErr) -> bool {
    let said = |rep: &mut Reporter, m: &str, hint: &Json, extra: Vec<(String, Json)>| {
        let _ = rep.error(&s(m), hint, &extra);
    };
    let coded = |code: &Json, params: &Json| match crate::errors::coded(code, params) {
        Json::Obj(o) => o,
        _ => vec![],
    };
    let stopped = e.kind == "Cancelled";
    if e.kind == "ProjectError" || crate::errors::exit_code(&e.kind).is_some() || e.kind == "PsdError" {
        match Fail::from(e) {
            Fail::Project { message, issues, code, params } => {
                let mut x = vec![("issues".to_string(), issues)];
                x.extend(coded(&code, &params));
                said(rep, &message, &Json::Null, x);
            }
            Fail::Oncemore { message, hint, details, .. } if stopped => {
                let mut x = vec![("cancelled".to_string(), Json::Bool(true))];
                x.extend(details);
                said(rep, if message == "stopped" { "Stopped" } else { &message }, &hint, x);
            }
            Fail::Oncemore { message, hint, mut details, code, params } => {
                details.extend(coded(&code, &params));
                said(rep, &message, &hint, details);
            }
            _ => {}
        }
        return stopped;
    }
    let trace = format!("Traceback (most recent call last):\n  (oncemore-core)\n{}: {}\n", e.kind, e.message);
    // (a full disk, a file gone: said as such, not as a bug; §198)
    if let Some((message, extra)) = crate::clirun::said_os(&e) {
        let g = |k: &str| extra.get(k).cloned().unwrap_or(Json::Null);
        let mut x = vec![("output".to_string(), Json::Str(trace))];
        x.extend(coded(&g("code"), &g("params")));
        said(rep, &message, &g("hint"), x);
    } else {
        let detail = e.message.split('\0').next().unwrap_or("").to_string();
        let x = vec![
            ("output".to_string(), Json::Str(trace)),
            ("code".to_string(), s("internal")),
            ("params".to_string(), obj(vec![("detail", s(&detail))])),
        ];
        said(rep, &format!("internal error: {detail}"), &Json::Null, x);
    }
    false
}

fn field<'e>(e: &'e [(String, Json)], k: &str) -> &'e Json {
    static NULL: Json = Json::Null;
    e.iter().find(|(x, _)| x == k).map_or(&NULL, |(_, v)| v)
}

/// tools.find as a command line takes it: None is refused by subprocess
fn program(t: &mut Tools, name: &str) -> Result<String> {
    match t.find(name) {
        Some(p) => Ok(p),
        None => raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType"),
    }
}

/// subprocess.run(cmd, capture_output=True, timeout=...): (rc, out, err as text)
pub(super) fn grab_run(t: &mut Tools, cmd: Vec<String>, timeout: Option<i64>) -> Result<(i64, Vec<u8>, String)> {
    let (rc, out, err) = tools::capture(t.host, &cmd, false, timeout.map(Json::Int))?;
    Ok((rc, out, String::from_utf8_lossy(&err).into_owned()))
}

pub(super) fn no_picture<T>(message: &str, err: &str) -> Result<T> {
    oncemore("OncemoreError", message, vec![("details", obj(vec![("output", Json::Str(tools::tail(err, 25)))]))])
}

const FF: [&str; 4] = ["-hide_banner", "-nostdin", "-v", "error"];

/// "format must be dvd, bluray, ... or mp4"
pub fn format_words() -> String {
    let all = buildqueue::formats();
    let (last, rest) = all.split_last().expect("there are formats");
    format!("format must be {} or {last}", rest.join(", "))
}

impl App {
    /// What the ported modules are given of this computer
    pub fn cx(&self) -> Cx {
        let env = self.env();
        Cx {
            font: env.font,
            home: env.home,
            py311: !self.py.compensated(),
            v313: self.py.v313(),
            python: "none".into(),
        }
    }

    /// build_project(data, path, ...) with its refusal as the modules raise it
    pub fn project(&self, data: &Json, path: &str, slots: bool, fmt: Option<&str>) -> Result<Box<Project>> {
        self.build_at(data, path, true, slots, fmt).map_err(py_of)
    }

    fn kept(&self) -> Arc<Kept> {
        lock(&self.kept).clone()
    }

    // -- jobs ----------------------------------------------------------------------------

    /// App.start_job: one job at a time, except burns of an image on writers
    /// each named and different from the others' (§232)
    pub fn start_job(self: &Arc<App>, st: Start) -> Res<Arc<Job>> {
        let mut j = self.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        self.start_locked(&mut j, st)
    }

    fn start_locked(self: &Arc<App>, j: &mut Jobs, st: Start) -> Res<Arc<Job>> {
        for running in j.running_all() {
            let apart = st.kind == "burn_image"
                && running.kind == "burn_image"
                && st.device.is_some()
                && running.device.is_some()
                && st.device != running.device;
            if !apart {
                let (m, code) = jobs::busy(&running.kind);
                return Err(Fail::oncemore(m, &code, Json::Null));
            }
        }
        // (done ones only: the oldest first)
        let mut over = (j.jobs.len() + 1).saturating_sub(JOBS_KEPT);
        j.jobs.retain(|x| {
            let drop = over > 0 && x.is_done();
            over -= drop as usize;
            !drop
        });
        let mut job = Job::new(sys::token_hex(4), &st.kind, crate::settings::low_priority(&crate::settings::ProcessEnv));
        job.path = st.path.clone();
        job.device = st.device.clone();
        job.queue = st.entry.clone();
        let job = Arc::new(job);
        j.jobs.push(job.clone());
        if let Some(e) = st.entry.as_ref().and_then(|id| j.queue.iter_mut().find(|e| field(e, "id").as_str() == Some(id))) {
            json::set(e, "state", s("running"));
            json::set(e, "job", s(&job.id));
        }
        let (app, run) = (self.clone(), job.clone());
        std::thread::spawn(move || jobs::awake_while(|| app.run_job(run, st)));
        Ok(job)
    }

    fn run_job(self: &Arc<App>, job: Arc<Job>, st: Start) {
        use std::sync::atomic::Ordering;
        let mut rep = Reporter::new(true, true, false);
        let to = job.clone();
        rep.sink = Some(Box::new(move |o| to.emit(o)));
        let Start { work, project, fmt, choices, entry, .. } = st;
        let ran = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| -> Result<Json> {
            let res = tools::cancellable(Some(job.token.clone()), || {
                let p = match &project {
                    Some(path) => {
                        crate::tried::made::began(path);
                        let data = match crate::project::read_json(path, self.py.v313())? {
                            Ok(d) => d,
                            Err(r) => return convertmenu::refused(&r),
                        };
                        if let Some(id) = entry.as_deref() {
                            let jobs = self.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                            if let Some(e) = jobs.queue.iter().find(|e| field(e, "id").as_str() == Some(id)) {
                                if *field(e, "sources") != selected_sources(&data, field(e, "choices")) {
                                    return raise("ValueError", "audio tracks changed after queueing; choose the tracks and queue again");
                                }
                            }
                        }
                        let mut data = data;
                        for_output(&mut data, fmt.as_deref(), &choices)?;
                        Some(self.project(&data, path, false, fmt.as_deref())?)
                    }
                    None => None,
                };
                work(&self.cx(), p, &mut rep)
            })?;
            rep.result(&res, &Json::Null)?;
            Ok(res)
        }));
        let ran = ran.unwrap_or_else(|_| raise("RuntimeError", "the job stopped unexpectedly"));
        let (ok, res, cancelled) = match ran {
            Ok(res) => (true, res, false),
            Err(e) => (false, Json::Null, say_error(&mut rep, e)),
        };
        {
            let mut j = self.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
            let ended = jobs::clock();
            {
                let mut end = job.out.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                end.ok = Some(ok);
                end.cancelled = cancelled;
                end.ended = Some(ended);
            }
            job.done.store(true, Ordering::SeqCst);
            let id = entry.as_deref();
            if let Some(e) = j.queue.iter_mut().find(|e| id.is_some() && field(e, "id").as_str() == id) {
                queue_finished(e, &job, ok, cancelled, &res, ended);
            }
        }
        // (the queue's next build, after any job: §237)
        self.queue_next();
    }

    /// App.start_build
    #[allow(clippy::too_many_arguments)]
    pub fn start_build(
        self: &Arc<App>,
        kind: &str,
        fast: bool,
        cache: bool,
        device: Json,
        fmt: Option<String>,
        joined: bool,
        choices: Json,
        at: &Json,
        tries: bool,
    ) -> Res<Arc<Job>> {
        let when = work::parse_at(at)?;
        let (k, f) = (kind.to_string(), fmt.clone());
        self.start_job(Start {
            kind: kind.into(),
            choices: choices.clone(),
            work: Box::new(move |cx, p, rep| {
                work::wait_until(when.as_ref(), rep)?;
                let mut p = p.expect("a build has its project");
                let ids = export_choices(&mut p, f.as_deref(), &choices, joined)?;
                let result = buildqueue::build_output(&p, &k, f.as_deref(), &mut Make { cx, rep, tries, title_ids: &ids, join_format: crate::web::JoinFormat::from_choices(&choices)? }, fast, cache, &device, joined, &cx.home)?;
                finish_export(&p, &choices, result)
            }),
            project: Some(self.path()),
            path: None,
            device: None,
            entry: None,
            fmt,
        })
    }

    /// App.start_transcode
    pub fn start_transcode(self: &Arc<App>, titles: Option<Vec<String>>, fast: bool) -> Res<Arc<Job>> {
        self.on_project("transcode", move |cx, p, rep| cx.flow(rep, p, |b, p| b.transcode(p, titles.as_deref(), fast)))
    }

    /// App.start_slideshows
    pub fn start_slideshows(self: &Arc<App>, titles: Option<Vec<String>>) -> Res<Arc<Job>> {
        self.on_project("slideshows", move |cx, p, rep| cx.render_slideshows(rep, p, titles.as_deref()))
    }

    fn on_project(
        self: &Arc<App>,
        kind: &str,
        f: impl FnOnce(&Cx, &mut Project, &mut Reporter) -> Result<Json> + Send + 'static,
    ) -> Res<Arc<Job>> {
        self.start_job(Start {
            kind: kind.into(),
            work: Box::new(move |cx, p, rep| f(cx, &mut p.expect("this job has its project"), rep)),
            project: Some(self.path()),
            path: None,
            device: None,
            entry: None,
            fmt: None,
            choices: Json::Null,
        })
    }

    /// The log of a burn: each writer its own when several burn at once
    pub(super) fn burn_log(device: Option<&str>) -> String {
        match device {
            None => "burn.log".to_string(),
            Some(d) => {
                let mut n = String::new();
                for c in d.chars() {
                    if crate::unicode::word(c) || c == '.' || c == '-' {
                        n.push(c);
                    } else if !n.ends_with('\u{1}') {
                        n.push('\u{1}');
                    }
                }
                format!("burn-{}.log", n.replace('\u{1}', "_").trim_matches(['_', '.']))
            }
        }
    }

    /// App.start_burn: an image already made, written to a blank disc. `tries`: it is tried first (2.0), and burned with
    /// faults only when the report named in it has them
    pub fn start_burn(
        self: &Arc<App>,
        iso: &str,
        device: Option<String>,
        speed: &Json,
        test: bool,
        wait_blank: bool,
        at: &Json,
        run: Vec<(String, Json)>,
        tries: Option<Option<String>>,
    ) -> Res<Arc<Job>> {
        let kind = burn::image_kind(iso)?;
        burn::check_whole(iso)?; // (refused now, before a job: cut off, too big)
        burn::check_size(iso, kind, None)?;
        let speed = burn::check_speed(speed)?;
        let when = work::parse_at(at)?;
        crate::reopen::whole::may_burn(iso)?;
        let name = App::burn_log(device.as_deref());
        let (me, image, dev) = (self.clone(), iso.to_string(), device.clone());
        let opts = burn::BurnOpts {
            device: dev,
            layer_break: if kind == Some("bluray") { Json::Null } else { s("auto") },
            speed: speed.map_or(Json::Null, |x| x.json()),
            test,
            wait_blank: if wait_blank { Json::Float(burn::WAIT_BLANK) } else { Json::Null },
            ..Default::default()
        };
        let job = self.start_job(Start {
            kind: "burn_image".into(),
            work: Box::new(move |cx, _, rep| {
                let tried = match &tries {
                    Some(accepted) => crate::tried::job::before_burn(cx, rep, &image, accepted.as_deref(), Some(&me.dir()))?,
                    None => Json::Null,
                };
                work::wait_until(when.as_ref(), rep)?;
                let log = join(&api::output_dir(&me).map_err(py_of)?, &name);
                let mut res = cx.burn(rep, &image, &burn::BurnOpts { log: Some(log), ..opts })?;
                if let (Json::Obj(o), true) = (&mut res, tried.truthy()) {
                    json::set(o, "tried", tried);
                }
                Ok(res)
            }),
            project: None,
            path: Some(iso.into()),
            device,
            entry: None,
            fmt: None,
            choices: Json::Null,
        })?;
        *job.run.lock().unwrap_or_else(std::sync::PoisonError::into_inner) = run;
        Ok(job)
    }

    // -- the queue (DECISIONS §237) ---------------------------------------------------------

    /// App.queue_add: the entry's id
    pub fn queue_add(self: &Arc<App>, folder: &str, kind: &Json, fmt: Option<&str>, fast: bool, no_cache: bool, joined: bool, tries: bool, choices: Json) -> Res<String> {
        let folder = sys::realpath(folder);
        let path = join(&folder, PROJECT_FILENAME);
        if !pyos::isfile(&path) {
            return Err(Fail::oncemore(
                format!("no project in {folder}"),
                "queue_no_project",
                obj(vec![("folder", s(&folder))]),
            ));
        }
        let mut kind = kind.as_str().unwrap_or("").to_string();
        if kind == "disc" {
            // (a burn needs someone at the writer with a blank disc)
            return Err(Fail::oncemore(
                "a burn cannot wait in the queue: build an image, then burn it",
                "queue_burn",
                Json::Null,
            ));
        }
        if !buildqueue::KINDS.contains(&kind.as_str()) {
            return Err(Fail::Bad("kind must be iso or folder".into()));
        }
        if fmt.is_some_and(|f| !buildqueue::formats().contains(&f)) {
            return Err(Fail::Bad(format_words()));
        }
        if matches!(fmt, Some("web" | "mp4")) {
            kind = "folder".into();
        }
        let data = match crate::project::read_json(&path, self.py.v313())? {
            Ok(d) => d,
            Err(r) => return Err(Fail::refused(&r)),
        };
        let disc = data.get("disc").cloned().unwrap_or(Json::Null);
        let label = disc.get("label").and_then(Json::as_str).filter(|l| !l.is_empty());
        let mut titles = Vec::new();
        for t in data.get("titles").and_then(Json::as_arr).into_iter().flatten() {
            let of = |k| t.get(k).and_then(Json::as_str);
            if let (Some(id), Some(name)) = (of("id"), of("name").filter(|n| !n.is_empty())) {
                json::set(&mut titles, id, s(name));
            } else if let (Some("mp4"), Some(id)) = (fmt, of("id")) {
                json::set(&mut titles, id, s(id));
            }
        }
        let format = match fmt {
            Some(f) => s(f),
            None => disc.get("format").filter(|f| f.truthy()).cloned().unwrap_or(s("dvd")),
        };
        let id = sys::token_hex(4);
        {
            let mut j = self.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
            if j.queue.iter().filter(|e| field(e, "state").as_str() == Some("waiting")).count() >= QUEUE_MAX {
                return Err(Fail::oncemore(
                    format!("the queue holds at most {QUEUE_MAX} builds"),
                    "queue_full",
                    obj(vec![("n", Json::Int(QUEUE_MAX as i64))]),
                ));
            }
            let Json::Obj(entry) = obj(vec![
                ("id", s(&id)),
                ("dir", s(&folder)),
                ("name", Json::Str(label.map_or_else(|| sys::basename(&folder), String::from))),
                // (its titles' names, for what is said while it is built: §514)
                ("titles", Json::Obj(titles)),
                ("kind", Json::Str(kind)),
                ("format", format),
                ("fast", Json::Bool(fast)),
                ("no_cache", Json::Bool(no_cache)),
                ("joined", Json::Bool(joined && fmt == Some("mp4"))),
                ("state", s("waiting")),
                ("job", Json::Null),
            ]) else {
                unreachable!()
            };
            let mut entry = entry;
            if choices != Json::Null {
                entry.push(("sources".into(), selected_sources(&data, &choices)));
                entry.push(("choices".into(), choices));
            }
            if !tries {
                entry.push(("try".into(), Json::Bool(false)));
            }
            j.queue.push(entry);
        }
        self.queue_next();
        Ok(id)
    }

    /// App.queue_next: the first waiting build started, unless a job runs
    pub fn queue_next(self: &Arc<App>) {
        let mut j = self.jobs.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        if j.running().is_some() {
            return;
        }
        let Some(e) = j.queue.iter().find(|e| field(e, "state").as_str() == Some("waiting")).cloned() else { return };
        let on = |k: &str| field(&e, k).truthy();
        let (fast, cache, joined) = (on("fast"), !on("no_cache"), on("joined"));
        let choices = field(&e, "choices").clone();
        let tries = field(&e, "try") != &Json::Bool(false);
        let (kind, fmt, id) = (field(&e, "kind").to_str(), field(&e, "format").to_str(), field(&e, "id").to_str());
        let k = kind.clone();
        let started = self.start_locked(
            &mut j,
            Start {
                kind,
                work: Box::new(move |cx, p, rep| {
                    let mut p = p.expect("a queued build has its project");
                    let ids = export_choices(&mut p, Some(&fmt), &choices, joined)?;
                    let result = buildqueue::build_output(&p, &k, Some(&fmt), &mut Make { cx, rep, tries, title_ids: &ids, join_format: crate::web::JoinFormat::from_choices(&choices)? }, fast, cache, &Json::Null, joined, &cx.home)?;
                    finish_export(&p, &choices, result)
                }),
                project: Some(join(&field(&e, "dir").to_str(), PROJECT_FILENAME)),
                path: None,
                device: None,
                entry: Some(id.clone()),
                fmt: Some(field(&e, "format").to_str()),
                choices: field(&e, "choices").clone(),
            },
        );
        if let Err(Fail::Oncemore { message, .. }) = started {
            // (cannot happen: nothing runs)
            if let Some(e) = j.queue.iter_mut().find(|e| field(e, "id").as_str() == Some(&id)) {
                json::set(e, "state", s("failed"));
                json::set(e, "error", Json::Str(message));
            }
        }
    }

    // -- frames, waveforms ------------------------------------------------------------------

    /// os.path.getmtime(full) as a cache's key has it
    pub(super) fn mtime(&self, full: &str) -> Res<String> {
        let m = std::fs::metadata(full).map_err(|e| api::os_fail(&e, full))?;
        Ok(Json::Float(sys::mtime_of(&m)).to_str())
    }

    /// App.probe(full), kept while the file stays as it is
    pub fn probe(&self, full: &str) -> Res<Json> {
        let key = format!("{full}\0{}", self.mtime(full)?);
        let kept = self.kept();
        if let Some(x) = lock(&kept.probes).get(&key) {
            return Ok(x.clone());
        }
        // (its Fractions as text, as the Python App keeps them)
        let info = crate::buildflow::default_str(&self.cx().probe(full)?);
        let mut all = lock(&kept.probes);
        if all.len() >= 2000 {
            all.clear(); // (their files' old states too: asked for again as they are needed)
        }
        all.insert(key, info.clone());
        Ok(info)
    }

    /// `make`'s picture for `key`, kept; the oldest dropped past
    /// FRAME_CACHE_BYTES
    pub(super) fn cached(&self, key: String, make: impl FnOnce() -> Res<Vec<u8>>) -> Res<Arc<Vec<u8>>> {
        let kept = self.kept();
        if let Some((_, d)) = lock(&kept.frames).0.iter().find(|(k, _)| *k == key) {
            return Ok(d.clone());
        }
        let data = Arc::new(make()?);
        let mut f = lock(&kept.frames);
        if let Some(i) = f.0.iter().position(|(k, _)| *k == key) {
            let (_, old) = f.0.remove(i);
            f.1 -= old.len();
        }
        while !f.0.is_empty() && f.1 + data.len() > FRAME_CACHE_BYTES {
            let (_, old) = f.0.remove(0);
            f.1 -= old.len();
        }
        f.1 += data.len();
        f.0.push((key, data.clone()));
        Ok(data)
    }

    /// `encode::untagged` of a file, before what makes a picture of it
    pub fn untagged(&self, full: &str) -> &'static str {
        if crate::contract::as_1_6() || crate::build::is_image(full) {
            return "";
        }
        self.probe(full).map_or("", |i| crate::encode::untagged(&i))
    }

    /// App.frame(full, t, width): a JPEG
    pub fn frame(&self, full: &str, t: f64, width: i64) -> Res<Arc<Vec<u8>>> {
        let key = format!("frame\0{full}\0{}\0{}\0{width}", self.mtime(full)?, py::round_to(t, 2));
        self.cached(key, || {
            let colours = self.untagged(full);
            // (a JPEG is BT.601's always: without this an HD video's frame has other colours, whatever the video says)
            let jpeg = if crate::contract::as_1_6() { "" } else { ":out_color_matrix=bt601" };
            let vf = format!("{colours}scale=trunc(iw*sar/2)*2:ih,setsar=1,scale={width}:-2{jpeg}");
            let (data, err) = self.grab(full, t, &vf, &["-c:v", "mjpeg", "-q:v", "4"])?;
            if data.is_empty() {
                return Ok(no_picture("cannot read a frame", &err)?);
            }
            Ok(data)
        })
    }

    /// App._grab: (one picture of `full` at `t` through `vf`, ffmpeg's last
    /// words); at or after the end, the last picture there is (§193)
    pub(super) fn grab(&self, full: &str, t: f64, vf: &str, codec: &[&str]) -> Res<(Vec<u8>, String)> {
        let t = py::max2(0.0, t);
        let cx = self.cx();
        let (rc, out, err) = cx.tools(|tl| {
            let mut cmd = vec![program(tl, "ffmpeg")?];
            cmd.extend(strs(&FF));
            // (some ffmpegs, 6.1 among them, seek past the only picture of a JPEG, even to 0; §494)
            let still = t <= 0.0 && [".jpg", ".jpeg"].iter().any(|x| full.to_lowercase().ends_with(x));
            if !still {
                cmd.extend(["-ss".into(), py::fixed(t, 3)]);
            }
            cmd.extend(["-i".into(), full.into()]);
            cmd.extend(strs(&["-frames:v", "1", "-vf", vf, "-f", "image2"]));
            cmd.extend(strs(codec));
            cmd.push("pipe:1".into());
            grab_run(tl, cmd, Some(60))
        })?;
        if (rc == 0 && !out.is_empty()) || t <= 0.0 {
            return Ok((if rc == 0 { out } else { vec![] }, err));
        }
        // nothing there: the pictures of the three seconds before the end,
        // each written over the one before, so the last is kept
        let end = match self.probe(full) {
            Ok(i) => i.get("duration").filter(|d| d.truthy()).map_or(t, Json::f),
            Err(Fail::Oncemore { .. }) => t,
            Err(e) => return Err(e),
        };
        let d = pyos::mkdtemp("oncemore-frame-")?;
        let last = join(&d, "last.img");
        let r = cx.tools(|tl| {
            let mut cmd = vec![program(tl, "ffmpeg")?];
            cmd.extend(strs(&FF));
            cmd.extend(["-ss".into(), py::fixed(py::max2(0.0, py::min2(t, end) - 3.0), 3), "-i".into(), full.into()]);
            cmd.extend(strs(&["-an", "-vf", vf, "-f", "image2", "-update", "1"]));
            cmd.extend(strs(codec));
            cmd.push(last.clone());
            grab_run(tl, cmd, Some(60))
        });
        let data = std::fs::read(&last).ok();
        pyos::rmtree(&d);
        let (rc, _, more) = r?;
        let err = if more.is_empty() { err } else { more };
        Ok((data.filter(|_| rc == 0).unwrap_or_default(), err))
    }

    /// App.adjusted: a picture with its menu adjustments, as PNG
    pub fn adjusted(&self, full: &str, t: f64, a: &Adjust, width: i64) -> Res<Arc<Vec<u8>>> {
        let key = format!("adj\0{full}\0{}\0{}\0{a:?}\0{width}", self.mtime(full)?, py::round_to(t, 2));
        self.cached(key, || {
            let colours = self.untagged(full);
            let vf = format!("{colours}{}scale={width}:-2{},format=rgba", menu::adjust_filter(Some(a), ","), menu::blur_filter(Some(a)));
            let (data, err) = self.grab(full, t, &vf, &["-c:v", "png"])?;
            if data.is_empty() {
                return Ok(no_picture("cannot adjust the picture", &err)?);
            }
            Ok(data)
        })
    }

    /// One picture ffmpeg writes to its output, refused with `message`
    fn drawn(&self, full: &str, args: &[&str], timeout: i64, message: &str) -> Res<Vec<u8>> {
        Ok(self.cx().tools(|t| {
            let mut cmd = vec![program(t, "ffmpeg")?];
            cmd.extend(strs(&FF));
            cmd.extend(["-i".into(), full.into()]);
            cmd.extend(strs(args));
            cmd.extend(strs(&["-frames:v", "1", "-f", "image2", "-c:v", "png", "pipe:1"]));
            let (rc, out, err) = grab_run(t, cmd, Some(timeout))?;
            if rc != 0 || out.is_empty() {
                return no_picture(message, &err);
            }
            Ok(out)
        })?)
    }

    /// App.picture: a still the browser cannot draw (TIFF, TGA), as PNG
    pub fn picture(&self, full: &str) -> Res<Arc<Vec<u8>>> {
        let key = format!("png\0{full}\0{}", self.mtime(full)?);
        self.cached(key, || self.drawn(full, &[], 60, "cannot read the picture"))
    }

    /// App.waveform: the sound of a file (its stream) drawn as a PNG
    pub fn waveform(&self, full: &str, w: i64, h: i64, stream: i64) -> Res<Arc<Vec<u8>>> {
        let key = format!("wave\0{full}\0{}\0{w}\0{h}\0{stream}", self.mtime(full)?);
        let graph = format!(
            "[0:a:{stream}]aformat=channel_layouts=mono,showwavespic=s={w}x{h}:colors=white:scale=sqrt,format=rgba"
        );
        self.cached(key, || self.drawn(full, &["-filter_complex", &graph], 300, "no sound to draw"))
    }

    // -- playback previews ------------------------------------------------------------------

    fn proxy_codecs(&self, fmt: &str) -> Result<Vec<String>> {
        let kept = self.kept();
        let mut enc = lock(&kept.encoders);
        if enc.is_none() {
            let out = self.cx().tools(|t| {
                let cmd = vec![program(t, "ffmpeg")?, "-hide_banner".into(), "-encoders".into()];
                Ok(grab_run(t, cmd, None)?.1)
            })?;
            let text = String::from_utf8_lossy(&out).into_owned();
            let names = text.lines().filter(|l| l.starts_with(" V") || l.starts_with(" A"));
            *enc = Some(names.filter_map(|l| l.split_whitespace().nth(1).map(str::to_string)).collect());
        }
        let have = |n: &str| enc.as_ref().is_some_and(|e| e.contains(n));
        if fmt == "mp4" {
            let mut v = if have("libx264") {
                strs(&["-c:v", "libx264", "-preset", "veryfast", "-crf", "26"])
            } else if have("h264_videotoolbox") {
                strs(&["-c:v", "h264_videotoolbox", "-b:v", "1500k"])
            } else {
                return oncemore("OncemoreError", "this ffmpeg has no H.264 encoder (libx264) for previews", vec![]);
            };
            v.extend(strs(&["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]));
            return Ok(v);
        }
        if !have("libvpx") {
            return oncemore("OncemoreError", "this ffmpeg has no VP8 encoder (libvpx) for previews", vec![]);
        }
        let mut v = strs(&["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "1200k", "-pix_fmt", "yuv420p"]);
        v.extend(if have("libopus") {
            strs(&["-c:a", "libopus", "-b:a", "96k"])
        } else {
            strs(&["-c:a", "libvorbis", "-q:a", "3"])
        });
        Ok(v)
    }

    fn proxy_path(&self, full: &str, fmt: &str) -> Res<String> {
        let time = self.mtime(full)?;
        // (2: its colours are right and it says which they are, §500)
        let made = if crate::contract::as_1_6() { "" } else { "\x002" };
        let key = format!("{full}\0{time}\0{}\0{PROXY_HEIGHT}{made}", pyos::getsize(full)?);
        let mut h = crate::sha256::Sha256::new();
        h.update(key.as_bytes());
        Ok(join(&join(&sys::cache_dir(&self.dir()), "proxy"), &format!("{}.{fmt}", &h.hex()[..24])))
    }

    /// App.plays_as_it_is: a recording every browser decodes, played from
    /// the file itself (DECISIONS §285)
    fn plays_as_it_is(&self, full: &str, fmt: &str) -> bool {
        let (exts, vcodecs, acodecs): (&[&str], &[&str], &[&str]) = if fmt == "mp4" {
            (&[".mp4", ".m4v", ".mov"], &["h264"], &["aac", "mp3"])
        } else {
            (&[".webm"], &["vp8", "vp9"], &["opus", "vorbis"])
        };
        if !exts.contains(&crate::pypath::splitext(full).1.to_lowercase().as_str()) {
            return false;
        }
        let Ok(info) = self.probe(full) else { return false };
        let g = |k: &str| info.get(k).cloned().unwrap_or(Json::Null);
        let is = |v: &Json, of: &[&str]| v.as_str().is_some_and(|x| of.contains(&x));
        let audio = g("audio");
        let sound = match audio.as_arr().and_then(|a| a.first()) {
            None => true,
            Some(a) => is(a.get("codec").unwrap_or(&Json::Null), acodecs),
        };
        g("has_video").truthy()
            && is(&g("codec"), vcodecs)
            && is(&g("pix_fmt"), &["yuv420p", "yuvj420p"])
            && (!g("sar").truthy() || g("sar").to_str() == "1")
            && !g("rotation").truthy()
            && !g("hdr").truthy()
            && !g("interlaced").truthy()
            && sound
    }

    /// App.proxy_status(full, fmt, start): (the state, the file)
    pub fn proxy_status(self: &Arc<App>, full: &str, fmt: &str, start: bool) -> Res<(Json, String)> {
        if !["mp4", "webm"].contains(&fmt) {
            return Err(Fail::Bad(format!("unknown preview format {}", py::repr_str(fmt))));
        }
        let ready = || vec![("state".to_string(), s("ready")), ("fraction".to_string(), Json::Float(1.0))];
        if self.plays_as_it_is(full, fmt) {
            let mut st = ready();
            st.push(("direct".into(), Json::Bool(true)));
            return Ok((Json::Obj(st), full.into()));
        }
        let out = self.proxy_path(full, fmt)?;
        Ok((self.copy_status(full, fmt, &out, None, start), out))
    }

    /// The same of a part of a recording, from `part.0` to `part.1` in its own times: what the final check plays
    /// (DECISIONS §549). A copy of all of it, when there is one, is taken as it is and says `whole`; else the part
    /// alone is made, which takes a moment where all of a long recording takes minutes.
    pub fn part_status(self: &Arc<App>, full: &str, fmt: &str, part: (f64, f64), start: bool) -> Res<(Json, String)> {
        let (st, out) = self.proxy_status(full, fmt, false)?;
        if let Json::Obj(mut st) = st {
            if field(&st, "state").as_str() == Some("ready") {
                st.push(("whole".into(), Json::Bool(true)));
                return Ok((Json::Obj(st), out));
            }
        }
        let out = format!("{}-{:.0}-{:.0}.{fmt}", crate::pypath::splitext(&out).0, part.0 * 1000.0, part.1 * 1000.0);
        Ok((self.copy_status(full, fmt, &out, Some(part), start), out))
    }

    /// The state of the copy `out`, begun when it is not there and `start`
    fn copy_status(self: &Arc<App>, full: &str, fmt: &str, out: &str, part: Option<(f64, f64)>, start: bool) -> Json {
        let (out, ready) = (out.to_string(), || vec![("state".to_string(), s("ready")), ("fraction".to_string(), Json::Float(1.0))]);
        let kept = self.kept();
        let mut all = lock(&kept.proxies);
        let mut st = all.get(&out).cloned();
        if st.is_none() && pyos::isfile(&out) {
            let x: ProxyState = Arc::new(Mutex::new(ready()));
            all.insert(out.clone(), x.clone());
            st = Some(x);
        }
        let failed = st.as_ref().is_some_and(|x| field(&lock(x), "state").as_str() == Some("error"));
        if start && (st.is_none() || failed) {
            let x: ProxyState =
                Arc::new(Mutex::new(vec![("state".into(), s("running")), ("fraction".into(), Json::Float(0.0))]));
            all.insert(out.clone(), x.clone());
            st = Some(x.clone());
            let (me, full, fmt, out) = (self.clone(), full.to_string(), fmt.to_string(), out.clone());
            std::thread::spawn(move || me.make_proxy(&full, &fmt, &out, part, &x));
        }
        match st {
            Some(x) => Json::Obj(lock(&x).clone()),
            None => obj(vec![("state", s("none")), ("fraction", Json::Float(0.0))]),
        }
    }

    fn make_proxy(&self, full: &str, fmt: &str, out: &str, part: Option<(f64, f64)>, st: &ProxyState) {
        // a few at a time (each is an ffmpeg); the rest wait their turn
        let tmp = format!("{out}.{}.part", pyos::pid_tid()); // (one per writer)
        let set = |k: &str, v: Json| json::set(&mut lock(st), k, v);
        let made = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| -> Result<()> {
            // (a part is a moment's work, and somebody waits for it)
            let _slot = part.is_none().then(|| self.slots.take());
            let codecs = self.proxy_codecs(fmt)?;
            let info = self.probe(full).map_err(py_of)?;
            pyos::makedirs(&sys::dirname(out), true)?;
            let mut args = part.map_or(vec![], |(a, _)| strs(&["-ss", &py::fixed(a, 3)]));
            args.extend(strs(&["-i", full]));
            args.extend(part.map_or(vec![], |(a, b)| strs(&["-t", &py::fixed(b - a, 3)])));
            args.extend(strs(&["-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn", "-vf"]));
            args.push(copy_filter(&info));
            args.extend(strs(&["-ac", "2"]));
            args.extend(codecs);
            args.extend(strs(&["-f", fmt, &tmp]));
            let length = part.map_or_else(|| info.get("duration").map_or(0.0, Json::f), |(a, b)| b - a);
            let mut told = |f: f64| set("fraction", Json::Float(py::round_to(f, 3)));
            let log = format!("{out}.log");
            self.cx().encoder(|e| e.run_ffmpeg(&args, length, &log, Some(&mut told), None, "ffmpeg (preview)", None))?;
            pyos::replace(&tmp, out)
        }));
        match made.unwrap_or_else(|_| raise("RuntimeError", "the preview stopped unexpectedly")) {
            Ok(()) => {
                set("state", s("ready"));
                set("fraction", Json::Float(1.0));
            }
            Err(e) => {
                let message = e.message.split('\0').next().unwrap_or("").to_string();
                let known = crate::errors::exit_code(&e.kind).is_some();
                set("state", s("error"));
                set("error", Json::Str(if known { message } else { format!("internal error: {message}") }));
            }
        }
        if pyos::exists(&tmp) {
            let _ = std::fs::remove_file(&tmp);
        }
    }

    // -- menus --------------------------------------------------------------------------------

    /// App.menu_check(data, rev): build.menu_checks of the project saved
    /// (DECISIONS §364, §374); never refuses
    pub fn menu_check(&self, data: Option<&Json>, rev: &str) -> Vec<(String, Json)> {
        let none = || vec![("issues".to_string(), Json::Arr(vec![])), ("warnings".to_string(), Json::Arr(vec![]))];
        let stale = || {
            let mut v = none();
            v.push(("stale".into(), Json::Bool(true)));
            v
        };
        let token = jobs::token(false);
        let kept = self.kept();
        if let Some(old) = lock(&kept.menu_check_latest).replace(token.clone()) {
            old.cancel();
        }
        let Some(data) = data else { return none() };
        if sys::find("ffmpeg").is_none() {
            return none();
        }
        let found = (|| -> Result<Vec<(String, Json)>> {
            let p = self.project(data, &self.path(), false, None)?;
            if p.menus.is_empty() {
                return Ok(none());
            }
            let cx = self.cx();
            let font = cx.find_font(p.disc.font.as_deref(), &menu::menu_text(&p)?)?;
            // (letters no font draws: nothing can be laid out, and the page said that all was well; §576)
            let faces = menu::faces_missing(&p, Some(&font), &sys::SysFc);
            if !faces.is_empty() {
                return Ok(vec![("issues".to_string(), Json::Arr(faces)), ("warnings".to_string(), Json::Arr(vec![]))]);
            }
            let mut pictures: Vec<String> = vec![];
            for b in p.menus.iter().flat_map(|m| &m.buttons) {
                for x in [&b.image, &b.highlight_image].into_iter().flatten().filter(|x| !x.is_empty()) {
                    let full = join(&self.dir(), x);
                    pictures.push(format!("{full}\0{:?}", sys::getmtime(&full)));
                }
            }
            pictures.sort();
            // (only what the menus are laid out from)
            let key = format!("{:?}\0{:?}\0{font}\0{pictures:?}", p.menus, (&p.disc.standard, &p.disc.aspect, &p.disc.font));
            if let Some(Json::Obj(x)) = lock(&kept.menu_checked).get(&key) {
                return Ok(x.clone());
            }
            let _one = lock(&kept.menu_check_lock); // (one at a time: each runs ffmpeg per text)
            if let Some(Json::Obj(x)) = lock(&kept.menu_checked).get(&key) {
                return Ok(x.clone());
            }
            if token.cancelled() || api::rev(self) != rev {
                return Ok(stale());
            }
            let mut reduced = Vec::new();
            let r = tools::cancellable(Some(token.clone()), || prodenv::menu_checks_with_widths(&p, Some(&font), &cx.candidates(), &mut reduced));
            let (issues, warnings, passed) = match r {
                Err(e) if e.kind == "Cancelled" => return Ok(stale()),
                r => r?,
            };
            let mut all = lock(&kept.menu_checked);
            if all.len() > 16 {
                all.clear();
            }
            let warnings = warnings.into_iter().map(Json::Str).collect();
            let mut x = vec![("issues".to_string(), Json::Arr(issues)), ("warnings".to_string(), Json::Arr(warnings))];
            if !reduced.is_empty() {
                x.push(("reduced_widths".to_string(), Json::Arr(reduced)));
            }
            if !passed.is_empty() {
                x.push(("passed".to_string(), Json::Arr(passed)));
            }
            all.insert(key, Json::Obj(x.clone()));
            Ok(x)
        })();
        found.unwrap_or_else(|_| none())
    }

    /// Handler._sim_menu: a menu's layout (and with `images`, its picture
    /// without highlights and one overlay a button), kept by its definition
    pub fn sim_menu(&self, p: &Project, m: &Menu, images: bool) -> Result<Arc<SimMenu>> {
        let mut key = format!("{m:?}\0{:?}", (&p.disc.standard, &p.disc.aspect, sim_popup(p, m)));
        for t in &p.titles {
            let clips: Vec<_> = t.clips.iter().map(|c| (&c.source, c.start, c.end)).collect();
            key += &format!("\0{:?}", (&t.id, &t.source, &t.chapters, &t.aspect, clips));
        }
        let kept = self.kept();
        if let Some(x) = lock(&kept.sim).get(&key).filter(|x| !images || x.image.is_some()) {
            return Ok(x.clone());
        }
        let cx = self.cx();
        cx.tools(|t| t.require(&["ffmpeg", "ffprobe"], true, false, "auto"))?;
        let work = pyos::mkdtemp("oncemore-sim-")?;
        let made = cx.builder(p, &work, false, |mb| sim_drawn(mb, p, m, images, &work));
        pyos::rmtree(&work);
        let made = Arc::new(made?);
        let mut all = lock(&kept.sim);
        if all.len() > 64 {
            all.clear();
        }
        all.insert(key, made.clone());
        Ok(made)
    }

    /// Handler._render_preview: the exact menu picture (a data URL) and its
    /// hit areas
    pub fn render_preview(&self, data: &Json, menu_id: &Json, ask: &Preview) -> Result<Json> {
        // (a title with no recording yet does not stop a menu's preview: §191)
        let mut p = self.project(data, &self.path(), true, None)?;
        let cx = self.cx();
        cx.thumbnail_times(&mut p)?; // (as the disc's: §171)
        let Some(m) = menu_id.as_str().and_then(|id| p.menu(id)).cloned() else {
            return raise("ValueError", format!("no menu {}", menu_id.repr()));
        };
        cx.tools(|t| t.require(&["ffmpeg", "ffprobe"], true, false, "auto"))?;
        let work = pyos::mkdtemp("oncemore-gui-")?;
        let r = (|| {
            let out = join(&work, "preview.png");
            let Json::Obj(mut res) = cx.preview(None, &p, &m, &out, ask.button.as_deref(), &ask.state, ask.outline, ask.every, &work)?
            else {
                return raise("TypeError", "'NoneType' object does not support item assignment");
            };
            json::set(&mut res, "image", data_url(&read(&out)?));
            res.retain(|(k, _)| k != "path");
            Ok(Json::Obj(res))
        })();
        pyos::rmtree(&work);
        r
    }

    /// What api_post_clips answers of a title made of clips: its lengths,
    /// where each starts, and the joined preview, made once
    pub fn clips_of(&self, p: &mut Project, ti: usize) -> Res<Json> {
        let cx = self.cx();
        let mode = p.titles[ti].video_mode.clone();
        let fps = clips::title_fps(mode.as_deref(), p);
        let total = clips::resolve(&mut p.titles[ti], fps, &mut |x| cx.probe_j(x))?;
        if total <= 0.0 {
            return Err(Fail::Bad("the clips are empty".into()));
        }
        let cache = sys::cache_folder();
        let out = clips::preview_path(p, &p.titles[ti], mode.as_deref(), cache.as_deref())?;
        {
            let kept = self.kept();
            let _one = lock(&kept.clip_lock);
            if !pyos::isfile(&out) {
                cx.clip_preview(p, ti, &out, &format!("{out}.log"))?;
            }
        }
        let t = &p.titles[ti];
        let lengths: Vec<Json> = t.clips.iter().map(|c| c.duration.map_or(Json::Null, Json::Float)).collect();
        let starts = crate::project::clip_starts(&lengths);
        let each = t.clips.iter().zip(&starts).map(|(c, at)| {
            obj(vec![
                ("source", Json::Str(api::rel(self, c.source.as_deref().unwrap_or("")))),
                ("in", Json::Float(c.start)),
                ("duration", Json::Float(py::round_to(c.duration.unwrap_or(0.0), 6))),
                ("start", Json::Float(*at)),
            ])
        });
        let each = Json::Arr(each.collect());
        Ok(obj(vec![
            ("path", Json::Str(api::rel(self, &out))),
            ("duration", Json::Float(py::round_to(total, 6))),
            ("starts", Json::Arr(starts.into_iter().map(Json::Float).collect())),
            ("clips", each),
        ]))
    }
}

/// How a menu's preview is asked for
pub struct Preview {
    pub button: Option<String>,
    pub state: String,
    pub outline: bool,
    pub every: bool,
}

/// A menu as the simulator shows it
pub struct SimMenu {
    pub json: Vec<(String, Json)>,
    pub geoms: Vec<Geom>,
    pub image: Option<()>,
}

fn read(path: &str) -> Result<Vec<u8>> {
    std::fs::read(path).map_err(|e| crate::pypath::os_error(&e, path))
}

pub fn data_url(png: &[u8]) -> Json {
    Json::Str(format!("data:image/png;base64,{}", base64(png)))
}

/// base64.b64encode
pub fn base64(data: &[u8]) -> String {
    const T: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for c in data.chunks(3) {
        let n = (c[0] as u32) << 16 | (*c.get(1).unwrap_or(&0) as u32) << 8 | *c.get(2).unwrap_or(&0) as u32;
        for i in 0..4 {
            if i <= c.len() {
                out.push(T[(n >> (18 - 6 * i) & 63) as usize] as char);
            } else {
                out.push('=');
            }
        }
    }
    out
}

/// a title's pop-up menu on a Blu-ray: drawn over nothing too, for the title's
/// picture (§513)
fn sim_popup(p: &Project, m: &Menu) -> bool {
    p.disc.format.as_str() != Some("dvd") && p.titles.iter().any(|t| t.remote_menu.as_deref() == Some(m.id.as_str()))
}

fn sim_drawn(mb: &mut MenuBuilder, p: &Project, m: &Menu, images: bool, work: &str) -> Result<SimMenu> {
    let mut overlaps = vec![];
    let geoms = mb.layout(m, Some(&mut overlaps))?;
    let (w, h) = (p.disc.width(), p.disc.height());
    let ints = |v: &[i64]| Json::Arr(v.iter().map(|x| Json::Int(*x)).collect());
    let buttons = geoms.iter().map(|g| {
        obj(vec![
            ("id", s(&g.id)),
            ("rect", ints(&g.rect)),
            ("nav", g.nav.clone()),
            ("auto", Json::Bool(g.auto)),
            ("action", s(&g.action)),
        ])
    });
    let mut out = vec![
        ("buttons".to_string(), Json::Arr(buttons.collect())),
        ("overlaps".to_string(), Json::Arr(overlaps.iter().map(|(a, b)| Json::Arr(vec![s(a), s(b)])).collect())),
        ("size".to_string(), ints(&[mb.dw, h])),
        ("storage".to_string(), ints(&[w, h])),
    ];
    if images {
        let png = join(work, "normal.png");
        if !geoms.is_empty() {
            mb.preview(m, &png, None, "none", false, false)?; // the buttons are in the overlays
        } else {
            let base = mb.render_base(m)?;
            let mut cmd = vec![program(mb.t, "ffmpeg")?];
            cmd.extend(strs(&["-hide_banner", "-nostdin", "-y", "-i", &base, "-vf"]));
            cmd.push(format!("scale={}:{h},setsar=1", mb.dw));
            cmd.extend(strs(&["-frames:v", "1", &png]));
            let what = Some("ffmpeg (preview)".to_string());
            tools::run(mb.t, &cmd, tools::RunOpts { what, ..Default::default() })?;
        }
        json::set(&mut out, "image", data_url(&read(&png)?));
        if sim_popup(p, m) && !geoms.is_empty() {
            let (inputs, drawn) = mb.compose(m, true, false)?;
            let over = join(work, "popup.png");
            let mut cmd = vec![mb.ff()];
            cmd.extend(strs(&["-hide_banner", "-nostdin", "-y"]));
            cmd.extend(inputs);
            cmd.push("-filter_complex".into());
            cmd.push(format!("{drawn};[out]unpremultiply=inplace=1,scale={}:{h},setsar=1,format=rgba[over]", mb.dw));
            cmd.extend(strs(&["-map", "[over]", "-frames:v", "1", &over]));
            let (cwd, what) = (Some(mb.work.clone()), Some("ffmpeg (preview)".to_string()));
            mb.run(&cmd, tools::RunOpts { cwd, what, timeout: Some(Json::Int(600)), ..Default::default() })?;
            json::set(&mut out, "popup", data_url(&read(&over)?));
        }
        // one picture per selected button: that button highlighted, the
        // others in the menu's normal colour (if it has one)
        let palette: Vec<Vec<i64>> = mb.state_palette(m, &geoms, "highlight")?.iter().map(|c| c.to_vec()).collect();
        let mut overlays = vec![];
        for g in &geoms {
            let canvas = mb.state_canvas(m, &geoms, "highlight", Some(&g.id), false, false)?;
            json::set(&mut overlays, &g.id, data_url(&png4::encode(&canvas, &palette, None, mb.py312)?));
        }
        json::set(&mut out, "overlays", Json::Obj(overlays));
    }
    let geoms = geoms.into_iter().map(|g| Geom { id: Json::Str(g.id), nav: g.nav, auto: g.auto, action: g.action });
    Ok(SimMenu { json: out, geoms: geoms.collect(), image: images.then_some(()) })
}

/// App._queue_finished
fn queue_finished(e: &mut Vec<(String, Json)>, job: &Job, ok: bool, cancelled: bool, res: &Json, ended: f64) {
    if ok {
        json::set(e, "state", s("done"));
        json::set(e, "output", buildqueue::output_of(res));
        if let Some(t) = res.get("tried") {
            json::set(e, "tried", t.clone());
        }
    } else {
        let err = {
            let r = job.reporter.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
            r.events.iter().find(|x| x.get("event").and_then(Json::as_str) == Some("error")).cloned()
        };
        json::set(e, "state", s(if cancelled { "cancelled" } else { "failed" }));
        let at = |k: &str| err.as_ref().and_then(|x| x.get(k)).cloned();
        json::set(e, "error", at("message").unwrap_or(Json::Null));
        for k in ["code", "params", "hint", "issues", "problem", "needed", "free", "folder"] {
            if let Some(v) = at(k) {
                json::set(e, k, v);
            }
        }
    }
    json::set(e, "elapsed", Json::Float(py::round_to(ended - job.started, 1)));
}

// encode

/// The picture of the preview's small copy. A browser takes one of its size for BT.601 whatever the recording was, so it
/// is made into that and says so (§500).
fn copy_filter(info: &Json) -> String {
    let size = format!("scale=trunc(iw*sar/2)*2:ih,setsar=1,scale=-2:'min({PROXY_HEIGHT},ih)':flags=bicubic");
    if crate::contract::as_1_6() {
        return size;
    }
    let fields = if info.get("interlaced").is_some_and(Json::truthy) { "bwdif=mode=send_frame," } else { "" };
    let colours = crate::encode::untagged(info);
    format!("{colours}{fields}{size}:out_color_matrix=bt601:out_range=tv,setparams=colorspace=smpte170m")
}
