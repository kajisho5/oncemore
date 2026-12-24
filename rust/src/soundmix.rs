//! The sound of a title that is mixed (2.0, DECISIONS §493): music under it that steps back where
//! somebody speaks, a voice recorded over it, less noise, its own sound louder or lower, and the fades.
//! One graph for the DVD, the Blu-ray, the web version, the MP4, the loudness and the preview:
//!
//!   own sound: less noise -> delay_ms -> own_db -> x curve (steps back under a voice)  \
//!   music, each: from/to/repeat -> volume_db -> x curve (its fades, steps back)         > the mix
//!   voice, each: from/to -> less noise -> volume_db                                    /
//!   the mix -> loudness -> gain_db -> fade.in/out -> limiter -> codec        (encode::sound_filters)
//!
//! A title that uses none of the keys never comes here.

use crate::encode::{self, ETitle, Encoder};
use crate::errors::{raise, Result};
use crate::json::{self, Json};
use crate::{py, pyos, pypath, tools};

/// Of the way speech is found and of what is kept in the `sound` folder: another number, all is found anew
const VERSION: &str = "1";
/// How long before somebody speaks the music begins to step back, and how long it takes to return
pub const DOWN: f64 = 0.25;
pub const UP: f64 = 0.8;
/// Values a second of a curve
const RATE: f64 = 100.0;

// -- the keys ----------------------------------------------------------------------------------

/// A song or a voice (project: audio.music[], audio.voice[]); `file` is its full path.
#[derive(Clone, Debug, PartialEq)]
pub struct Piece {
    pub voice: bool,
    pub file: String,
    pub stream: i64,
    /// (before 0 in a title that is trimmed: its beginning is skipped)
    pub start: f64,
    pub end: Option<f64>,
    pub from: f64,
    pub to: Option<f64>,
    pub repeat: bool,
    pub volume: f64,
    pub duck: f64,
    pub fade_in: f64,
    pub fade_out: f64,
    pub denoise: f64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Mix {
    /// None: the title's own sound is not heard
    pub own_db: Option<f64>,
    pub denoise: f64,
    /// None: found by oncemore; the third: how far the songs step back there (None: as each song says)
    pub speech: Option<Vec<Place>>,
    pub music: Vec<Piece>,
    pub voice: Vec<Piece>,
    /// None: every track gets the music and the voice (counted from 1)
    pub tracks: Option<Vec<i64>>,
    /// each joined clip's own: its volume (None: not heard) and less noise (None: the title's)
    pub clips: Vec<(Option<f64>, Option<f64>)>,
}

/// Where somebody speaks: from, to, and how far the songs step back there (None: as each song says)
pub type Place = (f64, f64, Option<f64>);

impl Default for Mix {
    fn default() -> Mix {
        Mix { own_db: Some(0.0), denoise: 0.0, speech: None, music: vec![], voice: vec![], tracks: None, clips: vec![] }
    }
}

/// The title's own fades (project: titles[].fade), in seconds; 0: none
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Fade {
    pub fin: f64,
    pub fout: f64,
    pub picture: bool,
    pub sound: bool,
}

fn num(v: &Json, k: &str, d: f64) -> f64 {
    match v.get(k) {
        Some(x @ (Json::Int(_) | Json::Float(_) | Json::Big(_))) => x.f(),
        _ => d,
    }
}

fn opt(v: &Json, k: &str) -> Option<f64> {
    v.get(k).filter(|x| !matches!(x, Json::Null)).map(Json::f)
}

fn list(v: &Json, k: &str) -> Vec<Json> {
    v.get(k).and_then(Json::as_arr).cloned().unwrap_or_default()
}

impl Piece {
    fn read(v: &Json, voice: bool) -> Piece {
        Piece {
            voice,
            file: v.get("file").and_then(Json::as_str).unwrap_or("").to_string(),
            stream: num(v, "stream", 0.0) as i64,
            start: num(v, "start", 0.0),
            end: opt(v, "end"),
            from: num(v, "from", 0.0),
            to: opt(v, "to"),
            repeat: v.get("repeat").is_some_and(Json::truthy),
            volume: num(v, "volume_db", 0.0),
            duck: num(v, "duck_db", 0.0),
            fade_in: num(v, "fade_in", 0.0),
            fade_out: num(v, "fade_out", 0.0),
            denoise: num(v, "denoise_db", 0.0),
        }
    }
}

impl Mix {
    /// The title's `mix` (its audio keys with full paths and seconds); None: nothing is mixed
    pub fn read(v: Option<&Json>) -> Option<Mix> {
        let v = v.filter(|x| x.truthy())?;
        let pieces = |k: &str, voice: bool| list(v, k).iter().map(|p| Piece::read(p, voice)).collect::<Vec<_>>();
        let mix = Mix {
            own_db: if v.get("own_db") == Some(&Json::Null) { None } else { Some(num(v, "own_db", 0.0)) },
            denoise: num(v, "denoise_db", 0.0),
            speech: v.get("speech").and_then(Json::as_arr).map(|a| {
                a.iter().filter_map(|p| p.as_arr().filter(|p| p.len() > 1).map(|p| (p[0].f(), p[1].f(), p.get(2).map(Json::f)))).collect()
            }),
            music: pieces("music", false),
            voice: pieces("voice", true),
            tracks: v.get("mix_tracks").and_then(Json::as_arr).map(|a| a.iter().map(|x| x.f() as i64).collect()),
            clips: list(v, "clips")
                .iter()
                .map(|c| (if c.get("own_db") == Some(&Json::Null) { None } else { Some(num(c, "own_db", 0.0)) }, opt(c, "denoise_db")))
                .collect(),
        };
        mix.wanted().then_some(mix)
    }

    pub fn wanted(&self) -> bool {
        self.own_db != Some(0.0) || self.denoise > 0.0 || !self.music.is_empty() || !self.voice.is_empty() || self.of_clips()
    }

    fn of_clips(&self) -> bool {
        self.clips.iter().any(|c| *c != (Some(0.0), None))
    }

    /// Less noise clip by clip: one of them has its own
    fn clip_noise(&self, k: usize) -> Option<f64> {
        self.clips.iter().any(|c| c.1.is_some()).then(|| self.clips.get(k).and_then(|c| c.1).unwrap_or(self.denoise))
    }

    /// Whether the track (from 0) gets the music and the voice
    fn on(&self, track: usize) -> bool {
        self.tracks.as_ref().is_none_or(|t| t.contains(&(track as i64 + 1)))
    }

    fn pieces(&self) -> impl Iterator<Item = &Piece> {
        self.music.iter().chain(self.voice.iter())
    }
}

impl Fade {
    pub fn read(v: Option<&Json>) -> Fade {
        let Some(v) = v.filter(|x| x.truthy()) else { return Fade::default() };
        let what = v.get("what").and_then(Json::as_str).unwrap_or("both");
        Fade { fin: num(v, "in", 0.0), fout: num(v, "out", 0.0), picture: what != "sound", sound: what != "picture" }
    }

    /// Its two lengths in a title of `length` seconds: longer ones share it, as the clips' do
    pub fn fitted(&self, length: f64) -> (f64, f64) {
        share(self.fin, self.fout, length)
    }

    pub fn of_sound(&self) -> bool {
        self.sound && self.fin + self.fout > 0.0
    }

    pub fn of_picture(&self) -> bool {
        self.picture && self.fin + self.fout > 0.0
    }
}

fn share(a: f64, b: f64, length: f64) -> (f64, f64) {
    let total = a + b;
    if total <= length || total <= 0.0 {
        (a, b)
    } else {
        (a * length.max(0.0) / total, b * length.max(0.0) / total)
    }
}

/// The files these keys of a project's title name, as they are written there
pub fn files(title: &Json) -> Vec<String> {
    let audio = title.get("audio").cloned().unwrap_or(Json::Null);
    ["music", "voice"].iter().flat_map(|k| list(&audio, k)).filter_map(|p| p.get("file")?.as_str().map(str::to_string)).collect()
}

/// What the encoded title depends on besides the rest of its cache key: Null when there is none of it. (The
/// places where somebody speaks follow from the files, which are in it.)
/// `picture`: what its picture alone depends on.
pub fn cache_part(mix: &Json, fade: &Json, picture: bool) -> Vec<(&'static str, Json)> {
    let mut out = vec![];
    if picture {
        let f = Fade::read(Some(fade));
        return if f.of_picture() { vec![("fade", Json::Arr(vec![Json::Float(f.fin), Json::Float(f.fout)]))] } else { out };
    }
    if Mix::read(Some(mix)).is_some() {
        let mut m = mix.clone();
        if let Json::Obj(items) = &mut m {
            for (k, v) in items.iter_mut() {
                if let (true, Json::Arr(pieces)) = (k == "music" || k == "voice", v) {
                    for p in pieces.iter_mut() {
                        if let Json::Obj(o) = p {
                            let sig = crate::buildflow::file_sig(o.iter().find(|(k, _)| k == "file").and_then(|(_, f)| f.as_str()));
                            json::set(o, "file", sig);
                        }
                    }
                }
            }
        }
        out.push(("mix", m));
    }
    if fade.truthy() {
        out.push(("fade", fade.clone()));
    }
    out
}

/// The picture's fade, as the last of its filters: black on the first and the last picture. A recording whose
/// picture ends a little before its sound is held until the title's end, so that its last picture is black too.
pub fn picture_fade(fade: &Fade, length: f64, fps: (i64, i64), hold: bool) -> String {
    let (fin, fout) = fade.fitted(length);
    let mut out = String::new();
    if !fade.picture || fps.0 <= 0 {
        return out;
    }
    if fin > 0.0 {
        out += &format!(",fade=t=in:st=0:d={}", sec(fin));
    }
    if fout > 0.0 {
        if hold {
            out += ",tpad=stop_mode=clone:stop_duration=1";
        }
        // (whole pictures: half a second at 25 a second would leave the last one grey)
        let fps = fps.0 as f64 / fps.1 as f64;
        let (n, k) = ((length * fps + 1e-6).floor(), (fout * fps).round().max(1.0));
        out += &format!(",fade=t=out:st={}:d={}", sec(((n - 1.0 - k) / fps).max(0.0)), sec(k / fps));
    }
    out
}

/// The sound's fades of a title from `from` on
pub fn sound_fade(title: &ETitle) -> Vec<String> {
    let mut out = vec![];
    if !title.fade.of_sound() || title.length <= 0.0 {
        return out;
    }
    let (fin, fout) = title.fade.fitted(title.length);
    if fin > 0.0 && title.from <= 0.0 {
        out.push(format!("afade=t=in:st=0:d={}", sec(fin)));
    }
    if fout > 0.0 {
        out.push(format!("afade=t=out:st={}:d={}", sec((title.length - fout - title.from).max(0.0)), sec(fout)));
    }
    out
}

// -- where a piece is, and how loud ---------------------------------------------------------------

/// A piece on its title: heard from `start` to `end` (the title's time), its file from `from` to `to`.
#[derive(Clone, Debug, PartialEq)]
pub struct Placed {
    pub start: f64,
    pub end: f64,
    pub from: f64,
    pub to: f64,
}

/// Where a piece is heard in a title of `length` seconds, its file `have` seconds long: None when it is not
pub fn place(p: &Piece, have: f64, length: f64) -> Option<Placed> {
    let to = p.to.unwrap_or(have).min(if have > 0.0 { have } else { f64::INFINITY });
    let span = to - p.from;
    if !span.is_finite() || span < 0.001 {
        return None;
    }
    let own = p.start + span;
    let end = match p.end {
        Some(e) if p.repeat => e,
        Some(e) => e.min(own),
        None if p.repeat => length,
        None => own,
    };
    let end = end.min(length);
    (end - p.start.max(0.0) >= 0.001).then_some(Placed { start: p.start, end, from: p.from, to })
}

impl Placed {
    /// Is more heard than its file has: a song that repeats, and comes round
    fn rounds(&self) -> bool {
        self.end - self.start > self.to - self.from + 1e-6
    }
}

/// Where a level goes down, and by how many dB
pub type Dip = (f64, f64, f64);

/// How far down it is at `t`: 0 to 1 in the quarter of a second before the place, back in 0.8 s after it
fn depth(t: f64, a: f64, b: f64) -> f64 {
    if t < a - DOWN || t > b + UP {
        0.0
    } else if t < a {
        (t - a + DOWN) / DOWN
    } else if t <= b {
        1.0
    } else {
        1.0 - (t - b) / UP
    }
}

/// The gain at `t` of what is heard from `start` to `end`: its fades and the dips; the page draws the same
/// (app.js, gainLine; tests/test_2_sound.py holds the two together)
pub fn gain(t: f64, start: f64, end: f64, fades: (f64, f64), dips: &[Dip]) -> f64 {
    let mut f = 1.0f64;
    if fades.0 > 0.0 {
        f = f.min(((t - start) / fades.0).max(0.0));
    }
    if fades.1 > 0.0 {
        f = f.min(((end - t) / fades.1).max(0.0));
    }
    let down = dips.iter().map(|(a, b, db)| db * depth(t, *a, *b)).fold(0.0, f64::max);
    f * 10f64.powf(-down / 20.0)
}

/// A curve as a WAV of 32-bit floats: one channel, 100 values a second from `a` to `b`, a second more of the
/// first value in front and of the last behind (what a resampler reads before and after).
pub fn curve(a: f64, b: f64, at: impl Fn(f64) -> f64) -> Vec<u8> {
    let n = ((b - a + 2.0) * RATE).ceil() as usize + 1;
    let mut out = Vec::with_capacity(44 + 4 * n);
    let data = 4 * n as u32;
    out.extend(b"RIFF");
    out.extend((36 + data).to_le_bytes());
    out.extend(b"WAVEfmt ");
    out.extend(16u32.to_le_bytes());
    out.extend([3u16, 1].iter().flat_map(|x| x.to_le_bytes()));
    out.extend([RATE as u32, 4 * RATE as u32].iter().flat_map(|x| x.to_le_bytes()));
    out.extend([4u16, 32].iter().flat_map(|x| x.to_le_bytes()));
    out.extend(b"data");
    out.extend(data.to_le_bytes());
    for i in 0..n {
        let t = (a + i as f64 / RATE - 1.0).clamp(a, b);
        out.extend((at(t) as f32).to_le_bytes());
    }
    out
}

// -- where somebody speaks -------------------------------------------------------------------------

/// The places where somebody speaks, and how loud the noise is (dB)
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Speech {
    pub places: Vec<(f64, f64)>,
    pub floor: f64,
}

/// Levels of 20 ms (dB) -> where somebody speaks. A 20 ms counts when it is 9 dB over the noise (the lowest
/// tenth of half a minute either side) and the second either side of it goes down and up as syllables do.
pub fn speech_of(levels: &[f32]) -> Speech {
    const ROUND: usize = 1500;
    let part = |w: &mut Vec<f32>, at: f64| -> f32 {
        let k = ((w.len() as f64 * at) as usize).min(w.len() - 1);
        *w.select_nth_unstable_by(k, |a, b| a.total_cmp(b)).1
    };
    let floors: Vec<f32> = (0..levels.len())
        .step_by(50)
        .map(|s| part(&mut levels[s.saturating_sub(ROUND)..(s + ROUND).min(levels.len())].to_vec(), 0.1))
        .collect();
    let mut places: Vec<(f64, f64)> = vec![];
    for (i, &l) in levels.iter().enumerate() {
        if l <= (floors[i / 50] + 9.0).max(-55.0) {
            continue;
        }
        let mut near = levels[i.saturating_sub(35)..(i + 36).min(levels.len())].to_vec();
        let hi = part(&mut near, 0.9);
        if hi - part(&mut near, 0.1) <= 12.0 {
            continue;
        }
        let (mut falls, mut up) = (0, false);
        for &x in &levels[i.saturating_sub(50)..(i + 51).min(levels.len())] {
            if x > hi - 5.0 {
                up = true;
            } else if x < hi - 11.0 && up {
                up = false;
                falls += 1;
            }
        }
        if falls < 2 {
            continue;
        }
        let t = i as f64 * 0.02;
        match places.last_mut() {
            Some(p) if t - p.1 < 1.5 => p.1 = t + 0.02,
            _ => places.push((t, t + 0.02)),
        }
    }
    places.retain(|(a, b)| b - a >= 0.6);
    let r = |x: f64| py::round_to(x, 2);
    let places = places.into_iter().map(|(a, b)| (r(a), r(b))).collect();
    let mut all = floors;
    let floor = if all.is_empty() { -100.0 } else { part(&mut all, 0.5) as f64 };
    Speech { places, floor: py::round_to(floor, 1) }
}

// -- what is kept in the cache folder ------------------------------------------------------------------

/// The folder of a project's `sound` files
pub fn folder(base: &str) -> Option<String> {
    let dir = crate::settings::cache_dir(&crate::settings::ProcessEnv, base).ok()?;
    Some(pypath::join(&dir, "sound"))
}

fn sha(text: &[u8]) -> String {
    let mut h = crate::sha256::Sha256::new();
    h.update(text);
    h.hex()[..32].to_string()
}

fn file_key(path: &str, more: &str) -> String {
    let size = pyos::getsize(path).unwrap_or(0);
    sha(format!("{VERSION}\0{}\0{size}\0{}\0{more}", pypath::abspath(path), encode::mtime_ns(path)).as_bytes())
}

/// The name of the file that holds a round of a song that repeats (Encoder::loop_file)
fn loop_name(p: &Piece, at: &Placed) -> String {
    format!("loop-{}.wav", file_key(&p.file, &format!("{}\0{}\0{}", p.stream, sec(at.from), sec(at.to))))
}

/// The bytes a build writes for the songs that repeat: of each title its mix and how long it is; `sound`: the folder;
/// `length`: of a file. One that is there already, or is under two titles, is written once (48 kHz, stereo, 24 bit)
pub(crate) fn loops_room(titles: &[(Mix, f64)], sound: &str, length: &mut dyn FnMut(&str) -> Result<f64>) -> Result<i64> {
    let (mut names, mut bytes) = (vec![], 0.0);
    for (mix, long) in titles {
        for p in mix.music.iter().filter(|p| p.repeat) {
            let Some(at) = place(p, length(&p.file)?, *long).filter(Placed::rounds) else { continue };
            let name = loop_name(p, &at);
            if !names.contains(&name) && !pyos::isfile(&pypath::join(sound, &name)) {
                bytes += (at.to - at.from) * 48_000.0 * 6.0;
                names.push(name);
            }
        }
    }
    Ok(bytes as i64)
}

/// Written beside and moved in place: another build may read it at the same time
pub(crate) fn keep(path: &str, data: &[u8]) -> Result<()> {
    pyos::makedirs(&pypath::dirname(path), true)?;
    let part = format!("{path}.{}.part", pyos::pid_tid());
    pyos::write(&part, data)?;
    pyos::replace(&part, path)
}

/// Used now, so that it is not the oldest
fn used(path: &str) {
    if let Ok(f) = std::fs::File::options().write(true).open(path) {
        let _ = f.set_modified(std::time::SystemTime::now());
    }
}

/// 99 songs and 99 voices are as many open files, and macOS starts an app with 256: as many as 4096 where it may
fn more_files() {
    static ONCE: std::sync::Once = std::sync::Once::new();
    #[repr(C)]
    struct Limit {
        now: u64,
        most: u64,
    }
    extern "C" {
        fn getrlimit(what: i32, l: *mut Limit) -> i32;
        fn setrlimit(what: i32, l: *const Limit) -> i32;
    }
    ONCE.call_once(|| {
        let what = if cfg!(target_os = "macos") { 8 } else { 7 };
        let mut l = Limit { now: 0, most: 0 };
        // SAFETY: both take a pointer to a struct rlimit, two 64-bit numbers on every system oncemore runs on
        unsafe {
            if getrlimit(what, &mut l) == 0 && l.now < 4096.min(l.most) {
                l.now = 4096.min(l.most);
                setrlimit(what, &l);
            }
        }
    });
}

// -- the graph -------------------------------------------------------------------------------------

fn sec(x: f64) -> String {
    py::fixed(x, 6)
}

fn layout(title: &ETitle) -> &'static str {
    if title.audio_channels == 6 && title.audio_codec != "lpcm" {
        "5.1"
    } else {
        "stereo"
    }
}

fn form(layout: &str) -> String {
    format!("aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts={layout}")
}

fn volume(db: f64) -> String {
    if db == 0.0 {
        String::new()
    } else {
        format!(",volume={}dB", py::g_any(db))
    }
}

/// The songs and the voices of a title, put together: the inputs they need, their chains, and a label for each
/// track that gets them; `own`: the input of the curve the title's own sound is multiplied with.
#[derive(Default)]
pub struct Bed {
    pub inputs: Vec<String>,
    pub chains: Vec<String>,
    pub labels: Vec<Option<String>>,
    pub own: Option<usize>,
}

/// Where the title's own sound is read from, so that it is right from `from` on when it is moved by `delay` ms:
/// (the time in it, the milliseconds of silence before it)
pub fn own_start(from: f64, delay: f64) -> (f64, i64) {
    let at = from - delay / 1000.0;
    if at >= 0.0 {
        (at, 0)
    } else {
        (0.0, py::round_i(-at * 1000.0))
    }
}

impl Encoder<'_, '_> {
    fn sound_path(&self, name: &str) -> String {
        let dir = self.caches.sound.clone().unwrap_or_else(|| {
            pypath::join(&std::env::temp_dir().to_string_lossy(), &format!("oncemore-sound-{}", std::process::id()))
        });
        pypath::join(&dir, name)
    }

    /// The input and the graph of a title's track `k` from title.from on: its label is the last
    fn sound_of(&mut self, title: &ETitle, probes: &Json, disc: &encode::EDisc, k: usize) -> Result<(Vec<String>, String, String)> {
        if title.clips.is_empty() {
            let (read, _) = own_start(title.from, title.audio_delay.f());
            let mut inputs = vec![];
            if title.from > 0.0 {
                inputs.extend(["-ss".to_string(), sec(read)]);
            }
            inputs.extend(["-i".to_string(), title.source.clone()]);
            let (extra, graph, labels) = self.mix_graph(title, probes, false, Some(k))?;
            inputs.extend(extra);
            let label = labels.first().cloned().unwrap_or_default();
            return Ok((inputs, graph, label));
        }
        let mode = title.video_mode.clone().unwrap_or_else(|| "progressive".into());
        let (inputs, graph, _) = self.clip_graph(title, probes, disc, &mode, false, true, false)?;
        Ok((inputs, graph, "[a0]".into()))
    }

    /// The files of a title probed, and the title with its length
    fn known(&mut self, title: &ETitle) -> Result<(ETitle, Json)> {
        let mut probes = vec![];
        let mut files: Vec<String> = title.clips.iter().map(|c| c.source.clone()).collect();
        if files.is_empty() {
            files.push(title.source.clone());
            files.extend(title.audio_tracks.iter().map(|a| a.0.clone()));
        }
        for f in files {
            if !probes.iter().any(|(k, _)| *k == f) {
                let info = self.probe(&f)?;
                probes.push((f, info));
            }
        }
        let length = if title.clips.is_empty() {
            probes.first().map_or(0.0, |(_, i)| num(i, "duration", 0.0))
        } else {
            title.clips.iter().map(|c| c.duration.unwrap_or(0.0)).sum()
        };
        let mut t = title.of_length(length);
        // (as an AC-3 track is made; a title that is not mixed goes the same way)
        t.audio_codec = "ac3".into();
        t.audio_passthrough = false;
        t.mix.get_or_insert_with(Mix::default);
        Ok((t, Json::Obj(probes)))
    }

    /// The program that gives the sound of a title from `from` on, `longest` at most, as 16-bit stereo at 48 kHz, and
    /// how long that is. It is made from ten seconds before, which are thrown away: a filter that listens to what was
    /// (less noise, the limiter) is then where it is on the disc
    pub fn part(&mut self, title: &ETitle, disc: &encode::EDisc, k: usize, from: f64, longest: f64) -> Result<(Vec<String>, f64)> {
        let (mut t, probes) = self.known(title)?;
        let (fin, fout) = if t.fade.of_sound() { t.fade.fitted(t.length) } else { (0.0, 0.0) };
        let from = from.min(t.length);
        let mut begin = (from - 10.0).min(t.length - fout).floor().max(0.0);
        if begin < fin {
            begin = 0.0;
        }
        t.from = begin;
        let length = (t.length - from).min(longest).max(0.0);
        let (inputs, graph, label) = self.sound_of(&t, &probes, disc, k)?;
        let mut cmd = vec![encode::program(self.t, "ffmpeg")?];
        cmd.extend(["-hide_banner", "-nostdin", "-v", "error"].map(String::from));
        cmd.extend(inputs);
        let cut = format!("{label}asetpts=N/SR/TB,atrim=start={}:end={},asetpts=PTS-STARTPTS[heard]", sec(from - begin), sec(from - begin + length));
        cmd.extend(["-filter_complex".to_string(), format!("{graph};{cut}"), "-map".into(), "[heard]".into()]);
        cmd.extend(["-ac", "2", "-ar", "48000", "-f", "s16le", "pipe:1"].map(String::from));
        Ok((cmd, length))
    }

    /// The program that says how loud a title is with all that is mixed into it, before its volume and loudness are set
    pub fn whole_mix(&mut self, title: &ETitle, disc: &encode::EDisc, k: usize) -> Result<Vec<String>> {
        let (mut t, probes) = self.known(title)?;
        t.measuring = true;
        t.fade = Fade::default();
        let (inputs, graph, label) = self.sound_of(&t, &probes, disc, k)?;
        let mut cmd = vec![encode::program(self.t, "ffmpeg")?];
        cmd.extend(["-hide_banner", "-nostdin"].map(String::from));
        cmd.extend(inputs);
        cmd.extend(["-filter_complex".to_string(), format!("{graph};{label}ebur128=peak=true:framelog=verbose[heard]")]);
        cmd.extend(["-map", "[heard]", "-f", "null", "-"].map(String::from));
        Ok(cmd)
    }

    /// A title whose sound alone changed: its new sound beside the picture of `made`, the file encoded before.
    /// The program's inputs, `-map`s and graph (the picture first, as when it is encoded), and its sound tracks.
    pub fn new_sound(&mut self, title: &ETitle, probes: &Json, disc: &encode::EDisc, mode: &str, bd: bool, made: &str) -> Result<(Vec<String>, Vec<String>, usize)> {
        let (mut inputs, graph, labels) = if title.clips.is_empty() {
            let (extra, graph, labels) = self.audio_graph(title, probes, bd)?;
            let mut inputs = vec!["-i".to_string(), title.source.clone()];
            inputs.extend(extra);
            (inputs, graph, labels)
        } else {
            self.clip_graph(title, probes, disc, mode, false, true, bd)?
        };
        let n = inputs.iter().filter(|x| *x == "-i").count();
        inputs.extend(["-i".to_string(), made.to_string()]);
        let mut maps = vec!["-filter_complex".to_string(), graph, "-map".into(), format!("{n}:v:0")];
        for l in &labels {
            maps.extend(["-map".to_string(), l.clone()]);
        }
        Ok((inputs, maps, labels.len()))
    }

    /// Whether the picture of `out` is that of `made`: as far from the sound and as long
    pub fn same_picture(&mut self, made: &str, out: &str) -> Result<bool> {
        let mut starts = vec![];
        for path in [made, out] {
            let mut cmd = vec![encode::program(self.t, "ffprobe")?];
            cmd.extend(["-v", "error", "-show_entries", "stream=codec_type,start_time", "-of", "csv=p=0", path].map(String::from));
            let Some((0, text, _)) = encode::run_text(self.t, &cmd, 120)? else { return Ok(false) };
            let of = |kind: &str| text.lines().find_map(|l| l.strip_prefix(kind)?.trim_matches(',').parse::<f64>().ok());
            let (Some(v), Some(a)) = (of("video,"), of("audio,")) else { return Ok(false) };
            starts.push(v - a);
        }
        let (Some(a), Some(b)) = (self.picture_length(made)?, self.picture_length(out)?) else { return Ok(false) };
        Ok((starts[0] - starts[1]).abs() < 0.002 && (a - b).abs() < 0.002)
    }

    /// Where a loudness that was measured is kept: named by all that was asked and the ffmpeg that was
    pub(crate) fn loudness_file(&mut self, key: &str) -> Option<String> {
        self.caches.sound.as_ref()?;
        let ffmpeg = self.t.version("ffmpeg").unwrap_or_default();
        Some(self.sound_path(&format!("loudness-{}.json", sha(format!("{VERSION}\0{ffmpeg}\0{key}").as_bytes()))))
    }

    /// audio_graph of a title that is mixed (or a preview's, from title.from on): the sources after its own,
    /// what the mix reads, the chains, and `[a<k>]` for each track; `only`: that track alone
    pub fn mix_graph(&mut self, title: &ETitle, probes: &Json, bd: bool, only: Option<usize>) -> Result<encode::Graph> {
        let mut sources = vec![title.source.clone()];
        for (s, _) in &title.audio_tracks {
            if !sources.contains(s) {
                sources.push(s.clone());
            }
        }
        let (read, pad) = own_start(title.from, title.audio_delay.f());
        let mut extra = vec![];
        for s in &sources[1..] {
            if title.from > 0.0 {
                extra.extend(["-ss".to_string(), sec(read)]);
            }
            extra.extend(["-i".to_string(), s.clone()]);
        }
        let bed = self.bed(title, probes, sources.len(), only)?;
        extra.extend(bed.inputs.iter().cloned());
        let (mut chains, mut labels) = (bed.chains.clone(), vec![]);
        for (k, (src, stream)) in title.audio_tracks.iter().enumerate() {
            if only.is_some_and(|o| o != k) {
                continue;
            }
            let idx = sources.iter().position(|s| s == src).unwrap_or(0);
            let have = probes.get(src).map_or(0.0, |p| num(p, "audio_streams", 0.0));
            // (a gap in the recording stays a gap: what lies on it is placed by the picture)
            let own = (have > *stream as f64).then(|| {
                let cut = if title.from <= 0.0 && read > 0.0 { format!(",{}", from_there(read)) } else { String::new() };
                format!("[{idx}:a:{stream}]aresample=48000:async=1:first_pts=0{cut}")
            });
            chains.extend(self.mixed(title, probes, k, own, pad, &bed)?);
            let target = title.loudness.clone().unwrap_or(Json::Null);
            let mut measure = || self.measure_mix(title, probes, k, &target);
            let after = encode::sound_filters(title, Some(&mut measure))?;
            let mut chain = format!("[mix{k}]anull{after}");
            if !title.measuring {
                chain += ",apad";
            }
            if title.audio_codec == "lpcm" && !encode::lpcm_filter(title, bd).is_empty() && !title.measuring {
                chain += &format!(",{}", encode::lpcm_filter(title, bd));
            }
            chains.push(format!("{chain}[a{k}]"));
            labels.push(format!("[a{k}]"));
        }
        Ok((extra, chains.join(";"), labels))
    }

    /// The loudness of track `k` of a title from one recording, as the disc's graph has it before it is set
    fn measure_mix(&mut self, title: &ETitle, probes: &Json, k: usize, target: &Json) -> Result<Option<Json>> {
        let Some((src, stream)) = title.audio_tracks.get(k) else { return Ok(None) };
        if !title.mixes() {
            // (nothing is mixed: asked as a build of the title asks it)
            return self.measure_loudness(&["-i".into(), src.clone()], "", &format!("[0:a:{stream}]"), target);
        }
        let plain = ETitle { from: 0.0, measuring: true, ..title.clone() };
        let mut inputs = vec!["-i".to_string(), title.source.clone()];
        let (extra, graph, labels) = self.mix_graph(&plain, probes, false, Some(k))?;
        inputs.extend(extra);
        self.measure_loudness(&inputs, &graph, &labels[0], target)
    }

    /// Where somebody speaks in a file, read once and kept
    pub fn speech(&mut self, path: &str, stream: i64) -> Result<Speech> {
        let kept = self.sound_path(&format!("speech-{}.json", file_key(path, &stream.to_string())));
        if let Some(v) = std::fs::read_to_string(&kept).ok().and_then(|t| json::parse(&t).ok()) {
            let places = list(&v, "places").iter().filter_map(|p| p.as_arr().map(|p| (p[0].f(), p[1].f()))).collect();
            return Ok(Speech { places, floor: num(&v, "floor", -60.0) });
        }
        self.t.require(&["ffmpeg"], false, false, "auto")?;
        let mut cmd = vec![encode::program(self.t, "ffmpeg")?];
        cmd.extend(["-hide_banner", "-nostdin", "-v", "error", "-i", path, "-map"].map(String::from));
        cmd.push(format!("0:a:{stream}"));
        let hear = "aformat=channel_layouts=mono,highpass=f=300,lowpass=f=3400,aresample=8000:async=1:first_pts=0";
        cmd.extend(["-af", hear, "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"].map(String::from));
        let mut sp = tools::Spawn::new(cmd);
        sp.stdin = tools::Io::DevNull;
        // (read as it comes: three hours are never in memory, only their levels)
        let (mut levels, mut sum, mut n, mut odd): (Vec<f32>, f64, usize, Option<u8>) = (vec![], 0.0, 0, None);
        let mut each = |mut b: &[u8]| {
            let mut one = |lo: u8, hi: u8| {
                let x = i16::from_le_bytes([lo, hi]) as f64 / 32768.0;
                sum += x * x;
                n += 1;
                if n == 160 {
                    levels.push((10.0 * (sum / 160.0 + 1e-10).log10()) as f32);
                    (sum, n) = (0.0, 0);
                }
            };
            if let (Some(lo), Some((hi, rest))) = (odd, b.split_first()) {
                one(lo, *hi);
                (odd, b) = (None, rest);
            }
            let whole = b.chunks_exact(2);
            if let [last] = whole.remainder() {
                odd = Some(*last);
            }
            whole.for_each(|p| one(p[0], p[1]));
        };
        let r = tools::popen(self.t.host, &sp, Some(&mut each))?;
        tools::finished()?;
        if r.rc != Some(0) && levels.is_empty() {
            let said = tools::tail(&String::from_utf8_lossy(&r.err), 25);
            return Err(tools::failed("ffmpeg (looking for speech)", "it ended with an error", Some(&said), vec![]));
        }
        let got = speech_of(&levels);
        let pairs = got.places.iter().map(|(a, b)| Json::Arr(vec![Json::Float(*a), Json::Float(*b)])).collect();
        let v = Json::Obj(vec![("places".into(), Json::Arr(pairs)), ("floor".into(), Json::Float(got.floor))]);
        keep(&kept, json::dumps(&v).as_bytes())?;
        Ok(got)
    }

    /// A song that repeats, decoded once: compressed files have a gap where they are joined to themselves
    fn loop_file(&mut self, p: &Piece, at: &Placed) -> Result<String> {
        let kept = self.sound_path(&loop_name(p, at));
        if pyos::isfile(&kept) {
            used(&kept);
            return Ok(kept);
        }
        pyos::makedirs(&pypath::dirname(&kept), true)?;
        let part = format!("{kept}.{}.part", pyos::pid_tid());
        let mut cmd = vec![encode::program(self.t, "ffmpeg")?, "-hide_banner".into(), "-nostdin".into(), "-y".into()];
        let (seek, lead) = lead_in(at.from);
        cmd.extend(["-ss".to_string(), sec(seek), "-t".into(), sec(lead + at.to - at.from), "-i".into(), p.file.clone()]);
        cmd.extend(["-vn".to_string(), "-map".into(), format!("0:a:{}", p.stream)]);
        let form = format!("aresample=48000:first_pts=0,atrim=start={}:end={},aformat=channel_layouts=stereo", sec(lead), sec(lead + at.to - at.from));
        cmd.extend(["-af".to_string(), form]);
        cmd.extend(["-c:a", "pcm_s24le", "-rf64", "auto", "-f", "wav"].map(String::from));
        cmd.push(part.clone());
        let o = tools::RunOpts { what: Some("ffmpeg (a song that repeats)".into()), ..Default::default() };
        let r = tools::run(self.t, &cmd, o).and_then(|_| pyos::replace(&part, &kept));
        if r.is_err() {
            let _ = std::fs::remove_file(&part);
        }
        r.map(|_| kept)
    }

    /// How many samples late (at 48 kHz) this ffmpeg's less-noise filter gives the sound: asked of it once, with a
    /// click, so that another ffmpeg does not put a title out of step
    pub fn denoise_lag(&mut self) -> Result<usize> {
        static LAG: std::sync::OnceLock<usize> = std::sync::OnceLock::new();
        if let Some(n) = LAG.get() {
            return Ok(*n);
        }
        let mut cmd = vec![encode::program(self.t, "ffmpeg")?];
        cmd.extend(["-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i"].map(String::from));
        cmd.push("aevalsrc=exprs='if(between(n,9600,9647),0.8,0)':s=48000:d=1".into());
        cmd.extend(["-af", "aformat=sample_fmts=fltp,afftdn=nr=12:nf=-50", "-ac", "1", "-f", "f32le", "pipe:1"].map(String::from));
        let (rc, out, err) = tools::capture(self.t.host, &cmd, false, Some(Json::Int(60)))?;
        let x: Vec<f32> = out.chunks_exact(4).map(|b| f32::from_le_bytes([b[0], b[1], b[2], b[3]]).abs()).collect();
        let most = x.iter().copied().fold(0.0, f32::max);
        if rc != 0 || most < 0.1 {
            let said = tools::tail(&String::from_utf8_lossy(&err), 25);
            return Err(tools::failed("ffmpeg (less noise)", "the filter gave nothing back", Some(&said), vec![]));
        }
        let first = x.iter().position(|v| *v > most / 2.0).unwrap_or(9600);
        Ok(*LAG.get_or_init(|| first.saturating_sub(9600)))
    }

    /// `,less noise` by `db`, in step with the picture; `floor`: how loud the noise is
    fn less_noise(&mut self, db: f64, floor: f64) -> Result<String> {
        if db <= 0.0 {
            return Ok(String::new());
        }
        // (what is measured is the voice's range at its quietest: 20 dB over it reaches white, pink and brown noise and
        // left a voice 18 dB over the noise nearer to the clean one than less did; the filter's own tracking, tn, took
        // 2.5 dB off a hiss where 12 were asked)
        let nf = (floor + 20.0).clamp(-80.0, -20.0);
        let lag = self.denoise_lag()?;
        // (what it holds back is pushed out by as much silence)
        Ok(format!(
            ",apad=pad_len={lag},afftdn=nr={}:nf={},atrim=start_sample={lag},asetpts=PTS-STARTPTS",
            py::g_any(db.clamp(0.01, 97.0)),
            py::g_any(nf)
        ))
    }

    /// The title's own sounds, each with where it is on the title: (file, stream, its time at `at`, at, length)
    fn own_sounds(&self, title: &ETitle, probes: &Json, track: usize) -> Vec<(String, i64, f64, f64, f64)> {
        let has = |path: &str, stream: i64| probes.get(path).is_some_and(|p| num(p, "audio_streams", 0.0) > stream as f64);
        let shift = title.audio_delay.f() / 1000.0;
        if title.clips.is_empty() {
            let Some((src, stream)) = title.audio_tracks.get(track) else { return vec![] };
            return if has(src, *stream) { vec![(src.clone(), *stream, 0.0, shift, title.length)] } else { vec![] };
        }
        let read = clip_shift(title);
        let (mut out, mut at) = (vec![], shift - read);
        let muted = |k: usize| title.mix.as_ref().and_then(|m| m.clips.get(k)).is_some_and(|c| c.0.is_none());
        for (k, c) in title.clips.iter().enumerate() {
            let d = c.duration.unwrap_or(0.0);
            if !c.still() && has(&c.source, 0) && !muted(k) {
                out.push((c.source.clone(), 0, c.start - read, at, d));
            }
            at += d;
        }
        out
    }

    /// Where somebody speaks in the title: in its own sound (what the project says, else found)
    pub fn own_places(&mut self, title: &ETitle, probes: &Json) -> Result<Vec<Place>> {
        let mix = title.mix.clone().unwrap_or_default();
        if let Some(given) = mix.speech {
            return Ok(given);
        }
        if mix.own_db.is_none() {
            return Ok(vec![]);
        }
        let track = (0..title.audio_tracks.len().max(1)).find(|k| mix.tracks.as_ref().is_none_or(|t| t.contains(&(*k as i64 + 1))));
        let mut out = vec![];
        for (path, stream, from, at, length) in self.own_sounds(title, probes, track.unwrap_or(0)) {
            let found = self.speech(&path, stream)?.places;
            out.extend(moved(&found, from, at, length).into_iter().map(|(a, b)| (a, b, None)));
        }
        out.retain(|(a, b, _): &Place| *b > 0.0 && *a < title.length);
        Ok(out)
    }

    /// What a joined clip's own sound goes through before it is joined; None: it is not heard
    pub fn clip_sound(&mut self, title: &ETitle, k: usize) -> Result<Option<String>> {
        let Some(mix) = &title.mix else { return Ok(Some(String::new())) };
        let (db, noise) = (mix.clips.get(k).map_or(Some(0.0), |c| c.0), mix.clip_noise(k).unwrap_or(0.0));
        let Some(db) = db else { return Ok(None) };
        let floor = if noise > 0.0 { self.speech(&title.clips[k].source, 0)?.floor } else { 0.0 };
        Ok(Some(self.less_noise(noise, floor)? + &volume(db)))
    }

    fn piece_length(&mut self, p: &Piece) -> Result<f64> {
        if let Some((_, d)) = self.caches.lengths.iter().find(|(k, _)| *k == p.file) {
            return Ok(*d);
        }
        let d = self.probe(&p.file)?.get("duration").map_or(0.0, Json::f);
        self.caches.lengths.push((p.file.clone(), d));
        Ok(d)
    }

    /// Where the voices speak: each voice's dips for what is under it (its place, its duck_db)
    pub fn voice_places(&mut self, title: &ETitle) -> Result<Vec<Dip>> {
        let mut out = vec![];
        for p in title.mix.clone().unwrap_or_default().voice {
            let have = self.piece_length(&p)?;
            let Some(at) = place(&p, have, title.length) else { continue };
            let found = self.speech(&p.file, p.stream)?.places;
            let mut here = moved(&found, at.from, at.start, at.end - at.start);
            if here.is_empty() {
                here = vec![(at.start, at.end)];
            }
            out.extend(here.into_iter().map(|(a, b)| (a, b, p.duck)));
        }
        Ok(out)
    }

    fn curve_input(&mut self, a: f64, b: f64, at: impl Fn(f64) -> f64, inputs: &mut Vec<String>) -> Result<()> {
        let wav = curve(a, b, at);
        let path = self.sound_path(&format!("curve-{}.wav", sha(&wav)));
        if pyos::isfile(&path) {
            used(&path);
        } else {
            keep(&path, &wav)?;
        }
        inputs.extend(["-i".to_string(), path]);
        Ok(())
    }

    /// The songs and voices of `title` from title.from on; `first`: the number its first input has; `only`: the
    /// one track that is made (a preview, a measurement)
    pub fn bed(&mut self, title: &ETitle, probes: &Json, first: usize, only: Option<usize>) -> Result<Bed> {
        let Some(mix) = title.mix.clone() else { return Ok(Bed::default()) };
        more_files();
        let (lay, w0, length) = (layout(title), title.from, title.length);
        let fmt = form(lay);
        let spread = if lay == "5.1" { "pan=5.1|c0=c0|c1=c0|c2=c0|c3=c0|c4=c0|c5=c0" } else { "pan=stereo|c0=c0|c1=c0" };
        let line = |k: usize, to: &str| format!("[{k}:a:0]aresample=48000,atrim=start=1,asetpts=PTS-STARTPTS,{spread},{fmt}[{to}]");
        let mut bed = Bed::default();
        let voices = self.voice_places(title)?;
        let own = if mix.music.iter().any(|m| m.duck > 0.0) { self.own_places(title, probes)? } else { vec![] };
        let count = |b: &Bed| first + b.inputs.iter().filter(|x| *x == "-i").count();
        if mix.own_db.is_some() && voices.iter().any(|v| v.2 > 0.0) {
            bed.own = Some(count(&bed));
            self.curve_input(w0, length, |t| gain(t, 0.0, length, (0.0, 0.0), &voices), &mut bed.inputs)?;
            let k = bed.own.unwrap_or(0);
            bed.chains.push(line(k, "ownk"));
        }
        let mut heard = vec![];
        for (n, p) in mix.pieces().enumerate() {
            let have = self.piece_length(p)?;
            let Some(at) = place(p, have, length) else { continue };
            // (from where on it is heard here, and how far into it that is)
            let begin = at.start.max(w0);
            let (skip, lasts) = (begin - at.start, at.end - begin);
            if lasts < 0.001 {
                continue;
            }
            let k = count(&bed);
            let span = at.to - at.from;
            let looped = p.repeat && at.rounds();
            let cut = if looped {
                let wav = self.loop_file(p, &at)?;
                bed.inputs.extend(["-stream_loop".to_string(), "-1".into(), "-i".into(), wav]);
                let phase = skip.rem_euclid(span);
                format!("atrim=start={}:end={}", sec(phase), sec(phase + lasts))
            } else {
                let (seek, lead) = lead_in(at.from + skip);
                bed.inputs.extend(["-ss".to_string(), sec(seek), "-t".into(), sec(lead + lasts), "-i".into(), p.file.clone()]);
                format!("atrim=start={}:end={}", sec(lead), sec(lead + lasts))
            };
            let src = if looped { 0 } else { p.stream };
            let mut chain = format!("[{k}:a:{src}]aresample=48000:first_pts=0,{fmt}");
            if p.denoise > 0.0 {
                let floor = self.speech(&p.file, p.stream)?.floor;
                chain += &self.less_noise(p.denoise, floor)?;
            }
            chain += &format!(",{cut},asetpts=PTS-STARTPTS{}", volume(p.volume));
            if p.voice {
                // (a voice is cut out of a take: no click at its ends)
                chain += &format!(",afade=t=in:st=0:d=0.01,afade=t=out:st={}:d=0.01", sec((lasts - 0.01).max(0.0)));
            }
            let fades = share(p.fade_in, p.fade_out, at.end - at.start);
            let mut dips: Vec<Dip> = vec![];
            if !p.voice && p.duck > 0.0 {
                dips = own.iter().copied().chain(voices.iter().map(|v| (v.0, v.1, None))).map(|(a, b, d)| (a, b, d.unwrap_or(p.duck))).collect();
                dips.retain(|(a, b, _)| *b + UP > begin && *a - DOWN < at.end);
            }
            let mut to = format!("p{n}");
            chain += &format!("[{to}]");
            bed.chains.push(chain);
            if fades.0 > 0.0 || fades.1 > 0.0 || !dips.is_empty() {
                let c = count(&bed);
                self.curve_input(begin, at.end, |t| gain(t, at.start, at.end, fades, &dips), &mut bed.inputs)?;
                bed.chains.push(line(c, &format!("c{n}")));
                bed.chains.push(format!("[{to}][c{n}]amultiply[q{n}]"));
                to = format!("q{n}");
            }
            if begin - w0 >= 0.000_01 {
                bed.chains.push(format!("anullsrc=channel_layout={lay}:sample_rate=48000,atrim=end={},{fmt}[z{n}]", sec(begin - w0)));
                bed.chains.push(format!("[z{n}][{to}]concat=n=2:v=0:a=1[s{n}m]"));
                to = format!("s{n}m");
            }
            heard.push(format!("[{to}]"));
        }
        let tracks = if title.clips.is_empty() { title.audio_tracks.len() } else { 1 };
        bed.labels = vec![None; tracks];
        let on: Vec<usize> = (0..tracks).filter(|k| mix.on(*k) && only.is_none_or(|o| o == *k)).collect();
        if heard.is_empty() || on.is_empty() {
            // (nothing is heard, or no track takes it: no song is read)
            return Ok(Bed { labels: bed.labels, ..Default::default() });
        }
        let join = if heard.len() == 1 {
            "anull".to_string()
        } else {
            format!("amix=inputs={}:duration=longest:dropout_transition=0:normalize=0", heard.len())
        };
        let mut chain = format!("{}{join},apad", heard.concat());
        if on.len() > 1 {
            chain += &format!(",asplit={}", on.len());
        }
        for k in &on {
            chain += &format!("[bed{k}]");
            bed.labels[*k] = Some(format!("[bed{k}]"));
        }
        bed.chains.push(chain);
        // (the curve of the own sound, once for each track that takes it)
        if let Some(k) = bed.own {
            let names: String = on.iter().map(|k| format!("[ownk{k}]")).collect();
            let i = bed.chains.iter().position(|c| c.starts_with(&format!("[{k}:a:0]"))).unwrap_or(0);
            bed.chains[i] = line(k, "ownk").replace("[ownk]", &if on.len() > 1 { format!(",asplit={}{names}", on.len()) } else { names });
        }
        Ok(bed)
    }

    /// The chains that end in `[mix<k>]`: the title's own sound `src` (a chain without its label; None: it has
    /// none) with what lies on it. `pad`: the milliseconds of silence before it.
    pub fn mixed(&mut self, title: &ETitle, probes: &Json, k: usize, src: Option<String>, pad: i64, bed: &Bed) -> Result<Vec<String>> {
        let mix = title.mix.clone().unwrap_or_default();
        let (lay, lasts) = (layout(title), title.length - title.from);
        let fmt = form(lay);
        let mut out = vec![];
        let mut own = match (src, mix.own_db) {
            (Some(src), Some(db)) => {
                // (each clip's own was done before they were joined)
                let denoise = if mix.clip_noise(0).is_some() { 0.0 } else { mix.denoise };
                let floor = if denoise > 0.0 {
                    let (mut sum, mut all) = (0.0, 0.0);
                    for (path, stream, _, _, d) in self.own_sounds(title, probes, k) {
                        sum += self.speech(&path, stream)?.floor * d;
                        all += d;
                    }
                    if all > 0.0 { sum / all } else { -50.0 }
                } else {
                    0.0
                };
                let less = self.less_noise(denoise, floor)?;
                // (adelay's silence has no times: without them the start of all that is mixed is lost)
                let wait = if pad > 0 { format!(",adelay=delays={pad}:all=1,asetpts=N/SR/TB") } else { String::new() };
                format!("{src},{fmt}{less}{wait}{},apad", volume(db))
            }
            _ => format!("anullsrc=channel_layout={lay}:sample_rate=48000,{fmt}"),
        };
        let on = bed.labels.get(k).cloned().flatten();
        if on.is_some() && bed.own.is_some() {
            out.push(format!("{own}[o{k}]"));
            own = format!("[o{k}][ownk{k}]amultiply,apad");
        }
        let end = format!("atrim=end={},asetpts=PTS-STARTPTS[mix{k}]", sec(lasts));
        match on {
            Some(b) => {
                out.push(format!("{own}[w{k}]"));
                out.push(format!("[w{k}]{b}amix=inputs=2:duration=first:dropout_transition=0:normalize=0,{end}"));
            }
            None => out.push(format!("{own},{end}")),
        }
        Ok(out)
    }
}

/// How many seconds earlier each clip of a title is read for its own sound, which comes that much later (before 2.1
/// the joined sound was moved as a whole: silent at the start of a trimmed title, and at each join a clip's sound ran
/// into the next; DECISIONS §558)
pub fn clip_shift(title: &ETitle) -> f64 {
    if title.clips.is_empty() || crate::contract::as_1_6() {
        0.0
    } else {
        title.audio_delay.f() / 1000.0
    }
}

/// A title of clips from title.from on: its clips cut to that, their fades, the chain that begins its own sound and
/// the milliseconds of silence before it (a title without a mix, from its start: as it is)
pub fn clips_from(title: &ETitle) -> (ETitle, Vec<(f64, f64)>, String, i64) {
    let mut fades = encode::clip_fades(title);
    let whole = "anull".to_string();
    if title.mix.is_none() {
        return (title.clone(), fades, whole, 0);
    }
    let (read, pad) = own_start(title.from, title.audio_delay.f());
    if title.from <= 0.0 {
        return (title.clone(), fades, if read > 0.0 { from_there(read) } else { whole }, pad);
    }
    let (mut out, mut left) = (title.clone(), read);
    while !out.clips.is_empty() {
        let last = out.clips.len() == 1;
        let c = &mut out.clips[0];
        let d = c.duration.unwrap_or(0.0);
        if left < d - 0.02 || last {
            let cut = left.min(d - 0.02).max(0.0);
            c.duration = Some(d - cut);
            c.start += if c.still() { 0.0 } else { cut };
            if cut > 0.0 {
                fades[0].0 = 0.0;
                fades[0].1 = fades[0].1.min(d - cut);
            }
            break;
        }
        left -= d;
        if let Some(m) = out.mix.as_mut().filter(|m| !m.clips.is_empty()) {
            m.clips.remove(0);
        }
        out.clips.remove(0);
        fades.remove(0);
    }
    (out, fades, whole, pad)
}

/// Where to begin to read a file that is wanted from `from` on, and how much of what is read then is thrown away: a
/// coded sound's first piece after a jump is not right without the ones before it
fn lead_in(from: f64) -> (f64, f64) {
    let lead = from.min(0.5);
    (from - lead, lead)
}

fn from_there(read: f64) -> String {
    format!("atrim=start={},asetpts=PTS-STARTPTS", sec(read))
}

/// Places of a file from `from` on for `length` seconds, at `at` on the title
fn moved(places: &[(f64, f64)], from: f64, at: f64, length: f64) -> Vec<(f64, f64)> {
    let inside = places.iter().filter(|(a, b)| *b > from && *a < from + length);
    inside.map(|(a, b)| (at + (a.max(from) - from), at + (b.min(from + length) - from))).collect()
}

/// A time of the project: a number (one before 0 in a trimmed title) or its text
pub fn time_of(v: &Json) -> Result<f64> {
    match v {
        Json::Int(_) | Json::Float(_) | Json::Big(_) => Ok(v.f()),
        Json::Str(_) => crate::project::parse_time(v),
        other => raise("ValueError", format!("not a time: {}", other.repr())),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn piece(start: f64, end: Option<f64>, from: f64, to: Option<f64>, repeat: bool) -> Piece {
        let mut p = Piece::read(&Json::Obj(vec![]), false);
        (p.start, p.end, p.from, p.to, p.repeat) = (start, end, from, to, repeat);
        p
    }

    #[test]
    fn where_a_piece_is() {
        let at = |p: Piece| place(&p, 60.0, 100.0).map(|x| (x.start, x.end));
        assert_eq!(at(piece(10.0, None, 0.0, None, false)), Some((10.0, 70.0)));
        assert_eq!(at(piece(10.0, None, 0.0, None, true)), Some((10.0, 100.0)));
        assert_eq!(at(piece(10.0, Some(90.0), 5.0, Some(25.0), false)), Some((10.0, 30.0)));
        assert_eq!(at(piece(10.0, Some(90.0), 5.0, Some(25.0), true)), Some((10.0, 90.0)));
        assert_eq!(at(piece(70.0, None, 0.0, None, false)), Some((70.0, 100.0)));
        assert_eq!(at(piece(-20.0, None, 0.0, None, false)), Some((-20.0, 40.0)));
        assert_eq!(at(piece(100.0, None, 0.0, None, false)), None);
        assert_eq!(at(piece(-70.0, None, 0.0, None, false)), None);
        assert_eq!(at(piece(0.0, None, 60.0, None, false)), None);
    }

    #[test]
    fn the_gain() {
        let dips = [(10.0, 12.0, 12.0), (20.0, 21.0, 6.0)];
        let g = |t: f64| 20.0 * gain(t, 0.0, 30.0, (2.0, 4.0), &dips).log10();
        assert!((g(1.0) + 6.0206).abs() < 0.001);
        assert!(g(5.0).abs() < 1e-9 && (g(10.0) + 12.0).abs() < 1e-9 && (g(9.875) + 6.0).abs() < 1e-9);
        assert!((g(12.4) + 6.0).abs() < 1e-9 && g(12.81).abs() < 1e-9 && (g(20.5) + 6.0).abs() < 1e-9);
        assert!((g(28.0) + 6.0206).abs() < 0.001 && gain(30.0, 0.0, 30.0, (2.0, 4.0), &dips) == 0.0);
    }

    /// The page's gainLine gives the same (tests/test_2_sound_page.py, test_the_line_is_the_engine_s)
    #[test]
    fn the_page_draws_this() {
        let g = |t: f64| gain(t, 0.0, 10.0, (1.0, 2.0), &[(2.0, 4.0, 12.0)]);
        let low = 10f64.powf(-0.6);
        for (t, want) in [(0.0, 0.0), (0.4, 0.4), (1.75, 1.0), (1.9, 10f64.powf(-0.36)), (2.0, low), (3.0, low), (4.4, 10f64.powf(-0.3)), (4.9, 1.0), (9.5, 0.25), (10.0, 0.0)] {
            assert!((g(t) - want).abs() < 1e-9, "{t}: {} {want}", g(t));
        }
    }

    #[test]
    fn fades_share_a_short_title() {
        let f = Fade { fin: 6.0, fout: 2.0, picture: true, sound: true };
        assert_eq!(f.fitted(4.0), (3.0, 1.0));
        assert_eq!(f.fitted(10.0), (6.0, 2.0));
    }

    #[test]
    fn syllables_are_speech_and_a_tone_is_not() {
        // 60 s of noise at -60 dB; at 20 s five seconds that go up and down four times a second, at 40 s a tone
        let l: Vec<f32> = (0..3000)
            .map(|i| match i {
                1000..=1250 if i % 12 < 7 => -20.0,
                1000..=1250 => -45.0,
                2000..=2250 => -20.0,
                _ => -60.0,
            })
            .collect();
        let s = speech_of(&l);
        assert_eq!(s.places.len(), 1, "{s:?}");
        assert!((s.places[0].0 - 20.0).abs() < 0.8 && (s.places[0].1 - 25.0).abs() < 0.8, "{s:?}");
        assert_eq!(s.floor, -60.0);
        assert_eq!(speech_of(&[]).places, vec![]);
    }
}
