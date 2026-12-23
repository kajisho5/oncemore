//! The parity driver's functions of step 6 (DECISIONS §409), as
//! tests/rust_parity_cli.py calls them for the Python package. Where the
//! Python module runs a program or a vendored library's writer, the case
//! supplies the answer and both drivers record what was asked.

use oncemore_core::errors::{raise, PyErr, Result};
use oncemore_core::json::{self, Json};
use oncemore_core::model::Project;
use oncemore_core::pypath::join;
use oncemore_core::{avchd, bdmenu, clips, convertmenu, iso, psdmenu, linkfx, printables, pyos, report, scenes, slideshow, soundlevels, titlebuttons, videots};

use crate::parity4::{arg, err_json, int, string};

pub type Builder<'a> = &'a dyn Fn(&Json, &Json) -> Result<std::result::Result<Box<Project>, Json>>;

pub const MTIME_NS: u64 = 1_700_000_000_123_456_789;

pub fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

pub fn strs<S: AsRef<str>>(v: &[S]) -> Json {
    Json::Arr(v.iter().map(|s| Json::str(s.as_ref())).collect())
}

/// errors' OncemoreError classes
pub fn is_oncemore(kind: &str) -> bool {
    matches!(kind, "OncemoreError" | "ProjectError" | "MissingToolsError" | "ToolFailedError" | "Cancelled" | "PsdError")
}

/// _oerr: an OncemoreError's {"class", "message", "hint", "code", "params",
/// "details", "issues"}, taken apart from its message ("\0\0" + JSON, or
/// "\0" + hint).
pub fn oerr(e: &PyErr) -> Json {
    let (message, extra) = match e.message.split_once("\0\0") {
        Some((m, x)) => (m.to_string(), json::parse(x).unwrap_or(Json::Obj(vec![]))),
        None => match e.message.split_once('\0') {
            Some((m, h)) => (m.to_string(), obj(vec![("hint", Json::str(h))])),
            None => (e.message.clone(), Json::Obj(vec![])),
        },
    };
    let get = |k: &str, d: Json| extra.get(k).cloned().unwrap_or(d);
    let issues = if e.kind == "ProjectError" { get("issues", Json::Arr(vec![])) } else { Json::Null };
    obj(vec![
        ("class", Json::str(&e.kind)),
        ("message", Json::Str(message)),
        ("hint", get("hint", Json::Null)),
        ("code", get("code", Json::Null)),
        ("params", get("params", Json::Obj(vec![]))),
        ("details", get("details", Json::Obj(vec![]))),
        ("issues", issues),
    ])
}

/// _caught: {"ok"}, {"error": _oerr} or {"raise", "message"}
pub fn caught(r: Result<Json>) -> Json {
    match r {
        Ok(v) => obj(vec![("ok", v)]),
        Err(e) if is_oncemore(&e.kind) => obj(vec![("error", oerr(&e))]),
        Err(mut e) => {
            if let Some((m, _)) = e.message.split_once('\0') {
                e.message = m.to_string();
            }
            err_json(&e)
        }
    }
}

/// _pid_free: the folder as {folder}, the process's ids as {pid}
pub fn pid_free(v: Json, root: &str) -> Json {
    let mut text = json::dumps(&v);
    if !root.is_empty() {
        let r = json::dumps(&Json::str(root));
        text = text.replace(&r[1..r.len() - 1], "{folder}");
    }
    text = text.replace(&pyos::pid_tid(), "{pid}").replace(&format!(".{}.", pyos::pid()), ".{pid}.");
    json::parse(&text).unwrap_or(Json::Null)
}

fn os(r: std::io::Result<()>, p: &str) -> Result<()> {
    r.map_err(|e| oncemore_core::pypath::os_error(&e, p))
}

/// _write_files: text, an empty file of a size, or a folder (null)
pub fn write_files(root: &str, files: &Json) -> Result<()> {
    let _ = std::fs::remove_dir_all(root);
    os(std::fs::create_dir_all(root), root)?;
    if let Json::Obj(items) = files {
        for (rel, data) in items {
            let p = join(root, rel);
            if matches!(data, Json::Null) {
                os(std::fs::create_dir_all(&p), &p)?;
                continue;
            }
            let parent = oncemore_core::pypath::dirname(&p);
            os(std::fs::create_dir_all(&parent), &parent)?;
            let f = std::fs::File::create(&p).map_err(|e| oncemore_core::pypath::os_error(&e, &p))?;
            match data {
                // (its first bytes, and how long it is)
                Json::Obj(_) => {
                    use std::io::Write;
                    let hex = data.get("hex").and_then(|h| h.as_str()).unwrap_or("").to_string();
                    let bytes: Vec<u8> =
                        (0..hex.len() / 2).map(|k| u8::from_str_radix(&hex[2 * k..2 * k + 2], 16).unwrap_or(0)).collect();
                    os((&f).write_all(&bytes), &p)?;
                    if let Some(n) = data.get("size") {
                        os(f.set_len(int(n)? as u64), &p)?;
                    }
                }
                other => {
                    use std::io::Write;
                    let mut f = f;
                    os(f.write_all(string(other)?.as_bytes()), &p)?;
                }
            }
            let when = std::time::UNIX_EPOCH + std::time::Duration::from_nanos(MTIME_NS);
            let f = std::fs::File::options().write(true).open(&p).map_err(|e| oncemore_core::pypath::os_error(&e, &p))?;
            os(f.set_times(std::fs::FileTimes::new().set_accessed(when).set_modified(when)), &p)?;
        }
    }
    Ok(())
}

/// _listing: every file (its size) and folder under root, sorted
pub fn listing(root: &str) -> Json {
    let mut out: Vec<(String, Json)> = vec![];
    fn walk(root: &str, rel: &str, out: &mut Vec<(String, Json)>) {
        let dir = if rel.is_empty() { root.to_string() } else { join(root, rel) };
        let Ok(rd) = std::fs::read_dir(&dir) else { return };
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().into_owned();
            let r = if rel.is_empty() { name.clone() } else { join(rel, &name) };
            let p = join(&dir, &name);
            if std::fs::metadata(&p).map(|m| m.is_dir()).unwrap_or(false) {
                out.push((r.clone(), Json::Null));
                if !std::fs::symlink_metadata(&p).map(|m| m.file_type().is_symlink()).unwrap_or(false) {
                    walk(root, &r, out);
                }
            } else {
                let size = std::fs::metadata(&p).map(|m| m.len() as i64).unwrap_or(0);
                out.push((r, Json::Int(size)));
            }
        }
    }
    walk(root, "", &mut out);
    out.sort_by(|a, b| a.0.cmp(&b.0));
    Json::Arr(out.into_iter().map(|(r, s)| Json::Arr(vec![Json::Str(r), s])).collect())
}

fn num(v: &Json) -> Result<f64> {
    match v {
        Json::Int(_) | Json::Float(_) | Json::Bool(_) | Json::Big(_) => Ok(v.f()),
        _ => raise("TypeError", format!("must be real number, not {}", v.class())),
    }
}

fn opt_num(v: &Json) -> Result<Option<f64>> {
    match v {
        Json::Null => Ok(None),
        _ => num(v).map(Some),
    }
}

fn pairs(v: &Json) -> Vec<(String, Json)> {
    match v {
        Json::Obj(p) => p.clone(),
        _ => vec![],
    }
}

// report

fn report_case(args: &[Json]) -> Result<Json> {
    let mut r = report::Reporter::new(arg(args, 0).truthy(), arg(args, 1).truthy(), arg(args, 2).truthy());
    let mut now = 0.0;
    let mut done = vec![];
    for op in arg(args, 3).as_arr().cloned().unwrap_or_default() {
        let op = op.as_arr().cloned().unwrap_or_default();
        let name = op.first().and_then(Json::as_str).unwrap_or("").to_string();
        let mut a: Vec<Json> = op[1..].to_vec();
        if name == "progress" {
            now = a.remove(0).f();
        }
        let g = |i: usize| a.get(i).cloned().unwrap_or(Json::Null);
        let res: Result<Json> = (|| {
            match name.as_str() {
                "info" => r.info(&g(0)),
                "debug" => r.debug(&g(0))?,
                "warn" => r.warn(&g(0)),
                "step" => r.step(&g(0), &g(1), &g(2)),
                "work" => r.work(&g(0), &g(1))?,
                "progress" => r.progress(now, &g(0), g(1).f(), &g(2), &g(3)),
                "result" => r.result(&g(0), &g(1))?,
                "error" => r.error(&g(0), &g(1), &pairs(&g(2)))?,
                _ => return raise("AttributeError", name.clone()),
            }
            Ok(Json::Null)
        })();
        done.push(caught(res));
    }
    Ok(obj(vec![("done", Json::Arr(done)), ("out", Json::Str(r.out)), ("err", Json::Str(r.err))]))
}

fn eta_case(args: &[Json]) -> Result<Json> {
    let mut e = report::Eta::default();
    let mut seen = vec![];
    let of = |x: Option<f64>| x.map_or(Json::Null, Json::Float);
    for op in arg(args, 0).as_arr().cloned().unwrap_or_default() {
        let g = |i: usize| op.as_arr().and_then(|o| o.get(i)).cloned().unwrap_or(Json::Null);
        if g(0).as_str() == Some("update") {
            e.update(g(1).f(), g(2).f());
            seen.push(Json::Arr(vec![of(e.start), of(e.value), of(e.at)]));
        } else {
            seen.push(of(e.remaining(g(1).f())));
        }
    }
    Ok(Json::Arr(seen))
}

// scenes

fn scenes_detect(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let mut ran: Vec<Json> = vec![];
    let rc = int(&a(5))?;
    let stderr = string(&a(6))?.to_string();
    let path = string(&a(0))?.to_string();
    let result = caught((|| {
        let mut ffmpeg = |cmd: &[String]| {
            ran.push(strs(cmd));
            (rc, stderr.clone())
        };
        let v = scenes::detect(&path, num(&a(1))?, num(&a(2))?, num(&a(3))?, opt_num(&a(4))?, &mut ffmpeg)?;
        Ok(Json::Arr(v.into_iter().map(Json::Float).collect()))
    })());
    Ok(obj(vec![("ran", Json::Arr(ran)), ("result", result)]))
}

// iso

struct IsoLog {
    log: Vec<Json>,
    tool: Vec<Json>,
    writes: Json,
    names: Json,
    reporting: bool,
}

impl iso::IsoHost for IsoLog {
    fn require(&mut self, preference: &str) {
        self.log.push(Json::Arr(vec![
            Json::str("require"),
            Json::Arr(vec![]),
            obj(vec![("need_iso", Json::Bool(true)), ("iso_preference", Json::str(preference))]),
        ]));
    }
    fn iso_tool(&mut self, _: &str) -> (String, Json) {
        (self.tool[0].as_str().unwrap_or("").to_string(), self.tool.get(1).cloned().unwrap_or(Json::Null))
    }
    fn run(&mut self, cmd: &[Json], what: &str) -> Result<()> {
        let last = cmd.last().and_then(Json::as_str).unwrap_or("").to_string();
        let l = if pyos::isdir(&last) { listing(&last) } else { Json::Null };
        self.log.push(Json::Arr(vec![Json::str("run"), Json::Arr(cmd.to_vec()), Json::str(what), l]));
        let at = cmd.iter().position(|c| c.as_str() == Some("-o"));
        let Some(at) = at else { return raise("ValueError", "'-o' is not in list") };
        let out = cmd[at + 1].as_str().unwrap_or("").to_string();
        if self.writes.as_str() == Some("fail") {
            return oncemore_core::errors::oncemore("ToolFailedError", format!("{what} failed"), vec![]);
        }
        if self.writes.truthy() {
            let w = self.writes.as_str().unwrap_or("");
            let p = if w == "plain" { out } else { format!("{out}.{w}") };
            pyos::write(&p, b"ISO")?;
        }
        Ok(())
    }
    fn write_dvd(&mut self, src: &str, out: &str, label: &str, shift: i64, udf_label: &Json, progress: bool) -> Result<()> {
        self.log.push(Json::Arr(vec![
            Json::str("write_dvd"),
            Json::str(src),
            Json::str(out),
            Json::str(label),
            Json::Int(shift),
            udf_label.clone(),
            Json::Null,
            Json::Bool(progress),
        ]));
        if progress {
            self.log.push(Json::Arr(vec![Json::str("progress"), Json::str("iso"), Json::Float(0.5)]));
        }
        if self.writes.as_str() != Some("fail") {
            pyos::write(out, b"UDF")?;
        }
        Ok(())
    }
    fn volume_names(&mut self, _: &str) -> Result<Json> {
        Ok(self.names.clone())
    }
    fn warn(&mut self, message: &str) {
        if !self.reporting {
            return;
        }
        self.log.push(Json::Arr(vec![Json::str("warn"), Json::str(message)]));
    }
    fn has_reporter(&self) -> bool {
        self.reporting
    }
}

fn iso_make(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let root = string(&a(0))?.replace("{impl}", "rs");
    write_files(&root, &a(1))?;
    let mut host = IsoLog {
        log: vec![],
        tool: a(2).as_arr().cloned().unwrap_or_default(),
        writes: a(3),
        names: a(4),
        reporting: a(8).truthy(),
    };
    let tool = host.tool[0].as_str().unwrap_or("").to_string();
    let r = caught(iso::make_iso(
        &join(&root, "DVD"),
        &join(&root, "out/disc.iso"),
        string(&a(5))?,
        &tool,
        &mut host,
        int(&a(7))?,
        &a(6),
    ));
    let files = listing(&root);
    Ok(pid_free(obj(vec![("result", r), ("log", Json::Arr(host.log)), ("files", files)]), &root))
}

fn iso_entries(args: &[Json]) -> Result<Json> {
    let root = string(&arg(args, 0))?.replace("{impl}", "rs");
    write_files(&root, &arg(args, 1))?;
    let d = join(&root, "DVD");
    let entries = caught(iso::disc_entries(&d).map(|v| strs(&v)));
    let staged = caught(iso::staging(&d).map(|(a, b)| Json::Arr(vec![Json::Str(a), b.map_or(Json::Null, Json::Str)])));
    let files = listing(&root);
    Ok(pid_free(obj(vec![("entries", entries), ("staging", staged), ("files", files)]), &root))
}

pub fn call(f: &str, args: &[Json], project: Builder) -> Result<Json> {
    let a = |i| arg(args, i);
    Ok(match f {
        "report.reporter" => report_case(args)?,
        "report.eta" => eta_case(args)?,
        "scenes.settings" => caught(scenes::settings(&a(0), &a(1), &a(2)).map(|(t, g)| Json::Arr(vec![Json::Float(t), Json::Float(g)]))),
        "scenes.detect" => scenes_detect(args)?,
        "soundlevels.read" => soundlevels::read(string(&a(0))?),
        "soundlevels.command" => strs(&soundlevels::command(string(&a(0))?, int(&a(1))?)),
        "avchd.name_of" => Json::Str(avchd::name_of(string(&a(0))?)?),
        "avchd.lay_out" => {
            let root = string(&a(0))?.replace("{impl}", "rs");
            write_files(&root, &a(1))?;
            let r = caught(
                avchd::lay_out(&join(&root, string(&a(2))?), &join(&root, string(&a(3))?))
                    .map(|(d, n, big)| Json::Arr(vec![Json::Str(d), Json::Int(n), strs(&big)])),
            );
            let files = listing(&root);
            pid_free(obj(vec![("result", r), ("files", files)]), &root)
        }
        "iso.command" => caught((|| {
            Ok(Json::Arr(iso::command(string(&a(0))?, &a(1), string(&a(2))?, string(&a(3))?, string(&a(4))?)?))
        })()),
        "iso.entries" => iso_entries(args)?,
        "psdmenu.parts" => psd_parts(args)?,
        "psdmenu.import" => psd_import(args)?,
        "convertmenu.convert" => {
            let facts = a(1);
            let build = builder(project, &facts);
            let path = facts.get("path").and_then(Json::as_str).unwrap_or("/p/project.oncemore.json").to_string();
            match convertmenu::convert(&a(0), string(&a(2))?, &path, &build) {
                Ok((d, r)) => obj(vec![("data", d), ("report", r)]),
                Err(e) if is_oncemore(&e.kind) => obj(vec![("error", oerr(&e))]),
                Err(e) => return Err(e),
            }
        }
        "convertmenu.convert_file" => {
            let root = string(&a(0))?.replace("{impl}", "rs");
            let pf = join(&root, "project.oncemore.json");
            write_files(&root, &obj(vec![("project.oncemore.json", a(1))]))?;
            let mut facts = a(2);
            if let Json::Obj(f) = &mut facts {
                json::set(f, "path", Json::str(&pf));
            }
            let build = builder(project, &facts);
            let r = caught(convertmenu::convert_file(&root, string(&a(3))?, &build, true));
            let written = std::fs::read_to_string(&pf).unwrap_or_default();
            pid_free(obj(vec![("result", r), ("written", Json::Str(written))]), &root)
        }
        "bdmenu.pixels" => bdmenu_pixels(args)?,
        "clips.rate" => clips::rate(&a(0)).map_or(Json::Null, Json::Float),
        "clips.join_check" => {
            let asked = std::cell::RefCell::new(vec![]);
            let mut probe = probe_of(&args[1], &asked);
            let r = caught(clips::join_check(&a(0), &mut probe));
            drop(probe);
            obj(vec![("result", r), ("asked", Json::Arr(asked.into_inner()))])
        }
        "videots.ycc" => {
            let v = videots::ycc(string(&a(0))?)?;
            Json::Arr(v.iter().map(|x| Json::Int(*x)).collect())
        }
        "videots.clock" => {
            let fps = a(1);
            let g = |i: usize| fps.as_arr().and_then(|x| x.get(i)).cloned().unwrap_or(Json::Null);
            Json::Float(videots::clock(num(&a(0))?, (int(&g(0))?, int(&g(1))?)))
        }
        "iso.make" => iso_make(args)?,
        "slideshow.show" => show_case(args)?,
        "slideshow.output_path" => show_path(args)?,
        "slideshow.render" => show_render(args)?,
        "printables.pdf" => print_pdf(args)?,
        "printables.small" => print_small(args)?,
        _ => {
            let (data, facts) = (a(0), a(1));
            let mut p = match project(&data, &facts)? {
                Err(e) => return Ok(e),
                Ok(p) => p,
            };
            match f {
                "avchd.built" => obj(vec![
                    ("cap", caught(avchd::video_cap(&p))),
                    ("issues", caught(avchd::issues(&p, &pairs(&a(2))))),
                ]),
                "videots.built" => videots_case(&p, &a(2))?,
                "clips.apply" => clips_apply(&mut p, &facts, &a(2), &a(3), string(&a(4))?)?,
                "titlebuttons.built" => titlebuttons_case(&p, &a(2))?,
                "linkfx.built" => linkfx_case(&p, string(&a(2))?, &a(3))?,
                "bdmenu.built" => bdmenu_case(&p, &a(2))?,
                "convertmenu.page_ids" => Json::Arr(
                    a(2).as_arr()
                        .cloned()
                        .unwrap_or_default()
                        .iter()
                        .map(|b| strs(&convertmenu::page_ids(&b.to_str(), &p)))
                        .collect(),
                ),
                "clips.keys" => clips_keys(&p, &a(2), &a(3))?,
                "slideshow.apply" => show_apply(&mut p, &facts, &a(2))?,
                "printables.make" => print_make(&p, &facts, args)?,
                _ => return raise("KeyError", format!("'{f}'")),
            }
        }
    })
}

/// _probe_of: encode.probe as the case answers it, each path asked recorded;
/// its dict ({} for a path it does not name) or ToolFailedError ("error").
pub fn probe_of<'a>(answers: &'a Json, asked: &'a std::cell::RefCell<Vec<Json>>) -> impl FnMut(&Json) -> Result<Json> + 'a {
    move |path: &Json| {
        asked.borrow_mut().push(path.clone());
        let a = match path {
            Json::Str(p) => answers.get(p).cloned().unwrap_or(Json::Null),
            _ => Json::Null,
        };
        if a.as_str() == Some("error") {
            return oncemore_core::errors::oncemore("ToolFailedError", format!("cannot read {}", path.to_str()), vec![]);
        }
        Ok(if a.truthy() { a } else { Json::Obj(vec![]) })
    }
}

fn opt_f(x: Option<f64>) -> Json {
    x.map_or(Json::Null, Json::Float)
}

fn modes_of(v: &Json) -> impl Fn(&str) -> Option<String> + '_ {
    move |id: &str| v.get(id).and_then(Json::as_str).map(String::from)
}

fn clips_apply(p: &mut Project, facts: &Json, modes: &Json, answers: &Json, which: &str) -> Result<Json> {
    let asked = std::cell::RefCell::new(vec![]);
    let mut probe = probe_of(answers, &asked);
    let mode = modes_of(modes);
    let files: Vec<String> = facts.get("files").and_then(Json::as_arr).map_or(vec![], |a| {
        a.iter().filter_map(|x| x.as_str().map(String::from)).collect()
    });
    let every = facts.get("every_file").is_some_and(Json::truthy);
    let is_file = |s: &str| every || files.iter().any(|f| f == s);
    let r = match which {
        "thumbnail_times" => caught(clips::thumbnail_times(p, &mode, &is_file, &mut probe).map(|_| Json::Null)),
        "apply_all" => caught(clips::apply_all(p, &mode, &mut probe).map(|_| Json::Null)),
        _ => {
            let mut out = vec![];
            for ti in 0..p.titles.len() {
                if p.titles[ti].clips.is_empty() {
                    continue;
                }
                let m = mode(&p.titles[ti].id);
                out.push(caught(if which == "resolve" {
                    let fps = clips::title_fps(m.as_deref(), p);
                    clips::resolve(&mut p.titles[ti], fps, &mut probe).map(Json::Float)
                } else {
                    clips::apply(p, ti, m.as_deref(), &mut probe).map(Json::Float)
                }));
            }
            Json::Arr(out)
        }
    };
    drop(probe);
    let titles = p
        .titles
        .iter()
        .map(|t| {
            Json::Arr(vec![
                Json::Arr(t.chapters.iter().map(|c| Json::Float(*c)).collect()),
                Json::Arr(t.chapter_names.clone()),
                Json::Arr(t.chapter_posters.iter().map(|c| opt_f(*c)).collect()),
                Json::Arr(t.clips.iter().map(|c| opt_f(c.duration)).collect()),
            ])
        })
        .collect();
    let mut thumbs = vec![];
    for m in &p.menus {
        for b in &m.buttons {
            if let Some(th) = &b.thumb {
                thumbs.push(Json::Arr(vec![Json::str(&m.id), Json::str(&b.id), Json::Float(th.time)]));
            }
        }
    }
    Ok(obj(vec![
        ("result", r),
        ("asked", Json::Arr(asked.into_inner())),
        ("titles", Json::Arr(titles)),
        ("thumbs", Json::Arr(thumbs)),
    ]))
}

fn clips_keys(p: &Project, modes: &Json, cache: &Json) -> Result<Json> {
    let mode = modes_of(modes);
    let cache = cache.as_str();
    let mut out = vec![];
    for t in p.titles.iter().filter(|t| !t.clips.is_empty()) {
        let keys: Result<Vec<Json>> = t
            .clips
            .iter()
            .map(|c| Ok(clips::clip_key(c, clips::sig(&c.source.as_deref().map_or(Json::Null, Json::str))?)))
            .collect();
        let m = mode(&t.id);
        out.push(Json::Arr(vec![
            Json::Arr(keys?),
            Json::Obj(clips::picture_key(t)),
            caught(clips::preview_path(p, t, m.as_deref(), cache).map(Json::Str)),
        ]));
    }
    Ok(Json::Arr(out))
}

fn videots_case(p: &Project, answers: &Json) -> Result<Json> {
    let asked = std::cell::RefCell::new(vec![]);
    let mut probe = probe_of(answers, &asked);
    let still: Vec<Json> = p.menus.iter().map(|m| caught(videots::still_time(m, &mut probe))).collect();
    let d = videots::disc_of(p);
    let entries = |e: &[(String, i64)]| Json::Obj(e.iter().map(|(k, v)| (k.clone(), Json::Int(*v))).collect());
    let disc = obj(vec![
        (
            "titles",
            Json::Arr(d.titles.iter().map(|((a, b), n)| Json::Arr(vec![Json::Int(*a), Json::Int(*b), Json::Int(*n)])).collect()),
        ),
        ("vmgm", Json::Arr(vec![Json::Int(d.vmgm.0), entries(&d.vmgm.1)])),
        (
            "sets",
            Json::Arr(d.sets.iter().map(|(k, c, e)| Json::Arr(vec![Json::Int(*k), Json::Int(*c), entries(e)])).collect()),
        ),
    ]);
    drop(probe);
    Ok(obj(vec![
        ("most", obj(vec![("ok", Json::Int(videots::menu_buttons_most(p)))])),
        ("still", Json::Arr(still)),
        ("asked", Json::Arr(asked.into_inner())),
        ("disc_of", obj(vec![("ok", disc)])),
    ]))
}

fn titlebuttons_case(p: &Project, modes: &Json) -> Result<Json> {
    let mode = modes_of(modes);
    let mut out = vec![];
    let ints = |v: &[i64]| Json::Arr(v.iter().map(|x| Json::Int(*x)).collect());
    for t in &p.titles {
        if t.buttons.is_empty() {
            continue;
        }
        let fps = clips::title_fps(mode(&t.id).as_deref(), p);
        let stretches = caught(titlebuttons::stretches(t, fps).map(|v| {
            Json::Arr(
                v.into_iter()
                    .map(|(a, b, s)| {
                        Json::Arr(vec![Json::Float(a), opt_f(b), Json::Arr(s.iter().map(|x| x.id.clone()).collect())])
                    })
                    .collect(),
            )
        }));
        let colours = caught(titlebuttons::colours(t).map(|((h, s), (ch, cs))| {
            Json::Arr(vec![Json::Arr(vec![ints(&h), ints(&s)]), ints(&[ch, cs])])
        }));
        // (the vtskit crate's TitleButtons, as the Python driver prints
        // vtskit's; §415)
        let commands: Vec<Vec<u8>> = (0..t.buttons.len()).map(|k| vec![k as u8 + 1; 8]).collect();
        let num = |n: &vtskit::py::Num| match n {
            vtskit::py::Num::Int(i) => Json::Int(*i),
            vtskit::py::Num::Float(f) => Json::Float(*f),
        };
        let val = |v: &vtskit::py::Val| match v {
            vtskit::py::Val::Int(i) => Json::Int(*i),
            other => Json::Str(format!("{other:?}")),
        };
        let vts = caught(titlebuttons::vts_buttons(t, fps, &commands).map(|v| {
            Json::Arr(
                v.into_iter()
                    .map(|st| {
                        Json::Arr(vec![
                            num(&st.start),
                            st.end.as_ref().map_or(Json::Null, num),
                            Json::Arr(
                                st.buttons
                                    .into_iter()
                                    .map(|b| {
                                        let (x0, y0, x1, y1) = b.rect;
                                        Json::Arr(vec![
                                            ints(&[x0, y0, x1, y1]),
                                            Json::Str(b.command.iter().map(|c| format!("{c:02x}")).collect()),
                                            ints(&[b.up, b.down, b.left, b.right]),
                                            Json::Bool(b.auto),
                                        ])
                                    })
                                    .collect(),
                            ),
                            Json::Arr(st.highlight.iter().map(val).collect()),
                            Json::Arr(st.select.iter().map(val).collect()),
                            Json::Arr(vec![Json::Int(st.first_button), Json::Int(st.button_offset)]),
                        ])
                    })
                    .collect(),
            )
        }));
        out.push(obj(vec![("stretches", stretches), ("colours", colours), ("vts", vts)]));
    }
    Ok(Json::Arr(out))
}

/// _ffmpeg_recorder: encode.run_ffmpeg as the case makes it: the call
/// recorded, and its output (the last argument) written, unless it is to fail.
pub struct Recorder {
    pub calls: Vec<Json>,
    pub fail: Json,
}

impl Recorder {
    pub fn run(&mut self, args: &[String], duration: Json, log: Json, what: &str, kw: &[&str]) -> Result<()> {
        self.calls.push(Json::Arr(vec![strs(args), duration, log, Json::str(what), strs(kw)]));
        if let Json::Int(n) = self.fail {
            if self.calls.len() as i64 == n {
                return oncemore_core::errors::oncemore("ToolFailedError", format!("{what} failed"), vec![]);
            }
        }
        let last = args.last().cloned().unwrap_or_default();
        let d = oncemore_core::pypath::dirname(&last);
        pyos::makedirs(if d.is_empty() { "." } else { &d }, true)?;
        pyos::write(&last, b"VIDEO")
    }
}

struct LinkStub<'a> {
    rec: Recorder,
    disc: &'a oncemore_core::model::Disc,
}

impl linkfx::LinkHost for LinkStub<'_> {
    fn builder(&mut self, work: &str, _font: &str) -> Result<i64> {
        pyos::makedirs(work, true)?;
        Ok(linkfx::display_width(self.disc))
    }
    fn render_base(&mut self, work: &str, menu: &oncemore_core::model::Menu) -> Result<String> {
        let path = join(work, &format!("base-{}.png", menu.id));
        pyos::write(&path, menu.id.as_bytes())?;
        Ok(path)
    }
    fn run_ffmpeg(&mut self, args: &[String], duration: f64, log: &str, what: &str) -> Result<()> {
        self.rec.run(args, Json::Float(duration), Json::str(log), what, &[])
    }
}

fn linkfx_case(p: &Project, root: &str, fail: &Json) -> Result<Json> {
    let root = root.replace("{impl}", "rs");
    let _ = std::fs::remove_dir_all(&root);
    pyos::makedirs(&root, false)?;
    let mut host = LinkStub { rec: Recorder { calls: vec![], fail: fail.clone() }, disc: &p.disc };
    let mut out = vec![];
    for m in &p.menus {
        for b in &m.buttons {
            let target = caught(linkfx::target_menu(p, b).map(|x| x.map_or(Json::Null, |m| Json::str(&m.id))));
            let mut done = Json::Null;
            if b.transition_effect.truthy() || b.id.starts_with('p') {
                let logs = if host.rec.calls.len() % 2 == 1 { Some(join(&root, "logs")) } else { None };
                let out_path = join(&join(&root, "fx"), &format!("{}-{}.mkv", m.id, b.id));
                done = caught(
                    linkfx::render(p, m, b, &out_path, "font.ttf", logs.as_deref(), &mut host).map(Json::Str),
                );
            }
            out.push(Json::Arr(vec![Json::str(&m.id), Json::str(&b.id), target, done]));
        }
    }
    let files = listing(&root);
    Ok(pid_free(obj(vec![("buttons", Json::Arr(out)), ("calls", Json::Arr(host.rec.calls)), ("files", files)]), &root))
}

fn digest(b: &[u8]) -> Json {
    let mut h = oncemore_core::sha256::Sha256::new();
    h.update(b);
    Json::Arr(vec![Json::Int(b.len() as i64), Json::Str(h.hex())])
}

fn bdmenu_case(p: &Project, sizes: &Json) -> Result<Json> {
    let asked = std::cell::RefCell::new(vec![]);
    let mut probe = |path: &str| -> Result<Json> {
        asked.borrow_mut().push(Json::str(path));
        Ok(sizes.get(path).cloned().unwrap_or(Json::Obj(vec![])))
    };
    let menus: Vec<Json> = p
        .menus
        .iter()
        .map(|m| {
            obj(vec![
                ("still", obj(vec![("ok", Json::Bool(bdmenu::plays_still(m)))])),
                ("scaled", caught(bdmenu::scale_menu(m, &p.disc, &mut probe).map(|m| m.to_json()))),
            ])
        })
        .collect();
    let fm = caught(bdmenu::frame_map(&p.disc).map(|(kx, ox, ky)| Json::Arr(vec![Json::Float(kx), Json::Int(ox), Json::Float(ky)])));
    Ok(obj(vec![
        ("frame_map", fm),
        ("unsupported", strs(&bdmenu::unsupported(p))),
        ("menus", Json::Arr(menus)),
        ("asked", Json::Arr(asked.into_inner())),
    ]))
}

fn unhex(s: &str) -> Vec<u8> {
    crate::parity4::unhex(s)
}

fn bdmenu_pixels(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let look = unhex(string(&a(0))?);
    let (w, h) = (int(&a(1))?, int(&a(2))?);
    let pixels = unhex(string(&a(3))?);
    let rects: Vec<[i64; 4]> = a(4)
        .as_arr()
        .cloned()
        .unwrap_or_default()
        .iter()
        .map(|r| {
            let g = |i: usize| r.as_arr().and_then(|x| x.get(i)).map_or(0, |v| v.f() as i64);
            [g(0), g(1), g(2), g(3)]
        })
        .collect();
    let (hl, sel, home) = (a(5), a(6), a(7));
    let ints = |v: &[i64]| Json::Arr(v.iter().map(|x| Json::Int(*x)).collect());
    let states = caught(
        bdmenu::popup_states(string(&hl)?, string(&sel)?, &rects, w, &pixels, &look).map(|v| {
            Json::Arr(v.iter().map(|s| Json::Arr(s.iter().map(|x| digest(x)).collect())).collect())
        }),
    );
    let decorations = caught(Ok(Json::Arr(bdmenu::decorations(&look, &rects, w, h).iter().map(|d| ints(d)).collect())));
    // (the bdmvkit crate's igs.Button, as the Python driver prints
    // bdmvkit's; §415)
    let buttons = caught(bdmenu::decoration_buttons(&look, &rects, w, h, home.as_str().unwrap_or("")).map(|v| {
        Json::Arr(
            v.into_iter()
                .map(|b| {
                    let same = b.activated.as_ref() == Some(&b.selected) && b.normal.as_ref() == Some(&b.selected);
                    Json::Arr(vec![
                        Json::Str(b.id),
                        Json::Int(b.x),
                        Json::Int(b.y),
                        Json::Int(b.w),
                        Json::Int(b.h),
                        digest(&b.selected),
                        Json::Bool(same),
                        Json::Arr(b.commands.iter().map(|c| Json::Str(c.iter().map(|x| format!("{x:02x}")).collect())).collect()),
                        Json::Obj(b.nav.into_iter().map(|(d, t)| (d, Json::Str(t))).collect()),
                        Json::Bool(b.auto),
                    ])
                })
                .collect(),
        )
    }));
    let straight: Vec<Json> = (0..look.len().min(64))
        .step_by(4)
        .map(|i| caught(bdmenu::straight(&look[i..(i + 4).min(look.len())]).map(|v| ints(&v.iter().map(|x| *x as i64).collect::<Vec<_>>()))))
        .collect();
    let over: Vec<Json> = (0..(look.len() as i64 - 4).clamp(0, 64) as usize)
        .step_by(4)
        .map(|i| {
            let top: Vec<i64> = look[i..i + 4].iter().map(|x| *x as i64).collect();
            obj(vec![("ok", ints(&bdmenu::over(&top, &look[i + 4..i + 8])))])
        })
        .collect();
    Ok(obj(vec![
        ("states", states),
        ("decorations", decorations),
        ("buttons", buttons),
        ("straight", Json::Arr(straight)),
        ("over", Json::Arr(over)),
    ]))
}

/// project.build_project(data, path, check_files) under the case's facts,
/// a ProjectError raised
fn builder<'a>(project: Builder<'a>, facts: &'a Json) -> impl Fn(&Json, &str, bool) -> Result<Box<Project>> + 'a {
    move |data: &Json, path: &str, check: bool| {
        let mut f = facts.clone();
        if let Json::Obj(o) = &mut f {
            json::set(o, "path", Json::str(path));
            json::set(o, "check_files", Json::Bool(check));
            json::set(o, "slots", Json::Bool(false));
            json::set(o, "fmt", Json::Null);
        }
        match project(data, &f)? {
            Ok(p) => Ok(p),
            Err(e) => convertmenu::refused(&e),
        }
    }
}

struct PsdStub {
    ran: Vec<Json>,
    work: Vec<String>,
}

impl psdmenu::PsdHost for PsdStub {
    fn require(&mut self) -> Result<()> {
        Ok(())
    }
    fn find(&mut self, name: &str) -> String {
        name.to_string()
    }
    fn run(&mut self, cmd: Vec<String>, _log: &str, what: &str, timeout: i64) -> Result<()> {
        let last = cmd.last().cloned().unwrap_or_default();
        self.ran.push(Json::Arr(vec![strs(&cmd), Json::str(what), Json::Int(timeout)]));
        pyos::write(&last, b"PNG")
    }
    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        let d = pyos::mkdtemp(prefix)?;
        self.work.push(d.clone());
        Ok(d)
    }
}

fn psd_import(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let root = string(&a(3))?.replace("{impl}", "rs");
    let _ = std::fs::remove_dir_all(&root);
    pyos::makedirs(&root, false)?;
    let path = string(&a(0))?.replace("{root}", &root);
    let mut host = PsdStub { ran: vec![], work: vec![] };
    let r = caught(
        psdmenu::import_psd(&path, &a(1), string(&a(2))?, &join(&root, "menus"), &join(&root, string(&a(4))?), &mut host)
            .map(|(m, n)| Json::Arr(vec![m, Json::Arr(n)])),
    );
    let mut written: Vec<(String, Json)> = vec![];
    for full in pyos::walk_files(&root) {
        let data = std::fs::read(&full).unwrap_or_default();
        written.push((oncemore_core::pypath::relpath(&full, &root), digest(&data)));
    }
    written.sort_by(|x, y| x.0.cmp(&y.0));
    let left: Vec<Json> = host.work.iter().map(|w| Json::Bool(pyos::exists(w))).collect();
    let mut text = json::dumps(&obj(vec![
        ("result", r),
        ("ran", Json::Arr(host.ran)),
        ("written", Json::Obj(written)),
        ("work_left", Json::Arr(left)),
    ]));
    for w in &host.work {
        let q = json::dumps(&Json::str(w));
        text = text.replace(&q[1..q.len() - 1], "{work}");
    }
    Ok(pid_free(json::parse(&text)?, &root))
}

fn psd_parts(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let mut used: Vec<String> = a(2).as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect();
    let names: Vec<String> = a(1).as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect();
    let (data, pages) = (a(3), a(4).truthy());
    let mut slugs = vec![];
    for n in &names {
        let s = psdmenu::slug(n, &mut used);
        let mut sorted = used.clone();
        sorted.sort();
        slugs.push(Json::Arr(vec![Json::Str(s), strs(&sorted)]));
    }
    let opt_s = |x: Option<String>| x.map_or(Json::Null, Json::Str);
    let guess: Vec<Json> = names
        .iter()
        .map(|n| caught(psdmenu::guess_action(n, &data, pages).map(|(x, y)| Json::Arr(vec![opt_s(x), opt_s(y)]))))
        .collect();
    let mut out = vec![("slugs", Json::Arr(slugs)), ("guess", Json::Arr(guess))];
    if let Json::Str(src) = a(0) {
        let doc = match oncemore_core::psd::read_bytes(&unhex(&src)) {
            Ok(d) => d,
            Err(e) if e.kind == "PsdError" => {
                out.push(("doc", Json::Str(e.message.split('\0').next().unwrap_or("").to_string())));
                return Ok(obj(out));
            }
            Err(e) => return Err(e),
        };
        let layers = doc.walk();
        out.push((
            "opacity",
            Json::Arr(layers.iter().map(|&i| Json::Float(oncemore_core::py::round_to(psdmenu::opacity(&doc, i), 12))).collect()),
        ));
        let boxes: Vec<psdmenu::Box4> = layers
            .iter()
            .filter(|&&i| !doc.records[i].is_group() && !doc.records[i].is_empty())
            .map(|&i| psdmenu::bounds(&doc, i))
            .collect();
        let bx = psdmenu::union(&boxes);
        let ints = |v: &[i64]| Json::Arr(v.iter().map(|x| Json::Int(*x)).collect());
        out.push(("union", bx.map_or(Json::Null, |b| ints(&b))));
        let cl = psdmenu::clip(bx, doc.width, doc.height);
        out.push(("clip", cl.map_or(Json::Null, |b| ints(&b))));
        if let Some(c) = cl {
            out.push((
                "alpha",
                caught(psdmenu::alpha_union(&doc, &layers, c).map(|(w, h, b)| Json::Arr(vec![Json::Int(w), Json::Int(h), digest(&b)]))),
            ));
        }
    }
    Ok(obj(out))
}

// -- slideshow ---------------------------------------------------------------

/// The Python module's file, whose text is in the render's cache name
fn show_code() -> Result<String> {
    slideshow::code(&format!("{}/../oncemore/slideshow.py", env!("CARGO_MANIFEST_DIR")))
}

/// _disc(standard, aspect): a disc of the defaults
fn plain_disc(standard: &str, aspect: &str) -> oncemore_core::model::Disc {
    oncemore_core::model::Disc {
        label: "X".into(),
        standard: standard.into(),
        aspect: aspect.into(),
        target: Json::str("DVD5"),
        first_play: None,
        name: None,
        written: None,
        font: None,
        video_bitrate: Json::Null,
        subtitle_style: Json::Null,
        title_key: None,
        rom_files: vec![],
        bluray_target: Json::str("BD25"),
        bluray_video: Json::str("1080"),
        bluray_quality: Json::Int(19),
        bluray_hardware: false,
        bluray_end_black: Json::Int(8),
        bluray_fit: false,
        web_height: Json::Int(720),
        web_quality: Json::Int(21),
        web_audio_bitrate: Json::Int(160000),
        subtitles_off: false,
        format: Json::str("dvd"),
        layer_break: None,
        thumbnail_offset: 1.0,
        output_folder: Json::Null,
        burn_speed: Json::Null,
        hd: None,
        avchd_video: "usual".into(),
        uhd: None,
    }
}

fn graph_json(r: (Vec<String>, String, bool)) -> Json {
    Json::Arr(vec![strs(&r.0), Json::Str(r.1), Json::Bool(r.2)])
}

fn compensated(v: &Json) -> bool {
    v.as_str() != Some("plain")
}

fn show_case(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let comp = compensated(&a(8));
    let mut show = slideshow::Show::from_json(&a(0));
    let disc = plain_disc(string(&a(1))?, string(&a(2))?);
    let ks: Vec<i64> = a(3).as_arr().cloned().unwrap_or_default().iter().map(int).collect::<Result<_>>()?;
    let frames = a(4).as_arr().cloned().unwrap_or_default();
    let mut zoom = vec![];
    for k in &ks {
        for n in &frames {
            zoom.push(caught(show.zoom(*k, n).map(Json::Str)));
        }
    }
    let part = match a(5) {
        Json::Arr(p) => Some((int(&p[0])? as usize, int(&p[1])? as usize)),
        _ => None,
    };
    let first = int(&a(6))? as usize;
    let mut out = vec![
        ("music", caught(show.music().map(Json::Arr))),
        ("duration", caught(show.duration(comp))),
        ("pan_zoom_of", Json::Arr(ks.iter().map(|k| caught(show.pan_zoom_of(*k))).collect())),
        ("zoom", Json::Arr(zoom)),
        ("starts", caught(show.starts().map(|v| Json::Arr(v.into_iter().map(Json::Float).collect())))),
        ("changes", caught(Ok(Json::Arr(show.changes())))),
        ("fades", caught(Ok(Json::Arr(show.fades())))),
        ("fade", caught(show.fade())),
        ("canvas", {
            let (w, h) = slideshow::canvas(&disc);
            caught(Ok(Json::Arr(vec![Json::Int(w), Json::Int(h)])))
        }),
        ("hex", caught(slideshow::hex(&show.background_color).map(Json::Str))),
        ("graph", caught(slideshow::graph(&show, &disc, None, comp).map(graph_json))),
        ("part", match part {
            Some(p) => caught(slideshow::graph(&show, &disc, Some(p), comp).map(graph_json)),
            None => Json::Null,
        }),
        ("music_graph", caught(slideshow::music_graph(&show, first, comp).map(|(x, y)| Json::Arr(vec![strs(&x), strs(&y)])))),
        ("overrun", caught(slideshow::overrun(&show, comp))),
    ];
    let r = caught(slideshow::fit_to(&mut show, &a(7), comp).map(|_| Json::Null));
    out.push(("fit_to", r));
    out.push(("after", Json::Arr(show.slides.iter().map(|s| s.duration.clone()).collect())));
    Ok(obj(out))
}

fn show_path(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let root = string(&a(4))?.replace("{impl}", "rs");
    write_files(&root, &a(5))?;
    let mut show = slideshow::Show::from_json(&a(0));
    for s in show.slides.iter_mut() {
        if let Json::Str(x) = &s.image {
            s.image = Json::Str(x.replace("{root}", &root));
        }
    }
    show.audio = match &show.audio {
        Json::Str(x) => Json::Str(x.replace("{root}", &root)),
        Json::Arr(v) => Json::Arr(
            v.iter().map(|x| match x {
                Json::Str(t) => Json::Str(t.replace("{root}", &root)),
                o => o.clone(),
            })
            .collect(),
        ),
        o => o.clone(),
    };
    let cache = string(&a(6))?.replace("{root}", &root);
    let base = string(&a(3))?.replace("{root}", &root);
    let disc = plain_disc(string(&a(1))?, string(&a(2))?);
    let code = show_code()?;
    let r = caught(slideshow::output_path(&base, &show, &disc, Some(&cache), &code).map(Json::Str));
    Ok(pid_free(r, &root))
}

struct ShowHost {
    rec: Recorder,
}

impl slideshow::SlideHost for ShowHost {
    fn run_ffmpeg(&mut self, args: &[String], duration: Json, log: &str, what: &str, _on_progress: slideshow::OnProgress) -> Result<()> {
        self.rec.run(args, duration, Json::str(log), what, &[])
    }
}

struct ShowSteps(Vec<Json>);

impl slideshow::SlideReporter for ShowSteps {
    fn step(&mut self, step: &str, message: &str, item: &str) {
        self.0.push(Json::Arr(vec![strs(&[step, message]), obj(vec![("item", Json::str(item))])]));
    }
    fn progress(&mut self, _step: &str, _fraction: f64, _item: &str) {}
}

fn show_render(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let root = string(&a(3))?.replace("{impl}", "rs");
    let _ = std::fs::remove_dir_all(&root);
    pyos::makedirs(&root, false)?;
    let show = slideshow::Show::from_json(&a(0));
    let disc = plain_disc(string(&a(1))?, string(&a(2))?);
    let mut host = ShowHost { rec: Recorder { calls: vec![], fail: a(4) } };
    let mut steps = ShowSteps(vec![]);
    let out = join(&join(&root, "cache"), "show.mkv");
    let log = join(&root, "log");
    let comp = compensated(&a(6));
    let r = if a(5).truthy() {
        caught((|| {
            let mut v = vec![];
            for _ in 0..2 {
                let done = slideshow::ensure("t1", &out, &show, &disc, &log, comp, &mut host, Some(&mut steps))?;
                v.push(Json::Bool(done));
            }
            Ok(Json::Arr(v))
        })())
    } else {
        caught(slideshow::render(&show, &disc, &out, &log, comp, &mut host, None).map(Json::Str))
    };
    Ok(pid_free(
        obj(vec![
            ("result", r),
            ("calls", Json::Arr(host.rec.calls)),
            ("steps", Json::Arr(steps.0)),
            ("files", listing(&root)),
        ]),
        &root,
    ))
}

fn show_apply(p: &mut Project, facts: &Json, answers: &Json) -> Result<Json> {
    let comp = compensated(&facts.get("float_sum").cloned().unwrap_or(Json::Null));
    let code = show_code()?;
    let asked = std::cell::RefCell::new(vec![]);
    let mut probe = probe_of(answers, &asked);
    let disc = p.disc.clone();
    let mut out = vec![];
    for t in p.titles.iter_mut() {
        if t.slideshow.is_none() {
            continue;
        }
        let r = caught(slideshow::apply(t, &disc, &mut probe, comp, &code).map(|_| Json::Null));
        let m = t.slideshow.as_ref().unwrap();
        let opt = |x: &Option<String>| x.as_deref().map_or(Json::Null, Json::str);
        out.push(Json::Arr(vec![
            r,
            opt(&t.source),
            Json::Arr(t.audio_tracks.iter().map(|a| opt(&a.source)).collect()),
            Json::Arr(t.chapters.iter().map(|c| Json::Float(*c)).collect()),
            Json::Arr(t.chapter_names.clone()),
            Json::Arr(t.chapter_posters.iter().map(|c| c.map_or(Json::Null, Json::Float)).collect()),
            Json::Arr(m.slides.iter().map(|s| Json::Float(s.duration)).collect()),
            m.music_length.clone(),
        ]));
    }
    drop(probe);
    Ok(obj(vec![("titles", Json::Arr(out)), ("asked", Json::Arr(asked.into_inner()))]))
}

// -- printables ---------------------------------------------------------------

struct PrintStub {
    files: Vec<String>,
    every: bool,
    font: Json,
    fail: Json,
    ran: Vec<Json>,
    work: Vec<String>,
}

impl printables::PrintHost for PrintStub {
    fn find(&mut self, name: &str) -> String {
        name.to_string()
    }
    fn require(&mut self) -> Result<()> {
        Ok(())
    }
    fn find_font(&mut self, _explicit: Option<&str>, _text: &str) -> Result<String> {
        Ok(self.font.to_str())
    }
    fn isfile(&self, path: &str) -> bool {
        self.every || self.files.iter().any(|f| f == path)
    }
    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        let base = std::env::temp_dir().to_string_lossy().into_owned();
        let mut seed = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_nanos() as u64)
            ^ (std::process::id() as u64) << 32;
        for _ in 0..100 {
            seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            let name: String = (0..8)
                .map(|i| b"abcdefghijklmnopqrstuvwxyz0123456789_"[((seed >> (i * 6)) % 37) as usize] as char)
                .collect();
            let d = join(&base, &format!("{prefix}{name}"));
            if std::fs::create_dir(&d).is_ok() {
                self.work.push(d.clone());
                return Ok(d);
            }
        }
        raise("FileExistsError", "No usable temporary directory name found")
    }
    fn run(&mut self, cmd: &[String], cwd: Option<&str>, what: &str) -> Result<()> {
        let mut texts = vec![];
        if let Some(cwd) = cwd {
            let joined = cmd.join(" ");
            let mut rest = joined.as_str();
            while let Some(i) = rest.find("textfile=t") {
                let after = &rest[i + "textfile=t".len()..];
                let digits: String = after.chars().take_while(|c| c.is_ascii_digit()).collect();
                if !digits.is_empty() && after[digits.len()..].starts_with(".txt") {
                    let n = format!("t{digits}.txt");
                    let text = std::fs::read_to_string(join(cwd, &n)).unwrap_or_default();
                    texts.push(Json::Arr(vec![Json::Str(n), Json::Str(text)]));
                    rest = &after[digits.len() + 4..];
                } else {
                    rest = after;
                }
            }
        }
        self.ran.push(Json::Arr(vec![strs(cmd), Json::str(what), Json::Arr(texts)]));
        if let Json::Int(n) = self.fail {
            if self.ran.len() as i64 == n {
                return oncemore_core::errors::oncemore("ToolFailedError", format!("{what} failed"), vec![]);
            }
        }
        let last = cmd.last().cloned().unwrap_or_default();
        let path = join(cwd.unwrap_or(""), &last);
        pyos::write(&path, format!("JPEG {}", oncemore_core::pypath::basename(&last)).as_bytes())
    }
}

fn print_make(p: &Project, facts: &Json, args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let root = string(&a(2))?.replace("{impl}", "rs");
    let _ = std::fs::remove_dir_all(&root);
    let exports = join(&root, "exports");
    pyos::makedirs(&exports, false)?;
    let font = match a(6) {
        Json::Str(f) => Json::Str(f.replace("{root}", &root)),
        o => o,
    };
    let files: Vec<String> = facts.get("files").and_then(Json::as_arr).map_or(vec![], |x| {
        x.iter().filter_map(|v| v.as_str().map(String::from)).collect()
    });
    let mut host = PrintStub {
        files,
        every: facts.get("every_file").is_some_and(Json::truthy),
        font,
        fail: a(7),
        ran: vec![],
        work: vec![],
    };
    let parts: Vec<String> = a(3).as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect();
    let case = a(4);
    let r = caught(
        printables::make(p, &exports, &parts, case.as_str(), string(&a(5))?, &mut host)
            .map(|v| Json::Obj(v.into_iter().map(|(k, x)| (k, Json::Str(x))).collect())),
    );
    let mut names: Vec<String> = std::fs::read_dir(&exports)
        .map(|d| d.filter_map(|e| e.ok()).map(|e| e.file_name().to_string_lossy().into_owned()).collect())
        .unwrap_or_default();
    names.sort();
    let pdfs = Json::Obj(
        names
            .iter()
            .map(|n| (n.clone(), digest(&std::fs::read(join(&exports, n)).unwrap_or_default())))
            .collect(),
    );
    // (asked after make, of the computer's own files, as the Python driver does)
    let (pic, video, colour) = printables::background_of(p, &|x: &str| pyos::isfile(x));
    let opt = |x: Option<String>| x.map_or(Json::Null, Json::Str);
    let out = obj(vec![
        ("result", r),
        ("ran", Json::Arr(host.ran.clone())),
        ("pdfs", pdfs),
        ("work_left", Json::Arr(host.work.iter().map(|w| Json::Bool(pyos::exists(w))).collect())),
        ("programme", caught_list(printables::programme(p))?),
        ("title", Json::Str(printables::disc_title(p))),
        ("background", Json::Arr(vec![opt(pic), opt(video), colour])),
    ]);
    let mut text = json::dumps(&out);
    for w in &host.work {
        let q = json::dumps(&Json::str(w));
        text = text.replace(&q[1..q.len() - 1], "{work}");
    }
    Ok(pid_free(json::parse(&text).unwrap_or(Json::Null), &root))
}

fn caught_list(r: Result<Vec<(String, i64)>>) -> Result<Json> {
    Ok(Json::Arr(r?.into_iter().map(|(s, l)| Json::Arr(vec![Json::Str(s), Json::Int(l)])).collect()))
}

fn print_pdf(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let root = string(&a(0))?.replace("{impl}", "rs");
    let _ = std::fs::remove_dir_all(&root);
    pyos::makedirs(&root, false)?;
    let mut paths = vec![];
    for (i, im) in a(2).as_arr().cloned().unwrap_or_default().iter().enumerate() {
        let x = im.as_arr().cloned().unwrap_or_default();
        let path = join(&root, &format!("im{i}.jpg"));
        pyos::write(&path, &unhex(string(&x[0])?))?;
        paths.push((path, int(&x[1])?, int(&x[2])?));
    }
    let size = a(1).as_arr().cloned().unwrap_or_default();
    let out = join(&root, "out.pdf");
    let r = caught(printables::write_pdf(&out, (num(&size[0])?, num(&size[1])?), &paths, string(&a(3))?).map(|_| Json::Null));
    let pdf = match std::fs::read(&out) {
        Ok(b) => Json::Str(b.iter().map(|x| format!("{x:02x}")).collect()),
        Err(_) => Json::Null,
    };
    Ok(obj(vec![("result", r), ("pdf", pdf)]))
}

fn print_small(args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    let (mm, pts, secs) = (a(0).as_arr().cloned().unwrap_or_default(), a(1).as_arr().cloned().unwrap_or_default(), a(2).as_arr().cloned().unwrap_or_default());
    let mut pxs = vec![];
    for x in &mm {
        pxs.push(Json::Int(printables::px(num(x)?)?));
    }
    let circles = mm
        .iter()
        .zip(&pts)
        .zip(&secs)
        .map(|((x, y), z)| Ok(Json::Str(printables::circle(num(x)?, num(y)?, num(z)?))))
        .collect::<Result<Vec<_>>>()?;
    Ok(Json::Arr(vec![
        Json::Arr(pxs),
        Json::Arr(pts.iter().map(|x| Ok(Json::Float(printables::pt_px(num(x)?)))).collect::<Result<_>>()?),
        Json::Arr(secs.iter().map(|s| caught(printables::clock(s).map(Json::Str))).collect()),
        Json::Arr(circles),
    ]))
}
