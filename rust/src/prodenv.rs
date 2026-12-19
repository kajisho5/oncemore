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
//! * Not ported in this step, raised as NotPorted: `slideshow.ensure`,
//!   `linkfx.render`, and the Blu-ray names (`bluray.*`, `bdmenu.*`,
//!   `build.bluray_subtitles`).

use crate::buildflow::{edisc, etitle, Env};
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

/// time.monotonic(): seconds since the first ask
fn now() -> f64 {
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
    candidates: Vec<String>,
    py311: bool,
    runner: subtitles::RealRunner,
}

impl<'a, 'h> ProdEnv<'a, 'h> {
    pub fn new(t: &'a mut Tools<'h>, menu_tools: &'a mut Tools<'h>, rep: &'a mut Reporter, env_font: Option<String>,
               candidates: Vec<String>, py311: bool) -> Self {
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
                v.id = id.to_string();
                v.source = source.as_str().map(str::to_string);
                return Ok(v);
            }
        }
        raise("KeyError", py::repr_str(id))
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
                let rep = &mut *self.rep;
                let mut e = crate::encode::Encoder::new(&mut *self.t, &mut self.dvdcc, &mut self.caches);
                let mut prog = |f: f64| {
                    // (the reporter's progress, as Python's on_progress)
                    rep.progress(now(), &s("encode"), f, &s(&tid), &Json::Null);
                };
                e.encode_title(&et, &info, &disc, &bps, &out, &work, two, Some(&mut prog), Some(&probes), frames)
                    .map(Json::Str)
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
                let c = self.mb()?.highlight_canvas(&geoms, None, false, &|_| 1)?;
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
                let (issues, warnings) = menu_checks(&p, str_of("font").as_deref(), &self.candidates)?;
                Ok(Json::Arr(vec![Json::Arr(issues), Json::Arr(warnings.into_iter().map(Json::Str).collect())]))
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
                                                      arg(a, "width").f() as i64, arg(a, "height").f() as i64)?))
            }
            "videots.write" => {
                let p = self.p()?.clone();
                let layouts = self.layouts.clone();
                let py311 = self.py311;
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
            other => not_ported(other),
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
        // (the encoding modules' own text, as build._code_signature: here
        // the Rust modules', so the two never share a cache entry)
        let mut h = crate::sha256::Sha256::new();
        for text in [include_str!("encode.rs"), include_str!("menu.rs"), include_str!("lpcmfix.rs"), include_str!("bluray.rs"),
                     include_str!("bdmenu.rs"), include_str!("clips.rs"), include_str!("pulldown.rs"), include_str!("project.rs")] {
            h.update(text.as_bytes());
        }
        h.hex()[..16].to_string()
    }
    fn slideshow_code(&mut self) -> String {
        let mut h = crate::sha256::Sha256::new();
        h.update(include_str!("slideshow.rs").as_bytes());
        h.hex()[..12].to_string()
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
    fn free_space(&mut self, _path: &str) -> Option<i64> {
        // (not asked of the disk yet: the check is left out, as Python
        // leaves it out when the disk cannot say)
        None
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
        self.project = Some(p.clone());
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
}

/// `oncemore build` of a DVD: the build's result.
pub fn build_dvd(p: &mut Project, out_dir: &str, rep: &mut Reporter, fast: bool, keep_work: bool, cache: bool,
                 env_font: Option<String>, candidates: Vec<String>, py311: bool) -> Result<Json> {
    let bundled = crate::gui::sys::bundled_dir();
    let (mut h1, mut h2) = (ProcessHost::new(&bundled), ProcessHost::new(&bundled));
    h1.py312 = !py311;
    h2.py312 = !py311;
    let (mut t1, mut t2) = (Tools::new(&mut h1), Tools::new(&mut h2));
    let mut env = ProdEnv::new(&mut t1, &mut t2, rep, env_font, candidates, py311);
    env.sees(p, None, &[]);
    let mut b = crate::buildflow::Build::new(&mut env);
    b.build(p, out_dir, fast, keep_work, None, cache, None)
}

/// build.menu_checks(project, font): (issues, warnings) of the menus laid
/// out as the build lays them out (overlapping buttons; texts and buttons
/// off the picture or outside the title-safe area)
pub fn menu_checks(p: &Project, font: Option<&str>, candidates: &[String]) -> Result<(Vec<Json>, Vec<String>)> {
    use crate::menu::El;
    let (mut issues, mut warnings): (Vec<Json>, Vec<String>) = (vec![], vec![]);
    if p.menus.is_empty() {
        return Ok((issues, warnings));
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
        let mut mb = MenuBuilder::new(p, &work, false, font, &mut t, &crate::gui::sys::SysFc, candidates.to_vec())?;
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
        for (i, m) in p.menus.iter().enumerate() {
            let mut pairs = vec![];
            let geoms = mb.layout(m, Some(&mut pairs))?;
            for (a, b) in pairs {
                issues.push(crate::errors::issue(
                    Json::Str(format!("menus[{i}].buttons")),
                    Json::Str(format!("menu {}: buttons {} and {} overlap; move them apart", py::repr_str(&m.id), py::repr_str(&a), py::repr_str(&b))),
                    s("buttons_overlap"),
                    vec![("menu".into(), s(&m.id)), ("a".into(), s(&a)), ("b".into(), s(&b))],
                ));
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
    Ok((issues, warnings))
}
