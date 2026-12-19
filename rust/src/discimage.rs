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
