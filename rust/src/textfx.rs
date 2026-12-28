//! What lies round and in the letters of a menu's text beside an outline and a hard shadow (DECISIONS §578): a
//! light, a soft shadow, colours that go from the top of the letters to their foot. ffmpeg draws the letters white
//! on black; the rest is worked out here and written as a picture with alpha (a PAM), so that it is the same on
//! every ffmpeg the app meets. The light round the lit button of a Blu-ray menu is worked out here too.

use crate::fades::dithered;

/// The levels a lit button's light has: more than the eye tells apart, few enough for the 255 colours of a
/// Blu-ray's buttons
pub const LEVELS: u8 = 48;
/// The index in a canvas of highlights of the light's first level (0 is clear, 1 the highlight, 2 the outline, 3
/// the normal colour: menu.rs state_canvas)
pub const FIRST: u8 = 4;

/// `m` (w across) softened to and fro in each row: three running means, which come out as a Gaussian of `sigma`
fn across(m: &mut [f32], w: usize, sigma: f64) {
    if sigma <= 0.0 || w == 0 {
        return;
    }
    // (`k` pixels whole to each side and `part` of the next, so that the three together are as wide as asked)
    let k = (((4.0 * sigma * sigma + 1.0).sqrt() - 1.0) / 2.0).floor() as usize;
    let (n, own) = (k as f64, sigma * sigma / 3.0);
    let part = (2.0 * n + 1.0) * (own - n * (n + 1.0) / 3.0) / (2.0 * ((n + 1.0) * (n + 1.0) - own));
    let all = 2.0 * n + 1.0 + 2.0 * part;
    let mut was = vec![0f32; w];
    for row in m.chunks_mut(w) {
        if row.iter().all(|v| *v == 0.0) {
            continue;
        }
        for _ in 0..3 {
            was.copy_from_slice(row);
            let at = |i: usize| was.get(i).map_or(0.0, |v| *v as f64);
            let mut sum: f64 = was[..w.min(k + 1)].iter().map(|v| *v as f64).sum();
            for x in 0..w {
                let (left, right) = (if x > k { at(x - k - 1) } else { 0.0 }, at(x + k + 1));
                row[x] = ((sum + part * (left + right)) / all).max(0.0) as f32;
                sum += right - if x >= k { at(x - k) } else { 0.0 };
            }
        }
    }
}

fn turned(m: &[f32], w: usize) -> Vec<f32> {
    let h = m.len() / w.max(1);
    let mut out = vec![0f32; m.len()];
    for y in 0..h {
        for x in 0..w {
            out[x * h + y] = m[y * w + x];
        }
    }
    out
}

/// `m` (w across) softened by a Gaussian of `sx` across and `sy` down; nothing is outside it
pub fn soften(mut m: Vec<f32>, w: usize, sx: f64, sy: f64) -> Vec<f32> {
    let h = m.len() / w.max(1);
    across(&mut m, w, sx);
    let mut t = turned(&m, w);
    across(&mut t, h, sy);
    turned(&t, h)
}

/// How bright the light round `shape` (w across) is at each of its pixels, 0 to LEVELS, none in the shape itself:
/// brightest at the shape, nothing `reach` (across, down) from it
pub fn light(shape: &[bool], w: usize, reach: (f64, f64)) -> Vec<u8> {
    // (what a Gaussian has left where the light ends, taken off all of it: its end is not seen as an edge)
    const WIDE: f64 = 2.4;
    let end = (-WIDE * WIDE / 2.0).exp();
    let m = soften(shape.iter().map(|on| f32::from(u8::from(*on))).collect(), w, reach.0 / WIDE, reach.1 / WIDE);
    let top = m.iter().copied().fold(0f32, f32::max) as f64;
    if top <= 0.0 {
        return vec![0; shape.len()];
    }
    let level = |v: f32| ((v as f64 / top - end) / (1.0 - end) * 1.15).clamp(0.0, 1.0);
    shape.iter().zip(&m).map(|(on, v)| if *on { 0 } else { (level(*v) * 0.65 * LEVELS as f64).round() as u8 }).collect()
}

/// A colour of the light: `c` as clear as `level` (1 to LEVELS) makes it
pub fn lit(c: [i64; 4], level: u8) -> [i64; 4] {
    [c[0], c[1], c[2], (c[3] as f64 * level as f64 / LEVELS as f64).round() as i64]
}

/// A text as it is to be drawn, in pixels of the picture
pub struct Lettering<'a> {
    /// the size of `ink` and `edge`
    pub size: (usize, usize),
    /// how much of each pixel is letters (0 to 255)
    pub ink: &'a [u8],
    /// the letters with their outline, and its colour
    pub edge: Option<(&'a [u8], [i64; 4])>,
    /// colour, how far it falls, how soft it is
    pub shadow: Option<([i64; 4], i64, f64)>,
    /// colour, how far it reaches, 0 to 1
    pub glow: Option<([i64; 4], f64, f64)>,
    /// the letters' colours from the top of a line to its foot (one: all the letters')
    pub colors: Vec<[i64; 4]>,
    /// the top and the foot of each line
    pub lines: Vec<(usize, usize)>,
}

/// Its picture: where it begins, its size, and a PAM with alpha
pub struct Drawn {
    pub x: usize,
    pub y: usize,
    pub w: usize,
    pub h: usize,
    pub pam: Vec<u8>,
}

fn bbox(m: &[u8], w: usize) -> Option<(usize, usize, usize, usize)> {
    let mut b: Option<(usize, usize, usize, usize)> = None;
    for (y, row) in m.chunks(w).enumerate() {
        let Some(x0) = row.iter().position(|v| *v > 0) else { continue };
        let x1 = row.iter().rposition(|v| *v > 0).unwrap_or(x0);
        b = Some(b.map_or((x0, y, x1, y), |(a, t, c, _)| (a.min(x0), t, c.max(x1), y)));
    }
    b
}

/// The colour `f` of the way (0 to 1) through `colors`, which are evenly apart
pub fn between(colors: &[[i64; 4]], f: f64) -> [f32; 4] {
    let last = colors.len().saturating_sub(1);
    let at = f.clamp(0.0, 1.0) * last as f64;
    let k = (at.floor() as usize).min(last.saturating_sub(1));
    let (a, b) = (colors[k], colors[(k + 1).min(last)]);
    std::array::from_fn(|i| (a[i] as f64 + (b[i] - a[i]) as f64 * (at - k as f64)) as f32)
}

/// How far what a style puts round its letters reaches past them, in pixels
pub fn reach(glow: Option<f64>, shadow: Option<(f64, f64)>) -> i64 {
    let g = glow.map_or(0.0, |s| s * 1.5);
    let s = shadow.map_or(0.0, |(off, blur)| off + blur * 1.5);
    g.max(s).ceil() as i64
}

/// The letters over their outline, their light and their shadow; None when there is no letter
pub fn draw(t: &Lettering) -> Option<Drawn> {
    let (fw, fh) = t.size;
    let (x0, y0, x1, y1) = bbox(t.edge.map_or(t.ink, |e| e.0), fw).or_else(|| bbox(t.ink, fw))?;
    let r = reach(t.glow.map(|g| g.1), t.shadow.map(|s| (s.1 as f64, s.2))).max(0) as usize + 1;
    let (x0, y0) = (x0.saturating_sub(r), y0.saturating_sub(r));
    let (w, h) = ((x1 + r + 1).min(fw) - x0, (y1 + r + 1).min(fh) - y0);
    let part = |m: &[u8], off: i64| -> Vec<f32> {
        let mut out = vec![0f32; w * h];
        for y in 0..h {
            for x in 0..w {
                let (sx, sy) = ((x0 + x) as i64 - off, (y0 + y) as i64 - off);
                if sx >= 0 && sy >= 0 && sx < fw as i64 && sy < fh as i64 {
                    out[y * w + x] = m[sy as usize * fw + sx as usize] as f32 / 255.0;
                }
            }
        }
        out
    };
    // (each layer over those before it, its colour times its alpha)
    let mut px = vec![[0f32; 4]; w * h];
    let mut lay = |m: &[f32], gain: f32, color: &dyn Fn(usize) -> [f32; 4]| {
        for (y, (row, own)) in px.chunks_mut(w).zip(m.chunks(w)).enumerate() {
            let c = color(y);
            for (p, v) in row.iter_mut().zip(own) {
                let a = (v * gain).min(1.0) * c[3] / 255.0;
                if a > 0.0 {
                    for i in 0..3 {
                        p[i] = c[i] * a + p[i] * (1.0 - a);
                    }
                    p[3] = a + p[3] * (1.0 - a);
                }
            }
        }
    };
    let whole = |c: [i64; 4]| move |_: usize| c.map(|v| v as f32);
    let ink = part(t.ink, 0);
    if let Some((c, off, blur)) = t.shadow {
        let m = part(t.ink, off);
        lay(&if blur > 0.0 { soften(m, w, blur / 2.0, blur / 2.0) } else { m }, 1.0, &whole(c));
    }
    let edge = t.edge.map(|(m, c)| (part(m, 0), c));
    if let Some((c, size, strength)) = t.glow {
        // (from the outline's edge where there is one: a wide light, and a narrow one that is bright at the letters)
        let from = edge.as_ref().map_or(&ink, |e| &e.0);
        for (part, gain) in [(2.0, 1.9), (6.0, 0.9)] {
            lay(&soften(from.clone(), w, size / part, size / part), (gain * strength) as f32, &whole(c));
        }
    }
    if let Some((m, c)) = &edge {
        lay(m, 1.0, &whole(*c));
    }
    lay(&ink, 1.0, &|y| {
        // (the line this row is of: the last that begins above it)
        let y = y0 + y;
        let (a, b) = t.lines.iter().rev().find(|l| l.0 <= y).or(t.lines.first()).copied().unwrap_or((y0, y0 + h));
        between(&t.colors, (y as f64 - a as f64) / (b as f64 - a as f64).max(1.0))
    });
    let mut pam = format!("P7\nWIDTH {w}\nHEIGHT {h}\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n").into_bytes();
    pam.reserve(w * h * 4);
    for (i, p) in px.iter().enumerate() {
        let a = p[3].min(1.0);
        let c = |v: f32| if a > 0.0 { (v / a).round().clamp(0.0, 255.0) as u8 } else { 0 };
        pam.extend([c(p[0]), c(p[1]), c(p[2]), dithered(a as f64, i % w, i / w)]);
    }
    Some(Drawn { x: x0, y: y0, w, h, pam })
}

/// The top and the foot of the letters of each line: `tops` are where the lines may begin, one after the other
pub fn line_rows(ink: &[u8], w: usize, tops: &[i64]) -> Vec<(usize, usize)> {
    let rows: Vec<i64> = ink.chunks(w).enumerate().filter(|(_, r)| r.iter().any(|v| *v > 40)).map(|(y, _)| y as i64).collect();
    let mut out = vec![];
    for (k, top) in tops.iter().enumerate() {
        let from = if k == 0 { i64::MIN } else { *top };
        let to = tops.get(k + 1).copied().unwrap_or(i64::MAX);
        let mut own = rows.iter().filter(|y| **y >= from && **y < to);
        if let Some(a) = own.next() {
            out.push((*a as usize, *own.last().unwrap_or(a) as usize));
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const WHITE: [i64; 4] = [255, 255, 255, 255];

    /// a 60 x 40 picture with a block of letters at 20..40 x 15..25
    fn block() -> Vec<u8> {
        (0..60 * 40).map(|i| if (20..40).contains(&(i % 60)) && (15..25).contains(&(i / 60)) { 255 } else { 0 }).collect()
    }

    fn of(ink: &[u8]) -> Lettering<'_> {
        Lettering { size: (60, 40), ink, edge: None, shadow: None, glow: None, colors: vec![WHITE], lines: vec![] }
    }

    /// r, g, b, a at (x, y) of the menu's picture
    fn at(d: &Drawn, x: usize, y: usize) -> [u8; 4] {
        let px = &d.pam[d.pam.len() - d.w * d.h * 4..];
        let i = ((y - d.y) * d.w + x - d.x) * 4;
        [px[i], px[i + 1], px[i + 2], px[i + 3]]
    }

    #[test]
    fn a_mean_keeps_what_there_is_and_spreads_it_evenly() {
        for sigma in [0.4, 1.0, 3.3, 9.0] {
            let mut m = vec![0f32; 121 * 121];
            m[60 * 121 + 60] = 1.0;
            let m = soften(m, 121, sigma, sigma);
            let sum: f64 = m.iter().map(|v| *v as f64).sum();
            assert!((sum - 1.0).abs() < 1e-3, "{sigma}: {sum}");
            let var: f64 = m.iter().enumerate().map(|(i, v)| *v as f64 * ((i % 121) as f64 - 60.0).powi(2)).sum();
            assert!((var.sqrt() - sigma).abs() < 0.02 * sigma + 0.02, "{sigma}: {}", var.sqrt());
            assert!((m[60 * 121 + 63] - m[60 * 121 + 57]).abs() < 1e-6 && (m[63 * 121 + 60] - m[60 * 121 + 63]).abs() < 1e-6);
        }
    }

    #[test]
    fn a_glow_is_round_the_letters_and_fades() {
        let ink = block();
        let d = draw(&Lettering { glow: Some(([0, 128, 255, 255], 8.0, 1.0)), ..of(&ink) }).unwrap();
        assert_eq!(at(&d, 30, 20), [255, 255, 255, 255], "the letters are as they were");
        let (near, far) = (at(&d, 30, 13), at(&d, 30, 9));
        assert_eq!(near[..3], [0, 128, 255]);
        assert!(near[3] > 150 && far[3] < near[3] / 2 && far[3] > 0, "{near:?} {far:?}");
        let half = draw(&Lettering { glow: Some(([0, 128, 255, 255], 8.0, 0.5)), ..of(&ink) }).unwrap();
        assert!(at(&half, 30, 13)[3] < near[3]);
    }

    #[test]
    fn a_soft_shadow_falls_where_a_hard_one_does() {
        let ink = block();
        let hard = draw(&Lettering { shadow: Some(([0, 0, 0, 255], 4, 0.0)), ..of(&ink) }).unwrap();
        assert_eq!([at(&hard, 42, 27)[3], at(&hard, 45, 27)[3]], [255, 0]);
        let soft = draw(&Lettering { shadow: Some(([0, 0, 0, 255], 4, 6.0)), ..of(&ink) }).unwrap();
        let v = [at(&soft, 42, 26)[3], at(&soft, 45, 26)[3], at(&soft, 48, 26)[3]];
        assert!(v[0] > v[1] && v[1] > v[2] && v[2] > 0 && v[0] < 255, "{v:?}");
    }

    #[test]
    fn a_gradient_goes_down_each_line() {
        // (two lines of letters)
        let mut ink = block();
        for y in 28..38 {
            ink[y * 60 + 20..y * 60 + 40].fill(255);
        }
        let lines = line_rows(&ink, 60, &[14, 27]);
        assert_eq!(lines, [(15, 24), (28, 37)]);
        let d = draw(&Lettering { colors: vec![[255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 255, 255]], lines, ..of(&ink) }).unwrap();
        for top in [15, 28] {
            assert_eq!(at(&d, 30, top), [255, 0, 0, 255]);
            assert_eq!(at(&d, 30, top + 9), [0, 0, 255, 255]);
            assert!(at(&d, 30, top + 4)[1] > 200);
        }
    }

    #[test]
    fn an_outline_lies_over_the_glow_and_under_the_letters() {
        let ink = block();
        let wide: Vec<u8> = (0..60 * 40).map(|i| if (18..42).contains(&(i % 60)) && (13..27).contains(&(i / 60)) { 255 } else { 0 }).collect();
        let d = draw(&Lettering { edge: Some((&wide, [200, 0, 0, 255])), glow: Some(([0, 0, 255, 255], 6.0, 1.0)), ..of(&ink) }).unwrap();
        assert_eq!([at(&d, 30, 20), at(&d, 30, 14)], [[255, 255, 255, 255], [200, 0, 0, 255]]);
        assert_eq!(at(&d, 30, 11)[..3], [0, 0, 255]);
    }

    #[test]
    fn letters_at_the_frame_and_none_at_all() {
        let mut ink = vec![0u8; 60 * 40];
        ink[..3].fill(255);
        let d = draw(&Lettering { glow: Some((WHITE, 20.0, 1.0)), ..of(&ink) }).unwrap();
        assert_eq!((d.x, d.y), (0, 0));
        assert!(draw(&of(&vec![0; 60 * 40])).is_none());
    }

    #[test]
    fn the_light_of_a_frame_ends_where_it_says() {
        // a frame 2 thick, 80 x 40, with 10 round it
        let (w, h) = (100, 60);
        let shape: Vec<bool> = (0..w * h)
            .map(|i| {
                let (x, y) = (i % w, i / w);
                (10..90).contains(&x) && (10..50).contains(&y) && !((12..88).contains(&x) && (12..48).contains(&y))
            })
            .collect();
        let l = light(&shape, w, (10.0, 10.0));
        assert_eq!(l[30 * w + 10], 0, "the frame itself is the highlight's");
        let row: Vec<u8> = (0..10).map(|k| l[30 * w + 9 - k]).collect();
        assert!(row[0] > LEVELS / 2 && row.windows(2).all(|p| p[0] >= p[1]) && row[9] <= 1, "{row:?}");
        assert!(l[30 * w + 14] > 0, "and inside it");
        assert!(l.iter().all(|v| *v <= LEVELS));
        assert_eq!(lit([1, 2, 3, 255], LEVELS), [1, 2, 3, 255]);
    }
}
