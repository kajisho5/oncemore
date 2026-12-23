//! What should come: the project the disc was built from, followed key by key beside the disc's own player.
//!
//! A DVD's project is followed by the app's simulator (`simulate.rs`), whose rules are the preview's. A Blu-ray's is
//! followed by `Asked` in `bdpair.rs`, for the simulator follows a DVD.

use std::collections::HashMap;

use super::dvdnav::{Area, Dvd};
use super::dvdplay::{Dead, Key, Place, Player, Seen, State};
use super::files::Files;
use super::walk::{Outcome, Pair, Press, Spot};
use super::words::{say, Names, Say};
use crate::json::Json;
use crate::model::Project;
use crate::simulate::{angle_of, Geom, Simulator, S};

/// The project as it was built, and what is known of it from the build or from its files.
pub struct Expect {
    pub project: Project,
    pub layouts: Vec<(String, Vec<Geom>)>,
    /// what the build said of it (`build.summary`): lengths, subtitles
    pub summary: Json,
    /// the encoded files that went on the disc (`made.rs`), None when the disc is tried later without them
    pub made: Option<super::made::Made>,
    /// the project file's text as it was read for this
    pub text: Option<String>,
}

fn text(v: &Json) -> Option<String> {
    v.as_str().map(|s| s.split_whitespace().collect::<Vec<_>>().join(" ")).filter(|s| !s.is_empty())
}

impl Expect {
    /// the summary's words on a title
    fn said(&self, id: &str) -> Option<&Json> {
        self.summary.get("titles")?.as_arr()?.iter().find(|t| t.get("id").and_then(Json::as_str) == Some(id))
    }

    /// the length in seconds a title should have
    pub fn length(&self, id: &str) -> Option<f64> {
        self.said(id)?.get("duration").map(Json::f).filter(|v| *v > 0.0)
    }

    /// how many texts a title's subtitle track has
    pub fn cues(&self, id: &str, track: usize) -> i64 {
        self.said(id).and_then(|t| t.get("subtitles")?.as_arr()?.get(track)?.get("cues").map(|v| v.f() as i64)).unwrap_or(0)
    }

    pub fn made_of(&self, id: &str, angle: usize) -> Option<&super::made::Encoded> {
        self.made.as_ref()?.titles.iter().find(|t| t.0 == id && t.1 == angle).map(|t| &t.2)
    }

    pub fn names(&self) -> Names {
        let p = &self.project;
        Names {
            titles: p.titles.iter().map(|t| (t.id.clone(), Say::same(text(&t.name).unwrap_or(t.id.clone())))).collect(),
            menus: p.menus.iter()
                .map(|m| (m.id.clone(), m.buttons.iter().map(|b| (b.id.clone(), text(&b.label).unwrap_or(b.id.clone()))).collect()))
                .collect(),
        }
    }

    /// every place of the project: each button, each chapter
    pub fn spots(&self) -> Vec<Spot> {
        let mut out = vec![];
        for m in &self.project.menus {
            if m.buttons.is_empty() {
                out.push(Spot::Menu { id: m.id.clone(), button: None });
            }
            out.extend(m.buttons.iter().map(|b| Spot::Menu { id: m.id.clone(), button: Some(b.id.clone()) }));
        }
        for t in &self.project.titles {
            out.extend((1..=t.chapters.len().max(1) as i64).map(|chapter| Spot::Title { id: t.id.clone(), chapter }));
        }
        out
    }
}

pub(super) fn get<'b>(s: &'b S, k: &str) -> &'b Json {
    static NULL: Json = Json::Null;
    s.iter().find(|(x, _)| x == k).map(|(_, v)| v).unwrap_or(&NULL)
}

pub(super) fn mark_of(parts: &impl std::hash::Hash) -> u64 {
    use std::hash::Hasher;
    let mut h = std::collections::hash_map::DefaultHasher::new();
    parts.hash(&mut h);
    h.finish()
}

fn hash_json(v: &Json, h: &mut Vec<u8>) {
    match v {
        Json::Obj(o) => o.iter().for_each(|(k, v)| {
            h.extend(k.as_bytes());
            hash_json(v, h)
        }),
        Json::Arr(a) => a.iter().for_each(|v| hash_json(v, h)),
        v => {
            h.extend(v.to_str().as_bytes());
            h.push(0)
        }
    }
}

pub(super) fn dead(d: Dead) -> Outcome {
    match d {
        Dead::NoEnd => Outcome::NoEnd,
        Dead::NoSuchPlace(w) => Outcome::NoPlace(w),
        Dead::NotKnown(w) => Outcome::Unknown(w),
        Dead::Damaged(w) => Outcome::Damaged(w),
    }
}

/// A DVD: `dvdplay` and the simulator.
pub struct DvdPair<'a> {
    p: &'a Project,
    dvd: &'a Dvd,
    pub player: Player<'a>,
    sim: Simulator<'a>,
    s: S,
    /// program chain of title set 1's menus -> (menu, whether its buttons are there)
    chains: HashMap<u16, (usize, bool)>,
    seen: Option<Seen>,
    /// the title's buttons over the picture are not what the chapter's beginning shows
    default_audio: bool,
}

impl<'a> DvdPair<'a> {
    pub fn new(files: &'a Files, dvd: &'a Dvd, e: &'a Expect) -> DvdPair<'a> {
        let p = &e.project;
        let mut sim = Simulator::new(p, 1, true);
        sim.layouts = e.layouts.clone();
        let mut chains = HashMap::new();
        for (k, m) in p.menus.iter().enumerate() {
            chains.insert(m.number as u16, (k, !m.buttons_at_loop));
            if m.buttons_at_loop {
                chains.insert(m.loop_pgc as u16, (k, true));
            }
        }
        let default_audio = crate::author::default_audio(p).is_some();
        DvdPair { p, dvd, player: Player::new(files, dvd), sim, s: vec![], chains, seen: None, default_audio }
    }

    fn asked(&self) -> Spot {
        let s = &self.s;
        match get(s, "domain").as_str() {
            Some("menu") => {
                let id = get(s, "menu").to_str();
                let m = self.p.menu(&id);
                let k = get(s, "button").f() as usize;
                let button = m.and_then(|m| m.buttons.get(k.wrapping_sub(1))).map(|b| b.id.clone());
                Spot::Menu { id, button }
            }
            Some("title") => Spot::Title { id: get(s, "title").to_str(), chapter: get(s, "chapter").f() as i64 },
            _ => Spot::Stopped,
        }
    }

    fn came(&self, seen: &Seen) -> Spot {
        match seen.place {
            Place::Stopped => Spot::Stopped,
            Place::Title { number, chapter } => match self.p.titles.iter().find(|t| t.global_number == number as i64 && number > 0) {
                Some(t) => Spot::Title { id: t.id.clone(), chapter: chapter as i64 },
                None => Spot::Other(say(format!("title {number}, which is not in the project"), format!("プロジェクトにないタイトル {number}"))),
            },
            Place::Menu { titleset, chain } => match self.chains.get(&chain).filter(|_| titleset == 1) {
                Some(&(k, _)) => {
                    let m = &self.p.menus[k];
                    let button = seen.lit.and_then(|b| m.buttons.get(b as usize - 1)).map(|b| b.id.clone());
                    Spot::Menu { id: m.id.clone(), button }
                }
                None => Spot::Other(say("a menu that is not in the project", "プロジェクトにないメニュー")),
            },
        }
    }

    /// a link's video, or the beginning of a menu whose buttons come later: it plays by itself
    fn between(&self, seen: &Seen) -> bool {
        match seen.place {
            Place::Menu { titleset: 1, chain } => match self.chains.get(&chain) {
                Some(&(_, there)) => !there,
                None => chain as i64 > self.p.menus.len() as i64 && seen.lit.is_none(),
            },
            _ => false,
        }
    }

    fn compare(&mut self, answer: Result<Seen, Dead>, asked: crate::errors::Result<()>) -> Outcome {
        let mut seen = match answer {
            Ok(s) => s,
            Err(d) => return dead(d),
        };
        for _ in 0..9 {
            if !self.between(&seen) {
                break;
            }
            seen = match self.player.press(Key::End) {
                Ok(s) => s,
                Err(d) => return dead(d),
            };
        }
        self.seen = Some(seen);
        if let Err(e) = asked {
            return Outcome::Unknown(super::words_of(&e));
        }
        let (want, got) = (self.asked(), self.came(&seen));
        if want != got {
            return Outcome::Wrong { want, got };
        }
        if seen.place == Place::Stopped {
            return Outcome::Right;
        }
        let track = |n: i64, en: &str, ja: &str| match n {
            0 => say(format!("{en} off"), format!("{ja}なし")),
            n => say(format!("{en} {n}"), format!("{ja} {n}")),
        };
        let sound = get(&self.s, "audio").f() as i64;
        let has = if seen.sound == 15 { if self.default_audio { -1 } else { 1 } } else { seen.sound as i64 + 1 };
        if sound != has {
            return Outcome::Stream { track: track(sound, "sound", "音声"), got: track(has.max(0), "sound", "音声") };
        }
        let sub = get(&self.s, "subtitle").f() as i64;
        let has = seen.subtitle.map_or(0, |k| k as i64 + 1);
        if sub != has {
            return Outcome::Stream { track: track(sub, "subtitles", "字幕"), got: track(has, "subtitles", "字幕") };
        }
        if let Spot::Title { id, .. } = &want {
            if let Some(t) = self.p.title(id).filter(|t| !t.angles.is_empty()) {
                let most = 1 + t.angles.len() as i64;
                let (a, b) = (angle_of(&self.s, t), if (1..=most).contains(&(seen.angle as i64)) { seen.angle as i64 } else { 1 });
                if a != b {
                    return Outcome::Stream { track: track(a, "angle", "アングル"), got: track(b, "angle", "アングル") };
                }
            }
        }
        Outcome::Right
    }

    fn asked_press(&mut self, key: &str) -> crate::errors::Result<()> {
        let mut s = std::mem::take(&mut self.s);
        let r = self.sim.press(&mut s, key);
        self.s = s;
        r
    }

    /// nothing is pressed until what is shown has ended
    fn to_the_end(&mut self) -> Outcome {
        let Spot::Menu { id, .. } = self.asked() else {
            let id = get(&self.s, "title").to_str();
            let Some(t) = self.p.title(&id) else { return Outcome::Unknown(id) };
            let mut s = std::mem::take(&mut self.s);
            let asked = (|| {
                while !self.sim.play_chapter(&mut s, t)? {}
                Ok(())
            })();
            self.s = s;
            let answer = self.player.press(Key::End);
            return self.compare(answer, asked);
        };
        // a menu that ends after so many rounds: all of them
        let rounds = self.p.menu(&id).map_or(1, |m| (m.loop_.f() as i64).max(1));
        let before = self.player.state.clone();
        let mut answer = Err(Dead::NoEnd);
        for k in 0..rounds {
            answer = self.player.press(Key::End);
            let Ok(seen) = &answer else { break };
            let still_there = matches!(self.came(seen), Spot::Menu { id: here, .. } if here == id) && k + 1 < rounds;
            if !still_there {
                break;
            }
        }
        let _ = before;
        let asked = self.asked_press("timeout");
        self.compare(answer, asked)
    }

    /// a title's picture waits for a key somewhere: a slideshow turned by hand
    fn waits(&self) -> bool {
        let Some(at) = self.player.state.at else { return false };
        let Area::Titles(set) = at.area else { return false };
        self.dvd.set(set).and_then(|s| s.chains.get(at.chain as usize - 1)).is_some_and(|c| c.chain.cells.iter().any(|c| c.still == 255))
    }

    /// The buttons over a title, each pressed in the middle of its time: `highlight` gives what the disc has there.
    pub fn title_button(&mut self, title: &str, k: usize, time: f64, command: &[u8; 8]) -> Outcome {
        if self.put(&Spot::Title { id: title.into(), chapter: 1 }).is_none() {
            return Outcome::Unknown(title.into());
        }
        let asked = (|| {
            self.asked_press(&format!("seek:{time}"))?;
            self.asked_press(&format!("number:{k}"))
        })();
        // (the player is where the button is shown: the chapter counts for what Resume comes back to)
        let chapter = get(&self.s, "chapter").f() as i64;
        let _ = chapter;
        let answer = self.player.carry_out(command);
        self.compare(answer, asked)
    }
}

impl Pair for DvdPair<'_> {
    type At = (State, S, Option<Seen>);

    fn start(&mut self) -> Outcome {
        self.player.reset();
        let asked = self.sim.start().map(|s| self.s = s);
        let answer = self.player.start();
        self.compare(answer, asked)
    }

    fn put(&mut self, spot: &Spot) -> Option<Outcome> {
        self.player.reset();
        let _ = self.player.start();
        let mut s = match self.sim.start() {
            Ok(s) => s,
            Err(_) => return None,
        };
        let (answer, asked) = match spot {
            Spot::Menu { id, button } => {
                let m = self.p.menu(id)?;
                let a = self.sim.enter_menu(&mut s, &Json::str(id), &Json::Null);
                self.s = s;
                let mut answer = self.player.put(Area::SetMenu(1), m.number as u16, 1);
                if let Some(k) = button.as_ref().and_then(|b| m.buttons.iter().position(|x| x.id == *b)) {
                    // (the chosen button set by hand, on both sides)
                    let o = self.compare(answer, a);
                    if !matches!(o, Outcome::Right) {
                        return Some(o);
                    }
                    crate::json::set(&mut self.s, "button", Json::Int(k as i64 + 1));
                    self.player.choose(k as u8 + 1);
                    answer = self.player.seen();
                    return Some(self.compare(answer, Ok(())));
                }
                (answer, a)
            }
            Spot::Title { id, chapter } => {
                let t = self.p.title(id)?;
                let a = self.sim.play(&mut s, &Json::str(id), *chapter);
                self.s = s;
                (self.player.chapter_of(t.titleset as u8, t.number as u8, *chapter as u16), a)
            }
            _ => return None,
        };
        Some(self.compare(answer, asked))
    }

    fn save(&self) -> Self::At {
        (self.player.state.clone(), self.s.clone(), self.seen)
    }

    fn load(&mut self, at: &Self::At) {
        self.player.state = at.0.clone();
        self.s.clone_from(&at.1);
        self.seen = at.2;
    }

    fn mark(&self) -> u64 {
        let mut h = vec![];
        self.s.iter().filter(|(k, _)| k != "log" && k != "time").for_each(|(_, v)| hash_json(v, &mut h));
        mark_of(&(&self.player.state, h))
    }

    fn spot(&self) -> Spot {
        self.asked()
    }

    fn keys(&mut self) -> Vec<Press> {
        let mut v = vec![];
        match self.asked() {
            Spot::Menu { id, .. } => {
                let Some(m) = self.p.menu(&id) else { return v };
                if !m.buttons.is_empty() {
                    v.extend([Press::Up, Press::Down, Press::Left, Press::Right, Press::Enter]);
                    let offset = m.button_offset.f() as i64;
                    v.extend((1..=m.buttons.len() as i64).map(|k| k + offset).filter(|k| *k < 100).map(|k| Press::Number(k as u8)));
                }
                v.extend([Press::Return, Press::Menu, Press::TitleMenu, Press::End]);
            }
            Spot::Title { .. } => {
                v.extend([Press::Menu, Press::TitleMenu, Press::Next, Press::Previous, Press::Return]);
                let t = self.p.title(&get(&self.s, "title").to_str());
                if t.is_some_and(|t| !t.angles.is_empty()) {
                    v.push(Press::Angle);
                }
                if !self.waits() {
                    v.push(Press::End);
                }
            }
            _ => {}
        }
        v
    }

    fn press(&mut self, key: Press) -> Outcome {
        let (k, name) = match key {
            Press::Start => return self.start(),
            Press::End => return self.to_the_end(),
            Press::Up => (Key::Up, "up".to_string()),
            Press::Down => (Key::Down, "down".into()),
            Press::Left => (Key::Left, "left".into()),
            Press::Right => (Key::Right, "right".into()),
            Press::Enter => (Key::Enter, "enter".into()),
            Press::Number(n) => (Key::Number(n), format!("number:{n}")),
            Press::Return => (Key::Return, "return".into()),
            Press::Menu => (Key::Menu, "menu".into()),
            Press::TitleMenu => (Key::TitleMenu, "title".into()),
            Press::Next => (Key::Next, "next".into()),
            Press::Previous => (Key::Previous, "prev".into()),
            Press::Angle => (Key::Angle, "angle".into()),
            Press::Popup => return Outcome::Unknown("a pop-up menu on a DVD".into()),
        };
        let asked = self.asked_press(&name);
        let answer = self.player.press(k);
        self.compare(answer, asked)
    }

    fn draw(&mut self, k: u16) {
        self.player.draw = Some(k);
        self.sim.next_random.set(Some(k as i64));
    }

    fn drawn(&mut self) -> u16 {
        std::mem::take(&mut self.player.drawn_from)
    }
}

/// How a track is called: its number and its language.
pub fn track_name(kind: (&str, &str), n: usize, lang: &str) -> Say {
    let tail = if lang.is_empty() { String::new() } else { format!(" ({lang})") };
    say(format!("{} {n}{tail}", kind.0), format!("{} {n}{tail}", kind.1))
}

/// A DVD without its project: only what is wrong whatever was asked for shows.
pub struct Alone<'a> {
    pub player: Player<'a>,
    dvd: &'a Dvd,
    seen: Option<Seen>,
}

impl<'a> Alone<'a> {
    pub fn new(files: &'a Files, dvd: &'a Dvd) -> Alone<'a> {
        Alone { player: Player::new(files, dvd), dvd, seen: None }
    }

    /// the names a disc by itself gives its things: their numbers
    pub fn names(dvd: &Dvd) -> Names {
        let titles = (1..=dvd.manager.titles.len()).map(|n| (n.to_string(), say(format!("title {n}"), format!("タイトル {n}")))).collect();
        Names { titles, menus: vec![] }
    }

    pub fn spots(dvd: &Dvd) -> Vec<Spot> {
        let titles = dvd.manager.titles.iter().enumerate();
        titles.flat_map(|(k, t)| (1..=t.chapters as i64).map(move |chapter| Spot::Title { id: (k + 1).to_string(), chapter })).collect()
    }

    fn answer(&mut self, r: Result<Seen, Dead>) -> Outcome {
        match r {
            Ok(s) => {
                self.seen = Some(s);
                Outcome::Right
            }
            Err(d) => dead(d),
        }
    }
}

impl Pair for Alone<'_> {
    type At = (State, Option<Seen>);

    fn start(&mut self) -> Outcome {
        self.player.reset();
        let r = self.player.start();
        self.answer(r)
    }

    fn put(&mut self, spot: &Spot) -> Option<Outcome> {
        let Spot::Title { id, chapter } = spot else { return None };
        let t = *self.dvd.manager.titles.get(id.parse::<usize>().ok()?.checked_sub(1)?)?;
        self.player.reset();
        let _ = self.player.start();
        let r = self.player.chapter_of(t.set, t.number, *chapter as u16);
        Some(self.answer(r))
    }

    fn save(&self) -> Self::At {
        (self.player.state.clone(), self.seen)
    }

    fn load(&mut self, at: &Self::At) {
        self.player.state = at.0.clone();
        self.seen = at.1;
    }

    fn mark(&self) -> u64 {
        mark_of(&self.player.state)
    }

    fn spot(&self) -> Spot {
        match self.seen.map(|s| (s.place, s.lit)) {
            Some((Place::Menu { titleset, chain }, lit)) => {
                let id = if titleset == 1 { chain.to_string() } else { format!("{titleset}-{chain}") };
                Spot::Menu { id, button: lit.map(|b| b.to_string()) }
            }
            Some((Place::Title { number, chapter }, _)) => Spot::Title { id: number.to_string(), chapter: chapter as i64 },
            _ => Spot::Stopped,
        }
    }

    fn keys(&mut self) -> Vec<Press> {
        let mut v = match self.seen.map(|s| (s.place, s.lit)) {
            None | Some((Place::Stopped, _)) => return vec![],
            Some((_, Some(_))) => vec![Press::Up, Press::Down, Press::Left, Press::Right, Press::Enter],
            Some((Place::Title { .. }, _)) => vec![Press::Next, Press::Previous],
            _ => vec![],
        };
        v.extend([Press::Menu, Press::TitleMenu, Press::Return, Press::End]);
        v
    }

    fn press(&mut self, key: Press) -> Outcome {
        let k = match key {
            Press::Start => return self.start(),
            Press::Up => Key::Up,
            Press::Down => Key::Down,
            Press::Left => Key::Left,
            Press::Right => Key::Right,
            Press::Enter => Key::Enter,
            Press::Number(n) => Key::Number(n),
            Press::Return => Key::Return,
            Press::Menu => Key::Menu,
            Press::TitleMenu => Key::TitleMenu,
            Press::Next => Key::Next,
            Press::Previous => Key::Previous,
            Press::Angle => Key::Angle,
            Press::End => Key::End,
            Press::Popup => return Outcome::Right,
        };
        let r = self.player.press(k);
        self.answer(r)
    }

    fn draw(&mut self, k: u16) {
        self.player.draw = Some(k);
    }

    fn drawn(&mut self) -> u16 {
        std::mem::take(&mut self.player.drawn_from)
    }
}
