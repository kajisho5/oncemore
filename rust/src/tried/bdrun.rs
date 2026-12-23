//! A Blu-ray tried (`run.rs` for a DVD): its keys, its lists, its clips.

use std::collections::{BTreeMap, HashSet};

use super::bdnav::{self, Bluray, PlayItem, StreamKind};
use super::bdpair::{self, list, Aside, BdAlone, BdPair};
use super::expect::{track_name, Expect};
use super::files::{Files, Kind};
use super::judge::{self, Judged, Shown};
use super::pictures::{Colours, From, Shot};
use super::report::MenuShown;
use super::streams::{Ask, ClipAsk, Facts};
use super::walk::{walk, Pair, Spot};
use super::words::{clock, say, Names, Say, Weight, Where};
use crate::errors::Result;

/// The clips' numbers go: titles, menus, links' videos, angles, black. Which clip each encoded file went to.
fn film_of(e: &Expect, disc: &Bluray) -> Vec<(String, Where, Say, super::made::Encoded)> {
    let p = &e.project;
    let Some(m) = &e.made else { return vec![] };
    let names = e.names();
    let mut out = vec![];
    for (id, angle, film) in &m.titles {
        let Some(t) = p.titles.iter().position(|t| t.id == *id) else { continue };
        let own = list(disc, t as u32 + 1).and_then(|l| l.items.first());
        // (an angle's clip stands beside the first one's in the title's list)
        let clip = if *angle == 0 { Some(format!("{:05}", t + 1)) } else { own.and_then(|i| i.angles.get(*angle)).map(|a| a.clip.clone()) };
        out.push((clip.unwrap_or_default(), Where::title(id), names.title(id), film.clone()));
    }
    let films = bdpair::films(p, disc);
    for (id, clips) in &m.ready {
        let Some(t) = p.titles.iter().position(|t| t.id == *id) else { continue };
        out.extend(films[t].iter().zip(clips).map(|(name, film)| (name.clone(), Where::title(id), names.title(id), film.clone())));
    }
    for (id, film) in &m.menus {
        let Some(k) = p.menus.iter().position(|m| m.id == *id) else { continue };
        out.push((format!("{:05}", p.titles.len() + 1 + k), Where::menu(id), names.menu(id), film.clone()));
    }
    out
}

fn clip<'b>(disc: &'b Bluray, name: &str) -> Option<&'b bdnav::Clip> {
    disc.clips.iter().find(|c| c.0 == name)?.1.as_ref().ok()
}

fn ask(disc: &Bluray, e: Option<&Expect>) -> Ask {
    let mut ask = Ask::default();
    let mut films: BTreeMap<String, super::made::Encoded> = BTreeMap::new();
    for (name, _, _, film) in e.map(|e| film_of(e, disc)).unwrap_or_default() {
        films.insert(name, film);
    }
    for (name, c) in &disc.clips {
        let Ok(c) = c else { continue };
        let video = c.maps.first().map_or(0, |m| m.pid);
        ask.clips.insert(name.clone(), ClipAsk { video, entries: c.points().iter().map(|p| p.packet).collect(), samples: films.remove(name) });
    }
    ask
}

/// The table of pictures gives its times in steps of 512 (1/90000 s).
const COARSE: u64 = 514;

fn seconds(i: &PlayItem) -> f64 {
    i.end.saturating_sub(i.start) as f64 / 45000.0
}

pub fn bluray(files: &Files, kind: Kind, folder: &str, e: Option<&Expect>, go_on: super::run::GoOn) -> Result<super::run::Tried> {
    let disc = bdnav::read(files, folder)?;
    let names = e.map_or_else(|| BdAlone::names(&disc), Expect::names);
    let mut menus = vec![];
    let mut aside = vec![];
    let (walked, first) = match e {
        Some(e) => {
            let mut pair = BdPair::new(files, &disc, e)?;
            pair.start();
            let first = pair.spot();
            let mut w = walk(&mut pair, &names, &e.spots(), &mut super::run::part(0.0, 0.03, go_on))?;
            w.noted(&names, true);
            aside.extend(pair.aside().iter().cloned());
            for (k, m) in e.project.menus.iter().enumerate() {
                let name = format!("{:05}", e.project.titles.len() + 1 + k);
                let mut buttons = vec![];
                if let Some(b) = clip_buttons(&disc, &name) {
                    if let Some(shown) = bdnav::stream_file(files, folder, &name)?.map(|f| bdnav::menu(files, &f, b, 64 << 20)).transpose()?.flatten() {
                        let (w, h) = (shown.width.max(1) as f64, shown.height.max(1) as f64);
                        let first = shown.pages.first().map_or(&[][..], |p| &p.groups);
                        buttons = m.buttons.iter().zip(first).filter_map(|(b, g)| {
                            let d = g.buttons.first()?;
                            let (bw, bh) = shown.size_of(d)?;
                            Some((b.id.clone(), [d.x as f64 / w * 100.0, d.y as f64 / h * 100.0, bw as f64 / w * 100.0, bh as f64 / h * 100.0]))
                        }).collect();
                    }
                }
                menus.push(MenuShown { id: m.id.clone(), name: names.menu(&m.id), picture: Some(format!("m-{}", m.number)), buttons });
            }
            (w, first)
        }
        None => {
            let mut pair = BdAlone::new(files, &disc)?;
            pair.start();
            let first = pair.spot();
            let spots: Vec<Spot> = (1..=disc.index.titles.len() as u32).filter_map(|n| bdpair::first_list(&disc, n))
                .map(|l| Spot::Title { id: l.to_string(), chapter: 1 }).collect();
            let mut w = walk(&mut pair, &names, &spots, &mut super::run::part(0.0, 0.03, go_on))?;
            w.noted(&names, false);
            (w, first)
        }
    };
    let facts = super::streams::read(files, &ask(&disc, e), false, &mut super::run::part(0.03, 0.95, go_on))?;
    let sixty = disc.clips.iter().filter_map(|c| c.1.as_ref().ok()).flat_map(|c| &c.programs).flat_map(|p| &p.streams)
        .any(|s| s.kind == StreamKind::Video && s.format == 6 && (6..=7).contains(&s.rate));
    let rules = judge::rules(kind, &disc.index.version, sixty);
    let mut judged = clips(files, &disc, &facts, e, &names, rules.as_ref())?;
    for n in &disc.notes {
        judged.add("try_broken", Weight::Fault, Where::default(), say(format!("{n}."), format!("{n}。")));
    }
    for (menu, button, what) in aside {
        let spot = Spot::Menu { id: menu, button: Some(button) };
        let (at, n) = (names.place(&spot), names.spot(&spot));
        let (code, en, ja) = match what {
            Aside::Stop => ("try_no_stop", "nothing happens. A Blu-ray's menus have no command that stops the player.", "押しても何も起こりません。Blu-ray のメニューには停止の命令がないためです。"),
            Aside::Subtitles => ("try_sound_hides", "choosing the sound turns the subtitles off as well. Set the subtitles on that button too to keep them.", "音声を選ぶと字幕も消えます。字幕を残すには、このボタンに字幕も設定してください。"),
        };
        judged.add(code, Weight::Note, at, say(format!("{}: {en}", super::words::capital(&n.en)), format!("{}：{ja}", n.ja)));
    }
    judged.unseen(("the Return key", "戻るキー"), ("a Blu-ray's menus have none", "Blu-ray のメニューにはないため"));
    let kind_name = rules.as_ref().map_or("Blu-ray", |r| r.name).to_string();
    Ok(super::run::Tried { walked, judged, menus, first, facts, names, kind_name, rules, kind: if kind == Kind::Avchd { "avchd" } else { "bluray" } })
}

/// the PID of the buttons in a clip, by the first list that plays it
fn clip_buttons(disc: &Bluray, name: &str) -> Option<u16> {
    let items = disc.playlists.iter().filter_map(|p| p.1.as_ref().ok()).flat_map(|p| &p.items);
    items.filter(|i| i.clip() == name).find_map(|i| i.of(StreamKind::Buttons).next()).map(|s| s.pid)
}

fn clips(files: &Files, disc: &Bluray, facts: &Facts, e: Option<&Expect>, names: &Names, rules: Option<&judge::Rules>) -> Result<Judged> {
    let mut j = Judged::default();
    judge::broken(&mut j, facts);
    let bad = |j: &mut Judged, file: String, w: String| {
        let at = Where::default();
        let s = say(format!("{file}: {w}."), format!("{file}：{w}。"));
        if !j.items.iter().any(|i| i.say == s) {
            j.items.push(super::words::Item { code: "try_broken", weight: Weight::Fault, at, say: s });
        }
    };
    for (n, p) in &disc.playlists {
        if let Err(e) = p {
            bad(&mut j, format!("{n:05}.mpls"), super::words_of(e));
        }
    }
    for (n, c) in &disc.clips {
        match c {
            Err(e) => bad(&mut j, format!("{n}.clpi"), super::words_of(e)),
            Ok(c) => {
                if let Some(f) = facts.clips.get(n).filter(|f| f.packets != c.packets as u64) {
                    bad(&mut j, format!("{n}.clpi"), format!("{} / {}", c.packets, f.packets));
                }
            }
        }
    }
    let project = e.map(|e| &e.project);
    let black: HashSet<String> = match project {
        Some(p) => crate::bluray::black_titles(p, &crate::prodenv::bd_titles(p))?.into_iter().map(|t| t.0).collect(),
        None => HashSet::new(),
    };
    let films = project.map_or_else(Vec::new, |p| bdpair::films(p, disc));
    // the titles: the project's, or each list a title of the disc plays that is no menu
    let shown: Vec<(u32, Option<&crate::model::Title>)> = match project {
        Some(p) => p.titles.iter().enumerate().map(|(k, t)| (k as u32 + 1, Some(t))).collect(),
        None => {
            let mut v: Vec<u32> = (1..=disc.index.titles.len() as u32).filter_map(|n| bdpair::first_list(disc, n))
                .filter(|l| list(disc, *l).is_some_and(|l| l.items.iter().all(|i| i.of(StreamKind::Buttons).next().is_none()))).collect();
            v.dedup();
            v.into_iter().map(|l| (l, None)).collect()
        }
    };
    for (k, (n, t)) in shown.iter().enumerate() {
        let id = t.map_or(n.to_string(), |t| t.id.clone());
        let (name, here) = (names.title(&id), Where::title(&id));
        let Some(l) = list(disc, *n) else {
            j.add("try_no_place", Weight::Fault, here, say(format!("{}: {n:05}.mpls is not on the disc.", name.en), format!("{}：{n:05}.mpls がディスクにありません。", name.ja)));
            continue;
        };
        let copied = t.is_none_or(|t| !t.transcode.truthy() || t.bd_copy);
        let mine = |i: &PlayItem| t.is_none() || films[k].iter().any(|c| c == i.clip());
        // its films, one after the other, by the items that play them: one, or as many as it is joined of
        let mut runs: Vec<(usize, usize)> = vec![];
        for (n, i) in l.items.iter().enumerate().filter(|x| mine(x.1)) {
            match runs.last_mut() {
                Some(r) if r.1 + 1 == n && l.items[r.0].clip() == i.clip() => r.1 = n,
                _ => runs.push((n, n)),
            }
        }
        if runs.is_empty() {
            j.add("try_wrong_film", Weight::Fault, here, judge::wrong_film(&name));
            continue;
        }
        let long = |from: usize, to: usize| l.items[from..to].iter().map(seconds).sum::<f64>();
        let length: f64 = runs.iter().map(|r| long(r.0, r.1 + 1)).sum();
        let mut s = Shown { id: t.map(|t| t.id.clone()), name: name.clone(), number: k + 1, length, angles: l.items[runs[0].0].angles.len(), ..Default::default() };
        s.wanted = t.and_then(|t| e?.length(&t.id));
        if let Some(want) = s.wanted.filter(|w| (w - length).abs() > 0.5) {
            j.add("try_length", Weight::Fault, here.clone(), say(
                format!("{} is {} long on the disc; it should be {}.", name.en, clock(length), clock(want)),
                format!("{} の長さがディスクでは {} です。{} のはずです。", name.ja, clock(length), clock(want))));
        }
        for (r, a, item) in runs.iter().enumerate().flat_map(|(r, x)| (0..l.items[x.0].angles.len()).map(move |a| (r, a, x.0))) {
            let (head, to) = (&l.items[item], runs[r].1);
            let angle = &head.angles[a];
            let (Some(c), Some(f), Some(path)) = (clip(disc, &angle.clip), facts.clips.get(&angle.clip), bdnav::stream_file(files, &disc.folder, &angle.clip)?) else {
                j.add("try_no_place", Weight::Fault, here.clone(), say(
                    format!("{}: its film ({}) is not on the disc.", name.en, angle.clip), format!("{}：映像（{}）がディスクにありません。", name.ja, angle.clip)));
                continue;
            };
            let before = long(0, item);
            let begin = head.start as u64 * 2;
            let end = l.items[to].end as u64 * 2;
            // (a time of the clip as the title's)
            let when = |t: u64| clock(before + t.saturating_sub(begin) as f64 / 90000.0);
            let film = &f.film;
            let video = film.last;
            let short = end.saturating_sub(video) as f64 / 90000.0;
            if short > 0.5 {
                let at = clock(before + long(item, to + 1) - short);
                j.rule("try_last_picture", copied, here.clone(), &name, say(
                    format!("{}: the last picture is at {at}, {short:.1} s before the end.", name.en),
                    format!("{}：最後の映像が {at} で終わり、終わりまで {short:.1} 秒足りません。", name.ja)));
            }
            let points = c.points();
            let seen = |pid: u16| f.seen.contains(&pid);
            let (mut sounds, mut subs) = (0, 0);
            for x in head.streams.iter().filter(|x| x.sub_path.is_none()) {
                match x.kind {
                    StreamKind::Audio => {
                        sounds += 1;
                        let track = track_name(("sound", "音声"), sounds, &x.lang);
                        if r == 0 && a == 0 {
                            s.sounds.push(track.clone());
                        }
                        match film.ends.get(&x.pid) {
                            None => missing(&mut j, &here, &name, &track),
                            Some(at) if end as f64 - *at as f64 > 45000.0 => {
                                let gap = (end - at) as f64 / 90000.0;
                                j.rule("try_sound_end", copied, here.clone(), &name, say(
                                    format!("{}, sound {sounds}: ends {gap:.1} s before the picture.", name.en),
                                    format!("{} の音声 {sounds}：映像より {gap:.1} 秒早く終わります。", name.ja)));
                            }
                            _ => {}
                        }
                    }
                    StreamKind::Subtitle => {
                        subs += 1;
                        let track = track_name(("subtitles", "字幕"), subs, &x.lang);
                        if r == 0 && a == 0 {
                            s.subtitles.push(track.clone());
                        }
                        let cues = t.map_or(0, |t| e.map_or(0, |e| e.cues(&t.id, subs - 1)));
                        // (of a title that is joined, one of the clips may have no text in it)
                        let pid = x.pid;
                        let other = |x: &(usize, usize)| facts.clips.get(l.items[x.0].clip()).is_some_and(|f| f.seen.contains(&pid));
                        if cues > 0 && !seen(x.pid) && (runs.len() == 1 || r == 0 && !runs.iter().any(other)) {
                            missing(&mut j, &here, &name, &track);
                        }
                    }
                    StreamKind::Buttons if a == 0 && !seen(x.pid) => missing(&mut j, &here, &name, &say("the pop-up menu", "ポップアップメニュー")),
                    StreamKind::Video if !seen(x.pid) => missing(&mut j, &here, &name, &say("the picture", "映像")),
                    _ => {}
                }
            }
            if a == 0 {
                if let Some(t) = t.filter(|_| r == 0) {
                    // (of a disc's own clips joined, the project names no tracks: they are the clips' own)
                    let want = t.ready.first().map_or(t.audio_tracks.len().max(1), |x| x.streams.iter().filter(|x| x.kind() == Some("audio")).count());
                    let has = sounds;
                    if want != has {
                        j.add("try_missing_track", Weight::Fault, here.clone(), say(
                            format!("{}: the disc has {has} sound tracks; it should have {want}.", name.en),
                            format!("{}：音声が {has} 本あります。{want} 本のはずです。", name.ja)));
                    }
                }
                for (m, mark) in l.marks.iter().filter(|m| m.kind == 1).enumerate() {
                    let n = mark.item as usize;
                    if !(item..=to).contains(&n) {
                        continue;
                    }
                    s.chapters.push(long(0, n) + mark.time.saturating_sub(l.items[n].start) as f64 / 45000.0);
                    let Some(i) = points.iter().position(|p| p.pts.abs_diff(mark.time as u64 * 2) <= COARSE) else {
                        let place = Where { chapter: Some(m as i64 + 1), ..here.clone() };
                        j.rule("try_key_frame", copied, place, &name, say(
                            format!("{}, chapter {}: does not start on a picture a player can jump to.", name.en, m + 1),
                            format!("{} のチャプター {}：プレーヤーが頭出しできる映像から始まっていません。", name.ja, m + 1)));
                        continue;
                    };
                    j.shots.push(shot(format!("t{}-c{}", k + 1, s.chapters.len()), &path, c, i, false));
                }
                if let Some(i) = points.len().checked_sub(1).filter(|_| r + 1 == runs.len()) {
                    j.shots.push(shot(format!("t{}-last", k + 1), &path, c, i, true));
                }
                let busy = (before + f.busiest.0 as f64 / 90000.0, f.busiest.1 as f64 / 1e6);
                if s.busiest.is_none_or(|b| b.1 < busy.1) {
                    s.busiest = Some(busy);
                }
            }
            if let Some(p) = f.no_key.first() {
                let at = when(points.iter().find(|x| x.packet == *p).map_or(begin, |x| x.pts));
                j.rule("try_key_frame", copied, here.clone(), &name, say(
                    format!("{} at {at}: the disc promises a picture to jump to, and there is none.", name.en),
                    format!("{} の {at}：頭出しできるはずの映像がありません。", name.ja)));
            }
            let Some(rules) = rules else { continue };
            let gap = points.windows(2).map(|w| (w[0].pts, w[1].pts.saturating_sub(w[0].pts))).find(|g| g.1 as f64 / 90000.0 > rules.jump + 0.021);
            if let Some((at, long)) = gap {
                let (at, long) = (when(at), long as f64 / 90000.0);
                j.rule("try_key_frame", copied, here.clone(), &name, say(
                    format!("{} at {at}: a player finds no place to jump to for {long:.2} s; the most a {} allows is 1.", name.en, rules.name),
                    format!("{} の {at}：頭出しできる映像が {long:.2} 秒間ありません。{} の上限は 1 秒です。", name.ja, rules.name)));
            }
            let mut film = film.clone();
            // (of the sound and the picture together, a second at a time: a disc gives them no faster)
            film.fast = (f.busiest.1 > rules.rate + rules.rate / 500).then_some((begin + f.busiest.0, f.busiest.1));
            judge::pace(&mut j, &film, begin, before, rules, copied, &here, &name);
        }
        if black.contains(&id) && l.items.last().is_some_and(mine) {
            j.add("try_no_black", Weight::Fault, here.clone(), say(
                format!("{}: the black after its end is missing.", name.en), format!("{}：最後のあとに入るはずの黒い画面がありません。", name.ja)));
        }
        j.titles.push(s);
    }
    if let Some(e) = e {
        for (name, at, title, film) in film_of(e, disc) {
            let found = facts.clips.get(&name).map_or(0, |c| c.film.found);
            if !film.samples.is_empty() && found < film.samples.len() {
                j.add("try_wrong_film", Weight::Fault, at, judge::wrong_film(&title));
            }
        }
        for (k, m) in e.project.menus.iter().enumerate() {
            let name = format!("{:05}", e.project.titles.len() + 1 + k);
            let (Some(c), Some(path)) = (clip(disc, &name), bdnav::stream_file(files, &disc.folder, &name)?) else {
                j.add("try_no_place", Weight::Fault, Where::menu(&m.id), say(
                    format!("{}: its film is not on the disc.", names.menu(&m.id).en), format!("{}：映像がディスクにありません。", names.menu(&m.id).ja)));
                continue;
            };
            if !c.points().is_empty() {
                j.shots.push(shot(format!("m-{}", m.number), &path, c, 0, false));
            }
        }
    }
    Ok(j)
}

fn missing(j: &mut Judged, here: &Where, name: &Say, track: &Say) {
    j.add("try_missing_track", Weight::Fault, here.clone(), say(
        format!("{}: {} is announced but not there.", name.en, track.en), format!("{}：{} があると書かれていますが、入っていません。", name.ja, track.ja)));
}

/// from one entry point to the next
fn shot(key: String, path: &str, c: &bdnav::Clip, i: usize, last: bool) -> Shot {
    let (points, packets) = (c.points(), c.packets);
    let colours = match c.programs.iter().flat_map(|p| &p.streams).find(|s| s.kind == StreamKind::Video) {
        Some(v) if v.dynamic_range != 0 => Colours::Hdr,
        // (480i, 576i, 480p, 576p)
        Some(v) if matches!(v.format, 1 | 2 | 3 | 7) => Colours::Dvd,
        _ => Colours::Hd,
    };
    // (a last picture may stand in the piece before: two of them)
    let from = points[if last { i.saturating_sub(1) } else { i }].packet as u64;
    let to = if last { packets as u64 } else { points.get(i + 1).map_or(packets as u64, |p| p.packet as u64) };
    Shot { key, last, wide: true, colours, from: From::Clip(path.into(), from * 192, to.saturating_sub(from) * 192) }
}
