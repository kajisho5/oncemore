//! The parity driver of step 8f (DECISIONS §423): oncemore.captions and
//! oncemore.discimage on the library crates (`hooks.`), and the DVD build
//! of build.py (`dvdbuild.`, in parity8f_build.rs).
//!
//! `hooks.udfkit.image` and `hooks.dvdcc.captions` take the specs of step
//! 7c's `libs.udfkit.image` and `libs.dvdcc.captions` (the Python side is
//! the same replay, through oncemore.discimage and oncemore.captions); here
//! they go through the ported modules, `discimage::Crate` and
//! `captions::Crate`, where step 7c called the crates directly.

use std::fs;

use oncemore_core::captions::{self, Dvdcc};
use oncemore_core::discimage;
use oncemore_core::errors::{PyErr, Result};
use oncemore_core::json::{self, Json};
use oncemore_core::sha256::Sha256;

pub fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// The error as rust_parity_libs.raised prints it: OSError's kinds as "OSError".
pub fn raised(e: &PyErr) -> Json {
    let kind = match e.kind.as_str() {
        "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "NotADirectoryError" | "FileExistsError" => {
            "OSError"
        }
        k => k,
    };
    // (an oncemore error's message stops before its hint: str(e))
    let message = e.message.split('\0').next().unwrap_or("");
    obj(vec![("raise", Json::str(kind)), ("message", Json::str(message))])
}

fn caught(r: Result<Json>) -> Json {
    match r {
        Ok(v) => obj(vec![("ok", v)]),
        Err(e) => raised(&e),
    }
}

fn g<'a>(d: &'a Json, k: &str) -> &'a Json {
    d.get(k).unwrap_or(&Json::Null)
}

fn inpath(root: &str, rel: &str) -> String {
    format!("{root}/{rel}")
}

pub fn file_digest(path: &str) -> Json {
    match fs::read(path) {
        Ok(b) => {
            let mut h = Sha256::new();
            h.update(&b);
            Json::Arr(vec![Json::Int(b.len() as i64), Json::Str(h.hex())])
        }
        Err(_) => Json::Null,
    }
}

fn out_dir(root: &str, n: i64) -> String {
    let out = format!("{root}/rs/{n}");
    let _ = fs::remove_dir_all(&out);
    let _ = fs::create_dir_all(&out);
    out
}

fn bad(what: &str) -> Result<Json> {
    oncemore_core::errors::raise("SpecError", what)
}

/// image_result: the statistics with the image's own path as {image}
fn image_result(r: Json, iso: &str) -> Json {
    let path = json::dumps(&Json::str(iso));
    let path = &path[1..path.len() - 1];
    json::parse(&json::dumps(&r).replace(path, "{image}")).unwrap_or(r)
}

fn hook_udf(root: &str, n: i64, spec: &Json) -> Result<Json> {
    let out = out_dir(root, n);
    let kind = g(spec, "kind").as_str().unwrap_or("").to_string();
    let src = g(spec, "src").as_str().map(|s| inpath(root, s)).unwrap_or_default();
    let udf = discimage::Crate;
    if kind == "plan" {
        return Ok(obj(vec![("result", caught(discimage::plan_dvd(&udf, &src)))]));
    }
    if kind == "names" {
        let image = inpath(root, g(spec, "image").as_str().unwrap_or(""));
        return Ok(obj(vec![("result", caught(discimage::volume_names(&udf, &image)))]));
    }
    let out = if out.starts_with('/') {
        out
    } else {
        format!("{}/{out}", std::env::current_dir().map(|d| d.to_string_lossy().into_owned()).unwrap_or_default())
    };
    let iso = format!("{out}/image.iso");
    let mut kw = vec![("date".to_string(), g(spec, "date").clone())];
    if let Json::Str(s) = g(spec, "date") {
        if udfkit::Date::parse(s).is_none() {
            return bad("a date");
        }
    }
    if !matches!(g(spec, "udf_label"), Json::Null) {
        kw.push(("udf_label".into(), g(spec, "udf_label").clone()));
    }
    let label = g(spec, "label").as_str().unwrap_or("").to_string();
    let progress = std::cell::RefCell::new(Vec::<f64>::new());
    let on = |x: f64| progress.borrow_mut().push(x);
    let p: Option<&dyn Fn(f64)> = if g(spec, "progress").truthy() { Some(&on) } else { None };
    let r = if kind == "dvd" {
        kw.push(("shift".into(), g(spec, "shift").clone()));
        kw.push(("ecc".into(), g(spec, "ecc").clone()));
        discimage::write_dvd(&udf, &src, &iso, &label, &Json::Obj(kw), p)
    } else {
        discimage::write_bluray(&udf, &src, &iso, &label, &Json::Obj(kw), p)
    };
    let r = r.map(|v| image_result(v, &iso));
    let progress = progress.into_inner();
    Ok(obj(vec![
        ("result", caught(r)),
        (
            "progress",
            Json::Arr(vec![Json::Int(progress.len() as i64), progress.last().map_or(Json::Null, |x| Json::Float(*x))]),
        ),
        ("file", if std::path::Path::new(&iso).exists() { file_digest(&iso) } else { Json::Null }),
    ]))
}

fn hook_captions(root: &str, n: i64, spec: &Json) -> Result<Json> {
    let out = out_dir(root, n);
    let path = inpath(root, g(spec, "path").as_str().unwrap_or(""));
    let mut cc = captions::Crate::default();
    let loaded = captions::load(&mut cc, &path, g(spec, "offset"), g(spec, "position"), g(spec, "standard"));
    let mut result = vec![("load", caught(loaded.clone()))];
    if let (Json::Str(m2v), Ok(Json::Arr(both))) = (g(spec, "m2v"), &loaded) {
        let base = m2v.rsplit('/').next().unwrap_or(m2v);
        let copy = format!("{out}/{base}");
        if fs::copy(inpath(root, m2v), &copy).is_err() {
            return bad("the m2v");
        }
        let r = captions::inject_file(&mut cc, &copy, &both[0]);
        result.push(("inject", obj(vec![("result", caught(r)), ("file", file_digest(&copy))])));
    }
    let _ = &mut cc as &mut dyn Dvdcc;
    Ok(obj(result))
}

pub fn call(f: &str, args: &[Json], project: crate::parity6::Builder) -> Result<Json> {
    let a = |k: usize| args.get(k).cloned().unwrap_or(Json::Null);
    let root = a(0).as_str().unwrap_or("").to_string();
    let n = a(1).f() as i64;
    match f {
        "hooks.udfkit.image" => hook_udf(&root, n, &a(2)),
        "hooks.dvdcc.captions" => hook_captions(&root, n, &a(2)),
        _ => crate::parity8f_build::call(f, args, project),
    }
}
