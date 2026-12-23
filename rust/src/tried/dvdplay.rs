//! A DVD player without a picture: its registers, the commands, and where a key of the remote leads. It is what the
//! disc's own bytes say (`dvdnav`), nothing of the project is known here.
//!
//! A key's answer is where the player comes to rest: in a cell of a menu or a title, or stopped. Time does not pass by
//! itself: `Key::End` lets what is shown play out. What this player cannot know it says (`Dead::NotKnown`) and never
//! answers with a likely place.

use std::collections::HashMap;
use std::rc::Rc;

use super::dvdnav::{self, decode, Area, Chain, Command, Condition, Dvd, Go, Highlight, Register, Set, Sum, Test, Value, Vob, When};
use super::files::Files;
use super::words_of;

/// Commands a key gets: a player that is given more hangs.
const MOST_COMMANDS: u32 = 5000;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Key {
    Up,
    Down,
    Left,
    Right,
    Enter,
    /// the number keys: a button
    Number(u8),
    /// Return (Go Up)
    Return,
    /// the set's own menu (root)
    Menu,
    /// Title or Top Menu: the disc's
    TitleMenu,
    Next,
    Previous,
    /// the next angle, the first after the last
    Angle,
    /// no key: what is shown plays to its end (a still that waits for a key goes on waiting)
    End,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Place {
    /// titleset 0: the menus of the manager
    Menu { titleset: u8, chain: u16 },
    /// the title as players number it, 0 when its chain is no title's
    Title { number: u8, chapter: u16 },
    Stopped,
}

/// What a person has before them after a key.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct Seen {
    pub place: Place,
    /// the chosen button, when there are buttons
    pub lit: Option<u8>,
    /// the sound track from 0; 15 when nothing chose one
    pub sound: u8,
    /// the subtitle track from 0, None when they are off
    pub subtitle: Option<u8>,
    pub angle: u8,
}

/// Why there is no answer.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub enum Dead {
    /// commands without end: a player hangs
    NoEnd,
    /// a command goes where the disc has nothing
    NoSuchPlace(String),
    /// a command or a way of playing that is not known here: nothing can be said
    NotKnown(String),
    /// the disc's files could not be read there
    Damaged(String),
}

/// A place in a program chain, all from 1.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct At {
    pub area: Area,
    pub chain: u16,
    pub cell: u8,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
struct Resume {
    at: At,
    /// system registers 4 to 8
    system: [u16; 5],
}

/// All a player remembers: two that are equal behave the same from here on.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct State {
    /// None: stopped
    pub at: Option<At>,
    /// the title set the player was in last, 0 before the first: whose menu the Menu key opens
    pub set: u8,
    pub general: [u16; 16],
    pub system: [u16; 24],
    resume: Option<Resume>,
}

/// Where the player is sent next.
#[derive(Clone, Copy, Debug)]
enum Step {
    FirstPlay,
    /// a chain with its first commands, then this cell of it
    Enter(Area, u16, usize),
    /// a cell, without the chain's first commands
    Cell(Area, u16, usize),
    /// the commands after a chain
    Tail(Area, u16),
    Stop,
}

pub struct Player<'a> {
    files: &'a Files,
    dvd: &'a Dvd,
    pub state: State,
    /// what a command that draws a number gets (at most what it asks for); None: 1
    pub draw: Option<u16>,
    /// the largest number drawn from since this was last set to 0
    pub drawn_from: u16,
    left: u32,
    vobs: HashMap<Area, Option<Rc<Vob>>>,
    highlights: HashMap<At, Option<Rc<Highlight>>>,
}

type Answer<T> = std::result::Result<T, Dead>;

fn nowhere<T>(what: String) -> Answer<T> {
    Err(Dead::NoSuchPlace(what))
}

fn read<T>(r: crate::errors::Result<T>) -> Answer<T> {
    r.map_err(|e| Dead::Damaged(words_of(&e)))
}

impl<'a> Player<'a> {
    /// A player with the disc in it, not begun: `start` first.
    pub fn new(files: &'a Files, dvd: &'a Dvd) -> Player<'a> {
        let two = |s: &[u8; 2]| u16::from_be_bytes(*s);
        let mut system = [0; 24];
        // what a player is set to when it leaves the shop: no sound or subtitle chosen, angle 1, everything of this
        // disc number 1, all levels allowed, a wide television, English
        (system[1], system[2], system[3], system[4], system[5], system[7], system[8]) = (15, 62, 1, 1, 1, 1, 1 << 10);
        (system[0], system[16], system[18]) = (two(b"en"), two(b"en"), two(b"en"));
        (system[12], system[13], system[14], system[20]) = (two(b"US"), 15, 0x0C00, 1);
        let state = State { at: None, set: 0, general: [0; 16], system, resume: None };
        Player { files, dvd, state, draw: None, drawn_from: 0, left: 0, vobs: HashMap::new(), highlights: HashMap::new() }
    }

    /// The disc is taken out and all is forgotten.
    pub fn reset(&mut self) {
        self.state = Player::new(self.files, self.dvd).state;
    }

    /// The disc goes in.
    pub fn start(&mut self) -> Answer<Seen> {
        self.left = MOST_COMMANDS;
        self.run(Step::FirstPlay)?;
        self.seen()
    }

    /// A key; the answer is where it leads. After an error the state is what it was before the key.
    pub fn press(&mut self, key: Key) -> Answer<Seen> {
        let before = self.state.clone();
        self.left = MOST_COMMANDS;
        let answer = self.pressed(key).and_then(|_| self.seen());
        if answer.is_err() {
            self.state = before;
        }
        answer
    }

    fn sent(&mut self, step: Step) -> Answer<Seen> {
        self.left = MOST_COMMANDS;
        self.run(step)?;
        self.seen()
    }

    /// The player is put into a chain, whether a key leads there or not.
    pub fn put(&mut self, area: Area, chain: u16, cell: usize) -> Answer<Seen> {
        self.sent(Step::Enter(area, chain, cell))
    }

    /// Put into a chapter of a set's title.
    pub fn chapter_of(&mut self, set: u8, title: u8, chapter: u16) -> Answer<Seen> {
        let step = self.set_title(set, title, chapter)?;
        self.sent(step)
    }

    /// This button chosen, as if the arrows had led to it.
    pub fn choose(&mut self, button: u8) {
        self.state.system[8] = (button as u16) << 10;
    }

    /// A button's command carried out here (one shown for a while over a title).
    pub fn carry_out(&mut self, command: &[u8; 8]) -> Answer<Seen> {
        let Some(at) = self.state.at else { return self.seen() };
        self.left = MOST_COMMANDS;
        if let Some(go) = self.commands(std::slice::from_ref(command))? {
            let step = self.resolve(go, at)?;
            self.run(step)?;
        }
        self.seen()
    }

    pub fn seen(&mut self) -> Answer<Seen> {
        let s = &self.state.system;
        let (sound, angle) = (s[1] as u8, s[3] as u8);
        let subtitle = (s[2] & 0x40 != 0).then_some((s[2] & 0x3F) as u8);
        let chosen = (s[8] >> 10) as u8;
        let Some(at) = self.state.at else {
            return Ok(Seen { place: Place::Stopped, lit: None, sound, subtitle, angle });
        };
        let place = match at.area {
            Area::ManagerMenu => Place::Menu { titleset: 0, chain: at.chain },
            Area::SetMenu(n) => Place::Menu { titleset: n, chain: at.chain },
            Area::Titles(_) => Place::Title { number: self.title_of(at).map_or(0, |t| t.0), chapter: self.state.system[7] },
        };
        let lit = self.highlight(at)?.map(|h| chosen.clamp(1, h.buttons.len() as u8));
        Ok(Seen { place, lit, sound, subtitle, angle })
    }

    /// The buttons shown at a place: those of its cell, or of the cell that comes to rest after it in a menu.
    pub fn highlight(&mut self, at: At) -> Answer<Option<Rc<Highlight>>> {
        if let Some(h) = self.highlights.get(&at) {
            return Ok(h.clone());
        }
        let vob = match self.vobs.get(&at.area) {
            Some(v) => v.clone(),
            None => {
                let v = read(dvdnav::vob(self.files, at.area))?.map(Rc::new);
                self.vobs.insert(at.area, v.clone());
                v
            }
        };
        let chain = self.chain(at.area, at.chain)?;
        let mut found = None;
        if let Some(vob) = vob {
            let mut part = chain.clone();
            part.cells.drain(..(at.cell as usize - 1).min(chain.cells.len()));
            if matches!(at.area, Area::Titles(_)) {
                // (a title has its buttons in its picture: those of the cell itself, and near its beginning)
                part.cells.truncate(1);
            }
            let most = if matches!(at.area, Area::Titles(_)) { 40 } else { 0 };
            found = read(dvdnav::buttons(self.files, &vob, &part, most))?.and_then(|n| n.1.highlight).map(Rc::new);
        }
        self.highlights.insert(at, found.clone());
        Ok(found)
    }

    /// The title (its number, its number in its set) a place in a set's chains belongs to.
    fn title_of(&self, at: At) -> Option<(u8, u8)> {
        let Area::Titles(set) = at.area else { return None };
        let list = &self.dvd.set(set)?.chapters;
        let own = self.state.system[5] as usize;
        let has = |k: usize| list.get(k.wrapping_sub(1)).is_some_and(|t| t.iter().any(|c| c.0 == at.chain));
        // (two titles may share a chain: the one that was asked for)
        let k = if has(own) { own } else { (1..=list.len()).find(|&k| has(k))? };
        let n = self.dvd.manager.titles.iter().position(|t| t.set == set && t.number as usize == k)?;
        Some((n as u8 + 1, k as u8))
    }

    fn chain(&self, area: Area, number: u16) -> Answer<&'a Chain> {
        let list = self.dvd.chains(area, self.language());
        match (number as usize).checked_sub(1).and_then(|k| list.get(k)) {
            Some(c) => Ok(&c.chain),
            None => nowhere(format!("program chain {number} of {area:?}")),
        }
    }

    fn language(&self) -> &'static str {
        "en"
    }

    // -- the keys ------------------------------------------------------------------------------------------------------

    fn pressed(&mut self, key: Key) -> Answer<()> {
        let Some(at) = self.state.at else { return Ok(()) };
        let chain = self.chain(at.area, at.chain)?;
        // the keys a chain forbids, by the numbers of the user operations
        let operation = match key {
            Key::Return => 4,
            Key::Previous => 6,
            Key::Next => 7,
            Key::TitleMenu => 10,
            Key::Menu => 11,
            Key::Angle => 22,
            Key::Up | Key::Down | Key::Left | Key::Right | Key::Enter | Key::Number(_) => 17,
            Key::End => 31,
        };
        if key != Key::End && (chain.prohibited | self.forbidden_here(at)?) >> operation & 1 == 1 {
            return Ok(());
        }
        match key {
            Key::TitleMenu | Key::Menu => {
                let (area, kind) = if key == Key::Menu { (Area::SetMenu(self.state.set), 3) } else { (Area::ManagerMenu, 2) };
                // (a menu that is not on the disc: the key does nothing)
                let Some(n) = self.menu(area, kind) else { return Ok(()) };
                self.remember(at, 0);
                self.run(Step::Enter(area, n, 1))
            }
            Key::Return => match chain.go_up {
                0 => Ok(()),
                n => self.run(Step::Enter(at.area, n, 1)),
            },
            Key::Next | Key::Previous => {
                let program = chain.program_of(at.cell as usize);
                let to = if key == Key::Next { program + 1 } else { program.max(2) - 1 };
                match chain.programs.get(to - 1) {
                    Some(&c) => self.run(Step::Cell(at.area, at.chain, c as usize)),
                    None => self.run(Step::Tail(at.area, at.chain)),
                }
            }
            Key::Angle => {
                let Some((first, there)) = angles(chain, at.cell as usize) else { return Ok(()) };
                let to = at.cell as usize - first + 1;
                self.state.system[3] = if to >= there { 1 } else { to as u16 + 1 };
                self.run(Step::Cell(at.area, at.chain, first))
            }
            Key::End => self.play_out(at, chain),
            _ => self.button_key(at, key),
        }
    }

    fn forbidden_here(&mut self, at: At) -> Answer<u32> {
        let chain = self.chain(at.area, at.chain)?;
        let _ = self.highlight(at)?;
        let (Some(Some(vob)), Some(cell)) = (self.vobs.get(&at.area), chain.cells.get(at.cell as usize - 1)) else { return Ok(0) };
        Ok(read(vob.nav(self.files, cell.first))?.prohibited)
    }

    fn button_key(&mut self, at: At, key: Key) -> Answer<()> {
        let Some(h) = self.highlight(at)? else { return Ok(()) };
        let count = h.buttons.len();
        let lit = (self.state.system[8] as usize >> 10).clamp(1, count);
        let b = &h.buttons[lit - 1];
        let to = match key {
            Key::Up => b.up,
            Key::Down => b.down,
            Key::Left => b.left_to,
            Key::Right => b.right_to,
            Key::Number(n) => {
                let k = n.wrapping_sub(h.offset) as usize;
                if n <= h.offset || k > count || k > h.by_number as usize {
                    return Ok(());
                }
                return self.push(at, &h, k);
            }
            _ => return self.push(at, &h, lit),
        } as usize;
        if to == 0 || to == lit {
            return Ok(());
        }
        let Some(next) = h.buttons.get(to - 1) else {
            return nowhere(format!("an arrow key of button {lit} leads to button {to} of {count}"));
        };
        self.state.system[8] = (to as u16) << 10;
        if next.auto { self.push(at, &h, to) } else { Ok(()) }
    }

    fn push(&mut self, at: At, h: &Highlight, button: usize) -> Answer<()> {
        self.state.system[8] = (button as u16) << 10;
        match self.commands(&[h.buttons[button - 1].command])? {
            Some(go) => {
                let step = self.resolve(go, at)?;
                self.run(step)
            }
            None => Ok(()),
        }
    }

    /// what is shown plays on until something else comes
    fn play_out(&mut self, at: At, chain: &Chain) -> Answer<()> {
        let is_menu = !matches!(at.area, Area::Titles(_));
        if let Some(h) = self.highlight(at)?.filter(|h| is_menu && h.press > 0 && h.end != u32::MAX) {
            return match h.press as usize {
                k if k <= h.buttons.len() => self.push(at, &h, k),
                k => nowhere(format!("the button pressed at the end is {k} of {}", h.buttons.len())),
            };
        }
        let mut cell = at.cell as usize;
        while let Some(c) = chain.cells.get(cell - 1) {
            if c.still == 255 {
                self.rest(At { cell: cell as u8, ..at }, chain)?;
                return Ok(());
            }
            if c.command > 0 {
                let Some(line) = chain.cell_commands.get(c.command as usize - 1) else {
                    return nowhere(format!("cell command {} of {}", c.command, chain.cell_commands.len()));
                };
                if let Some(go) = self.commands(&[*line])? {
                    let step = self.resolve(go, At { cell: cell as u8, ..at })?;
                    return self.run(step);
                }
            }
            cell = after(chain, cell);
        }
        if chain.still == 255 {
            return Ok(());
        }
        self.run(Step::Tail(at.area, at.chain))
    }

    // -- the program chains --------------------------------------------------------------------------------------------

    fn menu(&self, area: Area, kind: u8) -> Option<u16> {
        self.dvd.chains(area, self.language()).iter().position(|c| c.entry && c.number == kind).map(|k| k as u16 + 1)
    }

    /// a title is left for a menu: where Resume comes back to
    fn remember(&mut self, at: At, cell: u8) {
        if matches!(at.area, Area::Titles(_)) {
            let s = &self.state.system;
            let at = At { cell: if cell > 0 { cell } else { at.cell }, ..at };
            self.state.resume = Some(Resume { at, system: [s[4], s[5], s[6], s[7], s[8]] });
        }
    }

    /// the player comes to rest in a cell
    fn rest(&mut self, at: At, chain: &Chain) -> Answer<()> {
        self.state.at = Some(at);
        if let Area::Titles(n) | Area::SetMenu(n) = at.area {
            self.state.set = n;
        }
        if matches!(at.area, Area::Titles(_)) {
            let program = chain.program_of(at.cell as usize) as u16;
            self.state.system[6] = at.chain;
            self.state.system[7] = program;
            if let Some((number, own)) = self.title_of(at) {
                (self.state.system[4], self.state.system[5]) = (number as u16, own as u16);
                let Area::Titles(set) = at.area else { return Ok(()) };
                let chapters = &self.dvd.set(set).map_or(&[][..], |s| &s.chapters)[own as usize - 1];
                // (a chapter is a program of this title, not always its number)
                if let Some(k) = chapters.iter().rposition(|c| c.0 == at.chain && c.1 <= program) {
                    self.state.system[7] = k as u16 + 1;
                }
            }
        }
        if let Some(h) = self.highlight(at)? {
            let lit = self.state.system[8] >> 10;
            if h.choose > 0 && h.choose as usize <= h.buttons.len() {
                self.state.system[8] = (h.choose as u16) << 10;
            } else if lit == 0 || lit as usize > h.buttons.len() {
                self.state.system[8] = 1 << 10;
            }
        }
        Ok(())
    }

    fn run(&mut self, mut step: Step) -> Answer<()> {
        loop {
            // (a chain without a command that leads to the next one must end too)
            self.left = self.left.checked_sub(1).ok_or(Dead::NoEnd)?;
            step = match step {
                Step::Stop => {
                    self.state.at = None;
                    return Ok(());
                }
                Step::FirstPlay => {
                    let Some(c) = &self.dvd.manager.first_play else { return nowhere("the first play chain".into()) };
                    let here = At { area: Area::ManagerMenu, chain: 0, cell: 0 };
                    match self.commands(&c.pre)? {
                        Some(go) => self.resolve(go, here)?,
                        None => match self.commands(&c.post)? {
                            Some(go) => self.resolve(go, here)?,
                            None => return Err(Dead::NotKnown("the first play chain leads nowhere".into())),
                        },
                    }
                }
                Step::Enter(area, n, cell) => {
                    let c = self.chain(area, n)?;
                    if c.playback != 0 {
                        return Err(Dead::NotKnown(format!("program chain {n} of {area:?} plays its programs at random")));
                    }
                    match self.commands(&c.pre)? {
                        Some(go) => self.resolve(go, At { area, chain: n, cell: 1 })?,
                        None if c.cells.is_empty() => Step::Tail(area, n),
                        None => Step::Cell(area, n, cell),
                    }
                }
                Step::Cell(area, n, cell) => {
                    let c = self.chain(area, n)?;
                    let cell = self.angled(c, cell);
                    if cell == 0 || cell > c.cells.len() {
                        return nowhere(format!("cell {cell} of program chain {n} of {area:?}"));
                    }
                    return self.rest(At { area, chain: n, cell: cell as u8 }, c);
                }
                Step::Tail(area, n) => {
                    let c = self.chain(area, n)?;
                    match self.commands(&c.post)? {
                        Some(go) => self.resolve(go, At { area, chain: n, cell: c.cells.len().max(1) as u8 })?,
                        None if c.next > 0 => Step::Enter(area, c.next, 1),
                        None => Step::Stop,
                    }
                }
            };
        }
    }

    /// in a block of angles the cell of the chosen one, else the cell itself
    fn angled(&self, c: &Chain, cell: usize) -> usize {
        match angles(c, cell) {
            Some((first, there)) if first == cell => first + (self.state.system[3] as usize).clamp(1, there) - 1,
            _ => cell,
        }
    }

    fn resolve(&mut self, go: Go, at: At) -> Answer<Step> {
        let (area, n) = (at.area, at.chain);
        let c = if n == 0 { None } else { Some(self.chain(area, n)?) };
        let button = |s: &mut Self, b: u8| {
            if b > 0 {
                s.state.system[8] = (b as u16) << 10;
            }
        };
        let own_set = match area {
            Area::SetMenu(s) | Area::Titles(s) => s,
            Area::ManagerMenu => 0,
        };
        // the links go within a chain or an area: the first play chain has neither
        let inside = |what: &str| c.ok_or_else(|| Dead::NoSuchPlace(format!("{what}, asked for by the first play chain")));
        let program = |c: &Chain, k: usize| c.programs.get(k.wrapping_sub(1)).map(|&f| f as usize);
        Ok(match go {
            // (these two are for the list of commands itself)
            Go::Line(_) | Go::Break => return nowhere("a line of commands".into()),
            Go::Parental { .. } => return Err(Dead::NotKnown("the disc asks for a parental level".into())),
            Go::Stop => Step::Stop,
            Go::Title(k) => {
                let Some(t) = (k as usize).checked_sub(1).and_then(|k| self.dvd.manager.titles.get(k)) else {
                    return nowhere(format!("title {k}"));
                };
                (self.state.system[4], self.state.system[5]) = (k as u16, t.number as u16);
                self.chapter(t.set, t.number, 1)?
            }
            Go::SetTitle(k) => self.set_title(own_set, k, 1)?,
            Go::SetChapter { title, chapter } => self.set_title(own_set, title, chapter)?,
            Go::FirstPlay => Step::FirstPlay,
            Go::ManagerMenu(m) => self.to_menu(Area::ManagerMenu, m)?,
            Go::ManagerChain(k) => Step::Enter(Area::ManagerMenu, k, 1),
            Go::SetMenu { set, title, menu } => {
                let set = if set == 0 { own_set } else { set };
                if title > 0 {
                    self.state.system[5] = title as u16;
                }
                self.to_menu(Area::SetMenu(set), menu)?
            }
            Go::CallFirstPlay { cell } => {
                self.remember(at, cell);
                Step::FirstPlay
            }
            Go::CallManagerMenu { menu, cell } => {
                self.remember(at, cell);
                self.to_menu(Area::ManagerMenu, menu)?
            }
            Go::CallManagerChain { chain, cell } => {
                self.remember(at, cell);
                Step::Enter(Area::ManagerMenu, chain, 1)
            }
            Go::CallSetMenu { menu, cell } => {
                self.remember(at, cell);
                self.to_menu(Area::SetMenu(own_set), menu)?
            }
            Go::Resume { button: b } => {
                let Some(r) = self.state.resume else { return nowhere("a title to come back to".into()) };
                self.state.system[4..9].copy_from_slice(&r.system);
                button(self, b);
                Step::Cell(r.at.area, r.at.chain, r.at.cell as usize)
            }
            Go::Stay { button: b } => {
                inside("the same place")?;
                button(self, b);
                Step::Cell(area, n, at.cell as usize)
            }
            Go::ThisCell { button: b } => {
                inside("a cell")?;
                button(self, b);
                Step::Cell(area, n, at.cell as usize)
            }
            Go::NextCell { button: b } => {
                let c = inside("a cell")?;
                button(self, b);
                match after(c, at.cell as usize) {
                    k if k > c.cells.len() => Step::Tail(area, n),
                    k => Step::Cell(area, n, k),
                }
            }
            Go::PreviousCell { button: b } => {
                inside("a cell")?;
                button(self, b);
                Step::Cell(area, n, (at.cell as usize).max(2) - 1)
            }
            Go::ThisProgram { button: b } | Go::NextProgram { button: b } | Go::PreviousProgram { button: b } => {
                let c = inside("a program")?;
                button(self, b);
                let here = c.program_of(at.cell as usize);
                let to = match go {
                    Go::NextProgram { .. } => here + 1,
                    Go::PreviousProgram { .. } => here.max(2) - 1,
                    _ => here,
                };
                match program(c, to) {
                    Some(k) => Step::Cell(area, n, k),
                    None => Step::Tail(area, n),
                }
            }
            Go::ThisChain { button: b } => {
                inside("a chain")?;
                button(self, b);
                Step::Enter(area, n, 1)
            }
            Go::NextChain { button: b } | Go::PreviousChain { button: b } | Go::UpChain { button: b } => {
                let c = inside("a chain")?;
                button(self, b);
                let (to, what) = match go {
                    Go::NextChain { .. } => (c.next, "next"),
                    Go::PreviousChain { .. } => (c.previous, "previous"),
                    _ => (c.go_up, "upper"),
                };
                if to == 0 {
                    return nowhere(format!("the {what} chain of program chain {n} of {area:?}"));
                }
                Step::Enter(area, to, 1)
            }
            Go::ChainEnd { button: b } => {
                inside("a chain")?;
                button(self, b);
                Step::Tail(area, n)
            }
            Go::Chain(k) => {
                inside("a chain")?;
                Step::Enter(area, k, 1)
            }
            Go::Chapter { chapter, button: b } => {
                button(self, b);
                let Area::Titles(set) = area else { return nowhere("a chapter, asked for by a menu".into()) };
                // (a link inside the chain does not bring its first commands again: seen of libdvdnav, too. Whether one
                // to another chain of the title does was seen nowhere)
                match self.chapter(set, self.state.system[5] as u8, chapter)? {
                    Step::Enter(area, to, cell) if to == n || self.chain(area, to)?.pre.is_empty() => Step::Cell(area, to, cell),
                    Step::Enter(_, to, _) if to != n && chapter > 1 => {
                        return Err(Dead::NotKnown(format!("a link to a chapter in another program chain, {to}, with commands before it")));
                    }
                    step => step,
                }
            }
            Go::Program { program: k, button: b } => {
                let c = inside("a program")?;
                button(self, b);
                match program(c, k as usize) {
                    Some(k) => Step::Cell(area, n, k),
                    None => return nowhere(format!("program {k} of program chain {n} of {area:?}")),
                }
            }
            Go::Cell { cell, button: b } => {
                inside("a cell")?;
                button(self, b);
                Step::Cell(area, n, cell as usize)
            }
        })
    }

    fn to_menu(&self, area: Area, kind: u8) -> Answer<Step> {
        match self.menu(area, kind) {
            Some(n) => Ok(Step::Enter(area, n, 1)),
            None => nowhere(format!("menu {kind} of {area:?}")),
        }
    }

    fn set_title(&mut self, set: u8, title: u8, chapter: u16) -> Answer<Step> {
        self.state.system[5] = title as u16;
        if let Some(k) = self.dvd.manager.titles.iter().position(|t| t.set == set && t.number == title) {
            self.state.system[4] = k as u16 + 1;
        }
        self.chapter(set, title, chapter)
    }

    /// a chapter of a set's title. The chain's first commands come before it too, whichever chapter it is (seen of
    /// libdvdnav; Resume, Next and Previous do not bring them again)
    fn chapter(&self, set: u8, title: u8, chapter: u16) -> Answer<Step> {
        let area = Area::Titles(set);
        let there = self.dvd.set(set).and_then(|s| s.chapters.get((title as usize).wrapping_sub(1)));
        let Some(&(chain, program)) = there.and_then(|t| t.get((chapter as usize).wrapping_sub(1))) else {
            return nowhere(format!("chapter {chapter} of title {title} of title set {set}"));
        };
        match self.chain(area, chain)?.programs.get((program as usize).wrapping_sub(1)) {
            Some(&cell) => Ok(Step::Enter(area, chain, cell as usize)),
            // (a chain without pictures: its commands alone)
            None if program == 1 => Ok(Step::Enter(area, chain, 1)),
            None => nowhere(format!("program {program} of program chain {chain} of title set {set}")),
        }
    }

    // -- the commands --------------------------------------------------------------------------------------------------

    /// a list of commands: the first that leads away, None when they are done
    fn commands(&mut self, list: &[[u8; 8]]) -> Answer<Option<Go>> {
        let mut k = 0;
        while let Some(raw) = list.get(k) {
            self.left = self.left.checked_sub(1).ok_or(Dead::NoEnd)?;
            let Some(c) = decode(raw) else {
                let hex: String = raw.iter().map(|b| format!("{b:02x}")).collect();
                return Err(Dead::NotKnown(format!("command {hex}")));
            };
            k += 1;
            match self.command(&c)? {
                Some(Go::Break) => return Ok(None),
                Some(Go::Line(n)) => match n as usize {
                    n if n >= 1 && n <= list.len() => k = n - 1,
                    n => return nowhere(format!("command line {n} of {}", list.len())),
                },
                None => {}
                go => return Ok(go),
            }
        }
        Ok(None)
    }

    fn command(&mut self, c: &Command) -> Answer<Option<Go>> {
        let holds = c.condition.is_none_or(|q| self.holds(q));
        if let Some(set) = c.set.filter(|_| holds || c.when == When::Go) {
            self.set(set)?;
        }
        Ok(c.go.filter(|_| holds || c.when == When::Set))
    }

    fn value(&self, v: Value) -> u16 {
        match v {
            Value::Number(n) => n,
            Value::Register(Register::General(r)) => self.state.general[r as usize & 15],
            Value::Register(Register::System(r)) => self.state.system.get(r as usize).copied().unwrap_or(0),
        }
    }

    fn holds(&self, q: Condition) -> bool {
        let (a, b) = (self.value(Value::Register(q.a)), self.value(q.b));
        match q.test {
            Test::Bits => a & b != 0,
            Test::Equal => a == b,
            Test::NotEqual => a != b,
            Test::AtLeast => a >= b,
            Test::MoreThan => a > b,
            Test::AtMost => a <= b,
            Test::LessThan => a < b,
        }
    }

    fn set(&mut self, set: Set) -> Answer<()> {
        match set {
            Set::Register { sum, to, from } => {
                let v = self.value(from);
                let had = self.state.general[to as usize & 15];
                let now = match sum {
                    Sum::Move => v,
                    Sum::Swap => {
                        let Value::Register(Register::General(r)) = from else {
                            return Err(Dead::NotKnown("two values are swapped of which one cannot be set".into()));
                        };
                        self.state.general[r as usize & 15] = had;
                        v
                    }
                    Sum::Add => had.saturating_add(v),
                    Sum::Subtract => had.saturating_sub(v),
                    Sum::Multiply => had.saturating_mul(v),
                    Sum::Divide => had.checked_div(v).unwrap_or(u16::MAX),
                    Sum::Remainder => had.checked_rem(v).unwrap_or(u16::MAX),
                    Sum::Random => {
                        self.drawn_from = self.drawn_from.max(v);
                        self.draw.unwrap_or(1).clamp(1, v.max(1))
                    }
                    Sum::And => had & v,
                    Sum::Or => had | v,
                    Sum::Xor => had ^ v,
                };
                self.state.general[to as usize & 15] = now;
            }
            Set::Streams { audio, subtitle, angle } => {
                for (r, v) in [(1, audio), (2, subtitle), (3, angle)] {
                    if let Some(v) = v {
                        self.state.system[r] = self.value(v);
                    }
                }
            }
            Set::Timer { seconds, chain } => (self.state.system[9], self.state.system[10]) = (self.value(seconds), chain),
            // (time does not pass here: a register that counts keeps what it was given)
            Set::Counter { to, from, .. } => self.state.general[to as usize & 15] = self.value(from),
            Set::Karaoke(v) => self.state.system[11] = self.value(v),
            Set::Button(v) => self.state.system[8] = self.value(v),
        }
        Ok(())
    }
}

/// the block of angles a cell is in: its first cell, and how many
fn angles(c: &Chain, cell: usize) -> Option<(usize, usize)> {
    let of = |k: usize| k.checked_sub(1).and_then(|k| c.cells.get(k)).filter(|c| c.block_type == 1).map_or(0, |c| c.block_mode);
    let first = (1..=cell).rev().take_while(|&k| of(k) > 0).find(|&k| of(k) == 1)?;
    let more = (first + 1..=c.cells.len()).take_while(|&k| of(k) >= 2).count();
    (first + more >= cell).then_some((first, more + 1))
}

/// the cell after one, past the other angles of its block
fn after(c: &Chain, cell: usize) -> usize {
    angles(c, cell).map_or(cell + 1, |(first, there)| first + there)
}

/// A key by its name, as the tests and the command line write it: "up", "enter", "7", "end".
pub fn key(name: &str) -> Option<Key> {
    Some(match name {
        "up" => Key::Up,
        "down" => Key::Down,
        "left" => Key::Left,
        "right" => Key::Right,
        "enter" => Key::Enter,
        "return" => Key::Return,
        "menu" => Key::Menu,
        "title" => Key::TitleMenu,
        "next" => Key::Next,
        "prev" => Key::Previous,
        "angle" => Key::Angle,
        "end" => Key::End,
        n => Key::Number(n.parse().ok()?),
    })
}

#[cfg(test)]
mod tests {
    use super::super::dvdnav::{Cell, ListedChain, Manager, MenuLanguage, PlayTime, Streams, Title, TitleSet, VideoAttr};
    use super::*;

    const TIME: PlayTime = PlayTime { hours: 0, minutes: 0, seconds: 1, frames: 0, rate: 25 };

    fn cell(block_mode: u8) -> Cell {
        Cell {
            block_mode, block_type: (block_mode > 0) as u8, seamless: false, interleaved: false, new_clock: false, seamless_angle: false,
            vobu_still: false, no_trick_play: false, still: 0, command: 0, time: TIME, first: 0, first_unit_end: 0, last_vobu: 0, last: 0,
            vob_id: 1, cell_id: 1,
        }
    }

    fn chain(pre: &[[u8; 8]], post: &[[u8; 8]], cells: &[u8]) -> Chain {
        Chain {
            time: TIME, prohibited: 0, audio: [None; 8], subtitles: vec![], next: 0, previous: 0, go_up: 0, still: 0, playback: 0,
            palette: [[0; 4]; 16], pre: pre.to_vec(), post: post.to_vec(), cell_commands: vec![], programs: vec![1],
            cells: cells.iter().map(|&m| cell(m)).collect(),
        }
    }

    /// title 1 is the chain; the disc begins with it
    fn disc(c: Chain, menu: Option<Chain>) -> Dvd {
        let video = VideoAttr { mpeg2: true, pal: true, wide: true, pan_scan: false, letterbox: true, width: 720, height: 576, raw: [0; 2] };
        let streams = Streams { video, audio: vec![], subtitles: vec![] };
        let listed = |chain, number| ListedChain { entry: true, number, block_mode: 0, block_type: 0, parental: 0, chain };
        let first = chain(&[[0x30, 2, 0, 0, 0, 1, 0, 0]], &[], &[]);
        Dvd {
            folder: "VIDEO_TS".into(),
            manager: Manager {
                version: 0x11, regions: 0, sets: 1, provider: String::new(), last_sector: 0, last_ifo_sector: 0, menu_vob: 0,
                first_play: Some(first), menus: vec![], menu_streams: streams.clone(),
                titles: vec![Title { kind: 0, angles: 1, chapters: 1, parental: 0, set: 1, number: 1, first_sector: 0 }],
            },
            sets: vec![TitleSet {
                number: 1, version: 0x11, last_sector: 0, last_ifo_sector: 0, menu_vob: 0, title_vob: 0, menu_streams: streams.clone(), streams,
                chapters: vec![vec![(1, 1)]], chains: vec![listed(c, 1)], cells: vec![], vobus: vec![], menu_vobus: vec![],
                menus: menu.map(|c| MenuLanguage { lang: "en".into(), exist: 0x80, chains: vec![listed(c, 3)] }).into_iter().collect(),
            }],
            notes: vec![],
        }
    }

    fn first(d: &Dvd) -> Answer<Seen> {
        Player::new(&Files::from_memory(vec![]), d).start()
    }

    #[test]
    fn what_has_no_answer_is_said() {
        let title = Place::Title { number: 1, chapter: 1 };
        assert_eq!(first(&disc(chain(&[], &[], &[0]), None)).unwrap().place, title);
        // line 1 again and again; a chain that is its own next one; two titles that jump to each other
        assert_eq!(first(&disc(chain(&[[0, 1, 0, 0, 0, 0, 0, 1]], &[], &[0]), None)), Err(Dead::NoEnd));
        assert_eq!(first(&disc(Chain { next: 1, ..chain(&[], &[], &[]) }, None)), Err(Dead::NoEnd));
        assert_eq!(first(&disc(chain(&[[0x30, 2, 0, 0, 0, 1, 0, 0]], &[], &[0]), None)), Err(Dead::NoEnd));
        assert!(matches!(first(&disc(chain(&[[0x30, 2, 0, 0, 0, 2, 0, 0]], &[], &[0]), None)), Err(Dead::NoSuchPlace(_))));
        assert!(matches!(first(&disc(chain(&[[0, 1, 0, 0, 0, 0, 0, 9]], &[], &[0]), None)), Err(Dead::NoSuchPlace(_))));
        assert!(matches!(first(&disc(chain(&[[0xFF; 8]], &[], &[0]), None)), Err(Dead::NotKnown(_))));
        assert!(matches!(first(&disc(Chain { playback: 3, ..chain(&[], &[], &[0]) }, None)), Err(Dead::NotKnown(_))));
        // nothing after the title: the player stops
        let (files, d) = (Files::from_memory(vec![]), disc(chain(&[], &[], &[0]), None));
        let mut p = Player::new(&files, &d);
        p.start().unwrap();
        assert_eq!(p.press(Key::End).unwrap().place, Place::Stopped);
    }

    #[test]
    fn a_key_that_fails_or_is_forbidden_changes_nothing() {
        let files = Files::from_memory(vec![]);
        // register 0 counts the titles started, then a command that is not known
        let menu = chain(&[], &[], &[0]);
        let d = disc(chain(&[[0x73, 0, 0, 0, 0, 1, 0, 0]], &[[0x73, 0, 0, 0, 0, 1, 0, 0], [0xFF; 8]], &[0]), Some(menu.clone()));
        let mut p = Player::new(&files, &d);
        p.start().unwrap();
        let before = p.state.clone();
        assert!(matches!(p.press(Key::End), Err(Dead::NotKnown(_))));
        assert_eq!(p.state, before);
        assert_eq!(p.press(Key::Menu).unwrap().place, Place::Menu { titleset: 1, chain: 1 });
        // Menu is user operation 11
        let d = disc(Chain { prohibited: 1 << 11, ..chain(&[], &[], &[0]) }, Some(menu));
        let mut p = Player::new(&files, &d);
        p.start().unwrap();
        assert_eq!(p.press(Key::Menu).unwrap().place, Place::Title { number: 1, chapter: 1 });
    }

    #[test]
    fn a_still_is_held_and_a_drawn_number_can_be_chosen() {
        let files = Files::from_memory(vec![]);
        let mut held = chain(&[[0x78, 0, 0, 0, 0, 9, 0, 0]], &[], &[0]);
        held.cells[0].still = 255;
        let d = disc(held, None);
        let mut p = Player::new(&files, &d);
        p.draw = Some(7);
        let seen = p.start().unwrap();
        assert_eq!((p.state.general[0], p.drawn_from), (7, 9));
        assert_eq!(p.press(Key::End).unwrap(), seen);
    }

    #[test]
    fn angles_are_one_block() {
        let c = chain(&[], &[], &[0, 1, 2, 3, 0, 1, 3]);
        assert_eq!([1, 2, 3, 4, 5, 6, 7].map(|k| angles(&c, k)),
                   [None, Some((2, 3)), Some((2, 3)), Some((2, 3)), None, Some((6, 2)), Some((6, 2))]);
        assert_eq!([1, 2, 3, 4, 5, 6, 7].map(|k| after(&c, k)), [2, 5, 5, 5, 6, 8, 8]);
        // a block without its beginning is none
        assert_eq!(angles(&chain(&[], &[], &[2, 3]), 2), None);
    }
}
