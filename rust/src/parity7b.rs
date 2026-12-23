//! The parity driver's functions of step 7b (DECISIONS §414): discimage,
//! discread, usertemplates, userstyles, batch and update, as
//! tests/rust_parity_cli.py calls them for the Python package. What they
//! ask of udfkit, of a program (ffprobe, curl) or of another module
//! (encode, build, settings' file) is answered by the case and recorded.

use std::cell::RefCell;

use oncemore_core::build::Host;
use oncemore_core::errors::{raise, PyErr, Result};
use oncemore_core::fontfaces::Fc;
use oncemore_core::json::{self, Json};
use oncemore_core::labels::Font;
use oncemore_core::model::{Disc, Project, Slideshow};
use oncemore_core::pypath::join;
use oncemore_core::sha256::Sha256;
use oncemore_core::update::{self, Fetch, Reply, Request};
use oncemore_core::{batch, discimage, discread, pyos, userstyles, usertemplates};

use crate::parity4::{arg, int, string, unhex};
use crate::parity6::{caught, listing, obj, pid_free, strs, MTIME_NS};

fn os(r: std::io::Result<()>, p: &str) -> Result<()> {
    r.map_err(|e| oncemore_core::pypath::os_error(&e, p))
}

/// _files7: text, bytes ({"hex"}), an empty file of a size, or a folder
fn files7(root: &str, files: &Json) -> Result<()> {
    let _ = std::fs::remove_dir_all(root);
    os(std::fs::create_dir_all(root), root)?;
    if let Json::Obj(items) = files {
        for (rel, data) in items {
            let p = join(root, rel);
            if matches!(data, Json::Null) {
                os(std::fs::create_dir_all(&p), &p)?;
                continue;
            }
            let parent = oncemore_core::pypath::dirname(&p);
            os(std::fs::create_dir_all(&parent), &parent)?;
            let bytes = match data {
                Json::Obj(_) if data.get("hex").is_some() => unhex(string(data.get("hex").unwrap())?),
                Json::Obj(_) => {
                    let f = std::fs::File::create(&p).map_err(|e| oncemore_core::pypath::os_error(&e, &p))?;
                    os(
                        f.set_len(int(&data.get("size").cloned().unwrap_or(Json::Int(0)))? as u64),
                        &p,
                    )?;
                    drop(f);
                    times(&p)?;
                    continue;
                }
                other => string(other)?.as_bytes().to_vec(),
            };
            os(std::fs::write(&p, bytes), &p)?;
            times(&p)?;
        }
    }
    Ok(())
}

fn times(p: &str) -> Result<()> {
    let when = std::time::UNIX_EPOCH + std::time::Duration::from_nanos(MTIME_NS);
    let f = std::fs::File::options()
        .write(true)
        .open(p)
        .map_err(|e| oncemore_core::pypath::os_error(&e, p))?;
    os(
        f.set_times(std::fs::FileTimes::new().set_accessed(when).set_modified(when)),
        p,
    )
}

fn digest(b: &[u8]) -> String {
    let mut h = Sha256::new();
    h.update(b);
    h.hex()
}

/// _left7: the folder left (listing, .json texts, other files' SHA-256)
fn left7(root: &str, v: Vec<(&str, Json)>) -> Json {
    let mut texts: Vec<(String, String)> = vec![];
    fn walk(root: &str, rel: &str, out: &mut Vec<(String, String)>) {
        let dir = if rel.is_empty() {
            root.to_string()
        } else {
            join(root, rel)
        };
        let Ok(rd) = std::fs::read_dir(&dir) else { return };
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().into_owned();
            let r = if rel.is_empty() {
                name.clone()
            } else {
                join(rel, &name)
            };
            let p = join(&dir, &name);
            if std::fs::metadata(&p).map(|m| m.is_dir()).unwrap_or(false) {
                walk(root, &r, out);
            } else {
                let b = std::fs::read(&p).unwrap_or_default();
                let t = if name.ends_with(".json") {
                    String::from_utf8_lossy(&b).into_owned()
                } else {
                    digest(&b)
                };
                out.push((r, t));
            }
        }
    }
    walk(root, "", &mut texts);
    texts.sort();
    let mut items: Vec<(String, Json)> = v.into_iter().map(|(k, x)| (k.to_string(), x)).collect();
    items.push(("files".into(), listing(root)));
    items.push((
        "texts".into(),
        Json::Arr(
            texts
                .into_iter()
                .map(|(r, t)| Json::Arr(vec![Json::Str(r), Json::Str(t)]))
                .collect(),
        ),
    ));
    pid_free(Json::Obj(items), root)
}

fn v313(v: &Json) -> bool {
    !matches!(v, Json::Int(m) if *m < 13)
}

fn ops(v: &Json) -> Vec<Vec<Json>> {
    v.as_arr()
        .cloned()
        .unwrap_or_default()
        .iter()
        .map(|o| o.as_arr().cloned().unwrap_or_default())
        .collect()
}

fn op_arg(o: &[Json], i: usize) -> Json {
    o.get(i + 1).cloned().unwrap_or(Json::Null)
}

fn unit<T>(r: Result<T>) -> Result<Json> {
    r.map(|_| Json::Null)
}

pub fn call(f: &str, args: &[Json]) -> Result<Json> {
    let a = |i| arg(args, i);
    Ok(match f {
        "usertemplates.run" => templates_run(args)?,
        "usertemplates.pure" => {
            let x = a(1);
            caught(match string(&a(0))? {
                "targets" => usertemplates::targets(&x).map(|t| strs(&sorted(t))),
                "link_ok" => {
                    let t: Vec<String> = a(2)
                        .as_arr()
                        .cloned()
                        .unwrap_or_default()
                        .iter()
                        .map(Json::to_str)
                        .collect();
                    usertemplates::link_ok(&x, &t).map(Json::Bool)
                }
                "file_like" => Ok(Json::Bool(usertemplates::file_like(string(&x)?))),
                _ => Ok(Json::Str(usertemplates::slug(string(&x)?))),
            })
        }
        "usertemplates.library" => {
            let env = match a(0) {
                Json::Obj(items) => items,
                _ => vec![],
            };
            let get = |k: &str| match env.iter().find(|(n, _)| n == k) {
                Some((_, Json::Str(v))) => Some(v.clone()),
                Some(_) => None,
                None => std::env::var(k).ok(),
            };
            let home = get("HOME").unwrap_or_else(|| "/".into());
            strs(&[
                usertemplates::library(&get, &home),
                userstyles::library(&get, &home),
            ])
        }
        "userstyles.run" => styles_run(args)?,
        "discimage.call" => discimage_call(args)?,
        "discread.read" => {
            let root = string(&a(0))?.replace("{impl}", "rs");
            files7(&root, &a(1))?;
            let p = join(&root, string(&a(2))?);
            pid_free(
                obj(vec![
                    ("names", caught(discread::open_disc(&p).map(|d| strs(&d.names())))),
                    ("titles", caught(discread::read_disc(&p).map(Json::Arr))),
                    ("label", caught(discread::disc_label(&p).map(Json::Str))),
                ]),
                &root,
            )
        }
        "discread.copy" => {
            let root = string(&a(0))?.replace("{impl}", "rs");
            files7(&root, &a(1))?;
            let p = join(&root, string(&a(2))?);
            let mut got = vec![];
            let title = a(3);
            let dest = join(&root, string(&a(4))?);
            let r = caught((|| {
                let t = match &title {
                    Json::Obj(_) => title.clone(),
                    other => {
                        let found = discread::read_disc(&p)?;
                        let i = int(other)?;
                        let k = if i < 0 { i + found.len() as i64 } else { i };
                        if k < 0 || k >= found.len() as i64 {
                            return raise("IndexError", "list index out of range");
                        }
                        found[k as usize].clone()
                    }
                };
                discread::copy_title(&p, &t, &dest, &mut |d, n| {
                    got.push(Json::Arr(vec![Json::Int(d), n.clone()]))
                })
                .map(Json::Str)
            })());
            left7(&root, vec![("result", r), ("progress", Json::Arr(got))])
        }
        "discread.import" => disc_import(args)?,
        "discread.frames" => caught((|| {
            let (f, r) = discread::frames_of(&unhex(string(&a(0))?))?;
            Ok(Json::Arr(vec![
                Json::Int(f),
                Json::Int(r),
                Json::Float(discread::seconds_of(f, r)),
            ]))
        })()),
        "batch.sessions" => {
            let root = string(&a(0))?.replace("{impl}", "rs");
            files7(&root, &a(1))?;
            let r = caught(
                batch::read_sessions(&join(&root, string(&a(2))?)).map(|(c, rows)| {
                    Json::Arr(vec![strs(&c), Json::Arr(rows.iter().map(row_json).collect())])
                }),
            );
            pid_free(r, &root)
        }
        "batch.fill" => {
            let row: batch::Row = match a(1) {
                Json::Obj(items) => items.iter().map(|(k, v)| (k.clone(), v.to_str())).collect(),
                _ => vec![],
            };
            let (v, missing) = batch::fill(&a(0), &row);
            Json::Arr(vec![v, strs(&missing)])
        }
        "batch.case" => batch_case(args)?,
        "update.url" => {
            let u0 = a(0);
            let url = string(&u0)?;
            obj(vec![
                (
                    "split",
                    caught(update::urlsplit(url).map(|u| {
                        let h = u.hostname().map(Json::Str).unwrap_or(Json::Null);
                        Json::Arr(vec![
                            Json::Str(u.scheme),
                            Json::Str(u.netloc),
                            Json::Str(u.path),
                            Json::Str(u.query),
                            Json::Str(u.fragment),
                            h,
                        ])
                    })),
                ),
                ("allowed", caught(update::allowed(url).map(Json::Bool))),
            ])
        }
        "update.version" => caught((|| {
            let t = update::version_tuple(string(&a(0))?)?;
            let n = update::newer(&t, &update::version_tuple(&update::version())?);
            Ok(Json::Arr(vec![
                Json::Arr(t.iter().map(|x| Json::int_text(x)).collect()),
                Json::Bool(n),
            ]))
        })()),
        "update.mac_kind" => {
            let m = a(0);
            match update::mac_kind(m.as_str()) {
                Some(k) => Json::str(k),
                None => Json::Null,
            }
        }
        "update.check" => {
            let fetch = CaseFetch::new(&a(0));
            let m = a(1);
            let r = caught(update::check(&fetch, m.as_str(), v313(&a(2))));
            obj(vec![
                ("result", r),
                ("asked", Json::Arr(fetch.asked.into_inner())),
            ])
        }
        "update.download" => {
            let root = string(&a(0))?.replace("{impl}", "rs");
            files7(&root, &a(1))?;
            let fetch = CaseFetch::new(&a(4));
            let folder = match a(3) {
                Json::Str(s) if !s.is_empty() => Some(join(&root, &s)),
                _ => None,
            };
            let mut got = vec![];
            let r = caught(
                update::download(
                    &fetch,
                    &a(2),
                    folder.as_deref(),
                    &join(&root, "home"),
                    &mut |d, n| got.push(Json::Arr(vec![Json::Int(d), Json::Int(n)])),
                )
                .map(Json::Str),
            );
            left7(
                &root,
                vec![
                    ("result", r),
                    ("asked", Json::Arr(fetch.asked.into_inner())),
                    ("progress", Json::Arr(got)),
                ],
            )
        }
        "update.settings" => update_settings(args)?,
        _ => return raise("KeyError", format!("'{f}'")),
    })
}

fn sorted(mut v: Vec<String>) -> Vec<String> {
    v.sort();
    v
}

fn row_json(row: &batch::Row) -> Json {
    Json::Obj(
        row.iter()
            .map(|(k, v)| (k.clone(), Json::Str(v.clone())))
            .collect(),
    )
}

// -- usertemplates and userstyles ----------------------------------------------------

fn templates_run(args: &[Json]) -> Result<Json> {
    let root = string(&arg(args, 0))?.replace("{impl}", "rs");
    files7(&root, &arg(args, 1))?;
    let lib = join(&root, "lib");
    let v = v313(&arg(args, 3));
    let mut out = vec![];
    for o in ops(&arg(args, 2)) {
        let x = |i| op_arg(&o, i);
        let r = match o.first().and_then(Json::as_str).unwrap_or("") {
            "list" => usertemplates::list_templates(&lib, v),
            "save" => usertemplates::save(&lib, &x(0), &x(1), &join(&root, string(&x(2))?)).map(Json::Str),
            "delete" => unit(usertemplates::delete(&lib, &x(0))),
            "apply" => usertemplates::apply(&lib, &x(0), &x(1), &join(&root, string(&x(2))?), &x(3), v),
            _ => usertemplates::folder(&lib, &x(0)).map(Json::Str),
        };
        out.push(caught(r));
    }
    Ok(left7(&root, vec![("ops", Json::Arr(out))]))
}

/// fc-list as the case gives it (as the Python driver's _Fc)
struct CaseFc {
    spec: Json,
    asked: RefCell<Vec<Json>>,
}

impl Fc for CaseFc {
    fn list(&self, family: &str) -> Option<std::result::Result<String, ()>> {
        if self.spec == Json::Null {
            return None;
        }
        self.asked.borrow_mut().push(Json::Arr(vec![
            Json::Str(format!(":family={family}")),
            Json::str("file"),
        ]));
        if self.spec.get("error").is_some() {
            return Some(Err(()));
        }
        Some(Ok(self
            .spec
            .get("out")
            .and_then(Json::as_str)
            .unwrap_or("")
            .to_string()))
    }
}

fn styles_run(args: &[Json]) -> Result<Json> {
    let root = string(&arg(args, 0))?.replace("{impl}", "rs");
    files7(&root, &arg(args, 1))?;
    let lib = join(&root, "styles");
    let fc = CaseFc {
        spec: arg(args, 3),
        asked: RefCell::new(vec![]),
    };
    let v = v313(&arg(args, 4));
    let mut out = vec![];
    for o in ops(&arg(args, 2)) {
        let x = |i| op_arg(&o, i);
        let r = match o.first().and_then(Json::as_str).unwrap_or("") {
            "list" => userstyles::list_styles(&lib, v),
            "save" => userstyles::save(&lib, &x(0), &x(1), &join(&root, string(&x(2))?), &fc).map(Json::Str),
            "apply" => userstyles::apply(&lib, &x(0), &join(&root, string(&x(1))?), v),
            _ => unit(userstyles::delete(&lib, &x(0))),
        };
        out.push(caught(r));
    }
    let asked = Json::Arr(fc.asked.into_inner());
    Ok(left7(&root, vec![("ops", Json::Arr(out)), ("asked", asked)]))
}

// -- discimage -----------------------------------------------------------------------

/// udfkit as the case answers it: {"ok"}, {"udf": message} or {"raise", "message"}
struct CaseUdf {
    answer: Json,
    asked: RefCell<Vec<Json>>,
}

impl CaseUdf {
    fn ask(&self, what: &str, args: Vec<Json>, kw: Json) -> Result<Json> {
        self.asked
            .borrow_mut()
            .push(Json::Arr(vec![Json::str(what), Json::Arr(args), kw]));
        if let Some(m) = self.answer.get("udf") {
            return raise("UdfError", m.to_str());
        }
        if let Some(c) = self.answer.get("raise") {
            return raise(
                &c.to_str(),
                self.answer.get("message").map(Json::to_str).unwrap_or_default(),
            );
        }
        Ok(self.answer.get("ok").cloned().unwrap_or(Json::Null))
    }
}

impl discimage::Udf for CaseUdf {
    fn write_dvd(
        &self,
        src: &str,
        out: &str,
        label: &str,
        kw: &Json,
        _p: Option<&dyn Fn(f64)>,
    ) -> Result<Json> {
        self.ask(
            "dvd.write_image",
            vec![Json::str(src), Json::str(out), Json::str(label)],
            kw.clone(),
        )
    }
    fn plan_dvd(&self, src: &str, ecc: bool) -> Result<Json> {
        self.ask(
            "dvd.plan_image",
            vec![Json::str(src)],
            obj(vec![("ecc", Json::Bool(ecc))]),
        )
    }
    fn write_bluray(
        &self,
        src: &str,
        out: &str,
        label: &str,
        kw: &Json,
        _p: Option<&dyn Fn(f64)>,
    ) -> Result<Json> {
        self.ask(
            "bluray.write_image",
            vec![Json::str(src), Json::str(out), Json::str(label)],
            kw.clone(),
        )
    }
    fn volume_names(&self, path: &str) -> Result<Json> {
        self.ask("info.volume_names", vec![Json::str(path)], Json::Obj(vec![]))
    }
}

fn discimage_call(args: &[Json]) -> Result<Json> {
    let udf = CaseUdf {
        answer: arg(args, 3),
        asked: RefCell::new(vec![]),
    };
    let a = arg(args, 1).as_arr().cloned().unwrap_or_default();
    let s = |i: usize| a.get(i).map(Json::to_str).unwrap_or_default();
    let kw = arg(args, 2);
    let r = caught(match string(&arg(args, 0))? {
        "write_dvd" => discimage::write_dvd(&udf, &s(0), &s(1), &s(2), &kw, None),
        "plan_dvd" => discimage::plan_dvd(&udf, &s(0)),
        "write_bluray" => discimage::write_bluray(&udf, &s(0), &s(1), &s(2), &kw, None),
        _ => discimage::volume_names(&udf, &s(0)),
    });
    Ok(obj(vec![
        ("result", r),
        ("asked", Json::Arr(udf.asked.into_inner())),
    ]))
}

// -- discread --------------------------------------------------------------------------

struct CaseDiscHost {
    host: Json,
    whys: RefCell<Vec<Json>>,
    asked: RefCell<Vec<Json>>,
}

impl CaseDiscHost {
    fn note(&self, v: Vec<Json>) {
        self.asked.borrow_mut().push(Json::Arr(v));
    }
}

impl discread::Host for CaseDiscHost {
    fn find(&self, name: &str) -> Result<String> {
        self.note(vec![Json::str("find"), Json::str(name)]);
        Ok(format!("/usr/bin/{name}"))
    }
    fn run(&self, cmd: &[String]) -> Result<String> {
        self.note(vec![Json::str("run"), strs(cmd)]);
        let base = oncemore_core::pypath::basename(cmd.last().map(String::as_str).unwrap_or(""));
        Ok(self
            .host
            .get("streams")
            .and_then(|s| s.get(&base))
            .map(Json::to_str)
            .unwrap_or_default())
    }
    fn probe(&self, path: &str) -> Result<Json> {
        self.note(vec![Json::str("probe"), Json::str(path)]);
        let p = self.host.get("probe").cloned().unwrap_or(Json::Null);
        if p.as_str() == Some("error") {
            return raise("ToolFailedError", format!("cannot read {path}"));
        }
        Ok(p)
    }
    fn longest_gop(&self, path: &str) -> Result<Json> {
        self.note(vec![Json::str("gop"), Json::str(path)]);
        Ok(self.host.get("gop").cloned().unwrap_or(Json::Null))
    }
    fn dvd_compliance(&self, info: &Json, disc: &Json) -> Result<Json> {
        self.note(vec![Json::str("compliance"), info.clone(), disc.clone()]);
        let mut w = self.whys.borrow_mut();
        Ok(if w.is_empty() { Json::Null } else { w.remove(0) })
    }
}

fn disc_import(args: &[Json]) -> Result<Json> {
    let root = string(&arg(args, 0))?.replace("{impl}", "rs");
    files7(&root, &arg(args, 1))?;
    let spec = arg(args, 7);
    let host = CaseDiscHost {
        whys: RefCell::new(
            spec.get("why")
                .and_then(Json::as_arr)
                .cloned()
                .unwrap_or_default(),
        ),
        host: spec,
        asked: RefCell::new(vec![]),
    };
    let mut got = vec![];
    let r = caught(
        discread::import_titles(
            &join(&root, string(&arg(args, 2))?),
            &arg(args, 3),
            &join(&root, string(&arg(args, 5))?),
            &arg(args, 4),
            arg(args, 6).truthy(),
            &mut |d, n| got.push(Json::Arr(vec![Json::Int(d), n.clone()])),
            &host,
            &mut vec![],
        )
        .map(|(d, r)| Json::Arr(vec![d, r])),
    );
    let asked = Json::Arr(host.asked.into_inner());
    Ok(left7(
        &root,
        vec![("result", r), ("asked", asked), ("progress", Json::Arr(got))],
    ))
}

// -- batch ------------------------------------------------------------------------------

/// The computer's own files (as the Python driver's _real_files)
struct RealFiles {
    compensated: bool,
}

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

struct CaseBatch<'a> {
    spec: &'a Json,
    log: RefCell<Vec<Json>>,
}

impl CaseBatch<'_> {
    fn note(&self, v: Vec<Json>) {
        self.log.borrow_mut().push(Json::Arr(v));
    }
    fn listed(&self, key: &str, label: &str) -> bool {
        self.spec
            .get(key)
            .and_then(Json::as_arr)
            .is_some_and(|l| l.iter().any(|x| x.as_str() == Some(label)))
    }
}

fn opt(v: &Option<String>) -> Json {
    v.clone().map(Json::Str).unwrap_or(Json::Null)
}

impl batch::Inspect for CaseBatch<'_> {
    fn inspect(&self, p: &Project) -> Result<()> {
        let label = &p.disc.label;
        self.note(vec![
            Json::str("inspect"),
            Json::str(label),
            Json::Arr(p.titles.iter().map(|t| Json::str(&t.id)).collect()),
            Json::Bool(false),
        ]);
        if self.listed("broken", label) {
            return oncemore_core::errors::oncemore(
                "OncemoreError",
                format!("cannot read the media of {label}"),
                vec![],
            );
        }
        if self.listed("bad", label) {
            let issue = obj(vec![
                ("path", Json::str("titles.0.source")),
                ("message", Json::str("cannot be read")),
            ]);
            return Err(batch::project_error("the media is bad".into(), vec![issue]));
        }
        Ok(())
    }
}

impl batch::Host for CaseBatch<'_> {
    fn build_iso(&self, p: &Project, image: &str, build_dir: &str, fast: bool, cache: bool) -> Result<Json> {
        let label = &p.disc.label;
        self.note(vec![
            Json::str("build_iso"),
            Json::str(label),
            Json::str(image),
            Json::Bool(fast),
            Json::Bool(true),
            Json::str("builtin"),
            Json::str(build_dir),
            Json::Bool(cache),
        ]);
        let s = self
            .spec
            .get("builds")
            .and_then(|b| b.get(label))
            .cloned()
            .unwrap_or(Json::Obj(vec![]));
        if let Some(m) = s.get("fail") {
            return oncemore_core::errors::oncemore("OncemoreError", m.to_str(), vec![]);
        }
        if let Some(Json::Obj(files)) = s.get("disc") {
            for (rel, h) in files {
                let path = join(&join(build_dir, "disc"), rel);
                pyos::makedirs(&oncemore_core::pypath::dirname(&path), true)?;
                os(std::fs::write(&path, unhex(&h.to_str())), &path)?;
            }
        }
        if let Some(h) = s.get("image") {
            os(std::fs::write(image, unhex(&h.to_str())), image)?;
        }
        Ok(obj(vec![(
            "warnings",
            s.get("warnings").cloned().unwrap_or(Json::Arr(vec![])),
        )]))
    }
    fn remove_on_failure(&self, build_dir: &str, e: PyErr) -> PyErr {
        let message = match e.message.split_once('\0') {
            Some((m, _)) => m.to_string(),
            None => e.message.clone(),
        };
        self.note(vec![
            Json::str("remove"),
            Json::str(build_dir),
            Json::str(&e.kind),
            Json::Str(message),
        ]);
        e
    }
    fn step(&self, step: &str, message: &str, item: &str) {
        self.note(vec![
            Json::str("step"),
            Json::str(step),
            Json::str(message),
            Json::str(item),
        ]);
    }
    fn now(&self) -> String {
        "2026-01-02T03:04:05+00:00".into()
    }
}

impl discimage::Udf for CaseBatch<'_> {
    fn write_dvd(&self, _: &str, _: &str, _: &str, _: &Json, _: Option<&dyn Fn(f64)>) -> Result<Json> {
        raise("NotPorted", "batch writes no image itself")
    }
    fn plan_dvd(&self, _: &str, _: bool) -> Result<Json> {
        raise("NotPorted", "batch plans no image")
    }
    fn write_bluray(&self, _: &str, _: &str, _: &str, _: &Json, _: Option<&dyn Fn(f64)>) -> Result<Json> {
        raise("NotPorted", "batch writes no image itself")
    }
    fn volume_names(&self, path: &str) -> Result<Json> {
        self.note(vec![Json::str("volume_names"), Json::str(path)]);
        let base = oncemore_core::pypath::basename(path);
        match self.spec.get("names").and_then(|n| n.get(&base)) {
            Some(v) => Ok(v.clone()),
            None => raise("KeyError", oncemore_core::py::repr_str(&base)),
        }
    }
}

fn batch_case(args: &[Json]) -> Result<Json> {
    let root = string(&arg(args, 0))?.replace("{impl}", "rs");
    files7(&root, &arg(args, 1))?;
    let kind = arg(args, 2);
    let t = join(&root, string(&arg(args, 3))?);
    let s = join(&root, string(&arg(args, 4))?);
    let a = arg(args, 5);
    let spec = arg(args, 6);
    let minor = arg(args, 7);
    let schema = schema()?;
    let files = RealFiles {
        compensated: !matches!(minor, Json::Int(m) if m < 12),
    };
    let case = CaseBatch {
        spec: &spec,
        log: RefCell::new(vec![]),
    };
    let p = batch::Plan {
        schema: &schema,
        host: &files,
        inspect: &case,
        v313: v313(&minor),
    };
    let r = if kind.as_str() == Some("plan") {
        caught(batch::plan(&p, &t, &s, a.truthy()).map(|jobs| {
            Json::Arr(
                jobs.iter()
                    .map(|(n, row, project)| {
                        Json::Arr(vec![
                            Json::Int(*n),
                            row_json(row),
                            obj(vec![
                                ("label", Json::str(&project.disc.label)),
                                ("name", opt(&project.disc.name)),
                                (
                                    "titles",
                                    Json::Arr(project.titles.iter().map(|t| Json::str(&t.id)).collect()),
                                ),
                            ]),
                        ])
                    })
                    .collect(),
            )
        }))
    } else {
        let x = a.as_arr().cloned().unwrap_or_default();
        let g = |i: usize| x.get(i).cloned().unwrap_or(Json::Null);
        caught(batch::run(
            &p,
            &case,
            &case,
            &t,
            &s,
            &join(&root, &g(0).to_str()),
            g(1).truthy(),
            g(2).truthy(),
        ))
    };
    let log = Json::Arr(case.log.into_inner());
    Ok(left7(&root, vec![("result", r), ("log", log)]))
}

fn schema() -> Result<Json> {
    let text = std::fs::read_to_string("oncemore/project.schema.json")
        .map_err(|e| oncemore_core::pypath::os_error(&e, "oncemore/project.schema.json"))?;
    json::parse(&text)
}

// -- update -------------------------------------------------------------------------------

/// The replies of the case, in turn; each request recorded as its curl command
struct CaseFetch {
    replies: RefCell<Vec<Json>>,
    asked: RefCell<Vec<Json>>,
}

impl CaseFetch {
    fn new(replies: &Json) -> CaseFetch {
        CaseFetch {
            replies: RefCell::new(replies.as_arr().cloned().unwrap_or_default()),
            asked: RefCell::new(vec![]),
        }
    }
}

struct CaseReply {
    status: i64,
    reason: String,
    headers: Vec<(String, String)>,
    body: Vec<u8>,
}

impl Reply for CaseReply {
    fn status(&self) -> i64 {
        self.status
    }
    fn reason(&self) -> String {
        self.reason.clone()
    }
    fn header(&self, name: &str) -> Option<String> {
        self.headers
            .iter()
            .find(|(k, _)| k.eq_ignore_ascii_case(name))
            .map(|(_, v)| v.clone())
    }
    fn read(&mut self, n: usize) -> Result<Vec<u8>> {
        let k = n.min(self.body.len());
        Ok(self.body.drain(..k).collect())
    }
}

impl Fetch for CaseFetch {
    fn get(&self, req: &Request) -> std::result::Result<Box<dyn Reply>, String> {
        let mac = cfg!(target_os = "macos") && pyos::isfile(update::MAC_CERTS);
        self.asked.borrow_mut().push(strs(&update::curl_args(req, mac)));
        let mut replies = self.replies.borrow_mut();
        if replies.is_empty() {
            return Err("no more replies".into());
        }
        let r = replies.remove(0);
        if let Some(e) = r.get("error") {
            return Err(e.to_str());
        }
        let headers = r
            .get("headers")
            .and_then(Json::as_arr)
            .cloned()
            .unwrap_or_default()
            .iter()
            .map(|h| {
                (
                    arg(h.as_arr().unwrap(), 0).to_str(),
                    arg(h.as_arr().unwrap(), 1).to_str(),
                )
            })
            .collect();
        Ok(Box::new(CaseReply {
            status: r.get("status").and_then(|s| int(s).ok()).unwrap_or(0),
            reason: r.get("reason").map(Json::to_str).unwrap_or_default(),
            headers,
            body: unhex(&r.get("body").map(Json::to_str).unwrap_or_default()),
        }))
    }
}

fn update_settings(args: &[Json]) -> Result<Json> {
    let mut data = arg(args, 0);
    let env = arg(args, 1);
    let env = env.as_str();
    let mut out = vec![];
    for o in ops(&arg(args, 2)) {
        let x = |i| op_arg(&o, i);
        let num = |v: &Json| -> f64 { v.f() };
        let r: Result<Json> = match o.first().and_then(Json::as_str).unwrap_or("") {
            "env" => Ok(update::at_start_env(env).map(Json::Bool).unwrap_or(Json::Null)),
            "at_start" => Ok(update::at_start(&data, env).map(Json::Bool).unwrap_or(Json::Null)),
            "set_at_start" => update::set_at_start(&data, &x(0)).map(|d| {
                data = d;
                Json::Null
            }),
            "last_check" => update::last_check(&data).map(|v| v.map(Json::Float).unwrap_or(Json::Null)),
            "due" => update::check_due(&data, env, num(&x(0))).map(Json::Bool),
            "note" => {
                data = update::note_check(&data, num(&x(0)));
                Ok(Json::Null)
            }
            "skipped" => Ok(update::skipped(&data).map(Json::Str).unwrap_or(Json::Null)),
            "set_skipped" => update::set_skipped(&data, &x(0)).map(|d| {
                data = d;
                Json::Null
            }),
            _ => update::start_check(&data, env, x(0).truthy(), num(&x(1))).map(|(why, d)| {
                if let Some(d) = d {
                    data = d;
                }
                why.map(Json::str).unwrap_or(Json::Null)
            }),
        };
        out.push(Json::Arr(vec![caught(r), data.clone()]));
    }
    Ok(Json::Arr(out))
}
