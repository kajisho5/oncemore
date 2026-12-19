//! The parity driver's functions of step 8c (DECISIONS §421): web,
//! scaffold, testdisc, projecttemplates, clipboard and buildqueue, as
//! tests/rust_parity_cli8c.py calls them for the Python package.
//!
//! A case is (root, world, files, *args): the folder made with the files,
//! step 7a's world answering the programs, and what the core does not
//! have (build.inspect, the menu renderer, find_font, the queue's builds,
//! the reporter) given by the case and recorded in order as events.

use std::cell::RefCell;

use oncemore_core::build::{self, Built, Host};
use oncemore_core::captions::Dvdcc;
use oncemore_core::encode::{self, Encoder};
use oncemore_core::errors::{oncemore, raise, PyErr, Result};
use oncemore_core::json::{self, Json};
use oncemore_core::labels::Font;
use oncemore_core::model::{Disc, Menu, Project, Slideshow};
use oncemore_core::projecttemplates::{self as pt, Parts, Renamed, Set};
use oncemore_core::pypath::join;
use oncemore_core::sha256::Sha256;
use oncemore_core::tools::{self, Tools};
use oncemore_core::{buildqueue, clipboard, project, pyos, scaffold, testdisc, web};

use crate::parity6::{caught, obj, pid_free, MTIME_NS};

pub const STEP8C: [&str; 6] = ["web.", "scaffold.", "testdisc.", "projecttemplates.", "clipboard.", "buildqueue."];

const VERSION: &str = "9.9.9";
const CREATED: &str = "2026-01-02T03:04:05+00:00";
const PLAYER_DIR: &str = "oncemore/webplayer";

fn a(args: &[Json], i: usize) -> Json {
    args.get(i).cloned().unwrap_or(Json::Null)
}

fn st(v: &Json) -> String {
    v.as_str().unwrap_or("").to_string()
}

fn n(v: &Json) -> usize {
    v.f() as usize
}

fn rooted(v: &Json, root: &str) -> Json {
    let r = json::dumps(&Json::str(root));
    json::parse(&json::dumps(v).replace("{root}", &r[1..r.len() - 1])).unwrap_or(Json::Null)
}

fn os(r: std::io::Result<()>, p: &str) -> Result<()> {
    r.map_err(|e| oncemore_core::pypath::os_error(&e, p))
}

/// The case's folder: text, bytes ({"hex"}), an empty file of a size, a
/// link ({"link"}) or a folder (None).
fn files(root: &str, files: &Json) -> Result<()> {
    let _ = std::fs::remove_dir_all(root);
    os(std::fs::create_dir_all(root), root)?;
    if let Json::Obj(items) = files {
        for (rel, data) in items {
            let p = join(root, rel);
            if matches!(data, Json::Null) {
                os(std::fs::create_dir_all(&p), &p)?;
                continue;
            }
            let parent = build::dirname(&p);
            os(std::fs::create_dir_all(&parent), &parent)?;
            if let Some(l) = data.get("link") {
                pyos::symlink(&st(l), &p)?;
                continue;
            }
            match data {
                Json::Obj(_) if data.get("hex").is_some() => {
                    pyos::write(&p, &crate::parity4::unhex(&st(data.get("hex").unwrap())))?
                }
                Json::Obj(_) => {
                    let f = std::fs::File::create(&p).map_err(|e| oncemore_core::pypath::os_error(&e, &p))?;
                    os(f.set_len(data.get("size").map_or(0, |s| s.f() as u64)), &p)?;
                }
                other => pyos::write(&p, st(other).as_bytes())?,
            }
            let when = std::time::UNIX_EPOCH + std::time::Duration::from_nanos(MTIME_NS);
            let f = std::fs::File::options().write(true).open(&p).map_err(|e| oncemore_core::pypath::os_error(&e, &p))?;
            os(f.set_times(std::fs::FileTimes::new().set_accessed(when).set_modified(when)), &p)?;
        }
    }
    Ok(())
}

/// The folder left: each folder, link (where it points), file (its size
/// and text, or its SHA-256 when it is not UTF-8).
fn left(root: &str) -> Json {
    let mut out: Vec<(String, Json, Json)> = vec![];
    fn walk(root: &str, rel: &str, out: &mut Vec<(String, Json, Json)>) {
        let dir = if rel.is_empty() { root.to_string() } else { join(root, rel) };
        let Ok(rd) = std::fs::read_dir(&dir) else { return };
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().into_owned();
            let r = if rel.is_empty() { name.clone() } else { join(rel, &name) };
            let p = join(&dir, &name);
            let Ok(m) = std::fs::symlink_metadata(&p) else { continue };
            if m.file_type().is_symlink() {
                let to = std::fs::read_link(&p).map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
                out.push((r, Json::str("link"), Json::Str(to)));
            } else if m.is_dir() {
                out.push((r.clone(), Json::Null, Json::Null));
                walk(root, &r, out);
            } else {
                let b = std::fs::read(&p).unwrap_or_default();
                let size = Json::Int(b.len() as i64);
                let text = match String::from_utf8(b) {
                    Ok(t) => t,
                    Err(e) => {
                        let mut h = Sha256::new();
                        h.update(e.as_bytes());
                        h.hex()
                    }
                };
                out.push((r, size, Json::Str(text)));
            }
        }
    }
    walk(root, "", &mut out);
    out.sort_by(|x, y| x.0.cmp(&y.0));
    Json::Arr(out.into_iter().map(|(r, sz, t)| Json::Arr(vec![Json::Str(r), sz, t])).collect())
}

/// The computer's own files: no menu font, the slideshow's file named as
/// the Python driver names it.
struct RealFiles;

impl Host for RealFiles {
    fn is_file(&self, path: &str) -> bool {
        std::fs::metadata(path).is_ok_and(|m| m.is_file())
    }
    fn exists(&self, path: &str) -> bool {
        std::fs::metadata(path).is_ok()
    }
    fn home(&self) -> String {
        std::env::var("HOME").unwrap_or_else(|_| "/".into())
    }
    fn font(&self) -> Option<&Font> {
        None
    }
    fn slideshow_path(&self, base: &str, show: &Slideshow, disc: &Disc) -> String {
        format!("slideshow:{base}:{}:{}:{}", show.slides.len(), disc.standard, disc.aspect)
    }
}

/// HOME as the world has it (the case's home)
struct WorldFiles {
    home: String,
}

impl Host for WorldFiles {
    fn is_file(&self, path: &str) -> bool {
        RealFiles.is_file(path)
    }
    fn exists(&self, path: &str) -> bool {
        RealFiles.exists(path)
    }
    fn home(&self) -> String {
        self.home.clone()
    }
    fn font(&self) -> Option<&Font> {
        None
    }
    fn slideshow_path(&self, base: &str, show: &Slideshow, disc: &Disc) -> String {
        RealFiles.slideshow_path(base, show, disc)
    }
}

fn schema() -> Result<Json> {
    let text = std::fs::read_to_string("oncemore/project.schema.json")
        .map_err(|e| oncemore_core::pypath::os_error(&e, "oncemore/project.schema.json"))?;
    json::parse(&text)
}

/// project.load_project(path, check_files) as a ProjectError or the project
fn load_path(path: &str, check_files: bool, host: &dyn Host, v313: bool) -> Result<Box<Project>> {
    let schema = schema()?;
    let path = project::resolve_project_path(path);
    let data = match project::read_json(&path, v313)? {
        Ok(d) => d,
        Err(refused) => {
            let g = |k: &str| refused.get(k).cloned().unwrap_or(Json::Null);
            return oncemore(
                "ProjectError",
                g("error").to_str(),
                vec![("issues", g("issues")), ("code", g("code")), ("params", g("params"))],
            );
        }
    };
    match build::build_project(&data, &path, check_files, false, None, &schema, host)? {
        Built::Project(p) => Ok(p),
        Built::Invalid { message, code, issues } => oncemore(
            "ProjectError",
            message,
            vec![("issues", Json::Arr(issues)), ("code", Json::Str(code)), ("params", Json::Obj(vec![]))],
        ),
    }
}

/// _load: the project written as <root>/p/project.oncemore.json and read
fn load(root: &str, data: &Json, home: &str) -> Result<Box<Project>> {
    let d = join(root, "p");
    pyos::makedirs(&d, true)?;
    let path = join(&d, project::PROJECT_FILENAME);
    pyos::write(&path, json::dumps(data).as_bytes())?;
    load_path(&path, false, &WorldFiles { home: home.to_string() }, true)
}

/// The error a case asks a stand-in to raise.
fn error(spec: &Json) -> PyErr {
    let cls = spec.get("class").and_then(|c| c.as_str()).unwrap_or("OncemoreError").to_string();
    let msg = spec.get("message").and_then(|c| c.as_str()).unwrap_or("it failed").to_string();
    let g = |k: &str| spec.get(k).cloned().unwrap_or(Json::Null);
    let mut extra = vec![];
    if !matches!(g("code"), Json::Null) {
        extra.push(("code", g("code")));
    }
    if g("params").truthy() {
        extra.push(("params", g("params")));
    }
    match cls.as_str() {
        "ProjectError" => {
            extra.push(("issues", if g("issues").truthy() { g("issues") } else { Json::Arr(vec![]) }));
            oncemore::<()>("ProjectError", msg, extra).unwrap_err()
        }
        "OncemoreError" | "ToolFailedError" | "Cancelled" | "MissingToolsError" => {
            if g("details").truthy() {
                extra.push(("details", g("details")));
            }
            oncemore::<()>(&cls, msg, extra).unwrap_err()
        }
        other => raise::<()>(other, msg).unwrap_err(),
    }
}

// -- the reporter -----------------------------------------------------------------------

struct Rep<'a> {
    ev: &'a RefCell<Vec<Json>>,
}

impl Rep<'_> {
    fn push(&self, v: Vec<Json>) {
        self.ev.borrow_mut().push(Json::Arr(v));
    }
}

fn opt_s(x: Option<&str>) -> Json {
    x.map_or(Json::Null, Json::str)
}

impl web::Reporter for Rep<'_> {
    fn step(&mut self, step: &str, message: &str, item: Option<&str>) {
        self.push(vec![Json::str("step"), Json::str(step), Json::str(message), opt_s(item)]);
    }
    fn warn(&mut self, message: &str) {
        self.push(vec![Json::str("warn"), Json::str(message)]);
    }
    fn work(&mut self, step: &str, weights: Json) {
        self.push(vec![Json::str("work"), Json::str(step), weights]);
    }
    fn progress(&mut self, step: &str, fraction: f64, item: &str) {
        self.push(vec![Json::str("progress"), Json::str(step), Json::Float(fraction), Json::str(item)]);
    }
}

/// A case run: (root, world, files, *args) -> {result, runs, events, left}
fn case(
    args: &[Json],
    f: impl FnOnce(&mut Tools, &mut dyn Dvdcc, &str, &RefCell<Vec<Json>>, &[Json]) -> Result<Json>,
) -> Result<Json> {
    let root = st(&a(args, 0)).replace("{impl}", "rs");
    let mut world = rooted(&a(args, 1), &root);
    if let Json::Obj(items) = &mut world {
        json::set(items, "root", Json::str(&root));
    }
    let rest: Vec<Json> = args.get(3..).unwrap_or(&[]).iter().map(|x| rooted(x, &root)).collect();
    files(&root, &rooted(&a(args, 2), &root))?;
    let ev = RefCell::new(vec![]);
    let (r, runs) = oncemore_core_world(&world, |host, cc| {
        let mut t = Tools::new(host);
        caught(f(&mut t, cc, &root, &ev, &rest))
    });
    let out = obj(vec![("result", r), ("runs", runs), ("events", Json::Arr(ev.into_inner())), ("left", left(&root))]);
    Ok(pid_free(out, &root))
}

fn oncemore_core_world<R>(spec: &Json, f: impl FnOnce(&mut dyn tools::Host, &mut dyn Dvdcc) -> R) -> (R, Json) {
    crate::parity7a::world8c(spec, f)
}

fn home(root: &str) -> String {
    join(root, "home")
}

// -- web -----------------------------------------------------------------------------------

fn cues(v: &Json) -> Vec<web::Cue> {
    v.as_arr().map_or(vec![], |c| c.iter().map(web::Cue::from_json).collect())
}

fn floats(v: &Json) -> Vec<f64> {
    v.as_arr().map_or(vec![], |c| c.iter().map(|x| x.f()).collect())
}

fn chapters_json(c: Vec<(f64, f64, Json)>) -> Json {
    Json::Arr(c.into_iter().map(|(s, e, n)| Json::Arr(vec![Json::Float(s), Json::Float(e), n])).collect())
}

fn index<'p, T>(v: &'p [T], i: &Json) -> Result<&'p T> {
    match v.get(n(i)) {
        Some(x) => Ok(x),
        None => raise("IndexError", "list index out of range"),
    }
}

fn web_pure(t: &mut Tools, root: &str, args: &[Json]) -> Result<Json> {
    let op = st(&a(args, 0));
    let data = a(args, 1);
    let p = if matches!(data, Json::Null) { None } else { Some(load(root, &data, &home(root))?) };
    let x = |i: usize| a(args, 2 + i);
    let wd = p.as_ref().map(|p| web::WebDisc::of(&p.disc));
    let pr = || p.as_ref().unwrap();
    Ok(match op.as_str() {
        "audio_args" => strs(&web::audio_args(wd.as_ref().unwrap())),
        "height_for" => web::height_for(wd.as_ref().unwrap(), &x(0)),
        "frame_for" => {
            let f = web::frame_for(wd.as_ref().unwrap(), x(0).as_str(), &x(1))?;
            Json::Arr(vec![
                Json::Int(f.width),
                Json::Int(f.height),
                Json::Arr(vec![Json::Int(f.fps.0), Json::Int(f.fps.1)]),
                Json::Str(f.aspect),
                Json::Float(f.dar),
            ])
        }
        "video_args" => strs(&web::video_args(x(0).truthy(), &x(1))),
        "vtt_time" => Json::Str(web::vtt_time(x(0).f())),
        "to_vtt" => Json::Str(web::to_vtt(&cues(&x(0)), &x(1))),
        "chapters_vtt" => {
            let t = index(&pr().titles, &x(0))?;
            Json::Str(web::chapters_vtt(&t.chapters, &t.chapter_names, x(1).f()))
        }
        "still_keys" => web::still_keys(index(&pr().menus, &x(0))?, x(1).f(), x(2).truthy()),
        "transition_file" => {
            let b = index(&index(&pr().menus, &x(0))?.buttons, &x(1))?;
            match &b.transition {
                Some(tr) => Json::Str(web::transition_file(pr(), tr)?),
                None => return raise("ValueError", "None is not in list"),
            }
        }
        "disc_title" => Json::Str(web::disc_title(&pr().disc)),
        "disc_data" => {
            let ch: Vec<(String, Vec<f64>)> = match x(2) {
                Json::Obj(items) => items.iter().map(|(k, v)| (k.clone(), floats(v))).collect(),
                _ => vec![],
            };
            web::disc_data(pr(), &x(0), &x(1), &ch)?
        }
        "meta_text" => Json::Str(web::meta_text(&x(0))),
        "ffmetadata" => {
            let ch: Vec<(f64, f64, Json)> = x(0)
                .as_arr()
                .map_or(vec![], |c| c.iter().map(|c| (a(c.as_arr().unwrap(), 0).f(), a(c.as_arr().unwrap(), 1).f(), a(c.as_arr().unwrap(), 2))).collect());
            Json::Str(web::ffmetadata(&ch, &x(1)))
        }
        "title_chapters" => {
            chapters_json(web::title_chapters(index(&pr().titles, &x(0))?, x(1).f(), x(2).f(), x(3).truthy()))
        }
        "source_height" => web::source_height(&web::etitle(index(&pr().titles, &x(0))?), &x(1), &x(2))?,
        _ => {
            let _ = t;
            return raise("KeyError", op);
        }
    })
}

fn strs(v: &[String]) -> Json {
    Json::Arr(v.iter().map(|x| Json::str(x)).collect())
}

struct CaseInspect<'a> {
    spec: Json,
    ev: &'a RefCell<Vec<Json>>,
}

impl web::Inspect for CaseInspect<'_> {
    fn inspect(&mut self, _p: &Project) -> Result<(Json, Json)> {
        self.ev.borrow_mut().push(Json::Arr(vec![Json::str("inspect"), Json::Bool(true), Json::Bool(true)]));
        if let Some(f) = self.spec.get("fail") {
            return Err(error(f));
        }
        let mut plan = match self.spec.get("plan") {
            Some(Json::Obj(items)) => items.clone(),
            _ => vec![],
        };
        for (k, d) in [("warnings", Json::Arr(vec![])), ("_probes", Json::Obj(vec![]))] {
            if !plan.iter().any(|(n, _)| n == k) {
                plan.push((k.to_string(), d));
            }
        }
        Ok((self.spec.get("infos").cloned().unwrap_or(Json::Obj(vec![])), Json::Obj(plan)))
    }
}

struct CaseMenus<'a> {
    spec: Json,
    ev: &'a RefCell<Vec<Json>>,
}

impl web::Menus for CaseMenus<'_> {
    fn start(&mut self, _work: &str, _out: &str, font: &Json, fast: bool) -> Result<()> {
        self.ev.borrow_mut().push(Json::Arr(vec![Json::str("renderer"), font.clone(), Json::Bool(fast)]));
        Ok(())
    }
    fn render(&mut self, m: &Menu) -> Result<Json> {
        self.ev.borrow_mut().push(Json::Arr(vec![Json::str("render"), Json::str(&m.id)]));
        let fail = self.spec.get("fail").and_then(|f| f.as_arr()).cloned().unwrap_or_default();
        if fail.iter().any(|f| f.as_str() == Some(&m.id)) {
            return oncemore("OncemoreError", format!("menu {} failed", m.id), vec![]);
        }
        Ok(self
            .spec
            .get("entries")
            .and_then(|e| e.get(&m.id))
            .filter(|e| e.truthy())
            .cloned()
            .unwrap_or_else(|| obj(vec![("image", Json::Str(format!("menus/{}.png", m.id)))])))
    }
}

/// The clips' lengths, as build.inspect sets them.
fn durations(p: &mut Project, spec: &Json) {
    for t in p.titles.iter_mut() {
        let ds = spec.get(&t.id).and_then(|d| d.as_arr()).cloned().unwrap_or_default();
        for (c, d) in t.clips.iter_mut().zip(ds.iter()) {
            c.duration = if matches!(d, Json::Null) { None } else { Some(d.f()) };
        }
    }
}

fn web_case(name: &str, t: &mut Tools, cc: &mut dyn Dvdcc, root: &str, ev: &RefCell<Vec<Json>>, args: &[Json]) -> Result<Json> {
    let x = |i: usize| a(args, i);
    let mut caches = encode::Caches::default();
    match name {
        "encode_title" => {
            let mut p = load(root, &x(0), &home(root))?;
            durations(&mut p, &x(6));
            let ti = index(&p.titles, &Json::Int(0))?;
            let work = join(root, "work");
            pyos::makedirs(&join(&work, "logs"), true)?;
            let mut rep = Rep { ev };
            let mut e = Encoder::new(t, cc, &mut caches);
            let tid = ti.id.clone();
            let mut on = |f: f64| web::Reporter::progress(&mut rep, "encode", f, &tid);
            let r = web::encode_title(
                &mut e,
                &web::etitle(ti),
                ti.aspect.as_deref(),
                &ti.web_quality,
                &x(1),
                &web::WebDisc::of(&p.disc),
                &join(root, &st(&x(2))),
                &work,
                x(3).truthy(),
                &x(4),
                if x(5).truthy() { Some(&mut on) } else { None },
            )?;
            Ok(Json::Str(r))
        }
        "encode_clip" => {
            let p = load(root, &x(0), &home(root))?;
            let work = join(root, "work");
            pyos::makedirs(&join(&work, "logs"), true)?;
            let mut e = Encoder::new(t, cc, &mut caches);
            let r = web::encode_clip(&mut e, &st(&x(1)), &x(2), &web::WebDisc::of(&p.disc), &join(root, &st(&x(3))), &work, x(4).truthy())?;
            Ok(Json::Str(r))
        }
        "build_web" => {
            let mut p = load(root, &x(0), &home(root))?;
            durations(&mut p, &x(2).get("durations").cloned().unwrap_or(Json::Null));
            let mut ins = CaseInspect { spec: x(2), ev };
            let mut menus = CaseMenus { spec: x(3), ev };
            let mut rep = Rep { ev };
            let mut e = Encoder::new(t, cc, &mut caches);
            web::build_web(&mut e, &p, &join(root, &st(&x(1))), &mut rep, &mut ins, &mut menus, PLAYER_DIR, x(4).truthy(), x(5).truthy())
        }
        "export_mp4" => {
            let mut p = load(root, &x(0), &home(root))?;
            durations(&mut p, &x(2).get("durations").cloned().unwrap_or(Json::Null));
            let mut ins = CaseInspect { spec: x(2), ev };
            let mut rep = Rep { ev };
            let mut e = Encoder::new(t, cc, &mut caches);
            let ids: Vec<String> = x(4).as_arr().map_or(vec![], |v| v.iter().map(st).collect());
            web::export_mp4(&mut e, &p, &join(root, &st(&x(1))), &mut rep, &mut ins, x(3).truthy(), &ids, x(5).truthy(), x(6).truthy())
        }
        _ => raise("KeyError", name.to_string()),
    }
}

// -- scaffold and testdisc ----------------------------------------------------------------

struct CaseFonts<'a> {
    spec: Json,
    root: String,
    ev: &'a RefCell<Vec<Json>>,
}

impl scaffold::Fonts for CaseFonts<'_> {
    fn find_font(&mut self, text: &str) -> Result<String> {
        self.ev.borrow_mut().push(Json::Arr(vec![Json::str("find_font"), Json::str(text)]));
        let bad = self.spec.get("bad").and_then(|b| b.as_str()).unwrap_or("").to_string();
        if self.spec.get("none").is_some_and(|x| x.truthy()) {
            return oncemore("OncemoreError", "no usable font found", vec![]);
        }
        if let Some(c) = text.chars().find(|c| bad.contains(*c)) {
            return oncemore("OncemoreError", format!("no font draws {c}"), vec![]);
        }
        Ok(join(&self.root, self.spec.get("font").and_then(|f| f.as_str()).unwrap_or("fonts/menu.ttf")))
    }
}

fn init_case(name: &str, t: &mut Tools, root: &str, ev: &RefCell<Vec<Json>>, args: &[Json]) -> Result<Json> {
    let x = |i: usize| a(args, i);
    let mut fonts = CaseFonts { spec: x(0), root: root.to_string(), ev };
    let mut report = |step: &str, msg: &str| {
        ev.borrow_mut().push(Json::Arr(vec![Json::str("step"), Json::str(step), Json::str(msg), Json::Null]))
    };
    if name == "scaffold" {
        let rep: Option<&mut dyn FnMut(&str, &str)> = if x(5).truthy() { Some(&mut report) } else { None };
        scaffold::init(t, &mut fonts, &join(root, &st(&x(1))), &x(2), &x(3), x(4).truthy(), rep)
    } else {
        let rep: Option<&mut dyn FnMut(&str, &str)> = if x(6).truthy() { Some(&mut report) } else { None };
        testdisc::init(t, &mut fonts, &join(root, &st(&x(1))), &st(&x(2)), &st(&x(3)), &st(&x(4)), x(5).truthy(), VERSION, rep)
    }
}

// -- projecttemplates and clipboard ----------------------------------------------------------

fn set_of(v: &Json) -> Result<Set> {
    let mut s = Set::new();
    for x in v.as_arr().cloned().unwrap_or_default() {
        s.add(&x)?;
    }
    Ok(s)
}

fn set_json(s: &Set) -> Json {
    let mut others: Vec<String> = s.others().iter().map(|x| x.repr()).collect();
    others.sort();
    Json::Arr(vec![strs(&s.sorted_strs()), strs(&others)])
}

fn templates(root: &str, args: &[Json]) -> Result<Json> {
    let lib = pt::library(&join(root, "lib"));
    let home = home(root);
    let host = WorldFiles { home: home.clone() };
    let v313 = a(args, 1).f() as i64 >= 13;
    let j = |v: &Json| join(root, &st(v));
    let mut out = vec![];
    for op in a(args, 0).as_arr().cloned().unwrap_or_default() {
        let op = op.as_arr().cloned().unwrap_or_default();
        let name = st(&a(&op, 0));
        let x = |i: usize| a(&op, i + 1);
        let r: Result<Json> = (|| {
            Ok(match name.as_str() {
                "list" => pt::list_templates(&lib, v313)?,
                "save" => Json::Str(pt::save(&lib, &x(0), &x(1), &j(&x(2)), &home, VERSION, CREATED)?),
                "rename" => {
                    pt::rename(&lib, &x(0), &x(1), v313)?;
                    Json::Null
                }
                "delete" => {
                    pt::delete(&lib, &x(0))?;
                    Json::Null
                }
                "asset" => Json::Str(pt::asset(&lib, &x(0), &x(1))?),
                "slots" => pt::slots(&x(0))?,
                "new" => pt::new(&lib, &x(0), &j(&x(1)), x(2).truthy(), v313)?,
                "import" => {
                    let parts = Parts { menus: x(3).truthy(), disc: x(4).truthy(), titles: x(5).truthy(), write: x(6).truthy() };
                    let (d, rep) = pt::import_parts(&lib, &x(0), &x(1), &j(&x(2)), &parts, &host, v313)?;
                    Json::Arr(vec![d, rep])
                }
                "structure" => pt::structure(&x(0))?,
                "recordings" => {
                    let mut r = pt::recordings(&x(0))?;
                    r.sort();
                    r.dedup();
                    strs(&r)
                }
                "slug" => Json::Str(pt::slug(&st(&x(0)))),
                "free_id" => pt::free_id(&x(0), &set_of(&x(1))?)?,
                "relink" => {
                    let mut r: Renamed = vec![];
                    for pair in x(1).as_arr().cloned().unwrap_or_default() {
                        let pair = pair.as_arr().cloned().unwrap_or_default();
                        pt::renamed_set(&mut r, a(&pair, 0), a(&pair, 1))?;
                    }
                    pt::relink(&x(0), &r)?
                }
                "taken" => set_json(&pt::taken_menu_ids(&x(0))?),
                "made" => {
                    let mut m = pt::made_menus(&x(0), &j(&x(1)), &host);
                    m.sort();
                    m.dedup();
                    strs(&m)
                }
                "manifest" => pt::manifest(&lib, &x(0), v313)?,
                "project" => pt::project_of(&lib, &x(0), v313)?,
                _ => return raise("KeyError", name.clone()),
            })
        })();
        out.push(caught(r));
    }
    Ok(Json::Arr(out))
}

// -- buildqueue --------------------------------------------------------------------------------

struct CaseBuilds<'a> {
    answers: std::collections::VecDeque<Json>,
    ev: &'a RefCell<Vec<Json>>,
}

impl CaseBuilds<'_> {
    fn call(&mut self, name: &str, pos: Vec<Json>, kw: Vec<(&str, Json)>) -> Result<Json> {
        let mut rec = vec![Json::str(name)];
        rec.extend(pos.into_iter().filter(|x| matches!(x, Json::Str(_) | Json::Int(_) | Json::Float(_) | Json::Null | Json::Bool(_))));
        let mut kw: Vec<(String, Json)> = kw.into_iter().map(|(k, v)| (k.to_string(), v)).collect();
        kw.sort_by(|x, y| x.0.cmp(&y.0));
        rec.push(Json::Obj(kw));
        self.ev.borrow_mut().push(Json::Arr(rec));
        let ans = self.answers.pop_front().unwrap_or(Json::Obj(vec![]));
        if let Some(e) = ans.get("error") {
            return Err(error(e));
        }
        Ok(ans.get("ok").cloned().unwrap_or_else(|| obj(vec![("done", Json::str(name))])))
    }
}

impl buildqueue::Builds for CaseBuilds<'_> {
    fn export_mp4(&mut self, _p: &Project, out: &str, joined: bool, fast: bool) -> Result<Json> {
        self.call("export_mp4", vec![Json::str(out)], vec![("joined", Json::Bool(joined)), ("fast", Json::Bool(fast))])
    }
    fn build_web(&mut self, _p: &Project, out: &str, fast: bool) -> Result<Json> {
        self.call("build_web", vec![Json::str(out)], vec![("fast", Json::Bool(fast))])
    }
    fn build_bluray(&mut self, _p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json> {
        self.call("build_bluray", vec![Json::str(out)], vec![("fast", Json::Bool(fast)), ("cache", Json::Bool(cache))])
    }
    fn build_bluray_iso(&mut self, _p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json> {
        self.call("build_bluray_iso", vec![Json::str(out)], vec![("fast", Json::Bool(fast)), ("cache", Json::Bool(cache))])
    }
    fn build_iso(&mut self, _p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json> {
        self.call("build_iso", vec![Json::str(out)], vec![("fast", Json::Bool(fast)), ("cache", Json::Bool(cache))])
    }
    fn build(&mut self, _p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json> {
        self.call("build", vec![Json::str(out)], vec![("fast", Json::Bool(fast)), ("cache", Json::Bool(cache))])
    }
    fn burn(&mut self, iso: &Json, device: &Json, log: &str, layer_break: &Json, speed: Option<&Json>) -> Result<Json> {
        let mut kw = vec![("device", device.clone()), ("log", Json::str(log)), ("layer_break", layer_break.clone())];
        if let Some(sp) = speed {
            kw.push(("speed", sp.clone()));
        }
        self.call("burn", vec![iso.clone()], kw)
    }
    fn step(&mut self, step: &str, message: &str, item: &str) {
        self.ev.borrow_mut().push(Json::Arr(vec![Json::str("step"), Json::str(step), Json::str(message), Json::str(item)]));
    }
    fn warn(&mut self, message: &str) {
        self.ev.borrow_mut().push(Json::Arr(vec![Json::str("warn"), Json::str(message)]));
    }
}

fn builds<'a>(spec: &Json, ev: &'a RefCell<Vec<Json>>) -> CaseBuilds<'a> {
    CaseBuilds { answers: spec.get("answers").and_then(|x| x.as_arr()).cloned().unwrap_or_default().into(), ev }
}

fn opt_fmt(v: &Json) -> Option<String> {
    v.as_str().map(str::to_string)
}

fn queue_case(name: &str, root: &str, ev: &RefCell<Vec<Json>>, args: &[Json]) -> Result<Json> {
    let x = |i: usize| a(args, i);
    let home = home(root);
    let host = WorldFiles { home: home.clone() };
    match name {
        "run" => {
            let schema = schema()?;
            let l = buildqueue::Loader { schema: &schema, host: &host, v313: true };
            let projects: Vec<String> = x(0).as_arr().map_or(vec![], |v| v.iter().map(|p| join(root, &st(p))).collect());
            let mut b = builds(&x(5), ev);
            let fmt = opt_fmt(&x(2));
            buildqueue::run(&projects, &mut b, &st(&x(1)), fmt.as_deref(), x(3).truthy(), x(4).truthy(), &l, &home)
        }
        "build_output" => {
            let p = load(root, &x(0), &home)?;
            let mut b = builds(&x(7), ev);
            let fmt = opt_fmt(&x(2));
            buildqueue::build_output(&p, &st(&x(1)), fmt.as_deref(), &mut b, x(3).truthy(), x(4).truthy(), &x(5), x(6).truthy(), &home)
        }
        "output_dir" => {
            let disc = x(1);
            let folder = if matches!(disc, Json::Obj(_)) { disc.get("output_folder").cloned().unwrap_or(Json::Null) } else { Json::Null };
            Ok(Json::Str(buildqueue::output_dir(&join(root, &st(&x(0))), &folder, &home)?))
        }
        "output_name" => {
            let p = load(root, &x(0), &home)?;
            Ok(Json::Str(buildqueue::output_name(&p.disc)))
        }
        _ => raise("KeyError", name.to_string()),
    }
}

// -- the table -------------------------------------------------------------------------------------

pub fn call(f: &str, args: &[Json]) -> Result<Json> {
    let x = |i: usize| a(args, i);
    match f {
        "scaffold.sample_project" => Ok(caught(Ok(scaffold::sample_project(&x(0), &x(1))))),
        "testdisc.title_buttons" => Ok(caught(Ok(testdisc::title_buttons(&st(&x(0)))))),
        "testdisc.test_project" => {
            Ok(caught(Ok(testdisc::test_project(&st(&x(0)), &st(&x(1)), &st(&x(2)), &st(&x(3)), VERSION))))
        }
        "testdisc.checklist" => Ok(caught(Ok(Json::Str(testdisc::checklist(&st(&x(0)), &st(&x(1))))))),
        "clipboard.read" => Ok(caught(clipboard::read(&x(0)))),
        "clipboard.free" => Ok(caught(set_of(&x(1)).and_then(|s| clipboard::free(&x(0), &s, &st(&x(2)))))),
        "buildqueue.output_of" => Ok(caught(Ok(buildqueue::output_of(&x(0))))),
        "projecttemplates.run" => case(args, |_t, _cc, root, _ev, rest| templates(root, rest)),
        "clipboard.paste" => case(args, |_t, _cc, root, _ev, rest| {
            let y = |i: usize| a(rest, i);
            let host = WorldFiles { home: home(root) };
            let (d, rep) = clipboard::paste(&y(0), &y(1), &join(root, &st(&y(2))), &y(3), &y(4), y(5).truthy(), &home(root), &host)?;
            Ok(Json::Arr(vec![d, rep]))
        }),
        "scaffold.init" => case(args, |t, _cc, root, ev, rest| init_case("scaffold", t, root, ev, rest)),
        "testdisc.init" => case(args, |t, _cc, root, ev, rest| init_case("testdisc", t, root, ev, rest)),
        _ => {
            if let Some(name) = f.strip_prefix("web.") {
                let name = name.to_string();
                if name == "pure" {
                    return case(args, |t, _cc, root, _ev, rest| web_pure(t, root, rest));
                }
                return case(args, |t, cc, root, ev, rest| web_case(&name, t, cc, root, ev, rest));
            }
            if let Some(name) = f.strip_prefix("buildqueue.") {
                let name = name.to_string();
                return case(args, |_t, _cc, root, ev, rest| queue_case(&name, root, ev, rest));
            }
            raise("KeyError", format!("'{f}'"))
        }
    }
}
