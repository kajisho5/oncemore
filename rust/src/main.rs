//! The parity driver: `oncemore-core parity CASES.json` runs each case
//! (a function of the ported modules and its arguments) and prints one
//! line a case, {"ok": result} or {"raise": class, "message": str(e)},
//! as tests/parity_cli.py prints it for the Python package.

mod parity4;
mod parity5;
mod parity6;
// step 7a (DECISIONS §413)
mod parity7a;
// step 7b (DECISIONS §414)
mod parity7b;
// step 7c (DECISIONS §415): the library crates
mod parity7c;
// step 8a (DECISIONS §419): the menu renderer
mod parity8a;
// step 8c (DECISIONS §421)
mod parity8c;
// step 8f (DECISIONS §423): the library hooks and the build
mod parity8f;
mod parity8f_build;
mod paritycli;
// step 8b: bluray and burn (DECISIONS §420)
mod parity8b;

use std::collections::HashMap;
use std::io::Write;

use oncemore_core::build::{self, Built, Host};
use oncemore_core::errors::{self, raise, PyErr, Result};
use oncemore_core::json::{self, Json};
use oncemore_core::labels::Font;
use oncemore_core::model::{Disc, Menu, Project, Slideshow, Title};
use oncemore_core::navscript::{self, Env};
use oncemore_core::py::Num;
use oncemore_core::{
    author, chapterfile, encodepresets, graph, layerbreak, lpcmfix, navigation, presets, project, pulldown,
    py, pyjson, request, schemalite, sha256, simulate, space, subtitles, templates, typeset, uops,
};

fn arg(args: &[Json], i: usize) -> Json {
    args.get(i).cloned().unwrap_or(Json::Null)
}

fn num(v: &Json) -> Result<Num> {
    match Num::from_json(v) {
        Some(n) => Ok(n),
        None => raise("TypeError", format!("not a number: {}", v.repr())),
    }
}

fn opt_num(v: &Json) -> Result<Option<Num>> {
    if matches!(v, Json::Null) {
        Ok(None)
    } else {
        num(v).map(Some)
    }
}

fn int(v: &Json) -> Result<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        Json::Bool(b) => Ok(*b as i64),
        _ => raise("TypeError", format!("not an int: {}", v.repr())),
    }
}

fn list(v: &Json) -> Result<&Vec<Json>> {
    match v {
        Json::Arr(a) => Ok(a),
        _ => raise("TypeError", format!("not a list: {}", v.repr())),
    }
}

fn string(v: &Json) -> Result<&str> {
    match v {
        Json::Str(s) => Ok(s),
        _ => raise("TypeError", format!("not a str: {}", v.repr())),
    }
}

fn floats(v: &[f64]) -> Json {
    Json::Arr(v.iter().map(|x| Json::Float(*x)).collect())
}

fn shown(v: &Json) -> Result<Vec<project::Shown>> {
    list(v)?
        .iter()
        .map(|b| {
            Ok(project::Shown {
                start: b.get("start").map(Json::f).unwrap_or(0.0),
                end: match b.get("end") {
                    None | Some(Json::Null) => None,
                    Some(e) => Some(e.f()),
                },
            })
        })
        .collect()
}

/// What a test script runs against (as parity_cli.py's env).
struct TestEnv {
    vars: Vec<(String, Json)>,
    registers: Vec<(String, Json)>,
    params: Option<Vec<i64>>,
    seed: i64,
    rolls: i64,
    log: Vec<Json>,
}

impl Env for TestEnv {
    fn var(&self, name: &str) -> Option<i64> {
        self.vars
            .iter()
            .find(|(k, _)| k == name)
            .map(|(_, v)| int(v).unwrap_or(0))
    }
    fn set_var(&mut self, name: &str, value: i64) {
        json::set(&mut self.vars, name, Json::Int(value));
    }
    fn get(&mut self, name: &str) -> Result<i64> {
        Ok(self
            .registers
            .iter()
            .find(|(k, _)| k == name)
            .map(|(_, v)| int(v).unwrap_or(0))
            .unwrap_or(0))
    }
    fn set(&mut self, name: &str, value: i64) -> Result<()> {
        json::set(&mut self.registers, name, Json::Int(value));
        self.log.push(Json::Arr(vec![
            Json::str("set"),
            Json::str(name),
            Json::Int(value),
        ]));
        Ok(())
    }
    fn play(&mut self, action: &str) -> Result<()> {
        self.log
            .push(Json::Arr(vec![Json::str("play"), Json::str(action)]));
        Ok(())
    }
    fn param(&mut self, number: i64) -> Option<Result<i64>> {
        self.params
            .as_ref()
            .map(|p| Ok(p.get(number as usize).copied().unwrap_or(0)))
    }
    fn randint(&mut self, a: i64, b: i64) -> i64 {
        self.rolls += 1;
        a + (self.seed * self.rolls * 7919).rem_euclid(b - a + 1)
    }
}

fn obj_items(v: &Json) -> Vec<(String, Json)> {
    match v {
        Json::Obj(items) => items.clone(),
        _ => vec![],
    }
}

fn script(args: &[Json]) -> Result<Json> {
    let text = string(&arg(args, 0))?.to_string();
    let env = arg(args, 1);
    let stmts = navscript::parse(&text)?;
    let vars = navscript::variables(&stmts);
    let regs: Vec<(String, String)> = vars
        .iter()
        .enumerate()
        .map(|(i, v)| (v.clone(), format!("g{}", i + 3)))
        .collect();
    let expanded = navscript::expand(&stmts, &regs, &|a| Ok(format!("<{a}>;")))?;
    let mut e = TestEnv {
        vars: obj_items(env.get("vars").unwrap_or(&Json::Null)),
        registers: obj_items(env.get("registers").unwrap_or(&Json::Null)),
        params: match env.get("params") {
            Some(Json::Arr(p)) => Some(p.iter().map(|x| int(x).unwrap_or(0)).collect()),
            _ => None,
        },
        seed: env.get("seed").map(|s| int(s).unwrap_or(1)).unwrap_or(1),
        rolls: 0,
        log: vec![],
    };
    let ran = match navscript::run(&stmts, &mut e) {
        Ok(left) => Json::Obj(vec![
            ("left".into(), Json::Bool(left)),
            ("vars".into(), Json::Obj(e.vars)),
            ("registers".into(), Json::Obj(e.registers)),
            ("log".into(), Json::Arr(e.log)),
        ]),
        Err(err) => raised(&err),
    };
    Ok(Json::Obj(vec![
        ("stmts".into(), Json::Str(navscript::repr_list(&stmts))),
        (
            "variables".into(),
            Json::Arr(vars.into_iter().map(Json::Str).collect()),
        ),
        (
            "actions".into(),
            Json::Arr(navscript::actions(&stmts).into_iter().map(Json::Str).collect()),
        ),
        ("expand".into(), Json::Str(expanded)),
        ("run".into(), ran),
    ]))
}

fn raised(e: &PyErr) -> Json {
    // (str(e): the message, without the attributes some errors carry after
    // a NUL, as presets' hints for the GUI server; DECISIONS §416)
    let message = e.message.split('\0').next().unwrap_or("");
    Json::Obj(vec![
        ("raise".into(), Json::str(&e.kind)),
        ("message".into(), Json::str(message)),
    ])
}

struct Files {
    cache: HashMap<String, Json>,
}

impl Files {
    /// A schema given as {"$file": path}: read once.
    fn resolve<'a>(&'a mut self, v: &'a Json) -> Result<&'a Json> {
        if let Some(Json::Str(path)) = v.get("$file") {
            if !self.cache.contains_key(path) {
                let text = match std::fs::read_to_string(path) {
                    Ok(t) => t,
                    Err(e) => return raise("OSError", e.to_string()),
                };
                self.cache.insert(path.clone(), json::parse(&text)?);
            }
            return Ok(&self.cache[path]);
        }
        Ok(v)
    }
}

fn measure(name: &str) -> fn(&str) -> f64 {
    match name {
        "wide2" => |s: &str| s.chars().map(|c| if typeset::wide(c) { 2.0 } else { 1.0 }).sum(),
        _ => |s: &str| s.chars().count() as f64,
    }
}

/// The case's facts as the computer's answers (as rust_parity_cli._build's).
struct Facts {
    files: std::collections::HashSet<String>,
    dirs: std::collections::HashSet<String>,
    every: bool,
    home: String,
    font: Option<Font>,
    compensated: bool,
}

impl Host for Facts {
    fn is_file(&self, path: &str) -> bool {
        self.every || self.files.contains(path)
    }
    fn exists(&self, path: &str) -> bool {
        self.every || self.files.contains(path) || self.dirs.contains(path)
    }
    fn home(&self) -> String {
        self.home.clone()
    }
    fn font(&self) -> Option<&Font> {
        self.font.as_ref()
    }
    fn slideshow_path(&self, base: &str, show: &Slideshow, disc: &Disc) -> String {
        format!(
            "slideshow:{base}:{}:{}:{}",
            show.slides.len(),
            disc.standard,
            disc.aspect
        )
    }
    fn compensated_sum(&self) -> bool {
        self.compensated
    }
}

/// build_project with the case's facts: the project, or the ProjectError's
/// {"error", "code", "params", "issues"}.
fn built(data: &Json, facts: &Json, schema: &Json) -> Result<std::result::Result<Box<Project>, Json>> {
    let strings = |k: &str| -> std::collections::HashSet<String> {
        match facts.get(k) {
            Some(Json::Arr(a)) => a.iter().filter_map(|x| x.as_str().map(String::from)).collect(),
            _ => Default::default(),
        }
    };
    let host = Facts {
        files: strings("files"),
        dirs: strings("dirs"),
        every: facts.get("every_file").is_some_and(Json::truthy),
        home: facts
            .get("home")
            .and_then(Json::as_str)
            .unwrap_or("/home/u")
            .to_string(),
        font: match facts.get("font") {
            Some(f) if f.truthy() => Font::from_json(f),
            _ => None,
        },
        compensated: facts.get("float_sum").and_then(Json::as_str) != Some("plain"),
    };
    let path = facts
        .get("path")
        .and_then(Json::as_str)
        .unwrap_or("/p/project.oncemore.json");
    let check_files = facts.get("check_files").map_or(true, Json::truthy);
    let slots = facts.get("slots").is_some_and(Json::truthy);
    let fmt = facts.get("fmt").and_then(Json::as_str);
    Ok(
        match build::build_project(data, path, check_files, slots, fmt, schema, &host)? {
            Built::Invalid {
                message,
                code,
                issues,
            } => Err(Json::Obj(vec![
                ("error".into(), Json::str(&message)),
                ("code".into(), Json::str(&code)),
                ("params".into(), Json::Obj(vec![])),
                ("issues".into(), Json::Arr(issues)),
            ])),
            Built::Project(p) => Ok(p),
        },
    )
}

fn build_case(data: &Json, facts: &Json, schema: &Json) -> Result<Json> {
    Ok(match built(data, facts, schema)? {
        Err(e) => e,
        Ok(p) => Json::Obj(vec![
            ("project".into(), p.to_json()),
            ("derived".into(), build::derived(&p)?),
        ]),
    })
}

fn py311(facts: &Json) -> bool {
    facts.get("float_sum").and_then(Json::as_str) == Some("plain")
}

fn try_(r: Result<Json>) -> Json {
    match r {
        Ok(v) => Json::Obj(vec![("ok".into(), v)]),
        Err(e) => raised(&e),
    }
}

/// build_xml's files, named as rust_parity_cli._Files names them.
struct XmlFiles;

impl author::Files for XmlFiles {
    fn menu(&self, m: &Menu) -> Result<(String, Option<String>)> {
        Ok(if m.buttons_at_loop {
            (
                format!("/w/{}-intro.mpg", m.id),
                Some(format!("/w/{}-loop.mpg", m.id)),
            )
        } else {
            (format!("/w/{}.mpg", m.id), None)
        })
    }
    fn title(&self, t: &Title) -> Result<String> {
        Ok(format!("/w/{}.mpg", t.id))
    }
    fn transition(&self, video: &Json) -> Result<String> {
        Ok(format!("{}.mpg", video.to_str()))
    }
}

fn simulate_case(p: &Project, facts: &Json, keys: &Json, seed: &Json, player: &Json) -> Result<Json> {
    let seed = match seed {
        Json::Null => 1,
        v => int(v)?,
    };
    let sim = simulate::Simulator::new(p, seed, py311(facts));
    let mut s = match sim.start() {
        Ok(s) => s,
        Err(e) => return Ok(Json::Obj(vec![("start".into(), raised(&e))])),
    };
    let started = Json::Obj(s.clone());
    if !matches!(player, Json::Null) {
        json::set(&mut s, "player", player.clone());
    }
    let mut steps = Vec::new();
    for k in list(keys)? {
        *sim.chapter_budget.borrow_mut() = 10000;
        let mut step = match sim.press(&mut s, string(k)?) {
            Ok(()) => vec![("ok".to_string(), Json::Obj(s.clone()))],
            Err(e) => vec![
                ("raise".into(), Json::str(&e.kind)),
                ("message".into(), Json::str(&e.message)),
                ("state".into(), Json::Obj(s.clone())),
            ],
        };
        step.push(("view".into(), try_(sim.view(&s))));
        steps.push(Json::Obj(step));
    }
    Ok(Json::Obj(vec![
        ("start".into(), Json::Obj(vec![("ok".into(), started)])),
        ("steps".into(), Json::Arr(steps)),
    ]))
}

fn author_case(p: &Project, facts: &Json) -> Result<Json> {
    let old = py311(facts);
    let s = |r: Result<String>| try_(r.map(Json::Str));
    let mut actions: Vec<String> = Vec::new();
    for a in p.actions(true)?.into_iter().chain(p.actions(false)?) {
        if !actions.contains(&a) {
            actions.push(a);
        }
    }
    let sets = p.titleset_count().unwrap_or(1).min(3);
    let mut rows = Vec::new();
    for a in &actions {
        rows.push(Json::Arr(vec![
            Json::str(a),
            s(author::menu_domain_command(p, a)),
            s(author::button_command(p, a, None, None)),
            Json::Arr((1..=sets).map(|ts| s(author::end_cmd(p, a, ts))).collect()),
            s(match p.titles.first() {
                Some(t) => author::title_button_command(p, t, a),
                None => errors::raise("IndexError", "list index out of range"),
            }),
            s(author::end_command(p, a, None)),
        ]));
    }
    Ok(Json::Obj(vec![
        ("xml".into(), s(author::build_xml(p, &XmlFiles, "/out/DVD", old))),
        ("actions".into(), Json::Arr(rows)),
    ]))
}

fn refused(r: request::Refused) -> Json {
    Json::Obj(vec![
        ("class".into(), Json::str(r.class)),
        ("error".into(), Json::Str(r.message)),
        ("issues".into(), Json::Arr(r.issues)),
    ])
}

const MTIME_NS: i64 = 1_700_000_000_123_456_789;

/// The case's files written in its own folder (as the Python driver's
/// _write writes them).
fn write_files(folder: &str, given: &Json) -> Result<()> {
    let io = |e: std::io::Error| errors::PyErr {
        kind: "OSError".into(),
        message: e.to_string(),
    };
    std::fs::create_dir_all(folder).map_err(io)?;
    for (name, text) in obj_items(given) {
        let full = build::join(folder, &name);
        std::fs::create_dir_all(build::dirname(&full)).map_err(io)?;
        let folder_here = text.get("folder") == Some(&Json::Bool(true));
        if std::path::Path::new(&full).is_dir() && !folder_here {
            std::fs::remove_dir_all(&full).map_err(io)?;
        }
        let bytes = match &text {
            Json::Str(t) => Some(t.as_bytes().to_vec()),
            Json::Obj(_) if !folder_here => match text.get("hex") {
                Some(Json::Str(h)) => Some(
                    (0..h.len() / 2)
                        .map(|i| u8::from_str_radix(&h[2 * i..2 * i + 2], 16).unwrap())
                        .collect(),
                ),
                _ => None,
            },
            _ => None,
        };
        if folder_here {
            if std::path::Path::new(&full).is_file() {
                std::fs::remove_file(&full).map_err(io)?;
            }
            std::fs::create_dir_all(&full).map_err(io)?;
            continue;
        }
        match bytes {
            Some(t) => {
                std::fs::write(&full, &t).map_err(io)?;
                let when = std::time::UNIX_EPOCH + std::time::Duration::from_nanos(MTIME_NS as u64);
                std::fs::File::options()
                    .write(true)
                    .open(&full)
                    .and_then(|f| {
                        f.set_times(std::fs::FileTimes::new().set_accessed(when).set_modified(when))
                    })
                    .map_err(io)?;
            }
            _ => {
                if std::path::Path::new(&full).exists() {
                    std::fs::remove_file(&full).map_err(io)?;
                }
            }
        }
    }
    Ok(())
}

fn request_case(args: &[Json], files: &mut Files) -> Result<Json> {
    let a = |i| arg(args, i);
    let folder = string(&a(0))?.to_string();
    write_files(&folder, &a(1))?;
    let v313 = int(&a(5))? >= 13;
    let req_schema = Json::Obj(vec![(
        "$file".into(),
        Json::str("oncemore/build-request.schema.json"),
    )]);
    let proj_schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
    let req_schema = files.resolve(&req_schema)?.clone();
    let proj_schema = files.resolve(&proj_schema)?.clone();
    let host = build::Disk;
    let full = build::join(&folder, string(&a(2))?);
    let (req, path) = match request::read_request(&full, &req_schema, &host, v313)? {
        Err(r) => return Ok(Json::Obj(vec![("read".into(), refused(r))])),
        Ok(x) => x,
    };
    let tok = request::token(&req, &path, &host)?;
    let mut facts = obj_items(&a(3));
    json::set(&mut facts, "path", Json::str(&path));
    let facts = Json::Obj(facts);
    let mut confirmed = vec![];
    for given in a(4).as_arr().cloned().unwrap_or_default() {
        let given = if given.as_str() == Some("{token}") {
            Json::str(&tok)
        } else {
            given
        };
        confirmed.push(match request::confirm_refusal(&path, &given, &tok) {
            Some(r) => refused(r),
            None => match built(&request::to_project(&req)?, &facts, &proj_schema)? {
                Err(e) => Json::Obj(vec![
                    ("class".into(), Json::str("ProjectError")),
                    ("error".into(), e.get("error").unwrap().clone()),
                    ("issues".into(), e.get("issues").unwrap().clone()),
                ]),
                Ok(p) => Json::Obj(vec![
                    (
                        "titles".into(),
                        Json::Arr(p.titles.iter().map(|t| Json::str(&t.id)).collect()),
                    ),
                    (
                        "menus".into(),
                        Json::Arr(p.menus.iter().map(|m| Json::str(&m.id)).collect()),
                    ),
                    (
                        "warnings".into(),
                        Json::Arr(p.warnings.iter().map(|w| Json::str(w)).collect()),
                    ),
                ]),
            },
        });
    }
    Ok(Json::Obj(vec![
        ("read".into(), req.clone()),
        ("path".into(), Json::Str(path)),
        ("project".into(), request::to_project(&req)?),
        ("token".into(), Json::Str(tok)),
        (
            "chapters".into(),
            Json::Arr(
                request::expected_chapters(&req)?
                    .into_iter()
                    .map(Json::Int)
                    .collect(),
            ),
        ),
        ("confirmed".into(), Json::Arr(confirmed)),
    ]))
}

fn chapter_json(c: &[(f64, Option<String>)]) -> Json {
    Json::Arr(
        c.iter()
            .map(|(t, n)| Json::Arr(vec![Json::Float(*t), n.as_deref().map_or(Json::Null, Json::str)]))
            .collect(),
    )
}

fn unhex(s: &str) -> Vec<u8> {
    (0..s.len() / 2)
        .map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap())
        .collect()
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

fn call(f: &str, args: &[Json], files: &mut Files) -> Result<Json> {
    // (the command line, step 7e: DECISIONS §417)
    if f.starts_with("cli.") {
        return paritycli::call(f, args);
    }
    let a = |i| arg(args, i);
    Ok(match f {
        "errors.issue" => {
            let params = obj_items(&a(3));
            errors::issue(a(0), a(1), a(2), params)
        }
        "errors.coded" => errors::coded(&a(0), &a(1)),
        "errors.exit_code" => match errors::exit_code(string(&a(0))?) {
            Some(c) => Json::Int(c),
            None => return raise("AttributeError", "no such error"),
        },
        "uops.dvd_mask" | "uops.bd_mask" => {
            let names = match a(0) {
                Json::Null => vec![],
                v => list(&v)?.clone(),
            };
            let m = if f == "uops.dvd_mask" {
                uops::dvd_mask(&names)?
            } else {
                uops::bd_mask(&names)?
            };
            Json::int_text(&m.to_string())
        }
        "navigation.compute" => {
            let mut buttons = Vec::new();
            for b in list(&a(0))? {
                let b = list(b)?;
                let r = list(&b[1])?;
                buttons.push((
                    b[0].clone(),
                    [r[0].f(), r[1].f(), r[2].f(), r[3].f()],
                    b[2].clone(),
                ));
            }
            navigation::compute(&buttons)
        }
        "schemalite.validate" => {
            let given = a(1);
            let schema = files.resolve(&given)?;
            schemalite::validate(&a(0), schema)?
        }
        "navscript.script" => script(args)?,
        "project.parse_time" => Json::Float(project::parse_time(&a(0))?),
        "project.format_time" => Json::Str(project::format_time(&a(0))?),
        "project.gop_limits" => {
            let (g, m) = project::gop_limits(list(&a(0))?)?;
            Json::Arr(vec![Json::Int(g), Json::Int(m)])
        }
        "project.keyframe_plan" => {
            let frames: Result<Vec<i64>> = list(&a(0))?.iter().map(int).collect();
            let keys = project::keyframe_plan(&frames?, list(&a(1))?)?;
            Json::Arr(keys.into_iter().map(Json::Int).collect())
        }
        "project.frame_at" => project::frame_at(&a(0), list(&a(1))?)?,
        "project.thumb_time" => {
            let chapters: Result<Vec<Num>> = list(&a(0))?.iter().map(num).collect();
            project::thumb_time(&chapters?, int(&a(1))?, num(&a(2))?, opt_num(&a(3))?)?.json()
        }
        "project.chapter_points" => {
            let (k, m) = project::chapter_points(list(&a(0))?, list(&a(1))?)?;
            Json::Arr(vec![floats(&k), floats(&m)])
        }
        "project.parse_bitrate" => project::parse_bitrate(&a(0))?,
        "project.parse_action" => project::parse_action(string(&a(0))?)?,
        "project.page_id" => Json::Str(project::page_id(string(&a(0))?, &a(1))),
        "project.limits" => {
            let fmt0 = a(0);
            let fmt = string(&fmt0)?;
            Json::Arr(vec![
                Json::Int(project::title_limit(fmt)),
                Json::Int(project::chapter_limit(fmt)),
                Json::Int(project::audio_track_limit(fmt)),
                Json::Int(project::angle_limit(fmt)),
            ])
        }
        "project.input_limits" => {
            let given = a(0);
            project::input_limits(files.resolve(&given)?)?
        }
        "project.clip_starts" => floats(&project::clip_starts(list(&a(0))?)),
        "project.source_at" => project::source_at(&a(0), num(&a(1))?)?,
        "project.button_times" => floats(&project::button_times(&shown(&a(0))?)),
        "project.button_stretches" => Json::Arr(
            project::button_stretches(&shown(&a(0))?)
                .into_iter()
                .map(|(x, y)| Json::Arr(vec![Json::Float(x), y.map(Json::Float).unwrap_or(Json::Null)]))
                .collect(),
        ),
        "project.one_line" => match a(0) {
            Json::Str(s) => Json::Str(project::one_line(&s)),
            other => other,
        },
        "project.picture_label" => match a(0) {
            Json::Str(s) => Json::Str(project::picture_label(&s)),
            other => other,
        },
        "project.safe_margin" => project::safe_margin(num(&a(0))?)?,
        "project.nav_row" => Json::Int(project::nav_row(num(&a(0))?, num(&a(1))?, num(&a(2))?)?),
        "project.heading_y" => Json::Int(project::heading_y(num(&a(0))?)?),
        "project.chapter_grid" => {
            let kw = a(0);
            let g = |k: &str, d: Json| kw.get(k).cloned().unwrap_or(d);
            let grid = project::GridArgs {
                per_page: g("per_page", Json::Null),
                width: int(&g("width", Json::Null))?,
                height: int(&g("height", Json::Null))?,
                margin: match g("margin", Json::Null) {
                    Json::Null => None,
                    m => Some(int(&m)?),
                },
                label_size: num(&g("label_size", Json::Int(22)))?,
                heading_size: num(&g("heading_size", Json::Int(32)))?,
                nav_size: num(&g("nav_size", Json::Int(26)))?,
                lines: int(&g("lines", Json::Int(1)))?,
                line_pitch: opt_num(&g("line_pitch", Json::Null))?,
                tall: num(&g("tall", Json::Float(1.45)))?,
                labels: g("labels", Json::Bool(true)).truthy(),
            };
            project::chapter_grid(&grid)?
        }
        "typeset.wrap" => {
            let width = match a(2) {
                Json::Null => None,
                w => Some(w.f()),
            };
            let m = measure(string(&a(1))?);
            Json::Str(typeset::wrap(string(&a(0))?, &m, width))
        }
        "project.build" => {
            // (both read once and kept: a case's data may be a file too)
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            let given = a(0);
            files.resolve(&schema)?;
            files.resolve(&given)?;
            fn cached<'a>(cache: &'a HashMap<String, Json>, v: &'a Json) -> &'a Json {
                match v.get("$file") {
                    Some(Json::Str(p)) => &cache[p],
                    _ => v,
                }
            }
            let (schema, data) = (cached(&files.cache, &schema), cached(&files.cache, &given));
            build_case(data, &a(1), schema)?
        }
        _ if f.starts_with("author.") || f.starts_with("graph.") || f.starts_with("simulate.") => {
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            let given = a(0);
            files.resolve(&schema)?;
            files.resolve(&given)?;
            fn cached<'a>(cache: &'a HashMap<String, Json>, v: &'a Json) -> &'a Json {
                match v.get("$file") {
                    Some(Json::Str(p)) => &cache[p],
                    _ => v,
                }
            }
            let (schema, data) = (cached(&files.cache, &schema), cached(&files.cache, &given));
            let facts = a(1);
            match built(data, &facts, schema)? {
                Err(e) => e,
                Ok(p) => match f {
                    "author.commands" => author_case(&p, &facts)?,
                    "graph.build" => {
                        let g = graph::build(&p)?;
                        let r = graph::reachable(&g);
                        Json::Obj(vec![
                            ("build".into(), g),
                            (
                                "reachable".into(),
                                Json::Arr(r.into_iter().map(Json::Str).collect()),
                            ),
                            ("check".into(), graph::check(&p, true)?),
                            ("plain".into(), graph::check(&p, false)?),
                        ])
                    }
                    "simulate.run" => simulate_case(&p, &facts, &a(2), &a(3), &a(4))?,
                    _ => return raise("NameError", format!("no function {f}")),
                },
            }
        }
        "project.label_format" => Json::Str(build::chapter_label(string(&a(0))?, int(&a(1))?)?),
        "project.page_format_ok" => Json::Bool(build::page_format_ok(string(&a(0))?)?),
        "project.normalize_label" => Json::Str(build::normalize_label(string(&a(0))?)),
        "project.whole" => Json::Str(oncemore_core::unicode::whole(string(&a(0))?)),
        "project.disc_name" => match build::disc_name(string(&a(0))?) {
            Some(n) => Json::Str(n),
            None => Json::Null,
        },
        "subtitles.timecode_seconds" => {
            Json::Float(subtitles::timecode_seconds(string(&a(0))?, string(&a(1))?)?)
        }
        "lpcmfix.fix_file" => {
            // (the file is the input's copy at the output path, {impl} named "rs")
            let out = string(&a(1))?.replace("{impl}", "rs");
            if let Json::Str(src) = a(0) {
                if let Err(e) = std::fs::copy(&src, &out) {
                    return raise("OSError", e.to_string());
                }
            }
            Json::Int(lpcmfix::fix_file(&out, int(&a(2))?)? as i64)
        }
        "json.loads" => {
            let given = a(0);
            let text = string(&given)?;
            match pyjson::loads(text, int(&a(1))? >= 13)? {
                Ok(v) => Json::Obj(vec![("value".into(), v)]),
                Err(f) => match f.located(text) {
                    Ok((msg, line, col)) => {
                        let pos = match f {
                            pyjson::Fail::Decode(_, p) => p,
                            _ => 0,
                        };
                        Json::Obj(vec![(
                            "decode".into(),
                            Json::Arr(vec![
                                Json::Str(msg),
                                Json::Int(pos as i64),
                                Json::Int(line as i64),
                                Json::Int(col as i64),
                            ]),
                        )])
                    }
                    Err(m) => return raise("ValueError", m),
                },
            }
        }
        "request.request" => return request_case(args, files),
        "space.disk_usage" => match space::disk_usage(a(0).as_str().unwrap()) {
            Some((total, used, free)) => Json::Arr(vec![Json::Int(total), Json::Int(used), Json::Int(free)]),
            None => Json::Null,
        },
        "space.gb" => Json::Str(space::gb(py::to_float(&a(0))?)),
        "space.check" => {
            struct Disks(Json);
            impl Host for Disks {
                fn is_file(&self, _: &str) -> bool {
                    false
                }
                fn exists(&self, p: &str) -> bool {
                    self.0.has(p)
                }
                fn is_dir(&self, p: &str) -> bool {
                    self.0.has(p)
                }
                fn home(&self) -> String {
                    "/".into()
                }
                fn font(&self) -> Option<&Font> {
                    None
                }
                fn slideshow_path(&self, base: &str, _: &Slideshow, _: &Disc) -> String {
                    base.into()
                }
                fn device(&self, p: &str) -> Option<u64> {
                    match self.0.get(p).and_then(|d| d.get("dev")) {
                        Some(Json::Int(i)) => Some(*i as u64),
                        _ => None,
                    }
                }
                fn free_space(&self, p: &str) -> Option<i64> {
                    match self.0.get(p).and_then(|d| d.get("free")) {
                        Some(Json::Int(i)) => Some(*i),
                        _ => None,
                    }
                }
            }
            let needs: Vec<(String, Json, String)> = a(0)
                .as_arr()
                .unwrap()
                .iter()
                .map(|n| {
                    let n = n.as_arr().unwrap();
                    (
                        n[0].as_str().unwrap().to_string(),
                        n[1].clone(),
                        n[2].as_str().unwrap().to_string(),
                    )
                })
                .collect();
            let mut warnings = vec![];
            let mut out = match try_(space::check(&needs, &Disks(a(1)), &mut warnings)) {
                Json::Obj(items) => items,
                _ => unreachable!(),
            };
            out.push((
                "warnings".into(),
                Json::Arr(warnings.into_iter().map(Json::Str).collect()),
            ));
            Json::Obj(out)
        }
        "layerbreak.read" => {
            let ifos: layerbreak::Ifos = obj_items(&a(0))
                .into_iter()
                .map(|(k, v)| (k, unhex(v.as_str().unwrap())))
                .collect();
            let total = int(&a(1))?;
            let ints = |v: Vec<i64>| Json::Arr(v.into_iter().map(Json::Int).collect());
            let mut out = vec![(
                "cells".to_string(),
                Json::Obj(
                    ifos.iter()
                        .filter(|(k, _)| k != "VIDEO_TS.IFO")
                        .map(|(k, v)| {
                            let r = layerbreak::chapter_cells(v, "the titleset IFO").map(|c| {
                                Json::Arr(c.into_iter().map(|(a, b, s)| ints(vec![a, b, s])).collect())
                            });
                            (k.clone(), try_(r))
                        })
                        .collect(),
                ),
            )];
            out.push((
                "bases".into(),
                try_(
                    layerbreak::vts_bases(&ifos)
                        .map(|b| Json::Arr(b.into_iter().map(|(v, s)| ints(vec![v, s])).collect())),
                ),
            ));
            let found = layerbreak::chapters(&ifos);
            out.push((
                "chapters".into(),
                try_(
                    found
                        .clone()
                        .map(|c| Json::Arr(c.into_iter().map(|x| ints(x.to_vec())).collect())),
                ),
            ));
            if let Ok(found) = found {
                let list: Vec<Vec<Json>> = found
                    .iter()
                    .map(|c| c.iter().map(|&x| Json::Int(x)).collect())
                    .collect();
                let want = a(2);
                let picked = layerbreak::pick(&list, total, want.as_arr().map(|w| &w[..]), a(3).truthy());
                out.push((
                    "pick".into(),
                    try_(picked.map(|(c, s, sh)| Json::Arr(vec![c, Json::Int(s), Json::Int(sh)]))),
                ));
                out.push((
                    "problems".into(),
                    Json::Arr(
                        found
                            .iter()
                            .map(|c| layerbreak::problem(c[3], total).map_or(Json::Null, Json::Str))
                            .collect(),
                    ),
                ));
            }
            out.push(("needed".into(), Json::Bool(layerbreak::needed(total))));
            Json::Obj(out)
        }
        "chapterfile.read" => {
            let given = a(0);
            let text = string(&given)?;
            let fps = a(2).as_arr().cloned().unwrap_or_default();
            let parsed = chapterfile::parse(text, a(1).as_str());
            let mut out = vec![
                ("detect".to_string(), Json::str(chapterfile::detect(text))),
                (
                    "parse".to_string(),
                    try_(
                        parsed
                            .clone()
                            .map(|(c, f)| Json::Arr(vec![chapter_json(&c), Json::Str(f)])),
                    ),
                ),
            ];
            if let Ok((chapters, _)) = parsed {
                let writes = ["text", "ogm", "xml", "srt"]
                    .iter()
                    .map(|f| try_(chapterfile::write(&chapters, f).map(Json::Str)))
                    .collect();
                out.push(("write".into(), Json::Arr(writes)));
                out.push(("entries".into(), try_(chapterfile::entries(&chapters, &fps))));
            }
            Json::Obj(out)
        }
        "chapterfile.decode" => Json::Str(chapterfile::decode(&unhex(string(&a(0))?))?),
        "chapterfile.keep_frame" => Json::Float(chapterfile::keep_frame(
            py::to_float(&a(0))?,
            a(1).as_arr().unwrap(),
        )?),
        "chapterfile.clock" => {
            let digits = if a(1) == Json::Null { 3 } else { int(&a(1))? as u32 };
            Json::Str(chapterfile::clock(py::to_float(&a(0))?, digits)?)
        }
        "presets.list" => presets::list_presets(a(0).as_str()),
        "presets.project" => presets::project(string(&a(0))?)?,
        "presets.new" => {
            let real = string(&a(0))?.replace("{impl}", "rs");
            let _ = std::fs::remove_dir_all(&real);
            let file = build::join(&real, "project.oncemore.json");
            if let Json::Str(text) = a(6) {
                std::fs::create_dir_all(&real).unwrap();
                std::fs::write(&file, text).unwrap();
            }
            let force = a(5).truthy();
            let mut out = match try_(presets::new(string(&a(1))?, &real, &a(2), &a(3), &a(4), force)) {
                Json::Obj(items) => items,
                _ => unreachable!(),
            };
            out.push((
                "file".into(),
                std::fs::read_to_string(&file)
                    .map(Json::Str)
                    .unwrap_or(Json::Null),
            ));
            out.push((
                "media".into(),
                Json::Bool(std::path::Path::new(&build::join(&real, "media")).is_dir()),
            ));
            json::parse(&json::dumps(&Json::Obj(out)).replace(&real, "{folder}"))?
        }
        "encodepresets.settings_of" => encodepresets::settings_of(&a(0))?,
        "encodepresets.document" => encodepresets::document(&a(0), &a(1)),
        "encodepresets.check" => {
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            let root = files.resolve(&schema)?.clone();
            encodepresets::check(&a(0), &root)?
        }
        "templates.make_menu" => templates::make_menu(
            string(&a(0))?,
            &a(1),
            &a(2),
            &a(3),
            a(4).as_str() != Some("plain"),
        )?,
        "pulldown.soft_pulldown" => {
            let mut b = unhex(string(&a(0))?);
            let n = pulldown::soft_pulldown(&mut b);
            Json::Arr(vec![Json::Int(n), Json::Str(hex(&b))])
        }
        "pulldown.patch_file" | "pulldown.progressive" => {
            let template = string(&a(1))?.to_string();
            let out = template.replace("{impl}", "rs");
            if let Err(e) = std::fs::copy(string(&a(0))?, &out) {
                return raise("OSError", e.to_string());
            }
            let mut r = try_(
                if f == "pulldown.patch_file" {
                    pulldown::patch_file(&out)
                } else {
                    pulldown::progressive_program_stream(&out)
                }
                .map(Json::Int)
                // (the copy's path, as it was given)
                .map_err(|mut e| {
                    e.message = e.message.replace(&out, &template);
                    e
                }),
            );
            if a(2) != Json::Bool(false) {
                let hex = sha256::file_hex(&out).unwrap_or_else(|_| sha256::hex_of(b""));
                if let Json::Obj(items) = &mut r {
                    items.push(("sha256".into(), Json::Str(hex)));
                }
            }
            r
        }
        "typeset.wide" => Json::Bool(typeset::wide(string(&a(0))?.chars().next().unwrap_or('\0'))),
        // step 8c (DECISIONS §421)
        _ if parity8c::STEP8C.iter().any(|p| f.starts_with(p)) => return parity8c::call(f, args),
        // step 7a (DECISIONS §413)
        _ if parity7a::STEP7A.iter().any(|p| f.starts_with(p)) => return parity7a::call(f, args),
        // step 7b (DECISIONS §414)
        _ if STEP7B.iter().any(|p| f.starts_with(p)) => return parity7b::call(f, args),
        // step 7c (DECISIONS §415): the library crates
        _ if f.starts_with("libs.") => {
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            files.resolve(&schema)?;
            let schema = &files.cache["oncemore/project.schema.json"];
            return parity7c::call(f, args, &|data, facts| built(data, facts, schema));
        }
        // step 8a (DECISIONS §419): the menu renderer
        _ if parity8a::STEP8A.iter().any(|p| f.starts_with(p)) => {
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            files.resolve(&schema)?;
            let schema = &files.cache["oncemore/project.schema.json"];
            return parity8a::call(f, args, &|data, facts| built(data, facts, schema));
        }
        // step 8b (DECISIONS §420): bluray and burn
        _ if parity8b::STEP8B.iter().any(|p| f.starts_with(p)) => {
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            files.resolve(&schema)?;
            let schema = &files.cache["oncemore/project.schema.json"];
            return parity8b::call(f, args, &|data, facts| built(data, facts, schema));
        }
        // step 8f (DECISIONS §423): the library hooks and the build
        _ if f.starts_with("hooks.") || f.starts_with("dvdbuild.") || f.starts_with("bdbuild.") => {
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            files.resolve(&schema)?;
            let schema = &files.cache["oncemore/project.schema.json"];
            parity8f_build::set_schema(schema);
            return parity8f::call(f, args, &|data, facts| built(data, facts, schema));
        }
        _ if STEP6.iter().any(|p| f.starts_with(p)) => {
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            files.resolve(&schema)?;
            let schema = &files.cache["oncemore/project.schema.json"];
            return parity6::call(f, args, &|data, facts| built(data, facts, schema));
        }
        _ => {
            // (the project schema read once, only for the functions that check against it)
            let schema = Json::Obj(vec![("$file".into(), Json::str("oncemore/project.schema.json"))]);
            let root = if f == "project.load" || f == "encodepresets.library" || f == "splitdisc.split" {
                files.resolve(&schema)?
            } else {
                &Json::Null
            };
            if ["fontfaces.", "psd.", "splitdisc."].iter().any(|p| f.starts_with(p)) {
                return parity5::call(f, args, root);
            }
            return parity4::call(f, args, root);
        }
    })
}

/// the parity6 driver's modules
const STEP6: [&str; 16] = [
    "report.", "scenes.", "soundlevels.", "avchd.", "iso.command", "iso.entries", "iso.make", "clips.",
    "slideshow.", "videots.", "titlebuttons.", "linkfx.", "bdmenu.", "convertmenu.", "printables.", "psdmenu.",
];

/// the parity7b driver's modules (step 7b, DECISIONS §414)
const STEP7B: [&str; 6] = ["discimage.", "discread.", "usertemplates.", "userstyles.", "batch.", "update."];

fn main() {
    let argv: Vec<String> = std::env::args().collect();
    // -- step 7d: `oncemore-core gui`, the GUI server (DECISIONS §416) --
    if argv.get(1).map(String::as_str) == Some("gui") {
        std::process::exit(oncemore_core::gui::main(&argv[2..]));
    }
    // -- end of step 7d --
    // (a disc read back, for the tests: DECISIONS §491, check)
    if argv.get(1).map(String::as_str) == Some("tried") {
        std::process::exit(oncemore_core::tried::show::main(&argv[2..]));
    }
    // (the command line, step 7e: DECISIONS §417)
    if let Some(code) = paritycli::entry(&argv) {
        std::process::exit(code);
    }
    // (left out of the app's build, and all it leads to with it: §505)
    if !cfg!(feature = "parity") || argv.len() != 3 || argv[1] != "parity" {
        eprintln!("usage: oncemore-core parity CASES.json");
        std::process::exit(2);
    }
    let text = std::fs::read_to_string(&argv[2]).expect("cannot read the cases");
    let cases = json::parse(&text).expect("the cases are not JSON");
    let mut files = Files {
        cache: HashMap::new(),
    };
    let stdout = std::io::stdout();
    let mut out = std::io::BufWriter::new(stdout.lock());
    for case in cases.as_arr().expect("the cases are not a list") {
        let f = case.get("fn").and_then(Json::as_str).unwrap_or("");
        let args = case
            .get("args")
            .and_then(Json::as_arr)
            .cloned()
            .unwrap_or_default();
        let line = match call(f, &args, &mut files) {
            Ok(v) => Json::Obj(vec![("ok".into(), v)]),
            Err(e) => raised(&e),
        };
        writeln!(out, "{}", json::dumps(&line)).unwrap();
    }
}
