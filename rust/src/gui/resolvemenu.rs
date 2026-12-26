//! oncemore in DaVinci Resolve's own menu (DECISIONS §573): its script put into, and taken out of, the person's folder
//! of Resolve's scripts. Only when the person asks, and only this one file.

use super::api::{get, obj};
use super::{sys, Ctx, Res};
use crate::json::Json;
use crate::{pyos, pypath};

const SCRIPT: &str = include_str!("../../../oncemore/resolve/oncemore.lua");
const NAME: &str = "oncemore.lua";

pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "post_resolve_menu" => answer(ctx),
        _ => return None,
    })
}

/// {} : how it stands; {put: true} puts the script there, {put: false} takes it away
fn answer(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let home = sys::home();
    let resolve = pypath::join(&home, if cfg!(target_os = "macos") { "Library/Application Support/Blackmagic Design/DaVinci Resolve" } else { ".local/share/DaVinciResolve" });
    let folder = pypath::join(&resolve, "Fusion/Scripts/Utility");
    let path = pypath::join(&folder, NAME);
    let failed = |e: std::io::Error| super::api::os_fail(&e, &path);
    match get(&body, "put") {
        Json::Bool(true) => {
            pyos::makedirs(&folder, true)?;
            // (whole or not at all: Resolve may be reading the folder)
            let new = pypath::join(&folder, ".oncemore.lua.new");
            std::fs::write(&new, SCRIPT).and_then(|()| std::fs::rename(&new, &path)).map_err(failed)?;
        }
        Json::Bool(false) => match std::fs::remove_file(&path) {
            Err(e) if e.kind() != std::io::ErrorKind::NotFound => return Err(failed(e)),
            _ => {}
        },
        _ => {}
    }
    let state = match std::fs::read(&path) {
        Ok(there) if there == SCRIPT.as_bytes() => "there",
        Ok(_) => "other",
        Err(_) => "none",
    };
    ctx.json(&obj(vec![("state", Json::str(state)), ("path", Json::Str(path)), ("resolve", Json::Bool(std::path::Path::new(&resolve).is_dir()))]));
    Ok(())
}
