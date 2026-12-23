//! A disc's menus read back (2.0, DECISIONS §497): the menus its buttons and the remote's keys lead to, their pictures or
//! films, and what each button does, found by pressing it on the player on paper (`tried`), never by comparing commands.

use std::collections::BTreeMap;

use crate::errors::Result;
use crate::json::{self, Json};
use crate::pypath::{join, relpath};
use crate::reopen::{obj, s, said, Disc};
use crate::tools::{RunOpts, Tools};
use crate::tried::bdnav::{self, Bluray};
use crate::tried::dvdnav::{self, Area, Dvd};
use crate::tried::dvdplay::Dead;
use crate::tried::files::Kind;
use crate::tried::{bdplay, dvdplay};
use crate::work::Cx;

/// The most a disc's menus are followed: more is a disc that makes its menus by the hundred.
const MOST_MENUS: usize = 200;

/// Where a key leads.
#[derive(Clone, Debug, PartialEq)]
enum Went {
    /// a menu, by its playlist or its title set and chain, and the button that is lit
    Menu(u64, u16),
    /// a title as this program numbers the disc's, and its chapter from 1
    Title(i64, i64),
    Stopped,
    Dead(String),
}

/// A colour with its opacity.
type Rgba = [u8; 4];

/// A picture of a button and where it is, in the disc's pixels.
struct Drawn {
    w: i64,
    h: i64,
    rgba: Vec<u8>,
}

struct Button {
    id: u16,
    at: (i64, i64, i64, i64),
    normal: Option<Drawn>,
    chosen: Option<Drawn>,
    pressed: Option<Rgba>,
    ways: [u16; 4],
    auto: bool,
}

/// A menu as it is on the disc, its film written to a file.
struct Seen {
    frame: (i64, i64),
    buttons: Vec<Button>,
    first: Option<u16>,
    pages: usize,
}

/// A player and its disc, the two kinds alike.
trait Machine {
    type State: Clone;
    fn state(&self) -> Self::State;
    fn put(&mut self, s: &Self::State);
    fn start(&mut self) -> Went;
    /// the remote's menu keys
    fn keys(&self) -> usize;
    fn key(&mut self, k: usize) -> Went;
    fn buttons(&mut self) -> Vec<u16>;
    fn press(&mut self, id: u16) -> Went;
    /// a sound and a subtitle track no disc has are set: a button that sets one shows
    fn mark(&mut self);
    /// what is set since: the sound track, the subtitle track (0 off), both from 1
    fn chosen(&self) -> (Option<i64>, Option<i64>);
    fn resumes(&self, id: u16) -> bool;
    /// what plays runs to its end
    fn end(&mut self) -> Went;
    /// the menu that is there, its film copied to the file `to` (its end is added): what it shows, and the file
    fn seen(&mut self, disc: &Disc, to: &str) -> Result<(Seen, String)>;
}

fn dead(d: Dead) -> Went {
    Went::Dead(match d {
        Dead::NoEnd => "commands without end".into(),
        Dead::NoSuchPlace(x) | Dead::NotKnown(x) | Dead::Damaged(x) => x,
    })
}

// -- a Blu-ray -----------------------------------------------------------------------------------------------------------------

struct Bd<'a> {
    disc: &'a Bluray,
    p: bdplay::Player<'a>,
    /// the playlists of the titles, in their order
    titles: Vec<u32>,
}

impl Bd<'_> {
    fn went(&self, r: std::result::Result<bdplay::Seen, Dead>) -> Went {
        let seen = match r { Ok(x) => x, Err(e) => return dead(e) };
        let Some(at) = seen.playing else { return Went::Stopped };
        if self.p.menu().is_some_and(|m| !m.popup) {
            return Went::Menu(at.playlist as u64, seen.lit.unwrap_or(0xFFFF));
        }
        match self.titles.iter().position(|n| *n == at.playlist) {
            Some(k) => Went::Title(k as i64 + 1, self.p.chapter().map_or(1, |c| c as i64 + 1)),
            None => Went::Dead(format!("{:05}.mpls", at.playlist)),
        }
    }

    fn page(&self) -> Vec<bdnav::MenuButton> {
        let Some(p) = self.p.menu().and_then(|m| m.pages.first()) else { return vec![] };
        p.groups.iter().filter_map(|g| g.buttons.iter().find(|b| b.id == g.first).or(g.buttons.first()).cloned()).collect()
    }
}

impl Machine for Bd<'_> {
    type State = bdplay::State;
    fn state(&self) -> bdplay::State { self.p.state.clone() }
    fn put(&mut self, s: &bdplay::State) { self.p.state = s.clone() }
    fn start(&mut self) -> Went { let r = self.p.start(); self.went(r) }
    fn keys(&self) -> usize { 1 }
    fn key(&mut self, _: usize) -> Went { let r = self.p.press(bdplay::Key::TopMenu); self.went(r) }
    fn buttons(&mut self) -> Vec<u16> { self.page().iter().map(|b| b.id).collect() }
    fn press(&mut self, id: u16) -> Went {
        self.p.choose(id);
        let r = self.p.press(bdplay::Key::Enter);
        self.went(r)
    }
    fn mark(&mut self) { (self.p.state.sound, self.p.state.subtitle) = (99, (99, true)) }
    fn chosen(&self) -> (Option<i64>, Option<i64>) {
        let s = &self.p.state;
        ((s.sound != 99).then_some(s.sound as i64), (s.subtitle != (99, true)).then_some(if s.subtitle.1 { s.subtitle.0 as i64 } else { 0 }))
    }
    fn resumes(&self, id: u16) -> bool {
        let is = |c: &[[u8; 12]]| c.iter().any(|c| bdnav::decode(c) == Some(bdnav::Op::Resume));
        self.page().iter().find(|b| b.id == id).is_some_and(|b| is(&b.commands) || b.commands.iter().any(|c| match bdnav::decode(c) {
            Some(bdnav::Op::JumpObject(bdnav::Operand::Number(n))) => self.disc.objects.get(n as usize).is_some_and(|o| is(&o.commands)),
            _ => false,
        }))
    }
    fn end(&mut self) -> Went { let r = self.p.press(bdplay::Key::End); self.went(r) }
    fn seen(&mut self, disc: &Disc, to: &str) -> Result<(Seen, String)> {
        let at = self.p.state.playing.map(|p| (p.playlist, p.item)).unwrap_or((0, 0));
        let list = self.p.list(at.0);
        let clip = list.and_then(|l| l.items.get(at.1)).map(|i| i.clip().to_string()).unwrap_or_default();
        let to = format!("{to}.m2ts");
        match bdnav::stream_file(&disc.files, &disc.folder, &clip)? {
            Some(from) => super::titles::copy(disc, &from, &to, &mut |_| crate::tools::check_cancelled())?,
            None => return super::refuse("disc_no_file", format!("{clip}.m2ts is not on the disc"), vec![("file", Json::Str(format!("{clip}.m2ts")))]),
        }
        let (Some(m), page) = (self.p.menu(), self.page()) else { return crate::errors::raise("OncemoreError", "no menu") };
        let palette = m.pages.first().map_or(0, |p| p.palette);
        let drawn = |l: &bdnav::Look| {
            let id = l.pictures?.0;
            let p = m.pictures.iter().find(|p| p.id == id)?;
            let rgba = m.rgba(id, palette)?;
            rgba.chunks_exact(4).any(|c| c[3] > 0).then_some(Drawn { w: p.width as i64, h: p.height as i64, rgba })
        };
        let buttons = page.iter().map(|b| {
            let (w, h) = m.size_of(b).map_or((40, 20), |x| (x.0 as i64, x.1 as i64));
            Button {
                id: b.id, at: (b.x as i64, b.y as i64, w, h), normal: drawn(&b.normal), chosen: drawn(&b.chosen),
                pressed: drawn(&b.pressed).and_then(|d| most(&d.rgba)), ways: [b.up, b.down, b.left, b.right], auto: b.auto,
            }
        }).collect();
        let first = m.pages.first().map(|p| p.choose).filter(|c| *c != 0xFFFF);
        Ok((Seen { frame: (m.width as i64, m.height as i64), buttons, first, pages: m.pages.len() }, to))
    }
}

// -- a DVD ---------------------------------------------------------------------------------------------------------------------

struct Dv<'a> {
    disc: &'a Disc,
    dvd: &'a Dvd,
    p: dvdplay::Player<'a>,
}

const DVD_KEYS: [dvdplay::Key; 2] = [dvdplay::Key::TitleMenu, dvdplay::Key::Menu];

impl Dv<'_> {
    fn went(&mut self, r: std::result::Result<dvdplay::Seen, Dead>) -> Went {
        let seen = match r { Ok(x) => x, Err(e) => return dead(e) };
        match seen.place {
            dvdplay::Place::Stopped => Went::Stopped,
            dvdplay::Place::Title { number, chapter } if number > 0 => Went::Title(number as i64, (chapter as i64).max(1)),
            dvdplay::Place::Title { .. } => Went::Dead("a film that is no title".into()),
            dvdplay::Place::Menu { titleset, chain } => match seen.lit {
                Some(b) => Went::Menu((titleset as u64) << 16 | chain as u64, b as u16),
                None => Went::Dead(format!("a menu without buttons (title set {titleset}, chain {chain})")),
            },
        }
    }
}

impl Machine for Dv<'_> {
    type State = dvdplay::State;
    fn state(&self) -> dvdplay::State { self.p.state.clone() }
    fn put(&mut self, s: &dvdplay::State) { self.p.state = s.clone() }
    fn start(&mut self) -> Went { let r = self.p.start(); self.went(r) }
    fn keys(&self) -> usize { DVD_KEYS.len() }
    fn key(&mut self, k: usize) -> Went { let r = self.p.press(DVD_KEYS[k]); self.went(r) }
    fn buttons(&mut self) -> Vec<u16> {
        let Some(at) = self.p.state.at else { return vec![] };
        self.p.highlight(at).ok().flatten().map_or(vec![], |h| (1..=h.buttons.len() as u16).collect())
    }
    fn press(&mut self, id: u16) -> Went {
        self.p.choose(id as u8);
        let r = self.p.press(dvdplay::Key::Enter);
        self.went(r)
    }
    fn mark(&mut self) { (self.p.state.system[1], self.p.state.system[2]) = (14, 0x40 | 30) }
    fn chosen(&self) -> (Option<i64>, Option<i64>) {
        let (a, b) = (self.p.state.system[1], self.p.state.system[2]);
        ((a < 8).then_some(a as i64 + 1), (b != 0x40 | 30).then_some(if b & 0x40 != 0 && b & 0x3F < 32 { (b & 0x3F) as i64 + 1 } else { 0 }))
    }
    fn resumes(&self, _: u16) -> bool { false }
    fn end(&mut self) -> Went {
        let r = self.p.press(dvdplay::Key::End);
        // (between a title and what follows it there may be a chain that shows nothing: it is passed)
        match self.went(r) {
            Went::Dead(x) if x.starts_with("a menu without") => { let r = self.p.press(dvdplay::Key::End); self.went(r) }
            x => x,
        }
    }
    fn seen(&mut self, disc: &Disc, to: &str) -> Result<(Seen, String)> {
        let Some(at) = self.p.state.at else { return crate::errors::raise("OncemoreError", "no menu") };
        let high = self.p.highlight(at).ok().flatten();
        let lang = "en";
        let chain = self.dvd.chains(at.area, lang).get(at.chain as usize - 1).map(|c| c.chain.clone());
        let (Some(high), Some(chain), Some(vob)) = (high, chain, dvdnav::vob(&self.disc.files, at.area)?) else {
            return crate::errors::raise("OncemoreError", "no menu");
        };
        let to = format!("{to}.vob");
        {
            use std::io::Write;
            let mut out = std::fs::File::create(&to).or_else(|e| crate::lpcmfix::os_error(e, &to))?;
            for c in &chain.cells {
                let mut now = c.first as u64;
                while now <= c.last as u64 {
                    crate::tools::check_cancelled()?;
                    let n = (c.last as u64 + 1 - now).min(512);
                    let d = vob.read(&disc.files, now, n as usize)?;
                    if d.chunks(2048).any(crate::tried::files::scrambled_pack) {
                        return crate::tried::files::protected();
                    }
                    out.write_all(&d).or_else(|e| crate::lpcmfix::os_error(e, &to))?;
                    now += n;
                }
            }
        }
        // the shape of the buttons is in the first picture subtitle of the menu's film
        let colours = chain.colours();
        let canvas = super::pictures::codes(&to)?;
        let shown = |set: u8, pressed: bool, code: u8| -> Rgba {
            let v = high.colours.get((set as usize).wrapping_sub(1)).map_or(0, |c| c[pressed as usize]);
            let c = colours[(v >> (16 + 4 * code as u32) & 15) as usize];
            [c[0], c[1], c[2], (v >> (4 * code as u32) & 15) as u8 * 17]
        };
        let buttons = high.buttons.iter().enumerate().map(|(k, b)| {
            let (x, y) = (b.left as i64, b.top as i64);
            let (w, h) = ((b.right as i64 - x + 1).max(1), (b.bottom as i64 - y + 1).max(1));
            let draw = |pressed: bool| {
                let c = canvas.as_ref()?;
                let mut rgba = vec![0; (w * h * 4) as usize];
                for (&(px, py), &code) in c {
                    if px >= x && py >= y && px < x + w && py < y + h {
                        let o = (((py - y) * w + px - x) * 4) as usize;
                        rgba[o..o + 4].copy_from_slice(&shown(b.colours, pressed, code));
                    }
                }
                rgba.chunks_exact(4).any(|c| c[3] > 0).then_some(Drawn { w, h, rgba })
            };
            Button {
                id: k as u16 + 1, at: (x, y, w, h), normal: None, chosen: draw(false), pressed: draw(true).and_then(|d| most(&d.rgba)),
                ways: [b.up, b.down, b.left_to, b.right_to].map(|n| n as u16), auto: b.auto,
            }
        }).collect();
        let pal = match at.area { Area::SetMenu(n) => self.dvd.set(n).map(|s| &s.menu_streams), _ => Some(&self.dvd.manager.menu_streams) }.is_some_and(|s| s.video.pal);
        let first = (high.choose > 0).then_some(high.choose as u16);
        Ok((Seen { frame: (720, if pal { 576 } else { 480 }), buttons, first, pages: 1 }, to))
    }
}

/// the colour most of a picture has
fn most(rgba: &[u8]) -> Option<Rgba> {
    let mut n: BTreeMap<Rgba, usize> = BTreeMap::new();
    for c in rgba.chunks_exact(4).filter(|c| c[3] > 0) {
        *n.entry([c[0], c[1], c[2], c[3]]).or_insert(0) += 1;
    }
    n.into_iter().max_by_key(|x| x.1).map(|x| x.0)
}

fn hex(c: Rgba) -> Json {
    Json::Str(if c[3] == 255 { format!("#{:02X}{:02X}{:02X}", c[0], c[1], c[2]) } else { format!("#{:02X}{:02X}{:02X}{:02X}", c[0], c[1], c[2], c[3]) })
}

// -- the way through the menus -------------------------------------------------------------------------------------------------

struct Pressed {
    menu: u64,
    button: u16,
    went: Went,
    resume: bool,
    sound: Option<i64>,
    subtitle: Option<i64>,
    /// a title: what comes after it when nothing is pressed
    then: Option<Went>,
}

struct Walk<S> {
    first: Went,
    /// the menus in the order they are met, each with the player as it was
    menus: Vec<(u64, S)>,
    pressed: Vec<Pressed>,
}

fn walk<M: Machine>(m: &mut M) -> Walk<M::State> {
    let first = m.start();
    let mut w = Walk { first: first.clone(), menus: vec![], pressed: vec![] };
    let mut titles: Vec<i64> = vec![];
    fn met<M: Machine>(m: &M, w: &mut Walk<M::State>, x: &Went) {
        if let Went::Menu(k, _) = x {
            if w.menus.len() < MOST_MENUS && !w.menus.iter().any(|y| y.0 == *k) {
                w.menus.push((*k, m.state()));
            }
        }
    }
    let keys = |m: &mut M, w: &mut Walk<M::State>| {
        let here = m.state();
        for k in 0..m.keys() {
            let x = m.key(k);
            met(m, w, &x);
            m.put(&here);
        }
    };
    met(m, &mut w, &first);
    if !matches!(first, Went::Dead(_)) {
        keys(m, &mut w);
    }
    let mut at = 0;
    while at < w.menus.len() {
        let (menu, state) = w.menus[at].clone();
        at += 1;
        m.put(&state);
        for button in m.buttons() {
            m.put(&state);
            let resume = m.resumes(button);
            let went = m.press(button);
            met(m, &mut w, &went);
            let mut then = None;
            if let Went::Title(n, _) = went {
                if !titles.contains(&n) {
                    titles.push(n);
                    keys(m, &mut w);
                }
                for _ in 0..1200 {
                    let x = m.end();
                    if !matches!(x, Went::Title(k, _) if k == n) {
                        met(m, &mut w, &x);
                        then = Some(x);
                        break;
                    }
                }
            }
            m.put(&state);
            m.mark();
            m.press(button);
            let (sound, subtitle) = m.chosen();
            w.pressed.push(Pressed { menu, button, went, resume, sound, subtitle, then });
        }
    }
    // (a disc whose every button to a title sets the same sound says nothing with it)
    let of: Vec<Option<i64>> = w.pressed.iter().filter(|p| matches!(p.went, Went::Title(..))).map(|p| p.sound).collect();
    if of.len() > 1 && of.windows(2).all(|x| x[0] == x[1]) {
        for p in w.pressed.iter_mut().filter(|p| matches!(p.went, Went::Title(..))) {
            p.sound = None;
        }
    }
    w
}

// -- into the project -----------------------------------------------------------------------------------------------------------

/// Whether a film moves, and whether it sounds: looked at small, once a second, two minutes of it.
fn alive(t: &mut Tools, about: &Json, file: &str) -> Result<(bool, bool, f64)> {
    let long = about.get("duration").map_or(0.0, Json::f);
    let ffmpeg = t.find("ffmpeg").unwrap_or_else(|| "ffmpeg".into());
    let part = format!("{file}.part");
    let mut read = |more: &[&str]| -> Result<Vec<u8>> {
        let mut cmd: Vec<String> = [ffmpeg.as_str(), "-v", "error", "-y", "-t", "120", "-i", file].map(String::from).to_vec();
        cmd.extend(more.iter().map(|x| x.to_string()));
        cmd.push(part.clone());
        crate::tools::run(t, &cmd, RunOpts::default())?;
        let d = std::fs::read(&part).unwrap_or_default();
        let _ = std::fs::remove_file(&part);
        Ok(d)
    };
    let d = read(&["-map", "0:v:0", "-vf", "fps=2,scale=64:36:flags=area,format=gray", "-f", "rawvideo"])?;
    let one = d.get(..64 * 36).unwrap_or(&[]).to_vec();
    let moves = d.chunks_exact(64 * 36).any(|f| f.iter().zip(&one).filter(|(a, b)| a.abs_diff(**b) > 6).count() > 4);
    let heard = about.get("audio").is_some_and(|a| a.as_arr().is_some_and(|a| !a.is_empty()));
    let sounds = heard && read(&["-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "s16le"])?.chunks_exact(2).any(|x| i16::from_le_bytes([x[0], x[1]]).unsigned_abs() > 16);
    Ok((moves, sounds, long))
}

/// A picture without the clear rows and columns around it, and how far its corner moved.
fn trimmed(d: &Drawn) -> (i64, i64, Drawn) {
    let seen = |x: i64, y: i64| d.rgba[((y * d.w + x) * 4 + 3) as usize] > 0;
    let (mut a, mut b, mut c, mut e) = (d.w, d.h, 0, 0);
    for y in 0..d.h {
        for x in (0..d.w).filter(|x| seen(*x, y)) {
            (a, b, c, e) = (a.min(x), b.min(y), c.max(x + 1), e.max(y + 1));
        }
    }
    let rgba = (b..e).flat_map(|y| d.rgba[((y * d.w + a) * 4) as usize..((y * d.w + c) * 4) as usize].iter().copied()).collect();
    (a, b, Drawn { w: c - a, h: e - b, rgba })
}

fn png(path: &str, d: &Drawn) -> Result<()> {
    crate::pyos::write(path, &crate::psd::png_bytes(d.w, d.h, &d.rgba)?)
}

/// The disc's menus as menus of `project`, whose titles `ids` (the disc's number, the project's id) came from it: what is
/// said of them. `all`: the numbers that only play the others one after another.
pub fn import(cx: &Cx, disc: &Disc, project: &mut Json, dir: &str, ids: &[(i64, String)], all: &[i64], written: &mut Vec<String>) -> Result<Json> {
    if disc.kind == Kind::Dvd {
        let dvd = dvdnav::read(&disc.files)?;
        let mut m = Dv { disc, dvd: &dvd, p: dvdplay::Player::new(&disc.files, &dvd) };
        return into(cx, disc, &mut m, project, dir, ids, all, written);
    }
    let d = bdnav::read(&disc.files, &disc.folder)?;
    let titles = super::titles::numbers(disc, &d);
    let mut m = Bd { disc: &d, p: bdplay::Player::new(&disc.files, &d)?, titles };
    let mut r = into(cx, disc, &mut m, project, dir, ids, all, written)?;
    let popup = d.playlists.iter().filter_map(|p| p.1.as_ref().ok()).filter(|l| super::titles::has_popup(disc, l)).count();
    if let (true, Json::Obj(o)) = (popup > 0, &mut r) {
        if let Some((_, Json::Arr(a))) = o.iter_mut().find(|(k, _)| k == "notes") {
            a.push(said("menu_popup", "the pop-up menus over the films were left out", vec![]));
        }
    }
    Ok(r)
}

#[allow(clippy::too_many_arguments)]
fn into<M: Machine>(cx: &Cx, disc: &Disc, m: &mut M, project: &mut Json, dir: &str, ids: &[(i64, String)], all: &[i64], written: &mut Vec<String>) -> Result<Json> {
    let w = walk(m);
    let mut notes = vec![];
    if w.menus.is_empty() {
        notes.push(match &w.first {
            Went::Dead(x) if x.contains("Java") => said("disc_java_menus", "the disc's menus are a program (BD-J): they cannot be read back", vec![]),
            Went::Dead(x) => said("menus_not_read", format!("the menus could not be followed: {x}"), vec![("what", s(x))]),
            _ => said("disc_no_menus", "the disc has no menus", vec![]),
        });
        return Ok(obj(vec![("menus", Json::Arr(vec![])), ("notes", Json::Arr(notes))]));
    }
    let taken: Vec<String> = project.get("menus").and_then(Json::as_arr).into_iter().flatten().filter_map(|x| x.get("id").and_then(Json::as_str).map(String::from)).collect();
    let mut names: BTreeMap<u64, String> = BTreeMap::new();
    let mut k = 0;
    for (key, _) in &w.menus {
        loop {
            k += 1;
            let id = format!("m{k}");
            if !taken.contains(&id) {
                names.insert(*key, id);
                break;
            }
        }
    }
    let title = |n: i64| ids.iter().find(|x| x.0 == n).map(|x| x.1.clone());
    // (after a title: the menu it goes back to; when another title follows from one button and a menu from another, the
    // first of the two plays them all)
    let back = |n: i64| w.pressed.iter().filter(|p| matches!(p.went, Went::Title(x, _) if x == n)).filter_map(|p| p.then.as_ref()).find(|x| matches!(x, Went::Menu(..) | Went::Stopped));
    let place = |x: &Went| match x {
        Went::Menu(k, _) => names.get(k).map(|n| format!("menu:{n}")),
        Went::Title(n, _) if all.contains(n) && !ids.iter().any(|x| x.0 == *n) => Some("playall".into()),
        Went::Title(n, c) => title(*n).map(|id| if *c > 1 { format!("chapter:{id}:{c}") } else { format!("title:{id}") }),
        Went::Stopped => Some("stop".into()),
        Went::Dead(_) => None,
    };
    let folder = join(&join(dir, "media"), &crate::discread::stem_of(&disc.label()));
    crate::pyos::makedirs(&folder, true)?;
    let grid = |o: &Json| if o.get("disc").and_then(|d| d.get("standard")).is_some_and(|x| x == &s("PAL")) { 576.0 } else { 480.0 };
    let high = grid(project);
    let (mut added, mut report) = (vec![], vec![]);
    for (key, state) in &w.menus {
        crate::tools::check_cancelled()?;
        let id = names[key].clone();
        m.put(state);
        let mut stem = join(&folder, &format!("menu-{id}"));
        let mut n = 1;
        while [".m2ts", ".vob", ".png"].iter().any(|e| crate::pyos::exists(&format!("{stem}{e}"))) {
            n += 1;
            stem = join(&folder, &format!("menu-{id}-b{n}"));
        }
        written.extend([".m2ts", ".vob", ".png"].map(|e| format!("{stem}{e}")));
        let (seen, film) = m.seen(disc, &stem)?;
        let about = cx.probe(&film)?;
        let (moves, sounds, long) = cx.tools(|t| alive(t, &about, &film))?;
        let mut e: Vec<(String, Json)> = vec![("id".into(), s(&id))];
        if moves {
            e.push(("background_video".into(), Json::Str(relpath(&film, dir))));
        } else {
            let picture = format!("{stem}.png");
            cx.tools(|t| {
                let ffmpeg = t.find("ffmpeg").unwrap_or_else(|| "ffmpeg".into());
                let cmd: Vec<String> = [ffmpeg.as_str(), "-v", "error", "-y", "-i", &film, "-map", "0:v:0", "-frames:v", "1", "-update", "1", &picture].map(String::from).to_vec();
                crate::tools::run(t, &cmd, RunOpts::default())
            })?;
            e.push(("background".into(), Json::Str(relpath(&picture, dir))));
            if sounds {
                e.push(("audio".into(), Json::Str(relpath(&film, dir))));
            }
        }
        if (moves || sounds) && long >= 1.0 {
            e.push(("duration".into(), Json::Float((long * 1000.0).round() / 1000.0)));
        }
        if !moves && !sounds {
            let _ = std::fs::remove_file(&film);
        }
        let (sx, sy) = (720.0 / seen.frame.0 as f64, high / seen.frame.1 as f64);
        let name = |n: u16| format!("b{n}");
        let there: Vec<u16> = seen.buttons.iter().map(|b| b.id).collect();
        let (mut buttons, mut stopped) = (vec![], vec![]);
        for b in &seen.buttons {
            let p = w.pressed.iter().find(|p| p.menu == *key && p.button == b.id);
            let mut why = None;
            let mut action = match p {
                Some(p) if p.resume => Some("resume".to_string()),
                Some(p) => match &p.went {
                    Went::Menu(k, lit) if k == key => match (p.sound, p.subtitle) {
                        (Some(n), _) => Some(format!("audio:{n}")),
                        (_, Some(0)) => Some("subtitle:off".into()),
                        (_, Some(n)) => Some(format!("subtitle:{n}")),
                        _ if *lit != b.id && there.contains(lit) => Some(format!("menu:{id}:{}", name(*lit))),
                        _ => None,
                    },
                    Went::Title(n, 1) if title(*n).is_some() && back(*n).is_some() && matches!(p.then, Some(Went::Title(..))) => Some("playall".into()),
                    x => {
                        if let (Went::Title(n, _), None) = (x, place(x)) { why = Some(*n); }
                        place(x)
                    }
                },
                None => None,
            };
            if action.is_none() {
                stopped.push(s(&name(b.id)));
                let params = |n: i64| vec![("menu", s(&id)), ("button", s(&name(b.id))), ("n", Json::Int(n))];
                notes.push(match why {
                    Some(n) => said("button_title_not_taken", format!("menu {id}, button {}: it goes to title {n}, which was not taken; it stops the disc now", name(b.id)), params(n)),
                    None => said("button_not_known", format!("menu {id}, button {}: what it does could not be found out; it stops the disc now", name(b.id)), params(0)),
                });
                action = Some("stop".into());
            }
            let (mut x, mut y, mut bw, bh) = b.at;
            // (a highlight begins at its first pixel, so that it is where it was in the next disc too)
            let cut = b.chosen.as_ref().filter(|_| b.normal.is_none()).map(trimmed);
            if let Some((dx, dy, d)) = &cut {
                (x, y, bw) = (x + dx, y + dy, d.w);
            }
            let at = |v: i64, by: f64, most: f64| Json::Int(((v as f64 * by).round()).clamp(0.0, most - 1.0) as i64);
            let mut o: Vec<(String, Json)> = vec![("id".into(), Json::Str(name(b.id))), ("x".into(), at(x, sx, 720.0)), ("y".into(), at(y, sy, high))];
            o.push(("action".into(), Json::Str(action.unwrap_or_default())));
            if let Some(d) = &b.normal {
                let to = format!("{stem}-{}-image.png", name(b.id));
                written.push(to.clone());
                png(&to, d)?;
                o.push(("image".into(), Json::Str(relpath(&to, dir))));
            }
            if let Some(d) = cut.as_ref().map(|c| &c.2).or(b.chosen.as_ref()) {
                let to = format!("{stem}-{}.png", name(b.id));
                written.push(to.clone());
                let top = d.rgba.chunks_exact(4).map(|c| c[3]).max().unwrap_or(255).max(1) as u32;
                let white = d.rgba.chunks_exact(4).flat_map(|c| [255, 255, 255, (c[3] as u32 * 255 / top) as u8]).collect();
                png(&to, &Drawn { w: d.w, h: d.h, rgba: white })?;
                o.push(("highlight_image".into(), Json::Str(relpath(&to, dir))));
            }
            if b.chosen.is_some() || b.normal.is_some() {
                o.push(("width".into(), Json::Int(((bw as f64 * sx).round() as i64).clamp(1, 720))));
            } else {
                o.push(("highlight".into(), s("drawn")));
                o.push(("highlight_area".into(), obj(vec![("x", at(x, sx, 720.0)), ("y", at(y, sy, high)), ("w", Json::Int(((bw as f64 * sx) as i64).max(4))),
                                                         ("h", Json::Int(((bh as f64 * sy) as i64).max(4))), ("filled", Json::Bool(false))])));
            }
            let ways: Vec<(&str, Json)> = ["up", "down", "left", "right"].into_iter().zip(b.ways).filter(|(_, n)| there.contains(n)).map(|(k, n)| (k, Json::Str(name(n)))).collect();
            if !ways.is_empty() {
                o.push(("nav".into(), obj(ways)));
            }
            if b.auto {
                o.push(("auto_activate".into(), Json::Bool(true)));
            }
            if let Some(p) = p.filter(|p| matches!(p.went, Went::Title(..))) {
                if let Some(n) = p.sound { o.push(("audio".into(), Json::Int(n))); }
                if let Some(n) = p.subtitle.filter(|n| *n > 0) { o.push(("subtitle".into(), Json::Int(n))); }
            }
            buttons.push(Json::Obj(o));
        }
        if let Some(c) = seen.buttons.iter().find_map(|b| b.chosen.as_ref().and_then(|d| most(&d.rgba))) { e.push(("highlight_color".into(), hex(c))); }
        if let Some(c) = seen.buttons.iter().find_map(|b| b.pressed) { e.push(("select_color".into(), hex(c))); }
        if let Some(f) = seen.first.filter(|f| there.contains(f)) { e.push(("default_button".into(), Json::Str(name(f)))); }
        if seen.pages > 1 {
            notes.push(said("menu_pages", format!("menu {id} has {} pages: the first was taken", seen.pages), vec![("menu", s(&id)), ("n", Json::Int(seen.pages as i64))]));
        }
        report.push(obj(vec![("id", s(&id)), ("buttons", Json::Int(buttons.len() as i64)), ("stopped", Json::Arr(stopped)), ("moves", Json::Bool(moves)), ("sounds", Json::Bool(sounds))]));
        e.push(("buttons".into(), Json::Arr(buttons)));
        added.push(Json::Obj(e));
    }
    if let Json::Obj(top) = project {
        for (n, id) in ids {
            let Some(to) = back(*n).and_then(&place) else { continue };
            if let Some((_, Json::Arr(ts))) = top.iter_mut().find(|(k, _)| k == "titles") {
                if let Some(Json::Obj(o)) = ts.iter_mut().find(|t| t.get("id") == Some(&s(id))) { json::set(o, "end_action", Json::Str(to)); }
            }
        }
        if taken.is_empty() {
            if let (Some(to), Some((_, Json::Obj(o)))) = (place(&w.first), top.iter_mut().find(|(k, _)| k == "disc")) { json::set(o, "first_play", Json::Str(to)); }
        }
        match top.iter_mut().find(|(k, _)| k == "menus") {
            Some((_, Json::Arr(a))) => a.extend(added),
            _ => json::set(top, "menus", Json::Arr(added)),
        }
    }
    if w.menus.len() >= MOST_MENUS {
        notes.push(said("menus_most", format!("the disc has more than {MOST_MENUS} menus: the others were left out"), vec![("n", Json::Int(MOST_MENUS as i64))]));
    }
    Ok(obj(vec![("menus", Json::Arr(report)), ("notes", Json::Arr(notes))]))
}
