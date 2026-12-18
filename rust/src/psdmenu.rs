//! oncemore.psdmenu (DECISIONS §409): a menu from a layered Photoshop file.
//! The layers, their pictures and the guides are read here (psd.rs); the
//! pictures are flattened and scaled by ffmpeg, which the caller runs
//! (PsdHost.run), as it makes the work folder.

use crate::errors::{key_error, oncemore, raise, Result};
use crate::json::{self, Json};
use crate::psd::{self, Document};
use crate::pypath::{abspath, join, relpath};
use crate::{py, pyos, unicode};

pub const BUTTON: &str = "(+)";
pub const THUMB: &str = "(%)";
pub const PAGE: &str = "(page)";

fn is_highlight(name: &str) -> bool {
    let b = name.as_bytes();
    b.len() >= 4 && b[0] == b'(' && b[1] == b'=' && matches!(b[2], b'1' | b'2' | b'3') && b[3] == b')'
}

fn clean(name: &str, prefix: &str) -> String {
    unicode::strip(name.strip_prefix(prefix).unwrap_or(name)).to_string()
}

/// slug(name, used): a button id from a layer name
pub fn slug(name: &str, used: &mut Vec<String>) -> String {
    let mut s = String::new();
    let mut run = false;
    for ch in name.chars() {
        if ch.is_ascii_alphanumeric() || ch == '_' || ch == '-' {
            s.push(ch);
            run = false;
        } else if !run {
            s.push('_');
            run = true;
        }
    }
    let s: String = s.trim_matches('_').to_lowercase().chars().take(36).collect();
    let s = if s.is_empty() { "button".to_string() } else { s };
    let (mut out, mut n) = (s.clone(), 2);
    while used.contains(&out) {
        out = format!("{s}_{n}");
        n += 1;
    }
    used.push(out.clone());
    out
}

fn lower(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        unicode::push_lower(c, &mut out);
    }
    out
}

/// a run of \d (Unicode decimals) at the start of `s`: (its value, the rest)
fn digits(s: &str) -> Option<(u64, &str)> {
    let mut v: u64 = 0;
    let mut end = 0;
    for (i, c) in s.char_indices() {
        match unicode::decimal(c) {
            Some(d) => {
                v = v.saturating_mul(10).saturating_add(d as u64);
                end = i + c.len_utf8();
            }
            None => break,
        }
    }
    if end == 0 {
        None
    } else {
        Some((v, &s[end..]))
    }
}

fn skip_space(s: &str) -> &str {
    s.trim_start_matches(unicode::space)
}

/// (?:a|b|c)\s*(\d+) as a whole: the digits' text and value
fn word_number<'a>(n: &'a str, words: &[&str], zeros: bool) -> Option<(&'a str, u64)> {
    for w in words {
        if let Some(rest) = n.strip_prefix(w) {
            let mut rest = skip_space(rest);
            if zeros {
                // (0*: the zeros before the number, as many as leave one digit)
                while rest.starts_with('0') && digits(&rest[1..]).is_some() {
                    rest = &rest[1..];
                }
            }
            if let Some((v, tail)) = digits(rest) {
                if tail.is_empty() {
                    return Some((rest, v));
                }
            }
        }
    }
    None
}

fn s_get<'a>(v: &'a Json, k: &str) -> Option<&'a Json> {
    v.get(k)
}

/// guess_action(name, project, pages): an action, or (None, why)
pub fn guess_action(name: &str, project: &Json, pages: bool) -> Result<(Option<String>, Option<String>)> {
    let titles = project.get("titles").and_then(Json::as_arr).cloned().unwrap_or_default();
    let mut menus: Vec<String> = vec![];
    for m in project.get("menus").and_then(Json::as_arr).cloned().unwrap_or_default() {
        match m.get("id") {
            Some(id) => menus.push(id.to_str()),
            None => return key_error(&Json::str("id")),
        }
    }
    let tid = |t: &Json| -> Result<String> {
        match t.get("id") {
            Some(id) => Ok(id.to_str()),
            None => key_error(&Json::str("id")),
        }
    };
    for t in &titles {
        let spec = t.get("auto_chapter_menu").cloned().unwrap_or(Json::Null);
        if spec.truthy() {
            let own = if let Json::Obj(_) = spec { s_get(&spec, "id").cloned().unwrap_or(Json::Null) } else { Json::Null };
            menus.push(if own.truthy() { own.to_str() } else { format!("chapters_{}", tid(t)?) });
        }
    }
    let n = unicode::strip(&lower(name)).to_string();
    let all = |c: char, s: &str| !s.is_empty() && s.chars().all(|x| x == c);
    if pages && (n == "next" || n == "next page" || all('>', &n)) {
        return Ok((Some("page:next".into()), None));
    }
    if pages && (["prev", "previous", "prev page", "previous page"].contains(&n.as_str()) || all('<', &n)) {
        return Ok((Some("page:prev".into()), None));
    }
    if ["play", "play all", "play movie", "play everything"].contains(&n.as_str()) && !titles.is_empty() {
        let a = if titles.len() > 1 && n != "play movie" { "playall".to_string() } else { format!("title:{}", tid(&titles[0])?) };
        return Ok((Some(a), None));
    }
    for t in &titles {
        let id = tid(t)?;
        let tname = t.get("name").map_or(String::new(), Json::to_str);
        if n == lower(&id) || n == lower(&tname) {
            return Ok((Some(format!("title:{id}")), None));
        }
    }
    if let Some((_, v)) = word_number(&n, &["chapter", "scene", "ch"], true) {
        if !titles.is_empty() && v >= 1 {
            return Ok((Some(format!("chapter:{}:{v}", tid(&titles[0])?)), None));
        }
    }
    for mid in &menus {
        if n == lower(mid) {
            return Ok((Some(format!("menu:{mid}")), None));
        }
    }
    if let Some(rest) = n.strip_prefix("audio") {
        let rest = skip_space(rest);
        let mut cs = rest.chars();
        if let (Some(c), None) = (cs.next(), cs.next()) {
            if let Some(d) = unicode::decimal(c) {
                if (1..=8).contains(&d) {
                    return Ok((Some(format!("audio:{c}")), None));
                }
            }
        }
    }
    for w in ["subtitles", "subtitle"] {
        if let Some(rest) = n.strip_prefix(w) {
            let rest = skip_space(rest);
            if rest == "off" {
                return Ok((Some("subtitle:off".into()), None));
            }
            if let Some((v, tail)) = digits(rest) {
                if tail.is_empty() {
                    if (1..=32).contains(&v) {
                        return Ok((Some(format!("subtitle:{rest}")), None));
                    }
                    break;
                }
            }
        }
    }
    Ok((None, Some(format!("no action could be guessed from the name {}", py::repr_str(name)))))
}

pub type Box4 = [i64; 4];

/// _union(boxes)
pub fn union(boxes: &[Box4]) -> Option<Box4> {
    let b: Vec<&Box4> = boxes.iter().filter(|b| b[2] > b[0] && b[3] > b[1]).collect();
    if b.is_empty() {
        return None;
    }
    Some([
        b.iter().map(|x| x[0]).min().unwrap(),
        b.iter().map(|x| x[1]).min().unwrap(),
        b.iter().map(|x| x[2]).max().unwrap(),
        b.iter().map(|x| x[3]).max().unwrap(),
    ])
}

/// _clip(box, w, h)
pub fn clip(b: Option<Box4>, w: i64, h: i64) -> Option<Box4> {
    let b = b?;
    let (l, t, r, bt) = (0.max(b[0]), 0.max(b[1]), w.min(b[2]), h.min(b[3]));
    if r > l && bt > t {
        Some([l, t, r, bt])
    } else {
        None
    }
}

/// _opacity(layer)
pub fn opacity(d: &Document, i: usize) -> f64 {
    let l = &d.records[i];
    let mut o = l.opacity as f64 / 255.0 * l.fill_opacity as f64 / 255.0;
    let mut p = l.parent;
    while let Some(k) = p {
        o *= d.records[k].opacity as f64 / 255.0;
        p = d.records[k].parent;
    }
    o
}

pub fn bounds(d: &Document, i: usize) -> Box4 {
    let l = &d.records[i];
    [l.left, l.top, l.right, l.bottom]
}

/// _alpha_union(layers, box): (w, h, white RGBA where the layers' alpha
/// reaches 128)
pub fn alpha_union(d: &Document, layers: &[usize], b: Box4) -> Result<(i64, i64, Vec<u8>)> {
    let [l, t, r, bt] = b;
    let (w, h) = (r - l, bt - t);
    let mut alpha = vec![0u8; (w * h).max(0) as usize];
    for &i in layers {
        let layer = &d.records[i];
        if layer.is_empty() || layer.is_group() {
            continue;
        }
        let px = d.rgba(i)?;
        let lw = layer.width();
        for y in t.max(layer.top)..bt.min(layer.bottom) {
            let row = (y - layer.top) * lw;
            let out = (y - t) * w;
            for x in l.max(layer.left)..r.min(layer.right) {
                let a = px[((row + x - layer.left) * 4 + 3) as usize];
                let k = (out + x - l) as usize;
                if a > alpha[k] {
                    alpha[k] = a;
                }
            }
        }
    }
    let mut rgba = vec![0u8; alpha.len() * 4];
    for (i, a) in alpha.iter().enumerate() {
        if *a >= 128 {
            rgba[i * 4..i * 4 + 4].copy_from_slice(&[255; 4]);
        }
    }
    Ok((w, h, rgba))
}

/// What import_psd asks of the computer.
pub trait PsdHost {
    /// tools.require(["ffmpeg"])
    fn require(&mut self) -> Result<()>;
    /// tools.find(name)
    fn find(&mut self, name: &str) -> String;
    /// tools.run(cmd, log=, what=, timeout=)
    fn run(&mut self, cmd: Vec<String>, log: &str, what: &str, timeout: i64) -> Result<()>;
    /// tempfile.mkdtemp(prefix=)
    fn mkdtemp(&mut self, prefix: &str) -> Result<String>;
}

const WHAT: &str = "ffmpeg (Photoshop import)";

fn ffmpeg(host: &mut dyn PsdHost) -> Vec<String> {
    let mut v = vec![host.find("ffmpeg")];
    v.extend(["-hide_banner", "-nostdin", "-y"].iter().map(|s| s.to_string()));
    v
}

fn write_png(path: &str, w: i64, h: i64, rgba: &[u8]) -> Result<()> {
    pyos::write(path, &psd::png_bytes(w, h, rgba)?)
}

#[allow(clippy::too_many_arguments)]
fn composite(
    d: &Document,
    layers: &[usize],
    out_png: &str,
    size: (i64, i64),
    background: &str,
    work: &str,
    log: &str,
    alpha: bool,
    host: &mut dyn PsdHost,
) -> Result<()> {
    let mut inputs: Vec<String> = vec![
        "-f".into(),
        "lavfi".into(),
        "-i".into(),
        format!("color=c={background}:s={}x{}:d=1{}", d.width, d.height, if alpha { ",format=rgba" } else { "" }),
    ];
    let mut chains = vec![];
    let mut cur = "0:v".to_string();
    let mut k = 0;
    for &i in layers {
        let l = &d.records[i];
        if l.is_empty() || l.is_group() {
            continue;
        }
        k += 1;
        let png = join(work, &format!("layer{k}.png"));
        write_png(&png, l.width(), l.height(), &d.rgba(i)?)?;
        inputs.push("-i".into());
        inputs.push(png);
        let op = opacity(d, i);
        let mix = if op < 0.999 { format!(",colorchannelmixer=aa={}", py::fixed(op, 4)) } else { String::new() };
        chains.push(format!("[{k}:v]format=rgba{mix}[l{k}]"));
        chains.push(format!("[{cur}][l{k}]overlay={}:{}:format=auto[c{k}]", l.left, l.top));
        cur = format!("c{k}");
    }
    let (w, h) = size;
    chains.push(format!(
        "[{cur}]scale={w}:{h}:flags=bicubic,setsar=1,format={}[out]",
        if alpha { "rgba" } else { "rgb24" }
    ));
    let mut cmd = ffmpeg(host);
    cmd.extend(inputs);
    cmd.extend(["-filter_complex".to_string(), chains.join(";"), "-map".into(), "[out]".into(), "-frames:v".into()]);
    cmd.extend(["1", "-update", "1"].iter().map(|s| s.to_string()));
    cmd.push(out_png.into());
    host.run(cmd, log, WHAT, 600)
}

/// display_width of a DVD disc of this standard and aspect ("a:b")
fn dvd_display_width(h: i64, aspect: &Json) -> Result<i64> {
    let Json::Str(a) = aspect else {
        return raise("AttributeError", format!("'{}' object has no attribute 'split'", aspect.class()));
    };
    let parts: Vec<&str> = a.split(':').collect();
    if parts.len() != 2 {
        return raise(
            "ValueError",
            if parts.len() < 2 {
                format!("not enough values to unpack (expected 2, got {})", parts.len())
            } else {
                "too many values to unpack (expected 2)".to_string()
            },
        );
    }
    let num = |s: &str| -> Result<f64> {
        match py::int_of(s)? {
            Json::Int(i) => Ok(i as f64),
            other => Ok(other.f()),
        }
    };
    let (x, y) = (num(parts[0])?, num(parts[1])?);
    if y == 0.0 {
        return raise("ZeroDivisionError", "division by zero");
    }
    Ok(py::round_i(h as f64 * (x / y) / 2.0) * 2)
}

fn note(level: &str, message: String) -> Json {
    Json::Obj(vec![("level".into(), Json::str(level)), ("message".into(), Json::Str(message))])
}

/// import_psd(psd_path, project, menu_id, out_dir, rel_base): (the menu,
/// the notes)
pub fn import_psd(
    psd_path: &str,
    project: &Json,
    menu_id: &str,
    out_dir: &str,
    rel_base: &str,
    host: &mut dyn PsdHost,
) -> Result<(Json, Vec<Json>)> {
    // (a standard other than NTSC or PAL is said, not KeyError; §411)
    let disc = match project {
        Json::Obj(_) => project.get("disc").cloned().unwrap_or(Json::Null),
        _ => Json::Null,
    };
    let std_name = match &disc {
        Json::Obj(_) => disc.get("standard").cloned().unwrap_or(Json::Null),
        _ => Json::Null,
    };
    let Some((sw, sh, _)) = std_name.as_str().and_then(crate::model::standard) else {
        return oncemore(
            "OncemoreError",
            format!("the disc standard {} is not NTSC or PAL", std_name.repr()),
            vec![("hint", Json::str("set the project's disc.standard to NTSC or PAL"))],
        );
    };
    host.require()?;
    let d = psd::read_path(psd_path)?;
    let (ww, hh) = (sw, sh);
    let dw = dvd_display_width(hh, &disc.get("aspect").cloned().unwrap_or(Json::str("16:9")))?;
    let (sx, sy) = (ww as f64 / d.width as f64, hh as f64 / d.height as f64);
    let (fx, fy) = (dw as f64 / d.width as f64, hh as f64 / d.height as f64);
    let mut notes = vec![];
    let menus = project.get("menus").and_then(Json::as_arr).cloned().unwrap_or_default();
    let old = menus.into_iter().find(|m| m.get("id").is_some_and(|i| json::py_eq(i, &Json::str(menu_id))));
    let mut old_buttons: Vec<(String, Json)> = vec![];
    if let Some(o) = &old {
        for x in o.get("buttons").and_then(Json::as_arr).cloned().unwrap_or_default() {
            let id = x.get("id").map(Json::to_str).unwrap_or_default();
            json::set(&mut old_buttons, &id, x.clone());
        }
    }
    let walk = d.walk();
    let rec = |i: usize| &d.records[i];
    let groups: Vec<usize> = walk.iter().copied().filter(|&i| rec(i).is_group() && rec(i).name.starts_with(BUTTON)).collect();
    if groups.is_empty() {
        notes.push(note(
            "warning",
            "no layer group is named \"(+) ...\"; the menu has the artwork but no buttons".into(),
        ));
    }
    let mut in_button = std::collections::HashSet::new();
    for &g in &groups {
        for l in d.walk_layer(g) {
            in_button.insert(l);
        }
    }
    let pages: Vec<usize> = walk
        .iter()
        .copied()
        .filter(|&i| rec(i).is_group() && rec(i).parent.is_none() && lower(&rec(i).name).starts_with(PAGE))
        .collect();
    let mut page_of: Vec<(usize, i64)> = vec![];
    let set_page = |page_of: &mut Vec<(usize, i64)>, i: usize, n: i64| match page_of.iter_mut().find(|(k, _)| *k == i) {
        Some(e) => e.1 = n,
        None => page_of.push((i, n)),
    };
    for (n, &pg) in pages.iter().enumerate() {
        set_page(&mut page_of, pg, n as i64 + 1);
        for l in d.walk_layer(pg) {
            set_page(&mut page_of, l, n as i64 + 1);
        }
    }
    let in_page = |i: usize| page_of.iter().find(|(k, _)| *k == i).map(|(_, n)| *n);
    let shown = |i: usize| {
        let mut at = Some(i);
        while let Some(k) = at {
            if !rec(k).visible && !(rec(k).parent.is_none() && in_page(k).is_some()) {
                return false;
            }
            at = rec(k).parent;
        }
        true
    };
    let mut special = std::collections::HashSet::new();
    for &i in &walk {
        if is_highlight(&rec(i).name) {
            special.insert(i);
            if !in_button.contains(&i) {
                notes.push(note(
                    "info",
                    format!(
                        "highlight layer {} is not inside a \"(+)\" button group and was left out",
                        py::repr_str(&rec(i).name)
                    ),
                ));
            }
        } else if rec(i).name.starts_with(THUMB) && in_button.contains(&i) {
            special.insert(i);
        }
    }
    pyos::makedirs(out_dir, true)?;
    let rel = |p: &str| relpath(p, rel_base);
    let work = host.mkdtemp("oncemore-psd-")?;
    let log = join(&work, "import.log");
    let bg_png = join(out_dir, &format!("{menu_id}-background.png"));
    let mut buttons: Vec<Json> = vec![];
    let mut page_pics: Vec<Json> = vec![];
    let r = (|| -> Result<()> {
        let visible_special = walk.iter().any(|&x| special.contains(&x) && d.effective_visible(x));
        let merged = if !visible_special && pages.is_empty() { d.composite()? } else { None };
        if let Some(m) = &merged {
            let raw = join(&work, "merged.png");
            write_png(&raw, d.width, d.height, m)?;
            let mut cmd = ffmpeg(host);
            cmd.extend(
                [
                    "-f".to_string(),
                    "lavfi".into(),
                    "-i".into(),
                    format!("color=c=black:s={}x{}:d=1", d.width, d.height),
                    "-i".into(),
                    raw,
                    "-filter_complex".into(),
                    format!("[0:v][1:v]overlay=0:0:format=auto,scale={dw}:{hh}:flags=bicubic,setsar=1,format=rgb24[out]"),
                    "-map".into(),
                    "[out]".into(),
                    "-frames:v".into(),
                    "1".into(),
                    "-update".into(),
                    "1".into(),
                    bg_png.clone(),
                ],
            );
            host.run(cmd, &log, WHAT, 300)?;
        } else {
            let art: Vec<usize> = walk
                .iter()
                .rev()
                .copied()
                .filter(|&x| d.effective_visible(x) && !special.contains(&x) && in_page(x).is_none())
                .collect();
            composite(&d, &art, &bg_png, (dw, hh), "black", &work, &log, false, host)?;
            if !pages.is_empty() {
                notes.push(note(
                    "info",
                    format!(
                        "{} pages: the background was rebuilt from the layers outside them (layer effects such \
                         as shadows are not included), and each page's artwork is a picture on that page",
                        pages.len()
                    ),
                ));
            } else if visible_special {
                notes.push(note(
                    "info",
                    "highlight or thumbnail layers are visible in the file, so the background was rebuilt from \
                     the layers (layer effects such as shadows are not included); hide them and save with \
                     Maximize Compatibility for an exact background"
                        .into(),
                ));
            } else {
                notes.push(note(
                    "info",
                    "the file has no flattened image; the background was rebuilt from the layers".into(),
                ));
            }
        }
        let mut odd: Vec<String> = walk
            .iter()
            .filter(|&&x| d.effective_visible(x) && !rec(x).is_group() && rec(x).blend_mode != "norm")
            .map(|&x| unicode::strip(&rec(x).blend_mode).to_string())
            .collect();
        odd.sort();
        odd.dedup();
        if !odd.is_empty() && merged.is_none() {
            notes.push(note("info", format!("blend modes {} were drawn as normal", odd.join(", "))));
        }
        let adjust = walk.iter().any(|&x| rec(x).kind == "adjustment" && d.effective_visible(x));
        if adjust && merged.is_none() {
            notes.push(note("info", "adjustment layers are not applied".into()));
        }
        for (n, &pg) in pages.iter().enumerate() {
            let n = n + 1;
            let art: Vec<usize> =
                d.walk_layer(pg).into_iter().rev().filter(|&x| shown(x) && !special.contains(&x) && x != pg).collect();
            if !art.iter().any(|&x| !rec(x).is_group() && !rec(x).is_empty()) {
                continue;
            }
            let png = join(out_dir, &format!("{menu_id}-page{n}.png"));
            composite(&d, &art, &png, (dw, hh), "black@0.0", &work, &log, true, host)?;
            page_pics.push(Json::Obj(vec![
                ("file".into(), Json::Str(rel(&png))),
                ("x".into(), Json::Int(0)),
                ("y".into(), Json::Int(0)),
                ("w".into(), Json::Int(ww)),
                ("h".into(), Json::Int(hh)),
                ("page".into(), Json::Int(n as i64)),
            ]));
        }
        let mut used = vec![];
        for &g in &groups {
            let name = match clean(&rec(g).name, BUTTON) {
                s if s.is_empty() => "button".to_string(),
                s => s,
            };
            let bid = slug(&name, &mut used);
            let kids = d.walk_layer(g);
            let hls: Vec<usize> = kids.iter().copied().filter(|&x| is_highlight(&rec(x).name)).collect();
            let thumbs: Vec<usize> = kids.iter().copied().filter(|&x| rec(x).name.starts_with(THUMB)).collect();
            let art: Vec<usize> = kids.iter().copied().filter(|&x| !special.contains(&x) && shown(x)).collect();
            let boxes: Vec<Box4> =
                kids.iter().filter(|&&x| !rec(x).is_group() && !rec(x).is_empty()).map(|&x| bounds(&d, x)).collect();
            let Some(area) = clip(union(&boxes), d.width, d.height) else {
                notes.push(note(
                    "warning",
                    format!("button group {} is empty or off the canvas and was left out", py::repr_str(&rec(g).name)),
                ));
                continue;
            };
            let source = if hls.is_empty() { art } else { hls.clone() };
            if hls.is_empty() {
                notes.push(note(
                    "info",
                    format!(
                        "button {} has no (=1) highlight layer; it lights up in the shape of its artwork",
                        py::repr_str(&bid)
                    ),
                ));
            }
            let sb: Vec<Box4> = source.iter().filter(|&&x| !rec(x).is_empty()).map(|&x| bounds(&d, x)).collect();
            let hl_box = clip(union(&sb), d.width, d.height).unwrap_or(area);
            let (w, h, rgba) = alpha_union(&d, &source, hl_box)?;
            if !rgba.iter().skip(3).step_by(4).any(|a| *a != 0) {
                notes.push(note(
                    "warning",
                    format!("the highlight of button {} is empty and was left out", py::repr_str(&bid)),
                ));
                continue;
            }
            let raw = join(&work, &format!("{bid}.png"));
            write_png(&raw, w, h, &rgba)?;
            let hl_png = join(out_dir, &format!("{menu_id}-{bid}-highlight.png"));
            let (pw, ph) = (2.max(py::round_i(w as f64 * fx)), 2.max(py::round_i(h as f64 * fy)));
            let mut cmd = ffmpeg(host);
            cmd.extend([
                "-i".to_string(),
                raw,
                "-vf".into(),
                format!("scale={pw}:{ph}:flags=bicubic,format=rgba"),
                "-frames:v".into(),
                "1".into(),
                "-update".into(),
                "1".into(),
                hl_png.clone(),
            ]);
            host.run(cmd, &log, WHAT, 300)?;
            let mut btn: Vec<(String, Json)> = vec![
                ("id".into(), Json::str(&bid)),
                ("x".into(), Json::Int(py::round_i(hl_box[0] as f64 * sx))),
                ("y".into(), Json::Int(py::round_i(hl_box[1] as f64 * sy))),
                ("width".into(), Json::Int(8.max(py::round_i(w as f64 * sx)))),
                ("highlight_image".into(), Json::Str(rel(&hl_png))),
            ];
            if let Some((_, prev)) = old_buttons.iter().find(|(k, _)| *k == bid) {
                if prev.truthy() {
                    for k in ["action", "nav", "auto_activate"] {
                        if let Some(v) = prev.get(k) {
                            btn.push((k.into(), v.clone()));
                        }
                    }
                }
            }
            if !btn.iter().any(|(k, _)| k == "action") {
                let (action, why) = guess_action(&name, project, !pages.is_empty())?;
                let action = match action {
                    Some(a) => a,
                    None => {
                        let titles = project.get("titles").and_then(Json::as_arr).cloned().unwrap_or_default();
                        let a = match titles.first() {
                            Some(t) => format!("title:{}", t.get("id").map(Json::to_str).unwrap_or_default()),
                            None => "stop".to_string(),
                        };
                        let tail = a.split_once(':').map_or(a.as_str(), |(_, b)| b).to_string();
                        notes.push(note(
                            "info",
                            format!("button {}: {}; it plays {tail} for now", py::repr_str(&bid), why.unwrap_or_default()),
                        ));
                        a
                    }
                };
                btn.push(("action".into(), Json::Str(action)));
            }
            if !thumbs.is_empty() {
                let tbs: Vec<Box4> = thumbs.iter().map(|&x| bounds(&d, x)).collect();
                let tb = clip(union(&tbs), d.width, d.height);
                let action = btn.iter().find(|(k, _)| k == "action").map(|(_, v)| v.to_str()).unwrap_or_default();
                let kind = action.split(':').next().unwrap_or("").to_string();
                match tb {
                    Some(tb) if kind == "title" || kind == "chapter" => {
                        btn.push((
                            "thumbnail".into(),
                            Json::Obj(vec![
                                ("x".into(), Json::Int(py::round_i(tb[0] as f64 * sx))),
                                ("y".into(), Json::Int(py::round_i(tb[1] as f64 * sy))),
                                ("w".into(), Json::Int(8.max(py::round_i((tb[2] - tb[0]) as f64 * sx)))),
                                ("h".into(), Json::Int(8.max(py::round_i((tb[3] - tb[1]) as f64 * sy)))),
                            ]),
                        ));
                    }
                    _ => notes.push(note(
                        "info",
                        format!("button {}: the (%) thumbnail needs a title or chapter action", py::repr_str(&bid)),
                    )),
                }
            }
            if let Some(n) = in_page(g) {
                btn.push(("page".into(), Json::Int(n)));
            }
            buttons.push(Json::Obj(btn));
        }
        Ok(())
    })();
    pyos::rmtree(&work);
    r?;
    let mut menu: Vec<(String, Json)> = match &old {
        Some(Json::Obj(o)) => o.clone(),
        _ => vec![],
    };
    let ids: Vec<String> = buttons.iter().map(|b| b.get("id").map(Json::to_str).unwrap_or_default()).collect();
    json::set(&mut menu, "id", Json::str(menu_id));
    json::set(&mut menu, "background", Json::Str(rel(&bg_png)));
    json::set(&mut menu, "buttons", Json::Arr(buttons));
    menu.retain(|(k, _)| !["texts", "shapes", "images", "pages"].contains(&k.as_str()));
    if !pages.is_empty() {
        menu.push(("pages".into(), Json::Int(pages.len() as i64)));
        if !page_pics.is_empty() {
            menu.push(("images".into(), Json::Arr(page_pics)));
        }
    }
    let default = menu.iter().find(|(k, _)| k == "default_button").map(|(_, v)| v.clone()).unwrap_or(Json::Null);
    if !matches!(&default, Json::Str(s) if ids.contains(s)) {
        menu.retain(|(k, _)| k != "default_button");
    }
    let mut horizontal: Vec<i64> = vec![];
    let mut vertical: Vec<i64> = vec![];
    for (kind, pos) in d.guides() {
        if kind == "vertical" && 0.0 <= pos * sx && pos * sx <= ww as f64 {
            vertical.push(py::round_i(pos * sx));
        } else if kind == "horizontal" && 0.0 <= pos * sy && pos * sy <= hh as f64 {
            horizontal.push(py::round_i(pos * sy));
        }
    }
    for v in [&mut horizontal, &mut vertical] {
        v.sort();
        v.dedup();
    }
    if !horizontal.is_empty() || !vertical.is_empty() {
        let ints = |v: &[i64]| Json::Arr(v.iter().map(|x| Json::Int(*x)).collect());
        let mut g = vec![];
        if !horizontal.is_empty() {
            g.push(("horizontal".to_string(), ints(&horizontal)));
        }
        if !vertical.is_empty() {
            g.push(("vertical".to_string(), ints(&vertical)));
        }
        json::set(&mut menu, "guides", Json::Obj(g));
    }
    json::set(&mut menu, "psd", Json::Str(rel(&abspath(psd_path))));
    Ok((Json::Obj(menu), notes))
}
