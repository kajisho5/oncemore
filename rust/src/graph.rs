//! oncemore.graph: the disc's navigation as a graph (the places a viewer
//! can be, and what moves them between), its columns for the flowchart,
//! and the checks that read it: what a viewer cannot reach, where they get
//! stuck, where playback stops.

use crate::author::playall_next;
use crate::errors::{raise, Result};
use crate::json::{self, Json};
use crate::model::{action, Project};
use crate::py::repr_str;

pub const STOP: &str = "stop";

pub fn node_id(kind: &str, target: Option<&str>) -> String {
    match target {
        Some(t) if !t.is_empty() => format!("{kind}:{t}"),
        _ => kind.to_string(),
    }
}

fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn s(v: &str) -> Json {
    Json::str(v)
}

/// " · ".join of the parts that are there (each a str), or None.
fn joined(parts: &[Option<Json>]) -> Result<Json> {
    let mut out = Vec::new();
    for (i, p) in parts.iter().flatten().filter(|p| p.truthy()).enumerate() {
        match p {
            Json::Str(x) => out.push(x.clone()),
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
    Ok(if out.is_empty() {
        Json::Null
    } else {
        Json::Str(out.join(" · "))
    })
}

/// The node an action leads to, and an edge label for chapter jumps.
fn target(act: &str, p: &Project) -> Result<(Option<String>, Option<Json>)> {
    let a = action(act)?;
    let t = a.target.as_deref();
    Ok(match a.kind.as_str() {
        "resume" => match p.titles.first() {
            Some(t0) => (Some(node_id("title", Some(&t0.id))), Some(s("resume"))),
            None => (None, None),
        },
        "audio" | "subtitle" | "angle" => (None, None),
        "stop" => (Some(STOP.into()), None),
        "playall" => (Some("playall".into()), None),
        "lastmenu" => (Some("lastmenu".into()), None),
        "chapter" => (
            Some(node_id("title", t)),
            Some(Json::Str(format!("ch {}", a.num.to_str()))),
        ),
        "menu" if a.num.truthy() => (Some(node_id("menu", t)), Some(a.num.clone())),
        k => (Some(node_id(k, t)), None),
    })
}

struct G<'a> {
    p: &'a Project,
    nodes: Vec<Json>,
    edges: Vec<Json>,
}

impl G<'_> {
    fn edge(
        &mut self,
        src: &str,
        act: Option<&str>,
        kind: &str,
        label: Option<Json>,
        tr: Option<Json>,
    ) -> Result<()> {
        let Some(act) = act else {
            return raise("AttributeError", "'NoneType' object has no attribute 'partition'");
        };
        if act.starts_with("commands:") {
            let sid = &act[9..];
            if self.p.script(sid).is_some() {
                let note = joined(&[label, Some(Json::Str(format!("script {sid}")))])?;
                let mut seen: Vec<Option<String>> = Vec::new();
                for a in self.p.plays(Some(act)) {
                    if !seen.contains(&a) {
                        seen.push(a);
                    }
                }
                for a in seen {
                    self.edge(src, a.as_deref(), kind, Some(note.clone()), tr.clone())?;
                }
            }
            return Ok(());
        }
        let (dst, extra) = target(act, self.p)?;
        if let Some(dst) = dst {
            let mut e = vec![
                ("from", s(src)),
                ("to", s(&dst)),
                ("kind", s(kind)),
                ("label", joined(&[label, extra])?),
            ];
            if let Some(t) = tr.filter(|t| t.truthy()) {
                let t = t.to_str();
                e.push(("transition", s(t.rsplit('/').next().unwrap_or(""))));
            }
            self.edges.push(obj(e));
        }
        Ok(())
    }
}

fn opt_str(v: &Option<String>) -> Option<&str> {
    v.as_deref()
}

/// graph.build: {"nodes", "edges"} for the flowchart.
pub fn build(p: &Project) -> Result<Json> {
    let mut g = G {
        p,
        nodes: vec![],
        edges: vec![],
    };
    g.nodes.push(obj(vec![
        ("id", s("fp")),
        ("kind", s("first_play")),
        ("label", s("First play")),
    ]));
    g.edge("fp", opt_str(&p.disc.first_play), "first_play", None, None)?;
    if let Some(tk) = p.disc.title_key.as_deref().filter(|t| !t.is_empty()) {
        g.nodes.push(obj(vec![
            ("id", s("title_key")),
            ("kind", s("title_key")),
            ("label", s("Title key")),
        ]));
        g.edge("title_key", Some(tk), "title_key", None, None)?;
    }
    for m in &p.menus {
        let label = match m.page_of.as_deref().filter(|x| !x.is_empty()) {
            Some(of) => format!("{of} · {}/{}", m.page, m.pages),
            None => m.id.clone(),
        };
        let mid = node_id("menu", Some(&m.id));
        g.nodes.push(obj(vec![
            ("id", s(&mid)),
            ("kind", s("menu")),
            ("label", s(&label)),
            ("generated", Json::Bool(m.generated)),
            ("buttons", Json::Int(m.buttons.len() as i64)),
            ("loop", m.loop_.clone()),
        ]));
        for b in &m.buttons {
            let tr = if b.transition_effect.truthy() {
                Some(b.transition_effect.clone())
            } else {
                b.transition.as_deref().map(s)
            };
            g.edge(&mid, Some(&b.action), "button", Some(s(&b.id)), tr)?;
            if let Some(o) = b.override_.as_deref().filter(|o| !o.is_empty()) {
                let a = action(&b.action)?;
                if a.kind == "title" || a.kind == "chapter" {
                    let a2 = action(&b.action)?;
                    g.edge(
                        &node_id("title", a2.target.as_deref()),
                        Some(o),
                        "override",
                        Some(Json::Str(format!("override ({}/{})", m.id, b.id))),
                        None,
                    )?;
                }
            }
        }
        if !matches!(m.loop_, Json::Null) {
            let plural = if json::py_eq(&m.loop_, &Json::Int(1)) {
                ""
            } else {
                "s"
            };
            g.edge(
                &mid,
                Some(&m.end_action),
                "timeout",
                Some(Json::Str(format!("after {} play{plural}", m.loop_.to_str()))),
                None,
            )?;
        }
    }
    let uses_playall = p.uses_playall()?;
    for t in &p.titles {
        let nid = node_id("title", Some(&t.id));
        let label = if t.name.truthy() { t.name.clone() } else { s(&t.id) };
        let number = if t.global_number != 0 {
            t.global_number
        } else {
            t.number
        };
        g.nodes.push(obj(vec![
            ("id", s(&nid)),
            ("kind", s("title")),
            ("label", label),
            ("chapters", Json::Int(t.chapters.len() as i64)),
            ("number", Json::Int(number)),
            // (its angles, the source being the first; DECISIONS §403)
            ("angles", Json::Int(1 + t.angles.len() as i64)),
        ]));
        g.edge(&nid, Some(&t.end_action), "end", None, None)?;
        for b in &t.buttons {
            g.edge(&nid, Some(&b.action), "button", Some(b.id.clone()), None)?;
        }
        if !p.menus.is_empty() {
            let to = match t.remote_menu.as_deref().filter(|x| !x.is_empty()) {
                Some(r) => r.to_string(),
                None => p.menus[0].id.clone(),
            };
            g.edges.push(obj(vec![
                ("from", s(&nid)),
                ("to", s(&node_id("menu", Some(&to)))),
                ("kind", s("menu_key")),
                ("label", s("Menu key")),
            ]));
        }
        let nxt = if uses_playall { playall_next(p, t) } else { None };
        if let Some(n) = nxt {
            g.edges.push(obj(vec![
                ("from", s(&nid)),
                ("to", s(&node_id("title", Some(&n.id)))),
                ("kind", s("playall")),
                ("label", s("play all")),
            ]));
        }
    }
    if uses_playall && !p.titles.is_empty() {
        g.nodes.push(obj(vec![
            ("id", s("playall")),
            ("kind", s("playall")),
            ("label", s("Play all")),
        ]));
        g.edges.push(obj(vec![
            ("from", s("playall")),
            ("to", s(&node_id("title", Some(&p.titles[0].id)))),
            ("kind", s("playall")),
            ("label", Json::Null),
        ]));
    }
    for pl in &p.playlists {
        let nid = node_id("playlist", Some(&pl.id));
        let label = if pl.name.truthy() {
            pl.name.clone()
        } else {
            s(&pl.id)
        };
        g.nodes.push(obj(vec![
            ("id", s(&nid)),
            ("kind", s("playlist")),
            ("label", label),
            ("items", Json::Int(pl.items.len() as i64)),
        ]));
        for (i, it) in pl.items.iter().enumerate() {
            let rng = if it.first == 1 && it.last.is_none() {
                String::new()
            } else {
                let mut r = format!("ch {}", it.first);
                if let Some(l) = it.last.filter(|l| *l != 0 && *l != it.first) {
                    r += &format!("-{l}");
                }
                r
            };
            let label = format!(
                "{}{}",
                i + 1,
                if rng.is_empty() {
                    String::new()
                } else {
                    format!(" · {rng}")
                }
            );
            g.edges.push(obj(vec![
                ("from", s(&nid)),
                ("to", s(&node_id("title", Some(&it.title_id)))),
                ("kind", s("item")),
                ("label", s(&label)),
            ]));
        }
        g.edge(&nid, Some(&pl.end_action), "end", None, None)?;
    }
    let to = |e: &Json| e.get("to").and_then(Json::as_str).unwrap_or("").to_string();
    if g.edges.iter().any(|e| to(e) == STOP) {
        g.nodes.push(obj(vec![
            ("id", s(STOP)),
            ("kind", s("stop")),
            ("label", s("Stop")),
        ]));
    }
    if g.edges.iter().any(|e| to(e) == "lastmenu") {
        g.nodes.push(obj(vec![
            ("id", s("lastmenu")),
            ("kind", s("last_menu")),
            ("label", s("Last menu")),
        ]));
    }
    layout(&mut g.nodes, &g.edges);
    Ok(obj(vec![
        ("nodes", Json::Arr(g.nodes)),
        ("edges", Json::Arr(g.edges)),
    ]))
}

fn field(v: &Json, k: &str) -> String {
    v.get(k).and_then(Json::as_str).unwrap_or("").to_string()
}

fn next_of(edges: &[Json]) -> Vec<(String, Vec<String>)> {
    let mut nxt: Vec<(String, Vec<String>)> = Vec::new();
    for e in edges {
        let (f, t) = (field(e, "from"), field(e, "to"));
        match nxt.iter_mut().find(|(k, _)| *k == f) {
            Some((_, v)) => v.push(t),
            None => nxt.push((f, vec![t])),
        }
    }
    nxt
}

fn layout(nodes: &mut [Json], edges: &[Json]) {
    let nxt = next_of(edges);
    let mut col: Vec<(String, i64)> = vec![("fp".into(), 0)];
    if nodes.iter().any(|n| field(n, "id") == "title_key") {
        col.push(("title_key".into(), 0));
    }
    let mut queue: std::collections::VecDeque<String> = col.iter().map(|(k, _)| k.clone()).collect();
    while let Some(n) = queue.pop_front() {
        let c = col.iter().find(|(k, _)| *k == n).unwrap().1;
        if let Some((_, ms)) = nxt.iter().find(|(k, _)| *k == n) {
            for m in ms {
                if !col.iter().any(|(k, _)| k == m) {
                    col.push((m.clone(), c + 1));
                    queue.push_back(m.clone());
                }
            }
        }
    }
    let last = col.iter().map(|(_, c)| *c).max().unwrap_or(-1) + 1;
    let mut rows: Vec<(i64, i64)> = Vec::new();
    for n in nodes.iter_mut() {
        let id = field(n, "id");
        let c = col
            .iter()
            .find(|(k, _)| *k == id)
            .map(|(_, c)| *c)
            .unwrap_or(last);
        let row = rows.iter().find(|(k, _)| *k == c).map(|(_, r)| *r).unwrap_or(0);
        if let Json::Obj(items) = n {
            json::set(items, "col", Json::Int(c));
            json::set(items, "row", Json::Int(row));
        }
        match rows.iter_mut().find(|(k, _)| *k == c) {
            Some(r) => r.1 = row + 1,
            None => rows.push((c, row + 1)),
        }
    }
}

/// The node ids a viewer can get to from first play and the Title key (sorted).
pub fn reachable(graph: &Json) -> Vec<String> {
    let edges = graph
        .get("edges")
        .and_then(Json::as_arr)
        .cloned()
        .unwrap_or_default();
    let nodes = graph
        .get("nodes")
        .and_then(Json::as_arr)
        .cloned()
        .unwrap_or_default();
    let nxt = next_of(&edges);
    let ids: Vec<String> = nodes.iter().map(|n| field(n, "id")).collect();
    let mut out: Vec<String> = ["fp", "title_key"]
        .iter()
        .filter(|r| ids.iter().any(|i| i == *r))
        .map(|r| r.to_string())
        .collect();
    let mut todo = out.clone();
    while let Some(n) = todo.pop() {
        if let Some((_, ms)) = nxt.iter().find(|(k, _)| *k == n) {
            for m in ms {
                if !out.contains(m) {
                    out.push(m.clone());
                    todo.push(m.clone());
                }
            }
        }
    }
    out.sort();
    out
}

/// graph.check(project, codes): the notes about the navigation.
pub fn check(p: &Project, codes: bool) -> Result<Json> {
    let g = build(p)?;
    let seen = reachable(&g);
    let mut notes = Vec::new();
    let note = |level: &str, path: &str, message: String, code: &str, pk: &str, pv: &str| {
        let mut n = vec![
            ("level", s(level)),
            ("path", s(path)),
            ("message", Json::Str(message)),
        ];
        if codes {
            n.push(("code", s(code)));
            n.push(("params", obj(vec![(pk, s(pv))])));
        }
        obj(n)
    };
    for m in &p.menus {
        let r = repr_str(&m.id);
        let where_ = node_id("menu", Some(&m.id));
        if !seen.contains(&where_) {
            notes.push(note(
                "warning",
                &where_,
                format!("menu {r} cannot be reached from the start of the disc (no button, end action or remote key leads to it)"),
                "nav_menu_unreached",
                "menu",
                &m.id,
            ));
        }
        let mut leaves = 0;
        for b in &m.buttons {
            let k = action(&b.action)?.kind;
            if k != "audio" && k != "subtitle" && k != "angle" {
                leaves += 1;
            }
        }
        let forever = matches!(m.loop_, Json::Null);
        if leaves == 0 && forever {
            notes.push(note(
                "warning",
                &where_,
                format!("menu {r} has no button that leaves it and no time-out: viewers are stuck unless they use the remote's Title key"),
                "nav_menu_stuck",
                "menu",
                &m.id,
            ));
        }
        if forever && m.end_action != "stop" {
            notes.push(note(
                "info",
                &where_,
                format!("menu {r} loops forever, so its end action is never used (set a loop count)"),
                "nav_menu_loops",
                "menu",
                &m.id,
            ));
        }
    }
    for t in &p.titles {
        let r = repr_str(&t.id);
        let where_ = node_id("title", Some(&t.id));
        if !seen.contains(&where_) {
            notes.push(note(
                "warning",
                &where_,
                format!("title {r} cannot be reached: no button, playlist or end action plays it"),
                "nav_title_unreached",
                "title",
                &t.id,
            ));
        }
        if action(&t.end_action)?.kind == "stop" && !p.menus.is_empty() {
            notes.push(note(
                "info",
                &where_,
                format!("playback stops after title {r} (choose a menu to return to it instead)"),
                "nav_stops_after",
                "title",
                &t.id,
            ));
        }
    }
    for pl in &p.playlists {
        let where_ = node_id("playlist", Some(&pl.id));
        if !seen.contains(&where_) {
            notes.push(note(
                "warning",
                &where_,
                format!(
                    "playlist {} is not started by any button, end action or remote key",
                    repr_str(&pl.id)
                ),
                "nav_playlist_unreached",
                "playlist",
                &pl.id,
            ));
        }
    }
    Ok(Json::Arr(notes))
}
