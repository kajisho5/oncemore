//! oncemore.splitdisc: a DVD that is too full made into two discs (step 5,
//! DECISIONS §406): the cuts in the order they are tried, the two halves
//! of each with their links fixed (a notice menu for what went to the
//! other disc), the first cut that fits, the paths made relative to the
//! new folders, and `split` itself, which reads the project, builds it,
//! asks the build's inspection how long each title is and how full the
//! disc would be, and writes the two projects.
//!
//! The inspection runs ffprobe and the encoder's plan, which are not in
//! the crate: the caller answers it through `Inspect`. An OncemoreError
//! carries its code, params and hint (and a ProjectError its code and
//! issues) as JSON after a NUL in the message; the driver splits them off.

use crate::build::{self, Built, Host};
use crate::errors::{raise, PyErr, Result};
use crate::json::{self, Json};
use crate::labels::py_sum;
use crate::model::Project;
use crate::project::{parse_action, parse_time};
use crate::{py, pypath, unicode};

pub const FULL_CODES: [&str; 3] = ["not_fit", "not_fit_full", "estimate_too_big"];
pub const EPS: f64 = 1e-6;
const NOT_PATHS: [&str; 14] = [
    "id", "name", "label", "text", "action", "override", "end_action", "first_play", "title_key", "remote_menu",
    "return_to", "back", "default_button", "items",
];

fn obj(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// OncemoreError(message, code, params, hint), its extras after a NUL
pub fn oncemore_error(message: String, code: &str, params: Json, hint: Option<&str>) -> PyErr {
    let extra = obj(vec![
        ("code", Json::str(code)),
        ("params", params),
        ("hint", hint.map_or(Json::Null, Json::str)),
    ]);
    PyErr { kind: "OncemoreError".into(), message: format!("{message}\0\0{}", json::dumps(&extra)) }
}

/// ProjectError(message, issues, code, params), its extras after a NUL
pub fn project_error(message: &str, code: &str, issues: Vec<Json>) -> PyErr {
    project_error_with(message, code, Json::Obj(vec![]), issues)
}

pub fn project_error_with(message: &str, code: &str, params: Json, issues: Vec<Json>) -> PyErr {
    let extra = obj(vec![("code", Json::str(code)), ("params", params), ("issues", Json::Arr(issues))]);
    PyErr { kind: "ProjectError".into(), message: format!("{message}\0\0{}", json::dumps(&extra)) }
}

/// (message, code, issues) of a ProjectError made by project_error
pub fn project_error_parts(e: &PyErr) -> (String, String, Vec<Json>) {
    match e.message.split_once("\0\0") {
        Some((m, x)) => {
            let x = json::parse(x).unwrap_or(Json::Null);
            let code = x.get("code").and_then(Json::as_str).unwrap_or("").to_string();
            let issues = x.get("issues").and_then(Json::as_arr).cloned().unwrap_or_default();
            (m.to_string(), code, issues)
        }
        None => (e.message.clone(), String::new(), vec![]),
    }
}

pub fn refuse<T>(reason: &str, message: &str, params: Vec<(&str, Json)>) -> Result<T> {
    Err(oncemore_error(
        format!("cannot split the project into two discs: {message}"),
        &format!("split_{reason}"),
        obj(params),
        Some("Nothing was written; the project is as it was."),
    ))
}

// -- dicts ----------------------------------------------------------------------

fn get_mut<'a>(v: &'a mut Json, key: &str) -> Option<&'a mut Json> {
    match v {
        Json::Obj(items) => items.iter_mut().find(|(k, _)| k == key).map(|(_, x)| x),
        _ => None,
    }
}

fn set(v: &mut Json, key: &str, value: Json) {
    if let Json::Obj(items) = v {
        json::set(items, key, value);
    }
}

fn pop(v: &mut Json, key: &str) {
    if let Json::Obj(items) = v {
        items.retain(|(k, _)| k != key);
    }
}

/// A title divided: the fade in is the first part's, the fade out the last one's (2.0)
fn fades(part: &mut Json, keep: &str) {
    if let Some(f) = get_mut(part, "fade") {
        pop(f, if keep == "in" { "out" } else { "in" });
        if !f.has(keep) {
            pop(part, "fade");
        }
    }
}

fn truthy(v: Option<&Json>) -> bool {
    v.is_some_and(Json::truthy)
}

/// d[key] (KeyError when it is not there)
fn item<'a>(v: &'a Json, key: &str) -> Result<&'a Json> {
    v.get(key).map_or_else(|| raise("KeyError", py::repr_str(key)), Ok)
}

fn text(v: &Json) -> String {
    v.to_str()
}

fn id_of(t: &Json) -> Result<String> {
    item(t, "id").map(text)
}

fn list(v: Option<&Json>) -> Vec<Json> {
    match v {
        Some(Json::Arr(a)) => a.clone(),
        _ => vec![],
    }
}

/// _Half.is_notice: whether a fixed action opens the notice menu, its id
/// exactly (not a menu of one's own whose id starts with it; §408).
fn is_notice(v: &Json, notice_id: &str) -> Result<bool> {
    let Some(s) = v.as_str() else {
        return raise("AttributeError", format!("'{}' object has no attribute 'partition'", v.class()));
    };
    let a = parse_action(s)?;
    let a = a.as_arr().unwrap();
    Ok(a[0].as_str() == Some("menu") && a[1].as_str() == Some(notice_id))
}

/// The titles' lengths by id; seconds[id] raises KeyError.
pub struct Seconds(pub Vec<(String, f64)>);

impl Seconds {
    fn of(&self, id: &str) -> Result<f64> {
        match self.0.iter().find(|(k, _)| k == id) {
            Some((_, v)) => Ok(*v),
            None => raise("KeyError", py::repr_str(id)),
        }
    }
}

// -- the cut --------------------------------------------------------------------

fn items_titles(pl: &Json) -> Vec<String> {
    list(pl.get("items")).iter().map(|it| text(it).split(':').next().unwrap_or("").to_string()).collect()
}

fn trimmable(t: &Json) -> bool {
    let audio = match t.get("audio") {
        Some(a) if a.truthy() => a.clone(),
        _ => Json::Obj(vec![]),
    };
    t.has("source")
        && !["clips", "slideshow", "audio_tracks", "angles", "picture", "buttons"].iter().any(|k| t.has(k))
        && t.get("transcode") != Some(&Json::Bool(false))
        && !truthy(audio.get("passthrough"))
        && audio.get("codec").and_then(Json::as_str) != Some("dts")
}

fn chapter_list(t: &Json) -> Vec<Json> {
    match t.get("chapters") {
        Some(c) if c.truthy() => list(Some(c)),
        _ => vec![Json::Int(0)],
    }
}

fn chapter_time(c: &Json) -> Result<f64> {
    match c {
        Json::Obj(_) => parse_time(item(c, "time")?),
        _ => parse_time(c),
    }
}

fn chapter_times(t: &Json) -> Option<Vec<f64>> {
    let mut out = vec![];
    for c in chapter_list(t) {
        out.push(chapter_time(&c).ok()?);
    }
    out.sort_by(|a, b| a.partial_cmp(b).unwrap());
    Some(out)
}

#[derive(Clone, Debug, PartialEq)]
pub enum Cut {
    /// titles[:k] on the first disc
    Title(usize),
    /// titles[i] cut at the recording time `at`
    Chapter(usize, f64),
}

fn time_in(t: &Json) -> Result<f64> {
    parse_time(t.get("in").unwrap_or(&Json::Int(0)))
}

fn time_sum(values: &[f64], compensated: bool) -> f64 {
    py_sum(values.iter().copied(), compensated)
}

/// cuts(data, seconds): the cuts to try, best first.
pub fn cuts(data: &Json, seconds: &Seconds, compensated: bool) -> Result<Vec<Cut>> {
    let titles = list(Some(item(data, "titles")?));
    let ids: Vec<String> = titles.iter().map(id_of).collect::<Result<_>>()?;
    let lengths: Vec<f64> = ids.iter().map(|i| seconds.of(i)).collect::<Result<_>>()?;
    let total = time_sum(&lengths, compensated);
    let in_lists: Vec<Vec<String>> = list(data.get("playlists")).iter().map(items_titles).collect();
    let meets = |s: &[String], set: &[String]| s.iter().any(|x| set.contains(x));
    let mut by_title: Vec<(f64, usize)> = vec![];
    for k in 1..titles.len() {
        let first = &ids[..k];
        if in_lists.iter().any(|s| meets(s, first) && s.iter().any(|x| !first.contains(x))) {
            continue;
        }
        let start = time_sum(&lengths[..k], compensated);
        let rest = total - start;
        by_title.push((if rest > start { rest } else { start }, k));
    }
    by_title.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap().then(a.1.cmp(&b.1)));
    let listed: Vec<&String> = in_lists.iter().flatten().collect();
    let mut out: Vec<(f64, usize, f64)> = vec![];
    let mut before = 0.0f64;
    for (i, t) in titles.iter().enumerate() {
        let (before_ids, after_ids) = (&ids[..i], &ids[i + 1..]);
        let apart = in_lists.iter().any(|s| meets(s, before_ids) && meets(s, after_ids));
        let times = if trimmable(t) && !listed.contains(&&ids[i]) && !apart { chapter_times(t) } else { None };
        let a = if times.is_some() { time_in(t)? } else { 0.0 };
        let b = match (&times, t.get("out")) {
            (Some(_), Some(o)) if *o != Json::Null => Some(parse_time(o)?),
            _ => None,
        };
        for &at in times.iter().flatten() {
            if at <= a + EPS || b.is_some_and(|b| at >= b - EPS) || at - a >= seconds.of(&ids[i])? {
                continue;
            }
            let left = before + (at - a);
            let rest = total - left;
            out.push((if rest > left { rest } else { left }, i, at));
        }
        before += seconds.of(&ids[i])?;
    }
    out.sort_by(|x, y| {
        x.0.partial_cmp(&y.0).unwrap().then(x.1.cmp(&y.1)).then(x.2.partial_cmp(&y.2).unwrap())
    });
    Ok(by_title.into_iter().map(|(_, k)| Cut::Title(k)).chain(out.into_iter().map(|(_, i, at)| Cut::Chapter(i, at))).collect())
}

// -- a half ---------------------------------------------------------------------

fn chapter_menu_base(t: &Json) -> Result<Option<String>> {
    let Some(spec) = t.get("auto_chapter_menu").filter(|s| s.truthy()) else {
        return Ok(None);
    };
    if let Json::Obj(_) = spec {
        if let Some(id) = spec.get("id").filter(|i| i.truthy()) {
            return Ok(Some(text(id)));
        }
    }
    Ok(Some(format!("chapters_{}", id_of(t)?)))
}

/// {title id: its chapter menus' ids}, in order
pub type Generated = Vec<(String, Vec<String>)>;

struct Half<'a> {
    /// the titles of the whole project
    whole: Vec<Json>,
    side: i64,
    notes: Vec<String>,
    notice_used: bool,
    cut_title: Option<(String, i64)>,
    title_ids: Vec<String>,
    list_ids: Vec<String>,
    user_menus: Vec<String>,
    menu_ids: Vec<String>,
    cut_bases: Vec<(String, String)>,
    notice_id: String,
    texts: &'a Json,
    defaults: &'a Json,
}

fn int_of(v: &Json) -> Result<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        _ => raise("NotPorted", format!("a chapter number of {} is not ported", v.repr())),
    }
}

impl<'a> Half<'a> {
    fn make(
        data: &Json,
        side: i64,
        cut: &Cut,
        generated: &Generated,
        texts: &'a Json,
        defaults: &'a Json,
    ) -> Result<(Half<'a>, Json)> {
        let mut d = data.clone();
        let titles = list(d.get("titles"));
        let mut cut_title = None;
        let keep: Vec<Json> = match cut {
            Cut::Title(k) => {
                if side == 1 {
                    titles[..*k].to_vec()
                } else {
                    titles[*k..].to_vec()
                }
            }
            Cut::Chapter(i, at) => {
                let (i, at) = (*i, *at);
                let t = &titles[i];
                let a = time_in(t)?;
                let times = chapter_times(t).unwrap_or_default();
                let mut k = times.iter().filter(|&&x| a - EPS <= x && x < at - EPS).count() as i64 + 1;
                if !times.iter().any(|&x| (x - a).abs() <= EPS) {
                    k += 1;
                }
                let mut part = t.clone();
                let mut chapters = vec![];
                for c in chapter_list(t) {
                    if (chapter_time(&c)? < at - EPS) == (side == 1) {
                        chapters.push(c);
                    }
                }
                if side == 1 {
                    fades(&mut part, "in");
                    set(&mut part, "out", Json::Float(at));
                    if chapters.is_empty() {
                        chapters = vec![Json::Float(a)];
                    }
                } else {
                    fades(&mut part, "out");
                    set(&mut part, "in", Json::Float(at));
                }
                set(&mut part, "chapters", Json::Arr(chapters));
                cut_title = Some((id_of(t)?, k));
                if side == 1 {
                    let mut v = titles[..i].to_vec();
                    v.push(part);
                    v
                } else {
                    let mut v = vec![part];
                    v.extend_from_slice(&titles[i + 1..]);
                    v
                }
            }
        };
        set(&mut d, "titles", Json::Arr(keep.clone()));
        let title_ids: Vec<String> = keep.iter().map(id_of).collect::<Result<_>>()?;
        let lists: Vec<Json> = list(d.get("playlists"))
            .into_iter()
            .filter(|pl| items_titles(pl).iter().all(|x| title_ids.contains(x)))
            .collect();
        let empty = lists.is_empty();
        set(&mut d, "playlists", Json::Arr(lists));
        if empty {
            pop(&mut d, "playlists");
        }
        let list_ids: Vec<String> = list(d.get("playlists")).iter().map(id_of).collect::<Result<_>>()?;
        let user_menus: Vec<String> = list(d.get("menus")).iter().map(id_of).collect::<Result<_>>()?;
        let mut menu_ids = user_menus.clone();
        let gen = |id: &str| generated.iter().find(|(k, _)| k == id).map(|(_, v)| v.clone());
        for t in &keep {
            let tid = id_of(t)?;
            let is_cut = cut_title.as_ref().is_some_and(|c| c.0 == tid);
            match gen(&tid) {
                Some(g) if !is_cut => menu_ids.extend(g),
                _ => {
                    if let Some(b) = chapter_menu_base(t)? {
                        menu_ids.push(b);
                    }
                }
            }
        }
        let mut cut_bases: Vec<(String, String)> = vec![];
        if let Some((cid, _)) = &cut_title {
            let t = keep.iter().find(|x| id_of(x).ok().as_deref() == Some(cid)).unwrap();
            if let Some(base) = chapter_menu_base(t)? {
                for m in gen(cid).unwrap_or_default().into_iter().chain([base.clone()]) {
                    match cut_bases.iter_mut().find(|(k, _)| *k == m) {
                        Some(e) => e.1 = base.clone(),
                        None => cut_bases.push((m, base.clone())),
                    }
                }
            }
        }
        let mut ids = user_menus.clone();
        ids.extend(generated.iter().flat_map(|(_, g)| g.iter().cloned()));
        let (mut nid, mut n) = ("continued".to_string(), 2);
        while ids.contains(&nid) {
            nid = format!("continued_{n}");
            n += 1;
        }
        let mut h = Half {
            whole: list(data.get("titles")),
            side,
            notes: vec![],
            notice_used: false,
            cut_title,
            title_ids,
            list_ids,
            user_menus,
            menu_ids,
            cut_bases,
            notice_id: nid,
            texts,
            defaults,
        };
        h.links(&mut d)?;
        Ok((h, d))
    }

    fn notice(&mut self) -> Json {
        self.notice_used = true;
        Json::Str(format!("menu:{}", self.notice_id))
    }

    /// The name of the chapter or the title a button opened.
    fn named(&self, action: &str) -> Result<String> {
        let a = parse_action(action)?;
        let a = a.as_arr().unwrap();
        let (kind, target) = (a[0].as_str().unwrap_or(""), a[1].as_str().unwrap_or(""));
        let t = match kind {
            "title" | "chapter" => self.whole.iter().find(|t| t.get("id").and_then(Json::as_str) == Some(target)),
            _ => None,
        };
        let chapter = match (&a[2], kind) {
            (Json::Int(n), "chapter") if *n > 0 => t.and_then(|t| list(t.get("chapters")).get(*n as usize - 1).cloned()),
            _ => None,
        };
        let name = |x: Option<&Json>| x.and_then(|x| x.get("name")).filter(|n| n.truthy()).map(text);
        let chapter = chapter.filter(|c| matches!(c, Json::Obj(_)));
        Ok(name(chapter.as_ref()).or_else(|| name(t)).unwrap_or_else(|| if target.is_empty() { action } else { target }.to_string()))
    }

    fn menu_id(&mut self, mid: &Json) -> Json {
        if *mid == Json::Null {
            return Json::Null;
        }
        let m = text(mid);
        let base = m.split('~').next().unwrap_or("").to_string();
        if let Some((_, b)) = self.cut_bases.iter().find(|(k, _)| *k == m) {
            return Json::Str(b.clone());
        }
        if self.menu_ids.contains(&base) || self.menu_ids.contains(&m) {
            return mid.clone();
        }
        self.notice_used = true;
        Json::Str(self.notice_id.clone())
    }

    /// The action on this disc: as it is, or the notice.
    fn fix(&mut self, action: &Json) -> Result<Json> {
        if !action.truthy() {
            return Ok(action.clone());
        }
        let parsed = parse_action(&text(action))?;
        let p = parsed.as_arr().unwrap();
        let (kind, target, num) = (p[0].as_str().unwrap_or(""), p[1].clone(), &p[2]);
        let target_s = text(&target);
        Ok(match kind {
            "title" => {
                if self.title_ids.contains(&target_s) {
                    action.clone()
                } else {
                    self.notice()
                }
            }
            "chapter" => {
                if !self.title_ids.contains(&target_s) {
                    return Ok(self.notice());
                }
                if let Some((cid, k)) = self.cut_title.clone() {
                    if target_s == cid {
                        let num = int_of(num)?;
                        return Ok(if self.side == 1 {
                            if num < k {
                                action.clone()
                            } else {
                                self.notice()
                            }
                        } else if num >= k {
                            Json::Str(format!("chapter:{target_s}:{}", num - k + 1))
                        } else {
                            self.notice()
                        });
                    }
                }
                action.clone()
            }
            "playlist" => {
                if self.list_ids.contains(&target_s) {
                    action.clone()
                } else {
                    self.notice()
                }
            }
            "menu" => {
                let mid = self.menu_id(&target);
                if mid.as_str() == Some(self.notice_id.as_str()) {
                    return Ok(self.notice());
                }
                if mid != target {
                    return Ok(Json::Str(format!("menu:{}", text(&mid))));
                }
                action.clone()
            }
            _ => action.clone(),
        })
    }

    fn links(&mut self, d: &mut Json) -> Result<()> {
        let notice = self.notice_id.clone();
        let first_title = list(d.get("titles")).first().map(id_of).transpose()?;
        let dd = get_mut(d, "disc").unwrap();
        let first = dd.get("first_play").cloned().unwrap_or(Json::Null);
        let mut fixed = if first.truthy() { self.fix(&first)? } else { Json::Null };
        if fixed.truthy() && is_notice(&fixed, &notice)? {
            fixed = Json::Str(match self.user_menus.first() {
                Some(m) => format!("menu:{m}"),
                None => format!("title:{}", first_title.clone().unwrap_or_default()),
            });
            self.notes.push(format!(
                "disc.first_play: {} is on the other disc; this disc starts with {}",
                text(&first),
                text(&fixed)
            ));
        }
        if fixed.truthy() {
            set(dd, "first_play", fixed);
        }
        if truthy(dd.get("title_key")) {
            let key = self.fix(&dd.get("title_key").unwrap().clone())?;
            if is_notice(&key, &notice)? {
                pop(dd, "title_key");
            } else {
                set(dd, "title_key", key);
            }
        }
        if let Some(lb) = dd.get("layer_break").filter(|v| v.truthy()).cloned() {
            if lb.as_str() != Some("auto") {
                let s = text(&lb);
                let head = s.rsplit_once(':').map_or("", |(h, _)| h).to_string();
                if !self.title_ids.contains(&head) || self.cut_title.is_some() {
                    pop(dd, "layer_break");
                }
            }
        }
        let mut titles = list(d.get("titles"));
        for t in titles.iter_mut() {
            let tid = id_of(t)?;
            if self.side == 1 && self.cut_title.as_ref().is_some_and(|c| c.0 == tid) {
                let n = self.notice();
                set(t, "end_action", n);
            } else if truthy(t.get("end_action")) {
                let v = self.fix(&t.get("end_action").unwrap().clone())?;
                set(t, "end_action", v);
            }
            if truthy(t.get("remote_menu")) {
                let v = self.menu_id(&t.get("remote_menu").unwrap().clone());
                set(t, "remote_menu", v);
            }
            if let Some(Json::Arr(bs)) = get_mut(t, "buttons") {
                let mut bs2 = bs.clone();
                for b in bs2.iter_mut() {
                    let v = self.fix(&item(b, "action")?.clone())?;
                    set(b, "action", v);
                }
                *bs = bs2;
            }
            if let Some(spec) = t.get("auto_chapter_menu").filter(|s| s.truthy()).cloned() {
                let given = matches!(spec, Json::Obj(_)) && spec.has("back");
                let back = if given {
                    spec.get("back").unwrap().clone()
                } else {
                    self.defaults.get("back").cloned().unwrap_or(Json::Null)
                };
                if back.truthy() && (given || self.fix(&back)? != back) {
                    let mut spec = if spec == Json::Bool(true) { Json::Obj(vec![]) } else { spec };
                    if !matches!(spec, Json::Obj(_)) {
                        return raise("TypeError", format!("'{}' object does not support item assignment", spec.class()));
                    }
                    let v = self.fix(&back)?;
                    set(&mut spec, "back", v);
                    set(t, "auto_chapter_menu", spec);
                }
            }
        }
        set(d, "titles", Json::Arr(titles));
        if let Some(Json::Arr(pls)) = get_mut(d, "playlists") {
            let mut v = pls.clone();
            for pl in v.iter_mut() {
                if truthy(pl.get("end_action")) {
                    let x = self.fix(&pl.get("end_action").unwrap().clone())?;
                    set(pl, "end_action", x);
                }
            }
            *pls = v;
        }
        if let Some(Json::Arr(ms)) = get_mut(d, "menus") {
            let mut v = ms.clone();
            for m in v.iter_mut() {
                self.menu_links(m, &notice)?;
            }
            *ms = v;
        }
        Ok(())
    }

    fn menu_links(&mut self, m: &mut Json, notice: &str) -> Result<()> {
        if truthy(m.get("end_action")) {
            let x = self.fix(&m.get("end_action").unwrap().clone())?;
            set(m, "end_action", x);
        }
        if truthy(m.get("return_to")) {
            let x = self.menu_id(&m.get("return_to").unwrap().clone());
            set(m, "return_to", x);
        }
        let mid = m.get("id").cloned().unwrap_or(Json::Null);
        let Some(Json::Arr(bs)) = m.get("buttons").cloned() else {
            return Ok(());
        };
        let mut bs = bs;
        for b in bs.iter_mut() {
            let old = item(b, "action")?.clone();
            let new = self.fix(&old)?;
            set(b, "action", new.clone());
            if new != old && is_notice(&new, notice)? {
                let gone: Vec<&str> =
                    ["thumbnail", "override", "audio", "subtitle"].into_iter().filter(|k| b.has(k)).collect();
                for k in &gone {
                    pop(b, k);
                }
                if gone.contains(&"thumbnail") {
                    self.notes.push(format!(
                        "menu {}, button {}: its picture of {} is left out (that is on the other disc)",
                        mid.repr(),
                        item(b, "id")?.repr(),
                        text(&old)
                    ));
                    // (else nothing would show it; §517)
                    if !["label", "image", "highlight_image"].iter().any(|k| truthy(b.get(k))) {
                        let label = self.named(&text(&old))?;
                        set(b, "label", Json::Str(label));
                    }
                }
            } else if truthy(b.get("override")) {
                let x = self.fix(&b.get("override").unwrap().clone())?;
                set(b, "override", x);
            }
            let has_time = matches!(b.get("thumbnail"), Some(th) if th.truthy() && th.get("time").is_some_and(|t| *t != Json::Null));
            if has_time {
                if let Some((cid, _)) = &self.cut_title {
                    let p = parse_action(&text(item(b, "action")?))?;
                    if p.as_arr().unwrap()[1].as_str() == Some(cid.as_str()) {
                        if let Some(th) = get_mut(b, "thumbnail") {
                            pop(th, "time");
                        }
                    }
                }
            }
        }
        set(m, "buttons", Json::Arr(bs));
        Ok(())
    }

    /// The disc's project: its label numbered, the notice menu added when used.
    fn data(&self, mut d: Json) -> Result<Json> {
        let first_title = list(d.get("titles")).first().map(id_of).transpose()?;
        let dd = get_mut(&mut d, "disc").unwrap();
        let label = match dd.get("label") {
            Some(l) if l.truthy() => text(l),
            _ => "DISC".to_string(),
        };
        let label = unicode::strip(&label).to_string();
        let chars: Vec<char> = label.chars().collect();
        let keep = if label.is_ascii() { 30 } else { 29 };
        let cut: String = chars[..chars.len().min(keep)].iter().collect();
        set(dd, "label", Json::Str(format!("{}_{}", cut.trim_end_matches(unicode::space), self.side)));
        if self.notice_used {
            if self.user_menus.is_empty() && !dd.has("first_play") {
                set(dd, "first_play", Json::Str(format!("title:{}", first_title.unwrap_or_default())));
            }
            let back = match dd.get("first_play") {
                Some(Json::Str(s)) if s.starts_with("menu:") => s.clone(),
                _ => match self.user_menus.first() {
                    Some(m) => format!("menu:{m}"),
                    None => "stop".to_string(),
                },
            };
            let h: i64 = if dd.get("standard").and_then(Json::as_str) == Some("PAL") { 576 } else { 480 };
            let theme = match dd.get("theme") {
                Some(t) if t.truthy() => t.clone(),
                _ => Json::Obj(vec![]),
            };
            let pick = |k: &str| self.texts.get(k).cloned().unwrap_or(Json::Null);
            let mut notice = obj(vec![
                ("id", Json::Str(self.notice_id.clone())),
                ("background_color", theme.get("background_color").cloned().unwrap_or(Json::str("#000000"))),
                (
                    "texts",
                    Json::Arr(vec![obj(vec![
                        ("text", pick(if self.side == 1 { "next" } else { "prev" })),
                        ("x", Json::Int(72)),
                        ("y", Json::Int(py::round_i(h as f64 * 0.38))),
                        ("width", Json::Int(576)),
                        ("align", Json::str("center")),
                        ("size", Json::Int(40)),
                    ])]),
                ),
                (
                    "buttons",
                    Json::Arr(vec![obj(vec![
                        ("id", Json::str("back")),
                        ("label", pick("back")),
                        ("x", Json::Int(320)),
                        ("y", Json::Int(py::round_i(h as f64 * 0.62))),
                        ("action", Json::Str(back.clone())),
                    ])]),
                ),
            ]);
            if back.starts_with("menu:") {
                let p = parse_action(&back)?;
                set(&mut notice, "return_to", p.as_arr().unwrap()[1].clone());
            }
            if !d.has("menus") {
                set(&mut d, "menus", Json::Arr(vec![]));
            }
            match get_mut(&mut d, "menus") {
                Some(Json::Arr(ms)) => ms.push(notice),
                _ => return raise("AttributeError", "'NoneType' object has no attribute 'append'"),
            }
        }
        Ok(d)
    }
}

/// What a half's check says: it fits, it does not, or it refuses (an error).
pub type Fits<'f> = dyn FnMut(&Json, i64) -> Result<bool> + 'f;

/// plan(data, seconds, generated, fits, texts, defaults): (cut, [half 1,
/// half 2], notes) of the first cut that fits.
pub fn plan(
    data: &Json,
    seconds: &Seconds,
    generated: &Generated,
    fits: &mut Fits,
    texts: &Json,
    defaults: &Json,
    compensated: bool,
) -> Result<(Cut, Vec<Json>, Vec<String>)> {
    let mut all = vec![
        ("next".to_string(), Json::str("Continued on Disc 2")),
        ("prev".to_string(), Json::str("Continued from Disc 1")),
        ("back".to_string(), Json::str("Back")),
    ];
    if let Json::Obj(items) = texts {
        for (k, v) in items {
            json::set(&mut all, k, v.clone());
        }
    }
    let texts = Json::Obj(all);
    let defaults = if defaults.truthy() { defaults.clone() } else { Json::Obj(vec![]) };
    let disc = match data.get("disc") {
        Some(d) if d.truthy() => d.clone(),
        _ => Json::Obj(vec![]),
    };
    let fmt = disc.get("format").cloned().unwrap_or(Json::str("dvd"));
    if fmt.as_str() != Some("dvd") {
        return refuse("not_dvd", "splitting is for a DVD project; a Blu-ray holds five times as much", vec![]);
    }
    if truthy(data.get("scripts")) {
        return refuse("scripts", "the project has navigation scripts, which could jump to either disc", vec![]);
    }
    let titles = match data.get("titles") {
        Some(t) if t.truthy() => list(Some(t)),
        _ => vec![],
    };
    for t in &titles {
        if !["source", "clips", "slideshow"].iter().any(|k| t.has(k)) {
            let id = item(t, "id")?.clone();
            return refuse("empty", &format!("title {} has no recording yet", id.repr()), vec![("title", id)]);
        }
    }
    let options = cuts(data, seconds, compensated)?;
    if options.is_empty() {
        return refuse(
            "no_cut",
            "there is no place to cut: one title that cannot be cut at a chapter, or playlists that hold titles from \
             both ends of the disc",
            vec![],
        );
    }
    for cut in options {
        let (h1, d1) = Half::make(data, 1, &cut, generated, &texts, &defaults)?;
        let (h2, d2) = Half::make(data, 2, &cut, generated, &texts, &defaults)?;
        let out = vec![h1.data(d1)?, h2.data(d2)?];
        if fits(&out[0], 1)? && fits(&out[1], 2)? {
            let notes = h1.notes.iter().chain(&h2.notes).cloned().collect();
            return Ok((cut, out, notes));
        }
    }
    refuse("no_fit", "no cut leaves two halves that each fit on the disc", vec![])
}

pub fn cut_json(cut: &Cut) -> Json {
    match cut {
        Cut::Title(k) => Json::Arr(vec![Json::str("title"), Json::Int(*k as i64)]),
        Cut::Chapter(i, at) => Json::Arr(vec![Json::str("chapter"), Json::Int(*i as i64), Json::Float(*at)]),
    }
}

// -- files ----------------------------------------------------------------------

/// rebase(data, paths, old_base, new_base): every path of `paths` made
/// relative to `new_base`.
pub fn rebase(data: &Json, paths: &[String], old_base: &str, new_base: &str) -> Json {
    fn walk(x: &Json, key: Option<&str>, paths: &[String], old: &str, new: &str) -> Json {
        match x {
            Json::Obj(items) => {
                Json::Obj(items.iter().map(|(k, v)| (k.clone(), walk(v, Some(k), paths, old, new))).collect())
            }
            Json::Arr(items) => Json::Arr(items.iter().map(|v| walk(v, key, paths, old, new)).collect()),
            Json::Str(s) if !key.is_some_and(|k| NOT_PATHS.contains(&k)) && paths.contains(s) => {
                Json::Str(pypath::relpath(&pypath::normpath(&pypath::join(old, s)), new))
            }
            _ => x.clone(),
        }
    }
    walk(data, None, paths, old_base, new_base)
}

/// _paths(data, path): the relative paths the project reads, as written.
pub fn paths(data: &Json, path: &str, host: &dyn Host) -> Vec<String> {
    let base = pypath::dirname(&pypath::abspath(path));
    let home = host.home();
    build::recorded_files(data, path, &base, host)
        .into_iter()
        .filter(|p| !p.is_empty() && !pypath::isabs(&pypath::expanduser(p, &home)))
        .collect()
}

/// build.inspect(project, prepare=False[, capacity=inf]): each title's
/// length and the plan ({"total_seconds", "estimated_bytes", "capacity",
/// "video_bps", "warning_codes"}), or a ProjectError (project_error).
pub trait Inspect {
    fn inspect(&self, project: &Project, unlimited: bool) -> Result<(Vec<(String, f64)>, Json)>;
}

fn built(data: &Json, path: &str, schema: &Json, host: &dyn Host) -> Result<std::result::Result<Project, PyErr>> {
    Ok(match build::build_project(data, path, true, false, None, schema, host)? {
        Built::Project(p) => Ok(*p),
        Built::Invalid { message, code, issues } => Err(project_error(&message, &code, issues)),
    })
}

fn is_project_error(e: &PyErr) -> bool {
    e.kind == "ProjectError"
}

fn digits_after(id: &str, base: &str) -> bool {
    match id.strip_prefix(base).and_then(|r| r.strip_prefix('_')) {
        Some(rest) => !rest.is_empty() && rest.chars().all(|c| unicode::decimal(c).is_some()),
        None => false,
    }
}

/// What split needs of the computer and the build.
pub struct Split<'a> {
    pub host: &'a dyn Host,
    pub inspect: &'a dyn Inspect,
    pub schema: &'a Json,
    pub compensated: bool,
    pub v313: bool,
}

/// split(path, into, texts, force): the two projects written; their
/// discs, the cut and the notes.
pub fn split(s: &Split, path: &str, into: Option<&str>, texts: &Json, force: bool) -> Result<Json> {
    split_with_media(s, path, into, texts, force, false)
}

// The GUI serves media only from inside the open project. Make independent
// copies after planning so that failed trial cuts never copy large files.
fn copy_media(data: &Json, path: &str, base: &str, folder: &str, host: &dyn Host) -> Result<()> {
    use std::path::{Component, Path};
    let root = std::fs::canonicalize(base).map_err(|e| pypath::os_error(&e, base))?;
    let mut files = paths(data, path, host);
    files.sort();
    files.dedup();
    for file in files {
        let rel = Path::new(&file);
        let src = root.join(rel).canonicalize().map_err(|e| pypath::os_error(&e, &file))?;
        if !src.starts_with(&root) || !src.is_file()
            || rel.components().any(|c| !matches!(c, Component::Normal(_) | Component::CurDir))
        {
            return refuse("invalid", "media outside the project folder", vec![("detail", Json::Str(file))]);
        }
        let dest = Path::new(folder).join(rel);
        let copy = || -> std::io::Result<()> {
            std::fs::create_dir_all(dest.parent().unwrap())?;
            let mut input = std::fs::File::open(src)?;
            let mut output = std::fs::File::create_new(&dest)?;
            std::io::copy(&mut input, &mut output)?;
            Ok(())
        };
        copy().map_err(|e| pypath::os_error(&e, &file))?;
    }
    Ok(())
}

pub fn split_with_media(s: &Split, path: &str, into: Option<&str>, texts: &Json, force: bool, portable: bool) -> Result<Json> {
    let path = crate::project::resolve_project_path(path);
    let base = pypath::dirname(&pypath::abspath(&path));
    let data = match crate::project::read_json(&path, s.v313)? {
        Ok(d) => d,
        Err(refused) => {
            return Err(project_error_with(
                &text(refused.get("error").unwrap()),
                refused.get("code").and_then(Json::as_str).unwrap_or(""),
                refused.get("params").cloned().unwrap_or(Json::Obj(vec![])),
                vec![],
            ));
        }
    };
    let project = built(&data, &path, s.schema, s.host)??;
    if project.disc.format.as_str() != Some("dvd") {
        return refuse("not_dvd", "splitting is for a DVD project; a Blu-ray holds five times as much", vec![]);
    }
    let (too_full, low) = match s.inspect.inspect(&project, false) {
        Ok((_, whole)) => {
            let low = match whole.get("warning_codes") {
                Some(Json::Obj(items)) => items.iter().any(|(_, c)| {
                    matches!(c.get("code").and_then(Json::as_str), Some("low_rate" | "low_rate_bigger"))
                }),
                _ => false,
            };
            // Below this threshold plan_bitrate gives a warning without a code.
            // The check page offers a split for both kinds of low-rate warning.
            let very_low = whole.get("video_bps").is_some_and(|rate| rate.f() > 0.0 && rate.f() < crate::encode::LOW_QUALITY_BPS as f64);
            (false, low || (very_low && !crate::contract::as_1_6()))
        }
        Err(e) if is_project_error(&e) => {
            let (_, code, _) = project_error_parts(&e);
            if !FULL_CODES.contains(&code.as_str()) {
                return Err(e);
            }
            (true, false)
        }
        Err(e) => return Err(e),
    };
    if !(too_full || low || force) {
        return refuse(
            "fits",
            "it fits on one disc with a good picture as it is (--even-if-fits splits it all the same)",
            vec![],
        );
    }
    let project = built(&data, &path, s.schema, s.host)??;
    let (infos, _) = s.inspect.inspect(&project, true)?;
    let mut secs = vec![];
    for t in &project.titles {
        match infos.iter().find(|(k, _)| *k == t.id) {
            Some((_, v)) => secs.push((t.id.clone(), *v)),
            None => return raise("KeyError", py::repr_str(&t.id)),
        }
    }
    let seconds = Seconds(secs);
    let mut generated: Generated = vec![];
    let mut data = data;
    for t in list(data.get("titles")) {
        if let Some(b) = chapter_menu_base(&t)? {
            let ids = project
                .menus
                .iter()
                .filter(|m| m.generated && (m.id == b || digits_after(&m.id, &b)))
                .map(|m| m.id.clone())
                .collect();
            let tid = id_of(&t)?;
            match generated.iter_mut().find(|(k, _)| *k == tid) {
                Some(e) => e.1 = ids,
                None => generated.push((tid, ids)),
            }
        }
    }
    let Some(first) = project.disc.first_play.clone() else {
        return raise("AttributeError", "'NoneType' object has no attribute 'startswith'");
    };
    let back = if first.starts_with("menu:") {
        Json::Str(first)
    } else {
        project.menus.first().map_or(Json::Null, |m| Json::Str(format!("menu:{}", m.id)))
    };
    let defaults = obj(vec![("back", back)]);
    let ends: Vec<(String, String)> = project.titles.iter().map(|t| (t.id.clone(), t.end_action.clone())).collect();
    let into = pypath::abspath(&match into {
        Some(i) if !i.is_empty() => i.to_string(),
        _ => pypath::dirname(&base),
    });
    let name = pypath::basename(&base);
    let folders: Vec<String> = (1..=2).map(|n| pypath::join(&into, &format!("{name}-disc{n}"))).collect();
    for f in &folders {
        if std::path::Path::new(f).exists() {
            return refuse("exists", &format!("{f} already exists (move or rename it first)"), vec![("folder", Json::Str(f.clone()))]);
        }
    }
    let read = paths(&data, &path, s.host);
    if let Some(Json::Arr(ts)) = get_mut(&mut data, "titles") {
        for t in ts.iter_mut() {
            if !t.has("end_action") {
                let tid = id_of(t)?;
                let e = match ends.iter().find(|(k, _)| *k == tid) {
                    Some((_, e)) => e.clone(),
                    None => return raise("KeyError", py::repr_str(&tid)),
                };
                set(t, "end_action", Json::Str(e));
            }
        }
    }
    let mut checked: Vec<Option<(Json, Json)>> = vec![None, None];
    let filename = crate::project::PROJECT_FILENAME;
    let mut fits = |half: &Json, side: i64| -> Result<bool> {
        let folder = &folders[side as usize - 1];
        let target = pypath::join(folder, filename);
        let half = if portable { half.clone() } else { rebase(half, &read, &base, folder) };
        let checked_plan = match built(&half, if portable { &path } else { &target }, s.schema, s.host)? {
            Ok(p) => s.inspect.inspect(&p, false),
            Err(e) => Err(e),
        };
        match checked_plan {
            Ok((_, plan_)) => {
                checked[side as usize - 1] = Some((half, plan_));
                Ok(true)
            }
            Err(e) if is_project_error(&e) => {
                let (message, code, issues) = project_error_parts(&e);
                if FULL_CODES.contains(&code.as_str()) {
                    return Ok(false);
                }
                let issue = issues.first().cloned().unwrap_or(Json::Obj(vec![]));
                let where_ = if issue.truthy() {
                    let f = |k: &str| issue.get(k).map_or("None".to_string(), text);
                    format!("{}: {}", f("path"), f("message"))
                } else {
                    message
                };
                refuse(
                    "invalid",
                    &format!("disc {side} would not pass the project check ({where_})"),
                    vec![("side", Json::Int(side)), ("detail", Json::Str(where_.clone()))],
                )
            }
            Err(e) => Err(e),
        }
    };
    let (cut, _, notes) = plan(&data, &seconds, &generated, &mut fits, texts, &defaults, s.compensated)?;
    let mut discs = vec![];
    for side in 0..2 {
        let (half, plan_) = checked[side].clone().unwrap();
        let folder = &folders[side];
        let target = pypath::join(folder, filename);
        if portable {
            if let Err(e) = std::fs::create_dir(folder) {
                for prev in &folders[..side] {
                    let _ = std::fs::remove_dir_all(prev);
                }
                return Err(pypath::os_error(&e, folder));
            }
            let result = copy_media(&half, &path, &base, folder, s.host)
                .and_then(|_| crate::writes::put(&target, &half));
            if let Err(e) = result {
                for created in &folders[..=side] {
                    let _ = std::fs::remove_dir_all(created);
                }
                return Err(e);
            }
        } else {
            std::fs::create_dir_all(folder).map_err(|e| pypath::os_error(&e, folder))?;
            crate::writes::put(&target, &half)?;
        }
        let titles = list(half.get("titles"));
        let tids: Vec<String> = titles.iter().map(id_of).collect::<Result<_>>()?;
        let secs = match cut {
            Cut::Title(_) => {
                let v: Vec<f64> = tids.iter().map(|t| seconds.of(t).unwrap_or(0.0)).collect();
                py_sum(v.into_iter(), s.compensated)
            }
            _ => plan_.get("total_seconds").map_or(0.0, Json::f),
        };
        discs.push(obj(vec![
            ("project", Json::Str(target)),
            ("folder", Json::Str(folder.clone())),
            ("label", half.get("disc").and_then(|d| d.get("label")).cloned().unwrap_or(Json::Null)),
            ("titles", Json::Arr(tids.into_iter().map(Json::Str).collect())),
            ("seconds", Json::Float(py::round_to(secs, 3))),
            ("estimated_bytes", plan_.get("estimated_bytes").cloned().unwrap_or(Json::Null)),
            ("capacity_bytes", plan_.get("capacity").cloned().unwrap_or(Json::Null)),
            ("video_bps", plan_.get("video_bps").cloned().unwrap_or(Json::Null)),
        ]));
    }
    let titles = list(data.get("titles"));
    let where_ = match cut {
        Cut::Title(k) => obj(vec![("kind", Json::str("title")), ("after", item(&titles[k - 1], "id")?.clone())]),
        Cut::Chapter(i, at) => obj(vec![
            ("kind", Json::str("chapter")),
            ("title", item(&titles[i], "id")?.clone()),
            ("at", Json::Float(at)),
        ]),
    };
    let label = match data.get("disc").and_then(|d| d.get("label")) {
        Some(l) if l.truthy() => text(l),
        _ => String::new(),
    };
    Ok(obj(vec![
        ("discs", Json::Arr(discs)),
        ("cut", where_),
        ("notes", Json::Arr(notes.into_iter().map(Json::Str).collect())),
        ("was_too_full", Json::Bool(too_full)),
        ("label", Json::Str(build::normalize_label(&label))),
    ]))
}
