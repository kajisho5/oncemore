//! What a menu's buttons are lit in: their frames and lines, and their
//! letters, chosen and not chosen (DECISIONS §581). One place says it for
//! the page's preview, the DVD, the Blu-ray and the web version.
//!
//! Without `highlight_text_color` and `normal_width` a menu is lit as it
//! always was: one shape a button, in one colour a state.

use crate::errors::Result;
use crate::json::Json;
use crate::menu::{ButtonGeom, Sh};
use crate::model::Menu;
use crate::png4::{parse_color, Canvas};

/// The colours of a menu's lights
#[derive(Clone, Debug)]
pub struct Lit {
    /// the frames and lines of a button that is chosen, and of one pressed
    pub line: Json,
    pub line_on: Json,
    /// those of the others (Null: none)
    pub normal: Json,
    /// the letters of a chosen button, and of one pressed (Null: they have no light of their own)
    pub words: Json,
    pub words_on: Json,
}

/// Frames that look the same chosen or not stay so while the button is pressed: only its letters change.
pub fn lit(menu: &Menu, geoms: &[ButtonGeom]) -> Result<Lit> {
    let own = menu.highlight_text_color.truthy();
    let same = |a: &Json, b: &Json| -> Result<bool> { Ok(parse_color(&a.to_str())? == parse_color(&b.to_str())?) };
    let still = own
        && geoms.iter().all(|g| g.idle.is_none())
        && menu.normal_color.truthy()
        && same(&menu.normal_color, &menu.highlight_color)?;
    let of = |c: &Json| if own { c.clone() } else { Json::Null };
    Ok(Lit {
        line: menu.highlight_color.clone(),
        line_on: if still { menu.highlight_color.clone() } else { menu.select_color.clone() },
        normal: menu.normal_color.clone(),
        words: of(&menu.highlight_text_color),
        words_on: of(&menu.select_color),
    })
}

// What a pixel of a DVD menu's highlight shows. A subpicture has four kinds of pixel, one of them clear; each has
// a colour of its own while its button is not chosen, chosen, and pressed.
/// a frame or a line, chosen or not (in a menu without `normal_color`, chosen)
const LINE: u8 = 1;
/// the part of a frame that is there only while its button is chosen, the wider one's
const WIDER: u8 = 2;
/// the part that is there only while it is not
const THINNER: u8 = 3;
/// letters with a colour of their own
const LETTERS: u8 = 4;

/// The kinds of a DVD menu's pixels, of its two pictures: no button chosen (`idle`), every button chosen (`chosen`),
/// as `MenuBuilder::state_canvas` numbers them.
pub fn dvd_kinds(idle: &Canvas, chosen: Canvas, keep_wider: bool) -> Canvas {
    let mut c = chosen;
    for (to, was) in c.pixels.iter_mut().zip(&idle.pixels) {
        *to = match (*to, *was) {
            (4, _) => LETTERS,
            (1, 0) => WIDER,
            (1, _) => LINE,
            (_, 0) => 0,
            _ => THINNER,
        };
    }
    let count = |k: u8| c.pixels.iter().filter(|p| **p == k).count();
    let [line, wider, thinner, letters] = [LINE, WIDER, THINNER, LETTERS].map(count);
    // (nothing is shown while no button is chosen: every line is the first kind, as it always was)
    let rare = if line == 0 && thinner == 0 && !keep_wider {
        WIDER
    // (a turned frame's edge may be a pixel off the other width's: with all four, the fewer show chosen or not)
    } else if wider > 0 && thinner > 0 && letters > 0 {
        if wider < thinner && !keep_wider { WIDER } else { THINNER }
    } else {
        return c;
    };
    for p in c.pixels.iter_mut().filter(|p| **p == rare) {
        *p = LINE;
    }
    c
}

/// The pixel codes of a DVD menu's highlight and what each is drawn in: not chosen, chosen and pressed (Null: not
/// drawn). The first is the one a menu always had.
pub fn dvd_codes(menu: &Menu, geoms: &[ButtonGeom], kinds: &Canvas) -> Result<(Vec<u8>, Vec<[Json; 3]>)> {
    let l = lit(menu, geoms)?;
    let (mut code, mut colours) = ([0u8; 5], vec![]);
    for (kind, c) in [
        (LINE, [&l.normal, &l.line, &l.line_on]),
        (WIDER, [&Json::Null, &l.line, &l.line_on]),
        (LETTERS, [&Json::Null, &l.words, &l.words_on]),
        (THINNER, [&l.normal, &Json::Null, &Json::Null]),
    ] {
        if kinds.pixels.contains(&kind) {
            colours.push(c.map(Json::clone));
            code[kind as usize] = colours.len() as u8;
        }
    }
    Ok((kinds.pixels.iter().map(|k| code[*k as usize]).collect(), colours))
}

/// Shapes drawn into a canvas in one of its colours
pub fn draw(c: &mut Canvas, shapes: &[Sh], stroke: i64, colour: i64) -> Result<()> {
    for sh in shapes {
        match sh {
            Sh::Mask(m) => c.blit_mask(m, colour)?,
            Sh::Fill(r) => c.fill_rect(r[0], r[1], r[2], r[3], colour)?,
            Sh::Frame(r) => c.stroke_rect(r[0], r[1], r[2], r[3], colour, stroke)?,
        }
    }
    Ok(())
}

/// A button's frames and lines as they are while it is not chosen; letters that are lit apart lie over them
pub fn draw_idle(c: &mut Canvas, g: &ButtonGeom, colour: i64) -> Result<()> {
    match &g.idle {
        Some((shapes, stroke)) => draw(c, shapes, *stroke, colour)?,
        None => draw(c, &g.shape, g.stroke, colour)?,
    }
    draw(c, &g.words, 1, 0)
}

/// One opacity ramp per distinct colour. Share it across all buttons of that
/// colour, dividing only the spare entries of the indexed overlay (§600).
pub type Ramps = std::collections::BTreeMap<u8, Vec<u8>>;

pub fn ramps(palette: &mut Vec<[i64; 4]>, sources: &[u8]) -> Ramps {
    use crate::textfx::{lit, LEVELS};
    let mut result = Ramps::new();
    let levels = LEVELS as usize;
    let steps = levels.min((256 - palette.len()) / sources.len().max(1));
    if steps == 0 {
        return result;
    }
    for &ink in sources {
        let Some(&color) = palette.get(ink as usize) else { continue };
        let base = palette.len();
        for i in 1..=steps {
            palette.push(lit(color, (i * levels / steps) as u8));
        }
        result.insert(ink, (1..=levels).map(|level| {
            let step = (level * steps + levels / 2) / levels;
            if step == 0 { 0 } else { (base + step - 1) as u8 }
        }).collect());
    }
    result
}

/// The light round what a lit button has drawn into `c`, inside its area
pub fn shine(c: &mut Canvas, g: &ButtonGeom, ink: u8, ramp: &[u8]) {
    let [x0, y0, x1, y1] = g.rect.map(|v| v.max(0) as usize);
    if ramp.is_empty() || ink == 0 || x1 < x0 || y1 < y0 || x1 >= c.width as usize || y1 >= c.height as usize {
        return;
    }
    let (w, wide) = (x1 + 1 - x0, c.width as usize);
    let own = |y: usize| (y0 + y) * wide + x0;
    let shape: Vec<bool> = (0..=y1 - y0).flat_map(|y| c.pixels[own(y)..own(y) + w].iter().map(|p| *p == ink)).collect();
    for (y, row) in crate::textfx::light(&shape, w, g.light).chunks(w).enumerate() {
        for (p, level) in c.pixels[own(y)..own(y) + w].iter_mut().zip(row) {
            if *level > 0 && *p == 0 {
                *p = ramp[*level as usize - 1];
            }
        }
    }
}
