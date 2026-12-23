//! `transcode: "auto"` (DECISIONS §502): a video that is right for the disc goes on as it is, and any other is encoded.
//!
//! It is settled here and nowhere else, in `inspect`: afterwards every title's `transcode` is true or false in the
//! project in memory, never in the file, and what was decided is in the plan (`auto`), for the page.

use super::*;
use std::sync::Mutex;

/// Why a title is encoded
#[derive(Clone, Debug)]
pub struct Why {
    /// for the page: a setting's, "video" (`said`: what the disc's rules have against it), "headers", "uhd", "sound",
    /// "rate", "hdr", "captions", "kind" or "room"
    pub code: &'static str,
    pub said: Vec<String>,
}

/// A setting that only an encode of the picture can carry out
pub struct Setting {
    pub code: &'static str,
    has: fn(&Title) -> bool,
    /// as a reason after "the picture is encoded anyway:"
    said: &'static str,
}

const fn row(code: &'static str, has: fn(&Title) -> bool, said: &'static str) -> Setting {
    Setting { code, has, said }
}

/// The settings of 2.0. One line each: `row(code, |t| the title has it, "what it is")`, with "au_<code>" in the page's
/// words. Only what changes the picture: a copied picture's sound is mixed, faded and set to any volume all the same.
const SETTINGS: &[Setting] = &[
    // 2.0 picture
    row("changed", Title::changed, "it is adjusted or has text or pictures over it"),
    // 2.0 sound
    row("fades", |t| crate::soundmix::Fade::read(Some(&t.fade)).of_picture(), "it fades in or out"),
];

/// Those of 1.6, which has its own answer to each beside `transcode: false`
const OLD: &[Setting] = &[
    row("clips", |t| !t.clips.is_empty(), "it is joined or cut from parts"),
    row("slideshow", |t| t.slideshow.is_some(), "it is a slideshow"),
    row("angles", |t| !t.angles.is_empty(), "its angles need their key pictures in the same places"),
    row("still", |t| nonempty(&t.picture).is_some(), "its picture is a still"),
    row("fill", |t| t.fit == s("fill"), "it is cut to fill the frame"),
    row("scan", |t| t.scan != s("auto"), "its motion is set by hand"),
    // (the last: a title's own rate is a DVD's, and a Blu-ray looks past it)
    row("bitrate", |t| t.video_bitrate.truthy(), "it has a bitrate of its own"),
];

/// Every setting of `t` that only an encode can carry out, where it is made of a disc's own clips (these are joined as
/// they are, and a Blu-ray looks past a title's own bitrate): (code, words)
pub fn of_a_clip(t: &Title) -> Vec<(&'static str, &'static str)> {
    let own = |x: &&Setting| !matches!(x.code, "clips" | "angles" | "bitrate");
    SETTINGS.iter().chain(OLD).filter(|x| (x.has)(t)).filter(own).map(|x| (x.code, x.said)).collect()
}

/// The first setting of `t` that only an encode can carry out
pub fn needs_encoding(t: &Title) -> Option<&'static Setting> {
    SETTINGS.iter().chain(OLD).find(|x| (x.has)(t))
}

/// What of these a title set to `transcode: false` is told besides what 1.6 says: (code, words)
pub fn also(t: &Title) -> Vec<(&'static str, &'static str)> {
    SETTINGS.iter().filter(|x| (x.has)(t)).map(|x| (x.code, x.said)).collect()
}

/// What else is on the disc: with less than this for each second of the titles that are encoded, one that could go on
/// as it is is encoded too
fn floor(p: &Project, bd: bool) -> f64 {
    match (bd, p.disc.bluray_video.as_str()) {
        (false, _) => 6e6,
        (_, Some("720")) => 10e6,
        _ => 20e6,
    }
}

type Seen = Vec<(String, (Vec<String>, bool))>;
/// What the start of each file said (it is read for some seconds, and the answer stays while the file does)
static SEEN: Mutex<Seen> = Mutex::new(vec![]);

/// Before anything is looked at: what an earlier look decided is open again
pub(super) fn begin(p: &mut Project) {
    for t in &mut p.titles {
        t.auto |= t.transcode == s("auto");
        if t.auto {
            t.ready.clear();                // (2.0 reopen)
            t.transcode = s("auto");
            t.bd_copy = false;
            t.bd_headers = false;
        }
    }
}

fn encode_it(t: &mut Title) {
    t.transcode = Json::Bool(true);
    t.ready.clear();                    // (2.0 reopen)
    t.bd_copy = false;
    t.bd_headers = false;
}

/// {title id: {"copy", "why", "said", "bps"}} of the titles that are left to themselves; None: there are none
pub(super) fn told(p: &Project, infos: &[(String, Json)], whys: &[(String, Why)]) -> Result<Option<Json>> {
    let mut out = vec![];
    for t in p.titles.iter().filter(|t| t.auto) {
        let mut v = vec![("copy", Json::Bool(!t.transcode.truthy()))];
        if !t.transcode.truthy() {
            v.push(("bps", if t.ready.is_empty() {
                encode::source_video_bps(pair(infos, &t.id).unwrap_or(&Json::Null), t.bd_copy)?
            } else {
                int(crate::reopen::ready::bps(&t.ready) as i64)
            }));
        } else if let Some((_, w)) = whys.iter().find(|(k, _)| *k == t.id) {
            v.push(("why", s(w.code)));
            v.push(("said", strs(&w.said)));
        }
        out.push((t.id.clone(), obj(v)));
    }
    Ok((!out.is_empty()).then_some(Json::Obj(out)))
}

/// The titles left to themselves that go on as they are and have chapters: these move, since a copied picture can only
/// be entered at its own key frames. (Who sets `transcode: false` has chosen it, and is told as in 1.6.)
pub(super) fn moved_chapters(p: &Project) -> Option<(String, Json)> {
    let names: Vec<String> = p
        .titles
        .iter()
        .filter(|t| t.auto && !t.transcode.truthy() && t.chapters.iter().any(|c| *c > 0.0))
        .map(|t| if t.name.truthy() { t.name.to_str() } else { t.id.clone() })
        .collect();
    let first = names.first()?.clone();
    let n = names.len() as i64;
    let w = format!(
        "{n} title(s) go on the disc as they are ({first}{}), so their chapters start at the picture's own key frames, up to a second from where they are set; choose Encode it (transcode: true) to have them exactly there",
        if n > 1 { ", ..." } else { "" }
    );
    let params = obj(vec![("n", int(n)), ("title", Json::Str(first))]);
    Some((w, obj(vec![("code", s(if n > 1 { "chapters_move_n" } else { "chapters_move" })), ("params", params)])))
}

impl<'e> Build<'e> {
    /// `settle_auto`, all but the room: each open title is true or false after it, and why true
    pub(super) fn auto_titles(&mut self, p: &mut Project, infos: &[(String, Json)], bd: bool, web: bool, avchd: bool) -> Result<Vec<(String, Why)>> {
        let mut whys = vec![];
        for i in 0..p.titles.len() {
            let t = p.titles[i].clone();
            if !t.ready.is_empty() {
                continue;                   // (2.0 reopen: a disc's own clip, asked before this)
            }
            // (a title without its facts has an issue, and the project is refused for it)
            let Some(info) = pair(infos, &t.id).filter(|_| t.auto) else {
                if t.auto {
                    encode_it(&mut p.titles[i]);
                }
                continue;
            };
            match self.auto_rules(p, &t, info, bd, web, avchd, false)? {
                Ok(headers) => {
                    let t = &mut p.titles[i];
                    t.transcode = Json::Bool(false);
                    t.bd_copy = bd;
                    t.bd_headers = headers;
                }
                Err(why) => {
                    encode_it(&mut p.titles[i]);
                    whys.push((t.id, why));
                }
            }
        }
        Ok(whys)
    }

    /// Whether the picture of an open title may go on the disc as it is, room aside, and whether its headers get a Blu-ray's clock (`bd_headers`); or why not
    /// `one`: the page asks of this title alone. On a 4K disc the answer is always no, but the page also says whether the person could have it so: only then is the file read for it.
    #[allow(clippy::too_many_arguments)]
    pub(super) fn auto_rules(&mut self, p: &Project, t: &Title, info: &Json, bd: bool, web: bool, avchd: bool, one: bool) -> Result<std::result::Result<bool, Why>> {
        let why = |code: &'static str| Ok(Err(Why { code, said: vec![] }));
        let bps = encode::source_video_bps(info, bd)?;
        if let Some(x) = needs_encoding(t).filter(|x| !(bd && x.code == "bitrate")) {
            return why(x.code);
        }
        // (the web version is a kind of its own, and so is any frame no rule is written for)
        // (a title of 50 or 59.94 full pictures on an AVCHD has a kind of its own, and so has each of a 4K disc)
        let v = t.bd_video.as_ref().map_or(p.disc.bluray_video.clone(), |k| s(k));
        if web || bd && ![s("1080"), s("720"), s("1080p"), s("2160")].contains(&v) {
            return why("kind");
        }
        // (hardly any HEVC is made for a disc, and what an encoder left out of it is not written anew: as it is is the person's own choice, §504)
        if t.uhd.is_some() && !one {
            let mut i = info.clone();
            set(&mut i, "gop", int(1));
            if let Some(x) = self.uhd_changed(t, info)? {
                set(&mut i, "changed", s(&x));
            }
            let said = crate::uhd::copy_problems(&i, title_fps(t, p))?;
            return Ok(Err(Why { code: if said.is_empty() { "uhd" } else { "video" }, said }));
        }
        // (a 4K disc has HDR; one whose range is to change is told so by bd_copy_reasons)
        if truthy(info, "hdr") && t.uhd.is_none() {
            return why("hdr");
        }
        if !bps.truthy() {
            return why("rate");
        }
        if avchd {
            let most = if t.bd_video.is_some() { crate::avchd::progressive_copy(t) } else { crate::avchd::video_cap(p)?.f() };
            if bps.f() > most {
                let said = format!("the video bitrate is {} Mbit/s (at most {})", fixed(bps.f() / 1e6, 1), fixed(most / 1e6, 1));
                return Ok(Err(Why { code: "video", said: vec![said] }));
            }
        }
        let fps = p.disc.fps();
        let key = json::dumps(&Json::Arr(vec![
            file_sig(t.source.as_deref()), Json::Bool(bd), v.clone(), int(fps.0), int(fps.1), os_(&t.video_mode),
            os_(&t.aspect), s(&p.disc.aspect), if bd { Json::Null } else { int(self.dvd_audio_bps(t)?) },
            t.uhd.as_ref().map_or(Json::Null, |m| m.json()),
        ]));
        let seen = SEEN.lock().unwrap_or_else(std::sync::PoisonError::into_inner).iter().find(|(k, _)| *k == key).map(|(_, v)| v.clone());
        let (said, whole) = match seen {
            Some(v) => v,
            None => {
                let v = if bd {
                    self.bd_copy_reasons(p, t, info, false)?
                } else {
                    let mut i = info.clone();
                    set(&mut i, "gop", self.call("encode.longest_gop", vec![("path", os_(&t.source))])?);
                    (encode::dvd_compliance(&i, &edisc(&disc_for(p, t)), self.dvd_audio_bps(t)?)?, false)
                };
                let mut all = SEEN.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
                if all.len() > 500 {
                    all.clear();
                }
                all.push((key, v.clone()));
                v
            }
        };
        if !said.is_empty() {
            return Ok(Err(Why { code: "video", said }));
        }
        if t.uhd.is_some() {
            return why("uhd");
        }
        // (by the title's own rate: film on a disc of 29.97 stays 23.976)
        if whole && crate::bluray::interlaced_format(title_fps(t, p), &v.to_str())? {
            // (whole frames that a Blu-ray shows as 1080i: its headers would say of each picture what it is not made as.
            // The person's own choice, §478. At the other rates they only get the clock a Blu-ray has.)
            return why("headers");
        }
        if bd && t.audio_peak_bps.truthy() {
            let copy = Title { bd_copy: true, transcode: Json::Bool(false), ..t.clone() };
            if cmp_gt(&bps, &self.call("bluray.title_max_bps", vec![("title", title_state(&copy))])?) {
                return why("sound");
            }
        }
        if !bd && nonempty(&t.captions).is_some() && encode::is_film(info, &edisc(&disc_for(p, t)))? {
            return why("captions");
        }
        Ok(Ok(whole))
    }

    /// Whether one title could go on as it is, room and the disc's other titles aside
    pub(super) fn auto_check(&mut self, p: &Project, t: &Title) -> Result<Json> {
        let bd = p.disc.format == s("bluray") || p.disc.format == s("uhd");
        let (why, bps) = match needs_encoding(t).filter(|x| !(bd && x.code == "bitrate")) {
            Some(x) => (Some(Why { code: x.code, said: vec![] }), Json::Null),
            None => {
                let info = self.probe(t.source.as_deref().unwrap_or(""))?;
                if !truthy(&info, "has_video") || !truthy(&info, "duration") {
                    return Ok(Json::Null);
                }
                let mut t = t.clone();
                if p.disc.uhd.is_some() {
                    // (what the 4K disc makes of it is what it is compared with)
                    let (mut own, Some(i)) = (p.clone(), p.titles.iter().position(|x| x.id == t.id)) else { return Ok(Json::Null) };
                    let mode = self.uhd_picture(&mut own, i, "", &mut vec![], &mut vec![], &mut vec![])?;
                    (t.uhd, t.bd_video, t.video_mode) = (own.titles[i].uhd.clone(), own.titles[i].bd_video.clone(), Some(mode));
                } else {
                    t.video_mode = Some(encode::video_mode(&etitle(&t), &info, &edisc(&p.disc))?);
                }
                (self.auto_rules(p, &t, &info, bd, false, false, true)?.err(), encode::source_video_bps(&info, bd)?)
            }
        };
        let mut out = vec![("copy", Json::Bool(why.is_none())), ("bps", bps)];
        if let Some(w) = why {
            out.push(("why", s(w.code)));
            out.push(("said", strs(&w.said)));
        }
        Ok(obj(out))
    }

    /// Of the titles that may go on as they are, those that there is room for, from the lowest rate up. `plan`: the plan
    /// of a disc whose titles are settled.
    pub(super) fn auto_room(
        &mut self,
        p: &mut Project,
        infos: &[(String, Json)],
        bd: bool,
        whys: &mut Vec<(String, Why)>,
        plan: &mut dyn FnMut(&mut Self, &mut Project) -> Result<Json>,
    ) -> Result<()> {
        let mut open: Vec<(f64, usize, bool)> = vec![];
        for (i, t) in p.titles.iter().enumerate().filter(|(_, t)| t.auto && !t.transcode.truthy()) {
            open.push((encode::source_video_bps(pair(infos, &t.id).unwrap_or(&Json::Null), bd)?.f(), i, t.bd_headers));
        }
        if open.is_empty() {
            return Ok(());
        }
        open.sort_by(|a, b| a.0.total_cmp(&b.0));
        let own: Vec<_> = open.iter().map(|x| std::mem::take(&mut p.titles[x.1].ready)).collect();      // (2.0 reopen)
        open.iter().for_each(|(_, i, _)| encode_it(&mut p.titles[*i]));
        // the rate that the encoded titles have; None: it does not fit, or only with less for the sound
        let mut rate = |b: &mut Self, p: &Project| -> Result<Option<f64>> {
            let mut q = p.clone();
            let depth = |p: &Project| p.titles.iter().map(|t| t.lpcm_depth).collect::<Vec<_>>();
            match plan(b, &mut q) {
                Ok(v) => Ok((depth(&q) == depth(p)).then(|| get(&v, if bd { "max_bps" } else { "video_bps" }).f())),
                Err(e) if e.kind == "ProjectError" => Ok(None),
                Err(e) => Err(e),
            }
        };
        let least = rate(self, p)?.unwrap_or(0.0).min(floor(p, bd));
        for ((_, i, headers), own) in open.into_iter().zip(own) {
            let t = &mut p.titles[i];
            t.transcode = Json::Bool(false);
            t.bd_copy = bd && own.is_empty();
            t.bd_headers = headers;
            t.ready = own;
            let others = p.titles.iter().any(|t| t.transcode.truthy() || bd && !t.bd_copy && t.ready.is_empty());
            if !rate(self, p)?.is_some_and(|r| !others || r >= least) {
                encode_it(&mut p.titles[i]);
                whys.push((p.titles[i].id.clone(), Why { code: "room", said: vec![] }));
            }
        }
        Ok(())
    }

    /// The bits a second of a title's sound on a DVD, a copied track's by its file
    pub(super) fn dvd_audio_bps(&mut self, t: &Title) -> Result<i64> {
        let mut abps = 0i64;
        for tr in &t.audio_tracks {
            abps += if t.audio_passthrough {
                let pr = self.probe(tr.source.as_deref().unwrap_or(""))?;
                let streams = pr.get("audio").filter(|a| a.truthy()).and_then(Json::as_arr).cloned().unwrap_or_else(|| vec![Json::Obj(vec![])]);
                let k = (tr.stream.f() as i64).min(streams.len() as i64 - 1);
                let st = if k < 0 { streams.get((streams.len() as i64 + k) as usize) } else { streams.get(k as usize) };
                let br = st.map(|x| get(x, "bit_rate").clone()).unwrap_or(Json::Null);
                if br.truthy() {
                    br.f() as i64
                } else {
                    448_000
                }
            } else if t.audio_codec == s("lpcm") {
                96_000 * t.lpcm_depth
            } else {
                t.audio_bitrate.f() as i64
            };
        }
        Ok(abps)
    }
}
