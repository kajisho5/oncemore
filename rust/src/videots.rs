//! oncemore.videots's calculations (DECISIONS §409): the colours of a
//! menu's buttons as the subpicture takes them, the times vtskit counts,
//! how many buttons a menu can have, a still menu's hold, and the
//! vtskit.lang.Disc of the project, made with the vtskit crate (vendored in
//! rust/vendor, DECISIONS §415), and the writer itself: VIDEO_TS from the
//! project, its encoded streams and its menus' layouts, through the crate's
//! titleset and vmg writers (step 9a, DECISIONS §428).

use crate::errors::Result;
use crate::json::Json;
use crate::model::{Menu, Project};
use crate::{png4, py};

/// MAX_MENU_SECONDS of oncemore.menu: a DVD menu's longest loop
pub const MAX_MENU_SECONDS: f64 = 1800.0;

/// ycc(colour): (Y, Cr, Cb, contrast), BT.601 as spumux converts them
pub fn ycc(colour: &str) -> Result<[i64; 4]> {
    let [r, g, b, a] = png4::parse_color(colour)?;
    let (r, g, b) = (r as f64, g as f64, b as f64);
    let clamp = |v: f64| 0.max(255.min(py::round_i(v)));
    let y = 16.0 + (65.738 * r + 129.057 * g + 25.064 * b) / 256.0;
    let cr = 128.0 + (112.439 * r - 94.154 * g - 18.285 * b) / 256.0;
    let cb = 128.0 + (-37.945 * r - 74.494 * g + 112.439 * b) / 256.0;
    Ok([clamp(y), clamp(cr), clamp(cb), a >> 4])
}

/// clock(seconds, fps): a time of the recording in vtskit's nominal frames
pub fn clock(seconds: f64, fps: (i64, i64)) -> f64 {
    let (num, den) = fps;
    let nominal = py::round_i(num as f64 / den as f64);
    seconds * num as f64 / (den * nominal) as f64
}

/// menu_buttons_most(project): 36, or 18 on a 16:9 disc (wide and
/// letterbox groups): 36 shared between vtskit.menu.groups(wide, True,
/// not wide)
pub fn menu_buttons_most(p: &Project) -> i64 {
    let wide = p.disc.aspect == "16:9";
    let kinds = vtskit::menu::groups(wide, true, !wide);
    if kinds.is_empty() {
        36
    } else {
        36 / kinds.len() as i64
    }
}

/// menu.menu_seconds(menu, probe, longest): `probe(path)` is encode.probe
/// (ffprobe's answer as a dict), given by the caller.
pub fn menu_seconds(m: &Menu, probe: &mut dyn FnMut(&Json) -> Result<Json>, longest: Option<f64>) -> Result<f64> {
    if let Some(d) = m.duration.filter(|d| *d != 0.0) {
        return Ok(d);
    }
    for (file, start) in [(&m.background_video, 0.0), (&m.audio, m.audio_start)] {
        let Some(path) = file else { continue };
        if path.is_empty() {
            continue;
        }
        let d = probe(&Json::str(path))?.get("duration").cloned().unwrap_or(Json::Null);
        if d.truthy() {
            let d = py::max2(d.f() - start, 1.0);
            return Ok(match longest {
                None => d,
                Some(l) => py::min2(d, l),
            });
        }
    }
    Ok(5.0)
}

/// still_time(menu): None (it loops), "infinite", or its hold in seconds
pub fn still_time(m: &Menu, probe: &mut dyn FnMut(&Json) -> Result<Json>) -> Result<Json> {
    if !m.still {
        return Ok(Json::Null);
    }
    if matches!(m.loop_, Json::Null) {
        return Ok(Json::str("infinite"));
    }
    let seconds = match m.duration.filter(|d| *d != 0.0) {
        Some(d) => d,
        None if m.background_video.as_deref().is_some_and(|s| !s.is_empty())
            || m.audio.as_deref().is_some_and(|s| !s.is_empty()) =>
        {
            menu_seconds(m, probe, Some(MAX_MENU_SECONDS))?
        }
        None => 5.0,
    };
    let r = match py::round(seconds)? {
        Json::Int(i) => i,
        _ if seconds < 0.0 => i64::MIN,
        _ => i64::MAX,
    };
    Ok(Json::Int(1.max(254.min(r))))
}

/// disc_of(project): {(titleset, number): global number}, the video
/// manager's (count, entries) and each titleset's.
pub struct LangDisc {
    pub titles: Vec<((i64, i64), i64)>,
    pub vmgm: (i64, Vec<(String, i64)>),
    pub sets: Vec<(i64, i64, Vec<(String, i64)>)>,
}

impl LangDisc {
    /// The vtskit.lang.Disc itself, which compiles the project's command
    /// texts (lang.Disc(titles, vmgm, sets) as disc_of makes it)
    pub fn lang(&self) -> vtskit::lang::Disc {
        let menus = |count: i64, entries: &[(String, i64)]| vtskit::lang::Menus { count, entries: entries.to_vec() };
        vtskit::lang::Disc::new(
            &self.titles,
            Some(menus(self.vmgm.0, &self.vmgm.1)),
            self.sets.iter().map(|(ts, count, entries)| (*ts, menus(*count, entries))).collect(),
        )
    }
}

pub fn disc_of(p: &Project) -> LangDisc {
    let mut titles: Vec<((i64, i64), i64)> = vec![];
    for t in &p.titles {
        let k = (t.titleset, t.number);
        match titles.iter_mut().find(|(x, _)| *x == k) {
            Some(e) => e.1 = t.global_number,
            None => titles.push((k, t.global_number)),
        }
    }
    let vmgm = if p.menus.is_empty() { (0, vec![]) } else { (1, vec![("title".to_string(), 1)]) };
    let mut sets = vec![];
    for ts in 1..=p.titleset_count().unwrap_or(0) {
        sets.push(if p.menus.is_empty() {
            (ts, 0, vec![])
        } else if ts == 1 {
            let count = p.menus.iter().map(|m| m.loop_pgc).max().unwrap_or(0) + p.link_transitions().len() as i64;
            (ts, count, vec![("root".to_string(), 1)])
        } else {
            (ts, 1, vec![("root".to_string(), 1)])
        });
    }
    LangDisc { titles, vmgm, sets }
}

/// A vtskit crate error as the Python one: VtsError, OSError, or the
/// exception Python would not catch.
pub fn vt<T>(r: vtskit::errors::Result<T>) -> Result<T> {
    r.or_else(|e| match e {
        vtskit::errors::Error::Vts(m) => crate::errors::raise("VtsError", m),
        vtskit::errors::Error::Os(m) => crate::errors::raise("OSError", m),
        vtskit::errors::Error::Uncaught(k, m) => crate::errors::raise(k, m),
    })
}

/// An io::Error as Python's OSError.
pub fn os_err(e: &std::io::Error, path: &str) -> crate::errors::PyErr {
    match vtskit::errors::os_error(e, path) {
        vtskit::errors::Error::Os(m) | vtskit::errors::Error::Vts(m) => crate::errors::PyErr { kind: "OSError".into(), message: m },
        vtskit::errors::Error::Uncaught(k, m) => crate::errors::PyErr { kind: k.into(), message: m },
    }
}

/// A menu's layout as videots.write takes it: its buttons (ButtonGeom)
/// and the canvas of their shapes.
pub type Layout = (Vec<crate::menu::ButtonGeom>, png4::Canvas);

fn ints4(c: [i64; 4]) -> Vec<vtskit::py::Val> {
    c.iter().map(|v| vtskit::py::Val::Int(*v)).collect()
}

fn cmds(c: Vec<[u8; 8]>) -> Vec<Vec<u8>> {
    c.into_iter().map(|x| x.to_vec()).collect()
}

fn jint(v: &Json) -> i64 {
    match v {
        Json::Int(i) => *i,
        Json::Bool(b) => *b as i64,
        Json::Float(f) => *f as i64,
        _ => 0,
    }
}

fn opt_str(v: &Json) -> Option<String> {
    match v {
        Json::Null => None,
        v => Some(v.to_str()),
    }
}

fn need<'a>(o: &'a Json, k: &str) -> Result<&'a Json> {
    match o.get(k) {
        Some(v) => Ok(v),
        None => crate::errors::key_error(&Json::str(k)),
    }
}

/// _menu(project, disc, m, stream, geoms, overlay, buttons_texts, pre, post, cells, entry)
#[allow(clippy::too_many_arguments)]
fn menu_chain(p: &Project, disc: &mut vtskit::lang::Disc, m: &Menu, stream: Option<String>,
              geoms: &[crate::menu::ButtonGeom], kinds: Option<&png4::Canvas>, texts: &[String], pre: &str,
              post: &str, cells: Vec<vtskit::py::Num>, entry: Option<&str>,
              probe: &mut dyn FnMut(&Json) -> Result<Json>) -> Result<vtskit::menu::Menu> {
    use vtskit::py::Val;
    let (commands, post_cmds) = if geoms.is_empty() {
        (vec![], vt(disc.compile(post, "vtsm", 1))?)
    } else {
        vt(disc.menu(texts, post, "vtsm", 1))?
    };
    let ids: Vec<&str> = geoms.iter().map(|g| g.id.as_str()).collect();
    let mut buttons = vec![];
    for (g, cmd) in geoms.iter().zip(commands) {
        let mut to = [0i64; 4];
        for (k, d) in ["up", "down", "left", "right"].iter().enumerate() {
            if let Some(Json::Str(target)) = g.nav.get(d) {
                if let Some(i) = ids.iter().position(|x| x == target) {
                    to[k] = i as i64 + 1;
                }
            }
        }
        buttons.push(vtskit::menu::Button {
            rect: (g.rect[0], g.rect[1], g.rect[2], g.rect[3]),
            command: cmd.to_vec(),
            up: to[0],
            down: to[1],
            left: to[2],
            right: to[3],
            auto: g.auto,
        });
    }
    let ink = |c: &Json| -> Result<Option<Vec<Val>>> { Ok(if c.truthy() { Some(ints4(ycc(&c.to_str())?)) } else { None }) };
    let (mut overlay, mut inks) = (None, vec![]);
    if let Some(kinds) = kinds.filter(|_| !geoms.is_empty()) {
        let (codes, colours) = crate::lights::dvd_codes(m, geoms, kinds)?;
        overlay = Some(vt(vtskit::spu::Overlay::new(kinds.width, kinds.height, codes))?);
        for c in &colours {
            inks.push(c.iter().map(ink).collect::<Result<Vec<_>>>()?);
        }
    }
    let mut first = if inks.is_empty() { vec![] } else { inks.remove(0) }.into_iter();
    let normal = first.next().unwrap_or(ink(&m.normal_color)?);
    let (chosen, pressed) = (first.next().flatten(), first.next().flatten());
    let pre = if pre.is_empty() { vec![] } else { cmds(vt(disc.compile(pre, "vtsm", 1))?) };
    let still = match still_time(m, probe)? {
        Json::Null => Val::None,
        Json::Str(s) => Val::Str(s),
        Json::Int(i) => Val::Int(i),
        other => Val::Float(other.f()),
    };
    let up = if m.return_to.truthy() {
        match p.menu(&m.return_to.to_str()) {
            Some(r) => r.number,
            None => return crate::errors::raise("AttributeError", "'NoneType' object has no attribute 'number'"),
        }
    } else {
        0
    };
    let letterbox = buttons.len() as i64 <= menu_buttons_most(p);
    Ok(vtskit::menu::Menu {
        stream,
        buttons,
        overlay,
        highlight: chosen.map_or_else(|| Ok(ints4(ycc(&m.highlight_color.to_str())?)), Ok)?,
        select: pressed.map_or_else(|| Ok(ints4(ycc(&m.select_color.to_str())?)), Ok)?,
        normal,
        cells,
        pre,
        post: cmds(post_cmds),
        entry: entry.map(String::from),
        first_button: 0,
        button_offset: if geoms.is_empty() { 0 } else { jint(&m.button_offset) },
        uops: crate::uops::dvd_mask(&m.prohibit.iter().map(|x| Json::str(x)).collect::<Vec<_>>())? as i64,
        still,
        up: Val::Int(up),
        letterbox_buttons: Val::Bool(letterbox),
        emphasis: inks,
    })
}

fn commands_menu(pre: Vec<[u8; 8]>, entry: Option<&str>) -> vtskit::menu::Menu {
    vtskit::menu::Menu { stream: None, pre: cmds(pre), entry: entry.map(String::from), ..Default::default() }
}

/// write(project, menu_files, title_files, dest, transition_files, layouts,
/// palettes, angle_files): <dest>/VIDEO_TS written; the files written,
/// sorted. `menu_files`, `title_files`, `transition_files`, `palettes`
/// and `angle_files` are the dicts Python takes (a menu with its buttons
/// after the loop point: [intro, loop]); `probe` is encode.probe, `py311`
/// as author.vmgm_title_command takes it.
#[allow(clippy::too_many_arguments)]
pub fn write(p: &Project, menu_files: &Json, title_files: &Json, dest: &str, transition_files: &Json,
             layouts: &[(String, Layout)], palettes: &Json, angle_files: &Json,
             probe: &mut dyn FnMut(&Json) -> Result<Json>, py311: bool) -> Result<Vec<String>> {
    use crate::author;
    use std::collections::BTreeMap;
    use vtskit::py::Num;
    use vtskit::titleset::{Audio, Part, Subpicture, Title as VTitle};
    let mut disc = disc_of(p).lang();
    let video_ts = crate::pypath::join(dest, "VIDEO_TS");
    let pan_scan = p.disc.aspect != "16:9";
    let fps = p.disc.fps();

    let mut chains: BTreeMap<i64, vtskit::menu::Menu> = BTreeMap::new();
    for m in &p.menus {
        let Some((_, (geoms, canvas))) = layouts.iter().find(|(k, _)| *k == m.id) else {
            return crate::errors::key_error(&Json::str(&m.id));
        };
        let texts = m.buttons.iter().map(|b| author::menu_button_command(p, m, b)).collect::<Result<Vec<_>>>()?;
        let pre = author::menu_pre(p, m)?;
        let post = author::ended(author::menu_post(p, m)?);
        let entry = if m.number == 1 { Some("root") } else { None };
        let files = need(menu_files, &m.id)?;
        if m.buttons_at_loop {
            let pair = match files {
                Json::Arr(a) if a.len() == 2 => (a[0].to_str(), a[1].to_str()),
                _ => return crate::errors::value_error("not enough values to unpack (expected 2)"),
            };
            let intro = menu_chain(p, &mut disc, m, Some(pair.0), &[], None, &[], &pre,
                                   &format!("jump menu {};", m.loop_pgc), vec![Num::Float(0.0)], entry, probe)?;
            chains.insert(m.number, intro);
            let again = author::button_pre(p, m, true)?.join(" ");
            let lp = menu_chain(p, &mut disc, m, Some(pair.1), geoms, Some(canvas), &texts, &again, &post,
                                vec![Num::Float(0.0)], None, probe)?;
            chains.insert(m.loop_pgc, lp);
        } else {
            let cells = if m.loop_point != 0.0 {
                vec![Num::Float(0.0), Num::Float(clock(m.loop_point, fps))]
            } else {
                vec![Num::Float(0.0)]
            };
            let c = menu_chain(p, &mut disc, m, Some(files.to_str()), geoms, Some(canvas), &texts, &pre, &post, cells,
                               entry, probe)?;
            chains.insert(m.number, c);
        }
    }
    for (key, pgcn) in author::transition_pgcs(p) {
        let first = key.as_arr().and_then(|a| a.first().cloned()).unwrap_or(Json::Null);
        let stream = match transition_files.get(&first.to_str()) {
            Some(v) => v.to_str(),
            None => return crate::errors::key_error(&first),
        };
        let post = cmds(vt(disc.compile(&author::ended(author::transition_post(p, &key)?), "vtsm", 1))?);
        chains.insert(pgcn, vtskit::menu::Menu { stream: Some(stream), post, ..Default::default() });
    }
    let numbers: Vec<i64> = chains.keys().copied().collect();
    if !chains.is_empty() && numbers != (1..=chains.len() as i64).collect::<Vec<_>>() {
        let shown = numbers.iter().map(|n| n.to_string()).collect::<Vec<_>>().join(", ");
        return crate::errors::value_error(format!("menu program chains are not numbered in order: [{shown}]"));
    }

    let mut sets = vec![];
    let sub_langs = p.subtitle_langs();
    let forced_streams = p.forced_streams();
    let audio_langs = p.audio_langs();
    for ts in 1..=p.titleset_count().unwrap_or(0) {
        let titles = p.titleset_titles(ts);
        let mut menus: Vec<vtskit::menu::Menu> = if ts == 1 { chains.values().cloned().collect() } else { vec![] };
        if ts > 1 && !p.menus.is_empty() {
            let (nav, key) = (author::NAV_REG, author::MENUKEY_REG);
            let target = if p.uses_remote_menu() {
                format!("{nav} = {key}; if ({nav} == 0) {{ {nav} = 1; }}")
            } else {
                format!("{nav} = 1;")
            };
            let pre = vt(disc.compile(&format!("{target} jump vmgm menu entry title;"), "vtsm", ts))?;
            menus.push(commands_menu(pre, Some("root")));
        }
        if titles.is_empty() {
            return crate::errors::value_error(if py311 { "max() arg is an empty sequence" } else { "max() iterable argument is empty" });
        }
        let n_audio = titles.iter().map(|t| t.audio_tracks.len()).max().unwrap_or(0).max(1);
        let mut langs = audio_langs.clone();
        langs.extend(std::iter::repeat_n(Json::Null, n_audio));
        langs.truncate(n_audio);
        let first = titles[0];
        let channels = if first.audio_codec == Json::str("lpcm") { 2 } else { jint(&first.audio_channels) };
        let audio: Vec<Audio> = langs.iter().map(|l| Audio { lang: opt_str(l), channels }).collect();
        let mut vts_titles = vec![];
        for t in &titles {
            let tf = crate::clips::title_fps(t.video_mode.as_deref(), p);
            let fj = [Json::Int(tf.0), Json::Int(tf.1)];
            let chapters: Vec<Json> = t.chapters.iter().map(|c| Json::Float(*c)).collect();
            let points: Vec<f64> = crate::project::chapter_points(&chapters, &fj)?.1.into_iter().map(|x| clock(x, fps)).collect();
            let held = t.slideshow.as_ref().is_some_and(|s| s.advance == Json::str("manual"));
            let ends = author::item_end_chapters(p, &t.id);
            let pre = author::title_pre(p, t)?;
            let mut cell_commands = vec![];
            for k in ends {
                let c = vt(disc.compile(&format!("if ({} == {k}) jump pgc tail;", author::ITEM_END_REG), "vts", ts))?;
                let c0 = match c.first() {
                    Some(c) => c.to_vec(),
                    None => return crate::errors::raise("IndexError", "list index out of range"),
                };
                match cell_commands.iter_mut().find(|(x, _): &&mut (i64, Vec<u8>)| *x == k) {
                    Some(e) => e.1 = c0,
                    None => cell_commands.push((k, c0)),
                }
            }
            let angles = match angle_files.get(&t.id) {
                Some(Json::Arr(a)) if !a.is_empty() => Some(a.iter().map(Json::to_str).collect::<Vec<_>>()),
                _ => None,
            };
            let post_text = author::ended(author::end_command(p, &t.end_action, Some(t))?);
            let mut palette: Vec<(i64, i64, i64)> = match palettes.get(&t.id) {
                Some(Json::Arr(a)) => a
                    .iter()
                    .map(|c| {
                        let v = c.as_arr().cloned().unwrap_or_default();
                        let n = |i: usize| v.get(i).map(jint).unwrap_or(0);
                        (n(0), n(1), n(2))
                    })
                    .collect(),
                _ => vec![],
            };
            let mut buttons = vec![];
            let post = if !t.buttons.is_empty() {
                let (commands, post) = crate::titlebuttons::compile_buttons(p, &mut disc, t, &post_text)?;
                buttons = crate::titlebuttons::vts_buttons(t, tf, &cmds(commands))?;
                let ((hl, sel), _) = crate::titlebuttons::colours(t)?;
                palette = vec![(hl[0], hl[1], hl[2]), (sel[0], sel[1], sel[2])];
                post
            } else {
                vt(disc.compile(&post_text, "vts", ts))?
            };
            let pre = match pre {
                Some(text) if !text.is_empty() => cmds(vt(disc.compile(&text, "vts", ts))?),
                _ => vec![],
            };
            let own = match title_files.get(&t.id) {
                Some(v) => v.to_str(),
                None => return crate::errors::key_error(&Json::str(&t.id)),
            };
            // (a title with buttons over it has their shapes in as many streams as the disc has subtitles)
            let n_sub = if t.buttons.is_empty() || crate::contract::as_1_6() { t.subtitles.len() } else { sub_langs.len() };
            vts_titles.push(VTitle {
                stream: if angles.is_some() { None } else { Some(own.clone()) },
                chapters: points.iter().map(|x| Num::Float(*x)).collect(),
                audio: audio[..t.audio_tracks.len().max(1).min(audio.len())].to_vec(),
                subpictures: (0..n_sub)
                    .map(|j| Subpicture {
                        lang: sub_langs.get(j).and_then(opt_str),
                        content: if forced_streams.contains(&(j as i64)) { Some("forced".into()) } else { None },
                    })
                    .collect(),
                palette,
                pre,
                post: cmds(post),
                cell_commands,
                stills: if held { (1..=points.len() as i64).map(|k| (k, None)).collect() } else { vec![] },
                uops: crate::uops::dvd_mask(&t.prohibit.iter().map(|x| Json::str(x)).collect::<Vec<_>>())? as i64,
                parts: match &angles {
                    Some(a) => {
                        let mut streams = vec![own];
                        streams.extend(a.iter().cloned());
                        vec![Part::Angles { streams, seamless: true, ilvu_vobus: None }]
                    }
                    None => vec![],
                },
                buttons,
                ..Default::default()
            });
        }
        let captions = titles.iter().any(|t| t.captions.as_deref().is_some_and(|c| !c.is_empty()));
        sets.push((ts, vts_titles, menus, captions));
    }
    let first_play = cmds(vt(disc.compile(&author::first_play_command(p)?, "fp", 0))?);
    let mut vmgm_menus = vec![];
    if !p.menus.is_empty() {
        let pre = vt(disc.compile(&author::vmgm_title_command(p, py311)?, "vmgm", 0))?;
        vmgm_menus.push(commands_menu(pre, Some("title")));
    }
    for pad in vt(disc.vmgm_pads())? {
        vmgm_menus.push(commands_menu(pad, None));
    }

    let en = Some("en".to_string());
    let mut written = vec![];
    let mut files: Vec<String> = vec![];
    for (ts, vts_titles, mut menus, captions) in sets {
        if let Some(pad) = vt(disc.vts_pad(ts))? {
            menus.push(commands_menu(pad, Some("ptt")));
        }
        let r = vt(vtskit::titleset::write(&video_ts, ts, &vts_titles, &menus, &en, pan_scan, true, (captions, false)))?;
        files.extend(r.files.iter().cloned());
        written.push(r);
    }
    vt(vtskit::vmg::write(&video_ts, &written, &vmgm_menus, Some(first_play), &en, "oncemore", None, pan_scan, true))?;
    files.push("VIDEO_TS.IFO".into());
    files.push("VIDEO_TS.BUP".into());
    if std::path::Path::new(&crate::pypath::join(&video_ts, "VIDEO_TS.VOB")).exists() {
        files.push("VIDEO_TS.VOB".into());
    }
    files.sort();
    Ok(files)
}
