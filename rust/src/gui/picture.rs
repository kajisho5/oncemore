//! A title's own picture in the app (2.0, DECISIONS §492): the picture the
//! disc will have at a time, and where a recording's black bars are. The
//! page works on the project; nothing here changes it.

use super::api::resolve;
use super::run::{grab_run, no_picture};
use super::{App, Ctx, Fail, Res};
use crate::bluray::{self, BdDisc};
use crate::encode::{self, EDisc, FitOpts};
use crate::json::{self, Json};
use crate::look::{self, Look};
use crate::py;

pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "get_title_frame" => title_frame(ctx),
        "get_black_bars" => black_bars(ctx),
        _ => return None,
    })
}

fn number(ctx: &Ctx, key: &str, d: f64) -> Res<f64> {
    match ctx.q(key) {
        None => Ok(d),
        Some(v) => v.parse::<f64>().ok().filter(|x| x.is_finite()).ok_or_else(|| Fail::Bad(format!("{key} is not a number"))),
    }
}

fn spec_of(ctx: &Ctx) -> Res<Json> {
    match json::parse(ctx.q("spec").unwrap_or("{}")) {
        Ok(o @ Json::Obj(_)) => Ok(o),
        _ => Err(Fail::Bad("spec is not a JSON object".into())),
    }
}

/// The frame a title's picture is fitted into, from the page's words for
/// the disc (`format`, `standard`, `video`) and the title's `aspect`.
pub fn frame_of(spec: &Json) -> Res<EDisc> {
    let g = |k: &str, d: &str| spec.get(k).and_then(Json::as_str).unwrap_or(d).to_string();
    let pal = g("standard", "NTSC") == "PAL";
    if g("format", "dvd") == "bluray" {
        let disc = BdDisc::from_json(&Json::Obj(vec![
            ("standard".into(), Json::Str(g("standard", "NTSC"))),
            ("bluray_video".into(), Json::Str(g("video", "1080"))),
        ]));
        return Ok(bluray::hd_frame(&disc, None)?);
    }
    let wide = g("aspect", "16:9") == "16:9";
    Ok(EDisc {
        standard: g("standard", "NTSC"),
        width: 720,
        height: if pal { 576 } else { 480 },
        fps: if pal { (25, 1) } else { (30000, 1001) },
        dar: if wide { 16.0 / 9.0 } else { 4.0 / 3.0 },
        aspect: if wide { "16:9" } else { "4:3" }.into(),
        matrix: None,
    })
}

/// The look a title's `clip` has over the title's own
fn look_of(spec: &Json) -> Look {
    let own = Look::default().over(spec);
    spec.get("clip").map_or(own.clone(), |c| own.over(c))
}

/// The picture at `t` as the disc will have it: cut, turned, coloured and
/// with its bars, `w` wide (a JPEG)
fn title_frame(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let full = resolve(app, ctx.q("path"))?;
    let (t, w) = (number(ctx, "t", 0.0)?, number(ctx, "w", 960.0)?.clamp(64.0, 1920.0) as i64);
    let spec = spec_of(ctx)?;
    let data = title_picture(app, &full, t, w, &spec)?;
    ctx.send(200, &data, "image/jpeg", &[("Cache-Control", "private, max-age=600".into())]);
    Ok(())
}

fn title_picture(app: &App, full: &str, t: f64, w: i64, spec: &Json) -> Res<std::sync::Arc<Vec<u8>>> {
    let (disc, look) = (frame_of(spec)?, look_of(spec));
    let text = |k: &str| spec.get(k).and_then(Json::as_str).filter(|x| !x.is_empty());
    let pad = encode::pad_color(text("background_color"));
    let o = FitOpts {
        fps: false,
        fill: text("fit") == Some("fill"),
        pad_color: pad,
        tone_map: spec.get("tone_map").is_none_or(Json::truthy),
        look,
        ..Default::default()
    };
    let key = format!("title\0{full}\0{}\0{}\0{w}\0{disc:?}\0{o:?}", app.mtime(full)?, py::round_to(t, 3));
    app.cached(key, || {
        let info = app.probe(full)?;
        let (h, m) = ((w as f64 / disc.dar / 2.0).round() as i64 * 2, disc.matrix.clone().unwrap_or_else(|| "bt601".into()));
        let vf = app.cx().encoder(|e| encode::fit_filter(e.t, &info, &disc, &o))?
            + &format!(",scale={w}:{h}:in_color_matrix={m}:in_range=tv:out_color_matrix=bt601:out_range=pc,setsar=1,format=yuvj420p");
        let (data, err) = app.grab(full, t, &vf, &["-c:v", "mjpeg", "-q:v", "3"])?;
        if data.is_empty() {
            return Ok(no_picture("cannot read a frame", &err)?);
        }
        Ok(data)
    })
}

/// Where the picture is inside its black bars, between `in` and `out`
fn black_bars(ctx: &mut Ctx) -> Res<()> {
    let app = ctx.app;
    let full = resolve(app, ctx.q("path"))?;
    let info = app.probe(&full)?;
    let g = |k: &str| info.get(k).map_or(0.0, Json::f);
    let (w, h, long) = (g("width") as i64, g("height") as i64, g("duration"));
    let start = number(ctx, "in", 0.0)?.max(0.0);
    let end = number(ctx, "out", long)?.min(if long > 0.0 { long } else { f64::MAX }).max(start);
    let key = format!("bars\0{full}\0{}\0{start}\0{end}", app.mtime(&full)?);
    let data = app.cached(key, || {
        let (_, out, err) = app.cx().tools(|t| {
            let ffmpeg = t.find("ffmpeg").unwrap_or_else(|| "ffmpeg".into());
            grab_run(t, look::bars_command(&ffmpeg, &full, start, end), Some(120))
        })?;
        let printed = String::from_utf8_lossy(&out);
        if !printed.contains("lavfi.cropdetect") {
            return Ok(no_picture("the recording could not be read", &err)?);
        }
        let found = look::read_bars(&printed, w, h, info.get("interlaced").is_some_and(Json::truthy));
        let part = |v: i64, of: i64| Json::Float(v as f64 / of as f64);
        let crop = found.map_or(Json::Null, |[x, y, cw, ch]| {
            Json::Obj(vec![
                ("x".into(), part(x, w)),
                ("y".into(), part(y, h)),
                ("w".into(), part(cw, w)),
                ("h".into(), part(ch, h)),
            ])
        });
        let o = Json::Obj(vec![("found".into(), Json::Bool(found.is_some())), ("crop".into(), crop)]);
        Ok(json::dumps_with(&o, false, false).into_bytes())
    })?;
    ctx.send(200, &data, "application/json; charset=utf-8", &[]);
    Ok(())
}
