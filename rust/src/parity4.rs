//! The parity driver's functions of step 4 (DECISIONS §402): as
//! tests/rust_parity_cli.py calls them for the Python package.

use oncemore_core::errors::{raise, PyErr, Result};
use oncemore_core::json::{self, Json};
use oncemore_core::{encodepresets, fontcheck, layerbreak, namelist, png4, xml, zlib};

pub fn arg(args: &[Json], i: usize) -> Json {
    args.get(i).cloned().unwrap_or(Json::Null)
}

pub fn string(v: &Json) -> Result<&str> {
    match v {
        Json::Str(s) => Ok(s),
        _ => raise("TypeError", format!("not a str: {}", v.repr())),
    }
}

pub fn int(v: &Json) -> Result<i64> {
    match v {
        Json::Int(i) => Ok(*i),
        Json::Bool(b) => Ok(*b as i64),
        _ => raise("TypeError", format!("not an int: {}", v.repr())),
    }
}

pub fn unhex(s: &str) -> Vec<u8> {
    let v = |c: u8| match c {
        b'0'..=b'9' => c - b'0',
        b'a'..=b'f' => c - b'a' + 10,
        _ => c - b'A' + 10,
    };
    s.as_bytes().chunks_exact(2).map(|p| v(p[0]) << 4 | v(p[1])).collect()
}

pub fn hex(b: &[u8]) -> String {
    const D: &[u8; 16] = b"0123456789abcdef";
    let mut s = Vec::with_capacity(b.len() * 2);
    for &x in b {
        s.push(D[(x >> 4) as usize]);
        s.push(D[(x & 15) as usize]);
    }
    String::from_utf8(s).unwrap()
}

pub fn try_(r: Result<Json>) -> Json {
    match r {
        Ok(v) => Json::Obj(vec![("ok".into(), v)]),
        Err(e) => err_json(&e),
    }
}

pub fn err_json(e: &PyErr) -> Json {
    Json::Obj(vec![("raise".into(), Json::Str(e.kind.clone())), ("message".into(), Json::Str(e.message.clone()))])
}

fn zerr<T>(r: std::result::Result<T, String>) -> Result<T> {
    r.or_else(|m| raise("error", m))
}

/// {"ok": result} or {"raise": class, "message": ...}
fn tried(r: Result<Json>) -> Json {
    try_(r)
}

fn library_case(args: &[Json], schema: &Json) -> Result<Json> {
    let folder = string(&arg(args, 0))?.replace("{impl}", "rs");
    let _ = std::fs::remove_dir_all(&folder);
    std::fs::create_dir_all(&folder).or_else(|e| raise("OSError", e.to_string()))?;
    if let Json::Obj(files) = arg(args, 1) {
        for (name, data) in files {
            let path = oncemore_core::pypath::join(&folder, &name);
            match data {
                Json::Str(h) => std::fs::write(&path, unhex(&h)).unwrap(),
                _ => std::fs::create_dir_all(&path).unwrap(),
            }
        }
    }
    let minor = int(&arg(args, 3)).unwrap_or(13);
    let lib = encodepresets::Library { root: folder.clone(), schema, v313: minor >= 13 };
    let mut out = vec![];
    for op in arg(args, 2).as_arr().cloned().unwrap_or_default() {
        let op = op.as_arr().cloned().unwrap_or_default();
        let a = |i: usize| op.get(i).cloned().unwrap_or(Json::Null);
        let name = a(0);
        out.push(tried((|| -> Result<Json> {
            Ok(match string(&name)? {
                "list" => lib.list()?,
                "save" => Json::Str(lib.save(&a(1), &a(2))?),
                "get" => lib.get(string(&a(1))?)?,
                "import" => Json::Str(lib.import_text(string(&a(1))?)?),
                "delete" => {
                    lib.delete(string(&a(1))?)?;
                    Json::Null
                }
                _ => return raise("NameError", "no op"),
            })
        })()));
    }
    let mut names: Vec<String> = std::fs::read_dir(&folder)
        .unwrap()
        .filter_map(|e| e.ok().map(|e| e.file_name().to_string_lossy().into_owned()))
        .collect();
    names.sort();
    let left = names
        .into_iter()
        .map(|n| {
            let p = oncemore_core::pypath::join(&folder, &n);
            let v = if std::path::Path::new(&p).is_file() { Json::Str(hex(&std::fs::read(&p).unwrap())) } else { Json::Null };
            (n, v)
        })
        .collect();
    let done = Json::Obj(vec![("ops".into(), Json::Arr(out)), ("files".into(), Json::Obj(left))]);
    let quoted = json::dumps(&Json::Str(folder.clone()));
    json::parse(&json::dumps(&done).replace(&quoted[1..quoted.len() - 1], "{folder}"))
}

pub fn call(f: &str, args: &[Json], schema: &Json) -> Result<Json> {
    let a = |i: usize| arg(args, i);
    Ok(match f {
        "layerbreak.iso" => {
            let given = a(0);
            let path = string(&given)?;
            let files = layerbreak::iso_video_ts(path).map(|f| {
                Json::Obj(f.into_iter().map(|(n, (l, s))| (n, Json::Arr(vec![Json::Int(l), Json::Int(s)]))).collect())
            });
            let chapters = layerbreak::iso_chapters(path).map(|(c, total)| {
                Json::Arr(vec![
                    Json::Arr(c.into_iter().map(|x| Json::Arr(x.into_iter().map(Json::Int).collect())).collect()),
                    Json::Int(total),
                ])
            });
            Json::Obj(vec![("files".into(), try_(files)), ("chapters".into(), try_(chapters))])
        }
        "layerbreak.read_folder" => {
            let mut found: Vec<(String, String)> = layerbreak::read_folder(string(&a(0))?)?
                .into_iter()
                .map(|(n, b)| {
                    let mut h = oncemore_core::sha256::Sha256::new();
                    h.update(&b);
                    (n, h.hex())
                })
                .collect();
            found.sort();
            Json::Arr(found.into_iter().map(|(n, h)| Json::Arr(vec![Json::Str(n), Json::Str(h)])).collect())
        }
        "request.dvd_chapters" => {
            Json::Arr(layerbreak::dvd_chapters(string(&a(0))?)?.into_iter().map(Json::Int).collect())
        }
        "fontcheck.missing" => Json::Arr(
            fontcheck::missing(string(&a(0))?, string(&a(1))?)?.into_iter().map(|c| Json::Str(c.to_string())).collect(),
        ),
        "fontcheck.coverage" => {
            let cov = fontcheck::coverage(string(&a(0))?)?;
            let probes = a(1).as_arr().cloned().unwrap_or_default();
            Json::Obj(vec![
                ("count".into(), Json::Int(cov.ranges.len() as i64)),
                ("ranges".into(), Json::Arr(cov.ranges.iter().take(200).map(|r| Json::Arr(vec![Json::Int(r.0 as i64), Json::Int(r.1 as i64)])).collect())),
                ("in".into(), Json::Arr(probes.iter().map(|p| Json::Bool(cov.contains(int(p).unwrap_or(0) as u32))).collect())),
            ])
        }
        "png4.draw" => png_draw(args)?,
        "png4.read" => {
            let (c, pal) = png4::read(&unhex(string(&a(0))?))?;
            Json::Obj(vec![
                ("size".into(), Json::Arr(vec![Json::Int(c.width), Json::Int(c.height)])),
                ("pixels".into(), Json::Str(hex(&c.pixels))),
                ("palette".into(), Json::Arr(pal.iter().map(|e| Json::Arr(e.iter().map(|&v| Json::Int(v as i64)).collect())).collect())),
            ])
        }
        "png4.parse_color" => Json::Arr(png4::parse_color(string(&a(0))?)?.iter().map(|&v| Json::Int(v)).collect()),
        "png4.mask" => {
            let m = png4::Mask::from_gray(&unhex(string(&a(0))?), int(&a(1))?, int(&a(2))?, int(&a(3))?)?;
            Json::Obj(vec![
                ("runs".into(), Json::Arr(m.runs.iter().map(|r| Json::Arr(vec![Json::Int(r.0), Json::Int(r.1), Json::Int(r.2)])).collect())),
                ("bbox".into(), m.bbox().map_or(Json::Null, |b| Json::Arr(vec![Json::Int(b.0), Json::Int(b.1), Json::Int(b.2), Json::Int(b.3)]))),
            ])
        }
        "project.load" => {
            let path = string(&a(0))?.replace("{impl}", "rs");
            let given = oncemore_core::pypath::dirname(&path);
            let resolved = oncemore_core::project::resolve_project_path(&path);
            let out = match oncemore_core::project::read_json(&resolved, int(&a(2)).unwrap_or(13) >= 13)? {
                Err(refused) => refused,
                Ok(data) => {
                    let mut facts = match a(1) {
                        Json::Obj(items) => items,
                        _ => vec![],
                    };
                    json::set(&mut facts, "path", Json::Str(resolved.clone()));
                    crate::build_case(&data, &Json::Obj(facts), schema)?
                }
            };
            let quoted = json::dumps(&Json::Str(given));
            json::parse(&json::dumps(&out).replace(&quoted[1..quoted.len() - 1], "{folder}"))?
        }
        "project.resolve_path" => Json::Str(oncemore_core::project::resolve_project_path(string(&a(0))?)),
        "encodepresets.library" => library_case(args, schema)?,
        "encodepresets.library_path" => {
            let env = match a(0) {
                Json::Obj(items) => items,
                _ => vec![],
            };
            let get = |k: &str| match env.iter().find(|(n, _)| n == k) {
                Some((_, Json::Str(v))) => Some(v.clone()),
                Some(_) => None,
                None => std::env::var(k).ok(),
            };
            let home = get("HOME").unwrap_or_else(|| "/".into());
            Json::Str(encodepresets::library(&get, &home))
        }
        "zlib.compress" => Json::Str(hex(&zlib::compress(&unhex(string(&a(0))?), int(&a(1))? as i32))),
        "zlib.decompress" => Json::Str(hex(&zerr(zlib::decompress(&unhex(string(&a(0))?)))?)),
        "zlib.decompressobj" => {
            Json::Str(hex(&zerr(zlib::decompress_max(&unhex(string(&a(0))?), int(&a(1))? as usize))?))
        }
        "zlib.crc32" => Json::Int(zlib::crc32(&unhex(string(&a(0))?)) as i64),
        "xml.fromstring" => match a(1) {
            Json::Bool(true) => xml_result(xml::from_bytes(&unhex(string(&a(0))?))?),
            _ => xml_result(xml::from_str(string(&a(0))?)?),
        },
        "namelist.read" => {
            let shown = match a(1) {
                Json::Str(s) => Some(s),
                _ => None,
            };
            oncemore_result(namelist::read(string(&a(0))?, shown.as_deref()).map(strs))?
        }
        "namelist.sheet_name" => namelist::sheet_name(string(&a(0))?)?.map_or(Json::Null, Json::Str),
        "namelist.heading" => Json::Str(namelist::heading(string(&a(0))?)),
        "namelist.letters" => Json::Str(namelist::letters(int(&a(0))?)),
        "namelist.write_template" => {
            let out = string(&a(0))?.replace("{impl}", "rs");
            namelist::write_template(&out)?;
            let data = std::fs::read(&out).or_else(|e| raise("OSError", e.to_string()))?;
            {
                let mut h = oncemore_core::sha256::Sha256::new();
                h.update(&data);
                Json::Str(h.hex())
            }
        }
        _ => return raise("NameError", format!("no function {f}")),
    })
}

pub fn tree(e: &xml::Element) -> Json {
    let opt = |s: &Option<String>| s.as_ref().map_or(Json::Null, |x| Json::Str(x.clone()));
    Json::Arr(vec![
        Json::Str(e.tag.clone()),
        Json::Obj(e.attrs.iter().map(|(k, v)| (k.clone(), Json::Str(v.clone()))).collect()),
        opt(&e.text),
        opt(&e.tail),
        Json::Arr(e.children.iter().map(tree).collect()),
    ])
}

fn xml_result(r: std::result::Result<xml::Element, String>) -> Json {
    match r {
        Ok(e) => tree(&e),
        Err(m) => Json::Obj(vec![("error".into(), Json::Str(m))]),
    }
}

fn strs(v: Vec<String>) -> Json {
    Json::Arr(v.into_iter().map(Json::Str).collect())
}

/// {"ok": result}, or an OncemoreError as class, message and hint (its
/// hint travels after a NUL in the message); any other error is raised.
pub fn oncemore_result(r: Result<Json>) -> Result<Json> {
    match r {
        Ok(v) => Ok(Json::Obj(vec![("ok".into(), v)])),
        Err(e) if e.kind == "OncemoreError" => {
            let (m, h) = match e.message.split_once('\0') {
                Some((m, h)) => (m.to_string(), Json::Str(h.to_string())),
                None => (e.message.clone(), Json::Null),
            };
            Ok(Json::Obj(vec![
                ("class".into(), Json::Str(e.kind.clone())),
                ("message".into(), Json::Str(m)),
                ("hint".into(), h),
            ]))
        }
        Err(e) => Err(e),
    }
}

fn ints(v: &Json) -> Result<Vec<i64>> {
    v.as_arr().map_or(Ok(vec![]), |a| a.iter().map(int).collect())
}

/// A canvas drawn on (fill_rect, stroke_rect, blit_mask), its pixels, the
/// indices used, pixels read back, and the PNG of it with a palette.
fn png_draw(args: &[Json]) -> Result<Json> {
    let a = |i: usize| arg(args, i);
    let mut c = png4::Canvas::new(int(&a(0))?, int(&a(1))?, int(&a(2))?)?;
    let mut steps = vec![];
    for op in a(3).as_arr().cloned().unwrap_or_default() {
        let v = op.as_arr().cloned().unwrap_or_default();
        let n = |i: usize| int(&v[i]);
        let r = (|| -> Result<()> {
            match string(&v[0])? {
                "fill" => c.fill_rect(n(1)?, n(2)?, n(3)?, n(4)?, n(5)?),
                "stroke" => c.stroke_rect(n(1)?, n(2)?, n(3)?, n(4)?, n(5)?, n(6)?),
                _ => {
                    let m = png4::Mask::from_gray(&unhex(string(&v[1])?), n(2)?, n(3)?, n(4)?)?;
                    c.blit_mask(&m, n(5)?)
                }
            }
        })();
        steps.push(try_(r.map(|_| Json::Null)));
    }
    let gets = ints(&a(6))?
        .chunks(2)
        .map(|p| try_(c.get(p[0], p[1]).map(|v| Json::Int(v as i64))))
        .collect();
    let palette: Vec<Vec<i64>> = a(4).as_arr().cloned().unwrap_or_default().iter().map(ints).collect::<Result<_>>()?;
    let depth = match a(5) {
        Json::Null => None,
        d => Some(int(&d)?),
    };
    let py312 = int(&a(7)).unwrap_or(13) >= 12;
    let png = png4::encode(&c, &palette, depth, py312).map(|b| Json::Str(hex(&b)));
    Ok(Json::Obj(vec![
        ("steps".into(), Json::Arr(steps)),
        ("pixels".into(), Json::Str(hex(&c.pixels))),
        ("used".into(), Json::Arr(c.used_indices().into_iter().map(|v| Json::Int(v as i64)).collect())),
        ("get".into(), Json::Arr(gets)),
        ("png".into(), try_(png)),
    ]))
}
