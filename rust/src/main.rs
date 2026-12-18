//! The parity driver: `oncemore-core parity CASES.json` runs each case
//! (a function of the ported modules and its arguments) and prints one
//! line a case, {"ok": result} or {"raise": class, "message": str(e)},
//! as tests/parity_cli.py prints it for the Python package.

use std::collections::HashMap;
use std::io::Write;

use oncemore_core::build::{self, Built, Host};
use oncemore_core::errors::{self, raise, PyErr, Result};
use oncemore_core::json::{self, Json};
use oncemore_core::labels::Font;
use oncemore_core::model::{Disc, Slideshow};
use oncemore_core::navscript::{self, Env};
use oncemore_core::py::Num;
use oncemore_core::{lpcmfix, navigation, project, schemalite, subtitles, typeset, uops};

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
    let expanded = navscript::expand(&stmts, &regs, &|a| format!("<{a}>;"))?;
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
    Json::Obj(vec![
        ("raise".into(), Json::str(&e.kind)),
        ("message".into(), Json::str(&e.message)),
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

fn build_case(data: &Json, facts: &Json, schema: &Json) -> Result<Json> {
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
            } => Json::Obj(vec![
                ("error".into(), Json::str(&message)),
                ("code".into(), Json::str(&code)),
                ("params".into(), Json::Obj(vec![])),
                ("issues".into(), Json::Arr(issues)),
            ]),
            Built::Project(p) => Json::Obj(vec![
                ("project".into(), p.to_json()),
                ("derived".into(), build::derived(&p)?),
            ]),
        },
    )
}

fn call(f: &str, args: &[Json], files: &mut Files) -> Result<Json> {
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
        "project.label_format" => Json::Str(build::chapter_label(string(&a(0))?, int(&a(1))?)?),
        "project.page_format_ok" => Json::Bool(build::page_format_ok(string(&a(0))?)?),
        "project.normalize_label" => Json::Str(build::normalize_label(string(&a(0))?)),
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
        "typeset.wide" => Json::Bool(typeset::wide(string(&a(0))?.chars().next().unwrap_or('\0'))),
        _ => return raise("NameError", format!("no function {f}")),
    })
}

fn main() {
    let argv: Vec<String> = std::env::args().collect();
    if argv.len() != 3 || argv[1] != "parity" {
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
