//! discimage: disc images through udfkit's writers (DECISIONS §106), with
//! udfkit's errors raised as oncemore's (step 7b, §414).
//!
//! udfkit is a library of its own repository: its writers and reader are
//! the `Udf` the caller gives (the parity drivers record what is asked and
//! answer from the case, as for a program; the crate of udfkit's own Rust
//! port is what answers it in the app).

use crate::errors::{oncemore, Result};
use crate::json::{self, Json};

/// udfkit's dvd.write_image, dvd.plan_image, bluray.write_image and
/// info.volume_names, keyword arguments as JSON ({name: value});
/// `progress` is on_progress. A failure of udfkit's own is a PyErr of
/// kind "UdfError".
pub trait Udf {
    fn write_dvd(
        &self,
        src: &str,
        out: &str,
        label: &str,
        kw: &Json,
        progress: Option<&dyn Fn(f64)>,
    ) -> Result<Json>;
    fn plan_dvd(&self, src: &str, ecc: bool) -> Result<Json>;
    fn write_bluray(
        &self,
        src: &str,
        out: &str,
        label: &str,
        kw: &Json,
        progress: Option<&dyn Fn(f64)>,
    ) -> Result<Json>;
    fn volume_names(&self, path: &str) -> Result<Json>;
}

/// _as_oncemore: a UdfError as OncemoreError (code library_failed)
fn as_oncemore<T>(r: Result<T>) -> Result<T> {
    match r {
        Err(e) if e.kind == "UdfError" => oncemore(
            "OncemoreError",
            e.message.clone(),
            vec![
                ("code", Json::str("library_failed")),
                (
                    "params",
                    Json::Obj(vec![
                        ("library".into(), Json::str("udfkit")),
                        ("detail".into(), Json::Str(e.message)),
                    ]),
                ),
            ],
        ),
        other => other,
    }
}

/// write_dvd(src_dir, out_path, label, **kw): ecc on unless kw says (the
/// image ends on a whole ECC block, §203)
pub fn write_dvd(
    udf: &dyn Udf,
    src: &str,
    out: &str,
    label: &str,
    kw: &Json,
    progress: Option<&dyn Fn(f64)>,
) -> Result<Json> {
    let mut kw = match kw {
        Json::Obj(items) => items.clone(),
        _ => vec![],
    };
    if !kw.iter().any(|(k, _)| k == "ecc") {
        json::set(&mut kw, "ecc", Json::Bool(true));
    }
    as_oncemore(udf.write_dvd(src, out, label, &Json::Obj(kw), progress))
}

/// plan_dvd(src_dir)
pub fn plan_dvd(udf: &dyn Udf, src: &str) -> Result<Json> {
    as_oncemore(udf.plan_dvd(src, true))
}

/// write_bluray(src_dir, out_path, label, **kw)
pub fn write_bluray(
    udf: &dyn Udf,
    src: &str,
    out: &str,
    label: &str,
    kw: &Json,
    progress: Option<&dyn Fn(f64)>,
) -> Result<Json> {
    as_oncemore(udf.write_bluray(src, out, label, kw, progress))
}

/// volume_names(path)
pub fn volume_names(udf: &dyn Udf, path: &str) -> Result<Json> {
    as_oncemore(udf.volume_names(path))
}

// -- the udfkit crate (rust/vendor/udfkit, DECISIONS §415, §423) ---------------------------

/// udfkit itself: the vendored crate answers each call, as the vendored
/// package does for the Python. write_dvd and write_bluray give udfkit's
/// statistics as the Python's dict ({"path", "sectors", ...}), plan_dvd
/// {"video_ts", "total"}, volume_names {"iso9660", "udf_volume",
/// "udf_logical"}. kw: "date" (ISO text), "shift", "udf_label", "ecc".
pub struct Crate;

/// udfkit's error as Python raises it: UdfError, or what it lets through
/// ("Kind: message", the traceback's last line).
pub fn udfkit_error(e: udfkit::Error) -> crate::errors::PyErr {
    match e {
        udfkit::Error::Udf(u) => crate::errors::PyErr { kind: "UdfError".into(), message: u.message },
        udfkit::Error::Uncaught(s) => match s.split_once(": ") {
            Some((k, m)) => crate::errors::PyErr { kind: k.into(), message: m.into() },
            None => crate::errors::PyErr { kind: s, message: String::new() },
        },
    }
}

fn ud<T>(r: udfkit::error::Result<T>) -> Result<T> {
    r.map_err(udfkit_error)
}

fn pystr(p: &udfkit::PyStr) -> Json {
    Json::Str(p.to_string_lossy())
}

fn extents(e: &[(udfkit::PyStr, u64, u64)]) -> Json {
    Json::Obj(
        e.iter()
            .map(|(p, a, b)| (p.to_string_lossy(), Json::Arr(vec![Json::Int(*a as i64), Json::Int(*b as i64)])))
            .collect(),
    )
}

fn options(kw: &Json) -> Result<(Option<udfkit::Date>, Option<udfkit::PyStr>)> {
    let date = match kw.get("date") {
        Some(Json::Str(s)) => match udfkit::Date::parse(s) {
            Some(d) => Some(d),
            None => return crate::errors::raise("ValueError", format!("Invalid isoformat string: {}", crate::py::repr_str(s))),
        },
        _ => None,
    };
    let udf_label = kw.get("udf_label").and_then(Json::as_str).map(udfkit::PyStr::from);
    Ok((date, udf_label))
}

impl Udf for Crate {
    fn write_dvd(&self, src: &str, out: &str, label: &str, kw: &Json, progress: Option<&dyn Fn(f64)>) -> Result<Json> {
        let (date, udf_label) = options(kw)?;
        let shift = kw.get("shift").map_or(0, |s| s.f().max(0.0) as u64);
        let ecc = kw.get("ecc").is_some_and(Json::truthy);
        let mut on = |x: f64| {
            if let Some(p) = progress {
                p(x)
            }
        };
        let on_progress: Option<&mut dyn FnMut(f64)> = if progress.is_some() { Some(&mut on) } else { None };
        let opts = udfkit::dvd::Options { date, on_progress, shift, udf_label, ecc };
        let s = ud(udfkit::dvd::write_image(src.as_bytes(), out.as_bytes(), &udfkit::PyStr::from(label), opts))?;
        Ok(Json::Obj(vec![
            ("path".into(), pystr(&s.path)),
            ("sectors".into(), Json::Int(s.sectors as i64)),
            ("bytes".into(), Json::Int(s.bytes as i64)),
            ("files".into(), Json::Int(s.files as i64)),
            ("directories".into(), Json::Int(s.directories as i64)),
            ("label".into(), Json::Str(s.label.clone())),
            ("udf_volume".into(), pystr(&s.udf_volume)),
            ("udf_logical".into(), pystr(&s.udf_logical)),
            ("ifo_layout".into(), Json::Bool(s.ifo_layout)),
            ("partition_start".into(), Json::Int(s.partition_start as i64)),
            ("data_start".into(), Json::Int(s.data_start as i64)),
            ("extents".into(), extents(&s.extents)),
            (
                "iso_names".into(),
                Json::Obj(s.iso_names.iter().map(|(p, n)| (p.to_string_lossy(), Json::str(n))).collect()),
            ),
        ]))
    }

    fn plan_dvd(&self, src: &str, ecc: bool) -> Result<Json> {
        let (a, b) = ud(udfkit::dvd::plan_image(src.as_bytes(), ecc))?;
        Ok(Json::Obj(vec![("video_ts".into(), Json::Int(a as i64)), ("total".into(), Json::Int(b as i64))]))
    }

    fn write_bluray(&self, src: &str, out: &str, label: &str, kw: &Json, progress: Option<&dyn Fn(f64)>) -> Result<Json> {
        let (date, udf_label) = options(kw)?;
        let mut on = |x: f64| {
            if let Some(p) = progress {
                p(x)
            }
        };
        let on_progress: Option<&mut dyn FnMut(f64)> = if progress.is_some() { Some(&mut on) } else { None };
        let opts = udfkit::bluray::Options { date, on_progress, udf_label };
        let s = ud(udfkit::bluray::write_image(src.as_bytes(), out.as_bytes(), &udfkit::PyStr::from(label), opts))?;
        Ok(Json::Obj(vec![
            ("path".into(), pystr(&s.path)),
            ("sectors".into(), Json::Int(s.sectors as i64)),
            ("bytes".into(), Json::Int(s.bytes as i64)),
            ("files".into(), Json::Int(s.files as i64)),
            ("directories".into(), Json::Int(s.directories as i64)),
            ("label".into(), Json::Str(s.label.clone())),
            ("udf_revision".into(), Json::str(s.udf_revision)),
            ("extents".into(), extents(&s.extents)),
        ]))
    }

    fn volume_names(&self, path: &str) -> Result<Json> {
        let n = ud(udfkit::info::volume_names(path.as_bytes()))?;
        let o = |s: &Option<String>| s.as_deref().map_or(Json::Null, Json::str);
        Ok(Json::Obj(vec![
            ("iso9660".into(), o(&n.iso9660)),
            ("udf_volume".into(), o(&n.udf_volume)),
            ("udf_logical".into(), o(&n.udf_logical)),
        ]))
    }
}
