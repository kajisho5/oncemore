//! 2.0: which kind of picture each title of a Blu-ray's folders gets, when
//! it is not the disc's own (bdkind), settled by build.inspect before
//! anything asks for its rate, its room or whether it can go on as it is.

use super::{get, obj, s, Build};
use crate::errors::Result;
use crate::json::Json;
use crate::model::Project;
use crate::py::fixed;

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
}
