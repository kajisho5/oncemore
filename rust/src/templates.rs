//! oncemore.templates: the built-in menu templates, a menu object made
//! for a project's titles, chapter menus, playlists and streams.

use crate::errors::{key_error, raise, value_error, Result};
use crate::json::{self, Json};
use crate::labels::py_sum;
use crate::py::{self, repr_str};
use crate::unicode;

pub const SAFE_X: i64 = 84;
pub const TEMPLATES: [&str; 4] = ["classic", "banner", "minimal", "setup"];

fn upper(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        unicode::push_upper(c, &mut out);
    }
    out
}

fn lower(s: &str) -> String {
    let mut out = String::new();
    for c in s.chars() {
        unicode::push_lower(c, &mut out);
    }
    out
}

fn take(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}

fn text<'a>(v: &'a Json, what: &str) -> Result<&'a str> {
    match v {
        Json::Str(s) => Ok(s),
        _ => raise("NotPorted", format!("{what} that is not a str")),
    }
}

fn list<'a>(v: Option<&'a Json>) -> Result<&'a [Json]> {
    match v {
        None => Ok(&[]),
        Some(Json::Arr(a)) => Ok(a),
        Some(_) => raise("NotPorted", "a list that is not a list"),
    }
}

/// (t.get("name") or t["id"])
fn name_or_id(t: &Json) -> Result<String> {
    match t.get("name") {
        Some(n) if n.truthy() => Ok(text(n, "a name")?.to_string()),
        _ => match t.get("id") {
            Some(i) => Ok(text(i, "an id")?.to_string()),
            None => key_error(&Json::str("id")),
        },
    }
}

fn id_of(t: &Json) -> Result<String> {
    match t.get("id") {
        Some(i) => Ok(i.to_str()),
        None => key_error(&Json::str("id")),
    }
}

fn entries(project: &Json) -> Result<Vec<(String, String)>> {
    let titles = list(project.get("titles"))?;
    let mut out = vec![];
    if titles.len() > 1 {
        out.push(("PLAY ALL".to_string(), "playall".to_string()));
    }
    for t in titles.iter().take(6) {
        out.push((take(&upper(&name_or_id(t)?), 24), format!("title:{}", id_of(t)?)));
    }
    for t in titles {
        let Some(cm) = t.get("auto_chapter_menu").filter(|c| c.truthy()) else {
            continue;
        };
        let mid = match cm {
            Json::Obj(_) => cm.get("id").filter(|i| i.truthy()).map(Json::to_str),
            _ => None,
        };
        let mid = match mid {
            Some(m) => m,
            None => format!("chapters_{}", id_of(t)?),
        };
        let label = if titles.len() == 1 {
            "SCENES".to_string()
        } else {
            take(&format!("SCENES: {}", upper(&name_or_id(t)?)), 24)
        };
        out.push((label, format!("menu:{mid}")));
    }
    for pl in list(project.get("playlists"))?.iter().take(3) {
        out.push((
            take(&upper(&name_or_id(pl)?), 24),
            format!("playlist:{}", id_of(pl)?),
        ));
    }
    if out.is_empty() {
        out.push(("PLAY".into(), "stop".into()));
    }
    out.truncate(8);
    Ok(out)
}

fn em(c: char) -> f64 {
    if unicode::wide(c) {
        1.0
    } else {
        0.62
    }
}

fn ems(label: &str, compensated: bool) -> f64 {
    py_sum(label.chars().map(em), compensated)
}

fn rstrip(s: &str) -> &str {
    s.trim_end_matches(unicode::space)
}

fn fit(label: &str, width: f64, size: i64, compensated: bool) -> String {
    let chars: Vec<char> = label.chars().collect();
    let size_f = size as f64;
    if chars.iter().all(|&c| em(c) < 1.0) {
        let n = 3.max((width / (size_f * 0.62)).trunc() as i64) as usize;
        if chars.len() <= n {
            return label.to_string();
        }
        let head: String = chars[..n - 3].iter().collect();
        return format!("{}...", rstrip(&head));
    }
    if ems(label, compensated) * size_f <= width {
        return label.to_string();
    }
    let room = width / size_f - 3.0 * 0.62;
    let (mut used, mut n) = (0.0f64, 0usize);
    while n < chars.len() && used + em(chars[n]) <= room + 1e-9 {
        used += em(chars[n]);
        n += 1;
    }
    let head: String = chars[..n].iter().collect();
    format!("{}...", rstrip(&head))
}

fn heading(label: &str, width: f64, mut size: i64, compensated: bool) -> i64 {
    while size > 20 && ems(label, compensated) * size as f64 > width {
        size -= 2;
    }
    size
}

fn row_size(dy: i64, largest: i64) -> i64 {
    16.max(largest.min(dy - 18))
}

fn ascii_id(s: &str) -> String {
    take(
        &lower(s)
            .chars()
            .filter(|c| c.is_ascii_alphanumeric())
            .collect::<String>(),
        20,
    )
}

type Button = Vec<(String, Json)>;

fn buttons(entries: &[(String, String)], x: i64, y0: i64, dy: i64, size: i64) -> Vec<Button> {
    let mut used: Vec<String> = vec![];
    let mut out = vec![];
    for (k, (label, action)) in entries.iter().enumerate() {
        let mut bid = ascii_id(label);
        if bid.is_empty() {
            bid = ascii_id(action);
        }
        if bid.is_empty() {
            bid = "button".into();
        }
        while used.contains(&bid) {
            bid.push('2');
        }
        used.push(bid.clone());
        out.push(vec![
            ("id".into(), Json::Str(bid)),
            ("label".into(), Json::str(label)),
            ("x".into(), Json::Int(x)),
            ("y".into(), Json::Int(y0 + k as i64 * dy)),
            ("action".into(), Json::str(action)),
            ("size".into(), Json::Int(size)),
        ]);
    }
    out
}

fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn r(x: f64) -> i64 {
    py::round_i(x)
}

fn label_of(b: &Button) -> String {
    b.iter()
        .find(|(k, _)| k == "label")
        .unwrap()
        .1
        .as_str()
        .unwrap()
        .to_string()
}

/// make_menu(template, project, menu_id, back). `compensated`: sum() of
/// floats as Python 3.12 and later add them.
pub fn make_menu(
    template: &str,
    project: &Json,
    menu_id: &Json,
    back: &Json,
    compensated: bool,
) -> Result<Json> {
    if !TEMPLATES.contains(&template) {
        return value_error(format!("unknown template {}", repr_str(template)));
    }
    let Some(disc) = project.get("disc") else {
        return key_error(&Json::str("disc"));
    };
    let standard = disc
        .get("standard")
        .ok_or(())
        .or_else(|_| key_error(&Json::str("standard")))?;
    let height = match standard.as_str() {
        Some("NTSC") => 480.0,
        Some("PAL") => 576.0,
        _ => return key_error(standard),
    };
    let k = height / 480.0;
    let label = match disc.get("label") {
        None => "MY DISC".to_string(),
        Some(l) => text(l, "a label")?.replace('_', " "),
    };
    let wide = if disc.get("aspect").and_then(Json::as_str) == Some("4:3") {
        4.0 / 3.0
    } else {
        1.0
    };
    let entries = entries(project)?;
    let mut menu = vec![
        ("id".to_string(), menu_id.clone()),
        ("background_color".to_string(), Json::str("#101820")),
        ("highlight_color".to_string(), Json::str("#FFD400")),
        ("select_color".to_string(), Json::str("#FF5A00")),
    ];
    let full = (720 - 2 * SAFE_X) as f64 / wide;
    let refit = |bs: Vec<Button>, width: f64| -> Vec<Json> {
        bs.into_iter()
            .map(|mut b| {
                let size = b.iter().find(|(k, _)| k == "size").unwrap().1.clone();
                let size = if let Json::Int(s) = size { s } else { 0 };
                let l = fit(&label_of(&b), width, size, compensated);
                json::set(&mut b, "label", Json::Str(l));
                Json::Obj(b)
            })
            .collect()
    };
    let mut set = |key: &str, v: Json| json::set(&mut menu, key, v);
    match template {
        "classic" => {
            let n = entries.len() as i64;
            let mut dy = r(52f64.min(280.0 / n.max(1) as f64) * k);
            dy += dy.rem_euclid(2);
            let top = r(150.0 * k);
            set("background_color", Json::str("#0B1A2E"));
            set(
                "shapes",
                Json::Arr(vec![
                    obj(vec![
                        ("x", Json::Int(60)),
                        ("y", Json::Int(top - r(20.0 * k))),
                        ("w", Json::Int(330)),
                        ("h", Json::Int(n * dy + r(30.0 * k))),
                        ("color", Json::str("#00000099")),
                    ]),
                    obj(vec![
                        ("x", Json::Int(60)),
                        ("y", Json::Int(r(118.0 * k))),
                        ("w", Json::Int(330)),
                        ("h", Json::Int(4)),
                        ("color", Json::str("#FFD400")),
                    ]),
                ]),
            );
            set(
                "texts",
                Json::Arr(vec![obj(vec![
                    ("text", Json::str(&label)),
                    ("x", Json::Int(SAFE_X)),
                    ("y", Json::Int(r(60.0 * k))),
                    ("size", Json::Int(heading(&label, full, 44, compensated))),
                    ("shadow", Json::str("#000000AA")),
                ])]),
            );
            let bs = buttons(&entries, 84, top, dy, row_size(dy, 30));
            set("buttons", Json::Arr(refit(bs, 290.0 / wide)));
        }
        "banner" => {
            let y = r(392.0 * k);
            let five = &entries[..entries.len().min(5)];
            let n = five.len() as i64;
            let step = (720 - 2 * SAFE_X).div_euclid(n.max(1));
            let mut bs = buttons(five, 0, y, 0, 22);
            for (j, b) in bs.iter_mut().enumerate() {
                json::set(b, "x", Json::Int(SAFE_X + j as i64 * step));
                let l = fit(&label_of(b), (step - 24) as f64 / wide, 22, compensated);
                json::set(b, "label", Json::Str(l));
            }
            set("background_color", Json::str("#151515"));
            set(
                "shapes",
                Json::Arr(vec![obj(vec![
                    ("x", Json::Int(0)),
                    ("y", Json::Int(y - r(18.0 * k))),
                    ("w", Json::Int(720)),
                    ("h", Json::Int(r(64.0 * k))),
                    ("color", Json::str("#000000B3")),
                ])]),
            );
            set(
                "texts",
                Json::Arr(vec![obj(vec![
                    ("text", Json::str(&label)),
                    ("x", Json::Int(SAFE_X)),
                    ("y", Json::Int(r(70.0 * k))),
                    ("size", Json::Int(heading(&label, full, 52, compensated))),
                    ("outline", Json::str("#000000")),
                    ("outline_width", Json::Int(3)),
                ])]),
            );
            set("buttons", Json::Arr(bs.into_iter().map(Json::Obj).collect()));
        }
        "minimal" => {
            let mut dy = r(48f64.min(240.0 / entries.len() as f64) * k);
            dy += dy.rem_euclid(2);
            set("background_color", Json::str("#000000"));
            set(
                "texts",
                Json::Arr(vec![obj(vec![
                    ("text", Json::str(&label)),
                    ("x", Json::Int(200)),
                    ("y", Json::Int(r(110.0 * k))),
                    (
                        "size",
                        Json::Int(heading(
                            &label,
                            (720 - SAFE_X - 200) as f64 / wide,
                            48,
                            compensated,
                        )),
                    ),
                ])]),
            );
            let bs = buttons(&entries, 290, r(190.0 * k), dy, row_size(dy, 28));
            set(
                "buttons",
                Json::Arr(refit(bs, (720 - SAFE_X - 290) as f64 / wide)),
            );
        }
        _ => {
            let titles = list(project.get("titles"))?;
            let count = |key: &str| -> Result<Vec<usize>> {
                titles.iter().map(|t| Ok(list(t.get(key))?.len())).collect()
            };
            let n_audio = count("audio_tracks")?.into_iter().chain([1]).max().unwrap();
            let n_subs = count("subtitles")?.into_iter().chain([0]).max().unwrap();
            let mut es: Vec<(String, String)> = (1..=n_audio)
                .map(|a| (format!("AUDIO {a}"), format!("audio:{a}")))
                .collect();
            es.extend((1..=n_subs).map(|s| (format!("SUBTITLES {s}"), format!("subtitle:{s}"))));
            if n_subs > 0 {
                es.push(("SUBTITLES OFF".into(), "subtitle:off".into()));
            }
            let back = if back.truthy() {
                text(back, "a back action")?.to_string()
            } else {
                "stop".into()
            };
            es.push(("BACK".into(), back));
            let mut dy = r(46f64.min(320.0 / es.len() as f64) * k);
            dy += dy.rem_euclid(2);
            set("background_color", Json::str("#1A1026"));
            set(
                "texts",
                Json::Arr(vec![obj(vec![
                    ("text", Json::str("SETUP")),
                    ("x", Json::Int(80)),
                    ("y", Json::Int(r(50.0 * k))),
                    ("size", Json::Int(40)),
                ])]),
            );
            let bs = buttons(&es, 100, r(130.0 * k), dy, row_size(dy, 26));
            set("buttons", Json::Arr(bs.into_iter().map(Json::Obj).collect()));
        }
    }
    Ok(Json::Obj(menu))
}
