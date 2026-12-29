//! The report: what was tried and what came of it, as JSON for the page, the command line and the assistant, and as one
//! HTML file to keep or send.

use super::judge::{Judged, Shown};
use super::walk::{Spot, Walked};
use super::words::{clock, say, Item, Names, Say, Weight};
use crate::json::Json;

/// The checker's own version: a report of another is not shown for a disc.
pub const VERSION: i64 = 1;

macro_rules! obj {
    ($($k:literal: $v:expr),* $(,)?) => { Json::Obj(vec![$(($k.to_string(), $v)),*]) };
}

/// A menu as the disc has it.
pub struct MenuShown {
    pub id: String,
    pub name: Say,
    /// the picture's key
    pub picture: Option<String>,
    /// (button, x, y, width, height in percent of the picture)
    pub buttons: Vec<(String, [f64; 4])>,
}

/// Everything a report is made from.
pub struct Whole<'a> {
    pub path: &'a str,
    pub kind: &'static str,
    pub kind_name: String,
    pub size: u64,
    pub names: &'a Names,
    pub compared: bool,
    pub walked: Walked,
    pub judged: Judged,
    pub menus: Vec<MenuShown>,
    pub first: Spot,
    /// the pictures that are there
    pub pictures: Vec<String>,
}

fn text(s: &str) -> Json {
    Json::str(s)
}

fn num(v: f64) -> Json {
    Json::Float((v * 1000.0).round() / 1000.0)
}

fn list(items: &[&Item]) -> Json {
    Json::Arr(items.iter().map(|i| obj! {"code": text(i.code), "say": i.say.json(), "at": i.at.json()}).collect())
}

fn title(t: &Shown, has: &dyn Fn(String) -> Json) -> Json {
    let says = |v: &[Say]| Json::Arr(v.iter().map(Say::json).collect());
    obj! {
        "id": t.id.as_deref().map_or(Json::Null, text),
        "name": t.name.json(),
        "number": Json::Int(t.number as i64),
        "length": num(t.length),
        "length_text": text(&clock(t.length)),
        "wanted": t.wanted.map_or(Json::Null, num),
        "wanted_text": t.wanted.map_or(Json::Null, |w| text(&clock(w))),
        "chapters": Json::Arr(t.chapters.iter().enumerate().map(|(k, c)| obj! {
            "at": num(*c), "text": text(&clock(*c)), "picture": has(format!("t{}-c{}", t.number, k + 1)),
        }).collect()),
        "sounds": says(&t.sounds),
        "subtitles": says(&t.subtitles),
        "angles": Json::Int(t.angles as i64),
        "busiest": t.busiest.map_or(Json::Null, |(at, rate)| obj! {"at": text(&clock(at)), "mbit": num(rate)}),
        "last_picture": has(format!("t{}-last", t.number)),
    }
}

pub fn count(n: usize, one: &str, many: &str) -> String {
    format!("{n} {}", if n == 1 { one } else { many })
}

/// How a report ends. `burned`: a burned disc was held against its image.
pub fn end_of(faults: bool, burned: bool) -> Say {
    match (faults, burned) {
        (true, true) => say("The disc was burned badly, or it is dirty or scratched. Clean it and try again, or burn another one from the image: the image is not at fault.",
                            "書き込みがうまくいかなかったか、ディスクに汚れや傷があります。拭いてからもう一度試すか、イメージからもう 1 枚書き込んでください。イメージに問題はありません。"),
        (true, false) => say("This is a mistake of oncemore or damage to the disc, not a mistake of yours. Save the report, and send it with the project file. Building again with \"Encode everything again\" ticked may put it right.",
                             "これは oncemore の誤りか、ディスクの傷みによるもので、操作の誤りではありません。結果を保存し、プロジェクトのファイルといっしょに送ってください。「すべてエンコードし直す」に印を付けて、もう一度ビルドすると直ることがあります。"),
        _ => say("Nothing wrong was found in what was looked at. What was not looked at is listed below. A player may still behave in its own way: try the first disc in yours.",
                 "調べた範囲では問題は見つかりませんでした。見ていないものは下にあります。プレーヤーによって動きが違うことがあるので、最初の 1 枚はお使いのプレーヤーで試してください。"),
    }
}

/// A report that says nothing yet.
pub fn empty(path: &str, kind: super::files::Kind) -> Json {
    let dvd = kind == super::files::Kind::Dvd;
    Whole {
        path, kind: if dvd { "dvd" } else { "bluray" }, kind_name: (if dvd { "DVD" } else { "Blu-ray" }).into(), size: 0, names: &Names::default(),
        compared: false, walked: Default::default(), judged: Default::default(), menus: vec![], first: Spot::Stopped, pictures: vec![],
    }.json(false)
}

impl Whole<'_> {
    pub fn json(&self, manual: bool) -> Json {
        let all: Vec<&Item> = self.judged.items.iter().chain(&self.walked.items).collect();
        let of = |w: Weight| all.iter().filter(|i| i.weight == w).copied().collect::<Vec<_>>();
        let (faults, notes, unseen) = (of(Weight::Fault), of(Weight::Note), of(Weight::Unseen));
        let has = |k: String| if self.pictures.contains(&k) { Json::Str(k) } else { Json::Null };
        let (places, titles) = (self.walked.places.len(), self.judged.titles.len());
        // Keep the individual codes and the burn gate. Differences against a
        // project can also be the result of choosing another revision.
        let differences = manual && self.compared && !faults.is_empty() && faults.iter().all(|item| matches!(item.code,
            "try_length" | "try_wrong_film" | "try_wrong_place" | "try_wrong_light" | "try_wrong_stream" | "try_missing_track" | "try_no_place"));
        let line = if differences {
            let n = faults.len();
            say(format!("Project differences found ({n})."), format!("比較したプロジェクトとの差が {n} 件あります。"))
        } else if faults.is_empty() {
            say(format!("The disc was tried: {} pressed, {} read to the end.", count(places, "button or chapter", "buttons and chapters"), count(titles, "title", "titles")),
                format!("ディスクを試しました。ボタンとチャプター {places} か所を押し、タイトル {titles} 本を最後まで読みました。"))
        } else {
            let n = faults.len();
            say(format!("{} found on the disc.", count(n, "fault was", "faults were")), format!("ディスクに問題が {n} 件見つかりました。"))
        };
        let end = if differences {
            say("Check which version of the project you selected. Try the disc alone to check readability.",
                "比較元のプロジェクトの版を確認してください。読み取り状態はディスク単体で検査できます。")
        } else { end_of(!faults.is_empty(), false) };
        let menus = self.menus.iter().map(|m| {
            let buttons = m.buttons.iter().map(|(id, r)| {
                let came = self.walked.buttons.get(&(m.id.clone(), id.clone()));
                obj! {
                    "id": text(id), "label": text(&self.names.button(&m.id, id)),
                    "x": num(r[0]), "y": num(r[1]), "w": num(r[2]), "h": num(r[3]),
                    "came": came.map_or(Json::Null, |c| c.0.json()),
                    "state": text(match came { None => "unpressed", Some((_, true)) => "right", _ => "wrong" }),
                }
            }).collect();
            obj! {"id": text(&m.id), "name": m.name.json(), "picture": m.picture.clone().map_or(Json::Null, has), "buttons": Json::Arr(buttons)}
        }).collect();
        obj! {
            "version": Json::Int(VERSION),
            "path": text(self.path),
            "kind": text(self.kind),
            "kind_name": text(&self.kind_name),
            "size": Json::Int(self.size as i64),
            "compared": Json::Bool(self.compared),
            "counts": obj! {
                "faults": Json::Int(faults.len() as i64), "notes": Json::Int(notes.len() as i64), "places": Json::Int(places as i64),
                "titles": Json::Int(titles as i64), "keys": Json::Int(self.walked.keys as i64),
            },
            "line": line.json(),
            "end": end.json(),
            "first": self.names.spot(&self.first).json(),
            "first_picture": match &self.first {
                Spot::Menu { id, .. } => self.menus.iter().find(|m| m.id == *id).and_then(|m| m.picture.clone()).map_or(Json::Null, has),
                Spot::Title { id, chapter } => self.judged.titles.iter()
                    .find(|t| t.id.as_deref().unwrap_or(&t.number.to_string()) == id)
                    .map_or(Json::Null, |t| has(format!("t{}-c{}", t.number, chapter.max(&1)))),
                _ => Json::Null,
            },
            "faults": list(&faults),
            "notes": list(&notes),
            "unseen": list(&unseen),
            "menus": Json::Arr(menus),
            "titles": Json::Arr(self.judged.titles.iter().map(|t| title(t, &has)).collect()),
            "disc": Json::Arr(self.judged.disc.iter().map(|(k, v)| obj! {"name": k.json(), "value": v.json()}).collect()),
        }
    }
}

/// A sentence of a report in one language.
pub fn said(v: Option<&Json>, lang: &str) -> String {
    let k = if lang.starts_with("ja") { "ja" } else { "en" };
    v.and_then(|v| v.get(k)).and_then(Json::as_str).unwrap_or("").to_string()
}

fn items<'j>(r: &'j Json, k: &str) -> &'j [Json] {
    r.get(k).and_then(Json::as_arr).map_or(&[], |v| v)
}

pub fn faults(r: &Json) -> i64 {
    r.get("counts").and_then(|c| c.get("faults")).map_or(0, |v| v.f() as i64)
}

/// The report as lines of text.
pub fn lines(r: &Json, lang: &str) -> String {
    let ja = lang.starts_with("ja");
    let mut out = vec![said(r.get("line"), lang)];
    if let Some(source) = r.get("comparison") {
        out.push(said(Some(source), lang));
    }
    let mut part = |head: &str, k: &str| {
        if !items(r, k).is_empty() {
            out.push(head.to_string());
            out.extend(items(r, k).iter().map(|i| format!("  - {}", said(i.get("say"), lang))));
        }
    };
    part(if ja { "問題" } else { "Faults" }, "faults");
    part(if ja { "お知らせ" } else { "Notes" }, "notes");
    part(if ja { "見ていないもの" } else { "Not looked at" }, "unseen");
    out.push(said(r.get("end"), lang));
    out.join("\n")
}

fn esc(s: &str) -> String {
    s.replace('&', "&amp;").replace('<', "&lt;").replace('>', "&gt;").replace('"', "&quot;")
}

/// One HTML file with its pictures inside. `folder` holds the pictures.
pub fn html(r: &Json, folder: &str, lang: &str) -> String {
    let ja = lang.starts_with("ja");
    let w = |en: &'static str, j: &'static str| if ja { j } else { en };
    let mut o = String::new();
    let picture = |k: Option<&Json>, alt: &str| -> String {
        let Some(k) = k.and_then(Json::as_str) else { return String::new() };
        match std::fs::read(format!("{folder}/{k}.jpg")) {
            Ok(d) => format!("<img alt=\"{}\" src=\"data:image/jpeg;base64,{}\">", esc(alt), crate::gui::run::base64(&d)),
            Err(_) => String::new(),
        }
    };
    let name = r.get("path").and_then(Json::as_str).map(|p| p.rsplit('/').next().unwrap_or(p).to_string()).unwrap_or_default();
    o += &format!("<!doctype html>\n<html lang=\"{}\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\"><title>{} - {}</title>\n<style>\n\
        :root{{color-scheme:light dark}}body{{font:15px/1.6 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}}\
        img{{display:block;width:100%;height:auto}}.row{{display:grid;grid-template-columns:repeat(auto-fill,minmax(11rem,1fr));gap:1rem}}figure{{margin:0}}\
        .menu{{position:relative;max-width:40rem;background:#0002}}.menu:not(:has(img)){{aspect-ratio:16/9}}.menu span{{position:absolute;border:2px solid #1a7f37;font-size:11px;overflow:hidden;box-sizing:border-box}}\
        .menu .wrong{{border:3px double #c62828}}.menu .unpressed{{border-style:dotted;border-color:#777}}\
        .faults{{border-left:4px solid #c62828;padding-left:1rem}}table{{border-collapse:collapse}}td,th{{text-align:left;padding:.2rem .8rem .2rem 0;vertical-align:top}}\n</style></head><body>\n",
        w("en", "ja"), esc(w("What was tried", "試した結果")), esc(&name));
    o += &format!("<h1>{}</h1>\n<p>{}</p>\n<p><strong>{}</strong></p>\n", esc(w("What was tried", "試した結果")), esc(&name), esc(&said(r.get("line"), lang)));
    if let Some(source) = r.get("comparison") {
        o += &format!("<p>{}</p>\n", esc(&said(Some(source), lang)));
    }
    let part = |head: &str, k: &str| -> String {
        if items(r, k).is_empty() {
            return String::new();
        }
        let li: String = items(r, k).iter().map(|i| format!("<li>{}</li>\n", esc(&said(i.get("say"), lang)))).collect();
        format!("<section class=\"{k}\"><h2>{}</h2>\n<ul>\n{li}</ul></section>\n", esc(head))
    };
    o += &part(w("Faults", "問題"), "faults");
    o += &format!("<p>{}</p>\n", esc(&said(r.get("end"), lang)));
    o += &format!("<h2>{}</h2>\n<figure style=\"max-width:24rem\">{}<figcaption>{}</figcaption></figure>\n", esc(w("What starts first", "最初に出るもの")),
                  picture(r.get("first_picture"), &said(r.get("first"), lang)), esc(&super::words::capital(&said(r.get("first"), lang))));
    if !items(r, "menus").is_empty() {
        o += &format!("<h2>{}</h2>\n", esc(w("Menus", "メニュー")));
    }
    for m in items(r, "menus") {
        let name = said(m.get("name"), lang);
        o += &format!("<h3>{}</h3>\n<div class=\"menu\">{}", esc(&name), picture(m.get("picture"), &name));
        let mut table = String::new();
        for b in items(m, "buttons") {
            let g = |k: &str| b.get(k).map_or(0.0, Json::f);
            let label = b.get("label").map(Json::to_str).unwrap_or_default();
            let state = b.get("state").map(Json::to_str).unwrap_or_default();
            o += &format!("<span class=\"{state}\" style=\"left:{}%;top:{}%;width:{}%;height:{}%\"></span>", g("x"), g("y"), g("w"), g("h"));
            let how = match state.as_str() { "right" => w("right", "正しい"), "wrong" => w("fault", "問題"), _ => w("not pressed", "押していません") };
            table += &format!("<tr><td>{}</td><td>{}</td><td>{how}</td></tr>\n", esc(&label), esc(&said(b.get("came"), lang)));
        }
        o += &format!("</div>\n<table><tr><th>{}</th><th>{}</th><th></th></tr>\n{table}</table>\n", w("Button", "ボタン"), w("What came", "出たもの"));
    }
    if !items(r, "titles").is_empty() {
        o += &format!("<h2>{}</h2>\n", esc(w("Titles", "タイトル")));
    }
    for t in items(r, "titles") {
        o += &format!("<h3>{}</h3>\n<table>\n", esc(&super::words::capital(&said(t.get("name"), lang))));
        let mut row = |k: &str, v: String| {
            if !v.is_empty() {
                o += &format!("<tr><th>{}</th><td>{}</td></tr>\n", esc(k), esc(&v));
            }
        };
        let g = |k: &str| t.get(k).and_then(Json::as_str).unwrap_or("").to_string();
        let join = |k: &str| items(t, k).iter().map(|s| said(Some(s), lang)).collect::<Vec<_>>().join(w(", ", "、"));
        row(w("Length on the disc", "ディスクでの長さ"), g("length_text"));
        row(w("Length in the project", "プロジェクトでの長さ"), g("wanted_text"));
        row(w("Chapters", "チャプター"), items(t, "chapters").len().to_string());
        row(w("Sound", "音声"), join("sounds"));
        row(w("Subtitles", "字幕"), join("subtitles"));
        if let Some(b) = t.get("busiest").filter(|b| b.truthy()) {
            row(w("Busiest moment", "データが最も多い場面"), format!("{} ({:.1} Mbit/s)", b.get("at").map(Json::to_str).unwrap_or_default(), b.get("mbit").map_or(0.0, Json::f)));
        }
        o += "</table>\n<div class=\"row\">\n";
        for (k, c) in items(t, "chapters").iter().enumerate() {
            let p = picture(c.get("picture"), "");
            if !p.is_empty() {
                o += &format!("<figure>{p}<figcaption>{} {} ({})</figcaption></figure>\n", w("Chapter", "チャプター"), k + 1, c.get("text").map(Json::to_str).unwrap_or_default());
            }
        }
        let p = picture(t.get("last_picture"), "");
        if !p.is_empty() {
            o += &format!("<figure>{p}<figcaption>{}</figcaption></figure>\n", w("Last picture", "最後の映像"));
        }
        o += "</div>\n";
    }
    o += &format!("<h2>{}</h2>\n<table>\n", esc(w("The disc", "ディスク")));
    for d in items(r, "disc") {
        o += &format!("<tr><th>{}</th><td>{}</td></tr>\n", esc(&said(d.get("name"), lang)), esc(&said(d.get("value"), lang)));
    }
    o += "</table>\n";
    o += &part(w("Notes", "お知らせ"), "notes");
    o += &part(w("Not looked at", "見ていないもの"), "unseen");
    o + "</body></html>\n"
}
