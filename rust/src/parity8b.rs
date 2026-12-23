//! The parity driver's functions of step 8b (DECISIONS §420): bluray and
//! burn, as tests/rust_parity_cli8b.py runs them for the Python package.
//!
//! The programs are step 7a's world (parity7a::World): each command line
//! recorded, the case's answer given. burn's own reading of the computer is
//! the case's: the writer devices there, a clock that moves a step at each
//! reading, the pauses between tries (recorded, the clock moved by them),
//! the writers burned one after another and timers that never fire.

use std::sync::{Arc, Mutex};

use oncemore_core::bluray::{self, BdDisc, BdTitle, Parts, ReadBack, TitleOpts};
use oncemore_core::burn::{self, BurnOpts, BurnSys, Rep};
use oncemore_core::captions::Dvdcc;
use oncemore_core::encode::{self, Encoder};
use oncemore_core::errors::{raise, Result};
use oncemore_core::h264disc;
use oncemore_core::json::{self, Json};
use oncemore_core::model::Project;
use oncemore_core::pypath::{isabs, join};
use oncemore_core::tools::{self, CancelToken, Tools};

use crate::parity6::{caught, obj, strs, Builder};
use crate::parity7a::{free, on_world, World};

/// the parity8b driver's modules
pub const STEP8B: [&str; 2] = ["bluray.", "burn."];

fn a(args: &[Json], i: usize) -> Json {
    args.get(i).cloned().unwrap_or(Json::Null)
}

fn s(v: &Json) -> String {
    v.as_str().map_or_else(|| v.to_str(), str::to_string)
}

fn opt_s(v: &Json) -> Option<String> {
    match v {
        Json::Null => None,
        other => Some(s(other)),
    }
}

fn arr(v: &Json) -> Vec<Json> {
    v.as_arr().cloned().unwrap_or_default()
}

fn i(v: &Json) -> i64 {
    match v {
        Json::Int(n) => *n,
        Json::Bool(b) => *b as i64,
        other => other.f() as i64,
    }
}

fn pair(v: &Json) -> (i64, i64) {
    let p = arr(v);
    (p.first().map_or(0, i), p.get(1).map_or(0, i))
}

fn pj(p: (i64, i64)) -> Json {
    Json::Arr(vec![Json::Int(p.0), Json::Int(p.1)])
}

fn unhex(h: &str) -> Vec<u8> {
    (0..h.len() / 2).filter_map(|k| u8::from_str_radix(&h[2 * k..2 * k + 2], 16).ok()).collect()
}

fn hex(b: &[u8]) -> String {
    b.iter().map(|x| format!("{x:02x}")).collect()
}

/// _title: a project.Title's fields with the driver's defaults
fn title(v: &Json) -> BdTitle {
    let mut v = v.clone();
    if let Json::Obj(items) = &mut v {
        for (k, d) in [("id", Json::str("t1")), ("source", Json::str("/m/a.mp4")), ("chapters", Json::Arr(vec![]))] {
            if !items.iter().any(|(n, _)| n == k) {
                items.push((k.to_string(), d));
            }
        }
    }
    BdTitle::from_json(&v)
}

fn disc(v: &Json) -> BdDisc {
    BdDisc::from_json(v)
}

/// _write_blobs: files of bytes, {"size", "parts": [[offset, hex]]}
fn write_blobs(root: &str, blobs: &Json) -> Result<()> {
    use std::io::{Seek, SeekFrom, Write};
    if let Json::Obj(items) = blobs {
        for (rel, spec) in items {
            let p = join(root, rel);
            let dir = oncemore_core::pypath::dirname(&p);
            std::fs::create_dir_all(&dir).map_err(|e| oncemore_core::pypath::os_error(&e, &dir))?;
            let mut f = std::fs::File::create(&p).map_err(|e| oncemore_core::pypath::os_error(&e, &p))?;
            let _ = f.set_len(spec.get("size").map_or(0, i) as u64);
            for part in arr(&spec.get("parts").cloned().unwrap_or(Json::Null)) {
                let x = arr(&part);
                let _ = f.seek(SeekFrom::Start(x.first().map_or(0, i) as u64));
                let _ = f.write_all(&unhex(&x.get(1).map_or(String::new(), s)));
            }
        }
    }
    Ok(())
}

/// [relative path, sha256] of every file under root, sorted
fn digests(root: &str) -> Json {
    fn walk(root: &str, rel: &str, out: &mut Vec<(String, String)>) {
        let dir = if rel.is_empty() { root.to_string() } else { join(root, rel) };
        let Ok(rd) = std::fs::read_dir(&dir) else { return };
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().into_owned();
            let r = if rel.is_empty() { name.clone() } else { join(rel, &name) };
            let p = join(&dir, &name);
            if std::fs::metadata(&p).map(|m| m.is_dir()).unwrap_or(false) {
                walk(root, &r, out);
            } else {
                let hex = oncemore_core::sha256::file_hex(&p).unwrap_or_else(|_| oncemore_core::sha256::hex_of(b""));
                out.push((r, hex));
            }
        }
    }
    let mut out = vec![];
    walk(root, "", &mut out);
    out.sort();
    Json::Arr(out.into_iter().map(|(r, d)| Json::Arr(vec![Json::Str(r), Json::Str(d)])).collect())
}

fn fresh(root: &str) -> Result<()> {
    let _ = std::fs::remove_dir_all(root);
    std::fs::create_dir_all(root).map_err(|e| oncemore_core::pypath::os_error(&e, root))
}

// -- bluray: what needs no computer ------------------------------------------------------

fn bluray_one(name: &str, x: &[Json], comp: bool) -> Result<Json> {
    let x = |k: usize| a(x, k);
    Ok(match name {
        "frame_size" => pj(bluray::frame_size(&s(&x(0)))?),
        "bd_fps" => pj(bluray::bd_fps(pair(&x(0)), &s(&x(1)))),
        "bd_format" => pj(bluray::bd_format(pair(&x(0)), &s(&x(1)))?),
        "interlaced_format" => Json::Bool(bluray::interlaced_format(pair(&x(0)), &s(&x(1)))?),
        "hd_frame" => {
            let fps = (!matches!(x(1), Json::Null)).then(|| pair(&x(1)));
            let h = bluray::hd_frame(&disc(&x(0)), fps)?;
            Json::Arr(vec![
                Json::Str(h.standard),
                pj(h.fps),
                Json::Int(h.width),
                Json::Int(h.height),
                Json::Str(h.aspect),
                h.matrix.map_or(Json::Null, Json::Str),
                Json::Float(h.dar),
            ])
        }
        "plan" => {
            let items: Vec<bluray::PlanItem> = arr(&x(0))
                .iter()
                .map(|it| {
                    let p = arr(it);
                    let v = p.get(2).filter(|v| !matches!(v, Json::Null)).cloned();
                    (a(&p, 0), a(&p, 1), v)
                })
                .collect();
            let max = (!matches!(x(5), Json::Null)).then(|| i(&x(5)));
            bluray::plan(&items, i(&x(1)), &x(2), i(&x(3)), opt_s(&x(4)).as_deref(), max, comp)?
        }
        "sps_frame_mbs_only" => Json::Int(bluray::sps_frame_mbs_only(&unhex(&s(&x(0))))?),
        "copy_compliance" => strs(&bluray::copy_compliance(&x(0), pair(&x(1)), &s(&x(2)))?),
        "audio_codec_args" => strs(&bluray::audio_codec_args(&title(&x(0)), i(&x(1)) as usize)),
        "m2ts_args" => strs(&bluray::m2ts_args(&s(&x(0)))),
        "why_not" => {
            let v = h264disc::why_not(&unhex(&s(&x(0))), pair(&x(1)), x(2).truthy());
            v.map_or(Json::Null, Json::Str)
        }
        "rewrite" => {
            let data = std::fs::read(s(&x(0))).map_err(|e| oncemore_core::pypath::os_error(&e, &s(&x(0))))?;
            let mut pictures = h264disc::Pictures::new(pair(&x(1)), x(2).truthy(), i(&x(3)) as u32);
            let mut out: Vec<u8> = vec![];
            h264disc::Rewriter::new(&mut pictures).run(&mut data.as_slice(), &mut out, i(&x(4)) as usize)?;
            let mut h = oncemore_core::sha256::Sha256::new();
            h.update(&out);
            Json::Obj(vec![
                ("sha256".into(), Json::Str(h.hex())),
                ("size".into(), Json::Int(out.len() as i64)),
                ("late".into(), Json::Int(pictures.late)),
            ])
        }
        "drop_nulls" => {
            let data = unhex(&s(&x(0)));
            let mut out: Vec<u8> = vec![];
            bluray::drop_nulls(&mut data.as_slice(), &mut out, i(&x(1)) as usize)?;
            Json::Str(hex(&out))
        }
        "key_times" => Json::Arr(bluray::key_times(&arr(&x(0)), pair(&x(1)))?.into_iter().map(Json::Float).collect()),
        "picture_mode" => Json::Str(bluray::picture_mode(&title(&x(0)), &disc(&x(1)))?),
        "stream_video_args" => {
            let keys: Vec<f64> = arr(&x(3)).iter().map(|k| k.f()).collect();
            let crf = x(5);
            strs(&bluray::stream_video_args(pair(&x(0)), &x(1), x(2).truthy(), &keys, &s(&x(4)), Some(&crf), x(6).truthy(), x(7).truthy())?)
        }
        "video_args" => strs(&bluray::video_args(&title(&x(0)), &disc(&x(1)), &x(2), x(3).truthy())?),
        "hardware_blocked" => bluray::hardware_blocked(&title(&x(0)), &disc(&x(1)))?.map_or(Json::Null, Json::str),
        "hardware_video_args" => strs(&bluray::hardware_video_args(&title(&x(0)), &disc(&x(1)), &x(2))?),
        "hardware_problems" => strs(&bluray::hardware_problems(&x(0), &x(1), &x(2), pair(&x(3)), &s(&x(4)))?),
        "audio_streams" => Json::Arr(
            bluray::audio_streams(&title(&x(0)))?
                .into_iter()
                .map(|(c, ch, l, r)| Json::Arr(vec![Json::Int(c), Json::Int(ch), Json::Str(l), Json::Int(r)]))
                .collect(),
        ),
        "title_max_bps" => bluray::title_max_bps(&title(&x(0)), &x(1))?,
        "dts_hd" => bluray::dts_hd(&title(&x(0)), i(&x(1)) as usize),
        "title_fps" => pj(bluray::title_fps(&title(&x(0)), &disc(&x(1)))),
        other => return raise("KeyError", format!("'{other}'")),
    })
}

fn bluray_calls(args: &[Json]) -> Result<Json> {
    let comp = i(&a(args, 0)) >= 12;
    Ok(Json::Arr(
        arr(&a(args, 1))
            .iter()
            .map(|c| {
                let c = arr(c);
                caught(bluray_one(&s(&a(&c, 0)), c.get(1..).unwrap_or(&[]), comp))
            })
            .collect(),
    ))
}

// -- bluray: the programs it runs --------------------------------------------------------

/// dvdcc, which the Blu-ray encode never calls
struct NoCc;

impl Dvdcc for NoCc {
    fn load_scc(&mut self, _: &str, _: &Json, _: &Json, _: &Json) -> Result<Json> {
        raise("NotPorted", "dvdcc")
    }
    fn load_subtitles(&mut self, _: &str, _: &Json) -> Result<Json> {
        raise("NotPorted", "dvdcc")
    }
    fn shifted(&mut self, _: Json, _: &Json) -> Result<Json> {
        raise("NotPorted", "dvdcc")
    }
    fn from_cues(&mut self, _: Json, _: &Json) -> Result<Json> {
        raise("NotPorted", "dvdcc")
    }
    fn inject_file(&mut self, _: &str, _: &Json) -> Result<Json> {
        raise("NotPorted", "dvdcc")
    }
}

fn bluray_world(w: &mut World, args: &[Json]) -> Result<Json> {
    let name = s(&a(args, 0));
    let x = |k: usize| a(args, k + 1);
    let mut cc = NoCc;
    let mut caches = encode::Caches::default();
    let mut progress: Vec<Json> = vec![];
    let mut on = |f: f64| progress.push(Json::Float(f));
    let wants = matches!(name.as_str(), "encode_title" | "encode_transition" | "encode_black") && x(7).truthy();
    let r = {
        let mut t = Tools::new(w);
        let r: Result<Json> = (|| {
            Ok(match name.as_str() {
                "coded_for_fields" => bluray::coded_for_fields(&mut t, &s(&x(0)))?.map_or(Json::Null, Json::Bool),
                "idr_slices" => bluray::idr_slices(&mut t, &s(&x(0)))?.map_or(Json::Null, Json::Int),
                "picture_count" => bluray::picture_count(&mut t, &s(&x(0)))?,
                "hardware_for" => Json::Bool(bluray::hardware_for(&mut t, &title(&x(0)), &disc(&x(1)))?),
                "check_hardware_output" => {
                    let mut e = Encoder::new(&mut t, &mut cc, &mut caches);
                    let opt = |v: Json| (!matches!(v, Json::Null)).then_some(v);
                    let given = ReadBack { probe: opt(x(4)), gop: opt(x(5)), slices: opt(x(6)) };
                    bluray::check_hardware_output(&mut e, &title(&x(0)), &s(&x(1)), &disc(&x(2)), &x(3), given)?
                }
                "encode_title" => {
                    let mut e = Encoder::new(&mut t, &mut cc, &mut caches);
                    let o = TitleOpts {
                        fast: x(6).truthy(),
                        probes: opt_s(&x(8)).map(|_| x(8)),
                        sups: arr(&x(9)).iter().map(s).collect(),
                        popup: opt_s(&x(10)),
                        frames: (!matches!(x(11), Json::Null)).then(|| i(&x(11))),
                        on_progress: if wants { Some(&mut on) } else { None },
                        warn: None,
                        pass: Default::default(),
                    };
                    Json::Str(bluray::encode_title(&mut e, &title(&x(0)), &x(1), &disc(&x(2)), &x(3), &s(&x(4)), &s(&x(5)), o)?)
                }
                "encode_transition" => {
                    let mut e = Encoder::new(&mut t, &mut cc, &mut caches);
                    Json::Str(bluray::encode_transition(
                        &mut e,
                        &s(&x(0)),
                        &x(1),
                        &disc(&x(2)),
                        &x(3),
                        &s(&x(4)),
                        &s(&x(5)),
                        x(6).truthy(),
                        if wants { Some(&mut on) } else { None },
                    )?)
                }
                "encode_black" => {
                    let mut e = Encoder::new(&mut t, &mut cc, &mut caches);
                    let cap = (!matches!(x(5), Json::Null)).then(|| i(&x(5)));
                    let on = if wants { Some(&mut on as &mut dyn FnMut(f64)) } else { None };
                    let d = disc(&x(2));
                    Json::Str(bluray::encode_black(&mut e, pair(&x(0)), i(&x(1)), &d, &s(&x(3)), &s(&x(4)), cap, on)?)
                }
                other => return raise("KeyError", format!("'{other}'")),
            })
        })();
        r
    };
    let mut out = vec![("result", caught(r))];
    if wants {
        out.push(("progress", Json::Arr(progress)));
    }
    Ok(obj(out))
}

// -- bluray: the project as a Program ---------------------------------------------------

fn titles_of(p: &Project, extras: &Json) -> Vec<BdTitle> {
    p.titles.iter().map(|t| BdTitle::of(t, &extras.get(&t.id).cloned().unwrap_or(Json::Obj(vec![])))).collect()
}

fn pairs(v: &Json, f: impl Fn(&Json) -> Json) -> Vec<(String, Json)> {
    match v {
        Json::Obj(items) => items.iter().map(|(k, x)| (k.clone(), f(x))).collect(),
        _ => vec![],
    }
}

fn parts_of(v: &Json, at: &dyn Fn(&Json) -> Json) -> Parts {
    let g = |k: &str| v.get(k).cloned().unwrap_or(Json::Null);
    Parts {
        clips: pairs(&g("clips"), at).into_iter().map(|(k, x)| (k, s(&x))).filter(|(_, x)| x != "None").collect(),
        menus: pairs(&g("menus"), |m| match m {
            Json::Obj(items) => {
                let mut items = items.clone();
                let path = at(&m.get("m2ts").cloned().unwrap_or(Json::Null));
                json::set(&mut items, "m2ts", path);
                Json::Obj(items)
            }
            other => other.clone(),
        }),
        popups: arr(&g("popups")).iter().map(s).collect(),
        transitions: pairs(&g("transitions"), at).into_iter().map(|(k, x)| (k, s(&x))).collect(),
        angles: pairs(&g("angles"), |l| Json::Arr(arr(l).iter().map(at).collect()))
            .into_iter()
            .map(|(k, l)| (k, arr(&l).iter().map(s).collect()))
            .collect(),
        tails: pairs(&g("tails"), at).into_iter().map(|(k, x)| (k, s(&x))).collect(),
        ready: vec![],
    }
}

fn num(n: &bdmvkit::py::Num) -> Json {
    match n {
        bdmvkit::py::Num::Int(i) => Json::Int(*i),
        bdmvkit::py::Num::Float(f) => Json::Float(*f),
    }
}

fn os(v: &Option<String>) -> Json {
    v.as_ref().map_or(Json::Null, |x| Json::str(x))
}

fn clip(v: &str) -> Json {
    if v.is_empty() {
        Json::Null
    } else {
        Json::str(v)
    }
}

fn buttons(bs: &[bdmvkit::program::Button]) -> Json {
    Json::Arr(
        bs.iter()
            .map(|b| {
                obj(vec![
                    ("id", Json::str(&b.id)),
                    ("action", os(&b.action)),
                    ("audio", b.audio.map_or(Json::Null, Json::Int)),
                    ("subtitle", b.subtitle.map_or(Json::Null, Json::Int)),
                    ("transition", os(&b.transition)),
                    ("override", os(&b.override_)),
                ])
            })
            .collect(),
    )
}

/// rust_parity_libs.enc_program(None, p)
fn enc_program(p: &bdmvkit::program::Program) -> Json {
    let fps = |f: &(bdmvkit::py::Num, bdmvkit::py::Num)| Json::Arr(vec![num(&f.0), num(&f.1)]);
    obj(vec![
        (
            "titles",
            Json::Arr(
                p.titles
                    .iter()
                    .map(|t| {
                        obj(vec![
                            ("id", Json::str(&t.id)),
                            ("clip", clip(&t.clip)),
                            ("fps", fps(&t.fps)),
                            ("chapters", Json::Arr(t.chapters.iter().map(num).collect())),
                            (
                                "audio",
                                Json::Arr(
                                    t.audio
                                        .iter()
                                        .map(|x| {
                                            Json::Arr(vec![
                                                Json::Int(x.coding),
                                                Json::Int(x.channels),
                                                Json::str(&x.lang),
                                                Json::Bool(x.default),
                                                Json::Int(x.rate),
                                            ])
                                        })
                                        .collect(),
                                ),
                            ),
                            (
                                "subtitles",
                                Json::Arr(
                                    t.subtitles
                                        .iter()
                                        .map(|x| Json::Arr(vec![Json::str(&x.lang), Json::Bool(x.default), Json::Bool(x.forced)]))
                                        .collect(),
                                ),
                            ),
                            ("end", os(&t.end)),
                            ("prohibit", strs(&t.prohibit)),
                            ("popup", Json::Bool(t.popup)),
                            ("popup_buttons", buttons(&t.popup_buttons)),
                            ("hold", Json::Bool(t.hold)),
                            ("angles", Json::Arr(t.angles.iter().map(|x| clip(x)).collect())),
                            ("tail", os(&t.tail)),
                            (
                                "tail_audio",
                                t.tail_audio.as_ref().map_or(Json::Null, |l| {
                                    Json::Arr(
                                        l.iter()
                                            .map(|x| {
                                                Json::Arr(vec![
                                                    Json::Int(x.coding),
                                                    Json::Int(x.channels),
                                                    Json::str(&x.lang),
                                                    Json::Bool(x.default),
                                                    Json::Int(x.rate),
                                                ])
                                            })
                                            .collect(),
                                    )
                                }),
                            ),
                        ])
                    })
                    .collect(),
            ),
        ),
        (
            "playlists",
            Json::Arr(
                p.playlists
                    .iter()
                    .map(|x| {
                        obj(vec![
                            ("id", Json::str(&x.id)),
                            (
                                "items",
                                Json::Arr(
                                    x.items
                                        .iter()
                                        .map(|it| Json::Arr(vec![Json::str(&it.title), Json::Int(it.first), it.last.map_or(Json::Null, Json::Int)]))
                                        .collect(),
                                ),
                            ),
                            ("order", Json::str(&x.order)),
                            ("end", os(&x.end)),
                        ])
                    })
                    .collect(),
            ),
        ),
        (
            "menus",
            Json::Arr(
                p.menus
                    .iter()
                    .map(|m| {
                        obj(vec![
                            ("id", Json::str(&m.id)),
                            ("clip", clip(&m.clip)),
                            ("buttons", buttons(&m.buttons)),
                            ("fps", m.fps.as_ref().map_or(Json::Null, fps)),
                            ("default", os(&m.default)),
                            ("still", Json::Bool(m.still)),
                            ("still_time", m.still_time.map_or(Json::Null, Json::Int)),
                            ("loop_point", m.loop_point.as_ref().map_or(Json::Null, num)),
                            ("loop", m.loop_.map_or(Json::Null, Json::Int)),
                            ("end", os(&m.end)),
                            ("music", Json::Bool(m.music)),
                            ("prohibit", strs(&m.prohibit)),
                        ])
                    })
                    .collect(),
            ),
        ),
        ("first_play", os(&p.first_play)),
        ("title_key", os(&p.title_key)),
        ("fps", p.fps.as_ref().map_or(Json::Null, fps)),
        ("video", Json::str(&p.video)),
        ("transitions", Json::Arr(p.transitions.iter().map(|(k, v)| Json::Arr(vec![Json::str(k), clip(v)])).collect())),
    ])
}

fn same(v: &Json) -> Json {
    v.clone()
}

fn piece(v: &Json) -> bdmvkit::nav::Piece {
    use bdmvkit::playlist::{Still, Track};
    let g = |k: &str| v.get(k).cloned().unwrap_or(Json::Null);
    let still = match g("still") {
        Json::Arr(x) => Still::Timed(a(&x, 0).f() as i64, a(&x, 1).f() as i64),
        other => Still::Mode(i(&other)),
    };
    bdmvkit::nav::Piece {
        clip: s(&g("clip")),
        video_format: i(&g("video_format")),
        frame_rate: i(&g("frame_rate")),
        audio: arr(&g("audio"))
            .iter()
            .map(|t| {
                let t = arr(t);
                Track { coding: i(&a(&t, 0)), channels: i(&a(&t, 1)), lang: s(&a(&t, 2)), rate: Some(i(&a(&t, 3))) }
            })
            .collect(),
        pg: arr(&g("pg")).iter().map(s).collect(),
        marks: arr(&g("marks")).iter().map(i).collect(),
        end: i(&g("end")),
        ig: g("ig").truthy(),
        hold: g("hold").truthy(),
        still,
        uo: i(&g("uo")) as u64,
        angles: arr(&g("angles")).iter().map(s).collect(),
        tail: None,
        marked: true,
        video: Default::default(),
        ready: vec![],
        places: vec![],
    }
}

fn item_json(it: &bdmvkit::playlist::Item) -> Json {
    use bdmvkit::playlist::Still;
    let mut v = vec![
        Json::str(&it.clip),
        Json::Int(it.in_time),
        Json::Int(it.out_time),
        Json::Int(it.video_format),
        Json::Int(it.frame_rate),
        Json::Arr(
            it.audio
                .iter()
                .map(|t| Json::Arr(vec![Json::Int(t.coding), Json::Int(t.channels), Json::str(&t.lang), t.rate.map_or(Json::Null, Json::Int)]))
                .collect(),
        ),
        strs(&it.pg),
        Json::Bool(it.ig),
        match it.still {
            Still::Mode(n) => Json::Int(n),
            Still::Timed(x, y) => Json::Arr(vec![Json::Int(x), Json::Int(y)]),
        },
        Json::Int(it.uo as i64),
    ];
    if !it.angles.is_empty() {
        v.push(strs(&it.angles));
    }
    Json::Arr(v)
}

fn nav_case(p: &Project, titles: &[BdTitle], op: &str, x: &[Json]) -> Result<Json> {
    match op {
        "disc_titles" => {
            let (list, numbers) = bluray::disc_titles(p, titles)?;
            Ok(Json::Arr(vec![
                Json::Arr(list.into_iter().map(|(k, i, e)| Json::Arr(vec![Json::Str(k), i, os(&e)])).collect()),
                Json::Obj(numbers.into_iter().map(|(k, v)| (k, Json::Int(v))).collect()),
            ]))
        }
        "black" => {
            let cap = a(x, 0);
            let cap = (!matches!(cap, Json::Null)).then(|| i(&cap));
            let black = bluray::black_titles(p, titles)?;
            let of = |(id, rate, langs): (String, (i64, i64), Vec<String>)| {
                (id, Json::Arr(vec![Json::Arr(vec![Json::Int(rate.0), Json::Int(rate.1)]), strs(&langs)]))
            };
            Ok(Json::Arr(vec![Json::Obj(black.into_iter().map(of).collect()), Json::Int(bluray::black_bytes(p, titles, cap)?)]))
        }
        "navigation" => {
            let menus: Vec<(String, (bool, i64))> =
                pairs(&a(x, 0), same).into_iter().map(|(k, v)| (k, (a(&arr(&v), 0).truthy(), i(&a(&arr(&v), 1))))).collect();
            let (objects, first, top) = bluray::navigation(p, titles, &menus)?;
            Ok(Json::Arr(vec![
                Json::Arr(objects.iter().map(|o| Json::Arr(o.iter().map(|c| Json::Str(hex(c))).collect())).collect()),
                Json::Int(first),
                Json::Int(top),
            ]))
        }
        _ => {
            let pieces: Vec<(String, bdmvkit::nav::Piece)> = pairs(&a(x, 2), same).into_iter().map(|(k, v)| (k, piece(&v))).collect();
            let (items, marks) = bluray::playlist_items(p, titles, &s(&a(x, 0)), &a(x, 1), &pieces)?;
            Ok(Json::Arr(vec![
                Json::Arr(items.iter().map(item_json).collect()),
                Json::Arr(marks.into_iter().map(|(k, m)| Json::Arr(vec![Json::Int(k), Json::Int(m)])).collect()),
            ]))
        }
    }
}

fn on_built(args: &[Json], project: Builder, f: impl FnOnce(&Project, &[BdTitle], &[Json]) -> Json) -> Result<Json> {
    match project(&a(args, 0), &a(args, 1))? {
        Err(e) => Ok(e),
        Ok(p) => {
            let titles = titles_of(&p, &a(args, 2));
            Ok(f(&p, &titles, args.get(3..).unwrap_or(&[])))
        }
    }
}

fn write_bdmv_case(args: &[Json], project: Builder) -> Result<Json> {
    let root = s(&a(args, 0));
    fresh(&root)?;
    write_blobs(&root, &a(args, 1))?;
    let p = match project(&a(args, 2), &a(args, 3))? {
        Err(e) => return Ok(e),
        Ok(p) => p,
    };
    let titles = titles_of(&p, &a(args, 4));
    let at = |v: &Json| match v {
        Json::Str(x) if !isabs(x) => Json::Str(join(&root, x)),
        other => other.clone(),
    };
    let parts = parts_of(&a(args, 5), &at);
    let r = caught(bluray::write_bdmv(&p, &titles, &parts, &join(&root, &s(&a(args, 6)))));
    Ok(free(obj(vec![("result", r), ("files", digests(&root))]), &root))
}

fn scan_case(args: &[Json]) -> Result<Json> {
    let root = s(&a(args, 0));
    fresh(&root)?;
    write_blobs(&root, &a(args, 1))?;
    let r = caught(bluray::scan_m2ts(&join(&root, &s(&a(args, 2))), i(&a(args, 3))).map(|c| {
        Json::Arr(vec![
            Json::Int(c.packets),
            Json::Int(c.first_pts),
            Json::Int(c.end_pts),
            Json::Int(c.pcr_pid),
            Json::Arr(c.entries.iter().map(|(x, y, z)| Json::Arr(vec![Json::Int(*x), Json::Int(*y), Json::Int(*z)])).collect()),
        ])
    }));
    Ok(free(r, &root))
}

// -- burn --------------------------------------------------------------------------------

fn burn_one(name: &str, x: &[Json]) -> Result<Json> {
    let x = |k: usize| a(x, k);
    Ok(match name {
        "check_speed" => burn::check_speed(&x(0))?.map_or(Json::Null, |v| v.json()),
        "parse_hdiutil_list" => burn::parse_hdiutil_list(&s(&x(0)))?,
        "mac_device" => burn::mac_device(x(0).as_str(), &x(1)).map_or(Json::Null, Json::Str),
        "failure_hint" => {
            let (p, h) = burn::failure_hint(&s(&x(0)), &x(1))?;
            Json::Arr(vec![Json::Str(p), Json::Str(h)])
        }
        "progress_of" => burn::progress_of(&s(&x(0)))?.map_or(Json::Null, Json::Float),
        "detail_of" => Json::Obj(burn::detail_of(&s(&x(0)))?),
        "verifies" => Json::Bool(burn::verifies(&arr(&x(0)).iter().map(s).collect::<Vec<_>>())),
        other => return raise("KeyError", format!("'{other}'")),
    })
}

fn burn_calls(args: &[Json]) -> Result<Json> {
    Ok(Json::Arr(
        arr(&a(args, 0))
            .iter()
            .map(|c| {
                let c = arr(c);
                caught(burn_one(&s(&a(&c, 0)), c.get(1..).unwrap_or(&[])))
            })
            .collect(),
    ))
}

/// What a case says burn says.
struct Said(Mutex<Vec<Json>>);

impl Rep for Said {
    fn warn(&self, message: &str) {
        self.0.lock().unwrap_or_else(std::sync::PoisonError::into_inner).push(Json::Arr(vec![Json::str("warn"), Json::str(message)]));
    }

    fn step(&self, step: &str, message: &str, item: Option<&str>) {
        self.0.lock().unwrap_or_else(std::sync::PoisonError::into_inner).push(Json::Arr(vec![Json::str("step"), Json::str(step), Json::str(message), item.map_or(Json::Null, Json::str)]));
    }

    fn progress(&self, step: &str, fraction: f64, item: Option<&str>, detail: Option<Json>) {
        self.0.lock().unwrap_or_else(std::sync::PoisonError::into_inner).push(Json::Arr(vec![
            Json::str("progress"),
            Json::str(step),
            Json::Float(fraction),
            item.map_or(Json::Null, Json::str),
            detail.unwrap_or(Json::Null),
        ]));
    }
}

/// The case's computer, as burn reads it.
struct CaseSys {
    there: Vec<String>,
    clock: Mutex<(f64, f64)>,
    paused: Mutex<Vec<Json>>,
}

impl BurnSys for CaseSys {
    fn exists(&self, p: &str) -> bool {
        self.there.iter().any(|d| d == p)
    }

    fn monotonic(&self) -> f64 {
        let mut c = self.clock.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let v = c.0;
        c.0 += c.1;
        v
    }

    fn pause(&self, seconds: f64) -> Result<()> {
        self.paused.lock().unwrap_or_else(std::sync::PoisonError::into_inner).push(Json::Float(seconds));
        self.clock.lock().unwrap_or_else(std::sync::PoisonError::into_inner).0 += seconds;
        Ok(())
    }

    fn timers(&self) -> bool {
        false
    }
}

fn opts_of(kw: &Json) -> BurnOpts {
    let mut o = BurnOpts::default();
    if let Json::Obj(items) = kw {
        for (k, v) in items {
            match k.as_str() {
                "device" => o.device = opt_s(v),
                "log" => o.log = opt_s(v),
                "layer_break" => o.layer_break = v.clone(),
                "speed" => o.speed = v.clone(),
                "test" => o.test = v.truthy(),
                "wait_blank" => o.wait_blank = v.clone(),
                "item" => o.item = opt_s(v),
                _ => {}
            }
        }
    }
    o
}

fn burn_world(w: &mut World, args: &[Json]) -> Result<Json> {
    let root = w.root.clone();
    write_blobs(&root, &a(args, 0))?;
    let spec = a(args, 1);
    let clock = arr(&spec.get("clock").cloned().unwrap_or(Json::Null));
    let sys = CaseSys {
        there: arr(&spec.get("devices").cloned().unwrap_or(Json::Null)).iter().map(s).collect(),
        clock: Mutex::new((clock.first().map_or(0.0, |c| c.f()), clock.get(1).map_or(0.0, |c| c.f()))),
        paused: Mutex::new(vec![]),
    };
    let said = Said(Mutex::new(vec![]));
    let name = s(&a(args, 2));
    let x = |k: usize| a(args, k + 3);
    let mut t = Tools::new(w);
    let mut run = || -> Result<Json> {
        Ok(match name.as_str() {
            "command" => strs(&burn::command(&mut t, &sys, &s(&x(0)), opt_s(&x(1)).as_deref(), &x(2), &x(3), x(4).truthy())?),
            "drives" => burn::drives(&mut t, &sys, &s(&x(0)))?,
            "image_kind" => burn::image_kind(&s(&x(0)))?.map_or(Json::Null, Json::str),
            "image_info" => burn::image_info(&s(&x(0)))?,
            "check_size" => {
                let rep: Option<&dyn Rep> = if x(2).truthy() { Some(&said) } else { None };
                let kind = opt_s(&x(1));
                Json::Int(burn::check_size(&s(&x(0)), kind.as_deref(), rep)?)
            }
            "find_layer_break" => {
                let rep: Option<&dyn Rep> = if x(1).truthy() { Some(&said) } else { None };
                burn::find_layer_break(&s(&x(0)), rep)?.map_or(Json::Null, Json::Int)
            }
            "burn" => burn::burn(&mut t, &sys, &s(&x(0)), &said, &opts_of(&x(1)))?,
            _ => {
                let kw = x(1);
                let base = opts_of(&kw);
                let devices: Vec<String> = arr(&x(2)).iter().map(s).collect();
                let iso = s(&x(0));
                burn::burn_many(&iso, &devices, base.log.as_deref(), base.test, |jobs| {
                    jobs.iter()
                        .map(|(_, d, lg)| {
                            let o = BurnOpts { device: Some(d.clone()), log: lg.clone(), item: Some(d.clone()), ..base.clone() };
                            burn::burn(&mut t, &sys, &iso, &said, &o)
                        })
                        .collect()
                })?
            }
        })
    };
    let r = if spec.get("cancelled").is_some_and(|c| c.truthy()) {
        let tok = Arc::new(CancelToken::new(false, Box::new(|| 0.0)));
        tok.cancel();
        tools::cancellable(Some(tok), run)
    } else {
        run()
    };
    let said = said.0.into_inner().unwrap();
    let paused = sys.paused.into_inner().unwrap();
    Ok(obj(vec![("result", caught(r)), ("said", Json::Arr(said)), ("paused", Json::Arr(paused))]))
}

pub fn call(f: &str, args: &[Json], project: Builder) -> Result<Json> {
    match f {
        "bluray.calls" => bluray_calls(args),
        "bluray.world" => on_world(args, bluray_world),
        "bluray.program" => on_built(args, project, |p, t, x| {
            let parts = parts_of(&a(x, 0), &same);
            caught(bluray::program(p, t, &parts).map(|g| enc_program(&g)))
        }),
        "bluray.no_angles" => on_built(args, project, |p, _, _| {
            Json::Arr(
                p.menus
                    .iter()
                    .map(|m| match bluray::no_angles(m) {
                        Ok(bs) => Json::Arr(bs.iter().map(|b| Json::Arr(vec![Json::str(&b.id), os(&b.action)])).collect()),
                        Err(e) => caught(Err(e)),
                    })
                    .collect(),
            )
        }),
        "bluray.nav" => on_built(args, project, |p, t, x| caught(nav_case(p, t, &s(&a(x, 0)), x.get(1..).unwrap_or(&[])))),
        "bluray.write_bdmv" => write_bdmv_case(args, project),
        "bluray.scan_m2ts" => scan_case(args),
        "burn.calls" => burn_calls(args),
        "burn.world" => on_world(args, burn_world),
        other => raise("KeyError", format!("'{other}'")),
    }
}
