//! 2.0, sound (DECISIONS §493): what the page asks about music, voices, less noise and fades: where somebody speaks,
//! the title's sound as the disc will have it, and a recorded voice kept in the project.

use std::io::{Read, Seek, SeekFrom, Write};
use std::sync::{Arc, Condvar, Mutex, OnceLock};

use super::api::{media, rel, resolve};
use super::media::{range_of, resolve_j, stoppable, text_or};
use super::sys::{self, join};
use super::{jobs, App, Ctx, Fail, Res};
use crate::json::Json;
use crate::model::Project;
use crate::tools;
use crate::work::SoundPart;
use crate::{clips, py, pyos};

type Body = [(String, Json)];

const HEAD: u64 = 44;
/// 48 kHz, two channels of 16 bits
const SECOND: u64 = 192_000;
/// how far ahead of what was read it is made
const AHEAD: u64 = 300 * SECOND;
/// one preview is at most this long; the page asks for the next (its file is on the disk until then)
const LONGEST: f64 = 1800.0;

/// The handlers of this file, by their name (None: not one of them)
pub fn dispatch(ctx: &mut Ctx, key: &str) -> Option<Res<()>> {
    Some(match key {
        "post_speech" => speech(ctx),
        "post_mix_levels" => mix_levels(ctx),
        "post_menu_sound" => menu_sound(ctx),
        "post_sound_preview" => start_preview(ctx),
        "get_sound_preview" => get_preview(ctx),
        "post_sound_preview_end" => {
            let body = match ctx.body_json() {
                Ok(b) => b,
                Err(e) => return Some(Err(e)),
            };
            // (the one it names: another may have begun before this came; §543)
            let id = get(&body, "id").and_then(Json::as_str);
            let mut now = playing().lock().unwrap_or_else(|e| e.into_inner());
            if now.as_ref().is_some_and(|p| id.is_none_or(|x| x == p.id)) {
                if let Some(p) = now.take() {
                    p.end();
                }
            }
            drop(now);
            ctx.json(&Json::Obj(vec![]));
            Ok(())
        }
        "post_voice" => voice(ctx),
        _ => return None,
    })
}

fn get<'a>(body: &'a Body, key: &str) -> Option<&'a Json> {
    body.iter().find(|(k, _)| k == key).map(|(_, v)| v)
}

fn number(body: &Body, key: &str, default: f64) -> Res<f64> {
    match get(body, key) {
        None | Some(Json::Null) => Ok(default),
        Some(v @ (Json::Int(_) | Json::Float(_))) if v.f().is_finite() && v.f() >= 0.0 => Ok(v.f()),
        _ => Err(Fail::Bad(format!("{key} is a number from 0"))),
    }
}

fn answer(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// Where somebody speaks in a file, and how loud its noise is
fn speech(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let full = resolve_j(app, get(&body, "path").unwrap_or(&Json::Null))?;
    if !sys::isfile(&full) {
        return Err(Fail::NotFound(full));
    }
    let stream = number(&body, "stream", 0.0)? as i64;
    let got = stoppable(app, &body, || Ok(app.cx().speech(&app.dir(), &full, stream)?))?;
    let places = got.places.iter().map(|(a, b)| Json::Arr(vec![Json::Float(*a), Json::Float(*b)])).collect();
    ctx.json(&answer(vec![("places", Json::Arr(places)), ("floor_db", Json::Float(got.floor))]));
    Ok(())
}

/// The title asked for of the project sent, alone (what else the project says may be unfinished), as a build reads
/// it: its place is 0
fn title_of(app: &App, body: &Body) -> Res<Project> {
    let data = get(body, "project").cloned().unwrap_or(Json::Null);
    let id = text_or(body, "title");
    let list = |k: &str| data.get(k).and_then(Json::as_arr).cloned().unwrap_or_default();
    let Some(t) = list("titles").into_iter().find(|t| t.get("id").and_then(Json::as_str) == Some(id.as_str())) else {
        return Err(Fail::Bad(format!("no title {id}")));
    };
    const OF_IT: [&str; 11] =
        ["id", "name", "source", "clips", "slideshow", "in", "out", "audio", "audio_tracks", "fade", "video_mode"];
    let keep = |v: &Json, keys: &[&str]| match v {
        Json::Obj(o) => Json::Obj(o.iter().filter(|(k, _)| keys.contains(&k.as_str())).cloned().collect()),
        v => v.clone(),
    };
    let disc = data.get("disc").map_or(Json::Null, |d| keep(d, &["label", "standard", "aspect", "format", "film_rate"]));
    let one = answer(vec![
        ("version", data.get("version").cloned().unwrap_or(Json::Int(1))),
        ("disc", disc),
        ("titles", Json::Arr(vec![keep(&t, &OF_IT)])),
        ("menus", Json::Arr(vec![])),
    ]);
    let mut p = *app.project(&one, &app.path(), true, None)?;
    let cx = app.cx();
    if !p.titles[0].clips.is_empty() {
        let fps = clips::title_fps(p.titles[0].video_mode.clone().as_deref(), &p);
        if clips::resolve(&mut p.titles[0], fps, &mut |x| cx.probe_j(x))? <= 0.0 {
            return Err(Fail::Bad("the clips are empty".into()));
        }
    }
    Ok(p)
}

/// How loud a title is with its music and voices, before its volume and its loudness are set
fn mix_levels(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let track = number(&body, "track", 0.0)? as usize;
    let p = title_of(app, &body)?;
    let got = stoppable(app, &body, || Ok(app.cx().mix_levels(&p, track)?))?;
    ctx.json(&got);
    Ok(())
}

// -- the preview ------------------------------------------------------------------------------

/// What a preview has made: bytes of sound, after the WAV's head
#[derive(Default)]
struct Made {
    at: u64,
    read: u64,
    over: bool,
}

struct Playing {
    id: String,
    /// (its name is taken away when it is made: nothing is left when oncemore ends, however it does)
    file: Mutex<std::fs::File>,
    bytes: u64,
    made: Mutex<Made>,
    more: Condvar,
    stop: Arc<tools::CancelToken>,
}

impl Playing {
    fn end(&self) {
        self.stop.cancel();
        self.made.lock().unwrap_or_else(|e| e.into_inner()).over = true;
        self.more.notify_all();
    }
}

/// One at a time
fn playing() -> &'static Mutex<Option<Arc<Playing>>> {
    static ONE: OnceLock<Mutex<Option<Arc<Playing>>>> = OnceLock::new();
    ONE.get_or_init(Default::default)
}

fn end_preview(next: Option<Arc<Playing>>) {
    let before = std::mem::replace(&mut *playing().lock().unwrap_or_else(|e| e.into_inner()), next);
    if let Some(p) = before {
        p.end();
    }
}

fn wav_head(bytes: u64) -> Vec<u8> {
    let mut h = b"RIFF".to_vec();
    h.extend(((HEAD - 8 + bytes) as u32).to_le_bytes());
    h.extend(b"WAVEfmt \x10\0\0\0\x01\0\x02\0");
    h.extend(48_000u32.to_le_bytes());
    h.extend((SECOND as u32).to_le_bytes());
    h.extend(b"\x04\0\x10\0data");
    h.extend((bytes as u32).to_le_bytes());
    h
}

/// A short audition independent of the streaming title player. Seek to each
/// excerpt, including the return from the end of the menu to its loop point.
fn menu_sound(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let full = resolve_j(ctx.app, get(&body, "path").unwrap_or(&Json::Null))?;
    if super::api::media_kind(&full) != Some("audio") || !sys::isfile(&full) {
        return Err(Fail::Bad("expected an audio file in the project".into()));
    }
    let start = number(&body, "start", 0.0)?;
    let duration = number(&body, "duration", 0.0)?;
    let fade = number(&body, "fade", 0.0)?;
    let out = number(&body, "out", 0.0)?.min(duration);
    let point = number(&body, "point", 0.0)?.max(fade);
    let gain = match get(&body, "gain") {
        None => 0.0,
        Some(v @ (Json::Int(_) | Json::Float(_))) if (-144.0..=144.0).contains(&v.f()) => v.f(),
        _ => return Err(Fail::Bad("invalid music level".into())),
    };
    let across = matches!(get(&body, "across"), Some(Json::Bool(true)));
    if duration <= 0.0 || (across && point >= duration) {
        return Err(Fail::Bad("invalid menu interval".into()));
    }
    let parts = if across {
        let tail = duration.min(2.0);
        vec![(duration - tail, tail), (point, (duration - point).min(2.0))]
    } else {
        vec![(0.0, duration.min(3.0))]
    };
    let mut pcm = Vec::new();
    ctx.app.cx().tools(|tools| {
        tools.require(&["ffmpeg"], false, false, "auto")?;
        for (at, len) in parts {
            let mut filters = format!("aresample=48000,volume={gain:.3}dB,asetpts=PTS-STARTPTS+{at:.6}/TB");
            if fade > 0.0 {
                filters.push_str(&format!(",afade=t=in:st=0:d={fade:.3}"));
            }
            if out > 0.0 {
                filters.push_str(&format!(",afade=t=out:st={:.3}:d={out:.3}", duration - out));
            }
            filters.push_str(",asetpts=PTS-STARTPTS");
            let mut cmd = vec![tools.find("ffmpeg").unwrap_or_default()];
            let (seek, span) = (format!("{:.6}", start + at), format!("{len:.6}"));
            cmd.extend(["-nostdin", "-v", "error", "-ss", &seek, "-i", &full, "-map", "0:a:0", "-t", &span,
                "-af", &filters, "-ac", "2", "-ar", "48000", "-f", "s16le", "-"].map(String::from));
            let r = tools::run(tools, &cmd, tools::RunOpts {
                timeout: Some(Json::Int(30)), what: Some("ffmpeg (menu music)".into()), ..Default::default()
            })?;
            // The disc pads a short recording with silence, up to the menu's end.
            let end = pcm.len() + (len * 48000.0).round() as usize * 4;
            pcm.extend(r.stdout.unwrap_or_default());
            pcm.resize(end, 0);
        }
        Ok(())
    })?;
    let mut wav = wav_head(pcm.len() as u64);
    wav.extend(pcm);
    ctx.send(200, &wav, "audio/wav", &[]);
    Ok(())
}

/// The title's sound from `from` on (times of the recording, as the page's playhead has them)
fn start_preview(ctx: &mut Ctx) -> Res<()> {
    let body = ctx.body_json()?;
    let app = ctx.app;
    let from = number(&body, "from", 0.0)?;
    let track = number(&body, "track", 0.0)? as usize;
    let wait = matches!(get(&body, "wait"), Some(Json::Bool(true)));
    let p = title_of(app, &body)?;
    // (a trimmed title begins later on its recording)
    let first = get(&body, "project")
        .and_then(|d| d.get("titles"))
        .and_then(Json::as_arr)
        .and_then(|a| a.iter().find(|t| t.get("id").and_then(Json::as_str) == Some(p.titles[0].id.as_str())))
        .and_then(|t| t.get("in"))
        .map_or(Ok(0.0), crate::soundmix::time_of)
        .map_err(crate::errors::PyErr::from)?;
    let part = stoppable(app, &body, || Ok(app.cx().sound_part(&p, track, (from - first).max(0.0), LONGEST, !wait)?))?;
    let SoundPart { command, length, loudness } = part;
    let silent = (first - from).max(0.0);
    let bytes = |t: f64| (t * 48_000.0).round() as u64 * 4;
    let (silence, total) = (bytes(silent), bytes(silent + length));
    let id = sys::token_urlsafe(9);
    let dir = pyos::mkdtemp("oncemore-sound-")?;
    let path = join(&dir, "sound");
    let file = std::fs::OpenOptions::new().read(true).write(true).create_new(true).open(&path);
    pyos::rmtree(&dir);
    let file = file.map_err(|e| super::api::os_fail(&e, &path))?;
    let now = Arc::new(Playing {
        id: id.clone(),
        file: Mutex::new(file),
        bytes: total,
        made: Mutex::new(Made { at: silence.min(total), read: 0, over: false }),
        more: Condvar::new(),
        stop: jobs::token(true),
    });
    end_preview(Some(now.clone()));
    let cx = app.cx();
    std::thread::spawn(move || {
        let (token, mine) = (now.stop.clone(), now.clone());
        let r = tools::cancellable(Some(token.clone()), || {
            cx.stream(&command, &mut |b: &[u8]| {
                let mut made = mine.made.lock().unwrap_or_else(|e| e.into_inner());
                while made.at > made.read + AHEAD && !made.over {
                    made = mine.more.wait(made).unwrap_or_else(|e| e.into_inner());
                }
                let at = made.at;
                let b = &b[..(mine.bytes.saturating_sub(at) as usize).min(b.len())];
                if made.over || b.is_empty() {
                    return;
                }
                drop(made);
                let mut f = mine.file.lock().unwrap_or_else(|e| e.into_inner());
                let kept = f.seek(SeekFrom::Start(at)).and_then(|_| f.write_all(b)).is_ok();
                drop(f);
                if !kept {
                    // (no room: what is there is played)
                    return mine.end();
                }
                mine.made.lock().unwrap_or_else(|e| e.into_inner()).at = at + b.len() as u64;
                mine.more.notify_all();
            })
        });
        let _ = r;
        mine_over(&now);
    });
    ctx.json(&answer(vec![
        ("id", Json::Str(id)),
        ("bytes", Json::Int((HEAD + total) as i64)),
        ("from", Json::Float(from)),
        ("length", Json::Float(silent + length)),
        ("loudness", Json::str(loudness)),
    ]));
    Ok(())
}

fn mine_over(p: &Playing) {
    p.made.lock().unwrap_or_else(|e| e.into_inner()).over = true;
    p.more.notify_all();
}

/// The preview's WAV or a range of it; what is not made yet is waited for
fn get_preview(ctx: &mut Ctx) -> Res<()> {
    let id = ctx.q("id").unwrap_or("").to_string();
    let now = playing().lock().unwrap_or_else(|e| e.into_inner()).clone().filter(|p| p.id == id);
    let Some(p) = now else { return Err(Fail::NotFound(format!("no sound {id}"))) };
    let size = HEAD + p.bytes;
    let asked = range_of(ctx.req.header("Range").unwrap_or(""), size as i64);
    let (start, end) = asked.unwrap_or((0, size as i64 - 1));
    if asked.is_some() && (start > end || start >= size as i64) {
        ctx.send(416, b"", "audio/wav", &[("Content-Range", format!("bytes */{size}"))]);
        return Ok(());
    }
    let mut h = vec![
        ("Content-Type", "audio/wav".to_string()),
        ("Content-Length", (end - start + 1).to_string()),
        ("Accept-Ranges", "bytes".into()),
        ("Cache-Control", "no-store".into()),
        ("X-Content-Type-Options", "nosniff".into()),
    ];
    if asked.is_some() {
        h.push(("Content-Range", format!("bytes {start}-{end}/{size}")));
    }
    let head = ctx.conn.respond_head(if asked.is_some() { 206 } else { 200 }, &h);
    if head.is_err() || ctx.method == "HEAD" {
        return Ok(());
    }
    let (mut at, end) = (start as u64, end as u64 + 1);
    if at < HEAD {
        let h = wav_head(p.bytes);
        let to = end.min(HEAD);
        if ctx.conn.write_more(&h[at as usize..to as usize]).is_err() {
            return Ok(());
        }
        at = to;
    }
    let mut buf = vec![0u8; 1 << 16];
    while at < end {
        let pos = at - HEAD;
        let ready = {
            let mut made = p.made.lock().unwrap_or_else(|e| e.into_inner());
            made.read = pos;
            p.more.notify_all();
            while made.at <= pos && !made.over {
                made = p.more.wait(made).unwrap_or_else(|e| e.into_inner());
            }
            made.at
        };
        if ready <= pos && p.stop.cancelled() {
            break;
        }
        let want = (end - at).min(buf.len() as u64) as usize;
        let n = if ready <= pos {
            // (ffmpeg gave a few samples less than the title's length: silence)
            buf[..want].fill(0);
            want
        } else {
            let want = want.min((ready - pos) as usize);
            let mut f = p.file.lock().unwrap_or_else(|e| e.into_inner());
            let got = f.seek(SeekFrom::Start(pos)).and_then(|_| f.read(&mut buf[..want])).unwrap_or(0);
            // (the silence before a trimmed title was never written)
            buf[got..want].fill(0);
            want
        };
        if ctx.conn.write_more(&buf[..n]).is_err() {
            break; // (the player dropped this range)
        }
        at += n as u64;
    }
    Ok(())
}

// -- a voice --------------------------------------------------------------------------------------

/// A recording of the page (the body), kept as media/voice-N.flac: what a recorder writes says no length
fn voice(ctx: &mut Ctx) -> Res<()> {
    let ext = match ctx.q("type").unwrap_or("").split(';').next().unwrap_or("") {
        "audio/mp4" => "mp4",
        "audio/webm" => "webm",
        "audio/ogg" => "ogg",
        other => return Err(Fail::Bad(format!("a recording is audio/mp4 or audio/webm, not {other:?}"))),
    };
    let app = ctx.app;
    let folder = resolve(app, Some("media"))?;
    std::fs::create_dir_all(&folder).map_err(|e| super::api::os_fail(&e, &folder))?;
    let mut left = ctx.content_length()?;
    let dir = pyos::mkdtemp("oncemore-voice-")?;
    let taken = (|| -> Res<Json> {
        // (what a recorder writes is smaller than the FLAC; its size is asked for before, §205)
        crate::space::check_here(&folder, left.saturating_mul(4), "the recorded voice")?;
        let raw = join(&dir, &format!("voice.{ext}"));
        let mut f = std::fs::File::create(&raw).map_err(|e| super::api::os_fail(&e, &raw))?;
        let mut buf = vec![0u8; 1 << 18];
        while left > 0 {
            let want = (left as usize).min(buf.len());
            let got = ctx.conn.reader.read(&mut buf[..want]).unwrap_or(0);
            if got == 0 {
                return Err(Fail::Bad("upload interrupted".into()));
            }
            f.write_all(&buf[..got]).map_err(|e| super::api::os_fail(&e, &raw))?;
            left -= got as i64;
        }
        drop(f);
        let (made, peak) = app.cx().voice(&raw, &join(&dir, "voice.flac"))?;
        // (its name is taken by making it: two recordings at once get two)
        let mut n = 1;
        let dest = loop {
            let dest = join(&folder, &format!("voice-{n}.flac"));
            match std::fs::OpenOptions::new().write(true).create_new(true).open(&dest) {
                Ok(_) => break dest,
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => n += 1,
                Err(e) => return Err(super::api::os_fail(&e, &dest)),
            }
        };
        let part = format!("{dest}.part");
        let moved = std::fs::copy(&made, &part).and_then(|_| std::fs::rename(&part, &dest));
        if let Err(e) = moved {
            let _ = std::fs::remove_file(&part);
            let _ = std::fs::remove_file(&dest);
            return Err(super::api::os_fail(&e, &dest));
        }
        let info = app.cx().probe_j(&Json::Str(dest.clone()))?;
        Ok(answer(vec![
            ("path", Json::Str(rel(app, &dest))),
            ("duration", info.get("duration").cloned().unwrap_or(Json::Null)),
            ("peak_db", peak.map_or(Json::Null, |x| Json::Float(py::round_to(x, 1)))),
            ("media", media(app)?),
        ]))
    })();
    pyos::rmtree(&dir);
    ctx.json(&taken?);
    Ok(())
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_wav_head_is_44_bytes() {
        let h = super::wav_head(400);
        assert_eq!(h.len(), 44);
        assert_eq!(&h[40..], &400u32.to_le_bytes());
        assert_eq!(&h[4..8], &436u32.to_le_bytes());
    }
}
