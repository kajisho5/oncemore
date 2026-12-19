//! oncemore.presets: the built-in project presets (DECISIONS §218), listed,
//! given as project JSON, and made into a new project in a folder.

use crate::errors::{raise, Result};
use crate::json::{self, Json};
use crate::py::repr_str;
use crate::request::quote_unescaped;

/// PRESETS, as presets.py has them.
const PRESETS: &str = r##"[
 {
  "id": "recital-dvd",
  "name": {
   "en": "Recital / stage show (DVD)",
   "ja": "発表会・舞台（DVD）"
  },
  "description": {
   "en": "One show on a DVD: a top menu with Play and Scenes, a chapter menu of 8 thumbnails a page, Dolby Digital sound at 256 kbit/s.",
   "ja": "公演 1 本の DVD。再生とシーンのトップメニュー、1 ページ 8 枚のチャプターメニュー、ドルビーデジタル 256 kbit/s の音声。"
  },
  "project": {
   "version": 1,
   "disc": {
    "label": "RECITAL",
    "standard": "NTSC",
    "aspect": "16:9",
    "target": "DVD5",
    "first_play": "menu:top",
    "thumbnail_offset": 5,
    "theme": {
     "background_color": "#1B1430",
     "text_color": "#F4EFE6",
     "highlight_color": "#E8B04B",
     "select_color": "#FFFFFF"
    }
   },
   "titles": [
    {
     "id": "show",
     "name": "Show",
     "audio": {
      "codec": "ac3",
      "bitrate": "256k"
     },
     "end_action": "menu:top",
     "remote_menu": "top",
     "auto_chapter_menu": {
      "id": "scenes",
      "title": "Scenes",
      "back": "menu:top",
      "chapters_per_page": 8,
      "label_format": "Scene {n}"
     }
    }
   ],
   "menus": [
    {
     "id": "top",
     "texts": [
      {
       "text": "Recital",
       "x": 100,
       "y": 80,
       "size": 44
      }
     ],
     "buttons": [
      {
       "id": "play",
       "label": "PLAY",
       "x": 100,
       "y": 200,
       "action": "title:show"
      },
      {
       "id": "scenes",
       "label": "SCENES",
       "x": 100,
       "y": 256,
       "action": "menu:scenes"
      }
     ]
    }
   ]
  }
 },
 {
  "id": "wedding-bluray",
  "name": {
   "en": "Wedding / event (Blu-ray)",
   "ja": "結婚式・イベント（Blu-ray）"
  },
  "description": {
   "en": "Two parts on a Blu-ray (the ceremony and the reception) with Play all, rounded chapter thumbnails and a finer picture (quality 18).",
   "ja": "2 部構成（挙式と披露宴）の Blu-ray。すべて再生、角の丸いチャプターのサムネイル、高めの画質（品質 18）。"
  },
  "project": {
   "version": 1,
   "disc": {
    "label": "WEDDING",
    "standard": "NTSC",
    "aspect": "16:9",
    "target": "DVD5",
    "format": "bluray",
    "first_play": "menu:top",
    "thumbnail_offset": 5,
    "bluray": {
     "target": "BD25",
     "video": "1080",
     "quality": 18
    },
    "theme": {
     "background_color": "#F6F1E7",
     "text_color": "#4A3B2A",
     "highlight_color": "#B8893B",
     "select_color": "#7A5A2B"
    }
   },
   "titles": [
    {
     "id": "ceremony",
     "name": "Ceremony",
     "audio": {
      "codec": "ac3",
      "bitrate": "256k"
     },
     "end_action": "title:reception",
     "remote_menu": "top"
    },
    {
     "id": "reception",
     "name": "Reception",
     "audio": {
      "codec": "ac3",
      "bitrate": "256k"
     },
     "end_action": "menu:top",
     "remote_menu": "top",
     "auto_chapter_menu": {
      "id": "scenes",
      "title": "Scenes",
      "back": "menu:top",
      "chapters_per_page": 6,
      "thumbnail_mask": "rounded",
      "heading_align": "center",
      "label_align": "center"
     }
    }
   ],
   "menus": [
    {
     "id": "top",
     "texts": [
      {
       "text": "Our Wedding",
       "x": 100,
       "y": 80,
       "size": 44
      }
     ],
     "buttons": [
      {
       "id": "all",
       "label": "PLAY ALL",
       "x": 100,
       "y": 200,
       "action": "playall"
      },
      {
       "id": "ceremony",
       "label": "CEREMONY",
       "x": 100,
       "y": 256,
       "action": "title:ceremony"
      },
      {
       "id": "reception",
       "label": "RECEPTION",
       "x": 100,
       "y": 312,
       "action": "title:reception"
      },
      {
       "id": "scenes",
       "label": "SCENES",
       "x": 100,
       "y": 368,
       "action": "menu:scenes"
      }
     ]
    }
   ]
  }
 },
 {
  "id": "concert-hifi-bluray",
  "name": {
   "en": "Concert – high-fidelity audio (Blu-ray, LPCM 24-bit 48 kHz)",
   "ja": "コンサート・高音質（Blu-ray、LPCM 24 ビット 48 kHz）"
  },
  "description": {
   "en": "Music first: the sound as uncompressed 24-bit LPCM stereo at 48 kHz, a chapter menu of songs, and a fine picture (quality 18).",
   "ja": "音楽を優先。音声は非圧縮の 24 ビット LPCM ステレオ 48 kHz、曲ごとのチャプターメニュー、高めの画質（品質 18）。"
  },
  "project": {
   "version": 1,
   "disc": {
    "label": "CONCERT",
    "standard": "NTSC",
    "aspect": "16:9",
    "target": "DVD5",
    "format": "bluray",
    "first_play": "menu:top",
    "thumbnail_offset": 10,
    "bluray": {
     "target": "BD25",
     "video": "1080",
     "quality": 18
    },
    "theme": {
     "background_color": "#0E0E10",
     "text_color": "#E6E6E6",
     "highlight_color": "#5FB3D9",
     "select_color": "#FFFFFF"
    }
   },
   "titles": [
    {
     "id": "concert",
     "name": "Concert",
     "audio": {
      "codec": "lpcm",
      "channels": 2,
      "lpcm_bits": 24
     },
     "end_action": "menu:top",
     "remote_menu": "top",
     "auto_chapter_menu": {
      "id": "songs",
      "title": "Songs",
      "back": "menu:top",
      "chapters_per_page": 8,
      "label_format": "Song {n}"
     }
    }
   ],
   "menus": [
    {
     "id": "top",
     "texts": [
      {
       "text": "Concert",
       "x": 100,
       "y": 80,
       "size": 44
      }
     ],
     "buttons": [
      {
       "id": "play",
       "label": "PLAY",
       "x": 100,
       "y": 200,
       "action": "title:concert"
      },
      {
       "id": "songs",
       "label": "SONGS",
       "x": 100,
       "y": 256,
       "action": "menu:songs"
      }
     ]
    }
   ]
  }
 },
 {
  "id": "concert-hifi-dvd",
  "name": {
   "en": "Concert – high-fidelity audio (DVD, LPCM 24-bit 48 kHz)",
   "ja": "コンサート・高音質（DVD、LPCM 24 ビット 48 kHz）"
  },
  "description": {
   "en": "Music first on a DVD: the sound as uncompressed 24-bit LPCM stereo at 48 kHz (2.3 Mbit/s, so the picture gets a little less), a chapter menu of songs.",
   "ja": "音楽を優先した DVD。音声は非圧縮の 24 ビット LPCM ステレオ 48 kHz（2.3 Mbit/s 使うため、映像の割り当ては少し減ります）、曲ごとのチャプターメニュー。"
  },
  "project": {
   "version": 1,
   "disc": {
    "label": "CONCERT",
    "standard": "NTSC",
    "aspect": "16:9",
    "target": "DVD5",
    "first_play": "menu:top",
    "thumbnail_offset": 10,
    "theme": {
     "background_color": "#0E0E10",
     "text_color": "#E6E6E6",
     "highlight_color": "#5FB3D9",
     "select_color": "#FFFFFF"
    }
   },
   "titles": [
    {
     "id": "concert",
     "name": "Concert",
     "audio": {
      "codec": "lpcm",
      "channels": 2,
      "lpcm_bits": 24
     },
     "end_action": "menu:top",
     "remote_menu": "top",
     "auto_chapter_menu": {
      "id": "songs",
      "title": "Songs",
      "back": "menu:top",
      "chapters_per_page": 8,
      "label_format": "Song {n}"
     }
    }
   ],
   "menus": [
    {
     "id": "top",
     "texts": [
      {
       "text": "Concert",
       "x": 100,
       "y": 80,
       "size": 44
      }
     ],
     "buttons": [
      {
       "id": "play",
       "label": "PLAY",
       "x": 100,
       "y": 200,
       "action": "title:concert"
      },
      {
       "id": "songs",
       "label": "SONGS",
       "x": 100,
       "y": 256,
       "action": "menu:songs"
      }
     ]
    }
   ]
  }
 },
 {
  "id": "home-movies",
  "name": {
   "en": "Home movies / slideshow (DVD)",
   "ja": "ホームビデオ・スライドショー（DVD）"
  },
  "description": {
   "en": "Clips from phones and cameras, or pictures: fitted into the frame, the sound brought to one level (-23 LUFS), a chapter menu of 6 thumbnails a page.",
   "ja": "スマートフォンやカメラの動画、または写真から。画面に収め、音量を揃え（-23 LUFS）、1 ページ 6 枚のチャプターメニュー。"
  },
  "project": {
   "version": 1,
   "disc": {
    "label": "HOME_MOVIES",
    "standard": "NTSC",
    "aspect": "16:9",
    "target": "DVD5",
    "first_play": "menu:top",
    "thumbnail_offset": 2,
    "theme": {
     "background_color": "#1F3A2E",
     "text_color": "#FFF8E7",
     "highlight_color": "#F2C14E",
     "select_color": "#FFFFFF"
    }
   },
   "titles": [
    {
     "id": "movies",
     "name": "Home movies",
     "fit": "fit",
     "audio": {
      "codec": "ac3",
      "bitrate": "192k",
      "loudness": -23
     },
     "end_action": "menu:top",
     "remote_menu": "top",
     "auto_chapter_menu": {
      "id": "scenes",
      "title": "Scenes",
      "back": "menu:top",
      "chapters_per_page": 6,
      "thumbnail_mask": "rounded"
     }
    }
   ],
   "menus": [
    {
     "id": "top",
     "texts": [
      {
       "text": "Home Movies",
       "x": 100,
       "y": 80,
       "size": 44
      }
     ],
     "buttons": [
      {
       "id": "play",
       "label": "PLAY",
       "x": 100,
       "y": 200,
       "action": "title:movies"
      },
      {
       "id": "scenes",
       "label": "SCENES",
       "x": 100,
       "y": 256,
       "action": "menu:scenes"
      }
     ]
    }
   ]
  }
 }
]"##;

thread_local! {
    static DATA: Json = json::parse(PRESETS).expect("the presets are JSON");
}

fn presets() -> Vec<Json> {
    DATA.with(|d| d.as_arr().unwrap().clone())
}

fn by_id(pid: &str) -> Option<Json> {
    presets()
        .into_iter()
        .find(|p| p.get("id").and_then(Json::as_str) == Some(pid))
}

/// list_presets(lang).
pub fn list_presets(lang: Option<&str>) -> Json {
    let pick = |d: &Json| -> Json {
        match lang {
            Some(l) if !l.is_empty() => match d.get(l) {
                Some(v) if v.truthy() => v.clone(),
                _ => d.get("en").unwrap().clone(),
            },
            _ => d.clone(),
        }
    };
    Json::Arr(
        presets()
            .iter()
            .map(|p| {
                let data = p.get("project").unwrap();
                let titles = data.get("titles").unwrap().as_arr().unwrap();
                Json::Obj(vec![
                    ("id".into(), p.get("id").unwrap().clone()),
                    ("name".into(), pick(p.get("name").unwrap())),
                    ("description".into(), pick(p.get("description").unwrap())),
                    (
                        "format".into(),
                        data.get("disc")
                            .unwrap()
                            .get("format")
                            .cloned()
                            .unwrap_or_else(|| Json::str("dvd")),
                    ),
                    (
                        "titles".into(),
                        Json::Arr(
                            titles
                                .iter()
                                .map(|t| {
                                    let name = match t.get("name") {
                                        Some(n) if n.truthy() => n.clone(),
                                        _ => t.get("id").unwrap().clone(),
                                    };
                                    Json::Obj(vec![
                                        ("id".into(), t.get("id").unwrap().clone()),
                                        ("name".into(), name),
                                    ])
                                })
                                .collect(),
                        ),
                    ),
                    ("builtin".into(), Json::Bool(true)),
                ])
            })
            .collect(),
    )
}

/// project(pid).
pub fn project(pid: &str) -> Result<Json> {
    match by_id(pid) {
        Some(p) => Ok(p.get("project").unwrap().clone()),
        None => {
            // (its hint too, which the GUI server answers: DECISIONS §416)
            let ids: Vec<String> = presets()
                .iter()
                .filter_map(|p| p.get("id").and_then(Json::as_str))
                .map(String::from)
                .collect();
            crate::errors::oncemore(
                "OncemoreError",
                format!("no preset {}", repr_str(pid)),
                vec![(
                    "hint",
                    Json::Str(format!("Built-in presets: {}.", ids.join(", "))),
                )],
            )
        }
    }
}

/// projecttemplates.slots(data): the titles with nothing to build from.
pub fn slots(data: &Json) -> Vec<Json> {
    let titles = match data.get("titles") {
        Some(Json::Arr(t)) => t.clone(),
        _ => vec![],
    };
    titles
        .iter()
        .filter(|t| !["source", "slideshow", "clips"].iter().any(|k| t.has(k)))
        .map(|t| t.get("id").unwrap().clone())
        .collect()
}

/// json.dump(v, f, indent=2, ensure_ascii=False)'s text.
pub fn indented(v: &Json, level: usize, out: &mut String) {
    let pad = |n: usize| "  ".repeat(n);
    match v {
        Json::Arr(items) if !items.is_empty() => {
            out.push('[');
            for (i, x) in items.iter().enumerate() {
                out.push_str(if i > 0 { ",\n" } else { "\n" });
                out.push_str(&pad(level + 1));
                indented(x, level + 1, out);
            }
            out.push('\n');
            out.push_str(&pad(level));
            out.push(']');
        }
        Json::Obj(items) if !items.is_empty() => {
            out.push('{');
            for (i, (k, x)) in items.iter().enumerate() {
                out.push_str(if i > 0 { ",\n" } else { "\n" });
                out.push_str(&pad(level + 1));
                quote_unescaped(k, out);
                out.push_str(": ");
                indented(x, level + 1, out);
            }
            out.push('\n');
            out.push_str(&pad(level));
            out.push('}');
        }
        Json::Str(s) => quote_unescaped(s, out),
        Json::Arr(_) => out.push_str("[]"),
        Json::Obj(_) => out.push_str("{}"),
        other => out.push_str(&json::dumps(other)),
    }
}

fn os_err<T>(e: std::io::Error) -> Result<T> {
    raise("OSError", e.to_string())
}

/// new(pid, folder, label, standard, aspect, force): {project, slots, files}.
pub fn new(
    pid: &str,
    folder: &str,
    label: &Json,
    standard: &Json,
    aspect: &Json,
    force: bool,
) -> Result<Json> {
    let mut data = project(pid)?;
    let Json::Obj(items) = &mut data else {
        unreachable!()
    };
    let disc = &mut items.iter_mut().find(|(k, _)| k == "disc").unwrap().1;
    let Json::Obj(disc) = disc else { unreachable!() };
    if !matches!(standard, Json::Null) {
        if !matches!(standard.as_str(), Some("NTSC" | "PAL")) {
            return raise("OncemoreError", format!("bad standard {}", standard.repr()));
        }
        json::set(disc, "standard", standard.clone());
    }
    if !matches!(aspect, Json::Null) {
        if !matches!(aspect.as_str(), Some("16:9" | "4:3")) {
            return raise("OncemoreError", format!("bad aspect {}", aspect.repr()));
        }
        json::set(disc, "aspect", aspect.clone());
    }
    if let Json::Str(l) = label {
        let l = crate::unicode::strip(l);
        if !l.is_empty() {
            json::set(disc, "label", Json::str(l));
        }
    }
    let path = crate::build::join(folder, "project.oncemore.json");
    if std::path::Path::new(&path).exists() && !force {
        return crate::errors::oncemore(
            "OncemoreError",
            format!("{folder} already has a project"),
            vec![(
                "hint",
                Json::Str("Choose an empty folder for the new project.".into()),
            )],
        );
    }
    std::fs::create_dir_all(crate::build::join(folder, "media")).or_else(os_err)?;
    let mut text = String::new();
    indented(&data, 0, &mut text);
    text.push('\n');
    let tmp = format!("{path}.tmp");
    std::fs::write(&tmp, text).or_else(os_err)?;
    std::fs::rename(&tmp, &path).or_else(os_err)?;
    Ok(Json::Obj(vec![
        ("project".into(), Json::Str(path)),
        ("slots".into(), Json::Arr(slots(&data))),
        ("files".into(), Json::Arr(vec![])),
    ]))
}
