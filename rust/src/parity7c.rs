//! The parity driver's functions of step 7c (DECISIONS §415): the four
//! disc libraries' crates (rust/vendor, path dependencies) replaying the
//! calls oncemore makes of the vendored Python libraries, as
//! tests/rust_parity_libs.py replays them in Python. Each prints what the
//! Python replay prints: the call's result or error, and a digest of every
//! file it wrote (outputs go under ROOT/rs/N, the Python ones under
//! ROOT/py/N).
//!
//! Where oncemore wraps a library (oncemore.discimage around udfkit,
//! oncemore.captions around dvdcc), the replay wraps the crate the same
//! way: udfkit's UdfError is an OncemoreError, dvdcc's CaptionError from a
//! load a ProjectError.

use std::fs;
use std::io::Write;

use oncemore_core::errors::Result;
use oncemore_core::json::{self, Json};
use oncemore_core::sha256::Sha256;
use oncemore_core::{author, videots};

use crate::parity4::hex;
use crate::parity6::{obj, Builder};

use vtskit::menu::{Button as VButton, Menu as VMenu, TitleButtons};
use vtskit::py::{Num as VNum, Val};
use vtskit::spu::Overlay;
use vtskit::subtitles::Cue;
use vtskit::titleset::{Audio as VAudio, Part, Subpicture, Title as VTitle};

/// A replay's own result: the value, or the error as the drivers print it
/// ({"raise": class, "message"}).
type X<T> = std::result::Result<T, Json>;

fn raised(kind: &str, message: &str) -> Json {
    // (type(e).__name__; OSError and its kinds are "OSError")
    let kind = kind.rsplit('.').next().unwrap_or(kind);
    let kind = match kind {
        "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "NotADirectoryError" | "FileExistsError" => {
            "OSError"
        }
        k => k,
    };
    obj(vec![("raise", Json::str(kind)), ("message", Json::str(message))])
}

fn caught(r: X<Json>) -> Json {
    match r {
        Ok(v) => obj(vec![("ok", v)]),
        Err(e) => e,
    }
}

fn spec_error<T>(what: &str) -> X<T> {
    Err(raised("SpecError", what))
}

fn vt<T>(r: vtskit::errors::Result<T>) -> X<T> {
    r.map_err(|e| match e {
        vtskit::errors::Error::Vts(m) => raised("VtsError", &m),
        vtskit::errors::Error::Os(m) => raised("OSError", &m),
        vtskit::errors::Error::Uncaught(k, m) => raised(k, &m),
    })
}

fn bd<T>(r: bdmvkit::errors::Result<T>) -> X<T> {
    r.map_err(|e| match e {
        bdmvkit::errors::Error::Bdmv(m) => raised("BdmvError", &m),
        bdmvkit::errors::Error::Os(m) => raised("OSError", &m),
        bdmvkit::errors::Error::Uncaught(k, m) => raised(k, &m),
    })
}

/// udfkit as oncemore.discimage calls it: an UdfError is an OncemoreError
/// with the same message.
fn ud<T>(r: udfkit::error::Result<T>) -> X<T> {
    r.map_err(|e| match e {
        udfkit::Error::Udf(e) => raised("OncemoreError", &e.message),
        udfkit::Error::Uncaught(s) => match s.split_once(": ") {
            Some((k, m)) => raised(k, m),
            None => raised("Exception", &s),
        },
    })
}

/// dvdcc's errors as Python raises them; `load` says a CaptionError is a
/// ProjectError (oncemore.captions.load), else a CaptionError.
fn cc<T>(r: dvdcc::Result<T>, load: bool) -> X<T> {
    r.map_err(|e| match e {
        dvdcc::Error::Caption(m) => raised(if load { "ProjectError" } else { "CaptionError" }, &m),
        dvdcc::Error::Value(m) => raised("ValueError", &m),
        dvdcc::Error::Os { filename, strerror } => {
            // str(OSError): "[Errno n] reason: 'file'"; the number from the reason
            let reason = strerror.unwrap_or_else(|| "None".into());
            let errno = match reason.as_str() {
                "No such file or directory" => Some(2),
                "Permission denied" => Some(13),
                "Is a directory" => Some(21),
                "Not a directory" => Some(20),
                _ => None,
            };
            match (errno, filename) {
                (Some(n), Some(f)) => raised("OSError", &format!("[Errno {n}] {reason}: {}", vtskit::py::repr_str(&f))),
                (_, f) => raised("OSError", &format!("{}: {reason}", f.unwrap_or_else(|| "None".into()))),
            }
        }
        dvdcc::Error::Uncaught { kind, message } => raised(kind, &message),
    })
}

fn os<T>(r: std::io::Result<T>, path: &str) -> X<T> {
    r.map_err(|e| raised("OSError", &format!("{e}: {path}")))
}

// -- the spec -------------------------------------------------------------------------

fn g<'a>(d: &'a Json, k: &str) -> &'a Json {
    d.get(k).unwrap_or(&Json::Null)
}

fn gi(d: &Json, k: &str) -> X<i64> {
    ji(g(d, k))
}

fn ji(v: &Json) -> X<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        Json::Bool(b) => Ok(*b as i64),
        _ => spec_error(&format!("not an int: {}", v.repr())),
    }
}

fn is_null(v: &Json) -> bool {
    matches!(v, Json::Null)
}

fn gb(d: &Json, k: &str) -> bool {
    g(d, k).truthy()
}

fn js(v: &Json) -> X<String> {
    match v {
        Json::Str(s) => Ok(s.clone()),
        _ => spec_error(&format!("not a str: {}", v.repr())),
    }
}

fn gs(d: &Json, k: &str) -> X<String> {
    js(g(d, k))
}

fn opt_s(v: &Json) -> X<Option<String>> {
    match v {
        Json::Null => Ok(None),
        v => js(v).map(Some),
    }
}

fn arr(v: &Json) -> &[Json] {
    v.as_arr().map(|a| a.as_slice()).unwrap_or(&[])
}

fn ints(v: &Json) -> X<Vec<i64>> {
    arr(v).iter().map(ji).collect()
}

fn vnum(v: &Json) -> X<VNum> {
    match v {
        Json::Int(i) => Ok(VNum::Int(*i)),
        Json::Float(f) => Ok(VNum::Float(*f)),
        Json::Bool(b) => Ok(VNum::Int(*b as i64)),
        _ => spec_error(&format!("not a number: {}", v.repr())),
    }
}

fn bnum(v: &Json) -> X<bdmvkit::py::Num> {
    match v {
        Json::Int(i) => Ok(bdmvkit::py::Num::Int(*i)),
        Json::Float(f) => Ok(bdmvkit::py::Num::Float(*f)),
        Json::Bool(b) => Ok(bdmvkit::py::Num::Int(*b as i64)),
        _ => spec_error(&format!("not a number: {}", v.repr())),
    }
}

fn bnum_json(n: bdmvkit::py::Num) -> Json {
    match n {
        bdmvkit::py::Num::Int(i) => Json::Int(i),
        bdmvkit::py::Num::Float(f) => Json::Float(f),
    }
}

fn val(v: &Json) -> Val {
    match v {
        Json::Null => Val::None,
        Json::Bool(b) => Val::Bool(*b),
        Json::Int(i) => Val::Int(*i),
        Json::Float(f) => Val::Float(*f),
        Json::Str(s) => Val::Str(s.clone()),
        Json::Arr(a) => Val::List(a.iter().map(val).collect()),
        other => Val::Str(other.to_str()),
    }
}

fn vals(v: &Json) -> Vec<Val> {
    match val(v) {
        Val::List(l) => l,
        other => vec![other],
    }
}

/// bytes of a spec: hex, or {"blob": sha256} under ROOT/blobs
fn unblob(root: &str, v: &Json) -> X<Vec<u8>> {
    match v {
        Json::Obj(_) => os(fs::read(format!("{root}/blobs/{}", gs(v, "blob")?)), "blob"),
        Json::Str(s) => Ok(crate::parity4::unhex(s)),
        _ => spec_error("not bytes"),
    }
}

fn blobs(root: &str, v: &Json) -> X<Vec<Vec<u8>>> {
    arr(v).iter().map(|b| unblob(root, b)).collect()
}

fn inpath(root: &str, rel: &str) -> String {
    format!("{root}/{rel}")
}

fn opt_path(root: &str, v: &Json) -> X<Option<String>> {
    Ok(opt_s(v)?.map(|r| inpath(root, &r)))
}

// -- files -------------------------------------------------------------------------

fn digest(b: &[u8]) -> Json {
    let mut h = Sha256::new();
    h.update(b);
    Json::Arr(vec![Json::Int(b.len() as i64), Json::Str(h.hex())])
}

fn file_digest(path: &str) -> Json {
    match oncemore_core::sha256::file_size_hex(path) {
        Ok((n, hex)) => Json::Arr(vec![Json::Int(n as i64), Json::Str(hex)]),
        Err(_) => Json::Null,
    }
}

fn exists(path: &str) -> bool {
    std::path::Path::new(path).exists()
}

/// tree_digests: {relative path: [size, sha256]} in os.walk's order (a
/// folder's files sorted, then its folders sorted)
fn tree_digests(folder: &str) -> Json {
    fn walk(dir: &str, rel: &str, out: &mut Vec<(String, Json)>) {
        let Ok(entries) = fs::read_dir(dir) else { return };
        let (mut files, mut dirs) = (vec![], vec![]);
        for e in entries.flatten() {
            let name = e.file_name().to_string_lossy().into_owned();
            let is_dir = e.file_type().map(|t| t.is_dir()).unwrap_or(false);
            if is_dir {
                dirs.push(name);
            } else {
                files.push(name);
            }
        }
        files.sort();
        dirs.sort();
        let key = |n: &str| if rel.is_empty() { n.to_string() } else { format!("{rel}/{n}") };
        for n in &files {
            out.push((key(n), file_digest(&format!("{dir}/{n}"))));
        }
        for n in &dirs {
            walk(&format!("{dir}/{n}"), &key(n), out);
        }
    }
    let mut out = vec![];
    walk(folder, "", &mut out);
    Json::Obj(out)
}

/// _out: ROOT/rs/N, empty
fn out_dir(root: &str, n: i64) -> X<String> {
    let out = format!("{root}/rs/{n}");
    let _ = fs::remove_dir_all(&out);
    os(fs::create_dir_all(&out), &out)?;
    Ok(out)
}

fn basename(p: &str) -> &str {
    p.rsplit('/').next().unwrap_or(p)
}

fn hexes<T: AsRef<[u8]>>(cs: &[T]) -> Json {
    Json::Arr(cs.iter().map(|c| Json::Str(hex(c.as_ref()))).collect())
}

// -- vtskit -------------------------------------------------------------------------

fn overlay(root: &str, d: &Json) -> X<Option<Overlay>> {
    if is_null(d) {
        return Ok(None);
    }
    vt(Overlay::new(gi(d, "width")?, gi(d, "height")?, unblob(root, g(d, "pixels"))?)).map(Some)
}

fn cue(root: &str, d: &Json) -> X<Cue> {
    let Some(picture) = overlay(root, g(d, "picture"))? else { return spec_error("a cue without a picture") };
    let mut c = Cue::new(vnum(g(d, "start"))?, vnum(g(d, "end"))?, picture, gi(d, "x")?, gi(d, "y")?);
    c.colours = ints(g(d, "colours"))?;
    c.contrasts = ints(g(d, "contrasts"))?;
    c.forced = gb(d, "forced");
    Ok(c)
}

fn vbutton(root: &str, d: &Json) -> X<VButton> {
    let r = ints(g(d, "rect"))?;
    if r.len() != 4 {
        return spec_error("a rect of 4");
    }
    Ok(VButton {
        rect: (r[0], r[1], r[2], r[3]),
        command: unblob(root, g(d, "command"))?,
        up: gi(d, "up")?,
        down: gi(d, "down")?,
        left: gi(d, "left")?,
        right: gi(d, "right")?,
        auto: gb(d, "auto"),
    })
}

fn vbuttons(root: &str, v: &Json) -> X<Vec<VButton>> {
    arr(v).iter().map(|b| vbutton(root, b)).collect()
}

fn opt_vals(v: &Json) -> Option<Vec<Val>> {
    if is_null(v) { None } else { Some(vals(v)) }
}

fn menu(root: &str, d: &Json) -> X<VMenu> {
    Ok(VMenu {
        stream: opt_path(root, g(d, "stream"))?,
        buttons: vbuttons(root, g(d, "buttons"))?,
        overlay: overlay(root, g(d, "overlay"))?,
        highlight: vals(g(d, "highlight")),
        select: vals(g(d, "select")),
        normal: opt_vals(g(d, "normal")),
        cells: arr(g(d, "cells")).iter().map(vnum).collect::<X<_>>()?,
        pre: blobs(root, g(d, "pre"))?,
        post: blobs(root, g(d, "post"))?,
        entry: opt_s(g(d, "entry"))?,
        first_button: gi(d, "first_button")?,
        button_offset: gi(d, "button_offset")?,
        uops: gi(d, "uops")?,
        still: val(g(d, "still")),
        up: val(g(d, "up")),
        letterbox_buttons: val(g(d, "letterbox_buttons")),
        emphasis: vec![],
    })
}

fn menus(root: &str, v: &Json) -> X<Vec<VMenu>> {
    arr(v).iter().map(|m| menu(root, m)).collect()
}

fn title_buttons(root: &str, d: &Json) -> X<TitleButtons> {
    Ok(TitleButtons {
        start: vnum(g(d, "start"))?,
        end: if is_null(g(d, "end")) { None } else { Some(vnum(g(d, "end"))?) },
        buttons: vbuttons(root, g(d, "buttons"))?,
        highlight: vals(g(d, "highlight")),
        select: vals(g(d, "select")),
        normal: opt_vals(g(d, "normal")),
        overlay: overlay(root, g(d, "overlay"))?,
        first_button: gi(d, "first_button")?,
        button_offset: gi(d, "button_offset")?,
    })
}

fn part(root: &str, d: &Json) -> X<Part> {
    Ok(match d {
        Json::Null => Part::Nothing,
        Json::Str(s) => Part::Stream(inpath(root, s)),
        d => Part::Angles {
            streams: arr(g(d, "angles")).iter().map(|s| js(s).map(|s| inpath(root, &s))).collect::<X<_>>()?,
            seamless: gb(d, "seamless"),
            ilvu_vobus: if is_null(g(d, "ilvu_vobus")) { None } else { Some(gi(d, "ilvu_vobus")?) },
        },
    })
}

fn title(root: &str, d: &Json) -> X<VTitle> {
    let triple = |c: &Json| -> X<(i64, i64, i64)> {
        let v = ints(c)?;
        if v.len() != 3 {
            return spec_error("a colour of 3");
        }
        Ok((v[0], v[1], v[2]))
    };
    Ok(VTitle {
        stream: opt_path(root, g(d, "stream"))?,
        chapters: arr(g(d, "chapters")).iter().map(vnum).collect::<X<_>>()?,
        audio: arr(g(d, "audio"))
            .iter()
            .map(|a| Ok(VAudio { lang: opt_s(g(a, "lang"))?, channels: gi(a, "channels")? }))
            .collect::<X<_>>()?,
        subpictures: arr(g(d, "subpictures"))
            .iter()
            .map(|x| Ok(Subpicture { lang: opt_s(g(x, "lang"))?, content: opt_s(g(x, "content"))? }))
            .collect::<X<_>>()?,
        palette: arr(g(d, "palette")).iter().map(triple).collect::<X<_>>()?,
        pre: blobs(root, g(d, "pre"))?,
        post: blobs(root, g(d, "post"))?,
        cell_commands: arr(g(d, "cell_commands"))
            .iter()
            .map(|kc| Ok((ji(&arr(kc)[0])?, unblob(root, &arr(kc)[1])?)))
            .collect::<X<_>>()?,
        stills: arr(g(d, "stills"))
            .iter()
            .map(|kv| {
                let v = &arr(kv)[1];
                Ok((ji(&arr(kv)[0])?, if is_null(v) { None } else { Some(vnum(v)?) }))
            })
            .collect::<X<_>>()?,
        uops: gi(d, "uops")?,
        parts: arr(g(d, "parts")).iter().map(|p| part(root, p)).collect::<X<_>>()?,
        next_pgc: gi(d, "next_pgc")?,
        prev_pgc: gi(d, "prev_pgc")?,
        up_pgc: gi(d, "up_pgc")?,
        buttons: arr(g(d, "buttons")).iter().map(|b| title_buttons(root, b)).collect::<X<_>>()?,
    })
}

fn replay_videots(root: &str, n: i64, spec: &Json) -> X<Json> {
    let out = out_dir(root, n)?;
    let folder = format!("{out}/VIDEO_TS");
    os(fs::create_dir_all(&folder), &folder)?;
    let (mut done, mut results) = (vec![], vec![]);
    let sets = arr(g(spec, "titlesets"));
    for t in sets {
        let r = (|| {
            let titles = arr(g(t, "titles")).iter().map(|x| title(root, x)).collect::<X<Vec<_>>>()?;
            let ms = menus(root, g(t, "menus"))?;
            let c = arr(g(t, "captions"));
            let captions = (c.first().is_some_and(Json::truthy), c.get(1).is_some_and(Json::truthy));
            vt(vtskit::titleset::write(&folder, gi(t, "vts")?, &titles, &ms, &opt_s(g(t, "language"))?,
                                       gb(t, "pan_scan"), gb(t, "letterbox"), captions))
        })();
        match r {
            Ok(ts) => {
                done.push(obj(vec![(
                    "ok",
                    Json::Arr(vec![
                        Json::Int(ts.vts),
                        Json::Int(ts.ifo_sectors),
                        Json::Int(ts.vob_sectors),
                        Json::Int(ts.menu_sectors),
                        Json::Int(ts.menus as i64),
                        Json::Arr(ts.files.iter().map(|f| Json::str(f)).collect()),
                    ]),
                )]));
                results.push(ts);
            }
            Err(e) => {
                done.push(e);
                break;
            }
        }
    }
    let v = g(spec, "vmg");
    let vmg_out = if !is_null(v) && results.len() == sets.len() {
        caught((|| {
            let ms = menus(root, g(v, "menus"))?;
            let fp = if is_null(g(v, "first_play")) { None } else { Some(blobs(root, g(v, "first_play"))?) };
            let pal = match g(v, "pal") {
                Json::Null => None,
                p => Some(p.truthy()),
            };
            vt(vtskit::vmg::write(&folder, &results, &ms, fp, &opt_s(g(v, "language"))?, &gs(v, "provider")?, pal,
                                  gb(v, "pan_scan"), gb(v, "letterbox")))
            .map(Json::Int)
        })())
    } else {
        Json::Null
    };
    Ok(obj(vec![("titlesets", Json::Arr(done)), ("vmg", vmg_out), ("files", tree_digests(&folder))]))
}

fn replay_mux(root: &str, n: i64, spec: &Json) -> X<Json> {
    let out = format!("{}/out.mpg", out_dir(root, n)?);
    let streams = arr(g(spec, "streams"))
        .iter()
        .map(|kc| Ok((ji(&arr(kc)[0])?, arr(&arr(kc)[1]).iter().map(|c| cue(root, c)).collect::<X<Vec<_>>>()?)))
        .collect::<X<Vec<_>>>()?;
    let r = (|| {
        let data = vt(vtskit::mapped::read(&inpath(root, &gs(spec, "stream")?)))?;
        let f = os(fs::File::create(&out), &out)?;
        let mut w = std::io::BufWriter::new(f);
        vt(vtskit::subtitles::mux(&data, &streams, vnum(g(spec, "lead"))?, &mut vtskit::subtitles::Out::File(&mut w, &out)))?;
        os(w.flush(), &out)?;
        Ok(Json::Null)
    })();
    Ok(obj(vec![("result", caught(r)), ("file", file_digest(&out))]))
}

fn replay_unit(root: &str, spec: &Json) -> X<Json> {
    Ok(caught((|| Ok(digest(&vt(vtskit::subtitles::unit(&cue(root, spec)?))?)))()))
}

fn replay_scan(root: &str, spec: &Json) -> X<Json> {
    Ok(caught((|| {
        let data = vt(vtskit::mapped::read(&inpath(root, &js(spec)?)))?;
        let st = vt(vtskit::ps::scan(&data))?;
        Ok(Json::Arr(vec![Json::Int(st.pictures.len() as i64), Json::Int(st.sectors as i64)]))
    })()))
}

fn lang_menus(count: &Json, entries: &Json) -> X<vtskit::lang::Menus> {
    Ok(vtskit::lang::Menus {
        count: ji(count)?,
        entries: arr(entries).iter().map(|e| Ok((js(&arr(e)[0])?, ji(&arr(e)[1])?))).collect::<X<_>>()?,
    })
}

/// One call of a lang.Disc: ["compile", text, domain, vts], ["menu",
/// buttons, post, domain, vts], ["vmgm_pads"] or ["vts_pad", vts].
fn lang_call(d: &mut vtskit::lang::Disc, call: &Json) -> X<Json> {
    let c = arr(call);
    let a = |k: usize| c.get(k).unwrap_or(&Json::Null);
    Ok(match js(a(0))?.as_str() {
        "compile" => caught(vt(d.compile(&js(a(1))?, &js(a(2))?, ji(a(3))?)).map(|r| hexes(&r))),
        "menu" => {
            let buttons = arr(a(1)).iter().map(js).collect::<X<Vec<_>>>()?;
            caught(vt(d.menu(&buttons, &js(a(2))?, &js(a(3))?, ji(a(4))?))
                .map(|(b, p)| Json::Arr(vec![hexes(&b), hexes(&p)])))
        }
        "vmgm_pads" => caught(vt(d.vmgm_pads()).map(|r| Json::Arr(r.iter().map(|p| hexes(p)).collect()))),
        "vts_pad" => caught(vt(d.vts_pad(ji(a(1))?)).map(|r| r.map_or(Json::Null, |p| hexes(&p)))),
        w => return spec_error(w),
    })
}

fn replay_lang(spec: &Json) -> X<Json> {
    let titles = arr(g(spec, "titles"))
        .iter()
        .map(|t| Ok(((ji(&arr(t)[0])?, ji(&arr(t)[1])?), ji(&arr(t)[2])?)))
        .collect::<X<Vec<_>>>()?;
    let vm = arr(g(spec, "vmgm"));
    let vmgm = lang_menus(&vm[0], &vm[1])?;
    let sets = arr(g(spec, "sets"))
        .iter()
        .map(|s| Ok((ji(&arr(s)[0])?, lang_menus(&arr(s)[1], &arr(s)[2])?)))
        .collect::<X<Vec<_>>>()?;
    let mut d = vtskit::lang::Disc::new(&titles, Some(vmgm), sets);
    Ok(Json::Arr(arr(g(spec, "calls")).iter().map(|c| lang_call(&mut d, c)).collect::<X<_>>()?))
}

// -- udfkit, as oncemore.discimage calls it -----------------------------------------------

fn image_result(r: Json, iso: &str) -> Json {
    let path = json::dumps(&Json::str(iso));
    let path = &path[1..path.len() - 1];
    json::parse(&json::dumps(&r).replace(path, "{image}")).unwrap_or(r)
}

fn pystr(p: &udfkit::PyStr) -> Json {
    Json::Str(p.to_string_lossy())
}

fn extents(e: &[(udfkit::PyStr, u64, u64)]) -> Json {
    Json::Obj(
        e.iter()
            .map(|(p, a, b)| (p.to_string_lossy(), Json::Arr(vec![Json::Int(*a as i64), Json::Int(*b as i64)])))
            .collect(),
    )
}

fn replay_udf(root: &str, n: i64, spec: &Json) -> X<Json> {
    let out = out_dir(root, n)?;
    let kind = gs(spec, "kind")?;
    let src = match g(spec, "src") {
        Json::Str(s) => inpath(root, s),
        _ => String::new(),
    };
    if kind == "plan" {
        let r = ud(udfkit::dvd::plan_image(src.as_bytes(), true))
            .map(|(a, b)| obj(vec![("video_ts", Json::Int(a as i64)), ("total", Json::Int(b as i64))]));
        return Ok(obj(vec![("result", caught(r))]));
    }
    if kind == "names" {
        let r = ud(udfkit::info::volume_names(inpath(root, &gs(spec, "image")?).as_bytes())).map(|n| {
            let o = |s: &Option<String>| s.as_deref().map_or(Json::Null, Json::str);
            obj(vec![("iso9660", o(&n.iso9660)), ("udf_volume", o(&n.udf_volume)), ("udf_logical", o(&n.udf_logical))])
        });
        return Ok(obj(vec![("result", caught(r))]));
    }
    // (the absolute path, as os.path.abspath gives it)
    let out = match std::path::Path::new(&out).is_absolute() {
        true => out,
        false => format!("{}/{out}", std::env::current_dir().map(|d| d.to_string_lossy().into_owned()).unwrap_or_default()),
    };
    let iso = format!("{out}/image.iso");
    let mut progress: Vec<f64> = vec![];
    let date = match g(spec, "date") {
        Json::Str(s) => match udfkit::Date::parse(s) {
            Some(d) => Some(d),
            None => return spec_error("a date"),
        },
        _ => None,
    };
    let udf_label = opt_s(g(spec, "udf_label"))?.map(|s| udfkit::PyStr::from(s.as_str()));
    let label = udfkit::PyStr::from(gs(spec, "label")?.as_str());
    let want_progress = gb(spec, "progress");
    let r = {
        let mut on = |x: f64| progress.push(x);
        let on_progress: Option<&mut dyn FnMut(f64)> = if want_progress { Some(&mut on) } else { None };
        if kind == "dvd" {
            let shift = gi(spec, "shift")?;
            let opts = udfkit::dvd::Options { date, on_progress, shift: shift as u64, udf_label, ecc: gb(spec, "ecc") };
            ud(udfkit::dvd::write_image(src.as_bytes(), iso.as_bytes(), &label, opts)).map(|s| {
                obj(vec![
                    ("path", pystr(&s.path)),
                    ("sectors", Json::Int(s.sectors as i64)),
                    ("bytes", Json::Int(s.bytes as i64)),
                    ("files", Json::Int(s.files as i64)),
                    ("directories", Json::Int(s.directories as i64)),
                    ("label", Json::Str(s.label.clone())),
                    ("udf_volume", pystr(&s.udf_volume)),
                    ("udf_logical", pystr(&s.udf_logical)),
                    ("ifo_layout", Json::Bool(s.ifo_layout)),
                    ("partition_start", Json::Int(s.partition_start as i64)),
                    ("data_start", Json::Int(s.data_start as i64)),
                    ("extents", extents(&s.extents)),
                    (
                        "iso_names",
                        Json::Obj(s.iso_names.iter().map(|(p, n)| (p.to_string_lossy(), Json::str(n))).collect()),
                    ),
                ])
            })
        } else {
            let opts = udfkit::bluray::Options { date, on_progress, udf_label };
            ud(udfkit::bluray::write_image(src.as_bytes(), iso.as_bytes(), &label, opts)).map(|s| {
                obj(vec![
                    ("path", pystr(&s.path)),
                    ("sectors", Json::Int(s.sectors as i64)),
                    ("bytes", Json::Int(s.bytes as i64)),
                    ("files", Json::Int(s.files as i64)),
                    ("directories", Json::Int(s.directories as i64)),
                    ("label", Json::Str(s.label.clone())),
                    ("udf_revision", Json::str(s.udf_revision)),
                    ("extents", extents(&s.extents)),
                ])
            })
        }
    };
    let r = r.map(|v| image_result(v, &iso));
    Ok(obj(vec![
        ("result", caught(r)),
        (
            "progress",
            Json::Arr(vec![Json::Int(progress.len() as i64), progress.last().map_or(Json::Null, |x| Json::Float(*x))]),
        ),
        ("file", if exists(&iso) { file_digest(&iso) } else { Json::Null }),
    ]))
}

// -- bdmvkit -------------------------------------------------------------------------

fn ig_button(root: &str, d: &Json) -> X<bdmvkit::igs::Button> {
    let opt = |k: &str| -> X<Option<Vec<u8>>> {
        if is_null(g(d, k)) { Ok(None) } else { unblob(root, g(d, k)).map(Some) }
    };
    Ok(bdmvkit::igs::Button {
        id: gs(d, "id")?,
        x: gi(d, "x")?,
        y: gi(d, "y")?,
        w: gi(d, "w")?,
        h: gi(d, "h")?,
        selected: unblob(root, g(d, "selected"))?,
        activated: opt("activated")?,
        normal: opt("normal")?,
        commands: blobs(root, g(d, "commands"))?,
        nav: arr(g(d, "nav")).iter().map(|kv| Ok((js(&arr(kv)[0])?, js(&arr(kv)[1])?))).collect::<X<_>>()?,
        auto: gb(d, "auto"),
    })
}

fn size(v: &Json) -> X<(i64, i64)> {
    let s = ints(v)?;
    if s.len() != 2 {
        return spec_error("a size");
    }
    Ok((s[0], s[1]))
}

fn replay_ig(root: &str, spec: &Json) -> X<Json> {
    Ok(caught((|| {
        let buttons = arr(g(spec, "buttons")).iter().map(|b| ig_button(root, b)).collect::<X<Vec<_>>>()?;
        let default = opt_s(g(spec, "default"))?;
        let o = bdmvkit::igs::Options {
            frame_rate: gi(spec, "frame_rate")?,
            default: default.as_deref(),
            popup: gb(spec, "popup"),
            button_offset: gi(spec, "button_offset")?,
            follow_selection: gb(spec, "follow_selection"),
            size: size(g(spec, "size"))?,
        };
        Ok(digest(&bd(bdmvkit::igs::ig_stream(&buttons, &o))?))
    })()))
}

fn replay_patch(root: &str, n: i64, spec: &Json) -> X<Json> {
    let path = gs(spec, "path")?;
    let out = format!("{}/{}", out_dir(root, n)?, basename(&path));
    os(fs::copy(inpath(root, &path), &out), &out)?;
    let r = bd(bdmvkit::m2ts::set_stream_types(
        &out,
        &[(gi(spec, "pid")?, bdmvkit::formats::CODING_IG)],
        gi(spec, "pmt_pid")?,
        1 << 22,
    ))
    .map(|_| Json::Null);
    Ok(obj(vec![("result", caught(r)), ("file", file_digest(&out))]))
}

fn pic_out(p: &Option<bdmvkit::pgs::Pic>) -> Json {
    match p {
        None => Json::Null,
        Some(p) => Json::Arr(vec![digest(&p.idx), Json::Int(p.w), Json::Int(p.h), Json::Int(p.x), Json::Int(p.y)]),
    }
}

fn entries_json(es: &[bdmvkit::pgs::Entry]) -> Json {
    Json::Arr(es.iter().map(|e| Json::Arr(e.iter().map(|v| Json::Int(*v)).collect())).collect())
}

fn replay_pgs(root: &str, n: i64, spec: &Json) -> X<Json> {
    let what = gs(spec, "what")?;
    match what.as_str() {
        "timeline" => {
            let cues = arr(g(spec, "cues"))
                .iter()
                .map(|c| Ok((bnum(&arr(c)[0])?, bnum(&arr(c)[1])?)))
                .collect::<X<Vec<_>>>()?;
            let r = bdmvkit::pgs::timeline(&cues);
            Ok(caught(Ok(Json::Arr(
                r.into_iter()
                    .map(|x| x.map_or(Json::Null, |(a, b)| Json::Arr(vec![bnum_json(a), bnum_json(b)])))
                    .collect(),
            ))))
        }
        "indexed" => Ok(caught((|| {
            let rgba = unblob(root, g(spec, "rgba"))?;
            Ok(pic_out(&bd(bdmvkit::pgs::indexed(&rgba, gi(spec, "W")?))?))
        })())),
        "palette" => Ok(caught(
            bd(bdmvkit::pgs::palette(&gs(spec, "fill")?, &gs(spec, "outline")?)).map(|e| entries_json(&e)),
        )),
        "picture_palette" => {
            let colours = arr(g(spec, "colours")).iter().map(ints).collect::<X<Vec<_>>>()?;
            Ok(caught(bd(bdmvkit::pgs::picture_palette(&colours)).map(|e| entries_json(&e))))
        }
        _ => {
            let out = format!("{}/{}", out_dir(root, n)?, gs(spec, "name")?);
            let r = (|| {
                let mut pictures = vec![];
                for p in arr(g(spec, "pictures")) {
                    let p = arr(p);
                    let pic = match &p[2] {
                        Json::Null => None,
                        q => {
                            let q = arr(q);
                            Some(bdmvkit::pgs::Pic {
                                idx: unblob(root, &q[0])?,
                                w: ji(&q[1])?,
                                h: ji(&q[2])?,
                                x: ji(&q[3])?,
                                y: ji(&q[4])?,
                            })
                        }
                    };
                    let entries = arr(&p[3])
                        .iter()
                        .map(|e| {
                            let v = ints(e)?;
                            v.try_into().or_else(|_| spec_error("an entry of 5"))
                        })
                        .collect::<X<Vec<bdmvkit::pgs::Entry>>>()?;
                    pictures.push((bnum(&p[0])?, bnum(&p[1])?, pic, entries));
                }
                let data = bd(bdmvkit::pgs::sup(&pictures, size(g(spec, "size"))?, gb(spec, "forced")))?;
                os(fs::write(&out, data), &out)?;
                Ok(Json::str(basename(&out)))
            })();
            Ok(obj(vec![("result", caught(r)), ("file", if exists(&out) { file_digest(&out) } else { Json::Null })]))
        }
    }
}

fn replay_m2ts(root: &str, spec: &Json) -> X<Json> {
    Ok(caught((|| {
        let s = bd(bdmvkit::m2ts::scan_m2ts(&inpath(root, &gs(spec, "path")?), gi(spec, "video_pid")?))?;
        Ok(Json::Arr(vec![
            Json::Int(s.packets),
            Json::Int(s.first_pts),
            Json::Int(s.end_pts),
            Json::Int(s.pcr_pid),
            Json::Arr(s.entries.iter().map(|(a, b, c)| Json::Arr(vec![Json::Int(*a), Json::Int(*b), Json::Int(*c)])).collect()),
        ]))
    })()))
}

fn fps(v: &Json) -> X<bdmvkit::formats::Fps> {
    let a = arr(v);
    if a.len() != 2 {
        return spec_error("a frame rate");
    }
    Ok((bnum(&a[0])?, bnum(&a[1])?))
}

fn opt_i(v: &Json) -> X<Option<i64>> {
    if is_null(v) { Ok(None) } else { ji(v).map(Some) }
}

fn strings(v: &Json) -> X<Vec<String>> {
    arr(v).iter().map(js).collect()
}

/// dec_program: the Program of a spec; `clip` maps a spec's clip path.
fn program(d: &Json, clip: &dyn Fn(&Json) -> X<String>) -> X<bdmvkit::program::Program> {
    use bdmvkit::program::*;
    let buttons = |bs: &Json| -> X<Vec<Button>> {
        arr(bs)
            .iter()
            .map(|b| {
                Ok(Button {
                    id: gs(b, "id")?,
                    action: opt_s(g(b, "action"))?,
                    audio: opt_i(g(b, "audio"))?,
                    subtitle: opt_i(g(b, "subtitle"))?,
                    transition: opt_s(g(b, "transition"))?,
                    override_: opt_s(g(b, "override"))?,
                })
            })
            .collect()
    };
    let sounds = |v: &Json| -> X<Vec<Audio>> {
        arr(v)
            .iter()
            .map(|a| {
                let a = arr(a);
                Ok(Audio { coding: ji(&a[0])?, channels: ji(&a[1])?, lang: js(&a[2])?, default: a[3].truthy(), rate: ji(&a[4])? })
            })
            .collect()
    };
    let titles = arr(g(d, "titles"))
        .iter()
        .map(|t| {
            Ok(Title {
                id: gs(t, "id")?,
                clip: clip(g(t, "clip"))?,
                fps: fps(g(t, "fps"))?,
                chapters: arr(g(t, "chapters")).iter().map(bnum).collect::<X<_>>()?,
                audio: sounds(g(t, "audio"))?,
                subtitles: arr(g(t, "subtitles"))
                    .iter()
                    .map(|x| {
                        let x = arr(x);
                        Ok(Subtitle { lang: js(&x[0])?, default: x[1].truthy(), forced: x[2].truthy() })
                    })
                    .collect::<X<_>>()?,
                end: opt_s(g(t, "end"))?,
                prohibit: strings(g(t, "prohibit"))?,
                popup: gb(t, "popup"),
                popup_buttons: buttons(g(t, "popup_buttons"))?,
                hold: gb(t, "hold"),
                angles: arr(g(t, "angles")).iter().map(clip).collect::<X<_>>()?,
                tail: if g(t, "tail").truthy() { Some(clip(g(t, "tail"))?) } else { None },
                tail_audio: match g(t, "tail_audio") {
                    Json::Null => None,
                    v => Some(sounds(v)?),
                },
                video: None,
                ts_rate: None,
                dynamic_range: "sdr".into(),
                color_space: None,
                ready: vec![],
            })
        })
        .collect::<X<_>>()?;
    let playlists = arr(g(d, "playlists"))
        .iter()
        .map(|x| {
            Ok(Playlist {
                id: gs(x, "id")?,
                items: arr(g(x, "items"))
                    .iter()
                    .map(|i| {
                        let i = arr(i);
                        Ok(PlaylistItem { title: js(&i[0])?, first: ji(&i[1])?, last: opt_i(&i[2])? })
                    })
                    .collect::<X<_>>()?,
                order: gs(x, "order")?,
                end: opt_s(g(x, "end"))?,
            })
        })
        .collect::<X<_>>()?;
    let menus = arr(g(d, "menus"))
        .iter()
        .map(|m| {
            Ok(Menu {
                id: gs(m, "id")?,
                clip: clip(g(m, "clip"))?,
                buttons: buttons(g(m, "buttons"))?,
                fps: if is_null(g(m, "fps")) { None } else { Some(fps(g(m, "fps"))?) },
                default: opt_s(g(m, "default"))?,
                still: gb(m, "still"),
                still_time: opt_i(g(m, "still_time"))?,
                loop_point: if is_null(g(m, "loop_point")) { None } else { Some(bnum(g(m, "loop_point"))?) },
                loop_: opt_i(g(m, "loop"))?,
                end: opt_s(g(m, "end"))?,
                music: gb(m, "music"),
                prohibit: strings(g(m, "prohibit"))?,
                dynamic_range: "sdr".into(),
            })
        })
        .collect::<X<_>>()?;
    Ok(Program {
        titles,
        playlists,
        menus,
        first_play: opt_s(g(d, "first_play"))?,
        title_key: opt_s(g(d, "title_key"))?,
        fps: if is_null(g(d, "fps")) { None } else { Some(fps(g(d, "fps"))?) },
        video: gs(d, "video")?,
        transitions: arr(g(d, "transitions"))
            .iter()
            .map(|kv| Ok((js(&arr(kv)[0])?, clip(&arr(kv)[1])?)))
            .collect::<X<_>>()?,
    })
}

/// program_clips: every clip path a Program spec names, in order, once each
fn program_clips(d: &Json) -> Vec<String> {
    let mut out: Vec<String> = vec![];
    let mut add = |v: &Json| {
        if let Json::Str(s) = v {
            if !s.is_empty() && !out.contains(s) {
                out.push(s.clone());
            }
        }
    };
    for t in arr(g(d, "titles")) {
        add(g(t, "clip"));
        arr(g(t, "angles")).iter().for_each(&mut add);
        add(g(t, "tail"));
    }
    arr(g(d, "menus")).iter().for_each(|m| add(g(m, "clip")));
    arr(g(d, "transitions")).iter().for_each(|kv| add(&arr(kv)[1]));
    out
}

fn replay_program(root: &str, n: i64, spec: &Json) -> X<Json> {
    let out = out_dir(root, n)?;
    let d = g(spec, "program");
    let mut clips: Vec<(String, String)> = vec![];
    for (k, rel) in program_clips(d).into_iter().enumerate() {
        let dir = format!("{out}/clips/{k}");
        os(fs::create_dir_all(&dir), &dir)?;
        let dst = format!("{dir}/{}", basename(&rel));
        os(fs::copy(inpath(root, &rel), &dst), &dst)?;
        clips.push((rel, dst));
    }
    let disc = format!("{out}/disc");
    let clip = |v: &Json| -> X<String> {
        match v {
            Json::Str(s) => Ok(clips.iter().find(|(r, _)| r == s).map(|(_, d)| d.clone()).unwrap_or_else(|| inpath(root, s))),
            _ => Ok(String::new()),
        }
    };
    let r = (|| {
        let p = program(d, &clip)?;
        let w = bd(bdmvkit::nav::write_program(&p, &disc, gb(spec, "move")))?;
        Ok(obj(vec![
            ("titles", Json::Int(w.titles as i64)),
            ("playlists", Json::Arr(w.playlists.iter().map(|s| Json::str(s)).collect())),
            ("chapters", Json::Arr(w.chapters.iter().map(|c| Json::Int(*c as i64)).collect())),
        ]))
    })();
    let bdmv = format!("{disc}/BDMV");
    let mut left: Vec<String> = clips
        .iter()
        .filter(|(_, d)| exists(d))
        .map(|(_, d)| d[out.len() + 1..].to_string())
        .collect();
    left.sort();
    Ok(obj(vec![
        ("result", caught(r)),
        ("files", if std::path::Path::new(&bdmv).is_dir() { tree_digests(&bdmv) } else { Json::Obj(vec![]) }),
        ("left", Json::Arr(left.into_iter().map(Json::Str).collect())),
    ]))
}

/// navigation: the Navigation of a Program spec (no clips)
fn navigation(spec: &Json) -> X<Json> {
    Ok(caught((|| {
        let p = program(spec, &|v: &Json| Ok(v.as_str().unwrap_or("").to_string()))?;
        let nav = bd(bdmvkit::nav::Navigation::new(&p))?;
        let objects = bd(nav.objects(&[]))?;
        let buttons = p
            .buttons()
            .into_iter()
            .map(|b| Json::Arr(vec![Json::str(&b.id), caught(bd(nav.button(b)).map(|c| hexes(&c)))]))
            .collect();
        Ok(obj(vec![
            (
                "titles",
                Json::Arr(
                    nav.titles
                        .iter()
                        .map(|(k, i, e)| {
                            let i = match i {
                                bdmvkit::nav::Ident::None => Json::Null,
                                bdmvkit::nav::Ident::Str(s) => Json::str(s),
                                bdmvkit::nav::Ident::Int(n) => Json::Int(*n),
                            };
                            Json::Arr(vec![Json::str(k), i, e.as_deref().map_or(Json::Null, Json::str)])
                        })
                        .collect(),
                ),
            ),
            ("numbers", Json::Obj(nav.numbers.iter().map(|(k, v)| (k.clone(), Json::Int(*v))).collect())),
            ("first_play", Json::Int(nav.first_play)),
            ("top_menu", Json::Int(nav.top_menu)),
            ("objects", Json::Arr(objects.iter().map(|o| hexes(o)).collect())),
            ("buttons", Json::Arr(buttons)),
        ]))
    })()))
}

// -- dvdcc, as oncemore.captions calls it -------------------------------------------------

/// captions: oncemore.captions.load of a file, and inject_file of what it
/// loaded into a copy of an MPEG-2 video stream
fn replay_captions(root: &str, n: i64, spec: &Json) -> X<Json> {
    use dvdcc::captions;
    use dvdcc::subtitles::{self, Position};
    let out = out_dir(root, n)?;
    let path = inpath(root, &gs(spec, "path")?);
    let offset = match g(spec, "offset") {
        Json::Int(i) => *i as f64,
        Json::Float(f) => *f,
        _ => 0.0,
    };
    let position = if g(spec, "position").as_str() == Some("top") { Position::Top } else { Position::Bottom };
    let standard = gs(spec, "standard")?;
    let loaded = if path.to_lowercase().ends_with(".scc") {
        cc(captions::load(&path, offset, position, &standard), true)
    } else {
        cc(subtitles::load_subtitles(&path, &standard), true)
            .and_then(|cues| cc(captions::from_cues(&subtitles::shifted(cues, offset), position), true))
    };
    let shown = loaded.as_ref().map(|(s, notes)| {
        let mut frames: Vec<_> = s.frames.iter().collect();
        frames.sort();
        Json::Arr(vec![
            Json::Arr(
                frames
                    .into_iter()
                    .map(|(f, (a, b))| Json::Arr(vec![Json::Int(*f), Json::Int(*a as i64), Json::Int(*b as i64)]))
                    .collect(),
            ),
            Json::Arr(notes.iter().map(|s| Json::str(s)).collect()),
        ])
    });
    let mut result = vec![("load", caught(shown.map_err(|e| e.clone())))];
    if let (Json::Str(m2v), Ok((schedule, _))) = (g(spec, "m2v"), &loaded) {
        let copy = format!("{out}/{}", basename(m2v));
        os(fs::copy(inpath(root, m2v), &copy), &copy)?;
        let r = cc(captions::inject_file(&copy, schedule), false).map(Json::Int);
        result.push(("inject", obj(vec![("result", caught(r)), ("file", file_digest(&copy))])));
    }
    Ok(obj(result))
}

// -- the disc of a project (videots.disc_of, ported) ----------------------------------------

/// The ported videots.disc_of as the crate's lang.Disc, compiling what the
/// project's actions are as commands: in the menus (vtsm 1), at a title's
/// end in each titleset (vts n) and as a button over the first title;
/// then the pads.
fn disc_case(p: &oncemore_core::model::Project) -> Result<Json> {
    let mut d = videots::disc_of(p).lang();
    let mut actions: Vec<String> = vec![];
    for a in p.actions(true)?.into_iter().chain(p.actions(false)?) {
        if !actions.contains(&a) {
            actions.push(a);
        }
    }
    let sets = p.titleset_count().unwrap_or(1);
    let mut rows = vec![];
    let mut compile = |text: Result<String>, domain: &str, ts: i64| -> Json {
        match text {
            Err(e) => Json::Arr(vec![obj(vec![("raise", Json::str(&e.kind))]), Json::Null]),
            Ok(t) => {
                let r = caught(vt(d.compile(&t, domain, ts)).map(|c| hexes(&c)));
                Json::Arr(vec![Json::Str(t), r])
            }
        }
    };
    for a in &actions {
        let mut row = vec![Json::str(a), compile(author::menu_domain_command(p, a), "vtsm", 1)];
        for ts in 1..=sets.min(3) {
            row.push(compile(author::end_cmd(p, a, ts), "vts", ts));
        }
        if let Some(t) = p.titles.first() {
            row.push(compile(author::title_button_command(p, t, a), "vts", t.titleset));
        }
        rows.push(Json::Arr(row));
    }
    let pads = caught(vt(d.vmgm_pads()).map(|r| Json::Arr(r.iter().map(|p| hexes(p)).collect())));
    let vts_pads: Vec<Json> =
        (1..=sets).map(|ts| caught(vt(d.vts_pad(ts)).map(|r| r.map_or(Json::Null, |p| hexes(&p))))).collect();
    Ok(obj(vec![("actions", Json::Arr(rows)), ("vmgm_pads", pads), ("vts_pads", Json::Arr(vts_pads))]))
}

/// The step-7c functions ("libs.*"); `args` as the case gives them.
pub fn call(f: &str, args: &[Json], project: Builder) -> Result<Json> {
    let a = |k: usize| args.get(k).cloned().unwrap_or(Json::Null);
    if f == "libs.vtskit.disc" {
        return match project(&a(0), &a(1))? {
            Err(e) => Ok(e),
            Ok(p) => disc_case(&p),
        };
    }
    let spec = a(2);
    let r = if f == "libs.bdmvkit.navigation" {
        navigation(&a(0))
    } else {
        let root = a(0).as_str().unwrap_or("").to_string();
        let n = match a(1) {
            Json::Int(n) => n,
            _ => 0,
        };
        match f {
            "libs.vtskit.videots" => replay_videots(&root, n, &spec),
            "libs.vtskit.mux" => replay_mux(&root, n, &spec),
            "libs.vtskit.unit" => replay_unit(&root, &spec),
            "libs.vtskit.scan" => replay_scan(&root, &spec),
            "libs.vtskit.lang" => replay_lang(&spec),
            "libs.udfkit.image" => replay_udf(&root, n, &spec),
            "libs.bdmvkit.ig" => replay_ig(&root, &spec),
            "libs.bdmvkit.patch" => replay_patch(&root, n, &spec),
            "libs.bdmvkit.pgs" => replay_pgs(&root, n, &spec),
            "libs.bdmvkit.m2ts" => replay_m2ts(&root, &spec),
            "libs.bdmvkit.program" => replay_program(&root, n, &spec),
            "libs.dvdcc.captions" => replay_captions(&root, n, &spec),
            "libs.oncemore.videots" => replay_oncemore_videots(&root, n, &spec, project),
            "libs.oncemore.buttons" => replay_oncemore_buttons(&root, n, &spec, project),
            _ => return oncemore_core::errors::raise("KeyError", format!("'{f}'")),
        }
    };
    // (a spec the replay cannot read is the replay's own error)
    Ok(r.unwrap_or_else(|e| e))
}

// -- step 9a (DECISIONS §428): oncemore's own writers on the crate -------------------

fn oc<T>(r: Result<T>) -> X<T> {
    r.map_err(|e| raised(&e.kind, &e.message))
}

/// The project as the build had it (tests/rust_parity_libs.py _project_of):
/// built from its file, with the titles' chapters and video mode the build
/// set put back; Err: what the driver prints for a project with problems.
fn project_of(spec: &Json, project: Builder) -> X<Box<oncemore_core::model::Project>> {
    let mut p = match oc(project(g(spec, "data"), g(spec, "facts")))? {
        Ok(p) => p,
        Err(e) => return Err(obj(vec![("project", e)])),
    };
    for t in p.titles.iter_mut() {
        if let Some(set) = g(spec, "set").get(&t.id) {
            if let Some(Json::Arr(c)) = set.get("chapters") {
                t.chapters = c.iter().map(Json::f).collect();
            }
            if let Some(v) = set.get("video_mode") {
                t.video_mode = v.as_str().map(String::from);
            }
        }
    }
    Ok(p)
}

fn rel_obj(root: &str, v: &Json) -> Json {
    let one = |x: &Json| Json::str(&inpath(root, &x.to_str()));
    match v {
        Json::Obj(o) => Json::Obj(
            o.iter()
                .map(|(k, x)| {
                    let x = match x {
                        Json::Arr(a) => Json::Arr(a.iter().map(one).collect()),
                        x => one(x),
                    };
                    (k.clone(), x)
                })
                .collect(),
        ),
        _ => Json::Obj(vec![]),
    }
}

fn layouts(root: &str, v: &Json) -> X<Vec<(String, videots::Layout)>> {
    let mut out = vec![];
    if let Json::Obj(o) = v {
        for (mid, pair) in o {
            let geoms = arr(&arr(pair)[0])
                .iter()
                .map(|d| {
                    let r = ints(g(d, "rect"))?;
                    Ok(oncemore_core::menu::ButtonGeom {
                        id: gs(d, "id")?,
                        rect: [r[0], r[1], r[2], r[3]],
                        shape: vec![],
                        action: g(d, "action").as_str().unwrap_or("").to_string(),
                        nav: g(d, "nav").clone(),
                        auto: gb(d, "auto"),
                        stroke: 3,
                        idle: None,
                        words: vec![],
                        light: (0.0, 0.0),
                    })
                })
                .collect::<X<Vec<_>>>()?;
            let c = &arr(pair)[1];
            let canvas = oncemore_core::png4::Canvas {
                width: gi(c, "width")?,
                height: gi(c, "height")?,
                pixels: unblob(root, g(c, "pixels"))?,
            };
            out.push((mid.clone(), (geoms, canvas)));
        }
    }
    Ok(out)
}

fn replay_oncemore_videots(root: &str, n: i64, spec: &Json, project: Builder) -> X<Json> {
    let out = out_dir(root, n)?;
    let p = match project_of(spec, project) {
        Ok(p) => p,
        Err(e) => return Ok(e),
    };
    let probes: Vec<(String, Json)> =
        arr(g(spec, "probes")).iter().map(|kv| (arr(kv)[0].to_str(), arr(kv)[1].clone())).collect();
    let mut probe = |path: &Json| -> Result<Json> {
        let k = path.to_str();
        match probes.iter().find(|(p, _)| *p == k) {
            Some((_, v)) => Ok(v.clone()),
            None => oncemore_core::errors::key_error(path),
        }
    };
    let lay = layouts(root, g(spec, "layouts"))?;
    let r = oc(videots::write(
        &p,
        &rel_obj(root, g(spec, "menu_files")),
        &rel_obj(root, g(spec, "title_files")),
        &out,
        &rel_obj(root, g(spec, "transition_files")),
        &lay,
        g(spec, "palettes"),
        &rel_obj(root, g(spec, "angle_files")),
        &mut probe,
        gb(spec, "py311"),
    ))
    .map(|files| Json::Arr(files.iter().map(|f| Json::str(f)).collect()));
    let folder = format!("{out}/VIDEO_TS");
    let files = if std::path::Path::new(&folder).is_dir() { tree_digests(&folder) } else { Json::Null };
    Ok(obj(vec![("result", caught(r)), ("files", files)]))
}

fn replay_oncemore_buttons(root: &str, n: i64, spec: &Json, project: Builder) -> X<Json> {
    let out = out_dir(root, n)?;
    let p = match project_of(spec, project) {
        Ok(p) => p,
        Err(e) => return Ok(e),
    };
    let mut mpg = format!("{out}/{}", gs(spec, "name")?);
    let src = inpath(root, &gs(spec, "mpg")?);
    if std::path::Path::new(&src).exists() {
        os(fs::copy(&src, &mpg), &mpg)?;
    } else {
        mpg = src;
    }
    let title = gs(spec, "title")?;
    let Some(t) = p.titles.iter().find(|t| t.id == title) else { return spec_error("no such title") };
    let fps = ints(g(spec, "fps"))?;
    let length = match g(spec, "length") {
        Json::Null => None,
        v => Some(vnum(v)?),
    };
    let r = oc(oncemore_core::titlebuttons::mux(t, &mpg, (fps[0], fps[1]), length, gi(spec, "width")?,
                                                 gi(spec, "height")?, oncemore_core::author::button_streams(&p)))
    .map(|path| Json::str(path.rsplit('/').next().unwrap_or("")));
    let made = oncemore_core::pypath::splitext(&mpg).0 + ".buttons.mpg";
    let file = if std::path::Path::new(&made).exists() { file_digest(&made) } else { Json::Null };
    Ok(obj(vec![("result", caught(r)), ("file", file)]))
}
