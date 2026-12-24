//! What the readers read, as JSON: `oncemore-core tried <what> <path> …`, for the tests (they compare it with libudfread,
//! libdvdnav and libbluray) and for looking at a disc by hand. The app does not use it.
//!
//! * `files PATH [udf|iso|folder]`: every file with its size, places and SHA-256
//! * `dvd PATH`, `bluray PATH`: the navigation
//! * `play PATH KEY,KEY,…`: the keys pressed (`dvdplay`, `bdplay`)
//! * `film PATH FILE TITLE`: how many of an encoded file's noted packs are in that title's film (`made`)
//! * `damage PATH SEED COUNT`: the navigation files (or an image's file system) read COUNT times with bytes changed or
//!   cut off; how many could still be read. It must come back, and quickly.

use super::files::{Files, Kind, System};
use super::{bdnav, code_of, dvdnav, words_of};
use crate::errors::Result;
use crate::json::{dumps, Json};

macro_rules! obj {
    ($($k:literal: $v:expr),* $(,)?) => { Json::Obj(vec![$(($k.to_string(), $v)),*]) };
}

fn int(v: impl TryInto<i64>) -> Json {
    Json::Int(v.try_into().unwrap_or(-1))
}

fn arr<T>(v: impl IntoIterator<Item = T>, f: impl FnMut(T) -> Json) -> Json {
    Json::Arr(v.into_iter().map(f).collect())
}

fn hex(b: &[u8]) -> Json {
    Json::Str(b.iter().map(|b| format!("{b:02x}")).collect())
}

fn said(v: impl std::fmt::Debug) -> Json {
    Json::Str(format!("{v:?}"))
}

fn error(e: &crate::errors::PyErr) -> Json {
    obj! {"error": Json::Str(code_of(e)), "message": Json::Str(words_of(e))}
}

fn texts(v: &[String]) -> Json {
    arr(v, |s| Json::str(s))
}

pub fn files(f: &Files) -> Result<Json> {
    let mut list = vec![];
    for (path, size) in f.all("")? {
        let mut hash = crate::sha256::Sha256::new();
        let (mut at, mut b) = (0u64, vec![0; 1 << 20]);
        while at < size {
            let n = f.read_into(&path, at, &mut b)?;
            if n == 0 {
                break;
            }
            hash.update(&b[..n]);
            at += n as u64;
        }
        let places = match f.extents(&path)? {
            None => Json::Null,
            Some(e) => arr(e, |e| Json::Arr(vec![e.at.map_or(Json::Null, int), int(e.bytes)])),
        };
        list.push(obj! {"path": Json::str(&path), "size": int(size), "places": places, "sha256": Json::Str(hash.hex())});
    }
    Ok(obj! {
        "system": said(f.system()), "revision": int(f.revision()), "label": Json::str(f.label()), "notes": texts(f.notes()),
        "protected": Json::Bool(f.protected()?),
        "discs": arr(f.discs(), |(k, p)| Json::Arr(vec![said(k), Json::Str(p)])), "files": Json::Arr(list),
    })
}

fn streams(s: &dvdnav::Streams) -> Json {
    let v = &s.video;
    obj! {
        "pal": Json::Bool(v.pal), "wide": Json::Bool(v.wide), "mpeg2": Json::Bool(v.mpeg2), "width": int(v.width), "height": int(v.height),
        "audio": arr(&s.audio, |a| obj! {"coding": said(a.coding), "channels": int(a.channels), "rate": int(a.rate), "bits": int(a.bits),
                                        "lang": Json::str(&a.lang), "extension": int(a.extension)}),
        "subtitles": arr(&s.subtitles, |a| obj! {"lang": Json::str(&a.lang), "extension": int(a.extension)}),
    }
}

fn chain(c: &dvdnav::Chain) -> Json {
    let commands = |v: &[[u8; 8]]| arr(v, |c| obj! {"raw": hex(c), "means": said(dvdnav::decode(c))});
    obj! {
        "seconds": Json::Float(c.time.real_seconds()), "prohibited": int(c.prohibited),
        "audio": arr(c.audio, |a| a.map_or(Json::Null, int)),
        "subtitles": arr(&c.subtitles, |a| a.map_or(Json::Null, |s| arr([s.normal, s.wide, s.letterbox, s.pan_scan], int))),
        "next": int(c.next), "previous": int(c.previous), "up": int(c.go_up), "still": int(c.still), "playback": int(c.playback),
        "colours": arr(c.colours(), |c| hex(&c)),
        "pre": commands(&c.pre), "post": commands(&c.post), "cell_commands": commands(&c.cell_commands),
        "programs": arr(&c.programs, |&p| int(p)),
        "cells": arr(&c.cells, |c| obj! {"first": int(c.first), "last": int(c.last), "seconds": Json::Float(c.time.real_seconds()),
            "still": int(c.still), "command": int(c.command), "block": Json::Arr(vec![int(c.block_mode), int(c.block_type)]),
            "vob": int(c.vob_id), "cell": int(c.cell_id)}),
    }
}

fn button(b: &dvdnav::Button) -> Json {
    obj! {"area": arr([b.left, b.top, b.right, b.bottom], int), "to": arr([b.up, b.down, b.left_to, b.right_to], int),
          "auto": Json::Bool(b.auto), "colours": int(b.colours), "command": hex(&b.command), "means": said(dvdnav::decode(&b.command))}
}

fn menus(f: &Files, area: dvdnav::Area, m: &[dvdnav::MenuLanguage]) -> Result<Json> {
    let vob = dvdnav::vob(f, area)?;
    let mut out = vec![];
    for l in m {
        let mut list = vec![];
        for c in &l.chains {
            let found = match &vob {
                Some(v) => dvdnav::buttons(f, v, &c.chain, 0)?,
                None => None,
            };
            list.push(obj! {"entry": Json::Bool(c.entry), "menu": int(c.number), "chain": chain(&c.chain), "buttons": match found {
                Some((cell, n)) => {
                    let h = n.highlight.as_ref();
                    obj! {"in_cell": int(cell), "sector": int(n.sector), "choose": int(h.map_or(0, |h| h.choose)),
                          "offset": int(h.map_or(0, |h| h.offset)), "list": arr(h.map_or(&[][..], |h| &h.buttons), button)}
                }
                None => Json::Null,
            }});
        }
        out.push(obj! {"lang": Json::str(&l.lang), "chains": Json::Arr(list)});
    }
    Ok(Json::Arr(out))
}

pub fn dvd(f: &Files) -> Result<Json> {
    let d = dvdnav::read(f)?;
    let mut sets = vec![];
    for s in &d.sets {
        sets.push(obj! {
            "last_sector": int(s.last_sector), "streams": streams(&s.streams), "menu_streams": streams(&s.menu_streams),
            "chapters": arr(&s.chapters, |t| arr(t, |c| Json::Arr(vec![int(c.0), int(c.1)]))),
            "chains": arr(&s.chains, |c| obj! {"entry": Json::Bool(c.entry), "title": int(c.number), "chain": chain(&c.chain)}),
            "menus": menus(f, dvdnav::Area::SetMenu(s.number), &s.menus)?,
            "cells": arr(&s.cells, |c| arr([c.vob_id as u32, c.cell_id as u32, c.first, c.last], int)),
            "vobus": arr(&s.vobus, |&v| int(v)), "menu_vobus": arr(&s.menu_vobus, |&v| int(v)),
            "sectors": int(dvdnav::vob(f, dvdnav::Area::Titles(s.number))?.map_or(0, |v| v.sectors)),
        });
    }
    let m = &d.manager;
    Ok(obj! {
        "notes": texts(&d.notes), "regions": int(m.regions), "provider": Json::str(&m.provider), "last_sector": int(m.last_sector),
        "first_play": m.first_play.as_ref().map_or(Json::Null, chain),
        "titles": arr(&m.titles, |t| obj! {"angles": int(t.angles), "chapters": int(t.chapters), "set": int(t.set), "number": int(t.number)}),
        "menus": menus(f, dvdnav::Area::ManagerMenu, &m.menus)?, "sets": Json::Arr(sets),
    })
}

fn bd_streams(v: &[bdnav::Stream]) -> Json {
    arr(v, |s| obj! {
        "kind": said(s.kind), "pid": int(s.pid), "coding": int(s.coding), "format": int(s.format), "rate": int(s.rate),
        "aspect": int(s.aspect), "lang": Json::str(&s.lang), "range": int(s.dynamic_range), "space": int(s.colour_space),
        "sub_path": s.sub_path.map_or(Json::Null, int),
    })
}

fn bd_commands(v: &[[u8; 12]]) -> Json {
    arr(v, |c| obj! {"raw": hex(c), "means": said(bdnav::decode(c))})
}

fn playlist(p: &bdnav::Playlist) -> Json {
    obj! {
        "duration": int(p.duration()), "chapters": arr(p.chapters(), int), "prohibited": Json::int_text(&p.prohibited.to_string()),
        "items": arr(&p.items, |i| obj! {"angles": arr(&i.angles, |a| Json::str(&a.clip)), "start": int(i.start), "end": int(i.end),
            "connection": int(i.connection), "still": said(i.still), "streams": bd_streams(&i.streams)}),
        "marks": arr(&p.marks, |m| Json::Arr(vec![int(m.kind), int(m.item), int(m.time)])),
        "sub_paths": int(p.sub_paths.len()),
    }
}

fn clip(c: &bdnav::Clip) -> Json {
    obj! {
        "packets": int(c.packets), "rate": int(c.rate), "application": int(c.application),
        "clocks": arr(&c.clocks, |k| arr([k.pcr_pid as u32, k.packet, k.start, k.end], int)),
        "streams": arr(&c.programs, |p| bd_streams(&p.streams)),
        "maps": arr(&c.maps, |m| obj! {"pid": int(m.pid), "points": arr(&m.points, |p| Json::Arr(vec![int(p.pts), int(p.packet)]))}),
    }
}

fn menu(m: &bdnav::Menu) -> Json {
    obj! {
        "size": Json::Arr(vec![int(m.width), int(m.height)]), "popup": Json::Bool(m.popup),
        "pages": arr(&m.pages, |p| obj! {"id": int(p.id), "choose": int(p.choose), "press": int(p.press),
            "groups": arr(&p.groups, |g| obj! {"first": int(g.first), "buttons": arr(&g.buttons, |b| obj! {
                "id": int(b.id), "number": int(b.number), "auto": Json::Bool(b.auto), "at": Json::Arr(vec![int(b.x), int(b.y)]),
                "size": m.size_of(b).map_or(Json::Null, |(w, h)| Json::Arr(vec![int(w), int(h)])),
                "to": arr([b.up, b.down, b.left, b.right], int), "commands": bd_commands(&b.commands),
                // the chosen look's colour most used, as red green blue opacity
                "colour": b.chosen.pictures.and_then(|(n, _)| m.rgba(n, p.palette)).and_then(|v| most(&v)).map_or(Json::Null, |c| hex(&c)),
            })})}),
    }
}

fn most(rgba: &[u8]) -> Option<[u8; 4]> {
    let mut n = std::collections::BTreeMap::new();
    for c in rgba.chunks_exact(4).filter(|c| c[3] > 0) {
        *n.entry([c[0], c[1], c[2], c[3]]).or_insert(0usize) += 1;
    }
    n.into_iter().max_by_key(|(_, n)| *n).map(|(c, _)| c)
}

fn play_bluray(f: &Files, keys: &str) -> Result<Json> {
    use super::bdplay::{Key, Player, Seen};
    let Some((_, folder)) = f.discs().first().cloned() else { return super::no_file("BDMV") };
    let disc = bdnav::read(f, &folder)?;
    let mut p = Player::new(f, &disc)?;
    let say = |p: &Player, r: std::result::Result<Seen, super::dvdplay::Dead>| match r {
        Ok(s) => obj! {
            "playlist": s.playing.map_or(Json::Null, |p| int(p.playlist)), "item": s.playing.map_or(Json::Null, |p| int(p.item)),
            "chapter": p.chapter().map_or(Json::Null, |c| int(c + 1)), "button": s.lit.map_or(Json::Null, int), "popup": Json::Bool(s.popup),
            "sound": int(s.sound), "subtitle": int(s.subtitle.0), "shown": Json::Bool(s.subtitle.1), "angle": int(s.angle),
            "held": Json::Bool(p.held()),
        },
        Err(d) => obj! { "dead": Json::Str(format!("{d:?}")) },
    };
    let r = p.start();
    let mut out = vec![say(&p, r)];
    for k in keys.split(',').filter(|k| !k.is_empty()) {
        let key = match k {
            "up" => Key::Up,
            "down" => Key::Down,
            "left" => Key::Left,
            "right" => Key::Right,
            "enter" => Key::Enter,
            "topmenu" => Key::TopMenu,
            "popup" => Key::Popup,
            "next" => Key::Next,
            "prev" => Key::Previous,
            "angle" => Key::Angle,
            "end" => Key::End,
            n => match n.parse() {
                Ok(n) => Key::Number(n),
                Err(_) => return crate::errors::value_error(format!("no key {k:?}")),
            },
        };
        let r = p.press(key);
        out.push(say(&p, r));
    }
    Ok(Json::Arr(out))
}

pub fn bluray(f: &Files) -> Result<Json> {
    let folder = f.discs().into_iter().find(|d| d.0 != Kind::Dvd).map_or("BDMV".to_string(), |d| d.1);
    let d = bdnav::read(f, &folder)?;
    let mut found = vec![];
    for (name, c) in &d.clips {
        let Ok(c) = c else { continue };
        for s in c.programs.iter().flat_map(|p| &p.streams).filter(|s| s.kind == bdnav::StreamKind::Buttons) {
            if let Some(path) = bdnav::stream_file(f, &folder, name)? {
                found.push((name.clone(), bdnav::menu(f, &path, s.pid, 0)?.as_ref().map_or(Json::Null, menu)));
            }
        }
    }
    let title = |t: &bdnav::IndexTitle| Json::Arr(vec![said(&t.start), int(t.access)]);
    Ok(obj! {
        "folder": Json::str(&d.folder), "notes": texts(&d.notes), "version": Json::str(&d.index.version),
        "first_play": said(&d.index.first_play), "top_menu": said(&d.index.top_menu), "titles": arr(&d.index.titles, title),
        "objects": arr(&d.objects, |o| bd_commands(&o.commands)),
        "playlists": Json::Obj(d.playlists.iter().map(|(n, p)| (format!("{n:05}"), p.as_ref().map_or_else(error, playlist))).collect()),
        "clips": Json::Obj(d.clips.iter().map(|(n, c)| (n.clone(), c.as_ref().map_or_else(error, clip))).collect()),
        "menus": Json::Obj(found),
    })
}

/// keys pressed one after another from the start; each answer: the place, the lit button and what is set
pub fn play(f: &Files, keys: &str) -> Result<Json> {
    use super::dvdplay::{key, Dead, Place, Player, Seen};
    let d = dvdnav::read(f)?;
    let mut p = Player::new(f, &d);
    let show = |p: &Player, s: std::result::Result<Seen, Dead>| match s {
        Err(e) => obj! {"dead": said(e)},
        Ok(s) => {
            let place = match s.place {
                Place::Menu { titleset, chain } => arr([titleset as u16, chain], int),
                Place::Title { number, chapter } => arr([number as u16, chapter], int),
                Place::Stopped => Json::Null,
            };
            let kind = ["stopped", "menu", "title"][match s.place { Place::Stopped => 0, Place::Menu { .. } => 1, _ => 2 }];
            obj! {"kind": Json::str(kind), "place": place, "lit": s.lit.map_or(Json::Null, int), "sound": int(s.sound),
                  "subtitle": s.subtitle.map_or(Json::Null, int), "angle": int(s.angle),
                  "cell": p.state.at.map_or(Json::Null, |a| int(a.cell)), "general": arr(p.state.general, int)}
        }
    };
    let first = p.start();
    let mut out = vec![show(&p, first)];
    for name in keys.split(',').filter(|k| !k.is_empty()) {
        let Some(k) = key(name) else { return crate::errors::value_error(format!("no key {name:?}")) };
        let s = p.press(k);
        out.push(show(&p, s));
    }
    Ok(Json::Arr(out))
}

/// the project a disc is held against, read as the app reads it
fn expected(project: &str, bluray: bool) -> Result<super::expect::Expect> {
    let app = crate::gui::App::new(project);
    let data = crate::json::parse(&std::fs::read_to_string(app.path()).map_err(|e| crate::pypath::os_error(&e, project))?)?;
    let p = app.project(&data, &app.path(), false, Some(if bluray { "bluray" } else { "dvd" }))?;
    super::job::from_project(&app.cx(), &mut crate::report::Reporter::new(true, false, false), p, bluray, None)
}

/// everything read that can be, for `damage`: how many answers were errors
fn try_all(f: &Files, e: Option<&super::expect::Expect>) -> (usize, usize) {
    let (mut good, mut bad) = (0, 0);
    let mut count = |ok: bool| if ok { good += 1 } else { bad += 1 };
    count(f.all("").and_then(|v| v.iter().try_for_each(|(p, _)| f.read(p, 0, 4096).map(|_| ()))).is_ok());
    for (kind, folder) in f.discs() {
        if kind == Kind::Dvd {
            count(dvd(f).is_ok());
            count(play(f, "menu,down,enter,next,end,return,title,right,enter,prev,menu,3,end,end").is_ok());
        }
        if let Some(e) = e {
            // (all that the report of a disc says, by itself and held against its project)
            count(super::run::judged(f, None).is_ok());
            count(super::run::judged(f, Some(e)).is_ok());
        }
        if kind == Kind::Dvd {
            continue;
        }
        match bdnav::read(f, &folder) {
            Err(_) => count(false),
            Ok(d) => {
                d.playlists.iter().for_each(|p| count(p.1.is_ok()));
                d.clips.iter().for_each(|c| count(c.1.is_ok()));
                count(bluray(f).is_ok());
            }
        }
    }
    (good, bad)
}

/// a small generator of our own (xorshift): the same numbers for the same seed everywhere
struct Dice(u64);

impl Dice {
    fn below(&mut self, n: usize) -> usize {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 11) as usize % n.max(1)
    }

    /// a byte within that is not 0 (the empty stretches of a table or an image say nothing)
    fn place(&mut self, d: &[u8], within: usize) -> usize {
        let mut at = self.below(within);
        for _ in 0..200 {
            if d[at] != 0 {
                break;
            }
            at = self.below(within);
        }
        at
    }

    fn hurt(&mut self, d: &mut Vec<u8>, within: usize) {
        let within = within.min(d.len());
        if within == 0 {
            return;
        }
        let kind = self.below(10);
        if kind == 0 {
            let n = self.below(within);
            return d.truncate(n);
        }
        for _ in 0..1 + kind * kind / 8 {
            let at = self.place(d, within);
            let any = self.below(256) as u8;
            d[at] = match self.below(4) {
                0 => 0,
                1 => 0xFF,
                2 => d[at] ^ 1 << (any & 7),
                _ => any,
            };
        }
    }
}

fn damage(f: &Files, seed: u64, rounds: usize, project: &str) -> Result<Json> {
    let bluray = !f.discs().iter().any(|d| d.0 == Kind::Dvd);
    let e = if project.is_empty() { None } else { Some(expected(project, bluray)?) };
    let mut dice = Dice(seed | 1);
    let (mut good, mut bad, mut slowest) = (0, 0, 0u128);
    let mut lost = 0;
    let mut run = |f: &Files| {
        let t = std::time::Instant::now();
        let (g, b) = try_all(f, e.as_ref());
        slowest = slowest.max(t.elapsed().as_millis());
        (good, bad) = (good + g, bad + b);
    };
    if let Some(size) = f.image_size() {
        // the file system stands at the beginning; its last copies at the end are for a start that cannot be read
        let whole = f.read_image(0, size as usize)?;
        let system = f.all("")?.iter().filter_map(|(p, _)| f.extents(p).ok()??.first()?.at).min().unwrap_or(size) as usize;
        for _ in 0..rounds {
            let mut d = whole.clone();
            dice.hurt(&mut d, system);
            match Files::from_image(d) {
                Ok(f) => run(&f),
                Err(_) => lost += 1,
            }
        }
    } else {
        let mut all = vec![];
        for (path, size) in f.all("")? {
            // (without the spare copies, which would be read instead; of the streams the first packs are enough)
            if !path.ends_with(".BUP") && !path.contains("BACKUP/") {
                all.push((path.clone(), f.read(&path, 0, size.min(6 << 20) as usize)?));
            }
        }
        for _ in 0..rounds {
            let mut k = dice.below(all.len());
            if all[k].1.len() > 1 << 19 {
                k = dice.below(all.len());
            }
            let kept = all[k].1.clone();
            dice.hurt(&mut all[k].1, 200_000);
            let shown = Files::from_memory(std::mem::take(&mut all));
            run(&shown);
            all = shown.into_memory();
            all[k].1 = kept;
        }
    }
    Ok(obj! {"good": int(good), "bad": int(bad + lost), "slowest_ms": int(slowest)})
}

fn film(f: &Files, file: &str, title: u8) -> Result<Json> {
    use super::streams::{read, Ask, ClipAsk};
    let mut ask = Ask::default();
    let dvd = matches!(f.discs().first(), Some((Kind::Dvd, _)));
    let Some(made) = (if dvd { super::made::of_dvd(file) } else { super::made::of_clip(file) }) else { return super::no_file(file) };
    let asked = made.samples.len();
    let clip = format!("{title:05}");
    let mut area = dvdnav::Area::ManagerMenu;
    if dvd {
        let d = dvdnav::read(f)?;
        let Some(at) = super::judge::title_at(&d, title.max(1) as usize - 1) else { return super::no_file("title") };
        area = dvdnav::Area::Titles(at.set.number);
        ask.dvd.insert(area, vec![(at.chain.cells.iter().map(|c| c.vob_id).collect(), made)]);
    } else {
        ask.clips.insert(clip.clone(), ClipAsk { video: 0x1011, entries: Default::default(), samples: Some(made) });
    }
    let facts = read(f, &ask, false, &mut |_| Ok(()))?;
    let found: usize = if dvd { facts.areas.get(&area).map_or(0, |a| a.films.values().map(|f| f.found).sum()) } else { facts.clips.get(&clip).map_or(0, |c| c.film.found) };
    Ok(obj! {"asked": int(asked), "found": int(found)})
}

/// `oncemore-core tried …`; its exit status.
pub fn main(args: &[String]) -> i32 {
    let arg = |k: usize| args.get(k).map_or("", String::as_str);
    let opened = match arg(2) {
        "udf" => Files::open_as(arg(1), System::Udf),
        "iso" => Files::open_as(arg(1), System::Iso9660),
        "folder" => Files::open_as(arg(1), System::Folder),
        _ => Files::open(arg(1)),
    };
    let answer = opened.and_then(|f| match arg(0) {
        "files" => files(&f),
        "dvd" => dvd(&f),
        "bluray" => bluray(&f),
        "play" if matches!(f.discs().first(), Some((Kind::Dvd, _))) => play(&f, arg(2)),
        "play" => play_bluray(&f, arg(2)),
        "film" => film(&f, arg(2), arg(3).parse().unwrap_or(1)),
        "damage" => damage(&f, arg(2).parse().unwrap_or(1), arg(3).parse().unwrap_or(100), arg(4)),
        k => crate::errors::value_error(format!("tried files|dvd|bluray|play|film|damage PATH, not {k:?}")),
    });
    let (text, status) = match &answer {
        Ok(v) => (dumps(v), 0),
        Err(e) => (dumps(&error(e)), 1),
    };
    println!("{text}");
    status
}
