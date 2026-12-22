//! The parity driver's functions of step 5 (DECISIONS §406): fontfaces,
//! psd and splitdisc, as tests/rust_parity_cli.py calls them for the
//! Python package.

use std::cell::RefCell;

use oncemore_core::build::Host;
use oncemore_core::errors::{raise, PyErr, Result};
use oncemore_core::fontfaces::{self, Fc, Font};
use oncemore_core::json::{self, Json};
use oncemore_core::labels::Font as LabelFont;
use oncemore_core::model::{Disc, Project, Slideshow};
use oncemore_core::sha256::Sha256;
use oncemore_core::splitdisc::{self, Seconds};
use oncemore_core::{project, psd, pypath};

use crate::parity4::{arg, err_json, hex, int, string, unhex};

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn num(v: &Json) -> f64 {
    v.f()
}

/// {"ok": v} or {"raise", "message"} (an error's hint, after a NUL, left out)
fn tried(r: Result<Json>) -> Json {
    match r {
        Ok(v) => obj(vec![("ok", v)]),
        Err(mut e) => {
            if let Some((m, _)) = e.message.split_once('\0') {
                e.message = m.to_string();
            }
            err_json(&e)
        }
    }
}

fn digest(b: &[u8]) -> Json {
    let mut h = Sha256::new();
    h.update(b);
    Json::Arr(vec![Json::Int(b.len() as i64), Json::Str(h.hex())])
}

fn floats(v: &[f64]) -> Json {
    Json::Arr(v.iter().map(|&x| Json::Float(x)).collect())
}

// -- fontfaces --------------------------------------------------------------------

fn font_case(path: &str, probes: &Json) -> Result<Json> {
    let f = Font::open(path)?;
    let list = |k: &str| probes.get(k).and_then(Json::as_arr).cloned().unwrap_or_default();
    let chars = probes.get("chars").and_then(Json::as_str).unwrap_or("");
    let glyphs = chars.chars().map(|c| tried(f.glyph(c).map(Json::Int))).collect();
    let advances = list("glyphs").iter().map(|g| tried(int(g).and_then(|g| f.advance(g)).map(Json::Int))).collect();
    let kerns = list("pairs")
        .iter()
        .map(|p| {
            let p = p.as_arr().cloned().unwrap_or_default();
            tried((|| f.kern(int(&p[0])?, int(&p[1])?))().map(Json::Int))
        })
        .collect();
    let texts = list("texts");
    let offsets = texts
        .iter()
        .map(|t| {
            let t = t.as_arr().cloned().unwrap_or_default();
            tried(
                f.offsets(string(&t[0]).unwrap_or(""), num(&t[1]), num(&t[2]), t[3].truthy())
                    .map(|(o, w)| Json::Arr(vec![floats(&o), Json::Float(w)])),
            )
        })
        .collect();
    let cuts = texts
        .iter()
        .map(|t| {
            let t = t.as_arr().cloned().unwrap_or_default();
            tried(
                f.cut_widths(string(&t[0]).unwrap_or(""), num(&t[1]), string(&t[4]).unwrap_or(""), num(&t[2]), t[3].truthy())
                    .map(|w| floats(&w)),
            )
        })
        .collect();
    Ok(obj(vec![
        ("family", Json::Str(f.family.clone())),
        ("subfamily", Json::Str(f.subfamily.clone())),
        ("weight", Json::Int(f.weight)),
        ("italic", Json::Bool(f.italic)),
        ("bold", Json::Bool(f.bold)),
        ("upem", Json::Int(f.upem)),
        ("glyphs", Json::Arr(glyphs)),
        ("advances", Json::Arr(advances)),
        ("kerns", Json::Arr(kerns)),
        ("extent", tried(f.extent().map(|(a, d)| floats(&[a, d])))),
        ("line_height", tried(f.line_height().map(Json::Float))),
        ("offsets", Json::Arr(offsets)),
        ("cut_widths", Json::Arr(cuts)),
    ]))
}

/// fc-list as the case gives it: not there (null), its output, or a failure
struct CaseFc {
    spec: Json,
    asked: RefCell<Vec<Json>>,
}

impl Fc for CaseFc {
    fn list(&self, family: &str) -> Option<std::result::Result<String, ()>> {
        if self.spec == Json::Null {
            return None;
        }
        self.asked.borrow_mut().push(Json::Arr(vec![Json::Str(format!(":family={family}")), Json::str("file")]));
        if self.spec.has("error") {
            return Some(Err(()));
        }
        Some(Ok(self.spec.get("out").and_then(Json::as_str).unwrap_or("").to_string()))
    }
}

fn faces_case(args: &[Json]) -> Result<Json> {
    let path = string(&arg(args, 0))?.to_string();
    let fc = CaseFc { spec: arg(args, 1), asked: RefCell::new(vec![]) };
    let found = tried(fontfaces::faces(&path, &fc).map(|v| {
        Json::Arr(v.into_iter().map(|((b, i), p)| Json::Arr(vec![Json::Bool(b), Json::Bool(i), Json::Str(p)])).collect())
    }));
    let asked = fc.asked.borrow().clone();
    let one = tried(
        fontfaces::face(&path, arg(args, 2).truthy(), arg(args, 3).truthy(), &fc).map(|p| p.map_or(Json::Null, Json::Str)),
    );
    let asked2 = fc.asked.borrow()[asked.len()..].to_vec();
    Ok(obj(vec![("faces", found), ("asked", Json::Arr(asked)), ("face", one), ("asked2", Json::Arr(asked2))]))
}

// -- psd ----------------------------------------------------------------------------

fn psd_layer(doc: &psd::Document, i: usize) -> Json {
    let l = &doc.records[i];
    let opt_i = |v: Option<i64>| v.map_or(Json::Null, Json::Int);
    let mask = match &l.mask {
        None => Json::Null,
        Some(m) => obj(vec![
            ("bounds", Json::Arr(vec![Json::Int(m.left), Json::Int(m.top), Json::Int(m.right), Json::Int(m.bottom)])),
            ("size", Json::Arr(vec![Json::Int(m.width()), Json::Int(m.height())])),
            ("default", Json::Int(m.default_color as i64)),
            ("flags", Json::Int(m.flags as i64)),
            ("relative", Json::Bool(m.relative)),
            ("disabled", Json::Bool(m.disabled)),
            ("data", tried(doc.mask_data(i).map(|d| d.map_or(Json::Null, |d| digest(&d))))),
        ]),
    };
    obj(vec![
        ("index", Json::Int(l.index as i64)),
        ("name", Json::Str(l.name.clone())),
        ("kind", Json::str(l.kind)),
        ("visible", Json::Bool(l.visible)),
        ("opacity", Json::Int(l.opacity as i64)),
        ("fill_opacity", Json::Int(l.fill_opacity as i64)),
        ("blend_mode", Json::Str(l.blend_mode.clone())),
        ("clipping", Json::Bool(l.clipping)),
        ("flags", Json::Int(l.flags as i64)),
        ("bounds", Json::Arr(vec![Json::Int(l.left), Json::Int(l.top), Json::Int(l.right), Json::Int(l.bottom)])),
        ("size", Json::Arr(vec![Json::Int(l.width()), Json::Int(l.height())])),
        ("empty", Json::Bool(l.is_empty())),
        ("group", Json::Bool(l.is_group())),
        ("folder", opt_i(l.folder)),
        ("folder_open", l.folder_open().map_or(Json::Null, Json::Bool)),
        ("layer_id", l.layer_id.map_or(Json::Null, |v| Json::Int(v as i64))),
        ("effective_visible", Json::Bool(doc.effective_visible(i))),
        ("path", Json::Arr(doc.path(i).into_iter().map(Json::Str).collect())),
        ("children", Json::Arr(l.children.iter().map(|&c| Json::Int(c as i64)).collect())),
        ("parent", l.parent.map_or(Json::Null, |p| Json::Int(p as i64))),
        ("walk", Json::Arr(doc.walk_layer(i).into_iter().map(|c| Json::Int(c as i64)).collect())),
        ("info", Json::Arr(l.info.iter().map(|(k, v)| Json::Arr(vec![Json::Str(hex(k)), digest(v)])).collect())),
        (
            "channels",
            Json::Arr(
                l.channels
                    .iter()
                    .map(|(c, comp, d)| Json::Arr(vec![Json::Int(*c), Json::Int(*comp as i64), Json::Int(d.len() as i64)]))
                    .collect(),
            ),
        ),
        ("mask", mask),
        ("rgba", tried(doc.rgba(i).map(|b| digest(&b)))),
    ])
}

fn psd_case(source: &Json, names: &Json, png: bool) -> Result<Json> {
    let read = match source.get("hex") {
        Some(h) => psd::read_bytes(&unhex(string(h)?)),
        None => psd::read_path(string(source.get("path").unwrap_or(&Json::Null))?),
    };
    let doc = match read {
        Ok(d) => d,
        Err(e) if e.kind == "PsdError" => {
            let (m, h) = match e.message.split_once('\0') {
                Some((m, h)) => (m.to_string(), Json::str(h)),
                None => (e.message.clone(), Json::Null),
            };
            return Ok(obj(vec![("class", Json::str("PsdError")), ("message", Json::Str(m)), ("hint", h)]));
        }
        Err(e) => return Err(e),
    };
    let idx = |v: Vec<usize>| Json::Arr(v.into_iter().map(|i| Json::Int(i as i64)).collect());
    let composite = doc.composite();
    let png_out = match (&composite, png) {
        (Ok(Some(c)), true) => tried(psd::png_bytes(doc.width, doc.height, c).map(|b| digest(&b))),
        _ => Json::Null,
    };
    let finds = names
        .as_arr()
        .cloned()
        .unwrap_or_default()
        .iter()
        .map(|n| doc.find(n.as_str().unwrap_or("")).map_or(Json::Null, |i| Json::Int(i as i64)))
        .collect();
    Ok(obj(vec![
        ("version", Json::Int(doc.version as i64)),
        ("width", Json::Int(doc.width)),
        ("height", Json::Int(doc.height)),
        ("depth", Json::Int(doc.depth)),
        ("channels", Json::Int(doc.channels)),
        ("color_mode", Json::Int(doc.color_mode)),
        ("color_mode_name", Json::Str(doc.color_mode_name())),
        ("is_psb", Json::Bool(doc.is_psb())),
        ("merged_alpha_flag", Json::Bool(doc.merged_alpha_flag)),
        ("resources", Json::Arr(doc.resources.iter().map(|(k, v)| Json::Arr(vec![Json::Int(*k as i64), digest(v)])).collect())),
        ("global_info", Json::Arr(doc.global_info.iter().map(|(k, v)| Json::Arr(vec![Json::Str(hex(k)), digest(v)])).collect())),
        (
            "merged",
            doc.merged.as_ref().map_or(Json::Null, |(c, d)| Json::Arr(vec![Json::Int(*c as i64), Json::Int(d.len() as i64)])),
        ),
        ("layers", idx(doc.layers.clone())),
        ("walk", idx(doc.walk())),
        ("records", Json::Arr((0..doc.records.len()).map(|i| psd_layer(&doc, i)).collect())),
        (
            "guides",
            tried(Ok(Json::Arr(
                doc.guides().into_iter().map(|(k, p)| Json::Arr(vec![Json::str(k), Json::Float(p)])).collect(),
            ))),
        ),
        ("transparency", tried(Ok(Json::Bool(doc.has_transparency())))),
        ("composite", tried(composite.map(|c| c.map_or(Json::Null, |c| digest(&c))))),
        ("png", png_out),
        ("find", Json::Arr(finds)),
    ]))
}

// -- splitdisc ------------------------------------------------------------------------

/// The computer's own files, with no menu font and the slideshow's file
/// as the driver names it (the Python driver patches the same two).
pub(crate) struct RealFiles;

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
    fn font(&self) -> Option<&LabelFont> {
        None
    }
    fn slideshow_path(&self, base: &str, show: &Slideshow, disc: &Disc) -> String {
        format!("slideshow:{base}:{}:{}:{}", show.slides.len(), disc.standard, disc.aspect)
    }
}

fn seconds_of(v: &Json) -> Seconds {
    Seconds(match v {
        Json::Obj(items) => items.iter().map(|(k, x)| (k.clone(), x.f())).collect(),
        _ => vec![],
    })
}

fn generated_of(v: &Json) -> splitdisc::Generated {
    match v {
        Json::Obj(items) => items
            .iter()
            .map(|(k, x)| (k.clone(), x.as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect()))
            .collect(),
        _ => vec![],
    }
}

/// An OncemoreError (or ProjectError) as the Python driver prints it.
fn refused(e: &PyErr) -> Option<Json> {
    if e.kind != "OncemoreError" && e.kind != "ProjectError" {
        return None;
    }
    let (m, x) = match e.message.split_once("\0\0") {
        Some((m, x)) => (m.to_string(), json::parse(x).unwrap_or(Json::Null)),
        None => (e.message.clone(), Json::Null),
    };
    let g = |k: &str| x.get(k).cloned().unwrap_or(Json::Null);
    let params = match g("params") {
        Json::Null => Json::Obj(vec![]),
        p => p,
    };
    Some(obj(vec![
        ("class", Json::Str(e.kind.clone())),
        ("message", Json::Str(m)),
        ("code", g("code")),
        ("params", params),
        ("hint", g("hint")),
        ("issues", g("issues")),
    ]))
}

fn refusals(r: Result<Json>) -> Result<Json> {
    match r {
        Ok(v) => Ok(v),
        Err(e) => refused(&e).map_or(Err(e), Ok),
    }
}

fn parse_time(v: &Json) -> Result<f64> {
    project::parse_time(v)
}

fn plan_case(args: &[Json]) -> Result<Json> {
    let data = arg(args, 0);
    let seconds = seconds_of(&arg(args, 1));
    let generated = generated_of(&arg(args, 2));
    let spec = arg(args, 3);
    let compensated = arg(args, 6).as_str() != Some("plain");
    let calls = RefCell::new(vec![]);
    let mut fits = |half: &Json, side: i64| -> Result<bool> {
        let titles = half.get("titles").and_then(Json::as_arr).cloned().unwrap_or_default();
        let ids: Vec<String> = titles.iter().map(|t| t.get("id").map(Json::to_str).unwrap_or_default()).collect();
        calls.borrow_mut().push(Json::Arr(vec![Json::Int(side), Json::Arr(ids.iter().map(|s| Json::str(s)).collect())]));
        let mut total = 0.0f64;
        for t in &titles {
            let a = parse_time(t.get("in").unwrap_or(&Json::Int(0)))?;
            let b = match t.get("out") {
                Some(o) => parse_time(o)?,
                None => seconds.0.iter().find(|(k, _)| Some(k.as_str()) == t.get("id").and_then(Json::as_str)).map_or(0.0, |x| x.1),
            };
            total += b - a;
        }
        let bad = spec.get("bad").and_then(Json::as_arr).cloned().unwrap_or_default();
        if ids.iter().any(|i| bad.iter().any(|b| b.as_str() == Some(i))) {
            return splitdisc::refuse(
                "invalid",
                &format!("disc {side} would not pass the project check (x)"),
                vec![("side", Json::Int(side)), ("detail", Json::str("x"))],
            );
        }
        Ok(total <= spec.get("cap").map_or(0.0, Json::f))
    };
    let r = splitdisc::plan(&data, &seconds, &generated, &mut fits, &arg(args, 4), &arg(args, 5), compensated);
    let out = refusals(r.map(|(cut, halves, notes)| {
        obj(vec![
            ("cut", splitdisc::cut_json(&cut)),
            ("halves", Json::Arr(halves)),
            ("notes", Json::Arr(notes.into_iter().map(Json::Str).collect())),
        ])
    }))?;
    Ok(obj(vec![("plan", out), ("calls", Json::Arr(calls.into_inner()))]))
}

/// build.inspect as the case makes it up: titles' lengths from the case
/// (a trimmed one's from its clip), a size of `rate` bytes a second, too
/// full past `capacity`, low past 80 % of it, broken titles refused.
struct CaseInspect(Json);

impl splitdisc::Inspect for CaseInspect {
    fn inspect(&self, p: &Project, unlimited: bool) -> Result<(Vec<(String, f64)>, Json)> {
        let spec = &self.0;
        let durations = spec.get("durations").cloned().unwrap_or(Json::Obj(vec![]));
        let broken = spec.get("broken").and_then(Json::as_arr).cloned().unwrap_or_default();
        let mut infos = vec![];
        let mut total = 0.0f64;
        for t in &p.titles {
            if broken.iter().any(|b| b.as_str() == Some(t.id.as_str())) {
                return Err(splitdisc::project_error(
                    "a title is broken",
                    "project_invalid",
                    vec![obj(vec![("path", Json::Str(format!("titles.{}", t.id))), ("message", Json::str("it is broken"))])],
                ));
            }
            let whole = durations.get(&t.id).map_or(60.0, Json::f);
            let d = if t.clips.is_empty() {
                whole
            } else {
                let mut d = 0.0f64;
                for c in &t.clips {
                    d += match c.hold {
                        Some(h) => h,
                        None => c.end.unwrap_or(whole) - c.start,
                    };
                }
                d
            };
            infos.push((t.id.clone(), d));
            total += d;
        }
        let rate = spec.get("rate").map_or(0, |r| int(r).unwrap_or(0));
        let est = (total * rate as f64) as i64;
        let cap = spec.get("capacity").map_or(0, |r| int(r).unwrap_or(0));
        if !unlimited && est > cap {
            return Err(splitdisc::project_error(&format!("{est} bytes do not fit in {cap}"), "not_fit", vec![]));
        }
        let warn = if est as f64 > cap as f64 * 0.8 {
            obj(vec![("t1", obj(vec![("code", Json::str("low_rate"))]))])
        } else {
            Json::Obj(vec![])
        };
        Ok((
            infos,
            obj(vec![
                ("total_seconds", Json::Float(total)),
                ("estimated_bytes", Json::Int(est)),
                ("capacity", Json::Int(cap)),
                ("video_bps", Json::Int(rate * 8)),
                ("warning_codes", warn),
            ]),
        ))
    }
}

fn write_tree(root: &str, files: &Json) {
    let _ = std::fs::remove_dir_all(root);
    std::fs::create_dir_all(root).unwrap();
    if let Json::Obj(items) = files {
        for (rel, data) in items {
            let p = pypath::join(root, rel);
            std::fs::create_dir_all(pypath::dirname(&p)).unwrap();
            match data {
                Json::Str(t) => std::fs::write(&p, t).unwrap(),
                _ => std::fs::create_dir_all(&p).unwrap(),
            }
        }
    }
}

fn read_tree(root: &str, rel: &str, out: &mut Vec<(String, Json)>) {
    let dir = pypath::join(root, rel);
    let mut names: Vec<String> = match std::fs::read_dir(&dir) {
        Ok(it) => it.filter_map(|e| e.ok().map(|e| e.file_name().to_string_lossy().into_owned())).collect(),
        Err(_) => return,
    };
    names.sort();
    for n in names {
        let r = if rel.is_empty() { n.clone() } else { format!("{rel}/{n}") };
        let p = pypath::join(root, &r);
        if std::path::Path::new(&p).is_dir() {
            read_tree(root, &r, out);
        } else if n == project::PROJECT_FILENAME {
            out.push((r, Json::Str(std::fs::read_to_string(&p).unwrap_or_default())));
        }
    }
}

fn split_case(args: &[Json], schema: &Json) -> Result<Json> {
    let root = string(&arg(args, 0))?.replace("{impl}", "rs");
    write_tree(&root, &arg(args, 1));
    let path = pypath::join(&root, string(&arg(args, 2))?);
    let into = arg(args, 3).as_str().map(|i| pypath::join(&root, i));
    let minor = int(&arg(args, 7)).unwrap_or(13);
    let inspect = CaseInspect(arg(args, 6));
    let s = splitdisc::Split { host: &RealFiles, inspect: &inspect, schema, compensated: minor >= 12, v313: minor >= 13 };
    let result = refusals(splitdisc::split(&s, &path, into.as_deref(), &arg(args, 4), arg(args, 5).truthy()));
    let result = match result {
        Ok(v) => obj(vec![("ok", v)]),
        Err(e) => err_json(&e),
    };
    let mut written = vec![];
    read_tree(&root, "", &mut written);
    let done = obj(vec![("result", result), ("written", Json::Obj(written))]);
    let quoted = json::dumps(&Json::Str(root.clone()));
    json::parse(&json::dumps(&done).replace(&quoted[1..quoted.len() - 1], "{folder}"))
}

pub fn call(f: &str, args: &[Json], schema: &Json) -> Result<Json> {
    let a = |i: usize| arg(args, i);
    Ok(match f {
        "fontfaces.font" => font_case(string(&a(0))?, &a(1))?,
        "fontfaces.faces" => faces_case(args)?,
        "psd.read" => psd_case(&a(0), &a(1), a(2).truthy())?,
        "psd.png_bytes" => digest(&psd::png_bytes(int(&a(0))?, int(&a(1))?, &unhex(string(&a(2))?))?),
        "splitdisc.cuts" => {
            let cuts = splitdisc::cuts(&a(0), &seconds_of(&a(1)), a(2).as_str() != Some("plain"))?;
            Json::Arr(cuts.iter().map(splitdisc::cut_json).collect())
        }
        "splitdisc.plan" => plan_case(args)?,
        "splitdisc.rebase" => {
            let paths: Vec<String> = a(1).as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect();
            splitdisc::rebase(&a(0), &paths, string(&a(2))?, string(&a(3))?)
        }
        "splitdisc.paths" => {
            let root = string(&a(2))?.replace("{impl}", "rs");
            write_tree(&root, &a(3));
            let path = pypath::join(&root, string(&a(1))?);
            let mut found = splitdisc::paths(&a(0), &path, &RealFiles);
            found.sort();
            found.dedup();
            Json::Arr(found.into_iter().map(Json::Str).collect())
        }
        "splitdisc.split" => split_case(args, schema)?,
        _ => return raise("NameError", format!("no function {f}")),
    })
}
