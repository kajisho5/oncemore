//! What leads nowhere on a disc, and what nothing leads to, joined at once (DECISIONS §569). Here is the plan, which a
//! person sees before anything is changed, and what is done of it. A link that leads somewhere is never changed.

use std::collections::{HashMap, HashSet};

use crate::errors::Result;
use crate::json::{self, Json};
use crate::menu::{El, MenuBuilder};
use crate::model::{action, Button, Menu, Project};
use crate::{graph, psdmenu, unicode, videots};

/// the words a button has when it is added
pub const NEW: &str = "BUTTON";
/// the most buttons a menu has in a project, all its pages together
pub const MOST: usize = 36;

fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn text(v: &Json, k: &str) -> String {
    v.get(k).and_then(Json::as_str).unwrap_or("").to_string()
}

fn list(v: &Json, k: &str) -> Vec<Json> {
    v.get(k).and_then(Json::as_arr).cloned().unwrap_or_default()
}

fn whole(v: Option<&Json>) -> i64 {
    match v {
        Some(Json::Int(n)) => *n,
        _ => 0,
    }
}

fn pages_of(m: &Json) -> i64 {
    whole(m.get("pages")).max(1)
}

/// A page of a menu as the graph has it
fn node(menu: &str, page: i64) -> String {
    if page > 1 {
        format!("menu:{menu}~{page}")
    } else {
        format!("menu:{menu}")
    }
}

// -- the plan -------------------------------------------------------------------------------------

/// One place to join
#[derive(Clone, Debug, Default)]
pub struct Step {
    pub id: String,
    /// "link": a button that is there gets its target; "button": a new one; "turn": a new one to another page of its
    /// menu; "back": a new one out of a menu; "first": what the disc starts with; "end": what comes after a title
    pub what: &'static str,
    /// the menu of the button, its page, and its id (a new one has none yet)
    pub menu: String,
    pub page: i64,
    pub button: String,
    /// the words of the button, and those it had
    pub label: String,
    pub was: Option<String>,
    /// what is left: "title:x" or "playlist:x" ("end")
    pub from: String,
    /// the action
    pub to: String,
    pub on: bool,
    /// why it is not ticked: "stops", "two_lists", "play_all"
    pub why: &'static str,
}

impl Step {
    pub fn to_json(&self) -> Json {
        let mut o = vec![("id", Json::str(&self.id)), ("what", Json::str(self.what)), ("to", Json::str(&self.to)), ("on", Json::Bool(self.on))];
        for (k, v) in [("menu", &self.menu), ("button", &self.button), ("label", &self.label), ("from", &self.from)] {
            if !v.is_empty() {
                o.push((k, Json::str(v)));
            }
        }
        if let Some(w) = &self.was {
            o.push(("was", Json::str(w)));
        }
        if self.page > 1 {
            o.push(("page", Json::Int(self.page)));
        }
        if !self.why.is_empty() {
            o.push(("why", Json::str(self.why)));
        }
        obj(o)
    }
}

/// What only a person can decide: a button whose words say nothing, or a place that stays closed
#[derive(Clone, Debug)]
pub struct Left {
    pub what: &'static str,
    pub node: String,
    pub button: String,
    pub label: String,
}

impl Left {
    pub fn to_json(&self) -> Json {
        obj(vec![("what", Json::str(self.what)), ("node", Json::str(&self.node)), ("button", Json::str(&self.button)), ("label", Json::str(&self.label))])
    }
}

#[derive(Clone, Debug, Default)]
pub struct Plan {
    pub steps: Vec<Step>,
    pub left: Vec<Left>,
    /// the menu new buttons go to
    pub home: Option<String>,
}

struct Edge {
    from: String,
    to: String,
    /// it opens the whole of it: not one chapter, nor the menu a title goes back to
    whole: bool,
    /// it is played there because all titles are, one after another
    by_all: bool,
}

impl Edge {
    fn to(from: String, to: String, whole: bool) -> Edge {
        Edge { from, to, whole, by_all: false }
    }
}

fn reach(edges: &[Edge], starts: &[&str], all: bool) -> HashSet<String> {
    let mut next: HashMap<&str, Vec<&str>> = HashMap::new();
    for e in edges.iter().filter(|e| all || e.whole) {
        next.entry(&e.from).or_default().push(&e.to);
    }
    let mut seen: HashSet<String> = starts.iter().map(|s| s.to_string()).collect();
    let mut todo: Vec<String> = seen.iter().cloned().collect();
    while let Some(n) = todo.pop() {
        for m in next.get(n.as_str()).into_iter().flatten() {
            if seen.insert(m.to_string()) {
                todo.push(m.to_string());
            }
        }
    }
    seen
}

const FROM: [&str; 2] = ["fp", "title_key"];

/// A name as it is compared: one width and one case, without its spaces and marks
fn plain(s: &str) -> String {
    let mut out = String::new();
    for c in unicode::whole(s).chars() {
        let c = match c as u32 {
            u @ 0xFF01..=0xFF5E => char::from_u32(u - 0xFEE0).unwrap_or(c),
            _ => c,
        };
        out.extend(c.to_lowercase().filter(|c| c.is_alphanumeric()));
    }
    out
}

/// The same without the number in front of it: "01 Waltz" and "Waltz"
fn unnumbered(s: &str) -> &str {
    let rest = s.trim_start_matches(|c: char| c.is_ascii_digit());
    if rest.is_empty() {
        s
    } else {
        rest
    }
}

const PLAY: [&str; 12] = ["play", "playmovie", "start", "再生", "再生する", "本編", "本編再生", "本編を再生", "スタート", "開始", "はじめる", "プレイ"];
const PLAY_ALL: [&str; 17] = [
    "playall", "playeverything", "すべて再生", "全て再生", "全部再生", "全曲再生", "全編再生", "全演目再生", "はじめから再生", "最初から再生", "最初から", "はじめから", "通し再生", "通しで再生", "続けて再生",
    "連続再生", "全部見る",
];
const CHAPTERS: [&str; 32] = [
    "chapter", "chapters", "chapterselect", "chapterselection", "scene", "scenes", "sceneselect", "sceneselection", "songs", "songlist", "tracks", "tracklist", "program", "programme", "index",
    "チャプター", "チャプター選択", "チャプター一覧", "シーン", "シーン選択", "場面", "場面選択", "曲目", "曲目一覧", "曲を選ぶ", "曲選択", "曲名一覧", "演目", "演目一覧", "プログラム", "目次", "もくじ",
];
const BACK: [&str; 20] = [
    "back", "return", "menu", "mainmenu", "topmenu", "top", "home", "戻る", "もどる", "メニュー", "メニューへ", "メニューに戻る", "メニューへ戻る", "トップ", "トップへ", "トップへ戻る", "トップメニュー", "メインメニュー",
    "最初に戻る", "ホーム",
];
const NEXT: [&str; 6] = ["next", "nextpage", "次", "次へ", "次のページ", "次ページ"];
const PREV: [&str; 8] = ["prev", "previous", "prevpage", "previouspage", "前", "前へ", "前のページ", "前ページ"];
/// a button that is to stop the disc says so
const STOP: [&str; 11] = ["stop", "exit", "quit", "end", "停止", "終了", "終わる", "おわる", "止める", "とめる", "ストップ"];
const NO_WORDS: [&str; 5] = ["字幕なし", "字幕オフ", "字幕off", "subtitlesoff", "nosubtitles"];

/// "3", "第3部", "第三部", "part 3", "disc 3"
fn number_of(n: &str) -> Option<usize> {
    let ja = n.strip_prefix('第').and_then(|r| ["部", "幕", "章", "回", "日", "曲"].iter().find_map(|s| r.strip_suffix(s)));
    let en = ["part", "vol", "volume", "act", "disc", "day"].iter().find_map(|w| n.strip_prefix(w));
    let digits = ja.or(en).unwrap_or(n);
    let kanji = "一二三四五六七八九十";
    let one = digits.parse::<usize>().ok().or_else(|| (digits.chars().count() == 1).then(|| kanji.chars().position(|c| digits.starts_with(c)).map(|i| i + 1)).flatten());
    one.filter(|n| *n > 0)
}

/// The menus made as <name>, <name>-2, <name>-3 …, each turned to from the one before: {id: the first}
fn groups(menus: &[Json]) -> HashMap<String, String> {
    let mut out = HashMap::new();
    for m in menus {
        let id = text(m, "id");
        let Some((base, n)) = id.rsplit_once('-') else { continue };
        let Some(n) = n.parse::<i64>().ok().filter(|v| (2..=99).contains(v) && v.to_string() == n) else { continue };
        let before = if n == 2 { base.to_string() } else { format!("{base}-{}", n - 1) };
        let to = format!("menu:{id}");
        let turned = menus.iter().any(|x| text(x, "id") == before && list(x, "buttons").iter().any(|b| text(b, "action") == to));
        if turned && (n == 2 || out.contains_key(&before)) {
            out.insert(base.to_string(), base.to_string());
            out.insert(id.clone(), base.to_string());
        }
    }
    out
}

/// What the project says of its places, read once
struct Disc<'a> {
    data: &'a Json,
    p: &'a Project,
    ja: bool,
    /// the signs in the names that no menu here can show
    undrawn: &'a HashSet<char>,
    menus: Vec<Json>,
    titles: Vec<Json>,
    group: HashMap<String, String>,
    /// (title, the first page of the list of its chapters' names)
    names: Vec<(String, String)>,
    /// (title, the first of the chapter menus the app makes)
    chapters: Vec<(String, String)>,
    home: Option<String>,
}

impl<'a> Disc<'a> {
    fn new(data: &'a Json, p: &'a Project, ja: bool, undrawn: &'a HashSet<char>) -> Disc<'a> {
        let (menus, titles) = (list(data, "menus"), list(data, "titles"));
        let group = groups(&menus);
        let mut d = Disc { data, p, ja, undrawn, menus, titles, group, names: vec![], chapters: vec![], home: None };
        for t in &d.titles {
            let id = text(t, "id");
            let spec = t.get("auto_chapter_menu").cloned().unwrap_or(Json::Null);
            if spec.truthy() {
                let own = text(&spec, "id");
                let first = if own.is_empty() { format!("chapters_{id}") } else { own };
                if p.menu(&first).is_some() {
                    d.chapters.push((id.clone(), first));
                }
            }
            if let Some(m) = d.names_of(&id) {
                d.names.push((id, m));
            }
        }
        d.home = d.home_menu();
        d
    }

    /// The menu of names of a title: its pages' buttons play that title's chapters
    fn names_of(&self, title: &str) -> Option<String> {
        let chapter = format!("chapter:{title}:");
        self.menus.iter().map(|m| text(m, "id")).filter(|id| self.group.get(id).is_none_or(|f| f == id)).find(|id| {
            let all: Vec<String> = self.pages_named(id).iter().flat_map(|m| list(m, "buttons")).map(|b| text(&b, "action")).collect();
            let ch = all.iter().filter(|a| a.strip_prefix(&chapter).is_some_and(|n| n.parse::<i64>().is_ok())).count();
            ch >= 2 && ch * 2 > all.len() && all.iter().any(|a| *a == format!("title:{title}") || *a == format!("{chapter}1"))
        })
    }

    /// The menus that are one list
    fn pages_named(&self, first: &str) -> Vec<&Json> {
        self.menus.iter().filter(|m| { let id = text(m, "id"); id == first || self.group.get(&id).is_some_and(|f| f == first) }).collect()
    }

    /// The disc's own menu: the first a viewer meets that is not a list
    fn home_menu(&self) -> Option<String> {
        let lists: Vec<&String> = self.names.iter().map(|(_, m)| m).collect();
        let fits = |m: &&Json, any: bool| {
            let (id, part) = (text(m, "id"), m.get("design").map(|d| text(d, "part")).unwrap_or_default());
            !self.group.contains_key(&id) && !lists.contains(&&id) && (any || part.is_empty() || part == "top")
        };
        let disc = self.data.get("disc").cloned().unwrap_or(Json::Null);
        let first = text(&disc, "first_play");
        let first = first.strip_prefix("menu:").map(|m| m.split(':').next().unwrap_or("").to_string());
        self.menus
            .iter()
            .find(|m| first.as_ref().is_some_and(|f| text(m, "id") == *f) && fits(m, true))
            .or_else(|| self.menus.iter().find(|m| fits(m, false)))
            .map(|m| text(m, "id"))
    }

    fn name_of(&self, title: &str) -> String {
        let name = self.titles.iter().find(|t| text(t, "id") == title).map(|t| text(t, "name")).unwrap_or_default();
        self.written(&name, title)
    }

    /// A name as a button says it, on a line: without what no menu here can show, an emoji; its id where nothing is
    /// left of it
    fn written(&self, name: &str, id: &str) -> String {
        let name: String = unicode::whole(name).chars().map(|c| if c.is_whitespace() && c != '\u{3000}' { ' ' } else { c }).collect();
        let kept: String = name.chars().filter(|c| !self.undrawn.contains(c)).collect();
        let kept = if kept == name { name.trim().to_string() } else { kept.split_whitespace().collect::<Vec<_>>().join(" ") };
        if kept.is_empty() {
            id.to_string()
        } else {
            kept
        }
    }

    /// What a menu calls itself: its heading, or the largest words on it
    fn heading_of(&self, menu: &str) -> Option<String> {
        let m = self.menus.iter().find(|m| text(m, "id") == menu)?;
        let texts: Vec<Json> = list(m, "texts").into_iter().filter(|t| !t.get("hidden").is_some_and(Json::truthy)).collect();
        let size = |t: &Json| t.get("size").map_or(0.0, Json::f);
        let largest = texts.iter().map(size).fold(0.0, f64::max);
        let t = texts.iter().find(|t| text(t, "role") == "heading").or_else(|| texts.iter().find(|t| size(t) == largest))?;
        let words = text(t, "text").trim().to_string();
        (!words.is_empty() && !words.contains('\n') && words.chars().count() <= 24).then(|| unicode::whole(&words))
    }

    /// The words of a new button that opens it; `whole`: as they are, for a design that writes them its own way
    fn label_of(&self, to: &str, as_is: bool) -> String {
        let one = self.titles.len() == 1;
        let up = |s: String| if as_is { s } else { s.to_uppercase() };
        match to.split_once(':') {
            Some(("title", _)) if one => "PLAY".into(),
            Some(("title", t)) => up(self.name_of(t)),
            Some(("playlist", l)) => {
                let name = list(self.data, "playlists").iter().find(|x| text(x, "id") == l).map(|x| text(x, "name")).unwrap_or_default();
                up(self.written(&name, l))
            }
            Some(("menu", m)) => match self.chapters.iter().find(|(_, c)| c == m) {
                // (a design has one way to the chapters of all its titles)
                Some((t, _)) if !one && !as_is => {
                    let name = up(self.name_of(t));
                    if self.ja {
                        format!("{name}のチャプター")
                    } else {
                        format!("{name} CHAPTERS")
                    }
                }
                Some(_) => up(if self.ja { "チャプター" } else { "Chapters" }.into()),
                None => up(self.heading_of(m).unwrap_or_else(|| m.to_string())),
            },
            _ => to.to_string(),
        }
    }

    /// Where an action leads, as nodes of the graph; and whether it opens the whole of it
    fn leads(&self, act: &str, menu: &str, page: i64) -> Option<(String, bool)> {
        let a = action(act).ok()?;
        let to = a.target.clone().unwrap_or_default();
        match a.kind.as_str() {
            "title" | "playlist" => Some((format!("{}:{to}", a.kind), true)),
            "chapter" => Some((format!("title:{to}"), false)),
            "menu" => Some((format!("menu:{to}"), true)),
            "playall" => Some(("playall".into(), true)),
            "page" => {
                let n = self.menus.iter().find(|m| text(m, "id") == menu).map_or(1, pages_of);
                let to = match act.split(':').nth(1)? {
                    "next" => page + 1,
                    "prev" => page - 1,
                    k => k.parse().ok()?,
                };
                (1..=n).contains(&to).then(|| (node(menu, to), true))
            }
            _ => None,
        }
    }

    /// The graph as it is, each edge with whether it opens the whole of its target
    fn edges(&self) -> Result<Vec<Edge>> {
        let g = graph::build(self.p)?;
        let mut opened: HashSet<(String, String)> = HashSet::new();
        for m in &self.p.menus {
            for b in m.buttons.iter().filter(|b| !b.action.starts_with("chapter:")) {
                if let Ok(a) = action(&b.action) {
                    opened.insert((format!("menu:{}", m.id), format!("{}:{}", a.kind, a.target.unwrap_or_default())));
                }
            }
        }
        let mut out = vec![];
        for e in g.get("edges").and_then(Json::as_arr).into_iter().flatten() {
            let (from, to, kind) = (text(e, "from"), text(e, "to"), text(e, "kind"));
            let plays = to.starts_with("title:") || to.starts_with("playlist:");
            let whole = match kind.as_str() {
                "button" => !to.starts_with("title:") || opened.contains(&(from.clone(), to.clone())),
                "override" => false,
                "end" => plays,
                "menu_key" => from.strip_prefix("title:").and_then(|t| self.p.title(t)).is_some_and(|t| t.remote_menu.is_some()),
                _ => true,
            };
            out.push(Edge { from, to, whole, by_all: kind == "playall" });
        }
        // ("Play all" has its place in the graph only once a button uses it)
        if !out.iter().any(|e| e.from == "playall") {
            for (i, t) in self.p.titles.iter().enumerate() {
                let from = if i == 0 { "playall".to_string() } else { format!("playall:{i}") };
                for to in [format!("title:{}", t.id), format!("playall:{}", i + 1)] {
                    out.push(Edge { from: from.clone(), to, whole: true, by_all: true });
                }
            }
        }
        Ok(out)
    }

    /// What a button's words mean: the action, or None
    fn meant(&self, label: &str, menu: &str, page: i64, edges: &[Edge]) -> Option<String> {
        let m = self.menus.iter().find(|m| text(m, "id") == menu)?;
        let raw = label.trim();
        let n = plain(raw);
        let all = |set: &str| !raw.is_empty() && raw.chars().all(|c| set.contains(c));
        let next = NEXT.contains(&n.as_str()) || all(">＞»≫›→▶►⇒");
        let prev = PREV.contains(&n.as_str()) || all("<＜«≪‹←◀◄⇐");
        if (next || prev) && pages_of(m) > 1 {
            return Some(if next { "page:next" } else { "page:prev" }.into());
        }
        if let (Some(first), true) = (self.group.get(menu), next || prev) {
            let at = menu.rsplit_once('-').filter(|_| menu != first).and_then(|(_, n)| n.parse::<i64>().ok()).unwrap_or(1);
            let to = if next { at + 1 } else { at - 1 };
            let to = if to == 1 { first.clone() } else { format!("{first}-{to}") };
            if self.menus.iter().any(|m| text(m, "id") == to) {
                return Some(format!("menu:{to}"));
            }
        }
        if n.is_empty() {
            return None;
        }
        let lists = list(self.data, "playlists");
        let own = |x: &Json| [text(x, "name"), text(x, "id")].map(|s| plain(&s));
        let same = |x: &Json, bare: bool| own(x).iter().any(|s| !s.is_empty() && if bare { unnumbered(s) == unnumbered(&n) } else { *s == n });
        for bare in [false, true] {
            for (kind, all) in [("title", &self.titles), ("playlist", &lists)] {
                let mut hits = all.iter().filter(|x| same(x, bare)).map(|x| format!("{kind}:{}", text(x, "id"))).peekable();
                // (of several with one name, the first that no button opens yet)
                if let Some(first) = hits.peek().cloned() {
                    return Some(hits.find(|x| !edges.iter().any(|e| e.to == *x && !e.by_all)).unwrap_or(first));
                }
            }
        }
        if let Some(m) = self.menus.iter().map(|m| text(m, "id")).find(|m| m != menu && (plain(m) == n || self.heading_of(m).is_some_and(|h| plain(&h) == n))) {
            return Some(format!("menu:{}", self.group.get(&m).cloned().unwrap_or(m)));
        }
        let mut chapters: Vec<(String, usize, String)> = vec![];
        for t in &self.p.titles {
            chapters.extend(t.chapter_names.iter().enumerate().filter_map(|(i, c)| Some((t.id.clone(), i + 1, plain(c.as_str()?)))).filter(|c| !c.2.is_empty()));
        }
        for bare in [false, true] {
            if let Some((t, i, _)) = chapters.iter().find(|c| if bare { unnumbered(&c.2) == unnumbered(&n) } else { c.2 == n }) {
                return Some(format!("chapter:{t}:{i}"));
            }
        }
        let first = self.titles.first().map(|t| text(t, "id"))?;
        let word = |set: &[&str]| set.contains(&n.as_str());
        if word(&PLAY) || word(&PLAY_ALL) {
            return Some(if self.titles.len() > 1 { "playall".into() } else { format!("title:{first}") });
        }
        if word(&CHAPTERS) {
            let part = |k: &str| self.menus.iter().find(|m| m.get("design").is_some_and(|d| text(d, "part") == k)).map(|m| text(m, "id"));
            let to = self.names.first().map(|(_, m)| m.clone()).or_else(|| part("chapters")).or_else(|| part("index")).or_else(|| self.chapters.first().map(|(_, m)| m.clone()));
            return to.filter(|m| m != menu).map(|m| format!("menu:{m}"));
        }
        if word(&BACK) {
            if page > 1 && (n == "back" || n == "戻る" || n == "もどる") {
                return Some("page:prev".into());
            }
            let to = format!("menu:{menu}");
            let mut up = self.menus.iter().filter(|m| text(m, "id") != menu && list(m, "buttons").iter().any(|b| text(b, "action") == to)).map(|m| text(m, "id"));
            let to = match (up.next(), up.next()) {
                (Some(one), None) => Some(one),
                _ => self.home.clone(),
            };
            return to.filter(|m| m != menu).map(|m| format!("menu:{m}"));
        }
        if word(&NO_WORDS) {
            return self.p.titles.iter().any(|t| !t.subtitles.is_empty()).then(|| "subtitle:off".into());
        }
        if let Some(k) = number_of(&n) {
            if self.titles.len() > 1 {
                return self.titles.get(k - 1).map(|t| format!("title:{}", text(t, "id")));
            }
            let count = self.p.titles.first().map_or(0, |t| t.chapters.len());
            return (count > 1 && k <= count).then(|| format!("chapter:{first}:{k}"));
        }
        if let Some(k) = ["チャプター", "シーン", "場面", "曲"].iter().find_map(|w| n.strip_prefix(w)).and_then(|r| r.parse::<usize>().ok()) {
            if self.p.titles.first().is_some_and(|t| (1..=t.chapters.len()).contains(&k)) {
                return Some(format!("chapter:{first}:{k}"));
            }
        }
        if let Ok((Some(a), _)) = psdmenu::guess_action(raw, self.data, pages_of(m) > 1) {
            let there = match action(&a).map(|x| (x.kind, x.num)) {
                Ok((k, n)) if k == "chapter" => self.p.titles.first().is_some_and(|t| n.f() <= t.chapters.len() as f64),
                Ok((k, n)) if k == "audio" => self.p.titles.iter().any(|t| n.f() <= t.audio_tracks.len() as f64),
                Ok((k, n)) if k == "subtitle" => self.p.titles.iter().any(|t| n.f() <= t.subtitles.len() as f64 && !t.subtitles.is_empty()),
                Ok(_) => true,
                Err(_) => false,
            };
            if there && a != format!("menu:{menu}") {
                return Some(a);
            }
        }
        // (a part of the one name that has it: "Waltz" for "2026-11-03 Waltz final")
        let bare = unnumbered(&n);
        if bare.chars().count() >= 3 {
            let near = |s: &str| s.contains(bare) || (unnumbered(s).chars().count() >= 3 && bare.contains(unnumbered(s)));
            let hits: Vec<String> = self.titles.iter().filter(|t| near(&plain(&self.name_of(&text(t, "id"))))).map(|t| format!("title:{}", text(t, "id"))).collect();
            let hits = if hits.is_empty() { chapters.iter().filter(|c| near(&c.2)).map(|c| format!("chapter:{}:{}", c.0, c.1)).collect() } else { hits };
            if let [one] = &hits[..] {
                return Some(one.clone());
            }
        }
        None
    }
}

/// A button that leads nowhere yet
struct Free {
    menu: String,
    page: i64,
    id: String,
    label: String,
    picture: bool,
    at: (i64, i64),
}

/// `undrawn`: the signs in the names that the menus' font does not have
pub fn plan(data: &Json, p: &Project, ja: bool, undrawn: &HashSet<char>) -> Result<Plan> {
    let d = Disc::new(data, p, ja, undrawn);
    let mut edges = d.edges()?;
    let mut plan = Plan { home: d.home.clone(), ..Default::default() };
    let mut open: Vec<Free> = vec![];
    // the buttons that lead nowhere, by their words
    for m in &d.menus {
        let (menu, pages) = (text(m, "id"), pages_of(m));
        for b in list(m, "buttons") {
            let (id, label) = (text(&b, "id"), unicode::whole(&text(&b, "label")));
            if text(&b, "action") != "stop" || b.get("hidden").is_some_and(Json::truthy) || STOP.contains(&plain(&label).as_str()) {
                continue;
            }
            let page = whole(b.get("page")).clamp(1, pages);
            let image = text(&b, "image");
            let new = label.trim().is_empty() || label.trim() == NEW;
            // (a picture without words of its own: its file's name)
            let file = image.rsplit('/').next().and_then(|f| f.rsplit_once('.')).map(|(f, _)| f.to_string()).unwrap_or_default();
            let words = if new { file } else { label.clone() };
            let to = d.meant(&words, &menu, page, &edges).filter(|a| d.leads(a, &menu, page).is_none_or(|(n, _)| n != node(&menu, page)));
            let at = (whole(b.get("y")), whole(b.get("x")));
            match to {
                Some(to) => {
                    link(&mut plan, &mut edges, &d, &Free { menu: menu.clone(), page, id, label, picture: true, at }, &to);
                }
                None if new => open.push(Free { menu: menu.clone(), page, id, label, picture: !image.is_empty(), at }),
                None => plan.left.push(Left { what: "button", node: node(&menu, page), button: id, label }),
            }
        }
    }
    if d.menus.is_empty() {
        in_a_row(&d, &mut plan, &mut edges);
        still_closed(&d, &mut plan, &edges);
        return Ok(plan);
    }
    start(&d, &mut plan, &mut edges);
    pages(&d, &mut plan, &mut edges);
    let wanted = wanted(&d, &edges);
    given(&d, &mut plan, &mut edges, open, wanted);
    ways_back(&d, &mut plan, &mut edges);
    ends(&d, &mut plan);
    still_closed(&d, &mut plan, &edges);
    Ok(plan)
}

fn joined(d: &Disc, edges: &mut Vec<Edge>, menu: &str, page: i64, to: &str) {
    if let Some((n, whole)) = d.leads(to, menu, page) {
        edges.push(Edge::to(node(menu, page), n, whole));
    }
}

fn link(plan: &mut Plan, edges: &mut Vec<Edge>, d: &Disc, f: &Free, to: &str) {
    let label = if f.picture || (!f.label.is_empty() && f.label.trim() != NEW) { f.label.clone() } else { d.label_of(to, false) };
    let was = (label != f.label).then(|| f.label.clone());
    joined(d, edges, &f.menu, f.page, to);
    plan.steps.push(Step { id: format!("link:{}:{}", f.menu, f.id), what: "link", menu: f.menu.clone(), page: f.page, button: f.id.clone(), label, was, to: to.into(), on: true, ..Default::default() });
}

fn added(plan: &mut Plan, edges: &mut Vec<Edge>, d: &Disc, what: &'static str, (menu, page): (&str, i64), label: String, to: &str, why: &'static str) {
    if why.is_empty() {
        joined(d, edges, menu, page, to);
    }
    plan.steps.push(Step { id: format!("{what}:{menu}:{page}:{to}"), what, menu: menu.into(), page, label, to: to.into(), on: why.is_empty(), why, ..Default::default() });
}

fn ended(plan: &mut Plan, edges: &mut Vec<Edge>, from: &str, to: &str, why: &'static str) {
    if why.is_empty() {
        edges.push(Edge::to(from.into(), to.into(), true));
    }
    plan.steps.push(Step { id: format!("end:{from}"), what: "end", from: from.into(), to: to.into(), on: why.is_empty(), why, ..Default::default() });
}

/// What the project says comes after a title or a playlist: None where it is left to the app
fn end_of(d: &Disc, id: &str) -> Option<String> {
    let (kind, id) = id.split_once(':')?;
    let of = list(d.data, if kind == "title" { "titles" } else { "playlists" });
    let x = of.iter().find(|x| text(x, "id") == id)?;
    // (a playlist's own is "stop" where nothing is said, which nobody chose)
    x.get("end_action").and_then(Json::as_str).map(String::from)
}

/// The disc's own menu is met: what plays first goes on to it, and the disc does not stop there
fn start(d: &Disc, plan: &mut Plan, edges: &mut Vec<Edge>) {
    let Some(home) = &d.home else { return };
    let to = format!("menu:{home}");
    let disc = d.data.get("disc").cloned().unwrap_or(Json::Null);
    let first = text(&disc, "first_play");
    if first.is_empty() {
        if !reach(edges, &FROM, true).contains(&to) {
            edges.push(Edge::to("fp".into(), to.clone(), true));
            plan.steps.push(Step { id: "first".into(), what: "first", to, on: true, ..Default::default() });
        }
        return;
    }
    let (mut at, mut seen) = (first, vec![]);
    while (at.starts_with("title:") || at.starts_with("playlist:")) && !seen.contains(&at) {
        seen.push(at.clone());
        match end_of(d, &at) {
            Some(e) if e == "stop" => return ended(plan, edges, &at, &to, ""),
            Some(e) => at = e,
            None if at.starts_with("playlist:") || !reach(edges, &FROM, true).contains(&to) => return ended(plan, edges, &at, &to, ""),
            None => return,
        }
    }
}

/// Every page of a menu is turned to, and the pages after the first have a way on
fn pages(d: &Disc, plan: &mut Plan, edges: &mut Vec<Edge>) {
    for m in &d.menus {
        let (menu, n) = (text(m, "id"), pages_of(m));
        let mut fresh = vec![];
        let here = |edges: &[Edge], k: i64| reach(edges, &[&format!("menu:{menu}")], true).contains(&node(&menu, k));
        for k in 2..=n {
            if !here(edges, k) {
                added(plan, edges, d, "turn", (&menu, k - 1), "NEXT".into(), "page:next", "");
                fresh.push(k);
            }
        }
        for k in 2..=n {
            let (from, first) = (node(&menu, k), node(&menu, 1));
            let back = edges.iter().any(|e| e.from == from && (e.to == node(&menu, k - 1) || e.to == first));
            if !edges.iter().any(|e| e.from == from) || (fresh.contains(&k) && !back) {
                added(plan, edges, d, "turn", (&menu, k), "BACK".into(), "page:prev", "");
            }
        }
    }
}

/// What needs a button: (node, why it is not ticked). As few as open everything: a menu that opens others comes first,
/// and what it opens needs none of its own.
fn wanted(d: &Disc, edges: &[Edge]) -> Vec<(String, &'static str)> {
    let mut seen = reach(edges, &FROM, true);
    let popup: Vec<String> = d.p.titles.iter().filter_map(|t| t.remote_menu.clone()).map(|m| format!("menu:{m}")).collect();
    let mut all: Vec<String> = d.titles.iter().map(|t| format!("title:{}", text(t, "id"))).collect();
    all.extend(list(d.data, "playlists").iter().map(|x| format!("playlist:{}", text(x, "id"))));
    all.extend(d.menus.iter().map(|m| text(m, "id")).filter(|id| d.group.get(id).is_none_or(|f| f == id)).map(|id| format!("menu:{id}")));
    all.retain(|n| !seen.contains(n));
    let mut need: Vec<String> = vec![];
    loop {
        let gain = |n: &String| reach(edges, &[n], false).iter().filter(|x| all.contains(x) && !seen.contains(*x)).count();
        let mut best: Option<(usize, &String)> = None;
        for n in all.iter().filter(|n| !seen.contains(*n)) {
            let g = gain(n);
            // (a title's own pop-up menu is opened over it)
            if best.is_none_or(|(b, was)| g > b || (g == b && popup.contains(was) && !popup.contains(n))) {
                best = Some((g, n));
            }
        }
        let Some((_, n)) = best else { break };
        need.push(n.clone());
        seen.extend(reach(edges, &[n], true));
    }
    // (in the order of the project, a playlist where its first title is, and a chapter menu after them all)
    let title = |id: &str| d.titles.iter().position(|t| text(t, "id") == id).map(|i| 2 * i + 1);
    let order = |n: &String| match n.split_once(':') {
        Some(("title", t)) => title(t),
        Some(("playlist", l)) => d.p.playlist(l).and_then(|l| l.items.first()).and_then(|i| title(&i.title_id)).map(|i| i - 1),
        _ => None,
    };
    need.sort_by_key(|n| (order(n).unwrap_or(usize::MAX), all.iter().position(|x| x == n)));
    let mut out: Vec<(String, &'static str)> = need.into_iter().map(|n| (n, "")).collect();
    for (t, m) in &d.chapters {
        let n = format!("menu:{m}");
        if !seen.contains(&n) {
            // (two lists of the same chapters: the names are enough)
            out.push((n, if d.names.iter().any(|(x, _)| x == t) { "two_lists" } else { "" }));
        }
    }
    out
}

/// The buttons that say nothing take what needs one, in the order they are read; the rest gets new ones
fn given(d: &Disc, plan: &mut Plan, edges: &mut Vec<Edge>, mut open: Vec<Free>, mut wanted: Vec<(String, &'static str)>) {
    let home = d.home.clone().unwrap_or_else(|| text(&d.menus[0], "id"));
    let rank = |m: &str| if m == home { 0 } else { 1 + d.menus.iter().position(|x| text(x, "id") == m).unwrap_or(0) };
    open.sort_by_key(|f| (rank(&f.menu), f.page, f.at));
    // (where the first menu has too few for all, a menu with some of its own gets one of them)
    let here = open.iter().filter(|f| f.menu == home).count();
    if here > 0 && here < wanted.len() {
        let more = |n: &str| n.strip_prefix("menu:").is_some_and(|m| m != home && open.iter().any(|f| f.menu == m));
        wanted.sort_by_key(|(n, _)| !more(n));
    }
    // (a first menu that plays nothing: the titles are what its buttons are for, though the disc may start with one)
    let own = |from: &str| from == format!("menu:{home}") || from.starts_with(&format!("menu:{home}~"));
    let plays = edges.iter().any(|e| own(&e.from) && e.whole && (e.to.starts_with("title:") || e.to.starts_with("playlist:") || e.to == "playall"));
    if !plays && (here > 0 || wanted.is_empty()) && !wanted.iter().any(|(n, _)| n.starts_with("title:") || n.starts_with("playlist:")) {
        let titles = d.titles.iter().map(|t| format!("title:{}", text(t, "id"))).filter(|t| !edges.iter().any(|e| e.whole && e.to == *t && e.from.starts_with("menu:")));
        let titles: Vec<_> = titles.map(|t| (t, "")).collect();
        wanted.splice(0..0, titles);
    }
    // (only a list of names: a title is played after the one it is of, where what comes after that is left to the app)
    let mut tail = d.names.first().map(|(t, _)| format!("title:{t}")).filter(|t| d.home.is_none() && end_of(d, t).is_none());
    let mut rest = vec![];
    for (n, why) in wanted {
        let at = if why.is_empty() { open.iter().position(|f| node(&f.menu, 1) != n) } else { None };
        match at {
            Some(i) => {
                let f = open.remove(i);
                link(plan, edges, d, &f, &n);
            }
            None => rest.push((n, why)),
        }
    }
    // (buttons left over are for the titles no menu names yet, though "Play all" plays them: what the disc starts with
    // last. And one that has none, where others have, is offered.)
    // (its own chapter menu does not name it: that is one more place it is to be opened from)
    let within = |from: &str, n: &str| d.chapters.iter().any(|(t, m)| *n == format!("title:{t}") && from.strip_prefix(&format!("menu:{m}")).is_some_and(|k| k.is_empty() || k.starts_with('_')));
    let named = |edges: &[Edge], n: &str| edges.iter().any(|e| e.to == *n && e.from.starts_with("menu:") && !within(&e.from, n));
    let starts = |n: &str| edges.iter().any(|e| e.from == "fp" && e.to == *n);
    let mut bare: Vec<String> = d.titles.iter().map(|t| format!("title:{}", text(t, "id"))).filter(|n| !named(edges, n) && !rest.iter().any(|(x, _)| x == n)).collect();
    bare.sort_by_key(|n| starts(n));
    let all = d.titles.len();
    for n in bare {
        if !open.is_empty() {
            let f = open.remove(0);
            link(plan, edges, d, &f, &n);
        } else if d.home.is_some() && !edges.iter().any(|e| e.to == n && !e.by_all && !within(&e.from, &n)) && (0..all).any(|i| named(edges, &format!("title:{}", text(&d.titles[i], "id")))) {
            rest.push((n, "play_all"));
        }
    }
    for (n, why) in rest {
        // (the chapters of a title beside the button that plays it)
        let title = d.chapters.iter().find(|(_, m)| n == format!("menu:{m}")).map(|(t, _)| format!("title:{t}"));
        let seen = reach(edges, &FROM, true);
        let beside = title.and_then(|t| {
            let of = |m: &Json| { let id = text(m, "id"); (edges.iter().any(|e| e.whole && e.to == t && e.from == format!("menu:{id}")) && seen.contains(&format!("menu:{id}"))).then_some(id) };
            d.menus.iter().find(|m| text(m, "id") == home).and_then(of).or_else(|| d.menus.iter().filter(|m| m.get("design").is_none_or(|d| text(d, "part") == "top")).find_map(of))
        });
        let menu = match (&beside, &d.home) {
            (Some(m), _) => m.clone(),
            (None, Some(h)) => h.clone(),
            (None, None) => {
                if let Some(last) = tail.take().filter(|_| n.starts_with("title:")) {
                    ended(plan, edges, &last, &n, "");
                    tail = Some(n.clone()).filter(|n| end_of(d, n).is_none());
                    continue;
                }
                home.clone()
            }
        };
        let design = d.menus.iter().any(|m| text(m, "id") == menu && m.get("design").is_some_and(Json::truthy));
        added(plan, edges, d, "button", (&menu, 1), d.label_of(&n, design), &n, why);
    }
    for f in open {
        plan.left.push(Left { what: "nothing", node: node(&f.menu, f.page), button: f.id, label: f.label });
    }
}

/// No menu: the titles play one after another
fn in_a_row(d: &Disc, plan: &mut Plan, edges: &mut Vec<Edge>) {
    let disc = d.data.get("disc").cloned().unwrap_or(Json::Null);
    let lists = list(d.data, "playlists");
    // (the one playlist there is says the order, where nothing else was chosen to play first)
    if let ([one], true) = (&lists[..], text(&disc, "first_play").is_empty()) {
        let to = format!("playlist:{}", text(one, "id"));
        edges.retain(|e| e.from != "fp");
        edges.push(Edge::to("fp".into(), to.clone(), true));
        plan.steps.push(Step { id: "first".into(), what: "first", to, on: true, ..Default::default() });
    }
    for t in &d.titles {
        let n = format!("title:{}", text(t, "id"));
        let seen = reach(edges, &FROM, true);
        if seen.contains(&n) {
            continue;
        }
        // (the last of the row it is played after: "stop" is no link yet)
        let mut at = edges.iter().find(|e| e.from == "fp").map(|e| e.to.clone()).unwrap_or_default();
        let mut met = vec![];
        while !met.contains(&at) {
            met.push(at.clone());
            match edges.iter().filter(|e| e.from == at && e.whole && (e.to.starts_with("title:") || e.to.starts_with("playlist:"))).map(|e| e.to.clone()).next_back().filter(|_| !at.starts_with("playlist:")) {
                Some(next) => at = next,
                None => break,
            }
        }
        let free = end_of(d, &at).is_none_or(|e| e == "stop") && !plan.steps.iter().any(|s| s.what == "end" && s.from == at);
        if free && (at.starts_with("title:") || at.starts_with("playlist:")) {
            ended(plan, edges, &at, &n, "");
        }
    }
}

/// A menu that is opened by a button of this plan, or that nothing leaves, gets the way back
fn ways_back(d: &Disc, plan: &mut Plan, edges: &mut Vec<Edge>) {
    let Some(home) = &d.home else { return };
    let popup: Vec<&str> = d.p.titles.iter().filter_map(|t| t.remote_menu.as_deref()).collect();
    for m in &d.menus {
        let menu = text(m, "id");
        let first = node(&menu, 1);
        let own = |n: &str| n == first || n.starts_with(&format!("{first}~"));
        let resume = list(m, "buttons").iter().any(|b| matches!(text(b, "action").split(':').next(), Some("resume" | "lastmenu" | "commands")));
        if menu == *home || resume || popup.contains(&menu.as_str()) || d.group.get(&menu).is_some_and(|f| *f != menu) {
            continue;
        }
        let opened = plan.steps.iter().any(|s| s.on && s.to == first && (s.what == "button" || s.what == "link"));
        let up = edges.iter().any(|e| own(&e.from) && e.to.starts_with("menu:") && !own(&e.to));
        let stuck = d.p.menu(&menu).is_some_and(|m| matches!(m.loop_, Json::Null)) && !edges.iter().any(|e| own(&e.from) && !own(&e.to) && e.to != "stop");
        if (opened && !up) || stuck {
            let back = if d.ja { "戻る" } else { "BACK" };
            added(plan, edges, d, "back", (&menu, 1), back.into(), &format!("menu:{home}"), "");
        }
    }
}

/// What stops the disc at its end, although it has a menu to go back to. Where a person chose that, it is said only.
fn ends(d: &Disc, plan: &mut Plan) {
    let Some(home) = &d.home else { return };
    let to = format!("menu:{home}");
    let named = |k: &str, of: &str| list(d.data, k).iter().map(|x| format!("{of}:{}", text(x, "id"))).collect::<Vec<_>>();
    for from in named("titles", "title").into_iter().chain(named("playlists", "playlist")) {
        if plan.steps.iter().any(|s| s.what == "end" && s.from == from) {
            continue;
        }
        match end_of(d, &from) {
            Some(e) if e == "stop" => ended(plan, &mut vec![], &from, &to, "stops"),
            None if from.starts_with("playlist:") => ended(plan, &mut vec![], &from, &to, ""),
            _ => {}
        }
    }
}

fn still_closed(d: &Disc, plan: &mut Plan, edges: &[Edge]) {
    let seen = reach(edges, &FROM, true);
    let off: Vec<&str> = plan.steps.iter().filter(|s| !s.on).map(|s| s.to.as_str()).collect();
    let mut left = vec![];
    for n in d.titles.iter().map(|t| format!("title:{}", text(t, "id"))).chain(list(d.data, "playlists").iter().map(|x| format!("playlist:{}", text(x, "id")))).chain(d.p.menus.iter().map(|m| format!("menu:{}", m.id))) {
        // (the later pages of a chapter menu open with its first)
        let later = d.chapters.iter().any(|(_, m)| n.strip_prefix(&format!("menu:{m}_")).is_some_and(|k| k.parse::<i64>().is_ok()));
        if !seen.contains(&n) && !off.contains(&n.as_str()) && !later {
            left.push(Left { what: "closed", node: n, button: String::new(), label: String::new() });
        }
    }
    plan.left.extend(left);
}

// -- what is done of it ----------------------------------------------------------------------------

fn at_mut<'a>(data: &'a mut Json, key: &str, id: &str) -> Option<&'a mut Vec<(String, Json)>> {
    let Json::Obj(o) = data else { return None };
    let Some((_, Json::Arr(all))) = o.iter_mut().find(|(k, _)| k == key) else { return None };
    all.iter_mut().find(|x| x.get("id").and_then(Json::as_str) == Some(id)).and_then(|x| match x {
        Json::Obj(o) => Some(o),
        _ => None,
    })
}

pub fn menu_mut<'a>(data: &'a mut Json, id: &str) -> Option<&'a mut Vec<(String, Json)>> {
    at_mut(data, "menus", id)
}

/// A button of a menu, by its id
pub fn button_mut<'a>(data: &'a mut Json, menu: &str, button: &str) -> Option<&'a mut Vec<(String, Json)>> {
    let m = menu_mut(data, menu)?;
    let Some((_, Json::Arr(all))) = m.iter_mut().find(|(k, _)| k == "buttons") else { return None };
    all.iter_mut().find(|x| x.get("id").and_then(Json::as_str) == Some(button)).and_then(|x| match x {
        Json::Obj(o) => Some(o),
        _ => None,
    })
}

/// The links themselves: what there is already gets its target
pub fn linked(data: &mut Json, steps: &[Step]) {
    for s in steps {
        match s.what {
            "link" => {
                if let Some(b) = button_mut(data, &s.menu, &s.button) {
                    json::set(b, "action", Json::str(&s.to));
                    json::set(b, "label", Json::str(&s.label));
                }
            }
            "first" => {
                if let Json::Obj(o) = data {
                    if let Some((_, Json::Obj(disc))) = o.iter_mut().find(|(k, _)| k == "disc") {
                        json::set(disc, "first_play", Json::str(&s.to));
                    }
                }
            }
            "end" => {
                let (kind, id) = s.from.split_once(':').unwrap_or(("", ""));
                if let Some(x) = at_mut(data, if kind == "title" { "titles" } else { "playlists" }, id) {
                    json::set(x, "end_action", Json::str(&s.to));
                }
            }
            _ => {}
        }
    }
}

/// A free name for a new button of a menu
fn button_id(menu: &[(String, Json)], to: &str) -> String {
    let taken: Vec<String> = menu.iter().find(|(k, _)| k == "buttons").and_then(|(_, v)| v.as_arr()).into_iter().flatten().map(|b| text(b, "id")).collect();
    let base = match to {
        "page:next" => "next".to_string(),
        "page:prev" => "back".to_string(),
        _ => {
            let name: String = to.split(':').nth(1).unwrap_or("").chars().map(|c| if c.is_ascii_alphanumeric() || c == '_' || c == '-' { c } else { '_' }).take(30).collect();
            format!("to_{name}")
        }
    };
    let mut id = base.clone();
    let mut n = 2;
    while taken.contains(&id) {
        id = format!("{base}_{n}");
        n += 1;
    }
    id
}

/// What a new button takes of the look of one that is there
const LOOK: [&str; 19] = [
    "size", "color", "font", "outline", "outline_width", "shadow", "shadow_offset", "shadow_blur", "glow", "gradient", "bold", "italic", "letter_spacing", "kerning", "underline", "strikethrough", "transition", "transition_effect",
    "transition_duration",
];

/// New buttons on a menu, not yet in their places: their ids, in the order of `steps`
pub fn put(data: &mut Json, menu: &str, steps: &[&Step]) -> Vec<String> {
    let Some(m) = menu_mut(data, menu) else { return vec![] };
    let pages = m.iter().find(|(k, _)| k == "pages").map_or(1, |(_, v)| whole(Some(v)).max(1));
    let there: Vec<Json> = m.iter().find(|(k, _)| k == "buttons").and_then(|(_, v)| v.as_arr()).cloned().unwrap_or_default();
    // (one of words that plays or opens something; a button that turns the page only where there is no other)
    let words = |b: &&Json| text(b, "image").is_empty() && !text(b, "label").is_empty() && !b.get("hidden").is_some_and(Json::truthy);
    let turns = |b: &&Json| text(b, "action").starts_with("page:");
    let last = there.iter().filter(words).filter(|b| !turns(b)).next_back().or_else(|| there.iter().rfind(words)).cloned();
    let turn = there.iter().filter(words).find(turns).cloned();
    let mut ids = vec![];
    for s in steps {
        // (NEXT and BACK are alike on every page)
        let like = turn.clone().filter(|_| s.what == "turn").or_else(|| last.clone());
        let id = button_id(m, &s.to);
        // (with a picture of what it plays, where the others have one)
        let shows = like.as_ref().filter(|_| s.to.starts_with("title:") || s.to.starts_with("chapter:")).and_then(|b| Some((b, b.get("thumbnail").filter(|t| t.truthy())?)));
        let by = shows.map_or((0, 0), |(b, t)| (whole(b.get("x")) - whole(t.get("x")), whole(b.get("y")) - whole(t.get("y"))));
        let (x, y) = (60.max(by.0 + 8), 100.max(by.1 + 8));
        let mut b = vec![("id".to_string(), Json::str(&id)), ("label".into(), Json::str(&s.label)), ("x".into(), Json::Int(x)), ("y".into(), Json::Int(y)), ("action".into(), Json::str(&s.to))];
        if let Some((_, Json::Obj(t))) = shows {
            let mut t: Vec<(String, Json)> = t.iter().filter(|(k, _)| k != "time" && k != "offset").cloned().collect();
            json::set(&mut t, "x", Json::Int(x - by.0));
            json::set(&mut t, "y", Json::Int(y - by.1));
            b.push(("thumbnail".into(), Json::Obj(t)));
        }
        if let Some(like) = &like {
            b.extend(LOOK.iter().filter_map(|k| like.get(k).map(|v| (k.to_string(), v.clone()))));
            if like.get("highlight").and_then(Json::as_str).is_some_and(|h| h != "drawn" && h != "shape") {
                b.push(("highlight".into(), like.get("highlight").cloned().unwrap_or(Json::Null)));
            }
        }
        if pages > 1 {
            b.push(("page".into(), Json::Int(s.page.max(1))));
        }
        match m.iter_mut().find(|(k, _)| k == "buttons") {
            Some((_, Json::Arr(all))) => all.push(Json::Obj(b)),
            _ => json::set(m, "buttons", Json::Arr(vec![Json::Obj(b)])),
        }
        ids.push(id);
    }
    ids
}

// -- a place for a new button ----------------------------------------------------------------------

type Rect = [i64; 4];

/// A button as it is drawn, from its x and the baseline of its words: its left, its top, and how wide and high it is.
/// `rise`: how far over the baseline its y is, so that rows of capitals and of kanji stand evenly.
#[derive(Clone, Copy, Debug)]
struct Body {
    dx: i64,
    dy: i64,
    w: i64,
    h: i64,
    rise: i64,
}

impl Body {
    fn at(&self, x: i64, base: i64) -> Rect {
        [x + self.dx, base + self.dy, x + self.dx + self.w, base + self.dy + self.h]
    }
}

fn meet(a: &Rect, b: &Rect, gap: i64) -> bool {
    a[0] < b[2] + gap && b[0] < a[2] + gap && a[1] < b[3] + gap && b[1] < a[3] + gap
}

fn within(a: &Rect, b: &Rect) -> bool {
    a[0] >= b[0] && a[1] >= b[1] && a[2] <= b[2] && a[3] <= b[3]
}

/// Where a new button is, and how it is written there
#[derive(Clone, Debug)]
pub struct Spot {
    pub x: i64,
    pub y: i64,
    pub size: i64,
    pub label: String,
}

/// A page of a menu with what is on it
pub struct Board {
    /// what may be used of the picture
    safe: Rect,
    taken: Vec<Rect>,
    /// the buttons that are there: (x, baseline) and what they cover
    old: Vec<((i64, i64), Rect)>,
    /// `old` is of the menu's first page: how its list is laid out, and nothing that is in the way here
    like: bool,
}

const GAP: i64 = 6;

/// The rows a person reads as one list: the first of the longest run among these, its last, and the step between them
/// (0: there is one row). What stands far from the others, as a way back at the foot does, is none of it.
fn run_of(mut rows: Vec<i64>, height: i64) -> (i64, i64, i64) {
    rows.sort_unstable();
    let far = (height + GAP + 2) * 22 / 10;
    let mut runs: Vec<Vec<i64>> = vec![];
    for y in rows {
        match runs.last_mut().filter(|r| y - r[r.len() - 1] <= far) {
            Some(r) => r.push(y),
            None => runs.push(vec![y]),
        }
    }
    // (of runs as long as each other the first)
    let run = runs.into_iter().rev().max_by_key(Vec::len).unwrap_or_default();
    let step = run.windows(2).map(|w| w[1] - w[0]).filter(|d| *d > 8).min().unwrap_or(0);
    (run.first().copied().unwrap_or(0), run.last().copied().unwrap_or(0), step)
}

/// new buttons in the size of the others, else smaller ones
const SIZES: [f64; 3] = [1.0, 0.85, 0.72];

fn int(v: &Json) -> i64 {
    v.f().round() as i64
}

/// What each of these buttons covers, drawn where they say
fn bodies(mb: &mut MenuBuilder, menu: &Menu, buttons: &[Button]) -> Result<Vec<Body>> {
    if buttons.is_empty() {
        return Ok(vec![]);
    }
    let m = Menu { buttons: buttons.to_vec(), themed_width: false, ..menu.clone() };
    // (measured one over another, which a disc refuses)
    let geoms = mb.layout(&m, Some(&mut vec![]))?;
    Ok(geoms
        .iter()
        .zip(buttons)
        .map(|(g, b)| {
            let rise = mb.rise(b);
            Body { dx: g.rect[0] - int(&b.x), dy: g.rect[1] - int(&b.y) - rise, w: g.rect[2] - g.rect[0], h: g.rect[3] - g.rect[1], rise }
        })
        .collect())
}

fn sized(b: &Button, size: i64, label: &str) -> Button {
    Button { size: Json::Int(size), label: Json::str(label), ..b.clone() }
}

/// A button that goes to another page of its menu, as the disc has it
fn turned_to(menu: &Menu, b: &Button) -> bool {
    let base = |id: &str| id.split('~').next().unwrap_or("").to_string();
    b.action.strip_prefix("menu:").is_some_and(|m| base(m.split(':').next().unwrap_or("")) == base(&menu.id))
}

impl Board {
    /// The page as it is, without the buttons in `new`
    pub fn new(mb: &mut MenuBuilder, menu: &Menu, new: &[String]) -> Result<Board> {
        let (w, h) = (mb.w(), mb.h());
        let there: Vec<Button> = menu.buttons.iter().filter(|b| !new.contains(&b.id)).cloned().collect();
        let old = bodies(mb, menu, &there)?;
        let place = |b: &Button, body: &Body| (int(&b.x), int(&b.y) + body.rise);
        let old: Vec<((i64, i64), Rect)> = there.iter().zip(&old).map(|(b, body)| (place(b, body), body.at(place(b, body).0, place(b, body).1))).collect();
        let mut taken: Vec<Rect> = old.iter().map(|o| o.1).collect();
        // (the ways between the pages stand at the foot, whatever the list is like)
        let old = old.into_iter().zip(&there).filter(|(_, b)| !b.action.starts_with("page:") && !turned_to(menu, b)).map(|(o, _)| o).collect();
        for (i, t) in menu.texts.iter().enumerate().filter(|(_, t)| t.text.truthy()) {
            // (words that cannot be drawn are said by the check)
            if let Some(b) = mb.glyphs(&format!("{}.text{i}", menu.id), &t.text.to_str(), El::Text(t)).ok().and_then(|m| m.bbox()) {
                taken.push([b.0, b.1, b.2, b.3]);
            }
        }
        for i in &menu.images {
            let (pw, ph) = (int(&i.w), int(&i.h));
            // (a picture behind it all is no obstacle)
            if pw > 0 && ph > 0 && pw * ph * 3 < w * h {
                taken.push([int(&i.x), int(&i.y), int(&i.x) + pw, int(&i.y) + ph]);
            }
        }
        Ok(Board { safe: [w / 20, h / 20, w - w / 20, h - h / 20], taken, old, like: false })
    }

    fn free(&self, r: &Rect, area: &Rect) -> bool {
        within(r, area) && !self.taken.iter().any(|t| meet(r, t, GAP))
    }

    /// The panel the buttons lie on, else what may be used of the picture
    fn areas(&self, menu: &Menu) -> Vec<Rect> {
        let panel = menu
            .shapes
            .iter()
            .map(|s| [int(&s.x), int(&s.y), int(&s.x) + int(&s.w), int(&s.y) + int(&s.h)])
            .filter(|r| !self.old.is_empty() && self.old.iter().all(|o| within(&o.1, r)) && r[2] - r[0] > 40)
            .min_by_key(|r| (r[2] - r[0]) * (r[3] - r[1]));
        let inside = panel.map(|r| [r[0].max(self.safe[0]) + 4, r[1].max(self.safe[1]) + 4, r[2].min(self.safe[2]) - 4, r[3].min(self.safe[3]) - 4]);
        inside.into_iter().chain([self.safe]).collect()
    }

    /// A place for each of `new` (its x and baseline), in the order they come, going on as the buttons there are laid out: down their
    /// column and then beside it, or along their row and then under it. None where one finds no place.
    fn places(&self, new: &[Body], area: &Rect, all: bool) -> Option<Vec<(i64, i64)>> {
        let mut board = Board { safe: self.safe, taken: self.taken.clone(), old: vec![], like: false };
        let near = |a: i64, b: i64| (a - b).abs() <= 8;
        let tallest = new.iter().map(|b| b.h).max().unwrap_or(0);
        // the column with the most buttons, the leftmost of them, and the row with the most
        let column = |x: i64| self.old.iter().filter(|o| near(o.0 .0, x)).collect::<Vec<_>>();
        let row = |y: i64| self.old.iter().filter(|o| near(o.0 .1, y)).collect::<Vec<_>>();
        let col = self.old.iter().map(|o| column(o.0 .0)).max_by_key(|c| (c.len(), -c[0].0 .0));
        let line = self.old.iter().map(|o| row(o.0 .1)).max_by_key(|r| (r.len(), r[0].0 .1));
        let (first, end, step) = col.as_ref().map_or((0, 0, 0), |c| run_of(c.iter().map(|o| o.0 .1).collect(), c.iter().map(|o| o.1[3] - o.1[1]).max().unwrap_or(0)));
        let down = step.max(tallest + GAP + 2);
        let mut out = vec![];
        if let (Some(line), true) = (&line, line.as_ref().map_or(0, Vec::len) > col.as_ref().map_or(0, Vec::len)) {
            let mut xs: Vec<i64> = line.iter().map(|o| o.0 .0).collect();
            xs.sort_unstable();
            let mut rects: Vec<Rect> = line.iter().map(|o| o.1).collect();
            rects.sort_unstable();
            let gap = rects.windows(2).map(|w| w[1][0] - w[0][2]).filter(|g| *g > 0).min().unwrap_or(24).clamp(GAP + 2, 60);
            let (left, end) = (xs[0], rects[rects.len() - 1][2]);
            let y0 = if self.like { self.old.iter().map(|o| o.0 .1).min().unwrap() } else { line[0].0 .1 };
            // (a row that goes on says where the next one's left edge is, the others where a button is)
            let goes_on = |y: i64| y == y0 && !self.like;
            let mut rows = vec![(y0, if self.like { left } else { end + gap })];
            rows.extend((1..40).map(|k| (y0 + k * down, left)).take_while(|(y, _)| *y < area[3]));
            rows.extend((1..40).map(|k| (y0 - k * down, left)).take_while(|(y, _)| *y > area[1]));
            'each: for b in new {
                for (y, x) in rows.iter_mut() {
                    let mut at = if goes_on(*y) { *x - b.dx } else { *x };
                    while at + b.dx + b.w <= area[2] {
                        at = xs.iter().copied().find(|x| (x - at).abs() <= 14).unwrap_or(at);
                        let r = b.at(at, *y);
                        if board.free(&r, area) {
                            board.taken.push(r);
                            *x = if goes_on(*y) { r[2] + gap } else { r[2] + gap - b.dx };
                            out.push((at, *y));
                            continue 'each;
                        }
                        at = board.taken.iter().filter(|t| meet(&r, t, GAP)).map(|t| t[2] + gap - b.dx).max().unwrap_or(at + 8).max(at + 15);
                    }
                }
                if all {
                    return None;
                }
                return Some(out);
            }
            return Some(out);
        }
        let (x0, top, last) = match &col {
            // (in line with the list, from the topmost button on)
            Some(c) => (c[0].0 .0, first - (first - c.iter().map(|o| o.0 .1).min().unwrap()) / down * down, if self.like { i64::MIN } else { end }),
            None => {
                let dy = new.first().map_or(0, |b| b.dy);
                let dx = new.first().map_or(0, |b| b.dx);
                (area[0] + (area[2] - area[0]) / 12 - dx, area[1] + (area[3] - area[1]) / 5 - dy, i64::MIN)
            }
        };
        // each column with how far to the right it goes (where the first is short, its gaps come after what is under it)
        let mine: Vec<&Rect> = col.iter().flatten().filter(|_| !self.like).map(|o| &o.1).collect();
        let left = mine.iter().map(|r| r[0]).min().unwrap_or(area[0]);
        let mut cols = vec![(x0, mine.iter().map(|r| r[2]).max().unwrap_or(area[0]))];
        'one: for (i, b) in new.iter().enumerate() {
            let mut c = 0;
            loop {
                if c == cols.len() {
                    let widest = new[i..].iter().map(|b| b.w).max().unwrap_or(0);
                    let (beside, before) = (cols[c - 1].1 + 24, left - 24 - widest);
                    if beside + b.w <= area[2] {
                        cols.push((beside - b.dx, beside));
                    } else if before >= area[0] && cols.iter().all(|x| x.0 > before) {
                        cols.push((before - b.dx, before));
                    } else if all {
                        return None;
                    } else {
                        return Some(out);
                    }
                }
                let rows = (0..60).map(|k| top + k * down).take_while(|y| y + b.dy + b.h <= area[3]);
                let ys: Vec<i64> = if c == 0 && last > i64::MIN {
                    let under = (1..60).map(|k| last + k * down).take_while(|y| y + b.dy + b.h <= area[3]);
                    under.chain(rows).collect()
                } else {
                    rows.collect()
                };
                for y in ys {
                    let r = b.at(cols[c].0, y);
                    if board.free(&r, area) {
                        board.taken.push(r);
                        cols[c].1 = cols[c].1.max(r[2]);
                        out.push((cols[c].0, y));
                        continue 'one;
                    }
                }
                c += 1;
                if c > 12 {
                    return if all { None } else { Some(out) };
                }
            }
        }
        Some(out)
    }
}

/// Labels no wider than `most`: a longer one is cut, and ends in "…"
fn cut(mb: &mut MenuBuilder, menu: &Menu, buttons: &mut [Button], most: &[i64]) -> Result<Vec<Body>> {
    let mut body = bodies(mb, menu, buttons)?;
    for _ in 0..5 {
        let mut again = false;
        for (i, b) in buttons.iter_mut().enumerate() {
            let label = b.label.to_str();
            let n = label.chars().count();
            if body[i].w > most[i] && n > 2 {
                let keep = ((n as f64 * most[i] as f64 / body[i].w as f64).floor() as usize).clamp(1, n - 2);
                b.label = Json::Str(format!("{}…", label.chars().take(keep).collect::<String>().trim_end_matches(['…', ' ', '　'])));
                again = true;
            }
        }
        if !again {
            break;
        }
        body = bodies(mb, menu, buttons)?;
    }
    Ok(body)
}

/// How new buttons are set out
#[derive(Clone, Copy, Debug, Default)]
pub struct How {
    /// every one of them or none; else as many as fit
    pub all: bool,
    /// cut the names rather than leave one out
    pub tight: bool,
    /// they go on from the page before, in the size they have there
    pub same: bool,
}

/// Places for the new buttons of one page. `first`: the menu's first page, whose list goes on here where this page has
/// none yet.
pub fn place(mb: &mut MenuBuilder, menu: &Menu, new: &[String], first: Option<&Menu>, how: How) -> Result<Vec<Spot>> {
    let mut board = Board::new(mb, menu, new)?;
    if let (Some(first), true) = (first.filter(|m| m.id != menu.id), board.old.is_empty()) {
        board.old = Board::new(mb, first, &[])?.old;
        board.like = true;
    }
    let buttons: Vec<Button> = new.iter().filter_map(|id| menu.buttons.iter().find(|b| b.id == *id)).cloned().collect();
    if buttons.is_empty() {
        return Ok(vec![]);
    }
    let areas = board.areas(menu);
    let spots = |at: Vec<(i64, i64)>, bs: &[Button], body: &[Body]| at.into_iter().zip(bs).zip(body).map(|(((x, base), b), o)| Spot { x, y: base - o.rise, size: int(&b.size), label: b.label.to_str() }).collect::<Vec<Spot>>();
    let size = |b: &Button, f: f64| ((int(&b.size) as f64 * f).round() as i64).max(8.min(int(&b.size)));
    // whole words in the size of the others, or smaller, in as many columns as they need. Only what is longer than a
    // line is cut, and where not all find a place the rest goes on to a page more: a name is read there as a whole.
    let x0 = board.old.iter().map(|o| o.1[0]).min();
    // Buttons with pictures keep their size, and their words are as wide as the others'.
    let pictures = buttons.iter().any(|b| b.thumb.is_some());
    let widest = board.old.iter().map(|o| o.1[2] - o.1[0]).max().unwrap_or(0);
    let mut most: Vec<Spot> = vec![];
    for a in &areas {
        let line = a[2] - x0.unwrap_or(a[0]).max(a[0]);
        // (size, the width words are cut to, how many may be cut, whether as many as fit will do)
        let ways = if pictures {
            vec![(1.0, widest, MOST, true), (1.0, i64::MAX, 0, true)]
        } else {
            const ANY: i64 = i64::MAX;
            let two = |f: f64| [(f, line / 2 - 24, MOST, true), (f, line / 3 - 24, MOST, true)];
            let mut ways = vec![(1.0, ANY, 0, false)];
            if how.same {
                ways.extend(two(1.0).into_iter().filter(|_| how.tight));
                ways.push((1.0, line, MOST, true));
            } else {
                // (one name far longer than the rest: the others keep their size)
                ways.extend([(0.85, ANY, 0, false), (0.72, ANY, 0, false), (1.0, line, 1.max(buttons.len() / 4), false)]);
                ways.extend(two(0.72).into_iter().filter(|_| how.tight));
                ways.extend([(0.85, line, 0, true), (0.72, line, 0, true), (0.85, line, MOST, true)]);
            }
            ways
        };
        for (f, limit, some, part) in ways {
            let mut bs: Vec<Button> = buttons.iter().map(|b| sized(b, size(b, f), &b.label.to_str())).collect();
            let mut body = bodies(mb, menu, &bs)?;
            let long = body.iter().filter(|b| b.w > limit).count();
            if long > some || limit < 40 {
                continue;
            }
            if long > 0 {
                body = cut(mb, menu, &mut bs, &vec![limit; buttons.len()])?;
                // (names that begin alike are not to be told apart any more)
                let alike = |i: usize, k: usize| bs[i].label == bs[k].label && buttons[i].label != buttons[k].label;
                if !how.tight && (0..bs.len()).any(|i| (i + 1..bs.len()).any(|k| alike(i, k))) {
                    continue;
                }
            }
            if let Some(at) = board.places(&body, a, true) {
                return Ok(spots(at, &bs, &body));
            }
            // (the first way that sets some of them; where names are cut to get them in, the one that sets the most)
            if !how.all && part && (how.tight || most.is_empty()) {
                let at = board.places(&body, a, false).unwrap_or_default();
                if most.len() < at.len() {
                    most = spots(at, &bs, &body);
                }
            }
        }
    }
    Ok(if how.all { vec![] } else { most })
}

/// The way to another page of a menu, or out of it, at the foot of the picture: on the right what goes on, on the left
/// what goes back. Where there is something already, the nearest place beside or above it.
pub fn at_foot(mb: &mut MenuBuilder, menu: &Menu, new: &[String], to: &str) -> Result<Vec<Spot>> {
    let mut board = Board::new(mb, menu, new)?;
    let a = board.safe;
    let mut out = vec![];
    for id in new {
        let Some(b) = menu.buttons.iter().find(|b| b.id == *id).cloned() else { continue };
        let mut found = None;
        for f in SIZES {
            let b = sized(&b, ((int(&b.size) as f64 * f).round() as i64).max(8.min(int(&b.size))), &b.label.to_str());
            let body = bodies(mb, menu, std::slice::from_ref(&b))?[0];
            let (foot, inset) = (a[3] - (a[3] - a[1]) / 12, (a[2] - a[0]) / 16);
            let xs: Vec<i64> = (0..80).map(|k| k * 8).collect();
            let at = (0..40).map(|k| foot - k * 8).flat_map(|y| {
                xs.iter().map(move |d| if to == "page:next" { (a[2] - inset - body.w - body.dx - d, y) } else { (a[0] + inset - body.dx + d, y) })
            });
            found = at.map(|(x, y)| (x, y, body.at(x, y))).find(|(_, _, r)| board.free(r, &a)).map(|(x, y, r)| (Spot { x, y: y - body.rise, size: int(&b.size), label: b.label.to_str() }, r));
            if found.is_some() {
                break;
            }
        }
        let Some((s, r)) = found else { return Ok(out) };
        board.taken.push(r);
        out.push(s);
    }
    Ok(out)
}

/// The menu with `n` pages: what it has of buttons is on its first where nothing was said
pub fn paged(data: &mut Json, menu: &str, n: i64) {
    let Some(m) = menu_mut(data, menu) else { return };
    if let Some((_, Json::Arr(all))) = m.iter_mut().find(|(k, _)| k == "buttons").filter(|_| n == 2) {
        for b in all {
            if let Json::Obj(b) = b {
                if !b.iter().any(|(k, _)| k == "page") {
                    json::set(b, "page", Json::Int(1));
                }
            }
        }
    }
    json::set(m, "pages", Json::Int(n));
}

/// These buttons after all others: a page that opens is on the first of its buttons, which is a name, not the way back
pub fn at_the_end(data: &mut Json, menu: &str, ids: &[String]) {
    if let Some((_, Json::Arr(all))) = menu_mut(data, menu).and_then(|m| m.iter_mut().find(|(k, _)| k == "buttons")) {
        let (mut on, last): (Vec<Json>, Vec<Json>) = std::mem::take(all).into_iter().partition(|b| !ids.contains(&text(b, "id")));
        on.extend(last);
        *all = on;
    }
}

/// The menu without these of its buttons
pub fn without(data: &mut Json, menu: &str, gone: &[String]) {
    if let Some((_, Json::Arr(all))) = menu_mut(data, menu).and_then(|m| m.iter_mut().find(|(k, _)| k == "buttons")) {
        all.retain(|b| !gone.contains(&text(b, "id")));
    }
}

/// The buttons of a page that got other words, fitted where they stand: beside them is what was there before
pub fn fit(mb: &mut MenuBuilder, menu: &Menu, renamed: &[String]) -> Result<Vec<Spot>> {
    let board = Board::new(mb, menu, renamed)?;
    let mut bs: Vec<Button> = renamed.iter().filter_map(|id| menu.buttons.iter().find(|b| b.id == *id)).cloned().collect();
    if bs.is_empty() {
        return Ok(vec![]);
    }
    let edge = mb.w() - 8;
    // (how far to the right each may go: to the next thing beside it, another of these included)
    let room = |body: &[Body], bs: &[Button]| -> Vec<i64> {
        let mine: Vec<Rect> = body.iter().zip(bs).map(|(b, x)| b.at(int(&x.x), int(&x.y) + b.rise)).collect();
        mine.iter()
            .enumerate()
            .map(|(i, r)| {
                let beside = |t: &Rect| t[0] > r[0] + 8 && t[1] < r[3] && r[1] < t[3];
                let others = mine.iter().enumerate().filter(|(j, _)| *j != i).map(|(_, t)| t);
                let to = board.taken.iter().chain(others).filter(|t| beside(t)).map(|t| t[0] - GAP).min().unwrap_or(edge).min(edge);
                (to - r[0]).max(24)
            })
            .collect()
    };
    let first: Vec<i64> = bs.iter().map(|b| int(&b.size)).collect();
    let mut body = drawn(mb, menu, &bs)?;
    for f in SIZES {
        for (b, s) in bs.iter_mut().zip(&first) {
            b.size = Json::Int(((*s as f64 * f).round() as i64).max(8.min(*s)));
        }
        body = drawn(mb, menu, &bs)?;
        if body.iter().zip(room(&body, &bs)).all(|(b, r)| b.w <= r) {
            break;
        }
    }
    let most = room(&body, &bs);
    if body.iter().zip(&most).any(|(b, r)| b.w > *r) {
        cut(mb, menu, &mut bs, &most)?;
    }
    Ok(bs.iter().map(|b| Spot { x: int(&b.x), y: int(&b.y), size: int(&b.size), label: b.label.to_str() }).collect())
}

/// As `bodies`, for buttons that may stand near the edge of the picture: measured away from it
fn drawn(mb: &mut MenuBuilder, menu: &Menu, buttons: &[Button]) -> Result<Vec<Body>> {
    let away: Vec<Button> = buttons.iter().map(|b| if b.thumb.is_some() { b.clone() } else { Button { x: Json::Int(40), y: Json::Int(100), ..b.clone() } }).collect();
    bodies(mb, menu, &away)
}

/// How many buttons one page takes
pub fn most_on(p: &Project) -> usize {
    if matches!(p.disc.format.as_str(), Some("bluray" | "uhd" | "avchd")) {
        MOST
    } else {
        videots::menu_buttons_most(p) as usize
    }
}
