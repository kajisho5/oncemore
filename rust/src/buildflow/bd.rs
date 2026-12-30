//! build.py's Blu-ray side (DECISIONS §429): build_bluray (and AVCHD's
//! build_avchd, which goes through it), _build_bluray_iso, the Blu-ray
//! titles for the build and for Transcode now (_bd_popups, bd_title_key,
//! bd_ref_key, _bd_title, _bd_angles, _bd_encode), _bd_status and
//! _transcode_bluray.
//!
//! The navigation (bluray.Nav), bdmenu.hd_project and unsupported, the
//! IG stream-type patch, write_bdmv, copy_rom_files, AVCHD's lay_out and the
//! image writer run here. What draws or encodes (bluray.encode_title,
//! encode_transition, check_hardware_output, picture_count, hardware_for,
//! title_max_bps; bdmenu.encode_menu and popup_stream; the subtitle
//! renderer, build.bluray_subtitles) is asked through `Env::call` by its
//! Python name, as the DVD build asks its encoder and menus.

use super::fit;
use super::*;
use crate::bluray::{self, BdTitle, Parts};

/// project.BD_ANGLES (a bdmvkit that writes angles)
const BD_ANGLES: bool = crate::project::BD_ANGLES != 0;

/// Only oncemore's AC-3 encoder adds these 256 samples (§597).
pub(super) fn ac3_start(t: &Title, path: &str, cached: bool) -> Result<()> {
    if !crate::contract::as_1_6() && !t.audio_passthrough && t.audio_codec == s("ac3") {
        crate::bdstart::align(path, t.audio_tracks.len().max(1), cached).map_err(|e| crate::pypath::os_error(&e, path))?;
    }
    Ok(())
}

/// The title's key that a ref file holds
fn ref_key(store: &str, r: &str) -> Option<String> {
    let key = std::fs::read_to_string(join(store, &format!("{r}{REF_SUFFIX}"))).ok()?;
    let key = key.trim().to_string();
    (key.len() == 32 && key.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c))).then_some(key)
}

/// _digest(path): the file's SHA-256
fn digest(path: &str) -> Result<String> {
    crate::sha256::file_hex(path).or_else(|e| crate::lpcmfix::os_error(e, path))
}

/// repr(cues): subtitles.Cue's dataclass repr
fn cues_repr(cues: &[Json]) -> String {
    let fields = ["start", "end", "lines", "position", "color", "style_color", "image", "area"];
    let one = |c: &Json| {
        let parts: Vec<String> = fields.iter().map(|k| format!("{k}={}", get(c, k).repr())).collect();
        format!("Cue({})", parts.join(", "))
    };
    format!("[{}]", cues.iter().map(one).collect::<Vec<_>>().join(", "))
}

fn bd_hint(p: &Project) -> &'static str {
    match bd_bigger(&p.disc.bluray_target, p.disc.uhd.is_some()).as_str() {
        Some("BD100") => "Use BD100 or shorter titles.",
        Some(_) => "Use BD50 or shorter titles.",
        None => "Use shorter titles.",
    }
}

pub(super) fn bd_titles(p: &Project) -> Vec<BdTitle> {
    p.titles.iter().map(|t| BdTitle::of(t, &Json::Obj(vec![]))).collect()
}

/// The kind of picture a title has: its own, else the disc's
/// A title's pop-up menu (.sup): its buttons are in the stream at the start and once more at every chapter, for a film
/// that is started there (§533)
fn popup_at_chapters(p: &Project, t: &Title, work: &str, sup: &str) -> Result<String> {
    let titles = bd_titles(p);
    let Some(of) = titles.iter().find(|x| x.e.id == t.id) else { return Ok(sup.to_string()) };
    let disc = bluray::BdDisc::of(&p.disc);
    let disc = disc.for_title(of);
    let rate = bluray::bd_fps(bluray::title_fps(of, &disc), &disc.video);
    let times = bluray::key_times(&of.e.chapters, rate)?;
    if times.is_empty() {
        return Ok(sup.to_string());
    }
    let buttons = std::fs::read(sup).map_err(|e| crate::pypath::os_error(&e, sup))?;
    let mut all = buttons.clone();
    for at in times {
        // (half a picture behind the chapter's key frame, where a player begins to read; as a menu's loop, §519)
        all.extend(crate::bdmenu::again_at(&buttons, at + 0.5 * rate.1 as f64 / rate.0 as f64));
    }
    let folder = join(work, "titles");
    pyos::makedirs(&folder, true)?;
    let out = join(&folder, &format!("{}.popup.sup", t.id));
    pyos::write(&out, &all)?;
    Ok(out)
}

fn frame_of(p: &Project, t: &Title) -> Json {
    t.bd_video.as_ref().map_or_else(|| p.disc.bluray_video.clone(), |v| s(v))
}

fn not_crf(q: &Json) -> bool {
    !py_eq(q, &int(bluray::CRF))
}

fn walk_files(dir: &str) -> Result<i64> {
    let mut total = 0;
    let Ok(rd) = std::fs::read_dir(dir) else { return Ok(0) };
    let mut names: Vec<_> = rd.flatten().map(|e| e.path()).collect();
    names.sort();
    for p in names {
        let ps = p.to_string_lossy().into_owned();
        let lm = std::fs::symlink_metadata(&p);
        if lm.as_ref().is_ok_and(|m| m.is_dir()) {
            total += walk_files(&ps)?;
        } else {
            total += std::fs::metadata(&p).map(|m| m.len() as i64).or_else(|e| crate::lpcmfix::os_error(e, &ps))?;
        }
    }
    Ok(total)
}

/// What _bd_title is told besides the title.
pub(super) struct TitleRun<'a> {
    pub(super) work: &'a str,
    pub(super) fast: bool,
    pub(super) cache: Option<&'a str>,
    pub(super) store: &'a str,
    pub(super) ahead: bool,
}

impl<'e> Build<'e> {
    // -- the keys --------------------------------------------------------------------------

    /// _bd_hw_key(project, t)
    pub(super) fn bd_hw(&mut self, t: &Title) -> Result<bool> {
        Ok(self.call("bluray.hardware_for", vec![("title", title_state(t))])?.truthy())
    }

    fn max_bps(&mut self, t: &Title) -> Result<Json> {
        self.call("bluray.title_max_bps", vec![("title", title_state(t))])
    }

    /// bd_title_key(project, t, info, plan, fast, sups, popup): (vbps, key)
    #[allow(clippy::too_many_arguments)]
    pub fn bd_title_key(
        &mut self,
        p: &Project,
        t: &Title,
        info: &Json,
        plan: &Plan,
        fast: bool,
        sups: &[String],
        popup: Option<&str>,
    ) -> Result<(Json, String)> {
        let vbps = self.max_bps(t)?;
        // (1.6 names the title before it asks for the hardware: the parity tests compare the order of what is asked)
        let first = if crate::contract::as_1_6() { Some(self.title_key_of(p, t, info, &vbps, fast, false)?) } else { None };
        let hardware = self.bd_hw(t)?;
        let mut kv = vec![("frame", frame_of(p, t))];
        if not_crf(&p.disc.bluray_quality) {
            kv.push(("quality", p.disc.bluray_quality.clone()));
        }
        if hardware {
            kv.push(("encoder", s("videotoolbox")));
        }
        let subs = sups.iter().map(|x| digest(x).map(Json::Str)).collect::<Result<Vec<_>>>()?;
        kv.push(("subtitles", Json::Arr(subs)));
        if let Some(pp) = popup.filter(|x| !x.is_empty()) {
            kv.push(("popup", Json::Str(digest(pp)?)));
        }
        // (its rate is only an average it is told: §501)
        if fit::on(plan) && hardware {
            kv.push(("average", int(fit::hardware_average(plan, &vbps))));
        }
        let key = self.kept_as(p, |b| {
            let title = match &first {
                Some(x) => x.clone(),
                None => b.title_key_of(p, t, info, &vbps, fast, false)?,
            };
            b.cache_key("bluray-title", [vec![("title", Json::Str(title))], kv.clone()].concat())
        })?;
        Ok((vbps, key))
    }

    /// What names its picture alone (§493): not its sound, nor its subtitles and pop-up menu, which lie beside it
    fn bd_picture_key(&mut self, p: &Project, t: &Title, info: &Json, vbps: &Json, fast: bool) -> Result<Option<String>> {
        if !Self::picture_again(t) {
            return Ok(None);
        }
        let title = self.title_key_of(p, t, info, vbps, fast, true)?;
        let hw = self.bd_hw(t)?;
        let kv = vec![
            ("title", Json::Str(title)),
            ("frame", p.disc.bluray_video.clone()),
            ("quality", p.disc.bluray_quality.clone()),
            ("hardware", Json::Bool(hw)),
        ];
        self.cache_key("bluray-title-picture", kv).map(Some)
    }

    /// bd_ref_key(project, t, info, plan, fast)
    pub fn bd_ref_key(&mut self, p: &Project, t: &Title, info: &Json, plan: &Plan, fast: bool) -> Result<Option<String>> {
        let rm = nonempty(&t.remote_menu).map(String::from);
        if t.subtitles.is_empty() && rm.is_none() {
            return Ok(None);
        }
        let vbps = self.max_bps(t)?;
        let tj = t.to_json();
        let tracks = get(&tj, "subtitles").as_arr().cloned().unwrap_or_default();
        let mut subs = vec![];
        for (j, sub) in t.subtitles.iter().enumerate() {
            let Some(cues) = plan.cues_of(&t.id, j).cloned() else {
                return raise("KeyError", format!("({}, {j})", py::repr_str(&t.id)));
            };
            let images: Vec<Json> = cues
                .iter()
                .filter(|c| get(c, "image").truthy())
                .map(|c| file_sig(get(c, "image").as_str()))
                .collect();
            subs.push(Json::Arr(vec![
                tracks.get(j).cloned().unwrap_or(Json::Null),
                file_sig(sub.file.as_deref()),
                Json::Str(cues_repr(&cues)),
                Json::Arr(images),
            ]));
        }
        let font = if plan.get("subtitle_font").truthy() { plan.get("subtitle_font").clone() } else { plan.get("font").clone() };
        let mut popup = Json::Null;
        if let Some(m) = &rm {
            let Some(menu) = p.menu(m).cloned() else {
                return raise("AttributeError", "'NoneType' object has no attribute 'background'");
            };
            let key = self.menu_cache_key(p, &menu, plan.get("font"))?;
            // (its buttons' commands come from the whole project's navigation)
            let whole = json::dumps_with(&default_str(&p.to_json()), true, true);
            popup = Json::Arr(vec![Json::Str(key), Json::Str(whole)]);
        }
        let title = self.title_key_of(p, t, info, &vbps, fast, false)?;
        let mut kv = vec![
            ("title", Json::Str(title)),
            ("frame", frame_of(p, t)),
            ("quality", p.disc.bluray_quality.clone()),
        ];
        if self.bd_hw(t)? {
            kv.push(("encoder", s("videotoolbox")));
        }
        kv.push(("subtitles", Json::Arr(subs)));
        kv.push(("style", p.disc.subtitle_style.clone()));
        kv.push(("font", if font.truthy() && !t.subtitles.is_empty() { file_sig(font.as_str()) } else { Json::Null }));
        kv.push(("popup", popup));
        Ok(Some(self.cache_key("bluray-title-ref", kv)?))
    }

    /// _bd_note_ref(store, ref, key)
    fn bd_note_ref(&mut self, store: &str, r: Option<&str>, key: &str) {
        let Some(r) = r.filter(|x| !x.is_empty()) else { return };
        if store.is_empty() {
            return;
        }
        let (pid, tid) = self.env.ids();
        let _ = (|| -> std::io::Result<()> {
            std::fs::create_dir_all(store)?;
            let tmp = join(store, &format!("{r}.{pid}-{tid}.tmp"));
            std::fs::write(&tmp, key)?;
            std::fs::rename(&tmp, join(store, &format!("{r}{REF_SUFFIX}")))
        })();
    }

    // -- the titles -----------------------------------------------------------------------

    /// _bd_popups(project, plan, work, reporter, only): (hd project, {menu id: .sup})
    fn bd_popups(&mut self, p: &Project, plan: &Plan, work: &str, only: Option<&[String]>) -> Result<(Option<Project>, Vec<(String, String)>)> {
        let mut hd = None;
        if !p.menus.is_empty() {
            // bluray.Nav(project): the navigation, which the menus' commands come from
            let prog = bluray::program(p, &bd_titles(p), &Parts::default())?;
            bdmvkit::nav::Navigation::new(&prog).map_err(bluray::bd_error)?;
            let probes = plan.probes.clone();
            let me = std::cell::RefCell::new(&mut *self);
            hd = Some(crate::bdmenu::hd_project(p, &mut |path: &str| {
                match probes.iter().find(|(k, _)| k == path) {
                    Some((_, v)) if v.truthy() => Ok(v.clone()),
                    _ => me.borrow_mut().call("encode.probe", vec![("path", s(path))]),
                }
            })?);
        }
        let mut ids: Vec<String> = p.titles.iter().filter_map(|t| nonempty(&t.remote_menu).map(String::from)).collect();
        ids.sort();
        ids.dedup();
        let mut popups = vec![];
        for m in ids {
            if only.is_some_and(|o| !o.contains(&m)) {
                continue;
            }
            self.step("menu", format!("Rendering pop-up menu '{m}'"), Some(&m))?;
            let video = p.disc.bluray_video.as_str().map_or_else(|| p.disc.bluray_video.to_str(), String::from);
            let rate = bluray::bd_format(p.disc.fps(), &video)?.1;
            let sup = self.call(
                "bdmenu.popup_stream",
                vec![("menu", s(&m)), ("work", s(work)), ("font", plan.get("font").clone()), ("rate", int(rate))],
            )?;
            popups.push((m, sup.to_str()));
        }
        Ok((hd, popups))
    }

    /// _bd_title(project, t, infos, plan, work, reporter, fast, cache, store,
    /// popups, ahead, angle_files): (its .m2ts, "cached" or "transcoded")
    #[allow(clippy::too_many_arguments)]
    fn bd_title(
        &mut self,
        p: &Project,
        t: &Title,
        infos: &[(String, Json)],
        plan: &Plan,
        r: &TitleRun,
        popups: &[(String, String)],
        angle_files: Option<&mut Vec<(String, Vec<String>)>>,
    ) -> Result<(String, String)> {
        let out = join(&join(r.work, "titles"), &format!("{}.m2ts", t.id));
        let sups: Vec<String> = if !t.subtitles.is_empty() {
            let v = self.call("build.bluray_subtitles", vec![("title", s(&t.id)), ("work", s(r.work))])?;
            v.as_arr().cloned().unwrap_or_default().iter().map(Json::to_str).collect()
        } else {
            vec![]
        };
        let mut popup = nonempty(&t.remote_menu).and_then(|m| popups.iter().find(|(k, _)| k == m)).map(|(_, v)| v.clone());
        if let Some(sup) = popup.as_mut().filter(|_| !crate::contract::as_1_6()) {
            *sup = popup_at_chapters(p, t, r.work, sup)?;
        }
        let Some(info) = pair(infos, &t.id).cloned() else { return raise("KeyError", py::repr_str(&t.id)) };
        let reference = self.bd_ref_key(p, t, &info, plan, r.fast)?;
        let how = self.bd_encode(p, t, &info, plan, r, &sups, popup.as_deref(), &out, reference.as_deref(), None, None)?;
        if let Some(files) = angle_files {
            if !t.angles.is_empty() {
                let outs = self.bd_angles(p, t, infos, plan, r, &sups, &out)?;
                json_pairs_set(files, &t.id, outs);
            }
        }
        Ok((out, how))
    }

    /// 2.0 reopen: a title of a disc's own clips: copied, or cut to the part that plays
    fn bd_ready(&mut self, t: &Title, work: &str) -> Result<Vec<bdmvkit::program::ReadyPiece>> {
        self.step("encode", format!("Title '{}' is used as it is", t.id), Some(&t.id))?;
        let id = t.id.clone();
        crate::reopen::ready::put(&t.ready, &join(work, "titles"), &id, &mut |x| {
            crate::tools::check_cancelled()?;
            self.env.report("progress", vec![s("encode"), Json::Float(x), s(&id)]);
            Ok(())
        })
    }

    /// _bd_angles(...): angles 2, 3 ... cut to the title's pictures
    #[allow(clippy::too_many_arguments)]
    fn bd_angles(
        &mut self,
        p: &Project,
        t: &Title,
        infos: &[(String, Json)],
        plan: &Plan,
        r: &TitleRun,
        sups: &[String],
        title_out: &str,
    ) -> Result<Vec<String>> {
        let frames = match self.fit_frames(&t.id) {
            Some(n) => int(n),
            None => self.call("bluray.picture_count", vec![("path", s(title_out))])?,
        };
        let mut outs = vec![];
        for (k, path) in t.angles.iter().enumerate() {
            let mut v = t.clone();
            v.look = t.angle_look(k);
            let k = k + 2;
            v.id = format!("{}-angle{k}", t.id);
            v.source = path.clone();
            v.remote_menu = None;
            let pj = os_(path);
            let probed = match plan.probes.iter().find(|(x, _)| Json::Str(x.clone()) == pj) {
                Some((_, x)) if x.truthy() => x.clone(),
                _ => self.call("encode.probe", vec![("path", pj.clone())])?,
            };
            let mut items = match probed {
                Json::Obj(o) => o,
                other => return raise("TypeError", format!("'{}' object is not iterable", other.class())),
            };
            let dur = get(pair(infos, &t.id).unwrap_or(&Json::Null), "duration").clone();
            json::set(&mut items, "duration", dur);
            json::set(&mut items, "frames", frames.clone());
            let info = Json::Obj(items);
            let out = join(&join(r.work, "titles"), &format!("{}.m2ts", v.id));
            let fr = if matches!(frames, Json::Null) { None } else { Some(frames.clone()) };
            self.bd_encode(p, &v, &info, plan, r, sups, None, &out, None, Some(&t.id), fr)?;
            outs.push(out);
        }
        Ok(outs)
    }

    /// _bd_encode(...): "cached" or "transcoded"
    #[allow(clippy::too_many_arguments)]
    fn bd_encode(
        &mut self,
        p: &Project,
        t: &Title,
        info: &Json,
        plan: &Plan,
        r: &TitleRun,
        sups: &[String],
        popup: Option<&str>,
        out: &str,
        reference: Option<&str>,
        item: Option<&str>,
        frames: Option<Json>,
    ) -> Result<String> {
        let item = item.filter(|x| !x.is_empty()).unwrap_or(&t.id).to_string();
        let (vbps, key) = self.bd_title_key(p, t, info, plan, r.fast, sups, popup)?;
        if self.fit.is_some() && !t.bd_copy {
            let how = self.fit_first(t, info, plan, r, sups, popup, out, &item, frames, (vbps, key.clone()))?;
            self.bd_note_ref(r.store, reference, &key);
            return Ok(how);
        }
        if self.cache_get(r.cache, &key, out)? {
            if !r.ahead { ac3_start(t, out, true)?; }
            let how = if r.ahead { "already transcoded" } else { "unchanged (cached)" };
            self.step("encode", format!("Title '{}' {how}", t.id), Some(&item))?;
            self.bd_note_ref(r.store, reference, &key);
            return Ok("cached".into());
        }
        let mut hw = self.bd_hw(t)?;
        let mut vbps = vbps;
        let Some(d) = info.get("duration") else { return raise("KeyError", "'duration'") };
        self.step(
            "encode",
            format!(
                "{} title '{}' in {} ({}s{}{})",
                if r.ahead { "Transcoding" } else { "Encoding" },
                t.id,
                if t.uhd.is_some() { "4K" } else { "HD" },
                fixed(d.f(), 1),
                if t.bd_copy { ", picture copied" } else { "" },
                if hw { ", hardware encoder" } else { "" }
            ),
            Some(&item),
        )?;
        let args = |bps: &Json, copy: bool| {
            vec![
                ("title", s(&t.id)),
                ("source", os_(&t.source)),
                ("info", info.clone()),
                ("bps", bps.clone()),
                ("out", s(out)),
                ("fast", Json::Bool(r.fast)),
                ("sups", Json::Arr(sups.iter().map(|x| s(x)).collect())),
                ("popup", popup.map_or(Json::Null, s)),
                ("frames", frames.clone().unwrap_or(Json::Null)),
                ("copy", Json::Bool(copy)),
            ]
        };
        let picture = self.bd_picture_key(p, t, info, &vbps, r.fast)?;
        let begun = crate::uhd::clock();
        match self.encode_or_mux("bluray.encode_title", args(&vbps, t.bd_copy), r.cache, picture.as_deref()) {
            Err(e) if e.kind == "CannotCopy" => {
                // (a picture somewhere in it is unlike the first, which inspect read:
                // encoded, at no more than the room the copy was given on the disc)
                self.warn(&format!("title '{}': its picture cannot be used as it is ({}); it is encoded", t.id, e.message));
                let again = Title { bd_copy: false, bd_headers: false, ..t.clone() };
                let own = encode::source_video_bps(info, true)?;
                if own.truthy() && cmp_gt(&vbps, &own) {
                    vbps = own;
                }
                hw = self.bd_hw(&again)?;
                self.call("bluray.encode_title", args(&vbps, false))?;
            }
            other => {
                other?;
                // (not of a picture that was made before: writing its new sound beside it takes a moment)
                if let (Some(m), false, false) = (&t.uhd, t.bd_copy, self.muxed) {
                    let pictures = d.f() * m.rate.0 as f64 / m.rate.1 as f64;
                    crate::uhd::note_speed(crate::uhd::encoder_name(hw, r.fast), pictures, crate::uhd::clock() - begun);
                }
            }
        }
        if popup.is_some_and(|x| !x.is_empty()) {
            bdmvkit::encode::patch_ig_stream_type(out).map_err(bluray::bd_error)?;
        }
        if hw {
            self.bd_hardware_output(t, out, &vbps)?;
        }
        self.check_end(t, info, out)?;
        ac3_start(t, out, false)?;
        self.cache_put(Some(r.store), &key, out)?;
        self.note_picture(r.store, picture.as_deref(), &key);
        self.bd_note_ref(r.store, reference, &key);
        Ok("transcoded".into())
    }

    /// The hardware encoder's file is what players take; a word when it has few slices
    pub(super) fn bd_hardware_output(&mut self, t: &Title, out: &str, bps: &Json) -> Result<()> {
        let slices = self.call("bluray.check_hardware_output", vec![("title", s(&t.id)), ("out", s(out)), ("bps", bps.clone())])?;
        if !matches!(slices, Json::Null) && slices.f() < 4.0 {
            self.warn(&format!(
                "title '{}': the hardware encoder wrote {} slice(s) a picture where x264's Blu-ray settings \
                 write 4; most players play it, a strict one may not",
                t.id,
                slices.to_str()
            ));
        }
        Ok(())
    }

    /// The cache entry of a title, when it can be told without making its subtitles' pictures and its pop-up menu
    pub(super) fn bd_entry(&mut self, p: &Project, t: &Title, info: &Json, plan: &Plan, fast: bool) -> Result<Option<String>> {
        match self.bd_ref_key(p, t, info, plan, fast)? {
            Some(r) => {
                let cache = self.encode_cache_dir(p);
                let mut found = ref_key(&cache, &r);
                // (or the note an older version that encoded the same left; §531)
                for older in crate::prodenv::SAME_ENCODES.iter().filter(|_| !crate::contract::as_1_6() && nonempty(&t.remote_menu).is_none()) {
                    if found.is_none() {
                        self.as_if = Some(older);
                        let named = self.bd_ref_key(p, t, info, plan, fast);
                        self.as_if = None;
                        found = named?.and_then(|r| ref_key(&cache, &r));
                    }
                }
                Ok(found)
            }
            None => Ok(Some(self.bd_title_key(p, t, info, plan, fast, &[], None)?.1)),
        }
    }

    /// _bd_black(project, work, reporter, cache, store, cap): {title id: the
    /// .m2ts of the black after it}, one file for the titles with as many
    /// pictures a second and sound tracks
    fn bd_black(
        &mut self,
        p: &Project,
        work: &str,
        cache: Option<&str>,
        store: &str,
        cap: Option<Json>,
    ) -> Result<Vec<(String, String)>> {
        let mut files: Vec<(((i64, i64), usize, String), String)> = vec![];
        let mut out = vec![];
        let (titles, disc) = (bd_titles(p), bluray::BdDisc::of(&p.disc));
        for (tid, rate, langs) in bluray::black_titles(p, &titles)? {
            let own = p.titles.iter().find(|t| t.id == tid && !t.settled().is_empty());
            let like = (rate, langs.len(), titles.iter().find(|t| t.e.id == tid).map_or_else(String::new, |t| t.like()));
            // (AVCHD: this title's own room; another title alike has no less than the loudest leaves it)
            let cap = own.and_then(|t| t.bd_max_bps).map(int).or_else(|| cap.clone());
            let path = match files.iter().find(|(k, _)| *k == like) {
                Some((_, path)) => path.clone(),
                None => {
                    let path = join(&join(work, "titles"), &format!("black{}.m2ts", files.len() + 1));
                    files.push((like, path.clone()));
                    let n = langs.len() as i64;
                    let key = self.cache_key(
                        "bluray-black",
                        vec![
                            ("fps", Json::Arr(vec![int(rate.0), int(rate.1)])),
                            ("tracks", int(n)),
                            ("frame", own.map_or_else(|| p.disc.bluray_video.clone(), |t| frame_of(p, t))),
                            ("seconds", match own.and_then(|t| t.uhd.as_ref()) {
                                Some(m) => Json::Arr(vec![p.disc.bluray_end_black.clone(), s(m.range.name())]),
                                None => p.disc.bluray_end_black.clone(),
                            }),
                            ("bps", int(bluray::black_bps_of(&own.map_or_else(|| p.disc.bluray_video.clone(), |t| frame_of(p, t)).to_str(), n, cap.as_ref().map(|c| c.f() as i64)))),
                        ],
                    )?;
                    if !self.cache_get(cache, &key, &path)? {
                        self.step("author", "Making the black after the titles".into(), None)?;
                        let fps = titles.iter().find(|t| t.e.id == tid).map_or(rate, |t| bluray::title_fps(t, &disc));
                        let mut args = vec![
                            ("fps", Json::Arr(vec![int(fps.0), int(fps.1)])),
                            ("tracks", int(n)),
                            ("out", s(&path)),
                            ("cap", cap.clone().unwrap_or(Json::Null)),
                        ];
                        if let Some(t) = own {
                            args.push(("title", title_state(t)));
                        }
                        self.call("bluray.encode_black", args)?;
                        self.cache_put(Some(store), &key, &path)?;
                    }
                    path
                }
            };
            out.push((tid, path));
        }
        Ok(out)
    }

    // -- the status and Transcode now ---------------------------------------------------------

    /// _bd_status(project, fast, infos, plan)
    pub fn bd_status(&mut self, p: &mut Project, fast: bool, given: Option<(&[(String, Json)], &Plan)>) -> Result<Json> {
        let (infos, mut plan) = match given {
            Some((i, pl)) => (i.to_vec(), pl.clone()),
            None => self.inspect(p, false, true, false, false, None)?,
        };
        if fast {
            fit::leave(&mut plan);
        }
        // (its keys hold the plan's rate, as the build's do)
        self.env.sees_plan(&plan);
        self.tell(p, &plan);
        let store = self.encode_cache_dir(p);
        let mut out: Vec<(String, Json)> = vec![];
        for t in p.titles.clone() {
            let Some(info) = pair(&infos, &t.id).cloned() else { return raise("KeyError", py::repr_str(&t.id)) };
            if truthy(&info, "unrendered") {
                json_set_pair(&mut out, &t.id, Json::Bool(false));
                continue;
            }
            if !t.ready.is_empty() {
                json_set_pair(&mut out, &t.id, Json::Bool(true));        // (2.0 reopen: nothing is to be encoded)
                continue;
            }
            let v = self.bd_entry(p, &t, &info, &plan, fast)?.is_some_and(|k| {
                if fit::on(&plan) && !t.bd_copy {
                    fit::ahead(&store, &k)
                } else {
                    pyos::isfile(&join(&store, &format!("{k}.mpg")))
                }
            });
            json_set_pair(&mut out, &t.id, Json::Bool(v));
        }
        Ok(Json::Obj(out))
    }

    /// What is still to be encoded of a 4K disc: {"titles": how many, "pictures": n, "seconds": what this
    /// computer will take for them, or null when it has made none like them yet}. `anew`: all of them.
    pub fn uhd_time(&mut self, p: &mut Project, fast: bool, anew: bool) -> Result<Json> {
        // (`fits`: what each size of disc has for the picture of a title, in bits a second; null where the project is too long for it.
        // On the size that is chosen the rest is asked, and is null too where nothing can be made)
        let (mut fits, mut chosen) = (vec![], None);
        for disc in ["BD25", "BD50", "BD100"] {
            let mut q = p.clone();
            q.disc.bluray_target = s(disc);
            let room = match self.inspect(&mut q, false, true, false, false, None) {
                Ok((infos, plan)) => {
                    let room = plan.get("video_bps").clone();
                    if p.disc.bluray_target == s(disc) {
                        chosen = Some((q, infos, plan));
                    }
                    room
                }
                Err(e) if ["not_fit", "not_fit_full", "not_fit_copy"].contains(&get(&parts(&e).1, "code").to_str().as_str()) => Json::Null,
                Err(e) => return Err(e),
            };
            fits.push((disc, room));
        }
        let Some((q, infos, plan)) = chosen else {
            return Ok(obj(vec![("titles", Json::Null), ("pictures", Json::Null), ("seconds", Json::Null), ("fits", obj(fits))]));
        };
        *p = q;
        let status = if anew { Json::Null } else { self.bd_status(p, fast, Some((&infos, &plan)))? };
        let (mut titles, mut pictures, mut seconds) = (0, 0.0, Some(0.0));
        for t in p.titles.clone() {
            let Some(m) = t.uhd.as_ref().filter(|_| !t.bd_copy && !get(&status, &t.id).truthy()) else { continue };
            let n = get(pair(&infos, &t.id).unwrap_or(&Json::Null), "duration").f() * m.rate.0 as f64 / m.rate.1 as f64
                * (1 + t.angles.len()) as f64;
            let speed = crate::uhd::speed_of(crate::uhd::encoder_name(self.bd_hw(&t)?, fast));
            (titles, pictures) = (titles + 1, pictures + n);
            seconds = seconds.zip(speed).map(|(a, v)| a + n / v);
        }
        Ok(obj(vec![
            ("titles", int(titles)),
            ("pictures", int(pictures as i64)),
            ("seconds", seconds.map_or(Json::Null, |x| int(x.ceil() as i64))),
            ("fits", obj(fits)),
        ]))
    }

    /// _transcode_bluray(project, reporter, title_ids, fast)
    pub fn transcode_bluray(&mut self, p: &mut Project, title_ids: Option<&[String]>, fast: bool) -> Result<Json> {
        let wanted: Vec<usize> =
            (0..p.titles.len()).filter(|&i| title_ids.is_none_or(|ids| ids.contains(&p.titles[i].id))).collect();
        let drawtext = wanted.iter().any(|&i| !p.titles[i].subtitles.is_empty() || nonempty(&p.titles[i].remote_menu).is_some());
        self.call(
            "tools.require",
            vec![("names", strs(&["ffmpeg".into(), "ffprobe".into()])), ("need_drawtext", Json::Bool(drawtext))],
        )?;
        self.step("probe", "Checking sources".into(), None)?;
        let (infos, mut plan) = self.inspect(p, true, true, false, false, None)?;
        if fast {
            fit::leave(&mut plan);
        }
        for w in plan.get("warnings").as_arr().cloned().unwrap_or_default() {
            self.warn(&w.to_str());
        }
        let store = self.encode_cache_dir(p);
        let status = self.bd_status(p, fast, Some((&infos, &plan)))?;
        let todo: Vec<usize> = wanted.iter().copied().filter(|&i| !get(&status, &p.titles[i].id).truthy()).collect();
        let sizes = self.title_bytes(p, &infos, &plan);
        let work_w: Vec<(String, Json)> = todo
            .iter()
            .map(|&i| (p.titles[i].id.clone(), get(pair(&infos, &p.titles[i].id).unwrap_or(&Json::Null), "duration").clone()))
            .collect();
        self.env.report("work", vec![s("encode"), Json::Obj(dedup(work_w))]);
        let size = |i: &usize| pair(&sizes, &p.titles[*i].id).cloned().unwrap_or(Json::Int(0));
        let total = add_all(todo.iter().map(size), self.compensated());
        let most = todo.iter().map(size).fold(Json::Int(0), |a, b| if b.f() > a.f() { b } else { a });
        self.fit_begin(p, &infos, &plan, fast)?;
        let notes = self.fit_notes(p, &infos, &todo);
        self.room_ahead(&store, if notes == 0 { total } else { int(total.f() as i64 + notes) }, most)?;
        let mut done: Vec<(String, Json)> = vec![];
        let work = self.env.mkdtemp("oncemore-transcode-")?;
        self.env.sees(p, Some(&work), &plan.probes);
        self.env.sees_plan(&plan);
        let r = (|| -> Result<()> {
            pyos::makedirs(&join(&work, "logs"), false)?;
            pyos::makedirs(&join(&work, "titles"), false)?;
            let only: Vec<String> = wanted.iter().filter_map(|&i| nonempty(&p.titles[i].remote_menu).map(String::from)).collect();
            let (_, popups) = self.bd_popups(p, &plan, &work, Some(&only))?;
            let run = TitleRun { work: &work, fast, cache: Some(&store), store: &store, ahead: true };
            for &i in &wanted {
                let t = p.titles[i].clone();
                let mut angles: Vec<(String, Vec<String>)> = vec![];
                let (out, how) = self.bd_title(p, &t, &infos, &plan, &run, &popups, if BD_ANGLES { Some(&mut angles) } else { None })?;
                let mut paths = vec![out];
                if let Some((_, a)) = angles.iter().find(|(k, _)| *k == t.id) {
                    paths.extend(a.iter().cloned());
                }
                for path in paths {
                    // (a title that is more than the disc holds has its notes and no file)
                    if !fit::on(&plan) || pyos::isfile(&path) {
                        pyos::remove(&path)?;
                    }
                }
                json_set_pair(&mut done, &t.id, Json::Str(how));
            }
            Ok(())
        })();
        pyos::rmtree(&work);
        if self.fit.take().is_some_and(|f| f.over()) && r.is_ok() {
            self.info("    More than the disc holds: the build encodes the titles a second time, to fit".into());
        }
        r?;
        Ok(obj(vec![("titles", Json::Obj(done)), ("cache", s(&store))]))
    }

    // -- the build -------------------------------------------------------------------------

    /// build_bluray(project, out_dir, reporter, fast, keep_work, work, cache, image_dir, avchd)
    #[allow(clippy::too_many_arguments)]
    pub fn build_bluray(
        &mut self,
        p: &mut Project,
        out_dir: &str,
        fast: bool,
        keep_work: bool,
        work: Option<&str>,
        cache: bool,
        image_dir: Option<&str>,
        avchd: bool,
    ) -> Result<Json> {
        crate::writes::output(out_dir, "bluray", Some(p), &[], "")?;
        let drawtext = !p.menus.is_empty() || p.titles.iter().any(|t| !t.subtitles.is_empty());
        self.call(
            "tools.require",
            vec![("names", strs(&["ffmpeg".into(), "ffprobe".into()])), ("need_drawtext", Json::Bool(drawtext))],
        )?;
        let out_dir = abspath(out_dir);
        let own_work = work.is_none();
        let work = work.map_or_else(|| join(&out_dir, ".work"), String::from);
        pyos::makedirs(&join(&work, "logs"), true)?;
        let store = self.encode_cache_dir(p);
        let r = self.cache_job(&store, |b| b.build_bluray_inner(p, &out_dir, fast, keep_work, &work, cache, image_dir, avchd));
        match r {
            Err(e) if e.kind == "Cancelled" || e.kind == "KeyboardInterrupt" => {
                pyos::rmtree(&work);
                Err(e)
            }
            Err(e) if own_work && !keep_work => Err(self.remove_on_failure(&work, e)),
            r => r,
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn build_bluray_inner(
        &mut self,
        p: &mut Project,
        out_dir: &str,
        fast: bool,
        keep_work: bool,
        work: &str,
        cache: bool,
        image_dir: Option<&str>,
        avchd: bool,
    ) -> Result<Json> {
        self.step("probe", "Checking sources".into(), None)?;
        // (AVCHD on a Blu-ray disc has that disc's room, on a card as much as there is)
        let on_disc = avchd && image_dir.is_some();
        let room = if on_disc { Some(bd_capacity(&p.disc.bluray_target)? as f64) } else { None };
        let (infos, mut plan) = self.inspect(p, true, true, false, avchd, room)?;
        if fast {
            fit::leave(&mut plan);
        }
        let mut warnings: Vec<Json> = p.warnings.iter().map(|w| s(w)).collect();
        warnings.extend(plan.get("warnings").as_arr().cloned().unwrap_or_default());
        warnings.extend(crate::bdmenu::unsupported(p).into_iter().filter(|w| !p.warnings.contains(w)).map(Json::Str));
        set(&mut plan.d, "warnings", Json::Arr(warnings.clone()));
        for w in &warnings {
            self.warn(&w.to_str());
        }
        let capacity = if avchd && !on_disc { f64::INFINITY } else { bd_capacity(&p.disc.bluray_target)? as f64 };
        let max = plan.get("max_bps").f();
        let est = plan.get("estimated_bytes").f();
        // (the menus and the transitions stay at the usual rate beside a faster title)
        let menu_bps = match avchd {
            true if crate::avchd::video_cap(p)?.f() < max => crate::avchd::video_cap(p)?,
            _ => plan.get("max_bps").clone(),
        };
        if avchd {
            self.info(format!("    video up to {} Mbit/s (AVCHD), about {} GiB", fixed(max / 1e6, 1), gib(est)));
        } else if fit::on(&plan) {
            // (the whole disc: the plan's rate is what there is on average, not the most a scene may use; §501)
            self.info(format!(
                "    video at most {} Mbit/s on average and {} in the busiest scenes, at most {} of {} GiB ({})",
                fixed(max / 1e6, 1),
                fixed(plan.get("title_peak").f() / 1e6, 1),
                gib(est),
                gib(capacity),
                p.disc.bluray_target.to_str()
            ));
        } else {
            self.info(format!(
                "    video up to {} Mbit/s, at most {} of {} GiB ({})",
                fixed(max / 1e6, 1),
                gib(est),
                gib(capacity),
                p.disc.bluray_target.to_str()
            ));
        }
        let store = self.encode_cache_dir(p);
        let cache = if cache { Some(store.clone()) } else { None };
        // (_to_encode with no rates: every title, a Blu-ray's key holding its
        // subtitles' pictures, made during the build)
        // (2.0 asks as the page does which are encoded: only the others need room and time, §499)
        self.env.sees_plan(&plan);
        self.fit_begin(p, &infos, &plan, fast)?;
        let mut todo: Vec<usize> = (0..p.titles.len()).collect();
        if cache.is_some() && !crate::contract::as_1_6() {
            let status = self.bd_status(p, fast, Some((&infos, &plan)))?;
            let fit = self.fit.as_ref();
            todo.retain(|&i| !get(&status, &p.titles[i].id).truthy() || fit.is_some_and(|f| f.needs_file(&p.titles[i].id)));
        }
        self.plan_job(p, &infos, &plan, &todo, &store, Some(out_dir), image_dir)?;
        self.env.sees(p, Some(work), &plan.probes);
        self.env.sees_plan(&plan);
        pyos::makedirs(&join(work, "titles"), true)?;
        let (hd, popups) = self.bd_popups(p, &plan, work, None)?;
        let mut clips: Vec<(String, String)> = vec![];
        let mut angles: Vec<(String, Vec<String>)> = vec![];
        // (an AVCHD card leaves angles out)
        let with_angles = BD_ANGLES && !avchd;
        let run = TitleRun { work, fast, cache: cache.as_deref(), store: &store, ahead: false };
        let mut ready: Vec<(String, Vec<bdmvkit::program::ReadyPiece>)> = vec![];
        for (i, t) in p.titles.clone().into_iter().enumerate() {
            if !t.ready.is_empty() {
                ready.push((t.id.clone(), self.bd_ready(&t, work)?));       // (2.0 reopen)
                continue;
            }
            let (out, _) = self.bd_title(p, &t, &infos, &plan, &run, &popups, if with_angles { Some(&mut angles) } else { None })?;
            clips.retain(|(k, _)| *k != t.id);
            clips.push((t.id.clone(), out));
            self.room_left(i)?;
        }
        let mut menus: Vec<(String, Json)> = vec![];
        if !p.menus.is_empty() {
            for m in hd.as_ref().map(|h| h.menus.clone()).unwrap_or_default() {
                self.step("menu", format!("Rendering menu '{}' in HD", m.id), Some(&m.id))?;
                let v = self.call(
                    "bdmenu.encode_menu",
                    vec![
                        ("menu", s(&m.id)),
                        ("work", s(work)),
                        ("font", plan.get("font").clone()),
                        ("bps", menu_bps.clone()),
                        ("fast", Json::Bool(fast)),
                    ],
                )?;
                json_set_pair(&mut menus, &m.id, v);
            }
        }
        let mut transitions: Vec<(String, String)> = vec![];
        let mut paths: Vec<String> = p.link_transitions().iter().map(|k| k.as_arr().unwrap()[0].to_str()).collect();
        paths.sort();
        paths.dedup();
        for (k, path) in paths.iter().enumerate() {
            let out = join(&join(work, "titles"), &format!("transition{}.m2ts", k + 1));
            let name = basename(path);
            let (fnum, fden) = p.disc.fps();
            let mut kv = vec![
                ("file", file_sig(Some(path))),
                ("fps", Json::Arr(vec![int(fnum), int(fden)])),
                ("frame", p.disc.bluray_video.clone()),
            ];
            if not_crf(&p.disc.bluray_quality) {
                kv.push(("quality", p.disc.bluray_quality.clone()));
            }
            kv.push(("max_bps", menu_bps.clone()));
            kv.push(("fast", Json::Bool(fast)));
            if p.disc.uhd.is_some() {
                kv.push(("range", s(crate::uhd::transition_range(p, path).name())));
            }
            if self.names_no_colours(&Json::Null, [s(path)].into_iter()) {
                kv.push(("colours", s("709")));
            }
            let key = self.cache_key("bluray-transition", kv)?;
            if self.cache_get(cache.as_deref(), &key, &out)? {
                self.step("menu", format!("Transition '{name}' unchanged (cached)"), Some(&name))?;
            } else {
                self.step("menu", format!("Encoding transition '{name}' in HD"), Some(&name))?;
                let info = match plan.probes.iter().find(|(x, _)| x == path) {
                    Some((_, v)) if v.truthy() => v.clone(),
                    _ => self.call("encode.probe", vec![("path", s(path))])?,
                };
                self.call(
                    "bluray.encode_transition",
                    vec![
                        ("path", s(path)),
                        ("info", info),
                        ("bps", menu_bps.clone()),
                        ("out", s(&out)),
                        ("fast", Json::Bool(fast)),
                    ],
                )?;
                self.cache_put(Some(&store), &key, &out)?;
            }
            transitions.push((path.clone(), out));
        }
        let cap = if avchd { Some(crate::avchd::video_cap(p)?) } else { None };
        let tails = self.bd_black(p, work, cache.as_deref(), &store, cap)?;
        let fitted = if self.fit.is_some() {
            let mut others: Vec<&str> = menus.iter().filter_map(|(_, m)| get(m, "m2ts").as_str()).collect();
            others.extend(transitions.iter().chain(&tails).map(|(_, x)| x.as_str()));
            others.extend(clips.iter().filter(|(id, _)| p.titles.iter().any(|t| t.bd_copy && t.id == *id)).map(|(_, x)| x.as_str()));
            others.extend(ready.iter().flat_map(|(_, v)| v).map(|x| x.clip.as_str()));      // (2.0 reopen)
            others.sort();
            others.dedup();
            let others: i64 = others.into_iter().map(fit::size_of).sum::<i64>() + rom_bytes(p);
            self.fit_second(&run, (capacity * (1.0 - bluray::DISC_SAFETY)) as i64 - others)?
        } else {
            Json::Null
        };
        self.step("author", "Writing BDMV".into(), None)?;
        for sub in ["BDMV", "CERTIFICATE"] {
            let d = join(out_dir, sub);
            if pyos::isdir(&d) {
                pyos::rmtree(&d);
            }
        }
        let parts = Parts {
            clips,
            menus,
            popups: p.titles.iter().filter(|t| nonempty(&t.remote_menu).is_some()).map(|t| t.id.clone()).collect(),
            transitions,
            angles,
            tails,
            ready,
        };
        crate::tried::made::bluray(p, &parts);
        let disc = bluray::write_bdmv(p, &bd_titles(p), &parts, out_dir)?;
        if p.disc.uhd.as_ref().is_some_and(|u| u.aacs) {
            pyos::makedirs(&join(out_dir, "AACS"), true)?;
        }
        let rom = if avchd { 0 } else { copy_rom_files(p, out_dir)? };
        let size = walk_files(&join(out_dir, "BDMV"))? + rom;
        if size as f64 > capacity {
            let target = p.disc.bluray_target.to_str();
            return err(
                "OncemoreError",
                format!(
                    "BDMV and the files beside it are {} GiB, larger than {target} ({} GiB)",
                    gib(size as f64),
                    gib(capacity)
                ),
                vec![
                    ("hint", s(bd_hint(p))),
                    ("code", s("disc_too_full")),
                    ("params", obj(vec![("gib", Json::Str(gib(size as f64))), ("target", s(&target)), ("max", Json::Str(gib(capacity)))])),
                ],
            );
        }
        let mut result = self.summary(p, &infos, &plan)?;
        if let Some(Json::Obj(d)) = obj_mut(&mut result).and_then(|o| o.iter_mut().find(|(k, _)| k == "disc")).map(|(_, v)| v) {
            json::set(d, "format", s(if on_disc { "avchd" } else if p.disc.uhd.is_some() { "uhd" } else { "bluray" }));
            json::set(d, "target", p.disc.bluray_target.clone());
        }
        set(&mut result, "bdmv", Json::Str(join(out_dir, "BDMV")));
        set(&mut result, "bytes", int(size));
        if fitted.truthy() {
            set(&mut result, "fit", fitted);
        }
        set(&mut result, "bd_titles", get(&disc, "titles").clone());
        set(&mut result, "playlists", get(&disc, "playlists").clone());
        if keep_work {
            set(&mut result, "work_dir", s(work));
        } else {
            pyos::rmtree(work);
        }
        Ok(result)
    }

    /// build_avchd(project, out_dir, reporter, fast, keep_work, cache)
    pub fn build_avchd(&mut self, p: &mut Project, out_dir: &str, fast: bool, keep_work: bool, cache: bool) -> Result<Json> {
        crate::writes::output(out_dir, "avchd", Some(p), &[], "")?;
        let out_dir = abspath(out_dir);
        let staging = join(&out_dir, ".bdmv");
        if pyos::isdir(&staging) {
            pyos::rmtree(&staging);
        }
        if !p.disc.rom_files.is_empty() {
            self.warn("disc.rom_files are not written to an AVCHD card");
        }
        let r = (|| -> Result<(Json, (String, i64, Vec<String>))> {
            let res = self.build_bluray(p, &staging, fast, keep_work, None, cache, None, true)?;
            self.step("author", "Laying out PRIVATE/AVCHD/BDMV".into(), None)?;
            let laid = crate::avchd::lay_out(&join(&staging, "BDMV"), &out_dir)?;
            Ok((res, laid))
        })();
        if keep_work {
            pyos::rmtree(&join(&staging, "BDMV"));
            pyos::rmtree(&join(&staging, "CERTIFICATE"));
        } else {
            pyos::rmtree(&staging);
        }
        let (mut res, (bdmv, size, big)) = r?;
        let mut warnings = vec![];
        for path in big {
            let w = format!(
                "{path} is 4 GiB or more: an SDHC card (FAT32) cannot hold it; use an SDXC card (exFAT) or a shorter title"
            );
            self.warn(&w);
            warnings.push(Json::Str(w));
        }
        if let Some(o) = obj_mut(&mut res) {
            o.retain(|(k, _)| k != "bdmv");
            if let Some((_, Json::Obj(d))) = o.iter_mut().find(|(k, _)| k == "disc") {
                json::set(d, "format", s("avchd"));
                d.retain(|(k, _)| k != "target");
            }
        }
        let mut all = get(&res, "warnings").as_arr().cloned().unwrap_or_default();
        all.extend(warnings);
        set(&mut res, "avchd", Json::Str(bdmv));
        set(&mut res, "root", s(&out_dir));
        set(&mut res, "bytes", int(size));
        set(&mut res, "warnings", Json::Arr(all));
        Ok(res)
    }

    /// build_bluray_iso(project, out_iso, reporter, **kw): one build of an image at a time
    pub fn build_bluray_iso(
        &mut self,
        p: &mut Project,
        out_iso: &str,
        fast: bool,
        keep_work: bool,
        build_dir: Option<&str>,
        cache: bool,
    ) -> Result<Json> {
        crate::writes::output(out_iso, "file", Some(p), &[], &format!("{}.iso", crate::buildqueue::output_name(&p.disc)))?;
        let full = abspath(out_iso);
        let lock = join(&dirname(&full), &format!(".{}.oncemore-lock", crate::pypath::splitext(&basename(&full)).0));
        let mine = image_lock(&lock, self.env.ids().0)?;
        let r = self.build_bluray_iso_inner(p, out_iso, fast, keep_work, build_dir, cache, false);
        if mine {
            let _ = std::fs::remove_file(&lock);
        }
        r
    }

    /// AVCHD for a Blu-ray disc (2.0): its BDMV folder, with a Blu-ray's own
    /// names, in an image to burn
    pub fn build_avchd_iso(&mut self, p: &mut Project, out_iso: &str, fast: bool, keep_work: bool, build_dir: Option<&str>, cache: bool) -> Result<Json> {
        let full = abspath(out_iso);
        let lock = join(&dirname(&full), &format!(".{}.oncemore-lock", crate::pypath::splitext(&basename(&full)).0));
        let mine = image_lock(&lock, self.env.ids().0)?;
        if !p.disc.rom_files.is_empty() {
            self.warn("disc.rom_files are not written beside AVCHD");
        }
        let r = self.build_bluray_iso_inner(p, out_iso, fast, keep_work, build_dir, cache, true);
        if mine {
            let _ = std::fs::remove_file(&lock);
        }
        r
    }

    fn build_bluray_iso_inner(
        &mut self,
        p: &mut Project,
        out_iso: &str,
        fast: bool,
        keep_work: bool,
        build_dir: Option<&str>,
        cache: bool,
        avchd: bool,
    ) -> Result<Json> {
        let out_iso = abspath(out_iso);
        let own_dir = build_dir.is_none();
        let build_dir = abspath(&build_dir.map_or_else(
            || {
                let stem = crate::pypath::splitext(&basename(&out_iso)).0;
                join(&dirname(&out_iso), &format!(".{stem}.oncemore-build"))
            },
            String::from,
        ));
        let disc_dir = join(&build_dir, "disc");
        let work = join(&build_dir, ".work");
        let part = partial_image(&out_iso);
        if own_dir {
            pyos::rmtree(&build_dir);
            if pyos::lexists(&part) {
                let _ = std::fs::remove_file(&part);
            }
        }
        let r = (|| -> Result<(Json, Json)> {
            let result = self.build_bluray(p, &disc_dir, fast, true, Some(&work), cache, Some(&dirname(&out_iso)), avchd)?;
            self.step("iso", format!("Writing {}", basename(&out_iso)), None)?;
            let seen = std::cell::RefCell::new(vec![]);
            let note = |f: f64| seen.borrow_mut().push(f);
            let kw = obj(vec![("udf_label", os_(&p.disc.name))]);
            let label = p.disc.label.clone();
            let info = discimage::write_bluray(self.env.udf(), &disc_dir, &part, &label, &kw, Some(&note));
            for f in seen.into_inner() {
                self.env.report("progress", vec![s("iso"), Json::Float(f)]);
            }
            let info = info?;
            pyos::replace(&part, &out_iso)?;
            Ok((result, info))
        })();
        let r = match r {
            Err(e) if e.kind == "Cancelled" || e.kind == "KeyboardInterrupt" => {
                pyos::rmtree(&build_dir);
                Err(e)
            }
            Err(e) if !keep_work => Err(self.remove_on_failure(&build_dir, e)),
            r => r,
        };
        if pyos::exists(&part) {
            pyos::remove(&part)?;
        }
        let (mut result, info) = r?;
        set(&mut result, "iso", s(&out_iso));
        set(&mut result, "iso_bytes", get(&info, "bytes").clone());
        set(&mut result, "iso_tool", s("builtin"));
        set(&mut result, "iso_udf", get(&info, "udf_revision").clone());
        if let Some(o) = obj_mut(&mut result) {
            o.retain(|(k, _)| k != "work_dir");
        }
        if !keep_work {
            pyos::rmtree(&build_dir);
        }
        let capacity = bd_capacity(&p.disc.bluray_target)?;
        let bytes = get(&info, "bytes").f();
        if bytes > capacity as f64 {
            let target = p.disc.bluray_target.to_str();
            return err(
                "OncemoreError",
                format!("the image is {} GiB, larger than {target}", gib(bytes)),
                vec![
                    ("hint", s(bd_hint(p))),
                    ("code", s("image_too_big")),
                    ("params", obj(vec![("gib", Json::Str(gib(bytes))), ("target", s(&target))])),
                ],
            );
        }
        if keep_work {
            set(&mut result, "build_dir", s(&build_dir));
        }
        Ok(result)
    }
}

fn obj_mut(v: &mut Json) -> Option<&mut Vec<(String, Json)>> {
    match v {
        Json::Obj(o) => Some(o),
        _ => None,
    }
}

fn json_pairs_set<T>(v: &mut Vec<(String, T)>, k: &str, x: T) {
    match v.iter_mut().find(|(a, _)| a == k) {
        Some((_, y)) => *y = x,
        None => v.push((k.to_string(), x)),
    }
}

/// split-disc's inspection (splitdisc.Inspect) through the build's own
/// inspect: build.inspect(project, prepare=False), with capacity
/// float("inf") for the titles' lengths.
pub struct FlowInspect<'b, 'e> {
    pub build: std::cell::RefCell<&'b mut Build<'e>>,
}

impl crate::splitdisc::Inspect for FlowInspect<'_, '_> {
    fn inspect(&self, project: &Project, unlimited: bool) -> Result<(Vec<(String, f64)>, Json)> {
        let mut b = self.build.borrow_mut();
        let mut p = project.clone();
        let (infos, plan) = b.inspect(&mut p, false, false, false, false, if unlimited { Some(f64::INFINITY) } else { None })?;
        Ok((infos.iter().map(|(k, v)| (k.clone(), get(v, "duration").f())).collect(), plan.d))
    }
}
