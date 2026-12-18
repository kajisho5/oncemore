//! oncemore.iso: an ISO image of a VIDEO_TS folder. What goes on the disc
//! (VIDEO_TS, AUDIO_TS and DVD-ROM content, not hidden work folders), a
//! staging folder of hard links when the folder holds more, each tool's
//! command, and make_iso's steps around them. The tools themselves (the
//! built-in writer is udfkit's, a vendored library; hdiutil, genisoimage,
//! mkisofs and xorriso are programs) are the caller's `IsoHost`.

use crate::errors::{oncemore, Result};
use crate::json::Json;
use crate::py::repr_str;
use crate::pyos;
use crate::pypath::{abspath, dirname, join};

pub const XORRISO_WARNING: &str = "xorriso cannot write UDF, so this ISO has only an ISO 9660 file system. \
VLC/mpv (libdvdread) and most DVD players will not open it as a disc image. \
Install genisoimage (Linux) / use hdiutil (macOS) for a playable image.";

const DISC_ENTRIES: [&str; 2] = ["VIDEO_TS", "AUDIO_TS"];

/// What make_iso asks of the computer and of the image writers.
pub trait IsoHost {
    /// tools.require([], need_iso=True, iso_preference=tool)
    fn require(&mut self, preference: &str);
    /// tools.iso_tool(preference): (name, path)
    fn iso_tool(&mut self, preference: &str) -> (String, Json);
    /// tools.run(cmd, log=..., what=name)
    fn run(&mut self, cmd: &[Json], what: &str) -> Result<()>;
    /// discimage.write_dvd(src, out, label, shift=, udf_label=, on_progress=)
    fn write_dvd(&mut self, src: &str, out: &str, label: &str, shift: i64, udf_label: &Json, progress: bool)
        -> Result<()>;
    /// discimage.volume_names(path)
    fn volume_names(&mut self, path: &str) -> Result<Json>;
    /// reporter.warn(message), when there is a reporter
    fn warn(&mut self, message: &str);
    fn has_reporter(&self) -> bool;
}

/// command(name, path, src, out_iso, label)
pub fn command(name: &str, path: &Json, src: &str, out: &str, label: &str) -> Result<Vec<Json>> {
    let s = |x: &str| Json::str(x);
    Ok(match name {
        "hdiutil" => vec![
            path.clone(),
            s("makehybrid"),
            s("-quiet"),
            s("-o"),
            s(out),
            s("-udf"),
            s("-udf-version"),
            s("1.02"),
            s("-iso"),
            s("-udf-volume-name"),
            s(label),
            s("-iso-volume-name"),
            s(label),
            s("-default-volume-name"),
            s(label),
            s(src),
        ],
        "genisoimage" | "mkisofs" => {
            vec![path.clone(), s("-quiet"), s("-dvd-video"), s("-udf"), s("-V"), s(label), s("-o"), s(out), s(src)]
        }
        "xorriso" => vec![path.clone(), s("-as"), s("mkisofs"), s("-J"), s("-V"), s(label), s("-o"), s(out), s(src)],
        _ => return oncemore("OncemoreError", format!("unknown ISO tool {}", repr_str(name)), vec![]),
    })
}

/// _disc_entries(dvd_dir): VIDEO_TS, AUDIO_TS and every name not hidden, sorted.
pub fn disc_entries(dvd_dir: &str) -> Result<Vec<String>> {
    let mut out: Vec<String> = DISC_ENTRIES.iter().map(|s| s.to_string()).collect();
    for n in pyos::listdir(dvd_dir)? {
        if !n.starts_with('.') && !out.contains(&n) {
            out.push(n);
        }
    }
    out.sort();
    Ok(out)
}

fn link_tree(src: &str, dst: &str) -> Result<()> {
    if pyos::isdir(src) {
        pyos::makedirs(dst, true)?;
        for name in pyos::listdir(src)? {
            link_tree(&join(src, &name), &join(dst, &name))?;
        }
        return Ok(());
    }
    if pyos::link(src, dst).is_err() {
        pyos::copy(src, dst, true)?;
    }
    Ok(())
}

/// _staging(dvd_dir): (the folder to image, the staging folder to remove or None).
pub fn staging(dvd_dir: &str) -> Result<(String, Option<String>)> {
    let entries = disc_entries(dvd_dir)?;
    let extra = pyos::listdir(dvd_dir)?.into_iter().any(|n| !entries.contains(&n));
    if !extra {
        return Ok((dvd_dir.to_string(), None));
    }
    let stage = dvd_dir.trim_end_matches('/').to_string() + ".iso-staging";
    pyos::rmtree(&stage);
    pyos::makedirs(&stage, false)?;
    for sub in &entries {
        let src = join(dvd_dir, sub);
        if pyos::exists(&src) {
            link_tree(&src, &join(&stage, sub))?;
        } else if DISC_ENTRIES.contains(&sub.as_str()) {
            pyos::makedirs(&join(&stage, sub), false)?;
        }
    }
    Ok((stage.clone(), Some(stage)))
}

/// make_iso(dvd_dir, out_iso, label, tool, reporter, shift, udf_name): the
/// image made with the tool the host names; {"tool", "path", "bytes",
/// "udf", "volume_names", "warnings"}.
pub fn make_iso(
    dvd_dir: &str,
    out_iso: &str,
    label: &str,
    tool: &str,
    host: &mut dyn IsoHost,
    shift: i64,
    udf_name: &Json,
) -> Result<Json> {
    if !pyos::isdir(&join(dvd_dir, "VIDEO_TS")) {
        return oncemore("OncemoreError", format!("{dvd_dir} has no VIDEO_TS directory"), vec![]);
    }
    host.require(tool);
    let (name, path) = host.iso_tool(tool);
    let out_iso = abspath(out_iso);
    let parent = dirname(&out_iso);
    pyos::makedirs(if parent.is_empty() { "." } else { &parent }, true)?;
    if pyos::exists(&out_iso) {
        pyos::remove(&out_iso)?;
    }
    let result = |name: &str, names: Json, udf: bool, warnings: Vec<String>, out: &str| -> Result<Json> {
        Ok(Json::Obj(vec![
            ("tool".into(), Json::str(name)),
            ("path".into(), Json::str(out)),
            ("bytes".into(), Json::Int(pyos::getsize(out)?)),
            ("udf".into(), Json::Bool(udf)),
            ("volume_names".into(), names),
            ("warnings".into(), Json::Arr(warnings.into_iter().map(Json::Str).collect())),
        ]))
    };
    if name == "builtin" {
        let progress = host.has_reporter();
        host.write_dvd(dvd_dir, &out_iso, label, shift, udf_name, progress)?;
        let bytes = pyos::getsize(&out_iso)?;
        let names = host.volume_names(&out_iso)?;
        let _ = bytes;
        return result(&name, names, true, vec![], &out_iso);
    }
    pyos::makedirs(&join(dvd_dir, "AUDIO_TS"), true)?;
    let (src, cleanup) = staging(dvd_dir)?;
    let mut warnings = vec![];
    if name == "xorriso" {
        warnings.push(XORRISO_WARNING.to_string());
        host.warn(XORRISO_WARNING);
    }
    if udf_name.truthy() {
        let msg = format!(
            "{name} writes the label {} only; the built-in writer gives the disc the name {} on a computer",
            repr_str(label),
            udf_name.repr()
        );
        warnings.push(msg.clone());
        host.warn(&msg);
    }
    let ran = command(&name, &path, &src, &out_iso, label).and_then(|cmd| host.run(&cmd, &name));
    if let Some(c) = cleanup {
        pyos::rmtree(&c);
    }
    ran?;
    if !pyos::isfile(&out_iso) {
        for ext in [".iso", ".cdr"] {
            let other = format!("{out_iso}{ext}");
            if pyos::isfile(&other) {
                pyos::replace(&other, &out_iso)?;
                break;
            }
        }
    }
    if !pyos::isfile(&out_iso) {
        return oncemore("OncemoreError", format!("{name} did not produce {out_iso}"), vec![]);
    }
    let names = host.volume_names(&out_iso)?;
    if name != "xorriso" {
        let udf = match names.get("udf_volume") {
            Some(v) => v.clone(),
            None => return crate::errors::raise("KeyError", "'udf_volume'"),
        };
        if !crate::json::py_eq(&udf, &Json::str(label)) {
            let msg = format!(
                "{name} wrote UDF volume name {} instead of {}; players show the UDF name as the disc title",
                udf.repr(),
                repr_str(label)
            );
            warnings.push(msg.clone());
            host.warn(&msg);
        }
    }
    let udf = name != "xorriso";
    result(&name, names, udf, warnings, &out_iso)
}
