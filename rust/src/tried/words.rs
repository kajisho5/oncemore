//! What the check says, in both languages. The page, the command line, the assistant and the saved report show these
//! words as they are, so each is written once.

use super::walk::{Press, Spot};
use crate::json::Json;

/// The same in English and in Japanese.
#[derive(Clone, Debug, PartialEq, Eq, Hash, Default)]
pub struct Say {
    pub en: String,
    pub ja: String,
}

pub fn say(en: impl Into<String>, ja: impl Into<String>) -> Say {
    Say { en: en.into(), ja: ja.into() }
}

impl Say {
    pub fn json(&self) -> Json {
        Json::Obj(vec![("en".into(), Json::str(&self.en)), ("ja".into(), Json::str(&self.ja))])
    }

    pub fn same(s: impl Into<String>) -> Say {
        let s = s.into();
        Say { en: s.clone(), ja: s }
    }

    pub fn of(&self, lang: &str) -> &str {
        if lang.starts_with("ja") { &self.ja } else { &self.en }
    }
}

/// Fault: it stops a burn. Note: worth knowing. Unseen: not looked at, and why.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Weight {
    Fault,
    Note,
    Unseen,
}

/// What a finding speaks of, for the page to open it.
#[derive(Clone, Debug, PartialEq, Eq, Hash, Default)]
pub struct Where {
    pub menu: Option<String>,
    pub button: Option<String>,
    pub title: Option<String>,
    pub chapter: Option<i64>,
}

impl Where {
    pub fn title(id: &str) -> Where {
        Where { title: Some(id.into()), ..Default::default() }
    }

    pub fn menu(id: &str) -> Where {
        Where { menu: Some(id.into()), ..Default::default() }
    }

    pub fn json(&self) -> Json {
        let mut v = vec![];
        for (k, x) in [("menu", &self.menu), ("button", &self.button), ("title", &self.title)] {
            if let Some(x) = x {
                v.push((k.to_string(), Json::str(x)));
            }
        }
        if let Some(c) = self.chapter {
            v.push(("chapter".into(), Json::Int(c)));
        }
        Json::Obj(v)
    }
}

/// One thing found.
#[derive(Clone, Debug, PartialEq)]
pub struct Item {
    pub code: &'static str,
    pub weight: Weight,
    pub at: Where,
    pub say: Say,
}

/// The names of the project's things, for the sentences.
#[derive(Clone, Default)]
pub struct Names {
    pub titles: Vec<(String, Say)>,
    pub menus: Vec<(String, Vec<(String, String)>)>,
}

impl Names {
    pub fn title(&self, id: &str) -> Say {
        self.titles.iter().find(|t| t.0 == id).map_or(Say::same(id), |t| t.1.clone())
    }

    pub fn button(&self, menu: &str, id: &str) -> String {
        let list = self.menus.iter().find(|m| m.0 == menu).map(|m| &m.1);
        list.and_then(|b| b.iter().find(|b| b.0 == id)).map_or(id, |b| &b.1).to_string()
    }

    /// a title and its chapter
    pub fn chapter(&self, id: &str, n: i64) -> Say {
        let t = self.title(id);
        if n == 0 {
            return t;
        }
        say(format!("{}, chapter {n}", t.en), format!("{} のチャプター {n}", t.ja))
    }

    pub fn menu(&self, id: &str) -> Say {
        say(format!("Menu \"{id}\""), format!("メニュー「{id}」"))
    }

    pub fn spot(&self, s: &Spot) -> Say {
        match s {
            Spot::Menu { id, button: Some(b) } => {
                let b = self.button(id, b);
                say(format!("menu \"{id}\", button \"{b}\""), format!("メニュー「{id}」のボタン「{b}」"))
            }
            Spot::Menu { id, button: None } => say(format!("menu \"{id}\""), format!("メニュー「{id}」")),
            Spot::Title { id, chapter } => self.chapter(id, *chapter),
            Spot::Stopped => say("the player stops", "再生停止"),
            Spot::Other(what) => what.clone(),
        }
    }

    pub fn place(&self, s: &Spot) -> Where {
        match s {
            Spot::Menu { id, button } => Where { menu: Some(id.clone()), button: button.clone(), ..Default::default() },
            Spot::Title { id, chapter } => Where { title: Some(id.clone()), chapter: Some(*chapter).filter(|c| *c > 0), ..Default::default() },
            _ => Where::default(),
        }
    }
}

/// The first letter large, as a sentence begins.
pub fn capital(s: &str) -> String {
    let mut c = s.chars();
    c.next().map_or(String::new(), |f| f.to_uppercase().collect::<String>() + c.as_str())
}

pub fn key_name(k: &Press) -> Say {
    match k {
        Press::Up => say("the up arrow", "上の矢印"),
        Press::Down => say("the down arrow", "下の矢印"),
        Press::Left => say("the left arrow", "左の矢印"),
        Press::Right => say("the right arrow", "右の矢印"),
        Press::Enter => say("Enter", "決定"),
        Press::Number(n) => say(format!("the number {n}"), format!("数字の {n}")),
        Press::Return => say("Return", "戻る"),
        Press::Menu => say("Menu", "メニュー"),
        Press::TitleMenu => say("Top Menu", "トップメニュー"),
        Press::Popup => say("Pop-up Menu", "ポップアップメニュー"),
        Press::Next => say("Next", "次へ"),
        Press::Previous => say("Previous", "前へ"),
        Press::Angle => say("Angle", "アングル"),
        Press::End => say("nothing until its end", "最後まで何も"),
        Press::Start => say("the disc put in", "ディスクを入れて再生"),
    }
}

/// "pressed Enter" / 「決定を押しました」: what was done
pub fn did(k: &Press) -> Say {
    match k {
        Press::Start => say("the disc was put in", "ディスクを入れました"),
        Press::End => say("it was left to play to its end", "最後まで再生しました"),
        k => {
            let n = key_name(k);
            say(format!("pressed {}", n.en), format!("{} を押しました", n.ja))
        }
    }
}

/// h:mm:ss.t
pub fn clock(seconds: f64) -> String {
    let t = (seconds.max(0.0) * 10.0).round() as u64;
    let (h, m, s, d) = (t / 36000, t / 600 % 60, t / 10 % 60, t % 10);
    if h > 0 { format!("{h}:{m:02}:{s:02}.{d}") } else { format!("{m}:{s:02}.{d}") }
}
