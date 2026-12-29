//! The commands that read media or run the programs (step 10c, DECISIONS
//! §437): doctor, init, testdisc, validate with media, split-disc,
//! simulate for clips, import-psd, scenes, chapters, request, build and iso
//! from a request or at a time or for the web, export-mp4, batch, queue,
//! burn, transcode, preview-menu, print-files, import-disc and
//! export-chapters for clips. Their work is `crate::work`'s.

use std::cell::RefCell;

use super::*;
use crate::work::{self, Cx, Make, WorkFonts};
use crate::{batch, buildqueue, burn, layerbreak, request, silencechapters, splitdisc, testdisc, tools};

const REQUEST_SCHEMA: &str = include_str!("../../../oncemore/build-request.schema.json");

pub(super) fn gib(n: f64) -> String {
    format!("{} GiB", py::fixed(n / (1u64 << 30) as f64, 2))
}

pub(super) fn size(n: f64) -> String {
    if n >= (1u64 << 30) as f64 {
        gib(n)
    } else {
        format!("{} MiB", py::fixed(n / (1u64 << 20) as f64, 1))
    }
}

fn at(v: &Json, k: &str) -> Json {
    v.get(k).cloned().unwrap_or(Json::Null)
}

fn list(v: &Json, k: &str) -> Vec<Json> {
    v.get(k).and_then(Json::as_arr).cloned().unwrap_or_default()
}

fn joined(v: &[Json]) -> String {
    v.iter().map(text_of).collect::<Vec<_>>().join(", ")
}

/// f"{v:<w}" (or f"{v:>w}")
fn wide(v: &Json, w: usize, right: bool) -> String {
    pad(&text_of(v), w, right)
}

fn refused_request<T>(r: request::Refused) -> Result<T> {
    let extra = if r.class == "ProjectError" {
        vec![("issues", Json::Arr(r.issues))]
    } else if r.message.ends_with(": is a folder, not a build request file") {
        vec![("hint", s("Give the request's .json file."))]
    } else {
        vec![]
    };
    crate::errors::oncemore(r.class, r.message, extra)
}

/// menu.find_font and fontfaces.font for the labels of a list of names
pub(crate) struct NameFonts<'x> {
    pub(crate) cx: &'x Cx,
    /// what the labels can hold
    pub(crate) text: Vec<String>,
}

impl silencechapters::Fonts for NameFonts<'_> {
    fn find_font(&mut self, explicit: &Json, text: &str) -> Result<String> {
        self.cx.find_font(explicit.as_str().filter(|e| !e.is_empty()), text)
    }
    fn font(&mut self, path: &str) -> Result<labels::Font> {
        match measured(path, &self.text) {
            Some(f) => Ok(f),
            None => raise("FontError", format!("{path} cannot be read")),
        }
    }
}

impl NameFonts<'_> {
    pub(crate) fn new<'x>(cx: &'x Cx, data: &Json, names: &[Json], options: &Json) -> NameFonts<'x> {
        let mut text = vec!["0123456789 ./-…".to_string()];
        for v in [data, options, &Json::Arr(names.to_vec())] {
            strings(v, &mut text);
        }
        // (a name after its number, and a label's lines)
        let all = text.concat();
        text.push(all);
        NameFonts { cx, text }
    }
}

/// batch's questions, answered by the build flow.
struct Batch<'x> {
    cx: &'x Cx,
    rep: RefCell<&'x mut Reporter>,
}

impl batch::Host for Batch<'_> {
    fn build_iso(&self, p: &Project, image: &str, build_dir: &str, fast: bool, cache: bool) -> Result<Json> {
        let mut rep = self.rep.borrow_mut();
        Make { title_ids: &[], join_format: Default::default(), cx: self.cx, rep: &mut rep, tries: false }.any("iso", p, image, fast, true, cache, "builtin", Some(build_dir))
    }
    fn remove_on_failure(&self, build_dir: &str, e: PyErr) -> PyErr {
        work::remove_on_failure(build_dir, e)
    }
    fn step(&self, step: &str, message: &str, item: &str) {
        self.rep.borrow_mut().step(&s(step), &s(message), &s(item));
    }
    fn now(&self) -> String {
        crate::gui::sys::utc_iso()
    }
}

struct Looks<'x>(&'x Cx);

impl batch::Inspect for Looks<'_> {
    fn inspect(&self, project: &Project) -> Result<()> {
        let mut rep = Reporter::new(false, false, false);
        self.0.flow(&mut rep, &mut project.clone(), |b, p| b.inspect(p, false, false, false, false, None).map(|_| ()))
    }
}

impl Run<'_> {
    pub(super) fn cx(&self) -> Cx {
        Cx {
            font: self.env.font.clone(),
            home: self.env.home.clone(),
            py311: self.env.flavor.minor == 11,
            v313: self.v313(),
            python: self.env.python.clone(),
        }
    }

    fn arg(&self, k: &str) -> Json {
        self.args.get(k).cloned().unwrap_or(Json::Null)
    }

    pub(super) fn doctor(&mut self) -> Result<i32> {
        let cx = self.cx();
        let (info, hint) = cx.tools(|t| {
            let mut info = match t.doctor() {
                Json::Obj(o) => o,
                _ => vec![],
            };
            json::set(&mut info, "drawtext_render", cx.drawtext_probe(t)?);
            Ok((Json::Obj(info), t.install_hint(&[])))
        })?;
        let rows = list(&info, "tools");
        let row_ok = |r: &Json, k: &str| at(r, k).truthy();
        let dr = at(&info, "drawtext_render");
        let drawtext = rows.iter().find(|r| at(r, "name") == s("ffmpeg")).map_or(Json::Null, |r| at(r, "drawtext"));
        let mut ok = rows.iter().all(|r| !row_ok(r, "required") || row_ok(r, "path")) && at(&info, "iso_tool") != Json::Null;
        ok = ok && drawtext.truthy() && at(&dr, "ok").truthy();
        if at(&info, "iso_tool").truthy() && !at(&info, "iso_udf").truthy() {
            ok = false;
        }
        let mut lines = vec![
            format!("oncemore {}  python {}  {}", cli::version(), text_of(&at(&info, "python")), text_of(&at(&info, "platform"))),
            String::new(),
        ];
        for r in &rows {
            let (found, required) = (row_ok(r, "path"), row_ok(r, "required"));
            let mark = if found { "ok " } else if !required { "-- " } else { "!! " };
            let extra = if at(r, "name") == s("ffmpeg") && found {
                format!("  drawtext: {}", if row_ok(r, "drawtext") { "yes" } else { "NO (menu text needs it)" })
            } else {
                String::new()
            };
            let place = if found {
                text_of(&at(r, "path"))
            } else {
                format!("not found{}", if required { "" } else { " (optional)" })
            };
            let version = if row_ok(r, "version") { at(r, "version") } else { s("") };
            lines.push(format!("  {mark}{} {} {place}{extra}", wide(&at(r, "name"), 12, false), wide(&version, 14, false)));
        }
        lines.push("  (the ISO tools are optional: oncemore writes UDF + ISO 9660 images itself)".into());
        lines.push(String::new());
        lines.push(format!(
            "  drawtext test render: {}",
            if at(&dr, "ok").truthy() { "ok".into() } else { format!("FAILED - {}", text_of(&at(&dr, "detail"))) }
        ));
        if at(&dr, "font").truthy() {
            lines.push(format!("  default menu font: {}", text_of(&at(&dr, "font"))));
        }
        let udf = if at(&info, "iso_udf").truthy() { "UDF + ISO 9660" } else { "ISO 9660 only - not playable as an image" };
        let iso = at(&info, "iso_tool");
        lines.push(format!(
            "  ISO backend: {}",
            if iso.truthy() { format!("{} ({udf})", text_of(&iso)) } else { "none".into() }
        ));
        if !ok {
            lines.push(String::new());
            lines.push(format!("  Install missing tools with:  {hint}"));
        }
        let mut data = vec![("ready".to_string(), Json::Bool(ok))];
        if let Json::Obj(items) = info {
            for (k, v) in items {
                json::set(&mut data, &k, v);
            }
        }
        self.result(Json::Obj(data), lines.join("\n"))?;
        Ok(if ok { 0 } else { 3 })
    }

    fn rel_to_here(path: &str) -> String {
        pypath::relpath(path, ".")
    }

    pub(super) fn init(&mut self) -> Result<i32> {
        let cx = self.cx();
        let dir = self.str("dir").unwrap_or_default();
        let (standard, aspect, force) = (self.arg("standard"), self.arg("aspect"), self.flag("force"));
        let rep = &mut self.rep;
        let res = cx.tools(|t| {
            let mut say = |step: &str, message: &str| rep.step(&s(step), &s(message), &Json::Null);
            crate::scaffold::init(t, &mut WorkFonts(&cx), &dir, &standard, &aspect, force, Some(&mut say))
        })?;
        let rel = Self::shown_rel(&res);
        let base = pypath::basename(&pypath::abspath(&dir));
        let human = format!(
            "Created {rel}\n\nNext:\n  oncemore iso {} -o {}",
            shlex_quote(&rel),
            shlex_quote(&format!("{}.iso", if base.is_empty() { "disc" } else { &base }))
        );
        self.result(res, human)
    }

    fn shown_rel(res: &Json) -> String {
        let project = text_of(&at(res, "project"));
        let rel = Self::rel_to_here(&project);
        if rel.starts_with("..") {
            project
        } else {
            rel
        }
    }

    pub(super) fn testdisc(&mut self) -> Result<i32> {
        let cx = self.cx();
        let g = |k: &str| self.str(k).unwrap_or_default();
        let (dir, fmt, standard, aspect, force) = (g("dir"), g("format"), g("standard"), g("aspect"), self.flag("force"));
        let rep = &mut self.rep;
        let res = cx.tools(|t| {
            let mut say = |step: &str, message: &str| rep.step(&s(step), &s(message), &Json::Null);
            testdisc::init(t, &mut WorkFonts(&cx), &dir, &fmt, &standard, &aspect, force, &cli::version(), Some(&mut say))
        })?;
        let rel = Self::shown_rel(&res);
        let base = pypath::basename(&pypath::abspath(&dir));
        let human = format!(
            "Created {rel} and {}\n\nNext:\n  oncemore iso {} -o {}\nthen burn it, play it on a set-top player and follow the checklist.",
            Self::rel_to_here(&text_of(&at(&res, "checklist"))),
            shlex_quote(&rel),
            shlex_quote(&format!("{}.iso", if base.is_empty() { "player-test" } else { &base }))
        );
        self.result(res, human)
    }

    pub(super) fn validate_media(&mut self, mut p: Box<Project>, fmt: Option<&str>) -> Result<i32> {
        let cx = self.cx();
        let fmt = fmt.map(str::to_string).unwrap_or_else(|| p.disc.format.to_str());
        let found = cx.inspect(&mut self.rep, &mut p, true, &fmt)?;
        let mut sm = match found.summary {
            Json::Obj(o) => o,
            _ => vec![],
        };
        json::set(&mut sm, "valid", Json::Bool(true));
        json::set(&mut sm, "media_checked", Json::Bool(true));
        for w in list(&Json::Obj(sm.clone()), "warnings") {
            self.rep.warn(&w);
        }
        let notes = self.navigation(&p)?;
        json::set(&mut sm, "navigation", notes);
        let sm = Json::Obj(sm);
        let d = &p.disc;
        let target = match fmt.as_str() {
            "web" | "avchd" => s(&fmt),
            "dvd" => d.target.clone(),
            _ => d.bluray_target.clone(),
        };
        let mut lines =
            vec![format!("Project OK: {} ({} {}, {})", d.label, d.standard, d.aspect, text_of(&target)), String::new()];
        let budget = at(&sm, "budget");
        let sizes = list(&budget, "titles");
        for t in list(&sm, "titles") {
            let b = sizes.iter().rev().find(|x| at(x, "id") == at(&t, "id")).cloned().unwrap_or(Json::Null);
            let line = format!(
                "  title {} {} {}s  {} chapter(s)  ",
                text_of(&at(&t, "number")),
                wide(&at(&t, "id"), 10, false),
                pad(&py::fixed(at(&t, "duration").f(), 1), 8, true),
                list(&t, "chapters").len()
            );
            let end = text_of(&at(&t, "end_action"));
            lines.push(if fmt == "web" {
                format!("{line}-> {end}")
            } else {
                format!(
                    "{line}{}  -> {end}  [{} + {}k, {}]",
                    text_of(&at(&t, "audio")),
                    py::fixed(at(&b, "video_bps").f() / 1e6, 2),
                    py::fixed(at(&b, "audio_bps").f() / 1e3, 0),
                    size(at(&b, "bytes").f())
                )
            });
        }
        for m in list(&sm, "menus") {
            lines.push(format!(
                "  menu  {} {} {} button(s){}",
                text_of(&at(&m, "number")),
                wide(&at(&m, "id"), 10, false),
                list(&m, "buttons").len(),
                if at(&m, "generated").truthy() { " (generated)" } else { "" }
            ));
        }
        lines.push(String::new());
        if fmt == "web" {
            let kbps = match &d.web_audio_bitrate {
                Json::Int(b) => b.div_euclid(1000).to_string(),
                other => py::fixed((other.f() / 1000.0).floor(), 1),
            };
            lines.push(format!(
                "  web version: {}p H.264 at quality {}, AAC {kbps}k; its size follows the pictures (no disc to fill)",
                text_of(&d.web_height),
                text_of(&d.web_quality)
            ));
        } else {
            lines.push(format!("  video bitrate: {} Mbit/s average", py::fixed(at(&sm, "video_bps").f() / 1e6, 2)));
            lines.push(format!("  estimated size: {} of {}", gib(at(&sm, "estimated_bytes").f()), gib(at(&sm, "capacity_bytes").f())));
            lines.push(format!("  menus {}, free {}", size(at(&budget, "menus").f()), size(at(&budget, "free").f())));
        }
        self.result(sm, lines.join("\n"))
    }

    pub(super) fn split_disc(&mut self) -> Result<i32> {
        let mut texts = vec![];
        for (k, a) in [("next", "next_text"), ("prev", "prev_text"), ("back", "back_text")] {
            if self.arg(a).truthy() {
                texts.push((k, self.arg(a)));
            }
        }
        let project = self.str("project").unwrap_or_default();
        let path = project::resolve_project_path(&project);
        // (read for the labels' font alone; split reads it again and says
        // what is wrong with it)
        let data = self.read(&path).unwrap_or(Json::Null);
        let schema = json::parse(SCHEMA)?;
        let cx = self.cx();
        let host = CliHost::new(self.env, &data, &path);
        let (into, force, v313) = (self.str("into"), self.flag("even_if_fits"), self.v313());
        let res = cx.flows(&mut self.rep, None, |b| {
            let inspect = crate::buildflow::bd::FlowInspect { build: RefCell::new(b) };
            let sp = splitdisc::Split { host: &host, inspect: &inspect, schema: &schema, compensated: !cx.py311, v313 };
            splitdisc::split(&sp, &project, into.as_deref(), &obj(texts), force)
        })?;
        for n in list(&res, "notes") {
            self.rep.warn(&n);
        }
        let cut = at(&res, "cut");
        let place = if at(&cut, "kind") == s("title") {
            format!("after title {}", at(&cut, "after").repr())
        } else {
            format!("in title {} at the chapter at {} s", at(&cut, "title").repr(), py::g_any(at(&cut, "at").f()))
        };
        let mut lines = vec![format!("Split {place}; the project itself is unchanged."), String::new()];
        for (n, d) in list(&res, "discs").iter().enumerate() {
            lines.push(format!(
                "  disc {}: {}  ({}; {} of {}, {} Mbit/s)",
                n + 1,
                text_of(&at(d, "project")),
                joined(&list(d, "titles")),
                gib(at(d, "estimated_bytes").f()),
                gib(at(d, "capacity_bytes").f()),
                py::fixed(at(d, "video_bps").f() / 1e6, 2)
            ));
        }
        self.result(res, lines.join("\n"))
    }

    /// oncemore design: menus from a design (DECISIONS §494)
    pub(super) fn design(&mut self) -> Result<i32> {
        use crate::{designs, stills};
        let given = |k: &str| self.str(k).filter(|v| !v.is_empty());
        let on = |k: &str| self.args.get(k).is_some_and(Json::truthy);
        let what = given("what").unwrap_or_default();
        if what == "list" {
            let all = designs::all();
            let line = |d: &Json| format!("{}  {}  ({})", pad(&at(d, "id").to_str(), 10, true), d.get("name").map(|n| at(n, "en").to_str()).unwrap_or_default(), at(d, "for").as_arr().map(|a| a.iter().map(Json::to_str).collect::<Vec<_>>().join(", ")).unwrap_or_default());
            let human = all.iter().map(line).collect::<Vec<_>>().join("\n");
            let short = all.iter().map(|d| obj(vec![("id", at(d, "id")), ("name", at(d, "name")), ("for", at(d, "for"))])).collect();
            return self.result(obj(vec![("designs", Json::Arr(short))]), human);
        }
        let Some(project) = given("project") else {
            return oncemore_err("OncemoreError", format!("design {what}: give a project"), None);
        };
        let path = crate::project::resolve_project_path(&project);
        let data = self.read(&path)?;
        let p = self.build(&designs::bare(&data), &path, true, None)?;
        let cx = self.cx();
        let fonts = designs::Fonts::new();
        let list = |v: &Json, k: &str| v.get(k).and_then(Json::as_arr).cloned().unwrap_or_default();
        let (mut set, first) = if what == "make" {
            let found = stills::find(&cx, &p, &[], false)?;
            let pictures: Vec<designs::Picture> = found.into_iter().map(|x| designs::Picture { title: x.title, time: x.time, score: x.score, look: x.look, file: None }).collect();
            let heading = given("heading").unwrap_or_else(|| designs::heading_of(&data));
            let names = format!("{heading}{}", p.titles.iter().map(|t| t.name.to_str()).collect::<String>());
            let words = designs::Words {
                heading: crate::unicode::whole(&heading),
                sub: crate::unicode::whole(&given("sub").unwrap_or_default()),
                lang: given("lang").unwrap_or_else(|| if names.chars().any(|c| ('\u{3040}'..='\u{30ff}').contains(&c) || ('\u{4e00}'..='\u{9fff}').contains(&c)) { "ja" } else { "en" }.into()),
                chapters: !on("no_chapters"),
                ..Default::default()
            };
            let set = match given("design") {
                Some(id) => designs::fill(&designs::named(&id)?, &data, &pictures, &words, &fonts)?,
                None => {
                    let mut best: Option<designs::Set> = None;
                    for d in designs::all() {
                        if given("occasion").is_some_and(|o| !list(&d, "for").contains(&Json::Str(o))) {
                            continue;
                        }
                        let made = designs::fill(&d, &data, &pictures, &words, &fonts)?;
                        if best.as_ref().is_none_or(|b| made.score > b.score) {
                            best = Some(made);
                        }
                    }
                    best.expect("a design")
                }
            };
            (set, true)
        } else {
            let menus = list(&data, "menus");
            let menu = given("menu").or_else(|| menus.iter().find(|m| m.get("design").is_some_and(Json::truthy)).map(|m| at(m, "id").to_str()));
            let Some(menu) = menu else {
                return oncemore_err("OncemoreError", "no menu of this project has a design: say which with --menu, or make menus with oncemore design make", None);
            };
            let how = designs::Change { menu, design: given("design"), only: on("only"), lang: given("lang").unwrap_or_else(|| "en".into()), keep_colors: true, ..Default::default() };
            (designs::change(&cx, &p, &data, &how, &fonts)?, false)
        };
        designs::write(&cx, &p, &mut set)?;
        writes::change(&path, self.v313(), false, |now| {
            let new = designs::put(&now, &set, first);
            self.build(&new, &path, true, None)?;
            Ok((new, ()))
        })?;
        for n in &set.notes {
            self.rep.info(&s(&designs::note_en(n)));
        }
        let ids: Vec<String> = set.menus.iter().map(|m| at(m, "id").to_str()).collect();
        let id = set.menus.first().and_then(|m| m.get("design")).map(|d| at(d, "id").to_str()).unwrap_or_default();
        let human = format!("{path}: {} menu{} in the design \"{id}\": {}", ids.len(), if ids.len() == 1 { "" } else { "s" }, ids.join(", "));
        let pictures = set.files.iter().map(|f| at(f, "path")).collect();
        self.result(obj(vec![("project", Json::str(&path)), ("design", Json::Str(id)), ("menus", Json::Arr(ids.iter().map(|i| Json::str(i)).collect())), ("pictures", Json::Arr(pictures)), ("notes", Json::Arr(set.notes.clone()))]), human)
    }

    pub(super) fn import_psd(&mut self) -> Result<i32> {
        let given = self.str("project").unwrap_or_default();
        let path = if pyos::isdir(&given) { pypath::join(&given, project::PROJECT_FILENAME) } else { given.clone() };
        if !pyos::isfile(&path) {
            return oncemore_err("OncemoreError", format!("{given}: project file not found"), None);
        }
        let base = pypath::dirname(&pypath::abspath(&path));
        let psd = self.str("psd").unwrap_or_default();
        let psd_path = if pyos::isfile(&psd) { psd.clone() } else { pypath::join(&base, &psd) };
        if !pyos::isfile(&psd_path) {
            return oncemore_err("OncemoreError", format!("{psd}: file not found"), None);
        }
        let menu_id = self.str("menu").unwrap_or_default();
        let out_dir = pypath::join(&pypath::join(&base, "media"), "psd");
        let ((menu, notes, updated), _) = writes::change(&path, self.v313(), false, |mut data| {
            let (menu, notes) = self.cx().import_psd(&psd_path, &data, &menu_id, &out_dir, &base)?;
            let Json::Obj(items) = &mut data else { return raise("AttributeError", "'list' object has no attribute 'setdefault'") };
            if !items.iter().any(|(k, _)| k == "menus") {
                items.push(("menus".into(), Json::Arr(vec![])));
            }
            let mut updated = false;
            for (k, v) in items.iter_mut() {
                match (k.as_str(), v) {
                    ("menus", Json::Arr(menus)) => match menus.iter().position(|m| m.get("id") == Some(&s(&menu_id))) {
                        Some(i) => {
                            menus[i] = menu.clone();
                            updated = true;
                        }
                        None => menus.push(menu.clone()),
                    },
                    ("disc", Json::Obj(disc)) if self.args.get("first_play").is_some_and(Json::truthy) => {
                        json::set(disc, "first_play", Json::Str(format!("menu:{menu_id}")));
                    }
                    _ => {}
                }
            }
            self.build(&data, &path, true, None)?;
            Ok((data, (menu, notes, updated)))
        })?;
        for n in &notes {
            let m = at(n, "message");
            if at(n, "level") == s("warning") {
                self.rep.warn(&m);
            } else {
                self.rep.info(&m);
            }
        }
        let buttons = list(&menu, "buttons");
        let human = format!(
            "Menu '{menu_id}' {} with {} button(s): {}",
            if updated { "updated" } else { "added" },
            buttons.len(),
            buttons.iter().map(|b| format!("{} -> {}", text_of(&at(b, "id")), text_of(&at(b, "action")))).collect::<Vec<_>>().join(", ")
        );
        let ids = buttons.iter().map(|b| at(b, "id")).collect();
        self.result(obj(vec![("menu", s(&menu_id)), ("buttons", Json::Arr(ids)), ("notes", Json::Arr(notes))]), human)
    }

    pub(super) fn scenes(&mut self) -> Result<i32> {
        let video = self.str("video").unwrap_or_default();
        if !pyos::isfile(&video) {
            return oncemore_err("OncemoreError", format!("{video}: file not found"), None);
        }
        let (threshold, gap) = crate::scenes::settings(&self.arg("sensitivity"), &self.arg("threshold"), &self.arg("min_gap"))?;
        let times = self.cx().scenes(&video, threshold, gap, 0.0, None)?;
        let human = if times.is_empty() {
            "No scene changes found".to_string()
        } else {
            let said: Vec<String> = times.iter().map(|t| py::fixed(*t, 3)).collect();
            format!("{} scene change(s): {}", times.len(), said.join(", "))
        };
        let times = Json::Arr(times.into_iter().map(Json::Float).collect());
        self.result(obj(vec![("video", s(&video)), ("times", times)]), human)
    }

    /// (request, project data, token) of a request file read; its project built
    fn request_of(&self, given: &str) -> Result<(Json, String, Json)> {
        let schema = json::parse(REQUEST_SCHEMA)?;
        let path = pypath::abspath(given);
        let host = CliHost::new(self.env, &Json::Null, &path);
        let (req, path) = match request::read_request(&path, &schema, &host, self.v313())? {
            Ok(x) => x,
            Err(r) => return refused_request(r),
        };
        let data = request::to_project(&req)?;
        Ok((req, path, data))
    }

    /// _project_of(args): the project to build and its request
    fn project_of(&self, fmt: Option<&str>) -> Result<(Box<Project>, Option<Json>)> {
        let given = |k: &str| self.str(k).filter(|x| !x.is_empty());
        let one = |path: &str, message: &str| obj(vec![("path", s(path)), ("message", s(message))]);
        let refuse = |message: &str, issue: Json| {
            crate::errors::oncemore("ProjectError", message, vec![("issues", Json::Arr(vec![issue]))])
        };
        if given("project").is_some() == given("request").is_some() {
            return refuse(
                "give either a project or --request",
                one("project", "a project file or folder, or --request <request.json>"),
            );
        }
        if let Some(r) = given("request") {
            let (req, path, data) = self.request_of(&r)?;
            let host = CliHost::new(self.env, &data, &path);
            let want = request::token(&req, &path, &host)?;
            if let Some(no) = request::confirm_refusal(&path, &self.arg("confirm"), &want) {
                return refused_request(no);
            }
            return Ok((self.build(&data, &path, true, None)?, Some(req)));
        }
        if given("confirm").is_some() {
            return refuse(
                "--confirm goes with --request",
                one("--confirm", "a project is built as it is; only a build request is confirmed"),
            );
        }
        Ok((self.load(&given("project").unwrap_or_default(), true, fmt)?, None))
    }

    pub(super) fn request(&mut self) -> Result<i32> {
        let given = self.str("request").unwrap_or_default();
        let (req, path, data) = self.request_of(&given)?;
        let mut p = self.build(&data, &path, true, None)?;
        let tok = {
            let host = CliHost::new(self.env, &data, &path);
            request::token(&req, &path, &host)?
        };
        let fmt = p.disc.format.to_str();
        let shape = if fmt == "dvd" { "dvd" } else { "bluray" };
        let found = self.cx().inspect(&mut self.rep, &mut p, true, shape)?;
        let mut sm = match found.summary {
            Json::Obj(o) => o,
            _ => vec![],
        };
        for w in list(&Json::Obj(sm.clone()), "warnings") {
            self.rep.warn(&w);
        }
        let abs = pypath::abspath(&given);
        let chapters = request::expected_chapters(&req)?;
        for (k, v) in [
            ("request", s(&abs)),
            ("format", s(&fmt)),
            ("project", data),
            ("confirm", s(&tok)),
            ("chapters", Json::Arr(chapters.iter().map(|c| Json::Int(*c)).collect())),
            (
                "next",
                Json::Arr(
                    ["oncemore", "iso", "--request", &abs, "--confirm", &tok, "-o", "<disc.iso>", "--json"].iter().map(|x| s(x)).collect(),
                ),
            ),
        ] {
            json::set(&mut sm, k, v);
        }
        let sm = Json::Obj(sm);
        let mut lines = vec![format!("Build request OK: {} ({fmt}), {} title(s)", p.disc.label, p.titles.len())];
        for (t, n) in list(&req, "titles").iter().zip(&chapters) {
            lines.push(format!("  {}: {n} chapter(s), {} subtitle track(s)", text_of(&at(t, "name")), list(t, "subtitles").len()));
        }
        lines.push(format!("  estimated size: {} of {}", gib(at(&sm, "estimated_bytes").f()), gib(at(&sm, "capacity_bytes").f())));
        lines.push(String::new());
        lines.push(format!("To build it: oncemore iso --request {} --confirm {tok} -o disc.iso", shlex_quote(&given)));
        self.result(sm, lines.join("\n"))
    }

    /// `oncemore build` and `oncemore iso` (DECISIONS §435, §436, §437)
    pub(super) fn build_disc(&mut self, iso: bool) -> Result<i32> {
        let when = work::parse_at(&self.arg("at"))?;
        let fmt = self.str("format").filter(|f| !f.is_empty());
        let (mut p, req) = self.project_of(fmt.as_deref())?;
        work::wait_until(when.as_ref(), &mut self.rep)?;
        let fmt = fmt.unwrap_or_else(|| p.disc.format.to_str());
        let cx = self.cx();
        let out = self.str("output").unwrap_or_default();
        let (fast, keep, cache) = (self.flag("fast"), self.flag("keep_work"), !self.flag("no_cache"));
        let iso_tool = self.str("iso_tool").unwrap_or_else(|| "auto".into());
        if iso && fmt != "dvd" && iso_tool != "auto" && iso_tool != "builtin" {
            return oncemore_err(
                "OncemoreError",
                "Blu-ray images are written by the built-in UDF 2.50 writer",
                Some("Leave out --iso-tool."),
            );
        }
        if !iso && fmt == "web" {
            let res = cx.build_web(&mut self.rep, &mut p, &out, fast, keep)?;
            let human = format!(
                "Web version written to {} (open {}, {})",
                text_of(&at(&res, "web")),
                text_of(&at(&res, "index")),
                gib(at(&res, "bytes").f())
            );
            return self.result(res, human);
        }
        let what = match (iso, fmt.as_str()) {
            (true, "bluray") => "bluray_iso",
            (true, "avchd") => "avchd_iso",
            (true, "uhd") => "uhd_iso",
            (true, _) => "iso",
            (false, "bluray") => "bluray",
            (false, "avchd") => "avchd",
            (false, "uhd") => "uhd",
            _ => "dvd",
        };
        // (a folder of its own in the one --build-dir names: a build clears and removes its folder, never the one a
        // person keeps things in; §517)
        let build_dir = self.str("build_dir").filter(|d| !d.is_empty());
        if let Some(d) = &build_dir {
            writes::output(d, "folder", None, &[], "")?;
        }
        let build_dir = build_dir.map(|d| {
            pypath::join(&d, &format!(".{}.oncemore-build", pypath::splitext(&pypath::basename(&out)).0))
        });
        let mut res = Make { title_ids: &[], join_format: Default::default(), cx: &cx, rep: &mut self.rep, tries: false }.any(what, &p, &out, fast, keep, cache, &iso_tool, build_dir.as_deref())?;
        if let (Some(req), "iso") = (&req, what) {
            // _check_chapters(res, request, image, rep)
            let image = text_of(&at(&res, "iso"));
            let ints = |v: Vec<i64>| Json::Arr(v.into_iter().map(Json::Int).collect());
            let got = ints(layerbreak::dvd_chapters(&image)?);
            let want = ints(request::expected_chapters(req)?);
            if got != want {
                return oncemore_err(
                    "OncemoreError",
                    format!("{image}: the titles have {} chapters, the request asked for {}", got.repr(), want.repr()),
                    None,
                );
            }
            if let Json::Obj(r) = &mut res {
                json::set(r, "chapters", got.clone());
                json::set(r, "verified", obj(vec![("chapters", got)]));
            }
        }
        if self.flag("try") && !self.flag("no_try") {
            crate::tried::job::after_build(&cx, &mut self.rep, &mut res)?;
        }
        let g = |k: &str| text_of(&at(&res, k));
        let bytes = |k: &str| gib(at(&res, k).f());
        let mut human = match what {
            "avchd_iso" => format!("AVCHD image for a Blu-ray disc written to {} ({}, UDF 2.50)", g("iso"), bytes("iso_bytes")),
            "uhd_iso" => format!("4K Blu-ray image written to {} ({}, UDF 2.50); try one disc in your player before you make more", g("iso"), bytes("iso_bytes")),
            "bluray_iso" => format!("Blu-ray image written to {} ({}, UDF 2.50)", g("iso"), bytes("iso_bytes")),
            "iso" => {
                let mut msg = format!("ISO written to {} ({}, {})", g("iso"), bytes("iso_bytes"), g("iso_tool"));
                let lb = at(&res, "layer_break");
                if lb.truthy() {
                    msg += &format!(
                        "\nLayer break: sector {} (title {}, chapter {}); give it to the burning tool, as `oncemore burn` does",
                        text_of(&at(&lb, "sector")),
                        text_of(&at(&lb, "title")),
                        text_of(&at(&lb, "chapter"))
                    );
                }
                msg
            }
            "avchd" => format!(
                "AVCHD written to {} ({}); copy the folder PRIVATE to the root of an SD card or USB stick",
                g("avchd"),
                bytes("bytes")
            ),
            "bluray" | "uhd" => format!("BDMV written to {} ({})", g("bdmv"), bytes("bytes")),
            _ => format!("VIDEO_TS written to {} ({})", g("video_ts"), bytes("bytes")),
        };
        let tried = at(&res, "tried");
        if tried.truthy() {
            human += &format!("\n{}", crate::tried::report::said(tried.get("line"), "en"));
        }
        self.result(res, human)?;
        Ok(if at(&tried, "faults").f() > 0.0 { 5 } else { 0 })
    }

    pub(super) fn export_mp4(&mut self) -> Result<i32> {
        let fmt = self.str("format");
        let (mut p, _) = self.project_of(fmt.as_deref())?;
        let ids: Vec<String> = self.arg("title").as_arr().map_or(vec![], |v| v.iter().map(Json::to_str).collect());
        let out = self.str("output").unwrap_or_default();
        let (joined, fast, keep) = (self.flag("joined"), self.flag("fast"), self.flag("keep_work"));
        let res = self.cx().export_mp4(&mut self.rep, &mut p, &out, joined, &ids, fast, keep)?;
        let mp4 = text_of(&at(&res, "mp4"));
        let place = if joined { mp4 } else { format!("{} file(s) in {mp4}", list(&res, "files").len()) };
        let human = format!("MP4 written: {place} ({}, chapters included)", gib(at(&res, "bytes").f()));
        self.result(res, human)
    }

    pub(super) fn batch(&mut self) -> Result<i32> {
        let g = |k: &str| self.str(k).unwrap_or_default();
        let (template, sessions, out) = (g("template"), g("sessions"), g("output"));
        let (fast, cache, v313) = (self.flag("fast"), !self.flag("no_cache"), self.v313());
        let path = project::resolve_project_path(&template);
        // (read for the labels' font alone, with the sessions' words)
        let mut words = vec![self.read(&path).unwrap_or(Json::Null)];
        if let Ok((_, rows)) = batch::read_sessions(&sessions) {
            words.extend(rows.into_iter().flatten().map(|(_, v)| Json::Str(v)));
        }
        let disc = words[0].get("disc").cloned().unwrap_or(Json::Null);
        let host = CliHost::new(self.env, &obj(vec![("disc", disc), ("words", Json::Arr(words))]), &path);
        let schema = json::parse(SCHEMA)?;
        let cx = self.cx();
        let looks = Looks(&cx);
        let plan = batch::Plan { schema: &schema, host: &host, inspect: &looks, v313 };
        let build = Batch { cx: &cx, rep: RefCell::new(&mut self.rep) };
        let res = batch::run(&plan, &crate::discimage::Crate, &build, &template, &sessions, &out, fast, cache)?;
        let images = list(&res, "images");
        let lines: Vec<String> = images
            .iter()
            .map(|i| format!("  {}  {}  sha256 {}  verified", text_of(&at(i, "image")), size(at(i, "bytes").f()), text_of(&at(i, "sha256"))))
            .collect();
        let human = format!(
            "{} image(s) written and verified; manifest {}\n{}",
            images.len(),
            text_of(&at(&res, "manifest")),
            lines.join("\n")
        );
        self.result(res, human)
    }

    pub(super) fn queue(&mut self) -> Result<i32> {
        let projects: Vec<String> = self.arg("projects").as_arr().map_or(vec![], |v| v.iter().map(Json::to_str).collect());
        let (kind, fmt) = (self.str("kind").unwrap_or_default(), self.str("format"));
        let (fast, cache) = (self.flag("fast"), !self.flag("no_cache"));
        let schema = json::parse(SCHEMA)?;
        let cx = self.cx();
        // (one host for all of them: the labels' font holds every project's words)
        let words: Vec<Json> =
            projects.iter().map(|p| self.read(&project::resolve_project_path(p)).unwrap_or(Json::Null)).collect();
        let host = CliHost::new(self.env, &Json::Arr(words), "/");
        let l = buildqueue::Loader { schema: &schema, host: &host, v313: self.env.flavor.v313 };
        let home = self.env.home.clone();
        let mut make = Make { title_ids: &[], join_format: Default::default(), cx: &cx, rep: &mut self.rep, tries: false };
        let res = buildqueue::run(&projects, &mut make, &kind, fmt.as_deref(), fast, cache, &l, &home)?;
        let builds = list(&res, "builds");
        let failed = at(&res, "failed").f() as usize;
        let lines: Vec<String> = builds
            .iter()
            .map(|b| {
                let ok = at(b, "ok").truthy();
                format!(
                    "  {}  {}  {}",
                    if ok { "ok    " } else { "FAILED" },
                    text_of(&at(b, "project")),
                    text_of(&at(b, if ok { "output" } else { "error" }))
                )
            })
            .collect();
        let human = format!("{} of {} project(s) built\n{}", builds.len() - failed, builds.len(), lines.join("\n"));
        self.result(res, human)?;
        Ok(if failed > 0 { 1 } else { 0 })
    }

    /// try: a disc is tried (2.0). It ends with 5 when faults were found.
    pub(super) fn try_disc(&mut self) -> Result<i32> {
        use crate::tried::{job, report, run};
        let path = run::disc_path(&self.str("path").unwrap_or_default());
        let expect = match self.str("project").filter(|p| !p.is_empty()) {
            Some(project) => {
                let bluray = !crate::tried::files::Files::open(&path)?.discs().iter().any(|d| d.0 == crate::tried::files::Kind::Dvd);
                let p = self.load(&project, true, Some(if bluray { "bluray" } else { "dvd" }))?;
                let cx = self.cx();
                let text = std::fs::read_to_string(&p.path).ok();
                Some(job::from_project(&cx, &mut self.rep, p, bluray, text)?)
            }
            None => None,
        };
        let cx = self.cx();
        let every = self.flag("every_picture");
        let project = expect.as_ref().map(|e| e.project.base_dir.clone());
        if let Some(out) = self.str("save").filter(|f| !f.is_empty()) {
            writes::output(&out, "file", expect.as_ref().map(|e| &e.project), &[], "report.html")?;
            writes::output_of_disc(&out, &path, "report.html")?;
        }
        let r = job::try_disc(&cx, &mut self.rep, &path, expect, every, None)?;
        if let Some(out) = self.str("save").filter(|f| !f.is_empty()) {
            let folder = job::find(&path, project.as_deref())?.map_or(String::new(), |f| f.1);
            std::fs::write(&out, report::html(&r, &folder, "en")).map_err(|e| pypath::os_error(&e, &out))?;
        }
        let faults = report::faults(&r);
        let human = report::lines(&r, "en");
        self.result(r, human)?;
        Ok(if faults > 0 { 5 } else { 0 })
    }

    pub(super) fn burn(&mut self) -> Result<i32> {
        use std::io::IsTerminal;
        let layer_break = match self.str("layer_break").as_deref() {
            None | Some("none") => Json::Null,
            Some("auto") => s("auto"),
            Some(n) => Json::int_text(&py::int_text(n)?),
        };
        let copies = self.arg("copies").f() as i64;
        let devices: Vec<Option<String>> = match self.arg("device").as_arr() {
            Some(v) if !v.is_empty() => v.iter().map(|d| Some(d.to_str())).collect(),
            _ => vec![None],
        };
        let (test, auto) = (self.flag("test"), self.flag("auto"));
        if test && copies > 1 {
            return oncemore_err("OncemoreError", "a test write is one disc: leave out --copies", None);
        }
        if auto && copies < 2 {
            return oncemore_err("OncemoreError", "--auto burns the copies after the first: give --copies N too", None);
        }
        if copies > 1 && !auto && !std::io::stdin().is_terminal() {
            return oncemore_err(
                "OncemoreError",
                "--copies needs a terminal, to wait while you change the disc",
                Some("Or add --auto: each copy then starts by itself once a blank disc is in."),
            );
        }
        let when = work::parse_at(&self.arg("at"))?;
        let speed = self.arg("speed");
        let mut o = burn::BurnOpts {
            layer_break,
            speed: if speed.truthy() { speed } else { Json::Null },
            test,
            ..Default::default()
        };
        let (mut iso, cx) = (self.str("iso").unwrap_or_default(), self.cx());
        if pyos::isdir(&iso) {
            // (a finished folder: burned from its image; 2.0)
            let disc = crate::reopen::open(&iso)?;
            let out = crate::reopen::whole::beside(&disc);
            let made = crate::reopen::whole::make_image(&crate::discimage::Crate, &disc, &out, None, None, &mut self.rep)?;
            iso = text_of(&at(&made, "iso"));
        } else {
            crate::reopen::whole::may_burn(&iso)?;
        }
        if !self.flag("no_try") {
            use crate::tried::job;
            let anyway = self.flag("burn_anyway").then_some(job::ANYWAY);
            let tried = job::before_burn(&cx, &mut self.rep, &iso, anyway, None)?;
            if tried.truthy() {
                let line = crate::tried::report::said(tried.get("line"), "en");
                self.rep.step(&s("try"), &s(&line), &Json::Null);
            }
        }
        work::wait_until(when.as_ref(), &mut self.rep)?;
        let mut res = Json::Null;
        for n in 1..=copies {
            if n > 1 && auto {
                self.rep.write_err(&format!(
                    "Copy {} of {copies} done. Insert a blank disc: the next copy starts by itself (Ctrl-C to stop).\n",
                    n - 1
                ));
                o.wait_blank = Json::Float(burn::WAIT_BLANK);
            } else if n > 1 {
                self.rep.write_err(&format!(
                    "Copy {} of {copies} done. Insert a blank disc and press Return (q and Return to stop): ",
                    n - 1
                ));
                let mut line = String::new();
                if !matches!(std::io::stdin().read_line(&mut line), Ok(k) if k > 0) {
                    break;
                }
                if matches!(unicode::strip(&line).to_lowercase().as_str(), "q" | "quit") {
                    break;
                }
            }
            let many: Vec<String> = devices.iter().flatten().cloned().collect();
            let mut r = if devices.len() > 1 {
                cx.burn_many(&mut self.rep, &iso, &many, None, &o)?
            } else {
                o.device = devices[0].clone();
                cx.burn(&mut self.rep, &iso, &o)?
            };
            if let Json::Obj(items) = &mut r {
                json::set(items, "copies", Json::Int(n));
            }
            res = r;
        }
        let place = if devices.len() > 1 { format!("the discs in {} writers", devices.len()) } else { "the disc".into() };
        let burned = text_of(&at(&res, "burned"));
        let msg = if at(&res, "test").truthy() {
            format!("Test write of {burned} finished on {place} (the laser off): nothing was written, the disc is still blank")
        } else {
            let c = at(&res, "copies");
            format!(
                "{burned} written to {place}{}{}",
                if c.f() > 1.0 { format!(" ({} copies)", text_of(&c)) } else { String::new() },
                if at(&res, "verified").truthy() { "; the writer read the whole disc back and it matches the image" } else { "" }
            )
        };
        self.result(res, msg)
    }

    pub(super) fn transcode(&mut self) -> Result<i32> {
        let mut p = self.load(&self.str("project").unwrap_or_default(), true, None)?;
        let (cx, fast) = (self.cx(), self.flag("fast"));
        if self.flag("status") {
            let st = cx.flow(&mut self.rep, &mut p, |b, p| b.encode_status(p, fast))?;
            let lines: Vec<String> = match &st {
                Json::Obj(o) => o.iter().map(|(t, ok)| format!("  {}  {t}", if ok.truthy() { "transcoded" } else { "not yet   " })).collect(),
                _ => vec![],
            };
            return self.result(obj(vec![("titles", st)]), lines.join("\n"));
        }
        let ids: Vec<String> = self.arg("title").as_arr().map_or(vec![], |v| v.iter().map(Json::to_str).collect());
        let ids = if ids.is_empty() { None } else { Some(&ids[..]) };
        let res = cx.flow(&mut self.rep, &mut p, |b, p| b.transcode(p, ids, fast))?;
        let titles = match at(&res, "titles") {
            Json::Obj(o) => o,
            _ => vec![],
        };
        let n = titles.iter().filter(|(_, v)| *v == s("transcoded")).count();
        let human = format!("{n} title(s) transcoded, {} already up to date", titles.len() - n);
        self.result(res, human)
    }

    pub(super) fn preview(&mut self) -> Result<i32> {
        // (a menu needs no title's recording: §191)
        let mut p = self.load_slots(&self.str("project").unwrap_or_default())?;
        let png = format!("{}.png", self.str("menu").filter(|m| !m.is_empty()).unwrap_or_else(|| "menu".into()));
        writes::output(&self.str("output").unwrap_or_default(), "file", Some(&p), &[], &png)?;
        let cx = self.cx();
        cx.tools(|t| t.require(&["ffmpeg", "ffprobe"], true, false, "auto"))?;
        let menu_id = self.str("menu").filter(|m| !m.is_empty()).or_else(|| p.menus.first().map(|m| m.id.clone()));
        let Some(m) = menu_id.as_deref().and_then(|m| p.menu(m)).cloned() else {
            let ids: Vec<&str> = p.menus.iter().map(|m| m.id.as_str()).collect();
            let ids = if ids.is_empty() { "none".to_string() } else { ids.join(", ") };
            return oncemore_err(
                "OncemoreError",
                format!("no menu {} (menus: {ids})", menu_id.map_or("None".into(), |m| py::repr_str(&m))),
                None,
            );
        };
        cx.thumbnail_times(&mut p)?;
        let m = p.menu(&m.id).cloned().unwrap_or(m);
        let work = pyos::mkdtemp("oncemore-preview-")?;
        let (out, button) = (self.str("output").unwrap_or_default(), self.str("button"));
        let (state, outline) = (self.str("state").unwrap_or_default(), self.flag("outline"));
        let r = cx.preview(Some(&mut self.rep), &p, &m, &out, button.as_deref().filter(|b| !b.is_empty()), &state, outline, false, &work);
        if self.flag("keep_work") {
            self.rep.info(&Json::Str(format!("work files kept in {work}")));
        } else {
            pyos::rmtree(&work);
        }
        let res = r?;
        let human = format!("Preview of menu '{}' written to {}", m.id, text_of(&at(&res, "path")));
        self.result(res, human)
    }

    /// load_project(path, slots=True)
    fn load_slots(&self, path: &str) -> Result<Box<Project>> {
        let path = project::resolve_project_path(path);
        let data = self.read(&path)?;
        let schema = json::parse(SCHEMA)?;
        let host = CliHost::new(self.env, &data, &path);
        match build::build_project(&data, &path, true, true, None, &schema, &host)? {
            Built::Project(p) => Ok(p),
            Built::Invalid { message, code, issues } => convertmenu::refused(&obj(vec![
                ("error", Json::Str(message)),
                ("code", Json::Str(code)),
                ("params", Json::Obj(vec![])),
                ("issues", Json::Arr(issues)),
            ])),
        }
    }

    pub(super) fn print_files(&mut self) -> Result<i32> {
        let p = self.load_slots(&self.str("project").unwrap_or_default())?;
        let parts = match self.str("only").filter(|o| !o.is_empty()) {
            Some(o) => vec![o],
            None => vec!["jacket".to_string(), "label".to_string()],
        };
        let out = self.str("output").filter(|o| !o.is_empty()).unwrap_or_else(|| pypath::join(&p.base_dir, "exports"));
        let paper = self.str("paper").unwrap_or_else(|| "a4".into());
        let res = self.cx().print_files(&p, &out, &parts, self.str("case").as_deref(), &paper)?;
        let lines: Vec<String> = res.iter().map(|(k, v)| format!("{k}: {v}")).collect();
        let files = Json::Obj(res.into_iter().map(|(k, v)| (k, Json::Str(v))).collect());
        self.result(
            obj(vec![("files", files)]),
            format!("{}\n\nPrint at actual size (100 %), not fit to page.", lines.join("\n")),
        )
    }

    /// `oncemore import-disc` of a Blu-ray or a camera's card (2.0)
    fn import_bluray(&mut self, disc: &crate::reopen::Disc) -> Result<i32> {
        use crate::reopen::titles;
        let why = |t: &Json| {
            let own = list(t, "why").iter().map(|x| text_of(&at(x, "message"))).collect::<Vec<_>>();
            own.into_iter().chain(list(t, "encoded").iter().map(text_of)).collect::<Vec<_>>().join("; ")
        };
        if self.flag("list") {
            let r = titles::look(disc, "bluray")?;
            let mut lines: Vec<String> = list(&r, "titles").iter().map(|t| {
                let v = at(t, "video");
                let audio: Vec<String> = list(t, "audio").iter().map(|a| text_of(&at(a, "name"))).collect();
                let untick = at(t, "untick");
                format!(
                    "{}  {} min  {} chapter(s)  {} {}{}  {}{}{}",
                    wide(&at(t, "number"), 3, true),
                    pad(&py::fixed(at(t, "duration").f() / 60.0, 1), 6, true),
                    pad(&list(t, "chapters").len().to_string(), 3, true),
                    text_of(&at(&v, "name")), text_of(&at(&v, "h")), text_of(&at(&v, "scan")),
                    audio.join(", "),
                    if untick.truthy() { format!("  ({})", text_of(&at(&untick, "message"))) } else { String::new() },
                    if at(t, "as_is").truthy() { String::new() } else { format!("  encoded: {}", why(t)) },
                )
            }).collect();
            lines.extend(list(&r, "notes").iter().map(|x| text_of(&at(x, "message"))));
            return self.result(r, lines.join("\n"));
        }
        let mut folder = pypath::abspath(&self.str("project").unwrap_or_default());
        if folder.ends_with(".json") {
            folder = pypath::dirname(&folder);
        }
        let path = pypath::join(&folder, project::PROJECT_FILENAME);
        let old = if pyos::exists(&path) { self.read(&path)? } else { Json::Obj(vec![]) };
        writes::folder(&folder)?;
        pyos::makedirs(&folder, true)?;
        let mut numbers = self.arg("title");
        if !numbers.truthy() && disc.kind == crate::tried::files::Kind::Dvd {
            // (every title of a DVD, as this command always did)
            numbers = Json::Arr(crate::discread::read_disc(&disc.path)?.iter().map(|t| at(t, "number")).collect());
        }
        let want = titles::wanted(&numbers)?;
        let cx = self.cx();
        let before = titles::files_below(&pypath::join(&folder, "media"));
        let (data, report) = titles::import_all(&cx, disc, &old, &folder, want.as_deref(), self.flag("menus"), &mut self.rep)?;
        // (copying takes minutes: what the project got meanwhile stays; §517)
        let put = writes::change(&path, self.v313(), true, |now| {
            let new = if now == old { data.clone() } else { titles::added_to(&now, &old, &data)? };
            self.build(&new, &path, false, None)?;
            Ok((new, ()))
        });
        if let Err(e) = put {
            titles::take_back(&folder, &before);
            return Err(e);
        }
        let mut lines: Vec<String> = list(&report, "titles").iter().map(|t| {
            let g = |k: &str| text_of(&at(t, k));
            let how = if at(t, "as_is").truthy() { "used as it is".into() } else { format!("encoded: {}", why(t)) };
            format!("title {} -> {} ({}, {} chapter(s)): {how}", g("number"), g("id"), g("source"), g("chapters"))
        }).collect();
        lines.extend(list(&report, "titles").iter().flat_map(|t| list(t, "notes")).map(|x| text_of(&at(&x, "message"))));
        lines.extend(list(&report, "menus").iter().map(|m| {
            let g = |k: &str| text_of(&at(m, k));
            format!("menu {}: {} button(s){}{}", g("id"), g("buttons"), if at(m, "moves").truthy() { ", moving" } else { "" }, if at(m, "sounds").truthy() { ", with sound" } else { "" })
        }));
        lines.extend(list(&report, "notes").iter().map(|x| text_of(&at(x, "message"))));
        let mut res = vec![("project".to_string(), s(&path))];
        if let Json::Obj(items) = report {
            res.extend(items);
        }
        self.result(Json::Obj(res), format!("{}\n\nWritten to {path}", lines.join("\n")))
    }

    /// `oncemore disc-image <folder>` (2.0)
    pub(super) fn disc_image(&mut self) -> Result<i32> {
        use crate::reopen::whole;
        let disc = crate::reopen::open(&self.str("disc").unwrap_or_default())?;
        if self.flag("check") {
            let r = whole::report(&disc)?;
            let mut lines = vec![match at(&r, "fits") {
                Json::Str(d) => format!("{}, {} ({}): fits a {d}", text_of(&at(&r, "name")), text_of(&at(&r, "kind")), whole::gb(at(&r, "bytes").f() as i64)),
                _ => text_of(&at(&r, "name")),
            }];
            lines.extend(list(&r, "bad").iter().chain(&list(&r, "notes")).map(|x| text_of(&at(x, "message"))));
            let whole = at(&r, "complete").truthy();
            self.result(r, lines.join("\n"))?;
            return Ok(if whole { 0 } else { 1 });
        }
        let out = self.str("output").map(|o| pypath::abspath(&o));
        let dir = out.as_deref().map_or_else(|| whole::beside(&disc), pypath::dirname);
        let label = self.str("label");
        let r = whole::make_image(&crate::discimage::Crate, &disc, &dir, out.as_deref(), label.as_deref(), &mut self.rep)?;
        let line = format!("{} ({})", text_of(&at(&r, "iso")), whole::gb(at(&r, "bytes").f() as i64));
        self.result(r, line)
    }

    pub(super) fn import_disc(&mut self) -> Result<i32> {
        let disc = self.str("disc").unwrap_or_default();
        if !crate::contract::as_1_6() {
            match crate::reopen::open(&disc) {
                Ok(d) if d.kind != crate::tried::files::Kind::Dvd || !self.flag("list") => return self.import_bluray(&d),
                Err(e) if matches!(crate::tried::code_of(&e).as_str(), "disc_protected" | "disc_cut_off") => return Err(e),
                _ => {}
            }
        }
        if self.flag("list") {
            let found = crate::discread::read_disc(&disc)?;
            let lines: Vec<String> = found
                .iter()
                .map(|t| {
                    let audio: Vec<String> = list(t, "audio")
                        .iter()
                        .map(|a| if at(a, "codec").truthy() { text_of(&at(a, "codec")) } else { "?".into() })
                        .collect();
                    format!(
                        "{}  {} min  {} chapter(s)  {} {}  {}",
                        wide(&at(t, "number"), 3, true),
                        pad(&py::fixed(at(t, "duration").f() / 60.0, 1), 6, true),
                        pad(&list(t, "chapters").len().to_string(), 3, true),
                        text_of(&at(t, "standard")),
                        text_of(&at(t, "aspect")),
                        audio.join(", ")
                    )
                })
                .collect();
            return self.result(obj(vec![("titles", Json::Arr(found))]), lines.join("\n"));
        }
        let mut folder = pypath::abspath(&self.str("project").unwrap_or_default());
        if folder.ends_with(".json") {
            folder = pypath::dirname(&folder);
        }
        let path = pypath::join(&folder, project::PROJECT_FILENAME);
        let old = if pyos::exists(&path) { self.read(&path)? } else { Json::Obj(vec![]) };
        writes::folder(&folder)?;
        let numbers = self.arg("title");
        let numbers = if numbers.truthy() { numbers } else { Json::Null };
        let mut made = vec![];
        let (data, mut report) = self.cx().import_titles(&disc, &old, &folder, &numbers, true, &mut |_, _| {}, &mut made)?;
        // (copying takes minutes: what the project got meanwhile stays)
        let put = writes::change(&path, self.v313(), true, |now| {
            let new = if now == old { data.clone() } else { crate::discread::added_to(&now, &data, &mut report)? };
            self.build(&new, &path, false, None)?;
            Ok((new, ()))
        });
        if let Err(e) = put {
            crate::discread::take_back(&made);
            return Err(e);
        }
        let mut lines = vec![];
        for t in list(&report, "titles") {
            let how = if at(&t, "encoded").truthy() {
                let e: Vec<String> = list(&t, "encoded").iter().map(text_of).collect();
                format!("encoded: {}", e.join("; "))
            } else {
                "used as it is".into()
            };
            let g = |k: &str| text_of(&at(&t, k));
            lines.push(format!("title {} -> {} ({}, {} chapter(s)): {how}", g("number"), g("id"), g("source"), g("chapters")));
        }
        let mut res = vec![("project".to_string(), s(&path))];
        if let Json::Obj(items) = report {
            for (k, v) in items {
                json::set(&mut res, &k, v);
            }
        }
        self.result(Json::Obj(res), format!("{}\n\nWritten to {path}", lines.join("\n")))
    }

    /// `oncemore chapters <project> --names FILE`
    pub(super) fn chapters_from_silence(&mut self) -> Result<i32> {
        use silencechapters as sc;
        let path = project::resolve_project_path(&self.str("project").unwrap_or_default());
        let data = self.read(&path)?;
        let titles = list(&data, "titles");
        let wanted = self.arg("title");
        let title = if wanted.truthy() { titles.iter().find(|t| t.get("id") == Some(&wanted)) } else { titles.first() };
        let Some(title) = title.cloned() else {
            let message = if wanted.truthy() { format!("no title {} in the project", wanted.repr()) } else { "the project has no title".into() };
            return oncemore_err("OncemoreError", message, Some("Add the recording as a title first."));
        };
        let id = match title.get("id") {
            Some(i) => i.clone(),
            None => return raise("KeyError", "'id'"),
        };
        if !at(&title, "source").truthy() || at(&title, "clips").truthy() || at(&title, "slideshow").truthy() {
            return oncemore_err(
                "OncemoreError",
                format!("title {} is not one video file", id.repr()),
                Some("Chapters from silences need a title made of one recording."),
            );
        }
        let sound = pypath::expanduser(&sc::sound_of(&title)?.to_str(), &self.env.home);
        let video = pypath::normpath(&pypath::join(&pypath::dirname(&path), &sound));
        let names: Vec<Json> = namelist::read(&self.str("names").unwrap_or_default(), None)?.into_iter().map(Json::Str).collect();
        let mut raw = vec![];
        for kv in self.arg("menu_option").as_arr().cloned().unwrap_or_default() {
            let kv = kv.to_str();
            let Some((key, value)) = kv.split_once('=') else {
                return oncemore_err(
                    "OncemoreError",
                    format!("--menu-option {}: give KEY=VALUE", py::repr_str(&kv)),
                    Some("Such as --menu-option playall_label=ALL."),
                );
            };
            json::set(&mut raw, unicode::strip(key), s(value));
        }
        let options = Json::Obj(sc::menu_options(&Json::Obj(raw))?);
        let cx = self.cx();
        let mut fonts = NameFonts::new(&cx, &data, &names, &options);
        sc::check_names(&mut fonts, &data, &names, options.get("heading").and_then(Json::as_str))?;
        let (edge, es, ee) = (self.arg("edge"), self.arg("edge_start"), self.arg("edge_end"));
        let (edge_start, edge_end) = sc::edges(&edge, &es, &ee)?;
        let args = self.args.clone();
        let f = |k: &str| args.get(k).map_or(0.0, Json::f);
        if f("silence") <= 0.0 || f("preroll") < 0.0 || f("marker_length") < 1.0 {
            return oncemore_err(
                "OncemoreError",
                "--silence is more than 0 s, --preroll 0 s or more, --marker-length 1 s or more",
                None,
            );
        }
        let source = text_of(&at(&title, "source"));
        let marker = self.str("marker").filter(|m| !m.is_empty());
        let mut marker_from = None;
        if self.arg("marker_from") != Json::Null {
            let given = self.arg("marker_from");
            match project::parse_time(&given) {
                Ok(t) => marker_from = Some(Json::Float(t)),
                Err(e) if e.kind == "ValueError" => {
                    return oncemore_err(
                        "OncemoreError",
                        format!("--marker-from: {}", e.message),
                        Some("A time such as 12:30 or 0:12:30."),
                    )
                }
                Err(e) => return Err(e),
            }
            let said = format!("Finding the plays of the sound at {} ({} s) in {source}", given.to_str(), py::g_any(f("marker_length")));
            self.rep.step(&s("marker"), &Json::Str(said), &Json::Null);
        } else if let Some(m) = &marker {
            if !pyos::isfile(m) {
                return oncemore_err("OncemoreError", format!("{m}: file not found"), None);
            }
            let said = format!("Finding the plays of {} in {source}", pypath::basename(m));
            self.rep.step(&s("marker"), &Json::Str(said), &Json::Null);
        } else {
            let said = format!("Finding silences of {} s or more in {source}", py::g_any(f("silence")));
            self.rep.step(&s("silences"), &Json::Str(said), &Json::Null);
        }
        let plan = sc::PlanArgs {
            seconds: f("silence"),
            noise: f("noise"),
            preroll: f("preroll"),
            marker,
            match_: f("match"),
            marker_at: self.str("marker_at").unwrap_or_default(),
            marker_from,
            marker_length: self.arg("marker_length"),
            stream: sc::stream_of(&title)?,
            edge_start: Json::Float(edge_start),
            edge_end: Json::Float(edge_end),
            first_at_play: self.flag("first_at_play"),
            ..Default::default()
        };
        let mut result = cx.tools(|t| sc::plan(t, &video, &names, &plan))?;
        let mut lines = vec![];
        for (i, (t, n)) in list(&result, "chapters").iter().zip(list(&result, "names")).enumerate() {
            lines.push(format!("  {:02}  {}  {}", i + 1, sc::clock(t.f())?, text_of(&n)));
        }
        if at(&result, "head").truthy() {
            lines.insert(0, format!("  --  {}  (before the first play: no name, no button)", sc::clock(0.0)?));
        }
        let names_menu = !self.flag("no_menu");
        let (menu_id, comp) = (self.arg("menu_id"), !cx.py311);
        let effects = |fonts: &mut NameFonts, data: &Json, result: &Json| -> Result<Json> {
            let (mut trial, mut after) = (result.clone(), data.clone());
            sc::apply(fonts, &mut after, &id, &mut trial, &menu_id, &Json::Null, &options, names_menu, comp)?;
            Ok(Json::Arr(sc::effects(data, &after, &id, &at(&trial, "menu_id"))?))
        };
        let put = |r: &mut Json, k: &str, v: Json| {
            if let Json::Obj(items) = r {
                json::set(items, k, v);
            }
        };
        let first = effects(&mut fonts, &data, &result)?;
        put(&mut result, "effects", first);
        let write = self.flag("write");
        let mut how = if write {
            let (new, kept) = writes::change(&path, self.v313(), false, |mut data| {
                // (reading the recording takes minutes: into the project as it is now; §517)
                let titles = list(&data, "titles");
                let now = titles.iter().find(|t| t.get("id") == Some(&id));
                if now.is_none_or(|t| ["source", "clips", "slideshow", "audio_tracks"].iter().any(|k| at(t, k) != at(&title, k))) {
                    return crate::errors::oncemore(
                        "OncemoreError",
                        format!("title {} was changed while its recording was read, so nothing was written", id.repr()),
                        vec![("hint", s("Run the command again.")), ("code", s("save_conflict"))],
                    );
                }
                let now = effects(&mut fonts, &data, &result)?;
                put(&mut result, "effects", now);
                let (_, _, was) = self.checked(&data, &path)?;
                sc::apply(&mut fonts, &mut data, &id, &mut result, &menu_id, &Json::Null, &options, names_menu, comp)?;
                let (valid, issues, now) = self.checked(&data, &path)?;
                if !valid {
                    return crate::errors::oncemore(
                        "ProjectError",
                        "not written: the project would not be valid",
                        vec![("issues", issues)],
                    );
                }
                Ok((data, now.into_iter().filter(|w| !was.contains(w)).collect::<Vec<Json>>()))
            })?;
            let mut how = format!("Written to {path}");
            if let Some(k) = kept {
                how += &format!(" (the version before is {}/{k})", crate::gui::api::BACKUP_DIR);
            }
            let mid = at(&result, "menu_id");
            how += &if mid.truthy() { format!("; menu {}.", mid.repr()) } else { "; chapters only, no menu of names.".to_string() };
            if !new.is_empty() {
                for w in &new {
                    how += &format!("\nwarning: {}", text_of(w));
                }
                put(&mut result, "warnings", Json::Arr(new));
            }
            how
        } else {
            "Not written: run again with --write to put these chapters and the menu in the project.".to_string()
        };
        let said: String =
            list(&result, "effects").iter().map(|e| format!("\nnote: {}", text_of(&at(e, "message")))).collect();
        if !said.is_empty() {
            how = format!("{}\n{how}", said.trim_start_matches('\n'));
        }
        let g = py::g_any;
        let ends = if (edge_start, edge_end) == (1.0, 1.0) {
            String::new()
        } else if edge_start == edge_end {
            format!(" (none within {} s of either end)", g(edge_start))
        } else {
            format!(" (none within {} s of the start or {} s of the end)", g(edge_start), g(edge_end))
        };
        let human = format!("{} chapter(s) in {}{ends}:\n{}\n{how}", names.len(), id.repr(), lines.join("\n"));
        put(&mut result, "title", id);
        put(&mut result, "written", Json::Bool(write));
        self.result(result, human)
    }

    /// App.check(data): whether it is valid, its issues, its warnings
    fn checked(&self, data: &Json, path: &str) -> Result<(bool, Json, Vec<Json>)> {
        match self.build(data, path, true, None) {
            Ok(p) => {
                let mut out: Vec<Json> = p.warnings.iter().map(|w| s(w)).collect();
                for n in graph::check(&p, true)?.as_arr().cloned().unwrap_or_default() {
                    if at(&n, "level") == s("warning") {
                        out.push(Json::Str(format!("{}: {}", text_of(&at(&n, "path")), text_of(&at(&n, "message")))));
                    }
                }
                Ok((true, Json::Arr(vec![]), out))
            }
            Err(e) if e.kind == "ProjectError" => {
                let r = taken_apart(&e);
                let issues = r.extra.iter().find(|(k, _)| k == "issues").map(|(_, v)| v.clone()).filter(Json::truthy);
                let whole = || Json::Arr(vec![obj(vec![("path", s("")), ("message", s(&r.message))])]);
                Ok((false, issues.unwrap_or_else(whole), vec![]))
            }
            Err(e) => Err(e),
        }
    }
}

/// main()'s Ctrl-C, and the same for SIGTERM and SIGHUP: every program ended and the run's token cancelled (what is
/// half written is removed on the way out; DECISIONS §188, §498). A second one ends the process at once. The signal
/// that came is given back.
pub(super) fn on_interrupt<T>(f: impl FnOnce() -> T) -> (T, Option<i32>) {
    use std::sync::atomic::{AtomicI32, Ordering};
    static HIT: AtomicI32 = AtomicI32::new(0);
    let start = std::time::Instant::now();
    let token = std::sync::Arc::new(tools::CancelToken::new(false, Box::new(move || start.elapsed().as_secs_f64())));
    crate::children::job(&token);
    crate::children::on_signals(|sig| {
        HIT.store(sig, Ordering::SeqCst);
        crate::children::end_all();
    });
    let r = tools::cancellable(Some(token), f);
    (r, Some(HIT.load(Ordering::SeqCst)).filter(|s| *s != 0))
}
