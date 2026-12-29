//! buildqueue: builds of several projects, one after another (DECISIONS
//! §237), step 8c (DECISIONS §421).
//!
//! Each project is built as the app's Build does it, into its own output
//! folder; a project that fails does not stop the ones after it. The
//! builds themselves (build, web, burn) are the caller's: `Builds` is
//! asked for each, and for the reporter's steps and warnings, in the order
//! the Python calls them. Nothing here is threaded or timed.

use crate::build::{self, Built, Host};
use crate::errors::{oncemore, PyErr, Result};
use crate::json::{self, Json};
use crate::model::{Disc, Project};
use crate::pyos;
use crate::pypath::{dirname, expanduser, join};

pub const KINDS: [&str; 2] = ["iso", "folder"];
pub const FORMATS: [&str; 6] = ["dvd", "bluray", "uhd", "avchd", "web", "mp4"];

/// FORMATS as a refusal names them (1.6 had no AVCHD and no 4K here)
pub fn formats() -> Vec<&'static str> {
    FORMATS.into_iter().filter(|f| !(crate::contract::as_1_6() && matches!(*f, "avchd" | "uhd"))).collect()
}

/// The builds a queue runs and the reporter it speaks to.
pub trait Builds {
    fn export_mp4(&mut self, p: &Project, out: &str, joined: bool, fast: bool) -> Result<Json>;
    fn build_web(&mut self, p: &Project, out: &str, fast: bool) -> Result<Json>;
    fn build_bluray(&mut self, p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json>;
    fn build_bluray_iso(&mut self, p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json>;
    /// AVCHD (2.0): the folder for a card, or an image for a Blu-ray disc
    fn build_avchd(&mut self, _p: &Project, _out: &str, _image: bool, _fast: bool, _cache: bool) -> Result<Json> {
        crate::errors::raise("NotImplementedError", "AVCHD")
    }
    /// A 4K Blu-ray (2.0): its folder, or its image
    fn build_uhd(&mut self, _p: &Project, _out: &str, _image: bool, _fast: bool, _cache: bool) -> Result<Json> {
        crate::errors::raise("NotImplementedError", "4K")
    }
    fn build_iso(&mut self, p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json>;
    fn build(&mut self, p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json>;
    /// burn.burn(iso, rep, device=, log=, layer_break=, **speed)
    fn burn(&mut self, iso: &Json, device: &Json, log: &str, layer_break: &Json, speed: Option<&Json>) -> Result<Json>;
    /// what was made is tried (2.0); an error stops the burn that would follow
    fn try_disc(&mut self, _p: &Project, _res: &mut Json, _burn: bool) -> Result<()> {
        Ok(())
    }
    fn step(&mut self, step: &str, message: &str, item: &str);
    fn warn(&mut self, message: &str);
}

/// output_dir(base_dir, disc): disc.output_folder (relative to the project
/// folder, or a full path), else output/. `folder`: the disc's
/// output_folder.
pub fn output_dir(base_dir: &str, folder: &Json, home: &str) -> Result<String> {
    if !folder.truthy() {
        return Ok(join(base_dir, "output"));
    }
    let Json::Str(f) = folder else {
        return crate::errors::raise(
            "TypeError",
            format!("expected str, bytes or os.PathLike object, not {}", folder.class()),
        );
    };
    Ok(build::normpath(&join(base_dir, &expanduser(f, home))))
}

/// project.output_name(disc)
pub fn output_name(disc: &Disc) -> String {
    let Some(name) = disc.name.as_deref().filter(|n| !n.is_empty() && !n.is_ascii()) else {
        return disc.label.clone();
    };
    let swapped: String = crate::unicode::whole(name).chars().map(|c| if matches!(c, '/' | ':' | '\\') { '_' } else { c }).collect();
    let trimmed = swapped.trim_start_matches(['.', ' ']).trim_end_matches(['.', ' ']);
    if trimmed.is_empty() {
        disc.label.clone()
    } else {
        trimmed.to_string()
    }
}

/// output_of(res): the file or folder a build made
pub fn output_of(res: &Json) -> Json {
    if !matches!(res, Json::Obj(_)) {
        return Json::Null;
    }
    for k in ["index", "mp4", "iso", "video_ts", "bdmv", "web"] {
        if let Some(v) = res.get(k).filter(|v| v.truthy()) {
            return v.clone();
        }
    }
    // Reveal the folder containing PRIVATE, not the nested stream directory.
    if let Some(card) = res.get("avchd").filter(|v| v.truthy()) {
        return res.get("root").filter(|v| v.truthy()).unwrap_or(card).clone();
    }
    Json::Null
}

fn update(res: &mut Json, more: Json) {
    if let (Json::Obj(items), Json::Obj(more)) = (res, more) {
        for (k, v) in more {
            json::set(items, &k, v);
        }
    }
}

/// build_output(project, kind, fmt, rep, fast, cache, device, joined)
#[allow(clippy::too_many_arguments)]
pub fn build_output(
    project: &Project,
    kind: &str,
    fmt: Option<&str>,
    b: &mut dyn Builds,
    fast: bool,
    cache: bool,
    device: &Json,
    joined: bool,
    home: &str,
) -> Result<Json> {
    let outdir = output_dir(&project.base_dir, &project.disc.output_folder, home)?;
    let own = project.disc.format.as_str().unwrap_or("dvd").to_string();
    let fmt = fmt.filter(|f| !f.is_empty()).map(str::to_string).unwrap_or(own);
    let speed = project.disc.burn_speed.truthy().then_some(&project.disc.burn_speed);
    let name = output_name(&project.disc);
    let log = join(&outdir, "burn.log");
    if fmt == "mp4" {
        let out = join(&outdir, &if joined { format!("{name}.mp4") } else { format!("{name}_mp4") });
        return b.export_mp4(project, &out, joined, fast);
    }
    if fmt == "web" {
        return b.build_web(project, &join(&outdir, &format!("{name}_web")), fast);
    }
    if fmt == "avchd" && kind == "folder" {
        let mut res = b.build_avchd(project, &join(&outdir, &format!("{name}_AVCHD")), false, fast, cache)?;
        b.try_disc(project, &mut res, false)?;
        return Ok(res);
    }
    if fmt == "uhd" && kind == "folder" {
        let mut res = b.build_uhd(project, &join(&outdir, &format!("{name}_4K")), false, fast, cache)?;
        b.try_disc(project, &mut res, false)?;
        return Ok(res);
    }
    if fmt == "bluray" && kind == "folder" {
        let mut res = b.build_bluray(project, &join(&outdir, &format!("{name}_BD")), fast, cache)?;
        b.try_disc(project, &mut res, false)?;
        return Ok(res);
    }
    if fmt == "bluray" || fmt == "avchd" || fmt == "uhd" {
        let mut res = if fmt == "uhd" {
            b.build_uhd(project, &join(&outdir, &format!("{name}_4K.iso")), true, fast, cache)?
        } else if fmt == "avchd" {
            b.build_avchd(project, &join(&outdir, &format!("{name}_AVCHD.iso")), true, fast, cache)?
        } else {
            b.build_bluray_iso(project, &join(&outdir, &format!("{name}_BD.iso")), fast, cache)?
        };
        b.try_disc(project, &mut res, kind == "disc")?;
        if kind == "disc" {
            let iso = item(&res, "iso")?;
            let more = b.burn(&iso, device, &log, &Json::Null, speed)?;
            update(&mut res, more);
        }
        return Ok(res);
    }
    if kind == "iso" || kind == "disc" {
        let mut res = b.build_iso(project, &join(&outdir, &format!("{name}.iso")), fast, cache)?;
        b.try_disc(project, &mut res, kind == "disc")?;
        if kind == "disc" {
            let lb = res.get("layer_break").filter(|v| v.truthy()).cloned().unwrap_or(Json::Obj(vec![]));
            let lb = match &lb {
                Json::Obj(_) => lb.get("sector").cloned().unwrap_or(Json::Null),
                other => return crate::usertemplates::no_attr(other, "get"),
            };
            let iso = item(&res, "iso")?;
            let more = b.burn(&iso, device, &log, &lb, speed)?;
            update(&mut res, more);
        }
        return Ok(res);
    }
    let mut res = b.build(project, &join(&outdir, &name), fast, cache)?;
    b.try_disc(project, &mut res, false)?;
    Ok(res)
}

fn item(v: &Json, k: &str) -> Result<Json> {
    crate::projecttemplates::item(v, k)
}

/// An OncemoreError's message and what it carries ("\0\0" + JSON, or
/// "\0" + hint)
pub fn decode(e: &PyErr) -> (String, Json) {
    match e.message.split_once("\0\0") {
        Some((m, x)) => (m.to_string(), json::parse(x).unwrap_or(Json::Obj(vec![]))),
        None => match e.message.split_once('\0') {
            Some((m, h)) => (m.to_string(), Json::Obj(vec![("hint".into(), Json::str(h))])),
            None => (e.message.clone(), Json::Obj(vec![])),
        },
    }
}

/// What the queue needs to read a project: the schema, the computer, and
/// which Python's json words a refusal.
pub struct Loader<'a> {
    pub schema: &'a Json,
    pub host: &'a dyn Host,
    pub v313: bool,
}

/// load_project(path, fmt=fmt)
pub fn load_project(l: &Loader, path: &str, fmt: Option<&str>) -> Result<Box<Project>> {
    let path = crate::project::resolve_project_path(path);
    let data = match crate::project::read_json(&path, l.v313)? {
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
    match build::build_project(&data, &path, true, false, fmt, l.schema, l.host)? {
        Built::Project(p) => Ok(p),
        Built::Invalid { message, code, issues } => oncemore(
            "ProjectError",
            message,
            vec![("issues", Json::Arr(issues)), ("code", Json::Str(code)), ("params", Json::Obj(vec![]))],
        ),
    }
}

fn is_oncemore(kind: &str) -> bool {
    matches!(kind, "OncemoreError" | "ProjectError" | "MissingToolsError" | "ToolFailedError" | "DiscFaultsError" | "Cancelled")
}

/// run(projects, rep, kind, fmt, fast, cache): {"builds", "failed"}
#[allow(clippy::too_many_arguments)]
pub fn run(
    projects: &[String],
    b: &mut dyn Builds,
    kind: &str,
    fmt: Option<&str>,
    fast: bool,
    cache: bool,
    l: &Loader,
    home: &str,
) -> Result<Json> {
    if !KINDS.contains(&kind) {
        return oncemore("OncemoreError", format!("kind must be one of {}", KINDS.join(", ")), vec![]);
    }
    if let Some(f) = fmt {
        if !formats().contains(&f) {
            return oncemore("OncemoreError", format!("format must be one of {}", formats().join(", ")), vec![]);
        }
    }
    if projects.is_empty() {
        return oncemore("OncemoreError", "give at least one project", vec![]);
    }
    let mut paths = vec![];
    for p in projects {
        let path = crate::project::resolve_project_path(p);
        if !pyos::isfile(&path) {
            return oncemore(
                "ProjectError",
                format!("Project file not found: {path}"),
                vec![
                    ("issues", Json::Arr(vec![])),
                    ("code", Json::str("project_not_found")),
                    ("params", Json::Obj(vec![("file".into(), Json::str(&path))])),
                ],
            );
        }
        paths.push(path);
    }
    let mut builds = vec![];
    let total = paths.len();
    for (n, path) in paths.iter().enumerate() {
        let folder = dirname(path);
        b.step("queue", &format!("Project {} of {total}: {folder}", n + 1), &folder);
        let mut entry = vec![("project".to_string(), Json::str(&folder))];
        let r = load_project(l, path, fmt).and_then(|p| build_output(&p, kind, fmt, b, fast, cache, &Json::Null, false, home));
        match r {
            Ok(res) => {
                entry.push(("ok".into(), Json::Bool(true)));
                entry.push(("output".into(), output_of(&res)));
                entry.push(("result".into(), res));
            }
            Err(e) if e.kind == "Cancelled" || !is_oncemore(&e.kind) && !crate::clirun::is_os(&e.kind) => return Err(e),
            Err(e) => {
                // (an error of the disk is that project's own: the next ones are still built; §517)
                let e = match is_oncemore(&e.kind) {
                    true => e,
                    false => crate::clirun::os_said(&e).unwrap_or_else(|| crate::errors::oncemore::<()>("OncemoreError", e.message.clone(), vec![]).unwrap_err()),
                };
                let (message, extra) = decode(&e);
                entry.push(("ok".into(), Json::Bool(false)));
                entry.push(("error".into(), Json::str(&message)));
                if e.kind == "ProjectError" {
                    entry.push(("issues".into(), extra.get("issues").cloned().unwrap_or(Json::Arr(vec![]))));
                }
                let code = extra.get("code").cloned().unwrap_or(Json::Null);
                let params = extra.get("params").cloned().unwrap_or(Json::Null);
                if let Json::Obj(c) = crate::errors::coded(&code, &params) {
                    entry.extend(c);
                }
                b.warn(&format!("{folder}: {message}"));
            }
        }
        builds.push(Json::Obj(entry));
    }
    let failed = builds.iter().filter(|x| !x.get("ok").is_some_and(|o| o.truthy())).count();
    Ok(Json::Obj(vec![("builds".into(), Json::Arr(builds)), ("failed".into(), Json::Int(failed as i64))]))
}
