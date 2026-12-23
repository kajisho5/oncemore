//! What encoding adds to the app's server in 2.0 (DECISIONS §501).

use super::api::{load, save};
use super::{App, Res};
use crate::json::{self, Json};

/// A project just made is a Blu-ray and says nothing of it: it uses the whole disc
pub fn whole_disc(app: &App) -> Res<()> {
    let Some(Json::Obj(mut data)) = load(app)? else { return Ok(()) };
    let Some((_, Json::Obj(disc))) = data.iter_mut().find(|(k, _)| k == "disc") else { return Ok(()) };
    if !disc.iter().any(|(k, v)| k == "format" && v.as_str() == Some("bluray")) {
        return Ok(());
    }
    let mut bluray = match disc.iter().find(|(k, _)| k == "bluray") {
        Some((_, Json::Obj(b))) => b.clone(),
        _ => vec![],
    };
    if bluray.iter().any(|(k, _)| k == "fit") {
        return Ok(());
    }
    bluray.push(("fit".into(), Json::str("disc")));
    json::set(disc, "bluray", Json::Obj(bluray));
    save(app, &Json::Obj(data), None, None, None, false).map(|_| ())
}
