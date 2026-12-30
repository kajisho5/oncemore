//! The build flow on the computer itself (step 10a, DECISIONS §435): a
//! `buildflow::Env` whose `call` sends each name the build asks for to the
//! Rust port of that module, which runs the real programs.
//!
//! The names `call` takes, and where each goes:
//!
//! * `tools.require`, `tools.check_cancelled`, `tools.has_filter`,
//!   `tools.has_encoder`, `tools.version`, `tools.iso_tool`: `tools::Tools`
//!   on a `ProcessHost`; `tools.run`: `tools::run`.
//! * `encode.probe`, `encode.longest_gop`, `encode.audio_rates`,
//!   `encode.encode_title`: `encode::Encoder`.
//! * `menu.disc_font`, `menu.find_font`, `menu.check_element_fonts`,
//!   `menu.link_font`: the functions of `menu`; `menu.builder`,
//!   `menu.layout`, `menu.highlight_canvas`, `menu.buttons_json`,
//!   `menu.prepare`, `menu.encode`, `menu.encode_transition`: one
//!   `menu::MenuBuilder` kept for the build (its layouts kept here for
//!   `videots.write`).
//! * `build.menu_checks`: `menu_checks` below (build.py's).
//! * `subtitles.load_subtitles`, `subtitles.unfit`, `subtitles.renderer`,
//!   `subtitles.stream_xml`, `subtitles.colours`, `subtitles.mux_streams`:
//!   `subtitles`.
//! * `titlebuttons.mux`: `titlebuttons::mux`; `videots.write`:
//!   `videots::write`.
//! * Step 10b (§436): `slideshow.ensure`: `slideshow::ensure`;
//!   `linkfx.render`: `linkfx::render` on a `MenuBuilder`; `bluray.*`:
//!   `bluray`; `bdmenu.encode_menu`, `bdmenu.popup_stream`: `bdmenu` on a
//!   `MenuBuilder` of the HD project, with bluray.Nav's commands;
//!   `build.bluray_subtitles`: `bluray_subtitles` below (build.py's).

use crate::bluray::{self, BdDisc, BdTitle};
use crate::buildflow::{edisc, etitle, Env, Plan};
use crate::captions::{self, Dvdcc};
use crate::discimage::{self, Udf};
use crate::errors::{raise, Result};
use crate::json::Json;
use crate::menu::{ButtonGeom, MenuAssets, MenuBuilder};
use crate::model::{Project, Title};
use crate::png4::Canvas;
use crate::pypath::join;
use crate::report::Reporter;
use crate::tools::{ProcessHost, Tools};
use crate::{menu, py, pyos, subtitles};

/// slideshow._CODE: what the renders' names hold of the code that made
/// them; Python's own, as build_project's host has it, so that a show
/// fitted to its music keeps the name the app and the command line give it
/// (the two write the same ffmpeg command; §437)
pub fn slideshow_code() -> String {
    let mut h = crate::sha256::Sha256::new();
    h.update(include_bytes!("../../oncemore/slideshow.py"));
    h.hex()[..12].to_string()
}

/// time.monotonic(): seconds since the first ask
pub fn now() -> f64 {
    static START: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    START.get_or_init(std::time::Instant::now).elapsed().as_secs_f64()
}

fn s(x: &str) -> Json {
    Json::str(x)
}

fn arg<'a>(a: &'a Json, k: &str) -> &'a Json {
    static NULL: Json = Json::Null;
    a.get(k).unwrap_or(&NULL)
}

fn not_ported<T>(name: &str) -> Result<T> {
    raise("NotPorted", format!("{name} is not in the Rust core yet; build with python -m oncemore"))
}

/// The build on the computer: the programs run, the reporter's lines written.
pub struct ProdEnv<'a, 'h> {
    pub t: &'a mut Tools<'h>,
    menu_tools: Option<&'a mut Tools<'h>>,
    mb: Option<MenuBuilder<'a, 'h>>,
    pub rep: &'a mut Reporter,
    project: Option<Project>,
    work: Option<String>,
    probes: Json,
    sub_font: Option<String>,
    renderer: Option<(String, String, i64)>,
    colours: Vec<subtitles::Rgba>,
    layouts: Vec<(String, (Vec<ButtonGeom>, Canvas))>,
    current: Option<String>,
    assets: Vec<(String, MenuAssets)>,
    caches: crate::encode::Caches,
    dvdcc: captions::Crate,
    udf: discimage::Crate,
    env_font: Option<String>,
    candidates: menu::Candidates,
    py311: bool,
    runner: subtitles::RealRunner,
    plan: Option<Plan>,
    hd: Option<Project>,
    drawn: Option<Project>,
}

impl<'a, 'h> ProdEnv<'a, 'h> {
    pub fn new(t: &'a mut Tools<'h>, menu_tools: &'a mut Tools<'h>, rep: &'a mut Reporter, env_font: Option<String>,
               candidates: menu::Candidates, py311: bool) -> Self {
        ProdEnv {
            t,
            menu_tools: Some(menu_tools),
            mb: None,
            rep,
            project: None,
            work: None,
            probes: Json::Obj(vec![]),
            sub_font: None,
            renderer: None,
            colours: vec![],
            layouts: vec![],
            current: None,
            assets: vec![],
            caches: crate::encode::Caches::default(),
            dvdcc: captions::Crate::default(),
            udf: discimage::Crate,
            env_font,
            candidates,
            py311,
            runner: subtitles::RealRunner { bundled: crate::gui::sys::bundled_dir() },
            plan: None,
            hd: None,
            drawn: None,
        }
    }

    fn p(&self) -> Result<&Project> {
        match &self.project {
            Some(p) => Ok(p),
            None => raise("RuntimeError", "the build has not shown its project"),
        }
    }

    /// The title `id` (an angle's stream: its title, with that id and source).
    fn title(&self, id: &str, source: &Json) -> Result<Title> {
        let p = self.p()?;
        if let Some(t) = p.title(id) {
            return Ok(t.clone());
        }
        if let Some(k) = id.rfind("-angle") {
            if let Some(t) = p.title(&id[..k]) {
                let mut v = t.clone();
                if let Some(n) = id[k + 6..].parse::<usize>().ok().filter(|n| *n > 1) {
                    v.look = t.angle_look(n - 2);
                }
                v.id = id.to_string();
                v.source = source.as_str().map(str::to_string);
                return Ok(v);
            }
        }
        raise("KeyError", py::repr_str(id))
    }

    /// Where texts and pictures over titles are kept from one build to the
    /// next: the project's cache (2.0, §492)
    fn drawn_in(&self) -> Option<String> {
        let base = &self.project.as_ref()?.base_dir;
        crate::settings::cache_dir(&crate::settings::ProcessEnv, base).ok().map(|d| join(&d, "overlays"))
    }

    fn mb(&mut self) -> Result<&mut MenuBuilder<'a, 'h>> {
        match self.mb.as_mut() {
            Some(m) => Ok(m),
            None => raise("RuntimeError", "no menu builder"),
        }
    }

    fn warnings(&mut self) {
        let w = self.mb.as_mut().and_then(|m| m.warnings.as_mut()).map(std::mem::take).unwrap_or_default();
        for x in w {
            self.rep.warn(&s(&x));
        }
    }

    fn encoder_call(&mut self, f: impl FnOnce(&mut crate::encode::Encoder) -> Result<Json>) -> Result<Json> {
        let mut e = crate::encode::Encoder::new(self.t, &mut self.dvdcc, &mut self.caches);
        f(&mut e)
    }

    fn dispatch(&mut self, name: &str, a: &Json) -> Result<Json> {
        let str_of = |k: &str| arg(a, k).as_str().map(str::to_string);
        match name {
            "tools.require" => {
                let names: Vec<String> = arg(a, "names").as_arr().map_or(vec![], |v| v.iter().map(Json::to_str).collect());
                let names: Vec<&str> = names.iter().map(String::as_str).collect();
                let pref = str_of("iso_preference").unwrap_or_else(|| "auto".into());
                self.t.require(&names, arg(a, "need_drawtext").truthy(), arg(a, "need_iso").truthy(), &pref)?;
                Ok(Json::Null)
            }
            "tools.check_cancelled" => crate::tools::check_cancelled().map(|_| Json::Null),
            "tools.has_filter" => Ok(Json::Bool(self.t.has_filter(&str_of("name").unwrap_or_default(), None))),
            "tools.has_encoder" => Ok(Json::Bool(self.t.has_encoder(&str_of("name").unwrap_or_default(), None))),
            "tools.version" => Ok(self.t.version(&str_of("name").unwrap_or_default()).map_or(Json::Null, Json::Str)),
            "tools.iso_tool" => {
                let (a_, b_) = self.t.iso_tool(&str_of("preference").unwrap_or_else(|| "auto".into()));
                Ok(Json::Arr(vec![a_.map_or(Json::Null, Json::Str), b_.map_or(Json::Null, Json::Str)]))
            }
            "encode.probe" => {
                let path = str_of("path").unwrap_or_default();
                self.encoder_call(|e| e.probe(&path))
            }
            "encode.longest_gop" => {
                let path = str_of("path").unwrap_or_default();
                self.encoder_call(|e| Ok(e.longest_gop(&path, &Json::Int(60))?.map_or(Json::Null, Json::Int)))
            }
            "encode.audio_rates" => {
                let path = str_of("path").unwrap_or_default();
                let k = arg(a, "stream").f() as i64;
                self.encoder_call(|e| {
                    Ok(e.audio_rates(&path, k)?.map_or(Json::Null, |(x, y)| Json::Arr(vec![Json::Int(x), Json::Int(y)])))
                })
            }
            "encode.encode_title" => {
                let t = self.title(&str_of("title").unwrap_or_default(), arg(a, "source"))?;
                let p = self.p()?;
                let disc = edisc(&crate::buildflow::disc_for(p, &t));
                let et = etitle(&t);
                let work = self.work.clone().unwrap_or_default();
                let probes = self.probes.clone();
                let out = str_of("out").unwrap_or_default();
                let (info, bps) = (arg(a, "info").clone(), arg(a, "bps").clone());
                let two = arg(a, "two_pass").truthy();
                let frames = match arg(a, "frames") { Json::Int(i) => Some(*i), _ => None };
                let tid = t.id.clone();
                let drawn = self.drawn_in();
                let rep = &mut *self.rep;
                let mut e = crate::encode::Encoder::new(&mut *self.t, &mut self.dvdcc, &mut self.caches);
                e.drawn = drawn;
                e.picture = str_of("picture");
                let mut prog = |f: f64| {
                    // (the reporter's progress, as Python's on_progress)
                    rep.progress(now(), &s("encode"), f, &s(&tid), &Json::Null);
                };
                let r = e.encode_title(&et, &info, &disc, &bps, &out, &work, two, Some(&mut prog), Some(&probes), frames).map(Json::Str);
                for m in std::mem::take(&mut e.outside) {
                    self.rep.warn(&Json::Str(m));
                }
                r
            }
            "encode.same_picture" => {
                let mut e = crate::encode::Encoder::new(&mut *self.t, &mut self.dvdcc, &mut self.caches);
                e.same_picture(&str_of("made").unwrap_or_default(), &str_of("out").unwrap_or_default()).map(Json::Bool)
            }
            "encode.check_end" => {
                let t = self.title(&str_of("title").unwrap_or_default(), arg(a, "source"))?;
                let name = if t.name.truthy() { t.name.to_str() } else { t.id.clone() };
                let mut e = crate::encode::Encoder::new(&mut *self.t, &mut self.dvdcc, &mut self.caches);
                e.check_end(&etitle(&t), &name, arg(a, "info"), &str_of("out").unwrap_or_default())?;
                Ok(Json::Null)
            }
            "menu.disc_font" => {
                let p = self.p()?;
                let text = menu::menu_text(p)?;
                let f = menu::disc_font(p, Some(&text), &str_of("cue_text").unwrap_or_default(), self.env_font.as_deref(),
                                        &self.candidates)?;
                Ok(Json::Str(f))
            }
            "menu.find_font" => Ok(Json::Str(menu::find_font(
                str_of("explicit").as_deref(),
                &str_of("text").unwrap_or_default(),
                self.env_font.as_deref(),
                &self.candidates,
            )?)),
            "menu.check_element_fonts" => {
                menu::check_element_fonts(self.p()?, str_of("font").as_deref(), &crate::gui::sys::SysFc)?;
                crate::titleoverlay::check_fonts(self.p()?, self.env_font.as_deref(), &self.candidates)?;
                Ok(Json::Null)
            }
            "menu.link_font" => Ok(Json::Str(menu::link_font(&str_of("font").unwrap_or_default(),
                                                             &str_of("folder").unwrap_or_default())?)),
            "menu.builder" => {
                let p = self.p()?.clone();
                let work = self.work.clone().unwrap_or_default();
                let Some(mt) = self.menu_tools.take() else {
                    return raise("RuntimeError", "one menu builder a build");
                };
                let font = str_of("font");
                let mb = MenuBuilder::new(&p, &work, true, font.as_deref(), mt, &crate::gui::sys::SysFc,
                                          self.candidates.clone())?;
                self.mb = Some(mb);
                let f = self.mb()?.font()?;
                let src = self.mb()?.font_source.clone();
                Ok(Json::Obj(vec![("font".into(), Json::Str(f)), ("font_source".into(), src.map_or(Json::Null, Json::Str))]))
            }
            "menu.layout" => {
                let id = str_of("menu").unwrap_or_default();
                let m = self.p()?.menu(&id).cloned();
                let Some(m) = m else { return raise("KeyError", py::repr_str(&id)) };
                let geoms = self.mb()?.layout(&m, None)?;
                self.warnings();
                self.current = Some(id.clone());
                self.keep(&id, geoms.clone(), None);
                Ok(Json::Arr(geoms.iter().map(ButtonGeom::json).collect()))
            }
            "menu.highlight_canvas" => {
                let id = self.current.clone().unwrap_or_default();
                let geoms = self.layouts.iter().find(|(k, _)| *k == id).map(|(_, v)| v.0.clone()).unwrap_or_default();
                let Some(m) = self.p()?.menu(&id).cloned() else { return raise("KeyError", py::repr_str(&id)) };
                let c = self.mb()?.dvd_canvas(&m, &geoms)?;
                self.keep(&id, geoms, Some(c));
                Ok(Json::Null)
            }
            "menu.buttons_json" => {
                let id = str_of("menu").unwrap_or_default();
                let geoms = self.layouts.iter().find(|(k, _)| *k == id).map(|(_, v)| v.0.clone()).unwrap_or_default();
                let assets = MenuAssets {
                    menu_id: id,
                    base_png: String::new(),
                    highlight_png: String::new(),
                    select_png: String::new(),
                    buttons: geoms,
                    buttons_json: None,
                    mpg: None,
                    normal_png: str_of("normal_png"),
                    intro_mpg: None,
                };
                Ok(Json::Str(self.mb()?.buttons_json(&assets)?))
            }
            "menu.prepare" => {
                // (prepared and encoded here: the build reads the stream's
                // name off what prepare gave, which Python's encode fills in)
                let id = str_of("menu").unwrap_or_default();
                let m = self.p()?.menu(&id).cloned();
                let Some(m) = m else { return raise("KeyError", py::repr_str(&id)) };
                let mut assets = self.mb()?.prepare(&m)?;
                self.warnings();
                self.current = Some(id.clone());
                self.keep(&id, assets.buttons.clone(), None);
                let rep = &mut *self.rep;
                let mut prog = |f: f64| {
                    rep.progress(now(), &s("menu"), f, &s(&id), &Json::Null);
                };
                let Some(mb) = self.mb.as_mut() else { return raise("RuntimeError", "no menu builder") };
                let out = mb.encode(&m, &mut assets, &mut prog)?;
                self.warnings();
                let j = assets.json();
                self.assets.retain(|(k, _)| *k != id);
                self.assets.push((id, assets));
                let _ = out;
                Ok(j)
            }
            "menu.encode" => {
                let id = str_of("menu").unwrap_or_default();
                match self.assets.iter().find(|(x, _)| *x == id) {
                    Some((_, a)) => Ok(a.mpg.clone().map_or(Json::Null, Json::Str)),
                    None => raise("KeyError", py::repr_str(&id)),
                }
            }
            "menu.encode_transition" => {
                let (path, out) = (str_of("path").unwrap_or_default(), str_of("out").unwrap_or_default());
                let name = crate::pypath::basename(&path);
                let rep = &mut *self.rep;
                let mut prog = |f: f64| {
                    rep.progress(now(), &s("menu"), f, &s(&name), &Json::Null);
                };
                let Some(mb) = self.mb.as_mut() else { return raise("RuntimeError", "no menu builder") };
                Ok(Json::Str(mb.encode_transition(&path, &out, &mut prog)?))
            }
            "build.menu_checks" => {
                // (build.py's menu_checks lays the menus out in a folder of its
                // own; the overlaps are refused, the rest are warnings)
                let p = self.p()?.clone();
                let (issues, mut warnings, passed) = menu_checks(&p, str_of("font").as_deref(), &self.candidates)?;
                warnings.extend(passed.iter().map(passed_text));
                Ok(Json::Arr(vec![Json::Arr(issues), Json::Arr(warnings.into_iter().map(Json::Str).collect())]))
            }
            "reopen.pictures" => {
                let p = self.p()?.clone();
                let id = str_of("title").unwrap_or_default();
                let Some(t) = p.title(&id).cloned() else { return raise("KeyError", py::repr_str(&id)) };
                let Some(sub) = t.subtitles.get(arg(a, "track").f() as usize) else { return raise("IndexError", "list index out of range") };
                let cache = self.cache_dir(&p.base_dir);
                // (3 colours a picture and 16 a title: shared by its tracks)
                let few = (15 / t.subtitles.len().max(1)).clamp(3, 6);
                let list = crate::reopen::pictures::cues(self.t, &cache, sub, &t.clips, arg(a, "bluray").truthy(), p.disc.height(), few)?;
                Ok(Json::Arr(list))
            }
            "subtitles.load_subtitles" => {
                let cues = subtitles::load_subtitles(&str_of("path").unwrap_or_default(),
                                                     &str_of("standard").unwrap_or_else(|| "NTSC".into()))?;
                Ok(Json::Arr(cues.iter().map(subtitles::Cue::json).collect()))
            }
            "subtitles.unfit" => {
                let cues: Vec<subtitles::Cue> =
                    arg(a, "cues").as_arr().map_or(vec![], |v| v.iter().map(subtitles::Cue::from_json).collect());
                let face = self.sub_font.as_deref().and_then(|f| crate::fontfaces::Font::open(f).ok());
                let small = subtitles::unfit(&cues, arg(a, "style"), arg(a, "height").f() as i64, arg(a, "width").f() as i64,
                                             face.as_ref(), arg(a, "position").as_str().unwrap_or("bottom"))?;
                Ok(Json::Arr(small.into_iter().map(|k| Json::Int(k as i64)).collect()))
            }
            "subtitles.renderer" => {
                self.renderer = Some((str_of("folder").unwrap_or_default(), str_of("font").unwrap_or_default(),
                                      arg(a, "width").f() as i64));
                self.colours.clear();
                Ok(Json::Null)
            }
            "subtitles.stream_xml" => {
                let Some((folder, font, dw)) = self.renderer.clone() else {
                    return raise("RuntimeError", "no subtitle renderer");
                };
                let d = &self.p()?.disc;
                let disc = subtitles::SubDisc { width: d.width(), height: d.height(), standard: d.standard.clone() };
                let (ff, fp) = (self.t.find("ffmpeg"), self.t.find("ffprobe"));
                let cues: Vec<subtitles::Cue> =
                    arg(a, "cues").as_arr().map_or(vec![], |v| v.iter().map(subtitles::Cue::from_json).collect());
                let mut r = subtitles::Renderer::new(disc, &folder, &font, dw, arg(a, "style").clone(), ff, fp,
                                                     &self.runner, !self.py311);
                r.colours = std::mem::take(&mut self.colours);
                let path = r.stream_xml(&cues, &arg(a, "lang").to_str(), arg(a, "index").f() as i64,
                                        arg(a, "position").as_str().unwrap_or("bottom"), arg(a, "color").as_str(),
                                        arg(a, "forced").truthy());
                self.colours = std::mem::take(&mut r.colours);
                Ok(Json::Str(path?))
            }
            "subtitles.colours" => Ok(Json::Int(self.colours.len() as i64)),
            "subtitles.mux_streams" => {
                let xmls: Vec<String> = arg(a, "xmls").as_arr().map_or(vec![], |v| v.iter().map(Json::to_str).collect());
                let (out, pal) = subtitles::mux_streams(&str_of("mpg").unwrap_or_default(), &xmls,
                                                        &str_of("standard").unwrap_or_default())?;
                Ok(Json::Arr(vec![
                    Json::Str(out),
                    Json::Arr(pal.iter().map(|c| Json::Arr(c.iter().map(|x| Json::Int(*x)).collect())).collect()),
                ]))
            }
            "titlebuttons.mux" => {
                let t = self.title(&str_of("title").unwrap_or_default(), &Json::Null)?;
                let fps = arg(a, "fps").as_arr().cloned().unwrap_or_default();
                let fps = (fps.first().map_or(30000, |x| x.f() as i64), fps.get(1).map_or(1001, |x| x.f() as i64));
                let length = match arg(a, "duration") {
                    Json::Int(i) => Some(vtskit::py::Num::Int(*i)),
                    Json::Float(f) => Some(vtskit::py::Num::Float(*f)),
                    _ => None,
                };
                Ok(Json::Str(crate::titlebuttons::mux(&t, &str_of("mpg").unwrap_or_default(), fps, length,
                                                      arg(a, "width").f() as i64, arg(a, "height").f() as i64,
                                                      crate::author::button_streams(self.p()?))?))
            }
            "videots.write" => {
                let p = self.p()?.clone();
                let layouts = self.layouts.clone();
                let py311 = self.py311;
                crate::tried::made::dvd(&p, &layouts, arg(a, "title_files"), arg(a, "angle_files"), arg(a, "menu_files"));
                let mut probe = |path: &Json| -> Result<Json> {
                    let path = path.to_str();
                    let mut e = crate::encode::Encoder::new(self.t, &mut self.dvdcc, &mut self.caches);
                    e.probe(&path)
                };
                let wrote = crate::videots::write(&p, arg(a, "menu_files"), arg(a, "title_files"), &str_of("out_dir").unwrap_or_default(),
                                                  arg(a, "transition_files"), &layouts, arg(a, "palettes"), arg(a, "angle_files"),
                                                  &mut probe, py311)?;
                Ok(Json::Arr(wrote.into_iter().map(Json::Str).collect()))
            }
            "tools.run" => {
                let cmd: Vec<String> = arg(a, "cmd").as_arr().map_or(vec![], |v| v.iter().map(Json::to_str).collect());
                let o = crate::tools::RunOpts { what: str_of("what"), ..Default::default() };
                crate::tools::run(self.t, &cmd, o)?;
                Ok(Json::Null)
            }
            other => self.dispatch_10b(other, a),
        }
    }

    fn keep(&mut self, id: &str, geoms: Vec<ButtonGeom>, canvas: Option<Canvas>) {
        let c = canvas.unwrap_or(Canvas { width: 0, height: 0, pixels: vec![] });
        match self.layouts.iter_mut().find(|(k, _)| k == id) {
            Some(e) => e.1 = (geoms, c),
            None => self.layouts.push((id.to_string(), (geoms, c))),
        }
    }
}

/// What the cache keeps is named after this, not after the program: an update throws no encoded video away (§531).
/// Raised when the same project gives other bytes, which `tools/recipe.py` finds out.
pub const RECIPE: &str = "2.1";
/// Earlier encodes (2.0 and the signature shared by 1.6.33–35) remain usable:
/// §597 repairs a cached Blu-ray title's opening timestamp on the work copy.
pub const SAME_ENCODES: [&str; 2] = ["2.0", "902373393aaf704a"];

impl Env for ProdEnv<'_, '_> {
    fn call(&mut self, name: &str, args: Json) -> Result<Json> {
        let r = self.dispatch(name, &args);
        if let (Err(e), Ok(_)) = (&r, std::env::var("ONCEMORE_DEBUG_ENV")) {
            eprintln!("{name}: {} {:?}", e.kind, e.message);
        }
        r
    }
    fn report(&mut self, what: &str, args: Vec<Json>) {
        let g = |k: usize| args.get(k).cloned().unwrap_or(Json::Null);
        match what {
            "step" => self.rep.step(&g(0), &g(1), &g(2)),
            "info" => self.rep.info(&g(0)),
            "warn" => self.rep.warn(&g(0)),
            "debug" => {
                let _ = self.rep.debug(&g(0));
            }
            "work" => {
                let _ = self.rep.work(&g(0), &g(1));
            }
            "progress" => self.rep.progress(now(), &g(0), g(1).f(), &g(2), &Json::Null),
            _ => {}
        }
    }
    fn code_signature(&mut self) -> String {
        RECIPE.to_string()
    }
    fn slideshow_code(&mut self) -> String {
        slideshow_code()
    }
    fn cache_dir(&mut self, base: &str) -> String {
        crate::settings::cache_dir(&crate::settings::ProcessEnv, base).unwrap_or_else(|_| join(base, ".oncemore-cache"))
    }
    fn cache_limit(&mut self) -> (Json, Json) {
        let e = crate::settings::ProcessEnv;
        (crate::settings::cache_limit_bytes(&e).unwrap_or(Json::Null), crate::settings::cache_limit_gb(&e).unwrap_or(Json::Null))
    }
    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        pyos::mkdtemp(prefix)
    }
    fn gettempdir(&mut self) -> String {
        std::env::temp_dir().to_string_lossy().trim_end_matches('/').to_string()
    }
    fn ids(&self) -> (i64, i64) {
        (std::process::id() as i64, 1)
    }
    fn free_space(&mut self, path: &str) -> Option<i64> {
        crate::space::free(path)
    }
    fn udf(&self) -> &dyn Udf {
        &self.udf
    }
    fn dvdcc(&mut self) -> &mut dyn Dvdcc {
        &mut self.dvdcc
    }
    fn py311(&self) -> bool {
        self.py311
    }
    fn sees(&mut self, p: &Project, work: Option<&str>, probes: &[(String, Json)]) {
        if work.is_none() {
            // (inspect: no plan yet, and the HD project made again after it)
            self.plan = None;
            self.hd = None;
        }
        self.project = Some(p.clone());
        if !crate::contract::as_1_6() {
            self.caches.sound = crate::soundmix::folder(&p.base_dir);
        }
        if let Some(w) = work {
            self.work = Some(w.to_string());
        }
        if !probes.is_empty() {
            self.probes = Json::Obj(probes.to_vec());
        }
    }
    fn subtitle_font(&mut self, font: &Json) {
        self.sub_font = font.as_str().filter(|f| !f.is_empty()).map(str::to_string);
    }
    fn sees_plan(&mut self, plan: &Plan) {
        self.plan = Some(plan.clone());
        self.hd = None;
    }
    fn link_effects(&mut self, drawn: &Project) {
        self.drawn = Some(drawn.clone());
    }
}

/// What the check says of a button the keys pass over (the page has its own words for it; §578)
fn passed_text(x: &Json) -> String {
    let of = |k: &str| py::repr_str(&x.get(k).map(Json::to_str).unwrap_or_default());
    format!("menu {}: button {}: the left and right keys pass over it, from {} to {}", of("menu"), of("button"), of("from"), of("to"))
}

/// A text or a button menu_checks draws, its own or moved to the corner
enum Drawn {
    Text(crate::model::Text),
    Button(crate::model::Button),
}

/// build.menu_checks(project, font): (issues, warnings, buttons the keys pass over) of the menus laid
/// out as the build lays them out (overlapping buttons; texts and buttons
/// off the picture or outside the title-safe area)
pub fn menu_checks(p: &Project, font: Option<&str>, candidates: &menu::Candidates) -> Result<(Vec<Json>, Vec<String>, Vec<Json>)> {
    menu_checks_with_widths(p, font, candidates, &mut vec![])
}

pub fn menu_checks_with_widths(p: &Project, font: Option<&str>, candidates: &menu::Candidates, reduced: &mut Vec<Json>) -> Result<(Vec<Json>, Vec<String>, Vec<Json>)> {
    use crate::menu::El;
    let (mut issues, mut warnings, mut passed): (Vec<Json>, Vec<String>, Vec<Json>) = (vec![], vec![], vec![]);
    if p.menus.is_empty() {
        return Ok((issues, warnings, passed));
    }
    let (w, h) = (p.disc.width(), p.disc.height());
    let r = |v: f64| py::round_i(v);
    let (sx0, sy0, sx1, sy1) = (r(w as f64 * 0.1), r(h as f64 * 0.1), w - r(w as f64 * 0.1), h - r(h as f64 * 0.1));
    let work = pyos::mkdtemp("oncemore-check-")?;
    let mut host = ProcessHost::new(&crate::gui::sys::bundled_dir());
    let mut t = Tools::new(&mut host);
    type B = (f64, f64, f64, f64);
    let say = |warnings: &mut Vec<String>, text: String| {
        if !warnings.contains(&text) {
            warnings.push(text);
        }
    };
    let place = |warnings: &mut Vec<String>, where_: &str, what: &str, boxes: &[B], cut: bool, safe: bool| {
        if cut || boxes.iter().any(|b| b.0 < 0.0 || b.1 < 0.0 || b.2 > w as f64 || b.3 > h as f64) {
            say(warnings, format!("{where_}: {what} is drawn partly off the picture ({w} x {h}); what is past the edge is not shown"));
        } else if safe && !boxes.is_empty() {
            let x0 = boxes.iter().map(|b| b.0).fold(f64::INFINITY, f64::min);
            let y0 = boxes.iter().map(|b| b.1).fold(f64::INFINITY, f64::min);
            let x1 = boxes.iter().map(|b| b.2).fold(f64::NEG_INFINITY, f64::max);
            let y1 = boxes.iter().map(|b| b.3).fold(f64::NEG_INFINITY, f64::max);
            if x0 < sx0 as f64 || y0 < sy0 as f64 || x1 > sx1 as f64 || y1 > sy1 as f64 {
                say(warnings, format!(
                    "{where_}: {what} is outside the title-safe area (x {sx0} to {sx1}, y {sy0} to {sy1}); a TV may cut it off"
                ));
            }
        }
    };
    let res = (|| -> Result<()> {
        let mut mb = MenuBuilder::new(p, &work, false, font, &mut t, &crate::gui::sys::SysFc, candidates.clone())?;
        let fb = |m: Option<(i64, i64, i64, i64)>| m.map(|b| (b.0 as f64, b.1 as f64, b.2 as f64, b.3 as f64));
        // ink(name, text, el): the letters' (boxes, cut)
        fn ink(mb: &mut MenuBuilder, name: &str, text: &str, el: El, moved: El, w: i64, h: i64) -> Result<(Vec<(f64, f64, f64, f64)>, bool)> {
            let fb = |m: Option<(i64, i64, i64, i64)>| m.map(|b| (b.0 as f64, b.1 as f64, b.2 as f64, b.3 as f64));
            let bx = match mb.glyphs(name, text, el) {
                Ok(m) => fb(m.bbox()),
                Err(e) if e.kind == "ProjectError" => None,
                Err(e) => return Err(e),
            };
            let Some(bx) = bx else { return Ok((vec![], true)) };
            if bx.0 <= 0.0 || bx.1 <= 0.0 || bx.2 >= w as f64 || bx.3 >= h as f64 {
                return Ok((vec![bx], true));
            }
            let rf = match mb.glyphs(&format!("{name}.ref"), text, moved) {
                Ok(m) => fb(m.bbox()),
                Err(e) if e.kind == "ProjectError" || e.kind == "TypeError" => None,
                Err(e) => return Err(e),
            };
            let cut = rf.is_some_and(|r| bx.2 - bx.0 < r.2 - r.0 - 2.0 || bx.3 - bx.1 < r.3 - r.1 - 2.0);
            Ok((vec![bx], cut))
        }
        let _ = fb;
        // letters(mb): what `ink` asks for, of every menu: each text and label
        // as it stands and as drawn from the corner (one start of ffmpeg, §481)
        let corner = |x: &mut Json, y: &mut Json| (*x, *y) = (Json::Int(0), Json::Int(0));
        let mut own: Vec<(String, String, Drawn)> = vec![];
        for m in &p.menus {
            for (j, t) in m.texts.iter().enumerate() {
                let text = t.text.to_str();
                if !crate::unicode::strip(&text).is_empty() && !El::Text(t).turn().on() {
                    let mut moved = t.clone();
                    corner(&mut moved.x, &mut moved.y);
                    own.push((format!("{}.text{j}", m.id), text.clone(), Drawn::Text(t.clone())));
                    own.push((format!("{}.text{j}.ref", m.id), text, Drawn::Text(moved)));
                }
            }
            for b in &m.buttons {
                if b.label.truthy() && !b.image.as_deref().is_some_and(|x| !x.is_empty()) {
                    let (name, text) = (format!("{}.{}.label", m.id, b.id), b.label.to_str());
                    let mut moved = b.clone();
                    corner(&mut moved.x, &mut moved.y);
                    own.push((name.clone(), text.clone(), Drawn::Button(b.clone())));
                    if !El::Button(b).turn().on() {
                        own.push((format!("{name}.ref"), text, Drawn::Button(moved)));
                    }
                }
            }
        }
        let letters: Vec<(String, String, El)> = own
            .iter()
            .map(|(name, text, d)| {
                let el = match d {
                    Drawn::Text(t) => El::Text(t),
                    Drawn::Button(b) => El::Button(b),
                };
                (name.clone(), text.clone(), el)
            })
            .collect();
        mb.glyphs_together(&letters)?;
        for (i, m) in p.menus.iter().enumerate() {
            let mut pairs = vec![];
            let (geoms, (chosen, idle)) = mb.layout_widths(m, Some(&mut pairs))?;
            let wide = m.highlight_width.f() as i64;
            let normal = m.normal_color.truthy() && m.normal_width.truthy();
            let narrow = if normal { m.normal_width.f() as i64 } else { wide };
            if chosen < wide || (normal && idle < narrow) {
                reduced.push(Json::Obj(vec![
                    ("menu".into(), s(&m.id)),
                    ("selected".into(), Json::Int(chosen)),
                    ("normal".into(), if m.normal_color.truthy() { Json::Int(idle) } else { Json::Null }),
                ]));
            }
            for (a, b) in pairs {
                issues.push(crate::errors::issue(
                    Json::Str(format!("menus[{i}].buttons")),
                    Json::Str(format!("menu {}: buttons {} and {} overlap; move them apart", py::repr_str(&m.id), py::repr_str(&a), py::repr_str(&b))),
                    s("buttons_overlap"),
                    vec![("menu".into(), s(&m.id)), ("a".into(), s(&a)), ("b".into(), s(&b))],
                ));
            }
            // (§578)
            let keys: Vec<_> = m.buttons.iter().zip(&geoms).map(|(b, g)| (s(&b.id), g.rect.map(|v| v as f64), Json::Obj(b.nav.clone()))).collect();
            for x in crate::navigation::passed_over(&keys) {
                let id = |k: usize| s(&m.buttons[k].id);
                passed.push(Json::Obj(vec![
                    ("menu".into(), s(&m.id)),
                    ("button".into(), id(x.button)),
                    ("from".into(), id(x.from)),
                    ("to".into(), id(x.to)),
                    ("row".into(), Json::Arr(x.row.iter().map(|&k| id(k)).collect())),
                ]));
            }
            let (where_, safe) = (format!("menu {}", py::repr_str(&m.id)), !m.generated);
            for (j, t) in m.texts.iter().enumerate() {
                let text = t.text.to_str();
                if crate::unicode::strip(&text).is_empty() || El::Text(t).turn().on() {
                    continue;
                }
                let mut moved = t.clone();
                moved.x = Json::Int(0);
                moved.y = Json::Int(0);
                let (boxes, cut) = ink(&mut mb, &format!("{}.text{j}", m.id), &text, El::Text(t), El::Text(&moved), w, h)?;
                let first: String = crate::chapterfile::splitlines(&text).first().cloned().unwrap_or_default().chars().take(20).collect();
                place(&mut warnings, &where_, &format!("text {} ({})", j + 1, py::repr_str(&first)), &boxes,
                      cut || t.x.f() < 0.0 || t.y.f() < 0.0, safe);
            }
            for (b, g) in m.buttons.iter().zip(geoms.iter()) {
                let what = format!("button {}", py::repr_str(&b.id));
                if El::Button(b).turn().on() {
                    let [x0, y0, x1, y1] = g.rect;
                    place(&mut warnings, &where_, &what, &[(x0 as f64, y0 as f64, (x1 + 1) as f64, (y1 + 1) as f64)], false, safe);
                    continue;
                }
                let (mut boxes, mut cut): (Vec<B>, bool) = (vec![], false);
                if b.highlight == s("drawn") {
                    if let Some(a) = &b.area {
                        boxes.push((a.x.f(), a.y.f(), a.x.f() + a.w.f(), a.y.f() + a.h.f()));
                    }
                }
                if b.image.is_some() {
                    let (_, ih, sw) = mb.image_box(&m.id, b, None)?;
                    boxes.push((b.x.f(), b.y.f(), b.x.f() + sw as f64, b.y.f() + ih as f64));
                } else if b.label.truthy() {
                    let mut moved = b.clone();
                    moved.x = Json::Int(0);
                    moved.y = Json::Int(0);
                    let (got, c) = ink(&mut mb, &format!("{}.{}.label", m.id, b.id), &b.label.to_str(), El::Button(b), El::Button(&moved), w, h)?;
                    boxes.extend(got);
                    cut = c;
                }
                if let Some(t) = &b.thumb {
                    boxes.push((t.x.f(), t.y.f(), t.x.f() + t.w.f(), t.y.f() + t.h.f()));
                }
                place(&mut warnings, &where_, &what, &boxes, cut || b.x.f() < 0.0 || b.y.f() < 0.0, safe);
            }
        }
        Ok(())
    })();
    pyos::rmtree(&work);
    res?;
    Ok((issues, warnings, passed))
}

// -- step 10b (§436): the slideshows, the link transitions and the Blu-ray ----------

/// encode.run_ffmpeg for slideshow.render
pub(crate) struct SlideRun<'x, 'h> {
    pub(crate) t: &'x mut Tools<'h>,
    pub(crate) dvdcc: &'x mut captions::Crate,
    pub(crate) caches: &'x mut crate::encode::Caches,
}

impl crate::slideshow::SlideHost for SlideRun<'_, '_> {
    fn run_ffmpeg(&mut self, args: &[String], duration: Json, log: &str, what: &str, on_progress: crate::slideshow::OnProgress) -> Result<()> {
        let mut e = crate::encode::Encoder::new(&mut *self.t, &mut *self.dvdcc, &mut *self.caches);
        e.run_ffmpeg(args, duration.f(), log, on_progress, None, what, None)
    }
}

pub(crate) struct SlideSteps<'x>(pub(crate) &'x mut Reporter);

impl crate::slideshow::SlideReporter for SlideSteps<'_> {
    fn step(&mut self, step: &str, message: &str, item: &str) {
        self.0.step(&s(step), &s(message), &s(item));
    }
    fn progress(&mut self, step: &str, fraction: f64, item: &str) {
        self.0.progress(now(), &s(step), fraction, &s(item), &Json::Null);
    }
}

/// linkfx.render's MenuBuilder and ffmpeg
struct LinkRun<'x, 'h> {
    t: Option<&'x mut Tools<'h>>,
    mb: Option<MenuBuilder<'x, 'h>>,
    drawn: &'x Project,
    candidates: menu::Candidates,
}

impl crate::linkfx::LinkHost for LinkRun<'_, '_> {
    fn builder(&mut self, work: &str, font: &str) -> Result<i64> {
        let Some(t) = self.t.take() else { return raise("RuntimeError", "one menu builder a transition") };
        let mb = MenuBuilder::new(self.drawn, work, false, Some(font), t, &crate::gui::sys::SysFc, self.candidates.clone())?;
        let dw = mb.dw;
        self.mb = Some(mb);
        Ok(dw)
    }
    fn render_base(&mut self, _work: &str, menu: &crate::model::Menu) -> Result<String> {
        match self.mb.as_mut() {
            Some(mb) => mb.render_base(menu),
            None => raise("RuntimeError", "no menu builder"),
        }
    }
    fn run_ffmpeg(&mut self, args: &[String], duration: f64, log: &str, what: &str) -> Result<()> {
        match self.mb.as_mut() {
            Some(mb) => mb.encoder(|e| e.run_ffmpeg(args, duration, log, None, None, what, None)),
            None => raise("RuntimeError", "no menu builder"),
        }
    }
}

pub fn bd_titles(p: &Project) -> Vec<BdTitle> {
    p.titles.iter().map(|t| BdTitle::of(t, &Json::Obj(vec![]))).collect()
}

fn video_of(p: &Project) -> String {
    p.disc.bluray_video.as_str().map_or_else(|| p.disc.bluray_video.to_str(), str::to_string)
}

impl ProdEnv<'_, '_> {
    /// A title as the call states it (title_state), over the build's own
    fn state_title(&self, state: &Json) -> Result<BdTitle> {
        let t = self.title(&arg(state, "id").to_str(), arg(state, "source"))?;
        Ok(BdTitle::of(&t, state))
    }

    /// The build's title `id` (an angle's: its stream) as bluray reads it
    fn bd_title(&self, a: &Json) -> Result<BdTitle> {
        let t = self.title(&arg(a, "title").to_str(), arg(a, "source"))?;
        Ok(BdTitle::of(&t, &Json::Obj(vec![])))
    }

    fn bd_disc(&self) -> Result<BdDisc> {
        Ok(BdDisc::of(&self.p()?.disc))
    }

    fn probes(&self) -> Vec<(String, Json)> {
        self.plan.as_ref().map(|x| x.probes.clone()).unwrap_or_default()
    }

    /// bdmenu.hd_project(project, plan's probe or encode.probe), once a plan
    fn hd(&mut self) -> Result<Project> {
        if let Some(h) = &self.hd {
            return Ok(h.clone());
        }
        let p = self.p()?.clone();
        let probes = self.probes();
        let (t, dvdcc, caches) = (&mut *self.t, &mut self.dvdcc, &mut self.caches);
        let h = crate::bdmenu::hd_project(&p, &mut |path: &str| match probes.iter().find(|(k, _)| k == path) {
            Some((_, v)) if v.truthy() => Ok(v.clone()),
            _ => crate::encode::Encoder::new(&mut *t, &mut *dvdcc, &mut *caches).probe(path),
        })?;
        self.hd = Some(h.clone());
        Ok(h)
    }

    fn dispatch_10b(&mut self, name: &str, a: &Json) -> Result<Json> {
        let str_of = |k: &str| arg(a, k).as_str().map(str::to_string);
        let compensated = !self.py311;
        match name {
            "slideshow.ensure" => {
                let id = str_of("title").unwrap_or_default();
                let p = self.p()?.clone();
                let Some(t) = p.title(&id).cloned() else { return raise("KeyError", py::repr_str(&id)) };
                let Some(m) = &t.slideshow else { return raise("AttributeError", "'NoneType' object has no attribute 'slides'") };
                let show = crate::slideshow::Show::from_model(m);
                let disc = crate::buildflow::disc_for(&p, &t);
                let source = t.source.clone().unwrap_or_default();
                let mut host = SlideRun { t: &mut *self.t, dvdcc: &mut self.dvdcc, caches: &mut self.caches };
                let mut steps = SlideSteps(&mut *self.rep);
                let done = crate::slideshow::ensure(&id, &source, &show, &disc, &str_of("log").unwrap_or_default(), compensated,
                                                    &mut host, Some(&mut steps))?;
                Ok(Json::Bool(done))
            }
            "linkfx.render" => {
                let Some(drawn) = self.drawn.clone() else { return raise("RuntimeError", "no project to draw from") };
                let (mid, bid) = (str_of("menu").unwrap_or_default(), str_of("button").unwrap_or_default());
                let Some(m) = drawn.menu(&mid).cloned() else { return raise("KeyError", py::repr_str(&mid)) };
                let Some(b) = m.buttons.iter().find(|x| x.id == bid).cloned() else { return raise("StopIteration", "") };
                let font = arg(a, "font").to_str();
                let mut host = LinkRun { t: Some(&mut *self.t), mb: None, drawn: &drawn, candidates: self.candidates.clone() };
                let out = crate::linkfx::render(&drawn, &m, &b, &str_of("out").unwrap_or_default(), &font, None, &mut host)?;
                Ok(Json::Str(out))
            }
            "bluray.coded_for_fields" => {
                Ok(bluray::coded_for_fields(self.t, &str_of("path").unwrap_or_default())?.map_or(Json::Null, Json::Bool))
            }
            "bluray.headers_problem" => {
                let fps = arg(a, "fps").as_arr().cloned().unwrap_or_default();
                let fps = (fps.first().map_or(0, |x| x.f() as i64), fps.get(1).map_or(1, |x| x.f() as i64));
                let video = video_of(self.p()?);
                Ok(bluray::headers_problem(self.t, &str_of("path").unwrap_or_default(), fps, &video)?.map_or(Json::Null, Json::Str))
            }
            "bluray.copy_compliance" => {
                let fps = arg(a, "fps").as_arr().cloned().unwrap_or_default();
                let fps = (fps.first().map_or(0, |x| x.f() as i64), fps.get(1).map_or(1, |x| x.f() as i64));
                let video = match arg(a, "video") {
                    Json::Str(v) => v.clone(),
                    _ => video_of(self.p()?),
                };
                Ok(Json::Arr(bluray::copy_compliance(arg(a, "info"), fps, &video)?.into_iter().map(Json::Str).collect()))
            }
            "bluray.title_max_bps" => {
                let t = self.state_title(arg(a, "title"))?;
                // (the plan's peak once there is one; inspect asks with the most)
                let most = match &self.plan {
                    // (a title's own, where the whole disc is used: §501)
                    Some(pl) => pl.d.get("title_peak").unwrap_or(pl.get("max_bps")).clone(),
                    None => Json::Int(if t.uhd.is_some() { crate::bdkind::known("2160").max_bps } else { bluray::MAX_VIDEO_BPS }),
                };
                bluray::title_max_bps(&t, &most)
            }
            "bluray.hardware_blocked" => {
                let t = self.state_title(arg(a, "title"))?;
                Ok(bluray::hardware_blocked(&t, &self.bd_disc()?)?.map_or(Json::Null, s))
            }
            "bluray.hardware_for" => {
                let t = self.state_title(arg(a, "title"))?;
                let d = self.bd_disc()?;
                Ok(Json::Bool(bluray::hardware_for(self.t, &t, &d)?))
            }
            "bluray.hd_frame" => {
                let hd = graphics_frame(&self.p()?.disc)?;
                Ok(Json::Obj(vec![("height".into(), Json::Int(hd.height)), ("dar".into(), Json::Float(hd.dar))]))
            }
            "bluray.plan" => {
                let items: Vec<bluray::PlanItem> = arg(a, "items")
                    .as_arr()
                    .cloned()
                    .unwrap_or_default()
                    .iter()
                    .map(|it| {
                        let v = it.as_arr().cloned().unwrap_or_default();
                        let g = |k: usize| v.get(k).cloned().unwrap_or(Json::Null);
                        (g(0), g(1), v.get(2).cloned())
                    })
                    .collect();
                let inf = arg(a, "capacity") == &s("inf");
                let capacity = if inf { i64::MAX } else { arg(a, "capacity").f() as i64 };
                let max = match arg(a, "max_bps") {
                    Json::Null => None,
                    v => Some(v.f() as i64),
                };
                let kind = bluray::PlanOpts::of(if arg(a, "uhd").truthy() { "2160" } else { "1080" });
                let mut out = bluray::plan_of(&items, capacity, arg(a, "menu_seconds"), arg(a, "other_bytes").f() as i64,
                                              arg(a, "bigger").as_str(), max, &kind, compensated)?;
                if inf {
                    if let Json::Obj(o) = &mut out {
                        crate::json::set(o, "capacity", s("inf"));
                    }
                }
                Ok(out)
            }
            "bluray.encode_title" => {
                let source = self.title(&arg(a, "title").to_str(), arg(a, "source"))?;
                let mut t = BdTitle::of(&source, &Json::Obj(vec![]));
                if !arg(a, "copy").truthy() {
                    (t.bd_copy, t.bd_headers) = (false, false);
                }
                let d = self.bd_disc()?;
                let work = self.work.clone().unwrap_or_default();
                let probes = Json::Obj(self.probes());
                let item = t.e.id.split("-angle").next().unwrap_or_default().to_string();
                let mut said = vec![];
                let drawn = self.drawn_in();
                let rep = &mut *self.rep;
                let log = str_of("log");
                let mut wrote = crate::bdfit::Wrote::default();
                let first = arg(a, "pass") == &Json::Int(1);
                let (step, pass) = match arg(a, "pass") {
                    Json::Int(1) => ("encode", crate::bdfit::Pass::First {
                        log: log.unwrap_or_default(), limit: arg(a, "limit").f() as i64, wrote: &mut wrote }),
                    // (the hardware encoder is told its rate in its only pass too)
                    Json::Int(n) => (if *n == 2 { "fit" } else { "encode" },
                                     crate::bdfit::Pass::Second { log, rate: arg(a, "rate").f() as i64 }),
                    _ => ("encode", crate::bdfit::Pass::One),
                };
                let mut prog = |f: f64| rep.progress(now(), &s(step), f, &s(&item), &Json::Null);
                let o = bluray::TitleOpts {
                    fast: arg(a, "fast").truthy(),
                    probes: Some(probes),
                    sups: arg(a, "sups").as_arr().map_or(vec![], |v| v.iter().map(Json::to_str).collect()),
                    popup: str_of("popup"),
                    frames: match arg(a, "frames") { Json::Int(i) => Some(*i), _ => None },
                    on_progress: Some(&mut prog),
                    warn: Some(&mut said),
                    pass,
                };
                let mut e = crate::encode::Encoder::new(&mut *self.t, &mut self.dvdcc, &mut self.caches);
                e.drawn = drawn;
                e.picture = str_of("picture");
                let r = bluray::encode_title(&mut e, &t, arg(a, "info"), &d, arg(a, "bps"), &str_of("out").unwrap_or_default(),
                                             &work, o)?;
                said.append(&mut e.outside);
                for m in &said {
                    self.rep.warn(&s(m));
                }
                // Compare a remux with its cached picture only after both have
                // the same opening timestamp (§493, §597). An oversized first
                // pass retained only the measurements, not a finished title.
                if !first || !wrote.over {
                    crate::buildflow::bd::ac3_start(&source, &r, false)?;
                }
                if first {
                    return Ok(Json::Obj(vec![("bytes".into(), Json::Int(wrote.bytes)), ("over".into(), Json::Bool(wrote.over))]));
                }
                Ok(Json::Str(r))
            }
            "bluray.check_hardware_output" => {
                let t = self.bd_title(a)?;
                let d = self.bd_disc()?;
                let mut e = crate::encode::Encoder::new(&mut *self.t, &mut self.dvdcc, &mut self.caches);
                bluray::check_hardware_output(&mut e, &t, &str_of("out").unwrap_or_default(), &d, arg(a, "bps"),
                                              bluray::ReadBack { probe: None, gop: None, slices: None })
            }
            "bluray.picture_count" => bluray::picture_count(self.t, &str_of("path").unwrap_or_default()),
            "uhd.facts" => crate::uhd::facts(self.t, &str_of("path").unwrap_or_default()),
            "uhd.peak" => Ok(Json::Float(crate::uhd::peak_bps(self.t, &str_of("path").unwrap_or_default())?)),
            "bluray.encode_transition" => {
                let mut d = self.bd_disc()?;
                let work = self.work.clone().unwrap_or_default();
                let path = str_of("path").unwrap_or_default();
                if self.p()?.disc.uhd.is_some() {
                    d.fps = bluray::bd_fps(d.fps, &d.video);
                    d.made = Some(crate::uhd::Made::plain(d.fps, crate::uhd::transition_range(self.p()?, &path)));
                }
                let name = crate::pypath::basename(&path);
                let rep = &mut *self.rep;
                let mut prog = |f: f64| rep.progress(now(), &s("menu"), f, &s(&name), &Json::Null);
                let mut e = crate::encode::Encoder::new(&mut *self.t, &mut self.dvdcc, &mut self.caches);
                Ok(Json::Str(bluray::encode_transition(&mut e, &path, arg(a, "info"), &d, arg(a, "bps"),
                                                       &str_of("out").unwrap_or_default(), &work, arg(a, "fast").truthy(),
                                                       Some(&mut prog))?))
            }
            "bluray.encode_black" => {
                let mut d = self.bd_disc()?;
                if let t @ Json::Obj(_) = arg(a, "title") {
                    d = d.for_title(&self.state_title(t)?);
                }
                let fps = arg(a, "fps").as_arr().map_or(d.fps, |v| (v[0].f() as i64, v[1].f() as i64));
                let work = self.work.clone().unwrap_or_default();
                let cap = match arg(a, "cap") { Json::Null => None, v => Some(v.f() as i64) };
                let rep = &mut *self.rep;
                let mut prog = |f: f64| rep.progress(now(), &s("author"), f, &Json::Null, &Json::Null);
                let mut e = crate::encode::Encoder::new(&mut *self.t, &mut self.dvdcc, &mut self.caches);
                Ok(Json::Str(bluray::encode_black(&mut e, fps, arg(a, "tracks").f() as i64, &d,
                                                  &str_of("out").unwrap_or_default(), &work, cap, Some(&mut prog))?))
            }
            "bdmenu.encode_menu" | "bdmenu.popup_stream" => {
                let p = self.p()?.clone();
                let hd = self.hd()?;
                let mid = str_of("menu").unwrap_or_default();
                let Some(m) = hd.menu(&mid).cloned() else { return raise("KeyError", py::repr_str(&mid)) };
                let work = str_of("work").unwrap_or_default();
                let prog_ = bluray::program(&p, &bd_titles(&p), &bluray::Parts::default())?;
                let nav = bdmvkit::nav::Navigation::new(&prog_).map_err(bluray::bd_error)?;
                let popup = name == "bdmenu.popup_stream";
                let mut cmds = |b: &crate::model::Button| -> Result<Vec<Vec<u8>>> {
                    let off = || bdmvkit::hdmv::popup_off().map(|c| c.to_vec()).map_err(bluray::bd_error);
                    let mut stays = false;
                    if popup {
                        let kind = crate::project::parse_action(&b.action)?;
                        let kind = kind.as_arr().and_then(|v| v.first()).map(Json::to_str).unwrap_or_default();
                        if kind == "angle" {
                            return Ok(vec![off()?]);
                        }
                        stays = kind == "audio" || kind == "subtitle";
                    }
                    let mut out: Vec<Vec<u8>> =
                        nav.button(&bluray::nav_button(b)?).map_err(bluray::bd_error)?.into_iter().map(|c| c.to_vec()).collect();
                    if stays {
                        out.push(off()?);
                    }
                    Ok(out)
                };
                let font = str_of("font");
                let mut mb = MenuBuilder::new(&hd, &work, false, font.as_deref(), &mut *self.t, &crate::gui::sys::SysFc,
                                              self.candidates.clone())?;
                if popup {
                    let sup = crate::bdmenu::popup_stream(&mut mb, &m, &mut cmds, arg(a, "rate").f() as i64)?;
                    return Ok(Json::Str(sup));
                }
                let rep = &mut *self.rep;
                let mut prog = |f: f64| rep.progress(now(), &s("menu"), f, &s(&mid), &Json::Null);
                crate::bdmenu::encode_menu(&mut mb, &m, &work, &mut cmds, arg(a, "bps"), arg(a, "fast").truthy(), &mut prog)
            }
            "build.bluray_subtitles" => {
                let id = str_of("title").unwrap_or_default();
                let work = str_of("work").unwrap_or_default();
                let p = self.p()?.clone();
                let Some(t) = p.title(&id).cloned() else { return raise("KeyError", py::repr_str(&id)) };
                let Some(plan) = self.plan.clone() else { return raise("RuntimeError", "no plan") };
                let (ff, fp) = (self.t.find("ffmpeg"), self.t.find("ffprobe"));
                let sups = bluray_subtitles(&p, &t, &plan, &work, self.rep, ff, fp, &self.runner, !self.py311)?;
                Ok(Json::Arr(sups.into_iter().map(Json::Str).collect()))
            }
            other => not_ported(other),
        }
    }
}

/// The frame a Blu-ray's subtitles and buttons are drawn for: 1920x1080 on a
/// 4K disc too
fn graphics_frame(d: &crate::model::Disc) -> Result<crate::encode::EDisc> {
    let mut hd = bluray::hd_frame(&BdDisc::of(d), None)?;
    if hd.height > 1080 {
        (hd.width, hd.height) = (1920, 1080);
    }
    Ok(hd)
}

/// build.bluray_subtitles(project, title, plan, work, reporter): the
/// title's subtitle tracks as PGS streams for the HD frame; the .sup paths
#[allow(clippy::too_many_arguments)]
pub fn bluray_subtitles(
    p: &Project,
    title: &Title,
    plan: &Plan,
    work: &str,
    rep: &mut Reporter,
    ffmpeg: Option<String>,
    ffprobe: Option<String>,
    runner: &subtitles::RealRunner,
    py312: bool,
) -> Result<Vec<String>> {
    use bdmvkit::pgs;
    use bdmvkit::py::Num;
    let subdir = join(&join(work, "subs"), &title.id);
    pyos::makedirs(&subdir, true)?;
    let hd = graphics_frame(&p.disc)?;
    let k = hd.height as f64 / p.disc.height() as f64;
    let mut style = match &p.disc.subtitle_style {
        Json::Obj(o) => o.clone(),
        other => return raise("TypeError", format!("'{}' object is not iterable", other.class())),
    };
    for key in ["size", "margin", "outline_width"] {
        let Some((_, v)) = style.iter().find(|(x, _)| x == key) else { return raise("KeyError", py::repr_str(key)) };
        let r = py::round(v.f() * k)?;
        crate::json::set(&mut style, key, r);
    }
    let font = match plan.get("subtitle_font") {
        f if f.truthy() => f.to_str(),
        _ => plan.get("font").to_str(),
    };
    let name = menu::link_font(&font, &subdir)?;
    let dw = py::round_i(hd.height as f64 * hd.dar / 2.0) * 2;
    let disc = subtitles::SubDisc { width: hd.width, height: hd.height, standard: hd.standard.clone() };
    let mut r = subtitles::Renderer::new(disc, &subdir, &name, dw, Json::Obj(style), ffmpeg, ffprobe, runner, py312);
    let (w, h) = (hd.width, hd.height);
    let mut sups = vec![];
    for (j, sub) in title.subtitles.iter().enumerate() {
        let Some(cues) = plan.cues_of(&title.id, j) else {
            return raise("KeyError", format!("({}, {j})", py::repr_str(&title.id)));
        };
        let cues: Vec<subtitles::Cue> = cues.iter().map(subtitles::Cue::from_json).collect();
        let lang = if sub.lang.truthy() { format!(", {}", sub.lang.to_str()) } else { String::new() };
        rep.step(
            &s("subtitles"),
            &Json::Str(format!("Rendering {} subtitle(s) for '{}' (stream {}{lang})", cues.len(), title.id, j + 1)),
            &s(&title.id),
        );
        // (2.0 reopen: a disc's own pictures at their own size go on byte for byte)
        if let Some(data) = crate::reopen::pictures::as_it_is(sub, &cues, &title.clips, (w, h))? {
            let path = join(&subdir, &format!("track{j}.sup"));
            pyos::write(&path, &data)?;
            sups.push(path);
            continue;
        }
        let times = pgs::timeline(&cues.iter().map(|c| (Num::Float(c.start), Num::Float(c.end))).collect::<Vec<_>>());
        let st = crate::buildflow::track_style(p, &sub.style, k)?;
        r.style = st.clone();
        let position = sub.position.as_str().unwrap_or("bottom").to_string();
        let rr = &r;
        let picture = |_n: usize, cue: &subtitles::Cue| -> Result<(Option<pgs::Pic>, Vec<pgs::Entry>)> {
            let rgba = rr.image_rgba(cue, &position)?;
            let (pic, colours) = match subtitles::reduce_colours(&rgba, w, h, 255, false, Some(pgs::STEPS)) {
                Some((idx, cw, ch, x, y, colours)) => (Some(pgs::Pic { idx, w: cw, h: ch, x, y }), colours),
                None => (None, vec![]),
            };
            let cols: Vec<Vec<i64>> = colours.iter().map(|c| c.to_vec()).collect();
            Ok((pic, pgs::picture_palette(&cols).map_err(bluray::bd_error)?))
        };
        let text = |n: usize, rgba: &[u8]| -> Result<(Option<pgs::Pic>, Vec<pgs::Entry>)> {
            let cue = &cues[n];
            let pic = pgs::indexed(rgba, w).map_err(bluray::bd_error)?;
            let fill = match (&cue.color, sub.color.as_str(), &cue.style_color) {
                (Some(c), _, _) if !c.is_empty() => c.clone(),
                (_, Some(c), _) if !c.is_empty() => c.to_string(),
                (_, _, Some(c)) if !c.is_empty() => c.clone(),
                _ => match st.get("color") {
                    Some(c) => c.to_str(),
                    None => return raise("KeyError", "'color'"),
                },
            };
            let outline = match st.get("outline") {
                Some(c) => c.to_str(),
                None => return raise("KeyError", "'outline'"),
            };
            Ok((pic, pgs::palette(&fill, &outline).map_err(bluray::bd_error)?))
        };
        let frames = r.draw_each(&cues, &format!("pg{j}"), &position, &text, &picture)?;
        let mut pictures = vec![];
        for (span, f) in times.into_iter().zip(frames) {
            let Some((a, b)) = span else { continue };
            let (pic, entries) = f.unwrap_or((None, vec![]));
            pictures.push((a, b, pic, entries));
        }
        let data = pgs::sup(&pictures, (w, h), sub.forced).map_err(bluray::bd_error)?;
        let path = join(&subdir, &format!("track{j}.sup"));
        pyos::write(&path, &data)?;
        sups.push(path);
    }
    Ok(sups)
}

/// `oncemore build` / `oncemore iso` on the production Env: `what` is
/// "dvd", "bluray", "avchd", "iso" (a DVD image) or "bluray_iso"
#[allow(clippy::too_many_arguments)]
pub fn build_any(what: &str, p: &mut Project, out: &str, rep: &mut Reporter, fast: bool, keep_work: bool, cache: bool,
                 iso_tool: &str, build_dir: Option<&str>, env_font: Option<String>, candidates: menu::Candidates, py311: bool)
                 -> Result<Json> {
    let bundled = crate::gui::sys::bundled_dir();
    let (mut h1, mut h2) = (ProcessHost::new(&bundled), ProcessHost::new(&bundled));
    h1.py312 = !py311;
    h2.py312 = !py311;
    let (mut t1, mut t2) = (Tools::new(&mut h1), Tools::new(&mut h2));
    let mut env = ProdEnv::new(&mut t1, &mut t2, rep, env_font, candidates, py311);
    env.sees(p, None, &[]);
    let mut b = crate::buildflow::Build::new(&mut env);
    match what {
        "bluray" | "uhd" => b.build_bluray(p, out, fast, keep_work, None, cache, None, false),
        "avchd" => b.build_avchd(p, out, fast, keep_work, cache),
        "avchd_iso" => b.build_avchd_iso(p, out, fast, keep_work, build_dir, cache),
        "iso" => b.build_iso(p, out, fast, keep_work, iso_tool, build_dir, cache),
        "bluray_iso" | "uhd_iso" => b.build_bluray_iso(p, out, fast, keep_work, build_dir, cache),
        _ => b.build(p, out, fast, keep_work, None, cache, None),
    }
}
