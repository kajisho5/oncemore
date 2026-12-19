//! The parity driver of build.py's DVD side (DECISIONS §423): `dvdbuild.run`
//! runs a case's operations (inspect, build, build_iso, transcode,
//! encode_status, script_issues) on a project built from its data, in a
//! folder copied from the case's world, through oncemore_core::buildflow.
//!
//! What the build asks of the modules not ported yet and of the programs
//! (`Env::call`) is answered from the case, in order for each name, and
//! recorded; tests/rust_parity_cli8f.py patches the same functions in the
//! Python and records them the same way. An answer is {"ok": value} or
//! {"raise": [class, message, extra]}, after "files" ([[dest, src]], each
//! copied) and "trees" (folders copied); "{arg:KEY}" in it is the call's
//! argument KEY. The output: each operation's result, every call and
//! report in order, the titles as the build left them, and the files.

use std::fs;

use oncemore_core::buildflow::{self, Build, Env};
use oncemore_core::captions::{self, Dvdcc};
use oncemore_core::discimage::{self, Udf};
use oncemore_core::errors::{oncemore, raise, PyErr, Result};
use oncemore_core::json::Json;
use oncemore_core::json;
use oncemore_core::model::Project;
use oncemore_core::splitdisc;
use oncemore_core::pypath::{dirname, join};

use crate::parity6::Builder;

fn s(x: &str) -> Json {
    Json::str(x)
}

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn g<'a>(v: &'a Json, k: &str) -> &'a Json {
    v.get(k).unwrap_or(&Json::Null)
}

const ONCEMORE: [&str; 5] = ["OncemoreError", "ProjectError", "MissingToolsError", "ToolFailedError", "Cancelled"];

/// An operation's result as the Python driver prints it: {"ok"}, {"error":
/// the oncemore error's parts}, or {"raise", "message"}.
pub fn outcome(r: Result<Json>) -> Json {
    match r {
        Ok(v) => obj(vec![("ok", v)]),
        Err(e) if ONCEMORE.contains(&e.kind.as_str()) => {
            let (message, extra) = buildflow::parts(&e);
            let or = |k: &str, d: Json| match g(&extra, k) {
                v if v.truthy() => v.clone(),
                _ => d,
            };
            obj(vec![(
                "error",
                obj(vec![
                    ("class", s(&e.kind)),
                    ("message", Json::Str(message)),
                    ("hint", g(&extra, "hint").clone()),
                    ("code", g(&extra, "code").clone()),
                    ("params", or("params", Json::Obj(vec![]))),
                    ("details", or("details", Json::Obj(vec![]))),
                    ("issues", if e.kind == "ProjectError" { or("issues", Json::Arr(vec![])) } else { Json::Null }),
                ]),
            )])
        }
        Err(e) => obj(vec![("raise", s(&e.kind)), ("message", Json::str(e.message.split('\0').next().unwrap_or("")))]),
    }
}

/// "{arg:KEY}" in an answer's strings: the call's argument KEY
fn fill(v: &Json, args: &Json) -> Json {
    match v {
        Json::Str(x) if x.contains("{arg:") => {
            let mut out = x.clone();
            if let Json::Obj(items) = args {
                for (k, a) in items {
                    out = out.replace(&format!("{{arg:{k}}}"), &a.to_str());
                }
            }
            Json::Str(out)
        }
        Json::Arr(a) => Json::Arr(a.iter().map(|x| fill(x, args)).collect()),
        Json::Obj(o) => Json::Obj(o.iter().map(|(k, x)| (k.clone(), fill(x, args))).collect()),
        other => other.clone(),
    }
}

fn io<T>(r: std::io::Result<T>, path: &str) -> Result<T> {
    r.or_else(|e| oncemore_core::lpcmfix::os_error(e, path))
}

/// shutil.copytree / copy2: the files' times kept
fn copy_tree(src: &str, dst: &str) -> Result<()> {
    io(fs::create_dir_all(dst), dst)?;
    let mut names: Vec<String> =
        io(fs::read_dir(src), src)?.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    names.sort();
    for n in names {
        let (a, b) = (join(src, &n), join(dst, &n));
        if fs::metadata(&a).is_ok_and(|m| m.is_dir()) {
            copy_tree(&a, &b)?;
        } else {
            copy_file(&a, &b)?;
        }
    }
    Ok(())
}

fn copy_file(a: &str, b: &str) -> Result<()> {
    let parent = dirname(b);
    if !parent.is_empty() {
        io(fs::create_dir_all(&parent), &parent)?;
    }
    io(fs::copy(a, b), a)?;
    let m = io(fs::metadata(a), a)?;
    if let (Ok(t), Ok(f)) = (m.modified(), fs::File::options().write(true).open(b)) {
        let _ = f.set_modified(t);
    }
    Ok(())
}

/// Every folder and file under root, sorted: [path, None] and [path, size,
/// sha256] (an image's bytes hold the time it was made: its size alone).
pub fn listing(root: &str) -> Json {
    fn walk(root: &str, rel: &str, out: &mut Vec<(String, Json)>) {
        let here = if rel.is_empty() { root.to_string() } else { join(root, rel) };
        let Ok(rd) = fs::read_dir(&here) else { return };
        for e in rd.flatten() {
            let n = e.file_name().to_string_lossy().into_owned();
            let r = if rel.is_empty() { n.clone() } else { format!("{rel}/{n}") };
            let p = join(root, &r);
            if fs::metadata(&p).is_ok_and(|m| m.is_dir()) {
                out.push((r.clone(), Json::Arr(vec![s(&r), Json::Null])));
                walk(root, &r, out);
            } else {
                // (an image is only measured: its size from the folder entry)
                let (size, digest) = if r.ends_with(".iso") {
                    (fs::metadata(&p).map(|m| m.len()).unwrap_or(0), Json::Null)
                } else {
                    match oncemore_core::sha256::file_size_hex(&p) {
                        Ok((n, hex)) => (n, Json::Str(hex)),
                        Err(_) => (0, Json::Str(oncemore_core::sha256::hex_of(b""))),
                    }
                };
                out.push((r.clone(), Json::Arr(vec![s(&r), Json::Int(size as i64), digest])));
            }
        }
    }
    let mut out = vec![];
    walk(root, "", &mut out);
    out.sort_by(|a, b| a.0.cmp(&b.0));
    Json::Arr(out.into_iter().map(|(_, v)| v).collect())
}

struct CaseEnv {
    queues: Vec<(String, Vec<Json>)>,
    defaults: Vec<(String, Json)>,
    calls: Vec<Json>,
    run: String,
    code: String,
    slide: String,
    limit: (Json, Json),
    free: Option<i64>,
    py311: bool,
    temps: usize,
    dvdcc: captions::Crate,
    udf: discimage::Crate,
}

impl CaseEnv {
    /// the next answer for `name`; else the default for "name|path" (a
    /// call with a path), else the default for the name
    fn answer(&mut self, name: &str, args: &Json) -> Json {
        if let Some((_, q)) = self.queues.iter_mut().find(|(k, _)| k == name) {
            if !q.is_empty() {
                return q.remove(0);
            }
        }
        if let Some(p) = args.get("path").and_then(Json::as_str) {
            let by = format!("{name}|{p}");
            if let Some((_, v)) = self.defaults.iter().find(|(k, _)| *k == by) {
                return v.clone();
            }
        }
        self.defaults.iter().find(|(k, _)| k == name).map_or(Json::Null, |(_, v)| v.clone())
    }
}

/// An answer's error: the oncemore classes with what they carry.
pub fn answer_error(r: &Json) -> PyErr {
    let a = r.as_arr().cloned().unwrap_or_default();
    let class = a.first().map(Json::to_str).unwrap_or_default();
    let message = a.get(1).map(Json::to_str).unwrap_or_default();
    let extra = a.get(2).cloned().unwrap_or(Json::Obj(vec![]));
    if ONCEMORE.contains(&class.as_str()) {
        let pairs: Vec<(String, Json)> = match extra {
            Json::Obj(o) => o,
            _ => vec![],
        };
        let e: Result<()> = oncemore(&class, message, pairs.iter().map(|(k, v)| (k.as_str(), v.clone())).collect());
        return e.unwrap_err();
    }
    let e: Result<()> = raise(&class, message);
    e.unwrap_err()
}

impl Env for CaseEnv {
    fn call(&mut self, name: &str, args: Json) -> Result<Json> {
        self.calls.push(Json::Arr(vec![s(name), args.clone()]));
        let a = fill(&self.answer(name, &args), &args);
        for (key, tree) in [("files", false), ("trees", true)] {
            for pair in g(&a, key).as_arr().cloned().unwrap_or_default() {
                let p = pair.as_arr().cloned().unwrap_or_default();
                let (dst, src) = (p[0].to_str(), p[1].to_str());
                if tree {
                    copy_tree(&src, &dst)?;
                } else {
                    copy_file(&src, &dst)?;
                }
            }
        }
        if let Some(r) = a.get("raise") {
            return Err(answer_error(r));
        }
        Ok(g(&a, "ok").clone())
    }
    fn report(&mut self, what: &str, args: Vec<Json>) {
        let mut v = vec![Json::Str(format!("rep.{what}"))];
        v.extend(args);
        self.calls.push(Json::Arr(v));
    }
    fn code_signature(&mut self) -> String {
        self.code.clone()
    }
    fn slideshow_code(&mut self) -> String {
        self.slide.clone()
    }
    fn cache_dir(&mut self, base: &str) -> String {
        join(base, ".oncemore-cache")
    }
    fn cache_limit(&mut self) -> (Json, Json) {
        self.limit.clone()
    }
    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        self.temps += 1;
        let d = join(&join(&self.run, "tmp"), &format!("{prefix}{}", self.temps));
        io(fs::create_dir_all(&d), &d)?;
        Ok(d)
    }
    fn gettempdir(&mut self) -> String {
        join(&self.run, "tmp")
    }
    fn ids(&self) -> (i64, i64) {
        (std::process::id() as i64, 1)
    }
    fn free_space(&mut self, _path: &str) -> Option<i64> {
        self.free
    }
    fn udf(&self) -> &dyn Udf {
        &self.udf
    }
    fn dvdcc(&mut self) -> &mut dyn Dvdcc {
        &mut self.dvdcc
    }
    fn py311(&self) -> bool {
        self.py311
    }
}

fn opt_s(v: &Json) -> Option<String> {
    v.as_str().map(String::from)
}

fn b(v: &Json, k: &str, d: bool) -> bool {
    v.get(k).map_or(d, Json::truthy)
}

fn op(build: &mut Build, p: &mut Project, o: &Json) -> Result<Json> {
    match g(o, "op").as_str().unwrap_or("") {
        "inspect" => {
            let cap = g(o, "capacity");
            let (infos, plan) = build.inspect(
                p,
                b(o, "prepare", true),
                b(o, "bd", false),
                b(o, "web", false),
                b(o, "avchd", false),
                if cap.truthy() { Some(cap.f()) } else { None },
            )?;
            let mut d = plan.d.clone();
            if let Json::Obj(items) = &mut d {
                items.push(("probes".into(), Json::Arr(plan.probes.iter().map(|(k, v)| Json::Arr(vec![s(k), v.clone()])).collect())));
                items.push((
                    "cues".into(),
                    Json::Arr(
                        plan.cues.iter().map(|((t, j), c)| Json::Arr(vec![s(t), Json::Int(*j as i64), Json::Arr(c.clone())])).collect(),
                    ),
                ));
            }
            Ok(Json::Arr(vec![Json::Obj(infos), d]))
        }
        "build" => build.build(
            p,
            &g(o, "out_dir").to_str(),
            b(o, "fast", false),
            b(o, "keep_work", false),
            opt_s(g(o, "work")).as_deref(),
            b(o, "cache", true),
            opt_s(g(o, "image_dir")).as_deref(),
        ),
        "build_iso" => build.build_iso(
            p,
            &g(o, "out_iso").to_str(),
            b(o, "fast", false),
            b(o, "keep_work", false),
            g(o, "iso_tool").as_str().unwrap_or("auto"),
            opt_s(g(o, "build_dir")).as_deref(),
            b(o, "cache", true),
        ),
        "transcode" => {
            let ids: Option<Vec<String>> = g(o, "title_ids").as_arr().map(|a| a.iter().map(Json::to_str).collect());
            build.transcode(p, ids.as_deref(), b(o, "fast", false))
        }
        "encode_status" => build.encode_status(p, b(o, "fast", false)),
        // (step 9b, §429: the Blu-ray build, AVCHD, the Blu-ray image, split-disc)
        "build_bluray" => build.build_bluray(
            p,
            &g(o, "out_dir").to_str(),
            b(o, "fast", false),
            b(o, "keep_work", false),
            opt_s(g(o, "work")).as_deref(),
            b(o, "cache", true),
            opt_s(g(o, "image_dir")).as_deref(),
            b(o, "avchd", false),
        ),
        "build_avchd" => build.build_avchd(p, &g(o, "out_dir").to_str(), b(o, "fast", false), b(o, "keep_work", false), b(o, "cache", true)),
        "build_bluray_iso" => build.build_bluray_iso(
            p,
            &g(o, "out_iso").to_str(),
            b(o, "fast", false),
            b(o, "keep_work", false),
            opt_s(g(o, "build_dir")).as_deref(),
            b(o, "cache", true),
        ),
        "split" => {
            let path = g(o, "path").to_str();
            let text = json::dumps_with(g(o, "data"), true, false);
            fs::write(&path, text).or_else(|e| oncemore_core::lpcmfix::os_error(e, &path))?;
            let Some(schema) = SCHEMA.with(|c| c.borrow().clone()) else { return raise("SpecError", "no schema") };
            let compensated = !build.env.py311();
            let v313 = b(o, "v313", true);
            let inspect = buildflow::FlowInspect { build: std::cell::RefCell::new(build) };
            let sp = splitdisc::Split { host: &crate::parity5::RealFiles, inspect: &inspect, schema: &schema, compensated, v313 };
            splitdisc::split(&sp, &path, opt_s(g(o, "into")).as_deref(), g(o, "texts"), b(o, "force", false))
        }
        "script_issues" => Ok(Json::Arr(build.script_issues(p, b(o, "bd", false))?)),
        other => raise("SpecError", format!("no operation {other}")),
    }
}

fn run(spec: &Json, project: Builder) -> Result<Json> {
    let run = g(spec, "run").to_str();
    let _ = fs::remove_dir_all(&run);
    copy_tree(&g(spec, "world").to_str(), &run)?;
    let p = match project(g(spec, "data"), g(spec, "facts"))? {
        Ok(p) => p,
        Err(e) => return Ok(obj(vec![("project", e)])),
    };
    let mut p = *p;
    let env_ = g(spec, "env");
    let lim = g(env_, "limit").as_arr().cloned().unwrap_or_default();
    let mut env = CaseEnv {
        queues: match g(spec, "answers") {
            Json::Obj(o) => o.iter().map(|(k, v)| (k.clone(), v.as_arr().cloned().unwrap_or_default())).collect(),
            _ => vec![],
        },
        defaults: match g(spec, "defaults") {
            Json::Obj(o) => o.clone(),
            _ => vec![],
        },
        calls: vec![],
        run: run.clone(),
        code: g(env_, "code").to_str(),
        slide: g(env_, "slide").to_str(),
        limit: (lim.first().cloned().unwrap_or(Json::Null), lim.get(1).cloned().unwrap_or(Json::Int(0))),
        free: match g(env_, "free") { Json::Int(i) => Some(*i), _ => None },
        py311: b(env_, "py311", false),
        temps: 0,
        dvdcc: captions::Crate::default(),
        udf: discimage::Crate,
    };
    let mut results = vec![];
    {
        let mut build = Build::new(&mut env);
        for o in g(spec, "ops").as_arr().cloned().unwrap_or_default() {
            results.push(outcome(op(&mut build, &mut p, &o)));
        }
    }
    let out = obj(vec![
        ("results", Json::Arr(results)),
        ("calls", Json::Arr(env.calls)),
        ("titles", Json::Arr(p.titles.iter().map(buildflow::title_state).collect())),
        ("files", listing(&run)),
    ]);
    let _ = fs::remove_dir_all(&run);
    Ok(out)
}

thread_local! {
    /// the project schema (split-disc builds its halves against it)
    static SCHEMA: std::cell::RefCell<Option<Json>> = const { std::cell::RefCell::new(None) };
}

/// The schema for split-disc's projects (main.rs gives it before a case).
pub fn set_schema(schema: &Json) {
    SCHEMA.with(|c| *c.borrow_mut() = Some(schema.clone()));
}

pub fn call(f: &str, args: &[Json], project: Builder) -> Result<Json> {
    match f {
        "dvdbuild.run" | "bdbuild.run" => run(args.first().unwrap_or(&Json::Null), project),
        _ => raise("SpecError", format!("no function {f}")),
    }
}

