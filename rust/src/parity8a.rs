//! The parity driver's functions of step 8a (DECISIONS §419): the menu
//! renderer, as tests/rust_parity_cli8a.py runs it for the Python package.
//!
//! A case builds a project and runs a MenuBuilder on it in a world (step
//! 7a's, with the programs' answers given by rules: the first rule whose
//! words are all in the command line answers it). A gray frame ffmpeg would
//! draw is given as rectangles of light on black, sized as the command
//! line says; a file it would write is given as its bytes. The fonts are
//! real font files read by both sides; the system's font search and fc-list
//! are the case's.

use std::collections::HashMap;

use oncemore_core::errors::{PyErr, Result};
use oncemore_core::fontfaces::Fc;
use oncemore_core::json::{self, Json};
use oncemore_core::menu::{self, ButtonGeom, El, MenuAssets, MenuBuilder, Sh};
use oncemore_core::model::{Animate, Menu, Project};
use oncemore_core::png4::{Canvas, Mask};
use oncemore_core::pypath::join;
use oncemore_core::sha256::Sha256;
use oncemore_core::tools::{self, Io, Ran, Spawn, Tools};
use oncemore_core::{pyos, settings};

use crate::parity6::{caught, is_oncemore, obj, write_files};

/// the parity8a driver's functions
pub const STEP8A: [&str; 1] = ["menu."];

fn a(args: &[Json], i: usize) -> Json {
    args.get(i).cloned().unwrap_or(Json::Null)
}

fn s(v: &Json) -> String {
    v.as_str().map(str::to_string).unwrap_or_else(|| v.to_str())
}

fn arr(v: &Json) -> Vec<Json> {
    v.as_arr().cloned().unwrap_or_default()
}

fn strings(v: &Json) -> Vec<String> {
    arr(v).iter().map(s).collect()
}

fn i(v: &Json) -> i64 {
    match v {
        Json::Int(x) => *x,
        other => other.f() as i64,
    }
}

fn ints(v: &[i64]) -> Json {
    Json::Arr(v.iter().map(|x| Json::Int(*x)).collect())
}

fn strs<S: AsRef<str>>(v: &[S]) -> Json {
    Json::Arr(v.iter().map(|x| Json::str(x.as_ref())).collect())
}

// -- the world (step 7a's, its answers by rule) --------------------------------------

struct World {
    root: String,
    env: Vec<(String, String)>,
    platform: String,
    files: Vec<String>,
    exec: Vec<String>,
    writable: Vec<String>,
    which: Vec<(String, String)>,
    bundled: String,
    uname: [String; 4],
    rules: Vec<(Vec<String>, Json)>,
    runs: Vec<Json>,
    n: usize,
    minor: i64,
}

impl World {
    fn new(spec: &Json) -> World {
        let root = spec.get("root").map_or(String::new(), s);
        let mut env = vec![
            ("HOME".to_string(), join(&root, "home")),
            ("ONCEMORE_CONFIG".to_string(), join(&root, "config")),
            ("PATH".to_string(), "/usr/bin:/bin".to_string()),
        ];
        if let Some(Json::Obj(items)) = spec.get("env") {
            for (k, v) in items {
                env.retain(|(n, _)| n != k);
                if let Json::Str(v) = v {
                    env.push((k.clone(), v.clone()));
                }
            }
        }
        let list = |k: &str| strings(&spec.get(k).cloned().unwrap_or(Json::Null));
        let which = match spec.get("which") {
            Some(Json::Obj(items)) => items.iter().map(|(k, v)| (k.clone(), s(v))).collect(),
            _ => vec![],
        };
        let u = list("uname");
        let uname = if u.len() == 4 {
            [u[0].clone(), u[1].clone(), u[2].clone(), u[3].clone()]
        } else {
            ["Linux".into(), "6.1".into(), "x86_64".into(), "3.11.9".into()]
        };
        let rules = arr(&spec.get("rules").cloned().unwrap_or(Json::Null))
            .iter()
            .map(|r| (strings(&a(r.as_arr().map_or(&[][..], |v| v), 0)), a(r.as_arr().map_or(&[][..], |v| v), 1)))
            .collect();
        World {
            root,
            env,
            platform: spec.get("platform").and_then(|p| p.as_str()).unwrap_or("linux").to_string(),
            files: list("files"),
            exec: list("exec"),
            writable: list("writable"),
            which,
            bundled: spec
                .get("bundled")
                .and_then(|b| b.as_str())
                .unwrap_or("/Applications/Oncemore.app/Contents/Resources/ffmpeg")
                .to_string(),
            uname,
            rules,
            runs: vec![],
            n: 0,
            minor: spec.get("minor").map_or(13, i),
        }
    }

    fn rule(&self, cmd: &[String]) -> Json {
        let line = cmd.join(" ");
        for (words, answer) in &self.rules {
            if words.iter().all(|w| line.contains(w.as_str())) {
                return answer.clone();
            }
        }
        Json::Obj(vec![])
    }
}

impl settings::Env for World {
    fn getenv(&self, name: &str) -> Option<String> {
        self.env.iter().find(|(k, _)| k == name).map(|(_, v)| v.clone())
    }

    fn platform(&self) -> String {
        self.platform.clone()
    }
}

fn io_json(x: &Io) -> Json {
    match x {
        Io::Inherit => Json::str("inherit"),
        Io::Pipe => Json::str("pipe"),
        Io::DevNull => Json::str("devnull"),
        Io::Stdout => Json::str("stdout"),
        Io::File(p) => obj(vec![("file", Json::str(p))]),
    }
}

fn not_there(p: &str) -> PyErr {
    PyErr {
        kind: "FileNotFoundError".into(),
        message: format!("[Errno 2] No such file or directory: {}", oncemore_core::py::repr_str(p)),
    }
}

fn append(p: &str, data: &[u8]) {
    use std::io::Write;
    if let Ok(mut f) = std::fs::OpenOptions::new().append(true).create(true).open(p) {
        let _ = f.write_all(String::from_utf8_lossy(data).as_bytes());
    }
}

/// "WxH" at the start of `t`, as digits
fn dims(t: &str, sep: char) -> Option<(i64, i64)> {
    let (w, rest) = t.split_once(sep)?;
    let h: String = rest.chars().take_while(char::is_ascii_digit).collect();
    if w.is_empty() || !w.chars().all(|c| c.is_ascii_digit()) || h.is_empty() {
        return None;
    }
    Some((w.parse().ok()?, h.parse().ok()?))
}

/// The size of the gray frame a command draws: the black canvas's, or what
/// its squeeze scales it to.
fn gray_size(cmd: &[String]) -> (i64, i64) {
    let mut size = (0, 0);
    for c in cmd {
        if let Some(rest) = c.strip_prefix("color=c=black:s=") {
            if let Some(d) = dims(rest, 'x') {
                size = d;
            }
        }
    }
    for c in cmd {
        let mut from = 0;
        while let Some(k) = c[from..].find("scale=") {
            let at = from + k + "scale=".len();
            let rest = &c[at..];
            if let Some((w, h)) = dims(rest, ':') {
                let tail = &rest[format!("{w}:{h}").len()..];
                if tail.starts_with(":flags=lanczos,setsar=1") {
                    return (w, h);
                }
            }
            from = at;
        }
    }
    size
}

fn gray(spec: &Json, cmd: &[String]) -> Vec<u8> {
    let (w, h) = gray_size(cmd);
    let mut frame = vec![0u8; (w * h).max(0) as usize];
    for r in arr(&spec.get("rects").cloned().unwrap_or(Json::Null)) {
        let v: Vec<i64> = arr(&r).iter().map(i).collect();
        let (x0, x1) = (v[0].max(0), v[2].min(w));
        for y in v[1].max(0)..v[3].min(h) {
            if x1 > x0 {
                for x in x0..x1 {
                    frame[(y * w + x) as usize] = v[4] as u8;
                }
            }
        }
    }
    if let Some(n) = spec.get("cut") {
        frame.truncate(i(n).max(0) as usize);
    }
    frame
}

fn unhex(t: &str) -> Vec<u8> {
    (0..t.len() / 2).filter_map(|k| u8::from_str_radix(&t[2 * k..2 * k + 2], 16).ok()).collect()
}

impl tools::Host for World {
    fn isfile(&self, p: &str) -> bool {
        self.files.iter().any(|f| f == p) || pyos::isfile(p)
    }

    fn executable(&self, p: &str) -> bool {
        self.exec.iter().any(|f| f == p)
    }

    fn writable(&self, p: &str) -> bool {
        self.writable.iter().any(|f| f == p)
    }

    fn which(&self, name: &str) -> Option<String> {
        self.which.iter().find(|(k, _)| k == name).map(|(_, v)| v.clone())
    }

    fn bundled_dir(&self) -> String {
        self.bundled.clone()
    }

    fn uname(&self) -> [String; 4] {
        self.uname.clone()
    }

    fn spawn(&mut self, sp: &Spawn, each: Option<&mut dyn FnMut(&[u8])>) -> Result<Ran> {
        let env = if sp.env.is_empty() {
            Json::Null
        } else {
            let mut d: Vec<(String, String)> = sp
                .env
                .iter()
                .filter(|(k, v)| settings::Env::getenv(self, k).as_deref() != Some(v.as_str()))
                .cloned()
                .collect();
            d.sort();
            Json::Arr(d.into_iter().map(|(k, v)| Json::Arr(vec![Json::Str(k), Json::Str(v)])).collect())
        };
        let ans = self.rule(&sp.cmd);
        let cwd_bad = sp.cwd.as_deref().is_some_and(|d| !pyos::isdir(d));
        let missing = ans.get("missing").is_some_and(|m| m.truthy());
        let timeout = if cwd_bad || missing { Json::Null } else { sp.timeout.clone().unwrap_or(Json::Null) };
        self.runs.push(obj(vec![
            ("cmd", strs(&sp.cmd)),
            ("cwd", sp.cwd.as_deref().map_or(Json::Null, Json::str)),
            ("env", env),
            ("stdin", io_json(&sp.stdin)),
            ("stdout", io_json(&sp.stdout)),
            ("stderr", io_json(&sp.stderr)),
            ("text", Json::Bool(sp.text)),
            ("timeout", timeout),
        ]));
        if cwd_bad {
            return Err(not_there(sp.cwd.as_deref().unwrap_or("")));
        }
        if missing {
            return Err(not_there(&sp.cmd[0]));
        }
        let last = sp.cmd.last().cloned().unwrap_or_default();
        let abs = oncemore_core::pypath::isabs(&last);
        let placed = abs || sp.cwd.as_deref().is_some_and(|c| !c.is_empty());
        let target = if abs { last.clone() } else { join(sp.cwd.as_deref().unwrap_or(""), &last) };
        if let Some(w) = ans.get("write").filter(|_| placed) {
            if let Ok(f) = std::fs::File::create(&target) {
                match w {
                    Json::Obj(_) => {
                        let _ = f.set_len(w.get("size").map_or(0, i) as u64);
                    }
                    other => {
                        use std::io::Write;
                        let mut f = f;
                        let _ = f.write_all(s(other).as_bytes());
                    }
                }
            }
        }
        let mut out = ans.get("out").map(|o| s(o).into_bytes()).unwrap_or_default();
        let mut err = ans.get("err").map(|o| s(o).into_bytes()).unwrap_or_default();
        if sp.stderr == Io::Stdout {
            out.extend(std::mem::take(&mut err));
        }
        for (dest, data) in [(&sp.stdout, &out), (&sp.stderr, &err)] {
            if let Io::File(p) = dest {
                append(p, data);
            }
        }
        if let Some(h) = ans.get("write_hex").filter(|_| placed) {
            let _ = std::fs::write(&target, unhex(&s(h)));
        }
        let mut out = if sp.stdout == Io::Pipe { out } else { vec![] };
        if let Some(g) = ans.get("gray").filter(|_| sp.stdout == Io::Pipe) {
            out = gray(g, &sp.cmd);
        }
        let err = if sp.stderr == Io::Pipe { err } else { vec![] };
        if let Some(cb) = each {
            if !out.is_empty() {
                cb(&out);
            }
        }
        let timed = ans.get("timeout").is_some_and(|t| t.truthy());
        let rc = if timed && sp.timeout.is_some() { None } else { Some(ans.get("rc").map_or(0, i)) };
        Ok(Ran { rc, out, err, stalled: false })
    }

    fn mkdtemp(&mut self, prefix: &str) -> Result<String> {
        self.n += 1;
        let p = join(&self.root, &format!("{prefix}{}", self.n));
        std::fs::create_dir(&p).map_err(|e| oncemore_core::pypath::os_error(&e, &p))?;
        Ok(p)
    }

    fn monotonic(&self) -> f64 {
        0.0
    }

    fn compensated(&self) -> bool {
        self.minor >= 12
    }

    fn py313(&self) -> bool {
        self.minor >= 13
    }
}

/// Every file (its size and SHA-256, its text when short UTF-8), link
/// (where it points) and folder under root.
fn listing(root: &str) -> Json {
    let mut out: Vec<(String, Json)> = vec![];
    fn walk(root: &str, rel: &str, out: &mut Vec<(String, Json)>) {
        let dir = if rel.is_empty() { root.to_string() } else { join(root, rel) };
        let Ok(rd) = std::fs::read_dir(&dir) else { return };
        for e in rd.flatten() {
            let name = e.file_name().to_string_lossy().into_owned();
            let r = if rel.is_empty() { name.clone() } else { join(rel, &name) };
            let p = join(&dir, &name);
            if std::fs::symlink_metadata(&p).is_ok_and(|m| m.file_type().is_symlink()) {
                let to = std::fs::read_link(&p).map(|t| t.to_string_lossy().into_owned()).unwrap_or_default();
                out.push((r.clone(), Json::Arr(vec![Json::str(&r), Json::Null, Json::str("link"), Json::Str(to)])));
                continue;
            }
            if std::fs::metadata(&p).map(|m| m.is_dir()).unwrap_or(false) {
                out.push((r.clone(), Json::Arr(vec![Json::str(&r), Json::Null, Json::Null, Json::Null])));
                walk(root, &r, out);
            } else {
                let (size, hex) = oncemore_core::sha256::file_size_hex(&p)
                    .unwrap_or_else(|_| (0, oncemore_core::sha256::hex_of(b"")));
                let text = if size <= 4096 {
                    String::from_utf8(std::fs::read(&p).unwrap_or_default()).map_or(Json::Null, Json::Str)
                } else {
                    Json::Null
                };
                out.push((r.clone(), Json::Arr(vec![Json::str(&r), Json::Int(size as i64), Json::Str(hex), text])));
            }
        }
    }
    walk(root, "", &mut out);
    out.sort_by(|x, y| x.0.cmp(&y.0));
    Json::Arr(out.into_iter().map(|(_, v)| v).collect())
}

fn free(v: Json, root: &str) -> Json {
    let text = json::dumps(&v);
    let r = json::dumps(&Json::str(root));
    json::parse(&text.replace(&r[1..r.len() - 1], "{folder}")).unwrap_or(Json::Null)
}

/// fc-list as the case gives it
struct CaseFc {
    spec: Json,
}

impl Fc for CaseFc {
    fn list(&self, _family: &str) -> Option<std::result::Result<String, ()>> {
        if self.spec == Json::Null {
            return None;
        }
        if self.spec.get("error").is_some() {
            return Some(Err(()));
        }
        Some(Ok(self.spec.get("out").and_then(Json::as_str).unwrap_or("").to_string()))
    }
}

// -- the builder's calls ------------------------------------------------------------------

/// _caught, and the characters a font refusal names (`chars`)
fn caught8(r: Result<Json>) -> Json {
    let chars = match &r {
        Err(e) if is_oncemore(&e.kind) => e
            .message
            .split_once("\0\0")
            .and_then(|(_, x)| json::parse(x).ok())
            .and_then(|x| x.get("$chars").and_then(Json::as_str).map(str::to_string)),
        _ => None,
    };
    let mut j = caught(r);
    if let (Some(c), Json::Obj(items)) = (chars, &mut j) {
        items.push(("chars".into(), Json::Arr(c.chars().map(|ch| Json::Str(ch.to_string())).collect())));
    }
    j
}

fn el<'m>(m: &'m Menu, kind: &Json, j: &Json) -> El<'m> {
    if kind.as_str() == Some("text") {
        El::Text(&m.texts[i(j) as usize])
    } else {
        El::Button(&m.buttons[i(j) as usize])
    }
}

fn mask_json(m: &Mask) -> Json {
    Sh::Mask(m.clone()).json()
}

fn canvas_json(c: &Canvas) -> Json {
    let mut h = Sha256::new();
    h.update(&c.pixels);
    let mut counts = [0i64; 256];
    for p in &c.pixels {
        counts[*p as usize] += 1;
    }
    let hist: Vec<Json> =
        (0..256).filter(|v| counts[*v] > 0).map(|v| Json::Arr(vec![Json::Int(v as i64), Json::Int(counts[v])])).collect();
    Json::Arr(vec![Json::Int(c.width), Json::Int(c.height), Json::Str(h.hex()), Json::Arr(hist)])
}

fn keys(v: &Json) -> Vec<(f64, Json, Json, f64)> {
    arr(v).iter().map(|k| (a(&arr(k), 0).f(), a(&arr(k), 1), a(&arr(k), 2), a(&arr(k), 3).f())).collect()
}

fn opt_str(v: &Json) -> Option<&str> {
    v.as_str()
}

/// What the module's small functions make of a menu's objects.
fn model(m: &Menu) -> Json {
    let mut rows = vec![];
    let animates: Vec<Option<&Animate>> =
        m.texts.iter().map(|t| t.animate.as_ref()).chain(m.images.iter().map(|p| p.animate.as_ref())).collect();
    for an in animates {
        let Some(an) = an else {
            rows.push(Json::Null);
            continue;
        };
        let mut r = vec![
            ("progress", Json::Str(menu::progress(an, "t"))),
            ("progress_T", Json::Str(menu::progress(an, "T"))),
        ];
        if an.scale != 1.0 {
            r.push(("growing", Json::Str(menu::growing(an))));
        }
        if let Some(k) = an.keys.as_ref().filter(|k| !k.is_empty()) {
            let mut e = vec![];
            for idx in [1usize, 2] {
                for f in [1.0, 1.185] {
                    e.push(Json::Str(menu::keyed(k, idx, f)));
                }
            }
            r.push(("keyed", Json::Arr(e)));
            let ts = [-1.0, k[0].0, an.start + an.duration / 3.0, an.start + an.duration, 99.0];
            r.push(("opacity", Json::Arr(ts.iter().map(|t| Json::Float(menu::key_opacity(k, *t))).collect())));
        }
        rows.push(obj(r));
    }
    let mut adjust: Vec<Json> = m.images.iter().map(|p| Json::Str(menu::adjust_filter(p.adjust.as_ref(), ","))).collect();
    adjust.push(Json::Str(menu::adjust_filter(m.background_adjust.as_ref(), "")));
    let mut areas = vec![];
    for b in &m.buttons {
        if let Some(ar) = &b.area {
            for st in [1, 3, 6] {
                areas.push(menu::area_shape(ar, st).json());
            }
        }
    }
    let masks: Vec<Json> =
        m.buttons.iter().filter_map(|b| b.thumb.as_ref()).map(|t| Json::Str(menu::mask_filter(&t.mask, i(&t.w), i(&t.h)))).collect();
    let mut colors = vec![m.highlight_color.clone(), m.select_color.clone(), m.normal_color.clone()];
    colors.extend(m.texts.iter().map(|t| t.color.clone()));
    let hex: Vec<Json> = colors.iter().map(|c| caught8(menu::hex(c).map(Json::Str))).collect();
    obj(vec![
        ("animated", Json::Bool(menu::animated(m))),
        ("held", Json::Bool(menu::held_picture(m))),
        ("animate", Json::Arr(rows)),
        ("adjust", Json::Arr(adjust)),
        ("areas", Json::Arr(areas)),
        ("masks", Json::Arr(masks)),
        ("hex", Json::Arr(hex)),
    ])
}

struct Ctx {
    candidates: menu::Candidates,
    env_font: Option<String>,
    root: String,
    assets: HashMap<i64, MenuAssets>,
    progress: Vec<f64>,
}

fn op(b: &mut MenuBuilder, p: &Project, o: &[Json], cx: &mut Ctx, fc: &dyn Fc) -> Result<Json> {
    let x = |k: usize| a(o, k);
    let menus = &p.menus;
    let mi = || &menus[i(&x(1)) as usize];
    let geoms = |g: &[ButtonGeom]| Json::Arr(g.iter().map(ButtonGeom::json).collect());
    Ok(match s(&x(0)).as_str() {
        "menu_text" => Json::Str(menu::menu_text(p)?),
        "places" => strs(&menu::places(p, &s(&x(1)).chars().collect::<Vec<_>>(), &s(&x(2)))?),
        "find_font" => Json::Str(menu::find_font(opt_str(&x(1)), &s(&x(2)), cx.env_font.as_deref(), &cx.candidates)?),
        "disc_font" => {
            Json::Str(menu::disc_font(p, opt_str(&x(1)), &s(&x(2)), cx.env_font.as_deref(), &cx.candidates)?)
        }
        "check_element_fonts" => {
            menu::check_element_fonts(p, opt_str(&x(1)), fc)?;
            Json::Null
        }
        "face_of" => Json::Str(menu::face_of(&s(&x(1)), x(2).truthy(), x(3).truthy(), fc)?),
        "model" => model(mi()),
        "fade_out" => {
            let (v, au) = menu::fade_out_filters(mi(), x(2).f());
            strs(&[v, au])
        }
        "menu_duration" => Json::Float(b.menu_duration(mi())?),
        "font" => Json::Str(b.font()?),
        "face_path" => Json::Str(b.face_path(el(mi(), &x(2), &x(3)))?),
        "font_for" => Json::Str(b.font_for(el(mi(), &x(2), &x(3)))?),
        "layout" => {
            let mut got: Vec<(String, String)> = vec![];
            let collect = x(2).truthy();
            let g = b.layout(mi(), if collect { Some(&mut got) } else { None })?;
            obj(vec![
                ("geoms", geoms(&g)),
                (
                    "overlaps",
                    if collect { Json::Arr(got.iter().map(|(p, q)| strs(&[p, q])).collect()) } else { Json::Null },
                ),
            ])
        }
        "measure" => {
            let m = mi();
            mask_json(&b.measure(&m.id, &m.buttons[i(&x(2)) as usize])?)
        }
        "glyphs" => mask_json(&b.glyphs(&s(&x(4)), &s(&x(5)), el(mi(), &x(2), &x(3)))?),
        "image_box" => {
            let m = mi();
            let (p, q, r) = b.image_box(&m.id, &m.buttons[i(&x(2)) as usize], opt_str(&x(3)))?;
            ints(&[p, q, r])
        }
        "image_mask" => {
            let m = mi();
            mask_json(&b.image_mask(&m.id, &m.buttons[i(&x(2)) as usize], opt_str(&x(3)))?)
        }
        "compose" => {
            let (inputs, graph) = b.compose(mi(), x(2).truthy(), x(3).truthy())?;
            Json::Arr(vec![strs(&inputs), Json::Str(graph)])
        }
        "render_base" => Json::Str(b.render_base(mi())?),
        "prepare" => {
            let at = b.prepare(mi())?;
            let j = at.json();
            cx.assets.insert(i(&x(1)), at);
            j
        }
        "buttons_json" => {
            let at = cx.assets.get(&i(&x(1))).ok_or_else(|| PyErr { kind: "KeyError".into(), message: x(1).to_str() })?;
            Json::Str(b.buttons_json(at)?)
        }
        "encode" => {
            let m = mi();
            let mut at = cx.assets.get(&i(&x(1))).cloned().unwrap_or_else(|| MenuAssets {
                menu_id: m.id.clone(),
                base_png: join(&b.work, "x.base.png"),
                highlight_png: String::new(),
                select_png: String::new(),
                buttons: vec![],
                buttons_json: None,
                mpg: None,
                normal_png: None,
                intro_mpg: None,
            });
            let progress = &mut cx.progress;
            let r = b.encode(m, &mut at, &mut |f| progress.push(f));
            if let Some(kept) = cx.assets.get_mut(&i(&x(1))) {
                // (the Python's assets are changed in place, as far as encode got)
                *kept = at.clone();
            }
            let r = r?;
            obj(vec![("out", Json::Str(r)), ("assets", at.json())])
        }
        "encode_transition" => {
            let progress = &mut cx.progress;
            Json::Str(b.encode_transition(&s(&x(1)), &join(&cx.root, &s(&x(2))), &mut |f| progress.push(f))?)
        }
        "preview" => b.preview(
            mi(),
            &join(&cx.root, &s(&x(2))),
            opt_str(&x(3)),
            &s(&x(4)),
            x(5).truthy(),
            x(6).truthy(),
        )?,
        "key_fade" => Json::Str(b.key_fade(&s(&x(1)), &keys(&x(2)))?),
        "state_canvas" => {
            let m = mi();
            let g = b.layout(m, None)?;
            canvas_json(&b.state_canvas(m, &g, &s(&x(2)), opt_str(&x(3)), x(4).truthy(), x(5).truthy())?)
        }
        "highlight_canvas" => {
            let m = mi();
            let g = b.layout(m, None)?;
            canvas_json(&b.highlight_canvas(&g, opt_str(&x(2)), x(3).truthy(), &|_| 1)?)
        }
        other => {
            return Err(PyErr { kind: "ValueError".into(), message: format!("no op {other}") });
        }
    })
}

fn pure(args: &[Json]) -> Result<Json> {
    let x = |k: usize| a(args, k);
    Ok(match s(&x(0)).as_str() {
        "quote_chars" => {
            let chars: Vec<char> = s(&x(1)).chars().collect();
            Json::Str(menu::quote_chars(&chars, if args.len() > 2 { i(&x(2)) as usize } else { 12 }))
        }
        "short" => Json::Str(menu::short(&s(&x(1)), if args.len() > 2 { i(&x(2)) as usize } else { 30 })),
        "emoji" => Json::Arr(s(&x(1)).chars().map(|c| Json::Bool(menu::emoji(c))).collect()),
        "hex" => Json::Str(menu::hex(&x(1))?),
        "ink_rows" => {
            let g: Vec<u8> = unhex(&s(&x(1)));
            ints(&menu::ink_rows(&g, i(&x(2))))
        }
        "keyed" => Json::Str(menu::keyed(&keys(&x(1)), i(&x(2)) as usize, x(3).f())),
        "key_opacity" => Json::Float(menu::key_opacity(&keys(&x(1)), x(2).f())),
        "mask_filter" => Json::Str(menu::mask_filter(&x(1), i(&x(2)), i(&x(3)))),
        other => return Err(PyErr { kind: "ValueError".into(), message: format!("no function {other}") }),
    })
}

type Built<'a> = &'a dyn Fn(&Json, &Json) -> Result<std::result::Result<Box<Project>, Json>>;

fn build(args: &[Json], built: Built) -> Result<Json> {
    let (spec, files, data, facts, opts, ops) = (a(args, 0), a(args, 1), a(args, 2), a(args, 3), a(args, 4), a(args, 5));
    let mut w = World::new(&spec);
    write_files(&w.root, &files)?;
    let p = match built(&data, &facts)? {
        Ok(p) => p,
        Err(j) => return Ok(j),
    };
    let fc = CaseFc { spec: opts.get("fc").cloned().unwrap_or(Json::Null) };
    let mut cx = Ctx {
        candidates: strings(&opts.get("candidates").cloned().unwrap_or(Json::Null)).into(),
        env_font: settings::Env::getenv(&w, "ONCEMORE_FONT"),
        root: w.root.clone(),
        assets: HashMap::new(),
        progress: vec![],
    };
    let mut results = vec![];
    let mut warned = vec![];
    {
        let mut t = Tools::new(&mut w);
        let reporter = opts.get("reporter").is_some_and(Json::truthy);
        let font = opts.get("font").and_then(Json::as_str).map(str::to_string);
        let work = join(&cx.root, "work");
        match MenuBuilder::new(&p, &work, reporter, font.as_deref(), &mut t, &fc, cx.candidates.clone()) {
            Ok(mut b) => {
                if let Some(ns) = opts.get("nav_scale") {
                    b.nav_scale = (a(&arr(ns), 0).f(), a(&arr(ns), 1).f());
                }
                if let Some(l) = opts.get("longest") {
                    b.longest = if *l == Json::Null { None } else { Some(l.f()) };
                }
                for o in arr(&ops) {
                    results.push(caught8(op(&mut b, &p, &arr(&o), &mut cx, &fc)));
                }
                warned = b.warnings.take().unwrap_or_default();
            }
            Err(e) => results.push(caught8(Err(e))),
        }
    }
    let out = obj(vec![
        ("result", Json::Arr(results)),
        ("runs", Json::Arr(std::mem::take(&mut w.runs))),
        ("files", listing(&w.root)),
        ("warnings", strs(&warned)),
        ("progress", Json::Arr(cx.progress.iter().map(|f| Json::Float(*f)).collect())),
    ]);
    let mut out = free(out, &w.root);
    if let Some(f) = opts.get("fonts").and_then(Json::as_str).filter(|f| !f.is_empty()) {
        out = free(out, f);
    }
    Ok(out)
}

pub fn call(f: &str, args: &[Json], built: Built) -> Result<Json> {
    match f {
        "menu.pure" => pure(args),
        "menu.build" => build(args, built),
        _ => Err(PyErr { kind: "KeyError".into(), message: format!("'{f}'") }),
    }
}
