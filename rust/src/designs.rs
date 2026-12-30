//! The twelve designs of menus: read, filled with a disc's titles, words and pictures, and changed for one another
//! (DECISIONS §494).
//!
//! A design is data (oncemore/designs.json), on the grid every menu has: 720 wide, 480 high, words between x 84 and
//! 636 and y 48 and 432. `fill` writes nothing and starts no program, so the card a person sees and the menu that is
//! made are the same JSON. Places of words are given as the line they stand on (`base`), and worked out for the font.

use std::cell::RefCell;
use std::collections::HashMap;
use std::rc::Rc;

use crate::build::join;
use crate::errors::{oncemore, Result};
use crate::fontfaces::Font;
use crate::json::{self, Json};
use crate::looks::{self, Palette};
use crate::model::Project;
use crate::stills::{self, obj, Look};
use crate::work::Cx;
use crate::{fontcheck, typeset};

const DESIGNS: &str = include_str!("../../oncemore/designs.json");
pub const OCCASIONS: [&str; 9] = ["recital", "wedding", "travel", "birthday", "graduation", "film", "sport", "seasons", "company"];
/// No words above this line of 480 (title-safe)
const TOP: f64 = 49.0;

pub fn all() -> Vec<Json> {
    let d = json::parse(DESIGNS).expect("designs.json");
    d.get("designs").and_then(Json::as_arr).cloned().unwrap_or_default()
}

pub fn named(id: &str) -> Result<Json> {
    match all().into_iter().find(|d| text(d, "id") == id) {
        Some(d) => Ok(d),
        None => oncemore(
            "OncemoreError",
            format!("There is no design \"{id}\"."),
            vec![("code", Json::str("design_unknown")), ("hint", Json::str("oncemore design list names them."))],
        ),
    }
}

/// The folder of the fonts the designs use: beside the page, wherever that is served from
pub fn fonts_dir() -> String {
    crate::gui::sys::resources().map_or_else(|| join(&crate::gui::static_dir(), "../../fonts"), |d| join(&d, "app/oncemore/fonts"))
}

/// The fonts there are, by name
pub fn font_names() -> Vec<String> {
    let mut v: Vec<String> = std::fs::read_dir(fonts_dir())
        .map(|d| d.flatten().filter_map(|e| e.file_name().to_string_lossy().strip_suffix(".ttf").map(String::from)).collect())
        .unwrap_or_default();
    v.sort();
    v
}

// -- reading the data ---------------------------------------------------------------------------

fn text(v: &Json, k: &str) -> String {
    let s = v.get(k).and_then(Json::as_str).unwrap_or("");
    // (words that are drawn: a design's font has "ガ", and not "カ" and its mark by itself; §546)
    if matches!(k, "name" | "label" | "text") { crate::unicode::whole(s) } else { s.to_string() }
}

fn num(v: &Json, k: &str, other: f64) -> f64 {
    v.get(k).filter(|x| !matches!(x, Json::Null)).map_or(other, Json::f)
}

fn whole(v: &Json) -> Option<i64> {
    match v {
        Json::Int(n) => Some(*n),
        _ => None,
    }
}

fn list(v: &Json, k: &str) -> Vec<Json> {
    v.get(k).and_then(Json::as_arr).cloned().unwrap_or_default()
}

fn rect(v: &Json, k: &str) -> Option<[f64; 4]> {
    let a = v.get(k)?.as_arr()?;
    (a.len() == 4).then(|| [a[0].f(), a[1].f(), a[2].f(), a[3].f()])
}

fn int(v: f64) -> Json {
    Json::Int(v.round() as i64)
}

fn is_ja(text: &str) -> bool {
    text.chars().any(|c| c as u32 > 0x2E7F)
}

// -- what a design is filled with ----------------------------------------------------------------

/// One picture there is to use
#[derive(Clone, Debug)]
pub struct Picture {
    pub title: String,
    pub time: f64,
    pub score: f64,
    pub look: Look,
    /// a file of the project in place of a scene (the person's own picture)
    pub file: Option<String>,
}

impl Picture {
    pub fn path(&self) -> String {
        self.file.clone().unwrap_or_else(|| format!("media/stills/{}", stills::file_name(&self.title, self.time)))
    }
}

/// What the person says, and what a change of design brings along
#[derive(Clone, Debug, Default)]
pub struct Words {
    pub heading: String,
    pub sub: String,
    pub lang: String,
    /// chapter pages for the titles with two chapters or more
    pub chapters: bool,
    /// the three colours chosen by hand, over those of the pictures
    pub colors: Vec<(String, String)>,
    pub view: Option<String>,
    /// the first of `pictures` was chosen, not guessed
    pub picked: bool,
    /// the id of the top menu, when it is there already
    pub top: Option<String>,
    /// the menus there are, whose buttons and own things are kept
    pub old: Option<Old>,
}

/// What a change of design keeps
#[derive(Clone, Debug, Default)]
pub struct Old {
    /// the menus of the set, with the part each is
    members: Vec<(String, Json)>,
    /// every button of theirs that a design placed, the first of each action
    buttons: Vec<Json>,
    /// titles that no button leads to get one
    add: bool,
    /// one menu alone
    only: bool,
}

pub struct Set {
    pub menus: Vec<Json>,
    pub disc: Json,
    pub titles: Vec<(String, Json)>,
    pub files: Vec<Json>,
    pub fonts: Vec<String>,
    pub notes: Vec<Json>,
    pub score: f64,
    /// menus of the set there was that the new one has no need of
    pub gone: Vec<String>,
}

impl Set {
    pub fn to_json(&self) -> Json {
        obj(vec![
            ("menus", Json::Arr(self.menus.clone())),
            ("disc", self.disc.clone()),
            ("titles", Json::Obj(self.titles.clone())),
            ("files", Json::Arr(self.files.clone())),
            ("fonts", Json::Arr(self.fonts.iter().map(|f| Json::str(f)).collect())),
            ("notes", Json::Arr(self.notes.clone())),
            ("gone", Json::Arr(self.gone.iter().map(|g| Json::str(g)).collect())),
            ("score", Json::Float((self.score * 1000.0).round() / 1000.0)),
        ])
    }
}

/// The fonts, opened once for all designs
#[derive(Default)]
pub struct Fonts {
    dir: String,
    open: RefCell<HashMap<String, Option<Rc<Font>>>>,
    cover: RefCell<HashMap<String, Rc<fontcheck::Coverage>>>,
}

impl Fonts {
    pub fn new() -> Fonts {
        Fonts { dir: fonts_dir(), ..Default::default() }
    }
    fn path(&self, name: &str) -> String {
        if name.contains('/') {
            name.to_string()
        } else {
            join(&self.dir, &format!("{name}.ttf"))
        }
    }
    fn get(&self, name: &str) -> Option<Rc<Font>> {
        self.open.borrow_mut().entry(name.to_string()).or_insert_with(|| Font::open(&self.path(name)).ok().map(Rc::new)).clone()
    }
    fn lacks(&self, name: &str, text: &str) -> Vec<char> {
        let mut c = self.cover.borrow_mut();
        let cover = c.entry(name.to_string()).or_insert_with(|| Rc::new(fontcheck::coverage(&self.path(name)).unwrap_or_else(|_| fontcheck::Coverage::new(vec![]))));
        let mut v: Vec<char> = text.chars().filter(|c| !c.is_whitespace() && !cover.contains(*c as u32)).collect();
        v.sort_unstable();
        v.dedup();
        v
    }
}

/// A disc's titles and playlists as buttons say them
#[derive(Clone, Debug)]
struct Entry {
    id: String,
    label: String,
    action: String,
    /// the button there was, with everything a person gave it
    own: Option<Json>,
}

fn entry(id: &str, label: &str, action: &str) -> Entry {
    Entry { id: id.into(), label: label.into(), action: action.into(), own: None }
}

struct Say {
    ja: bool,
}

impl Say {
    fn of(&self, k: &str) -> &'static str {
        let (en, ja) = match k {
            "play" => ("Play", "再生"),
            "all" => ("Play all", "はじめから再生"),
            "titles" => ("All titles", "タイトル一覧"),
            "chapters" => ("Chapters", "チャプター"),
            "setup" => ("Audio and subtitles", "音声・字幕"),
            "setup_audio" => ("Audio", "音声"),
            "setup_subs" => ("Subtitles", "字幕"),
            "sound" => ("Audio", "音声"),
            "words" => ("Subtitles", "字幕"),
            "off" => ("No subtitles", "字幕なし"),
            "back" => ("Back", "もどる"),
            "prev" => ("Previous", "前へ"),
            "next" => ("Next", "次へ"),
            _ => ("", ""),
        };
        if self.ja {
            ja
        } else {
            en
        }
    }
    fn words(&self) -> Vec<&'static str> {
        ["play", "all", "titles", "chapters", "setup", "setup_audio", "setup_subs", "back", "prev", "next", "off"].iter().map(|k| self.of(k)).collect()
    }
    fn language(&self, code: &str) -> Option<&'static str> {
        let (en, ja) = match code.get(..2)? {
            "ja" => ("Japanese", "日本語"),
            "en" => ("English", "英語"),
            "zh" => ("Chinese", "中国語"),
            "ko" => ("Korean", "韓国語"),
            "fr" => ("French", "フランス語"),
            "de" => ("German", "ドイツ語"),
            "es" => ("Spanish", "スペイン語"),
            "it" => ("Italian", "イタリア語"),
            "pt" => ("Portuguese", "ポルトガル語"),
            _ => return None,
        };
        Some(if self.ja { ja } else { en })
    }
}

/// Everything one filling needs
struct Fill<'a> {
    design: &'a Json,
    project: &'a Json,
    pictures: &'a [Picture],
    words: &'a Words,
    fonts: &'a Fonts,
    say: Say,
    /// lines of the menu for one of 480
    k: f64,
    /// the grid's units for a pixel of the picture as it is seen
    squeeze: f64,
    colors: HashMap<String, String>,
    used: Vec<usize>,
    set_fonts: Vec<String>,
    notes: Vec<Json>,
    cut: usize,
}

/// The heading a disc gives by itself: its only title's name, else the disc's
pub fn heading_of(project: &Json) -> String {
    let titles = list(project, "titles");
    let disc = project.get("disc").cloned().unwrap_or(Json::Null);
    let named = |v: &Json| text(v, "name");
    if titles.len() == 1 && !named(&titles[0]).is_empty() {
        return named(&titles[0]);
    }
    let name = named(&disc);
    if name.is_empty() {
        text(&disc, "label").replace('_', " ")
    } else {
        name
    }
}

fn free_id(want: &str, taken: &[String]) -> String {
    let mut n = 1;
    let mut id = want.to_string();
    while taken.contains(&id) {
        n += 1;
        id = format!("{want}{n}");
    }
    id
}

/// The shape of a disc's picture, as `menu.design.shape` notes it
fn shape_of(project: &Json) -> String {
    let disc = project.get("disc").cloned().unwrap_or(Json::Null);
    let of = |k: &str, other: &str| Some(text(&disc, k)).filter(|v| !v.is_empty()).unwrap_or_else(|| other.into());
    format!("{} {}", of("standard", "NTSC"), of("aspect", "16:9"))
}

/// How well a design goes with these pictures and titles, for the order of the cards when no occasion is chosen
fn suits(design: &Json, titles: usize, pictures: &[Picture], best: f64) -> f64 {
    let mut v = best;
    let upright = pictures.iter().filter(|p| p.look.inside[2] * p.look.img.w as f64 <= 0.9 * p.look.inside[3] * p.look.img.h as f64).count();
    let full = list(design, "views").iter().any(|v| v.get("background").is_some_and(|b| !matches!(b, Json::Null)));
    if full && upright * 2 > pictures.len() {
        v -= 0.3;
    }
    if text(design, "id") == "tracklist" {
        v += if titles >= 5 { 0.3 } else { -0.2 };
    }
    v
}

/// The colour of words on a light sky
const NIGHT: &str = "#16233F";

/// What a picture loses to the veil that light words over it would need, in a design that has one only when it must
/// (a clear sky keeps all of itself, light or dark)
fn veiled(view: &Json, (lo, hi): (f64, f64)) -> f64 {
    let spare = list(view, "layers").iter().any(|l| text(l, "is") == "spare");
    let sky = view.get("sky").is_some_and(Json::truthy) && looks::contrast(looks::light(looks::colour(NIGHT).0), lo) >= 4.8;
    if !spare || sky || hi <= 0.17 {
        return 0.0;
    }
    0.4 * (1.0 - 0.17 / hi)
}

/// fill(design, project, words, pictures): the menus of the design for this disc
pub fn fill(design: &Json, project: &Json, pictures: &[Picture], words: &Words, fonts: &Fonts) -> Result<Set> {
    filling(design, project, pictures, words, fonts).make()
}

fn filling<'a>(design: &'a Json, project: &'a Json, pictures: &'a [Picture], words: &'a Words, fonts: &'a Fonts) -> Fill<'a> {
    let disc = project.get("disc").cloned().unwrap_or(Json::Null);
    let lines = if text(&disc, "standard") == "PAL" { 576.0 } else { 480.0 };
    let shown = lines * if text(&disc, "aspect") == "4:3" { 4.0 / 3.0 } else { 16.0 / 9.0 };
    Fill {
        design,
        project,
        pictures,
        words,
        fonts,
        say: Say { ja: words.lang.starts_with("ja") },
        k: lines / 480.0,
        squeeze: 720.0 / shown,
        colors: HashMap::new(),
        used: vec![],
        set_fonts: vec![],
        notes: vec![],
        cut: 0,
    }
}

/// One line of words set: what it says and where
struct Set1 {
    json: Vec<(String, Json)>,
    top: f64,
    width: f64,
}

impl Fill<'_> {
    fn color(&self, name: &str) -> String {
        if name.starts_with('#') {
            return name.to_string();
        }
        self.colors.get(name).cloned().unwrap_or_else(|| "#FFFFFF".into())
    }

    fn resolve_colors(&mut self, view: &Json, main: Option<usize>) {
        let mut from: Vec<(&looks::Img, [f64; 4])> = vec![];
        let first = main.into_iter().chain((0..self.pictures.len()).filter(|i| Some(*i) != main));
        for i in first.take(4) {
            from.push((&self.pictures[i].look.img, self.pictures[i].look.inside));
        }
        // (a full picture's own colours are the menu's; the others only where several are shown)
        if self.view_background().is_some() {
            from.truncate(1);
        }
        let mut palette = Palette::of(&from);
        // (a veil blends with the shadows it lies on: a night sky's is blue, whatever the lamps are)
        if let (Some(_), Some((i, part))) = (self.view_background(), main.and_then(|i| self.under(view, i).map(|u| (i, u)))) {
            palette.shadows(&self.pictures[i].look.img, part);
        }
        let Some(Json::Obj(items)) = self.design.get("colors") else { return };
        for (k, v) in items {
            let own = v.as_str().map(String::from).unwrap_or_else(|| text(v, "own"));
            let found = palette.named(&text(v, "from"));
            let value = match found {
                Some(c) if v.as_str().is_none() => looks::mix(&own, &c, num(v, "mix", 1.0)),
                _ => own,
            };
            self.colors.insert(k.clone(), value);
        }
        let soft_is_accent = self.colors.get("soft") == self.colors.get("accent");
        for (k, v) in &self.words.colors {
            self.colors.insert(k.clone(), v.clone());
            if (k == "accent" && soft_is_accent) || (k == "ink" && !soft_is_accent) {
                self.colors.insert("soft".into(), v.clone());
            }
        }
    }

    fn view_background(&self) -> Option<usize> {
        list(self.design, "views").first()?.get("background").and_then(whole).map(|n| n as usize)
    }

    // -- words ----------------------------------------------------------------

    /// The font of a kind of words: the design's Latin one when it has every letter, else its Japanese one, else
    /// another of the designs', else none (the disc's own)
    fn font(&mut self, kind: &str, words: &str) -> (Option<String>, &'static str) {
        let set = self.design.get("fonts").and_then(|f| f.get(kind).or_else(|| f.get("item"))).cloned().unwrap_or(Json::Null);
        let (latin, ja) = (text(&set, "latin"), text(&set, "ja"));
        let order: Vec<(String, &'static str)> = if is_ja(words) { vec![(ja, "ja")] } else { vec![(latin, "latin"), (ja, "ja")] };
        for (name, script) in &order {
            if self.fonts.lacks(name, words).is_empty() {
                return (Some(name.clone()), script);
            }
        }
        let lacking: String = self.fonts.lacks(&order.last().unwrap().0, words).into_iter().take(8).collect();
        self.note("design_font_lacks", vec![("text", Json::str(words)), ("chars", Json::Str(lacking))]);
        for name in ["ZenKakuGothicNew-Bold", "ZenOldMincho-SemiBold", "DelaGothicOne-Regular"] {
            if self.fonts.lacks(name, words).is_empty() {
                return (Some(name.into()), "ja");
            }
        }
        (None, if is_ja(words) { "ja" } else { "latin" })
    }

    fn note(&mut self, code: &str, more: Vec<(&str, Json)>) {
        let mut v = vec![("code", Json::str(code))];
        v.extend(more);
        let v = obj(v);
        if !self.notes.contains(&v) {
            self.notes.push(v);
        }
    }

    fn metrics(&self, font: &Option<String>) -> Option<Rc<Font>> {
        self.fonts.get(font.as_deref().unwrap_or("ZenKakuGothicNew-Medium"))
    }

    /// How wide the words are on the grid
    fn width(&self, font: &Option<String>, words: &str, size: f64, space: f64) -> f64 {
        let Some(f) = self.metrics(font) else { return words.chars().count() as f64 * size * self.squeeze };
        let n = words.chars().count() as f64;
        f.offsets(words, size, space, true).map_or(n * size, |o| o.1) * self.squeeze
    }

    /// The top of the tallest letter over the line it stands on
    fn rise(&self, font: &Option<String>, words: &str, size: f64) -> f64 {
        let first = words.split('\n').next().unwrap_or("");
        let f = self.metrics(font);
        f.and_then(|f| f.ink_top(first).map(|t| t as f64 / f.upem as f64)).unwrap_or(0.8) * size
    }

    /// From one line of buttons to the next, so that what lights of one (its letters, the line under them and the
    /// room the disc leaves round them) ends before the next begins
    fn apart(&self, font: &Option<String>, labels: &[String], size: f64) -> f64 {
        let all: String = labels.concat();
        let (low, high) = self.metrics(font).and_then(|f| f.ink(&all).map(|(a, b)| (a as f64 / f.upem as f64, b as f64 / f.upem as f64))).unwrap_or((-0.25, 0.8));
        let hl = self.design.get("highlight").cloned().unwrap_or(Json::Null);
        let line = if text(&hl, "style") == "underline" { 3.0 + num(&hl, "width", 2.0) } else { 0.0 };
        (size * (high - low) + (line + 11.0) / self.k).ceil()
    }

    fn cut_to(&mut self, font: &Option<String>, words: &str, size: f64, space: f64, room: f64) -> String {
        if self.width(font, words, size, space) <= room {
            return words.to_string();
        }
        self.cut += 1;
        let c: Vec<char> = words.chars().collect();
        let mut n = c.len();
        while n > 1 {
            n -= 1;
            let s: String = c[..n].iter().collect::<String>().trim_end().to_string() + "…";
            if self.width(font, &s, size, space) <= room {
                return s;
            }
        }
        "…".into()
    }

    fn script_value(&self, spec: &Json, k: &str, script: &str, other: f64) -> f64 {
        spec.get(k).map_or(other, |v| if matches!(v, Json::Obj(_)) { num(v, script, other) } else { v.f() })
    }

    /// The heading or the small line at its place; `least`: a line higher than which nothing of it may stand
    fn line(&mut self, spec: &Json, kind: &str, role: &str, words: &str, base: Option<f64>, room: f64) -> Option<Set1> {
        let words = words.trim();
        if words.is_empty() {
            return None;
        }
        // (a place of one line takes the words of two in one)
        let one = words.split('\n').map(str::trim).collect::<Vec<_>>().join(if is_ja(words) { "　" } else { " " });
        let words = if num(spec, "lines", 1.0) < 2.0 { one.as_str() } else { words };
        let capitals = spec.get("caps").is_some_and(Json::truthy) && !is_ja(words);
        let words = if capitals { words.to_uppercase() } else { words.to_string() };
        let (font, script) = self.font(kind, &words);
        let range = spec.get("size").and_then(|s| s.get(script)).and_then(Json::as_arr).cloned().unwrap_or_default();
        let (most, least) = (range.first().map_or(20.0, Json::f), range.get(1).map_or(14.0, Json::f));
        let vertical = spec.get("vertical").is_some_and(Json::truthy);
        let lines = num(spec, "lines", 1.0) as usize;
        let gap = self.script_value(spec, "space", script, 0.0);
        let color = self.color(spec.get("color").and_then(Json::as_str).unwrap_or("ink"));
        let k = self.k;
        let mut e: Vec<(String, Json)> = vec![];
        let mut set = |key: &str, v: Json| json::set(&mut e, key, v);
        if vertical {
            let (x, y, h) = (num(spec, "x", 0.0), num(spec, "y", 72.0), num(spec, "h", 336.0));
            let n = words.chars().filter(|c| *c != '\n').count() as f64;
            let line: String = words.replace('\n', "　");
            let mut size = most;
            while size > least && n * (size + gap) - gap > h {
                size -= 1.0;
            }
            let fits = ((h + gap) / (size + gap)).floor().max(1.0) as usize;
            let line = if line.chars().count() > fits {
                self.cut += 1;
                line.chars().take(fits.saturating_sub(1)).collect::<String>() + "…"
            } else {
                line
            };
            let w = size * k * self.squeeze;
            for (key, v) in [("text", Json::Str(line)), ("x", int(x - w)), ("y", int(y * k)), ("size", int(size * k))] {
                set(key, v);
            }
            set("vertical", Json::Bool(true));
            if gap != 0.0 {
                set("letter_spacing", int(gap * k));
            }
            set("color", Json::Str(color));
            self.finish(&mut e, &font, role);
            return Some(Set1 { json: e, top: y, width: w });
        }
        let pitch = self.script_value(spec, "pitch", script, 1.2);
        let limit = |n: usize, size: f64, rise: f64| match (base, num(spec, "top", 0.0)) {
            (Some(b), t) if t == 0.0 => b - (n - 1) as f64 * pitch * size - rise >= TOP,
            _ => true,
        };
        let mut size = most;
        let mut found: Option<(String, f64)> = None;
        while found.is_none() && size >= least {
            // (letters far apart are for few of them)
            let wide = |s: &str| self.width(&font, s, size, gap);
            // (no word broken inside, a foreign one among Japanese words neither)
            let least_wide = typeset::widest(&words, &wide);
            let whole = least_wide <= room;
            let mut allowed = lines;
            if whole {
                let broken = typeset::wrap(&words, &wide, Some(room));
                let n = broken.split('\n').count();
                if words.contains('\n') {
                    allowed = allowed.max(words.split('\n').count().min(4));
                }
                let rise = self.rise(&font, &broken, size);
                // (words on two lines are smaller where they would hide the picture)
                let small = n < 2 || size <= self.script_value(spec, "two", script, f64::MAX);
                if small && n <= allowed && broken.split('\n').all(|l| wide(l) <= room) && limit(n, size, rise) {
                    // (as even as they can be: the narrowest width that needs no more lines)
                    let (mut lo, mut hi) = ((room / n as f64 * 0.8).max(least_wide), room);
                    for _ in 0..12 {
                        let mid = (lo + hi) / 2.0;
                        let b = typeset::wrap(&words, &wide, Some(mid));
                        let ok = b.split('\n').count() <= n && b.split('\n').all(|l| wide(l) <= mid);
                        if ok {
                            hi = mid;
                        } else {
                            lo = mid;
                        }
                    }
                    found = Some((if n > 1 { typeset::wrap(&words, &wide, Some(hi)) } else { broken }, size));
                }
            }
            size -= if most > 24.0 { 2.0 } else { 1.0 };
        }
        let (words, size) = match found {
            Some(f) => f,
            None => {
                // (a word wider than its place is made smaller still before it is broken)
                let (mut small, end) = (least, (least * 0.6).round());
                while small > end && typeset::widest(&words, &|s: &str| self.width(&font, s, small, gap)) > room {
                    small -= 1.0;
                }
                let least = small;
                // one line more than the design has where there is room for it, then cut
                let broken = typeset::wrap(&words, &|s: &str| self.width(&font, s, least, gap), Some(room));
                let all: Vec<&str> = broken.split('\n').collect();
                let rise = self.rise(&font, &broken, least);
                let most = if lines > 1 && limit(lines + 1, least, rise) { lines + 1 } else { lines };
                if all.len() <= most && all.iter().all(|l| self.width(&font, l, least, gap) <= room) {
                    (broken, least)
                } else {
                    let mut v: Vec<String> = all[..most.min(all.len())].iter().map(|l| l.to_string()).collect();
                    // (put together again, with the space that went where a line was broken between two words)
                    let rest = all[most.min(all.len()) - 1..].iter().fold(String::new(), |mut a, l| {
                        let word = |c: Option<char>| c.is_some_and(|c| !typeset::wide(c));
                        if word(a.chars().last()) && word(l.chars().next()) {
                            a.push(' ');
                        }
                        a + l
                    });
                    *v.last_mut().unwrap() = self.cut_to(&font, &rest, least, gap, room);
                    (v.join("\n"), least)
                }
            }
        };
        let rows: Vec<&str> = words.split('\n').collect();
        let n = rows.len();
        let width = rows.iter().map(|l| self.width(&font, l, size, gap)).fold(0.0, f64::max);
        let rise = self.rise(&font, &words, size);
        let start = match base {
            Some(b) if num(spec, "top", 0.0) == 0.0 => b - (n - 1) as f64 * pitch * size,
            _ => num(spec, "top", base.unwrap_or(0.0)),
        };
        let align = text(spec, "align");
        let x = match align.as_str() {
            "right" => num(spec, "x", 636.0) - width,
            "center" => num(spec, "x", 360.0) - width / 2.0,
            _ => num(spec, "x", 84.0),
        };
        for (key, v) in [("text", Json::Str(words.clone())), ("x", int(x.max(0.0))), ("y", int((start - rise) * k)), ("size", int(size * k))] {
            set(key, v);
        }
        if n > 1 {
            let own = self.metrics(&font).and_then(|f| f.line_height().ok()).unwrap_or(1.3);
            set("line_spacing", int((pitch - own) * size * k));
            if !align.is_empty() {
                set("align", Json::Str(align));
            }
        }
        if gap.round() != 0.0 {
            set("letter_spacing", int(gap * k));
        }
        set("color", Json::Str(color));
        self.finish(&mut e, &font, role);
        Some(Set1 { json: e, top: start - rise, width })
    }

    fn finish(&mut self, e: &mut Vec<(String, Json)>, font: &Option<String>, role: &str) {
        if let Some(f) = font {
            if !self.set_fonts.contains(f) {
                self.set_fonts.push(f.clone());
            }
            json::set(e, "font", Json::Str(format!("media/fonts/{f}.ttf")));
        }
        json::set(e, "role", Json::str(role));
    }

    // -- buttons ---------------------------------------------------------------

    fn button(&mut self, e: &Entry, font: &Option<String>, label: &str, x: f64, base: f64, size: f64, page: Option<usize>, role: &str) -> Json {
        let y = (base - self.rise(font, label, size)) * self.k;
        let mut b = match &e.own {
            Some(Json::Obj(own)) => own.iter().filter(|(k, _)| !LOOKS.contains(&k.as_str())).cloned().collect(),
            _ => vec![],
        };
        for (key, v) in [("id", Json::str(&e.id)), ("label", Json::str(label)), ("x", int(x)), ("y", int(y)), ("size", int(size * self.k)), ("action", Json::str(&e.action))] {
            json::set(&mut b, key, v);
        }
        if let Some(p) = page {
            b.push(("page".into(), Json::Int(p as i64)));
        }
        self.finish(&mut b, font, role);
        Json::Obj(b)
    }

    /// A row of buttons on one line; None: they do not go into it
    fn row(&mut self, spec: &Json, items: &[Entry], page: Option<usize>, role: &str, must: bool) -> Option<Vec<Json>> {
        if items.is_empty() {
            return Some(vec![]);
        }
        let all: String = items.iter().map(|e| e.label.as_str()).collect();
        let (font, script) = self.font("item", &all);
        let range = spec.get("size").and_then(|s| s.get(script)).and_then(Json::as_arr).cloned()?;
        let gaps = list(spec, "gap");
        let (g1, g2) = (gaps.first().map_or(36.0, Json::f), gaps.get(1).map_or(20.0, Json::f));
        let room = num(spec, "w", 552.0);
        let n = items.len() as f64;
        let mut size = range[0].f();
        let least = range[1].f();
        loop {
            let widths: Vec<f64> = items.iter().map(|e| self.width(&font, &e.label, size, 0.0)).collect();
            let sum: f64 = widths.iter().sum();
            let gap = if n > 1.0 { ((room - sum) / (n - 1.0)).min(g1) } else { g1 };
            if gap >= g2 || (n == 1.0 && sum <= room) || (must && size <= least) {
                let whole = sum + gap * (n - 1.0);
                let mut x = num(spec, "x", 84.0) - if text(spec, "align") == "center" { whole / 2.0 } else { 0.0 };
                let mut out = vec![];
                for (e, w) in items.iter().zip(widths) {
                    out.push(self.button(e, &font, &e.label, x, num(spec, "base", 412.0), size, page, role));
                    x += w + gap;
                }
                return Some(out);
            }
            size -= 1.0;
            if size < least {
                return None;
            }
        }
    }

    /// A column; None: too many, or a name too long for it
    fn column(&mut self, spec: &Json, items: &[Entry]) -> Option<Vec<Json>> {
        if items.len() > num(spec, "most", 4.0) as usize {
            return None;
        }
        let (font, mut size) = self.fitting(spec, items, num(spec, "w", 240.0))?;
        let base = num(spec, "base", 310.0) + if items.len() == 1 { 24.0 } else { 0.0 };
        let labels: Vec<String> = items.iter().map(|e| e.label.clone()).collect();
        // (the last line with what of it goes under the line, as a share of its size)
        let under = self.metrics(&font).and_then(|f| f.ink(labels.last()?).map(|(low, _)| -low as f64 / f.upem as f64)).unwrap_or(0.25).max(0.0);
        let room = |pitch: f64, size: f64| base + (items.len() as f64 - 1.0) * pitch + under * size + 1.0 <= 432.0;
        let mut pitch = self.apart(&font, &labels, size).max(num(spec, "pitch", 36.0));
        while !room(pitch, size) && size > 15.0 {
            size -= 1.0;
            pitch = self.apart(&font, &labels, size).max(num(spec, "pitch", 36.0));
        }
        Some(items.iter().enumerate().map(|(i, e)| self.button(e, &font, &e.label.clone(), num(spec, "x", 84.0), base + i as f64 * pitch, size, None, "item")).collect())
    }

    /// The font and the size all of these names fit `room` with
    fn fitting(&mut self, spec: &Json, items: &[Entry], room: f64) -> Option<(Option<String>, f64)> {
        let all: String = items.iter().map(|e| e.label.as_str()).collect();
        let (font, script) = self.font("item", &all);
        let range = spec.get("size").and_then(|s| s.get(script)).and_then(Json::as_arr).cloned()?;
        let mut size = range[0].f();
        while size >= range[1].f() {
            if items.iter().all(|e| self.width(&font, &e.label, size, 0.0) <= room) {
                return Some((font, size));
            }
            size -= 1.0;
        }
        None
    }

    /// Names in lines under one another, one of them cut only when it must be: (font, size, the names)
    fn names(&mut self, spec: &Json, items: &[Entry], room: f64) -> (Option<String>, f64, Vec<String>) {
        if let Some((font, size)) = self.fitting(spec, items, room) {
            return (font, size, items.iter().map(|e| e.label.clone()).collect());
        }
        let all: String = items.iter().map(|e| e.label.as_str()).collect::<String>() + "…";
        let (font, script) = self.font("item", &all);
        let size = spec.get("size").and_then(|s| s.get(script)).and_then(Json::as_arr).map_or(17.0, |r| r[1].f());
        let labels: Vec<String> = items.iter().map(|e| e.label.clone()).collect();
        self.cut += labels.iter().filter(|l| self.width(&font, l, size, 0.0) > room).count();
        let path = self.fonts.path(font.as_deref().unwrap_or("ZenKakuGothicNew-Medium"));
        let own = crate::clirun::measured(&path, &labels);
        let m = crate::labels::Measure { font: own.as_ref(), squeeze: self.squeeze, compensated: true };
        let chars: Vec<Vec<char>> = labels.iter().map(|l| l.chars().collect()).collect();
        let v = m.fit_apart(&chars, room, size, 1).into_iter().map(|c| c.into_iter().collect::<String>()).collect::<Vec<_>>();
        // (its three dots are one letter here, when the font has it)
        let v = v.into_iter().map(|s| if s.ends_with("...") && self.fonts.lacks(font.as_deref().unwrap_or("ZenKakuGothicNew-Medium"), "…").is_empty() { s.trim_end_matches("...").to_string() + "…" } else { s }).collect();
        (font, size, v)
    }

    // -- pictures --------------------------------------------------------------

    /// The part of picture `i` for a place of this size on the grid
    fn cropped(&self, i: usize, w: f64, h: f64) -> [f64; 4] {
        let l = &self.pictures[i].look;
        let r = w / self.squeeze / (h * self.k);
        looks::crop(&l.img, l.inside, r)
    }

    fn adjust(&self, i: usize, w: f64, h: f64, more: Vec<(&str, Json)>) -> Option<Json> {
        let c = self.cropped(i, w, h);
        let mut v = vec![];
        if c != [0.0, 0.0, 1.0, 1.0] {
            let c = [c[0], c[1], c[2].min(1.0 - c[0]), c[3].min(1.0 - c[1])];
            v.push(("crop", obj(vec![("x", Json::Float(c[0])), ("y", Json::Float(c[1])), ("w", Json::Float(c[2])), ("h", Json::Float(c[3]))])));
        }
        v.extend(more);
        (!v.is_empty()).then(|| obj(v))
    }

    fn use_picture(&mut self, i: usize) -> String {
        if !self.used.contains(&i) {
            self.used.push(i);
        }
        self.pictures[i].path()
    }

    /// Where the words of a view stand, as a part of the picture as it is cropped. None: beside it.
    fn under(&self, view: &Json, i: usize) -> Option<[f64; 4]> {
        let c = rect(view, "calm")?;
        let over = rect(view, "over").unwrap_or([0.0, 0.0, 720.0, 480.0]);
        let crop = self.cropped(i, over[2], over[3]);
        let on = |a: f64, from: f64, size: f64, c0: f64, cs: f64| c0 + ((a - from) / size).clamp(0.0, 1.0) * cs;
        let (x0, y0) = (on(c[0], over[0], over[2], crop[0], crop[2]), on(c[1], over[1], over[3], crop[1], crop[3]));
        let (x1, y1) = (on(c[0] + c[2], over[0], over[2], crop[0], crop[2]), on(c[1] + c[3], over[1], over[3], crop[1], crop[3]));
        (x1 - x0 >= 0.02 && y1 - y0 >= 0.02).then_some([x0, y0, x1 - x0, y1 - y0])
    }

    /// The view and the picture that go best together
    fn best_view(&self) -> (Json, Option<usize>, f64) {
        let mut best: Option<(f64, Json, Option<usize>)> = None;
        for view in list(self.design, "views") {
            if self.words.view.as_ref().is_some_and(|v| *v != text(&view, "id") && list(self.design, "views").iter().any(|x| text(x, "id") == *v)) {
                continue;
            }
            let script = text(&view, "script");
            if !script.is_empty() && self.words.view.is_none() && (script == "ja") != is_ja(&self.words.heading) {
                continue;
            }
            let needs = num(&view, "pictures", 0.0) as usize;
            if needs > 0 && self.pictures.len() < needs {
                continue;
            }
            let some = if self.words.picked { self.pictures.len().min(1) } else { self.pictures.len() };
            if some == 0 {
                if best.is_none() {
                    best = Some((0.0, view.clone(), None));
                }
                continue;
            }
            for i in 0..some {
                let p = &self.pictures[i];
                let v = match rect(&view, "calm") {
                    Some(_) => match self.under(&view, i) {
                        None => p.score - 0.1,
                        Some(under) => {
                            p.score - looks::busy(&p.look.img, under) / 10.0 - veiled(&view, looks::light_range(&p.look.img, under))
                        }
                    },
                    None => p.score - 0.2,
                };
                if best.as_ref().is_none_or(|b| v > b.0 + 1e-9) {
                    best = Some((v, view.clone(), Some(i)));
                }
            }
        }
        match best {
            Some((v, view, i)) => (view, i, v),
            None => (list(self.design, "views").pop().unwrap_or(Json::Null), (!self.pictures.is_empty()).then_some(0), 0.0),
        }
    }

    /// The pictures' order in the design's places: the main one, then the best of the others, a title that is not
    /// shown yet before a second of one that is (what the person has put in order stays so)
    fn order(&self, main: Option<usize>) -> Vec<usize> {
        let mut out: Vec<usize> = main.into_iter().collect();
        let mut left: Vec<usize> = (0..self.pictures.len()).filter(|i| Some(*i) != main).collect();
        if self.words.picked {
            out.extend(left);
            return out;
        }
        while !left.is_empty() {
            let shown = |i: usize| out.iter().filter(|o| self.pictures[**o].title == self.pictures[i].title).count();
            let next = (0..left.len()).min_by_key(|k| shown(left[*k])).unwrap_or(0);
            out.push(left.remove(next));
        }
        out
    }

    fn shape(&self, at: [f64; 4], color: &str, alpha: f64, role: &str) -> Vec<(String, Json)> {
        let c = self.color(color);
        let a = (alpha * 255.0).round() as i64;
        let color = if a >= 255 { c } else { format!("{}{a:02X}", &c[..7]) };
        let k = self.k;
        // (a line of one pixel stays one)
        let h = if at[3] < 6.0 { at[3] } else { at[3] * k };
        vec![
            ("x".into(), int(at[0])),
            ("y".into(), int(at[1] * k)),
            ("w".into(), int(at[2]).max_1()),
            ("h".into(), int(h).max_1()),
            ("color".into(), Json::Str(color)),
            ("role".into(), Json::str(role)),
        ]
    }

    // -- the menus -------------------------------------------------------------

    fn make(&mut self) -> Result<Set> {
        let titles = list(self.project, "titles");
        let playlists = list(self.project, "playlists");
        let (view, main, best) = self.best_view();
        self.resolve_colors(&view, main);
        let order = self.order(main);
        let name = |t: &Json| if text(t, "name").is_empty() { text(t, "id") } else { text(t, "name") };
        let mut names: Vec<Entry> = titles.iter().map(|t| entry(&format!("to_{}", text(t, "id")), &name(t).replace('\n', " "), &format!("title:{}", text(t, "id")))).collect();
        names.extend(playlists.iter().map(|p| entry(&format!("list_{}", text(p, "id")), &name(p).replace('\n', " "), &format!("playlist:{}", text(p, "id")))));
        let taken: Vec<String> = list(self.project, "menus").iter().map(|m| text(m, "id")).filter(|i| self.words.top.as_ref() != Some(i)).collect();
        let top = self.words.top.clone().unwrap_or_else(|| free_id("top", &taken));
        // the chapter pages: those there are, and those to be made
        let has_chapters = |t: &Json| t.get("auto_chapter_menu").is_some_and(Json::truthy) || (self.words.chapters && list(t, "chapters").len() > 1);
        let mut patches = vec![];
        let mut chaptered = vec![];
        for t in &titles {
            if !has_chapters(t) {
                continue;
            }
            let given = t.get("auto_chapter_menu").cloned().unwrap_or(Json::Null);
            let id = Some(text(&given, "id")).filter(|x| !x.is_empty()).unwrap_or_else(|| format!("chapters_{}", text(t, "id")));
            chaptered.push(entry(&format!("ch_{}", text(t, "id")), &name(t).replace('\n', " "), &format!("menu:{id}")));
            if !given.truthy() || (self.words.old.as_ref().is_some_and(|o| !o.only) && text(&given, "background").starts_with("media/stills/")) {
                patches.push((text(t, "id"), given));
            }
        }
        let mut setup = self.setup_entries(&titles);
        let one = names.len() == 1;
        let mut play = Some(if one { entry("play", self.say.of("play"), &names[0].action) } else { entry("play", self.say.of("all"), "playall") });
        let mut extra = vec![];
        if let Some(first) = chaptered.first() {
            let to = if chaptered.len() == 1 { first.action.clone() } else { format!("menu:{top}_chapters") };
            extra.push(entry("chapters", self.say.of("chapters"), &to));
        }
        if !setup.is_empty() {
            let subs = setup.iter().any(|e| e.action.starts_with("subtitle"));
            let sounds = setup.iter().any(|e| e.action.starts_with("audio"));
            let label = if subs && sounds { "setup" } else if subs { "setup_subs" } else { "setup_audio" };
            extra.push(entry("setup", self.say.of(label), &format!("menu:{top}_setup")));
        }
        let mut order_of: Vec<String> = vec![];
        if let Some(old) = self.words.old.clone() {
            self.keep(&old, &top, &mut play, &mut names, &mut extra, &mut chaptered, &mut setup);
            order_of = old.buttons.iter().map(|b| text(b, "action")).collect();
        }
        // (one title: its play button is its name)
        let one = one && names.len() < 2;
        let mut menus = vec![];
        let items = view.get("items").cloned().unwrap_or(Json::Null);
        let mut index = false;
        let mut m = self.start(&view, &top, main, &order);
        let mut pages = 1;
        let buttons;
        if text(&items, "flow") == "list" {
            let (list, rest) = if names.is_empty() { (extra.clone(), vec![]) } else { (names.clone(), extra.clone()) };
            (buttons, pages) = self.track_list(&mut m, &view, &list, play.as_ref(), &rest);
        } else {
            let mut whole: Vec<Entry> = play.iter().cloned().collect();
            if !one || play.is_none() {
                whole.extend(names.clone());
            }
            whole.extend(extra.clone());
            if !order_of.is_empty() {
                whole.sort_by_key(|e| order_of.iter().position(|a| *a == e.action).unwrap_or(usize::MAX));
            }
            let set = |f: &mut Self, v: &[Entry]| if text(&items, "flow") == "row" { f.row(&items, v, None, "item", false) } else { f.column(&items, v) };
            buttons = match set(self, &whole) {
                Some(b) => b,
                None => {
                    let mut short: Vec<Entry> = play.iter().cloned().collect();
                    if !one && !names.is_empty() {
                        short.push(entry("titles", self.say.of("titles"), &format!("menu:{top}_titles")));
                        index = true;
                    }
                    short.extend(extra.clone());
                    match set(self, &short) {
                        Some(b) => b,
                        None => self.row(&items, &short, None, "item", true).unwrap_or_default(),
                    }
                }
            };
        }
        json::set(&mut m, "buttons", Json::Arr(buttons));
        if pages > 1 {
            json::set(&mut m, "pages", Json::Int(pages as i64));
        }
        let mut m = Json::Obj(m);
        if view.get("sky").is_some_and(Json::truthy) && main.is_some() {
            self.night_words(&mut m);
        }
        self.guard(&mut m);
        menus.push((m, "top"));
        if index {
            let heading = self.say.of("titles").to_string();
            menus.push((self.index(&format!("{top}_titles"), &heading, &names, &top, main), "index"));
        }
        if chaptered.len() > 1 && extra.iter().any(|e| e.id == "chapters") {
            let heading = self.say.of("chapters").to_string();
            menus.push((self.index(&format!("{top}_chapters"), &heading, &chaptered, &top, main), "chapters"));
        }
        if !setup.is_empty() {
            let heading = extra.iter().find(|e| e.id == "setup").map(|e| e.label.clone()).unwrap_or_default();
            menus.push((self.index(&format!("{top}_setup"), &heading, &setup, &top, main), "setup"));
        }
        let disc = self.chapter_look(main, &titles, &chaptered);
        let titles_patch = self.title_patches(&patches, &top);
        let pictures: Vec<Json> = order.iter().filter(|i| self.pictures[**i].file.is_none()).map(|i| obj(vec![("title", Json::str(&self.pictures[*i].title)), ("time", Json::Float(self.pictures[*i].time))])).collect();
        let colors = obj(["deep", "ink", "accent"].iter().map(|k| (*k, Json::Str(self.color(k)))).collect());
        let (did, vid) = (text(self.design, "id"), text(&view, "id"));
        let menus: Vec<Json> = menus
            .into_iter()
            .map(|(m, part)| {
                let Json::Obj(mut m) = m else { return Json::Null };
                let mut d = vec![
                    ("id", Json::str(&did)),
                    ("view", Json::str(&vid)),
                    ("set", Json::str(&top)),
                    ("shape", Json::Str(shape_of(self.project))),
                    ("part", Json::str(part)),
                    ("pictures", Json::Arr(pictures.clone())),
                    ("colors", colors.clone()),
                ];
                if part == "top" {
                    // (the words as they were given, where the design writes them in capitals, in two lines or cut)
                    let m = Json::Obj(m.clone());
                    let given: Vec<(&str, Json)> = [("heading", &self.words.heading), ("sub", &self.words.sub)]
                        .into_iter()
                        .filter(|(role, w)| said(&m, role).is_some_and(|t| t != w.trim()))
                        .map(|(role, w)| (role, Json::str(w.trim())))
                        .collect();
                    if !given.is_empty() {
                        d.push(("words", obj(given)));
                    }
                }
                let d = obj(d);
                let at = m.iter().position(|(k, _)| k == "id").map_or(0, |i| i + 1);
                m.insert(at, ("design".into(), d));
                if let Some(old) = &self.words.old {
                    kept(&mut m, old);
                }
                Json::Obj(m)
            })
            .collect();
        let count = |m: &Json| m.get("pages").and_then(whole).unwrap_or(1);
        let there: i64 = list(self.project, "menus").iter().filter(|m| !menus.iter().any(|n| text(n, "id") == text(m, "id"))).map(count).sum();
        let n = menus.iter().map(count).sum::<i64>() + there;
        if n > 99 {
            return oncemore("OncemoreError", format!("The disc can hold 99 menus; this design would make {n}."), vec![("code", Json::str("too_many_menus")), ("params", obj(vec![("n", Json::Int(n))]))]);
        }
        if self.cut > 0 {
            let n = self.cut;
            self.note("design_name_cut", vec![("n", Json::Int(n as i64))]);
        }
        let files = self.files();
        Ok(Set { menus, disc, titles: titles_patch, files, fonts: self.set_fonts.clone(), notes: self.notes.clone(), score: suits(self.design, titles.len(), self.pictures, best), gone: vec![] })
    }

    fn files(&self) -> Vec<Json> {
        self.used.iter().filter(|i| self.pictures[**i].file.is_none()).map(|i| obj(vec![("path", Json::Str(self.pictures[*i].path())), ("title", Json::str(&self.pictures[*i].title)), ("time", Json::Float(self.pictures[*i].time))])).collect()
    }

    /// The buttons there were, in place of those worked out: the same ones, called the same, in their order. One that
    /// is gone from them stays away, and one the design would not have made comes last.
    #[allow(clippy::too_many_arguments)]
    fn keep(&self, old: &Old, top: &str, play: &mut Option<Entry>, names: &mut Vec<Entry>, extra: &mut Vec<Entry>, chaptered: &mut Vec<Entry>, setup: &mut Vec<Entry>) {
        let (here, there) = (self.say.words(), Say { ja: !self.say.ja }.words());
        let mut used: Vec<String> = vec![];
        let mut dress = |e: &mut Entry, always: bool| -> bool {
            let Some(b) = old.buttons.iter().find(|b| text(b, "action") == e.action) else { return always };
            used.push(e.action.clone());
            let label = text(b, "label").replace('\n', " ");
            // (words the design itself wrote are written again: a name the disc has given a title since then too)
            let its_own = here.contains(&label.as_str()) || there.contains(&label.as_str()) || label.ends_with('…');
            if !its_own && !label.is_empty() {
                e.label = label;
            }
            let id = bare_id(&text(b, "id"));
            if !made_id(&id) {
                e.id = id;
            }
            e.own = Some(b.clone());
            true
        };
        // (a menu alone has only its own buttons; a set has a title's button only where it had one, or `add`)
        names.retain_mut(|e| dress(e, old.add));
        if play.as_mut().is_some_and(|p| !dress(p, false)) {
            *play = None;
        }
        // (a way to the chapters of one title is the way to those of all, once a second has some; §569)
        let led = old.buttons.iter().any(|b| chaptered.iter().any(|c| c.action == text(b, "action")));
        extra.retain_mut(|e| dress(e, !old.only && (old.add || (led && e.id == "chapters"))));
        if old.only {
            chaptered.clear();
            setup.clear();
        } else {
            chaptered.retain_mut(|e| dress(e, true));
            setup.retain_mut(|e| dress(e, true));
        }
        let member = |id: &str| old.members.iter().any(|(_, m)| text(m, "id") == id);
        for b in &old.buttons {
            let action = text(b, "action");
            // (the ways between the menus of the set are the design's own)
            let to = action.strip_prefix("menu:").map(|t| t.split(':').next().unwrap_or("").to_string());
            let own_way = to.is_some_and(|t| t == top || t.starts_with(&format!("{top}_")) || member(&t));
            if used.contains(&action) || action.starts_with("page:") || (own_way && !old.only) {
                continue;
            }
            used.push(action.clone());
            let own = Entry { id: bare_id(&text(b, "id")), label: text(b, "label").replace('\n', " "), action: action.clone(), own: Some(b.clone()) };
            if action.starts_with("title:") || action.starts_with("playlist:") {
                names.push(own);
            } else {
                extra.push(own);
            }
        }
        names.sort_by_key(|e| old.buttons.iter().position(|b| text(b, "action") == e.action).unwrap_or(usize::MAX));
    }

    /// A menu with the design's colours and pictures, and its heading
    fn start(&mut self, view: &Json, id: &str, main: Option<usize>, order: &[usize]) -> Vec<(String, Json)> {
        let hl = self.design.get("highlight").cloned().unwrap_or(Json::Null);
        let mut m: Vec<(String, Json)> = vec![("id".into(), Json::str(id)), ("background_color".into(), Json::Str(self.color("deep")))];
        let mut layers = list(view, "layers");
        if view.get("background").is_some_and(|b| !matches!(b, Json::Null)) {
            if let Some(i) = main {
                let more = match view.get("adjust") {
                    Some(Json::Obj(a)) => a.iter().map(|(k, v)| (k.as_str(), v.clone())).collect(),
                    _ => vec![],
                };
                // (a picture above a cloth is cropped for the part that is seen; the rest of it lies under the cloth)
                let adjust = self.adjust(i, 720.0, 480.0, more);
                m.push(("background".into(), Json::Str(self.use_picture(i))));
                if let Some(a) = adjust {
                    m.push(("background_adjust".into(), a));
                }
            } else {
                // (no picture: the design's own colour, and no veil over nothing)
                layers.retain(|l| !matches!(text(l, "is").as_str(), "veil" | "spare"));
            }
        }
        let (mut shapes, mut images) = (vec![], vec![]);
        let k = self.k;
        for l in &layers {
            let Some(at) = rect(l, "at") else { continue };
            let color = text(l, "color");
            match text(l, "is").as_str() {
                "veil" | "spare" => {
                    // (a spare one is there only when the words need it: `guard`)
                    let mut s = self.shape(at, &color, num(l, "alpha", 0.0), "veil");
                    s.push(("fade".into(), obj(vec![("to", Json::Str(text(l, "to"))), ("hold", Json::Float(num(l, "hold", 0.0)))])));
                    shapes.push(Json::Obj(s));
                }
                "panel" => shapes.push(Json::Obj(self.shape(at, &color, num(l, "alpha", 1.0), "panel"))),
                "rule" => shapes.push(Json::Obj(self.shape(at, &color, num(l, "alpha", 1.0), "rule"))),
                "card" => {
                    let i = order.get(num(l, "n", 0.0) as usize).copied();
                    shapes.push(Json::Obj(self.shape([at[0] + 3.0, at[1] + 4.0, at[2], at[3]], "shade", 0.15, "panel")));
                    shapes.push(Json::Obj(self.shape(at, "white", 1.0, "panel")));
                    let inner = [at[0] + 6.0, at[1] + 7.0, at[2] - 12.0, at[3] - 14.0];
                    match i {
                        Some(i) => images.push(self.image(i, inner, vec![])),
                        None => shapes.push(Json::Obj(self.shape(inner, "ink", 0.12, "picture"))),
                    }
                }
                "picture" => {
                    let i = order.get(num(l, "n", 0.0) as usize).copied();
                    let fade = l.get("fade").map(|f| vec![("fade", f.clone())]).unwrap_or_default();
                    match i {
                        Some(i) => images.push(self.image(i, at, fade)),
                        None => shapes.push(Json::Obj(self.shape(at, "ink", 0.08, "picture"))),
                    }
                }
                _ => {}
            }
        }
        // the words
        let (hs, ss) = (view.get("heading").cloned().unwrap_or(Json::Null), view.get("sub").cloned().unwrap_or(Json::Null));
        let mut texts = vec![];
        let sub_words = self.words.sub.clone();
        let mut heading_room = num(&hs, "w", 400.0);
        let above = ss.get("above").map(Json::f);
        let mut sub = None;
        if above.is_none() && ss.get("below").is_none() {
            sub = self.line(&ss, "small", "sub", &sub_words, Some(num(&ss, "base", 0.0)), num(&ss, "w", 300.0));
        }
        if let (true, Some(s)) = (hs.get("beside").is_some_and(Json::truthy), &sub) {
            heading_room -= s.width + 24.0;
        }
        let heading_words = self.words.heading.clone();
        let heading = self.line(&hs, "heading", "heading", &heading_words, hs.get("base").map(Json::f), heading_room);
        if let Some(up) = above {
            let base = heading.as_ref().map_or(num(&hs, "base", 354.0), |h| h.top) - up;
            sub = self.line(&ss, "small", "sub", &sub_words, Some(base), num(&ss, "w", 300.0));
        }
        if let Some(down) = ss.get("below").map(Json::f) {
            let n = heading.as_ref().and_then(|h| h.json.iter().find(|(k, _)| k == "text").and_then(|(_, v)| v.as_str().map(|t| t.split('\n').count()))).unwrap_or(1);
            let size = heading.as_ref().and_then(|h| h.json.iter().find(|(k, _)| k == "size").map(|(_, v)| v.f() / k)).unwrap_or(20.0);
            let pitch = self.script_value(&hs, "pitch", if is_ja(&heading_words) { "ja" } else { "latin" }, 1.2);
            sub = self.line(&ss, "small", "sub", &sub_words, Some(num(&hs, "top", 128.0) + (n - 1) as f64 * pitch * size + down), num(&ss, "w", 300.0));
        }
        let soft = view.get("shadow").is_some_and(Json::truthy) && main.is_some();
        for s in [heading, sub].into_iter().flatten() {
            let mut e = s.json;
            if soft {
                json::set(&mut e, "shadow", Json::Str(format!("{}80", &self.color("deep")[..7])));
                let large = e.iter().any(|(k, v)| k == "role" && v.as_str() == Some("heading"));
                json::set(&mut e, "shadow_offset", Json::Int(if large { 2 } else { 1 }));
            }
            texts.push(Json::Obj(e));
        }
        for (key, v) in [("shapes", shapes), ("images", images), ("texts", texts)] {
            if !v.is_empty() {
                m.push((key.into(), Json::Arr(v)));
            }
        }
        m.push(("text_color".into(), Json::Str(self.color("ink"))));
        m.push(("highlight_color".into(), Json::Str(self.color("accent"))));
        m.push(("select_color".into(), Json::Str(self.color("accent"))));
        m.push(("highlight_style".into(), Json::Str(text(&hl, "style"))));
        m.push(("highlight_width".into(), int(num(&hl, "width", 2.0))));
        m
    }

    fn image(&mut self, i: usize, at: [f64; 4], more: Vec<(&str, Json)>) -> Json {
        let k = self.k;
        let mut v = vec![("file".to_string(), Json::Str(self.use_picture(i))), ("x".to_string(), int(at[0])), ("y".to_string(), int(at[1] * k)), ("w".to_string(), int(at[2])), ("h".to_string(), int(at[3] * k))];
        if let Some(a) = self.adjust(i, at[2], at[3], more) {
            v.push(("adjust".into(), a));
        }
        v.push(("role".into(), Json::str("picture")));
        Json::Obj(v)
    }

    /// The list that is the top menu itself, with its numbers and lines: (buttons, pages)
    fn track_list(&mut self, m: &mut Vec<(String, Json)>, view: &Json, names: &[Entry], play: Option<&Entry>, extra: &[Entry]) -> (Vec<Json>, usize) {
        let spec = view.get("items").cloned().unwrap_or(Json::Null);
        let most = num(&spec, "most", 6.0) as usize;
        // (a list of one is no list: no number, and not the heading's words again)
        let one = names.len() == 1;
        let mut names = names.to_vec();
        if one && names[0].own.is_none() && said(&Json::Obj(m.clone()), "heading").is_some_and(|h| h.trim() == names[0].label.trim()) {
            names[0].label = self.say.of("play").into();
        }
        let names = &names[..];
        let pages = names.len().div_ceil(most).max(1);
        let (font, size, labels) = self.names(&spec, names, num(&spec, "w", 250.0));
        let (base, pitch) = (num(&spec, "base", 160.0), num(&spec, "pitch", 40.0));
        let mut buttons = vec![];
        let mut texts = list(&Json::Obj(m.clone()), "texts");
        let mut shapes = list(&Json::Obj(m.clone()), "shapes");
        let line = rect(&spec, "rule").unwrap_or([84.0, 134.0, 288.0, 1.0]);
        for p in 0..pages {
            let on = (pages > 1).then_some(p + 1);
            let some = &names[p * most..((p + 1) * most).min(names.len())];
            for j in 0..=some.len() {
                let mut s = self.shape([line[0], line[1] + j as f64 * pitch, line[2], line[3]], "ink", 0.2, "rule");
                if let Some(n) = on {
                    s.push(("page".into(), Json::Int(n as i64)));
                }
                shapes.push(Json::Obj(s));
            }
            for (j, e) in some.iter().enumerate() {
                let n = p * most + j;
                let at = base + j as f64 * pitch;
                buttons.push(self.button(e, &font, &labels[n], num(&spec, if one { "number" } else { "x" }, 84.0), at, size, on, "item"));
                if one {
                    continue;
                }
                let number = format!("{:02}", n + 1);
                let (nf, _) = self.font("number", &number);
                let ns = size + 1.0;
                let mut t = vec![
                    ("text".to_string(), Json::Str(number.clone())),
                    ("x".to_string(), int(num(&spec, "number", 84.0))),
                    ("y".to_string(), int((at - self.rise(&nf, &number, ns)) * self.k)),
                    ("size".to_string(), int(ns * self.k)),
                    ("color".to_string(), Json::Str(looks::mix(&self.color("ink"), &self.color("deep"), 0.4))),
                ];
                if let Some(n) = on {
                    t.push(("page".into(), Json::Int(n as i64)));
                }
                self.finish(&mut t, &nf, "number");
                texts.push(Json::Obj(t));
            }
        }
        json::set(m, "shapes", Json::Arr(shapes));
        json::set(m, "texts", Json::Arr(texts));
        let nav = view.get("nav").cloned().unwrap_or(Json::Null);
        let mut first: Vec<Entry> = play.filter(|p| !names.iter().any(|n| n.action == p.action)).cloned().into_iter().collect();
        first.extend(extra.iter().cloned());
        buttons.extend(self.nav(&nav, &first, pages));
        (buttons, pages)
    }

    /// The row at the bottom: what every page has, and the way to the page before and after
    fn nav(&mut self, spec: &Json, always: &[Entry], pages: usize) -> Vec<Json> {
        if pages == 1 {
            return self.row(spec, always, None, "nav", true).unwrap_or_default();
        }
        // (every page's row in the size of the fullest, so that nothing moves from page to page)
        let mut out = vec![];
        let (prev, next) = (self.say.of("prev"), self.say.of("next"));
        for p in 1..=pages {
            let mut v: Vec<Entry> = always.iter().map(|e| Entry { id: format!("{}_{p}", e.id), ..e.clone() }).collect();
            if p > 1 {
                v.push(entry(&format!("prev_{p}"), prev, "page:prev"));
            }
            if p < pages {
                v.push(entry(&format!("next_{p}"), next, "page:next"));
            }
            out.extend(self.row(spec, &v, Some(p), "nav", true).unwrap_or_default());
        }
        out
    }

    fn setup_entries(&self, titles: &[Json]) -> Vec<Entry> {
        let longest = |k: &str| titles.iter().map(|t| list(t, k)).max_by_key(|v| v.len()).unwrap_or_default();
        let (sounds, subs) = (longest("audio_tracks"), longest("subtitles"));
        let mut v = vec![];
        let named = |t: &Json, i: usize, what: &str| {
            let own = text(t, "name");
            let lang = self.say.language(&text(t, "lang")).map(String::from);
            let head = self.say.of(what);
            let tail = if own.is_empty() { lang.unwrap_or_else(|| (i + 1).to_string()) } else { own };
            if self.say.ja { format!("{head}：{tail}") } else { format!("{head}: {tail}") }
        };
        if sounds.len() > 1 {
            v.extend(sounds.iter().enumerate().map(|(i, t)| entry(&format!("sound{}", i + 1), &named(t, i, "sound"), &format!("audio:{}", i + 1))));
        }
        if !subs.is_empty() {
            v.extend(subs.iter().enumerate().map(|(i, t)| entry(&format!("words{}", i + 1), &named(t, i, "words"), &format!("subtitle:{}", i + 1))));
            v.push(entry("words_off", self.say.of("off"), "subtitle:off"));
        }
        v
    }

    /// A list in the design's look: all titles, the titles that have chapters, or sound and subtitles
    fn index(&mut self, id: &str, heading: &str, items: &[Entry], top: &str, main: Option<usize>) -> Json {
        let own = self.words.old.as_ref().and_then(|o| o.members.iter().find(|(_, m)| text(m, "id") == id)).and_then(|(_, m)| said(m, "heading"));
        let own = own.filter(|h| Say { ja: !self.say.ja }.words().iter().all(|w| w.to_lowercase() != h.to_lowercase()));
        let heading = own.as_deref().unwrap_or(heading);
        let paper = self.design.get("paper").is_some_and(Json::truthy);
        let hl = self.design.get("highlight").cloned().unwrap_or(Json::Null);
        let mut m: Vec<(String, Json)> = vec![("id".into(), Json::str(id)), ("background_color".into(), Json::Str(self.color("deep")))];
        let mut shapes = vec![];
        if let (false, Some(i)) = (paper, main) {
            m.push(("background".into(), Json::Str(self.use_picture(i))));
            m.push(("background_adjust".into(), self.adjust(i, 720.0, 480.0, soft_look()).unwrap_or(Json::Null)));
            shapes.push(Json::Obj(self.shape([0.0, 0.0, 720.0, 480.0], "deep", 0.45, "veil")));
        }
        let spec = json::parse(r#"{"size": {"ja": [20, 16], "latin": [22, 17]}}"#).unwrap();
        // one column of seven, or two when every name fits half of it
        let two = items.len() > 7 && self.fitting(&spec, items, 258.0).is_some();
        let (cols, each) = if two { (2, 14) } else { (1, 7) };
        let pages = items.len().div_ceil(each).max(1);
        let (font, mut size, labels) = self.names(&spec, items, if two { 258.0 } else { 552.0 });
        // (seven rows end over the row at the foot)
        while self.apart(&font, &labels, size) > 39.0 && size > 15.0 {
            size -= 1.0;
        }
        let pitch = self.apart(&font, &labels, size).clamp(36.0, 39.0);
        let lined = self.design.get("rules").is_some_and(Json::truthy) || text(self.design, "id") == "tracklist";
        let mut buttons = vec![];
        let mut texts = vec![];
        let head = json::parse(&format!(
            r#"{{"x": 84, "base": 98, "w": 460, "lines": 1, "size": {{"ja": [36, 22], "latin": [42, 24]}}, "space": {{"ja": 2, "latin": 0}}, "color": "{}", "caps": {}}}"#,
            if text(self.design, "id") == "tracklist" { "accent" } else { "ink" },
            matches!(text(self.design, "id").as_str(), "headline" | "night" | "curtain")
        )).unwrap();
        if let Some(h) = self.line(&head, "heading", "heading", heading, Some(98.0), 460.0) {
            texts.push(Json::Obj(h.json));
        }
        for p in 0..pages {
            let on = (pages > 1).then_some(p + 1);
            let some = p * each..((p + 1) * each).min(items.len());
            if let Some(n) = on {
                let s = json::parse(r#"{"x": 636, "align": "right", "size": {"ja": [15, 15], "latin": [15, 15]}, "color": "soft"}"#).unwrap();
                if let Some(mut t) = self.line(&s, "small", "number", &format!("{n} / {pages}"), Some(98.0), 120.0) {
                    json::set(&mut t.json, "page", Json::Int(n as i64));
                    texts.push(Json::Obj(t.json));
                }
            }
            for (j, i) in some.clone().enumerate() {
                let (col, row) = (j / 7, j % 7);
                let x = 84.0 + col as f64 * 294.0;
                buttons.push(self.button(&items[i], &font, &labels[i], x, 150.0 + row as f64 * pitch, size, on, "item"));
            }
            if lined {
                let rows = some.len().min(7);
                for j in 0..=rows {
                    let mut s = self.shape([84.0, 126.0 + j as f64 * pitch, 552.0, 1.0], "ink", 0.18, "rule");
                    if let Some(n) = on {
                        s.push(("page".into(), Json::Int(n as i64)));
                    }
                    shapes.push(Json::Obj(s));
                }
            }
        }
        let _ = cols;
        let nav = json::parse(r#"{"x": 84, "base": 420, "w": 552, "size": {"ja": [18, 15], "latin": [19, 15]}, "gap": [34, 20]}"#).unwrap();
        let back = entry("back", self.say.of("back"), &format!("menu:{top}"));
        buttons.extend(self.nav(&nav, &[back], pages));
        for (key, v) in [("shapes", shapes), ("texts", texts)] {
            if !v.is_empty() {
                m.push((key.into(), Json::Arr(v)));
            }
        }
        m.push(("text_color".into(), Json::Str(self.color("ink"))));
        m.push(("highlight_color".into(), Json::Str(self.color("accent"))));
        m.push(("select_color".into(), Json::Str(self.color("accent"))));
        m.push(("highlight_style".into(), Json::Str(text(&hl, "style"))));
        m.push(("highlight_width".into(), int(num(&hl, "width", 2.0))));
        m.push(("buttons".into(), Json::Arr(buttons)));
        if pages > 1 {
            m.push(("pages".into(), Json::Int(pages as i64)));
        }
        let mut m = Json::Obj(m);
        self.guard(&mut m);
        m
    }

    /// disc.chapter_menu in the design's look
    fn chapter_look(&mut self, main: Option<usize>, titles: &[Json], chaptered: &[Entry]) -> Json {
        if chaptered.is_empty() {
            return Json::Obj(vec![]);
        }
        let paper = self.design.get("paper").is_some_and(Json::truthy);
        let names: String = titles.iter().flat_map(|t| {
            let mut v = vec![text(t, "name")];
            v.extend(list(t, "chapters").iter().map(|c| text(c, "name")));
            v
        }).collect::<String>() + "0123456789./()" + self.say.of("back") + self.say.of("prev") + self.say.of("next");
        let mut c: Vec<(String, Json)> = vec![];
        for (kind, key) in [("item", "font"), ("heading", "heading_font")] {
            // (a script font for a list of names is hard to read)
            let kind = if kind == "heading" && text(self.design, "id") == "letter" { "item" } else { kind };
            let (font, _) = self.font(kind, &names);
            if let Some(f) = font {
                if !self.set_fonts.contains(&f) {
                    self.set_fonts.push(f.clone());
                }
                c.push((key.into(), Json::Str(format!("media/fonts/{f}.ttf"))));
            }
        }
        c.push(("background_color".into(), Json::Str(self.color("deep"))));
        if let (false, Some(i)) = (paper, main) {
            c.push(("background".into(), Json::Str(self.use_picture(i))));
            // (darker than the lists: nothing can be laid over a chapter menu's picture)
            let mut look = soft_look();
            look[1].1 = Json::Float(-0.36);
            c.push(("background_adjust".into(), self.adjust(i, 720.0, 480.0, look).unwrap_or(Json::Null)));
        }
        let style = self.design.get("highlight").map(|h| text(h, "style")).unwrap_or_default();
        for (k, v) in [
            ("text_color", Json::Str(self.color("ink"))),
            ("highlight_color", Json::Str(self.color("accent"))),
            ("select_color", Json::Str(self.color("accent"))),
            ("heading_size", int(32.0 * self.k)),
            ("label_size", int(18.0 * self.k)),
            ("nav_size", int(18.0 * self.k)),
            ("back_label", Json::str(self.say.of("back"))),
            ("prev_label", Json::str(self.say.of("prev"))),
            ("next_label", Json::str(self.say.of("next"))),
            ("selection", Json::str(if style == "underline" { "line" } else { "frame" })),
        ] {
            c.push((k.into(), v));
        }
        obj(vec![("chapter_menu", Json::Obj(c))])
    }

    /// The chapter pages of the titles that have none yet, each before its own picture when there is one
    fn title_patches(&mut self, titles: &[(String, Json)], top: &str) -> Vec<(String, Json)> {
        let paper = self.design.get("paper").is_some_and(Json::truthy);
        let mut out = vec![];
        for (id, given) in titles {
            let mut v: Vec<(String, Json)> = match given {
                Json::Obj(g) => g.iter().filter(|(k, _)| k != "background" && k != "background_adjust").cloned().collect(),
                _ => vec![("back".to_string(), Json::Str(format!("menu:{top}")))],
            };
            if let (false, true, Some(i)) = (paper, titles.len() > 1, (0..self.pictures.len()).find(|i| self.pictures[*i].title == *id && self.pictures[*i].file.is_none())) {
                v.push(("background".into(), Json::Str(self.use_picture(i))));
                let mut look = soft_look();
                look[1].1 = Json::Float(-0.36);
                v.push(("background_adjust".into(), self.adjust(i, 720.0, 480.0, look).unwrap_or(Json::Null)));
            }
            out.push((id.clone(), Json::Obj(v)));
        }
        out
    }

    // -- words that can be read ---------------------------------------------------

    /// The menu drawn small, without its words: light at 360 x 240
    fn drawn(&self, m: &Json) -> Vec<[f64; 3]> {
        let (w, h) = (CANVAS.0, CANVAS.1);
        let mut px = vec![looks::colour(&text(m, "background_color")).0; w * h];
        let lines = 480.0 * self.k;
        let find = |file: &str| self.pictures.iter().find(|p| p.path() == file);
        if let Some(p) = find(&text(m, "background")) {
            self.lay(&mut px, p, m.get("background_adjust"), [0.0, 0.0, 720.0, lines], lines);
        }
        for s in list(m, "shapes") {
            if s.get("page").and_then(whole).unwrap_or(1) != 1 {
                continue;
            }
            let (c, a) = looks::colour(&text(&s, "color"));
            let at = [num(&s, "x", 0.0), num(&s, "y", 0.0), num(&s, "w", 1.0), num(&s, "h", 1.0)];
            let fade = s.get("fade").map(|f| (text(f, "to"), num(f, "hold", 0.0)));
            over(&mut px, at, lines, |fx, fy| (c, a * fade.as_ref().map_or(1.0, |(to, hold)| crate::fades::left(to, *hold, fx, fy))));
        }
        for i in list(m, "images") {
            if let Some(p) = find(&text(&i, "file")) {
                self.lay(&mut px, p, i.get("adjust"), [num(&i, "x", 0.0), num(&i, "y", 0.0), num(&i, "w", 1.0), num(&i, "h", 1.0)], lines);
            }
        }
        px
    }

    fn lay(&self, px: &mut [[f64; 3]], p: &Picture, adjust: Option<&Json>, at: [f64; 4], lines: f64) {
        let none = Json::Null;
        let a = adjust.unwrap_or(&none);
        let crop = a.get("crop").map_or([0.0, 0.0, 1.0, 1.0], |c| [num(c, "x", 0.0), num(c, "y", 0.0), num(c, "w", 1.0), num(c, "h", 1.0)]);
        let (bright, colourful) = (num(a, "brightness", 0.0) * 255.0, num(a, "saturation", 1.0));
        let fade = a.get("fade").cloned().unwrap_or(Json::Null);
        let edges = [num(&fade, "left", 0.0), num(&fade, "right", 0.0), num(&fade, "up", 0.0), num(&fade, "down", 0.0)];
        let img = &p.look.img;
        // (a blur: the mean of what is round the place, near enough for light)
        let reach = num(a, "blur", 0.0) / lines * crop[3] * img.h as f64 * 1.5;
        over(px, at, lines, |fx, fy| {
            let (x, y) = ((crop[0] + fx * crop[2]) * img.w as f64, (crop[1] + fy * crop[3]) * img.h as f64);
            let mut c = [0.0; 3];
            let steps: &[f64] = if reach > 1.0 { &[-1.0, -0.5, 0.0, 0.5, 1.0] } else { &[0.0] };
            let n = (steps.len() * steps.len()) as f64;
            for dy in steps {
                for dx in steps {
                    let q = img.px((x + dx * reach).max(0.0) as usize, (y + dy * reach).max(0.0) as usize);
                    for i in 0..3 {
                        c[i] += q[i] as f64 / n;
                    }
                }
            }
            let grey = 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
            (c.map(|v| (grey + (v - grey) * colourful + bright).clamp(0.0, 255.0)), crate::fades::edge(&edges, fx, fy))
        });
    }

    /// Dark words on a light sky, where every one of them can be read without a veil
    fn night_words(&self, m: &mut Json) {
        let px = self.drawn(m);
        let night = looks::light(looks::colour(NIGHT).0);
        let readable = self.word_boxes(m).iter().filter(|w| !w.3).all(|(at, _, big, _)| {
            let mut light: Vec<f64> = cells(*at, 480.0 * self.k).into_iter().map(|i| looks::light(px[i])).collect();
            light.sort_by(f64::total_cmp);
            looks::contrast(night, light[light.len() / 50]) >= if *big { 3.4 } else { 4.8 }
        });
        let Json::Obj(items) = m else { return };
        if let (true, Some((_, Json::Arr(texts)))) = (readable, items.iter_mut().find(|(k, _)| k == "texts")) {
            for t in texts {
                if let Json::Obj(t) = t {
                    json::set(t, "color", Json::str(NIGHT));
                }
            }
        }
    }

    /// Every word on the menu can be read: where it cannot, the veil under it is made thicker, then longer, then
    /// wider; a spare veil that nothing needs is taken out
    fn guard(&mut self, m: &mut Json) {
        let words = self.word_boxes(m);
        let accent = text(m, "highlight_color");
        let ink = text(m, "text_color");
        let floor = |light: &[f64], share: f64| light[((light.len() - 1) as f64 * share).round() as usize];
        for _ in 0..60 {
            let px = self.drawn(m);
            let mut bad = None;
            for (at, color, big, button) in &words {
                let mut light: Vec<f64> = cells(*at, 480.0 * self.k).into_iter().map(|i| looks::light(px[i])).collect();
                light.sort_by(f64::total_cmp);
                let (lo, hi) = (floor(&light, 0.02), floor(&light, 0.98));
                let own = |c: &str| looks::light(looks::colour(c).0);
                let least = |c: &str| looks::contrast(own(c), lo).min(looks::contrast(own(c), hi));
                if least(color) < if *big { 3.2 } else { 4.8 } || (*button && least(&accent) < 3.2) {
                    bad = Some(*at);
                    break;
                }
            }
            let Some(at) = bad else { break };
            if !self.thicken(m, at) {
                break;
            }
        }
        if let Json::Obj(items) = m {
            if let Some((_, Json::Arr(shapes))) = items.iter_mut().find(|(k, _)| k == "shapes") {
                shapes.retain(|s| !(text(s, "role") == "veil" && looks::colour(&text(s, "color")).1 < 0.01));
            }
            // (the chosen button must differ to a colour-blind viewer too)
            if text(&Json::Obj(items.clone()), "highlight_style") == "shape" && looks::distance(&accent, &ink) < 0.14 {
                json::set(items, "highlight_style", Json::str("underline"));
            }
        }
    }

    /// One step more of what lies under the words at `at`; false: nothing is left to do
    fn thicken(&self, m: &mut Json, at: [f64; 4]) -> bool {
        let Json::Obj(items) = m else { return false };
        let Some((_, Json::Arr(shapes))) = items.iter_mut().find(|(k, _)| k == "shapes") else { return false };
        let lines = 480.0 * self.k;
        let mut done = false;
        for s in shapes.iter_mut().filter(|s| text(s, "role") == "veil") {
            let r = [num(s, "x", 0.0), num(s, "y", 0.0), num(s, "w", 1.0), num(s, "h", 1.0)];
            let meets = at[0] < r[0] + r[2] && r[0] < at[0] + at[2] && at[1] < r[1] + r[3] && r[1] < at[1] + at[3];
            if !meets {
                continue;
            }
            let color = text(s, "color");
            let alpha = looks::colour(&color).1;
            let hold = s.get("fade").map_or(1.0, |f| num(f, "hold", 0.0));
            let to = s.get("fade").map(|f| text(f, "to")).unwrap_or_default();
            let Json::Obj(v) = s else { continue };
            if alpha < 0.959 {
                let a = ((alpha + 0.05).min(0.96) * 255.0).round() as i64;
                json::set(v, "color", Json::Str(format!("{}{a:02X}", &color[..7])));
            } else if hold < 0.7 && !to.is_empty() {
                json::set(v, "fade", obj(vec![("to", Json::Str(to)), ("hold", Json::Float(((hold + 0.1).min(0.7) * 100.0).round() / 100.0))]));
            } else {
                // (wider, towards where it goes out)
                let grown = match to.as_str() {
                    "right" if r[0] + r[2] < 720.0 => ("w", (r[2] + 40.0).min(720.0 - r[0])),
                    "down" if r[1] + r[3] < lines => ("h", (r[3] + 40.0).min(lines - r[1])),
                    "left" if r[0] > 0.0 => ("x", (r[0] - 40.0).max(0.0)),
                    "up" if r[1] > 0.0 => ("y", (r[1] - 40.0).max(0.0)),
                    _ => continue,
                };
                json::set(v, grown.0, int(grown.1));
                if grown.0 == "x" {
                    json::set(v, "w", int(r[2] + r[0] - grown.1));
                } else if grown.0 == "y" {
                    json::set(v, "h", int(r[3] + r[1] - grown.1));
                }
            }
            done = true;
        }
        done
    }

    /// Where the words of the first page and of every other stand: (box, colour, large, a button)
    fn word_boxes(&self, m: &Json) -> Vec<([f64; 4], String, bool, bool)> {
        let ink = text(m, "text_color");
        let mut out = vec![];
        for (key, words) in [("texts", "text"), ("buttons", "label")] {
            for e in list(m, key) {
                let size = num(&e, "size", 20.0);
                let w = text(&e, words);
                let font = text(&e, "font").rsplit('/').next().map(|f| f.trim_end_matches(".ttf").to_string()).filter(|f| !f.is_empty());
                let gap = num(&e, "letter_spacing", 0.0);
                let color = Some(text(&e, "color")).filter(|c| !c.is_empty()).unwrap_or_else(|| ink.clone());
                let at = if e.get("vertical").is_some_and(Json::truthy) {
                    [num(&e, "x", 0.0), num(&e, "y", 0.0), size * self.squeeze, w.chars().count() as f64 * (size + gap)]
                } else {
                    let rows: Vec<&str> = w.split('\n').collect();
                    let wide = rows.iter().map(|r| self.width(&font, r, size, gap)).fold(0.0, f64::max);
                    let own = self.metrics(&font).and_then(|f| f.line_height().ok()).unwrap_or(1.3);
                    [num(&e, "x", 0.0), num(&e, "y", 0.0), wide, size * 1.05 + (rows.len() - 1) as f64 * (own * size + num(&e, "line_spacing", 0.0))]
                };
                out.push((at, color, size >= 40.0 * self.k, key == "buttons"));
            }
        }
        out
    }
}

/// "play_2" is the play button of the second page
fn bare_id(id: &str) -> String {
    match id.rsplit_once('_') {
        Some((head, n)) if ["play", "chapters", "setup", "back", "prev", "next"].contains(&head) && n.chars().all(|c| c.is_ascii_digit()) => head.to_string(),
        _ => id.to_string(),
    }
}

fn made_id(id: &str) -> bool {
    ["play", "chapters", "setup", "back", "prev", "next"].contains(&id)
}

/// The words of a menu's text that has this role
fn said(m: &Json, role: &str) -> Option<String> {
    list(m, "texts").iter().find(|t| text(t, "role") == role).map(|t| text(t, "text"))
}

/// The words of a role as they were given, unless they have been written anew since
fn given(m: &Json, role: &str) -> Option<String> {
    let now = said(m, role)?;
    let was = m.get("design").and_then(|d| d.get("words")).map(|w| text(w, role)).unwrap_or_default();
    let plain = |s: &str| s.chars().filter(|c| !c.is_whitespace()).collect::<String>().to_uppercase();
    let (a, b) = (plain(&now), plain(&was));
    Some(if !b.is_empty() && (a == b || a.strip_suffix('…').is_some_and(|a| b.starts_with(a))) { was } else { now })
}

/// What a person put on the menu stays as and where it is, over the design; its music, its loop and the rest too
fn kept(m: &mut Vec<(String, Json)>, old: &Old) {
    let id = text(&Json::Obj(m.clone()), "id");
    let Some((_, Json::Obj(was))) = old.members.iter().find(|(_, o)| text(o, "id") == id) else { return };
    let by_hand = !was.iter().any(|(k, _)| k == "design");
    let mut most = 1;
    for key in ["shapes", "images", "texts", "buttons"] {
        let mut mine: Vec<Json> = list(&Json::Obj(was.clone()), key).into_iter().filter(|e| text(e, "role").is_empty()).collect();
        if by_hand {
            // (made by hand: its words and buttons are the design's now; its shapes are switched off, not lost)
            match key {
                "shapes" => mine.iter_mut().for_each(|e| {
                    if let Json::Obj(e) = e {
                        json::set(e, "hidden", Json::Bool(true));
                    }
                }),
                "buttons" => mine.retain(|b| b.get("image").is_some_and(Json::truthy) || b.get("thumbnail").is_some_and(Json::truthy)),
                "texts" => {
                    let taken = by_size(&Json::Obj(was.clone()));
                    mine.retain(|t| !taken.iter().take(2).any(|x| x == t));
                }
                _ => {}
            }
        }
        if mine.is_empty() {
            continue;
        }
        most = mine.iter().filter_map(|e| e.get("page").and_then(whole)).fold(most, i64::max);
        let mut all = list(&Json::Obj(m.clone()), key);
        let ids: Vec<String> = mine.iter().map(|e| text(e, "id")).filter(|i| !i.is_empty()).collect();
        all.retain(|e| !ids.contains(&text(e, "id")));
        all.extend(mine);
        json::set(m, key, Json::Arr(all));
    }
    let pages = m.iter().find(|(k, _)| k == "pages").and_then(|(_, v)| whole(v)).unwrap_or(1).max(most);
    if pages > 1 {
        json::set(m, "pages", Json::Int(pages));
    }
    let ids: Vec<String> = list(&Json::Obj(m.clone()), "buttons").iter().map(|b| text(b, "id")).collect();
    for (k, v) in was {
        let gone = k == "default_button" && v.as_str().is_some_and(|b| !ids.iter().any(|i| i == b));
        if !DRESS.contains(&k.as_str()) && !gone {
            json::set(m, k, v.clone());
        }
    }
}

/// A menu's texts, the largest first
fn by_size(m: &Json) -> Vec<Json> {
    let mut v = list(m, "texts");
    let size = num(m, "font_size", 32.0);
    v.retain(|t| !t.get("hidden").is_some_and(Json::truthy));
    v.sort_by(|a, b| num(b, "size", size).total_cmp(&num(a, "size", size)));
    v
}

// -- a change -----------------------------------------------------------------------------------

/// What is changed
#[derive(Clone, Debug, Default)]
pub struct Change {
    pub menu: String,
    /// None: the design it has, set again (another shape of screen, new titles)
    pub design: Option<String>,
    pub view: Option<String>,
    /// this menu, not the set it was made with
    pub only: bool,
    pub lang: String,
    pub colors: Vec<(String, String)>,
    /// keep colours that were chosen by hand, in the same design
    pub keep_colors: bool,
    pub pictures: Option<Vec<Picture>>,
    pub add: bool,
    /// as a pop-up menu it shows all of itself (`popup_shows`), not its buttons alone
    pub popup: bool,
}

/// change(...): the same words, buttons and pictures in another design
pub fn change(cx: &Cx, p: &Project, project: &Json, how: &Change, fonts: &Fonts) -> Result<Set> {
    let menus = list(project, "menus");
    let Some(m) = menus.iter().find(|m| text(m, "id") == how.menu) else {
        return oncemore("ProjectError", format!("There is no menu \"{}\".", how.menu), vec![("code", Json::str("no_such_menu"))]);
    };
    if m.get("psd").is_some_and(Json::truthy) {
        return oncemore("ProjectError", "This menu comes from a Photoshop file, so its design is changed there.", vec![("code", Json::str("design_psd"))]);
    }
    let was = m.get("design").cloned().unwrap_or(Json::Null);
    let by_hand = !was.truthy();
    let set = Some(text(&was, "set")).filter(|s| !s.is_empty()).unwrap_or_else(|| how.menu.clone());
    let part = |m: &Json| m.get("design").map(|d| text(d, "part")).filter(|p| !p.is_empty()).unwrap_or_else(|| "top".into());
    let mine: Vec<&Json> = menus.iter().filter(|x| x.get("design").is_some_and(|d| text(d, "set") == set)).collect();
    let only = how.only || by_hand || mine.is_empty();
    let members: Vec<(String, Json)> = if only { vec![(part(m), m.clone())] } else { mine.iter().map(|m| (part(m), (*m).clone())).collect() };
    let top = members.iter().find(|(p, _)| p == "top").unwrap_or(&members[0]).1.clone();
    let same = how.design.as_ref().is_none_or(|d| *d == text(&was, "id"));
    let design = named(&how.design.clone().unwrap_or_else(|| text(&was, "id")))?;
    let mut buttons: Vec<Json> = vec![];
    for (_, m) in &members {
        for b in list(m, "buttons") {
            let taken = !text(&b, "role").is_empty() || (by_hand && !b.get("image").is_some_and(Json::truthy) && !b.get("thumbnail").is_some_and(Json::truthy));
            if taken && !buttons.iter().any(|x| text(x, "action") == text(&b, "action")) {
                buttons.push(b);
            }
        }
    }
    // (a list has it in the row under the names; everywhere else it comes first)
    if let Some(i) = buttons.iter().position(|b| text(b, "action") == "playall" && text(b, "role") == "nav") {
        let b = buttons.remove(i);
        buttons.insert(0, b);
    }
    // a name that was too long for the design it had is whole again
    for b in &mut buttons {
        let (label, action) = (text(b, "label"), text(b, "action"));
        let name = p.titles.iter().find(|t| action == format!("title:{}", t.id)).and_then(|t| t.name.as_str().map(String::from)).unwrap_or_default();
        if let (Some(cut), Json::Obj(o)) = (label.strip_suffix('…'), &mut *b) {
            if name.starts_with(cut) {
                json::set(o, "label", Json::Str(name));
            }
        }
    }
    let labels: Vec<String> = buttons.iter().map(|b| text(b, "label")).collect();
    let speaks = |ja: bool| labels.iter().any(|l| Say { ja }.words().contains(&l.as_str()));
    let lang = if speaks(true) { "ja".to_string() } else if speaks(false) { "en".into() } else { how.lang.clone() };
    let largest = by_size(&top);
    let words_of = |role: &str, n: usize| if by_hand { largest.get(n).map(|t| text(t, "text")) } else { given(&top, role) }.unwrap_or_default();
    // its pictures: those it was made from, and one the person put in a picture's place
    let taken = list(&was, "pictures");
    let mut pictures = vec![];
    let own = |file: &str| !file.is_empty() && !taken.iter().any(|t| format!("media/stills/{}", stills::file_name(&text(t, "title"), num(t, "time", 0.0))) == file);
    let mut files: Vec<String> = vec![text(&top, "background")];
    files.extend(list(&top, "images").iter().filter(|i| text(i, "role") == "picture").map(|i| text(i, "file")));
    let files: Vec<String> = files.into_iter().filter(|f| own(f)).collect();
    match &how.pictures {
        Some(v) => pictures.extend(v.iter().cloned()),
        None => {
            for f in files {
                if let Some(look) = stills::look_file(cx, &join(&p.base_dir, &f))? {
                    pictures.push(Picture { title: String::new(), time: 0.0, score: 1.0, look, file: Some(f) });
                }
            }
            for t in &taken {
                let (title, time) = (text(t, "title"), num(t, "time", 0.0));
                let Some(played) = p.titles.iter().find(|t| t.id == title).and_then(|t| stills::played(cx, p, t)) else { continue };
                if let Some(look) = stills::look(cx, p, &played, time)? {
                    pictures.push(Picture { title, time, score: 0.5, look, file: None });
                }
            }
        }
    }
    let picked = !pictures.is_empty();
    if pictures.is_empty() {
        let found = stills::find(cx, p, &[], true)?;
        pictures = found.into_iter().map(|s| Picture { title: s.title, time: s.time, score: s.score, look: s.look, file: None }).collect();
    }
    let mut words = Words {
        heading: words_of("heading", 0),
        sub: words_of("sub", 1),
        lang,
        chapters: how.add,
        colors: how.colors.clone(),
        view: how.view.clone().or_else(|| same.then(|| text(&was, "view")).filter(|v| !v.is_empty())),
        picked,
        top: Some(if part(&top) == "top" { text(&top, "id") } else { set.clone() }),
        old: Some(Old { members: members.clone(), buttons, add: how.add, only }),
    };
    if same && how.keep_colors {
        // (a colour that is not the one its old pictures give was chosen by hand)
        let plain = Words { old: None, top: None, colors: vec![], ..words.clone() };
        let old: Vec<Picture> = taken.iter().take(1).filter_map(|t| pictures.iter().find(|p| p.title == text(t, "title") && p.time == num(t, "time", 0.0)).cloned()).collect();
        if how.pictures.is_none() || !old.is_empty() {
            let mut from = if how.pictures.is_none() { pictures.clone() } else { old };
            from.extend(pictures.iter().filter(|p| !from.iter().any(|f| f.title == p.title && f.time == p.time)).cloned().collect::<Vec<_>>());
            let given = Words { picked: true, ..plain };
            let made = fill(&design, project, &from, &given, fonts)?;
            let made = made.menus.first().and_then(|m| m.get("design")).and_then(|d| d.get("colors")).cloned().unwrap_or(Json::Null);
            let now = was.get("colors").cloned().unwrap_or(Json::Null);
            words.colors = ["deep", "ink", "accent"].iter().filter(|k| !text(&now, k).is_empty() && text(&now, k) != text(&made, k)).map(|k| (k.to_string(), text(&now, k))).collect();
            words.colors.retain(|(k, _)| !how.colors.iter().any(|(x, _)| x == k));
            words.colors.extend(how.colors.iter().cloned());
        }
    }
    let mut out = if only && part(m) != "top" { one_list(&design, project, &pictures, &words, fonts, m, &set)? } else { fill(&design, project, &pictures, &words, fonts)? };
    if only {
        // (the other menus of the set, and the chapter pages, stay in the design they have)
        let id = text(m, "id");
        out.menus.retain(|x| text(x, "id") == id || !menus.iter().any(|y| text(y, "id") == text(x, "id")));
        out.disc = Json::Obj(vec![]);
        out.titles.clear();
    }
    // (a pop-up menu is seen over the film, never with its background: dark words are for paper, so the paper comes
    // with them where all of the menu is shown, and it is said where its buttons come alone)
    let disc = project.get("disc").cloned().unwrap_or(Json::Null);
    let lines = if text(&disc, "standard") == "PAL" { 576 } else { 480 };
    for made in &mut out.menus {
        let (id, paper) = (text(made, "id"), text(made, "background_color"));
        let over = text(&disc, "format") == "bluray" && list(project, "titles").iter().any(|t| text(t, "remote_menu").trim_start_matches("menu:") == id);
        if !over || looks::light(looks::colour(&text(made, "text_color")).0) >= 0.18 {
            continue;
        }
        let mut shapes = list(made, "shapes");
        let Json::Obj(m) = made else { continue };
        if how.popup {
            json::set(m, "popup_shows", Json::str("all"));
        }
        if paper.len() < 7 || !m.iter().any(|(k, v)| k == "popup_shows" && v.as_str() == Some("all")) {
            out.notes.push(obj(vec![("code", Json::str("design_popup_dark")), ("menu", Json::Str(id))]));
            continue;
        }
        let place = [("x", 0), ("y", 0), ("w", 720), ("h", lines)].into_iter().map(|(k, v)| (k, Json::Int(v)));
        shapes.insert(0, obj(place.chain([("color", Json::Str(format!("{}E6", &paper[..7]))), ("role", Json::str("panel"))]).collect()));
        json::set(m, "shapes", Json::Arr(shapes));
    }
    out.gone = members.iter().map(|(_, m)| text(m, "id")).filter(|id| !out.menus.iter().any(|m| text(m, "id") == *id)).collect();
    Ok(out)
}

/// One list of a set alone in another design
fn one_list(design: &Json, project: &Json, pictures: &[Picture], words: &Words, fonts: &Fonts, m: &Json, set: &str) -> Result<Set> {
    let mut whole = words.clone();
    let old = whole.old.take().unwrap_or_default();
    let mut out = fill(design, project, pictures, &whole, fonts)?;
    let mut f = filling(design, project, pictures, words, fonts);
    let (view, main, _) = f.best_view();
    f.resolve_colors(&view, main);
    let items: Vec<Entry> = old
        .buttons
        .iter()
        .filter(|b| !text(b, "action").starts_with("page:") && text(b, "action") != format!("menu:{set}"))
        .map(|b| Entry { id: text(b, "id"), label: text(b, "label"), action: text(b, "action"), own: Some(b.clone()) })
        .collect();
    let heading = said(m, "heading").unwrap_or_default();
    let Json::Obj(mut made) = f.index(&text(m, "id"), &heading, &items, set, main) else { return Ok(out) };
    let first = out.menus.first().and_then(|m| m.get("design")).cloned();
    if let Some(Json::Obj(mut d)) = first {
        json::set(&mut d, "view", view.get("id").cloned().unwrap_or(Json::Null));
        json::set(&mut d, "set", Json::str(set));
        json::set(&mut d, "part", m.get("design").and_then(|d| d.get("part")).cloned().unwrap_or_else(|| Json::str("index")));
        made.insert(1, ("design".into(), Json::Obj(d)));
    }
    kept(&mut made, &old);
    out.files = f.files();
    out.fonts = f.set_fonts.clone();
    out.notes = f.notes.clone();
    out.menus = vec![Json::Obj(made)];
    Ok(out)
}

/// The project with a set put in: its menus where they were or at the end, the chapter menus' look, and nothing
/// leading to a menu or a button that is gone
pub fn put(project: &Json, set: &Set, first: bool) -> Json {
    let Json::Obj(mut p) = project.clone() else { return project.clone() };
    let mut menus = list(project, "menus");
    let at = menus.iter().position(|m| set.gone.contains(&text(m, "id")) || set.menus.iter().any(|n| text(n, "id") == text(m, "id")));
    let mut at = at.unwrap_or(menus.len());
    let top = set.menus.first().map(|m| text(m, "id")).unwrap_or_default();
    menus.retain(|m| !set.gone.contains(&text(m, "id")));
    for n in &set.menus {
        match menus.iter().position(|m| text(m, "id") == text(n, "id")) {
            Some(i) => {
                menus[i] = n.clone();
                at = i + 1;
            }
            None => {
                menus.insert(at.min(menus.len()), n.clone());
                at += 1;
            }
        }
    }
    json::set(&mut p, "menus", Json::Arr(menus.clone()));
    if let Some((_, Json::Obj(disc))) = p.iter_mut().find(|(k, _)| k == "disc") {
        if let Json::Obj(patch) = &set.disc {
            for (k, v) in patch {
                let mut now = match disc.iter().find(|(x, _)| x == k) {
                    Some((_, Json::Obj(o))) => o.clone(),
                    _ => vec![],
                };
                // (the look is the design's as a whole: a picture under a paper design would stay otherwise)
                now.retain(|(x, _)| !["background", "background_adjust", "background_color", "normal_color"].contains(&x.as_str()));
                if let Json::Obj(v) = v {
                    v.iter().for_each(|(x, y)| json::set(&mut now, x, y.clone()));
                }
                json::set(disc, k, Json::Obj(now));
            }
        }
        if first || !disc.iter().any(|(k, _)| k == "first_play") {
            json::set(disc, "first_play", Json::Str(format!("menu:{top}")));
        }
    }
    if let Some((_, Json::Arr(titles))) = p.iter_mut().find(|(k, _)| k == "titles") {
        for t in titles.iter_mut() {
            let id = text(t, "id");
            if let (Some((_, v)), Json::Obj(t)) = (set.titles.iter().find(|(k, _)| *k == id), t) {
                json::set(t, "auto_chapter_menu", v.clone());
            }
        }
    }
    let ids: Vec<(String, Vec<String>)> = menus.iter().map(|m| (text(m, "id"), list(m, "buttons").iter().map(|b| text(b, "id")).collect())).collect();
    let mut p = Json::Obj(p);
    relink(&mut p, &|s: &str| {
        let mut w = s.strip_prefix("menu:")?.splitn(2, ':');
        let (id, button) = (w.next()?.to_string(), w.next().map(String::from));
        if set.gone.contains(&id) {
            return Some(format!("menu:{top}"));
        }
        let ours = set.menus.iter().any(|m| text(m, "id") == id);
        let lost = button.is_some_and(|b| !ids.iter().any(|(i, bs)| *i == id && bs.contains(&b)));
        (ours && lost).then(|| format!("menu:{id}"))
    });
    p
}

fn relink(v: &mut Json, to: &dyn Fn(&str) -> Option<String>) {
    match v {
        Json::Str(s) => {
            if let Some(n) = to(s) {
                *s = n;
            }
        }
        Json::Arr(a) => a.iter_mut().for_each(|x| relink(x, to)),
        Json::Obj(o) => o.iter_mut().filter(|(k, _)| !matches!(k.as_str(), "text" | "label" | "name")).for_each(|(_, x)| relink(x, to)),
        _ => {}
    }
}

/// The project without what a search for pictures does not ask about, so that a menu half made, or one of a kind to
/// come, does not stand in its way
pub fn bare(project: &Json) -> Json {
    let some = |v: &Json, keys: &[&str]| match v {
        Json::Obj(o) => Json::Obj(o.iter().filter(|(k, _)| keys.contains(&k.as_str())).cloned().collect()),
        v => v.clone(),
    };
    let titles = list(project, "titles").iter().map(|t| some(t, &["id", "name", "source", "in", "out", "slideshow", "clips", "chapters", "aspect", "tone_map", "scan"])).collect();
    obj(vec![
        ("version", project.get("version").cloned().unwrap_or(Json::Int(1))),
        ("disc", some(&project.get("disc").cloned().unwrap_or(Json::Null), &["label", "standard", "aspect", "thumbnail_offset"])),
        ("titles", Json::Arr(titles)),
    ])
}

/// The set's pictures and fonts as files of the project; a picture that cannot be written is taken out of the menus
pub fn write(cx: &Cx, p: &Project, set: &mut Set) -> Result<()> {
    copy_fonts(&p.base_dir, &set.fonts)?;
    for f in set.files.clone() {
        let (title, time, path) = (text(&f, "title"), num(&f, "time", 0.0), text(&f, "path"));
        let played = p.titles.iter().find(|t| t.id == title).and_then(|t| stills::played(cx, p, t));
        let made = match played {
            Some(t) => stills::write(cx, p, &t, time)?,
            None => None,
        };
        if made.is_none() {
            no_still(set, title, &path);
        }
    }
    Ok(())
}

/// A picture that could not be taken: said, and left out wherever the set has it
fn no_still(set: &mut Set, title: String, path: &str) {
    set.notes.push(obj(vec![("code", Json::str("no_still")), ("title", Json::Str(title))]));
    for m in set.menus.iter_mut() {
        without(m, path);
    }
    without_background(&mut set.disc, "chapter_menu", path);
    set.titles.iter_mut().for_each(|(_, t)| without(t, path));
}

/// The project as it would be with this set, to be looked at before it is made: nothing is written into it. The
/// pictures are those kept of the search, the fonts the app's own.
pub fn tried(cx: &Cx, p: &Project, project: &Json, set: &mut Set) -> Result<Json> {
    let mut at: HashMap<String, String> = set.fonts.iter().map(|f| (format!("media/fonts/{f}.ttf"), join(&fonts_dir(), &format!("{f}.ttf")))).collect();
    for f in set.files.clone() {
        let (title, path) = (text(&f, "title"), text(&f, "path"));
        let played = p.titles.iter().find(|t| t.id == title).and_then(|t| stills::played(cx, p, t));
        match played.map_or(Ok(None), |t| stills::aside(cx, p, &t, num(&f, "time", 0.0)))? {
            Some(file) => {
                at.insert(path, file);
            }
            None => no_still(set, title, &path),
        }
    }
    let mut out = put(project, set, true);
    relink(&mut out, &|s: &str| at.get(s).cloned());
    Ok(out)
}

fn without_background(v: &mut Json, key: &str, path: &str) {
    if let Json::Obj(o) = v {
        if let Some((_, x)) = o.iter_mut().find(|(k, _)| k == key) {
            without(x, path);
        }
    }
}

fn without(m: &mut Json, path: &str) {
    let Json::Obj(m) = m else { return };
    if m.iter().any(|(k, v)| k == "background" && v.as_str() == Some(path)) {
        m.retain(|(k, _)| k != "background" && k != "background_adjust");
    }
    if let Some((_, Json::Arr(images))) = m.iter_mut().find(|(k, _)| k == "images") {
        images.retain(|i| text(i, "file") != path);
    }
}

/// Shipped fonts into the project's media/fonts, once
pub fn copy_fonts(base: &str, names: &[String]) -> Result<()> {
    let to = join(base, "media/fonts");
    for f in names {
        let (from, path) = (join(&fonts_dir(), &format!("{f}.ttf")), join(&to, &format!("{f}.ttf")));
        let size = |p: &str| std::fs::metadata(p).map(|m| m.len()).ok();
        if size(&path).is_some() && size(&path) == size(&from) {
            continue;
        }
        crate::pyos::makedirs(&to, true)?;
        let part = format!("{path}.part");
        let done = std::fs::copy(&from, &part).and_then(|_| std::fs::rename(&part, &path));
        if let Err(e) = done {
            return oncemore("OncemoreError", format!("cannot write the font {path}: {e}"), vec![]);
        }
    }
    Ok(())
}

/// A note as the command line says it
pub fn note_en(n: &Json) -> String {
    let t = |k: &str| n.get(k).map(Json::to_str).unwrap_or_default();
    match t("code").as_str() {
        "no_still" => format!("No picture could be taken from \"{}\"; the design's colour is used.", t("title")),
        "design_font_lacks" => format!("\"{}\" has {}, which the design's font lacks; another font is used for it.", t("text"), t("chars")),
        "design_popup_dark" => format!("\"{}\" is a pop-up menu with dark words; over the film they may not be readable.", t("menu")),
        "design_name_cut" if t("n") == "1" => "1 name is too long for the menu and ends in \"…\".".into(),
        "design_name_cut" => format!("{} names are too long for the menu and end in \"…\".", t("n")),
        c => c.to_string(),
    }
}

/// A refusal as the page's cards say it
pub fn told(e: &crate::errors::PyErr) -> Json {
    let (message, more) = e.message.split_once("\0\0").unwrap_or((&e.message, "{}"));
    let more = json::parse(more).unwrap_or(Json::Null);
    obj(vec![("error", Json::str(message)), ("code", more.get("code").cloned().unwrap_or(Json::Null)), ("params", more.get("params").cloned().unwrap_or(Json::Null))])
}

/// blurred, darker and paler: what lies under a list
fn soft_look() -> Vec<(&'static str, Json)> {
    vec![("saturation", Json::Float(0.8)), ("brightness", Json::Float(-0.2)), ("blur", Json::Float(14.0))]
}

/// The keys of a button a design decides; everything else on it is the person's
const LOOKS: [&str; 24] = [
    "x", "y", "size", "color", "font", "page", "role", "width", "outline", "outline_width", "shadow", "shadow_offset", "shadow_blur", "glow", "gradient", "bold", "italic", "letter_spacing",
    "highlight", "highlight_area", "highlight_image", "rotate", "flip", "underline",
];
/// The keys of a menu a design decides
const DRESS: [&str; 19] = [
    "design", "background", "background_color", "background_adjust", "shapes", "images", "texts", "buttons", "pages", "page_looks", "text_color", "highlight_color",
    "select_color", "normal_color", "highlight_style", "highlight_width", "highlight_text_color", "normal_width", "highlight_glow",
];

const CANVAS: (usize, usize) = (240, 160);

/// Paint a part of the small canvas: `f` gives the colour and how opaque it is at (x, y) of the part, each 0 to 1
fn over(px: &mut [[f64; 3]], at: [f64; 4], lines: f64, f: impl Fn(f64, f64) -> ([f64; 3], f64)) {
    let (sx, sy) = (720.0 / CANVAS.0 as f64, lines / CANVAS.1 as f64);
    for y in 0..CANVAS.1 {
        let fy = ((y as f64 + 0.5) * sy - at[1]) / at[3];
        if !(0.0..1.0).contains(&fy) {
            continue;
        }
        for x in 0..CANVAS.0 {
            let fx = ((x as f64 + 0.5) * sx - at[0]) / at[2];
            if (0.0..1.0).contains(&fx) {
                let (c, a) = f(fx, fy);
                let p = &mut px[y * CANVAS.0 + x];
                for i in 0..3 {
                    p[i] = p[i] * (1.0 - a) + c[i] * a;
                }
            }
        }
    }
}

/// The canvas' cells under a box of the menu, never none
fn cells(at: [f64; 4], lines: f64) -> Vec<usize> {
    let (sx, sy) = (720.0 / CANVAS.0 as f64, lines / CANVAS.1 as f64);
    let (x0, y0) = ((at[0] / sx).floor().max(0.0) as usize, (at[1] / sy).floor().max(0.0) as usize);
    let (x1, y1) = (((at[0] + at[2]) / sx).ceil() as usize, ((at[1] + at[3]) / sy).ceil() as usize);
    let (x0, y0) = (x0.min(CANVAS.0 - 1), y0.min(CANVAS.1 - 1));
    (y0..y1.clamp(y0 + 1, CANVAS.1)).flat_map(|y| (x0..x1.clamp(x0 + 1, CANVAS.0)).map(move |x| y * CANVAS.0 + x)).collect()
}

trait AtLeastOne {
    fn max_1(self) -> Json;
}

impl AtLeastOne for Json {
    fn max_1(self) -> Json {
        match self {
            Json::Int(v) => Json::Int(v.max(1)),
            v => v,
        }
    }
}
