//! What the command line, the app's server and the MCP server run on the
//! computer (step 10c, DECISIONS §437): the ported modules joined to the
//! real programs, fonts and files, once for the three of them.

use std::cell::RefCell;
use std::sync::{Arc, Mutex};

use crate::buildflow::{self, Build, Plan};
use crate::burn;
use crate::encode::{Caches, Encoder};
use crate::errors::{raise, PyErr, Result};
use crate::json::{self, Json};
use crate::menu::MenuBuilder;
use crate::model::{Menu, Project};
use crate::prodenv::ProdEnv;
use crate::pypath::join;
use crate::report::Reporter;
use crate::tools::{self, ProcessHost, RunOpts, Tools};
use crate::{captions, discread, menu, printables, psdmenu, py, pyos, simulate, web};

fn s(x: &str) -> Json {
    Json::str(x)
}

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn strs(v: &[&str]) -> Vec<String> {
    v.iter().map(|x| x.to_string()).collect()
}

/// A piece of a title's sound: what makes it, how long it is, and whether it is at its loudness (off, done, measuring)
pub struct SoundPart {
    pub command: Vec<String>,
    pub length: f64,
    pub loudness: &'static str,
}

/// What an ffmpeg that measures says
fn heard(t: &mut tools::Tools, cmd: Vec<String>) -> Result<String> {
    let mut sp = tools::Spawn::new(cmd);
    sp.stdin = tools::Io::DevNull;
    sp.stdout = tools::Io::DevNull;
    sp.stderr = tools::Io::Pipe;
    sp.timeout = Some(Json::Int(7200));
    let r = tools::popen(t.host, &sp, None)?;
    tools::finished()?;
    let err = String::from_utf8_lossy(&r.err).into_owned();
    if r.rc != Some(0) {
        let details = obj(vec![("output", Json::Str(crate::scenes::tail(&err, 25)))]);
        return crate::errors::oncemore("OncemoreError", "no sound to measure", vec![("details", details), ("code", s("no_sound"))]);
    }
    Ok(err)
}

/// What the work needs to know of its surroundings.
#[derive(Clone, Debug)]
pub struct Cx {
    /// $ONCEMORE_FONT
    pub font: Option<String>,
    /// $HOME
    pub home: String,
    pub py311: bool,
    pub v313: bool,
    /// platform.python_version() of the Python answered as; "none" for the
    /// program by itself
    pub python: String,
}

/// What build.inspect found, and build.summary of it.
pub struct Checked {
    pub infos: Vec<(String, Json)>,
    pub plan: Plan,
    pub summary: Json,
}

impl Cx {
    /// menu._font_candidates()
    pub fn candidates(&self) -> menu::Candidates {
        crate::clirun::font_candidates(&self.home)
    }

    /// `f` with the computer's programs.
    pub fn tools<R>(&self, f: impl FnOnce(&mut Tools) -> Result<R>) -> Result<R> {
        let mut host = ProcessHost::new(&crate::gui::sys::bundled_dir());
        host.py312 = !self.py311;
        host.python = self.python.clone();
        let mut t = Tools::new(&mut host);
        f(&mut t)
    }

    /// `f` with the encoder (oncemore.encode's functions).
    pub fn encoder<R>(&self, f: impl FnOnce(&mut Encoder) -> Result<R>) -> Result<R> {
        self.tools(|t| {
            let (mut cc, mut caches) = (captions::Crate::default(), Caches::default());
            f(&mut Encoder::new(t, &mut cc, &mut caches))
        })
    }

    /// encode.probe(path)
    pub fn probe(&self, path: &str) -> Result<Json> {
        self.encoder(|e| e.probe(path))
    }

    /// encode.probe as the ported modules ask for it
    pub fn probe_j(&self, path: &Json) -> Result<Json> {
        match path {
            Json::Str(p) => self.probe(p),
            other => raise("TypeError", format!("expected str, bytes or os.PathLike object, not {}", other.class())),
        }
    }

    /// menu.find_font(explicit, text)
    pub fn find_font(&self, explicit: Option<&str>, text: &str) -> Result<String> {
        menu::find_font(explicit, text, self.font.as_deref(), &self.candidates())
    }

    /// `f` with the build flow of oncemore.build on the project.
    pub fn flow<R>(&self, rep: &mut Reporter, p: &mut Project, f: impl FnOnce(&mut Build, &mut Project) -> Result<R>) -> Result<R> {
        let first = p.clone();
        self.flows(rep, Some(&first), |b| f(b, p))
    }

    /// `f` with the build flow; `first`: the project it starts with, when
    /// there is one
    pub fn flows<R>(&self, rep: &mut Reporter, first: Option<&Project>, f: impl FnOnce(&mut Build) -> Result<R>) -> Result<R> {
        let bundled = crate::gui::sys::bundled_dir();
        let (mut h1, mut h2) = (ProcessHost::new(&bundled), ProcessHost::new(&bundled));
        h1.py312 = !self.py311;
        h2.py312 = !self.py311;
        let (mut t1, mut t2) = (Tools::new(&mut h1), Tools::new(&mut h2));
        let mut env = ProdEnv::new(&mut t1, &mut t2, rep, self.font.clone(), self.candidates(), self.py311);
        if let Some(p) = first {
            buildflow::Env::sees(&mut env, p, None, &[]);
        }
        f(&mut Build::new(&mut env))
    }

    /// build.inspect and build.summary, `fmt` the format checked for
    pub fn inspect(&self, rep: &mut Reporter, p: &mut Project, prepare: bool, fmt: &str) -> Result<Checked> {
        self.flow(rep, p, |b, p| {
            let (infos, plan) = b.inspect(p, prepare, fmt != "dvd", fmt == "web", fmt == "avchd", None)?;
            let summary = b.summary(p, &infos, &plan)?;
            Ok(Checked { infos, plan, summary })
        })
    }

    /// clips.apply_all(project, encode.probe)
    pub fn apply_clips(&self, p: &mut Project) -> Result<()> {
        let modes = video_modes(p);
        crate::clips::apply_all(p, &|id| modes.iter().find(|(k, _)| k == id).and_then(|(_, m)| m.clone()), &mut |x| self.probe_j(x))
    }

    /// clips.thumbnail_times(project, encode.probe)
    pub fn thumbnail_times(&self, p: &mut Project) -> Result<()> {
        let modes = video_modes(p);
        crate::clips::thumbnail_times(
            p,
            &|id| modes.iter().find(|(k, _)| k == id).and_then(|(_, m)| m.clone()),
            &|f| pyos::isfile(f),
            &mut |x| self.probe_j(x),
        )
    }

    /// slideshow.apply(title, disc, encode.probe): a show fitted to its music
    pub fn fit_slideshow(&self, p: &mut Project, ti: usize) -> Result<()> {
        let d = buildflow::disc_for(p, &p.titles[ti]);
        let code = crate::prodenv::slideshow_code();
        crate::slideshow::apply(&mut p.titles[ti], &d, &mut |x| self.probe_j(x), !self.py311, &code)
    }

    /// slideshow.ensure(title, disc, log, rep), its log beside the render:
    /// whether it was rendered now
    pub fn ensure_slideshow(&self, p: &Project, ti: usize, rep: Option<&mut Reporter>) -> Result<bool> {
        let t = &p.titles[ti];
        let Some(m) = &t.slideshow else { return raise("AttributeError", "'NoneType' object has no attribute 'slides'") };
        let show = crate::slideshow::Show::from_model(m);
        let source = t.source.clone().unwrap_or_default();
        let log = join(&crate::pypath::dirname(&source), &format!("{}.log", t.id));
        let d = buildflow::disc_for(p, t);
        self.tools(|tools| {
            let (mut cc, mut caches) = (captions::Crate::default(), Caches::default());
            let mut host = crate::prodenv::SlideRun { t: tools, dvdcc: &mut cc, caches: &mut caches };
            let mut steps = rep.map(crate::prodenv::SlideSteps);
            crate::slideshow::ensure(
                &t.id,
                &source,
                &show,
                &d,
                &log,
                !self.py311,
                &mut host,
                steps.as_mut().map(|x| x as &mut dyn crate::slideshow::SlideReporter),
            )
        })
    }

    /// server.render_slideshows(project, rep, ids): the slideshows (all, or
    /// those `ids` names) that are not rendered yet, one after another, each
    /// a step of "slideshow" with its progress (DECISIONS §281)
    pub fn render_slideshows(&self, rep: &mut Reporter, p: &mut Project, ids: Option<&[String]>) -> Result<Json> {
        let shows: Vec<usize> = (0..p.titles.len())
            .filter(|i| p.titles[*i].slideshow.is_some() && ids.is_none_or(|w| w.contains(&p.titles[*i].id)))
            .collect();
        let mut unknown: Vec<&String> = ids.unwrap_or_default().iter().filter(|w| !shows.iter().any(|i| p.titles[*i].id == **w)).collect();
        unknown.sort();
        if let Some(u) = unknown.first() {
            return crate::errors::oncemore("OncemoreError", format!("no slideshow title {}", py::repr_str(u)), vec![]);
        }
        let mut weights = vec![];
        for i in &shows {
            self.fit_slideshow(p, *i)?;
        }
        for i in &shows {
            let show = crate::slideshow::Show::from_model(p.titles[*i].slideshow.as_ref().unwrap());
            json::set(&mut weights, &p.titles[*i].id, show.duration(!self.py311)?);
        }
        rep.work(&s("slideshow"), &Json::Obj(weights))?;
        let mut done = vec![];
        for i in &shows {
            let id = p.titles[*i].id.clone();
            let made = self.ensure_slideshow(p, *i, Some(&mut *rep))?;
            if !made {
                rep.step(&s("slideshow"), &Json::Str(format!("Slideshow '{id}' already rendered")), &s(&id));
                rep.progress(crate::prodenv::now(), &s("slideshow"), 1.0, &s(&id), &Json::Null);
            }
            json::set(&mut done, &id, s(if made { "rendered" } else { "cached" }));
        }
        Ok(obj(vec![("slideshows", Json::Obj(done))]))
    }

    /// clips.render_preview(title, disc, out, log): the clips (their
    /// lengths found already) joined into `out`
    pub fn clip_preview(&self, p: &Project, ti: usize, out: &str, log: &str) -> Result<()> {
        self.tools(|t| {
            t.require(&["ffmpeg", "ffprobe"], false, false, "auto")?;
            pyos::makedirs(&crate::pypath::dirname(out), true)?;
            let (mut cc, mut caches) = (captions::Crate::default(), Caches::default());
            let mut e = Encoder::new(t, &mut cc, &mut caches);
            // the preview is always progressive: frames are what the app
            // shows; its sound as recorded (its delay, gain and loudness are
            // the build's; DECISIONS §200)
            let mut title = p.titles[ti].clone();
            if title.video_mode.as_deref() != Some("pulldown") {
                title.video_mode = Some("progressive".into());
            }
            title.audio_delay = Json::Int(0);
            title.audio_gain = 0.0;
            title.loudness = None;
            // (the music, the voices and the fades too: the page plays the title's sound beside it; §493)
            title.mix = Json::Null;
            title.fade = Json::Null;
            let mut probes = vec![];
            for c in &title.clips {
                let source = c.source.clone().unwrap_or_default();
                json::set(&mut probes, &source, e.probe(&source)?);
            }
            let mode = title.video_mode.clone().unwrap_or_default();
            let d = buildflow::disc_for(p, &p.titles[ti]);
            let (mut cmd, graph, _) =
                e.clip_graph(&buildflow::etitle(&title), &Json::Obj(probes), &buildflow::edisc(&d), &mode, true, true, false)?;
            let total: f64 = title.clips.iter().map(|c| c.duration.unwrap_or(0.0)).sum();
            let tmp = format!("{out}.{}.part", pyos::pid_tid());
            cmd.extend(["-filter_complex".to_string(), graph]);
            // (the rate is said: ffmpeg 7.1 has none after the graph, and MPEG-4 takes no time base of a millionth;
            // DECISIONS §537)
            let (num, den) = crate::encode::title_fps(&buildflow::etitle(&title), &buildflow::edisc(&d));
            cmd.extend(strs(&["-map", "[v]", "-map", "[a0]", "-c:v", "mpeg4", "-q:v", "2", "-r"]));
            cmd.push(format!("{num}/{den}"));
            cmd.extend(strs(&["-c:a", "pcm_s16le", "-t"]));
            cmd.extend([py::fixed(total, 3), "-f".into(), "matroska".into(), tmp.clone()]);
            e.run_ffmpeg(&cmd, total, log, None, None, "ffmpeg (clips)", None)?;
            pyos::replace(&tmp, out)
        })
    }

    /// `f` with a MenuBuilder of the project in `work`
    pub fn builder<R>(&self, p: &Project, work: &str, reporter: bool, f: impl FnOnce(&mut MenuBuilder) -> Result<R>) -> Result<R> {
        self.tools(|t| {
            let fc = crate::gui::sys::SysFc;
            let mut mb = MenuBuilder::new(p, work, reporter, None, t, &fc, self.candidates())?;
            f(&mut mb)
        })
    }

    /// {menu id: buttons} from menu.MenuBuilder.layout, for simulate
    pub fn layouts(&self, p: &Project) -> Result<Vec<(String, Vec<simulate::Geom>)>> {
        let work = pyos::mkdtemp("oncemore-sim-")?;
        let r = self.builder(p, &work, false, |mb| {
            let mut out = vec![];
            for m in &p.menus {
                let geoms = mb.layout(m, None)?;
                let geoms = geoms.into_iter().map(|g| simulate::Geom { id: Json::Str(g.id), nav: g.nav, auto: g.auto, action: g.action });
                out.push((m.id.clone(), geoms.collect()));
            }
            Ok(out)
        });
        pyos::rmtree(&work);
        r
    }

    /// scenes.detect(path, threshold, gap, start, end)
    pub fn scenes(&self, path: &str, threshold: f64, gap: f64, start: f64, end: Option<f64>) -> Result<Vec<f64>> {
        self.tools(|t| {
            if 0.0 < threshold && threshold < 1.0 {
                t.require(&["ffmpeg"], false, false, "auto")?;
            }
            let ffmpeg = t.find("ffmpeg").unwrap_or_default();
            let mut stop = None;
            let got = crate::scenes::detect(path, threshold, gap, start, end, &mut |cmd| {
                let mut cmd = cmd.to_vec();
                if let Some(first) = cmd.first_mut().filter(|c| *c == "ffmpeg") {
                    *first = ffmpeg.clone();
                }
                let mut sp = tools::Spawn::new(cmd);
                sp.stdin = tools::Io::DevNull;
                sp.stdout = tools::Io::Pipe;
                sp.stderr = tools::Io::Pipe;
                sp.timeout = Some(Json::Int(3600));
                match tools::popen(t.host, &sp, None).and_then(|r| tools::finished().map(|_| r)) {
                    Ok(r) => (r.rc.unwrap_or(-9), String::from_utf8_lossy(&r.err).into_owned()),
                    Err(e) => {
                        stop = Some(e);
                        (-1, String::new())
                    }
                }
            });
            match stop {
                Some(e) => Err(e),
                None => got,
            }
        })
    }

    /// soundlevels.measure(path, stream)
    // -- 2.0 sound (soundmix.rs, DECISIONS §493) ------------------------------------------------

    /// An encoder that keeps what it finds of sounds where a build of the project in `dir` looks
    fn sounds<R>(&self, dir: &str, f: impl FnOnce(&mut Encoder) -> Result<R>) -> Result<R> {
        self.encoder(|e| {
            e.t.require(&["ffmpeg", "ffprobe"], false, false, "auto")?;
            e.caches.sound = crate::soundmix::folder(dir);
            f(e)
        })
    }

    pub fn speech(&self, dir: &str, path: &str, stream: i64) -> Result<crate::soundmix::Speech> {
        self.sounds(dir, |e| e.speech(path, stream))
    }

    /// The sound of title 0 from `from` on, `longest` at most, as the disc will have it (48 kHz, two channels);
    /// `soon`: a loudness that is not known yet is left out and said, not measured first
    pub fn sound_part(&self, p: &Project, track: usize, from: f64, longest: f64, soon: bool) -> Result<SoundPart> {
        let d = buildflow::edisc(&buildflow::disc_for(p, &p.titles[0]));
        self.sounds(&p.base_dir, |e| {
            e.caches.only_known = soon;
            let (command, length) = e.part(&buildflow::etitle(&p.titles[0]), &d, track, from, longest)?;
            let loudness = match (&p.titles[0].loudness, e.caches.missed) {
                (None, _) => "off",
                (_, true) => "measuring",
                _ => "done",
            };
            Ok(SoundPart { command, length, loudness })
        })
    }

    /// Runs what sound_part made; `each`: the sound as it comes
    pub fn stream(&self, command: &[String], each: &mut dyn FnMut(&[u8])) -> Result<()> {
        self.tools(|t| {
            let mut sp = tools::Spawn::new(command.to_vec());
            sp.stdin = tools::Io::DevNull;
            sp.passing = true;
            tools::popen(t.host, &sp, Some(each)).map(|_| ())
        })
    }

    pub fn mix_levels(&self, p: &Project, track: usize) -> Result<Json> {
        let d = buildflow::edisc(&buildflow::disc_for(p, &p.titles[0]));
        let err = self.sounds(&p.base_dir, |e| {
            let cmd = e.whole_mix(&buildflow::etitle(&p.titles[0]), &d, track)?;
            heard(e.t, cmd)
        })?;
        Ok(crate::soundlevels::read(&err))
    }

    /// A recording made a FLAC of one channel: (it, its peak in dB; None: silence)
    pub fn voice(&self, raw: &str, out: &str) -> Result<(String, Option<f64>)> {
        let err = self.tools(|t| {
            t.require(&["ffmpeg"], false, false, "auto")?;
            let mut cmd = vec![t.find("ffmpeg").unwrap_or_default()];
            cmd.extend(strs(&["-hide_banner", "-nostdin", "-y", "-i", raw, "-map", "0:a:0", "-vn"]));
            // (no length in it, and gaps where the recorder fell behind: silence, so that the rest is in its place)
            cmd.extend(strs(&["-af", "aresample=48000:async=1:first_pts=0,aformat=channel_layouts=mono,volumedetect"]));
            cmd.extend(strs(&["-c:a", "flac", out]));
            heard(t, cmd)
        })?;
        let peak = err.lines().rev().find_map(|l| l.split_once("max_volume:")).and_then(|(_, v)| v.trim().split(' ').next()?.parse().ok());
        Ok((out.to_string(), peak))
    }

    pub fn sound_levels(&self, path: &str, stream: i64) -> Result<Json> {
        self.tools(|t| {
            t.require(&["ffmpeg"], false, false, "auto")?;
            let mut cmd = vec![t.find("ffmpeg").unwrap_or_default()];
            cmd.extend(crate::soundlevels::command(path, stream));
            let mut sp = tools::Spawn::new(cmd);
            sp.stdin = tools::Io::DevNull;
            sp.stdout = tools::Io::DevNull;
            sp.stderr = tools::Io::Pipe;
            sp.timeout = Some(Json::Int(7200));
            let r = tools::popen(t.host, &sp, None)?;
            tools::finished()?;
            let err = String::from_utf8_lossy(&r.err).into_owned();
            if r.rc != Some(0) {
                let details = obj(vec![("output", Json::Str(crate::scenes::tail(&err, 25)))]);
                return crate::errors::oncemore("OncemoreError", "no sound to measure", vec![("details", details), ("code", s("no_sound"))]);
            }
            Ok(crate::soundlevels::read(&err))
        })
    }

    /// menu.drawtext_probe()
    pub fn drawtext_probe(&self, t: &mut Tools) -> Result<Json> {
        let no = |detail: &str| Ok(obj(vec![("ok", Json::Bool(false)), ("detail", s(detail))]));
        let Some(ffmpeg) = t.find("ffmpeg") else { return no("drawtext filter not available") };
        if !t.has_drawtext(None) {
            return no("drawtext filter not available");
        }
        let font = match self.find_font(None, "Ag") {
            Ok(f) => f,
            Err(e) if crate::errors::exit_code(&e.kind).is_some() => return no(e.message.split('\0').next().unwrap_or("")),
            Err(e) => return Err(e),
        };
        let d = pyos::mkdtemp("oncemore-doctor-")?;
        let r = (|| -> Result<Json> {
            let ext = crate::pypath::splitext(&font).1;
            let link = format!("font{}", if ext.is_empty() { ".ttf" } else { &ext });
            if pyos::symlink(&font, &join(&d, &link)).is_err() {
                pyos::copy(&font, &join(&d, &link), false)?;
            }
            pyos::write(&join(&d, "t.txt"), b"Ag")?;
            let mut cmd = vec![ffmpeg];
            cmd.extend(strs(&["-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=64x32:d=1", "-vf"]));
            cmd.push(format!("drawtext=fontfile={link}:textfile=t.txt:fontsize=24:fontcolor=white:x=2:y=2,format=gray"));
            cmd.extend(strs(&["-frames:v", "1", "-f", "rawvideo", "pipe:1"]));
            let mut sp = tools::Spawn::new(cmd.clone());
            sp.cwd = Some(d.clone());
            sp.stdout = tools::Io::Pipe;
            sp.stderr = tools::Io::Pipe;
            sp.alone = true;
            sp.timeout = Some(Json::Int(60));
            let bad = |detail: String| {
                Ok(obj(vec![("ok", Json::Bool(false)), ("detail", Json::Str(detail)), ("font", s(&font))]))
            };
            let ran = match t.host.spawn(&sp, None) {
                Ok(r) => r,
                Err(e) => return bad(e.message),
            };
            let Some(rc) = ran.rc else { return bad(tools::timeout_expired(&cmd, &Json::Int(60)).message) };
            if rc != 0 || !ran.out.iter().any(|b| *b > 128) {
                let said = tools::tail(&String::from_utf8_lossy(&ran.err), 3);
                return Ok(obj(vec![
                    ("ok", Json::Bool(false)),
                    ("font", s(&font)),
                    ("detail", Json::Str(if said.is_empty() { "nothing drawn".into() } else { said })),
                ]));
            }
            Ok(obj(vec![("ok", Json::Bool(true)), ("font", s(&font))]))
        })();
        pyos::rmtree(&d);
        r
    }

    /// web.build_web(project, out, reporter, fast, keep_work)
    pub fn build_web(&self, rep: &mut Reporter, p: &mut Project, out: &str, fast: bool, keep_work: bool) -> Result<Json> {
        // Web uses the full palette even when the project was authored for DVD.
        let mut web = p.clone();
        for button in web.menus.iter_mut().flat_map(|m| &mut m.buttons) {
            button.state_colors = std::mem::replace(&mut button.web_state_colors, Json::Null);
        }
        self.on_web(rep, &mut web, |e, p, rep, ins, menus| {
            let player = player_dir()?;
            let r = web::build_web(e, p, out, rep, ins, menus, &player.0, fast, keep_work);
            drop(player);
            r
        })
    }

    /// web.export_mp4(project, out, reporter, joined, title_ids, fast, keep_work)
    #[allow(clippy::too_many_arguments)]
    pub fn export_mp4(&self, rep: &mut Reporter, p: &mut Project, out: &str, joined: bool, ids: &[String], fast: bool, keep_work: bool) -> Result<Json> {
        self.on_web(rep, p, |e, p, rep, ins, _| web::export_mp4(e, p, out, rep, ins, joined, ids, fast, keep_work))
    }

    fn on_web(
        &self,
        rep: &mut Reporter,
        p: &mut Project,
        f: impl FnOnce(&mut Encoder, &Project, &mut dyn web::Reporter, &mut dyn web::Inspect, &mut dyn web::Menus) -> Result<Json>,
    ) -> Result<Json> {
        // build.inspect changes the project (its clips' lengths, its
        // slideshows' files), which web.rs takes as it is: it is inspected
        // first, and what was said is said when web.rs asks for it
        let heard: Arc<Mutex<Vec<Vec<(String, Json)>>>> = Arc::default();
        let mut quiet = Reporter::new(rep.json_mode, rep.verbose, rep.err_tty);
        if rep.sink.is_some() {
            let heard = heard.clone();
            quiet.sink = Some(Box::new(move |d| heard.lock().unwrap_or_else(std::sync::PoisonError::into_inner).push(d)));
        }
        let found = self.flow(&mut quiet, p, |b, p| b.inspect(p, true, true, true, false, None));
        let found = found.map(|(infos, plan)| {
            let mut d = match plan.d {
                Json::Obj(o) => o,
                _ => vec![],
            };
            json::set(&mut d, "_probes", Json::Obj(plan.probes));
            let cues = plan.cues.into_iter().map(|((id, j), c)| Json::Arr(vec![Json::Str(id), Json::Int(j as i64), Json::Arr(c)]));
            json::set(&mut d, "_cues", Json::Arr(cues.collect()));
            (Json::Obj(infos), Json::Obj(d))
        });
        let rep = RefCell::new(rep);
        let mut ins = Inspected { rep: &rep, quiet: Some(quiet), heard, found: Some(found) };
        self.tools(|mt| {
            let mut menus = WebMenus { p, rep: &rep, t: Some(mt), cx: self, mb: None, out: String::new(), work: String::new(), fast: false };
            self.encoder(|e| {
                e.drawn = crate::settings::cache_dir(&crate::settings::ProcessEnv, &p.base_dir).ok().map(|d| crate::pypath::join(&d, "overlays"));
                let r = f(e, p, &mut Says(&rep), &mut ins, &mut menus);
                for m in &e.outside {
                    rep.borrow_mut().warn(&Json::str(m));
                }
                r
            })
        })
    }

    /// burn.burn(iso, reporter, ...) on one writer
    pub fn burn(&self, rep: &mut Reporter, iso: &str, o: &burn::BurnOpts) -> Result<Json> {
        self.tools(|t| burn::burn(t, &burn::RealSys, iso, &shared(rep), o))
    }

    /// burn.burn_many(iso, reporter, devices, log, ...)
    pub fn burn_many(&self, rep: &mut Reporter, iso: &str, devices: &[String], log: Option<&str>, o: &burn::BurnOpts) -> Result<Json> {
        let shared = shared(rep);
        burn::burn_many(iso, devices, log, o.test, |jobs| {
            burn::in_threads(jobs, &|_, device, log| {
                self.tools(|t| {
                    let one = burn::BurnOpts {
                        device: Some(device.to_string()),
                        log,
                        layer_break: o.layer_break.clone(),
                        speed: o.speed.clone(),
                        test: o.test,
                        wait_blank: o.wait_blank.clone(),
                        item: Some(device.to_string()),
                    };
                    burn::burn(t, &burn::RealSys, iso, &shared, &one)
                })
            })
        })
    }

    /// printables.make(project, out_dir, parts, case, paper)
    pub fn print_files(&self, p: &Project, out_dir: &str, parts: &[String], case: Option<&str>, paper: &str) -> Result<Vec<(String, String)>> {
        self.tools(|t| printables::make(p, out_dir, parts, case, paper, &mut Prints { cx: self, t }))
    }

    /// psdmenu.import_psd(psd_path, project, menu_id, out_dir, rel_base)
    pub fn import_psd(&self, psd: &str, data: &Json, menu_id: &str, out_dir: &str, base: &str) -> Result<(Json, Vec<Json>)> {
        self.tools(|t| psdmenu::import_psd(psd, data, menu_id, out_dir, base, &mut Psd { t }))
    }

    /// discread.import_titles(disc, data, folder, numbers, write, progress)
    pub fn import_titles(
        &self,
        disc: &str,
        data: &Json,
        folder: &str,
        numbers: &Json,
        write: bool,
        progress: &mut dyn FnMut(i64, &Json),
        made: &mut Vec<String>,
    ) -> Result<(Json, Json)> {
        discread::import_titles(disc, data, folder, numbers, write, progress, &DiscHost { cx: self }, made)
    }

    /// MenuBuilder(project, work, rep).preview(menu, out, ...) in a folder
    /// removed after it (unless `keep`: its path given back)
    #[allow(clippy::too_many_arguments)]
    pub fn preview(&self, rep: Option<&mut Reporter>, p: &Project, m: &Menu, out: &str, button: Option<&str>, state: &str, outline: bool, every: bool, work: &str) -> Result<Json> {
        let mut said = vec![];
        let r = self.builder(p, work, rep.is_some(), |mb| {
            let r = mb.preview(m, out, button, state, outline, every);
            said = mb.warnings.take().unwrap_or_default();
            r
        });
        if let Some(rep) = rep {
            for w in said {
                rep.warn(&Json::Str(w));
            }
        }
        r
    }
}

fn video_modes(p: &Project) -> Vec<(String, Option<String>)> {
    p.titles.iter().map(|t| (t.id.clone(), t.video_mode.clone())).collect()
}

fn shared(rep: &mut Reporter) -> burn::Shared<'_> {
    let start = std::time::Instant::now();
    burn::Shared { rep: Mutex::new(rep), clock: Box::new(move || start.elapsed().as_secs_f64()) }
}

/// build._remove_on_failure(path, err)
pub fn remove_on_failure(path: &str, mut e: PyErr) -> PyErr {
    web::remove_on_failure(&mut |prefix| pyos::mkdtemp(prefix), path, &mut e);
    e
}

/// later.wait_until(when, reporter)
pub fn wait_until(when: Option<&crate::later::DateTime>, rep: &mut Reporter) -> Result<()> {
    crate::later::wait_until(
        when,
        &mut |step, message, item| rep.step(&s(step), &s(message), &s(item)),
        &|d| crate::gui::sys::mktime(d.year, d.month, d.day, d.hour, d.minute, d.second),
        &mut crate::gui::sys::now,
        &mut |x| std::thread::sleep(std::time::Duration::from_secs_f64(x.max(0.0))),
    )
}

/// later.parse_at(text)
pub fn parse_at(text: &Json) -> Result<Option<crate::later::DateTime>> {
    let now = crate::gui::sys::now();
    let (y, m, d, h, mi, sec) = crate::gui::sys::localtime(now);
    let now = crate::later::DateTime {
        year: y as i64,
        month: m as i64,
        day: d as i64,
        hour: h as i64,
        minute: mi as i64,
        second: sec as i64,
        micro: ((now - now.floor()) * 1e6) as i64,
    };
    crate::later::parse_at(text, &now)
}

// -- the web version ------------------------------------------------------------

/// The web player's files in a folder of their own, removed when dropped.
struct PlayerDir(String);

impl Drop for PlayerDir {
    fn drop(&mut self) {
        pyos::rmtree(&self.0);
    }
}

fn player_dir() -> Result<PlayerDir> {
    let d = PlayerDir(pyos::mkdtemp("oncemore-player-")?);
    for (name, text) in [
        ("index.html", &include_bytes!("../../oncemore/webplayer/index.html")[..]),
        ("player.js", &include_bytes!("../../oncemore/webplayer/player.js")[..]),
        ("player.css", &include_bytes!("../../oncemore/webplayer/player.css")[..]),
    ] {
        pyos::write(&join(&d.0, name), text)?;
    }
    Ok(d)
}

/// The run's reporter as web.rs speaks to it.
struct Says<'c, 'r>(&'c RefCell<&'r mut Reporter>);

impl web::Reporter for Says<'_, '_> {
    fn step(&mut self, step: &str, message: &str, item: Option<&str>) {
        self.0.borrow_mut().step(&s(step), &s(message), &item.map_or(Json::Null, s));
    }
    fn warn(&mut self, message: &str) {
        self.0.borrow_mut().warn(&s(message));
    }
    fn work(&mut self, step: &str, weights: Json) {
        let _ = self.0.borrow_mut().work(&s(step), &weights);
    }
    fn progress(&mut self, step: &str, fraction: f64, item: &str) {
        self.0.borrow_mut().progress(crate::prodenv::now(), &s(step), fraction, &s(item), &Json::Null);
    }
}

struct Inspected<'c, 'r> {
    rep: &'c RefCell<&'r mut Reporter>,
    quiet: Option<Reporter>,
    heard: Arc<Mutex<Vec<Vec<(String, Json)>>>>,
    found: Option<Result<(Json, Json)>>,
}

impl web::Inspect for Inspected<'_, '_> {
    fn inspect(&mut self, _p: &Project) -> Result<(Json, Json)> {
        let mut rep = self.rep.borrow_mut();
        if let Some(q) = self.quiet.take() {
            rep.write_out(&q.out);
            rep.write_err(&q.err);
        }
        if let Some(sink) = rep.sink.as_mut() {
            for d in std::mem::take(&mut *self.heard.lock().unwrap_or_else(std::sync::PoisonError::into_inner)) {
                sink(d);
            }
        }
        self.found.take().unwrap_or_else(|| raise("RuntimeError", "the project was inspected already"))
    }
}

/// web.MenuRenderer: the menus as the player shows them, square-pixel
/// pictures (or videos) and the highlights on a transparent picture.
struct WebMenus<'c, 'r, 'a, 'h> {
    p: &'a Project,
    rep: &'c RefCell<&'r mut Reporter>,
    t: Option<&'a mut Tools<'h>>,
    cx: &'c Cx,
    mb: Option<MenuBuilder<'a, 'h>>,
    out: String,
    work: String,
    fast: bool,
}

/// tools.run(cmd, cwd=, log=, what=, timeout=)
fn run(t: &mut Tools, cmd: &[String], cwd: Option<&str>, log: Option<&str>, what: &str, timeout: Option<i64>) -> Result<()> {
    let o = RunOpts {
        cwd: cwd.map(str::to_string),
        log: log.map(str::to_string),
        what: Some(what.to_string()),
        timeout: timeout.map(Json::Int),
        ..Default::default()
    };
    tools::run(t, cmd, o).map(|_| ())
}

// Web button artwork has a palette. Scale only its indices to square
// pixels. FFmpeg's palette -> RGBA scale can change both RGB and alpha.
// Sample the centre of each destination pixel, preserving every row.
fn web_button_pixels(src: &crate::png4::Canvas, width: i64) -> Result<crate::png4::Canvas> {
    let mut dst = crate::png4::Canvas::new(width, src.height, 0)?;
    let columns: Vec<usize> = (0..width).map(|x| (((2 * x + 1) * src.width) / (2 * width)) as usize).collect();
    for (row, scaled) in src.pixels.chunks_exact(src.width as usize).zip(dst.pixels.chunks_exact_mut(width as usize)) {
        for (pixel, &x) in scaled.iter_mut().zip(&columns) {
            *pixel = row[x];
        }
    }
    Ok(dst)
}

impl<'a, 'h> WebMenus<'_, '_, 'a, 'h> {
    fn mb(&mut self) -> Result<&mut MenuBuilder<'a, 'h>> {
        match self.mb.as_mut() {
            Some(mb) => Ok(mb),
            None => raise("AttributeError", "'NoneType' object has no attribute 'mb'"),
        }
    }

    fn warnings(&mut self) {
        let said = self.mb.as_mut().and_then(|m| m.warnings.as_mut()).map(std::mem::take).unwrap_or_default();
        for w in said {
            self.rep.borrow_mut().warn(&Json::Str(w));
        }
    }

    fn scale_png(&mut self, src: &str, dst: &str, flags: &str) -> Result<()> {
        let mb = self.mb()?;
        let (dw, h) = (mb.dw, mb.p.disc.height());
        let mut cmd = vec![mb.ffmpeg.clone().unwrap_or_else(|| "None".into())];
        cmd.extend(strs(&["-hide_banner", "-nostdin", "-v", "error", "-y", "-i", src, "-vf"]));
        cmd.push(format!("scale={dw}:{h}:flags={flags},setsar=1,format=rgba"));
        cmd.extend(strs(&["-frames:v", "1", "-update", "1", dst]));
        run(mb.t, &cmd, None, None, "ffmpeg (menu for the web)", Some(600))
    }

    fn overlay(&mut self, m: &Menu, geoms: &[menu::ButtonGeom], state: &str, name: &str) -> Result<String> {
        let mb = self.mb()?;
        let canvas = mb.state_canvas(m, geoms, state, None, true, false)?;
        let src = join(&mb.work, &format!("{}.web-{name}.png", m.id));
        let pal: Vec<Vec<i64>> = mb.state_palette(m, geoms, state)?.iter().map(|c| c.to_vec()).collect();
        let (dw, py312) = (mb.dw, mb.py312);
        let data = crate::png4::encode(&canvas, &pal, None, py312)?;
        pyos::write(&src, &data)?;
        let file = format!("{}-{name}.png", m.id);
        let dst = join(&join(&self.out, "menus"), &file);
        if crate::contract::as_1_6() {
            self.scale_png(&src, &dst, "neighbor")?;
        } else if dw == canvas.width {
            pyos::write(&dst, &data)?;
        } else {
            let scaled = web_button_pixels(&canvas, dw)?;
            pyos::write(&dst, &crate::png4::encode(&scaled, &pal, None, py312)?)?;
        }
        Ok(format!("menus/{file}"))
    }

    /// A motion menu, or a still one with sound, as an MP4 of one loop.
    fn video(&mut self, m: &Menu, assets: &menu::MenuAssets, dur: f64) -> Result<()> {
        let out = join(&join(&self.out, "menus"), &format!("{}.mp4", m.id));
        let (fast, log) = (self.fast, join(&join(&self.work, "logs"), &format!("web-menu-{}.log", m.id)));
        let disc = self.p.disc.clone();
        let (num, den) = disc.fps();
        let d3 = py::fixed(dur, 3);
        let mb = self.mb()?;
        let mut finish = format!("scale={}:{}:flags=bicubic,setsar=1,format=yuv420p", mb.dw, disc.height());
        if m.fade_in != 0.0 {
            finish = format!("fade=t=in:st=0:d={},{finish}", py::fixed(m.fade_in, 3));
        }
        let bg = m.background_video.clone().filter(|b| !b.is_empty());
        let (mut inputs, mut graph) = if bg.is_some() || menu::animated(m) {
            let (inputs, graph) = mb.compose(m, false, true)?;
            (inputs, graph.replace("[out]", "[menu]") + &format!(";[menu]{finish}[v]"))
        } else {
            let rate = format!("{num}/{den}");
            (strs(&["-loop", "1", "-framerate", &rate, "-t", &d3, "-i", &assets.base_png]), format!("[0:v]{finish}[v]"))
        };
        let n = inputs.iter().filter(|x| *x == "-i").count();
        if let Some(a) = m.audio.as_ref().filter(|a| !a.is_empty()) {
            inputs.extend(strs(&["-i", a]));
            graph += &format!(";[{n}:a:0]aresample=48000{},apad[a]", menu::music_filters(m));
        } else if match &bg {
            Some(b) => mb.probe(b)?.get("has_audio").is_some_and(Json::truthy),
            None => false,
        } {
            graph += ";[0:a:0]aresample=48000,apad[a]";
        } else {
            graph += ";anullsrc=channel_layout=stereo:sample_rate=48000[a]";
        }
        let mut args = inputs;
        args.extend(strs(&["-filter_complex", &graph, "-map", "[v]", "-map", "[a]"]));
        args.extend(web::video_args(fast, &disc.web_quality));
        args.extend(web::audio_args(&web::WebDisc::of(&disc)));
        args.extend(strs(&["-t", &d3, &out]));
        let (cwd, what) = (mb.work.clone(), format!("ffmpeg (menu {} for the web)", m.id));
        let (mut cc, mut caches) = (captions::Crate::default(), Caches::default());
        Encoder::new(&mut *mb.t, &mut cc, &mut caches).run_ffmpeg(&args, dur, &log, None, Some(&cwd), &what, None)
    }
}

impl web::Menus for WebMenus<'_, '_, '_, '_> {
    fn start(&mut self, work: &str, out_dir: &str, font: &Json, fast: bool) -> Result<()> {
        let Some(t) = self.t.take() else { return raise("RuntimeError", "one menu renderer a build") };
        let mut mb = MenuBuilder::new(self.p, work, true, font.as_str(), t, &crate::gui::sys::SysFc, self.cx.candidates())?;
        mb.longest = None; // (no DVD file to fit: as long as its music; §317)
        mb.lights = true; // (a browser has every colour, whatever the disc is; §600)
        self.mb = Some(mb);
        (self.out, self.work, self.fast) = (out_dir.to_string(), work.to_string(), fast);
        Ok(())
    }

    fn render(&mut self, m: &Menu) -> Result<Json> {
        let assets = self.mb()?.prepare(m);
        self.warnings();
        let assets = assets?;
        let dur = self.mb()?.menu_duration(m)?;
        let (dw, h) = (self.mb()?.dw, self.p.disc.height());
        let k = dw as f64 / self.p.disc.width() as f64;
        let mut e = vec![
            ("size".to_string(), Json::Arr(vec![Json::Int(dw), Json::Int(h)])),
            ("duration".into(), Json::Float(py::round_to(dur, 3))),
        ];
        e.push(("highlight".into(), Json::Str(self.overlay(m, &assets.buttons, "highlight", "highlight")?)));
        if !crate::contract::as_1_6() {
            e.push(("select".into(), Json::Str(self.overlay(m, &assets.buttons, "select", "select")?)));
        }
        if m.normal_color.truthy() || m.buttons.iter().any(|b| b.state_colors.truthy()) {
            e.push(("normal".into(), Json::Str(self.overlay(m, &assets.buttons, "normal", "normal")?)));
        }
        let some = |x: &Option<String>| x.as_ref().is_some_and(|v| !v.is_empty());
        let video = some(&m.background_video) || some(&m.audio) || menu::animated(m);
        if video {
            self.video(m, &assets, dur)?;
            e.push(("video".into(), Json::Str(format!("menus/{}.mp4", m.id))));
        }
        let image = format!("menus/{}.png", m.id);
        let dst = join(&self.out, &image);
        self.scale_png(&assets.base_png, &dst, "bicubic")?;
        self.warnings();
        e.push(("image".into(), Json::Str(image)));
        if let Json::Obj(keys) = web::still_keys(m, dur, video) {
            e.extend(keys);
        }
        let mut buttons = vec![];
        for (n, g) in assets.buttons.iter().enumerate() {
            let b = m.buttons.iter().rev().find(|b| b.id == g.id);
            let [x0, y0, x1, y1] = g.rect;
            let r = |v: i64| Json::Int(py::round_i(v as f64 * k));
            let mut d = vec![
                ("id", s(&g.id)),
                ("number", Json::Int(n as i64 + 1 + m.button_offset.f() as i64)),
                ("action", s(&g.action)),
                ("rect", Json::Arr(vec![r(x0), Json::Int(y0), r(x1 + 1), Json::Int(y1 + 1)])),
                ("nav", g.nav.clone()),
                ("auto", Json::Bool(g.auto)),
            ];
            if let Some(b) = b {
                if let Some(label) = b.label.as_str().filter(|s| !crate::contract::as_1_6() && !s.trim().is_empty()) {
                    d.push(("label", s(label)));
                }
                if let Some(o) = b.override_.as_ref().filter(|o| !o.is_empty()) {
                    d.push(("override", s(o)));
                }
                if b.subtitle != Json::Null {
                    d.push(("subtitle", b.subtitle.clone()));
                }
                if let Some(t) = b.transition.as_ref().filter(|t| !t.is_empty()) {
                    d.push(("transition", Json::Str(web::transition_file(self.p, t)?)));
                }
            }
            buttons.push(obj(d));
        }
        e.push(("buttons".into(), Json::Arr(buttons)));
        Ok(Json::Obj(e))
    }
}

// -- what the ported modules ask of the computer ------------------------------------

struct Prints<'x, 'y, 'h> {
    cx: &'x Cx,
    t: &'y mut Tools<'h>,
}

impl printables::PrintHost for Prints<'_, '_, '_> {
    fn find(&mut self, name: &str) -> String {
        self.t.find(name).unwrap_or_default()
    }
    fn require(&mut self) -> Result<()> {
        self.t.require(&["ffmpeg"], true, false, "auto")
    }
    fn find_font(&mut self, explicit: Option<&str>, text: &str) -> Result<String> {
        self.cx.find_font(explicit, text)
    }
    fn untagged(&mut self, path: &str) -> &'static str {
        self.cx.probe(path).map_or("", |i| crate::encode::untagged(&i))
    }
    fn isfile(&self, path: &str) -> bool {
        pyos::isfile(path)
    }
    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        pyos::mkdtemp(prefix)
    }
    fn run(&mut self, cmd: &[String], cwd: Option<&str>, what: &str) -> Result<()> {
        run(self.t, cmd, cwd, None, what, None)
    }
}

struct Psd<'y, 'h> {
    t: &'y mut Tools<'h>,
}

impl psdmenu::PsdHost for Psd<'_, '_> {
    fn require(&mut self) -> Result<()> {
        self.t.require(&["ffmpeg"], false, false, "auto")
    }
    fn find(&mut self, name: &str) -> String {
        self.t.find(name).unwrap_or_default()
    }
    fn run(&mut self, cmd: Vec<String>, log: &str, what: &str, timeout: i64) -> Result<()> {
        run(self.t, &cmd, None, Some(log), what, Some(timeout))
    }
    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        pyos::mkdtemp(prefix)
    }
}

/// discread's questions, answered by ffprobe.
pub struct DiscHost<'x> {
    pub cx: &'x Cx,
}

impl discread::Host for DiscHost<'_> {
    fn find(&self, name: &str) -> Result<String> {
        self.cx.tools(|t| Ok(t.find(name).unwrap_or_default()))
    }
    fn run(&self, cmd: &[String]) -> Result<String> {
        self.cx.tools(|t| {
            let (_, out, _) = tools::capture(t.host, cmd, true, Some(Json::Int(120)))?;
            Ok(String::from_utf8_lossy(&out).into_owned())
        })
    }
    fn probe(&self, path: &str) -> Result<Json> {
        self.cx.probe(path)
    }
    fn longest_gop(&self, path: &str) -> Result<Json> {
        self.cx.encoder(|e| Ok(e.longest_gop(path, &Json::Int(60))?.map_or(Json::Null, Json::Int)))
    }
    fn dvd_compliance(&self, info: &Json, disc: &Json) -> Result<Json> {
        let g = |k: &str| disc.get(k).map(Json::to_str).unwrap_or_default();
        let ntsc = g("standard") != "PAL";
        let d = crate::encode::EDisc {
            standard: g("standard"),
            width: 720,
            height: if ntsc { 480 } else { 576 },
            fps: if ntsc { (30000, 1001) } else { (25, 1) },
            dar: if g("aspect") == "16:9" { 16.0 / 9.0 } else { 4.0 / 3.0 },
            aspect: g("aspect"),
            matrix: None, range: None,
        };
        Ok(Json::Arr(crate::encode::dvd_compliance(info, &d, 0)?.into_iter().map(Json::Str).collect()))
    }
}

/// menu.find_font as scaffold, testdisc and silencechapters ask for it.
pub struct WorkFonts<'x>(pub &'x Cx);

impl crate::scaffold::Fonts for WorkFonts<'_> {
    fn find_font(&mut self, text: &str) -> Result<String> {
        self.0.find_font(None, text)
    }
}

// -- the builds of a queue --------------------------------------------------------

/// buildqueue's builds, run for real.
pub struct Make<'x, 'r> {
    /// For a shared MP4 only. Empty means all, as on the command line.
    pub title_ids: &'r [String],
    pub join_format: web::JoinFormat,
    pub cx: &'x Cx,
    pub rep: &'r mut Reporter,
    /// what is made is tried, and a disc with faults is not burned (2.0; the app)
    pub tries: bool,
}

impl Make<'_, '_> {
    /// One of prodenv::build_any's builds, as the app and the queue run it
    pub fn any(&mut self, what: &str, p: &Project, out: &str, fast: bool, keep_work: bool, cache: bool, iso_tool: &str, build_dir: Option<&str>) -> Result<Json> {
        crate::prodenv::build_any(
            what,
            &mut p.clone(),
            out,
            self.rep,
            fast,
            keep_work,
            cache,
            iso_tool,
            build_dir,
            self.cx.font.clone(),
            self.cx.candidates(),
            self.cx.py311,
        )
    }
}

impl crate::buildqueue::Builds for Make<'_, '_> {
    fn export_mp4(&mut self, p: &Project, out: &str, joined: bool, fast: bool) -> Result<Json> {
        self.cx.on_web(self.rep, &mut p.clone(), |e, p, rep, ins, _| {
            web::export_with_format(e, p, out, rep, ins, joined, self.title_ids, fast, false, self.join_format.clone())
        })
    }
    fn build_web(&mut self, p: &Project, out: &str, fast: bool) -> Result<Json> {
        self.cx.build_web(self.rep, &mut p.clone(), out, fast, false)
    }
    fn build_bluray(&mut self, p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json> {
        self.any("bluray", p, out, fast, false, cache, "auto", None)
    }
    fn build_bluray_iso(&mut self, p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json> {
        self.any("bluray_iso", p, out, fast, false, cache, "auto", None)
    }
    fn build_avchd(&mut self, p: &Project, out: &str, image: bool, fast: bool, cache: bool) -> Result<Json> {
        self.any(if image { "avchd_iso" } else { "avchd" }, p, out, fast, false, cache, "auto", None)
    }
    fn build_uhd(&mut self, p: &Project, out: &str, image: bool, fast: bool, cache: bool) -> Result<Json> {
        self.any(if image { "uhd_iso" } else { "uhd" }, p, out, fast, false, cache, "auto", None)
    }
    fn build_iso(&mut self, p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json> {
        self.any("iso", p, out, fast, false, cache, "auto", None)
    }
    fn build(&mut self, p: &Project, out: &str, fast: bool, cache: bool) -> Result<Json> {
        self.any("dvd", p, out, fast, false, cache, "auto", None)
    }
    fn burn(&mut self, iso: &Json, device: &Json, log: &str, layer_break: &Json, speed: Option<&Json>) -> Result<Json> {
        let o = burn::BurnOpts {
            device: device.as_str().map(str::to_string),
            log: Some(log.to_string()),
            layer_break: layer_break.clone(),
            speed: speed.cloned().unwrap_or(Json::Null),
            ..Default::default()
        };
        self.cx.burn(self.rep, &iso.to_str(), &o)
    }
    fn try_disc(&mut self, p: &Project, res: &mut Json, burn: bool) -> Result<()> {
        if self.tries { crate::tried::job::in_build(self.cx, self.rep, res, burn, &p.base_dir) } else { Ok(()) }
    }
    fn step(&mut self, step: &str, message: &str, item: &str) {
        self.rep.step(&s(step), &s(message), &s(item));
    }
    fn warn(&mut self, message: &str) {
        self.rep.warn(&s(message));
    }
}
