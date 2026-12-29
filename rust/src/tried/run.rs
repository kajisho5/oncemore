//! A disc is tried: opened, played through, read to its end, its pictures drawn, and the report kept beside the encoded
//! files. The report belongs to the disc's bytes: `job::find` gives it for those alone.

use std::time::UNIX_EPOCH;

use super::expect::{Alone, DvdPair, Expect};
use super::files::{Files, Kind};
use super::report::{self, MenuShown, Whole};
use super::walk::{walk, Pair, Spot, Walked};
use super::words::{say, Names, Weight};
use super::{dvdnav, judge, pictures, streams};
use crate::errors::{oncemore, Result};
use crate::json::{self, dumps, Json};
use crate::tools::Tools;

pub struct Want<'a> {
    pub path: &'a str,
    pub expect: Option<Expect>,
    pub source: &'a str,
    /// every picture decoded
    pub every: bool,
    /// the cache folder, without `tried`
    pub cache: &'a str,
}

/// How a job hears of it: the share done.
pub type GoOn<'a> = &'a mut dyn FnMut(f64) -> Result<()>;

/// `not_a_disc`
pub fn not_a_disc<T>(path: &str) -> Result<T> {
    oncemore("OncemoreError", format!("There is no DVD or Blu-ray in {path}."), vec![
        ("code", Json::str("not_a_disc")), ("params", Json::Obj(vec![("path".into(), Json::str(path))]))])
}

/// A folder given by its VIDEO_TS or BDMV is the folder above.
pub fn disc_path(path: &str) -> String {
    let p = path.trim_end_matches('/');
    let name = p.rsplit('/').next().unwrap_or("").to_uppercase();
    if matches!(name.as_str(), "VIDEO_TS" | "BDMV") && std::path::Path::new(p).is_dir() {
        return crate::pypath::dirname(&crate::pypath::abspath(p));
    }
    crate::pypath::abspath(p)
}

/// The number of the disc's bytes, as far as can be said without reading them all: sizes, times and numbers of the
/// files, the navigation files, and the first and last megabyte.
pub fn key_of(path: &str) -> Result<String> {
    use std::os::unix::fs::MetadataExt;
    let mut h = crate::sha256::Sha256::new();
    h.update(format!("tried {}\n", report::VERSION).as_bytes());
    let files = Files::open(path)?;
    let meta = |p: &str, name: &str, h: &mut crate::sha256::Sha256| -> Result<()> {
        let m = std::fs::metadata(p).map_err(|e| crate::pypath::os_error(&e, p))?;
        let t = m.modified().ok().and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map_or(0, |d| d.as_nanos());
        h.update(format!("{name}\0{}\0{t}\0{}\n", m.len(), m.ino()).as_bytes());
        Ok(())
    };
    match files.image_size() {
        Some(size) => {
            meta(path, "", &mut h)?;
            h.update(&files.read_image(0, size.min(1 << 20) as usize)?);
            let last = size.saturating_sub(1 << 20);
            h.update(&files.read_image(last, (size - last) as usize)?);
        }
        None => {
            for (name, _) in files.all("")? {
                if let Some(p) = files.local(&name) {
                    meta(&p.to_string_lossy(), &name, &mut h)?;
                }
            }
        }
    }
    for (name, size) in files.all("")? {
        let up = name.to_uppercase();
        if [".IFO", ".BDMV", ".MPLS", ".CLPI", ".BDM", ".MPL", ".CPI"].iter().any(|e| up.ends_with(e)) && size < 64 << 20 {
            h.update(&files.whole(&name, 64 << 20)?);
        }
    }
    Ok(h.hex()[..32].to_string())
}

pub fn folder_of(cache: &str, key: &str) -> String {
    format!("{}/tried/{key}", cache.trim_end_matches('/'))
}

/// A report by its number.
pub fn read(cache: &str, id: &str) -> Option<Json> {
    if id.len() != 32 || !id.bytes().all(|b| b.is_ascii_hexdigit()) {
        return None;
    }
    let text = std::fs::read_to_string(format!("{}/report.json", folder_of(cache, id))).ok()?;
    json::parse(&text).ok().filter(|r| r.get("version").is_some_and(|v| v.f() as i64 == report::VERSION))
}

pub(super) fn part<'g>(from: f64, to: f64, go_on: &'g mut dyn FnMut(f64) -> Result<()>) -> impl FnMut(f64) -> Result<()> + 'g {
    move |s| {
        crate::tools::check_cancelled()?;
        go_on(from + (to - from) * s.clamp(0.0, 1.0))
    }
}

pub struct Tried {
    pub walked: Walked,
    pub judged: judge::Judged,
    pub menus: Vec<MenuShown>,
    pub first: Spot,
    pub facts: streams::Facts,
    pub names: Names,
    pub kind_name: String,
    pub rules: Option<judge::Rules>,
    pub kind: &'static str,
}

fn dvd(files: &Files, e: Option<&Expect>, go_on: GoOn) -> Result<Tried> {
    let nav = dvdnav::read(files)?;
    let names = e.map_or_else(|| Alone::names(&nav), Expect::names);
    let mut menus = vec![];
    let (walked, first) = match e {
        Some(e) => {
            let mut pair = DvdPair::new(files, &nav, e);
            pair.start();
            let first = pair.spot();
            let mut w = walk(&mut pair, &names, &e.spots(), &mut part(0.0, 0.03, go_on))?;
            w.noted(&names, true);
            over_titles(files, &nav, e, &mut pair, &names, &mut w)?;
            for m in &e.project.menus {
                let chain = judge::menu_chain(&nav, 1, if m.buttons_at_loop { m.loop_pgc } else { m.number } as u16);
                let vob = dvdnav::vob(files, dvdnav::Area::SetMenu(1))?;
                let lit = match (chain, &vob) { (Some(c), Some(v)) => dvdnav::buttons(files, v, c, 0)?.and_then(|n| n.1.highlight), _ => None };
                let v = nav.sets.first().map(|s| s.menu_streams.video);
                let (w, h) = v.map_or((720.0, 480.0), |v| (v.width as f64, v.height as f64));
                let buttons = m.buttons.iter().zip(lit.iter().flat_map(|h| &h.buttons)).map(|(b, r)| {
                    let (x, y) = (r.left as f64 / w * 100.0, r.top as f64 / h * 100.0);
                    (b.id.clone(), [x, y, (r.right as f64 + 1.0) / w * 100.0 - x, (r.bottom as f64 + 1.0) / h * 100.0 - y])
                }).collect();
                menus.push(MenuShown { id: m.id.clone(), name: names.menu(&m.id), picture: Some(format!("m-{}", m.number)), buttons });
            }
            (w, first)
        }
        None => {
            let mut pair = Alone::new(files, &nav);
            pair.start();
            let first = pair.spot();
            let mut w = walk(&mut pair, &names, &Alone::spots(&nav), &mut part(0.0, 0.03, go_on))?;
            w.noted(&names, false);
            (w, first)
        }
    };
    let facts = streams::read(files, &judge::ask_dvd(&nav, e), false, &mut part(0.03, 0.95, go_on))?;
    let mut judged = judge::dvd(files, &nav, &facts, e, &names)?;
    for n in &nav.notes {
        judged.add("try_broken", Weight::Fault, Default::default(), say(format!("{n}."), format!("{n}。")));
    }
    Ok(Tried { walked, judged, menus, first, facts, names, kind_name: "DVD".into(), rules: judge::rules(Kind::Dvd, "", false), kind: "dvd" })
}

/// The buttons over a title's picture: each is pressed in the middle of its time.
fn over_titles(files: &Files, nav: &dvdnav::Dvd, e: &Expect, pair: &mut DvdPair, names: &Names, w: &mut Walked) -> Result<()> {
    for t in e.project.titles.iter().filter(|t| !t.buttons.is_empty()) {
        let Some(set) = nav.sets.iter().find(|s| s.number as i64 == t.titleset) else { continue };
        let Some(vob) = dvdnav::vob(files, dvdnav::Area::Titles(set.number))? else { continue };
        let Some(chain) = set.chapters.get(t.number as usize - 1).and_then(|c| set.chains.get(c.first()?.0 as usize - 1)) else { continue };
        // (all its navigation packs, with the time each begins)
        let mut packs = vec![];
        let mut at = 0.0;
        for c in judge::cells_of(&chain.chain, 0) {
            let c = &chain.chain.cells[c];
            let mut s = c.first;
            loop {
                let n = vob.nav(files, s)?;
                let (next, long) = (n.next, n.end.wrapping_sub(n.start) as f64 / 90000.0);
                packs.push((at, n));
                at += long;
                match next.and_then(|x| s.checked_add(x)) {
                    Some(x) if x > s && x <= c.last_vobu => s = x,
                    _ => break,
                }
            }
        }
        for b in &t.buttons {
            let end = b.end.unwrap_or(at).min(at);
            let time = (b.start + end) / 2.0;
            let seen: Vec<_> = t.buttons.iter().filter(|x| x.start <= time && x.end.is_none_or(|e| time < e)).collect();
            let Some(k) = seen.iter().position(|x| x.id == b.id) else { continue };
            let i = packs.partition_point(|p| p.0 <= time).saturating_sub(1);
            let there = packs.get(i).and_then(|p| p.1.highlight.as_ref()).and_then(|h| h.buttons.get(k));
            let o = match there {
                Some(d) => pair.title_button(&t.id, k + 1, time, &d.command),
                None => super::walk::Outcome::NoPlace(format!("button {}", b.id.to_str())),
            };
            w.keys += 1;
            w.over_title(names, &t.id, &b.id.to_str(), time, &o);
        }
    }
    Ok(())
}

/// All that is said of a disc before its pictures are drawn, for the tests of damaged ones (`show.rs`).
pub(super) fn judged(files: &Files, e: Option<&Expect>) -> Result<judge::Judged> {
    let Some((kind, folder)) = files.discs().first().cloned() else { return not_a_disc("") };
    let mut go = |_: f64| Ok(());
    let mut t = match kind {
        Kind::Dvd => dvd(files, e, &mut go)?,
        _ => super::bdrun::bluray(files, kind, &folder, e, &mut go)?,
    };
    if files.image_size().is_none() {
        judge::disc(&mut t.judged, files, "", kind, t.rules.as_ref())?;
    }
    Ok(t.judged)
}

/// The whole check; the report, with its number and where it is kept.
pub fn check(t: &mut Tools, w: &Want, go_on: GoOn) -> Result<Json> {
    let path = disc_path(w.path);
    let files = Files::open(&path)?;
    let Some((kind, folder)) = files.discs().first().cloned() else { return not_a_disc(&path) };
    files.refuse_protected()?;
    let key = key_of(&path)?;
    let e = w.expect.as_ref();
    let mut tried = match kind {
        Kind::Dvd => dvd(&files, e, go_on)?,
        _ => super::bdrun::bluray(&files, kind, &folder, e, go_on)?,
    };
    judge::disc(&mut tried.judged, &files, &path, kind, tried.rules.as_ref())?;
    if e.is_none() {
        tried.judged.add("try_no_project", Weight::Note, Default::default(),
                         say("Not compared with a project: this disc was opened by itself.", "ディスクだけを開いたので、プロジェクトとは比べていません。"));
    } else if e.is_some_and(|e| e.made.is_none()) {
        tried.judged.unseen(("whether each title holds the film that was encoded for it", "各タイトルの映像がエンコードしたものかどうか"),
                            ("only right after a build", "ビルドの直後だけ分かります"));
    }
    if tried.rules.is_none() {
        tried.judged.unseen(("the limits of this kind of disc", "この種類のディスクの上限"), ("they are not known here", "ここでは分かりません"));
    }
    let folder = folder_of(w.cache, &key);
    let _ = std::fs::remove_dir_all(&folder);
    let mut shots = std::mem::take(&mut tried.judged.shots);
    let left = pictures::thin(&mut shots);
    if left > 0 {
        tried.judged.unseen((&format!("the pictures of {left} chapters"), &format!("{left} 個のチャプターの映像")), ("there are too many", "数が多いため"));
    }
    let failed = pictures::draw(t, &files, &shots, &folder, &mut part(0.95, if w.every { 0.96 } else { 1.0 }, go_on))?;
    if !failed.is_empty() {
        tried.judged.unseen((&format!("{} pictures", failed.len()), &format!("{} 枚の映像", failed.len())), ("they could not be drawn", "画像にできませんでした"));
    }
    if w.every {
        super::every::look(t, &files, &path, kind, &mut tried.judged, &mut part(0.96, 1.0, go_on))?;
    } else {
        tried.judged.unseen(("whether every picture in between is without damage", "途中のすべての映像に傷みがないか"),
                            ("only the first, the last and each chapter's were opened", "最初と最後と各チャプターの映像だけを開きました"));
    }
    tried.judged.unseen(("how it sounds", "音がどう聞こえるか"), ("a program cannot hear", "プログラムでは確かめられません"));
    tried.judged.unseen(("how your player behaves", "お使いのプレーヤーでの動き"), ("players have their own ways", "プレーヤーごとに違います"));
    if !tried.menus.is_empty() {
        tried.judged.unseen(("a menu's moving picture after its beginning", "メニューの動く背景の途中"), ("only its first picture was opened", "最初の映像だけを開きました"));
    }
    if key_of(&path)? != key {
        return oncemore("OncemoreError", "The disc image changed while it was read.", vec![("code", Json::str("try_changed")), ("params", Json::Obj(vec![]))]);
    }
    let size = files.image_size().unwrap_or(tried.facts.bytes);
    let there = shots.iter().map(|s| s.key.clone()).filter(|k| !failed.contains(k)).collect();
    let whole = Whole {
        path: &path, kind: tried.kind, kind_name: tried.kind_name.clone(), size, names: &tried.names, compared: e.is_some(),
        walked: tried.walked, judged: tried.judged, menus: tried.menus, first: tried.first, pictures: there,
    };
    let mut r = whole.json(w.source != "build");
    if let Json::Obj(o) = &mut r {
        o.insert(1, ("id".into(), Json::str(&key)));
        let project = e.map(|e| &e.project.path);
        o.push(("project".into(), project.map_or(Json::Null, |p| Json::str(p))));
        o.push(("every_picture".into(), Json::Bool(w.every)));
        let source = if project.is_some() { w.source } else { "alone" };
        let checked = crate::gui::sys::now_iso();
        let (en, ja) = match source {
            "current" => ("Open project", "開いているプロジェクト"),
            "previous" => ("Project from the previous check", "前回の検査で使ったプロジェクト"),
            "build" => ("Project at build time", "作成時のプロジェクト"),
            "alone" => ("Disc alone", "ディスク単体"),
            _ => ("Selected project", "指定したプロジェクト"),
        };
        let file = project.map(|p| format!(" · {p}")).unwrap_or_default();
        o.push(("comparison_source".into(), Json::str(source)));
        o.push(("checked_at".into(), Json::str(&checked)));
        o.push(("comparison".into(), say(format!("{en}{file} · Checked {checked}"), format!("{ja}{file} · 検査日時 {checked}")).json()));
    }
    crate::pyos::makedirs(&folder, true)?;
    // (the project as it was: a second try is held against it, and the page says when it has changed since)
    if let Some(t) = e.and_then(|e| e.text.as_ref()) {
        let p = format!("{folder}/project.json");
        std::fs::write(&p, t).map_err(|e| crate::pypath::os_error(&e, &p))?;
    }
    let sums = Json::Arr(tried.facts.sums.iter().map(|(p, n, v)| Json::Obj(vec![
        ("name".into(), Json::str(p)), ("size".into(), Json::Int(*n as i64)),
        ("pieces".into(), Json::Arr(v.iter().map(|x| Json::Str(format!("{x:016x}"))).collect())),
    ])).collect());
    for (name, v) in [("files.json", &sums), ("report.json", &r)] {
        let p = format!("{folder}/{name}");
        std::fs::write(&p, dumps(v)).map_err(|e| crate::pypath::os_error(&e, &p))?;
    }
    Ok(r)
}
