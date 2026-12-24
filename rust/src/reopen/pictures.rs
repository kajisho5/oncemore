//! Picture subtitles (2.0, DECISIONS §497): a Blu-ray's (PGS) and a DVD's, out of the title's own file or any other,
//! once per file and track. Their pictures are kept as PNG beside their times and places, and go the way an image
//! script's go: drawn again on a DVD (3 colours) or a Blu-ray of another size, copied when nothing is to change.

use std::io::Read;

use crate::errors::{oncemore, Result};
use crate::json::Json;
use crate::model::{Clip, SubtitleTrack};
use crate::pypath::{basename, join};
use crate::tools::{capture, Tools};

fn s(x: &str) -> Json {
    Json::str(x)
}

fn obj(v: Vec<(&str, Json)>) -> Json {
    Json::Obj(v.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn n(x: &Json, k: &str) -> f64 {
    x.get(k).map_or(0.0, Json::f)
}

/// One picture: when it is shown, where it is in its frame, and itself (red, green, blue, opacity)
struct Shown {
    start: f64,
    end: Option<f64>,
    x: i64,
    y: i64,
    w: i64,
    h: i64,
    rgba: Vec<u8>,
}

/// What a file has of one track: its kind, its frame, whether the film is 4:3, its pictures
struct Found {
    kind: &'static str,
    frame: (i64, i64),
    narrow: bool,
    shown: Vec<Shown>,
    sup: Vec<u8>,
    /// where the film begins in the times of `sup`
    first: f64,
}

fn colour(y: u8, cb: u8, cr: u8, hd: bool) -> [u8; 3] {
    let (y, cb, cr) = (1.164384 * (y as f64 - 16.0), cb as f64 - 128.0, cr as f64 - 128.0);
    let v = if hd {
        [y + 1.792741 * cr, y - 0.213249 * cb - 0.532909 * cr, y + 2.112402 * cb]
    } else {
        [y + 1.596027 * cr, y - 0.391762 * cb - 0.812968 * cr, y + 2.017232 * cb]
    };
    v.map(|x| x.round().clamp(0.0, 255.0) as u8)
}

fn be16(d: &[u8], at: usize) -> Option<usize> {
    Some((*d.get(at)? as usize) << 8 | *d.get(at + 1)? as usize)
}

type Objects = Vec<(usize, (usize, usize, Vec<u8>))>;
type Palettes = Vec<(u8, [[u8; 4]; 256])>;

fn keep<K: PartialEq, V>(list: &mut Vec<(K, V)>, key: K, value: V) {
    list.retain(|x| x.0 != key);
    list.push((key, value));
}

/// The pictures of a .sup: what is on the screen from one composition to the next. (A set may use an object or a
/// palette of a set before it; only an epoch's start forgets them.)
fn pgs(data: &[u8], first: f64) -> ((i64, i64), Vec<Shown>) {
    let (mut frame, mut out): ((i64, i64), Vec<Shown>) = ((1920, 1080), vec![]);
    let (mut objects, mut palettes): (Objects, Palettes) = (vec![], vec![]);
    let mut half: (usize, Vec<u8>) = (0, vec![]);
    let mut now: Option<(f64, u8, Vec<(usize, i64, i64)>)> = None;
    let mut at = 0;
    while let (Some(b"PG"), Some(size)) = (data.get(at..at + 2), be16(data, at + 11)) {
        let Some(body) = data.get(at + 13..at + 13 + size) else { break };
        let pts = u32::from_be_bytes([data[at + 2], data[at + 3], data[at + 4], data[at + 5]]) as f64 / 90_000.0;
        match data[at + 10] {
            0x16 => {
                let (Some(w), Some(h), Some(&state), Some(&pal), Some(&count)) = (be16(body, 0), be16(body, 2), body.get(7), body.get(9), body.get(10)) else { break };
                frame = (w as i64, h as i64);
                if state & 0x80 != 0 {
                    objects.clear();
                    palettes.clear();
                }
                let (mut places, mut p) = (vec![], 11);
                for _ in 0..count {
                    let (Some(id), Some(&flags), Some(x), Some(y)) = (be16(body, p), body.get(p + 3), be16(body, p + 4), be16(body, p + 6)) else { break };
                    places.push((id, x as i64, y as i64));
                    p += if flags & 0x80 != 0 { 16 } else { 8 };
                }
                now = Some(((pts - first).max(0.0), pal, places));
            }
            0x14 if body.len() >= 2 => {
                let mut table = palettes.iter().find(|x| x.0 == body[0]).map_or([[0; 4]; 256], |x| x.1);
                for c in body[2..].chunks_exact(5) {
                    let [r, g, b] = colour(c[1], c[3], c[2], frame.1 > 576);
                    table[c[0] as usize] = [r, g, b, c[4]];
                }
                keep(&mut palettes, body[0], table);
            }
            0x15 if body.len() >= 4 => {
                let id = be16(body, 0).unwrap_or(0);
                if body[3] & 0x80 != 0 {
                    half = (id, vec![]);
                }
                half.1.extend_from_slice(&body[4..]);
                if body[3] & 0x40 != 0 {
                    if let (Some(w), Some(h)) = (be16(&half.1, 3), be16(&half.1, 5)) {
                        if let Ok(px) = bdmvkit::pgs::unrle(&half.1[7..], w, h) {
                            if px.len() >= w * h {
                                keep(&mut objects, half.0, (w, h, px));
                            }
                        }
                    }
                }
            }
            0x80 => {
                if let Some((t, pal, places)) = now.take() {
                    let table = palettes.iter().find(|x| x.0 == pal).map(|x| x.1);
                    let parts: Vec<_> = places.iter().filter_map(|(id, x, y)| objects.iter().find(|o| o.0 == *id).map(|o| (*x, *y, &o.1))).collect();
                    let next = table.filter(|_| !parts.is_empty()).map(|table| {
                        let (x, y) = (parts.iter().map(|p| p.0).min().unwrap_or(0), parts.iter().map(|p| p.1).min().unwrap_or(0));
                        let w = parts.iter().map(|p| p.0 + p.2 .0 as i64).max().unwrap_or(0) - x;
                        let h = parts.iter().map(|p| p.1 + p.2 .1 as i64).max().unwrap_or(0) - y;
                        let mut rgba = vec![0; (w * h * 4) as usize];
                        for (px, py, (pw, _, idx)) in &parts {
                            for (k, &i) in idx.iter().enumerate() {
                                let c = table[i as usize];
                                if c[3] > 0 {
                                    let o = (((py - y) + (k / pw) as i64) * w + (px - x) + (k % pw) as i64) as usize * 4;
                                    if let Some(to) = rgba.get_mut(o..o + 4) { to.copy_from_slice(&c); }
                                }
                            }
                        }
                        Shown { start: t, end: None, x, y, w, h, rgba }
                    });
                    let same = matches!((out.last(), &next), (Some(a), Some(b)) if a.end.is_none() && (a.x, a.y, a.w, a.h) == (b.x, b.y, b.w, b.h) && a.rgba == b.rgba);
                    if !same {
                        if let Some(last) = out.last_mut() { last.end.get_or_insert(t); }
                        out.extend(next.filter(|x| x.rgba.chunks_exact(4).any(|c| c[3] > 0)));
                    }
                }
            }
            _ => {}
        }
        at += 13 + size;
    }
    (frame, out)
}

/// One unit of a DVD's picture subtitle, shown from `at`
fn spu(unit: &[u8], at: f64, palette: &[[u8; 3]]) -> Option<Shown> {
    let ((x0, x1, y0, y1), pixels, _) = vtskit::spu::decode(unit).ok()?;
    let (mut colours, mut opacity, mut start, mut end) = ([0u8; 4], [0u8; 4], None, None);
    let mut seq = be16(unit, 2)?;
    loop {
        let (delay, next) = (be16(unit, seq)? as f64 * 1024.0 / 90_000.0, be16(unit, seq + 2)?);
        let mut p = seq + 4;
        loop {
            match *unit.get(p)? {
                0 | 1 => { start.get_or_insert(delay); p += 1 }
                2 => { end.get_or_insert(delay); p += 1 }
                k @ (3 | 4) => {
                    let (a, b) = (*unit.get(p + 1)?, *unit.get(p + 2)?);
                    let v = [b & 15, b >> 4, a & 15, a >> 4];
                    // (the first ones: what comes later fades them)
                    if k == 3 && seq == be16(unit, 2)? { colours = v } else if k == 4 && seq == be16(unit, 2)? { opacity = v }
                    p += 3;
                }
                5 => p += 7,
                6 => p += 5,
                7 => p += 1 + be16(unit, p + 1)?,
                _ => break,
            }
        }
        if next <= seq { break; }
        seq = next;
    }
    let (w, h) = (x1 - x0 + 1, y1 - y0 + 1);
    let mut rgba = vec![0; (w * h * 4) as usize];
    for ((x, y), code) in pixels {
        let (o, k) = (((y - y0) * w + x - x0) as usize * 4, code as usize & 3);
        let c = palette.get(colours[k] as usize).copied().unwrap_or([255; 3]);
        if let (Some(to), true) = (rgba.get_mut(o..o + 4), opacity[k] > 0) { to.copy_from_slice(&[c[0], c[1], c[2], opacity[k] * 17]); }
    }
    rgba.chunks_exact(4).any(|c| c[3] > 0).then(|| Shown { start: (at + start.unwrap_or(0.0)).max(0.0), end: end.map(|e| at + e), x: x0, y: y0, w, h, rgba })
}

/// The first unit of a menu's film, as its four codes: where they are, and which
pub fn codes(path: &str) -> Result<Option<std::collections::BTreeMap<(i64, i64), u8>>> {
    let Some((ids, units)) = packs(path)? else { return Ok(None) };
    Ok(units.iter().find(|u| Some(&u.0) == ids.first()).and_then(|u| vtskit::spu::decode(&u.1).ok()).map(|(_, px, _)| px.into_iter().map(|(at, c)| (at, c as u8 & 3)).collect()))
}

fn pts(d: &[u8]) -> Option<f64> {
    let b: [u8; 5] = d.get(..5)?.try_into().ok()?;
    let v = ((b[0] as u64 >> 1) & 7) << 30 | (b[1] as u64) << 22 | (b[2] as u64 >> 1) << 15 | (b[3] as u64) << 7 | b[4] as u64 >> 1;
    Some(v as f64 / 90_000.0)
}

/// A DVD's own file (2048-byte packs): (its picture subtitles' stream numbers, (number, unit, time) of each unit).
/// Where the clock starts again (another cell of the disc), the times go on.
#[allow(clippy::type_complexity)]
fn packs(path: &str) -> Result<Option<(Vec<u8>, Vec<(u8, Vec<u8>, f64)>)>> {
    let mut f = std::fs::File::open(path).map_err(|e| crate::pypath::os_error(&e, path))?;
    let mut buf = vec![0u8; 2048 * 512];
    let (mut ids, mut units, mut open): (Vec<u8>, Vec<(u8, Vec<u8>, f64)>, Vec<(u8, Vec<u8>, f64)>) = (vec![], vec![], vec![]);
    let (mut first, mut films, mut base, mut last): (f64, usize, f64, Option<f64>) = (f64::MAX, 0, 0.0, None);
    let (mut have, mut begun) = (0, false);
    loop {
        crate::tools::check_cancelled()?;
        let got = f.read(&mut buf[have..]).map_err(|e| crate::pypath::os_error(&e, path))?;
        have += got;
        let whole = have / 2048 * 2048;
        for p in buf[..whole].chunks_exact(2048) {
            if p[..4] != [0, 0, 1, 0xBA] {
                if !begun { return Ok(None); }
                continue;
            }
            begun = true;
            let q = &p[14 + (p[13] & 7) as usize..];
            if q[..3] != [0, 0, 1] || !matches!(q[3], 0xBD | 0xE0) { continue; }
            let size = (be16(q, 4).unwrap_or(0) + 6).min(q.len());
            let head = 9 + q[8] as usize;
            let time = (q[7] & 0x80 != 0).then(|| pts(&q[9..])).flatten();
            if q[3] == 0xE0 {
                if let Some(t) = time {
                    if let Some(l) = last {
                        if t < l - 2.0 || t > l + 5.0 { base += l - t; }
                    }
                    last = Some(t);
                    films += 1;
                    if films <= 16 { first = first.min(t + base); }
                }
                continue;
            }
            let Some(&id) = q.get(head).filter(|x| (0x20..0x40).contains(*x)) else { continue };
            let body = q.get(head + 1..size).unwrap_or(&[]);
            if !ids.contains(&id) { ids.push(id); }
            let k = open.iter().position(|x| x.0 == id);
            match (k, time) {
                (None, Some(t)) => open.push((id, body.to_vec(), t + base)),
                (Some(k), _) => open[k].1.extend_from_slice(body),
                _ => {}
            }
            if let Some(k) = open.iter().position(|x| x.0 == id && be16(&x.1, 0).is_some_and(|n| x.1.len() >= n)) {
                let mut u = open.swap_remove(k);
                let size = be16(&u.1, 0).unwrap_or(0);
                u.1.truncate(size);
                units.push(u);
            }
        }
        buf.copy_within(whole..have, 0);
        have -= whole;
        if got == 0 { break; }
    }
    ids.sort_unstable();
    for u in &mut units { u.2 -= if first == f64::MAX { 0.0 } else { first }; }
    Ok(Some((ids, units)))
}

/// Whether a unit shows nothing by itself: every colour of it is transparent all the time (the shapes of buttons over a
/// title, which the player colours)
fn dark(unit: &[u8]) -> bool {
    (|| {
        let mut seq = be16(unit, 2)?;
        loop {
            let (next, mut p) = (be16(unit, seq + 2)?, seq + 4);
            loop {
                match *unit.get(p)? {
                    0..=2 => p += 1,
                    3 => p += 3,
                    4 if unit.get(p + 1..p + 3)? == [0, 0] => p += 3,
                    5 => p += 7,
                    6 => p += 5,
                    0xFF => break,
                    _ => return Some(false),
                }
            }
            if next <= seq { return Some(true); }
            seq = next;
        }
    })().unwrap_or(false)
}

/// The picture subtitles a DVD's own file has: the numbers its packs carry, from 0, and whether anything is ever to be seen
pub fn numbers(path: &str) -> Result<Vec<(u8, bool)>> {
    let Some((ids, units)) = packs(path)? else { return Ok(vec![]) };
    Ok(ids.into_iter().map(|n| (n - 0x20, !units.iter().any(|u| u.0 == n) || units.iter().any(|u| u.0 == n && !dark(&u.1)))).collect())
}

/// The bytes ffprobe prints with -show_data
fn dumped(text: &str) -> Vec<u8> {
    let line = |l: &str| -> Vec<u8> {
        let hex: String = l.split_once(": ").map_or("", |x| x.1).split("  ").next().unwrap_or("").replace(' ', "");
        (0..hex.len() / 2).filter_map(|i| u8::from_str_radix(&hex[2 * i..2 * i + 2], 16).ok()).collect()
    };
    text.lines().filter(|l| !l.trim().is_empty()).flat_map(line).collect()
}

fn ffprobe(t: &mut Tools, args: &[&str], file: &str) -> Result<Json> {
    let probe = t.find("ffprobe").unwrap_or_else(|| "ffprobe".into());
    let mut cmd = vec![probe, "-v".into(), "error".into()];
    cmd.extend(args.iter().map(|x| x.to_string()));
    cmd.extend(["-of".into(), "json".into(), file.into()]);
    let (_, out, _) = capture(t.host, &cmd, false, None)?;
    Ok(crate::json::parse(&String::from_utf8_lossy(&out)).unwrap_or(Json::Null))
}

fn missing<T>(file: &str, stream: i64) -> Result<T> {
    super::refuse("picture_subtitle_missing", format!("{} has no picture subtitle {stream}", basename(file)),
                  vec![("file", s(&basename(file))), ("n", Json::Int(stream))])
}

fn found(t: &mut Tools, work: &str, file: &str, stream: i64, palette: &[String]) -> Result<Found> {
    let mut colours: Vec<[u8; 3]> = palette.iter().filter_map(|c| crate::png4::parse_color(c).ok()).map(|c| [c[0] as u8, c[1] as u8, c[2] as u8]).collect();
    let v = ffprobe(t, &["-show_entries", "stream=index,codec_type,codec_name,start_time,width,height,display_aspect_ratio"], file)?;
    let streams = v.get("streams").and_then(Json::as_arr).cloned().unwrap_or_default();
    let text = |x: &Json, k: &str| x.get(k).and_then(Json::as_str).unwrap_or("").to_string();
    let film = streams.iter().find(|x| text(x, "codec_type") == "video").cloned().unwrap_or(Json::Null);
    let frame = (n(&film, "width") as i64, n(&film, "height") as i64);
    let narrow = matches!(text(&film, "display_aspect_ratio").split_once(':').map(|(a, b)| (a.parse::<f64>(), b.parse::<f64>())), Some((Ok(a), Ok(b))) if b > 0.0 && a / b < 1.5);
    let first: f64 = text(&film, "start_time").parse().unwrap_or(0.0);
    if let Some((ids, units)) = packs(file)? {
        let Some(&id) = ids.get(stream as usize - 1) else { return missing(file, stream) };
        let shown = units.iter().filter(|u| u.0 == id).filter_map(|u| spu(&u.1, u.2, &colours)).collect();
        return Ok(Found { kind: "dvd", frame, narrow, shown, sup: vec![], first: 0.0 });
    }
    let own: Vec<&Json> = streams.iter().filter(|x| matches!(text(x, "codec_name").as_str(), "hdmv_pgs_subtitle" | "dvd_subtitle")).collect();
    let Some(track) = own.get(stream as usize - 1) else { return missing(file, stream) };
    let index = n(track, "index") as i64;
    if text(track, "codec_name") == "hdmv_pgs_subtitle" {
        let out = join(work, "track.sup");
        let ffmpeg = t.find("ffmpeg").unwrap_or_else(|| "ffmpeg".into());
        let cmd: Vec<String> = [&ffmpeg, "-y", "-hide_banner", "-nostdin", "-v", "error", "-copyts", "-i", file, "-map", &format!("0:{index}"), "-c", "copy", "-f", "sup", &out]
            .iter().map(|x| x.to_string()).collect();
        let (rc, _, err) = capture(t.host, &cmd, false, None)?;
        if rc != 0 {
            return oncemore("ToolFailedError", format!("ffmpeg could not read the picture subtitle of {}: {}", basename(file), String::from_utf8_lossy(&err).trim()), vec![]);
        }
        let sup = std::fs::read(&out).map_err(|e| crate::pypath::os_error(&e, &out))?;
        let (frame, shown) = pgs(&sup, first);
        return Ok(Found { kind: "pgs", frame, narrow, shown, sup, first });
    }
    // (a DVD's subtitles in another file, an MKV say: its colours are in the head of the track)
    let v = ffprobe(t, &["-select_streams", &index.to_string(), "-show_data", "-show_entries", "stream=extradata:packet=pts_time,data"], file)?;
    let head = v.get("streams").and_then(Json::as_arr).and_then(|a| a.first()).map_or(String::new(), |x| String::from_utf8_lossy(&dumped(&text(x, "extradata"))).into_owned());
    let line = |key: &str| head.lines().find_map(|l| l.trim().strip_prefix(key)).map(|x| x.trim().to_string());
    if let (true, Some(l)) = (colours.is_empty(), line("palette:")) {
        colours = l.split(',').filter_map(|c| crate::png4::parse_color(&format!("#{}", c.trim())).ok()).map(|c| [c[0] as u8, c[1] as u8, c[2] as u8]).collect();
    }
    let size = line("size:").and_then(|l| l.split_once('x').and_then(|(w, h)| Some((w.trim().parse().ok()?, h.trim().parse().ok()?))));
    let list = v.get("packets").and_then(Json::as_arr).cloned().unwrap_or_default();
    let shown = list.iter().filter_map(|x| spu(&dumped(&text(x, "data")), text(x, "pts_time").parse::<f64>().ok()? - first, &colours)).collect();
    Ok(Found { kind: "dvd", frame: size.unwrap_or(frame), narrow, shown, sup: vec![], first: 0.0 })
}

/// The pictures of picture subtitle `stream` of `file`: {kind, frame, narrow, first, pictures: [{start, end, x, y, w, h,
/// image}], folder}. Read once; kept in `cache` until the file changes.
pub fn read(t: &mut Tools, cache: &str, file: &str, stream: i64, palette: &[String]) -> Result<Json> {
    let sig = crate::buildflow::file_sig(Some(file));
    let key = Json::Arr(vec![Json::Int(1), sig, Json::Int(stream), Json::Arr(palette.iter().map(|x| s(x)).collect())]);
    let name = hash(&crate::json::dumps(&key));
    let folder = join(&join(cache, "pictures"), &name);
    let list = join(&folder, "pictures.json");
    let kept = || std::fs::read_to_string(&list).ok().and_then(|text| crate::json::parse(&text).ok());
    if let Some(v) = kept() {
        return Ok(v);
    }
    // (the page asks for a track's rows and its lane at once: the second waits for what the first reads)
    static ONE: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _one = ONE.lock().unwrap_or_else(|e| e.into_inner());
    if let Some(v) = kept() {
        return Ok(v);
    }
    let half = format!("{folder}.{}", std::process::id());
    let _ = std::fs::remove_dir_all(&half);
    std::fs::create_dir_all(&half).map_err(|e| crate::pypath::os_error(&e, &half))?;
    let made = (|| -> Result<Json> {
        let f = found(t, &half, file, stream, palette)?;
        let hd = f.frame.1 > 576;
        let mut out = vec![];
        for (k, x) in f.shown.iter().enumerate() {
            let end = [x.end, f.shown.get(k + 1).map(|n| n.start)].into_iter().flatten().fold(f64::MAX, f64::min);
            let end = if end == f64::MAX { x.start + 5.0 } else { end };
            if end - x.start < 0.001 { continue; }
            // (what lies at the top left of a big frame would be taken for one of a small frame, and a picture without
            // a clear spot for one whose first colour is clear: clear lines below it keep both apart)
            let (mut h, mut rgba) = (x.h, x.rgba.clone());
            let least = if hd { (580 * f.frame.1 + 1079) / 1080 - x.y } else { 0 };
            let full = rgba.chunks_exact(4).all(|c| c[3] == 255);
            if h < least || full {
                h = least.max(h + 2);
                rgba.resize((x.w * h * 4) as usize, 0);
            }
            let image = format!("{:05}.png", k + 1);
            let png = crate::psd::png_bytes(x.w, h, &rgba)?;
            let to = join(&half, &image);
            std::fs::write(&to, png).map_err(|e| crate::pypath::os_error(&e, &to))?;
            if k % 32 == 0 { crate::tools::check_cancelled()?; }
            out.push(obj(vec![("start", Json::Float(x.start)), ("end", Json::Float(end)), ("x", Json::Int(x.x)), ("y", Json::Int(x.y)),
                              ("w", Json::Int(x.w)), ("h", Json::Int(h)), ("image", s(&join(&folder, &image)))]));
        }
        if !f.sup.is_empty() {
            let to = join(&half, "track.sup");
            std::fs::write(&to, &f.sup).map_err(|e| crate::pypath::os_error(&e, &to))?;
        }
        Ok(obj(vec![("kind", s(f.kind)), ("frame", Json::Arr(vec![Json::Int(f.frame.0), Json::Int(f.frame.1)])), ("narrow", Json::Bool(f.narrow)),
                    ("first", Json::Float(f.first)), ("folder", s(&folder)), ("pictures", Json::Arr(out))]))
    })();
    let made = match made {
        Ok(m) => m,
        Err(e) => {
            let _ = std::fs::remove_dir_all(&half);
            return Err(e);
        }
    };
    let to = join(&half, "pictures.json");
    std::fs::write(&to, crate::json::dumps(&made)).map_err(|e| crate::pypath::os_error(&e, &to))?;
    let _ = std::fs::remove_dir_all(&folder);
    if std::fs::rename(&half, &folder).is_err() && !std::path::Path::new(&list).is_file() {
        return oncemore("OncemoreError", format!("{folder}: could not be written"), vec![]);
    }
    let _ = std::fs::remove_dir_all(&half);
    Ok(made)
}

fn hash(text: &str) -> String {
    let mut h = crate::sha256::Sha256::new();
    h.update(text.as_bytes());
    h.hex()[..24].to_string()
}

/// The person's own times and the pictures taken out: `subtitles[].pictures` by number
fn change(sub: &SubtitleTrack, number: usize) -> Option<&Json> {
    sub.pictures.as_arr()?.iter().find(|x| x.get("number").map_or(0.0, Json::f) as usize == number)
}

/// A track's rows as the page shows them: every picture with its number and its times in the title, the ones taken
/// out marked. A title of several clips has each clip's, one after the other. A picture's number and the person's own
/// times for it are the file's, so that trimming changes neither; `from` is what to add to get them.
pub fn rows(t: &mut Tools, cache: &str, sub: &SubtitleTrack, clips: &[Clip]) -> Result<(Json, Vec<Json>)> {
    let file = sub.file.clone().unwrap_or_default();
    let mut parts: Vec<(String, f64, f64, f64)> = vec![];        // (file, from, to, where it begins in the title)
    if clips.iter().any(|c| c.source.as_deref() == Some(&file)) {
        let mut at = 0.0;
        for c in clips {
            let long = c.hold.or(c.duration).or(c.end.map(|e| e - c.start));
            if let Some(f) = c.source.as_deref().filter(|_| c.hold.is_none()) {
                parts.push((f.to_string(), c.start, long.map_or(f64::MAX, |l| c.start + l), at));
            }
            at += long.unwrap_or(0.0);
        }
    } else {
        parts.push((file, 0.0, f64::MAX, 0.0));
    }
    let (mut out, mut about, mut count) = (vec![], Json::Null, 0);
    for (file, from, to, at) in parts {
        let r = read(t, cache, &file, sub.stream.unwrap_or(1), &sub.palette)?;
        for x in r.get("pictures").and_then(Json::as_arr).into_iter().flatten() {
            count += 1;
            let (mut a, mut b, change) = (n(x, "start"), n(x, "end"), change(sub, count));
            let own = |k: &str| change.and_then(|c| c.get(k)).and_then(|v| crate::project::parse_time(v).ok());
            (a, b) = (own("start").unwrap_or(a), own("end").unwrap_or(b));
            if b <= from || a >= to { continue; }
            let mut x = x.clone();
            let Json::Obj(o) = &mut x else { continue };
            crate::json::set(o, "number", Json::Int(count as i64));
            crate::json::set(o, "start", Json::Float(a.max(from) - from + at));
            crate::json::set(o, "end", Json::Float(b.min(to) - from + at));
            crate::json::set(o, "from", Json::Float(from - at));
            if change.and_then(|c| c.get("removed")).is_some_and(Json::truthy) { crate::json::set(o, "removed", Json::Bool(true)); }
            out.push(x);
        }
        if about == Json::Null { about = r; }
    }
    Ok((about, out))
}

/// The track as cues with pictures, as `buildflow` hands them around. A DVD's are drawn here at the disc's own size, in
/// the few colours the disc has for all of them.
pub fn cues(t: &mut Tools, cache: &str, sub: &SubtitleTrack, clips: &[Clip], bluray: bool, height: i64, colours: usize) -> Result<Vec<Json>> {
    let (about, rows) = rows(t, cache, sub, clips)?;
    let frame: Vec<f64> = about.get("frame").and_then(Json::as_arr).map(|v| v.iter().map(Json::f).collect()).unwrap_or_default();
    let (fw, fh) = (frame.first().copied().unwrap_or(1920.0).max(1.0), frame.get(1).copied().unwrap_or(1080.0).max(1.0));
    let mut list: Vec<Json> = rows.into_iter().filter(|x| !x.get("removed").is_some_and(Json::truthy) && n(x, "end") > n(x, "start")).collect();
    list.sort_by(|a, b| n(a, "start").total_cmp(&n(b, "start")));
    let (tw, th) = if bluray && fh > 576.0 { (1920.0, 1080.0) } else { (720.0, height as f64) };
    // (a 4:3 film stands in the middle of a Blu-ray's picture)
    let wide = bluray && fh <= 576.0 && about.get("narrow").is_some_and(Json::truthy);
    let across = |x: f64| if wide { 90.0 + x * 540.0 / fw } else { x * tw / fw };
    let small = if bluray { vec![] } else { drawn(&about, &list, (tw, th), (fw, fh), colours)? };
    Ok(list.iter().enumerate().map(|(k, x)| {
        let (l, r) = (across(n(x, "x")), across(n(x, "x") + n(x, "w")));
        let (a, b) = (n(x, "y") * th / fh, (n(x, "y") + n(x, "h")) * th / fh);
        let mut c = crate::subtitles::Cue::new(n(x, "start"), n(x, "end"), vec![]);
        c.image = x.get("image").and_then(Json::as_str).map(String::from);
        c.area = Some([l, a, r, b].map(|v| v.round() as i64));
        if let Some((image, area)) = small.get(k) { (c.image, c.area) = (Some(image.clone()), Some(*area)); }
        c.json()
    }).collect())
}

type Small = Vec<(String, [i64; 4])>;

/// Each picture at the size of a DVD's frame, every one in the same few colours (a subtitle pack has 3 of its own, all
/// of a title's together 16)
fn drawn(about: &Json, list: &[Json], to: (f64, f64), from: (f64, f64), most: usize) -> Result<Small> {
    let folder = about.get("folder").and_then(Json::as_str).unwrap_or("").to_string();
    let (sx, sy) = (to.0 / from.0, to.1 / from.1);
    let mut scaled: Vec<([i64; 4], Vec<u8>)> = vec![];
    let mut counts: std::collections::BTreeMap<[u8; 3], usize> = Default::default();
    for (k, x) in list.iter().enumerate() {
        if k % 32 == 0 { crate::tools::check_cancelled()?; }
        let path = x.get("image").and_then(Json::as_str).unwrap_or("");
        let data = std::fs::read(path).map_err(|e| crate::pypath::os_error(&e, path))?;
        let (w, h, rgba) = rgba_of(&data).ok_or(()).or_else(|()| oncemore("OncemoreError", format!("{path}: not one of oncemore's pictures"), vec![]))?;
        let (x0, y0) = (n(x, "x") * sx, n(x, "y") * sy);
        let (x1, y1) = (x0 + w as f64 * sx, y0 + h as f64 * sy);
        let area = [(x0.floor() as i64) / 2 * 2, (y0.floor() as i64) / 2 * 2, (x1.ceil() as i64 + 1) / 2 * 2, (y1.ceil() as i64 + 1) / 2 * 2];
        let area = [area[0].clamp(0, to.0 as i64 - 2), area[1].clamp(0, to.1 as i64 - 2), area[2].clamp(2, to.0 as i64), area[3].clamp(2, to.1 as i64)];
        let (cw, ch) = (area[2] - area[0], area[3] - area[1]);
        let mut out = vec![0u8; (cw * ch * 4).max(0) as usize];
        for yy in 0..ch {
            // the part of the picture under this line, and under each of its dots: their mean
            let (a, b) = (((area[1] + yy) as f64 - y0) / sy, ((area[1] + yy + 1) as f64 - y0) / sy);
            for xx in 0..cw {
                let (c, d) = (((area[0] + xx) as f64 - x0) / sx, ((area[0] + xx + 1) as f64 - x0) / sx);
                let mut sum = [0f64; 5];
                for py in a.floor().max(0.0) as usize..(b.ceil().max(0.0) as usize).min(h) {
                    let wy = (b.min(py as f64 + 1.0) - a.max(py as f64)).max(0.0);
                    for px in c.floor().max(0.0) as usize..(d.ceil().max(0.0) as usize).min(w) {
                        let q = &rgba[(py * w + px) * 4..][..4];
                        let weight = wy * (d.min(px as f64 + 1.0) - c.max(px as f64)).max(0.0);
                        let al = weight * q[3] as f64;
                        for i in 0..3 { sum[i] += al * q[i] as f64; }
                        sum[3] += al;
                    }
                }
                let alpha = sum[3] / ((b - a) * (d - c));
                if alpha >= 96.0 {
                    let p = [0, 1, 2].map(|i| (sum[i] / sum[3]).round().clamp(0.0, 255.0) as u8);
                    out[((yy * cw + xx) * 4) as usize..][..4].copy_from_slice(&[p[0], p[1], p[2], 255]);
                    *counts.entry(p).or_default() += 1;
                }
            }
        }
        scaled.push((area, out));
    }
    // the colours: the commonest first, each far enough from those before it
    let mut by: Vec<([u8; 3], usize)> = counts.into_iter().collect();
    by.sort_by_key(|x| std::cmp::Reverse(x.1));
    let far = |a: &[u8; 3], b: &[u8; 3]| (0..3).map(|i| (a[i] as i64 - b[i] as i64).pow(2)).sum::<i64>();
    let mut few: Vec<[u8; 3]> = vec![];
    for (c, _) in &by {
        if few.len() >= most.max(2) { break; }
        if few.iter().all(|f| far(f, c) > 64 * 64) { few.push(*c); }
    }
    let mut out = vec![];
    let mark = hash(&format!("{to:?} {few:?}"))[..8].to_string();
    for (k, (area, mut rgba)) in scaled.into_iter().enumerate() {
        for p in rgba.chunks_exact_mut(4).filter(|p| p[3] > 0) {
            let c = few.iter().min_by_key(|f| far(f, &[p[0], p[1], p[2]])).copied().unwrap_or([255; 3]);
            p[..3].copy_from_slice(&c);
        }
        let (w, mut h) = (area[2] - area[0], area[3] - area[1]);
        let mut area = area;
        // (never without a clear spot: see `read`)
        if rgba.chunks_exact(4).all(|c| c[3] == 255) {
            if area[3] + 2 <= to.1 as i64 { h += 2; area[3] += 2; rgba.resize((w * h * 4) as usize, 0); } else { rgba[3] = 0; }
        }
        let number = list[k].get("image").and_then(Json::as_str).map_or(String::new(), |x| basename(x).replace(".png", ""));
        let path = join(&folder, &format!("dvd-{mark}-{number}.png"));
        if !std::path::Path::new(&path).is_file() {
            let half = format!("{path}.{}", std::process::id());
            std::fs::write(&half, crate::psd::png_bytes(w, h, &rgba)?).and_then(|()| std::fs::rename(&half, &path)).map_err(|e| crate::pypath::os_error(&e, &path))?;
        }
        out.push((path, area));
    }
    Ok(out)
}

/// A picture this module wrote (psd::png_bytes: 8 bits, red, green, blue and opacity, lines without a filter)
fn rgba_of(d: &[u8]) -> Option<(usize, usize, Vec<u8>)> {
    let (mut at, mut size, mut data) = (8, (0, 0), vec![]);
    while let Some(head) = d.get(at..at + 8) {
        let len = u32::from_be_bytes(head[..4].try_into().ok()?) as usize;
        let body = d.get(at + 8..at + 8 + len)?;
        match &head[4..] {
            b"IHDR" => size = (u32::from_be_bytes(body[..4].try_into().ok()?) as usize, u32::from_be_bytes(body[4..8].try_into().ok()?) as usize),
            b"IDAT" => data.extend_from_slice(body),
            _ => {}
        }
        at += len + 12;
    }
    let raw = crate::zlib::decompress(&data).ok()?;
    let row = size.0 * 4 + 1;
    (raw.len() == row * size.1).then(|| (size.0, size.1, raw.chunks_exact(row).flat_map(|r| r[1..].to_vec()).collect()))
}

/// The disc's own track moved to the title's start and by the track's offset, when nothing of it is to be drawn again:
/// the same frame, no picture moved or taken out, no part of a file, and not to be shown always.
pub fn as_it_is(sub: &SubtitleTrack, cues: &[crate::subtitles::Cue], clips: &[Clip], frame: (i64, i64)) -> Result<Option<Vec<u8>>> {
    let Some(image) = cues.first().and_then(|c| c.image.as_deref()).filter(|_| sub.stream.is_some() && !sub.forced) else { return Ok(None) };
    let folder = crate::pypath::dirname(image);
    let about = std::fs::read_to_string(join(&folder, "pictures.json")).ok().and_then(|x| crate::json::parse(&x).ok()).unwrap_or(Json::Null);
    let same = about.get("frame") == Some(&Json::Arr(vec![Json::Int(frame.0), Json::Int(frame.1)])) && about.get("kind") == Some(&s("pgs"));
    if !same || !clips.is_empty() || sub.pictures.truthy() { return Ok(None); }
    let path = join(&folder, "track.sup");
    let data = std::fs::read(&path).map_err(|e| crate::pypath::os_error(&e, &path))?;
    let by = (-sub.offset - n(&about, "first")) * 90_000.0;
    bdmvkit::pgs::shift(&data, by.round() as i64).map(Some).map_err(crate::bluray::bd_error)
}
