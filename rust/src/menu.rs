//! oncemore.menu (step 8a, DECISIONS §419): still menus drawn by ffmpeg
//! (drawtext, overlays, the background), the buttons' areas from where
//! their labels' pixels land, the highlight and select subpictures as
//! palette PNGs, the menu's video and its preview.
//!
//! Every program is run through `tools::Host` as the Python runs it
//! (subprocess.run for the gray renders, tools.run, encode.run_ffmpeg,
//! encode.probe and encode.extract_thumbnail): what is drawn is ffmpeg's,
//! so a caller that is not the computer answers each run. The system's
//! font search (`_font_candidates`: folders, globs and fc-match) is the
//! caller's list; the font family's faces are found by `fontfaces` with
//! the caller's font list (`Fc`).

use std::collections::HashMap;
use std::sync::{Arc, Mutex};

use crate::captions::Dvdcc;
use crate::encode::{self, Caches, EDisc, ETitle, Encoder, FitOpts};
use crate::errors::{oncemore, raise, value_error, PyErr, Result};
use crate::fontfaces::{self, Fc, Font};
use crate::json::{self, Json};
use crate::lights;
use crate::lines::Edge;
use crate::model::{Animate, Button, Disc, HighlightArea, Menu, Project, Text, Title};
use crate::png4::{self, Canvas, Mask};
use crate::py;
use crate::pyos;
use crate::pypath::{basename, dirname, join, splitext};
use crate::tools::{self, Io, RunOpts, Spawn, Tools};
use crate::{navigation, typeset, unicode};

/// the longest a DVD menu plays before it repeats (§181); None on a Blu-ray
pub const MAX_MENU_SECONDS: f64 = 1800.0;
/// a DVD still menu's clip: its last picture is held (§213)
pub const STILL_SECONDS: f64 = 1.0;

// -- small things --------------------------------------------------------------

/// A number of the model as an int (the schema's integers).
fn iv(v: &Json) -> i64 {
    match v {
        Json::Int(i) => *i,
        Json::Bool(b) => *b as i64,
        other => other.f() as i64,
    }
}

fn s(v: &Json) -> String {
    v.to_str()
}

// Separate music only. Start the selected excerpt at the beginning of
// the menu and apply gain before the menu fades and padding.
pub fn music_filters(m: &Menu) -> String {
    let mut filters = String::new();
    if m.audio.as_deref().is_some_and(|p| !p.is_empty()) {
        if m.audio_start > 0.0 {
            filters.push_str(&format!(",atrim=start={},asetpts=PTS-STARTPTS", fixed(m.audio_start, 6)));
        }
        if m.audio_gain_db != 0.0 {
            filters.push_str(&format!(",volume={}dB", fixed(m.audio_gain_db, 3)));
        }
    }
    filters
}

fn fixed(x: f64, n: usize) -> String {
    py::fixed(x, n)
}

fn round(x: f64) -> i64 {
    py::round_i(x)
}

/// The message and extras of an OncemoreError (message\0\0{json}).
fn parts(e: &PyErr) -> (String, Json) {
    match e.message.split_once("\0\0") {
        Some((m, x)) => (m.to_string(), json::parse(x).unwrap_or(Json::Obj(vec![]))),
        None => (e.message.clone(), Json::Obj(vec![])),
    }
}

fn is_oncemore(kind: &str) -> bool {
    matches!(kind, "OncemoreError" | "ProjectError" | "MissingToolsError" | "ToolFailedError" | "DiscFaultsError" | "Cancelled")
}

fn is_os_error(kind: &str) -> bool {
    matches!(
        kind,
        "OSError" | "FileNotFoundError" | "PermissionError" | "IsADirectoryError" | "NotADirectoryError" | "FileExistsError"
    )
}

fn obj(items: Vec<(&str, Json)>) -> Json {
    Json::Obj(items.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

/// str.split() joined by single spaces
fn squash(text: &str) -> String {
    text.split(unicode::space).filter(|w| !w.is_empty()).collect::<Vec<_>>().join(" ")
}

fn rstrip(text: &str) -> &str {
    text.trim_end_matches(unicode::space)
}

fn is_space_only(text: &str) -> bool {
    text.chars().all(unicode::space)
}

/// _quote_chars(chars, limit=12)
pub fn quote_chars(chars: &[char], limit: usize) -> String {
    let shown: Vec<String> = chars.iter().take(limit).map(|c| c.to_string()).collect();
    let more = if chars.len() > limit { format!(" (+{} more)", chars.len() - limit) } else { String::new() };
    shown.join(" ") + &more
}

/// _short(text, n=30): repr() of the text on one line, cut with "…"
pub fn short(text: &str, n: usize) -> String {
    let t = squash(text);
    let k = t.chars().count();
    let t = if k <= n { t } else { t.chars().take(n - 1).collect::<String>() + "…" };
    py::repr_str(&t)
}

/// _emoji(c): an emoji or a part of one (§359)
pub fn emoji(c: char) -> bool {
    crate::symbols::symbol(c) || "\u{200d}\u{fe0f}\u{20e3}".contains(c)
}

/// _missing(path, text): what the font lacks; None when it cannot be read
fn missing(path: &str, text: &str) -> Result<Option<Vec<char>>> {
    match crate::fontcheck::missing(path, text) {
        Ok(v) => Ok(Some(v)),
        Err(e) if is_os_error(&e.kind) || e.kind == "FontError" || e.kind == "error" => Ok(None),
        Err(e) => Err(e),
    }
}

/// _hex(color): ffmpeg's 0xRRGGBB@alpha
pub fn hex(color: &Json) -> Result<String> {
    let c = parse_color(color)?;
    Ok(format!("0x{:02X}{:02X}{:02X}@{}", c[0], c[1], c[2], fixed(c[3] as f64 / 255.0, 3)))
}

fn parse_color(color: &Json) -> Result<[i64; 4]> {
    match color {
        Json::Str(t) => png4::parse_color(t),
        other => raise("AttributeError", format!("'{}' object has no attribute 'lstrip'", other.class())),
    }
}

fn palette(colors: &[[i64; 4]]) -> Vec<Vec<i64>> {
    colors.iter().map(|c| c.to_vec()).collect()
}

/// _ink_rows(gray, width, threshold=110)
pub fn ink_rows(gray: &[u8], width: i64) -> Vec<i64> {
    let w = width as usize;
    let rows = gray.len() / w;
    (0..rows).filter(|r| gray[r * w..(r + 1) * w].iter().any(|&b| b > 110)).map(|r| r as i64).collect()
}

fn top_row(gray: &[u8], width: i64) -> Option<i64> {
    ink_rows(gray, width).first().copied()
}

/// display_width(disc)
pub fn display_width(d: &Disc) -> i64 {
    crate::linkfx::display_width(d)
}

/// Whether something laid on the menu may be at an odd place of the picture it is drawn on: one made before had it a
/// pixel before (§579). (What is turned goes about a point found from its letters: counted as one that may.)
pub fn odd_places(d: &Disc, m: &Menu) -> bool {
    let sx = display_width(d) as f64 / d.width() as f64;
    let odd = |x: &Json, y: &Json| round(x.f() * sx) % 2 != 0 || iv(y) % 2 != 0;
    let turned = |el: El| el.turn().on();
    m.images.iter().any(|p| Turn { rotate: p.rotate, flip: p.flip.clone() }.on() || odd(&p.x, &p.y))
        || m.shapes.iter().any(|x| Turn { rotate: x.rotate, flip: x.flip.clone() }.on())
        || m.texts.iter().any(|t| turned(El::Text(t)))
        || m.buttons.iter().any(|b| turned(El::Button(b)) || some_text(&b.image) && odd(&b.x, &b.y) || b.thumb.as_ref().is_some_and(|t| odd(&t.x, &t.y)))
}

/// animated(menu): something on it comes in
pub fn animated(m: &Menu) -> bool {
    m.images.iter().any(|x| x.animate.is_some()) || m.texts.iter().any(|x| x.animate.is_some())
}

/// held_picture(menu): a short clip whose last picture is held (§213)
pub fn held_picture(m: &Menu) -> bool {
    let some = |p: &Option<String>| p.as_deref().is_some_and(|x| !x.is_empty());
    m.still && !(some(&m.background_video) || some(&m.audio) || m.fade_in != 0.0 || m.fade_out != 0.0 || animated(m))
}

/// fade_out_filters(menu, dur): (video filter + ",", "," + audio filter)
pub fn fade_out_filters(m: &Menu, dur: f64) -> (String, String) {
    let d = py::min2(m.fade_out, dur);
    let st = py::max2(0.0, dur - d);
    let (st, d) = (fixed(st, 3), fixed(d, 3));
    (format!("fade=t=out:st={st}:d={d},"), format!(",afade=t=out:st={st}:d={d}"))
}

fn text_of(v: &Json, i: usize, out: &mut String) -> Result<()> {
    match v {
        Json::Str(t) => {
            out.push_str(t);
            Ok(())
        }
        other => raise("TypeError", format!("sequence item {i}: expected str instance, {} found", other.class())),
    }
}

/// menu_text(project): all the text drawn on the menus with the disc's font
pub fn menu_text(p: &Project) -> Result<String> {
    let mut parts: Vec<&Json> = vec![];
    for m in &p.menus {
        parts.extend(m.texts.iter().filter(|t| t.style.font.is_none()).map(|t| &t.text));
        parts.extend(m.buttons.iter().filter(|b| b.image.is_none() && b.style.font.is_none()).map(|b| &b.label));
    }
    let mut out = String::new();
    for (i, v) in parts.iter().enumerate() {
        text_of(v, i, &mut out)?;
    }
    Ok(out)
}

fn some_text(v: &Option<String>) -> bool {
    v.as_deref().is_some_and(|x| !x.is_empty())
}

/// _places(project, chars, cue_text): where the menus draw these characters
pub fn places(p: &Project, chars: &[char], cue_text: &str) -> Result<Vec<String>> {
    let has = |v: &Json| match v {
        Json::Str(t) => !t.is_empty() && chars.iter().any(|c| t.contains(*c)),
        _ => false,
    };
    let mut out: Vec<String> = vec![];
    for m in &p.menus {
        let tid = if m.generated {
            m.buttons.iter().find(|b| b.action.starts_with("chapter:")).map(|b| b.action.split(':').nth(1).unwrap_or("").to_string())
        } else {
            None
        };
        let found = tid.as_ref().and_then(|id| p.titles.iter().rposition(|t| &t.id == id).map(|i| (i, &p.titles[i])));
        let name = |m: &Menu| match &m.page_of {
            Some(x) if !x.is_empty() => py::repr_str(x),
            _ => py::repr_str(&m.id),
        };
        for x in &m.texts {
            if some_text(&x.style.font) || !has(&x.text) {
                continue;
            }
            match found {
                Some((i, t)) => out.push(if has(&t.name) {
                    format!("titles[{i}].name (the heading of its chapter menu)")
                } else {
                    format!("titles[{i}].auto_chapter_menu.title")
                }),
                None => out.push(format!("menu {}: text {}", name(m), short(&s(&x.text), 30))),
            }
        }
        for b in &m.buttons {
            if some_text(&b.image) || some_text(&b.style.font) || !has(&b.label) {
                continue;
            }
            match found {
                Some((i, t)) => {
                    let rest: String = b.id.chars().skip(2).collect();
                    let n = if !rest.is_empty() && rest.chars().all(unicode::digit) { py::int_of(&rest)? } else { Json::Int(0) };
                    let k = n.f();
                    let name = if 0.0 < k && k <= t.chapter_names.len() as f64 {
                        t.chapter_names[k as usize - 1].clone()
                    } else {
                        Json::Null
                    };
                    out.push(if has(&name) {
                        format!("titles[{i}].chapters: the name of chapter {}", n.to_str())
                    } else if n.truthy() {
                        format!("titles[{i}].auto_chapter_menu.label_format")
                    } else {
                        format!("titles[{i}].auto_chapter_menu.{}_label", b.id)
                    });
                }
                None => out.push(format!("menu {}: button {} ({})", name(m), py::repr_str(&b.id), short(&s(&b.label), 30))),
            }
        }
    }
    if !cue_text.is_empty() && chars.iter().any(|c| cue_text.contains(*c)) {
        out.push("the subtitles".into());
    }
    let mut seen: Vec<String> = vec![];
    for x in out {
        if !seen.contains(&x) {
            seen.push(x);
        }
    }
    Ok(seen)
}

/// The characters a refusal of find_font names (its `chars`), kept in the
/// error's extras as the Python keeps them on the exception.
fn chars_of(e: &PyErr) -> Option<Vec<char>> {
    let (_, x) = parts(e);
    match x.get("$chars") {
        Some(Json::Str(t)) => Some(t.chars().collect()),
        _ => None,
    }
}

fn err_with_chars<T>(message: String, extra: Vec<(&str, Json)>, chars: &[char]) -> Result<T> {
    let mut extra = extra;
    extra.push(("$chars", Json::Str(chars.iter().collect())));
    oncemore("OncemoreError", message, extra)
}

/// The system's fonts in the order _font_candidates() yields them. Each is
/// looked for when it is asked for, as the Python's generator does, and kept:
/// the first font that can draw the text ends the search (DECISIONS §481).
#[derive(Clone)]
pub struct Candidates(Arc<Mutex<Found>>);

struct Found {
    known: Vec<String>,
    rest: Box<dyn Iterator<Item = String> + Send>,
}

impl Candidates {
    pub fn new(rest: impl Iterator<Item = String> + Send + 'static) -> Self {
        Candidates(Arc::new(Mutex::new(Found { known: vec![], rest: Box::new(rest) })))
    }

    fn at(&self, k: usize) -> Option<String> {
        let mut f = self.0.lock().unwrap_or_else(|e| e.into_inner());
        while f.known.len() <= k {
            let next = f.rest.next()?;
            f.known.push(next);
        }
        Some(f.known[k].clone())
    }

    pub fn each(&self) -> impl Iterator<Item = String> + '_ {
        (0..).map_while(|k| self.at(k))
    }
}

impl From<Vec<String>> for Candidates {
    fn from(v: Vec<String>) -> Self {
        Candidates::new(v.into_iter())
    }
}

/// find_font(explicit, text): the font for the menus' text. `env_font` is
/// ONCEMORE_FONT; `candidates` the system's fonts in the order
/// _font_candidates() finds them.
pub fn find_font(explicit: Option<&str>, text: &str, env_font: Option<&str>, candidates: &Candidates) -> Result<String> {
    let explicit = explicit.filter(|x| !x.is_empty()).or(env_font.filter(|x| !x.is_empty()));
    if let Some(explicit) = explicit {
        if !pyos::isfile(explicit) {
            return oncemore(
                "OncemoreError",
                format!("font not found: {explicit}"),
                vec![("code", Json::str("font_not_found")), ("params", obj(vec![("font", Json::Str(basename(explicit)))]))],
            );
        }
        if let Some(lack) = missing(explicit, text)? {
            if !lack.is_empty() {
                return err_with_chars(
                    format!("font {explicit} has no glyphs for: {}", quote_chars(&lack, 12)),
                    vec![
                        (
                            "hint",
                            Json::str(
                                "drawtext would draw them as empty boxes. Choose a font that covers these characters (disc.font or ONCEMORE_FONT).",
                            ),
                        ),
                        ("code", Json::str("font_lacks")),
                        (
                            "params",
                            obj(vec![("font", Json::Str(basename(explicit))), ("chars", Json::Str(quote_chars(&lack, 12)))]),
                        ),
                    ],
                    &lack,
                );
            }
        }
        return Ok(explicit.to_string());
    }
    let mut seen: Vec<String> = vec![];
    let mut best: Option<(Vec<char>, String)> = None;
    for path in candidates.each() {
        if seen.contains(&path) {
            continue;
        }
        seen.push(path.clone());
        let lack = missing(&path, text)?;
        if lack.as_ref().is_some_and(|l| l.is_empty()) {
            return Ok(path);
        }
        if let Some(lack) = lack {
            if best.as_ref().is_none_or(|b| lack.len() < b.0.len()) {
                best = Some((lack, path));
            }
        }
    }
    let Some((lack, path)) = best else {
        return oncemore(
            "OncemoreError",
            "no usable font found for menu text",
            vec![
                ("hint", Json::str("Set disc.font in the project, or ONCEMORE_FONT, to a .ttf/.otf/.ttc file.")),
                ("code", Json::str("no_font")),
            ],
        );
    };
    err_with_chars(
        format!("no installed font can draw: {} (closest: {path})", quote_chars(&lack, 12)),
        vec![
            (
                "hint",
                Json::str(
                    "Install a font that covers them (for Japanese: Noto Sans CJK, e.g. 'sudo apt-get install fonts-noto-cjk') or set disc.font. Emoji are not supported by drawtext.",
                ),
            ),
            ("code", Json::str("no_font_draws")),
            ("params", obj(vec![("chars", Json::Str(quote_chars(&lack, 12)))])),
        ],
        &lack,
    )
}

/// disc_font(project, text, cue_text): the disc's menu font; one that
/// cannot be found says where the characters it lacks are (§359)
pub fn disc_font(p: &Project, text: Option<&str>, cue_text: &str, env_font: Option<&str>, candidates: &Candidates) -> Result<String> {
    let text = match text {
        Some(t) => t.to_string(),
        None => menu_text(p)?,
    };
    let e = match find_font(p.disc.font.as_deref(), &(text + cue_text), env_font, candidates) {
        Ok(f) => return Ok(f),
        Err(e) => e,
    };
    let (message, extra) = parts(&e);
    let code = extra.get("code").cloned().unwrap_or(Json::Null);
    let chars = chars_of(&e).unwrap_or_default();
    if chars.is_empty() || !matches!(code.as_str(), Some("no_font_draws") | Some("font_lacks")) {
        return Err(e);
    }
    let where_ = places(p, &chars, cue_text)?.join("; ");
    let at = if where_.is_empty() { String::new() } else { format!(" in {where_}") };
    if chars.iter().all(|c| emoji(*c)) {
        return oncemore(
            "OncemoreError",
            format!("the menu font cannot draw emoji: {}{at}", quote_chars(&chars, 12)),
            vec![
                ("hint", Json::str("Take the emoji out: menu text is drawn with one font (drawtext), and no font draws emoji.")),
                ("code", Json::str("menu_emoji")),
                ("params", obj(vec![("chars", Json::Str(quote_chars(&chars, 12))), ("where", Json::Str(where_))])),
            ],
        );
    }
    let mut params = match extra.get("params") {
        Some(Json::Obj(items)) => items.clone(),
        _ => vec![],
    };
    json::set(&mut params, "where", Json::Str(where_));
    oncemore(
        "OncemoreError",
        message + &at,
        vec![("hint", extra.get("hint").cloned().unwrap_or(Json::Null)), ("code", code), ("params", Json::Obj(params))],
    )
}

/// subprocess.Popen given None for a program
fn no_program<T>() -> Result<T> {
    raise("TypeError", "expected str, bytes or os.PathLike object, not NoneType")
}

/// A text or a button: what drawing it reads (getattr's defaults for what
/// a button has not).
#[derive(Clone, Copy)]
pub enum El<'a> {
    Text(&'a Text),
    Button(&'a Button),
}

impl El<'_> {
    fn style(&self) -> &crate::model::Style {
        match self {
            El::Text(t) => &t.style,
            El::Button(b) => &b.style,
        }
    }
    fn x(&self) -> &Json {
        match self {
            El::Text(t) => &t.x,
            El::Button(b) => &b.x,
        }
    }
    fn y(&self) -> &Json {
        match self {
            El::Text(t) => &t.y,
            El::Button(b) => &b.y,
        }
    }
    fn size(&self) -> &Json {
        match self {
            El::Text(t) => &t.size,
            El::Button(b) => &b.size,
        }
    }
    fn font(&self) -> Option<&str> {
        self.style().font.as_deref().filter(|f| !f.is_empty())
    }
    fn align(&self) -> Json {
        match self {
            El::Text(t) => t.align.clone(),
            El::Button(_) => Json::Null,
        }
    }
    /// getattr(el, "align", "left")
    fn align_or_left(&self) -> String {
        match self {
            El::Text(t) => s(&t.align),
            El::Button(_) => "left".into(),
        }
    }
    fn line_spacing(&self) -> Json {
        match self {
            El::Text(t) => t.line_spacing.clone(),
            El::Button(_) => Json::Int(0),
        }
    }
    fn width(&self) -> Json {
        match self {
            El::Text(t) => t.width.clone(),
            El::Button(b) => b.width.clone(),
        }
    }
    fn height(&self) -> Json {
        match self {
            El::Text(t) => t.height.clone(),
            El::Button(_) => Json::Null,
        }
    }
    fn vertical(&self) -> bool {
        matches!(self, El::Text(t) if t.vertical)
    }
    fn underline(&self) -> bool {
        match self {
            El::Text(t) => t.underline,
            El::Button(b) => b.underline,
        }
    }
    fn strikethrough(&self) -> bool {
        match self {
            El::Text(t) => t.strikethrough,
            El::Button(b) => b.strikethrough,
        }
    }
    /// getattr(el, "text", "")
    fn own_text(&self) -> String {
        match self {
            El::Text(t) => s(&t.text),
            El::Button(_) => String::new(),
        }
    }
    fn spacing(&self) -> i64 {
        iv(&self.style().letter_spacing)
    }
    fn kerning(&self) -> bool {
        self.style().kerning
    }
    pub fn turn(&self) -> Turn {
        Turn { rotate: self.style().rotate, flip: self.style().flip.clone() }
    }
}

/// An object's rotation and flip.
#[derive(Clone)]
pub struct Turn {
    pub rotate: f64,
    pub flip: Json,
}

impl Turn {
    /// turned(el)
    pub fn on(&self) -> bool {
        self.rotate != 0.0 || self.flip.truthy()
    }
    /// _turn(el, fill)
    pub fn filters(&self, fill: &str) -> String {
        let mut f: Vec<String> = vec![];
        let flip = self.flip.as_str().unwrap_or("");
        if flip == "horizontal" || flip == "both" {
            f.push("hflip".into());
        }
        if flip == "vertical" || flip == "both" {
            f.push("vflip".into());
        }
        if self.rotate != 0.0 {
            f.push(format!("rotate=a={}:c={fill}", fixed(self.rotate.to_radians(), 6)));
        }
        f.join(",")
    }
}

/// face_of(path, el): the font file of the face a text or button asks for
pub fn face_of(path: &str, bold: bool, italic: bool, fc: &dyn Fc) -> Result<String> {
    if !(bold || italic) {
        return Ok(path.to_string());
    }
    let r = fontfaces::face(path, bold, italic, fc).and_then(|f| Ok((f, Font::open(path)?.family)));
    let (found, family) = match r {
        Ok(x) => x,
        Err(e) if is_os_error(&e.kind) || e.kind == "FontError" => {
            return oncemore("OncemoreError", format!("cannot read the font {}: {}", basename(path), e.message), vec![]);
        }
        Err(e) => return Err(e),
    };
    match found {
        Some(f) => Ok(f),
        None => {
            let style: Vec<&str> = [("bold", bold), ("italic", italic)].iter().filter(|(_, on)| *on).map(|(w, _)| *w).collect();
            let style = style.join(" ");
            oncemore(
                "OncemoreError",
                format!("the font family {} has no {style} face", py::repr_str(&family)),
                vec![(
                    "hint",
                    Json::Str(format!(
                        "Put the {style} font file of {family} next to {} (or install it), or turn {style} off.",
                        basename(path)
                    )),
                )],
            )
        }
    }
}

fn label_text(el: El) -> String {
    match el {
        El::Text(t) => s(&t.text),
        El::Button(b) => s(&b.label),
    }
}

/// check_element_fonts(project, font): texts and buttons with their own
/// font, or bold or italic, have a font that draws them
pub fn check_element_fonts(p: &Project, font: Option<&str>, fc: &dyn Fc) -> Result<()> {
    for m in &p.menus {
        let els: Vec<El> = m
            .texts
            .iter()
            .map(El::Text)
            .chain(m.buttons.iter().filter(|b| !some_text(&b.image)).map(El::Button))
            .collect();
        for el in els {
            let text = label_text(el);
            if let Some(own) = el.font() {
                if !pyos::isfile(own) {
                    return oncemore(
                        "OncemoreError",
                        format!("menu {}: font not found: {own}", py::repr_str(&m.id)),
                        vec![("code", Json::str("font_not_found")), ("params", obj(vec![("font", Json::Str(basename(own)))]))],
                    );
                }
                if let Some(lack) = missing(own, &text)? {
                    if !lack.is_empty() {
                        return lacks(&m.id, own, &lack);
                    }
                }
            }
            let path = el.font().or(font.filter(|f| !f.is_empty()));
            let st = el.style();
            if let Some(path) = path {
                if st.bold || st.italic {
                    let face = match face_of(path, st.bold, st.italic, fc) {
                        Ok(f) => f,
                        Err(e) if is_oncemore(&e.kind) => {
                            let (msg, x) = parts(&e);
                            return oncemore(
                                "OncemoreError",
                                format!("menu {}: {msg}", py::repr_str(&m.id)),
                                vec![("hint", x.get("hint").cloned().unwrap_or(Json::Null))],
                            );
                        }
                        Err(e) => return Err(e),
                    };
                    if let Some(lack) = missing(&face, &text)? {
                        if !lack.is_empty() {
                            return lacks(&m.id, &face, &lack);
                        }
                    }
                }
            }
        }
    }
    Ok(())
}

/// The texts and buttons whose bold or italic their font does not have, each as a problem of its own: the build
/// refuses the first of them (check_element_fonts), and no menu can be laid out with one (§576)
pub fn faces_missing(p: &Project, font: Option<&str>, fc: &dyn Fc) -> Vec<Json> {
    let mut out = vec![];
    for (i, m) in p.menus.iter().enumerate() {
        let texts = m.texts.iter().enumerate().map(|(j, t)| (format!("menus[{i}].texts[{j}]"), El::Text(t)));
        let buttons = m.buttons.iter().enumerate().filter(|(_, b)| !some_text(&b.image)).map(|(j, b)| (format!("menus[{i}].buttons[{j}]"), El::Button(b)));
        for (place, el) in texts.chain(buttons) {
            let st = el.style();
            let Some(path) = el.font().or(font.filter(|f| !f.is_empty())) else { continue };
            if !(st.bold || st.italic) || !pyos::isfile(path) {
                continue;
            }
            if let Err(e) = face_of(path, st.bold, st.italic, fc) {
                if is_oncemore(&e.kind) {
                    let said = format!("menu {}: {}", py::repr_str(&m.id), parts(&e).0);
                    out.push(crate::errors::issue(Json::Str(place), Json::Str(said), Json::Null, vec![]));
                }
            }
        }
    }
    out
}

fn lacks(menu: &str, font: &str, lack: &[char]) -> Result<()> {
    oncemore(
        "OncemoreError",
        format!("menu {}: font {} has no glyphs for: {}", py::repr_str(menu), basename(font), quote_chars(lack, 12)),
        vec![
            ("hint", Json::str("Pick a font that covers these characters.")),
            ("code", Json::str("font_lacks")),
            ("params", obj(vec![("font", Json::Str(basename(font))), ("chars", Json::Str(quote_chars(lack, 12)))])),
        ],
    )
}

/// link_font(src, directory): `src` as font.<ext> in the folder; its name
pub fn link_font(src: &str, directory: &str) -> Result<String> {
    let ext = lower_ext(src);
    let link = join(directory, &format!("font{ext}"));
    place_link(src, &link)?;
    Ok(basename(&link))
}

fn lower_ext(p: &str) -> String {
    let e = splitext(p).1;
    if e.is_empty() {
        ".ttf".into()
    } else {
        let mut out = String::new();
        for c in e.chars() {
            unicode::push_lower(c, &mut out);
        }
        out
    }
}

/// a link to `src` at `link` (what was there removed), or a copy
fn place_link(src: &str, link: &str) -> Result<()> {
    if pyos::lexists(link) {
        pyos::remove(link)?;
    }
    if pyos::symlink(src, link).is_err() {
        pyos::copy(src, link, false)?;
    }
    Ok(())
}

// -- expressions ------------------------------------------------------------------

/// _progress(a, t): 0 before an animation, 1 after, linear between
pub fn progress(a: &Animate, t: &str) -> String {
    format!("clip(({t}-{})/{},0,1)", fixed(a.start, 3), fixed(a.duration, 3))
}

/// A key frame (t, dx, dy, opacity).
fn key_v(k: &(f64, Json, Json, f64), i: usize) -> f64 {
    match i {
        0 => k.0,
        1 => k.1.f(),
        2 => k.2.f(),
        _ => k.3,
    }
}

/// _keyed(keys, i, k): value `i` of the key frames as an expression of t
pub fn keyed(keys: &[(f64, Json, Json, f64)], i: usize, k: f64) -> String {
    let mut expr = format!("{}", round(key_v(&keys[keys.len() - 1], i) * k));
    for w in keys.windows(2).rev() {
        let (a, b) = (&w[0], &w[1]);
        let (v0, v1) = (round(key_v(a, i) * k), round(key_v(b, i) * k));
        expr = format!(
            "if(lt(t,{}),{v0}+({})*clip((t-{})/{},0,1),{expr})",
            fixed(b.0, 3),
            v1 - v0,
            fixed(a.0, 3),
            fixed(b.0 - a.0, 3)
        );
    }
    expr
}

/// key_opacity(keys, t)
pub fn key_opacity(keys: &[(f64, Json, Json, f64)], t: f64) -> f64 {
    if t <= keys[0].0 {
        return keys[0].3;
    }
    for w in keys.windows(2) {
        let (a, b) = (&w[0], &w[1]);
        if t <= b.0 {
            return a.3 + (b.3 - a.3) * (t - a.0) / (b.0 - a.0);
        }
    }
    keys[keys.len() - 1].3
}

/// _growing(a): geq drawing a picture at the animation's scale
pub fn growing(a: &Animate) -> String {
    let sc = fixed(a.scale, 4);
    let s_ = format!("({sc}+(1-{sc})*{})", progress(a, "T"));
    let (sx, sy) = (format!("((X-W/2)/{s_}+W/2)"), format!("((Y-H/2)/{s_}+H/2)"));
    let inside = format!("between({sx},0,W-1)*between({sy},0,H-1)");
    format!("geq=r='r({sx},{sy})':g='g({sx},{sy})':b='b({sx},{sy})':a='if({inside},alpha({sx},{sy}),0)'")
}

/// mask_filter(mask, w, h): a picture cut to "rounded" or "ellipse"
pub fn mask_filter(mask: &Json, w: i64, h: i64) -> String {
    let inside = match mask.as_str() {
        Some("ellipse") => "lte(pow((X-W/2+0.5)/(W/2),2)+pow((Y-H/2+0.5)/(H/2),2),1)".to_string(),
        Some("rounded") => {
            let r = 1.max(round(w.min(h) as f64 * 0.15));
            format!("lte(hypot(max(abs(X-W/2+0.5)-(W/2-{r}),0),max(abs(Y-H/2+0.5)-(H/2-{r}),0)),{r})")
        }
        _ => return String::new(),
    };
    format!("format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if({inside},alpha(X,Y),0)'")
}

/// adjust_filter(a, sep)
pub fn adjust_filter(a: Option<&crate::model::Adjust>, sep: &str) -> String {
    let Some(a) = a else { return String::new() };
    let mut parts: Vec<String> = vec![];
    if let Some(c) = &a.crop {
        let g = |i: usize| fixed(c.get(i).map_or(f64::NAN, Json::f), 4);
        parts.push(format!("crop=iw*{}:ih*{}:iw*{}:ih*{}", g(2), g(3), g(0), g(1)));
    }
    parts.extend(crate::look::balance(a.warmth, a.tint));
    let same = json::py_eq(&a.brightness, &Json::Int(0))
        && json::py_eq(&a.contrast, &Json::Int(1))
        && json::py_eq(&a.saturation, &Json::Int(1));
    if !same {
        parts.push(format!(
            "eq=brightness={}:contrast={}:saturation={}",
            fixed(a.brightness.f(), 3),
            fixed(a.contrast.f(), 3),
            fixed(a.saturation.f(), 3)
        ));
    }
    if parts.is_empty() {
        String::new()
    } else {
        parts.join(",") + sep
    }
}

/// A picture's blur, after it is scaled to its place: `,gblur=...` (§494)
pub fn blur_filter(a: Option<&crate::model::Adjust>) -> String {
    match a {
        Some(a) if a.blur > 0.0 => format!(",gblur=sigma={}", fixed(a.blur, 3)),
        _ => String::new(),
    }
}

// -- the buttons' geometry ------------------------------------------------------------

/// A highlight shape: a mask, a filled rectangle or a frame (storage pixels).
#[derive(Clone, Debug, PartialEq)]
pub enum Sh {
    Mask(Mask),
    Fill([i64; 4]),
    Frame([i64; 4]),
}

impl Sh {
    pub fn json(&self) -> Json {
        let r = |k: &str, v: &[i64; 4]| Json::Arr(vec![Json::str(k), Json::Arr(v.iter().map(|x| Json::Int(*x)).collect())]);
        match self {
            Sh::Mask(m) => obj(vec![
                ("mask", Json::Arr(vec![Json::Int(m.width), Json::Int(m.height)])),
                (
                    "runs",
                    Json::Arr(m.runs.iter().map(|(y, a, b)| Json::Arr(vec![Json::Int(*y), Json::Int(*a), Json::Int(*b)])).collect()),
                ),
            ]),
            Sh::Fill(v) => r("fill", v),
            Sh::Frame(v) => r("frame", v),
        }
    }
}

/// The area that takes in two
fn around(a: [i64; 4], b: [i64; 4]) -> [i64; 4] {
    [a[0].min(b[0]), a[1].min(b[1]), a[2].max(b[2]), a[3].max(b[3])]
}

/// A text drawn by the engine (textfx.rs): its picture in the work folder and where it goes
struct Lettered {
    file: String,
    x: usize,
    y: usize,
}

/// How far a style's light and soft shadow reach past the letters
fn effects_reach(st: &crate::model::Style) -> i64 {
    let shadow = st.shadow.truthy().then(|| (iv(&st.shadow_offset) as f64, st.shadow_blur));
    crate::textfx::reach(st.glow.as_ref().map(|g| g.size), shadow)
}

/// ButtonGeom: a button's area, highlight shapes and routing.
#[derive(Clone, Debug)]
pub struct ButtonGeom {
    pub id: String,
    pub rect: [i64; 4],
    pub shape: Vec<Sh>,
    pub action: String,
    pub nav: Json,
    pub auto: bool,
    pub stroke: i64,
    /// its shapes and their thickness while it is not chosen, where they are others (normal_width; §581)
    pub idle: Option<(Vec<Sh>, i64)>,
    /// its letters, lit in a colour of their own (highlight_text_color; §581)
    pub words: Vec<Sh>,
    /// how far the light round its highlight reaches, across and down (§600)
    pub light: (f64, f64),
}

impl ButtonGeom {
    fn new(id: &str, rect: [i64; 4], shape: Vec<Sh>, action: &str, auto: bool) -> ButtonGeom {
        ButtonGeom { id: id.into(), rect, shape, action: action.into(), nav: Json::Obj(vec![]), auto, stroke: 3, idle: None, words: vec![], light: (0.0, 0.0) }
    }

    pub fn json(&self) -> Json {
        obj(vec![
            ("id", Json::str(&self.id)),
            ("rect", Json::Arr(self.rect.iter().map(|x| Json::Int(*x)).collect())),
            ("shape", Json::Arr(self.shape.iter().map(Sh::json).collect())),
            ("action", Json::str(&self.action)),
            ("nav", self.nav.clone()),
            ("auto", Json::Bool(self.auto)),
            ("stroke", Json::Int(self.stroke)),
        ])
    }
}

/// MenuAssets: the pictures and buttons of a prepared menu.
#[derive(Clone, Debug)]
pub struct MenuAssets {
    pub menu_id: String,
    pub base_png: String,
    pub highlight_png: String,
    pub select_png: String,
    pub buttons: Vec<ButtonGeom>,
    pub buttons_json: Option<String>,
    pub mpg: Option<String>,
    pub normal_png: Option<String>,
    pub intro_mpg: Option<String>,
}

impl MenuAssets {
    pub fn json(&self) -> Json {
        let o = |v: &Option<String>| v.as_deref().map_or(Json::Null, Json::str);
        obj(vec![
            ("menu_id", Json::str(&self.menu_id)),
            ("base_png", Json::str(&self.base_png)),
            ("highlight_png", Json::str(&self.highlight_png)),
            ("select_png", Json::str(&self.select_png)),
            ("buttons", Json::Arr(self.buttons.iter().map(ButtonGeom::json).collect())),
            ("buttons_json", o(&self.buttons_json)),
            ("mpg", o(&self.mpg)),
            ("normal_png", o(&self.normal_png)),
            ("intro_mpg", o(&self.intro_mpg)),
        ])
    }
}

/// area_shape(a, stroke): a drawn highlight's shape
pub fn area_shape(a: &HighlightArea, stroke: i64) -> Sh {
    let (x, y, w, h) = (iv(&a.x), iv(&a.y), iv(&a.w), iv(&a.h));
    if a.form.as_str() == Some("rectangle") {
        let r = [x, y, x + w, y + h];
        return if a.filled.truthy() { Sh::Fill(r) } else { Sh::Frame(r) };
    }
    let (cx, cy) = (x as f64 + w as f64 / 2.0, y as f64 + h as f64 / 2.0);
    let span = |rx: f64, ry: f64, yy: i64| -> Option<(i64, i64)> {
        let d = if ry > 0.0 { (yy as f64 + 0.5 - cy) / ry } else { 2.0 };
        if d.abs() > 1.0 {
            return None;
        }
        let half = rx * (1.0 - d * d).sqrt();
        let (x0, x1) = (round(cx - half), round(cx + half));
        (x1 > x0).then_some((x0, x1))
    };
    let mut runs: Vec<(i64, i64, i64)> = vec![];
    for yy in y..y + h {
        let Some(outer) = span(w as f64 / 2.0, h as f64 / 2.0, yy) else { continue };
        let inner = if a.filled.truthy() {
            None
        } else {
            span(w as f64 / 2.0 - stroke as f64, h as f64 / 2.0 - stroke as f64, yy)
        };
        match inner {
            None => runs.push((yy, outer.0, outer.1)),
            Some(inner) => {
                runs.push((yy, outer.0, inner.0));
                runs.push((yy, inner.1, outer.1));
            }
        }
    }
    Sh::Mask(Mask { width: x + w, height: y + h, runs: runs.into_iter().filter(|r| r.2 > r.1).collect() })
}

/// An overlay of compose: a picture, where it goes, its filters and the
/// options before its -i.
struct Overlay {
    path: String,
    x: String,
    y: String,
    pre: Option<String>,
    opts: Vec<String>,
}

/// The rest of an overlay's options where it is laid at an odd place: by
/// itself the filter works on a picture with a colour for each two pixels, and
/// puts what it lays at the even place before (§579). At an even one it is left
/// as it was, and the picture with it.
fn placed(x: &str, y: &str) -> &'static str {
    // (a place that moves is `'12+...'`: where it comes to rest)
    let odd = |at: &str| {
        let at = at.trim_start_matches('\'');
        let end = at.char_indices().find(|(i, c)| !(c.is_ascii_digit() || *i == 0 && *c == '-')).map_or(at.len(), |x| x.0);
        at[..end].parse::<i64>().is_ok_and(|n| n % 2 != 0)
    };
    if (odd(x) || odd(y)) && !crate::contract::as_1_6() {
        ":format=rgb"
    } else {
        ""
    }
}

fn ov(path: &str, x: String, y: String, pre: Option<String>) -> Overlay {
    Overlay { path: path.to_string(), x, y, pre, opts: vec![] }
}

/// captions are not drawn on menus: the encoder's dvdcc is never asked
struct NoCc;

impl Dvdcc for NoCc {
    fn load_scc(&mut self, _: &str, _: &Json, _: &Json, _: &Json) -> Result<Json> {
        raise("RuntimeError", "no captions in a menu")
    }
    fn load_subtitles(&mut self, _: &str, _: &Json) -> Result<Json> {
        raise("RuntimeError", "no captions in a menu")
    }
    fn shifted(&mut self, _: Json, _: &Json) -> Result<Json> {
        raise("RuntimeError", "no captions in a menu")
    }
    fn from_cues(&mut self, _: Json, _: &Json) -> Result<Json> {
        raise("RuntimeError", "no captions in a menu")
    }
    fn inject_file(&mut self, _: &str, _: &Json) -> Result<Json> {
        raise("RuntimeError", "no captions in a menu")
    }
}

/// encode.EDisc of project.disc_for(title): the disc with the title's aspect
fn edisc(d: &Disc, aspect: Option<&str>) -> EDisc {
    let aspect = aspect.unwrap_or(&d.aspect).to_string();
    let dar = aspect
        .split_once(':')
        .and_then(|(a, b)| Some(a.parse::<i64>().ok()? as f64 / b.parse::<i64>().ok()? as f64))
        .unwrap_or(f64::NAN);
    let (n, dd) = d.fps();
    EDisc::from_json(&obj(vec![
        ("standard", Json::str(&d.standard)),
        ("width", Json::Int(d.width())),
        ("height", Json::Int(d.height())),
        ("fps", Json::Arr(vec![Json::Int(n), Json::Int(dd)])),
        ("dar", Json::Float(dar)),
        ("aspect", Json::Str(aspect)),
    ]))
}

/// The look of what is seen at a time of the title: its clip's, or its own.
pub fn look_at(t: &Title, time: f64) -> crate::look::Look {
    clip_at(t, time).map_or(t.look.clone(), |k| t.clips[k].look.clone())
}

/// The clip that plays at a time of the title.
pub fn clip_at(t: &Title, time: f64) -> Option<usize> {
    if t.clips.is_empty() {
        return None;
    }
    let durations: Vec<Json> = t.clips.iter().map(|c| c.duration.map_or(Json::Null, Json::Float)).collect();
    let starts = crate::project::clip_starts(&durations);
    Some(starts.iter().enumerate().filter(|(_, s)| **s <= time + 1e-6).map(|(i, _)| i).max().unwrap_or(0))
}

/// project.source_at(title, time): (file, time inside it)
pub fn source_at(t: &Title, time: f64) -> (Option<String>, f64) {
    if t.clips.is_empty() {
        return (t.source.clone(), time);
    }
    let durations: Vec<Json> = t.clips.iter().map(|c| c.duration.map_or(Json::Null, Json::Float)).collect();
    let starts = crate::project::clip_starts(&durations);
    let k = starts.iter().enumerate().filter(|(_, s)| **s <= time + 1e-6).map(|(i, _)| i).max().unwrap_or(0);
    let c = &t.clips[k];
    if c.hold.is_some() {
        return (c.source.clone(), 0.0);
    }
    (c.source.clone(), c.start + (time - starts[k]))
}

/// project.slide_at(title, time): the picture of a slideshow seen then, as
/// long as the slideshow is not rendered (§513)
pub fn slide_at(t: &Title, time: f64) -> Option<&crate::model::Slide> {
    let show = t.slideshow.as_ref().filter(|x| !x.slides.is_empty())?;
    if pyos::isfile(t.source.as_deref().unwrap_or("")) {
        return None;
    }
    let (mut k, mut start) = (0, 0.0);
    for (i, slide) in show.slides.iter().enumerate() {
        if py::round_to(start, 3) <= time + 1e-6 {
            k = i;
        }
        start += slide.duration;
    }
    Some(&show.slides[k])
}

fn opt_path(v: &Option<String>) -> String {
    v.clone().unwrap_or_else(|| "None".into())
}

/// pulldown.progressive_program_stream with the hint the Python's error has
fn progressive(path: &str) -> Result<i64> {
    crate::pulldown::progressive_program_stream(path).map_err(|mut e| {
        if e.kind == "OncemoreError" && !e.message.contains("\0\0") {
            let hint = obj(vec![(
                "hint",
                Json::str("Build again: the stream is written anew; if it is damaged again, the encoder is at fault."),
            )]);
            e.message = format!("{}\0\0{}", e.message, json::dumps(&hint));
        }
        e
    })
}

/// json.dump(v, f, indent=1)
pub fn dumps_indent1(v: &Json) -> String {
    fn go(v: &Json, depth: usize, out: &mut String) {
        let pad = |d: usize| " ".repeat(d);
        match v {
            Json::Arr(items) if !items.is_empty() => {
                out.push_str("[\n");
                for (i, x) in items.iter().enumerate() {
                    out.push_str(&pad(depth + 1));
                    go(x, depth + 1, out);
                    out.push_str(if i + 1 < items.len() { ",\n" } else { "\n" });
                }
                out.push_str(&pad(depth));
                out.push(']');
            }
            Json::Obj(items) if !items.is_empty() => {
                out.push_str("{\n");
                for (i, (k, x)) in items.iter().enumerate() {
                    out.push_str(&pad(depth + 1));
                    out.push_str(&json::dumps(&Json::str(k)));
                    out.push_str(": ");
                    go(x, depth + 1, out);
                    out.push_str(if i + 1 < items.len() { ",\n" } else { "\n" });
                }
                out.push_str(&pad(depth));
                out.push('}');
            }
            other => out.push_str(&json::dumps(other)),
        }
    }
    let mut out = String::new();
    go(v, 0, &mut out);
    out
}

// -- the builder ----------------------------------------------------------------------

/// MenuBuilder(project, work, reporter, font)
pub struct MenuBuilder<'a, 'h> {
    /// the project (thumbnails resolve a title's clips in it, as the
    /// Python does in its own)
    pub p: Project,
    pub t: &'a mut Tools<'h>,
    pub fc: &'a dyn Fc,
    /// _font_candidates(): the system's fonts, the caller's
    pub candidates: Candidates,
    pub font_path: Option<String>,
    pub work: String,
    pub logs: String,
    /// tools.find("ffmpeg"): None when there is none (a command line
    /// then holds "None", where Python's would hold None)
    pub ffmpeg: Option<String>,
    pub dw: i64,
    pub sx: f64,
    font_link: Option<String>,
    pub font_source: Option<String>,
    font_links: Vec<(String, String)>,
    probe_cache: Vec<(String, Json)>,
    glyph_cache: HashMap<String, Mask>,
    metrics: HashMap<String, (i64, i64)>,
    align_warned: bool,
    /// the reporter's warnings (None: no reporter)
    pub warnings: Option<Vec<String>>,
    pub longest: Option<f64>,
    /// getattr(disc, "nav_scale", (1, 1))
    pub nav_scale: (f64, f64),
    /// Whether the lit button can have a light round it: a DVD has four colours a button (§600)
    pub lights: bool,
    caches: Caches,
    pub py312: bool,
}

impl<'a, 'h> MenuBuilder<'a, 'h> {
    pub fn new(
        p: &Project,
        work: &str,
        reporter: bool,
        font: Option<&str>,
        t: &'a mut Tools<'h>,
        fc: &'a dyn Fc,
        candidates: Candidates,
    ) -> Result<MenuBuilder<'a, 'h>> {
        let w = join(work, "menus");
        pyos::makedirs(&w, true)?;
        let ffmpeg = t.find("ffmpeg");
        let dw = display_width(&p.disc);
        let sx = dw as f64 / p.disc.width() as f64;
        let py312 = t.host.compensated();
        Ok(MenuBuilder {
            p: p.clone(),
            t,
            fc,
            candidates,
            font_path: font.map(str::to_string),
            work: w,
            logs: join(work, "logs"),
            ffmpeg,
            dw,
            sx,
            font_link: None,
            font_source: None,
            font_links: vec![],
            probe_cache: vec![],
            glyph_cache: HashMap::new(),
            metrics: HashMap::new(),
            align_warned: false,
            warnings: reporter.then(Vec::new),
            longest: Some(MAX_MENU_SECONDS),
            nav_scale: p.disc.hd.map_or((1.0, 1.0), |h| (h.2, h.3)),
            lights: p.disc.format.as_str() != Some("dvd"),
            caches: Caches::default(),
            py312,
        })
    }

    pub fn h(&self) -> i64 {
        self.p.disc.height()
    }

    pub fn w(&self) -> i64 {
        self.p.disc.width()
    }

    fn dx(&self, x: &Json) -> i64 {
        round(x.f() * self.sx)
    }

    // -- font -------------------------------------------------------------------

    /// Which of these characters the font of this disc's menus does not draw (an emoji in a title's name; §569)
    pub fn undrawn(&self, chars: &str) -> Vec<char> {
        let env = crate::settings::Env::getenv(&*self.t.host, "ONCEMORE_FONT");
        match menu_text(&self.p).and_then(|t| find_font(self.p.disc.font.as_deref(), &(t + chars), env.as_deref(), &self.candidates)) {
            Ok(_) => vec![],
            Err(e) => chars_of(&e).unwrap_or_default().into_iter().filter(|c| chars.contains(*c)).collect(),
        }
    }

    /// font(): the disc's font linked into the work folder under an ASCII name
    pub fn font(&mut self) -> Result<String> {
        if self.font_link.is_none() {
            let src = match self.font_path.clone().filter(|f| !f.is_empty()) {
                Some(f) => f,
                None => {
                    let env = crate::settings::Env::getenv(&*self.t.host, "ONCEMORE_FONT");
                    disc_font(&self.p, None, "", env.as_deref(), &self.candidates)?
                }
            };
            let link = join(&self.work, &format!("font{}", lower_ext(&src)));
            place_link(&src, &link)?;
            self.font_link = Some(basename(&link));
            self.font_source = Some(src);
        }
        Ok(self.font_link.clone().unwrap())
    }

    fn textfile(&self, name: &str, text: &str) -> Result<String> {
        pyos::write(&join(&self.work, name), text.as_bytes())?;
        Ok(name.to_string())
    }

    /// face_path(el): the font file a text or button is drawn with
    pub fn face_path(&mut self, el: El) -> Result<String> {
        let own = el.font().map(str::to_string);
        if own.is_none() {
            self.font()?;
        }
        let path = own.or(self.font_source.clone()).unwrap_or_default();
        face_of(&path, el.style().bold, el.style().italic, self.fc)
    }

    /// How far the tallest letter of a button's words stands over their baseline: its `y` is where that letter begins
    pub fn rise(&mut self, b: &Button) -> i64 {
        let words = s(&b.label);
        let own = self.font_of(El::Button(b), &words).ok().and_then(|f| f.ink_top(&words).map(|t| t as f64 / f.upem as f64));
        // (a font that keeps its outlines in another table: what letters of each kind are in most)
        let tall = |c: char| if crate::unicode::wide(c) { 0.86 } else if "acegmnopqrsuvwxyz".contains(c) { 0.55 } else { 0.74 };
        round(b.size.f() * own.unwrap_or_else(|| words.chars().map(tall).fold(0.0, f64::max)))
    }

    /// font_for(el): the linked font name of a text or button
    pub fn font_for(&mut self, el: El) -> Result<String> {
        let path = self.face_path(el)?;
        if Some(&path) == self.font_source.as_ref() && el.font().is_none() {
            return self.font();
        }
        if let Some((_, n)) = self.font_links.iter().find(|(p, _)| *p == path) {
            return Ok(n.clone());
        }
        let link = join(&self.work, &format!("font{}{}", self.font_links.len() + 1, lower_ext(&path)));
        place_link(&path, &link)?;
        self.font_links.push((path, basename(&link)));
        Ok(basename(&link))
    }

    fn dressing(el: El, style: bool) -> Result<String> {
        let st = el.style();
        let mut f = String::new();
        if style && st.outline.truthy() {
            f += &format!(":borderw={}:bordercolor={}", s(&st.outline_width), hex(&st.outline)?);
        }
        if style && st.shadow.truthy() {
            let o = s(&st.shadow_offset);
            f += &format!(":shadowx={o}:shadowy={o}:shadowcolor={}", hex(&st.shadow)?);
        }
        Ok(f)
    }

    fn drawtext(&mut self, textfile: &str, x: &Json, y: &Json, size: i64, color: &Json, el: El, style: bool) -> Result<String> {
        let textfile = self.wrapped(textfile, size, el)?;
        let f = if el.vertical() {
            self.vertical(&textfile, x, y, size, color, el, style)?
        } else if el.spacing() != 0 || !el.kerning() {
            self.spaced(&textfile, x, y, size, color, el, style)?
        } else {
            self.plain(&textfile, x, y, size, color, el, style)?
        };
        Ok(f + &self.lines(&textfile, x, y, size, color, el)?)
    }

    /// The drawtext of a text over a title (2.0, §492), its words in a file
    pub(crate) fn title_text(&mut self, name: &str, t: &Text) -> Result<String> {
        let tf = self.textfile(&format!("{name}.text0.txt"), &s(&t.text))?;
        self.drawtext(&tf, &t.x, &t.y, iv(&t.size), &t.color, El::Text(t), true)
    }

    fn font_of(&mut self, el: El, text: &str) -> Result<Font> {
        let r = self.face_path(el).and_then(|p| Font::open(&p));
        match r {
            Ok(f) => Ok(f),
            Err(e) if is_os_error(&e.kind) || e.kind == "FontError" => {
                let head: String = text.chars().take(20).collect();
                oncemore("OncemoreError", format!("cannot read the font for {}: {}", py::repr_str(&head), e.message), vec![])
            }
            Err(e) => Err(e),
        }
    }

    fn read(&self, textfile: &str) -> Result<String> {
        let p = join(&self.work, textfile);
        let b = std::fs::read(&p).map_err(|e| crate::pypath::os_error(&e, &p))?;
        String::from_utf8(b).or_else(|_| raise("UnicodeDecodeError", "'utf-8' codec can't decode"))
    }

    /// _wrapped: the text file with its lines broken to fit its box
    fn wrapped(&mut self, textfile: &str, size: i64, el: El) -> Result<String> {
        let vertical = el.vertical();
        let bx = if vertical { el.height() } else { el.width() };
        if !bx.truthy() {
            return Ok(textfile.to_string());
        }
        let text = self.read(textfile)?;
        let spacing = el.spacing();
        let err: std::cell::RefCell<Option<PyErr>> = std::cell::RefCell::new(None);
        let out = if vertical {
            let measure = |t: &str| (t.chars().count() as i64 * (size + spacing) - spacing) as f64;
            typeset::wrap(&text, &measure, Some(bx.f()))
        } else {
            let font = self.font_of(el, &text)?;
            let kerning = el.kerning();
            let measure = |t: &str| match font.offsets(t, size as f64, spacing as f64, kerning) {
                Ok(o) => o.1,
                Err(e) => {
                    err.borrow_mut().get_or_insert(e);
                    0.0
                }
            };
            typeset::wrap(&text, &measure, Some(bx.f() * self.sx))
        };
        if let Some(e) = err.into_inner() {
            return Err(e);
        }
        self.textfile(&format!("{}.wrapped.txt", splitext(textfile).0), &out)
    }

    /// _vertical: each line a column, the first on the right
    fn vertical(&mut self, textfile: &str, x: &Json, y: &Json, size: i64, color: &Json, el: El, style: bool) -> Result<String> {
        let text = self.read(textfile)?;
        let fontname = self.font_for(el)?;
        let font = self.font_of(el, &text)?;
        let cols: Vec<&str> = text.split('\n').collect();
        let step = size + el.spacing();
        let pitch = self.column_pitch(el, size)?;
        let (x0, stem) = (self.dx(x), splitext(textfile).0);
        let mut out: Vec<String> = vec![];
        let base = round(size as f64 * 0.88);
        let y = iv(y);
        for (k, col) in cols.iter().enumerate() {
            let left = x0 + (cols.len() - 1 - k) as i64 * pitch;
            for (j, ch) in col.chars().enumerate() {
                if unicode::space(ch) {
                    continue;
                }
                let c = typeset::vertical_char(ch, &|v| Ok::<bool, PyErr>(font.glyph(v)? != 0))?;
                let mut dx = (size as f64 - font.offsets(&c.to_string(), size as f64, 0.0, true)?.1) / 2.0;
                let mut dy = 0.0;
                if typeset::SMALL_KANA.contains(ch) {
                    dx += size as f64 * 0.1;
                    dy = -(size as f64) * 0.1;
                }
                let cf = self.textfile(&format!("{stem}.v{k}.{j}.txt"), &c.to_string())?;
                out.push(format!(
                    "drawtext=fontfile={fontname}:textfile={cf}:expansion=none:fontsize={size}:fontcolor={}:x={}:y={}-ascent{}",
                    hex(color)?,
                    left + round(dx),
                    y + j as i64 * step + base + round(dy),
                    Self::dressing(el, style)?
                ));
            }
        }
        Ok(if out.is_empty() { "null".into() } else { out.join(",") })
    }

    fn column_pitch(&mut self, el: El, size: i64) -> Result<i64> {
        let fontname = self.font_for(el)?;
        Ok(self.line_metrics(&fontname, size, "H\nH", iv(&el.line_spacing()))?.1)
    }

    /// _lines: underline and strikethrough bars
    fn lines(&mut self, textfile: &str, x: &Json, y: &Json, size: i64, color: &Json, el: El) -> Result<String> {
        let (under, strike) = (el.underline(), el.strikethrough());
        if !(under || strike) {
            return Ok(String::new());
        }
        let text = self.read(textfile)?;
        let font = self.font_of(el, &text)?;
        let lines: Vec<&str> = text.split('\n').collect();
        let thick = 1.max(round(size as f64 / 15.0));
        let (spacing, kerning) = (el.spacing(), el.kerning());
        let (x0, y) = (self.dx(x), iv(y));
        let mut bars: Vec<(i64, i64, i64, i64)> = vec![];
        if el.vertical() {
            let step = size + spacing;
            let pitch = self.column_pitch(el, size)?;
            for (k, col) in lines.iter().enumerate() {
                if is_space_only(col) {
                    continue;
                }
                let left = x0 + (lines.len() - 1 - k) as i64 * pitch;
                let h = rstrip(col).chars().count() as i64 * step - spacing;
                if under {
                    bars.push((left + size + 1.max(round(size as f64 * 0.08)), y, thick, h));
                }
                if strike {
                    bars.push((left + (size - thick).div_euclid(2), y, thick, h));
                }
            }
        } else {
            let fontname = self.font_for(el)?;
            let (ascent, pitch) = self.line_metrics(&fontname, size, &text, iv(&el.line_spacing()))?;
            let mut widths: Vec<f64> = vec![];
            for line in &lines {
                widths.push(font.offsets(rstrip(line), size as f64, spacing as f64, kerning)?.1);
            }
            let block = widths.iter().copied().fold(f64::NEG_INFINITY, |a, b| if b > a { b } else { a });
            let align = if lines.len() > 1 { el.align_or_left() } else { "left".into() };
            for (k, w) in widths.iter().enumerate() {
                if *w <= 0.0 {
                    continue;
                }
                let shift = match align.as_str() {
                    "center" => round((block - w) / 2.0),
                    "right" => round(block - w),
                    _ => 0,
                };
                let left = x0 + shift;
                let base = y + ascent + k as i64 * pitch;
                if under {
                    bars.push((left, base + 1.max(round(size as f64 * 0.08)), round(*w), thick));
                }
                if strike {
                    bars.push((left, base - round(size as f64 * 0.3) - thick.div_euclid(2), round(*w), thick));
                }
            }
        }
        let c = hex(color)?;
        Ok(bars
            .iter()
            .map(|(bx, by, bw, bh)| format!(",drawbox=x={bx}:y={by}:w={}:h={}:color={c}:t=fill", 1.max(*bw), 1.max(*bh)))
            .collect())
    }

    fn plain(&mut self, textfile: &str, x: &Json, y: &Json, size: i64, color: &Json, el: El, style: bool) -> Result<String> {
        let mut f = format!(
            "drawtext=fontfile={}:textfile={textfile}:expansion=none:fontsize={size}:fontcolor={}:x={}:y={}",
            self.font_for(el)?,
            hex(color)?,
            self.dx(x),
            s(y)
        );
        f += &Self::dressing(el, style)?;
        if el.line_spacing().truthy() {
            f += &format!(":line_spacing={}", s(&el.line_spacing()));
        }
        if el.align_or_left() != "left" && (el.own_text().contains('\n') || el.width().truthy()) {
            let ff = self.ffmpeg.clone();
            if self.t.drawtext_option("text_align", ff.as_deref()) {
                f += &format!(":text_align={}", if el.align().as_str() == Some("center") { "C" } else { "R" });
            } else if !self.align_warned {
                self.align_warned = true;
                if let Some(w) = self.warnings.as_mut() {
                    w.push(
                        "this ffmpeg's drawtext cannot align lines (text_align came in ffmpeg 6.1): paragraphs are drawn left-aligned"
                            .into(),
                    );
                }
            }
        }
        Ok(f)
    }

    /// _spaced: the text drawn a character at a time
    fn spaced(&mut self, textfile: &str, x: &Json, y: &Json, size: i64, color: &Json, el: El, style: bool) -> Result<String> {
        let text = self.read(textfile)?;
        let fontname = self.font_for(el)?;
        let font = self.font_of(el, &text)?;
        let lines: Vec<&str> = text.split('\n').collect();
        let (ascent, pitch) = self.line_metrics(&fontname, size, &text, iv(&el.line_spacing()))?;
        let mut layouts: Vec<(Vec<f64>, f64)> = vec![];
        for line in &lines {
            layouts.push(font.offsets(line, size as f64, el.spacing() as f64, el.kerning())?);
        }
        let block = layouts.iter().map(|l| l.1).fold(f64::NEG_INFINITY, |a, b| if b > a { b } else { a });
        let align = if lines.len() > 1 { el.align_or_left() } else { "left".into() };
        let (x0, stem) = (self.dx(x), splitext(textfile).0);
        let y = iv(y);
        let mut out: Vec<String> = vec![];
        for (k, (line, (offs, width))) in lines.iter().zip(layouts.iter()).enumerate() {
            let shift = match align.as_str() {
                "center" => (block - width) / 2.0,
                "right" => block - width,
                _ => 0.0,
            };
            let base = y + ascent + k as i64 * pitch;
            for (j, (ch, off)) in line.chars().zip(offs.iter()).enumerate() {
                if unicode::space(ch) {
                    continue;
                }
                let cf = self.textfile(&format!("{stem}.{k}.{j}.txt"), &ch.to_string())?;
                out.push(format!(
                    "drawtext=fontfile={fontname}:textfile={cf}:expansion=none:fontsize={size}:fontcolor={}:x={}:y={base}-ascent{}",
                    hex(color)?,
                    x0 + round(shift + off),
                    Self::dressing(el, style)?
                ));
            }
        }
        Ok(if out.is_empty() { "null".into() } else { out.join(",") })
    }

    /// _line_metrics(fontname, size, text, line_spacing): (ascent, pitch)
    fn line_metrics(&mut self, fontname: &str, size: i64, text: &str, line_spacing: i64) -> Result<(i64, i64)> {
        let key = json::dumps(&Json::Arr(vec![Json::str(fontname), Json::Int(size), Json::str(text), Json::Int(line_spacing)]));
        if let Some(v) = self.metrics.get(&key) {
            return Ok(*v);
        }
        let k = self.h().div_euclid(2);
        let first = text.split('\n').next().unwrap_or("");
        let probe = self.textfile("metrics.txt", if is_space_only(first) { "H" } else { first })?;
        let a = self.render_gray(&format!(
            "drawtext=fontfile={fontname}:textfile={probe}:expansion=none:fontsize={size}:fontcolor=white:x=0:y=0"
        ))?;
        let b = self.render_gray(&format!(
            "drawtext=fontfile={fontname}:textfile={probe}:expansion=none:fontsize={size}:fontcolor=white:x=0:y={k}-ascent"
        ))?;
        let (ta, tb) = (top_row(&a, self.dw), top_row(&b, self.dw));
        let ascent = match (ta, tb) {
            (Some(ta), Some(tb)) => k + ta - tb,
            _ => size,
        };
        let mut pitch = size + line_spacing;
        if text.contains('\n') {
            let two = self.textfile("metrics2.txt", "H\nH")?;
            let c = self.render_gray(&format!(
                "drawtext=fontfile={fontname}:textfile={two}:expansion=none:fontsize={size}:fontcolor=white:x=0:y=0:line_spacing={line_spacing}"
            ))?;
            let rows = ink_rows(&c, self.dw);
            let starts: Vec<i64> = rows.iter().enumerate().filter(|(i, r)| *i == 0 || **r != rows[i - 1] + 1).map(|(_, r)| *r).collect();
            if starts.len() >= 2 {
                pitch = starts[1] - starts[0];
            }
        }
        self.metrics.insert(key, (ascent, pitch));
        Ok((ascent, pitch))
    }

    /// `cmd` run in the work folder, what it says read
    fn asks(&self, cmd: Vec<String>) -> Spawn {
        let mut sp = Spawn::new(cmd);
        sp.cwd = Some(self.work.clone());
        sp.stdout = Io::Pipe;
        sp.stderr = Io::Pipe;
        sp.alone = true;
        sp.timeout = Some(Json::Int(300));
        sp
    }

    /// subprocess.run(cmd, cwd=work, capture_output=True, timeout=300)
    fn gray(&mut self, cmd: Vec<String>, size: i64, what: &str) -> Result<Vec<u8>> {
        if self.ffmpeg.is_none() {
            return no_program();
        }
        let sp = self.asks(cmd.clone());
        let r = self.t.host.spawn(&sp, None)?;
        let Some(rc) = r.rc else {
            return Err(tools::timeout_expired(&cmd, &Json::Int(300)));
        };
        if rc != 0 || (r.out.len() as i64) < size {
            return oncemore(
                "ToolFailedError",
                what,
                vec![("details", obj(vec![("output", Json::Str(tools::tail(&String::from_utf8_lossy(&r.err), 25)))]))],
            );
        }
        Ok(r.out[..size as usize].to_vec())
    }

    /// self.ffmpeg as a command line holds it
    pub(crate) fn ff(&self) -> String {
        self.ffmpeg.clone().unwrap_or_else(|| "None".into())
    }

    /// tools.run(cmd, ...); with no ffmpeg, as Python's goes: the log
    /// begun with the command line, then Popen's TypeError for its None
    pub(crate) fn run(&mut self, cmd: &[String], o: RunOpts) -> Result<()> {
        if self.ffmpeg.is_none() {
            if let Some(log) = o.log.as_deref().filter(|l| !l.is_empty()) {
                pyos::makedirs(&dirname(log), true)?;
                pyos::write(log, tools::command_line(cmd).as_bytes())?;
            }
            return no_program();
        }
        tools::run(self.t, cmd, o)?;
        Ok(())
    }

    fn lavfi_black(&self) -> String {
        format!("color=c=black:s={}x{}:r=1:d=1", self.dw, self.h())
    }

    fn cmd(&self, mid: &[String]) -> Vec<String> {
        let mut c: Vec<String> = [&self.ff(), "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i"]
            .iter()
            .map(|x| x.to_string())
            .collect();
        c.push(self.lavfi_black());
        c.extend(mid.iter().cloned());
        c.extend(["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"].iter().map(|x| x.to_string()));
        c
    }

    /// _render_gray(vf): one display-sized frame of white-on-black drawing
    fn render_gray(&mut self, vf: &str) -> Result<Vec<u8>> {
        tools::check_cancelled()?;
        let cmd = self.cmd(&["-vf".into(), format!("{vf},format=gray")]);
        let n = self.dw * self.h();
        self.gray(cmd, n, "ffmpeg could not render menu text")
    }

    fn squeeze(&self) -> String {
        format!("scale={}:{}:flags=lanczos,setsar=1", self.w(), self.h())
    }

    // -- measuring -----------------------------------------------------------------

    /// measure(menu_id, button): a label's glyph mask
    pub fn measure(&mut self, menu_id: &str, b: &Button) -> Result<Mask> {
        let mask = self.glyphs(&format!("{menu_id}.{}.label", b.id), &s(&b.label), El::Button(b))?;
        if mask.bbox().is_none() {
            return oncemore(
                "ProjectError",
                format!("menu {}: label of button {} is empty or entirely off-screen", py::repr_str(menu_id), py::repr_str(&b.id)),
                vec![
                    ("code", Json::str("label_off_menu")),
                    ("params", obj(vec![("menu", Json::str(menu_id)), ("button", Json::str(&b.id))])),
                ],
            );
        }
        Ok(mask)
    }

    /// glyphs(name, text, el): the glyph mask of `text` drawn as `el` places it
    pub fn glyphs(&mut self, name: &str, text: &str, el: El) -> Result<Mask> {
        let key = Self::glyphs_key(name, text, el);
        if let Some(m) = self.glyph_cache.get(&key) {
            return Ok(m.clone());
        }
        tools::check_cancelled()?;
        let (w, h) = (self.w(), self.h());
        let vf = self.glyphs_filter(name, text, el)?;
        let cmd = self.cmd(&["-vf".into(), vf]);
        let data = self.gray(cmd, w * h, "ffmpeg could not render menu text")?;
        let mask = Mask::from_gray(&data, w, h, 110)?;
        self.glyph_cache.insert(key, mask.clone());
        Ok(mask)
    }

    fn glyphs_key(name: &str, text: &str, el: El) -> String {
        let st = el.style();
        json::dumps(&Json::Arr(vec![
            Json::str(name),
            Json::str(text),
            el.x().clone(),
            el.y().clone(),
            el.size().clone(),
            st.font.as_deref().map_or(Json::Null, Json::str),
            el.align(),
            el.line_spacing(),
            Json::Bool(st.bold),
            Json::Bool(st.italic),
            st.letter_spacing.clone(),
            Json::Bool(st.kerning),
            el.width(),
            el.height(),
            Json::Bool(el.vertical()),
            Json::Bool(el.underline()),
            Json::Bool(el.strikethrough()),
        ]))
    }

    fn glyphs_filter(&mut self, name: &str, text: &str, el: El) -> Result<String> {
        let tf = self.textfile(&format!("{name}.txt"), text)?;
        Ok(self.drawtext(&tf, el.x(), el.y(), iv(el.size()), &Json::str("#FFFFFF"), el, false)? + "," + &self.squeeze() + ",format=gray")
    }

    /// _measure_together(menu): the glyph masks of a menu's labels (§475)
    fn measure_together(&mut self, menu: &Menu) -> Result<()> {
        let labels: Vec<_> = menu
            .buttons
            .iter()
            .filter(|b| b.label.truthy() && !some_text(&b.image) && b.highlight.as_str() != Some("drawn"))
            .map(|b| (format!("{}.{}.label", menu.id, b.id), s(&b.label), El::Button(b)))
            .collect();
        self.glyphs_together(&labels)
    }

    /// glyphs_together(items): the glyph masks of several texts, drawn by one
    /// ffmpeg, a picture each (§475). What does not come out here is left to
    /// glyphs(), which says what is wrong with it.
    pub fn glyphs_together(&mut self, items: &[(String, String, El)]) -> Result<()> {
        let mut todo: Vec<(String, String)> = vec![];
        let mut keys = std::collections::HashSet::new();
        for (name, text, el) in items {
            let key = Self::glyphs_key(name, text, *el);
            if self.glyph_cache.contains_key(&key) || keys.contains(&key) {
                continue;
            }
            match self.glyphs_filter(name, text, *el) {
                Ok(vf) => {
                    // (drawn before, with others or alone: §505)
                    if self.t.host.keeps() && self.ffmpeg.is_some() {
                        let alone = self.asks(self.cmd(&["-vf".into(), vf.clone()]));
                        let (w, h) = (self.w(), self.h());
                        if let Some(d) = crate::kept::known(&alone).filter(|d| d.len() as i64 == w * h) {
                            self.glyph_cache.insert(key, Mask::from_gray(&d, w, h, 110)?);
                            continue;
                        }
                    }
                    keys.insert(key.clone());
                    todo.push((key, vf));
                }
                // (except OncemoreError)
                Err(e) if crate::errors::exit_code(&e.kind).is_some() => {}
                Err(e) => return Err(e),
            }
        }
        // (the pictures come back as they are: 24 MB of them at a time, §481)
        let some = 2.max((24 << 20) / (self.w() * self.h()).max(1)) as usize;
        for part in todo.chunks(some) {
            self.draw_together(part)?;
        }
        Ok(())
    }

    fn draw_together(&mut self, todo: &[(String, String)]) -> Result<()> {
        let n = todo.len();
        if n < 2 {
            return Ok(());
        }
        tools::check_cancelled()?;
        let of = |c: char| (0..n).map(|i| format!("[{c}{i}]")).collect::<String>();
        let mut graph = format!("[0:v]split={n}{};", of('c'));
        for (i, (_, vf)) in todo.iter().enumerate() {
            graph += &format!("[c{i}]{vf}[v{i}];");
        }
        graph += &format!("{}concat=n={n}", of('v'));
        let mut cmd: Vec<String> =
            [&self.ff(), "-hide_banner", "-nostdin", "-v", "error", "-f", "lavfi", "-i"].iter().map(|x| x.to_string()).collect();
        cmd.extend([self.lavfi_black(), "-filter_complex".into(), graph]);
        cmd.extend(["-fps_mode", "passthrough", "-frames:v"].map(String::from));
        cmd.push(n.to_string());
        cmd.extend(["-f", "rawvideo", "-pix_fmt", "gray", "pipe:1"].map(String::from));
        if self.ffmpeg.is_none() {
            return no_program();
        }
        let mut sp = self.asks(cmd);
        let (w, h) = (self.w(), self.h());
        let size = (w * h) as usize;
        if self.t.host.keeps() {
            // (a picture at a time as they come, each kept as if it were drawn alone: §505)
            sp.passing = true;
            let (mut one, mut masks) = (Vec::with_capacity(size), vec![]);
            let mut each = |mut chunk: &[u8]| {
                while !chunk.is_empty() {
                    let k = chunk.len().min(size - one.len());
                    one.extend_from_slice(&chunk[..k]);
                    chunk = &chunk[k..];
                    if one.len() == size {
                        masks.push((Mask::from_gray(&one, w, h, 110), crate::kept::pack(&one)));
                        one.clear();
                    }
                }
            };
            let r = self.t.host.spawn(&sp, Some(&mut each));
            if r.is_ok_and(|r| r.rc == Some(0)) && one.is_empty() && masks.len() == n {
                for ((key, vf), (mask, packed)) in todo.iter().zip(masks) {
                    crate::kept::learned(&self.asks(self.cmd(&["-vf".into(), vf.clone()])), packed);
                    self.glyph_cache.insert(key.clone(), mask?);
                }
            }
            return Ok(());
        }
        let Ok(r) = self.t.host.spawn(&sp, None) else {
            return Ok(());
        };
        if r.rc != Some(0) || r.out.len() != n * size {
            return Ok(());
        }
        for ((key, _), data) in todo.iter().zip(r.out.chunks(size)) {
            self.glyph_cache.insert(key.clone(), Mask::from_gray(data, w, h, 110)?);
        }
        Ok(())
    }

    /// image_box(menu_id, button, path): (display width, height, storage width)
    pub fn image_box(&mut self, menu_id: &str, b: &Button, path: Option<&str>) -> Result<(i64, i64, i64)> {
        let Some(path) = path.map(str::to_string).or(b.image.clone()) else {
            // (_probe(None): ffprobe asked for, then given None)
            self.t.require(&["ffprobe"], false, false, "auto")?;
            return no_program();
        };
        let info = self.probe(&path)?;
        let (nw, nh) = (info.get("width").cloned().unwrap_or(Json::Null), info.get("height").cloned().unwrap_or(Json::Null));
        if !(nw.truthy() && nh.truthy()) {
            return oncemore(
                "ProjectError",
                format!(
                    "menu {}: button {}: cannot read {} as a picture",
                    py::repr_str(menu_id),
                    py::repr_str(&b.id),
                    basename(&path)
                ),
                vec![],
            );
        }
        let sw = if b.width.truthy() { iv(&b.width) } else { 8.max(round(nw.f() / self.sx)) };
        let dwid = 2.max(round(sw as f64 * self.sx));
        let h = 2.max(round(dwid as f64 * nh.f() / nw.f()));
        let (bx, by) = (iv(&b.x), iv(&b.y));
        if bx + sw > self.w() || by + h > self.h() {
            return oncemore(
                "ProjectError",
                format!(
                    "menu {}: image of button {} ({sw}x{h} at {},{}) runs off the {}x{} menu; make it smaller or move it",
                    py::repr_str(menu_id),
                    py::repr_str(&b.id),
                    s(&b.x),
                    s(&b.y),
                    self.w(),
                    self.h()
                ),
                vec![
                    ("code", Json::str("image_off_menu")),
                    ("params", obj(vec![("menu", Json::str(menu_id)), ("button", Json::str(&b.id))])),
                ],
            );
        }
        Ok((dwid, h, sw))
    }

    /// image_mask(menu_id, button, path): the opaque pixels of a picture
    pub fn image_mask(&mut self, menu_id: &str, b: &Button, path: Option<&str>) -> Result<Mask> {
        let path = path.map(str::to_string).or(b.image.clone());
        let (dwid, h, _) = self.image_box(menu_id, b, path.as_deref())?;
        let path = path.unwrap_or_default();
        let (w, hh) = (self.w(), self.h());
        let graph = format!(
            "[1:v]scale={dwid}:{h},format=rgba,alphaextract[a];[0:v][a]overlay={}:{},{},format=gray",
            self.dx(&b.x),
            s(&b.y),
            self.squeeze()
        );
        let cmd = self.cmd(&["-i".into(), path.clone(), "-filter_complex".into(), graph]);
        let data = self.gray(cmd, w * hh, "ffmpeg could not read a button image")?;
        let mask = Mask::from_gray(&data, w, hh, 128)?;
        if mask.bbox().is_none() {
            return oncemore(
                "ProjectError",
                format!(
                    "menu {}: image of button {} is fully transparent; use highlight \"frame\"",
                    py::repr_str(menu_id),
                    py::repr_str(&b.id)
                ),
                vec![
                    ("code", Json::str("image_transparent")),
                    ("params", obj(vec![("menu", Json::str(menu_id)), ("button", Json::str(&b.id))])),
                ],
            );
        }
        Ok(mask)
    }

    // -- turned objects ---------------------------------------------------------------

    /// pivot(menu_id, el, kind, i): (centre x, centre y, radius)
    pub(crate) fn pivot(&mut self, menu_id: &str, what: Piv) -> Result<(i64, i64, i64)> {
        let mut margin = 4i64;
        let (w, h, cx, cy): (f64, f64, f64, f64);
        match what {
            Piv::Box(x, y, ew, eh) => {
                w = ew.f() * self.sx;
                h = eh.f();
                cx = x.f() * self.sx + w / 2.0;
                cy = y.f() + h / 2.0;
            }
            Piv::El(el, i) => {
                let is_button = matches!(el, El::Button(_));
                if let El::Button(b) = el {
                    if some_text(&b.image) || (some_text(&b.highlight_image) && !b.label.truthy()) {
                        let p = if some_text(&b.image) { b.image.clone() } else { b.highlight_image.clone() };
                        let (dwid, hh, _) = self.image_box(menu_id, b, p.as_deref())?;
                        let r = (
                            round(b.x.f() * self.sx + dwid as f64 / 2.0),
                            round(b.y.f() + hh as f64 / 2.0),
                            (((dwid as f64).hypot(hh as f64) / 2.0).ceil() as i64) + margin + 4,
                        );
                        return Ok(r);
                    }
                }
                let (name, text) = match el {
                    El::Button(b) => (format!("{menu_id}.{}.label", b.id), s(&b.label)),
                    El::Text(t) => (format!("{menu_id}.text{i}"), s(&t.text)),
                };
                let Some((x0, y0, x1, y1)) = self.glyphs(&name, &text, el)?.bbox() else {
                    return oncemore(
                        "ProjectError",
                        format!("menu {}: a turned text is empty or off-screen", py::repr_str(menu_id)),
                        vec![],
                    );
                };
                let _ = is_button;
                w = (x1 - x0 + 1) as f64 * self.sx;
                h = (y1 - y0 + 1) as f64;
                cx = (x0 + x1 + 1) as f64 / 2.0 * self.sx;
                cy = (y0 + y1 + 1) as f64 / 2.0;
                let st = el.style();
                margin += (if st.outline.truthy() { iv(&st.outline_width) } else { 0 })
                    + (if st.shadow.truthy() { iv(&st.shadow_offset) } else { 0 })
                    + (if st.effects() { effects_reach(st) } else { 0 })
                    + 8;
            }
        }
        Ok((round(cx), round(cy), ((w.hypot(h) / 2.0).ceil() as i64) + margin))
    }

    /// turned_layer(source, el, pivot): (chain, x, y)
    fn turned_layer(&self, source: &str, turn: &Turn, pivot: (i64, i64, i64)) -> (String, i64, i64) {
        let (cx, cy, r) = pivot;
        let chain = format!(
            "{source},pad={}:{}:{r}:{r}:color=0x00000000,crop={}:{}:{cx}:{cy},{}",
            self.dw + 2 * r,
            self.h() + 2 * r,
            2 * r,
            2 * r,
            turn.filters("0x00000000")
        );
        (chain, cx - r, cy - r)
    }

    fn write_png(&self, path: &str, canvas: &Canvas, pal: &[[i64; 4]]) -> Result<()> {
        let data = png4::encode(canvas, &palette(pal), None, self.py312)?;
        pyos::write(path, &data)
    }

    /// turned_mask(name, el, shapes, pivot, stroke)
    fn turned_mask(&mut self, name: &str, turn: &Turn, shapes: &[Sh], pivot: (i64, i64, i64), stroke: i64) -> Result<Mask> {
        let (w, h) = (self.w(), self.h());
        let mut c = Canvas::new(w, h, 0)?;
        for sh in shapes {
            match sh {
                Sh::Mask(m) => c.blit_mask(m, 1)?,
                Sh::Fill(r) => c.fill_rect(r[0], r[1], r[2], r[3], 1)?,
                Sh::Frame(r) => c.stroke_rect(r[0], r[1], r[2], r[3], 1, stroke)?,
            }
        }
        let src = join(&self.work, &format!("{name}.turn.png"));
        self.write_png(&src, &c, &[[0, 0, 0, 255], [255, 255, 255, 255]])?;
        let (cx, cy, r) = pivot;
        let graph = format!(
            "[1:v]scale={}:{h}:flags=neighbor,format=gray,pad={}:{}:{r}:{r}:color=black,crop={}:{}:{cx}:{cy},{}[t];[0:v][t]overlay={}:{},{},format=gray",
            self.dw,
            self.dw + 2 * r,
            h + 2 * r,
            2 * r,
            2 * r,
            turn.filters("black"),
            cx - r,
            cy - r,
            self.squeeze()
        );
        let cmd = self.cmd(&["-i".into(), src, "-filter_complex".into(), graph]);
        let data = self.gray(cmd, w * h, "ffmpeg could not turn a button's highlight")?;
        Mask::from_gray(&data, w, h, 110)
    }

    // -- geometry ---------------------------------------------------------------------

    /// layout(menu, overlaps): the buttons' areas, shapes and routing
    pub fn layout(&mut self, menu: &Menu, overlaps: Option<&mut Vec<(String, String)>>) -> Result<Vec<ButtonGeom>> {
        Ok(self.layout_widths(menu, overlaps)?.0)
    }

    /// Keep the actual selected and idle widths in design pixels for the inspector.
    pub fn layout_widths(&mut self, menu: &Menu, overlaps: Option<&mut Vec<(String, String)>>) -> Result<(Vec<ButtonGeom>, (i64, i64))> {
        // (how thick they are while their button is not chosen; they follow the other width when none is given)
        let hw = iv(&menu.highlight_width);
        let idle = (menu.normal_color.truthy() && menu.normal_width.truthy()).then(|| iv(&menu.normal_width));
        // the widths, those of the theme `most` at the most
        let at = |most: i64| {
            let h = if menu.themed_width { hw.min(most) } else { hw };
            let n = idle.map_or(h, |n| if menu.themed_normal { n.min(most) } else { n });
            (h, n)
        };
        let mut most = if menu.themed_width { hw } else { 0 }.max(idle.filter(|_| menu.themed_normal).unwrap_or(0));
        while most > 3 {
            let mut found = vec![];
            let geoms = self.layout_at(menu, Some(&mut found), at(most))?;
            if found.is_empty() {
                return Ok((geoms, at(most)));
            }
            most -= 1;
        }
        Ok((self.layout_at(menu, overlaps, at(3))?, at(3)))
    }

    fn turned_button(b: &Button) -> bool {
        El::Button(b).turn().on()
    }

    /// The buttons' areas and shapes, their frames and lines `hw` thick
    fn shapes_at(&mut self, menu: &Menu, hw: i64) -> Result<Vec<ButtonGeom>> {
        let (w, h) = (self.w(), self.h());
        // (the numbers are the DVD menu's; they grow with a Blu-ray's larger frame, §532)
        let ky = self.nav_scale.1;
        let on = |n: i64| 1.max(round(n as f64 * ky));
        let (hw, out, pic, gap) = (on(hw), on(hw + 1), on(4.min(hw + 1)), on(3));
        let sx = self.sx;
        let thumbnail_frame = |t: &crate::model::Thumb| {
            let (tx, ty, tw, th) = (iv(&t.x), iv(&t.y), iv(&t.w), iv(&t.h));
            let mut frame = [tx - pic, ty - pic, tx + tw + pic, ty + th + pic];
            if menu.uniform_frames {
                // Draw the highlight directly over an existing square border
                // instead of adding a second, slightly displaced outline.
                if let Some(line) = &t.border {
                    if t.mask_image.is_none() && !matches!(t.mask.as_str(), Some("ellipse" | "rounded")) {
                        let dx = round(line.gap_x + hw as f64 / sx);
                        let dy = round(line.gap_y) + hw;
                        if tw + 2 * dx > 0 && th + 2 * dy > 0 {
                            frame = [tx - dx, ty - dy, tx + tw + dx, ty + th + dy];
                        }
                    }
                }
            }
            frame
        };
        self.measure_together(menu)?;
        let mut even: Option<(i64, i64)> = None;
        if menu.even_frames || menu.align_thumbnail_frames {
            let mut reach: Vec<(i64, i64)> = vec![];
            for b in &menu.buttons {
                if b.thumb.is_some()
                    && b.label.truthy()
                    && !some_text(&b.image)
                    && !some_text(&b.highlight_image)
                    && b.highlight.as_str() == Some("frame")
                    && !Self::turned_button(b)
                {
                    let bb = self.measure(&menu.id, b)?.bbox().unwrap();
                    reach.push((bb.1 - iv(&b.y), bb.3 - iv(&b.y)));
                }
            }
            if !reach.is_empty() {
                even = Some((reach.iter().map(|r| r.0).min().unwrap(), reach.iter().map(|r| r.1).max().unwrap()));
            }
        }
        let clampr = |x0: i64, y0: i64, x1: i64, y1: i64, m: (i64, i64)| -> [i64; 4] {
            let (mut x0, mut y0) = ((x0 - m.0).max(0), (y0 - m.1).max(0));
            let (x1, mut y1) = ((x1 + m.0).min(w - 1), (y1 + m.1).min(h - 2));
            y0 -= y0.rem_euclid(2);
            y1 += y1.rem_euclid(2);
            let _ = &mut x0;
            [x0, y0, x1, y1]
        };
        let mut geoms: Vec<ButtonGeom> = vec![];
        for b in &menu.buttons {
            let hl = b.highlight.as_str().unwrap_or("");
            if hl == "drawn" {
                let a = b.area.clone().unwrap_or(HighlightArea {
                    x: Json::Null,
                    y: Json::Null,
                    w: Json::Null,
                    h: Json::Null,
                    form: Json::Null,
                    filled: Json::Null,
                });
                let shape = area_shape(&a, hw);
                let (ax, ay, aw, ah) = (iv(&a.x), iv(&a.y), iv(&a.w), iv(&a.h));
                let (x0, mut y0) = ((ax - 2).max(0), (ay - 2).max(0));
                let (x1, mut y1) = ((ax + aw + 1).min(w - 1), (ay + ah + 1).min(h - 2));
                y0 -= y0.rem_euclid(2);
                y1 += y1.rem_euclid(2);
                geoms.push(ButtonGeom::new(&b.id, [x0, y0, x1, y1], vec![shape], &b.action, b.auto_activate));
                continue;
            }
            if some_text(&b.highlight_image) {
                let hlm = self.image_mask(&menu.id, b, b.highlight_image.as_deref())?;
                let Some(hb) = hlm.bbox() else {
                    return oncemore(
                        "ProjectError",
                        format!(
                            "menu {}: highlight picture of button {} is fully transparent",
                            py::repr_str(&menu.id),
                            py::repr_str(&b.id)
                        ),
                        vec![],
                    );
                };
                let mut body = if some_text(&b.image) {
                    let (_, hh, sw) = self.image_box(&menu.id, b, None)?;
                    let (bx, by) = (iv(&b.x), iv(&b.y));
                    (bx, by, bx + sw - 1, by + hh - 1)
                } else if b.label.truthy() {
                    self.measure(&menu.id, b)?.bbox().unwrap()
                } else {
                    hb
                };
                if let Some(t) = &b.thumb {
                    let (tx, ty, tw, th) = (iv(&t.x), iv(&t.y), iv(&t.w), iv(&t.h));
                    body = (body.0.min(tx), body.1.min(ty), body.2.max(tx + tw), body.3.max(ty + th));
                }
                let (x0, mut y0) = ((body.0.min(hb.0) - 2).max(0), (body.1.min(hb.1) - 2).max(0));
                let (x1, mut y1) = ((body.2.max(hb.2) + 2).min(w - 1), (body.3.max(hb.3) + 2).min(h - 2));
                y0 -= y0.rem_euclid(2);
                y1 += y1.rem_euclid(2);
                geoms.push(ButtonGeom::new(&b.id, [x0, y0, x1, y1], vec![Sh::Mask(hlm)], &b.action, b.auto_activate));
                continue;
            }
            if some_text(&b.image) {
                let (_, hh, sw) = self.image_box(&menu.id, b, None)?;
                let (shapes, r) = if hl == "shape" {
                    let mask = self.image_mask(&menu.id, b, None)?;
                    let bb = mask.bbox().unwrap();
                    (vec![Sh::Mask(mask)], bb)
                } else {
                    let (bx, by) = (iv(&b.x), iv(&b.y));
                    let frame = [bx - pic, by - pic, bx + sw + pic - 1, by + hh + pic - 1];
                    (vec![Sh::Frame(frame)], (frame[0], frame[1], frame[2], frame[3]))
                };
                geoms.push(ButtonGeom::new(&b.id, clampr(r.0, r.1, r.2, r.3, (2, 2)), shapes, &b.action, b.auto_activate));
                continue;
            }
            if let (Some(t), false) = (&b.thumb, b.label.truthy()) {
                let frame = thumbnail_frame(t);
                geoms.push(ButtonGeom::new(
                    &b.id,
                    clampr(frame[0], frame[1], frame[2], frame[3], (4, 4)),
                    vec![Sh::Frame(frame)],
                    &b.action,
                    b.auto_activate,
                ));
                continue;
            }
            let mask = self.measure(&menu.id, b)?;
            let (mut x0, mut y0, mut x1, mut y1) = mask.bbox().unwrap();
            // (round its text alone, the area too: its thumbnail is no part of it; §577)
            let (framed, alone) = (matches!(hl, "frame" | "text_frame"), matches!(hl, "text" | "text_frame"));
            // (letters with a colour of their own are lit apart from its lines; §581)
            let mut shapes = if framed || menu.highlight_text_color.truthy() { vec![] } else { vec![Sh::Mask(mask)] };
            if framed {
                if let (Some(ev), Some(_), false) = (even, &b.thumb, Self::turned_button(b)) {
                    y0 = iv(&b.y) + ev.0;
                    y1 = iv(&b.y) + ev.1;
                }
                (x0, y0, x1, y1) = (x0 - out, y0 - out, x1 + out, y1 + out);
                shapes.push(Sh::Frame([x0, y0, x1, y1]));
            }
            if let (Some(t), false) = (&b.thumb, alone) {
                let (ty, th) = (iv(&t.y), iv(&t.h));
                let mut frame = thumbnail_frame(t);
                if hl != "shape" {
                    // Overlapping frames used to make two stripes between
                    // the photograph and its caption. Share exactly one stroke.
                    if menu.align_thumbnail_frames && framed && !Self::turned_button(b)
                        && x0 < frame[2] && x1 > frame[0] && y1 > frame[3]
                        && y0 >= ty + th - out - pic && y0 <= frame[3] + on(12)
                    {
                        x0 = x0.min(frame[0]);
                        x1 = x1.max(frame[2]);
                        y0 = frame[3] - hw;
                        frame[0] = x0;
                        frame[2] = x1;
                        shapes[0] = Sh::Frame([x0, y0, x1, y1]);
                    }
                    shapes.push(Sh::Frame(frame));
                }
                (x0, y0) = (x0.min(frame[0]), y0.min(frame[1]));
                (x1, y1) = (x1.max(frame[2]), y1.max(frame[3]));
            } else if hl == "underline" && !b.underline {
                // (one with a line of its own lights that one, no second line; §484)
                let ul = [x0, y1 + gap, x1, y1 + gap + hw];
                shapes.push(Sh::Fill(ul));
                y1 = ul[3];
            }
            let room = if hl == "text_frame" { (2, 2) } else { (6, 4) };
            geoms.push(ButtonGeom::new(&b.id, clampr(x0, y0, x1, y1, room), shapes, &b.action, b.auto_activate));
        }
        for g in geoms.iter_mut() {
            g.stroke = hw;
        }
        if menu.highlight_text_color.truthy() || menu.buttons.iter().any(|b| b.state_colors.truthy()) {
            for (g, b) in geoms.iter_mut().zip(&menu.buttons) {
                let own = ["normal_text", "highlight_text", "select_text"].iter().any(|k| b.state_colors.get(k).is_some());
                if (own || menu.highlight_text_color.truthy()) && b.label.truthy() && !some_text(&b.image) {
                    let mut mask = self.measure(&menu.id, b)?;
                    if Self::turned_button(b) {
                        let pv = self.pivot(&menu.id, Piv::El(El::Button(b), 0))?;
                        mask = self.turned_mask(&format!("{}.{}.words", menu.id, b.id), &El::Button(b).turn(), &[Sh::Mask(mask)], pv, 1)?;
                    }
                    if let Some(bb) = mask.bbox() {
                        g.rect = around(g.rect, clampr(bb.0, bb.1, bb.2, bb.3, (2, 2)));
                    }
                    g.words = vec![Sh::Mask(mask)];
                }
            }
        }
        for (k, b) in menu.buttons.iter().enumerate().take(geoms.len()) {
            if Self::turned_button(b) && b.highlight.as_str() != Some("drawn") && (b.label.truthy() || b.thumb.is_none()) {
                let mut g = geoms[k].clone();
                self.turn_geom(menu, &mut g, b, pic)?;
                geoms[k] = g;
            }
        }
        // The permanent lines use square display pixels. Match them on
        // anamorphic DVD menus too, rounded to the nearest encoded column.
        if menu.uniform_frames {
            let dx = round(hw as f64 / self.sx).max(1);
            if dx != hw {
                for g in &mut geoms {
                    let mut parts = vec![];
                    for sh in std::mem::take(&mut g.shape) {
                        if let Sh::Frame([a, b, c, d]) = sh {
                            parts.push(Sh::Fill([a, b, c, (b + hw).min(d)]));
                            parts.push(Sh::Fill([a, (d - hw).max(b), c, d]));
                            parts.push(Sh::Fill([a, b, (a + dx).min(c), d]));
                            parts.push(Sh::Fill([(c - dx).max(a), b, c, d]));
                        } else {
                            parts.push(sh);
                        }
                    }
                    g.shape = parts;
                }
            }
        }
        Ok(geoms)
    }

    /// The buttons with their frames and lines `hw` thick, and `idle` while they are not chosen
    fn layout_at(&mut self, menu: &Menu, mut overlaps: Option<&mut Vec<(String, String)>>, (hw, idle): (i64, i64)) -> Result<Vec<ButtonGeom>> {
        let (kx, ky) = self.nav_scale;
        let mut geoms = self.shapes_at(menu, hw)?;
        if idle != hw {
            let others = self.shapes_at(menu, idle)?;
            for (g, o) in geoms.iter_mut().zip(others) {
                if o.shape != g.shape || o.shape.iter().any(|x| matches!(x, Sh::Frame(_))) {
                    g.rect = around(g.rect, o.rect);
                    g.idle = Some((o.shape, o.stroke));
                }
            }
        }
        if menu.normal_color.truthy() {
            for (g, b) in geoms.iter_mut().zip(&menu.buttons) {
                if b.hide_normal {
                    g.idle = Some((vec![], 1));
                }
            }
        }
        for i in 0..geoms.len() {
            for j in i + 1..geoms.len() {
                let (a, b) = (&geoms[i], &geoms[j]);
                if a.rect[0] < b.rect[2] && b.rect[0] < a.rect[2] && a.rect[1] < b.rect[3] && b.rect[1] < a.rect[3] {
                    if let Some(o) = overlaps.as_deref_mut() {
                        o.push((a.id.clone(), b.id.clone()));
                        continue;
                    }
                    let r = |v: &[i64; 4]| format!("({}, {}, {}, {})", v[0], v[1], v[2], v[3]);
                    return oncemore(
                        "ProjectError",
                        format!(
                            "menu {}: buttons {} and {} overlap ({} vs {}); move them apart",
                            py::repr_str(&menu.id),
                            py::repr_str(&a.id),
                            py::repr_str(&b.id),
                            r(&a.rect),
                            r(&b.rect)
                        ),
                        vec![
                            ("code", Json::str("buttons_overlap")),
                            (
                                "params",
                                obj(vec![("menu", Json::str(&menu.id)), ("a", Json::str(&a.id)), ("b", Json::str(&b.id))]),
                            ),
                        ],
                    );
                }
            }
        }
        let items: Vec<(Json, navigation::Rect, Json)> = geoms
            .iter()
            .zip(menu.buttons.iter())
            .map(|(g, b)| {
                (
                    Json::str(&g.id),
                    [g.rect[0] as f64 / kx, g.rect[1] as f64 / ky, g.rect[2] as f64 / kx, g.rect[3] as f64 / ky],
                    Json::Obj(b.nav.clone()),
                )
            })
            .collect();
        let nav = navigation::compute(&items);
        for g in geoms.iter_mut() {
            g.nav = nav.get(&g.id).cloned().unwrap_or(Json::Null);
        }
        if self.lights && menu.highlight_glow > 0.0 {
            self.give_room(&mut geoms, menu.highlight_glow * ky);
        }
        Ok(geoms)
    }

    /// The buttons' areas made wider for the light round the lit one (`wanted` lines of the frame), for all alike and
    /// no further than half way to the nearest: two areas that touch are an error on a disc (§600)
    fn give_room(&self, geoms: &mut [ButtonGeom], wanted: f64) {
        let (w, h) = (self.w(), self.h());
        let mut n = wanted;
        for (i, a) in geoms.iter().enumerate() {
            for b in &geoms[i + 1..] {
                let (a, b) = (a.rect, b.rect);
                let across = (b[0] - a[2]).max(a[0] - b[2]) as f64 * self.sx;
                let down = (b[1] - a[3]).max(a[1] - b[3]) as f64;
                // (an area's rows are even: one more may go to each side of the gap)
                n = n.min(((across - self.sx) / 2.0).max((down - 3.0) / 2.0));
            }
        }
        if n < 1.0 {
            return;
        }
        let (nx, ny) = ((n / self.sx).floor() as i64, n.floor() as i64);
        for g in geoms.iter_mut() {
            let r = g.rect;
            let (y0, y1) = ((r[1] - ny).max(0), (r[3] + ny).min(h - 2));
            g.rect = [(r[0] - nx).max(0), y0 - y0.rem_euclid(2), (r[2] + nx).min(w - 1), y1 + y1.rem_euclid(2)];
            g.light = (n / self.sx, n);
        }
    }

    /// _turn_geom: a turned button's highlight turned with it
    fn turn_geom(&mut self, menu: &Menu, g: &mut ButtonGeom, b: &Button, pic: i64) -> Result<()> {
        let (w, h) = (self.w(), self.h());
        let frame = b.thumb.as_ref().map(|t| {
            let (tx, ty, tw, th) = (iv(&t.x), iv(&t.y), iv(&t.w), iv(&t.h));
            [tx - pic, ty - pic, tx + tw + pic, ty + th + pic]
        });
        let is_frame = |sh: &Sh| matches!((sh, frame), (Sh::Frame(r), Some(f)) if *r == f);
        let body: Vec<Sh> = g.shape.iter().filter(|sh| !is_frame(sh)).cloned().collect();
        let pv = self.pivot(&menu.id, Piv::El(El::Button(b), 0))?;
        // (its letters, when they are lit apart, were turned before; there may be nothing else)
        let mask = if body.is_empty() && !g.words.is_empty() {
            Mask::default()
        } else {
            self.turned_mask(&format!("{}.{}", menu.id, b.id), &El::Button(b).turn(), &body, pv, g.stroke)?
        };
        let letters = g.words.iter().find_map(|x| if let Sh::Mask(m) = x { m.bbox() } else { None });
        let (lines, both) = (mask.bbox(), |a: (i64, i64, i64, i64), b: (i64, i64, i64, i64)| (a.0.min(b.0), a.1.min(b.1), a.2.max(b.2), a.3.max(b.3)));
        let Some((mut x0, mut y0, mut x1, mut y1)) = lines.zip(letters).map(|(a, b)| both(a, b)).or(lines).or(letters) else {
            return oncemore(
                "ProjectError",
                format!("menu {}: button {} is turned entirely off the menu", py::repr_str(&menu.id), py::repr_str(&b.id)),
                vec![],
            );
        };
        let mut shapes = if lines.is_some() { vec![Sh::Mask(mask)] } else { vec![] };
        if let Some(f) = frame {
            if g.shape.iter().any(is_frame) {
                shapes.push(Sh::Frame(f));
                (x0, y0, x1, y1) = (x0.min(f[0]), y0.min(f[1]), x1.max(f[2]), y1.max(f[3]));
            }
        }
        let (x0, mut y0) = ((x0 - 4).max(0), (y0 - 4).max(0));
        let (x1, mut y1) = ((x1 + 4).min(w - 1), (y1 + 4).min(h - 2));
        y0 -= y0.rem_euclid(2);
        y1 += y1.rem_euclid(2);
        g.rect = [x0, y0, x1, y1];
        g.shape = shapes;
        Ok(())
    }

    /// highlight_canvas(geoms, only, outline, index_of)
    pub fn highlight_canvas(&self, geoms: &[ButtonGeom], only: Option<&str>, outline: bool, index_of: &dyn Fn(&ButtonGeom) -> i64) -> Result<Canvas> {
        let mut c = Canvas::new(self.w(), self.h(), 0)?;
        for g in geoms {
            if only.is_some_and(|o| o != g.id) {
                continue;
            }
            let idx = index_of(g);
            if idx != 0 {
                for sh in &g.shape {
                    match sh {
                        Sh::Mask(m) => c.blit_mask(m, idx)?,
                        Sh::Fill(r) => c.fill_rect(r[0], r[1], r[2], r[3], idx)?,
                        Sh::Frame(r) => c.stroke_rect(r[0], r[1], r[2], r[3], idx, g.stroke)?,
                    }
                }
            }
            if outline {
                c.stroke_rect(g.rect[0], g.rect[1], g.rect[2] + 1, g.rect[3] + 1, 2, 1)?;
            }
        }
        Ok(c)
    }

    /// state_canvas(menu, geoms, state, button, every, outline)
    pub fn state_canvas(&self, menu: &Menu, geoms: &[ButtonGeom], state: &str, button: Option<&str>, every: bool, outline: bool) -> Result<Canvas> {
        let mut active: Vec<Option<String>> = vec![];
        if state == "highlight" || state == "select" {
            if every {
                active = geoms.iter().map(|g| Some(g.id.clone())).collect();
            } else {
                active = vec![button.map(str::to_string)];
            }
        }
        let local = menu.buttons.iter().any(|b| b.state_colors.truthy());
        let (_, inks, lamps) = self.state_inks(menu, geoms, state)?;
        let mut c = Canvas::new(self.w(), self.h(), 0)?;
        for (i, g) in geoms.iter().enumerate() {
            let chosen = active.contains(&Some(g.id.clone()));
            let ink = inks[i];
            if chosen {
                lights::draw(&mut c, &g.shape, g.stroke, ink[0])?;
                lights::draw(&mut c, &g.words, 1, ink[1])?;
                if g.light.1 > 0.0 {
                    let source = if g.shape.is_empty() { ink[1] } else { ink[0] } as u8;
                    if let Some(ramp) = lamps.get(&source) {
                        lights::shine(&mut c, g, source, ramp);
                    }
                }
            } else if state != "none" && (menu.normal_color.truthy() || local) {
                lights::draw_idle(&mut c, g, ink[2])?;
                if ink[3] != 0 {
                    lights::draw(&mut c, &g.words, 1, ink[3])?;
                }
            }
            if outline {
                c.stroke_rect(g.rect[0], g.rect[1], g.rect[2] + 1, g.rect[3] + 1, 2, 1)?;
            }
        }
        Ok(c)
    }

    /// The colours of state_canvas in this state: nothing, a chosen button's frames and lines, the buttons' areas,
    /// the frames of the others, and a chosen button's letters where they have a colour of their own (§581)
    pub fn state_palette(&self, menu: &Menu, geoms: &[ButtonGeom], state: &str) -> Result<Vec<[i64; 4]>> {
        Ok(self.state_inks(menu, geoms, state)?.0)
    }

    // Reserve every exact button colour before allocating any shades for glow.
    // The same order is needed when just one button is chosen in the simulator.
    fn state_inks(&self, menu: &Menu, geoms: &[ButtonGeom], state: &str) -> Result<(Vec<[i64; 4]>, Vec<[i64; 4]>, lights::Ramps)> {
        let mut palette = self.base_palette(menu, geoms, state)?;
        let local = menu.buttons.iter().any(|b| b.state_colors.truthy());
        let mut inks = Vec::with_capacity(geoms.len());
        let mut sources = vec![];
        for (i, g) in geoms.iter().enumerate() {
            let ink = if local { self.button_inks(menu, i, state, &mut palette)? } else { [1, 4, 3, 0] };
            if g.light.1 > 0.0 && matches!(state, "highlight" | "select") {
                let source = if g.shape.is_empty() { ink[1] } else { ink[0] } as u8;
                if source != 0 && !sources.contains(&source) {
                    sources.push(source);
                }
            }
            inks.push(ink);
        }
        let ramps = lights::ramps(&mut palette, &sources);
        Ok((palette, inks, ramps))
    }

    // Assign in menu order, independent of the focused button. Thus the same
    // palette serves every overlay of the simulator and the whole Web page.
    fn button_inks(&self, menu: &Menu, i: usize, state: &str, palette: &mut Vec<[i64; 4]>) -> Result<[i64; 4]> {
        let mut ink = [1, if menu.highlight_text_color.truthy() { 4 } else { 0 }, 3, 0];
        let Some(b) = menu.buttons.get(i).filter(|b| b.state_colors.truthy()) else { return Ok(ink) };
        let keys = match state {
            "highlight" => ["highlight_frame", "highlight_text", "normal_frame", "normal_text"],
            "select" => ["select_frame", "select_text", "normal_frame", "normal_text"],
            _ => ["", "", "normal_frame", "normal_text"],
        };
        for (idx, key) in keys.iter().enumerate() {
            if let Some(value) = b.state_colors.get(key) {
                let c = parse_color(value)?;
                let index = if let Some(pos) = palette.iter().position(|&v| v == c) {
                    pos
                } else {
                    if palette.len() >= 256 {
                        return raise("ValueError", "too many button colours in the menu overlay (256 at most)");
                    }
                    palette.push(c);
                    palette.len() - 1
                };
                ink[idx] = index as i64;
            }
        }
        Ok(ink)
    }

    fn base_palette(&self, menu: &Menu, geoms: &[ButtonGeom], state: &str) -> Result<Vec<[i64; 4]>> {
        let or_clear = |c: &Json| if c.truthy() { c.clone() } else { Json::str("#00000000") };
        let l = lights::lit(menu, geoms)?;
        let (line, words) = match state {
            "highlight" => (l.line, l.words),
            "select" => (l.line_on, l.words_on),
            _ => (Json::Null, Json::Null),
        };
        let mut out = vec![[0, 0, 0, 0], parse_color(&or_clear(&line))?, [0, 255, 255, 255], parse_color(&or_clear(&menu.normal_color))?];
        if menu.highlight_text_color.truthy() {
            out.push(parse_color(&or_clear(&words))?);
        }
        Ok(out)
    }

    /// The kinds of the pixels of a DVD menu's highlight (lights.rs; §581)
    pub fn dvd_canvas(&self, menu: &Menu, geoms: &[ButtonGeom]) -> Result<Canvas> {
        let of = |state: &str| self.state_canvas(menu, geoms, state, None, true, false);
        Ok(lights::dvd_kinds(&of("normal")?, of("highlight")?,
            menu.normal_color.truthy() && menu.buttons.iter().any(|b| b.hide_normal)))
    }


    // -- rendering ------------------------------------------------------------------------

    /// _probe(path): encode.probe, once a path
    pub fn probe(&mut self, path: &str) -> Result<Json> {
        if let Some((_, v)) = self.probe_cache.iter().find(|(p, _)| p == path) {
            return Ok(v.clone());
        }
        let mut cc = NoCc;
        let v = Encoder::new(&mut *self.t, &mut cc, &mut self.caches).probe(path)?;
        self.probe_cache.push((path.to_string(), v.clone()));
        Ok(v)
    }

    fn probe_json(&mut self, path: &Json) -> Result<Json> {
        self.probe(&path.to_str())
    }

    pub(crate) fn encoder<T>(&mut self, f: impl FnOnce(&mut Encoder) -> Result<T>) -> Result<T> {
        let mut cc = NoCc;
        let mut e = Encoder::new(&mut *self.t, &mut cc, &mut self.caches);
        f(&mut e)
    }

    fn thumbnails(&mut self, menu: &Menu) -> Result<Vec<Overlay>> {
        let mut out = vec![];
        for b in &menu.buttons {
            let Some(t) = &b.thumb else { continue };
            let Some(ti) = self.p.titles.iter().position(|x| x.id == t.title_id) else {
                return raise("AttributeError", "'NoneType' object has no attribute 'clips'");
            };
            if self.p.titles[ti].clips.iter().any(|c| c.duration.is_none()) {
                let mut title = self.p.titles[ti].clone();
                let fps = self.p.disc.fps();
                let r = crate::clips::resolve(&mut title, fps, &mut |p| self.probe_json(p));
                self.p.titles[ti] = title;
                r?;
            }
            let title = self.p.titles[ti].clone();
            let et = ETitle::from_json(&title.to_json());
            let mut fit = encode::title_fit(&et);
            let disc = edisc(&self.p.disc, title.aspect.as_deref());
            let (mut source, mut at) = source_at(&title, t.time);
            if let Some(slide) = slide_at(&title, t.time) {
                let show = title.slideshow.as_ref().unwrap();
                (source, at) = (slide.image.clone(), 0.0);
                fit.fill = (if slide.fit.truthy() { &slide.fit } else { &show.fit }).as_str() == Some("fill");
                fit.pad_color = encode::pad_color(show.background_color.as_str());
            }
            let source = opt_path(&source);
            let look = look_at(&title, t.time);
            let info = self.probe(&source)?;
            let size = ((round(iv(&t.w) as f64 * self.sx / 2.0)) * 2, iv(&t.h));
            let path = join(&self.work, &format!("{}.{}.thumb.png", menu.id, b.id));
            let log = join(&self.logs, &format!("thumb-{}-{}.log", menu.id, b.id));
            if !info.get("has_video").is_some_and(Json::truthy) && info.get("has_audio").is_some_and(Json::truthy) {
                if some_text(&title.picture) {
                    let pp = title.picture.clone().unwrap();
                    let pic = self.probe(&pp)?;
                    self.encoder(|e| e.extract_thumbnail(&pp, &pic, &disc, 0.0, size, &path, &log, Some(&fit), &title.look))?;
                } else {
                    let c = Canvas::new(size.0, size.1, 0)?;
                    self.write_png(&path, &c, &[[0, 0, 0, 255]])?;
                }
                out.push(self.masked(menu, b, &path, size)?);
                out.extend(self.thumb_line(menu, b, size)?);
                continue;
            }
            if t.animated && some_text(&menu.background_video) {
                let (w, h) = size;
                let dur0 = info.get("duration").filter(|d| d.truthy()).map_or(at + 1.0, Json::f);
                let start = py::max2(0.0, py::min2(at, dur0 - 1.0));
                let (num, den) = self.p.disc.fps();
                let dur = self.menu_duration(menu)?;
                let o = FitOpts { fps: false, fill: fit.fill, pad_color: fit.pad_color.clone(), tone_map: fit.tone_map, look: look.clone(), ..Default::default() };
                let mut vf = encode::fit_filter(self.t, &info, &disc, &o)?
                    + &format!(
                        ",scale=iw*sar:ih,setsar=1,scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={num}/{den},tpad=stop_mode=clone:stop_duration={}",
                        fixed(dur, 3)
                    );
                if matches!(t.mask.as_str(), Some("rounded") | Some("ellipse")) {
                    vf += &format!(",{}", mask_filter(&t.mask, w, h));
                }
                let mut o = ov(&source, self.dx(&t.x).to_string(), s(&t.y), Some(vf));
                o.opts = vec!["-ss".into(), fixed(start, 3), "-t".into(), fixed(dur, 3)];
                out.push(o);
                out.extend(self.thumb_line(menu, b, size)?);
                continue;
            }
            self.encoder(|e| e.extract_thumbnail(&source, &info, &disc, at, size, &path, &log, Some(&fit), &look))?;
            out.push(self.masked(menu, b, &path, size)?);
            out.extend(self.thumb_line(menu, b, size)?);
        }
        Ok(out)
    }

    /// The line round a thumbnail (`border`), laid over it: round its shape,
    /// or round its rectangle where that shape is a picture's (§579).
    fn thumb_line(&mut self, menu: &Menu, b: &Button, (w, h): (i64, i64)) -> Result<Option<Overlay>> {
        let t = b.thumb.as_ref().unwrap();
        let Some(l) = &t.border else { return Ok(None) };
        let thick = l.thick();
        let side = |at: i64, long: i64, gap: f64| {
            let (a, b) = (round(at as f64 - gap), round((at + long) as f64 + gap));
            if b < a { ((a + b) / 2, 0) } else { (a, b - a) }
        };
        let ((x, iw), (y, ih)) = (side(self.dx(&t.x), w, l.gap_x * self.sx), side(iv(&t.y), h, l.gap_y));
        let gap = (l.gap_x * self.sx).min(l.gap_y);
        let edge = match t.mask.as_str() {
            _ if some_text(&t.mask_image) => Edge::Square,
            Some("ellipse") => Edge::Ellipse,
            Some("rounded") => Edge::Rounded((1.max(round(w.min(h) as f64 * 0.15)) as f64 + gap).max(0.0) + thick as f64),
            _ => Edge::Square,
        };
        // (a round picture is cut at whole pixels: the line reaches one in over it, or the menu showed between them)
        let inner = thick as f64 + if edge != Edge::Square && gap == 0.0 { 1.0 } else { 0.0 };
        let path = join(&self.work, &format!("{}.{}.line.pam", menu.id, b.id));
        let size = ((iw + 2 * thick) as usize, (ih + 2 * thick) as usize);
        pyos::write(&path, &crate::lines::pam(size, edge, inner, Some(crate::lines::colour(l)?), None, &|_, _| 1.0))?;
        Ok(Some(ov(&path, (x - thick).to_string(), (y - thick).to_string(), None)))
    }

    fn masked(&mut self, menu: &Menu, b: &Button, path: &str, size: (i64, i64)) -> Result<Overlay> {
        let t = b.thumb.as_ref().unwrap();
        let (x, y) = (self.dx(&t.x).to_string(), s(&t.y));
        if some_text(&t.mask_image) {
            let out = join(&self.work, &format!("{}.{}.thumb-masked.png", menu.id, b.id));
            let (w, h) = size;
            let cmd: Vec<String> = vec![
                self.ff(),
                "-hide_banner".into(),
                "-nostdin".into(),
                "-y".into(),
                "-i".into(),
                path.into(),
                "-i".into(),
                t.mask_image.clone().unwrap(),
                "-filter_complex".into(),
                format!("[1:v]scale={w}:{h},format=rgba,alphaextract[m];[0:v]scale={w}:{h},format=rgba[t];[t][m]alphamerge[o]"),
                "-map".into(),
                "[o]".into(),
                "-frames:v".into(),
                "1".into(),
                "-update".into(),
                "1".into(),
                out.clone(),
            ];
            self.run(
                &cmd,
                RunOpts {
                    log: Some(join(&self.logs, &format!("thumb-{}-{}-mask.log", menu.id, b.id))),
                    what: Some("ffmpeg (thumbnail mask)".into()),
                    ..Default::default()
                },
            )?;
            return Ok(ov(&out, x, y, None));
        }
        if matches!(t.mask.as_str(), Some("rounded") | Some("ellipse")) {
            return Ok(ov(path, x, y, Some(mask_filter(&t.mask, size.0, size.1))));
        }
        Ok(ov(path, x, y, None))
    }

    /// The background whose edges go out (`background_adjust.fade`): the
    /// background colour over them, a ramp of the frame's size (§494)
    fn background_edges(&mut self, menu: &Menu) -> Result<Option<String>> {
        let Some(a) = menu.background_adjust.clone().filter(crate::model::Adjust::fades) else { return Ok(None) };
        let pic = if some_text(&menu.background_video) { menu.background_video.clone() } else { menu.background.clone() };
        let Some(pic) = pic.filter(|p| !p.is_empty()) else { return Ok(None) };
        let info = self.probe(&pic)?;
        let side = |k: &str, part: Option<&Json>| info.get(k).map_or(0.0, Json::f) * part.map_or(1.0, Json::f);
        let (iw, ih) = (
            side("width", a.crop.as_ref().and_then(|c| c.get(2))),
            side("height", a.crop.as_ref().and_then(|c| c.get(3))),
        );
        let (w, h) = (self.dw as f64, self.h() as f64);
        // (the picture inside the frame, as scale and pad put it)
        let k = if iw > 0.0 && ih > 0.0 { py::min2(w / iw, h / ih) } else { 1.0 };
        let (pw, ph) = if iw > 0.0 && ih > 0.0 { (iw * k / w, ih * k / h) } else { (1.0, 1.0) };
        let file = format!("{}.edges.pam", menu.id);
        let px = crate::fades::pam(self.dw as usize, self.h() as usize, parse_color(&menu.background_color)?, &|x, y| {
            1.0 - crate::fades::edge(&a.fade, ((x - 0.5) / pw + 0.5).clamp(0.0, 1.0), ((y - 0.5) / ph + 0.5).clamp(0.0, 1.0))
        });
        pyos::write(&join(&self.work, &file), &px)?;
        Ok(Some(file))
    }

    /// A picture on the menu whose edges go out: made once at its size, a PNG (§494)
    fn soft_edges(&mut self, menu: &Menu, i: usize, p: &crate::model::Picture, w: i64) -> Result<String> {
        let a = p.adjust.clone().expect("an adjusted picture");
        let h = iv(&p.h).max(1);
        let mask = join(&self.work, &format!("{}.image{i}.pgm", menu.id));
        pyos::write(&mask, &crate::fades::pgm(w as usize, h as usize, &|x, y| crate::fades::edge(&a.fade, x, y)))?;
        let out = join(&self.work, &format!("{}.image{i}.png", menu.id));
        let graph = format!(
            "[0:v]{}scale={w}:{h}{},format=rgba,split[c][k];[k]alphaextract[a];[1:v]format=gray[m];[a][m]blend=all_mode=multiply[b];[c][b]alphamerge[o]",
            adjust_filter(Some(&a), ","),
            blur_filter(Some(&a))
        );
        let mut cmd: Vec<String> = vec![self.ff(), "-hide_banner".into(), "-nostdin".into(), "-y".into(), "-i".into(), opt_path(&p.file)];
        cmd.extend(["-i".to_string(), mask, "-filter_complex".into(), graph, "-map".into(), "[o]".into(), "-frames:v".into(), "1".into()]);
        cmd.extend(["-update".to_string(), "1".into(), out.clone()]);
        self.run(
            &cmd,
            RunOpts {
                log: Some(join(&self.logs, &format!("menu-{}-image{i}.log", menu.id))),
                what: Some("ffmpeg (a picture's edges)".into()),
                ..Default::default()
            },
        )?;
        Ok(out)
    }

    /// `encode::untagged` of a file that a menu shows; nothing for a still picture (which is not asked for)
    fn untagged(&mut self, path: &str) -> &'static str {
        if crate::contract::as_1_6() || crate::build::is_image(path) {
            return "";
        }
        self.probe(path).map_or("", |i| encode::untagged(&i))
    }

    /// compose(menu, transparent, animate): ffmpeg's inputs and filter graph
    pub fn compose(&mut self, menu: &Menu, transparent: bool, animate: bool) -> Result<(Vec<String>, String)> {
        let h = self.h();
        let mut inputs: Vec<String> = vec![];
        let (num, den) = self.p.disc.fps();
        let moving = animate && animated(menu);
        let dur = if moving { Some(self.menu_duration(menu)?) } else { None };
        let d3 = dur.map(|d| fixed(d, 3)).unwrap_or_default();
        let lp: Vec<String> = if moving {
            vec!["-loop".into(), "1".into(), "-framerate".into(), format!("{num}/{den}"), "-t".into(), d3.clone()]
        } else {
            vec![]
        };
        let strs = |v: &[&str]| v.iter().map(|x| x.to_string()).collect::<Vec<String>>();
        let bg;
        if transparent {
            inputs.extend(strs(&["-f", "lavfi", "-i"]));
            inputs.push(format!("color=c=black@0.0:s={}x{h}:d=1,format=rgba", self.dw));
            bg = "[0:v]format=rgba".to_string();
        } else if some_text(&menu.background_video) {
            inputs.push("-i".into());
            inputs.push(menu.background_video.clone().unwrap());
            let md = self.menu_duration(menu)?;
            let colours = self.untagged(menu.background_video.as_deref().unwrap());
            bg = format!(
                "[0:v]{colours}fps={num}/{den},tpad=stop_mode=clone:stop_duration={},{}scale={}:{h}:force_original_aspect_ratio=decrease{},pad={}:{h}:(ow-iw)/2:(oh-ih)/2:color={},setsar=1,format=rgb24",
                fixed(md, 3),
                adjust_filter(menu.background_adjust.as_ref(), ","),
                self.dw,
                blur_filter(menu.background_adjust.as_ref()),
                self.dw,
                hex(&menu.background_color)?
            );
        } else if some_text(&menu.background) {
            inputs.extend(lp.clone());
            inputs.push("-i".into());
            inputs.push(menu.background.clone().unwrap());
            let colours = self.untagged(menu.background.as_deref().unwrap());
            bg = format!(
                "[0:v]{colours}{}scale={}:{h}:force_original_aspect_ratio=decrease{},pad={}:{h}:(ow-iw)/2:(oh-ih)/2:color={},setsar=1,format=rgb24",
                adjust_filter(menu.background_adjust.as_ref(), ","),
                self.dw,
                blur_filter(menu.background_adjust.as_ref()),
                self.dw,
                hex(&menu.background_color)?
            );
        } else {
            let length = if moving { format!("r={num}/{den}:d={d3}") } else { "d=1".into() };
            inputs.extend(strs(&["-f", "lavfi", "-i"]));
            inputs.push(format!("color=c={}:s={}x{h}:{length}", hex(&menu.background_color)?, self.dw));
            bg = "[0:v]format=rgb24".into();
        }
        let mut chains = vec![bg + "[bg0]"];
        let mut cur = "bg0".to_string();
        let shape_turn = |sh: &crate::model::Shape| Turn { rotate: sh.rotate, flip: sh.flip.clone() };
        // (ramps the engine writes itself, inputs 1 on; none without a fade: §494)
        let mut ramps: Vec<String> = vec![];
        if !transparent {
            if let Some(file) = self.background_edges(menu)? {
                ramps.push(file);
                chains.push(format!("[{cur}][1:v]overlay=0:0:format=rgb[bgf]"));
                cur = "bgf".into();
            }
        }
        let lined = |x: &crate::model::Shape| x.border.is_some() || !x.filled;
        let mut foreground = vec![];
        if menu.shapes.iter().any(|x| x.above_images || x.fade.is_some() || shape_turn(x).on() || lined(x)) || (!menu.shapes.is_empty() && transparent) {
            for (k, sh) in menu.shapes.iter().enumerate() {
                let (w, hh) = (1.max(self.dx(&sh.w)), s(&sh.h));
                let (mut x, mut y, mut turn) = (self.dx(&sh.x).to_string(), s(&sh.y), String::new());
                let tr = shape_turn(sh);
                if tr.on() {
                    let (cx, cy, r) = self.pivot(&menu.id, Piv::Box(&sh.x, &sh.y, &sh.w, &sh.h))?;
                    turn = format!(",pad={}:{}:(ow-iw)/2:(oh-ih)/2:color=0x00000000,{}", 2 * r, 2 * r, tr.filters("0x00000000"));
                    x = (cx - r).to_string();
                    y = (cy - r).to_string();
                }
                let mut how = placed(&x, &y);
                if sh.fade.is_some() || lined(sh) {
                    let file = format!("{}.shape{k}.pam", menu.id);
                    let keep = |fx: f64, fy: f64| sh.fade.as_ref().map_or(1.0, |(to, hold)| crate::fades::left(to, *hold, fx, fy));
                    let size = (w as usize, iv(&sh.h).max(1) as usize);
                    let px = if lined(sh) {
                        let line = sh.border.as_ref().map(crate::lines::colour).transpose()?;
                        let fill = if sh.filled { Some(parse_color(&sh.color)?) } else { None };
                        crate::lines::pam(size, Edge::Square, sh.border.as_ref().map_or(0, |l| l.thick()) as f64, line, fill, &keep)
                    } else {
                        crate::fades::pam(size.0, size.1, parse_color(&sh.color)?, &keep)
                    };
                    pyos::write(&join(&self.work, &file), &px)?;
                    ramps.push(file);
                    chains.push(format!("[{}:v]format=rgba{turn}[shape{k}]", ramps.len()));
                    how = ":format=rgb";
                } else {
                    chains.push(format!("color=c={}:s={w}x{hh}:d=1,format=rgba{turn}[shape{k}]", hex(&sh.color)?));
                }
                let overlay = format!("[shape{k}]overlay={x}:{y}{how}[shp{k}]");
                if sh.above_images {
                    foreground.push((k, overlay));
                } else {
                    chains.push(format!("[{cur}]{overlay}"));
                    cur = format!("shp{k}");
                }
            }
        } else if !menu.shapes.is_empty() {
            let mut boxes = vec![];
            for sh in &menu.shapes {
                boxes.push(format!(
                    "drawbox=x={}:y={}:w={}:h={}:color={}:t=fill",
                    self.dx(&sh.x),
                    s(&sh.y),
                    1.max(self.dx(&sh.w)),
                    s(&sh.h),
                    hex(&sh.color)?
                ));
            }
            chains.push(format!("[{cur}]{}[shp]", boxes.join(",")));
            cur = "shp".into();
        }
        for r in &ramps {
            inputs.extend(["-i".to_string(), r.clone()]);
        }
        let mut overlays: Vec<Overlay> = vec![];
        for (pi, p) in menu.images.iter().enumerate() {
            let fade = if p.opacity.f() < 1.0 { format!(",colorchannelmixer=aa={}", fixed(p.opacity.f(), 3)) } else { String::new() };
            let (w, hh) = (1.max(self.dx(&p.w)), s(&p.h));
            let a = if moving { p.animate.as_ref() } else { None };
            let grow = match a {
                Some(a) if a.scale != 1.0 => format!(",{}", growing(a)),
                _ => String::new(),
            };
            let soft = p.adjust.as_ref().is_some_and(crate::model::Adjust::fades);
            let colours = self.untagged(&opt_path(&p.file));
            let pre = if soft {
                format!("format=rgba{grow}{fade}")
            } else {
                format!("{colours}{}scale={w}:{hh}{},format=rgba{grow}{fade}", adjust_filter(p.adjust.as_ref(), ","), blur_filter(p.adjust.as_ref()))
            };
            let turn = Turn { rotate: p.rotate, flip: p.flip.clone() };
            let file = if soft { self.soft_edges(menu, pi, p, w)? } else { opt_path(&p.file) };
            let mut entry = if turn.on() {
                let (cx, cy, r) = self.pivot(&menu.id, Piv::Box(&p.x, &p.y, &p.w, &p.h))?;
                ov(
                    &file,
                    (cx - r).to_string(),
                    (cy - r).to_string(),
                    Some(format!("{pre},pad={}:{}:(ow-iw)/2:(oh-ih)/2:color=0x00000000,{}", 2 * r, 2 * r, turn.filters("0x00000000"))),
                )
            } else {
                ov(&file, self.dx(&p.x).to_string(), s(&p.y), Some(pre))
            };
            if let Some(a) = a {
                if let Some(keys) = a.keys.as_ref().filter(|k| !k.is_empty()) {
                    let kfade = self.key_fade(&format!("colorchannelmixer@{}_im{}", menu.id, overlays.len()), keys)?;
                    let pre = entry.pre.take().unwrap_or_default() + &kfade;
                    entry.x = format!("'{}+{}'", entry.x, keyed(keys, 1, self.sx));
                    entry.y = format!("'{}+{}'", entry.y, keyed(keys, 2, 1.0));
                    entry.pre = Some(pre);
                    entry.opts = lp.clone();
                } else {
                    let mut pre = entry.pre.take().unwrap_or_default();
                    if a.fade {
                        pre += &format!(",fade=t=in:st={}:d={}:alpha=1", fixed(a.start, 3), fixed(a.duration, 3));
                    }
                    entry.x = format!("'{}+{}*(1-{})'", entry.x, round(a.dx.f() * self.sx), progress(a, "t"));
                    entry.y = format!("'{}+{}*(1-{})'", entry.y, s(&a.dy), progress(a, "t"));
                    entry.pre = Some(pre);
                    entry.opts = lp.clone();
                }
            }
            overlays.push(entry);
        }
        overlays.extend(self.thumbnails(menu)?);
        for b in &menu.buttons {
            if some_text(&b.image) {
                let (dwid, hh, _) = self.image_box(&menu.id, b, None)?;
                let pre = format!("scale={dwid}:{hh},format=rgba");
                let turn = El::Button(b).turn();
                let path = b.image.clone().unwrap();
                overlays.push(if turn.on() {
                    let (cx, cy, r) = self.pivot(&menu.id, Piv::El(El::Button(b), 0))?;
                    ov(
                        &path,
                        (cx - r).to_string(),
                        (cy - r).to_string(),
                        Some(format!("{pre},pad={}:{}:(ow-iw)/2:(oh-ih)/2:color=0x00000000,{}", 2 * r, 2 * r, turn.filters("0x00000000"))),
                    )
                } else {
                    ov(&path, self.dx(&b.x).to_string(), s(&b.y), Some(pre))
                });
            }
        }
        for (i, o) in overlays.iter().enumerate() {
            let i = i + 1 + ramps.len();
            inputs.extend(o.opts.iter().cloned());
            inputs.push("-i".into());
            inputs.push(o.path.clone());
            let mut src = format!("[{i}:v]");
            if let Some(pre) = o.pre.as_ref().filter(|p| !p.is_empty()) {
                chains.push(format!("{src}{pre}[im{i}]"));
                src = format!("[im{i}]");
            }
            chains.push(format!("[{cur}]{src}overlay={}:{}{}[bg{i}]", o.x, o.y, placed(&o.x, &o.y)));
            cur = format!("bg{i}");
        }
        for (k, overlay) in foreground {
            chains.push(format!("[{cur}]{overlay}"));
            cur = format!("shp{k}");
        }
        let mut draws: Vec<String> = vec![];
        // (each a source of the frame's size with the words on nothing)
        let mut turned: Vec<(String, Turn, (i64, i64, i64))> = vec![];
        let mut coming: Vec<(String, &Animate, Option<(i64, i64, i64)>, Turn)> = vec![];
        let alone = format!("color=c=0x00000000:s={}x{h}:d=1,format=rgba,", self.dw);
        let playing = format!("color=c=0x00000000:s={}x{h}:r={num}/{den}:d={d3},format=rgba,", self.dw);
        for (i, t) in menu.texts.iter().enumerate() {
            let tf = self.textfile(&format!("{}.text{i}.txt", menu.id), &s(&t.text))?;
            let turn = El::Text(t).turn();
            let comes = moving && t.animate.is_some();
            let text = if t.style.effects() {
                let Some(d) = self.lettering(&tf, &t.x, &t.y, iv(&t.size), &t.color, El::Text(t))? else { continue };
                if !comes && !turn.on() {
                    self.lay(&d, &mut draws, &mut inputs, &mut chains, &mut cur);
                    continue;
                }
                self.source(&d, if comes { &lp } else { &[] }, &mut inputs)
            } else {
                let text = self.drawtext(&tf, &t.x, &t.y, iv(&t.size), &t.color, El::Text(t), true)?;
                if !comes && !turn.on() {
                    draws.push(text);
                    continue;
                }
                format!("{}{text}", if comes { &playing } else { &alone })
            };
            let pv = if turn.on() { Some(self.pivot(&menu.id, Piv::El(El::Text(t), i))?) } else { None };
            match (pv, &t.animate) {
                (pv, Some(a)) if comes => coming.push((text, a, pv, turn)),
                (Some(pv), _) => turned.push((text, turn, pv)),
                _ => {}
            }
        }
        for b in &menu.buttons {
            if some_text(&b.image) || !b.label.truthy() {
                continue;
            }
            let tf = self.textfile(&format!("{}.{}.label.txt", menu.id, b.id), &s(&b.label))?;
            let turn = El::Button(b).turn();
            let text = if b.style.effects() {
                let Some(d) = self.lettering(&tf, &b.x, &b.y, iv(&b.size), &b.color, El::Button(b))? else { continue };
                if !turn.on() {
                    self.lay(&d, &mut draws, &mut inputs, &mut chains, &mut cur);
                    continue;
                }
                self.source(&d, &[], &mut inputs)
            } else {
                let text = self.drawtext(&tf, &b.x, &b.y, iv(&b.size), &b.color, El::Button(b), true)?;
                if !turn.on() {
                    draws.push(text);
                    continue;
                }
                format!("{alone}{text}")
            };
            let pv = self.pivot(&menu.id, Piv::El(El::Button(b), 0))?;
            turned.push((text, turn, pv));
        }
        if !draws.is_empty() {
            chains.push(format!("[{cur}]{}[txt]", draws.join(",")));
            cur = "txt".into();
        }
        for (k, (text, turn, pv)) in turned.iter().enumerate() {
            let (chain, x, y) = self.turned_layer(text, turn, *pv);
            chains.push(format!("{chain}[turn{k}]"));
            chains.push(format!("[{cur}][turn{k}]overlay={x}:{y}{}[tl{k}]", placed(&x.to_string(), &y.to_string())));
            cur = format!("tl{k}");
        }
        for (k, (text, a, pv, turn)) in coming.iter().enumerate() {
            let (mut chain, x, y) = match pv {
                Some(pv) => self.turned_layer(text, turn, *pv),
                None => (text.clone(), 0, 0),
            };
            if let Some(keys) = a.keys.as_ref().filter(|k| !k.is_empty()) {
                chain += &self.key_fade(&format!("colorchannelmixer@{}_tx{k}", menu.id), keys)?;
                chains.push(format!("{chain}[come{k}]"));
                chains.push(format!(
                    "[{cur}][come{k}]overlay=x='{x}+{}':y='{y}+{}'{}[cm{k}]",
                    keyed(keys, 1, self.sx),
                    keyed(keys, 2, 1.0),
                    placed(&x.to_string(), &y.to_string())
                ));
                cur = format!("cm{k}");
                continue;
            }
            if a.fade {
                chain += &format!(",fade=t=in:st={}:d={}:alpha=1", fixed(a.start, 3), fixed(a.duration, 3));
            }
            chains.push(format!("{chain}[come{k}]"));
            chains.push(format!(
                "[{cur}][come{k}]overlay=x='{x}+{}*(1-{})':y='{y}+{}*(1-{})'{}[cm{k}]",
                round(a.dx.f() * self.sx),
                progress(a, "t"),
                s(&a.dy),
                progress(a, "t"),
                placed(&x.to_string(), &y.to_string())
            ));
            cur = format!("cm{k}");
        }
        chains.push(format!("[{cur}]{}[out]", self.squeeze()));
        Ok((inputs, chains.join(";")))
    }

    /// The letters of a text or a button whose style has effects, with what lies under them, as a picture in the
    /// work folder; None when no letter is on the menu (§600)
    fn lettering(&mut self, tf: &str, x: &Json, y: &Json, size: i64, color: &Json, el: El) -> Result<Option<Lettered>> {
        let white = Json::str("#FFFFFF");
        let st = el.style().clone();
        let letters = self.drawtext(tf, x, y, size, &white, el, false)?;
        let ink = self.render_gray(&letters)?;
        let edge = if st.outline.truthy() {
            // (as drawtext draws it, white and with no shadow of its own)
            let plain = crate::model::Style { outline: white.clone(), shadow: Json::Null, ..st.clone() };
            let filter = match el {
                El::Text(t) => self.drawtext(tf, x, y, size, &white, El::Text(&Text { style: plain, ..t.clone() }), true)?,
                El::Button(b) => self.drawtext(tf, x, y, size, &white, El::Button(&Button { style: plain, ..b.clone() }), true)?,
            };
            Some((self.render_gray(&filter)?, parse_color(&st.outline)?))
        } else {
            None
        };
        let colors = if st.gradient.is_empty() { vec![color.clone()] } else { st.gradient.iter().map(|c| Json::str(c)).collect() };
        let colors = colors.iter().map(parse_color).collect::<Result<Vec<_>>>()?;
        let tops = if colors.len() < 2 || el.vertical() { vec![0] } else { self.line_tops(tf, iv(y), size, el)? };
        let t = crate::textfx::Lettering {
            size: (self.dw as usize, self.h() as usize),
            edge: edge.as_ref().map(|(m, c)| (m.as_slice(), *c)),
            shadow: if st.shadow.truthy() { Some((parse_color(&st.shadow)?, iv(&st.shadow_offset), st.shadow_blur)) } else { None },
            glow: match &st.glow {
                Some(g) => Some((parse_color(&Json::str(&g.color))?, g.size, g.strength)),
                None => None,
            },
            colors,
            lines: crate::textfx::line_rows(&ink, self.dw as usize, &tops),
            ink: &ink,
        };
        let Some(d) = crate::textfx::draw(&t) else { return Ok(None) };
        let file = format!("{}.pam", splitext(tf).0);
        pyos::write(&join(&self.work, &file), &d.pam)?;
        Ok(Some(Lettered { file, x: d.x, y: d.y }))
    }

    /// Where each line of a text may begin: as far over its baseline as letters go
    fn line_tops(&mut self, tf: &str, y: i64, size: i64, el: El) -> Result<Vec<i64>> {
        let tf = self.wrapped(tf, size, el)?;
        let text = self.read(&tf)?;
        let n = text.split('\n').count() as i64;
        if n < 2 {
            return Ok(vec![y]);
        }
        let font = self.font_for(el)?;
        let (ascent, pitch) = self.line_metrics(&font, size, &text, iv(&el.line_spacing()))?;
        Ok((0..n).map(|k| y + ascent + k * pitch - round(size as f64 * 0.93)).collect())
    }

    /// `d` over the menu so far, after the words that are to be under it
    fn lay(&self, d: &Lettered, draws: &mut Vec<String>, inputs: &mut Vec<String>, chains: &mut Vec<String>, cur: &mut String) {
        let k = inputs.iter().filter(|x| *x == "-i").count();
        if !draws.is_empty() {
            chains.push(format!("[{cur}]{}[txt{k}]", draws.join(",")));
            draws.clear();
            *cur = format!("txt{k}");
        }
        inputs.extend(["-i".to_string(), d.file.clone()]);
        chains.push(format!("[{cur}][{k}:v]overlay={}:{}:format=rgb[fx{k}]", d.x, d.y));
        *cur = format!("fx{k}");
    }

    /// `d` as a source of the frame's size (`play`: the options that make it last)
    fn source(&self, d: &Lettered, play: &[String], inputs: &mut Vec<String>) -> String {
        let k = inputs.iter().filter(|x| *x == "-i").count();
        if !play.is_empty() {
            inputs.extend(["-f".to_string(), "image2".into()]);
            inputs.extend(play.iter().cloned());
        }
        inputs.extend(["-i".to_string(), d.file.clone()]);
        format!("[{k}:v]format=rgba,pad={}:{}:{}:{}:color=0x00000000", self.dw, self.h(), d.x, d.y)
    }

    /// key_fade(name, keys): colorchannelmixer's alpha set by sendcmd (§247)
    pub fn key_fade(&mut self, name: &str, keys: &[(f64, Json, Json, f64)]) -> Result<String> {
        if keys.iter().all(|k| k.3 == 1.0) {
            return Ok(String::new());
        }
        let (kind, own) = name.split_once('@').unwrap_or((name, ""));
        let own: String = own.chars().map(|c| if c.is_ascii_alphanumeric() || c == '_' { c } else { '_' }).collect();
        let name = format!("{kind}@{own}");
        let (num, den) = self.p.disc.fps();
        let mut lines: Vec<String> = vec![];
        for w in keys.windows(2) {
            let (a, b) = (&w[0], &w[1]);
            if a.3 == b.3 {
                continue;
            }
            let n = 1.max(round((b.0 - a.0) * num as f64 / den as f64));
            for j in 1..=n {
                let t = a.0 + (b.0 - a.0) * j as f64 / n as f64;
                lines.push(format!("{} {name} aa {};", fixed(t, 4), fixed(key_opacity(keys, t), 4)));
            }
        }
        let path = join(&self.work, &format!("{}.cmd", name.replace('@', "-")));
        pyos::write(&path, (lines.join("\n") + "\n").as_bytes())?;
        Ok(format!(",sendcmd=f={},{name}=aa={}", basename(&path), fixed(keys[0].3, 4)))
    }

    /// render_base(menu): the first frame -> <id>.base.png
    pub fn render_base(&mut self, menu: &Menu) -> Result<String> {
        let (inputs, graph) = self.compose(menu, false, false)?;
        let out = join(&self.work, &format!("{}.base.png", menu.id));
        let mut cmd: Vec<String> = vec![self.ff(), "-hide_banner".into(), "-nostdin".into(), "-y".into()];
        cmd.extend(inputs);
        cmd.extend(["-filter_complex".to_string(), graph, "-map".into(), "[out]".into(), "-frames:v".into(), "1".into()]);
        cmd.extend(["-update".to_string(), "1".into(), out.clone()]);
        self.run(
            &cmd,
            RunOpts {
                cwd: Some(self.work.clone()),
                log: Some(join(&self.logs, &format!("menu-{}-base.log", menu.id))),
                what: Some(format!("ffmpeg (menu {} background)", menu.id)),
                timeout: Some(Json::Int(600)),
                ..Default::default()
            },
        )?;
        Ok(out)
    }

    /// prepare(menu): everything needed to preview or encode it
    pub fn prepare(&mut self, menu: &Menu) -> Result<MenuAssets> {
        let geoms = self.layout(menu, None)?;
        let base = self.render_base(menu)?;
        let canvas = self.highlight_canvas(&geoms, None, false, &|_| 1)?;
        let hl = join(&self.work, &format!("{}.highlight.png", menu.id));
        let sel = join(&self.work, &format!("{}.select.png", menu.id));
        for (file, state, color) in [(&hl, "highlight", &menu.highlight_color), (&sel, "select", &menu.select_color)] {
            if geoms.iter().any(|g| g.light.1 > 0.0) {
                let active = self.state_canvas(menu, &geoms, state, None, true, false)?;
                self.write_png(file, &active, &self.state_palette(menu, &geoms, state)?)?;
            } else {
                self.write_png(file, &canvas, &[[0, 0, 0, 0], parse_color(color)?])?;
            }
        }
        let mut normal = None;
        if menu.normal_color.truthy() {
            let n = join(&self.work, &format!("{}.normal.png", menu.id));
            let normal_canvas = if menu.buttons.iter().any(|b| b.hide_normal) {
                let mut idle = self.state_canvas(menu, &geoms, "normal", None, false, false)?;
                for pixel in idle.pixels.iter_mut().filter(|p| **p != 0) {
                    *pixel = 1;
                }
                Some(idle)
            } else {
                None
            };
            self.write_png(&n, normal_canvas.as_ref().unwrap_or(&canvas), &[[0, 0, 0, 0], parse_color(&menu.normal_color)?])?;
            normal = Some(n);
        }
        Ok(MenuAssets {
            menu_id: menu.id.clone(),
            base_png: base,
            highlight_png: hl,
            select_png: sel,
            buttons: geoms,
            buttons_json: None,
            mpg: None,
            normal_png: normal,
            intro_mpg: None,
        })
    }

    /// buttons_json(assets): <id>.buttons.json, the buttons as the disc gets them
    pub fn buttons_json(&self, assets: &MenuAssets) -> Result<String> {
        let path = join(&self.work, &format!("{}.buttons.json", assets.menu_id));
        let v = obj(vec![
            ("menu", Json::str(&assets.menu_id)),
            ("normal", Json::Bool(assets.normal_png.is_some())),
            (
                "buttons",
                Json::Arr(
                    assets
                        .buttons
                        .iter()
                        .map(|g| {
                            obj(vec![
                                ("id", Json::str(&g.id)),
                                ("rect", Json::Arr(g.rect.iter().map(|x| Json::Int(*x)).collect())),
                                ("nav", g.nav.clone()),
                                ("auto", Json::Bool(g.auto)),
                                ("action", Json::str(&g.action)),
                            ])
                        })
                        .collect(),
                ),
            ),
        ]);
        pyos::write(&path, dumps_indent1(&v).as_bytes())?;
        Ok(path)
    }

    pub fn menu_duration(&mut self, menu: &Menu) -> Result<f64> {
        let longest = self.longest;
        crate::videots::menu_seconds(menu, &mut |p| self.probe_json(p), longest)
    }

    /// encode(menu, assets, on_progress): the menu's video
    pub fn encode(&mut self, menu: &Menu, assets: &mut MenuAssets, on_progress: &mut dyn FnMut(f64)) -> Result<String> {
        let dur = if held_picture(menu) { STILL_SECONDS } else { self.menu_duration(menu)? };
        let (num, den) = self.p.disc.fps();
        let target = if self.p.disc.standard == "NTSC" { "ntsc-dvd" } else { "pal-dvd" };
        let ab: Vec<&str> = self.p.disc.aspect.split(':').collect();
        if ab.len() != 2 {
            return raise("ValueError", format!("not enough values to unpack (expected 2, got {})", ab.len()));
        }
        let mut finish = format!("scale=out_color_matrix=bt601:out_range=tv,format=yuv420p,setdar={}/{}", ab[0], ab[1]);
        if menu.fade_in != 0.0 {
            finish = format!("fade=t=in:st=0:d={},", fixed(menu.fade_in, 3)) + &finish;
        }
        let mut afade = if menu.fade_in != 0.0 { format!(",afade=t=in:st=0:d={}", fixed(menu.fade_in, 3)) } else { String::new() };
        if menu.fade_out != 0.0 {
            let (vout, aout) = fade_out_filters(menu, dur);
            finish = vout + &finish;
            afade += &aout;
        }
        let (mut args, n, mut graph, vmap, vbps);
        if some_text(&menu.background_video) || animated(menu) {
            let (inputs, g) = self.compose(menu, false, true)?;
            n = inputs.iter().filter(|x| *x == "-i").count();
            args = inputs;
            graph = g.replace("[out]", "[menu]") + &format!(";[menu]{finish}[v]");
            vmap = "[v]";
            vbps = encode::MOTION_MENU_VIDEO_BPS;
        } else {
            args = vec![
                "-loop".into(),
                "1".into(),
                "-framerate".into(),
                format!("{num}/{den}"),
                "-t".into(),
                fixed(dur, 3),
                "-i".into(),
                basename(&assets.base_png),
            ];
            n = 1;
            graph = format!("[0:v]{finish}[v]");
            vmap = "[v]";
            vbps = encode::MENU_VIDEO_BPS;
        }
        if some_text(&menu.audio) {
            args.push("-i".into());
            args.push(menu.audio.clone().unwrap());
            graph += &format!(";[{n}:a:0]aresample=48000{}{afade},apad[a]", music_filters(menu));
        } else if some_text(&menu.background_video)
            && self.probe(menu.background_video.as_deref().unwrap())?.get("has_audio").is_some_and(Json::truthy)
        {
            graph += &format!(";[0:a:0]aresample=48000{afade},apad[a]");
        } else {
            graph += ";anullsrc=channel_layout=stereo:sample_rate=48000[a]";
        }
        for x in [
            "-filter_complex",
            &graph,
            "-map",
            vmap,
            "-map",
            "[a]",
            "-target",
            target,
            "-aspect",
            &self.p.disc.aspect,
            "-b:v",
            &vbps.to_string(),
            "-maxrate",
            "8000000",
            "-bufsize",
            "1835008",
        ] {
            args.push(x.to_string());
        }
        args.extend(encode::color_args(&edisc(&self.p.disc, None)));
        args.extend(encode::audio_args("ac3", &Json::Int(192_000), true, 2, 16));
        let raw = join(&self.work, &format!("{}.raw.mpg", menu.id));
        let log = join(&self.logs, &format!("menu-{}.log", menu.id));
        let work = self.work.clone();
        if menu.buttons_at_loop {
            let lp = menu.loop_point;
            let intro = join(&self.work, &format!("{}.intro.mpg", menu.id));
            let mut a1 = args.clone();
            a1.extend(["-t".into(), fixed(lp, 3), basename(&intro)]);
            let what = format!("ffmpeg (menu {}, intro)", menu.id);
            {
                let mut part = |f: f64| on_progress(f * lp / dur);
                self.encoder(|e| e.run_ffmpeg(&a1, dur, &log, Some(&mut part), Some(&work), &what, None))?;
            }
            let mut a2 = args.clone();
            a2.extend(["-ss".into(), fixed(lp, 3), "-t".into(), fixed(dur - lp, 3), basename(&raw)]);
            let what = format!("ffmpeg (menu {})", menu.id);
            self.encoder(|e| e.run_ffmpeg(&a2, dur, &log, Some(&mut *on_progress), Some(&work), &what, None))?;
            progressive(&intro)?;
            assets.intro_mpg = Some(intro);
        } else {
            args.extend(["-t".into(), fixed(dur, 3)]);
            if menu.loop_point != 0.0 {
                args.extend(["-force_key_frames".into(), fixed(menu.loop_point, 3)]);
            }
            args.push(basename(&raw));
            let what = format!("ffmpeg (menu {})", menu.id);
            self.encoder(|e| e.run_ffmpeg(&args, dur, &log, Some(&mut *on_progress), Some(&work), &what, None))?;
        }
        progressive(&raw)?;
        let out = join(&self.work, &format!("{}.mpg", menu.id));
        pyos::replace(&raw, &out)?;
        assets.buttons_json = Some(self.buttons_json(assets)?);
        assets.mpg = Some(out.clone());
        Ok(out)
    }

    /// encode_transition(path, out, on_progress): a link transition as a menu video
    pub fn encode_transition(&mut self, path: &str, out: &str, on_progress: &mut dyn FnMut(f64)) -> Result<String> {
        let info = self.probe(path)?;
        let Some(d) = info.get("duration").cloned() else {
            return raise("KeyError", "'duration'");
        };
        let target = if self.p.disc.standard == "NTSC" { "ntsc-dvd" } else { "pal-dvd" };
        let disc = edisc(&self.p.disc, None);
        let mut graph = format!("[0:v:0]{},format=yuv420p[v]", encode::fit_filter(self.t, &info, &disc, &FitOpts::default())?);
        if info.get("has_audio").is_some_and(Json::truthy) {
            graph += ";[0:a:0]aresample=48000,apad[a]";
        } else {
            graph += ";anullsrc=channel_layout=stereo:sample_rate=48000[a]";
        }
        let mut args: Vec<String> = [
            "-i",
            path,
            "-filter_complex",
            &graph,
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-target",
            target,
            "-aspect",
            &self.p.disc.aspect,
            "-b:v",
            &encode::MOTION_MENU_VIDEO_BPS.to_string(),
            "-maxrate",
            "8000000",
            "-bufsize",
            "1835008",
        ]
        .iter()
        .map(|x| x.to_string())
        .collect();
        args.extend(encode::color_args(&disc));
        args.extend(encode::audio_args("ac3", &Json::Int(192_000), true, 2, 16));
        let dur = match &d {
            Json::Int(_) | Json::Float(_) | Json::Bool(_) | Json::Big(_) => d.f(),
            Json::Null => return raise("TypeError", "unsupported format string passed to NoneType.__format__"),
            other => return value_error(format!("Unknown format code 'f' for object of type '{}'", other.class())),
        };
        args.extend(["-t".into(), fixed(dur, 3), out.to_string()]);
        let log = join(&self.logs, &format!("transition-{}.log", basename(out)));
        let what = format!("ffmpeg (transition {})", basename(path));
        let work = self.work.clone();
        self.encoder(|e| e.run_ffmpeg(&args, dur, &log, Some(&mut *on_progress), Some(&work), &what, None))?;
        progressive(out)?;
        Ok(out.to_string())
    }

    /// preview(menu, out_png, button, state, outline, every)
    pub fn preview(&mut self, menu: &Menu, out_png: &str, button: Option<&str>, state: &str, outline: bool, every: bool) -> Result<Json> {
        let assets = self.prepare(menu)?;
        let ids: Vec<String> = assets.buttons.iter().map(|g| g.id.clone()).collect();
        let button = match button {
            Some(b) => b.to_string(),
            None => match ids.first() {
                Some(b) => b.clone(),
                None => return raise("IndexError", "list index out of range"),
            },
        };
        if !ids.contains(&button) {
            return oncemore(
                "OncemoreError",
                format!("menu {} has no button {} (buttons: {})", py::repr_str(&menu.id), py::repr_str(&button), ids.join(", ")),
                vec![],
            );
        }
        let canvas = self.state_canvas(menu, &assets.buttons, state, Some(&button), every, outline)?;
        let overlay = join(&self.work, &format!("{}.preview-overlay.png", menu.id));
        let pal = self.state_palette(menu, &assets.buttons, state)?;
        self.write_png(&overlay, &canvas, &pal)?;
        let h = self.h();
        // (in RGB: halved with what is clear beside it, the colour of a thin line went pale; §494)
        let rgb = if crate::contract::as_1_6() { "" } else { ":format=rgb" };
        let flt = format!("[0:v][1:v]overlay=0:0{rgb},scale={}:{h}:flags=lanczos,setsar=1[out]", self.dw);
        let abs = crate::pypath::abspath(out_png);
        let d = dirname(&abs);
        pyos::makedirs(if d.is_empty() { "." } else { &d }, true)?;
        let cmd: Vec<String> = [
            &self.ff(),
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i",
            &assets.base_png,
            "-i",
            &overlay,
            "-filter_complex",
            &flt,
            "-map",
            "[out]",
            "-frames:v",
            "1",
            "-update",
            "1",
            &abs,
        ]
        .iter()
        .map(|x| x.to_string())
        .collect();
        self.run(
            &cmd,
            RunOpts {
                log: Some(join(&self.logs, &format!("preview-{}.log", menu.id))),
                what: Some("ffmpeg (preview)".into()),
                ..Default::default()
            },
        )?;
        Ok(obj(vec![
            ("menu", Json::str(&menu.id)),
            ("button", Json::Str(button)),
            ("state", Json::str(state)),
            ("path", Json::Str(abs)),
            (
                "buttons",
                Json::Arr(
                    assets
                        .buttons
                        .iter()
                        .map(|g| {
                            obj(vec![
                                ("id", Json::str(&g.id)),
                                ("rect", Json::Arr(g.rect.iter().map(|x| Json::Int(*x)).collect())),
                                ("action", Json::str(&g.action)),
                                ("nav", g.nav.clone()),
                                (
                                    "label",
                                    menu.buttons.iter().find(|b| b.id == g.id).map_or(Json::Null, |b| b.label.clone()),
                                ),
                            ])
                        })
                        .collect(),
                ),
            ),
            ("size", Json::Arr(vec![Json::Int(self.dw), Json::Int(h)])),
        ]))
    }
}

/// What pivot() turns about: a box (shape, image) or a text or button.
pub enum Piv<'a> {
    Box(&'a Json, &'a Json, &'a Json, &'a Json),
    El(El<'a>, usize),
}
