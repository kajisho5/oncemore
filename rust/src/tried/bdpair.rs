//! A Blu-ray: `bdplay` beside what the project asks for (`Asked`), key by key.
//!
//! The simulator of the app follows a DVD, so the project's own words are followed here: a button's link, a title's end,
//! what the disc shows first, what the Top Menu key opens. The disc is asked by what plays (the clip), never by the
//! numbers of its titles.

use std::collections::BTreeSet;
use std::hash::{Hash, Hasher};

use super::bdnav::{Bluray, Start};
use super::bdplay::{Key, Player, Seen, State};
use super::expect::{dead, mark_of, Expect};
use super::files::Files;
use super::walk::{Outcome, Pair, Press, Spot};
use super::words::{say, Names};
use crate::json::Json;
use crate::model::{Button, Menu, Project};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
enum Show {
    Menu(usize, Option<usize>),
    /// a title and its chapter, from 1
    Title(usize, i64),
    Stopped,
}

/// A playlist, or Play all.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct List {
    /// None: Play all
    which: Option<usize>,
    item: usize,
    played: Vec<bool>,
    count: usize,
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct Want {
    show: Show,
    list: Option<List>,
    last: Option<usize>,
    /// the pop-up menu is open, with this button chosen
    popup: Option<Option<usize>>,
    /// where the title goes when it ends, instead of its own
    over: Option<String>,
    sound: u32,
    /// the subtitles shown, 0 none
    subtitle: u32,
    angle: u32,
    asleep: Option<Box<(Show, Option<List>, Option<String>)>>,
}

pub struct Asked<'a> {
    p: &'a Project,
    w: Want,
    draw: u16,
    /// the button pressed last chose a sound and said nothing of subtitles
    sound_only: Option<(String, String)>,
    /// what a Blu-ray's menus cannot do, and at which button (menu, button, what)
    aside: BTreeSet<(String, String, Aside)>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum Aside {
    /// a Stop button: there is no such command
    Stop,
    /// choosing a sound takes the subtitles away
    Subtitles,
}

type Said<T> = Result<T, String>;

impl<'a> Asked<'a> {
    fn new(p: &'a Project) -> Asked<'a> {
        let w = Want { show: Show::Stopped, list: None, last: None, popup: None, over: None, sound: 1, subtitle: 0, angle: 1, asleep: None };
        Asked { p, w, draw: 1, sound_only: None, aside: BTreeSet::new() }
    }

    fn title(&self, id: &str) -> Said<usize> {
        self.p.titles.iter().position(|t| t.id == id).ok_or_else(|| format!("title {id}"))
    }

    fn menu(&self, id: &str) -> Said<usize> {
        self.p.menus.iter().position(|m| m.id == id).ok_or_else(|| format!("menu {id}"))
    }

    fn stop(&mut self) {
        self.w.show = Show::Stopped;
        self.w.list = None;
        self.w.popup = None;
    }

    fn enter(&mut self, m: usize, button: Option<&str>) {
        let menu = &self.p.menus[m];
        let at = |id: &str| menu.buttons.iter().position(|b| b.id == id);
        let first = button.and_then(at).or_else(|| menu.default_button.as_str().and_then(at)).or((!menu.buttons.is_empty()).then_some(0));
        self.w.show = Show::Menu(m, first);
        self.w.last = Some(m);
        self.w.list = None;
        self.w.popup = None;
    }

    /// `keep`: the link chose the subtitles
    fn play(&mut self, t: usize, chapter: i64, keep: bool) {
        self.w.show = Show::Title(t, chapter);
        self.w.list = None;
        self.w.popup = None;
        self.w.asleep = None;
        self.subtitles(t, keep);
    }

    fn subtitles(&mut self, t: usize, keep: bool) {
        let subs = &self.p.titles[t].subtitles;
        if !keep && !subs.is_empty() {
            self.w.subtitle = subs.iter().position(|s| s.default).map_or(0, |k| k as u32 + 1);
        }
    }

    fn pick(&mut self, from: usize) -> usize {
        let k = (self.draw as usize - 1) % from.max(1);
        self.draw = self.draw.wrapping_add(1).max(1);
        k
    }

    fn part(&self, l: &List) -> Said<(usize, i64, i64)> {
        match l.which {
            None => Ok((l.item, 1, self.chapters(l.item))),
            Some(k) => {
                let i = &self.p.playlists[k].items[l.item];
                let t = self.title(&i.title_id)?;
                Ok((t, i.first, i.last.unwrap_or(self.chapters(t)).min(self.chapters(t))))
            }
        }
    }

    fn chapters(&self, t: usize) -> i64 {
        self.p.titles[t].chapters.len().max(1) as i64
    }

    fn order(&self, l: &List) -> String {
        l.which.map_or("sequential".into(), |k| self.p.playlists[k].order.to_str())
    }

    fn begin(&mut self, which: Option<usize>, keep: bool) -> Said<()> {
        let n = which.map_or(self.p.titles.len(), |k| self.p.playlists[k].items.len());
        let mut l = List { which, item: 0, played: vec![false; n], count: 0 };
        // (the subtitles go by the first title listed)
        let first = self.part(&l)?.0;
        self.w.asleep = None;
        self.w.popup = None;
        self.subtitles(first, keep);
        if self.order(&l) != "sequential" {
            self.draw_item(&mut l);
        }
        let (t, chapter, _) = self.part(&l)?;
        self.w.show = Show::Title(t, chapter);
        self.w.list = Some(l);
        Ok(())
    }

    fn draw_item(&mut self, l: &mut List) {
        let n = l.played.len();
        l.item = self.pick(n);
        if self.order(l) == "shuffle" {
            while l.played[l.item] {
                l.item = self.pick(n);
            }
            l.played[l.item] = true;
        } else {
            l.played[l.item] = false;
        }
        l.count += 1;
    }

    fn go(&mut self, action: &str, keep: bool) -> Said<()> {
        let mut parts = action.splitn(3, ':');
        let (kind, id, n) = (parts.next().unwrap_or(""), parts.next().unwrap_or(""), parts.next());
        match kind {
            "" | "stop" => self.stop(),
            "title" => self.play(self.title(id)?, 1, keep),
            "chapter" => self.play(self.title(id)?, n.and_then(|n| n.parse().ok()).ok_or(action)?, keep),
            "menu" => self.enter(self.menu(id)?, n),
            "playall" => self.begin(None, keep)?,
            "playlist" => self.begin(Some(self.p.playlists.iter().position(|x| x.id == id).ok_or(action)?), keep)?,
            "lastmenu" if self.p.menus.is_empty() => self.stop(),
            "lastmenu" => match self.w.last {
                Some(m) => self.enter(m, None),
                None => self.top()?,
            },
            "resume" => match self.w.asleep.take() {
                Some(a) => {
                    (self.w.show, self.w.list, self.w.over) = *a;
                    self.w.popup = None;
                }
                None => return Err("Resume with nothing to come back to".into()),
            },
            _ => return Err(action.into()),
        }
        Ok(())
    }

    /// what the Top Menu key opens
    fn top(&mut self) -> Said<()> {
        match (&self.p.disc.title_key, self.p.menus.is_empty()) {
            (Some(a), _) if !a.is_empty() => self.go(&a.clone(), false),
            (_, false) => {
                self.enter(0, None);
                Ok(())
            }
            _ => {
                self.play(0, 1, false);
                Ok(())
            }
        }
    }

    fn start(&mut self) -> Said<()> {
        self.w = Asked::new(self.p).w;
        // the disc starts with the first track marked so
        let marked = |t: &crate::model::Title| t.audio_tracks.iter().position(|a| a.default);
        if let Some(k) = self.p.titles.iter().find_map(marked) {
            self.w.sound = k as u32 + 1;
        }
        match self.p.disc.first_play.clone().filter(|a| !a.is_empty()) {
            Some(a) => self.go(&a, false),
            None => {
                self.play(0, 1, false);
                Ok(())
            }
        }
    }

    /// a button's link; true when only streams changed
    fn button(&mut self, b: &Button) -> Said<bool> {
        let (kind, n) = b.action.split_once(':').unwrap_or((&b.action, ""));
        let number = |n: &str| if n == "off" { Some(0) } else { n.parse::<u32>().ok() };
        let of = |v: &Json| if matches!(v, Json::Null) { None } else { Some(v.f() as u32) };
        let sound = if kind == "audio" { number(n) } else { of(&b.audio) }.filter(|n| *n > 0);
        let sub = if kind == "subtitle" { number(n) } else { of(&b.subtitle) };
        self.w.sound = sound.unwrap_or(self.w.sound);
        self.w.subtitle = sub.unwrap_or(self.w.subtitle);
        if matches!(kind, "audio" | "subtitle") {
            return Ok(true);
        }
        // (only another title's beginning ends what the link said)
        if matches!(kind, "title" | "chapter" | "playlist" | "playall") {
            self.w.over = b.override_.clone().filter(|o| !o.is_empty());
        }
        self.go(&b.action, sub.is_some())?;
        Ok(false)
    }

    /// what plays goes on to its end
    fn end(&mut self) -> Said<()> {
        match self.w.show {
            Show::Stopped => Ok(()),
            Show::Menu(m, _) => {
                let menu = &self.p.menus[m];
                if menu.loop_.truthy() { self.go(&menu.end_action.clone(), false) } else { Ok(()) }
            }
            Show::Title(t, _) => match self.w.list.take() {
                Some(mut l) => {
                    if self.order(&l) != "sequential" && l.count < l.played.len() {
                        self.draw_item(&mut l);
                        let (t, chapter, _) = self.part(&l)?;
                        self.w.show = Show::Title(t, chapter);
                        self.w.popup = None;
                        self.w.list = Some(l);
                        return Ok(());
                    }
                    let end = match l.which {
                        Some(k) => self.p.playlists[k].end_action.clone(),
                        None => self.p.titles.last().map_or(String::new(), |t| t.end_action.clone()),
                    };
                    self.go(&end, false)
                }
                None => match self.w.over.take() {
                    Some(o) => self.go(&o, false),
                    None => self.go(&self.p.titles[t].end_action.clone(), false),
                },
            },
        }
    }

    /// the chapter after or before this one, across what a playlist plays in a row
    fn beside(&self, by: i64) -> Option<(Show, Option<List>)> {
        let Show::Title(t, c) = self.w.show else { return None };
        let (mut first, mut last) = (1, self.chapters(t));
        if let Some(l) = &self.w.list {
            (_, first, last) = self.part(l).ok()?;
        }
        if (first..=last).contains(&(c + by)) {
            return Some((Show::Title(t, c + by), self.w.list.clone()));
        }
        let mut l = self.w.list.clone().filter(|l| self.order(l) == "sequential")?;
        l.item = l.item.checked_add_signed(by as isize).filter(|i| *i < l.played.len())?;
        let (t, first, last) = self.part(&l).ok()?;
        Some((Show::Title(t, if by > 0 { first } else { last }), Some(l)))
    }

    /// the keys that are off here
    fn off(&self, keys: &[&str]) -> bool {
        let list = match self.w.show {
            Show::Menu(m, _) => &self.p.menus[m].prohibit,
            Show::Title(t, _) => &self.p.titles[t].prohibit,
            Show::Stopped => return false,
        };
        list.iter().any(|k| keys.contains(&k.as_str()))
    }

    /// the menu whose buttons are there
    fn shown(&self) -> Option<(&'a Menu, Option<usize>)> {
        match (self.w.show, self.w.popup) {
            (Show::Menu(m, b), _) => Some((&self.p.menus[m], b)),
            (Show::Title(t, _), Some(b)) => Some((self.p.menu(self.p.titles[t].remote_menu.as_deref()?)?, b)),
            _ => None,
        }
    }

    fn choose(&mut self, k: usize) {
        match (&mut self.w.show, &mut self.w.popup) {
            (Show::Menu(_, b), _) | (Show::Title(..), Some(b)) => *b = Some(k),
            _ => {}
        }
    }

    fn enter_key(&mut self) -> Said<bool> {
        let Some((m, Some(k))) = self.shown() else { return Ok(false) };
        let b = m.buttons[k].clone();
        let popup = self.w.popup.is_some();
        if b.action.starts_with("angle:") {
            // it does nothing on a Blu-ray: the menu again, and a pop-up closes
            if popup { self.w.popup = None } else { self.go(&format!("menu:{}:{}", m.id, b.id), false)? }
            return Ok(false);
        }
        if matches!(b.action.as_str(), "stop" | "") {
            self.aside.insert((m.id.clone(), b.id.clone(), Aside::Stop));
            return Ok(true);
        }
        if matches!(b.subtitle, Json::Null) && (b.action.starts_with("audio:") || b.audio.truthy()) {
            self.sound_only = Some((m.id.clone(), b.id.clone()));
        }
        let stays = self.button(&b)?;
        if stays && popup {
            self.w.popup = None;
        }
        Ok(stays)
    }

    fn spot(&self) -> Spot {
        if let Some((m, b)) = self.shown() {
            return Spot::Menu { id: m.id.clone(), button: b.map(|b| m.buttons[b].id.clone()) };
        }
        match self.w.show {
            Show::Title(t, chapter) => Spot::Title { id: self.p.titles[t].id.clone(), chapter },
            _ => Spot::Stopped,
        }
    }
}

/// The list with this number.
pub(super) fn list(disc: &Bluray, n: u32) -> Option<&super::bdnav::Playlist> {
    disc.playlists.iter().find(|p| p.0 == n)?.1.as_ref().ok()
}

/// The clips of each title of the project, in the order its own list plays them: one, or of a title made of a disc's own
/// clips (2.0 reopen) as many as it has. Such a clip may be another title's too. What its list plays after them is the
/// black of its end.
pub(super) fn films(p: &Project, disc: &Bluray) -> Vec<Vec<String>> {
    p.titles.iter().enumerate().map(|(k, t)| match list(disc, k as u32 + 1).filter(|_| !t.ready.is_empty()) {
        Some(l) => l.items.iter().take(t.ready.len()).map(|i| i.clip().to_string()).collect(),
        None => vec![format!("{:05}", k + 1)],
    }).collect()
}

pub struct BdPair<'a> {
    p: &'a Project,
    disc: &'a Bluray,
    films: Vec<Vec<String>>,
    pub player: Player<'a>,
    asked: Asked<'a>,
}

impl<'a> BdPair<'a> {
    pub fn new(files: &Files, disc: &'a Bluray, e: &'a Expect) -> crate::errors::Result<BdPair<'a>> {
        Ok(BdPair { p: &e.project, disc, films: films(&e.project, disc), player: Player::new(files, disc)?, asked: Asked::new(&e.project) })
    }

    pub fn aside(&self) -> &BTreeSet<(String, String, Aside)> {
        &self.asked.aside
    }

    fn clip(&self) -> Option<&'a str> {
        let p = self.player.state.playing?;
        Some(self.player.list(p.playlist)?.items.get(p.item)?.clip())
    }

    /// what plays -> the title and its chapter
    fn title(&self) -> Option<(usize, i64)> {
        let (at, clip) = (self.player.state.playing?, self.clip()?);
        let has = |k: &usize| self.films[*k].iter().any(|c| c == clip);
        // (a clip of two titles: the one whose list plays, else the one the project is at)
        let asked = match self.asked.w.show { Show::Title(t, _) => Some(t), _ => None };
        let t = (at.playlist as usize).checked_sub(1).filter(|k| *k < self.films.len() && has(k))
            .or_else(|| asked.filter(has)).or_else(|| (0..self.films.len()).find(has))?;
        // (a title's own list has its number, and all its chapters)
        let own = list(self.disc, t as u32 + 1)?;
        let item = if at.playlist as usize == t + 1 { at.item } else { own.items.iter().rposition(|i| i.clip() == clip && i.start <= at.time).unwrap_or(0) };
        let begun = |m: &&super::bdnav::Mark| m.kind == 1 && ((m.item as usize) < item || m.item as usize == item && m.time <= at.time);
        Some((t, own.marks.iter().filter(begun).count() as i64))
    }

    /// a disc's button -> which of the menu's it is: its place in the page
    fn button(&self, id: u16) -> Option<usize> {
        let m = self.player.menu()?;
        m.pages.first()?.groups.iter().position(|g| g.buttons.iter().any(|b| b.id == id))
    }

    fn id_of(&self, k: usize) -> Option<u16> {
        Some(self.player.menu()?.pages.first()?.groups.get(k)?.first)
    }

    fn came(&self, seen: &Seen) -> Spot {
        let Some(clip) = self.clip() else { return Spot::Stopped };
        let titles = self.p.titles.len();
        let lit = |m: &Menu| seen.lit.and_then(|b| m.buttons.get(self.button(b)?)).map(|b| b.id.clone());
        if let Some((t, chapter)) = self.title() {
            let t = &self.p.titles[t];
            if seen.popup {
                if let Some(m) = t.remote_menu.as_deref().and_then(|m| self.p.menu(m)) {
                    return Spot::Menu { id: m.id.clone(), button: lit(m) };
                }
            }
            return Spot::Title { id: t.id.clone(), chapter };
        }
        match clip.parse::<usize>().ok().and_then(|n| self.p.menus.get(n.checked_sub(titles + 1)?)) {
            Some(m) => Spot::Menu { id: m.id.clone(), button: lit(m) },
            None => Spot::Other(say(format!("clip {clip}, which is not in the project"), format!("プロジェクトにない映像 {clip}"))),
        }
    }

    /// a link's video plays by itself
    fn between(&self) -> bool {
        self.title().is_none() && self.clip().and_then(|c| c.parse::<usize>().ok()).is_some_and(|n| n > self.p.titles.len() + self.p.menus.len())
    }

    fn compare(&mut self, answer: Result<Seen, super::dvdplay::Dead>, asked: Said<()>) -> Outcome {
        let mut seen = match answer {
            Ok(s) => s,
            Err(d) => return dead(d),
        };
        for _ in 0..9 {
            if !self.between() {
                break;
            }
            seen = match self.player.press(Key::End) {
                Ok(s) => s,
                Err(d) => return dead(d),
            };
        }
        if let Err(what) = asked {
            return Outcome::Unknown(what);
        }
        let (want, got) = (self.asked.spot(), self.came(&seen));
        if want != got {
            return Outcome::Wrong { want, got };
        }
        let Show::Title(t, _) = self.asked.w.show else { return Outcome::Right };
        let t = &self.p.titles[t];
        let track = |n: u32, en: &str, ja: &str| match n {
            0 => say(format!("{en} off"), format!("{ja}なし")),
            n => say(format!("{en} {n}"), format!("{ja} {n}")),
        };
        // (a number the title does not have: each player has its own way)
        let there = |n: u32, of: usize| if n as usize <= of { n } else { 0 };
        let (a, b) = (there(self.asked.w.sound, t.audio_tracks.len().max(1)), there(seen.sound, t.audio_tracks.len().max(1)));
        if a != b {
            return Outcome::Stream { track: track(a, "sound", "音声"), got: track(b, "sound", "音声") };
        }
        let shown = if seen.subtitle.1 { seen.subtitle.0 } else { 0 };
        let (a, b) = (there(self.asked.w.subtitle, t.subtitles.len()), there(shown, t.subtitles.len()));
        if a != b && b == 0 {
            if let Some((menu, button)) = self.asked.sound_only.clone() {
                self.asked.aside.insert((menu, button, Aside::Subtitles));
                self.asked.w.subtitle = 0;
                return Outcome::Right;
            }
        }
        if a != b {
            return Outcome::Stream { track: track(a, "subtitles", "字幕"), got: track(b, "subtitles", "字幕") };
        }
        let n = 1 + t.angles.len() as u32;
        let within = |a: u32| if a > n { 1 } else { a };
        if n > 1 && within(self.asked.w.angle) != within(seen.angle) {
            return Outcome::Stream { track: track(self.asked.w.angle, "angle", "アングル"), got: track(seen.angle, "angle", "アングル") };
        }
        Outcome::Right
    }

    /// an arrow or a number: the button it goes to, by the project where it says so
    fn moved(&mut self, key: Key, name: &str) -> Outcome {
        let to = self.player.target(key).and_then(|id| self.button(id));
        let answer = self.player.press(key);
        let Some((m, Some(from))) = self.asked.shown() else { return self.compare(answer, Ok(())) };
        let said = match key {
            Key::Number(n) => Some(n as usize - 1 - (m.button_offset.f() as usize).min(n as usize - 1)),
            _ => m.buttons[from].nav.iter().find(|(k, _)| k == name).and_then(|(_, v)| m.buttons.iter().position(|b| Some(b.id.as_str()) == v.as_str())),
        };
        // (without a word of the project an arrow may go to any of the menu's buttons)
        let want = said.or(to.filter(|k| *k < m.buttons.len()));
        let asked = match want {
            Some(k) if k != from => {
                self.asked.choose(k);
                if m.buttons[k].auto_activate { self.asked.enter_key().map(|_| ()) } else { Ok(()) }
            }
            _ => Ok(()),
        };
        self.compare(answer, asked)
    }
}

impl Pair for BdPair<'_> {
    type At = (State, Want);

    fn start(&mut self) -> Outcome {
        self.player.reset();
        let asked = self.asked.start();
        let answer = self.player.start();
        self.compare(answer, asked)
    }

    fn put(&mut self, spot: &Spot) -> Option<Outcome> {
        self.start();
        match spot {
            Spot::Menu { id, button } => {
                let m = self.p.menus.iter().position(|m| m.id == *id)?;
                self.asked.enter(m, None);
                // (a page of a menu that is only a pop-up is opened as a menu too: it is on the disc)
                let n = self.number_of(self.p.titles.len() + 1 + m)?;
                let answer = self.player.title(n);
                let k = button.as_ref().and_then(|b| self.p.menus[m].buttons.iter().position(|x| x.id == *b));
                let first = self.compare(answer, Ok(()));
                if let (Some(k), Outcome::Right) = (k, &first) {
                    self.asked.choose(k);
                    let id = self.id_of(k)?;
                    self.player.choose(id);
                    let seen = self.player.seen();
                    return Some(self.compare(Ok(seen), Ok(())));
                }
                Some(first)
            }
            Spot::Title { id, chapter } => {
                let t = self.p.titles.iter().position(|t| t.id == *id)?;
                self.asked.play(t, 1, false);
                let n = self.number_of(t + 1)?;
                let answer = self.player.title(n);
                let first = self.compare(answer, Ok(()));
                if *chapter == 1 || !matches!(first, Outcome::Right) {
                    return Some(first);
                }
                self.asked.w.show = Show::Title(t, *chapter);
                let answer = self.player.to_mark(*chapter as usize - 1);
                Some(self.compare(answer, Ok(())))
            }
            _ => None,
        }
    }

    fn save(&self) -> Self::At {
        (self.player.state.clone(), self.asked.w.clone())
    }

    fn load(&mut self, at: &Self::At) {
        self.player.state = at.0.clone();
        self.asked.w.clone_from(&at.1);
    }

    fn mark(&self) -> u64 {
        let mut h = std::collections::hash_map::DefaultHasher::new();
        self.asked.w.hash(&mut h);
        mark_of(&(&self.player.state, h.finish()))
    }

    fn spot(&self) -> Spot {
        self.asked.spot()
    }

    fn keys(&mut self) -> Vec<Press> {
        let mut v = vec![];
        if let Some((m, b)) = self.asked.shown() {
            if b.is_some() {
                v.extend([Press::Up, Press::Down, Press::Left, Press::Right, Press::Enter]);
                let offset = m.button_offset.f() as i64;
                v.extend((1..=m.buttons.len() as i64).map(|k| k + offset).filter(|k| *k < 100).map(|k| Press::Number(k as u8)));
            }
        }
        match self.asked.w.show {
            Show::Stopped => return v,
            Show::Title(t, _) => {
                if self.asked.beside(1).is_some() {
                    v.push(Press::Next);
                }
                if self.asked.beside(-1).is_some() {
                    v.push(Press::Previous);
                }
                if !self.p.titles[t].angles.is_empty() {
                    v.push(Press::Angle);
                }
                if self.p.titles[t].remote_menu.is_some() {
                    v.push(Press::Popup);
                }
            }
            _ => {}
        }
        v.push(Press::TitleMenu);
        if !self.player.held() {
            v.push(Press::End);
        }
        v
    }

    fn press(&mut self, key: Press) -> Outcome {
        self.asked.sound_only = None;
        let (answer, asked) = match key {
            Press::Start => return self.start(),
            Press::Up => return self.moved(Key::Up, "up"),
            Press::Down => return self.moved(Key::Down, "down"),
            Press::Left => return self.moved(Key::Left, "left"),
            Press::Right => return self.moved(Key::Right, "right"),
            Press::Number(n) => return self.moved(Key::Number(n), ""),
            Press::Enter => (self.player.press(Key::Enter), self.asked.enter_key().map(|_| ())),
            Press::TitleMenu | Press::Menu => {
                let answer = self.player.press(Key::TopMenu);
                let asked = if self.asked.off(&["title", "menu"]) {
                    Ok(())
                } else {
                    let w = &mut self.asked.w;
                    let from = (w.show, w.list.clone(), w.over.take());
                    // a menu has nothing to come back to
                    let asleep = matches!(from.0, Show::Title(..)).then(|| Box::new(from));
                    let r = self.asked.top();
                    self.asked.w.asleep = asleep;
                    r
                };
                (answer, asked)
            }
            Press::Popup => {
                let w = &self.asked.w;
                let menu = match w.show {
                    Show::Title(t, _) => self.p.titles[t].remote_menu.as_deref().and_then(|m| self.p.menu(m)),
                    _ => None,
                };
                if let Some(m) = menu.filter(|_| !self.asked.off(&["menu"])) {
                    let first = m.default_button.as_str().and_then(|d| m.buttons.iter().position(|b| b.id == d)).or((!m.buttons.is_empty()).then_some(0));
                    self.asked.w.popup = if w.popup.is_some() { None } else { Some(first) };
                }
                (self.player.press(Key::Popup), Ok(()))
            }
            Press::Next | Press::Previous => {
                let by = if key == Press::Next { 1 } else { -1 };
                let off = self.asked.off(&[if by > 0 { "next" } else { "prev" }]);
                if let Some((show, list)) = self.asked.beside(by).filter(|_| !off) {
                    (self.asked.w.show, self.asked.w.list) = (show, list);
                    self.asked.w.popup = None;
                }
                (self.player.press(if by > 0 { Key::Next } else { Key::Previous }), Ok(()))
            }
            Press::Angle => {
                if let Show::Title(t, _) = self.asked.w.show {
                    let n = 1 + self.p.titles[t].angles.len() as u32;
                    let w = &mut self.asked.w;
                    w.angle = if w.angle > n { 1 } else { w.angle } % n + 1;
                }
                (self.player.press(Key::Angle), Ok(()))
            }
            Press::End => {
                let here = self.asked.spot();
                let rounds = match self.asked.w.show {
                    Show::Menu(m, _) => (self.p.menus[m].loop_.f() as i64).max(1),
                    _ => 1,
                };
                let mut answer = self.player.press(Key::End);
                for _ in 1..rounds {
                    if !answer.as_ref().is_ok_and(|s| matches!((self.came(s), &here), (Spot::Menu { id: a, .. }, Spot::Menu { id: b, .. }) if a == *b)) {
                        break;
                    }
                    answer = self.player.press(Key::End);
                }
                let asked = self.asked.end();
                if let (Show::Menu(m, _), Ok(s)) = (self.asked.w.show, &answer) {
                    // a menu that begins again: which button is chosen then the project does not say
                    if !self.p.menus[m].loop_.truthy() && matches!(self.came(s), Spot::Menu { id, .. } if id == self.p.menus[m].id) {
                        if let Some(k) = s.lit.and_then(|b| self.button(b)).filter(|k| *k < self.p.menus[m].buttons.len()) {
                            self.asked.choose(k);
                        }
                    }
                }
                (answer, asked)
            }
            Press::Return => return Outcome::Right,
        };
        self.compare(answer, asked)
    }

    fn draw(&mut self, k: u16) {
        self.player.draw = Some(k);
        self.asked.draw = k.max(1);
    }

    fn drawn(&mut self) -> u16 {
        std::mem::take(&mut self.player.drawn_from)
    }
}

impl BdPair<'_> {
    /// the disc's title that plays a clip by itself
    fn number_of(&self, clip: usize) -> Option<u32> {
        (1..=self.disc.index.titles.len() as u32).find(|n| *n as usize == clip_of(self.disc, *n).unwrap_or(0) && clip == *n as usize)
            .or_else(|| (1..=self.disc.index.titles.len() as u32).find(|n| clip_of(self.disc, *n) == Some(clip)))
    }
}

/// The clip a title begins with: by the first playlist its object plays.
pub fn clip_of(disc: &Bluray, n: u32) -> Option<usize> {
    let l = first_list(disc, n)?;
    let list = disc.playlists.iter().find(|p| p.0 == l)?.1.as_ref().ok()?;
    list.items.first()?.clip().parse().ok()
}

/// The playlist a title's object plays first.
pub fn first_list(disc: &Bluray, n: u32) -> Option<u32> {
    use super::bdnav::{decode, Op, Operand};
    let Start::Object { number, .. } = disc.index.titles.get((n as usize).checked_sub(1)?)?.start else { return None };
    disc.objects.get(number as usize)?.commands.iter().find_map(|c| match decode(c)? {
        Op::Play(Operand::Number(l)) | Op::PlayMark { playlist: Operand::Number(l), .. } | Op::PlayItem { playlist: Operand::Number(l), .. } => Some(l),
        _ => None,
    })
}

/// A Blu-ray without its project.
pub struct BdAlone<'a> {
    pub player: Player<'a>,
    disc: &'a Bluray,
}

impl<'a> BdAlone<'a> {
    pub fn new(files: &Files, disc: &'a Bluray) -> crate::errors::Result<BdAlone<'a>> {
        Ok(BdAlone { player: Player::new(files, disc)?, disc })
    }

    pub fn names(disc: &Bluray) -> Names {
        let titles = disc.playlists.iter().map(|(n, _)| (n.to_string(), say(format!("playlist {n}"), format!("プレイリスト {n}")))).collect();
        Names { titles, menus: vec![] }
    }

    fn answer(&mut self, r: Result<Seen, super::dvdplay::Dead>) -> Outcome {
        r.map_or_else(dead, |_| Outcome::Right)
    }
}

impl Pair for BdAlone<'_> {
    type At = State;

    fn start(&mut self) -> Outcome {
        self.player.reset();
        let r = self.player.start();
        self.answer(r)
    }

    fn put(&mut self, spot: &Spot) -> Option<Outcome> {
        let (Spot::Title { id, .. } | Spot::Menu { id, .. }) = spot else { return None };
        let list = id.parse::<u32>().ok()?;
        let n = (1..=self.disc.index.titles.len() as u32).find(|n| first_list(self.disc, *n) == Some(list))?;
        self.start();
        let r = self.player.title(n);
        Some(self.answer(r))
    }

    fn save(&self) -> State {
        self.player.state.clone()
    }

    fn load(&mut self, at: &State) {
        self.player.state = at.clone();
    }

    fn mark(&self) -> u64 {
        mark_of(&self.player.state)
    }

    fn spot(&self) -> Spot {
        let s = self.player.seen();
        match (s.playing, s.lit) {
            (Some(p), Some(b)) => Spot::Menu { id: p.playlist.to_string(), button: Some(b.to_string()) },
            (Some(p), None) => Spot::Title { id: p.playlist.to_string(), chapter: self.player.chapter().map_or(1, |c| c as i64 + 1) },
            _ => Spot::Stopped,
        }
    }

    fn keys(&mut self) -> Vec<Press> {
        let s = self.player.seen();
        if s.playing.is_none() {
            return vec![];
        }
        let mut v = if s.lit.is_some() { vec![Press::Up, Press::Down, Press::Left, Press::Right, Press::Enter] } else { vec![Press::Next, Press::Previous] };
        if self.player.menu().is_some_and(|m| m.popup) {
            v.push(Press::Popup);
        }
        v.push(Press::TitleMenu);
        if !self.player.held() {
            v.push(Press::End);
        }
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
            Press::Menu | Press::TitleMenu => Key::TopMenu,
            Press::Popup => Key::Popup,
            Press::Next => Key::Next,
            Press::Previous => Key::Previous,
            Press::Angle => Key::Angle,
            Press::End => Key::End,
            Press::Return => return Outcome::Right,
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
