//! testdisc: `oncemore testdisc`, a disc for trying oncemore's output on a
//! real player, with its checklist (step 8c, DECISIONS §421). ffmpeg runs
//! through `tools`; the menu font is the caller's.

use crate::errors::{oncemore, Result};
use crate::json::Json;
use crate::projecttemplates::PROJECT_FILENAME;
use crate::pyos;
use crate::pypath::{abspath, join};
use crate::scaffold::{ff, link_font, s, Fonts};
use crate::tools::Tools;

pub const MOVIE_SECONDS: i64 = 40;
pub const MOVIE_CHAPTERS: [i64; 4] = [0, 10, 20, 30];
pub const NARROW_SECONDS: i64 = 15;
pub const SURROUND_SECONDS: i64 = 18;
pub const BUTTONS_SECONDS: i64 = 30;
pub const BUTTONS_SHOWN: (i64, i64) = (5, 25);
pub const MOTION_SECONDS: i64 = 8;
pub const MOTION_LOOP: i64 = 3;
pub const OVER_SECONDS: i64 = 12;
pub const SPEAKERS: [&str; 6] =
    ["Front left", "Front right", "Centre", "LFE (a low tone)", "Surround left", "Surround right"];
pub const REPORT_URL: &str = "https://github.com/kajisho5/oncemore/issues/new?template=player-test.md";

fn o(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn st(x: &str) -> Json {
    Json::str(x)
}

fn n(x: i64) -> Json {
    Json::Int(x)
}

/// title_buttons(standard): the buttons over the "Buttons over a title" title
pub fn title_buttons(standard: &str) -> Json {
    let h = if standard == "NTSC" { 480 } else { 576 };
    let y = h - 150;
    let b = |id: &str, x: i64, action: &str| {
        o(vec![
            ("id", st(id)),
            ("start", n(BUTTONS_SHOWN.0)),
            ("end", n(BUTTONS_SHOWN.1)),
            ("x", n(x)),
            ("y", n(y)),
            ("width", n(280)),
            ("height", n(70)),
            ("action", st(action)),
        ])
    };
    Json::Arr(vec![b("jump", 60, "chapter:movie:3"), b("back", 380, "menu:main")])
}

/// The title with a look of its own, a text and a logo (2.0, §492): its
/// recording has a black frame all round, which is cut off
fn over_title() -> Json {
    let d = |v: f64| Json::Float(v);
    let mut thin = vec![("text", st("Small thin letters: ilI1 .,:; WMwm"))];
    thin.extend([("x", n(80)), ("y", n(60)), ("size", n(18))]);
    let mut logo = vec![("file", st("media/logo.png")), ("x", n(540)), ("y", n(60)), ("w", n(100))];
    logo.extend([("start", n(2)), ("end", n(10)), ("fade_in", n(2)), ("fade_out", n(2))]);
    o(vec![
        ("id", st("over")),
        ("name", st("Picture cut, text and logo")),
        ("source", st("media/over.mkv")),
        ("adjust", o(vec![("crop", o(vec![("x", d(0.125)), ("y", d(0.125)), ("w", d(0.75)), ("h", d(0.75))]))])),
        ("overlays", Json::Arr(vec![o(thin), o(logo)])),
        ("audio", audio("ac3", "192k")),
        ("end_action", st("menu:main")),
    ])
}

fn audio(codec: &str, bitrate: &str) -> Json {
    o(vec![("codec", st(codec)), ("bitrate", st(bitrate))])
}

/// test_project(fmt, standard, aspect, second_language)
pub fn test_project(fmt: &str, standard: &str, aspect: &str, second: &str, version: &str) -> Json {
    let dvd = fmt == "dvd";
    let mut titles = vec![
        o(vec![
            ("id", st("movie")),
            ("name", st("Movie")),
            ("source", st("media/movie.mkv")),
            ("chapters", Json::Arr(MOVIE_CHAPTERS.iter().map(|c| n(*c)).collect())),
            ("audio", audio("ac3", "192k")),
            (
                "audio_tracks",
                Json::Arr(vec![
                    o(vec![("source", st("media/movie.mkv")), ("lang", st("en"))]),
                    o(vec![("source", st("media/track2.wav")), ("lang", st(second))]),
                ]),
            ),
            (
                "subtitles",
                Json::Arr(vec![
                    o(vec![("file", st("media/subs-1.srt")), ("lang", st("en"))]),
                    o(vec![("file", st("media/subs-2.srt")), ("lang", st(second))]),
                ]),
            ),
            ("end_action", st("menu:main")),
            ("remote_menu", st("setup")),
            ("auto_chapter_menu", o(vec![("id", st("chapters")), ("back", st("menu:main"))])),
        ]),
        o(vec![
            ("id", st("narrow")),
            ("name", st("4:3 title")),
            ("source", st("media/narrow.mkv")),
            ("aspect", st("4:3")),
            ("audio", audio("ac3", "192k")),
            ("end_action", st("menu:main")),
        ]),
        o(vec![
            ("id", st("surround")),
            ("name", st("5.1 sound")),
            ("source", st("media/surround.mkv")),
            ("audio", o(vec![("codec", st("ac3")), ("channels", n(6)), ("bitrate", st("448k"))])),
            ("end_action", st("menu:main")),
        ]),
    ];
    let mut buttons = vec![
        ("movie", "PLAY MOVIE", "title:movie"),
        ("chapters", "CHAPTERS", "menu:chapters"),
        ("setup", "AUDIO & SUBTITLES", "menu:setup"),
        ("all", "PLAY ALL", "playall"),
        ("narrow", "4:3 TITLE", "title:narrow"),
        ("surround", "5.1 SOUND", "title:surround"),
        ("motion", "MOTION MENU", "menu:motion"),
    ];
    if dvd {
        titles.push(o(vec![
            ("id", st("buttons")),
            ("name", st("Buttons over a title")),
            ("source", st("media/buttons.mkv")),
            ("audio", audio("ac3", "192k")),
            ("buttons", title_buttons(standard)),
            ("end_action", st("menu:main")),
        ]));
        buttons.push(("buttons", "BUTTONS ON VIDEO", "title:buttons"));
    }
    if !crate::contract::as_1_6() {
        titles.push(over_title());
        buttons.push(("over", "TEXT ON VIDEO", "title:over"));
    }
    let wide = aspect == "16:9";
    let (bsize, hsize, col2) = (if wide { 28 } else { 20 }, if wide { 40 } else { 30 }, 360);
    let grid = |list: &[(&str, &str, &str)], top: i64| -> Json {
        let rows = if list.len() > 8 { 5 } else { 4 };
        Json::Arr(
            list.iter()
                .enumerate()
                .map(|(i, (bid, label, action))| {
                    let i = i as i64;
                    o(vec![
                        ("id", st(bid)),
                        ("label", st(label)),
                        ("x", n(80 + (col2 - 80) * (i / rows))),
                        ("y", n(top + 60 * (i % rows))),
                        ("size", n(bsize)),
                        ("action", st(action)),
                    ])
                })
                .collect(),
        )
    };
    let colors = |mut v: Vec<(&'static str, Json)>| {
        v.push(("highlight_color", st("#FFD400")));
        v.push(("select_color", st("#FF5A00")));
        o(v)
    };
    let main = colors(vec![
        ("id", st("main")),
        ("background", st("media/menu_bg.png")),
        (
            "texts",
            Json::Arr(vec![
                o(vec![("text", st("ONCEMORE PLAYER TEST")), ("x", n(80)), ("y", n(50)), ("size", n(hsize))]),
                o(vec![
                    (
                        "text",
                        Json::Str(format!(
                            "{} - {standard} {aspect} - oncemore {version}",
                            if dvd { "DVD" } else { "BLU-RAY" }
                        )),
                    ),
                    ("x", n(80)),
                    ("y", n(100)),
                    ("size", n(if wide { 22 } else { 18 })),
                ]),
            ]),
        ),
        ("buttons", grid(&buttons, 160)),
    ]);
    let setup = colors(vec![
        ("id", st("setup")),
        ("background", st("media/menu_bg.png")),
        ("texts", Json::Arr(vec![o(vec![("text", st("AUDIO & SUBTITLES")), ("x", n(80)), ("y", n(50)), ("size", n(hsize))])])),
        (
            "buttons",
            grid(
                &[
                    ("a1", "AUDIO 1 (STEADY)", "audio:1"),
                    ("a2", "AUDIO 2 (BEEPS)", "audio:2"),
                    ("s1", "SUBTITLES 1", "subtitle:1"),
                    ("s2", "SUBTITLES 2", "subtitle:2"),
                    ("soff", "SUBTITLES OFF", "subtitle:off"),
                    ("play", "PLAY MOVIE", "title:movie"),
                    ("back", "BACK", "menu:main"),
                ],
                140,
            ),
        ),
    ]);
    let motion = colors(vec![
        ("id", st("motion")),
        ("background_video", st("media/motion.mkv")),
        ("fade_in", n(1)),
        ("loop_point", n(MOTION_LOOP)),
        ("buttons_at_loop", Json::Bool(true)),
        (
            "buttons",
            Json::Arr(vec![
                o(vec![
                    ("id", st("play")),
                    ("label", st("PLAY MOVIE")),
                    ("x", n(80)),
                    ("y", n(300)),
                    ("size", n(28)),
                    ("action", st("title:movie")),
                ]),
                o(vec![
                    ("id", st("back")),
                    ("label", st("BACK")),
                    ("x", n(400)),
                    ("y", n(300)),
                    ("size", n(28)),
                    ("action", st("menu:main")),
                ]),
            ]),
        ),
    ]);
    let mut disc = vec![
        ("label", st("PLAYER_TEST")),
        ("standard", st(standard)),
        ("aspect", st(aspect)),
        ("target", st("DVD5")),
        ("first_play", st("menu:main")),
        ("title_key", st("menu:main")),
    ];
    if !dvd {
        disc.push(("format", st(if fmt == "uhd" { fmt } else { "bluray" })));
        if fmt == "uhd" {
            // (one title of each kind of colour: how the TV changes over is to be seen)
            if let Some(Json::Obj(t)) = titles.get_mut(1) {
                t.push(("dynamic_range".into(), st("hdr10")));
            }
        }
    }
    o(vec![
        ("version", n(1)),
        ("disc", o(disc)),
        ("titles", Json::Arr(titles)),
        ("menus", Json::Arr(vec![main, setup, motion])),
    ])
}

/// checklist(fmt, standard): TEST-CHECKLIST.md
pub fn checklist(fmt: &str, standard: &str) -> String {
    let dvd = fmt == "dvd";
    let kind = match fmt {
        "dvd" => "DVD",
        "uhd" => "4K Blu-ray",
        _ => "Blu-ray",
    };
    let ml = MOTION_LOOP;
    let over = !crate::contract::as_1_6();
    let buttons = 7 + dvd as usize + over as usize;
    let mut en: Vec<(String, String)> = vec![
        ("The disc starts".into(), format!("The main menu opens by itself, {} buttons, the first highlighted.", ["seven", "eight", "nine"][buttons - 7])),
        ("Arrows and OK".into(), "The highlight moves with the arrows, in the order you expect; OK on PLAY MOVIE plays the movie.".into()),
        ("Chapters".into(), "The movie shows \"Chapter N of 4\" and its time. Next / Previous jump to chapters 1-4 at 0:00, 0:10, 0:20, 0:30.".into()),
        ("End of the movie".into(), "At the end the main menu comes back, PLAY MOVIE highlighted.".into()),
        ("Chapter menu".into(), "CHAPTERS shows four pictures; each plays its chapter; BACK returns.".into()),
        ("Sound tracks".into(), "AUDIO & SUBTITLES: AUDIO 1 is a steady tone, AUDIO 2 short beeps (choose one, then PLAY MOVIE). The player's own Audio key switches them too.".into()),
        ("Subtitles".into(), "SUBTITLES 1 shows \"Subtitle track 1\" lines, SUBTITLES 2 the second language, OFF none. The player's Subtitle key switches them too.".into()),
        ("Menu key".into(), format!("During the movie the Menu key opens AUDIO & SUBTITLES{} The Title / Top Menu key opens the main menu.", if !dvd { " over the picture (a pop-up), the movie going on." } else { "." })),
        ("4:3 title".into(), "4:3 TITLE: black bars at the sides on a 16:9 TV, nothing stretched.".into()),
        ("5.1 sound".into(), "5.1 SOUND: the screen names one speaker each second (front left, front right, centre, LFE, surround left, surround right); only that speaker sounds.".into()),
        ("Motion menu".into(), format!("MOTION MENU fades in, plays once to {ml} s, then repeats from there; its two buttons appear at {ml} s.")),
        ("Play all".into(), "PLAY ALL plays the titles one after the other, then the main menu.".into()),
    ];
    if dvd {
        en.push(("Buttons over a title".into(), "BUTTONS ON VIDEO: from 0:05 to 0:25 two boxes are buttons; arrows highlight them, OK on the left one jumps to chapter 3 of the movie, on the right one to the main menu.".into()));
    }
    if fmt == "uhd" {
        en.push(("4K".into(), "While the movie plays, the TV's own information (or the player's) says 3840x2160 (2160p).".into()));
        en.push(("HDR10".into(), "4:3 TITLE is HDR10: the TV says HDR when it begins, after a dark moment perhaps, and its white is not brighter than the menu's.".into()));
    }
    if over {
        en.push(("Picture cut, text and logo".into(), "TEXT ON VIDEO: the picture fills a 16:9 screen, no black frame round it. The small letters at the top left are whole, legible and do not flicker. The round logo at the top right comes from 0:02 to 0:04 and goes from 0:08 to 0:10, evenly, with no box round it.".into()));
    }
    let mut ja: Vec<(String, String)> = vec![
        ("ディスクの開始".into(), format!("メインメニューが自動で開き、ボタンが {} 個あって先頭が選ばれている。", buttons)),
        ("矢印と決定".into(), "矢印キーで選択が思った順に動く。PLAY MOVIE で決定すると本編が始まる。".into()),
        ("チャプター".into(), "本編に「Chapter N of 4」と時刻が出る。次／前のチャプターで 0:00・0:10・0:20・0:30 の 1〜4 章へ移る。".into()),
        ("本編の終わり".into(), "終わるとメインメニューに戻り、PLAY MOVIE が選ばれている。".into()),
        ("チャプターメニュー".into(), "CHAPTERS に 4 つの画像があり、それぞれその章から再生される。BACK で戻る。".into()),
        ("音声トラック".into(), "AUDIO & SUBTITLES で、AUDIO 1 は一定の音、AUDIO 2 は短いビープ音（選んでから PLAY MOVIE）。プレーヤーの音声切替キーでも切り替わる。".into()),
        ("字幕".into(), "SUBTITLES 1 で「Subtitle track 1」、SUBTITLES 2 で 2 つ目の言語、OFF で字幕なし。プレーヤーの字幕切替キーでも切り替わる。".into()),
        ("メニューキー".into(), format!("本編の再生中にメニューキーで AUDIO & SUBTITLES が開く{}タイトル／トップメニューキーでメインメニューが開く。", if !dvd { "（映像の上にポップアップで出て、本編は続く）。" } else { "。" })),
        ("4:3 のタイトル".into(), "4:3 TITLE は 16:9 のテレビで左右に黒い帯が出て、引き伸ばされない。".into()),
        ("5.1ch".into(), "5.1 SOUND で画面に 1 秒ごとにスピーカー名（左前・右前・センター・LFE・左後ろ・右後ろ）が出て、そのスピーカーだけが鳴る。".into()),
        ("モーションメニュー".into(), format!("MOTION MENU は黒からフェードインし、{ml} 秒までを一度だけ流したあと、そこから繰り返す。2 つのボタンは {ml} 秒で現れる。")),
        ("全タイトル連続再生".into(), "PLAY ALL でタイトルが順に再生され、最後にメインメニューに戻る。".into()),
    ];
    if dvd {
        ja.push(("タイトル上のボタン".into(), "BUTTONS ON VIDEO で 0:05〜0:25 の間、2 つの枠がボタンになる。矢印で選べ、左で本編の 3 章へ、右でメインメニューへ移る。".into()));
    }
    if fmt == "uhd" {
        ja.push(("4K".into(), "本編の再生中に、テレビ（またはプレーヤー）の情報表示が 3840×2160（2160p）になっている。".into()));
        ja.push(("HDR10".into(), "4:3 TITLE は HDR10。始まるときにテレビが HDR と表示し（一瞬暗くなることがあります）、白がメニューの白より明るくなりすぎない。".into()));
    }
    if over {
        ja.push(("切り抜いた映像、文字とロゴ".into(), "TEXT ON VIDEO で、16:9 の画面いっぱいに映像が出て、まわりに黒い枠がない。左上の小さな文字が欠けずに読め、ちらつかない。右上の丸いロゴは 0:02〜0:04 になめらかに現れ、0:08〜0:10 に消える。ロゴのまわりに四角い枠が見えない。".into()));
    }
    let mut out: Vec<String> = vec![
        format!("# oncemore player test ({kind}, {standard})"),
        String::new(),
        "Burn the image (or the folder) to a disc, play it on a set-top player and tick what works. Then report the player's make and model and the results:".into(),
        String::new(),
        REPORT_URL.into(),
        String::new(),
        "| # | Check | What should happen | OK? |".into(),
        "|---|---|---|---|".into(),
    ];
    out.extend(en.iter().enumerate().map(|(i, (a, b))| format!("| {} | {a} | {b} | |", i + 1)));
    out.extend([
        String::new(),
        format!("# oncemore 実機テスト（{kind}、{standard}）"),
        String::new(),
        "イメージ（またはフォルダー）をディスクに焼いて家庭用プレーヤーで再生し、動いたものに印を付けてください。結果はプレーヤーのメーカー・機種名と一緒に、こちらから報告してください：".into(),
        String::new(),
        REPORT_URL.into(),
        String::new(),
        "| # | 確認すること | 期待する動き | OK? |".into(),
        "|---|---|---|---|".into(),
    ]);
    out.extend(ja.iter().enumerate().map(|(i, (a, b))| format!("| {} | {a} | {b} | |", i + 1)));
    out.join("\n") + "\n"
}

/// init(target, fmt, standard, aspect, force, reporter): {project, checklist, media}
#[allow(clippy::too_many_arguments)]
pub fn init(
    t: &mut Tools,
    fonts: &mut dyn Fonts,
    target: &str,
    fmt: &str,
    standard: &str,
    aspect: &str,
    force: bool,
    version: &str,
    mut reporter: Option<&mut dyn FnMut(&str, &str)>,
) -> Result<Json> {
    if fmt != "dvd" && fmt != "bluray" && (fmt != "uhd" || crate::contract::as_1_6()) {
        return oncemore(
            "OncemoreError",
            format!("format must be dvd or bluray, not {}", crate::py::repr_str(fmt)),
            vec![],
        );
    }
    t.require(&["ffmpeg"], true, false, "auto")?;
    let target = abspath(target);
    let project_path = join(&target, PROJECT_FILENAME);
    if pyos::exists(&project_path) && !force {
        return oncemore(
            "OncemoreError",
            format!("{project_path} already exists"),
            vec![("hint", Json::str("Use --force to overwrite."))],
        );
    }
    let media = join(&target, "media");
    crate::writes::folder(&media)?;
    pyos::makedirs(&media, true)?;
    let fps = if standard == "NTSC" { "30000/1001" } else { "25" };
    let mut second = "ja";
    let mut ja_line = "字幕トラック 2（日本語）";
    match fonts.find_font(ja_line) {
        Ok(_) => {}
        Err(e) if crate::batch::is_oncemore(&e.kind) => {
            second = "fr";
            ja_line = "Sous-titre piste 2 (francais)";
        }
        Err(e) => return Err(e),
    }
    let tmp = t.host.mkdtemp("oncemore-testdisc-")?;
    let r = (|| -> Result<()> {
        let src = fonts.find_font("ONCEMORE PLAYER TEST 0123456789 Chapter of: ()")?;
        let font = link_font(&src, &tmp)?;
        let mut count = 0;
        let mut say = |msg: &str, start: &str, end: &str, size: i64, y: &str| -> Result<String> {
            count += 1;
            let fname = format!("t{count}.txt");
            pyos::write(&join(&tmp, &fname), msg.as_bytes())?;
            Ok(format!(
                "drawtext=fontfile={font}:textfile={fname}:expansion=none:fontsize={size}:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=12:x=(w-text_w)/2:y={y}:enable='between(t,{start},{end})'"
            ))
        };
        let clock = format!(
            "drawtext=fontfile={font}:text='%{{pts\\:hms}}':fontsize=36:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=8:x=40:y=40"
        );
        let video = |t: &mut Tools, name: &str, seconds: i64, size: &str, filters: Vec<String>, audio: Vec<String>, extra: Vec<String>| -> Result<()> {
            let mut args = s(&["-f", "lavfi", "-i", &format!("testsrc2=size={size}:rate={fps}:duration={seconds}")]);
            args.extend(audio);
            let mut vf = vec!["format=yuv420p".to_string()];
            vf.extend(filters);
            args.extend(s(&["-vf", &vf.join(","), "-c:v", "mpeg4", "-q:v", "3"]));
            args.extend(extra);
            args.extend(s(&["-shortest", &join(&media, name)]));
            ff(t, args, &tmp, &format!("ffmpeg ({name})"), Some(600))
        };
        if let Some(r) = reporter.as_deref_mut() {
            r("testdisc", "Generating the test disc's media (ffmpeg test sources)");
        }
        let chap: Vec<i64> = MOVIE_CHAPTERS.iter().copied().chain([MOVIE_SECONDS]).collect();
        let mut filters = vec![];
        for i in 0..4 {
            filters.push(say(
                &format!("Movie - Chapter {} of 4", i + 1),
                &chap[i].to_string(),
                &chap[i + 1].to_string(),
                44,
                "h-text_h-60",
            )?);
        }
        filters.push(clock.clone());
        video(
            t,
            "movie.mkv",
            MOVIE_SECONDS,
            "1280x720",
            filters,
            s(&["-f", "lavfi", "-i", &format!("sine=frequency=440:sample_rate=48000:duration={MOVIE_SECONDS}")]),
            s(&["-c:a", "pcm_s16le"]),
        )?;
        ff(
            t,
            s(&[
                "-f",
                "lavfi",
                "-i",
                &format!("aevalsrc='0.5*sin(2*PI*880*t)*lt(mod(t\\,1)\\,0.25)':s=48000:d={MOVIE_SECONDS}"),
                "-ac",
                "2",
                &join(&media, "track2.wav"),
            ]),
            &tmp,
            "ffmpeg (track2.wav)",
            Some(600),
        )?;
        for (line, path) in [("Subtitle track 1 (English)", "subs-1.srt"), (ja_line, "subs-2.srt")] {
            let mut text = String::new();
            for k in 0..MOVIE_SECONDS / 5 {
                let (a, b) = (k * 5 + 1, k * 5 + 4);
                text.push_str(&format!("{}\n00:00:{a:02},000 --> 00:00:{b:02},000\n{line} - {}\n\n", k + 1, k + 1));
            }
            pyos::write(&join(&media, path), text.as_bytes())?;
        }
        let f = vec![say("4:3 title: bars at the sides on a 16:9 TV, nothing stretched", "0", "10000", 26, "h-text_h-60")?];
        video(
            t,
            "narrow.mkv",
            NARROW_SECONDS,
            "640x480",
            f,
            s(&["-f", "lavfi", "-i", &format!("sine=frequency=330:sample_rate=48000:duration={NARROW_SECONDS}")]),
            s(&["-c:a", "pcm_s16le", "-aspect", "4:3"]),
        )?;
        let mut exprs = vec![];
        for k in 0..6 {
            let tone = if k == 3 { 60 } else { 440 };
            exprs.push(format!("0.5*sin(2*PI*{tone}*t)*between(mod(t\\,6)\\,{k}\\,{k}+0.8)"));
        }
        let mut names = vec![];
        for r in 0..SURROUND_SECONDS / 6 {
            for (k, name) in SPEAKERS.iter().enumerate() {
                let k = k as i64;
                names.push(say(
                    &format!("Now: {name}"),
                    &(r * 6 + k).to_string(),
                    &(r * 6 + k + 1).to_string(),
                    44,
                    "h-text_h-60",
                )?);
            }
        }
        video(
            t,
            "surround.mkv",
            SURROUND_SECONDS,
            "1280x720",
            names,
            s(&[
                "-f",
                "lavfi",
                "-i",
                &format!("aevalsrc='{}':s=48000:d={SURROUND_SECONDS}:channel_layout=5.1", exprs.join("|")),
            ]),
            s(&["-c:a", "pcm_s16le"]),
        )?;
        if fmt == "dvd" {
            let h = if standard == "NTSC" { 480.0 } else { 576.0 };
            let (sx, sy) = (1280.0 / 720.0, 720.0 / h);
            let mut boxes = vec![];
            let tb = title_buttons(standard);
            for (b, label) in tb.as_arr().unwrap().iter().zip(["Chapter 3", "Main menu"]) {
                let g = |k: &str| b.get(k).map_or(0.0, |v| v.f());
                let (x, y) = ((g("x") * sx) as i64, (g("y") * sy) as i64);
                let (w, hh) = ((g("width") * sx) as i64, (g("height") * sy) as i64);
                let (s0, s1) = BUTTONS_SHOWN;
                boxes.push(format!(
                    "drawbox=x={x}:y={y}:w={w}:h={hh}:color=white@0.8:t=4:enable='between(t,{s0},{s1})'"
                ));
                boxes.push(
                    say(label, &s0.to_string(), &s1.to_string(), 36, &(y + 30).to_string())?
                        .replace("x=(w-text_w)/2", &format!("x={x}+({w}-text_w)/2")),
                );
            }
            boxes.push(say("Buttons over a title: 0:05-0:25", "0", "10000", 30, "40")?);
            boxes.push(clock.clone());
            video(
                t,
                "buttons.mkv",
                BUTTONS_SECONDS,
                "1280x720",
                boxes,
                s(&["-f", "lavfi", "-i", &format!("sine=frequency=550:sample_rate=48000:duration={BUTTONS_SECONDS}")]),
                s(&["-c:a", "pcm_s16le"]),
            )?;
        }
        if !crate::contract::as_1_6() {
            let mut f = s(&["scale=960:540", "pad=1280:720:160:90:black"]);
            f.push(say("The black frame of this recording is cut off", "0", "10000", 30, "h-text_h-130")?);
            let sound = format!("sine=frequency=392:sample_rate=48000:duration={OVER_SECONDS}");
            video(t, "over.mkv", OVER_SECONDS, "1280x720", f, s(&["-f", "lavfi", "-i", &sound]), s(&["-c:a", "pcm_s16le"]))?;
            let round = "format=rgba,geq=r=255:g='if(lt(hypot(X-120,Y-120),80),60,212)':b=0:a='255*clip(118-hypot(X-120,Y-120),0,1)'";
            let mut args = s(&["-f", "lavfi", "-i", "color=c=black:s=240x240:d=1", "-vf", round, "-frames:v", "1", "-update", "1"]);
            args.push(join(&media, "logo.png"));
            ff(t, args, &tmp, "ffmpeg (logo.png)", Some(600))?;
        }
        let f = vec![
            say(&format!("Motion menu: plays once to {MOTION_LOOP} s, then repeats from there"), "0", "10000", 30, "60")?,
            clock.clone(),
        ];
        video(
            t,
            "motion.mkv",
            MOTION_SECONDS,
            "1280x720",
            f,
            s(&["-f", "lavfi", "-i", &format!("sine=frequency=262:sample_rate=48000:duration={MOTION_SECONDS}")]),
            s(&["-c:a", "pcm_s16le"]),
        )?;
        let (w, h) = if aspect == "16:9" { (1920, 1080) } else { (1440, 1080) };
        let bar = (h as f64 * 0.86) as i64;
        ff(
            t,
            s(&[
                "-f",
                "lavfi",
                "-i",
                &format!("color=c=black:s={w}x{h}:d=1"),
                "-vf",
                &format!(
                    "format=rgb24,geq=r='20+30*X/W':g='28+40*Y/H':b='70+100*(X+Y)/(W+H)',drawbox=x=0:y={bar}:w={w}:h=6:color=0xFFD400@0.8:t=fill"
                ),
                "-frames:v",
                "1",
                "-update",
                "1",
                &join(&media, "menu_bg.png"),
            ]),
            &tmp,
            "ffmpeg (menu background)",
            Some(600),
        )?;
        Ok(())
    })();
    pyos::rmtree(&tmp);
    r?;
    crate::writes::replace(&project_path, &test_project(fmt, standard, aspect, second, version))?;
    let check = join(&target, "TEST-CHECKLIST.md");
    pyos::write(&check, checklist(fmt, standard).as_bytes())?;
    let mut list: Vec<String> = pyos::listdir(&media)?.iter().map(|n| join(&media, n)).collect();
    list.sort();
    Ok(Json::Obj(vec![
        ("project".into(), Json::Str(project_path)),
        ("checklist".into(), Json::Str(check)),
        ("media".into(), Json::Arr(list.into_iter().map(Json::Str).collect())),
    ]))
}
