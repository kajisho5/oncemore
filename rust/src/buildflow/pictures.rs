//! 2.0: which kind of picture each title of a Blu-ray's folders gets, when
//! it is not the disc's own (bdkind), settled by build.inspect before
//! anything asks for its rate, its room or whether it can go on as it is.

use super::{coded, get, obj, s, truthy, Build};
use crate::errors::Result;
use crate::json::Json;
use crate::model::Project;
use crate::py::fixed;
use crate::uhd::{self, called, Made, Range};

/// More pictures a second than this are not a film's nor a usual video's
const FAST: f64 = 30.5;

impl Build<'_> {
    /// AVCHD 2.0: whether this title is 1080 at 50 or 59.94 full pictures a
    /// second (its own avchd_video, else the disc's, for a source that has
    /// that many pictures or fields), and the room its picture has.
    pub(super) fn avchd_picture(
        &mut self,
        p: &mut Project,
        ti: usize,
        info: &Json,
        warnings: &mut Vec<String>,
        codes: &mut Vec<(String, Json)>,
    ) -> Result<()> {
        let t = &p.titles[ti];
        let own = t.avchd_video.as_deref();
        if own.unwrap_or(&p.disc.avchd_video) != "progressive" {
            return Ok(());
        }
        let mut most = super::frac_f(get(info, "fps"));
        for c in t.clips.iter().filter(|c| c.hold.is_none()) {
            most = most.max(super::frac_f(get(&self.probe(c.source.as_deref().unwrap_or(""))?, "fps")));
        }
        let t = &p.titles[ti];
        let film = t.video_mode.as_deref() == Some("pulldown");
        let moves = !film && (most > FAST || t.video_mode.as_deref() == Some("interlaced"));
        if own.is_some() && !moves && t.slideshow.is_none() {
            let name = if t.name.truthy() { t.name.to_str() } else { t.id.clone() };
            let rate = fixed(most, 3).trim_end_matches('0').trim_end_matches('.').to_string();
            let w = if film {
                format!("title '{name}' is film ({rate} pictures a second); \"Smoother\" does not change it")
            } else {
                format!("title '{name}' has {rate} pictures a second; \"Smoother\" only shows each twice")
            };
            warnings.push(w.clone());
            let code = if film { "avchd_film" } else { "avchd_repeats" };
            codes.push((w, obj(vec![("code", s(code)), ("params", obj(vec![("title", s(&name)), ("fps", s(&rate))]))])));
        }
        if film || !(moves || own.is_some()) {
            return Ok(());
        }
        let t = &mut p.titles[ti];
        t.bd_video = Some("1080p".into());
        Ok(())
    }

    /// ... once the sound is settled: the room each has, and the line that
    /// says who plays them
    pub(super) fn avchd_players(&mut self, p: &mut Project, warnings: &mut Vec<String>, codes: &mut Vec<(String, Json)>) -> Result<()> {
        let n = p.titles.iter().filter(|t| t.bd_video.is_some()).count();
        if n == 0 {
            return Ok(());
        }
        let usual = crate::avchd::video_cap(p)?.f() as i64;
        for t in &mut p.titles {
            t.bd_max_bps = Some(if t.bd_video.is_some() { crate::avchd::progressive_cap(t) } else { usual });
        }
        let fps = if p.disc.standard == "PAL" { "50" } else { "59.94" };
        let w = format!("{n} title(s) at {fps} pictures a second: only a player made for AVCHD 2.0 shows them");
        warnings.insert(0, w.clone());
        codes.push((
            w,
            obj(vec![("code", s("avchd_progressive")), ("params", obj(vec![("n", Json::Int(n as i64)), ("fps", s(fps))]))]),
        ));
        Ok(())
    }

    /// What is said of the disc and its code, once
    fn say(&self, w: String, code: &str, params: Vec<(&str, Json)>, warnings: &mut Vec<String>, codes: &mut Vec<(String, Json)>) {
        codes.push((w.clone(), obj(vec![("code", s(code)), ("params", obj(params))])));
        warnings.push(w);
    }

    /// 4K: the rate and the range of light this title goes on the disc with,
    /// and what of its sources that changes. Returns its video_mode: 4K has
    /// no interlaced pictures and no pulldown, so "interlaced" is each field
    /// a picture.
    pub(super) fn uhd_picture(
        &mut self,
        p: &mut Project,
        ti: usize,
        where_: &str,
        issues: &mut Vec<Json>,
        warnings: &mut Vec<String>,
        codes: &mut Vec<(String, Json)>,
    ) -> Result<String> {
        let t = p.titles[ti].clone();
        let name = called(&t);
        let set = p.disc.uhd.clone().map_or("auto".to_string(), |u| u.range);
        let want = t.dynamic_range.clone().unwrap_or(set);
        let scan = t.scan.as_str().unwrap_or("auto").to_string();
        let mut srcs: Vec<(String, Option<f64>)> = vec![];
        if t.slideshow.is_none() {
            if t.clips.is_empty() {
                srcs.push((t.source.clone().unwrap_or_default(), None));
            }
            for c in t.clips.iter().filter(|c| c.hold.is_none()) {
                srcs.push((c.source.clone().unwrap_or_default(), c.end.map(|e| e - c.start)));
            }
        }
        let mut rates: Vec<((i64, i64), f64)> = vec![];
        let (mut fields, mut thirty, mut all_wide, mut hdr, mut hlg) = (false, false, true, false, false);
        let mut kinds: Vec<(Option<String>, bool)> = vec![];
        let (mut mastering, mut light, mut size) = (None, None, (0i64, 0i64));
        for (path, seconds) in &srcs {
            let info = self.probe(path)?;
            if !truthy(&info, "has_video") {
                continue;
            }
            let fps = super::frac_f(get(&info, "fps"));
            if fps > 0.0 {
                let own = scan == "interlaced" || (scan != "progressive" && scan != "ivtc" && truthy(&info, "interlaced"));
                let rate = if scan == "ivtc" { uhd::FILM } else { uhd::rate_of(fps, own) };
                fields |= own;
                thirty |= !own && scan != "ivtc" && (29.9..30.1).contains(&fps);
                let seconds = seconds.unwrap_or_else(|| get(&info, "duration").f());
                match rates.iter_mut().find(|(r, _)| *r == rate) {
                    Some((_, n)) => *n += seconds,
                    None => rates.push((rate, seconds)),
                }
            }
            let facts = self.call("uhd.facts", vec![("path", s(path))])?;
            let kind = get(&info, "hdr").as_str().map(str::to_string);
            let wide = kind.is_none() && uhd::is_wide(&facts);
            all_wide &= wide;
            hdr |= kind.is_some();
            hlg |= kind.as_deref() == Some("hlg");
            if kind.as_deref() == Some("pq") && mastering.is_none() {
                let text = |k: &str| get(&facts, k).as_str().map(str::to_string);
                (mastering, light) = (text("mastering"), text("light"));
            }
            let dolby = get(&facts, "dolby").f();
            if dolby == 5.0 {
                issues.push(coded(
                    format!("{where_}.source"),
                    format!("\"{name}\" is Dolby Vision without an ordinary HDR picture, and oncemore cannot read its colours. Export it as HDR10 or SDR."),
                    "uhd_dolby5",
                    vec![("title", s(&name))],
                ));
            } else if dolby > 0.0 && kind.is_some() {
                self.say(
                    format!("The Dolby Vision part of \"{name}\" is left out; it plays as HDR10."),
                    "uhd_dolby", vec![("title", s(&name))], warnings, codes,
                );
            }
            kinds.push((kind, wide));
            let (w, h) = (get(&info, "width").f() as i64, get(&info, "height").f() as i64);
            if w * h > size.0 * size.1 {
                size = (w, h);
            }
        }
        let still = if p.disc.standard == "PAL" { (25, 1) } else { uhd::FILM };
        let rate = match rates.iter().fold(None, |a: Option<&((i64, i64), f64)>, r| match a {
            Some(b) if b.1 >= r.1 => a,
            _ => Some(r),
        }) {
            Some((r, _)) => *r,
            None if t.slideshow.is_some() => uhd::rate_of(p.disc.fps().0 as f64 / p.disc.fps().1 as f64, false),
            None => still,
        };
        let range = match want.as_str() {
            "hdr10" => Range::Hdr10,
            "auto" if hdr => Range::Hdr10,
            _ if all_wide && !kinds.is_empty() => Range::Wide,
            _ => Range::Sdr,
        };
        let mut made = Made::plain(rate, range);
        if range == Range::Hdr10 && kinds.iter().any(|(k, _)| k.as_deref() == Some("pq")) {
            (made.mastering, made.light) = (mastering, light);
        }
        if rates.len() > 1 {
            let r = uhd::rate_name(rate);
            self.say(
                format!("The clips of \"{name}\" have different frame rates; all become {r}."),
                "uhd_mixed_rate", vec![("title", s(&name)), ("rate", s(&r))], warnings, codes,
            );
        } else if thirty {
            self.say(
                format!("\"{name}\" is 30p, which 4K discs do not have. It goes on at 59.94p with each picture shown twice; it looks the same."),
                "uhd_30p", vec![("title", s(&name))], warnings, codes,
            );
        }
        if hlg && range == Range::Hdr10 {
            self.say(
                format!("\"{name}\" is HLG; it is changed to HDR10 for the disc."),
                "uhd_hlg", vec![("title", s(&name))], warnings, codes,
            );
        }
        if size.0 > 0 && size.0.max(size.1) <= 1920 {
            self.say(
                format!("\"{name}\" is {}\u{d7}{}. It is enlarged; an ordinary Blu-ray would look the same and play in more players.", size.0, size.1),
                "uhd_small_source", vec![("title", s(&name)), ("w", Json::Int(size.0)), ("h", Json::Int(size.1))], warnings, codes,
            );
        }
        let change = kinds.iter().any(|(k, wide)| uhd::needs_zscale(k.as_deref(), *wide, range)) || (kinds.is_empty() && range == Range::Hdr10);
        if change && !self.has_filter("zscale")? {
            issues.push(coded(
                format!("{where_}.dynamic_range"),
                format!("\"{name}\" is to change between HDR and SDR, and this ffmpeg cannot do that (it has no zscale)."),
                "uhd_no_zscale",
                vec![("title", s(&name))],
            ));
        }
        if ti == 0 && !self.call("tools.has_encoder", vec![("name", s("libx265"))])?.truthy() {
            issues.push(coded(
                "disc.format".into(),
                "This ffmpeg cannot make 4K disc video (it has no libx265). The app's own ffmpeg has it.".into(),
                "uhd_no_encoder",
                vec![],
            ));
        }
        let t = &mut p.titles[ti];
        t.bd_video = Some("2160".into());
        t.uhd = Some(made);
        Ok(if fields { "interlaced" } else { "progressive" }.into())
    }

    /// Why a title whose picture could go on as it is is made anew all the
    /// same: its range is to be another
    pub(super) fn uhd_changed(&mut self, t: &crate::model::Title, info: &Json) -> Result<Option<String>> {
        let Some(m) = &t.uhd else { return Ok(None) };
        let hdr = truthy(info, "hdr");
        Ok(match (hdr, m.range) {
            (true, Range::Hdr10) | (false, Range::Sdr | Range::Wide) => None,
            _ => Some("its colours are changed for the disc".into()),
        })
    }

    /// What is said of a 4K disc once its plan is there: that it is an
    /// experiment, first
    pub(super) fn uhd_notes(&mut self, p: &mut Project, max: &Json, warnings: &mut Vec<String>, codes: &mut Vec<(String, Json)>) -> Result<()> {
        let mut said = vec![];
        self.say(
            "A 4K disc is an experiment: some players read it, some do not. Try one disc in your player first.".into(),
            "uhd_experimental", vec![], &mut said, codes,
        );
        if p.disc.bluray_target == s("BD100") {
            self.say(
                "People report that 100 GB discs are refused or stutter more often than 25 and 50 GB ones.".into(),
                "uhd_100", vec![], &mut said, codes,
            );
        }
        let hdr = |t: &crate::model::Title| t.uhd.as_ref().is_some_and(|m| m.range == Range::Hdr10);
        if p.titles.iter().any(hdr) && !p.titles.iter().all(hdr) {
            self.say(
                "This disc mixes HDR and ordinary titles. The TV may go dark for a moment between them. \"All HDR10\" avoids it.".into(),
                "uhd_switch", vec![], &mut said, codes,
            );
        }
        for i in 0..p.titles.len() {
            let t = p.titles[i].clone();
            let name = called(&t);
            if t.bd_copy {
                self.say(
                    format!("\"{name}\" is used as it is. It was not made for discs, so a player may refuse it where an encoded one plays."),
                    "uhd_copy_plain", vec![("title", s(&name))], &mut said, codes,
                );
                let source = t.source.clone().unwrap_or_default();
                if get(&self.probe(&source)?, "pix_fmt") == &s("yuv420p") {
                    self.say(
                        format!("\"{name}\" is 8-bit HEVC. It is used as it is; a player may expect 10-bit."),
                        "uhd_copy_8bit", vec![("title", s(&name))], &mut said, codes,
                    );
                }
                let peak = self.call("uhd.peak", vec![("path", s(&source))])?.f();
                if peak > crate::bdkind::known("2160").max_bps as f64 {
                    if let Some(m) = &mut p.titles[i].uhd {
                        m.quick = true;
                    }
                    let r = fixed(peak / 1e6, 0);
                    self.say(
                        format!("\"{name}\" reaches {r} Mbit/s, more than a burned disc may be read at. If it stutters, let oncemore encode it."),
                        "uhd_copy_fast", vec![("title", s(&name)), ("rate", s(&r))], &mut said, codes,
                    );
                }
            } else if max.f() < uhd::LITTLE {
                let r = fixed(max.f() / 1e6, 1);
                let (w, disc) = match super::bd_bigger(&p.disc.bluray_target, true).as_str() {
                    Some(d) => {
                        let d = if d == "BD100" { "100 GB" } else { "50 GB" };
                        (format!("\"{name}\" gets {r} Mbit/s, which is little for 4K. A {d} disc or a shorter show looks better."), s(d))
                    }
                    None => (format!("\"{name}\" gets {r} Mbit/s, which is little for 4K. A shorter show looks better."), Json::Null),
                };
                self.say(w, "uhd_low_rate", vec![("title", s(&name)), ("rate", s(&r)), ("disc", disc)], &mut said, codes);
            }
        }
        said.append(warnings);
        *warnings = said;
        Ok(())
    }

    /// Which titles the Mac's encoder does not make, and that there is none
    pub(super) fn uhd_hardware_notes(&mut self, p: &Project, codes: &mut Vec<(String, Json)>) -> Result<Vec<String>> {
        let mut out = vec![];
        if !self.call("tools.has_encoder", vec![("name", s(uhd::HW_ENCODER))])?.truthy() {
            self.say(
                format!("disc.uhd.hardware_encoder: this ffmpeg has no hardware HEVC encoder ({}, a Mac's ffmpeg), so the titles are encoded with x265", uhd::HW_ENCODER),
                "uhd_hw_missing", vec![], &mut out, codes,
            );
        } else if p.titles.iter().any(|t| !t.bd_copy && t.uhd.as_ref().is_some_and(|m| m.range == Range::Hdr10)) {
            self.say(
                "HDR titles are made with x265: the Mac's encoder does not write what an HDR10 disc needs.".into(),
                "uhd_hw_hdr", vec![], &mut out, codes,
            );
        }
        Ok(out)
    }
}
