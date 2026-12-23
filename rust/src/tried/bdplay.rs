//! A Blu-ray player on paper: what a disc does when a key is pressed, worked out from the disc's own files.
//!
//! It follows the movie objects, the registers, the playlists with their marks and the buttons of a menu. What the
//! descriptions leave open is `Dead::NotKnown`: nothing is guessed, and the report then says that it was not looked at.

use std::collections::BTreeMap;

use super::bdnav::{self, Bluray, MenuButton, Op, Operand, Playlist, Start, Still, StreamKind, Sum, Test};
use super::dvdplay::Dead;
use super::files::Files;

/// The commands a key may run before it counts as one that never ends.
const MOST: u32 = 5000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Key {
    Up,
    Down,
    Left,
    Right,
    Enter,
    Number(u8),
    TopMenu,
    Popup,
    Next,
    Previous,
    Angle,
    /// nothing is pressed until what plays has ended
    End,
}

/// A place in a playlist.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Playing {
    pub playlist: u32,
    pub item: usize,
    /// 1/45000 s, as the item's beginning and end
    pub time: u32,
}

/// Where an object goes on when its playlist has ended.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
struct Run {
    object: u32,
    at: usize,
}

/// A title the Top Menu key left.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
struct Asleep {
    run: Run,
    playing: Playing,
    title: u32,
    /// it was a menu, or a menu was left the same way after it: which of the two comes back is not known
    doubt: bool,
}

#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct State {
    general: BTreeMap<u16, u32>,
    pub sound: u32,
    /// the number, and whether it is shown (forced ones are shown all the same)
    pub subtitle: (u32, bool),
    pub angle: u32,
    title: u32,
    run: Option<Run>,
    pub playing: Option<Playing>,
    /// the pop-up menu is open
    pub popup: bool,
    page: u8,
    button: u16,
    /// the buttons that took the place of the first of their group
    turned: BTreeMap<(u8, usize), u16>,
    asleep: Option<Asleep>,
}

impl State {
    fn new() -> State {
        State { general: BTreeMap::new(), sound: 1, subtitle: (1, false), angle: 1, title: 0xFFFF, run: None, playing: None,
                popup: false, page: 0, button: 0xFFFF, turned: BTreeMap::new(), asleep: None }
    }
}

/// What is there after a key.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Seen {
    pub playing: Option<Playing>,
    /// the chosen button's id, when buttons are there
    pub lit: Option<u16>,
    pub popup: bool,
    pub sound: u32,
    pub subtitle: (u32, bool),
    pub angle: u32,
}

pub struct Player<'a> {
    disc: &'a Bluray,
    /// clip -> its buttons
    menus: BTreeMap<String, Option<bdnav::Menu>>,
    pub state: State,
    pub draw: Option<u16>,
    pub drawn_from: u16,
}

enum Next {
    /// the playlist plays, or the buttons stay
    Shown,
    On(u32, usize),
    Over,
}

fn hex(c: &[u8]) -> String {
    c.iter().map(|b| format!("{b:02x}")).collect()
}

fn no_place(what: String) -> Dead {
    Dead::NoSuchPlace(what)
}

impl<'a> Player<'a> {
    pub fn new(files: &Files, disc: &'a Bluray) -> crate::errors::Result<Player<'a>> {
        let mut menus = BTreeMap::new();
        for (_, p) in &disc.playlists {
            let Ok(p) = p else { continue };
            for i in &p.items {
                let Some(b) = i.of(StreamKind::Buttons).next() else { continue };
                if !menus.contains_key(i.clip()) {
                    let f = bdnav::stream_file(files, &disc.folder, i.clip())?;
                    menus.insert(i.clip().to_string(), f.and_then(|f| bdnav::menu(files, &f, b.pid, 64 << 20).ok().flatten()));
                }
            }
        }
        Ok(Player { disc, menus, state: State::new(), draw: None, drawn_from: 0 })
    }

    pub fn list(&self, n: u32) -> Option<&'a Playlist> {
        self.disc.playlists.iter().find(|p| p.0 == n).and_then(|p| p.1.as_ref().ok())
    }

    pub fn reset(&mut self) {
        self.state = State::new();
    }

    /// The buttons of what plays: a menu's, or a pop-up's, open or not.
    pub fn menu(&self) -> Option<&bdnav::Menu> {
        let p = self.state.playing?;
        self.menus.get(self.list(p.playlist)?.items.get(p.item)?.clip())?.as_ref()
    }

    pub fn seen(&self) -> Seen {
        let s = &self.state;
        let there = self.menu().is_some_and(|m| !m.popup || s.popup);
        Seen { playing: s.playing, lit: (there && s.button != 0xFFFF).then_some(s.button), popup: s.popup,
               sound: s.sound, subtitle: s.subtitle, angle: s.angle }
    }

    fn get(&self, o: Operand) -> Result<u32, Dead> {
        let s = &self.state;
        Ok(match o {
            Operand::Number(n) => n,
            Operand::General(n) => s.general.get(&n).copied().unwrap_or(0),
            Operand::Player(1) => s.sound,
            Operand::Player(2) => s.subtitle.0 | (s.subtitle.1 as u32) << 31,
            Operand::Player(3) => s.angle,
            Operand::Player(4) => s.title,
            Operand::Player(5) => self.chapter().map_or(0xFFFF, |c| c as u32 + 1),
            Operand::Player(6) if s.playing.is_some() => s.playing.unwrap().playlist,
            Operand::Player(7) if s.playing.is_some() => s.playing.unwrap().item as u32,
            Operand::Player(10) => s.button as u32,
            Operand::Player(11) => s.page as u32,
            Operand::Player(n) => return Err(Dead::NotKnown(format!("the player's register {n}"))),
        })
    }

    /// the mark of the playlist that plays, from 0
    pub fn chapter(&self) -> Option<usize> {
        let p = self.state.playing?;
        let m: Vec<_> = self.list(p.playlist)?.marks.iter().filter(|m| m.kind == 1).collect();
        m.iter().rposition(|m| (m.item as usize, m.time) <= (p.item, p.time))
    }

    fn start_of(&self, n: u32) -> Result<(u32, usize), Dead> {
        let of = |s: &Start| match s {
            Start::Object { number, .. } => Ok((*number as u32, 0)),
            Start::Java { .. } => Err(Dead::NotKnown("a program in Java".into())),
            Start::Nothing => Err(no_place(format!("title {n}"))),
        };
        match n {
            0 => of(&self.disc.index.top_menu),
            0xFFFF => of(&self.disc.index.first_play),
            n => of(&self.disc.index.titles.get(n as usize - 1).ok_or_else(|| no_place(format!("title {n}")))?.start),
        }
    }

    /// the buttons of the page that are there: one of each group
    fn there(&self) -> Vec<&MenuButton> {
        let Some(m) = self.menu() else { return vec![] };
        let Some(p) = m.pages.iter().find(|p| p.id == self.state.page) else { return vec![] };
        p.groups.iter().enumerate().filter_map(|(k, g)| {
            let id = self.state.turned.get(&(p.id, k)).copied().unwrap_or(g.first);
            g.buttons.iter().find(|b| b.id == id)
        }).collect()
    }

    /// buttons come: which one is chosen
    fn open(&mut self) {
        let Some(m) = self.menu() else {
            self.state.button = 0xFFFF;
            return;
        };
        let choose = m.pages.first().map_or(0xFFFF, |p| p.choose);
        let page = m.pages.first().map_or(0, |p| p.id);
        self.state.page = page;
        self.state.turned.clear();
        let ids: Vec<u16> = self.there().iter().map(|b| b.id).collect();
        let kept = self.state.button;
        self.state.button = [choose, kept].into_iter().find(|b| ids.contains(b)).or(ids.first().copied()).unwrap_or(0xFFFF);
    }

    fn play(&mut self, n: u32, item: usize, mark: Option<usize>) -> Result<(), Dead> {
        let Some(l) = self.list(n) else {
            return Err(if self.disc.playlists.iter().any(|p| p.0 == n) { Dead::Damaged(format!("{n:05}.mpls")) } else { no_place(format!("{n:05}.mpls")) });
        };
        let (item, time) = match mark {
            None => (item, l.items.get(item).ok_or_else(|| no_place(format!("part {} of {n:05}.mpls", item + 1)))?.start),
            Some(k) => {
                let m = l.marks.get(k).ok_or_else(|| no_place(format!("mark {} of {n:05}.mpls", k + 1)))?;
                (m.item as usize, m.time)
            }
        };
        let i = l.items.get(item).ok_or_else(|| no_place(format!("part {} of {n:05}.mpls", item + 1)))?;
        if bdnav_clip(self.disc, i.clip()).is_none() {
            return Err(no_place(format!("clip {}", i.clip())));
        }
        self.state.playing = Some(Playing { playlist: n, item, time });
        self.state.popup = false;
        if self.menu().is_none_or(|m| m.popup) {
            if let Some(a) = &mut self.state.asleep {
                // (another title began: whether the one before can still be gone back to is not known)
                a.doubt = true;
            }
        }
        self.open();
        Ok(())
    }

    fn set(&mut self, to: Operand, v: u32) -> Result<(), Dead> {
        match to {
            Operand::General(n) => self.state.general.insert(n, v),
            _ => return Err(Dead::NotKnown("a player's own register is written".into())),
        };
        Ok(())
    }

    fn command(&mut self, op: Op, in_menu: bool, at: usize) -> Result<Option<Next>, Dead> {
        match op {
            Op::Nothing => {}
            Op::Goto(n) => return Ok(Some(Next::On(u32::MAX, self.get(n)? as usize))),
            Op::Break => return Ok(Some(Next::Over)),
            Op::If { test, a, b } => {
                let (a, b) = (self.get(a)?, self.get(b)?);
                let so = match test {
                    Test::Bits => a & b != 0,
                    Test::Equal => a == b,
                    Test::NotEqual => a != b,
                    Test::AtLeast => a >= b,
                    Test::MoreThan => a > b,
                    Test::AtMost => a <= b,
                    Test::LessThan => a < b,
                };
                if !so {
                    return Ok(Some(Next::On(u32::MAX, at + 2)));
                }
            }
            Op::JumpObject(n) => {
                self.leave();
                return Ok(Some(Next::On(self.get(n)?, 0)));
            }
            Op::JumpTitle(n) => {
                let n = self.get(n)?;
                let to = self.start_of(n)?;
                self.leave();
                self.state.title = n;
                return Ok(Some(Next::On(to.0, to.1)));
            }
            Op::CallObject(_) | Op::CallTitle(_) => return Err(Dead::NotKnown("a title that is called".into())),
            Op::Resume => {
                let Some(a) = self.state.asleep.take() else {
                    return Err(Dead::NotKnown("Resume with nothing to come back to".into()));
                };
                if a.doubt {
                    return Err(Dead::NotKnown("Resume when something else was shown since the Top Menu key".into()));
                }
                self.state.title = a.title;
                self.state.run = Some(a.run);
                self.state.playing = Some(a.playing);
                self.state.popup = false;
                self.state.button = 0xFFFF;
                // (sound, subtitles and angle stay as they were chosen meanwhile)
                return Ok(Some(Next::Shown));
            }
            Op::Play(n) => {
                self.play(self.get(n)?, 0, None)?;
                return Ok(Some(Next::Shown));
            }
            Op::PlayItem { playlist, item } => {
                self.play(self.get(playlist)?, self.get(item)? as usize, None)?;
                return Ok(Some(Next::Shown));
            }
            Op::PlayMark { playlist, mark } => {
                self.play(self.get(playlist)?, 0, Some(self.get(mark)? as usize))?;
                return Ok(Some(Next::Shown));
            }
            Op::LinkItem(n) | Op::LinkMark(n) if in_menu => {
                let (n, p) = (self.get(n)? as usize, self.state.playing.map_or(0, |p| p.playlist));
                if matches!(op, Op::LinkItem(_)) { self.play(p, n, None)? } else { self.play(p, 0, Some(n))? }
                return Ok(Some(Next::Shown));
            }
            Op::StopPlaylist if in_menu => {
                self.leave();
                return Ok(Some(match self.state.run {
                    Some(r) => Next::On(r.object, r.at),
                    None => Next::Over,
                }));
            }
            Op::Set { sum, to, from } => {
                let v = self.get(from)?;
                let had = if sum == Sum::Move { 0 } else { self.get(to)? };
                let v = match sum {
                    Sum::Move => v,
                    Sum::Swap => {
                        self.set(from, had)?;
                        v
                    }
                    Sum::Add => had.saturating_add(v),
                    Sum::Subtract => had.saturating_sub(v),
                    Sum::Multiply => had.saturating_mul(v),
                    Sum::Divide => had.checked_div(v).unwrap_or(u32::MAX),
                    Sum::Remainder => had.checked_rem(v).unwrap_or(u32::MAX),
                    Sum::Random => {
                        self.drawn_from = self.drawn_from.max(v.min(0xFFFF) as u16);
                        match self.draw {
                            Some(d) => {
                                // (the next one drawn for the same key is the next number)
                                self.draw = Some(d.wrapping_add(1).max(1));
                                (d as u32 - 1) % v.max(1) + 1
                            }
                            None => 1,
                        }
                    }
                    Sum::And => had & v,
                    Sum::Or => had | v,
                    Sum::Xor => had ^ v,
                    Sum::SetBit => had | 1u32.checked_shl(v).unwrap_or(0),
                    Sum::ClearBit => had & !1u32.checked_shl(v).unwrap_or(0),
                    Sum::ShiftLeft => had.checked_shl(v).unwrap_or(0),
                    Sum::ShiftRight => had.checked_shr(v).unwrap_or(0),
                };
                self.set(to, v)?;
            }
            Op::Streams { audio, subtitle, shown, buttons, angle } => {
                if let Some(a) = audio {
                    self.state.sound = self.get(a)?;
                }
                if let Some(n) = subtitle {
                    self.state.subtitle.0 = self.get(n)?;
                }
                self.state.subtitle.1 = shown;
                if buttons.is_some() {
                    return Err(Dead::NotKnown("another stream of buttons".into()));
                }
                if let Some(a) = angle {
                    self.state.angle = self.get(a)?;
                }
            }
            Op::ButtonPage { button, page, .. } => {
                if let Some(p) = page {
                    self.state.page = self.get(p)? as u8;
                    if in_menu {
                        let choose = self.menu().and_then(|m| m.pages.iter().find(|x| x.id == self.state.page)).map(|p| p.choose);
                        self.state.button = choose.ok_or_else(|| no_place("a page of the menu".into()))?;
                    }
                }
                if let Some(b) = button {
                    self.state.button = self.get(b)? as u16;
                }
                if in_menu && page.is_some() {
                    // (what the page before had left to do is not done)
                    return Ok(Some(Next::Shown));
                }
            }
            Op::ButtonOn(n) | Op::ButtonOff(n) => {
                let id = self.get(n)? as u16;
                let page = self.state.page;
                let group = self.menu().and_then(|m| m.pages.iter().find(|p| p.id == page))
                    .and_then(|p| p.groups.iter().position(|g| g.buttons.iter().any(|b| b.id == id)));
                let g = group.ok_or_else(|| no_place(format!("button {id}")))?;
                self.state.turned.insert((page, g), if matches!(op, Op::ButtonOn(_)) { id } else { 0xFFFF });
            }
            Op::PopupOff => self.state.popup = false,
            Op::StillOff if in_menu => return Err(Dead::NotKnown("a still that is ended".into())),
            Op::StillOn | Op::StillOff => {}
            Op::Timer { .. } => return Err(Dead::NotKnown("the player's timer".into())),
            Op::LinkItem(_) | Op::LinkMark(_) | Op::StopPlaylist => return Err(Dead::NotKnown("a link outside of a playlist".into())),
        }
        Ok(None)
    }

    fn leave(&mut self) {
        self.state.playing = None;
        self.state.popup = false;
    }

    /// an object's commands, until something plays or nothing follows
    fn run(&mut self, mut object: u32, mut at: usize) -> Result<Seen, Dead> {
        for _ in 0..MOST {
            let o = self.disc.objects.get(object as usize).ok_or_else(|| no_place(format!("object {object}")))?;
            let Some(c) = o.commands.get(at) else {
                self.leave();
                self.state.run = None;
                return Ok(self.seen());
            };
            let op = bdnav::decode(c).ok_or_else(|| Dead::NotKnown(format!("command {}", hex(c))))?;
            self.state.run = Some(Run { object, at: at + 1 });
            match self.command(op, false, at)? {
                None => at += 1,
                Some(Next::On(u32::MAX, to)) => at = to,
                Some(Next::On(o, to)) => (object, at) = (o, to),
                Some(Next::Over) => at = usize::MAX,
                Some(Next::Shown) => return Ok(self.seen()),
            }
        }
        Err(Dead::NoEnd)
    }

    /// a button's commands
    fn carry_out(&mut self, list: &[[u8; 12]]) -> Result<Seen, Dead> {
        let mut at = 0;
        for _ in 0..MOST {
            let Some(c) = list.get(at) else { return Ok(self.seen()) };
            let op = bdnav::decode(c).ok_or_else(|| Dead::NotKnown(format!("command {}", hex(c))))?;
            match self.command(op, true, at)? {
                None => at += 1,
                Some(Next::On(u32::MAX, to)) => at = to,
                Some(Next::On(o, to)) => return self.run(o, to),
                Some(Next::Over) | Some(Next::Shown) => return Ok(self.seen()),
            }
        }
        Err(Dead::NoEnd)
    }

    fn pressed(&mut self, id: u16) -> Result<Seen, Dead> {
        let commands = self.there().iter().find(|b| b.id == id).map(|b| b.commands.clone()).unwrap_or_default();
        self.carry_out(&commands)
    }

    pub fn start(&mut self) -> Result<Seen, Dead> {
        let (o, at) = self.start_of(0xFFFF)?;
        self.state.title = 0xFFFF;
        self.run(o, at)
    }

    /// A title from its beginning, or from a mark of its playlist, as if it had been chosen.
    pub fn title(&mut self, n: u32) -> Result<Seen, Dead> {
        let (o, at) = self.start_of(n)?;
        self.leave();
        self.state.title = n;
        self.run(o, at)
    }

    pub fn to_mark(&mut self, k: usize) -> Result<Seen, Dead> {
        let p = self.state.playing.ok_or_else(|| no_place("nothing plays".into()))?;
        self.play(p.playlist, 0, Some(k))?;
        Ok(self.seen())
    }

    pub fn choose(&mut self, id: u16) {
        self.state.button = id;
    }

    /// what the list or the part that plays does not allow; bits from the first
    fn off(&self, bit: u32) -> bool {
        let Some(p) = self.state.playing else { return false };
        let Some(l) = self.list(p.playlist) else { return false };
        let mut mask = l.prohibited | l.items.get(p.item).map_or(0, |i| i.prohibited);
        if self.seen().lit.is_some() {
            mask |= self.menu().and_then(|m| m.pages.iter().find(|x| x.id == self.state.page)).map_or(0, |p| p.prohibited);
        }
        mask >> (63 - bit) & 1 == 1
    }

    /// a picture is held until a key
    pub fn held(&self) -> bool {
        let Some(p) = self.state.playing else { return false };
        self.list(p.playlist).is_some_and(|l| l.items[p.item..].iter().any(|i| i.still == Still::Held))
    }

    pub fn press(&mut self, key: Key) -> Result<Seen, Dead> {
        let Some(p) = self.state.playing else { return Ok(self.seen()) };
        let lit = self.seen().lit;
        match key {
            Key::Up | Key::Down | Key::Left | Key::Right => {
                let Some(b) = lit.and_then(|id| self.there().into_iter().find(|b| b.id == id)) else { return Ok(self.seen()) };
                let to = match key { Key::Up => b.up, Key::Down => b.down, Key::Left => b.left, _ => b.right };
                self.to_button(to)
            }
            Key::Number(n) => match self.there().iter().find(|b| b.number == n as u16).map(|b| b.id) {
                Some(id) if lit.is_some() => self.to_button(id),
                _ => Ok(self.seen()),
            },
            Key::Enter => match lit {
                Some(id) => self.pressed(id),
                None => Ok(self.seen()),
            },
            Key::Popup => {
                if self.menu().is_some_and(|m| m.popup) && !self.off(24) {
                    self.state.popup = !self.state.popup;
                    if self.state.popup {
                        self.state.button = 0xFFFF;
                        self.open();
                    }
                }
                Ok(self.seen())
            }
            Key::TopMenu => {
                let run = self.state.run.ok_or(Dead::NoEnd)?;
                let o = &self.disc.objects[run.object as usize];
                if o.no_menu_call || self.off(0) {
                    return Ok(self.seen());
                }
                let to = self.start_of(0)?;
                if o.resume {
                    let s = &self.state;
                    let menu = self.menu().is_some_and(|m| !m.popup);
                    self.state.asleep = Some(Asleep { run, playing: p, title: s.title, doubt: menu });
                } else {
                    self.state.asleep = None;
                }
                self.leave();
                self.state.title = 0;
                self.run(to.0, to.1)
            }
            Key::Next | Key::Previous => {
                if self.off(if key == Key::Next { 4 } else { 5 }) {
                    return Ok(self.seen());
                }
                let marks = self.list(p.playlist).map_or(0, |l| l.marks.iter().filter(|m| m.kind == 1).count());
                let now = self.chapter().unwrap_or(0);
                match key {
                    Key::Next if now + 1 < marks => self.to_mark(now + 1),
                    Key::Previous if now > 0 => self.to_mark(now - 1),
                    _ => Ok(self.seen()),
                }
            }
            Key::Angle => {
                let n = self.list(p.playlist).and_then(|l| l.items.get(p.item)).map_or(1, |i| i.angles.len()) as u32;
                if n > 1 {
                    let a = if self.state.angle > n { 1 } else { self.state.angle };
                    self.state.angle = a % n + 1;
                }
                Ok(self.seen())
            }
            Key::End => {
                if self.held() {
                    return Ok(self.seen());
                }
                self.leave();
                match self.state.run {
                    Some(r) => self.run(r.object, r.at),
                    None => Ok(self.seen()),
                }
            }
        }
    }

    /// the button an arrow or number key goes to
    pub fn target(&self, key: Key) -> Option<u16> {
        let b = self.there().into_iter().find(|b| Some(b.id) == self.seen().lit)?;
        Some(match key {
            Key::Up => b.up,
            Key::Down => b.down,
            Key::Left => b.left,
            Key::Right => b.right,
            Key::Number(n) => self.there().iter().find(|b| b.number == n as u16)?.id,
            _ => return None,
        })
    }

    fn to_button(&mut self, id: u16) -> Result<Seen, Dead> {
        let Some(auto) = self.there().iter().find(|b| b.id == id).map(|b| b.auto) else {
            return if id == self.state.button { Ok(self.seen()) } else { Err(no_place(format!("button {id}"))) };
        };
        let moved = id != self.state.button;
        self.state.button = id;
        if auto && moved { self.pressed(id) } else { Ok(self.seen()) }
    }
}

fn bdnav_clip<'b>(d: &'b Bluray, name: &str) -> Option<&'b crate::errors::Result<bdnav::Clip>> {
    d.clips.iter().find(|c| c.0 == name).map(|c| &c.1)
}
