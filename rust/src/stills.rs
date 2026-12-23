//! Pictures from the videos for menus: finding twelve good ones, a small copy of one to measure, and the file a menu
//! shows (DECISIONS §494). No model of any kind: brightness, sharpness, colours, how alike two are, and what moves
//! only for a moment (a blink, a flash).
//!
//! Every number is in this file, in `find` and in the constants under it.

use std::sync::Mutex;

use crate::errors::Result;
use crate::json::{self, Json};
use crate::looks::{self, Img};
use crate::model::{Project, Title};
use crate::build::{dirname, join};
use crate::pyos;
use crate::work::Cx;
use crate::{encode, menu, sha256, tools};

/// Of the measures: another number makes every kept answer be looked for again
const VERSION: &str = "stills 2";
const FIRST: (usize, usize) = (320, 180);
const NEAR: (usize, usize) = (480, 270);
/// How many places one ffmpeg looks at
const BATCH: usize = 12;
const DARKEST: f64 = 28.0;
const BRIGHTEST: f64 = 225.0;
const LEAST_SPREAD: f64 = 40.0;
const MOST_FLAT: f64 = 0.55;
const LEAST_SHARP: f64 = 0.04;
/// A title that is soft all through (hills in the mist, an old tape) gives its sharpest, down to this
const SOFTEST: f64 = 0.012;
pub const MOST: usize = 12;

pub fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// What was seen at one place of a title
#[derive(Clone, Debug)]
pub struct Seen {
    pub time: f64,
    pub sharp: f64,
    pub mean: f64,
    pub chroma: f64,
    pub skin: f64,
    pub chosen: bool,
    pub desc: Vec<f64>,
}

/// A picture found
#[derive(Clone, Debug)]
pub struct Still {
    pub title: String,
    pub time: f64,
    pub score: f64,
    pub look: Look,
}

/// A small copy of one picture and the part of it that is not a black bar
#[derive(Clone, Debug, Default)]
pub struct Look {
    pub img: Img,
    pub inside: [f64; 4],
}

impl Still {
    pub fn to_json(&self) -> Json {
        let b = &self.look.inside;
        obj(vec![
            ("title", Json::str(&self.title)),
            ("time", Json::Float(self.time)),
            ("score", Json::Float((self.score * 1000.0).round() / 1000.0)),
            ("ratio", Json::Float((1000.0 * b[2] * self.look.img.w as f64 / (b[3] * self.look.img.h as f64)).round() / 1000.0)),
            ("box", Json::Arr(b.iter().map(|v| Json::Float(*v)).collect())),
        ])
    }
}

/// A title as it is played: its clips' lengths known, and how long it is. None: it has no picture.
pub struct Played {
    pub title: Title,
    pub length: f64,
}

pub fn played(cx: &Cx, p: &Project, t: &Title) -> Option<Played> {
    let mut t = t.clone();
    if let Some(show) = &t.slideshow {
        let length = show.slides.iter().map(|s| s.duration).sum();
        return (length > 0.0).then_some(Played { title: t, length });
    }
    let length = if t.clips.is_empty() {
        let info = cx.probe(t.source.as_deref()?).ok()?;
        if !info.get("has_video").is_some_and(Json::truthy) {
            return None;
        }
        info.get("duration").map_or(0.0, Json::f)
    } else {
        crate::clips::resolve(&mut t, p.disc.fps(), &mut |f: &Json| cx.probe_j(f)).ok()?
    };
    (length > 0.0).then_some(Played { title: t, length })
}

/// The file and the time in it the disc shows at `time` (a slideshow: the photo)
fn source_at(t: &Title, time: f64) -> Option<(String, f64)> {
    if let Some(show) = &t.slideshow {
        let mut end = 0.0;
        for s in &show.slides {
            end += s.duration;
            if time < end {
                return s.image.clone().map(|i| (i, 0.0));
            }
        }
        return show.slides.last().and_then(|s| s.image.clone()).map(|i| (i, 0.0));
    }
    let (file, at) = menu::source_at(t, time);
    file.map(|f| (f, at))
}

fn is_photo(path: &str) -> bool {
    let low = path.to_lowercase();
    [".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".tga", ".gif", ".heic"].iter().any(|e| low.ends_with(e))
}

/// What is done to a source's picture before anything else, the same for finding, for the cards and for the file:
/// colour made ordinary, and two fields made one picture. (`bwdif` as it comes gives two pictures for one.)
pub fn pre(t: &mut tools::Tools, title: &Title, info: &Json) -> Result<String> {
    let mut v: Vec<String> = vec![];
    // (an HD video that does not say its colours: as the disc takes it, §500)
    if !encode::untagged(info).is_empty() {
        v.push(encode::untagged(info).trim_end_matches(',').to_string());
    }
    if info.get("hdr").is_some_and(Json::truthy) && title.tone_map != Json::Bool(false) {
        v.push(encode::tone_map_filter(t, info)?);
    }
    let scan = title.scan.as_str().unwrap_or("");
    if info.get("interlaced").is_some_and(Json::truthy) && scan != "progressive" {
        v.push("bwdif=mode=send_frame".into());
    }
    v.push("scale=w='trunc(iw*sar/2)*2':h=ih,setsar=1".into());
    Ok(v.join(","))
}

fn input(path: &str, at: f64, keys: bool) -> Vec<String> {
    let mut v: Vec<String> = vec![];
    if !is_photo(path) {
        v.extend(["-threads", "2"].map(String::from));
        if keys {
            v.extend(["-noaccurate_seek", "-skip_frame", "nokey"].map(String::from));
        }
        v.extend(["-ss".to_string(), crate::py::fixed(at.max(0.0), 3)]);
    }
    v.extend(["-i".to_string(), path.to_string()]);
    v
}

fn ffmpeg(cx: &Cx, args: &[String]) -> Result<Vec<u8>> {
    cx.tools(|t| {
        let mut cmd = vec![t.find("ffmpeg").unwrap_or_else(|| "ffmpeg".into())];
        cmd.extend(["-hide_banner", "-nostdin", "-v", "error"].map(String::from));
        cmd.extend(args.iter().cloned());
        let (rc, out, _) = tools::capture(t.host, &cmd, false, Some(Json::Int(120)))?;
        Ok(if rc == 0 { out } else { vec![] })
    })
}

/// One place to look at
#[derive(Clone, Debug)]
struct Place {
    time: f64,
    file: String,
    at: f64,
    chosen: bool,
}

fn fitted(w: usize, h: usize) -> String {
    format!("scale={w}:{h}:force_original_aspect_ratio=decrease:flags=area,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=rgb24")
}

/// The pictures of some places, small; None for one that could not be read
fn first_look(cx: &Cx, t: &Title, places: &[Place]) -> Result<Vec<Option<Img>>> {
    let size = FIRST.0 * FIRST.1 * 3;
    let ask = |some: &[Place]| -> Result<Vec<u8>> {
        let (mut args, mut graph, mut heads) = (vec![], String::new(), String::new());
        for (k, p) in some.iter().enumerate() {
            args.extend(input(&p.file, p.at, true));
            let info = cx.probe(&p.file)?;
            let pre = cx.tools(|tl| pre(tl, t, &info))?;
            graph += &format!("[{k}:v:0]trim=end_frame=1,setpts=PTS-STARTPTS,{pre},{}[v{k}];", fitted(FIRST.0, FIRST.1));
            heads += &format!("[v{k}]");
        }
        graph += &format!("{heads}concat=n={}:v=1[o]", some.len());
        args.extend(["-filter_complex".into(), graph, "-map".into(), "[o]".into()]);
        args.extend(["-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"].map(String::from));
        ffmpeg(cx, &args)
    };
    let img = |d: &[u8]| Img { w: FIRST.0, h: FIRST.1, rgb: d.to_vec() };
    // (one that cannot even be asked about must not take the others with it)
    let all = match ask(places) {
        Ok(d) => d,
        Err(e) if e.kind == "Cancelled" => return Err(e),
        Err(_) => vec![],
    };
    if all.len() == size * places.len() {
        return Ok(all.chunks(size).map(|d| Some(img(d))).collect());
    }
    places
        .iter()
        .map(|p| {
            tools::check_cancelled()?;
            Ok(match ask(std::slice::from_ref(p)) {
                Ok(d) if d.len() == size => Some(img(&d)),
                Err(e) if e.kind == "Cancelled" => return Err(e),
                _ => None,
            })
        })
        .collect()
}

/// The part of the picture that is not black at its edges, in fractions
fn inside(img: &Img) -> [f64; 4] {
    let line = |n: usize, m: usize, at: &dyn Fn(usize, usize) -> [u8; 3]| {
        let dark = |i: usize| (0..m).all(|j| looks::luma(at(i, j)) < 20.0);
        let a = (0..n).find(|i| !dark(*i));
        a.map(|a| (a, (a..n).rev().find(|i| !dark(*i)).unwrap() + 1))
    };
    let (Some((y0, y1)), Some((x0, x1))) = (line(img.h, img.w, &|y, x| img.px(x, y)), line(img.w, img.h, &|x, y| img.px(x, y))) else {
        return [0.0, 0.0, 1.0, 1.0];
    };
    let (w, h) = (img.w as f64, img.h as f64);
    [x0 as f64 / w, y0 as f64 / h, (x1 - x0) as f64 / w, (y1 - y0) as f64 / h]
}

/// What is counted of a picture. None: not one to show (black, white, a fade, an empty screen, or less sharp than
/// `least`: out of focus)
fn measure(img: &Img, time: f64, chosen: bool, least: f64) -> Option<Seen> {
    let (x0, y0, x1, y1) = img.part(inside(img));
    if x1 - x0 < 32 || y1 - y0 < 32 {
        return None;
    }
    let mut hist = [0usize; 256];
    let (mut sum, mut chroma, mut skin, mut n) = (0f64, 0f64, 0usize, 0usize);
    let mut desc = vec![0f64; 48];
    let mut cells = [0usize; 16];
    for y in y0..y1 {
        for x in x0..x1 {
            let p = img.px(x, y);
            let l = looks::luma(p);
            hist[l.round() as usize] += 1;
            sum += l;
            n += 1;
            if (x + y) % 2 == 0 {
                let lab = looks::oklab([p[0] as f64, p[1] as f64, p[2] as f64]);
                chroma += 2.0 * (lab[1] * lab[1] + lab[2] * lab[2]).sqrt();
                skin += 2 * looks::is_skin(lab) as usize;
                let c = (y - y0) * 4 / (y1 - y0) * 4 + (x - x0) * 4 / (x1 - x0);
                cells[c] += 1;
                for i in 0..3 {
                    desc[c * 3 + i] += lab[i];
                }
            }
        }
    }
    for c in 0..16 {
        for i in 0..3 {
            desc[c * 3 + i] = (desc[c * 3 + i] / cells[c].max(1) as f64 * 10000.0).round() / 10000.0;
        }
    }
    let n = n as f64;
    let at = |share: f64| {
        let mut left = share * n;
        hist.iter().position(|c| {
            left -= *c as f64;
            left <= 0.0
        }).unwrap_or(255) as f64
    };
    let (mean, spread) = (sum / n, at(0.95) - at(0.05));
    let common = (0..256).max_by_key(|i| (hist[*i], 255 - i)).unwrap_or(0);
    let flat = (common.saturating_sub(3)..=(common + 3).min(255)).map(|i| hist[i]).sum::<usize>() as f64 / n;
    let sharp = sharpness(img, (x0, y0, x1, y1)) / spread.max(1.0);
    let bad = mean < DARKEST || mean > BRIGHTEST || spread < LEAST_SPREAD || flat > MOST_FLAT || sharp < least;
    if bad && !chosen {
        return None;
    }
    Some(Seen { time, sharp, mean, chroma: chroma / n, skin: skin as f64 / n, chosen, desc })
}

/// Of a title's pictures those in focus; where none is, the title is soft, and its sharpest are what there is
fn in_focus(mut v: Vec<Seen>) -> Vec<Seen> {
    let best = v.iter().map(|s| s.sharp).fold(0.0, f64::max);
    let least = if best >= LEAST_SHARP { LEAST_SHARP } else { SOFTEST.max(0.6 * best) };
    v.retain(|s| s.chosen || s.sharp >= least);
    v
}

/// The strongest edges of its parts: the 90th percentile of the mean |Laplacian| of blocks of 20 x 15
fn sharpness(img: &Img, (x0, y0, x1, y1): (usize, usize, usize, usize)) -> f64 {
    let step = |x: usize, y: usize| looks::luma(img.px(x, y));
    let mut blocks = vec![];
    let (bw, bh) = (20, 15);
    let mut y = y0;
    while y + bh <= y1 {
        let mut x = x0;
        while x + bw <= x1 {
            let mut v = 0.0;
            for j in y.max(1)..(y + bh).min(img.h - 1) {
                for i in x.max(1)..(x + bw).min(img.w - 1) {
                    v += (4.0 * step(i, j) - step(i - 1, j) - step(i + 1, j) - step(i, j - 1) - step(i, j + 1)).abs();
                }
            }
            blocks.push(v / (bw * bh) as f64);
            x += bw;
        }
        y += bh;
    }
    blocks.sort_by(f64::total_cmp);
    blocks.get(blocks.len().saturating_sub(1) * 9 / 10).copied().unwrap_or(0.0)
}

// -- what is kept -----------------------------------------------------------------------------

pub fn folder(base_dir: &str) -> String {
    let base = crate::settings::cache_dir(&crate::settings::ProcessEnv, base_dir).unwrap_or_else(|_| join(base_dir, ".oncemore-cache"));
    join(&base, "stills")
}

fn sign(parts: &[String]) -> String {
    let mut h = sha256::Sha256::new();
    for x in parts {
        h.update(x.as_bytes());
        h.update(b"\0");
    }
    h.hex()
}

/// What the pictures of a title depend on
pub fn title_key(t: &Title) -> String {
    let mut files: Vec<String> = t.clips.iter().filter_map(|c| c.source.clone()).collect();
    files.extend(t.source.clone());
    files.extend(t.slideshow.iter().flat_map(|s| s.slides.iter().filter_map(|x| x.image.clone())));
    let stamp = |f: &String| {
        std::fs::metadata(f).map_or("gone".to_string(), |m| {
            let at = m.modified().ok().and_then(|x| x.duration_since(std::time::UNIX_EPOCH).ok()).map_or(0, |d| d.as_nanos());
            format!("{f} {} {at}", m.len())
        })
    };
    let slides = t.slideshow.as_ref().map(|s| s.slides.iter().map(|x| x.duration).collect::<Vec<_>>());
    let mut parts = vec![VERSION.to_string(), format!("{:?} {:?} {:?} {:?} {:?} {:?}", t.clips, t.chapters, t.chapter_posters, t.scan, t.tone_map, slides)];
    parts.extend(files.iter().map(stamp));
    sign(&parts)
}

pub fn keep(path: &str, data: &[u8]) {
    let dir = dirname(path);
    // (a cache: when it cannot be written the answer is right all the same)
    if std::fs::create_dir_all(&dir).is_ok() {
        // (two may write the same one at a time: each its own file, then the name)
        static N: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
        let part = format!("{path}.{}-{}.part", std::process::id(), N.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
        if std::fs::write(&part, data).is_ok() {
            let _ = std::fs::rename(&part, path);
        }
    }
}

fn numbers(v: &Json, k: &str) -> Vec<f64> {
    v.get(k).and_then(Json::as_arr).map(|a| a.iter().map(Json::f).collect()).unwrap_or_default()
}

fn seen_json(s: &Seen) -> Json {
    obj(vec![
        ("time", Json::Float(s.time)),
        ("sharp", Json::Float(s.sharp)),
        ("mean", Json::Float(s.mean)),
        ("chroma", Json::Float(s.chroma)),
        ("skin", Json::Float(s.skin)),
        ("chosen", Json::Bool(s.chosen)),
        ("desc", Json::Arr(s.desc.iter().map(|v| Json::Float(*v)).collect())),
    ])
}

fn seen_of(v: &Json) -> Seen {
    let f = |k: &str| v.get(k).map_or(0.0, Json::f);
    Seen { time: f("time"), sharp: f("sharp"), mean: f("mean"), chroma: f("chroma"), skin: f("skin"), chosen: v.get("chosen").is_some_and(Json::truthy), desc: numbers(v, "desc") }
}

// -- finding -----------------------------------------------------------------------------------

/// Where to look in a title: the middles of `n` equal parts, a chapter's chosen picture, and each chapter's start
fn places(t: &Played, n: usize, offset: f64) -> Vec<Place> {
    let (from, to) = (t.length * 0.02, t.length * 0.96);
    let mut at: Vec<(f64, bool)> = vec![];
    if let Some(show) = &t.title.slideshow {
        let mut s = 0.0;
        for x in show.slides.iter().take(60) {
            at.push((s + x.duration / 2.0, false));
            s += x.duration;
        }
    } else {
        at.extend((0..n).map(|k| (from + (to - from) * (k as f64 + 0.5) / n as f64, false)));
        let chapters = t.title.chapters.iter().take(40).enumerate();
        at.extend(chapters.map(|(i, c)| match t.title.chapter_posters.get(i).copied().flatten() {
            Some(x) => (x, true),
            None => ((c + offset).min(t.length - 0.1), false),
        }));
    }
    at.retain(|(x, _)| *x >= 0.0 && *x < t.length);
    at.sort_by(|a, b| a.0.total_cmp(&b.0).then(b.1.cmp(&a.1)));
    at.dedup_by(|b, a| (a.0 - b.0).abs() < 0.5 && !b.1);
    at.iter()
        .filter_map(|(time, chosen)| {
            let time = (time * 1000.0).round() / 1000.0;
            source_at(&t.title, time).map(|(file, at)| Place { time, file, at, chosen: *chosen })
        })
        .collect()
}

/// `f` over the items, some at a time, the answers in order; the first refusal ends it
fn side_by_side<T: Sync, R: Send>(items: &[T], hands: usize, f: impl Fn(&T) -> Result<R> + Sync) -> Result<Vec<R>> {
    let next = Mutex::new(0usize);
    let out: Mutex<Vec<(usize, Result<R>)>> = Mutex::new(vec![]);
    let token = tools::current_token();
    std::thread::scope(|s| {
        for _ in 0..hands.min(items.len()).max(1) {
            s.spawn(|| {
                tools::cancellable(token.clone(), || loop {
                    let k = {
                        let mut n = next.lock().unwrap();
                        *n += 1;
                        *n - 1
                    };
                    if k >= items.len() || out.lock().unwrap().iter().any(|(_, r)| r.is_err()) {
                        return;
                    }
                    let r = tools::check_cancelled().and_then(|_| f(&items[k]));
                    out.lock().unwrap().push((k, r));
                })
            });
        }
    });
    let mut v = out.into_inner().unwrap();
    v.sort_by_key(|(k, _)| *k);
    v.into_iter().map(|(_, r)| r).collect()
}

/// Up to twelve pictures of the disc, the best first: sharp, neither dark nor empty, not alike, from all over it.
/// `quick`: without the second look that keeps a blink out. `only`: titles (none: all).
pub fn find(cx: &Cx, p: &Project, only: &[String], quick: bool) -> Result<Vec<Still>> {
    let titles: Vec<&Title> = p.titles.iter().filter(|t| only.is_empty() || only.contains(&t.id)).collect();
    let shown: Vec<Played> = side_by_side(&titles, 4, |t| Ok(played(cx, p, t)))?.into_iter().flatten().collect();
    if shown.is_empty() {
        return Ok(vec![]);
    }
    let dir = folder(&p.base_dir);
    let all: f64 = shown.iter().map(|t| t.length.sqrt()).sum();
    let share = |t: &Played| if shown.len() > 16 { 3 } else { ((48.0 * t.length.sqrt() / all).round() as usize).max(3) };
    // the first look: what is kept of an earlier one, and the rest in batches
    let mut seen: Vec<Vec<Seen>> = vec![vec![]; shown.len()];
    let mut asked: Vec<(usize, Vec<Place>)> = vec![];
    let mut files = vec![];
    for (i, t) in shown.iter().enumerate() {
        // (the share depends on the other titles: a title added must not have the others looked at again)
        let n = share(t).next_power_of_two();
        let file = join(&dir, &format!("{}.json", sign(&[title_key(&t.title), n.to_string(), crate::py::fixed(p.disc.thumbnail_offset, 3)])));
        match std::fs::read_to_string(&file).ok().and_then(|x| json::parse(&x).ok()) {
            Some(Json::Arr(v)) => seen[i] = v.iter().map(seen_of).collect(),
            _ => {
                asked.extend(places(t, n, p.disc.thumbnail_offset).chunks(BATCH).map(|c| (i, c.to_vec())));
                files.push((i, file));
            }
        }
    }
    for ((i, _), found) in asked.iter().zip(side_by_side(&asked, 2, |(i, places)| {
        let imgs = first_look(cx, &shown[*i].title, places)?;
        Ok(places.iter().zip(imgs).filter_map(|(p, img)| measure(&img?, p.time, p.chosen, 0.0)).collect::<Vec<Seen>>())
    })?) {
        seen[*i].extend(found);
    }
    for (i, _) in &files {
        seen[*i] = in_focus(std::mem::take(&mut seen[*i]));
    }
    for (i, file) in files {
        keep(&file, json::dumps(&Json::Arr(seen[i].iter().map(seen_json).collect())).as_bytes());
    }
    choose(cx, p, &shown, &seen, quick)
}

/// The greedy choice: the best, then what is good and unlike those taken, each title before a third of another
fn choose(cx: &Cx, p: &Project, shown: &[Played], seen: &[Vec<Seen>], quick: bool) -> Result<Vec<Still>> {
    let mut sharps: Vec<f64> = seen.iter().flatten().map(|s| s.sharp).collect();
    sharps.sort_by(f64::total_cmp);
    let rank = |v: f64| sharps.partition_point(|x| *x < v) as f64 / sharps.len().max(2).saturating_sub(1) as f64;
    let score = |s: &Seen| {
        0.40 * rank(s.sharp)
            + 0.20 * (1.0 - (s.mean - 115.0).abs() / 115.0)
            + 0.15 * (s.chroma / 0.12).min(1.0)
            + if (0.03..=0.35).contains(&s.skin) { 0.15 } else { 0.0 }
            + if s.chosen { 0.10 } else { 0.0 }
    };
    let mut left: Vec<(usize, &Seen, f64)> = seen.iter().enumerate().flat_map(|(i, v)| v.iter().map(move |s| (i, s))).map(|(i, s)| (i, s, score(s))).collect();
    let mut taken: Vec<(usize, Vec<f64>, Still)> = vec![];
    while taken.len() < MOST && !left.is_empty() {
        // (three at a time are looked at closely: those chosen next to each other)
        let mut round: Vec<(usize, &Seen, f64)> = vec![];
        while round.len() < 4 && taken.len() + round.len() < MOST {
            let of = |i: usize| taken.iter().filter(|t| t.0 == i).count() + round.iter().filter(|t| t.0 == i).count();
            let descs: Vec<&Vec<f64>> = taken.iter().map(|t| &t.1).chain(round.iter().map(|t| &t.1.desc)).collect();
            let waits = (0..shown.len()).any(|i| of(i) == 0 && left.iter().any(|l| l.0 == i));
            let mut best: Option<(usize, f64)> = None;
            for (k, (i, s, v)) in left.iter().enumerate() {
                let near = taken.iter().filter(|t| t.0 == *i).map(|t| t.2.time).chain(round.iter().filter(|r| r.0 == *i).map(|r| r.1.time)).any(|x| (x - s.time).abs() < 0.03 * shown[*i].length);
                if near || (of(*i) >= 2 && waits) {
                    continue;
                }
                let apart = descs.iter().map(|d| alike(d, &s.desc)).fold(1.0f64, f64::min);
                if !descs.is_empty() && apart < 0.02 {
                    continue;
                }
                let v = v + 0.6 * (apart / 0.12).min(1.0);
                if best.is_none_or(|b| v > b.1) {
                    best = Some((k, v));
                }
            }
            let Some((k, _)) = best else { break };
            round.push(left.remove(k));
        }
        if round.is_empty() {
            break;
        }
        let looked = side_by_side(&round, 4, |(i, s, _)| confirm(cx, p, &shown[*i], s, quick))?;
        for ((i, s, v), found) in round.into_iter().zip(looked) {
            if let Some((time, look)) = found {
                taken.push((i, s.desc.clone(), Still { title: shown[i].title.id.clone(), time, score: v, look }));
            }
        }
    }
    let mut out: Vec<Still> = taken.into_iter().map(|t| t.2).collect();
    out.sort_by(|a, b| b.score.total_cmp(&a.score).then(a.time.total_cmp(&b.time)));
    Ok(out)
}

fn alike(a: &[f64], b: &[f64]) -> f64 {
    let d: f64 = a.chunks(3).zip(b.chunks(3)).map(|(x, y)| x.iter().zip(y).map(|(p, q)| (p - q).powi(2)).sum::<f64>().sqrt()).sum();
    d / 16.0
}

/// The picture at that place itself (the first look sees the key frame before it), and not in the middle of a blink:
/// of the second round it the sharpest picture that has nothing in it the others lack.
fn confirm(cx: &Cx, p: &Project, t: &Played, s: &Seen, quick: bool) -> Result<Option<(f64, Look)>> {
    let single = quick || s.chosen || t.title.slideshow.is_some();
    let file = join(&folder(&p.base_dir), &format!("{}.json", sign(&[title_key(&t.title), crate::py::fixed(s.time, 3), single.to_string()])));
    if let Some(v) = std::fs::read_to_string(&file).ok().and_then(|x| json::parse(&x).ok()) {
        return match v.get("time") {
            Some(x) if x.truthy() => Ok(look(cx, p, t, x.f())?.map(|l| (x.f(), l))),
            _ => Ok(None),
        };
    }
    let found = if single {
        look(cx, p, t, s.time)?.filter(|l| s.chosen || measure(&l.img, s.time, false, focus(s)).is_some()).map(|l| (s.time, l))
    } else {
        second(cx, p, t, s)?
    };
    keep(&file, json::dumps(&obj(vec![("time", found.as_ref().map_or(Json::Null, |f| Json::Float(f.0)))])).as_bytes());
    Ok(found)
}

/// How sharp the picture at a place must be when it is looked at closely: as the first look asked, or as soft as it was
fn focus(s: &Seen) -> f64 {
    LEAST_SHARP.min(0.6 * s.sharp)
}

fn second(cx: &Cx, p: &Project, t: &Played, s: &Seen) -> Result<Option<(f64, Look)>> {
    let time = s.time;
    let from = (time - 0.5).max(0.0);
    let Some((path, at)) = source_at(&t.title, from) else { return Ok(None) };
    // (a second that goes over a join is only the part up to it)
    let end = [1.0, 0.75, 0.5].into_iter().find(|d| source_at(&t.title, (from + d).min(t.length - 0.01)).is_some_and(|(f, x)| f == path && x - at > d - 0.2)).unwrap_or(0.0);
    if end == 0.0 {
        return Ok(look(cx, p, t, time)?.filter(|l| measure(&l.img, time, false, focus(s)).is_some()).map(|l| (time, l)));
    }
    let info = cx.probe(&path)?;
    let pre = cx.tools(|tl| pre(tl, &t.title, &info))?;
    let mut args = vec!["-threads".to_string(), "2".into(), "-ss".into(), crate::py::fixed(at, 3), "-t".into(), crate::py::fixed(end, 3), "-i".into(), path.clone()];
    args.extend(["-map".into(), "0:v:0".into(), "-vf".into(), format!("fps=15:start_time=0,{pre},{}", fitted(NEAR.0, NEAR.1))]);
    args.extend(["-f", "rawvideo", "pipe:1"].map(String::from));
    let raw = ffmpeg(cx, &args)?;
    let size = NEAR.0 * NEAR.1 * 3;
    let frames: Vec<&[u8]> = raw.chunks_exact(size).collect();
    let mut best: Option<(f64, usize)> = None;
    let seen: Vec<Option<Seen>> = frames.iter().map(|f| measure(&Img { w: NEAR.0, h: NEAR.1, rgb: f.to_vec() }, time, false, focus(s))).collect();
    let sharpest = seen.iter().flatten().map(|s| s.sharp).fold(0.0, f64::max);
    for (k, v) in odd_ones(&frames).into_iter().enumerate() {
        if let Some(s) = &seen[k] {
            let v = s.sharp / sharpest.max(1e-9) - v / 40.0;
            if best.is_none_or(|b| v > b.0) {
                best = Some((v, k));
            }
        }
    }
    let Some((_, k)) = best else { return Ok(None) };
    let found = ((from + k as f64 / 15.0) * 1000.0).round() / 1000.0;
    Ok(look(cx, p, t, found)?.map(|l| (found, l)))
}

/// How far each picture is from what the scene mostly looks like: its worst block of 10 x 10 against the median of all
fn odd_ones(frames: &[&[u8]]) -> Vec<f64> {
    let (w, h) = NEAR;
    let grey: Vec<Vec<u8>> = frames.iter().map(|f| f.chunks(3).map(|p| looks::luma([p[0], p[1], p[2]]).round() as u8).collect()).collect();
    let mut middle = vec![0u8; w * h];
    let mut v = vec![0u8; frames.len()];
    for (i, m) in middle.iter_mut().enumerate() {
        for (k, g) in grey.iter().enumerate() {
            v[k] = g[i];
        }
        v.sort_unstable();
        *m = v.get(v.len() / 2).copied().unwrap_or(0);
    }
    grey.iter()
        .map(|g| {
            let mut worst = 0u32;
            for y in (0..h).step_by(10) {
                for x in (0..w).step_by(10) {
                    let d: u32 = (y..(y + 10).min(h)).flat_map(|j| (x..(x + 10).min(w)).map(move |i| j * w + i)).map(|i| g[i].abs_diff(middle[i]) as u32).sum();
                    worst = worst.max(d);
                }
            }
            worst as f64 / 100.0
        })
        .collect()
}

fn ppm(d: &[u8]) -> Option<Img> {
    let mut at = 0;
    let mut word = || {
        let from = at;
        while *d.get(at)? > b' ' {
            at += 1;
        }
        at += 1;
        std::str::from_utf8(&d[from..at - 1]).ok()
    };
    let (kind, w, h, _) = (word()?, word()?.parse().ok()?, word()?.parse().ok()?, word()?);
    (kind == "P6" && d.len() == at + w * h * 3 && w > 0 && h > 0).then(|| Img { w, h, rgb: d[at..].to_vec() })
}

/// A small copy of the title's picture at `time` as the menu's file will have it, kept. None: there is none.
pub fn look(cx: &Cx, p: &Project, t: &Played, time: f64) -> Result<Option<Look>> {
    let file = join(&folder(&p.base_dir), &format!("{}.ppm", sign(&[title_key(&t.title), crate::py::fixed(time, 3)])));
    let mut img = std::fs::read(&file).ok().and_then(|d| ppm(&d));
    if img.is_none() {
        let data = grab(cx, t, time, "scale=480:480:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=area,format=rgb24", &["-f", "image2", "-c:v", "ppm"])?;
        if data.is_empty() {
            return Ok(None);
        }
        keep(&file, &data);
        img = ppm(&data);
    }
    Ok(img.map(|img| Look { inside: inside(&img), img }))
}

/// The same of a picture that is a file. None: it cannot be read.
pub fn look_file(cx: &Cx, path: &str) -> Result<Option<Look>> {
    let mut args = input(path, 0.0, false);
    args.extend(["-frames:v", "1", "-vf", "scale=480:270:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=area,format=rgb24", "-f", "image2", "-c:v", "ppm", "pipe:1"].map(String::from));
    Ok(ppm(&ffmpeg(cx, &args)?).map(|img| Look { inside: inside(&img), img }))
}

/// One picture of the title at `time`, through `then`, as bytes; empty when there is none
pub fn grab(cx: &Cx, t: &Played, time: f64, then: &str, out: &[&str]) -> Result<Vec<u8>> {
    // (at the very end the last pictures are asked for, a little earlier each time)
    for back in [0.0, 0.2, 1.0, 3.0] {
        let Some((path, at)) = source_at(&t.title, (time - back).max(0.0)) else { return Ok(vec![]) };
        let info = cx.probe(&path)?;
        let pre = cx.tools(|tl| pre(tl, &t.title, &info))?;
        let mut args = input(&path, at, false);
        args.extend(["-map".into(), "0:v:0".into(), "-frames:v".into(), "1".into(), "-vf".into(), format!("{pre},{then}")]);
        args.extend(out.iter().map(|x| x.to_string()));
        args.push("pipe:1".into());
        let data = ffmpeg(cx, &args)?;
        if !data.is_empty() || time - back <= 0.0 {
            return Ok(data);
        }
    }
    Ok(vec![])
}

/// "t1-000613500.jpg": the title and the time to the millisecond
pub fn file_name(title: &str, time: f64) -> String {
    let ms = (time.max(0.0) * 1000.0).round() as i64;
    format!("{title}-{:02}{:02}{:02}{:03}.jpg", ms / 3_600_000, ms / 60_000 % 60, ms / 1000 % 60, ms % 1000)
}

/// The same picture beside what else is kept of the search: a menu that is only looked at has it from there, and
/// `write` too. None: there is no picture at that place.
pub fn aside(cx: &Cx, p: &Project, t: &Played, time: f64) -> Result<Option<String>> {
    let file = join(&folder(&p.base_dir), &format!("{}-{:.3}-full.jpg", title_key(&t.title), time.max(0.0)));
    if pyos::isfile(&file) {
        return Ok(Some(file));
    }
    let data = grab(cx, t, time, "scale=w='min(1920,iw)':h=-2:flags=bicubic:out_range=pc,setsar=1,format=yuvj444p", &["-q:v", "2", "-f", "image2", "-c:v", "mjpeg"])?;
    if data.is_empty() {
        return Ok(None);
    }
    pyos::makedirs(&dirname(&file), true)?;
    let part = format!("{file}.{}.part", std::process::id());
    pyos::write(&part, &data)?;
    std::fs::rename(&part, &file).map_err(|e| crate::pypath::os_error(&e, &file))?;
    Ok(Some(file))
}

/// The picture as a file of the project, as large as a Blu-ray menu shows it (a smaller source stays as it is):
/// media/stills/<name>. One that is there and came from the same source is used.
pub fn write(cx: &Cx, p: &Project, t: &Played, time: f64) -> Result<Option<String>> {
    let rel = format!("media/stills/{}", file_name(&t.title.id, time));
    let (path, mark) = (join(&p.base_dir, &rel), join(&folder(&p.base_dir), &format!("{}.made", sign(&[p.base_dir.clone(), rel.clone()]))));
    let key = title_key(&t.title);
    if pyos::isfile(&path) && std::fs::read_to_string(&mark).is_ok_and(|x| x == key) {
        return Ok(Some(rel));
    }
    let Some(from) = aside(cx, p, t, time)? else { return Ok(None) };
    let data = std::fs::read(&from).map_err(|e| crate::pypath::os_error(&e, &from))?;
    pyos::makedirs(&dirname(&path), true)?;
    pyos::write(&path, &data)?;
    keep(&mark, key.as_bytes());
    Ok(Some(rel))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn img(f: impl Fn(usize, usize) -> u8) -> Img {
        Img { w: FIRST.0, h: FIRST.1, rgb: (0..FIRST.1).flat_map(|y| (0..FIRST.0).map(move |x| (x, y))).flat_map(|(x, y)| [f(x, y); 3]).collect() }
    }

    #[test]
    fn what_is_no_picture_is_left_out() {
        let scene = |x: usize, y: usize| if (x / 13 + y / 11) % 2 == 0 { 60 + (x / 4) as u8 } else { 190 };
        assert!(measure(&img(scene), 0.0, false, LEAST_SHARP).is_some());
        assert!(measure(&img(|_, _| 0), 0.0, false, LEAST_SHARP).is_none(), "black");
        assert!(measure(&img(|x, y| scene(x, y) / 10), 0.0, false, LEAST_SHARP).is_none(), "a fade");
        assert!(measure(&img(|x, _| 40 + (x / 2) as u8), 0.0, false, LEAST_SHARP).is_none(), "out of focus");
        assert!(measure(&img(|x, y| if x < 60 && y < 90 { scene(x, y) } else { 120 }), 0.0, false, LEAST_SHARP).is_none(), "an empty screen");
        // (a film that is soft all through gives its sharpest; one blurred scene among others is not asked)
        let soft = |sharp: f64| Seen { sharp, ..measure(&img(scene), 0.0, false, 0.0).unwrap() };
        assert_eq!(in_focus(vec![soft(0.03), soft(0.028), soft(0.013)]).len(), 2);
        assert_eq!(in_focus(vec![soft(0.03), soft(0.2)]).len(), 1);
        assert!(in_focus(vec![soft(0.004)]).is_empty());
        let wide = img(|x, y| if (24..156).contains(&y) { scene(x, y) } else { 2 });
        assert_eq!(inside(&wide), [0.0, 24.0 / 180.0, 1.0, 132.0 / 180.0]);
    }

    #[test]
    fn its_file_says_when() {
        assert_eq!(file_name("t1", 373.5), "t1-000613500.jpg");
        assert_eq!(file_name("act", 3725.0004), "act-010205000.jpg");
    }
}
