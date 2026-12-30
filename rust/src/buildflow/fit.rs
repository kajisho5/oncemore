//! A long Blu-ray that uses the whole disc (DECISIONS §501), the build's side of bdfit.rs: disc.bluray.fit "disc".
//!
//! `fill` marks the plan when the disc is too long for the format's peak rate throughout. Then `bd_encode` hands each
//! title to `fit_first`, and when everything else on the disc is made `fit_second` sees whether they fit.

use super::*;
use crate::bdfit::{self, First};
use crate::bluray;

/// A title (or an angle of one) of such a disc
struct One {
    t: Title,
    /// the title the page shows its progress at
    item: String,
    info: Json,
    key: String,
    out: String,
    sups: Vec<String>,
    popup: Option<String>,
    frames: Option<Json>,
    /// its peak rate
    peak: Json,
    hw: bool,
    /// what the first pass says; None for a file that was made without notes
    first: Option<First>,
    /// the size of its first pass
    bytes: i64,
    /// `out` is there
    file: bool,
}

/// The titles of a build whose disc may run over
pub struct Run {
    /// what they may take together if the disc had no menus: more than that is not written
    ceiling: i64,
    written: i64,
    titles: Vec<One>,
    /// those that have notes in the cache and no file: they need room but no first pass
    bare: Vec<String>,
}

impl Run {
    pub fn needs_file(&self, id: &str) -> bool {
        self.bare.iter().any(|x| x == id)
    }

    pub fn over(&self) -> bool {
        self.written > self.ceiling
    }
}

/// Mark a plan whose rate is held down by the disc: its titles may use the format's peak
pub fn fill(plan: &mut Json) {
    if get(plan, "max_bps").f() < bluray::MAX_VIDEO_BPS as f64 {
        set(plan, "title_peak", int(bluray::MAX_VIDEO_BPS));
    }
}

/// (a fast build is one pass, as it always was)
pub fn leave(plan: &mut Plan) {
    if let Json::Obj(o) = &mut plan.d {
        o.retain(|(k, _)| k != "title_peak");
    }
}

pub fn on(plan: &Plan) -> bool {
    plan.d.get("title_peak").is_some()
}

/// Whether the cache has a file of `key`, a second pass's too
pub fn made(store: &str, key: &str) -> bool {
    pyos::isfile(&join(store, &format!("{key}.mpg"))) || !bdfit::seconds_of(store, key).is_empty()
}

/// Whether all is done of `key` that can be done before the disc's other files are there
pub fn ahead(store: &str, key: &str) -> bool {
    made(store, key) || bdfit::read(store, key).is_some()
}

pub fn size_of(path: &str) -> i64 {
    std::fs::metadata(path).map_or(0, |m| m.len() as i64)
}

/// The hardware encoder has no quality to keep, only an average: near the whole of what the disc has for each second
pub fn hardware_average(plan: &Plan, peak: &Json) -> i64 {
    let share = plan.get("max_bps").f() * (1.0 - bluray::DISC_SAFETY);
    (peak.f() * bluray::HW_AVERAGE).min(share) as i64
}

fn gb(n: i64) -> String {
    fixed(n as f64 / 1e9, if n < 100_000_000 { 3 } else { 1 })
}

impl<'e> Build<'e> {
    /// A build or Transcode now of the titles begins
    pub(super) fn fit_begin(&mut self, p: &Project, infos: &[(String, Json)], plan: &Plan, fast: bool) -> Result<()> {
        self.fit = None;
        if !on(plan) {
            return Ok(());
        }
        let store = self.encode_cache_dir(p);
        let sizes = self.title_bytes(p, infos, plan);
        let mut other = rom_bytes(p);
        let mut bare = vec![];
        for t in &p.titles {
            if t.bd_copy || !t.ready.is_empty() {
                other += pair(&sizes, &t.id).map_or(0, |n| n.f() as i64);
                continue;
            }
            let info = pair(infos, &t.id).cloned().unwrap_or(Json::Null);
            if truthy(&info, "unrendered") {
                continue;
            }
            if self.bd_entry(p, t, &info, plan, fast)?.is_some_and(|k| !made(&store, &k) && bdfit::read(&store, &k).is_some()) {
                bare.push(t.id.clone());
            }
        }
        let room = bd_capacity(&p.disc.bluray_target)? as f64 * (1.0 - bluray::DISC_SAFETY);
        self.fit = Some(Run { ceiling: room as i64 - other, written: 0, titles: vec![], bare });
        Ok(())
    }

    /// The room x264's notes take in the cache
    pub(super) fn fit_notes(&self, p: &Project, infos: &[(String, Json)], todo: &[usize]) -> i64 {
        if self.fit.is_none() {
            return 0;
        }
        let pictures: f64 = todo
            .iter()
            .map(|&i| &p.titles[i])
            .filter(|t| !t.bd_copy && t.ready.is_empty())
            .map(|t| {
                let (n, d) = title_fps(t, p);
                get(pair(infos, &t.id).unwrap_or(&Json::Null), "duration").f() * (1 + t.angles.len()) as f64 * n as f64 / d.max(1) as f64
            })
            .sum();
        pictures as i64 * bdfit::NOTES
    }

    /// The pictures of a title whose file was not kept
    pub(super) fn fit_frames(&self, id: &str) -> Option<i64> {
        let one = self.fit.as_ref()?.titles.iter().find(|x| x.t.id == id)?;
        if one.file {
            return None;
        }
        one.first.as_ref().map(|f| f.frames)
    }

    fn fit_encode(&mut self, one: &One, more: Vec<(&str, Json)>) -> Result<Json> {
        if std::fs::symlink_metadata(&one.out).is_ok() {
            // (a link of the cache's file: writing to it would write into that)
            pyos::remove(&one.out)?;
        }
        let mut args = vec![
            ("title", s(&one.t.id)),
            ("source", os_(&one.t.source)),
            ("info", one.info.clone()),
            ("bps", one.peak.clone()),
            ("out", s(&one.out)),
            ("fast", Json::Bool(false)),
            ("sups", Json::Arr(one.sups.iter().map(|x| s(x)).collect())),
            ("popup", one.popup.as_deref().map_or(Json::Null, s)),
            ("frames", one.frames.clone().unwrap_or(Json::Null)),
            ("copy", Json::Bool(false)),
        ];
        args.extend(more);
        self.call("bluray.encode_title", args)
    }

    /// `out` is a finished title: looked at as `bd_encode` does, and into the cache
    fn fit_done(&mut self, one: &One, store: &str, key: &str) -> Result<()> {
        if one.popup.as_deref().is_some_and(|x| !x.is_empty()) {
            bdmvkit::encode::patch_ig_stream_type(&one.out).map_err(bluray::bd_error)?;
        }
        if one.hw {
            self.bd_hardware_output(&one.t, &one.out, &one.peak)?;
        }
        self.check_end(&one.t, &one.info, &one.out)?;
        bd::ac3_start(&one.t, &one.out, false)?;
        self.cache_put(Some(store), key, &one.out)
    }

    /// The first pass of `one`, no more of its file kept than `limit`
    fn fit_measure(&mut self, one: &mut One, r: &bd::TitleRun, limit: i64) -> Result<()> {
        let logs = join(r.work, "logs");
        pyos::makedirs(&logs, true)?;
        let v = self.fit_encode(one, vec![("pass", int(1)), ("log", Json::Str(join(&logs, &one.key))), ("limit", int(limit))])?;
        one.bytes = get(&v, "bytes").f() as i64;
        one.first = Some(bdfit::keep(&logs, r.store, &one.key, one.bytes, get(&one.info, "duration").f())?);
        one.file = !truthy(&v, "over");
        if one.file {
            return self.fit_done(one, r.store, &one.key);
        }
        pyos::remove(&one.out)
    }

    /// `bd_encode` on such a disc: the title at the format's peak, with its notes
    #[allow(clippy::too_many_arguments)]
    pub(super) fn fit_first(
        &mut self,
        t: &Title,
        info: &Json,
        plan: &Plan,
        r: &bd::TitleRun,
        sups: &[String],
        popup: Option<&str>,
        out: &str,
        item: &str,
        frames: Option<Json>,
        (peak, key): (Json, String),
    ) -> Result<String> {
        let hw = self.bd_hw(t)?;
        let mut one = One {
            t: t.clone(),
            item: item.into(),
            info: info.clone(),
            key: key.clone(),
            out: out.into(),
            sups: sups.to_vec(),
            popup: popup.map(String::from),
            frames,
            peak,
            hw,
            first: if r.cache.is_some() && !hw { bdfit::read(r.store, &key) } else { None },
            bytes: 0,
            file: false,
        };
        let seconds = get(info, "duration").f();
        let how = if self.cache_get(r.cache, &key, out)? {
            if !r.ahead { bd::ac3_start(t, out, true)?; }
            let how = if r.ahead { "already transcoded" } else { "unchanged (cached)" };
            self.step("encode", format!("Title '{}' {how}", t.id), Some(item))?;
            (one.bytes, one.file) = (size_of(out), true);
            "cached"
        } else if let Some(f) = &one.first {
            // (it was more than its disc had room for: its second pass is made, or made again, when the rest is there)
            one.bytes = f.bytes;
            for name in bdfit::notes(&key) {
                self.job_use(&join(r.store, &name));
            }
            self.step("encode", format!("Title '{}' needs only its second pass", t.id), Some(item))?;
            "cached"
        } else {
            let verb = if r.ahead { "Transcoding" } else { "Encoding" };
            let tail = if hw { ", hardware encoder" } else { "" };
            self.step("encode", format!("{verb} title '{}' in HD ({}s{tail})", t.id, fixed(seconds, 1)), Some(item))?;
            if hw {
                self.fit_encode(&one, vec![("pass", int(3)), ("rate", int(hardware_average(plan, &one.peak)))])?;
                self.fit_done(&one, r.store, &key)?;
                (one.bytes, one.file) = (size_of(out), true);
            } else {
                let run = self.fit.as_ref().unwrap();
                let limit = (run.ceiling - run.written).max(0);
                self.fit_measure(&mut one, r, limit)?;
            }
            "transcoded"
        };
        if hw {
            // (no notes: what is not its sound is its picture)
            let sound = t.audio_tracks.len().max(1) as f64 * track_bps(t).f() * seconds / 8.0 * 192.0 / 184.0;
            let picture = (one.bytes - sound as i64).max(0);
            one.first = Some(First { bytes: one.bytes, picture, frames: 0, seconds });
        }
        let run = self.fit.as_mut().unwrap();
        run.written += one.bytes;
        run.titles.push(one);
        Ok(how.into())
    }

    /// Everything else is made: do the titles fit in `room`? If not, their second pass. What was done, for the result.
    pub(super) fn fit_second(&mut self, r: &bd::TitleRun, room: i64) -> Result<Json> {
        let Some(run) = self.fit.take() else { return Ok(Json::Null) };
        let mut titles = run.titles;
        if titles.is_empty() {
            return Ok(Json::Null);
        }
        let first: i64 = titles.iter().map(|x| x.bytes).sum();
        let fits = first <= room;
        // (all fit now, but one's file was given up for a disc that had less room; or a file has no notes)
        let again: Vec<usize> = (0..titles.len()).filter(|&i| if fits { !titles[i].file } else { titles[i].first.is_none() }).collect();
        self.fit_work("encode", again.iter().map(|&i| &titles[i]));
        for i in again {
            let one = &mut titles[i];
            let what = if fits { "Encoding" } else { "Measuring" };
            self.step("encode", format!("{what} title '{}' in HD ({}s)", one.t.id, fixed(get(&one.info, "duration").f(), 1)), Some(&one.item))?;
            self.fit_measure(one, r, if fits { i64::MAX } else { 0 })?;
        }
        if fits {
            self.info("    Everything fits: no second pass".into());
            return Ok(obj(vec![("second_pass", Json::Bool(false)), ("bytes", int(first)), ("room", int(room))]));
        }
        let firsts: Vec<First> = titles.iter().map(|x| x.first.clone().unwrap()).collect();
        let there = |i: usize, n: i64| r.cache.is_some() && pyos::isfile(&join(r.store, &format!("{}.mpg", bdfit::second(&titles[i].key, n))));
        let n = bdfit::near(&firsts, bdfit::step_for(&firsts, room), &there);
        self.step("fit", format!("Second pass: {} GB made to fit {}", gb(first), gb(room)), None)?;
        self.fit_work("fit", titles.iter().zip(&firsts).enumerate().filter(|(i, (_, f))| f.scales() && !there(*i, n)).map(|(_, (x, _))| x));
        let mut steps = vec![n; titles.len()];
        for i in 0..titles.len() {
            if firsts[i].scales() {
                self.fit_again(&titles[i], &firsts[i], r, n)?;
            } else if !titles[i].file {
                self.fit_measure(&mut titles[i], r, i64::MAX)?;
            }
        }
        // (an average is met to a percent or so, less so by a short title; the room has 3 % kept free for that. Past
        // most of it the biggest title is made a little smaller.)
        let slack = (room as f64 * bluray::DISC_SAFETY / (1.0 - bluray::DISC_SAFETY) * 0.8) as i64;
        let mut now: i64 = 0;
        for more in 0..3 {
            now = titles.iter().map(|x| size_of(&x.out)).sum();
            let biggest = (0..titles.len()).filter(|&i| firsts[i].scales()).max_by_key(|&i| size_of(&titles[i].out));
            let Some(i) = biggest.filter(|_| now > room + slack && more < 2) else { break };
            steps[i] += 2;
            self.fit_again(&titles[i], &firsts[i], r, steps[i])?;
        }
        Ok(obj(vec![
            ("second_pass", Json::Bool(true)),
            ("first_bytes", int(first)),
            ("bytes", int(now)),
            ("room", int(room)),
            ("part", r3(bdfit::part(n))),
        ]))
    }

    /// The time estimate for the encodes to come
    fn fit_work<'a>(&mut self, step: &str, titles: impl Iterator<Item = &'a One>) {
        let mut w: Vec<(String, Json)> = vec![];
        for x in titles {
            let d = pair(&w, &x.item).map_or(0.0, Json::f) + get(&x.info, "duration").f();
            json_set_pair(&mut w, &x.item, Json::Float(d));
        }
        if !w.is_empty() {
            self.env.report("work", vec![s(step), Json::Obj(w)]);
        }
    }

    /// The second pass of a title at step `n`, or the file of it that is there
    fn fit_again(&mut self, one: &One, first: &First, r: &bd::TitleRun, n: i64) -> Result<()> {
        let key = bdfit::second(&one.key, n);
        if self.cache_get(r.cache, &key, &one.out)? {
            bd::ac3_start(&one.t, &one.out, true)?;
            return self.step("fit", format!("Title '{}' unchanged (cached)", one.t.id), Some(&one.item));
        }
        let rate = first.rate(n);
        self.step(
            "fit",
            format!(
                "Second pass of title '{}' ({}s, {} Mbit/s on average)",
                one.t.id,
                fixed(first.seconds, 1),
                fixed(rate as f64 / 1e6, 1)
            ),
            Some(&one.item),
        )?;
        // (what is there of it does not fit this disc: its room is needed now)
        bdfit::forget(r.store, &one.key, false);
        let log = if one.hw { Json::Null } else { Json::Str(join(r.store, &one.key)) };
        for name in bdfit::notes(&one.key) {
            self.job_use(&join(r.store, &name));
        }
        self.fit_encode(one, vec![("pass", int(2)), ("log", log), ("rate", int(rate))])?;
        self.fit_done(one, r.store, &key)
    }
}
