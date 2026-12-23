//! A finished disc as it is: is all of it there, does it fit a blank disc, and the image that is made of a folder.

use std::cell::RefCell;

use super::{hidden, obj, refuse, s, said, said_error, Disc};
use crate::burn;
use crate::discimage::{self, Udf};
use crate::errors::Result;
use crate::json::Json;
use crate::pypath::{basename, dirname, join, splitext};
use crate::pyos;
use crate::report::Reporter;
use crate::tried::files::{scrambled_pack, scrambled_unit, Kind, SECTOR, UNIT};
use crate::tried::{bdnav, code_of, dvdnav, words_of};

/// What a look at the whole disc found: what must be put right before it is burned, and what is only said.
#[derive(Default)]
pub struct Found {
    pub bad: Vec<Json>,
    pub notes: Vec<Json>,
}

impl Found {
    fn missing(&mut self, what: &str) {
        self.bad.push(said("folder_not_complete", format!("this disc is not complete: {what} is missing"), vec![("what", s(what))]));
    }

    fn short(&mut self, file: &str, lacks: u64) {
        let mb = format!("{:.1}", (lacks as f64 / 1e6).max(0.1));
        self.bad.push(said("folder_file_short", format!("{file} is {mb} MB shorter than the disc says: it was not copied to the end"),
                           vec![("file", s(file)), ("mb", Json::Str(mb.clone()))]));
    }

    /// A file that could not be read: missing, damaged or unreadable stops it; what this reader does not know is said.
    fn failed(&mut self, e: &crate::errors::PyErr) {
        match code_of(e).as_str() {
            "disc_not_known" => self.notes.push(said_error(e)),
            "disc_no_file" => {
                let file = words_of(e);
                self.missing(file.strip_suffix(" is not on the disc").unwrap_or(&file));
            }
            _ => self.bad.push(said_error(e)),
        }
    }
}

/// Whether every file the disc's own tables name is there and as long as they say.
pub fn complete(disc: &Disc) -> Result<Found> {
    let mut f = Found::default();
    match disc.kind {
        Kind::Dvd => dvd(disc, &mut f)?,
        Kind::Bluray => bluray(disc, &mut f)?,
        Kind::Avchd => f.bad.push(said(
            "folder_is_avchd",
            "this is a camera's card (AVCHD), not a Blu-ray disc: import its titles and build a disc",
            vec![],
        )),
    }
    Ok(f)
}

fn dvd(disc: &Disc, f: &mut Found) -> Result<()> {
    let files = &disc.files;
    let mut notes = vec![];
    let manager = match dvdnav::read_manager(files, &mut notes) {
        Ok(m) => m,
        Err(e) => {
            f.failed(&e);
            return Ok(());
        }
    };
    let size = |name: String| files.size(&format!("VIDEO_TS/{name}")).ok();
    // `sectors`: how far the cells of a part reach, by the set's own tables; `room`: the sectors to the next part, which
    // may have an empty place at its end (the spare table then lies in another block of the disc)
    let part = |f: &mut Found, names: Vec<String>, sectors: i64, room: i64| {
        let there: Vec<(String, u64)> = names.iter().map_while(|n| size(n.clone()).map(|x| (n.clone(), x))).collect();
        let have: u64 = there.iter().map(|x| x.1).sum();
        let want = sectors.max(0) as u64 * SECTOR;
        if have < want {
            match there.last() {
                // (the films lie in files of 1 GB: a whole one that ends there means the next is missing)
                Some((_, n)) if there.len() < names.len() && *n >= (1 << 30) - 4096 && *n % SECTOR == 0 =>
                    f.missing(&format!("VIDEO_TS/{}", names[there.len()])),
                Some((name, _)) => f.short(&format!("VIDEO_TS/{name}"), want - have),
                None => f.missing(&format!("VIDEO_TS/{}", names[0])),
            }
        } else if room > 0 && have > room as u64 * SECTOR {
            f.notes.push(said("folder_file_long", format!("{} is longer than the disc says", names[0]), vec![("file", s(&names[0]))]));
        }
    };
    let reach = |menus: &[dvdnav::MenuLanguage]| menus.iter().flat_map(|m| m.chains.iter()).flat_map(|c| c.chain.cells.iter())
        .map(|c| c.last as i64 + 1).max().unwrap_or(0);
    let last_ifo = manager.last_ifo_sector as i64 + 1;
    if manager.menu_vob > 0 {
        part(f, vec!["VIDEO_TS.VOB".into()], reach(&manager.menus), manager.last_sector as i64 + 1 - last_ifo - manager.menu_vob as i64);
    }
    let mut spare = vec!["VIDEO_TS.BUP".to_string()];
    for n in 1..=manager.sets.min(99) as u8 {
        let set = match dvdnav::read_set(files, n, &mut notes) {
            Ok(x) => x,
            Err(e) => {
                f.failed(&e);
                continue;
            }
        };
        // (the set ends with its spare table, as long as the table itself)
        let films_end = set.last_sector as i64 + 1 - (set.last_ifo_sector as i64 + 1);
        let (menu, title) = (set.menu_vob as i64, set.title_vob as i64);
        if menu > 0 {
            part(f, vec![format!("VTS_{n:02}_0.VOB")], reach(&set.menus), if title > menu { title } else { films_end } - menu);
        }
        if title > 0 {
            let last = set.cells.iter().map(|c| c.last as i64 + 1).max().unwrap_or(0);
            part(f, (1..10).map(|k| format!("VTS_{n:02}_{k}.VOB")).collect(), last, films_end - title);
        }
        spare.push(format!("VTS_{n:02}_0.BUP"));
    }
    for w in &notes {
        f.notes.push(said("disc_spare_used", w.clone(), vec![("what", s(w))]));
    }
    if spare.iter().any(|n| size(n.clone()).is_none()) {
        f.notes.push(no_backup());
    }
    Ok(())
}

fn no_backup() -> Json {
    said("disc_no_backup", "the spare copies of the disc's control files are missing; players rarely need them", vec![])
}

fn bluray(disc: &Disc, f: &mut Found) -> Result<()> {
    let (files, folder) = (&disc.files, disc.folder.as_str());
    let bd = match bdnav::read(files, folder) {
        Ok(b) => b,
        Err(e) => {
            f.failed(&e);
            return Ok(());
        }
    };
    let mut used: Vec<String> = vec![];
    for (_, p) in &bd.playlists {
        match p {
            Err(e) => f.failed(e),
            Ok(p) => {
                let subs = p.sub_paths.iter().flat_map(|x| x.items.iter().flat_map(|i| i.clips.iter()));
                for c in p.items.iter().flat_map(|i| i.angles.iter()).chain(subs) {
                    if !used.contains(&c.clip) {
                        used.push(c.clip.clone());
                    }
                }
            }
        }
    }
    if bd.playlists.is_empty() {
        f.missing(&format!("{folder}/PLAYLIST"));
    }
    used.sort();
    for name in &used {
        let stream = bdnav::stream_file(files, folder, name)?;
        if stream.is_none() {
            f.missing(&format!("{folder}/STREAM/{name}.m2ts"));
        }
        match bd.clips.iter().find(|(n, _)| n == name) {
            None => f.missing(&format!("{folder}/CLIPINF/{name}.clpi")),
            Some((_, Err(e))) => f.failed(e),
            Some((_, Ok(c))) => {
                let Some(stream) = stream else { continue };
                let (have, want) = (files.size(&stream)?, c.packets as u64 * 192);
                // (a clip written before 1.6.32 may end inside its last 6144 bytes: as long as the table says it is whole)
                if have < want {
                    f.short(&stream, want - have);
                } else if have > want + UNIT as u64 {
                    f.notes.push(said("folder_file_long", format!("{stream} is longer than the disc says"), vec![("file", s(&stream))]));
                }
            }
        }
    }
    let idle = bd.clips.iter().filter(|(n, _)| !used.contains(n)).count();
    if idle > 0 {
        f.notes.push(said("disc_clips_unused", format!("{idle} of the disc's clips are in no playlist"), vec![("n", Json::Int(idle as i64))]));
    }
    for w in &bd.notes {
        f.notes.push(said("disc_spare_used", w.clone(), vec![("what", s(w))]));
    }
    if files.entry(&format!("{folder}/BACKUP"))?.is_none() {
        f.notes.push(no_backup());
    }
    Ok(())
}

/// What the page and the command line say of a finished disc: {path, name, kind, image, bytes, fits, complete, bad, notes}
pub fn report(disc: &Disc) -> Result<Json> {
    let mut found = complete(disc)?;
    let bytes = disc.bytes()?;
    let kind = disc.kind_name();
    let blanks = burn::blanks(Some(kind), disc.is_4k());
    let blank = blanks.iter().find(|(_, n)| bytes <= *n).copied();
    if let (None, Some((name, n))) = (blank, blanks.last()) {
        found.bad.push(said("folder_too_big", format!("{}: more than a {name} holds ({})", gb(bytes), gb(*n)),
                            vec![("size", Json::Str(gb(bytes))), ("disc", s(name))]));
    }
    Ok(obj(vec![
        ("path", s(&disc.path)),
        ("name", Json::Str(disc.label())),
        ("kind", s(kind)),
        ("image", Json::Bool(disc.is_image())),
        ("bytes", Json::Int(bytes)),
        ("fits", blank.map_or(Json::Null, |(n, _)| s(n))),
        ("complete", Json::Bool(found.bad.is_empty())),
        ("bad", Json::Arr(found.bad)),
        ("notes", Json::Arr(found.notes)),
    ]))
}

pub(crate) fn gb(n: i64) -> String {
    format!("{} GB", crate::py::fixed(n as f64 / 1e9, 1))
}

/// An error for a disc that is not all there, or too big for any blank one: nothing is written or burned.
pub fn refuse_incomplete(disc: &Disc) -> Result<Json> {
    let r = report(disc)?;
    if let Some(b) = r.get("bad").and_then(Json::as_arr).and_then(|b| b.first()) {
        let of = |k: &str| b.get(k).cloned().unwrap_or(Json::Null);
        return crate::errors::oncemore("OncemoreError", of("message").to_str(), vec![("code", of("code")), ("params", of("params"))]);
    }
    Ok(r)
}

// -- the image of a folder ------------------------------------------------------------------------------------------------

/// Every 16 MB of every stream looked at for scrambled packets: a closer look than `open`'s before the disc is copied.
fn look_through(disc: &Disc) -> Result<()> {
    let dvd = disc.kind == Kind::Dvd;
    let folder = if dvd { disc.folder.clone() } else { format!("{}/STREAM", disc.folder) };
    for (path, size) in disc.files.all(&folder)? {
        let up = path.to_uppercase();
        if !(if dvd { up.ends_with(".VOB") } else { up.ends_with(".M2TS") || up.ends_with(".MTS") }) {
            continue;
        }
        let (step, n) = if dvd { (SECTOR as usize, 32) } else { (UNIT, 4) };
        let mut at = 0;
        while at < size {
            crate::tools::check_cancelled()?;
            let d = disc.files.read(&path, at, n * step)?;
            if d.chunks(step).any(|u| if dvd { scrambled_pack(u) } else { scrambled_unit(u) }) {
                return crate::tried::files::protected();
            }
            at += (16 << 20) / step as u64 * step as u64;
        }
    }
    Ok(())
}

/// The files that go into the image of a folder: (path on the disc, where it lies, bytes, changed at). Hidden files stay
/// out; of a folder that is somebody's project, or that the image itself is written into, only the disc's own folders go.
fn goes_along(disc: &Disc, out_dir: &str) -> Result<Vec<(String, String, i64, i64)>> {
    let mut root = crate::pypath::abspath(&disc.path);
    if matches!(basename(&root).to_uppercase().as_str(), "VIDEO_TS" | "BDMV") {
        root = dirname(&root);
    }
    let real = |p: &str| std::fs::canonicalize(p).map(|x| x.to_string_lossy().into_owned()).unwrap_or_else(|_| p.to_string());
    let mixed = real(out_dir) == real(&root) || pyos::exists(&join(&root, "project.oncemore.json"));
    let own = ["VIDEO_TS", "AUDIO_TS", "BDMV", "CERTIFICATE", "ONCEMORE"];
    let mut out = vec![];
    for (path, size) in disc.files.all("")? {
        let top = path.split('/').next().unwrap_or("").to_uppercase();
        if hidden(&path) || (mixed && !own.contains(&top.as_str())) {
            continue;
        }
        let Some(local) = disc.files.local(&path) else { continue };
        let at = std::fs::metadata(&local).ok().and_then(|m| m.modified().ok())
            .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs() as i64);
        // (the names players look for are in capitals; a copy may have them small)
        let named = if own.contains(&top.as_str()) {
            let rest = &path[path.find('/').unwrap_or(path.len())..];
            format!("{top}{}", if disc.kind == Kind::Dvd { rest.to_uppercase() } else { rest.to_string() })
        } else {
            path.clone()
        };
        out.push((named, local.to_string_lossy().into_owned(), size as i64, at));
    }
    out.sort();
    Ok(out)
}

fn note_of(iso: &str) -> String {
    join(&dirname(iso), &format!(".{}.from.json", basename(iso)))
}

/// What an image is made of, to know it again: the folder, its name on the disc, and each file's size and time.
fn made_of(disc: &Disc, label: &str, files: &[(String, String, i64, i64)]) -> Json {
    let list = files.iter().map(|(p, _, n, t)| Json::Arr(vec![s(p), Json::Int(*n), Json::Int(*t)])).collect();
    obj(vec![("folder", Json::Str(crate::pypath::abspath(&disc.path))), ("name", s(label)), ("files", Json::Arr(list))])
}

/// The image made of this folder before, when no file of it has changed since.
fn made_before(out_dir: &str, of: &Json) -> Option<(String, i64)> {
    for n in pyos::listdir(out_dir).ok()? {
        let Some(iso) = n.strip_prefix('.').and_then(|x| x.strip_suffix(".from.json")) else { continue };
        let Some(note) = std::fs::read_to_string(join(out_dir, &n)).ok().and_then(|t| crate::json::parse(&t).ok()) else { continue };
        let iso = join(out_dir, iso);
        let size = pyos::getsize(&iso).unwrap_or(-1);
        if note.get("of") == Some(of) && note.get("bytes") == Some(&Json::Int(size)) {
            return Some((iso, size));
        }
    }
    None
}

/// The image's name for a disc of this name: a name in use gets " 2".
fn free_name(out_dir: &str, label: &str) -> String {
    let stem: String = label.chars().map(|c| if "/\\:*?\"<>|".contains(c) || c.is_control() { '_' } else { c }).collect();
    let stem = stem.trim_matches([' ', '.']).to_string();
    let stem = if stem.is_empty() { "disc".into() } else { stem };
    let mut iso = join(out_dir, &format!("{stem}.iso"));
    let mut n = 2;
    while pyos::lexists(&iso) {
        iso = join(out_dir, &format!("{stem} {n}.iso"));
        n += 1;
    }
    iso
}

/// The image udfkit writes, stopped when the job is cancelled: udfkit only tells how far it is, so the stop is a panic
/// that ends here (`resume_unwind`: nothing is printed), and the half-written file is removed by the caller.
fn stoppable(rep: &RefCell<&mut Reporter>, write: &dyn Fn(&dyn Fn(f64)) -> Result<Json>) -> Result<Json> {
    struct Stop;
    let note = |x: f64| {
        if crate::tools::check_cancelled().is_err() {
            std::panic::resume_unwind(Box::new(Stop));
        }
        let now = crate::tools::current_token().map_or(0.0, |t| t.clock(None));
        rep.borrow_mut().progress(now, &s("iso"), x, &Json::Null, &Json::Null);
    };
    match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| write(&note))) {
        Ok(r) => r,
        Err(p) if p.is::<Stop>() => crate::tools::check_cancelled().map(|()| Json::Null),
        Err(p) => std::panic::resume_unwind(p),
    }
}

/// The image of a finished folder, every file as it is: written to `out`, or in `out_dir` under the disc's name (one made
/// before of the same files is used again). {iso, bytes, kind, name, made}
pub fn make_image(udf: &dyn Udf, disc: &Disc, out_dir: &str, out: Option<&str>, label: Option<&str>, rep: &mut Reporter) -> Result<Json> {
    if disc.is_image() {
        return refuse("disc_is_image", format!("{} is an image already", basename(&disc.path)), vec![("name", Json::Str(basename(&disc.path)))]);
    }
    let r = refuse_incomplete(disc)?;
    for n in r.get("notes").and_then(Json::as_arr).cloned().unwrap_or_default() {
        rep.warn(n.get("message").unwrap_or(&Json::Null));
    }
    let label = label.map(str::trim).filter(|l| !l.is_empty()).map_or_else(|| disc.label(), String::from);
    let kind = disc.kind_name();
    if let Some(o) = out {
        crate::writes::output_of_disc(o, &disc.path, &format!("{label}.iso"))?;
    }
    let files = goes_along(disc, out_dir)?;
    let of = made_of(disc, &label, &files);
    let done = |iso: &str, bytes: i64, made: bool| {
        obj(vec![("iso", s(iso)), ("bytes", Json::Int(bytes)), ("kind", s(kind)), ("name", s(&label)), ("made", Json::Bool(made))])
    };
    if out.is_none() {
        if let Some((iso, bytes)) = made_before(out_dir, &of) {
            rep.info(&Json::Str(format!("{} was made of this folder before and is used again", basename(&iso))));
            return Ok(done(&iso, bytes, false));
        }
    }
    rep.step(&s("look"), &s("Looking through the disc"), &Json::Null);
    look_through(disc)?;
    pyos::makedirs(out_dir, true)?;
    let sum: i64 = files.iter().map(|f| f.2).sum();
    crate::space::check_here(out_dir, sum + sum / 100 + (8 << 20), "the disc image")?;
    let iso = out.map_or_else(|| free_name(out_dir, &label), String::from);
    let (part, staged) = (format!("{iso}.part"), join(out_dir, &format!(".{}.oncemore-disc", basename(&splitext(&iso).0))));
    pyos::rmtree(&staged);
    let made = (|| -> Result<i64> {
        // (the tree of the disc as links to its files: hidden files left out, the names in capitals)
        for (path, local, _, _) in &files {
            let at = join(&staged, path);
            pyos::makedirs(&dirname(&at), true)?;
            pyos::symlink(local, &at)?;
        }
        rep.step(&s("iso"), &Json::Str(format!("Writing {}", basename(&iso))), &Json::Null);
        let short = crate::build::normalize_label(&label);
        let kw = |shift: i64| obj(vec![("shift", Json::Int(shift)), ("udf_label", s(&label))]);
        let shift = if disc.kind == Kind::Dvd {
            pyos::makedirs(&join(&staged, "AUDIO_TS"), true)?;
            crate::buildflow::layer_break_shift_of(udf, &staged, None)?
        } else {
            0
        };
        let rep = RefCell::new(&mut *rep);
        let info = stoppable(&rep, &|note| match disc.kind {
            Kind::Dvd => discimage::write_dvd(udf, &staged, &part, &short, &kw(shift), Some(note)),
            _ => discimage::write_bluray(udf, &staged, &part, &short, &obj(vec![("udf_label", s(&label))]), Some(note)),
        })?;
        let (want, have) = (info.get("bytes").map_or(0.0, Json::f) as i64, pyos::getsize(&part)?);
        if want != have {
            return refuse("image_not_whole", format!("the image has {have} bytes and not the {want} it should have"), vec![]);
        }
        burn::check_bytes(&basename(&iso), have, Some(kind), &|| disc.is_4k(), None)?;
        crate::tools::check_cancelled()?;
        pyos::replace(&part, &iso)?;
        Ok(have)
    })();
    pyos::rmtree(&staged);
    if pyos::lexists(&part) {
        let _ = std::fs::remove_file(&part);
    }
    let bytes = made?;
    if out.is_none() {
        let note = obj(vec![("of", of), ("bytes", Json::Int(bytes))]);
        let _ = pyos::write(&note_of(&iso), crate::settings::dump_indent(&note, 0, false).as_bytes());
    }
    Ok(done(&iso, bytes, true))
}

/// An image that is burned as it is: refused when it is copy-protected (an image of no film at all is not looked into).
pub fn may_burn(iso: &str) -> Result<()> {
    if crate::contract::as_1_6() {
        return Ok(());
    }
    match crate::tried::files::Files::open(iso).and_then(|f| f.refuse_protected()) {
        Err(e) if code_of(&e) == "disc_protected" => Err(e),
        _ => Ok(()),
    }
}

/// Where the command line keeps the image of a folder that is burned: beside the folder, else where the person is.
pub fn beside(disc: &Disc) -> String {
    let mut root = crate::pypath::abspath(&disc.path);
    if matches!(basename(&root).to_uppercase().as_str(), "VIDEO_TS" | "BDMV") {
        root = dirname(&root);
    }
    let up = dirname(&root);
    let probe = join(&up, &format!(".oncemore-{}.tmp", pyos::pid()));
    if pyos::write(&probe, b"").is_ok() {
        let _ = std::fs::remove_file(&probe);
        up
    } else {
        crate::pypath::abspath(".")
    }
}
