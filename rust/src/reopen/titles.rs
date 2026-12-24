//! The titles of a disc looked at, and brought into a project (2.0, DECISIONS §497). A DVD's go through `discread`, as
//! before; a Blu-ray's are its playlists: each clip is copied as it is, or cut to the part a title plays, with the
//! companions (`ready`) that let a Blu-ray use it without an encode.

use std::collections::BTreeSet;

use bdmvkit::playlist::{mpls, Item, Still as Hold};

use super::ready::{coding_name, cut_needed, library, lines_of, no_disc_has, rate_of, TICK};
use super::*;
use crate::json;
use crate::pypath::{join, relpath};
use crate::pyos;
use crate::report::Reporter;
use crate::tools::check_cancelled;
use crate::tried::bdnav::{self, Bluray, Op, Operand, Playlist, Start, Still, StreamKind};
use crate::tried::files::scrambled_unit;
use crate::work::Cx;

/// Titles shorter than this are not ticked, when the disc has longer ones.
const SHORT: f64 = 10.0;
const PIECE: usize = 1024 * 6144;

/// A part of one clip that a title plays: 45 kHz.
#[derive(Clone, Debug, PartialEq)]
struct Range {
    clip: String,
    first: i64,
    end: i64,
    connection: u8,
    item: usize,
}

fn ranges(list: &Playlist) -> Vec<Range> {
    let mut out: Vec<Range> = vec![];
    for (k, i) in list.items.iter().enumerate() {
        let (first, end) = (i.start as i64, i.end as i64);
        match out.last_mut() {
            Some(r) if r.clip == i.clip() && r.end == first => r.end = end,
            _ => out.push(Range { clip: i.clip().to_string(), first, end, connection: i.connection, item: k }),
        }
    }
    out
}

/// The playlists the disc's own titles start, in their order: an object is followed to the first playlist it names.
fn started(d: &Bluray) -> Vec<u32> {
    let mut out = vec![];
    for t in &d.index.titles {
        let Start::Object { number, .. } = &t.start else { continue };
        let mut at = *number as usize;
        for _ in 0..10 {
            let Some(o) = d.objects.get(at) else { break };
            let mut next = None;
            for op in o.commands.iter().filter_map(bdnav::decode) {
                match op {
                    Op::Play(Operand::Number(n)) | Op::PlayItem { playlist: Operand::Number(n), .. }
                    | Op::PlayMark { playlist: Operand::Number(n), .. } => {
                        out.push(n);
                        next = None;
                        break;
                    }
                    Op::JumpObject(Operand::Number(n)) => {
                        next = Some(n as usize);
                        break;
                    }
                    _ => {}
                }
            }
            let Some(n) = next else { break };
            at = n;
        }
    }
    out
}

/// Whether a playlist is a menu: a picture that is held, or buttons that are not a pop-up's.
fn is_menu(disc: &Disc, list: &Playlist) -> bool {
    if list.items.iter().all(|i| i.still != Still::None) {
        return true;
    }
    let Some(i) = list.items.first() else { return true };
    let Some(b) = i.of(StreamKind::Buttons).next() else { return false };
    match bdnav::stream_file(&disc.files, &disc.folder, i.clip()) {
        Ok(Some(path)) => bdnav::menu(&disc.files, &path, b.pid, 64 << 20).ok().flatten().is_some_and(|m| !m.popup),
        _ => false,
    }
}

/// A title of a Blu-ray: its playlist, and why it is not ticked.
struct Found {
    number: u32,
    list: Playlist,
    untick: Option<Json>,
}

/// The seconds of black that this program puts after a title a menu follows: the last clip, of a whole number of seconds,
/// played whole, without a chapter or subtitles, whose stereo sound is nothing but digital silence (every frame the same).
/// They are left out: a new disc gets its own.
fn black_end(disc: &Disc, d: &Bluray, list: &Playlist) -> bool {
    let (Some(i), true) = (list.items.last(), list.items.len() > 1) else { return false };
    let last = list.items.len() - 1;
    let long = (i.end - i.start) as f64 / TICK;
    let seconds = [1.0, 1.001].iter().any(|x| (long / x - (long / x).round()).abs() < 0.0005);
    if i.connection != 1 || !(1.0..60.5).contains(&long) || !seconds || i.start != list.items[0].start
        || list.marks.iter().any(|m| m.kind == 1 && m.item as usize == last) || i.of(StreamKind::Subtitle).next().is_some() {
        return false;
    }
    let sounds: Vec<u16> = i.of(StreamKind::Audio).map(|a| if (a.coding, a.format) == (0x81, 3) { a.pid } else { 0 }).collect();
    let whole = d.clip(i.clip()).and_then(|c| c.clocks.first()).is_some_and(|c| (c.start, c.end) == (i.start, i.end));
    let Ok(Some(path)) = bdnav::stream_file(&disc.files, &disc.folder, i.clip()) else { return false };
    if sounds.is_empty() || sounds.contains(&0) || !whole {
        return false;
    }
    let size = disc.files.size(&path).unwrap_or(0);
    let mut heard: Vec<Vec<u8>> = vec![vec![]; sounds.len()];
    for k in 0..4 {
        let Ok(b) = disc.files.read(&path, size / 6144 * k / 4 * 6144, 2 << 20) else { return false };
        for q in b.chunks_exact(192).map(|q| &q[4..]) {
            let pid = u16::from(q[1] & 0x1F) << 8 | u16::from(q[2]);
            let Some(n) = sounds.iter().position(|p| *p == pid) else { continue };
            let at = 4 + if q[3] & 0x20 != 0 { 1 + q[4] as usize } else { 0 };
            let head = if q[1] & 0x40 != 0 && at + 9 < 188 { at + 9 + q[at + 8] as usize } else { at };
            heard[n].extend_from_slice(q.get(head..).unwrap_or(&[]));
        }
    }
    // (frames begin 0B 77; the pieces cut at a sample's ends are passed over)
    heard.iter().all(|es| {
        let starts: Vec<usize> = es.windows(2).enumerate().filter(|(_, w)| *w == [0x0B, 0x77]).map(|x| x.0).collect();
        let frames: Vec<&[u8]> = starts.windows(2).map(|w| &es[w[0]..w[1]]).collect();
        let Some(first) = frames.get(1) else { return false };
        frames.len() > 12 && frames.iter().filter(|f| *f == first).count() * 10 >= frames.len() * 8
    })
}

fn found(disc: &Disc, d: &Bluray) -> Vec<Found> {
    let mut order = started(d);
    order.extend(d.playlists.iter().map(|x| x.0));
    let mut done = BTreeSet::new();
    order.retain(|n| done.insert(*n));
    let mut out: Vec<Found> = vec![];
    for n in order {
        let Some(list) = d.playlist(n) else { continue };
        if list.items.is_empty() || is_menu(disc, list) {
            continue;
        }
        let mut list = list.clone();
        if black_end(disc, d, &list) {
            list.items.pop();
        }
        out.push(Found { number: n, list, untick: None });
    }
    let all: Vec<Vec<Range>> = out.iter().map(|x| ranges(&x.list)).collect();
    let same = |a: &Range, b: &Range| (&a.clip, a.first, a.end) == (&b.clip, b.first, b.end);
    let longest = out.iter().map(|x| x.list.duration()).max().unwrap_or(0) as f64 / TICK;
    for k in 0..out.len() {
        let like = (0..k).find(|&j| all[j].len() == all[k].len() && all[j].iter().zip(&all[k]).all(|(a, b)| same(a, b)));
        // (its parts are what other, shorter titles play: "play all"; a part it plays twice counts once)
        let parts: Vec<usize> = all[k].iter().filter_map(|r| (0..out.len()).find(|&j| j != k && all[j].len() < all[k].len() && all[j].iter().any(|o| same(o, r)))).collect();
        out[k].untick = if let Some(j) = like {
            Some(said("title_twice", format!("the same as title {}", j + 1), vec![("n", Json::Int(j as i64 + 1))]))
        } else if all[k].len() > 1 && parts.len() == all[k].len() {
            let names: Vec<String> = parts.iter().map(|j| (j + 1).to_string()).collect();
            Some(said("title_all", format!("plays titles {} one after the other", names.join(", ")), vec![("titles", Json::Str(names.join(", ")))]))
        } else if (out[k].list.duration() as f64 / TICK) < SHORT && longest >= SHORT {
            Some(said("title_short", "shorter than 10 seconds", vec![]))
        } else {
            None
        };
    }
    out
}

/// The playlists of the disc's titles, in the order they are numbered.
pub(super) fn numbers(disc: &Disc, d: &Bluray) -> Vec<u32> {
    found(disc, d).iter().map(|x| x.number).collect()
}

pub(super) fn has_popup(disc: &Disc, list: &Playlist) -> bool {
    let Some(i) = list.items.first() else { return false };
    let Some(b) = i.of(StreamKind::Buttons).next() else { return false };
    bdnav::stream_file(&disc.files, &disc.folder, i.clip()).ok().flatten()
        .is_some_and(|p| bdnav::menu(&disc.files, &p, b.pid, 64 << 20).ok().flatten().is_some_and(|m| m.popup))
}

/// `import`, and with `menus` the disc's menus too, their buttons doing what they did.
pub fn import_all(cx: &Cx, disc: &Disc, data: &Json, dir: &str, want: Option<&[Want]>, menus: bool, rep: &mut Reporter) -> Result<(Json, Json)> {
    let (mut project, mut report) = import(cx, disc, data, dir, want, rep)?;
    if !menus {
        return Ok((project, report));
    }
    let list = |r: &Json, k: &str| r.get(k).and_then(Json::as_arr).cloned().unwrap_or_default();
    let ids: Vec<(i64, String)> = list(&report, "titles").iter().map(|t| (t.get("number").map_or(0, |n| n.f() as i64), t.get("id").map(Json::to_str).unwrap_or_default())).collect();
    let all: Vec<i64> = if disc.kind == Kind::Dvd { vec![] } else {
        found(disc, &bdnav::read(&disc.files, &disc.folder)?).iter().enumerate()
            .filter(|(_, x)| x.untick.as_ref().is_some_and(|u| u.get("code") == Some(&s("title_all")))).map(|(k, _)| k as i64 + 1).collect()
    };
    rep.step(&s("menus"), &s("Reading the menus"), &Json::Null);
    let mut written = Written(vec![]);
    let made = super::menus::import(cx, disc, &mut project, dir, &ids, &all, &mut written.0);
    let said = match made {
        Ok(x) => x,
        Err(e) => {
            // (nothing of the import stays, its films neither)
            for t in list(&report, "titles") {
                let files = list(&t, "files");
                for f in files.iter().chain(t.get("source")) {
                    let p = join(dir, &f.to_str());
                    let stem = splitext(&p).0;
                    written.0.extend([p, format!("{stem}.clpi"), format!("{stem}.mpls")]);
                }
            }
            written.undo();
            return Err(e);
        }
    };
    if let Json::Obj(o) = &mut report {
        let mut notes = o.iter().find(|x| x.0 == "notes").and_then(|x| x.1.as_arr()).cloned().unwrap_or_default();
        notes.extend(list(&said, "notes"));
        json::set(o, "menus", said.get("menus").cloned().unwrap_or(Json::Null));
        json::set(o, "notes", Json::Arr(notes));
    }
    Ok((project, report))
}

fn track(x: &bdnav::Stream) -> Json {
    let channels = match x.format { 1 => 1, 3 => 2, 6 | 12 => 6, _ => 2 };
    let lang = crate::bluray::lang2(&x.lang).map_or(if x.lang.is_empty() || x.lang == "und" { Json::Null } else { s(&x.lang) }, s);
    let codec = match x.coding { 0x80 => "lpcm", 0x81 => "ac3", 0x82 => "dts", 0x83 => "truehd", 0x84 | 0xA1 => "eac3", 0x85 | 0x86 => "dtshd", _ => "mp2" };
    obj(vec![("codec", s(codec)), ("name", s(coding_name(x.coding))), ("channels", Json::Int(channels)), ("lang", lang)])
}

/// Why a Blu-ray's title cannot go on a new disc of the project's format as it is: codes with words.
fn encoded_why(disc: &Disc, d: &Bluray, list: &Playlist, format: &str) -> Vec<Json> {
    if format != "bluray" {
        return vec![said("project_not_bluray", "the project is not a Blu-ray", vec![])];
    }
    if disc.kind == Kind::Avchd {
        return vec![said("from_avchd", "it comes from a camera's card", vec![])];
    }
    let mut why = vec![];
    for i in &list.items {
        if let Some(v) = i.of(StreamKind::Video).next() {
            let e = bdmvkit::playlist::StreamEntry { pid: v.pid as i64, attributes: v.attributes[1..].to_vec() };
            if let Some(what) = no_disc_has(&e) {
                why.push(said("ready_format", format!("a Blu-ray has no picture of this kind ({what})"), vec![("what", Json::Str(what))]));
            }
        }
        let usable = d.clip(i.clip()).and_then(|c| bdmvkit::clip::read_clpi(&c.raw).ok()).filter(|c| c.sequences == (1, 1, 1) && c.pmt_pid == 0x100);
        if usable.is_none() {
            why.push(said("clip_unusual", format!("clip {} is made in a way that cannot be taken over", i.clip()), vec![("file", s(i.clip()))]));
        }
    }
    let mut seen: Vec<Json> = vec![];
    why.retain(|x| { let new = !seen.contains(x); seen.push(x.clone()); new });
    why
}

/// What the import dialog shows of a disc: {path, name, kind, titles, notes, bytes}. `format`: the project's.
pub fn look(disc: &Disc, format: &str) -> Result<Json> {
    let mut notes: Vec<Json> = vec![];
    let titles = if disc.kind == Kind::Dvd { dvd_titles(disc, format)? } else {
        let d = bdnav::read(&disc.files, &disc.folder)?;
        for (n, x) in &d.playlists {
            if let Err(e) = x {
                notes.push(said("playlist_unread", format!("playlist {n:05} cannot be read: {}", crate::tried::words_of(e)), vec![("n", Json::Str(format!("{n:05}")))]));
            }
        }
        if d.index.titles.iter().map(|t| &t.start).chain([&d.index.top_menu, &d.index.first_play]).any(|x| matches!(x, Start::Java { .. })) {
            notes.push(said("disc_java_menus", "this disc's menus are a program (BD-J): they cannot be read back; its titles can", vec![]));
        }
        found(disc, &d).iter().enumerate().map(|(k, x)| {
            let i = &x.list.items[0];
            let v = i.of(StreamKind::Video).next();
            let (w, h, scan) = v.map_or((0, 0, ""), |v| lines_of(v.format));
            let bytes: f64 = ranges(&x.list).iter().map(|r| d.clip(&r.clip).map_or(0.0, |c| {
                let long = c.clocks.first().map_or(1.0, |t| (t.end as f64 - t.start as f64).max(1.0));
                c.packets as f64 * 192.0 * ((r.end - r.first) as f64 / long).min(1.0)
            })).sum();
            let why = encoded_why(disc, &d, &x.list, format);
            obj(vec![
                ("number", Json::Int(k as i64 + 1)),
                ("playlist", Json::Int(x.number as i64)),
                ("duration", Json::Float(x.list.duration() as f64 / TICK)),
                ("chapters", Json::Arr(x.list.chapters().iter().map(|c| Json::Float(*c as f64 / TICK)).collect())),
                ("video", obj(vec![("name", s(v.map_or("?", |v| coding_name(v.coding)))), ("w", Json::Int(w)), ("h", Json::Int(h)), ("scan", s(scan)),
                                   ("rate", Json::Float(v.map_or(0.0, |v| rate_of(v.rate))))])),
                ("audio", Json::Arr(i.of(StreamKind::Audio).map(track).collect())),
                ("subtitles", Json::Arr(i.of(StreamKind::Subtitle).map(|x| obj(vec![("lang", track(x).get("lang").cloned().unwrap_or(Json::Null))])).collect())),
                ("angles", Json::Int(i.angles.len() as i64)),
                ("joined", match ranges(&x.list).len() { 1 => Json::Null, n => Json::Int(n as i64) }),
                ("bytes", Json::Int(bytes as i64)),
                ("tick", Json::Bool(x.untick.is_none())),
                ("untick", x.untick.clone().unwrap_or(Json::Null)),
                ("as_is", Json::Bool(why.is_empty())),
                ("why", Json::Arr(why)),
            ])
        }).collect()
    };
    if titles.is_empty() {
        return refuse("disc_no_titles", "the disc has no titles", vec![]);
    }
    Ok(obj(vec![
        ("path", s(&disc.path)),
        ("name", Json::Str(disc.label())),
        ("kind", s(disc.kind_name())),
        ("titles", Json::Arr(titles)),
        ("notes", Json::Arr(notes)),
    ]))
}

/// One picture subtitle of a DVD's title: the number its packs carry (from 0), its language, the disc's 16 colours
struct DvdSub {
    packs: u8,
    lang: Json,
    palette: Vec<Json>,
}

/// The picture subtitles the disc says title `number` has
fn dvd_subs(dvd: &crate::tried::dvdnav::Dvd, number: i64) -> Vec<DvdSub> {
    let found = (|| {
        let title = dvd.manager.titles.get(number as usize - 1)?;
        let set = dvd.sets.get(title.set as usize - 1)?;
        let (chain, _) = set.chapters.get(title.number as usize - 1)?.first()?;
        Some((set, &set.chains.get(*chain as usize - 1)?.chain))
    })();
    let Some((set, chain)) = found else { return vec![] };
    let palette: Vec<Json> = chain.colours().iter().map(|c| Json::Str(format!("#{:02X}{:02X}{:02X}", c[0], c[1], c[2]))).collect();
    chain.subtitles.iter().enumerate().filter_map(|(k, x)| {
        let x = (*x)?;
        let lang = set.streams.subtitles.get(k).map(|a| a.lang.trim().to_lowercase()).filter(|l| crate::bluray::lang3(&s(l)).is_ok_and(|x| x != "und"));
        Some(DvdSub { packs: if set.streams.video.wide { x.wide } else { x.normal }, lang: lang.map_or(Json::Null, |l| s(&l)), palette: palette.clone() })
    }).collect()
}

fn dvd_titles(disc: &Disc, format: &str) -> Result<Vec<Json>> {
    let dvd = crate::tried::dvdnav::read(&disc.files).ok();
    let mut out = crate::discread::read_disc(&disc.path)?;
    let longest = out.iter().map(|t| t.get("duration").map_or(0.0, Json::f)).fold(0.0, f64::max);
    for t in &mut out {
        let get = |k: &str| t.get(k).cloned().unwrap_or(Json::Null);
        let pal = get("standard") == s("PAL");
        let short = get("duration").f() < SHORT && longest >= SHORT;
        let why = if format == "dvd" { vec![] } else { vec![said("dvd_to_hd", "a DVD's picture is made larger for this disc", vec![])] };
        let audio: Vec<Json> = get("audio").as_arr().cloned().unwrap_or_default().into_iter().map(|mut a| {
            let codec = a.get("codec").map(Json::to_str).unwrap_or_default();
            if let Json::Obj(o) = &mut a {
                json::set(o, "name", Json::Str(match codec.as_str() { "ac3" => "AC-3".into(), "mp2" => "MPEG".into(), x => x.to_uppercase() }));
            }
            a
        }).collect();
        let Json::Obj(o) = t else { continue };
        json::set(o, "audio", Json::Arr(audio));
        json::set(o, "video", obj(vec![("name", s("MPEG-2")), ("w", Json::Int(720)), ("h", Json::Int(if pal { 576 } else { 480 })), ("scan", s("i")),
                                      ("rate", Json::Float(if pal { 25.0 } else { 30000.0 / 1001.0 }))]));
        let number = o.iter().find(|x| x.0 == "number").map_or(0, |x| x.1.f() as i64);
        let subs = dvd.as_ref().map_or(vec![], |d| dvd_subs(d, number));
        json::set(o, "subtitles", Json::Arr(subs.into_iter().map(|x| obj(vec![("lang", x.lang)])).collect()));
        json::set(o, "tick", Json::Bool(!short));
        json::set(o, "untick", if short { said("title_short", "shorter than 10 seconds", vec![]) } else { Json::Null });
        json::set(o, "as_is", Json::Bool(why.is_empty()));
        json::set(o, "why", Json::Arr(why));
    }
    Ok(out)
}

/// What is wanted of a title: which one, and the languages the person gave its tracks (None: as the disc says), or that a
/// track is left out.
pub struct Want {
    pub number: i64,
    pub audio: Option<Vec<(usize, Json)>>,
    pub subtitles: Option<Vec<(usize, Json)>>,
}

/// [1, 2] or [{number, audio: [{n, lang}], subtitles: [{n, lang}]}]; null: the ticked ones
pub fn wanted(v: &Json) -> Result<Option<Vec<Want>>> {
    let Some(list) = v.as_arr() else {
        return if v.truthy() { refuse("bad_request", "titles is a list", vec![]) } else { Ok(None) };
    };
    let tracks = |x: &Json, k: &str| x.get(k).and_then(Json::as_arr).map(|a| {
        a.iter().map(|t| (t.get("n").map_or(0, |n| n.f().max(0.0) as usize), t.get("lang").cloned().unwrap_or(Json::Null))).collect::<Vec<_>>()
    });
    Ok(Some(list.iter().map(|x| match x {
        Json::Obj(_) => Want { number: x.get("number").map_or(0, |n| n.f() as i64), audio: tracks(x, "audio"), subtitles: tracks(x, "subtitles") },
        n => Want { number: n.f() as i64, audio: None, subtitles: None },
    }).collect()))
}

/// The files an import has written, taken away again when it does not come to its end.
struct Written(Vec<String>);

impl Written {
    fn undo(&self) {
        for p in &self.0 {
            let _ = std::fs::remove_file(p);
        }
    }
}

/// The titles of a disc as titles of the project `data`, their films copied into the project's media/: (the project, what
/// was done). Nothing is left behind when it fails or is cancelled.
pub fn import(cx: &Cx, disc: &Disc, data: &Json, dir: &str, want: Option<&[Want]>, rep: &mut Reporter) -> Result<(Json, Json)> {
    let mut written = Written(vec![]);
    let r = if disc.kind == Kind::Dvd { import_dvd(cx, disc, data, dir, want, rep) } else { import_bluray(disc, data, dir, want, rep, &mut written) };
    if r.is_err() {
        written.undo();
    }
    r
}

fn no_title<T>(n: i64, count: usize) -> Result<T> {
    refuse("disc_no_title", format!("no title {n} on the disc (it has {count})"), vec![("n", Json::Int(n)), ("count", Json::Int(count as i64))])
}

/// Told how far a job is (0 to 1) of its step; an error stops it.
fn tell(rep: &mut Reporter, step: &str, x: f64, item: &Json) -> Result<()> {
    check_cancelled()?;
    let now = crate::tools::current_token().map_or(0.0, |t| t.clock(None));
    rep.progress(now, &s(step), x, item, &Json::Null);
    Ok(())
}

fn import_dvd(cx: &Cx, disc: &Disc, data: &Json, dir: &str, want: Option<&[Want]>, rep: &mut Reporter) -> Result<(Json, Json)> {
    let all = crate::discread::read_disc(&disc.path)?;
    let bytes = |t: &Json| t.get("bytes").map_or(0.0, Json::f);
    let numbers: Vec<i64> = match want {
        Some(w) => w.iter().map(|x| x.number).collect(),
        None => dvd_titles(disc, "dvd")?.iter().filter(|t| t.get("tick").is_some_and(Json::truthy)).map(|t| t.get("number").map_or(0, |n| n.f() as i64)).collect(),
    };
    let taken: Vec<&Json> = all.iter().filter(|t| numbers.contains(&(t.get("number").map_or(0, |n| n.f() as i64)))).collect();
    let total = taken.iter().map(|t| bytes(t)).sum::<f64>().max(1.0);
    crate::space::check_here(dir, total as i64 + (8 << 20), "the disc's titles")?;
    rep.step(&s("copy"), &s("Copying the titles"), &Json::Null);
    let media = join(dir, "media");
    let before = files_below(&media);
    // (discread's copy only tells how far it is: a stop is a panic that ends here, as in `whole`)
    struct Stop;
    let (mut last, mut title, mut done, mut now) = (0.0, Json::Null, 0.0, 0.0);
    let numbers = Json::Arr(numbers.into_iter().map(Json::Int).collect());
    let run = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        cx.import_titles(&disc.path, data, dir, &numbers, true, &mut |n, t| {
            let which = t.get("number").cloned().unwrap_or(Json::Null);
            if which != title {
                done += now;
                (title, now) = (which, 0.0);
            }
            now = n as f64;
            let x = (done + now) / total;
            if x - last >= 0.002 || x < last {
                last = x;
                if tell(rep, "copy", x, &Json::Null).is_err() {
                    std::panic::resume_unwind(Box::new(Stop));
                }
            }
        }, &mut vec![])
    }));
    let r = match run {
        Ok(r) => r,
        Err(p) if p.is::<Stop>() => check_cancelled().and_then(|()| crate::errors::raise("OncemoreError", "stopped")),
        Err(p) => std::panic::resume_unwind(p),
    };
    let (mut data, mut report) = match r {
        Ok(x) => x,
        Err(e) => {
            take_back(dir, &before);
            return Err(e);
        }
    };
    let notes: Vec<Json> = report.get("titles").and_then(Json::as_arr).cloned().unwrap_or_default();
    // (languages and tracks as the person chose them)
    if let Some(want) = want {
        for t in &notes {
            let Some(w) = want.iter().find(|w| Json::Int(w.number) == t.get("number").cloned().unwrap_or(Json::Null)) else { continue };
            let (Some(tracks), Some(id)) = (&w.audio, t.get("id")) else { continue };
            let Some(Json::Arr(titles)) = at_mut(&mut data, "titles") else { continue };
            let Some(entry) = titles.iter_mut().find(|x| x.get("id") == Some(id)) else { continue };
            let source = entry.get("source").cloned().unwrap_or(Json::Null);
            let have = entry.get("audio_tracks").and_then(Json::as_arr).cloned().unwrap_or_else(|| vec![obj(vec![("source", source.clone())])]);
            let chosen: Vec<Json> = tracks.iter().filter_map(|(n, lang)| have.get(*n).cloned().map(|x| with(x, "lang", lang))).collect();
            if let (Json::Obj(o), false) = (entry, chosen.is_empty()) {
                json::set(o, "audio_tracks", Json::Arr(chosen));
            }
        }
    }
    // (a title set names the sound tracks of all its titles: those this title's film has not are left out)
    for t in &notes {
        let Some(Json::Arr(titles)) = at_mut(&mut data, "titles") else { continue };
        let Some(entry) = titles.iter_mut().find(|x| x.get("id").is_some() && x.get("id") == t.get("id")) else { continue };
        let source = entry.get("source").cloned().unwrap_or(Json::Null);
        let Some(Json::Arr(tracks)) = at_mut(entry, "audio_tracks") else { continue };
        if tracks.len() < 2 { continue; }
        let has = cx.probe(&join(dir, &source.to_str()))?.get("audio").and_then(Json::as_arr).map_or(0, |a| a.len());
        tracks.retain(|x| x.get("source") != Some(&source) || (x.get("stream").map_or(0.0, Json::f) as usize) < has.max(1));
    }
    // (its picture subtitles: those the disc names and the copied film has)
    let dvd = crate::tried::dvdnav::read(&disc.files).ok();
    for t in &notes {
        let number = t.get("number").map_or(0, |n| n.f() as i64);
        let subs = dvd.as_ref().map_or(vec![], |d| dvd_subs(d, number));
        let Some(Json::Arr(titles)) = at_mut(&mut data, "titles") else { continue };
        let Some(entry) = titles.iter_mut().find(|x| x.get("id").is_some() && x.get("id") == t.get("id")) else { continue };
        let source = entry.get("source").and_then(Json::as_str).unwrap_or("").to_string();
        if subs.is_empty() || source.is_empty() { continue; }
        let there = super::pictures::numbers(&join(dir, &source))?;
        let chosen = want.and_then(|w| w.iter().find(|w| w.number == number)).and_then(|w| w.subtitles.clone())
            .unwrap_or_else(|| (0..subs.len()).map(|k| (k, subs[k].lang.clone())).collect());
        let list: Vec<Json> = chosen.iter().filter_map(|(k, lang)| {
            let x = subs.get(*k)?;
            // (the shapes of buttons over a title are no subtitles)
            let stream = there.iter().position(|n| *n == (x.packs, true))? as i64 + 1;
            let lang = if lang.truthy() { lang } else { &x.lang };
            let mut e = vec![("file", s(&source)), ("stream", Json::Int(stream)), ("palette", Json::Arr(x.palette.clone()))];
            if lang.truthy() { e.push(("lang", lang.clone())); }
            Some(obj(e))
        }).collect();
        if let (Json::Obj(o), false) = (entry, list.is_empty()) { json::set(o, "subtitles", Json::Arr(list)); }
    }
    if let Some(Json::Arr(titles)) = at_mut(&mut report, "titles") {
        for t in titles {
            let is = !t.get("encoded").is_some_and(Json::truthy);
            if let Json::Obj(o) = t {
                json::set(o, "as_is", Json::Bool(is));
            }
        }
    }
    if let Json::Obj(o) = &mut report {
        json::set(o, "kind", s("dvd"));
        json::set(o, "notes", Json::Arr(vec![]));
    }
    Ok((data, report))
}

fn with(mut x: Json, key: &str, v: &Json) -> Json {
    if let Json::Obj(o) = &mut x {
        if v.truthy() { json::set(o, key, v.clone()) } else { o.retain(|(k, _)| k != key) }
    }
    x
}

fn at_mut<'a>(v: &'a mut Json, key: &str) -> Option<&'a mut Json> {
    match v {
        Json::Obj(o) => o.iter_mut().find(|(k, _)| k == key).map(|(_, v)| v),
        _ => None,
    }
}

/// What an import put into the project's media since `before`, removed: the project does not name it
pub fn take_back(dir: &str, before: &[String]) {
    for p in files_below(&join(dir, "media")) {
        if !before.contains(&p) {
            let _ = std::fs::remove_file(&p);
            // (and the folder that is empty then)
            let _ = std::fs::remove_dir(crate::pypath::dirname(&p));
        }
    }
}

/// What an import added to `old` (giving `data`) added to the project as it is `now`: somebody else changed it while the
/// disc was copied (§517). A name both gave to something new is said, and nothing is written.
pub fn added_to(now: &Json, old: &Json, data: &Json) -> Result<Json> {
    let list = |p: &Json, k: &str| p.get(k).and_then(Json::as_arr).cloned().unwrap_or_default();
    let id = |x: &Json| x.get("id").cloned().unwrap_or(Json::Null);
    let Json::Obj(mut out) = now.clone() else { return Ok(now.clone()) };
    for key in ["titles", "menus"] {
        let (had, mut has) = (list(old, key), list(now, key));
        for x in list(data, key).into_iter().filter(|x| !had.iter().any(|y| id(y) == id(x))) {
            if ["titles", "menus"].iter().any(|k| list(now, k).iter().any(|y| id(y) == id(&x))) {
                return refuse("save_conflict", "the project was changed while the disc was copied, so nothing was written: run the command again", vec![]);
            }
            has.push(x);
        }
        json::set(&mut out, key, Json::Arr(has));
    }
    let mut disc = match now.get("disc") { Some(Json::Obj(d)) => d.clone(), _ => vec![] };
    if let Some(Json::Obj(new)) = data.get("disc") {
        for (k, v) in new {
            if !disc.iter().any(|(x, _)| x == k) {
                disc.push((k.clone(), v.clone()));
            }
        }
    }
    json::set(&mut out, "disc", Json::Obj(disc));
    Ok(Json::Obj(out))
}

pub fn files_below(dir: &str) -> Vec<String> {
    let mut out = vec![];
    for e in std::fs::read_dir(dir).into_iter().flatten().flatten() {
        let p = e.path().to_string_lossy().into_owned();
        if pyos::isdir(&p) { out.extend(files_below(&p)) } else { out.push(p) }
    }
    out
}

fn import_bluray(disc: &Disc, data: &Json, dir: &str, want: Option<&[Want]>, rep: &mut Reporter, written: &mut Written) -> Result<(Json, Json)> {
    let d = bdnav::read(&disc.files, &disc.folder)?;
    let all = found(disc, &d);
    if all.is_empty() {
        return refuse("disc_no_titles", "the disc has no titles", vec![]);
    }
    let chosen: Vec<Want> = match want {
        Some(w) => w.iter().map(|x| Want { number: x.number, audio: x.audio.clone(), subtitles: x.subtitles.clone() }).collect(),
        None => all.iter().enumerate().filter(|(_, x)| x.untick.is_none()).map(|(k, _)| Want { number: k as i64 + 1, audio: None, subtitles: None }).collect(),
    };
    for w in &chosen {
        if w.number < 1 || w.number > all.len() as i64 {
            return no_title(w.number, all.len());
        }
    }
    let lists: Vec<&Playlist> = chosen.iter().map(|w| &all[w.number as usize - 1].list).collect();
    let mut project = data.clone();
    let format = settle_disc(&mut project, disc, &d, &lists)?;
    // room for all of it, before anything is written
    let clip = |name: &str| d.clip(name).map_or_else(|| refuse("disc_no_file", format!("{name}.clpi is not on the disc"), vec![("file", Json::Str(format!("{name}.clpi")))]), Ok);
    let mut total = 0.0;
    for l in &lists {
        for r in ranges(l) {
            let c = clip(&r.clip)?;
            let long = c.clocks.first().map_or(1.0, |t| (t.end as f64 - t.start as f64).max(1.0));
            total += c.packets as f64 * 192.0 * ((r.end - r.first) as f64 / long).min(1.0);
        }
    }
    crate::space::check_here(dir, total as i64 + (16 << 20), "the disc's titles")?;
    let folder = join(&join(dir, "media"), &crate::discread::stem_of(&disc.label()));
    pyos::makedirs(&folder, true)?;
    let mut ids: BTreeSet<String> = project.get("titles").and_then(Json::as_arr).into_iter().flatten().filter_map(|t| t.get("id").and_then(Json::as_str).map(String::from)).collect();
    let (mut added, mut report, mut done) = (vec![], vec![], 0.0);
    for (w, list) in chosen.iter().zip(&lists) {
        let n = w.number;
        rep.step(&s("copy"), &Json::Str(format!("Copying title {n}")), &Json::Int(n));
        let why = encoded_why(disc, &d, list, &format);
        let ranges = ranges(list);
        let (mut sources, mut lead) = (vec![], 0.0);
        for (k, r) in ranges.iter().enumerate() {
            let part = if ranges.len() > 1 { format!("-{}", k + 1) } else { String::new() };
            let mut stem = format!("title-{n:02}{part}");
            let mut m = 2;
            while pyos::exists(&join(&folder, &format!("{stem}.m2ts"))) {
                stem = format!("title-{n:02}-b{m}{part}");
                m += 1;
            }
            let to = join(&folder, &format!("{stem}.m2ts"));
            let c = clip(&r.clip)?;
            let item = &list.items[r.item];
            let share = c.packets as f64 * 192.0;
            let mut told = |x: f64| tell(rep, "copy", ((done + x * share) / total.max(1.0)).min(1.0), &Json::Int(n));
            let taken = take(disc, &d, r, item, &to, written, &mut told)?;
            done += taken.bytes as f64;
            if k == 0 {
                lead = taken.lead;
            }
            sources.push((relpath(&to, dir), taken));
        }
        let mut id = format!("t{n}");
        let mut k = 2;
        while ids.contains(&id) {
            id = format!("disc_t{n}") + &if k == 2 { String::new() } else { format!("_{k}") };
            k += 1;
        }
        ids.insert(id.clone());
        let entry = entry_of(w, list, &id, &sources, &join(dir, &sources[0].0), lead, &why)?;
        let bytes: i64 = sources.iter().map(|x| x.1.bytes).sum();
        let mut notes = vec![];
        if list.items.iter().any(|i| i.angles.len() > 1) {
            notes.push(said("title_angles", "angle 1 was taken: the others stay on the disc", vec![]));
        }
        if list.items.iter().any(|i| i.of(StreamKind::VideoLayer).next().is_some()) {
            notes.push(said("title_layer", "the main picture was taken, without the second layer of Dolby Vision", vec![]));
        }
        report.push(obj(vec![
            ("number", Json::Int(n)),
            ("id", s(&id)),
            ("source", s(&sources[0].0)),
            ("files", Json::Arr(sources.iter().map(|x| s(&x.0)).collect())),
            ("duration", Json::Float(list.duration() as f64 / TICK)),
            ("chapters", Json::Int(list.chapters().len() as i64)),
            ("audio", Json::Arr(list.items[0].of(StreamKind::Audio).map(track).collect())),
            ("bytes", Json::Int(bytes)),
            ("as_is", Json::Bool(why.is_empty())),
            ("why", Json::Arr(why)),
            ("notes", Json::Arr(notes)),
        ]));
        added.push(entry);
    }
    chain(&mut project, added)?;
    Ok((project, obj(vec![
        ("disc", Json::Str(disc.label())),
        ("kind", s(disc.kind_name())),
        ("titles", Json::Arr(report)),
        ("folder", Json::Str(relpath(&folder, dir))),
        ("notes", Json::Arr(vec![])),
    ])))
}

/// A project's disc settings: an empty project becomes one for this disc. Its format.
fn settle_disc(project: &mut Json, disc: &Disc, d: &Bluray, lists: &[&Playlist]) -> Result<String> {
    if !matches!(project, Json::Obj(_)) {
        *project = Json::Obj(vec![]);
    }
    let Json::Obj(top) = project else { unreachable!() };
    for (k, v) in [("version", Json::Int(1)), ("disc", Json::Obj(vec![])), ("titles", Json::Arr(vec![])), ("menus", Json::Arr(vec![]))] {
        if !top.iter().any(|(x, _)| x == k) {
            top.push((k.into(), v));
        }
    }
    let empty = |k: &str| top.iter().find(|(x, _)| x == k).is_none_or(|(_, v)| v.as_arr().is_none_or(|a| a.is_empty()));
    let fresh = empty("titles") && empty("menus");
    let Some((_, Json::Obj(o))) = top.iter_mut().find(|(k, _)| k == "disc") else { return refuse("bad_request", "disc is an object", vec![]) };
    if fresh && disc.kind == Kind::Bluray {
        let v = lists.first().and_then(|l| l.items[0].of(StreamKind::Video).next());
        let pal = v.is_some_and(|v| matches!(v.rate, 3 | 6));
        json::set(o, "format", s("bluray"));
        json::set(o, "standard", s(if pal { "PAL" } else { "NTSC" }));
        json::set(o, "aspect", s("16:9"));
        o.retain(|(k, _)| k != "target");
        let mut used: Vec<&str> = lists.iter().flat_map(|l| l.items.iter().map(|i| i.clip())).collect();
        used.sort();
        used.dedup();
        let bytes: f64 = used.iter().filter_map(|c| d.clip(c)).map(|c| c.packets as f64 * 192.0).sum();
        let mut bd = o.iter().find(|(k, _)| k == "bluray").and_then(|(_, v)| match v { Json::Obj(o) => Some(o.clone()), _ => None }).unwrap_or_default();
        json::set(&mut bd, "target", s(if bytes < 24.0e9 { "BD25" } else { "BD50" }));
        if lists.iter().all(|l| l.items.iter().all(|i| i.of(StreamKind::Video).next().is_some_and(|v| v.format == 5))) {
            json::set(&mut bd, "video", s("720"));
        }
        json::set(o, "bluray", Json::Obj(bd));
        let given = o.iter().find(|(k, _)| k == "label").map(|(_, v)| v.to_str()).unwrap_or_default();
        if given.is_empty() || given == "MY_DISC" {
            json::set(o, "label", Json::Str(crate::build::normalize_label(&disc.label())));
        }
    }
    let label = crate::build::normalize_label(&disc.label());
    for (k, v) in [("standard", s("NTSC")), ("aspect", s("16:9")), ("label", Json::Str(label))] {
        if !o.iter().any(|(x, _)| x == k) {
            o.push((k.into(), v));
        }
    }
    Ok(o.iter().find(|(k, _)| k == "format").map_or("dvd".into(), |(_, v)| v.to_str()))
}

/// What became of a part of a clip.
struct Taken {
    bytes: i64,
    /// seconds from the new file's first picture to where the title starts, and to where it ends (None: at the file's end)
    lead: f64,
    out: Option<f64>,
}

/// A clip, or the part of it a title plays, copied to `to` with its companions.
fn take(disc: &Disc, d: &Bluray, r: &Range, item: &bdnav::PlayItem, to: &str, written: &mut Written, told: &mut dyn FnMut(f64) -> Result<()>) -> Result<Taken> {
    let Some(from) = bdnav::stream_file(&disc.files, &disc.folder, &r.clip)? else {
        return refuse("disc_no_file", format!("{}.m2ts is not on the disc", r.clip), vec![("file", Json::Str(format!("{}.m2ts", r.clip)))]);
    };
    let raw = d.clip(&r.clip).map(|c| c.raw.clone()).unwrap_or_default();
    let info = bdmvkit::clip::read_clpi(&raw).ok().filter(|c| c.sequences == (1, 1, 1) && c.pmt_pid == 0x100);
    written.0.push(to.to_string());
    let (stem, _) = splitext(to);
    let mut clpi = raw;
    let mut start = info.as_ref().map_or(r.first, |i| i.start);
    let mut stop = info.as_ref().map_or(r.end, |i| i.end);
    let within = |i: &bdmvkit::clip::ClipInfo| i.start <= r.first && r.first < r.end && r.end <= i.end;
    match &info {
        Some(i) if within(i) && cut_needed(i, r.first, r.end) => {
            // (cut from the disc's own file; one inside an image is written out first)
            let (whole, own) = match disc.files.local(&from) {
                Some(p) => (p.to_string_lossy().into_owned(), true),
                None => {
                    let t = format!("{stem}.whole.part");
                    written.0.push(t.clone());
                    copy(disc, &from, &t, &mut |x| told(x / 2.0))?;
                    (t, false)
                }
            };
            let mut stopped = None;
            let made = bdmvkit::cut::cut_clip(&whole, &clpi, r.first, r.end, to, &mut |n, of| {
                let x = n as f64 / of.max(1) as f64;
                told(if own { x } else { 0.5 + x / 2.0 }).map_err(|e| {
                    stopped = Some(e);
                    bdmvkit::errors::Error::Bdmv("stopped".into())
                })
            });
            if let Some(e) = stopped {
                return Err(e);
            }
            if !own {
                let _ = std::fs::remove_file(&whole);
            }
            let made = library(made)?;
            (clpi, start, stop) = (made.clpi, made.start, made.end);
        }
        _ => copy(disc, &from, to, told)?,
    }
    if info.as_ref().is_some_and(within) {
        let streams = item.streams.iter().filter(|x| x.sub_path.is_none()).map(|x| bdmvkit::playlist::StreamEntry { pid: x.pid as i64, attributes: x.attributes[1..].to_vec() })
            .filter(|x| x.kind().is_some()).collect();
        let whole = start == info.as_ref().map_or(0, |i| i.start) && stop == info.as_ref().map_or(0, |i| i.end);
        let one = Item {
            clip: r.clip.clone(), in_time: r.first, out_time: r.end, video_format: 6, frame_rate: 1, audio: vec![], pg: vec![], ig: false,
            still: Hold::Mode(0), uo: 0, angles: vec![], video: Default::default(), streams, connection: if whole { r.connection as i64 } else { 1 },
        };
        let version = if clpi.len() > 8 { clpi[4..8].to_vec() } else { b"0200".to_vec() };
        for (ext, bytes) in [("clpi", clpi), ("mpls", library(mpls(&[one], &[(0, r.first)], 0, &version))?)] {
            let p = format!("{stem}.{ext}");
            written.0.push(p.clone());
            pyos::write(&p, &bytes)?;
        }
    }
    let after = (stop - r.end) as f64 / TICK;
    Ok(Taken { bytes: pyos::getsize(to)?, lead: ((r.first - start) as f64 / TICK).max(0.0), out: (after > 0.05).then(|| (r.end - start) as f64 / TICK) })
}

/// A stream copied out of the disc, every unit of it looked at on the way.
pub(super) fn copy(disc: &Disc, from: &str, to: &str, told: &mut dyn FnMut(f64) -> Result<()>) -> Result<()> {
    use std::io::Write;
    let size = disc.files.size(from)?;
    let mut out = std::fs::File::create(to).or_else(|e| crate::lpcmfix::os_error(e, to))?;
    let (mut at, mut buf) = (0u64, vec![0u8; PIECE]);
    while at < size {
        let n = disc.files.read_into(from, at, &mut buf)?;
        if n == 0 {
            return refuse("folder_file_short", format!("{from} is shorter than the disc says"), vec![("file", s(from)), ("mb", s("?"))]);
        }
        if buf[..n].chunks(6144).any(scrambled_unit) {
            return crate::tried::files::protected();
        }
        out.write_all(&buf[..n]).or_else(|e| crate::lpcmfix::os_error(e, to))?;
        at += n as u64;
        told(at as f64 / size as f64)?;
    }
    Ok(())
}

/// The project's title of a playlist.
fn entry_of(w: &Want, list: &Playlist, id: &str, sources: &[(String, Taken)], file: &str, lead: f64, why: &[Json]) -> Result<Json> {
    let num = |x: f64| Json::Float((x * 1e5).round() / 1e5);
    let as_is = why.is_empty();
    let item = &list.items[0];
    let audio: Vec<&bdnav::Stream> = item.of(StreamKind::Audio).filter(|x| x.sub_path.is_none()).collect();
    let subs: Vec<&bdnav::Stream> = item.of(StreamKind::Subtitle).filter(|x| x.sub_path.is_none() && x.coding == 0x90).collect();
    let part = lead > 0.05 || sources[0].1.out.is_some();
    // (a part that is encoded is a clip with its own in and out, so that nothing of its neighbours shows; with several
    // sound tracks, which joined clips cannot have, the whole of what was cut out is the title)
    let joined = sources.len() > 1 || (part && !as_is && audio.len() < 2);
    let mut e = vec![("id".to_string(), s(id)), ("name".into(), Json::Str(format!("Title {}", w.number)))];
    if joined {
        let clips = sources.iter().map(|(p, t)| {
            let mut c = vec![("source", s(p))];
            if t.lead > 0.05 { c.push(("in", num(t.lead))); }
            if let Some(x) = t.out { c.push(("out", num(x))); }
            obj(c)
        }).collect();
        e.push(("clips".into(), Json::Arr(clips)));
    } else {
        e.push(("source".into(), s(&sources[0].0)));
    }
    let before = if joined { 0.0 } else { lead };
    let mut chapters: Vec<Json> = list.chapters().iter().map(|c| num(*c as f64 / TICK + before)).collect();
    if chapters.is_empty() {
        chapters.push(num(before));
    }
    e.push(("chapters".into(), Json::Arr(chapters)));
    if as_is {
        e.push(("transcode".into(), Json::Bool(false)));
    }
    if joined {
        return Ok(Json::Obj(e));
    }
    // (a stream's number is its place in the file, as ffprobe counts them)
    let place = |all: &[i64], pid: u16| all.iter().position(|p| *p == pid as i64).map(|k| k as i64);
    let (heard, seen) = (super::ready::sounds(file)?, super::ready::pictures(file)?);
    let pick = |given: &Option<Vec<(usize, Json)>>, n: usize| given.clone().unwrap_or_else(|| (0..n).map(|k| (k, Json::Bool(true))).collect());
    let lang = |x: &bdnav::Stream, given: &Json| match given {
        Json::Bool(true) => crate::bluray::lang2(&x.lang).map(s),
        Json::Str(l) if !l.is_empty() => Some(s(l)),
        _ => None,
    };
    let mut tracks = vec![];
    for (k, (n, given)) in pick(&w.audio, audio.len()).iter().enumerate() {
        let Some(x) = audio.get(*n) else { continue };
        let Some(at) = place(&heard, x.pid) else { continue };
        let mut t = vec![("source", s(&sources[0].0)), ("stream", Json::Int(at))];
        if let Some(l) = lang(x, given) { t.push(("lang", l)); }
        if k == 0 && audio.len() > 1 { t.push(("default", Json::Bool(true))); }
        tracks.push((obj(t), *x));
    }
    let of = |c: u8| !tracks.is_empty() && tracks.iter().all(|(_, x)| x.coding == c && x.rate == 1);
    let six = |x: &bdnav::Stream| if x.format == 1 || x.format == 3 { 2 } else { 6 };
    let alike = tracks.windows(2).all(|p| p[0].1.format == p[1].1.format);
    let sound = if of(0x81) && alike && tracks[0].1.format != 1 {
        Some(vec![("codec", s("ac3")), ("passthrough", Json::Bool(true)), ("channels", Json::Int(six(tracks[0].1)))])
    } else if of(0x80) {
        Some(vec![("codec", s("lpcm"))])
    } else if of(0x82) && alike {
        Some(vec![("codec", s("dts")), ("channels", Json::Int(six(tracks[0].1)))])
    } else if as_is && !tracks.is_empty() {
        Some(vec![("codec", s("ac3")), ("passthrough", Json::Bool(true)), ("channels", Json::Int(six(tracks[0].1)))])
    } else {
        None
    };
    if let Some(x) = sound { e.push(("audio".into(), obj(x))); }
    if !tracks.is_empty() { e.push(("audio_tracks".into(), Json::Arr(tracks.into_iter().map(|x| x.0).collect()))); }
    let mut shown = vec![];
    for (n, given) in pick(&w.subtitles, subs.len()) {
        let Some(x) = subs.get(n) else { continue };
        let Some(at) = place(&seen, x.pid) else { continue };
        let mut t = vec![("file", s(&sources[0].0)), ("stream", Json::Int(at + 1))];
        if let Some(l) = lang(x, &given) { t.push(("lang", l)); }
        shown.push(obj(t));
    }
    if !shown.is_empty() { e.push(("subtitles".into(), Json::Arr(shown))); }
    Ok(Json::Obj(e))
}

/// The titles put after the project's own, one leading to the next, as an import of a DVD has them.
fn chain(project: &mut Json, mut added: Vec<Json>) -> Result<()> {
    let ids: Vec<String> = added.iter().map(|t| t.get("id").map(Json::to_str).unwrap_or_default()).collect();
    for (t, next) in added.iter_mut().zip(ids.iter().skip(1)) {
        if let Json::Obj(o) = t {
            o.push(("end_action".into(), Json::Str(format!("title:{next}"))));
        }
    }
    let Some(Json::Arr(titles)) = at_mut(project, "titles") else { return refuse("bad_request", "titles is a list", vec![]) };
    titles.extend(added);
    if let (Some(Json::Obj(o)), Some(first)) = (at_mut(project, "disc"), ids.first()) {
        if !o.iter().any(|(k, v)| k == "first_play" && v.truthy()) {
            json::set(o, "first_play", Json::Str(format!("title:{first}")));
        }
    }
    Ok(())
}
