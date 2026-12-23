//! scaffold: `oncemore init`, a ready-to-build sample project with media
//! made by ffmpeg's test sources (step 8c, DECISIONS §421).
//!
//! ffmpeg runs through `tools` (its Host); the menu font is the caller's
//! (`Fonts`, as menu.find_font finds it).

use crate::errors::{oncemore, Result};
use crate::json::{self, Json};
use crate::projecttemplates::PROJECT_FILENAME;
use crate::pyos;
use crate::pypath::{abspath, join, splitext};
use crate::tools::{self, RunOpts, Tools};

pub const SAMPLE_A_SECONDS: i64 = 24;
pub const SAMPLE_A_CHAPTERS: [&str; 3] = ["00:00:00", "00:00:08", "00:00:16"];
pub const SAMPLE_B_SECONDS: i64 = 12;

/// menu.find_font(text=...): the font's path, or the OncemoreError
pub trait Fonts {
    fn find_font(&mut self, text: &str) -> Result<String>;
}

/// sample_project(standard, aspect)
pub fn sample_project(standard: &Json, aspect: &Json) -> Json {
    let text = r##"{"version": 1, "disc": {"label": "SAMPLE_DISC", "standard": @S, "aspect": @A, "target": "DVD5",
 "first_play": "menu:main", "font": null},
 "titles": [
  {"id": "t1", "name": "Sample Title A", "source": "media/sample_a.mp4",
   "chapters": ["00:00:00", "00:00:08", "00:00:16"], "audio": {"codec": "ac3", "bitrate": "192k"},
   "end_action": "menu:main", "auto_chapter_menu": {"id": "chapters", "back": "menu:main"}},
  {"id": "t2", "name": "Sample Title B", "source": "media/sample_b.mp4", "chapters": [0],
   "audio": {"codec": "ac3", "bitrate": "192k"}, "end_action": "menu:main"}],
 "menus": [{"id": "main", "background": "media/menu_bg.png", "audio": null,
   "texts": [{"text": "SAMPLE DISC", "x": 120, "y": 90, "size": 56}],
   "buttons": [
    {"id": "play", "label": "PLAY ALL", "x": 120, "y": 220, "action": "playall"},
    {"id": "ch", "label": "CHAPTERS", "x": 120, "y": 280, "action": "menu:chapters"},
    {"id": "b", "label": "SAMPLE TITLE B", "x": 120, "y": 340, "action": "title:t2"}],
   "highlight_color": "#FFD400", "select_color": "#FF5A00"}]}"##;
    let text = text.replace("@S", &json::dumps(standard)).replace("@A", &json::dumps(aspect));
    json::parse(&text).expect("the sample project")
}

/// _ff(args, cwd, what): ffmpeg run with the module's options
pub fn ff(t: &mut Tools, args: Vec<String>, cwd: &str, what: &str, timeout: Option<i64>) -> Result<()> {
    let ffmpeg = match t.find("ffmpeg") {
        Some(p) => p,
        None => return crate::errors::raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType"),
    };
    let mut cmd: Vec<String> =
        [ffmpeg.as_str(), "-hide_banner", "-nostdin", "-y", "-v", "error"].iter().map(|s| s.to_string()).collect();
    cmd.extend(args);
    tools::run(
        t,
        &cmd,
        RunOpts {
            cwd: Some(cwd.to_string()),
            what: Some(what.to_string()),
            timeout: timeout.map(Json::Int),
            ..Default::default()
        },
    )?;
    Ok(())
}

/// The font linked (or copied) into the work folder as font<ext>
pub fn link_font(src: &str, tmp: &str) -> Result<String> {
    let (_, ext) = splitext(src);
    let font = format!("font{}", if ext.is_empty() { ".ttf" } else { &ext });
    if pyos::symlink(src, &join(tmp, &font)).is_err() {
        pyos::copy(src, &join(tmp, &font), false)?;
    }
    Ok(font)
}

pub fn s<S: AsRef<str>>(v: &[S]) -> Vec<String> {
    v.iter().map(|x| x.as_ref().to_string()).collect()
}

/// init(target, standard, aspect, force, reporter): {"project", "media"}
pub fn init(
    t: &mut Tools,
    fonts: &mut dyn Fonts,
    target: &str,
    standard: &Json,
    aspect: &Json,
    force: bool,
    mut reporter: Option<&mut dyn FnMut(&str, &str)>,
) -> Result<Json> {
    t.require(&["ffmpeg"], false, false, "auto")?;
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
    let fps = if standard.as_str() == Some("NTSC") { "30000/1001" } else { "25" };
    let tmp = t.host.mkdtemp("oncemore-init-")?;
    let r = (|| -> Result<()> {
        let mut text = t.has_drawtext(None);
        let mut font = String::new();
        if text {
            match fonts.find_font("Sample Title AB - Demo Chapter 0123456789 (4:3 source)") {
                Ok(src) => font = link_font(&src, &tmp)?,
                Err(e) if crate::batch::is_oncemore(&e.kind) => text = false,
                Err(e) => return Err(e),
            }
        }
        let overlay = |lines: &[(String, i64, i64)], size: i64| -> Result<String> {
            if !text {
                return Ok(String::new());
            }
            let mut parts = vec![];
            for (i, (msg, start, end)) in lines.iter().enumerate() {
                let fname = format!("t{}_{i}.txt", pyos::listdir(&tmp)?.len());
                pyos::write(&join(&tmp, &fname), msg.as_bytes())?;
                parts.push(format!(
                    "drawtext=fontfile={font}:textfile={fname}:expansion=none:fontsize={size}:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=12:x=(w-text_w)/2:y=h-text_h-60:enable='between(t,{start},{end})'"
                ));
            }
            Ok(format!(",{}", parts.join(",")))
        };
        if let Some(r) = reporter.as_deref_mut() {
            r("init", "Generating sample media (ffmpeg test sources)");
        }
        let chap = [0, 8, 16, SAMPLE_A_SECONDS];
        let a_lines: Vec<(String, i64, i64)> =
            (0..3).map(|i| (format!("Sample Title A - Demo Chapter {}", i + 1), chap[i], chap[i + 1])).collect();
        let vf = format!("format=yuv420p{}", overlay(&a_lines, 48)?);
        ff(
            t,
            s(&[
                "-f",
                "lavfi",
                "-i",
                &format!("testsrc2=size=1280x720:rate={fps}:duration={SAMPLE_A_SECONDS}"),
                "-f",
                "lavfi",
                "-i",
                &format!("sine=frequency=440:sample_rate=48000:duration={SAMPLE_A_SECONDS}"),
                "-vf",
                &vf,
                "-c:v",
                "mpeg4",
                "-q:v",
                "3",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-shortest",
                &join(&media, "sample_a.mp4"),
            ]),
            &tmp,
            "ffmpeg (sample_a)",
            None,
        )?;
        let b_lines = vec![("Sample Title B (4:3 source)".to_string(), 0, SAMPLE_B_SECONDS)];
        let vf = format!("format=yuv420p{}", overlay(&b_lines, 36)?);
        ff(
            t,
            s(&[
                "-f",
                "lavfi",
                "-i",
                &format!("testsrc2=size=640x480:rate=25:duration={SAMPLE_B_SECONDS}"),
                "-f",
                "lavfi",
                "-i",
                &format!("sine=frequency=660:sample_rate=44100:duration={SAMPLE_B_SECONDS}"),
                "-vf",
                &vf,
                "-c:v",
                "mpeg4",
                "-q:v",
                "3",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-shortest",
                &join(&media, "sample_b.mp4"),
            ]),
            &tmp,
            "ffmpeg (sample_b)",
            None,
        )?;
        let (w, h) = if aspect.as_str() == Some("16:9") { (1920, 1080) } else { (1440, 1080) };
        let bar = (h as f64 * 0.82) as i64;
        ff(
            t,
            s(&[
                "-f",
                "lavfi",
                "-i",
                &format!("color=c=black:s={w}x{h}:d=1"),
                "-vf",
                &format!(
                    "format=rgb24,geq=r='18+40*X/W':g='24+50*Y/H':b='60+110*(X+Y)/(W+H)',drawbox=x=0:y={bar}:w={w}:h=6:color=0xFFD400@0.8:t=fill"
                ),
                "-frames:v",
                "1",
                "-update",
                "1",
                &join(&media, "menu_bg.png"),
            ]),
            &tmp,
            "ffmpeg (menu background)",
            None,
        )?;
        Ok(())
    })();
    pyos::rmtree(&tmp);
    r?;
    crate::writes::replace(&project_path, &sample_project(standard, aspect))?;
    let mut list: Vec<Json> = pyos::listdir(&media)?.iter().map(|n| Json::Str(join(&media, n))).collect();
    list.sort_by(|a, b| a.as_str().cmp(&b.as_str()));
    Ok(Json::Obj(vec![("project".into(), Json::Str(project_path)), ("media".into(), Json::Arr(list))]))
}
