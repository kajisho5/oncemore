//! The streams and the files, held against the navigation, the rules of the format and the project.

use std::collections::HashSet;

use super::dvdnav::{Area, Chain, Dvd, Sound};
use super::expect::Expect;
use super::files::{Files, Kind, System};
use super::pictures::Shot;
use super::streams::{Ask, Facts, Vobu, Wrong};
use super::words::{clock, say, Item, Names, Say, Weight, Where};
use crate::errors::Result;

/// The limits of a kind of disc. A kind that has no row is not looked at, and never stops a burn.
pub struct Rules {
    pub name: &'static str,
    /// bits a second the drive gives
    pub rate: u64,
    /// the blanks there are, smallest first
    pub blanks: &'static [(&'static str, u64)],
    /// a title's pictures may be no longer apart from a place a player can jump to (seconds)
    pub jump: f64,
}

const DVDS: &[(&str, u64)] = &[("DVD-5", crate::burn::DVD5 as u64), ("DVD-9", crate::burn::DVD9 as u64)];

/// A Blu-ray's row goes by what its files say: the version of its index, and 1080p at 60 pictures for a camera's.
pub fn rules(kind: Kind, version: &str, sixty: bool) -> Option<Rules> {
    Some(match (kind, version) {
        (Kind::Dvd, _) => Rules { name: "DVD", rate: 10_080_000, blanks: DVDS, jump: 1.0 },
        (Kind::Avchd, _) => Rules { name: "AVCHD", rate: if sixty { 28_000_000 } else { 24_000_000 }, blanks: DVDS, jump: 1.0 },
        (Kind::Bluray, "0200" | "0100") => Rules {
            name: "Blu-ray", rate: 48_000_000, jump: 1.0,
            blanks: &[("BD-25", crate::bluray::CAPACITY[0].1 as u64), ("BD-50", crate::bluray::CAPACITY[1].1 as u64)],
        },
        // (what the app encodes stays under 63.45 Mbit/s; a clip taken over states its own rate, and the format's most is this)
        (Kind::Bluray, "0300") => Rules {
            name: "4K Blu-ray", rate: 108_288_000, jump: 1.0,
            blanks: &[("BD-25", crate::bluray::CAPACITY[0].1 as u64), ("BD-50", crate::bluray::CAPACITY[1].1 as u64), ("BD-100", 100_103_356_416)],
        },
        _ => return None,
    })
}

/// A title as the disc has it, for the report.
#[derive(Clone, Default)]
pub struct Shown {
    pub id: Option<String>,
    pub name: Say,
    pub number: usize,
    pub length: f64,
    pub wanted: Option<f64>,
    pub chapters: Vec<f64>,
    pub sounds: Vec<Say>,
    pub subtitles: Vec<Say>,
    pub angles: usize,
    /// the busiest second: when, Mbit/s
    pub busiest: Option<(f64, f64)>,
}

#[derive(Default)]
pub struct Judged {
    pub items: Vec<Item>,
    pub titles: Vec<Shown>,
    pub shots: Vec<Shot>,
    pub disc: Vec<(Say, Say)>,
}

impl Judged {
    pub(super) fn add(&mut self, code: &'static str, weight: Weight, at: Where, say: Say) {
        if !self.items.iter().any(|i| i.code == code && i.at == at) {
            self.items.push(Item { code, weight, at, say });
        }
    }

    /// a rule broken: a fault in what was made here, a note in what was copied as it is
    pub(super) fn rule(&mut self, code: &'static str, copied: bool, at: Where, name: &Say, s: Say) {
        if copied {
            let text = say(
                format!("{} was copied as it is. {} Many players take it; some may not.", name.en, s.en),
                format!("{} はそのままコピーしたものです。{}多くのプレーヤーで再生できますが、できないものもあります。", name.ja, s.ja));
            // (one code for every rule: each of them is told)
            if !self.items.iter().any(|i| i.say == text) {
                self.items.push(Item { code: "try_copied", weight: Weight::Note, at, say: text });
            }
        } else {
            self.add(code, Weight::Fault, at, s);
        }
    }

    pub(super) fn unseen(&mut self, what: (&str, &str), why: (&str, &str)) {
        let s = say(format!("Not looked at: {} ({}).", what.0, why.0), format!("見ていません：{}（{}）。", what.1, why.1));
        if !self.items.iter().any(|i| i.say == s) {
            self.items.push(Item { code: "try_not_looked", weight: Weight::Unseen, at: Where::default(), say: s });
        }
    }
}

pub fn mb(n: u64) -> String {
    format!("{:.1}", n as f64 / 1e6)
}

pub(super) fn mbit(bits: u64) -> String {
    format!("{:.2}", bits as f64 / 1e6)
}

/// The cells one angle of a chain plays (0 the first).
pub fn cells_of(chain: &Chain, angle: usize) -> Vec<usize> {
    let mut out = vec![];
    let mut k = 0;
    for (n, c) in chain.cells.iter().enumerate() {
        if c.block_type == 1 {
            k = if c.block_mode == 1 { 0 } else { k + 1 };
            if k != angle {
                continue;
            }
        }
        out.push(n);
    }
    out
}

/// A title of the disc: its set, its chain, its chapters' first cells.
pub(super) struct TitleAt<'a> {
    pub set: &'a super::dvdnav::TitleSet,
    pub chain: &'a Chain,
    /// the first cell of each chapter, from 0
    chapters: Vec<usize>,
}

pub(super) fn title_at(dvd: &Dvd, k: usize) -> Option<TitleAt<'_>> {
    let t = dvd.manager.titles.get(k)?;
    let set = dvd.sets.iter().find(|s| s.number == t.set)?;
    let list = set.chapters.get(t.number as usize - 1)?;
    let first = list.first()?.0;
    let chain = &set.chains.get(first as usize - 1)?.chain;
    let chapters = list.iter().filter(|c| c.0 == first)
        .filter_map(|c| Some(*chain.programs.get(c.1 as usize - 1)? as usize - 1)).collect();
    Some(TitleAt { set, chain, chapters })
}

/// The project's title for the disc's title `k` (from 0).
fn of_project(e: Option<&Expect>, k: usize) -> Option<&crate::model::Title> {
    e?.project.titles.iter().find(|t| t.global_number == k as i64 + 1)
}

/// What the pass should look for on a DVD.
pub fn ask_dvd(dvd: &Dvd, e: Option<&Expect>) -> Ask {
    let mut ask = Ask::default();
    for k in 0..dvd.manager.titles.len() {
        let (Some(at), Some(t)) = (title_at(dvd, k), of_project(e, k)) else { continue };
        for angle in 0..=t.angles.len() {
            let Some(m) = e.and_then(|e| e.made_of(&t.id, angle)) else { continue };
            let vobs: HashSet<u16> = cells_of(at.chain, angle).iter().map(|c| at.chain.cells[*c].vob_id).collect();
            ask.dvd.entry(Area::Titles(at.set.number)).or_default().push((vobs, m.clone()));
        }
    }
    if let Some(e) = e {
        for (id, m) in e.made.iter().flat_map(|m| &m.menus) {
            let vobs = menu_vobs(dvd, e, id);
            ask.dvd.entry(Area::SetMenu(1)).or_default().push((vobs, m.clone()));
        }
    }
    ask
}

pub fn menu_chain(dvd: &Dvd, set: u8, n: u16) -> Option<&Chain> {
    let menus = if set == 0 { &dvd.manager.menus } else { &dvd.sets.iter().find(|s| s.number == set)?.menus };
    Some(&menus.first()?.chains.get((n as usize).checked_sub(1)?)?.chain)
}

/// The film of a menu: of its chain, and of the one it loops in.
fn menu_vobs(dvd: &Dvd, e: &Expect, id: &str) -> HashSet<u16> {
    let Some(m) = e.project.menu(id) else { return HashSet::new() };
    let mut chains = vec![m.number];
    if m.buttons_at_loop {
        chains.push(m.loop_pgc);
    }
    chains.iter().filter_map(|n| menu_chain(dvd, 1, *n as u16)).flat_map(|c| c.cells.iter().map(|c| c.vob_id)).collect()
}

/// The streams of a DVD.
pub fn dvd(files: &Files, dvd: &Dvd, facts: &Facts, e: Option<&Expect>, names: &Names) -> Result<Judged> {
    let mut j = Judged::default();
    let rules = rules(Kind::Dvd, "", false).unwrap();
    broken(&mut j, facts);
    // the navigation packs of every area
    for (area, f) in &facts.areas {
        let there: HashSet<u32> = f.vobus.iter().map(|v| v.sector).collect();
        let wrong = f.vobus.iter().find(|v| {
            v.said != v.sector || v.next.is_some_and(|n| !there.contains(&(v.sector + n)))
                || v.previous.is_some_and(|n| !v.sector.checked_sub(n).is_some_and(|s| there.contains(&s)))
        });
        if let Some(v) = wrong {
            j.add("try_broken", Weight::Fault, Where::default(), say(
                format!("The film's own table of places is wrong at {} MB ({}).", mb(v.sector as u64 * 2048), area_name(*area)),
                format!("映像の中の位置情報が {} MB 付近で正しくありません（{}）。", mb(v.sector as u64 * 2048), area_name(*area))));
        }
    }
    for k in 0..dvd.manager.titles.len() {
        let Some(at) = title_at(dvd, k) else { continue };
        let t = of_project(e, k);
        let id = t.map_or((k + 1).to_string(), |t| t.id.clone());
        let (name, here) = (names.title(&id), Where::title(&id));
        // without the project nobody knows who made it: its rules broken are worth a word, no more
        let copied = t.is_none_or(|t| !t.transcode.truthy());
        let Some(f) = facts.areas.get(&Area::Titles(at.set.number)) else { continue };
        let pick = |c: usize| {
            let c = &at.chain.cells[c];
            let from = f.vobus.partition_point(|v| v.sector < c.first);
            f.vobus[from..].iter().take_while(|v| v.sector <= c.last_vobu).filter(|v| v.vob == c.vob_id && v.cell == c.cell_id)
        };
        let mut shown = Shown { id: t.map(|t| t.id.clone()), name: name.clone(), number: k + 1, angles: dvd.manager.titles[k].angles as usize, ..Default::default() };
        let angles = shown.angles.max(1);
        for angle in 0..angles {
            let cells = cells_of(at.chain, angle);
            let units: Vec<&Vobu> = cells.iter().flat_map(|c| pick(*c)).collect();
            let (Some(first), Some(last)) = (units.first(), units.last()) else {
                j.add("try_no_place", Weight::Fault, here.clone(), say(format!("{}: its film is not on the disc.", name.en), format!("{}：映像がディスクにありません。", name.ja)));
                continue;
            };
            let long = |v: &Vobu| v.end.wrapping_sub(v.start) as f64 / 90000.0;
            let length: f64 = units.iter().map(|v| long(v)).sum();
            let longest = units.iter().map(|v| long(v)).fold(0.0, f64::max);
            let film = f.films.get(&last.vob).cloned().unwrap_or_default();
            if angle == 0 {
                shown.length = length;
                shown.wanted = t.and_then(|t| e?.length(&t.id));
                shown.busiest = busiest(&units);
            }
            if let Some(want) = t.and_then(|t| e?.length(&t.id)).filter(|w| (w - length).abs() > longest.max(0.5)) {
                j.add("try_length", Weight::Fault, here.clone(), say(
                    format!("{} is {} long on the disc; it should be {}.", name.en, clock(length), clock(want)),
                    format!("{} の長さがディスクでは {} です。{} のはずです。", name.ja, clock(length), clock(want))));
            }
            let short = (last.end as f64 - film.last as f64) / 90000.0;
            if short > 0.5 {
                j.rule("try_last_picture", copied, here.clone(), &name, say(
                    format!("{}: the last picture is at {}, {short:.1} s before the end.", name.en, clock(length - short)),
                    format!("{}：最後の映像が {} で終わり、終わりまで {short:.1} 秒足りません。", name.ja, clock(length - short))));
            }
            let one_vob = units.iter().all(|v| v.vob == last.vob);
            for (n, a) in at.set.streams.audio.iter().enumerate() {
                let Some(stream) = at.chain.audio.get(n).copied().flatten() else { continue };
                let number = match a.coding {
                    Sound::Ac3 => 0x80 + stream as u16,
                    Sound::Dts => 0x88 + stream as u16,
                    Sound::Lpcm => 0xA0 + stream as u16,
                    Sound::Mpeg1 | Sound::Mpeg2 => 0xC0 + stream as u16,
                    Sound::Other(_) => continue,
                };
                if angle == 0 {
                    shown.sounds.push(super::expect::track_name(("sound", "音声"), n + 1, &a.lang));
                }
                match film.ends.get(&number) {
                    None => j.add("try_missing_track", Weight::Fault, here.clone(), say(
                        format!("{}: sound {} is announced but not there.", name.en, n + 1),
                        format!("{}：音声 {} があると書かれていますが、入っていません。", name.ja, n + 1))),
                    Some(end) if one_vob && last.end as f64 - *end as f64 > 45000.0 => {
                        let gap = (last.end as f64 - *end as f64) / 90000.0;
                        j.rule("try_sound_end", copied, here.clone(), &name, say(
                            format!("{}, sound {}: ends {gap:.1} s before the picture.", name.en, n + 1),
                            format!("{} の音声 {}：映像より {gap:.1} 秒早く終わります。", name.ja, n + 1)));
                    }
                    _ => {}
                }
            }
            for (n, s) in at.chain.subtitles.iter().enumerate() {
                let (Some(s), Some(a)) = (s, at.set.streams.subtitles.get(n)) else { continue };
                // (a title with buttons over it has no subtitles: these are the buttons' shapes)
                if angle == 0 && t.is_none_or(|t| t.buttons.is_empty()) {
                    shown.subtitles.push(super::expect::track_name(("subtitles", "字幕"), n + 1, &a.lang));
                }
                let cues = t.map_or(0, |t| e.map_or(0, |e| e.cues(&t.id, n)));
                let there = [s.wide, s.normal, s.letterbox].iter().any(|v| film.ends.contains_key(&(0x20 + *v as u16)));
                if cues > 0 && !there {
                    j.add("try_missing_track", Weight::Fault, here.clone(), say(
                        format!("{}: subtitles {} are announced but not there.", name.en, n + 1),
                        format!("{}：字幕 {} があると書かれていますが、入っていません。", name.ja, n + 1)));
                }
            }
            for (n, c) in at.chapters.iter().enumerate() {
                let start = pick(*c).next();
                if angle == 0 {
                    let before: f64 = cells.iter().take_while(|x| *x < c).flat_map(|x| pick(*x)).map(|v| v.end.wrapping_sub(v.start) as f64 / 90000.0).sum();
                    shown.chapters.push(before);
                    if let Some(v) = start {
                        let key = format!("t{}-c{}", k + 1, n + 1);
                        j.shots.push(Shot::dvd(key, Area::Titles(at.set.number), v.sector, v.size, false, at.set.streams.video.wide));
                    }
                }
                if start.is_none_or(|v| !v.key || v.sector != at.chain.cells[*c].first) {
                    let place = Where { chapter: Some(n as i64 + 1), ..here.clone() };
                    j.rule("try_key_frame", copied, place, &name, say(
                        format!("{}, chapter {}: does not start on a picture a player can jump to.", name.en, n + 1),
                        format!("{} のチャプター {}：プレーヤーが頭出しできる映像から始まっていません。", name.ja, n + 1)));
                }
            }
            if let Some((i, v)) = units.iter().enumerate().find(|(i, v)| long(v) > rules.jump + if i + 1 == units.len() { 0.21 } else { 0.021 }) {
                let _ = i;
                let when = (v.start.wrapping_sub(first.start)) as f64 / 90000.0;
                j.rule("try_key_frame", copied, here.clone(), &name, say(
                    format!("{} at {}: a player finds no place to jump to for {:.2} s; the most a DVD allows is 1.", name.en, clock(when), long(v)),
                    format!("{} の {}：頭出しできる映像が {:.2} 秒間ありません。DVD の上限は 1 秒です。", name.ja, clock(when), long(v))));
            }
            for vob in units.iter().map(|v| v.vob).collect::<HashSet<_>>() {
                let Some(film) = f.films.get(&vob) else { continue };
                pace(&mut j, film, first.start as u64, 0.0, &rules, copied, &here, &name);
            }
            if let Some(m) = t.and_then(|t| e?.made_of(&t.id, angle)).filter(|m| !m.samples.is_empty()) {
                let found: usize = units.iter().map(|v| v.vob).collect::<HashSet<_>>().iter().filter_map(|v| f.films.get(v)).map(|f| f.found).sum();
                if found < m.samples.len() {
                    j.add("try_wrong_film", Weight::Fault, here.clone(), wrong_film(&name));
                }
            }
            if angle == 0 {
                let piece = units.len().saturating_sub(2);
                let from = units[piece];
                let size = last.sector + last.size - from.sector;
                j.shots.push(Shot::dvd(format!("t{}-last", k + 1), Area::Titles(at.set.number), from.sector, size, true, at.set.streams.video.wide));
            }
        }
        j.titles.push(shown);
    }
    if let Some(e) = e {
        for (id, m) in e.made.iter().flat_map(|m| &m.menus).filter(|m| !m.1.samples.is_empty()) {
            let vobs = menu_vobs(dvd, e, id);
            let films = facts.areas.get(&Area::SetMenu(1)).map(|f| &f.films);
            let found: usize = vobs.iter().filter_map(|v| films?.get(v)).map(|f| f.found).sum();
            if found < m.samples.len() {
                j.add("try_wrong_film", Weight::Fault, Where::menu(id), wrong_film(&names.menu(id)));
            }
        }
        for m in &e.project.menus {
            let Some(c) = menu_chain(dvd, 1, m.number as u16).and_then(|c| c.cells.first()) else { continue };
            let f = facts.areas.get(&Area::SetMenu(1));
            if let Some(v) = f.and_then(|f| f.vobus.iter().find(|v| v.sector == c.first)) {
                let wide = dvd.sets[0].menu_streams.video.wide;
                j.shots.push(Shot::dvd(format!("m-{}", m.number), Area::SetMenu(1), v.sector, v.size, false, wide));
            }
        }
    }
    let _ = files;
    Ok(j)
}

pub(super) fn wrong_film(name: &Say) -> Say {
    say(format!("{}: what is on the disc is not what was encoded for it.", name.en),
        format!("{}：ディスクの中身が、エンコードしたものと違います。", name.ja))
}

/// Too fast, too late. `before`: the seconds of the title before this film of it.
#[allow(clippy::too_many_arguments)]
pub(super) fn pace(j: &mut Judged, film: &super::streams::Film, begin: u64, before: f64, rules: &Rules, copied: bool, here: &Where, name: &Say) {
    let when = |t: u64| clock(before + t.saturating_sub(begin) as f64 / 90000.0);
    if let Some((at, bits)) = film.fast {
        j.rule("try_rate", copied, here.clone(), name, say(
            format!("{} at {}: {} Mbit/s; the most a {} allows is {}.", name.en, when(at), mbit(bits), rules.name, mbit(rules.rate)),
            format!("{} の {}：{} Mbit/s です。{} の上限は {} です。", name.ja, when(at), mbit(bits), rules.name, mbit(rules.rate))));
    }
    if let Some((at, _)) = film.late {
        j.rule("try_late", copied, here.clone(), name, say(
            format!("{} at {}: data comes after the moment it is needed.", name.en, when(at)),
            format!("{} の {}：データが必要な時刻に間に合いません。", name.ja, when(at))));
    }
}

fn busiest(units: &[&Vobu]) -> Option<(f64, f64)> {
    let (mut from, mut bytes, mut time) = (0, 0u64, 0f64);
    let mut best: Option<(f64, f64)> = None;
    let long = |v: &Vobu| v.end.wrapping_sub(v.start) as f64 / 90000.0;
    let mut at = 0.0;
    for v in units {
        bytes += v.size as u64 * 2048;
        time += long(v);
        while time - long(units[from]) >= 1.0 {
            bytes -= units[from].size as u64 * 2048;
            time -= long(units[from]);
            at += long(units[from]);
            from += 1;
        }
        let rate = bytes as f64 * 8.0 / time.max(0.5) / 1e6;
        if best.is_none_or(|b| b.1 < rate) {
            best = Some((at, rate));
        }
    }
    best
}

fn area_name(a: Area) -> String {
    match a {
        Area::ManagerMenu => "VIDEO_TS.VOB".into(),
        Area::SetMenu(n) => format!("VTS_{n:02}_0.VOB"),
        Area::Titles(n) => format!("VTS_{n:02}_1.VOB"),
    }
}

/// What the pass could not read or make sense of.
pub(super) fn broken(j: &mut Judged, facts: &Facts) {
    let mut files: Vec<&str> = vec![];
    for b in &facts.bad {
        if files.contains(&b.file.as_str()) {
            continue;
        }
        files.push(&b.file);
        let at = mb(b.at);
        let (code, s) = match b.what {
            Wrong::Unread => ("try_unread", say(format!("{} could not be read at {at} MB.", b.file), format!("{} の {at} MB 付近を読めませんでした。", b.file))),
            _ => ("try_broken", say(format!("{} is damaged at {at} MB.", b.file), format!("{} の {at} MB 付近が壊れています。", b.file))),
        };
        j.items.push(Item { code, weight: Weight::Fault, at: Where::default(), say: s });
    }
}

fn wrong_list(j: &mut Judged, en: String, ja: String) {
    let s = say(format!("The disc's list of files is wrong: {en}."), format!("ディスクのファイル一覧が正しくありません（{ja}）。"));
    j.items.push(Item { code: "try_file_system", weight: Weight::Fault, at: Where::default(), say: s });
}

/// The image's own tables, and the files as the format wants them.
pub fn disc(j: &mut Judged, files: &Files, path: &str, kind: Kind, rules: Option<&Rules>) -> Result<()> {
    let list = files.all("")?;
    match files.image_size() {
        None => j.unseen(("the disc's own list of files", "ディスク自体のファイル一覧"), ("a folder has none", "フォルダーにはありません")),
        Some(size) => {
            let (udf, iso) = (Files::open_as(path, System::Udf), Files::open_as(path, System::Iso9660));
            let udf = match udf {
                Ok(u) => Some(u),
                Err(e) => {
                    let w = super::words_of(&e);
                    wrong_list(j, format!("no UDF, {w}"), format!("UDF がありません。{w}"));
                    None
                }
            };
            if let (Some(udf), Ok(iso)) = (&udf, &iso) {
                // the same names at the same places in both
                let of = |f: &Files| -> Result<Vec<(String, u64, Option<u64>)>> {
                    let mut v = vec![];
                    for (p, n) in f.all("")? {
                        let at = f.extents(&p)?.and_then(|e| e.first().and_then(|e| e.at));
                        v.push((p.to_uppercase(), n, if n == 0 { None } else { at }));
                    }
                    v.sort();
                    Ok(v)
                };
                let (a, b) = (of(udf)?, of(iso)?);
                // (only what a player opens: another folder may have names the old list cannot hold)
                let ours = |v: &(String, u64, Option<u64>)| v.0.starts_with("VIDEO_TS/");
                let odd = a.iter().filter(|v| ours(v)).find(|v| !b.contains(v)).or_else(|| b.iter().filter(|v| ours(v)).find(|v| !a.contains(v)));
                if let Some(o) = odd {
                    wrong_list(j, format!("{} is not the same in both lists", o.0), format!("{} が 2 つの一覧で一致しません", o.0));
                }
            } else if kind == Kind::Dvd && iso.is_err() {
                wrong_list(j, "the ISO 9660 list is not there".into(), "ISO 9660 の一覧がありません".into());
            }
            if let Some(r) = rules {
                let gb = |n: u64| format!("{:.2} GB", n as f64 / 1e9);
                match r.blanks.iter().find(|b| b.1 >= size) {
                    Some(b) => j.disc.push((say("Size", "サイズ"), say(format!("{} ({})", gb(size), b.0), format!("{}（{}）", gb(size), b.0)))),
                    None => {
                        let b = r.blanks.last().unwrap();
                        j.items.push(Item { code: "try_too_big", weight: Weight::Fault, at: Where::default(),
                            say: say(format!("{} does not fit on a {}.", gb(size), b.0), format!("{} は {} に入りません。", gb(size), b.0)) });
                    }
                }
                if r.blanks.len() > 1 && size > r.blanks[0].1 {
                    j.unseen(("where the second layer begins", "2 層目に切り替わる位置"), ("it is chosen when the disc is burned", "書き込むときに決まるため"));
                }
            }
        }
    }
    j.disc.push((say("Files", "ファイル"), Say::same(list.len().to_string())));
    if files.image_size().is_some() {
        let r = files.revision();
        j.disc.push((say("File system", "ファイルシステム"), Say::same(match files.system() {
            System::Udf => format!("UDF {:x}.{:02x}", r >> 8, r & 255),
            _ => "ISO 9660".into(),
        })));
        if !files.label().is_empty() {
            j.disc.push((say("Name", "名前"), Say::same(files.label())));
        }
    }
    // each file and its spare copy
    let folder = |p: &str| p.rsplit_once('/').map_or("", |p| p.0).to_uppercase();
    for (p, size) in &list {
        let up = p.to_uppercase();
        let other = if kind == Kind::Dvd && folder(p) == "VIDEO_TS" && up.ends_with(".IFO") {
            format!("{}BUP", &p[..p.len() - 3])
        } else if kind != Kind::Dvd && ["INDEX.BDMV", "MOVIEOBJECT.BDMV", ".MPLS", ".CLPI", ".BDM", ".MPL", ".CPI"].iter().any(|e| up.ends_with(e)) && !up.contains("BACKUP") {
            let Some(k) = up.find("BDMV/") else { continue };
            format!("{}BACKUP/{}", &p[..k + 5], &p[k + 5..])
        } else {
            continue;
        };
        if kind != Kind::Dvd && !files.has(&other) {
            // (BACKUP is for a disc; a camera's folder often has none)
            if kind == Kind::Bluray {
                wrong_list(j, format!("{p} has no spare copy"), format!("{p} の予備がありません"));
            }
            continue;
        }
        if !files.has(&other) || files.size(&other)? != *size || files.whole(p, 64 << 20)? != files.whole(&other, 64 << 20)? {
            wrong_list(j, format!("{other} is not the same as {p}"), format!("{other} が {p} と一致しません"));
        }
    }
    if kind == Kind::Dvd {
        let mut before: Option<(String, u64, u64)> = None;
        let mut vobs: Vec<&(String, u64)> = list.iter().filter(|(p, _)| folder(p) == "VIDEO_TS" && p.to_uppercase().ends_with(".VOB")).collect();
        vobs.sort();
        for (p, size) in vobs {
            if *size > 1 << 30 {
                wrong_list(j, format!("{p} is over 1 GB"), format!("{p} が 1 GB を超えています"));
            }
            let e = files.extents(p)?.unwrap_or_default();
            if e.len() > 1 {
                let split = e.windows(2).any(|w| w[0].at.map(|a| a + w[0].bytes) != w[1].at);
                if split {
                    wrong_list(j, format!("{p} is in pieces"), format!("{p} が分断されています"));
                }
            }
            let at = e.first().and_then(|e| e.at);
            let set = p[..p.len() - 5].to_uppercase();
            if let (Some((s, a, n)), Some(at)) = (&before, at) {
                if *s == set && !p.ends_with("0.VOB") && !p.ends_with("1.VOB") && a + n != at {
                    wrong_list(j, format!("{p} does not follow the part before it"), format!("{p} が前の部分に続いていません"));
                }
            }
            before = at.map(|a| (set, a, *size));
        }
        if let Some((p, _)) = list.iter().find(|(p, _)| folder(p) == "VIDEO_TS" && !p.rsplit('/').next().unwrap_or("").bytes().all(|b| b.is_ascii_uppercase() || b.is_ascii_digit() || b"_.".contains(&b))) {
            wrong_list(j, format!("the name {p} is not as players look for it"), format!("{p} の名前がプレーヤーの探す形ではありません"));
        }
    }
    if kind == Kind::Avchd {
        if let Some((p, _)) = list.iter().find(|(p, _)| p.split('/').any(|part| part.eq_ignore_ascii_case("BDMV")) && p.rsplit('/').next().is_some_and(|n| n.split('.').next().unwrap_or("").len() > 8 || n.split('.').nth(1).unwrap_or("").len() > 3)) {
            wrong_list(j, format!("the name {p} is too long for a camera's disc"), format!("{p} の名前が AVCHD には長すぎます"));
        }
    }
    Ok(())
}

/// Where a title's film lies: its set, its first and last sector.
pub fn film_of(dvd: &Dvd, k: usize) -> Option<(u8, u32, u32)> {
    let at = title_at(dvd, k)?;
    let cells: Vec<_> = cells_of(at.chain, 0).into_iter().map(|c| at.chain.cells[c]).collect();
    // (cells that follow each other on the disc)
    let one = cells.windows(2).all(|w| w[0].last + 1 == w[1].first);
    Some((at.set.number, cells.first()?.first, cells.last()?.last)).filter(|_| one)
}
