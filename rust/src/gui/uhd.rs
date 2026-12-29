//! What the page asks about a 4K Blu-ray (2.0, DECISIONS §504): how long this computer will take to make it.

use super::{Ctx, Res};
use crate::json::Json;
use crate::report::Reporter;

pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "get_uhd_time" => time(ctx),
        _ => return None,
    })
}

/// GET /api/uhd_time?fast=1&anew=1: the saved project made as a 4K disc (`Build::uhd_time`)
fn time(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let on = |k: &str| ctx.q(k).is_some_and(|v| v == "1");
    // The same five-frame probe as the build, even for an unfinished project.
    if on("hardware") {
        let works = app.cx().tools(crate::uhd::hardware_works)?;
        ctx.json(&Json::Obj(vec![("available".into(), Json::Bool(works))]));
        return Ok(());
    }
    let (fast, anew) = (on("fast"), on("anew"));
    let data = super::api::load(app)?.unwrap_or(Json::Null);
    let mut p = app.build(&data, true, false, Some("uhd"))?;
    let mut rep = Reporter::new(true, true, false);
    let r = app.cx().flow(&mut rep, &mut p, |b, p| b.uhd_time(p, fast, anew))?;
    ctx.json(&r);
    Ok(())
}
