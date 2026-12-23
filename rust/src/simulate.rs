//! oncemore.simulate: what a DVD player does with the project, key by key,
//! following the rules of the navigation author.py writes. The state is a
//! JSON object with the keys in Python's order (start() makes them; a key
//! the scripts or the person add comes after), changed in place as the
//! Python dict is, so a key that raises leaves the same half-done state.

use std::cell::RefCell;

use crate::author::{self, button_reg};
use crate::errors::{raise, PyErr, Result};
use crate::json::{self, Json};
use crate::model::{action, Action, Menu, Project, Title};
use crate::navigation;
use crate::navscript::{self, Env, SPRM_NAMES};
use crate::py;
use crate::pyrandom::Random;

pub const KEYS: [&str; 15] = [
    "up", "down", "left", "right", "enter", "menu", "title", "next", "prev", "play", "end", "timeout",
    "seek", "return", "angle",
];

fn sim_error<T>(message: impl Into<String>) -> Result<T> {
    raise("SimError", message)
}

fn none_attr<T>(attr: &str) -> Result<T> {
    raise(
        "AttributeError",
        format!("'NoneType' object has no attribute '{attr}'"),
    )
}

fn index_error<T>() -> Result<T> {
    raise("IndexError", "list index out of range")
}

/// Python's list[i] place for a list of `len` (negative from the end).
fn place(len: usize, i: i64) -> Result<usize> {
    let j = if i < 0 { i + len as i64 } else { i };
    if j < 0 || j >= len as i64 {
        return index_error();
    }
    Ok(j as usize)
}

fn int(v: &Json) -> Result<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        Json::Bool(b) => Ok(*b as i64),
        _ => raise(
            "NotPorted",
            format!("a state value that is not an int: {}", v.repr()),
        ),
    }
}

/// One button as the simulator sees it (MenuBuilder.layout's, or its own column).
#[derive(Clone)]
pub struct Geom {
    pub id: Json,
    pub nav: Json,
    pub auto: bool,
    pub action: String,
}

fn index_of(ids: &[Json], v: &Json) -> Result<i64> {
    match ids.iter().position(|x| json::py_eq(x, v)) {
        Some(k) => Ok(k as i64),
        None => raise("ValueError", format!("{} is not in list", v.repr())),
    }
}

pub struct Simulator<'a> {
    pub p: &'a Project,
    states: Vec<(i64, usize, usize)>,
    rng: RefCell<Random>,
    py311: bool,
    /// {menu id: buttons} from MenuBuilder.layout (§430); later ids win, as a dict
    pub layouts: Vec<(String, Vec<Geom>)>,
    /// (the parity harness's guard: play_chapter calls on one key, at most)
    pub chapter_budget: RefCell<i64>,
    /// (tried: the place, from 1, of the number a random draw gives; None draws)
    pub next_random: std::cell::Cell<Option<i64>>,
}

pub type S = Vec<(String, Json)>;

/// A copy of v with every object's keys sorted (json.dumps' sort_keys).
fn sorted_keys(v: &Json) -> Json {
    match v {
        Json::Obj(items) => {
            let mut items: Vec<(String, Json)> =
                items.iter().map(|(k, x)| (k.clone(), sorted_keys(x))).collect();
            items.sort_by(|a, b| a.0.cmp(&b.0));
            Json::Obj(items)
        }
        Json::Arr(xs) => Json::Arr(xs.iter().map(sorted_keys).collect()),
        other => other.clone(),
    }
}

fn get<'b>(s: &'b S, k: &str) -> &'b Json {
    static NULL: Json = Json::Null;
    s.iter().find(|(x, _)| x == k).map(|(_, v)| v).unwrap_or(&NULL)
}

fn set(s: &mut S, k: &str, v: Json) {
    json::set(s, k, v);
}

/// Simulator.angle(s, t): the angle register when title `t` has that
/// many angles, else its first.
pub fn angle_of(s: &S, t: &Title) -> i64 {
    let a = match s.iter().find(|(k, _)| k == "angle") {
        Some((_, v)) => v.clone(),
        None => Json::Int(1),
    };
    let a = match a {
        Json::Int(i) => i,
        Json::Bool(b) => b as i64,
        _ => return 1,
    };
    if 1 <= a && a <= 1 + t.angles.len() as i64 {
        a
    } else {
        1
    }
}

fn note(s: &mut S, text: String) {
    if let Some((_, Json::Arr(log))) = s.iter_mut().find(|(k, _)| k == "log") {
        log.push(Json::Str(text));
    }
}

impl<'a> Simulator<'a> {
    pub fn new(p: &'a Project, seed: i64, py311: bool) -> Simulator<'a> {
        Simulator {
            p,
            states: if p.playlists.is_empty() {
                vec![]
            } else {
                author::playlist_states(p)
            },
            rng: RefCell::new(Random::new(seed)),
            py311,
            layouts: vec![],
            chapter_budget: RefCell::new(i64::MAX),
            next_random: std::cell::Cell::new(None),
        }
    }

    fn menu(&self, mid: &Json) -> Result<&'a Menu> {
        match mid.as_str().and_then(|m| self.p.menu(m)) {
            Some(m) => Ok(m),
            None => sim_error(format!("no menu {}", mid.repr())),
        }
    }

    pub fn buttons(&self, m: &Menu) -> Vec<Geom> {
        if let Some((_, g)) = self.layouts.iter().rev().find(|(id, _)| *id == m.id) {
            return g.clone();
        }
        let rects: Vec<[f64; 4]> = (0..m.buttons.len())
            .map(|k| [0.0, 40.0 * k as f64, 100.0, 40.0 * k as f64 + 30.0])
            .collect();
        let input: Vec<(Json, navigation::Rect, Json)> = m
            .buttons
            .iter()
            .zip(&rects)
            .map(|(b, r)| (Json::str(&b.id), *r, Json::Obj(b.nav.clone())))
            .collect();
        let nav = navigation::compute(&input);
        m.buttons
            .iter()
            .map(|b| Geom {
                id: Json::str(&b.id),
                nav: nav.get(&b.id).cloned().unwrap_or(Json::Null),
                auto: b.auto_activate,
                action: b.action.clone(),
            })
            .collect()
    }

    fn root(&self) -> Result<&'a Menu> {
        match self.p.menus.first() {
            Some(m) => Ok(m),
            None => none_attr("id"),
        }
    }

    fn pick(geoms: &[Geom], arg: &str) -> Result<i64> {
        let ids: Vec<Json> = geoms.iter().map(|g| g.id.clone()).collect();
        if let Some(k) = ids.iter().position(|x| *x == Json::str(arg)) {
            return Ok(k as i64 + 1);
        }
        // (isdecimal, not isdigit: "²" is a digit int() does not read; §401)
        if !arg.is_empty() && arg.chars().all(|c| crate::unicode::decimal(c).is_some()) {
            let n = py::int_of(arg)?;
            if let Json::Int(n) = n {
                if 1 <= n && n <= ids.len() as i64 {
                    return Ok(n);
                }
            }
        }
        let mut names = Vec::new();
        for (i, x) in ids.iter().enumerate() {
            match x {
                Json::Str(s) => names.push(s.clone()),
                other => {
                    return raise(
                        "TypeError",
                        format!(
                            "sequence item {i}: expected str instance, {} found",
                            other.class()
                        ),
                    )
                }
            }
        }
        let list = if names.is_empty() {
            "none".to_string()
        } else {
            names.join(", ")
        };
        sim_error(format!("select:{arg}: no such button here ({list})"))
    }

    pub fn start(&self) -> Result<S> {
        let mut s: S = vec![
            ("domain".into(), Json::str("stopped")),
            ("menu".into(), Json::Null),
            ("button".into(), Json::Int(1)),
            ("title".into(), Json::Null),
            ("chapter".into(), Json::Int(0)),
            ("audio".into(), Json::Int(1)),
            ("subtitle".into(), Json::Int(0)),
            ("angle".into(), Json::Int(1)),
            ("playall".into(), Json::Int(0)),
            ("playlist".into(), Json::Int(0)),
            ("item_end".into(), Json::Int(0)),
            ("menu_key".into(), Json::Null),
            ("remember".into(), Json::Obj(vec![])),
            ("loops".into(), Json::Int(0)),
            ("resume".into(), Json::Null),
            ("override".into(), Json::Null),
            ("last_menu".into(), Json::Null),
            ("time".into(), Json::Float(0.0)),
            ("vars".into(), Json::Obj(vec![])),
            ("log".into(), Json::Arr(vec![])),
        ];
        self.start_into(&mut s)?;
        Ok(s)
    }

    /// start()'s work on its state (kept by the caller when it raises).
    pub fn start_into(&self, s: &mut S) -> Result<()> {
        if let Some(sub) = author::default_subtitle(self.p) {
            set(s, "subtitle", Json::Int(sub as i64 + 1));
        }
        if let Some(aud) = author::default_audio(self.p) {
            set(s, "audio", Json::Int(aud as i64 + 1));
        }
        let fp = match &self.p.disc.first_play {
            Some(f) => f.clone(),
            None => return none_attr("partition"),
        };
        let a = action(&fp)?;
        note(s, format!("first play: {fp}"));
        match a.kind.as_str() {
            "menu" => self.via_root(s, &tgt(&a), &a.num),
            "playlist" => self.playlist_start(s, &tgt(&a)),
            "playall" => {
                set(s, "playall", Json::Int(1));
                let first = self.first_title()?;
                self.play(s, &Json::str(&first.id), 1)
            }
            _ => self.play(s, &tgt(&a), 1),
        }
    }

    fn first_title(&self) -> Result<&'a Title> {
        match self.p.titles.first() {
            Some(t) => Ok(t),
            None => index_error(),
        }
    }

    pub fn enter_menu(&self, s: &mut S, mid: &Json, button: &Json) -> Result<()> {
        let m = self.menu(mid)?;
        set(s, "domain", Json::str("menu"));
        set(s, "menu", Json::str(&m.id));
        set(s, "title", Json::Null);
        set(s, "chapter", Json::Int(0));
        set(s, "loops", Json::Int(0));
        set(s, "last_menu", Json::str(&m.id));
        let n = m.buttons.len() as i64;
        let ids: Vec<Json> = m.buttons.iter().map(|b| Json::str(&b.id)).collect();
        let default = if m.default_button.truthy() {
            index_of(&ids, &m.default_button)? + 1
        } else {
            1
        };
        if button_reg(m).is_some() {
            let remembered = get(s, "remember").get(&m.id).cloned().unwrap_or(Json::Null);
            set(
                s,
                "button",
                if remembered.truthy() {
                    remembered
                } else {
                    Json::Int(default)
                },
            );
        } else if m.default_button.truthy() || self.p.entry_buttons()?.iter().any(|(k, _)| *k == m.id) {
            set(s, "button", Json::Int(default));
        } else if author::first_button_on_entry(self.p, m)? {
            set(s, "button", Json::Int(1));
        } else {
            let b = int(get(s, "button"))?;
            if !(1 <= b && b <= n) {
                set(s, "button", Json::Int(1));
            }
        }
        if button.truthy() {
            set(s, "button", Json::Int(index_of(&ids, button)? + 1));
        }
        note(s, format!("menu {}", m.id));
        Ok(())
    }

    fn via_root(&self, s: &mut S, mid: &Json, button: &Json) -> Result<()> {
        set(s, "menu_key", Json::Null);
        self.enter_menu(s, mid, button)
    }

    pub fn play(&self, s: &mut S, tid: &Json, chapter: i64) -> Result<()> {
        let t = match tid.as_str().and_then(|x| self.p.title(x)) {
            Some(t) => t,
            None => return sim_error(format!("no title {}", tid.repr())),
        };
        let time = if chapter <= t.chapters.len() as i64 {
            t.chapters[place(t.chapters.len(), chapter - 1)?]
        } else {
            0.0
        };
        set(s, "domain", Json::str("title"));
        set(s, "menu", Json::Null);
        set(s, "title", Json::str(&t.id));
        set(s, "chapter", Json::Int(chapter));
        set(s, "loops", Json::Int(0));
        set(s, "time", Json::Float(time));
        if self.p.uses_remote_menu() {
            let key = match t.remote_menu.as_deref().filter(|m| !m.is_empty()) {
                Some(m) => m.to_string(),
                None => self.root()?.id.clone(),
            };
            set(s, "menu_key", Json::Str(key));
        }
        if !t.buttons.is_empty() {
            set(s, "button", Json::Int(1));
        }
        note(s, format!("title {} chapter {chapter}", t.id));
        Ok(())
    }

    fn play_num(&self, s: &mut S, tid: &Json, num: &Json) -> Result<()> {
        self.play(s, tid, int(num)?)
    }

    fn stop(&self, s: &mut S) {
        set(s, "domain", Json::str("stopped"));
        set(s, "menu", Json::Null);
        set(s, "title", Json::Null);
        set(s, "chapter", Json::Int(0));
        note(s, "stop".into());
    }

    fn single(&self, s: &mut S) -> Result<()> {
        set(s, "override", Json::Null);
        if self.p.uses_playall()? {
            set(s, "playall", Json::Int(0));
        }
        if self.p.uses_playlists() {
            set(s, "playlist", Json::Int(0));
            set(s, "item_end", Json::Int(0));
        }
        Ok(())
    }

    fn playlist_start(&self, s: &mut S, pid: &Json) -> Result<()> {
        let st = match self
            .states
            .iter()
            .find(|x| Json::str(&self.p.playlists[x.1].id) == *pid)
        {
            Some(x) => *x,
            None => return raise("StopIteration", ""),
        };
        let item = &self.p.playlists[st.1].items[st.2];
        set(s, "override", Json::Null);
        if self.p.uses_playall()? {
            set(s, "playall", Json::Int(0));
        }
        set(s, "playlist", Json::Int(st.0));
        set(s, "item_end", Json::Int(item.last.unwrap_or(0)));
        self.play(s, &Json::str(&item.title_id), item.first)
    }

    fn script(&self, s: &mut S, sid: &Json, play: &dyn Fn(&mut S, &str) -> Result<()>) -> Result<()> {
        note(s, format!("script {}", sid.to_str()));
        if !s.iter().any(|(k, _)| k == "vars") {
            s.push(("vars".into(), Json::Obj(vec![])));
        }
        let stmts = match sid.as_str().and_then(|x| self.p.script(x)) {
            Some(st) => st,
            None => return crate::errors::key_error(sid),
        };
        let mut env = SimEnv {
            sim: self,
            s,
            sid: sid.to_str(),
            play,
        };
        match navscript::run(stmts, &mut env) {
            Ok(_) => Ok(()),
            Err(e) if e.kind == "ScriptError" => sim_error(format!("script {}: {}", sid.to_str(), e.message)),
            Err(e) => Err(e),
        }
    }

    pub fn menu_command(&self, s: &mut S, act: &str) -> Result<()> {
        let a = action(act)?;
        match a.kind.as_str() {
            "commands" => self.script(s, &tgt(&a), &|s, x| self.menu_command(s, x)),
            "menu" => self.enter_menu(s, &tgt(&a), &a.num),
            "playlist" => self.playlist_start(s, &tgt(&a)),
            "playall" => {
                if self.p.uses_playlists() {
                    set(s, "playlist", Json::Int(0));
                    set(s, "item_end", Json::Int(0));
                }
                set(s, "playall", Json::Int(1));
                set(s, "override", Json::Null);
                let first = self.first_title()?;
                self.play(s, &Json::str(&first.id), 1)
            }
            "title" => {
                self.single(s)?;
                self.play(s, &tgt(&a), 1)
            }
            "resume" => {
                let r = get(s, "resume").clone();
                if r.truthy() {
                    let g = |k: &str| r.get(k).cloned().unwrap_or(Json::Null);
                    set(s, "domain", Json::str("title"));
                    set(s, "menu", Json::Null);
                    set(s, "title", g("title"));
                    set(s, "chapter", g("chapter"));
                    set(s, "button", g("button"));
                    set(s, "loops", Json::Int(0));
                    set(s, "time", if g("time").truthy() { g("time") } else { Json::Float(0.0) });
                    note(
                        s,
                        format!(
                            "resume title {} chapter {}",
                            g("title").to_str(),
                            g("chapter").to_str()
                        ),
                    );
                    Ok(())
                } else {
                    self.single(s)?;
                    let first = self.first_title()?;
                    self.play(s, &Json::str(&first.id), 1)
                }
            }
            "chapter" => {
                self.single(s)?;
                self.play_num(s, &tgt(&a), &a.num)
            }
            "audio" => {
                set(s, "audio", a.num.clone());
                note(s, format!("audio {}", a.num.to_str()));
                Ok(())
            }
            "subtitle" => {
                set(s, "subtitle", a.num.clone());
                note(s, format!("subtitle {}", off(&a.num)));
                Ok(())
            }
            "angle" => {
                set(s, "angle", a.num.clone());
                note(s, format!("angle {}", a.num.to_str()));
                Ok(())
            }
            _ => {
                self.stop(s);
                Ok(())
            }
        }
    }

    pub fn end_command(&self, s: &mut S, act: &str) -> Result<()> {
        let a = action(act)?;
        match a.kind.as_str() {
            "commands" => self.script(s, &tgt(&a), &|s, x| self.end_command(s, x)),
            "audio" => {
                set(s, "audio", a.num.clone());
                note(s, format!("audio {}", a.num.to_str()));
                Ok(())
            }
            "subtitle" => {
                set(s, "subtitle", a.num.clone());
                note(s, format!("subtitle {}", off(&a.num)));
                Ok(())
            }
            "angle" => {
                set(s, "angle", a.num.clone());
                note(s, format!("angle {}", a.num.to_str()));
                Ok(())
            }
            "menu" => self.via_root(s, &tgt(&a), &a.num),
            "lastmenu" => {
                let key = if self.p.uses_remote_menu() {
                    get(s, "menu_key").clone()
                } else {
                    Json::Null
                };
                let last = get(s, "last_menu").clone();
                let target = if last.truthy() {
                    last
                } else if key.truthy() {
                    key
                } else {
                    Json::str(&self.root()?.id)
                };
                self.via_root(s, &target, &Json::Null)
            }
            "title" => self.play(s, &tgt(&a), 1),
            "chapter" => self.play_num(s, &tgt(&a), &a.num),
            "playlist" => self.playlist_start(s, &tgt(&a)),
            "playall" => {
                set(s, "playall", Json::Int(1));
                let first = self.first_title()?;
                self.play(s, &Json::str(&first.id), 1)
            }
            _ => {
                self.stop(s);
                Ok(())
            }
        }
    }

    fn post(&self, s: &mut S) -> Result<()> {
        let tid = get(s, "title").clone();
        let t = tid.as_str().and_then(|x| self.p.title(x));
        set(s, "resume", Json::Null);
        let ov = get(s, "override").clone();
        if ov.truthy() {
            set(s, "override", Json::Null);
            let act = ov.to_str();
            note(s, format!("override: {act}"));
            return self.end_command(s, &act);
        }
        for &(state, k, i) in &self.states {
            let pl = &self.p.playlists[k];
            let it = &pl.items[i];
            let t = match t {
                Some(t) => t,
                None => return none_attr("id"),
            };
            if it.title_id != t.id || !json::py_eq(get(s, "playlist"), &Json::Int(state)) {
                continue;
            }
            if i + 1 < pl.items.len() {
                let nxt = &pl.items[i + 1];
                set(s, "playlist", Json::Int(state + 1));
                set(s, "item_end", Json::Int(nxt.last.unwrap_or(0)));
                return self.play(s, &Json::str(&nxt.title_id), nxt.first);
            }
            set(s, "playlist", Json::Int(0));
            set(s, "item_end", Json::Int(0));
            return self.end_command(s, &pl.end_action);
        }
        let t = match t {
            Some(t) => t,
            None => {
                if self.p.uses_playall()? {
                    return raise("ValueError", "None is not in list");
                }
                return none_attr("end_action");
            }
        };
        if self.p.uses_playall()? {
            match author::playall_next(self.p, t) {
                None => set(s, "playall", Json::Int(0)),
                Some(n) => {
                    if json::py_eq(get(s, "playall"), &Json::Int(1)) {
                        return self.play(s, &Json::str(&n.id), 1);
                    }
                }
            }
        }
        self.end_command(s, &t.end_action)
    }

    fn title_key(&self, s: &mut S) -> Result<()> {
        if self.p.uses_remote_menu() {
            set(s, "menu_key", Json::Null);
        }
        let a = match self.p.disc.title_key.as_deref().filter(|t| !t.is_empty()) {
            Some(tk) => action(tk)?,
            None => Action {
                kind: "menu".into(),
                target: Some(self.root()?.id.clone()),
                num: Json::Null,
            },
        };
        match a.kind.as_str() {
            "playlist" => self.playlist_start(s, &tgt(&a)),
            "title" | "playall" => {
                set(s, "override", Json::Null);
                if self.p.uses_playlists() {
                    set(s, "playlist", Json::Int(0));
                    set(s, "item_end", Json::Int(0));
                }
                if self.p.uses_playall()? {
                    set(s, "playall", Json::Int((a.kind == "playall") as i64));
                }
                let target = if a.kind == "playall" {
                    Json::str(&self.first_title()?.id)
                } else {
                    tgt(&a)
                };
                self.play(s, &target, 1)
            }
            _ => self.via_root(s, &tgt(&a), &a.num),
        }
    }

    fn here_prohibit(&self, s: &S) -> Result<Vec<String>> {
        if *get(s, "domain") == Json::str("title") {
            match get(s, "title").as_str().and_then(|x| self.p.title(x)) {
                Some(t) => Ok(t.prohibit.clone()),
                None => none_attr("prohibit"),
            }
        } else {
            Ok(self.menu(get(s, "menu"))?.prohibit.clone())
        }
    }

    /// Apply one remote key to the state (changed in place).
    pub fn press(&self, s: &mut S, key: &str) -> Result<()> {
        set(s, "log", Json::Arr(vec![]));
        let mut key = key.to_string();
        let mut sarg = String::new();
        // (the key "seek" alone leaves `arg` unset: Python raises UnboundLocalError)
        let mut farg: Option<f64> = None;
        let mut narg = Json::Null;
        if let Some(rest) = key.strip_prefix("select:") {
            sarg = rest.to_string();
            key = "select".into();
        } else if key == "seek" {
            // (a seek says where to: without it there is nothing to do; §401)
            return sim_error("seek: say where, as seek:<seconds into the title> (seek:90)");
        } else if let Some(rest) = key.strip_prefix("seek:") {
            let v = match py::float_of(rest) {
                Ok(v) => Some(v),
                Err(e) if e.kind == "ValueError" => None,
                Err(e) => return Err(e),
            };
            // (nan and inf read as numbers, but are no place in a title; §401)
            match v {
                Some(v) if v.is_finite() => farg = Some(v),
                _ => return sim_error(format!("{key}: seconds into the title")),
            }
            key = "seek".into();
        } else if (!key.is_empty() && key.chars().all(crate::unicode::digit)) || key.starts_with("number:") {
            let last = key.rsplit(':').next().unwrap_or("").to_string();
            match py::int_of(&last) {
                Ok(v) => narg = v,
                Err(e) if e.kind == "ValueError" => return sim_error(format!("{key}: a button number")),
                Err(e) => return Err(e),
            }
            key = "number".into();
        } else if !KEYS.contains(&key.as_str()) {
            return sim_error(format!("unknown key {}", py::repr_str(&key)));
        }
        let domain = get(s, "domain").clone();
        if domain == Json::str("stopped") {
            return Ok(());
        }
        let k = key.as_str();
        let here_prohibit = if domain == Json::str("title") {
            None
        } else {
            Some(self.here_prohibit(s))
        };
        if ["menu", "title", "next", "prev"].contains(&k) {
            let pro = match here_prohibit {
                Some(p) => p?,
                None => self.here_prohibit(s)?,
            };
            if pro.iter().any(|x| x == k) {
                note(s, format!("{k} not allowed here"));
                return Ok(());
            }
        } else if let Some(Err(e)) = here_prohibit {
            // (the menu is looked up first, as `here` is)
            return Err(e);
        }
        if domain == Json::str("title") && (k == "menu" || k == "title") && !self.p.menus.is_empty() {
            let r = Json::Obj(vec![
                ("title".into(), get(s, "title").clone()),
                ("chapter".into(), get(s, "chapter").clone()),
                ("button".into(), get(s, "button").clone()),
                ("time".into(), get(s, "time").clone()),
            ]);
            set(s, "resume", r);
        }
        if k == "title" {
            if !self.p.menus.is_empty() {
                self.title_key(s)?;
            }
            return Ok(());
        }
        if domain == Json::str("menu") {
            let m = self.menu(get(s, "menu"))?;
            let geoms = self.buttons(m);
            let ids: Vec<Json> = geoms.iter().map(|g| g.id.clone()).collect();
            if navigation::DIRECTIONS.contains(&k) && !geoms.is_empty() {
                let cur = &geoms[place(geoms.len(), int(get(s, "button"))? - 1)?];
                let to = cur.nav.get(k).cloned().unwrap_or(Json::Null);
                let b = index_of(&ids, &to)? + 1;
                set(s, "button", Json::Int(b));
                if geoms[place(geoms.len(), b - 1)?].auto && b != index_of(&ids, &cur.id)? + 1 {
                    self.activate(s, m, &geoms)?;
                }
            } else if k == "select" {
                let b = Self::pick(&geoms, &sarg)?;
                set(s, "button", Json::Int(b));
            } else if k == "number" {
                let off = int(&m.button_offset)?;
                match &narg {
                    Json::Int(a)
                        if a.checked_sub(off)
                            .is_some_and(|n| 1 <= n && n <= geoms.len() as i64) =>
                    {
                        set(s, "button", Json::Int(a - off));
                        self.activate(s, m, &geoms)?;
                    }
                    _ => note(s, format!("no button {} here", narg.to_str())),
                }
            } else if k == "enter" && !geoms.is_empty() {
                self.activate(s, m, &geoms)?;
            } else if k == "timeout" && !matches!(m.loop_, Json::Null) {
                note(s, format!("menu {} timed out", m.id));
                self.menu_command(s, &m.end_action)?;
            } else if k == "menu" {
                let root = Json::str(&self.root()?.id);
                self.via_root(s, &root, &Json::Null)?;
            } else if k == "return" {
                if m.return_to.truthy() {
                    note(s, format!("return to menu {}", m.return_to.to_str()));
                    self.enter_menu(s, &m.return_to, &Json::Null)?;
                } else {
                    note(s, "return does nothing here".into());
                }
            } else if k == "angle" {
                note(s, "no angles here".into()); // (a menu has one angle)
            }
            return Ok(());
        }
        // the title domain
        let t = match get(s, "title").as_str().and_then(|x| self.p.title(x)) {
            Some(t) => t,
            None => return none_attr("chapters"),
        };
        let n = t.chapters.len() as i64;
        let time = get(s, "time").f();
        let shown = self.title_buttons(t, time);
        let dirs = navigation::DIRECTIONS.contains(&k);
        if (dirs || k == "select" || k == "number" || k == "enter") && shown.is_empty() {
            return Ok(());
        }
        if dirs {
            let ids: Vec<Json> = shown.iter().map(|g| g.id.clone()).collect();
            let b = int(get(s, "button"))?;
            let cur = &shown[place(shown.len(), b.min(shown.len() as i64) - 1)?];
            let to = cur.nav.get(k).cloned().unwrap_or(Json::Null);
            set(s, "button", Json::Int(index_of(&ids, &to)? + 1));
        } else if k == "select" {
            let b = Self::pick(&shown, &sarg)?;
            set(s, "button", Json::Int(b));
        } else if k == "number" {
            match &narg {
                Json::Int(a) if 1 <= *a && *a <= shown.len() as i64 => {
                    set(s, "button", Json::Int(*a));
                    self.title_button(s, &shown)?;
                }
                _ => note(s, format!("no button {} here", narg.to_str())),
            }
        } else if k == "enter" {
            self.title_button(s, &shown)?;
        } else if k == "seek" {
            let Some(farg) = farg else {
                return raise(
                    "UnboundLocalError",
                    "cannot access local variable 'arg' where it is not associated with a value",
                );
            };
            let t2 = if farg > 0.0 { farg } else { 0.0 };
            set(s, "time", Json::Float(t2));
            let mut best: Option<i64> = None;
            for (i, c) in t.chapters.iter().enumerate() {
                if *c <= t2 {
                    best = Some(best.map_or(i as i64 + 1, |b| b.max(i as i64 + 1)));
                }
            }
            match best {
                Some(b) => set(s, "chapter", Json::Int(b)),
                None => {
                    return raise(
                        "ValueError",
                        if self.py311 {
                            "max() arg is an empty sequence"
                        } else {
                            "max() iterable argument is empty"
                        },
                    )
                }
            }
            note(s, format!("at {} s, chapter {}", py::fixed(t2, 1), best.unwrap()));
        } else if k == "menu" && !self.p.menus.is_empty() {
            let target = if self.p.uses_remote_menu() {
                get(s, "menu_key").clone()
            } else {
                Json::Null
            };
            let target = if target.truthy() {
                target
            } else {
                Json::str(&self.root()?.id)
            };
            self.via_root(s, &target, &Json::Null)?;
        } else if k == "next" {
            let c = int(get(s, "chapter"))?;
            if c < n {
                set(s, "chapter", Json::Int(c + 1));
                set(s, "time", Json::Float(t.chapters[place(t.chapters.len(), c)?]));
                note(s, format!("chapter {}", c + 1));
            } else {
                self.post(s)?;
            }
        } else if k == "prev" {
            let c = (int(get(s, "chapter"))? - 1).max(1);
            set(s, "chapter", Json::Int(c));
            set(
                s,
                "time",
                Json::Float(t.chapters[place(t.chapters.len(), c - 1)?]),
            );
            note(s, format!("chapter {c}"));
        } else if k == "angle" {
            let n = 1 + t.angles.len() as i64;
            if n == 1 {
                note(s, "no angles here".into());
            } else {
                let a = angle_of(s, t) % n + 1;
                set(s, "angle", Json::Int(a));
                note(s, format!("angle {a} of {n}"));
            }
        } else if k == "play" {
            self.play_chapter(s, t)?;
        } else if k == "end" {
            self.play_to_end(s, t)?;
        }
        Ok(())
    }

    /// The End key: play on until another title or a menu is reached. A
    /// title whose end leads back to itself would play on for ever on a
    /// player: the first time it starts again from where it started before,
    /// with every register the same, End stops there and says so (§401).
    fn play_to_end(&self, s: &mut S, t: &Title) -> Result<()> {
        let here = get(s, "title").clone();
        let mut seen: std::collections::HashSet<String> = std::collections::HashSet::new();
        let at_here = |s: &S| *get(s, "domain") == Json::str("title") && json::py_eq(get(s, "title"), &here);
        while at_here(s) {
            if self.play_chapter(s, t)? && at_here(s) {
                // (json.dumps of the state less its log, keys sorted)
                let now = json::dumps(&sorted_keys(&Json::Obj(
                    s.iter().filter(|(k, _)| k != "log").cloned().collect(),
                )));
                if !seen.insert(now) {
                    let chapter = get(s, "chapter").to_str();
                    note(
                        s,
                        format!(
                            "title {} plays again from chapter {chapter}, as it did before: its end \
                             leads back to it, so a player plays it again and again",
                            here.to_str()
                        ),
                    );
                    return Ok(());
                }
            }
        }
        Ok(())
    }

    pub fn title_buttons(&self, t: &Title, time: f64) -> Vec<Geom> {
        let shown: Vec<_> = t
            .buttons
            .iter()
            .filter(|b| b.start <= time && b.end.map_or(true, |e| time < e))
            .collect();
        let rect =
            |b: &crate::model::TitleButton| [b.x.f(), b.y.f(), b.x.f() + b.width.f(), b.y.f() + b.height.f()];
        // (rects is a dict by id: a repeated id has the last button's)
        let rect_of = |id: &Json| rect(shown.iter().rev().find(|b| json::py_eq(&b.id, id)).unwrap());
        let input: Vec<(Json, navigation::Rect, Json)> = shown
            .iter()
            .map(|b| (b.id.clone(), rect_of(&b.id), Json::Null))
            .collect();
        let nav = navigation::compute(&input);
        shown
            .iter()
            .map(|b| Geom {
                id: b.id.clone(),
                nav: nav.get(&b.id.to_str()).cloned().unwrap_or(Json::Null),
                auto: false,
                action: b.action.clone(),
            })
            .collect()
    }

    fn title_button(&self, s: &mut S, shown: &[Geom]) -> Result<()> {
        let b = int(get(s, "button"))?;
        let g = &shown[place(shown.len(), b.min(shown.len() as i64) - 1)?];
        note(s, format!("button {} -> {}", g.id.to_str(), g.action));
        self.title_action(s, &g.action)
    }

    fn title_action(&self, s: &mut S, act: &str) -> Result<()> {
        let a = action(act)?;
        match a.kind.as_str() {
            "commands" => self.script(s, &tgt(&a), &|s, x| self.title_action(s, x)),
            "audio" => {
                set(s, "audio", a.num.clone());
                note(s, format!("audio {}", a.num.to_str()));
                Ok(())
            }
            "subtitle" => {
                set(s, "subtitle", a.num.clone());
                note(s, format!("subtitle {}", off(&a.num)));
                Ok(())
            }
            "angle" => {
                set(s, "angle", a.num.clone());
                note(s, format!("angle {}", a.num.to_str()));
                Ok(())
            }
            "title" | "chapter" => {
                self.single(s)?;
                if a.kind == "chapter" {
                    self.play_num(s, &tgt(&a), &a.num)
                } else {
                    self.play(s, &tgt(&a), 1)
                }
            }
            "playall" => {
                if self.p.uses_playlists() {
                    set(s, "playlist", Json::Int(0));
                    set(s, "item_end", Json::Int(0));
                }
                set(s, "override", Json::Null);
                set(s, "playall", Json::Int(1));
                let first = self.first_title()?;
                self.play(s, &Json::str(&first.id), 1)
            }
            _ => {
                if (a.kind == "menu" || a.kind == "lastmenu") && !self.p.menus.is_empty() {
                    let r = Json::Obj(vec![
                        ("title".into(), get(s, "title").clone()),
                        ("chapter".into(), get(s, "chapter").clone()),
                        ("button".into(), get(s, "button").clone()),
                        ("time".into(), get(s, "time").clone()),
                    ]);
                    set(s, "resume", r);
                }
                self.end_command(s, act)
            }
        }
    }

    /// Play to the end of the current chapter: true when that ended the
    /// title (its end, the playlist's next item, ... followed).
    pub(crate) fn play_chapter(&self, s: &mut S, t: &Title) -> Result<bool> {
        {
            let mut budget = self.chapter_budget.borrow_mut();
            *budget -= 1;
            if *budget < 0 {
                return raise(
                    "RuntimeError",
                    "the simulator does not stop (more than 10000 chapters on one key)",
                );
            }
        }
        let k = int(get(s, "chapter"))?;
        if author::item_end_chapters(self.p, &t.id).contains(&k)
            && json::py_eq(get(s, "item_end"), &Json::Int(k))
        {
            self.post(s)?;
            Ok(true)
        } else if k >= t.chapters.len() as i64 {
            self.post(s)?;
            Ok(true)
        } else {
            set(s, "chapter", Json::Int(k + 1));
            set(s, "time", Json::Float(t.chapters[place(t.chapters.len(), k)?]));
            note(s, format!("chapter {}", k + 1));
            Ok(false)
        }
    }

    fn activate(&self, s: &mut S, m: &Menu, geoms: &[Geom]) -> Result<()> {
        let b = int(get(s, "button"))?;
        let g = &geoms[place(geoms.len(), b - 1)?];
        note(s, format!("button {} -> {}", g.id.to_str(), g.action));
        if button_reg(m).is_some() && !["audio", "subtitle", "angle"].contains(&action(&g.action)?.kind.as_str()) {
            let cur = get(s, "button").clone();
            if let Some((_, Json::Obj(rem))) = s.iter_mut().find(|(k, _)| k == "remember") {
                json::set(rem, &m.id, cur);
            }
        }
        let btn = m.buttons.iter().find(|x| Json::str(&x.id) == g.id);
        if let Some(b) = btn {
            let tr = b.transition.as_deref().is_some_and(|t| !t.is_empty());
            if tr || b.transition_effect.truthy() {
                let name = if b.transition_effect.truthy() {
                    b.transition_effect.to_str()
                } else {
                    let t = b.transition.clone().unwrap_or_default();
                    t.rsplit('/').next().unwrap_or("").to_string()
                };
                note(s, format!("transition {name}"));
            }
            if b.audio.truthy() {
                set(s, "audio", b.audio.clone());
            }
            if !matches!(b.subtitle, Json::Null) {
                set(s, "subtitle", b.subtitle.clone());
            }
        }
        self.menu_command(s, &g.action)?;
        if let Some(b) = btn {
            if let Some(o) = b.override_.as_deref().filter(|o| !o.is_empty()) {
                if ["title", "chapter"].contains(&action(&g.action)?.kind.as_str()) {
                    set(s, "override", Json::str(o));
                }
            }
        }
        Ok(())
    }

    /// What a viewer sees: (domain, menu id / title number, button / chapter).
    pub fn view(&self, s: &S) -> Result<Json> {
        let d = get(s, "domain");
        if *d == Json::str("menu") {
            return Ok(Json::Arr(vec![
                Json::str("menu"),
                get(s, "menu").clone(),
                get(s, "button").clone(),
            ]));
        }
        if *d == Json::str("title") {
            let t = match get(s, "title").as_str().and_then(|x| self.p.title(x)) {
                Some(t) => t,
                None => return none_attr("global_number"),
            };
            return Ok(Json::Arr(vec![
                Json::str("title"),
                Json::Int(t.global_number),
                get(s, "chapter").clone(),
            ]));
        }
        Ok(Json::Arr(vec![Json::str("stopped"), Json::Null, Json::Null]))
    }
}

fn tgt(a: &Action) -> Json {
    a.target.as_deref().map(Json::str).unwrap_or(Json::Null)
}

fn off(num: &Json) -> String {
    if num.truthy() {
        num.to_str()
    } else {
        "off".into()
    }
}

const PLAYER_DEFAULTS: [(i64, i64); 4] = [(16, 0xFFFF), (17, 0), (18, 0xFFFF), (19, 0)];

/// The script's world: the player's registers as the disc keeps them.
struct SimEnv<'s, 'a> {
    sim: &'s Simulator<'a>,
    s: &'s mut S,
    sid: String,
    play: &'s dyn Fn(&mut S, &str) -> Result<()>,
}

impl SimEnv<'_, '_> {
    fn reg(&self, name: &str) -> Result<i64> {
        let s = &*self.s;
        Ok(match name {
            "audio" => int(get(s, "audio"))? - 1,
            "subtitle" => {
                let v = get(s, "subtitle");
                if v.truthy() {
                    64 + int(v)? - 1
                } else {
                    0
                }
            }
            "button" => int(get(s, "button"))? * 1024,
            _ => match s.iter().find(|(k, _)| k == "angle") {
                Some((_, v)) => int(v)?,
                None => 1,
            },
        })
    }
}

impl Env for SimEnv<'_, '_> {
    fn var(&self, name: &str) -> Option<i64> {
        match get(self.s, "vars").get(name) {
            Some(Json::Int(v)) => Some(*v),
            _ => None,
        }
    }
    fn set_var(&mut self, name: &str, value: i64) {
        if let Some((_, Json::Obj(vars))) = self.s.iter_mut().find(|(k, _)| k == "vars") {
            json::set(vars, name, Json::Int(value));
        }
    }
    fn get(&mut self, name: &str) -> Result<i64> {
        self.reg(name)
    }
    fn set(&mut self, name: &str, v: i64) -> Result<()> {
        match name {
            "audio" => set(self.s, "audio", Json::Int(v + 1)),
            "subtitle" => set(
                self.s,
                "subtitle",
                Json::Int(if v & 64 != 0 { (v & 63) + 1 } else { 0 }),
            ),
            "button" => set(self.s, "button", Json::Int(v.div_euclid(1024))),
            _ => set(self.s, "angle", Json::Int(v)),
        }
        note(self.s, format!("{name} = {v}"));
        Ok(())
    }
    fn play(&mut self, act: &str) -> Result<()> {
        (self.play)(self.s, act)
    }
    fn param(&mut self, n: i64) -> Option<Result<i64>> {
        Some((|| {
            if [1, 2, 3, 8].contains(&n) {
                return self.reg(match n {
                    1 => "audio",
                    2 => "subtitle",
                    3 => "angle",
                    _ => "button",
                });
            }
            let player = get(self.s, "player");
            if player.truthy() {
                if let Some(v) = player.get(&n.to_string()) {
                    return match v {
                        Json::Int(i) => Ok(*i),
                        Json::Bool(b) => Ok(*b as i64),
                        Json::Float(x) => match py::float_to_int(*x)? {
                            Json::Int(i) => Ok(i),
                            _ => raise("NotPorted", "a player value past 64 bits"),
                        },
                        Json::Str(t) => match py::int_of(t)? {
                            Json::Int(i) => Ok(i),
                            _ => raise("NotPorted", "a player value past 64 bits"),
                        },
                        other => raise(
                            "TypeError",
                            format!(
                                "int() argument must be a string, a bytes-like object or a real number, not '{}'",
                                other.class()
                            ),
                        ),
                    };
                }
            }
            if let Some((_, v)) = PLAYER_DEFAULTS.iter().find(|(k, _)| *k == n) {
                return Ok(*v);
            }
            sim_error(format!(
                "script {}: s{n} ({}) is the player's own; the simulator does not know it (set it in the state's player)",
                self.sid, SPRM_NAMES[n as usize]
            ))
        })())
    }
    fn randint(&mut self, a: i64, b: i64) -> i64 {
        if let Some(k) = self.sim.next_random.get() {
            return (a + k - 1).clamp(a, b.max(a));
        }
        self.sim.rng.borrow_mut().randint(a, b)
    }
}

pub fn raised(e: &PyErr) -> Json {
    Json::Obj(vec![
        ("raise".into(), Json::str(&e.kind)),
        ("message".into(), Json::str(&e.message)),
    ])
}
