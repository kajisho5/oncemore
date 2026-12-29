//! The try as a step of the app's jobs: after a build, before a burn, or by itself. Every job that burns asks
//! `before_burn`, so that no way to a disc leaves it out.

use super::expect::Expect;
use super::words::{say, Say};
use super::{made, report, run};
use crate::errors::{oncemore, Result};
use crate::json::{self, Json};
use crate::model::Project;
use crate::report::Reporter;
use crate::work::Cx;

/// Whether a fault stops a burn. (False: it is shown, and the burn goes on.)
pub const FAULTS_STOP: bool = true;

/// `accepted` of a burn whose disc could not be tried, and that goes on all the same.
pub const UNTRIED: &str = "untried";

/// `accepted` of a burn that goes on whatever is found (the command line's --burn-anyway).
pub const ANYWAY: &str = "anyway";

fn s(v: &str) -> Json {
    Json::str(v)
}

fn now() -> f64 {
    static START: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    START.get_or_init(std::time::Instant::now).elapsed().as_secs_f64()
}

/// The app's cache folder, for a disc or a project in `base`.
pub fn cache(base: &str) -> String {
    crate::settings::cache_dir(&crate::settings::ProcessEnv, base).unwrap_or_else(|_| crate::pypath::join(base, ".oncemore-cache"))
}

fn cache_root() -> Option<String> {
    crate::settings::cache_folder(&crate::settings::ProcessEnv).as_str().map(str::to_string)
}

/// Reports of discs that belong to no project, where no cache folder was chosen: nothing is left beside a disc.
fn loose() -> String {
    std::env::temp_dir().join("oncemore-reports").to_string_lossy().to_string()
}

/// The folders a report of this disc can be in. `base`: the project that is open.
pub fn homes(path: &str, base: Option<&str>) -> Vec<String> {
    let dir = crate::pypath::dirname(&run::disc_path(path));
    let mut out: Vec<String> = base.map(cache).into_iter().collect();
    // (an image lies beside its project or in the project's output folder)
    out.extend([cache(&dir), cache(&crate::pypath::dirname(&dir))]);
    if let Some(root) = cache_root() {
        let more = std::fs::read_dir(root).into_iter().flatten().flatten().map(|e| e.path().to_string_lossy().to_string());
        out.extend(more);
    }
    out.push(loose());
    out
}

/// The report of a disc, when it was tried and has not changed since; and the folder its pictures are in.
pub fn find(path: &str, base: Option<&str>) -> Result<Option<(Json, String)>> {
    let path = run::disc_path(path);
    let key = run::key_of(&path)?;
    Ok(homes(&path, base).into_iter().find_map(|h| {
        let mut r = run::read(&h, &key)?;
        // (it may have been moved or renamed)
        if let Json::Obj(o) = &mut r {
            json::set(o, "path", s(&path));
        }
        Some((r, run::folder_of(&h, &key)))
    }))
}

/// What should come, from a project that was read; `text`: its file's.
pub fn from_project(cx: &Cx, rep: &mut Reporter, mut p: Box<Project>, bluray: bool, text: Option<String>) -> Result<Expect> {
    let layouts = if bluray { vec![] } else { cx.layouts(&p)? };
    let c = cx.inspect(rep, &mut p, true, if bluray { "bluray" } else { "dvd" })?;
    Ok(Expect { project: *p, layouts, summary: c.summary, made: None, text })
}

/// What should come, from the build this thread has just made.
pub fn from_build(res: &Json) -> Option<Expect> {
    let m = made::take()?;
    let layouts = m.layouts.iter().map(|(id, g)| {
        (id.clone(), g.iter().map(|g| crate::simulate::Geom { id: Json::Str(g.id.clone()), nav: g.nav.clone(), auto: g.auto, action: g.action.clone() }).collect())
    }).collect();
    Some(Expect { project: m.project.clone(), layouts, summary: res.clone(), text: made::text_of(&m.project.path), made: Some(m) })
}

/// The step. `every`: every picture is decoded.
pub fn try_disc(cx: &Cx, rep: &mut Reporter, path: &str, expect: Option<Expect>, every: bool, base: Option<&str>) -> Result<Json> {
    let source = if expect.as_ref().is_some_and(|e| e.made.is_some()) { "build" } else { "project" };
    try_again(cx, rep, path, expect, every, base, source)
}

pub fn try_again(cx: &Cx, rep: &mut Reporter, path: &str, expect: Option<Expect>, every: bool, base: Option<&str>, source: &str) -> Result<Json> {
    crate::burn::whole_if_image(path)?;
    rep.step(&s("try"), &s("Trying the disc"), &Json::Null);
    let cache = match (&expect, base) {
        (Some(e), _) => cache(&e.project.base_dir),
        (None, Some(b)) => cache(b),
        (None, None) if cache_root().is_some() => cache(&crate::pypath::dirname(&run::disc_path(path))),
        _ => loose(),
    };
    let w = run::Want { path, expect, every, cache: &cache, source };
    cx.tools(|t| run::check(t, &w, &mut |f| {
        rep.progress(now(), &s("try"), f, &Json::Null, &Json::Null);
        Ok(())
    }))
}

/// What a job's result carries of a report.
pub fn brief(r: &Json) -> Json {
    let g = |k: &str| r.get(k).cloned().unwrap_or(Json::Null);
    let first = r.get("faults").and_then(Json::as_arr).and_then(|f| f.first()).and_then(|f| f.get("say")).cloned();
    Json::Obj(vec![
        ("report".into(), g("id")), ("path".into(), g("path")), ("faults".into(), Json::Int(report::faults(r))), ("line".into(), g("line")),
        ("first".into(), first.unwrap_or(Json::Null)),
    ])
}

/// What a build made, as the check opens it.
fn output(res: &Json) -> Option<String> {
    ["iso", "video_ts", "bdmv", "avchd"].iter().find_map(|k| res.get(k).and_then(Json::as_str)).map(run::disc_path)
}

/// Whether the project was changed since the disc of this report was built (`folder`: the report's). None: the disc is
/// not this project's.
pub fn changed(r: &Json, folder: &str, project: &str) -> Option<bool> {
    if r.get("project").and_then(Json::as_str) != Some(project) {
        return None;
    }
    let read = |p: &str| std::fs::read_to_string(p).ok().and_then(|t| json::parse(&t).ok());
    Some(read(&format!("{folder}/project.json")) != read(project))
}

fn not_tried(why: &str) -> Say {
    say(format!("The disc could not be tried: {why}"), format!("ディスクを試せませんでした：{why}"))
}

/// After a build: the disc is tried and the result says so (`tried`). It never makes a build fail.
pub fn after_build(cx: &Cx, rep: &mut Reporter, res: &mut Json) -> Result<()> {
    let expect = from_build(res);
    let (Some(path), Json::Obj(o)) = (output(res), &mut *res) else { return Ok(()) };
    let said = match try_disc(cx, rep, &path, expect, false, None) {
        Ok(r) => brief(&r),
        Err(e) if e.kind == "Cancelled" => return Err(e),
        Err(e) => {
            let line = not_tried(&super::words_of(&e));
            Json::Obj(vec![("report".into(), Json::Null), ("path".into(), s(&path)), ("faults".into(), Json::Int(0)), ("line".into(), line.json()), ("first".into(), Json::Null)])
        }
    };
    json::set(o, "tried", said);
    Ok(())
}

/// The step of a build in the app: the disc is tried, and one that would be burned with a fault is not (`disc_faults`).
pub fn in_build(cx: &Cx, rep: &mut Reporter, res: &mut Json, burn: bool, base: &str) -> Result<()> {
    if crate::contract::as_1_6() {
        return Ok(());
    }
    after_build(cx, rep, res)?;
    if burn {
        if let Some(image) = output(res) {
            before_burn(cx, rep, &image, None, Some(base))?;
        }
    }
    Ok(())
}

/// The files of a disc in a drive held against those of the image it was burned from, piece by piece. What was found of
/// the image holds for the disc then.
pub fn try_burned(rep: &mut Reporter, disc: &str, image: &str, base: Option<&str>) -> Result<Json> {
    use super::files::Files;
    use super::streams::{self, Ask, Wrong, PIECE};
    rep.step(&s("try"), &s("Comparing the disc with its image"), &Json::Null);
    let (disc, image) = (run::disc_path(disc), run::disc_path(image));
    let known = find(&image, base)?;
    let sums = |folder: &str| -> Option<Vec<(String, u64, Vec<u64>)>> {
        let v = json::parse(&std::fs::read_to_string(format!("{folder}/files.json")).ok()?).ok()?;
        v.as_arr()?.iter().map(|f| {
            let pieces = f.get("pieces")?.as_arr()?.iter().map(|p| u64::from_str_radix(p.as_str()?, 16).ok()).collect::<Option<_>>()?;
            Some((f.get("name")?.as_str()?.to_string(), f.get("size")?.f() as u64, pieces))
        }).collect()
    };
    fn told(rep: &mut Reporter, from: f64, to: f64) -> impl FnMut(f64) -> Result<()> + '_ {
        move |f| {
            crate::tools::check_cancelled()?;
            rep.progress(now(), &s("try"), from + (to - from) * f, &Json::Null, &Json::Null);
            Ok(())
        }
    }
    let (want, from) = match known.as_ref().and_then(|k| sums(&k.1)) {
        Some(v) => (v, 0.0),
        None => (streams::read(&Files::open(&image)?, &Ask::default(), true, &mut told(rep, 0.0, 0.3))?.sums, 0.3),
    };
    let files = Files::open(&disc)?;
    let Some((kind, _)) = files.discs().first().cloned() else { return run::not_a_disc(&disc) };
    let got = streams::read(&files, &Ask::default(), true, &mut told(rep, from, 1.0))?;
    let mut faults = vec![];
    let mb = |at: u64| format!("{:.1}", at as f64 / 1e6);
    let mut fault = |code: &str, what: Say| faults.push(Json::Obj(vec![("code".into(), s(code)), ("say".into(), what.json()), ("at".into(), Json::Obj(vec![]))]));
    for b in got.bad.iter().filter(|b| b.what == Wrong::Unread) {
        fault("try_unread", say(format!("The disc could not be read at {} MB of {}.", mb(b.at), b.file), format!("ディスクの {} の {} MB 付近を読めませんでした。", b.file, mb(b.at))));
    }
    for (name, size, pieces) in &want {
        let Some(there) = got.sums.iter().find(|g| g.0.eq_ignore_ascii_case(name)) else {
            fault("try_disc_differs", say(format!("The burned disc is not the same as the image: {name} is not on it."), format!("書き込んだディスクがイメージと違います（{name} がありません）。")));
            continue;
        };
        let unread = |k: usize| got.bad.iter().any(|b| b.what == Wrong::Unread && b.file == there.0) && there.2.get(k) == Some(&0);
        let k = pieces.iter().zip(&there.2).enumerate().position(|(k, (a, b))| a != b && !unread(k));
        let k = k.or((there.1 != *size).then(|| pieces.len().min(there.2.len()).saturating_sub(1)));
        if let Some(k) = k {
            let at = mb((k * PIECE) as u64);
            fault("try_disc_differs", say(format!("The burned disc is not the same as the image: {name} from {at} MB on."), format!("書き込んだディスクがイメージと違います（{name} の {at} MB から）。")));
        }
    }
    // the report: the image's own, with what the comparison found on top
    let id = run::key_of(&disc)?;
    let home = base.map_or_else(|| if cache_root().is_some() { cache(&crate::pypath::dirname(&image)) } else { loose() }, cache);
    let folder = run::folder_of(&home, &id);
    crate::pyos::makedirs(&folder, true)?;
    let mut r = known.as_ref().map_or_else(|| report::empty(&disc, kind), |k| k.0.clone());
    if let Some((_, from)) = &known {
        for f in std::fs::read_dir(from).into_iter().flatten().flatten() {
            if f.path().extension().is_some_and(|e| e == "jpg") {
                let _ = std::fs::copy(f.path(), format!("{folder}/{}", f.file_name().to_string_lossy()));
            }
        }
    }
    let own = if known.is_some() { r.get("faults").and_then(Json::as_arr).cloned().unwrap_or_default() } else { vec![] };
    let n = faults.len();
    faults.extend(own);
    let line = if n == 0 {
        say("The disc has the same files as the image.", "ディスクの中身はイメージと同じです。")
    } else {
        say(format!("{} found on the burned disc.", report::count(n, "fault was", "faults were")), format!("書き込んだディスクに問題が {n} 件見つかりました。"))
    };
    if let Json::Obj(o) = &mut r {
        json::set(o, "id", s(&id));
        json::set(o, "path", s(&disc));
        json::set(o, "image", s(&image));
        json::set(o, "same", Json::Bool(n == 0));
        json::set(o, "line", line.json());
        json::set(o, "end", report::end_of(n > 0, true).json());
        if let Some(Json::Obj(c)) = o.iter_mut().find(|(k, _)| k == "counts").map(|(_, v)| v) {
            json::set(c, "faults", Json::Int(faults.len() as i64));
        }
        json::set(o, "faults", Json::Arr(faults));
        if let Some(Json::Arr(u)) = o.iter_mut().find(|(k, _)| k == "unseen").map(|(_, v)| v) {
            let what = say("Not looked at: how the files lie on the disc, and where its second layer begins (the disc was read through the system).",
                           "見ていません：ディスク上のファイルの置き方と 2 層目の始まり（システムを通して読んだため）。");
            u.push(Json::Obj(vec![("code".into(), s("try_not_looked")), ("say".into(), what.json()), ("at".into(), Json::Obj(vec![]))]));
        }
    }
    let p = format!("{folder}/report.json");
    std::fs::write(&p, json::dumps(&r)).map_err(|e| crate::pypath::os_error(&e, &p))?;
    Ok(r)
}

/// The discs in the drives: (folder, its name, "dvd" or "bluray").
pub fn discs() -> Vec<(String, String, &'static str)> {
    let under = |d: &str| {
        let mut v: Vec<String> = std::fs::read_dir(d).into_iter().flatten().flatten().map(|e| e.path().to_string_lossy().to_string()).collect();
        v.sort();
        v
    };
    // (ONCEMORE_VOLUMES: the folder to look in instead, for the tests)
    let places = match std::env::var("ONCEMORE_VOLUMES") {
        Ok(d) => under(&d),
        Err(_) if cfg!(target_os = "macos") => under("/Volumes"),
        Err(_) => {
            let users: Vec<String> = ["/run/media", "/media"].iter().flat_map(|d| under(d)).collect();
            users.iter().flat_map(|u| under(u)).chain(users.clone()).chain(under("/mnt")).collect()
        }
    };
    places.into_iter().filter_map(|p| {
        let has = |n: &str| std::path::Path::new(&p).join(n).is_dir();
        let kind = if has("VIDEO_TS") { "dvd" } else if has("BDMV") { "bluray" } else { return None };
        let name = p.rsplit('/').next().unwrap_or(&p).to_string();
        Some((p, name, kind))
    }).collect()
}

/// Before a burn: the image's report, made now when there is none. A fault stops the burn (`disc_faults`) unless
/// `accepted` names that very report; an image that could not be tried stops it once (`try_failed`).
pub fn before_burn(cx: &Cx, rep: &mut Reporter, image: &str, accepted: Option<&str>, base: Option<&str>) -> Result<Json> {
    if crate::contract::as_1_6() || accepted == Some(UNTRIED) {
        return Ok(Json::Null);
    }
    // (what no disc holds is refused before the time a try takes)
    if crate::pyos::isfile(image) {
        crate::burn::check_whole(image)?;
        crate::burn::check_size(image, crate::burn::image_kind(image)?, None)?;
    }
    // (several writers burning the same image: one tries it, the others wait and use its report)
    static ONE: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _one = loop {
        match ONE.try_lock() {
            Ok(g) => break g,
            Err(std::sync::TryLockError::Poisoned(p)) => break p.into_inner(),
            Err(std::sync::TryLockError::WouldBlock) => {
                crate::tools::check_cancelled()?;
                std::thread::sleep(std::time::Duration::from_millis(100));
            }
        }
    };
    let known = find(image, base).ok().flatten().map(|f| f.0);
    let r = match known.map_or_else(|| try_disc(cx, rep, image, None, false, base), Ok) {
        Ok(r) => r,
        Err(e) if e.kind == "Cancelled" || super::code_of(&e) == "disc_protected" => return Err(e),
        // (another kind of image: there is nothing to try)
        Err(e) if super::code_of(&e) == "not_a_disc" => return Ok(Json::Null),
        Err(_) if accepted == Some(ANYWAY) => return Ok(Json::Null),
        Err(e) => {
            let why = super::words_of(&e);
            return oncemore("OncemoreError", format!("The disc could not be tried: {why}. Nothing was burned."), vec![
                ("code", s("try_failed")), ("params", Json::Obj(vec![("why".into(), s(&why)), ("image".into(), s(image)), ("report".into(), s(UNTRIED))])),
                ("details", Json::Obj(vec![("image".into(), s(image)), ("report".into(), s(UNTRIED))])),
            ]);
        }
    };
    let n = report::faults(&r);
    let id = r.get("id").and_then(Json::as_str).unwrap_or("").to_string();
    if n > 0 && FAULTS_STOP && accepted != Some(&id) && accepted != Some(ANYWAY) {
        let first = r.get("faults").and_then(Json::as_arr).and_then(|f| f.first()).and_then(|f| f.get("say")).cloned().unwrap_or(Json::Null);
        let more = vec![("report".to_string(), s(&id)), ("image".into(), s(image)), ("count".into(), Json::Int(n)), ("first".into(), first.clone())];
        return oncemore("DiscFaultsError", format!("{} found on the disc. Nothing was burned, and the image is kept. The first: {}",
                                                   report::count(n as usize, "fault was", "faults were"), report::said(Some(&first), "en")), vec![
            ("code", s("disc_faults")),
            ("params", Json::Obj(vec![("n".into(), Json::Int(n))])),
            ("details", Json::Obj(more)),
        ]);
    }
    Ok(brief(&r))
}
