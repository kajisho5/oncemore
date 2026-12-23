//! Which keys are pressed on a finished disc, for a DVD's and a Blu-ray's player alike.
//!
//! What the disc does and what the project asks for go side by side as one `Pair`: a key goes to both, and the answers
//! must be the same. From the disc going in, every key is pressed at every place (a menu with its chosen button, a
//! title with its chapter), and every key again after each of those: a remembered button or what plays next shows only
//! then. A place no key led to is tried from there all the same. Then a long run of keys by chance, always the same one.

use std::collections::{HashMap, HashSet};

use super::words::{self, capital, did, say, Item, Names, Say, Weight, Where};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Press {
    /// the disc goes in
    Start,
    Up,
    Down,
    Left,
    Right,
    Enter,
    Number(u8),
    Return,
    Menu,
    TitleMenu,
    Popup,
    Next,
    Previous,
    Angle,
    End,
}

/// What a person sees, by the project's names.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub enum Spot {
    Menu { id: String, button: Option<String> },
    Title { id: String, chapter: i64 },
    Stopped,
    /// something that is none of the project's
    Other(Say),
}

/// What a key did.
#[derive(Clone, Debug)]
pub enum Outcome {
    Right,
    Wrong { want: Spot, got: Spot },
    /// the same place, but another sound, subtitle or angle
    Stream { track: Say, got: Say },
    NoEnd,
    NoPlace(String),
    /// it cannot be said here what a player does, or what the project asks for
    Unknown(String),
    Damaged(String),
}

/// The disc's player and the project, at the same place.
pub trait Pair {
    type At: Clone;
    fn start(&mut self) -> Outcome;
    /// put both at a place no key has led to; false when that cannot be done
    fn put(&mut self, spot: &Spot) -> Option<Outcome>;
    fn save(&self) -> Self::At;
    fn load(&mut self, at: &Self::At);
    /// the same number: from here on both do the same
    fn mark(&self) -> u64;
    fn spot(&self) -> Spot;
    fn keys(&mut self) -> Vec<Press>;
    fn press(&mut self, key: Press) -> Outcome;
    /// the numbers a command draws: which one it gets, and the largest it could have drawn since the last question
    fn draw(&mut self, k: u16);
    fn drawn(&mut self) -> u16;
}

pub const MOST_KEYS: u64 = 2_000_000;
pub const BY_CHANCE: u32 = 20_000;

/// What came of the walk.
#[derive(Default)]
pub struct Walked {
    pub items: Vec<Item>,
    pub keys: u64,
    /// places that were tried from: a button of a menu, a chapter of a title
    pub places: HashSet<Spot>,
    /// where Enter leads from a button: (menu, button) -> what came, whether it was right
    pub buttons: HashMap<(String, String), (Say, bool)>,
    said: HashSet<(Where, Option<Press>, &'static str)>,
    /// each menu: whether anything but the remote's menu keys leads out of it
    leaves: HashMap<String, bool>,
    /// each title: whether the same one came at its end, every time
    again: HashMap<String, bool>,
}

impl Walked {
    fn add(&mut self, names: &Names, from: &Spot, key: Press, o: &Outcome) {
        // (what comes at a title's end is the title's, whatever chapter it was watched from)
        let from = &match (from, key) {
            (Spot::Title { id, .. }, Press::End) => Spot::Title { id: id.clone(), chapter: 0 },
            (s, _) => s.clone(),
        };
        let at = names.place(from);
        let (w, d) = (names.spot(from), did(&key));
        let start = |tail_en: String, tail_ja: String| {
            if key == Press::Start {
                say(format!("{}. {tail_en}", capital(&d.en)), format!("{}。{tail_ja}", d.ja))
            } else {
                say(format!("{}: {}. {tail_en}", capital(&w.en), d.en), format!("{}：{}。{tail_ja}", w.ja, d.ja))
            }
        };
        let (code, weight, text) = match o {
            Outcome::Right => return,
            Outcome::Wrong { want, got } => {
                let same = matches!((want, got), (Spot::Menu { id: a, .. }, Spot::Menu { id: b, .. }) if a == b);
                let other = matches!((want, got), (Spot::Title { id: a, .. }, Spot::Title { id: b, .. }) if a == b);
                // (a title's beginning is the title)
                let name = |s: &Spot| match s {
                    Spot::Title { id, chapter: 1 } if !other => names.title(id),
                    s => names.spot(s),
                };
                let (want, got) = (name(want), name(got));
                (if same { "try_wrong_light" } else { "try_wrong_place" }, Weight::Fault,
                 start(format!("Should come: {}. Came: {}.", want.en, got.en), format!("出るはずのもの：{}。出たもの：{}。", want.ja, got.ja)))
            }
            Outcome::Stream { track, got } => ("try_wrong_stream", Weight::Fault,
                start(format!("Should be chosen: {}. The disc has {}.", track.en, got.en), format!("選ばれるはずのもの：{}。ディスクでは {} です。", track.ja, got.ja))),
            Outcome::NoEnd => ("try_no_end", Weight::Fault,
                start("After that the disc never shows anything again.".into(), "そのあと、何も表示されなくなります。".into())),
            Outcome::NoPlace(what) => ("try_no_place", Weight::Fault,
                start(format!("That leads to something that is not on the disc ({what})."), format!("行き先がディスクにありません（{what}）。"))),
            Outcome::Damaged(what) => ("try_broken", Weight::Fault,
                start(format!("The disc could not be read there: {what}."), format!("その先を読めませんでした（{what}）。"))),
            Outcome::Unknown(what) => ("try_not_looked", Weight::Unseen,
                start(format!("What a player does then was not worked out ({what})."), format!("このあとの動きは調べられませんでした（{what}）。"))),
        };
        if self.said.insert((at.clone(), Some(key), code)) {
            self.items.push(Item { code, weight, at, say: text });
        }
    }

    /// a button over a title's picture was pressed
    pub fn over_title(&mut self, names: &Names, title: &str, button: &str, time: f64, o: &Outcome) {
        self.places.insert(Spot::Menu { id: format!("title {title}"), button: Some(button.into()) });
        let n = self.items.len();
        self.add(names, &Spot::Title { id: title.into(), chapter: 0 }, Press::Enter, o);
        // (which button, for a title has many)
        if let Some(i) = self.items.get_mut(n) {
            let (t, at) = (names.title(title), words::clock(time));
            i.say.en = i.say.en.replacen(&capital(&t.en), &format!("{}, the button \"{button}\" shown at {at}", capital(&t.en)), 1);
            i.say.ja = i.say.ja.replacen(&t.ja, &format!("{} の {at} に出るボタン「{button}」", t.ja), 1);
            i.at.button = Some(button.into());
        }
        self.said.remove(&(names.place(&Spot::Title { id: title.into(), chapter: 0 }), Some(Press::Enter), "try_wrong_place"));
    }

    pub fn faults(&self) -> usize {
        self.items.iter().filter(|i| i.weight == Weight::Fault).count()
    }

    /// Worth knowing, and right: a menu that only the remote leads out of, a title that never ends by itself. `project`: it asks for it.
    pub fn noted(&mut self, names: &Names, project: bool) {
        for (id, _) in names.menus.iter().filter(|m| self.leaves.get(&m.0) == Some(&false)) {
            let m = names.menu(id);
            self.items.push(Item { code: "try_no_way_out", weight: Weight::Note, at: Where::menu(id),
                say: say(format!("{}: only the remote's menu keys lead out of it.", m.en), format!("{}：リモコンのメニューキーでしか出られません。", m.ja)) });
        }
        for (id, t) in names.titles.iter().filter(|t| self.again.get(&t.0) == Some(&true)) {
            let asked = if project { (", as the project asks", "プロジェクトの設定どおり、") } else { ("", "") };
            self.items.push(Item { code: "try_loops", weight: Weight::Note, at: Where::title(id),
                say: say(format!("{} starts again by itself for ever{}.", capital(&t.en), asked.0), format!("{} は{}くり返し再生され、自分では終わりません。", t.ja, asked.1)) });
        }
    }

    /// what a key that is not a fault says about its place
    fn learn(&mut self, from: &Spot, key: Press, right: bool, came: &Spot) {
        match from {
            Spot::Menu { id, .. } => {
                let remote = matches!(key, Press::Menu | Press::TitleMenu | Press::Popup | Press::Return);
                let stays = right && (remote || matches!(came, Spot::Menu { id: x, .. } if x == id));
                *self.leaves.entry(id.clone()).or_default() |= !stays;
            }
            Spot::Title { id, .. } if key == Press::End => {
                let same = right && matches!(came, Spot::Title { id: x, .. } if x == id);
                *self.again.entry(id.clone()).or_insert(true) &= same;
            }
            _ => {}
        }
    }
}

struct Walk<'p, P: Pair> {
    p: &'p mut P,
    names: &'p Names,
    out: Walked,
    done: HashSet<u64>,
    left: u64,
    /// the places not pressed because of the limit
    skipped: HashSet<Spot>,
    go_on: &'p mut dyn FnMut(f64) -> crate::errors::Result<()>,
}

impl<P: Pair> Walk<'_, P> {
    /// one key from where the pair is, with each number its commands may draw; the places it led to
    fn one(&mut self, at: &P::At, from: &Spot, key: Press) -> Vec<P::At> {
        let mut to = vec![];
        let (mut k, mut most) = (1, 1);
        while k <= most {
            self.p.load(at);
            self.p.draw(k);
            self.p.drawn();
            let o = self.p.press(key);
            self.out.keys += 1;
            self.left = self.left.saturating_sub(1);
            if k == 1 {
                most = self.p.drawn().min(99);
            }
            let right = matches!(o, Outcome::Right);
            if right {
                to.push(self.p.save());
            }
            if key == Press::End || matches!(from, Spot::Menu { .. }) {
                let came = self.p.spot();
                self.out.learn(from, key, right, &came);
            }
            if key == Press::Enter {
                if let Spot::Menu { id, button: Some(b) } = from {
                    let came = match &o {
                        Outcome::Wrong { got, .. } => self.names.spot(got),
                        Outcome::NoEnd => say("nothing ever again", "何も表示されません"),
                        Outcome::NoPlace(_) => say("not on the disc", "ディスクにありません"),
                        Outcome::Unknown(_) | Outcome::Damaged(_) => say("not known", "分かりません"),
                        _ => self.names.spot(&self.p.spot()),
                    };
                    let e = self.out.buttons.entry((id.clone(), b.clone())).or_insert((came, true));
                    e.1 &= right || matches!(o, Outcome::Unknown(_));
                }
            }
            self.out.add(self.names, from, key, &o);
            k += 1;
        }
        self.p.draw(1);
        to
    }

    /// every key at a place; what they lead to
    fn every(&mut self, at: &P::At) -> Vec<P::At> {
        self.p.load(at);
        let from = self.p.spot();
        if self.left == 0 {
            self.skipped.insert(from);
            return vec![];
        }
        self.out.places.insert(from.clone());
        let mut to = vec![];
        for key in self.p.keys() {
            to.extend(self.one(at, &from, key));
        }
        to
    }

    fn from(&mut self, first: P::At) -> crate::errors::Result<()> {
        let mut found = std::collections::VecDeque::from([first]);
        while let Some(at) = found.pop_front() {
            self.p.load(&at);
            if self.out.places.contains(&self.p.spot()) || !self.done.insert(self.p.mark()) {
                continue;
            }
            (self.go_on)(0.0)?;
            for next in self.every(&at) {
                self.p.load(&next);
                if !self.out.places.contains(&self.p.spot()) {
                    // (its own turn comes, with all that follows)
                    found.push_back(next);
                } else if self.done.insert(self.p.mark()) {
                    // the same place with another history: every key once more
                    for last in self.every(&next) {
                        self.p.load(&last);
                        if !self.out.places.contains(&self.p.spot()) {
                            found.push_back(last);
                        }
                    }
                }
            }
        }
        Ok(())
    }
}

/// `spots`: every place the project has. `go_on` is asked now and then (a person may have cancelled).
pub fn walk<P: Pair>(p: &mut P, names: &Names, spots: &[Spot], go_on: &mut dyn FnMut(f64) -> crate::errors::Result<()>)
                     -> crate::errors::Result<Walked> {
    let mut w = Walk { p, names, out: Walked::default(), done: HashSet::new(), left: MOST_KEYS, skipped: HashSet::new(), go_on };
    w.p.draw(1);
    w.p.drawn();
    let mut begun = w.p.start();
    let mut first = w.p.save();
    let most = w.p.drawn().min(99);
    w.out.keys += 1;
    w.out.add(names, &Spot::Stopped, Press::Start, &begun);
    for k in 1..=most.max(1) {
        if k > 1 {
            w.p.draw(k);
            begun = w.p.start();
            w.out.add(names, &Spot::Stopped, Press::Start, &begun);
        }
        if matches!(begun, Outcome::Right) {
            first = w.p.save();
            w.from(first.clone())?;
        }
    }
    w.p.draw(1);
    let title_of = |s: &Spot| match s {
        Spot::Title { id, .. } => Some(("t", id.clone())),
        Spot::Menu { id, .. } => Some(("m", id.clone())),
        _ => None,
    };
    // the places no key led to
    let mut unreached: Vec<(&str, String)> = vec![];
    for s in spots {
        if w.out.places.contains(s) || w.skipped.contains(s) {
            continue;
        }
        if let Some(t) = title_of(s) {
            if !w.out.places.iter().any(|p| title_of(p).as_ref() == Some(&t)) && !unreached.contains(&t) {
                unreached.push(t);
            }
        }
        match w.p.put(s) {
            Some(Outcome::Right) => {
                let at = w.p.save();
                w.from(at)?;
            }
            Some(o) => w.out.add(names, s, Press::Start, &o),
            None => {}
        }
    }
    for (kind, id) in unreached {
        let what = if kind == "t" { names.title(&id) } else { names.menu(&id) };
        let at = if kind == "t" { Where::title(&id) } else { Where::menu(&id) };
        w.out.items.push(Item { code: "try_unreached", weight: Weight::Note, at,
            say: say(format!("No button or ending leads to {}.", if kind == "t" { what.en } else { format!("menu \"{id}\"") }),
                     format!("{} へ行くボタンや終了時の動作がありません。", what.ja)) });
    }
    // by chance
    if w.out.faults() == 0 && w.left > 0 {
        let mut dice = 0x9E37_79B9_7F4A_7C15u64;
        let mut below = |n: usize| {
            dice ^= dice << 13;
            dice ^= dice >> 7;
            dice ^= dice << 17;
            (dice >> 11) as usize % n.max(1)
        };
        w.p.load(&first);
        for k in 0..BY_CHANCE {
            if k % 500 == 0 {
                (w.go_on)(k as f64 / BY_CHANCE as f64)?;
            }
            let keys = w.p.keys();
            let from = w.p.spot();
            if keys.is_empty() {
                w.p.load(&first);
                continue;
            }
            let key = keys[below(keys.len())];
            w.p.draw(1 + below(99) as u16);
            let o = w.p.press(key);
            w.out.keys += 1;
            if !matches!(o, Outcome::Right) {
                w.out.add(names, &from, key, &o);
                w.p.load(&first);
            }
        }
    }
    if !w.skipped.is_empty() {
        // (not every key of every place: nothing is said of what they would have done)
        w.out.leaves.clear();
        w.out.again.clear();
        let n = w.skipped.len();
        w.out.items.push(Item { code: "try_not_looked", weight: Weight::Unseen, at: Where::default(),
            say: say(format!("The keys stopped after {MOST_KEYS}: {n} places were not pressed."),
                     format!("キーを {MOST_KEYS} 回押したところで止めました。{n} か所は押していません。")) });
    }
    Ok(w.out)
}
