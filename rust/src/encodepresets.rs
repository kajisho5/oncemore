//! oncemore.encodepresets: a title's encode settings as a preset keeps
//! them, and a preset's settings checked against the project format
//! (DECISIONS §255). The preset library's files are not ported.

use crate::errors::{value_error, Result};
use crate::json::{self, Json};
use crate::project::parse_bitrate;
use crate::py::json_cmp;
use crate::schemalite::Validator;

pub const FORMAT: i64 = 1;
pub const KEYS: [&str; 4] = ["video_bitrate", "scan", "fit", "tone_map"];
pub const AUDIO_KEYS: [&str; 7] = [
    "codec",
    "bitrate",
    "channels",
    "passthrough",
    "lpcm_bits",
    "dither",
    "loudness",
];

fn picked(v: &Json, keys: &[&str]) -> Vec<(String, Json)> {
    keys.iter()
        .filter_map(|k| match v.get(k) {
            Some(Json::Null) | None => None,
            Some(x) => Some((k.to_string(), x.clone())),
        })
        .collect()
}

/// settings_of(title).
pub fn settings_of(title: &Json) -> Result<Json> {
    let Json::Obj(_) = title else {
        return value_error("title must be an object");
    };
    let mut out = picked(title, &KEYS);
    if let Some(audio @ Json::Obj(_)) = title.get("audio") {
        let a = picked(audio, &AUDIO_KEYS);
        if !a.is_empty() {
            out.push(("audio".into(), Json::Obj(a)));
        }
    }
    Ok(Json::Obj(out))
}

/// check(settings): the settings, or ValueError naming what is wrong.
/// `root`: the project schema.
pub fn check(settings: &Json, root: &Json) -> Result<Json> {
    let Json::Obj(items) = settings else {
        return value_error("settings must be an object");
    };
    let props = root
        .get("$defs")
        .and_then(|d| d.get("title"))
        .and_then(|t| t.get("properties"))
        .expect("the project schema has $defs.title.properties");
    let mut wrong: Vec<String> = items
        .iter()
        .map(|(k, _)| k.clone())
        .filter(|k| !KEYS.contains(&k.as_str()) && k != "audio")
        .collect();
    let empty = Json::Obj(vec![]);
    let audio = settings.get("audio").unwrap_or(&empty);
    let Json::Obj(audio_items) = audio else {
        return value_error("settings.audio must be an object");
    };
    wrong.extend(
        audio_items
            .iter()
            .filter(|(k, _)| !AUDIO_KEYS.contains(&k.as_str()))
            .map(|(k, _)| format!("audio.{k}")),
    );
    if !wrong.is_empty() {
        wrong.sort();
        return value_error(format!("not an encode setting: {}", wrong.join(", ")));
    }
    let v = Validator::new(root);
    let mut issues = vec![];
    for k in KEYS {
        if let Some(x) = settings.get(k) {
            issues.extend(v.validate_at(x, props.get(k).unwrap(), &[k])?);
        }
    }
    let audio_props = props.get("audio").and_then(|a| a.get("properties")).unwrap();
    for (k, x) in audio_items {
        issues.extend(v.validate_at(x, audio_props.get(k).unwrap(), &["audio", k])?);
    }
    if let (Some(b), true) = (settings.get("video_bitrate"), issues.is_empty()) {
        let rate = parse_bitrate(b)?;
        let lo = json_cmp(&Json::Int(1_000_000), &rate).is_some_and(|o| o.is_le());
        let hi = json_cmp(&rate, &Json::Int(8_000_000)).is_some_and(|o| o.is_le());
        if !(lo && hi) {
            issues.push(("video_bitrate".into(), "must be between 1M and 8M".into()));
        }
    }
    if !issues.is_empty() {
        let text: Vec<String> = issues.iter().map(|(p, m)| format!("{p}: {m}")).collect();
        return value_error(text.join("; "));
    }
    Ok(settings.clone())
}

/// document(name, settings).
pub fn document(name: &Json, settings: &Json) -> Json {
    let mut d = vec![];
    json::set(&mut d, "oncemore_encode_preset", Json::Int(FORMAT));
    json::set(&mut d, "name", name.clone());
    json::set(&mut d, "settings", settings.clone());
    Json::Obj(d)
}
