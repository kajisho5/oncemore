//! Colours that go out to one side, and pictures whose edges do (DECISIONS
//! §494): the ramps a menu's `shape.fade` and `adjust.fade` are drawn with.
//! ffmpeg has no gradient that ends in nothing on every version the app
//! meets, so the engine writes the picture itself: a PAM (P7) or a PGM (P5),
//! which ffmpeg reads without any library.

/// An 8 x 8 ordered dither: without it a long fade over a dark sky shows
/// its 255 steps as bands on a TV.
const BAYER: [[u8; 8]; 8] = [
    [0, 32, 8, 40, 2, 34, 10, 42],
    [48, 16, 56, 24, 50, 18, 58, 26],
    [12, 44, 4, 36, 14, 46, 6, 38],
    [60, 28, 52, 20, 62, 30, 54, 22],
    [3, 35, 11, 43, 1, 33, 9, 41],
    [51, 19, 59, 27, 49, 17, 57, 25],
    [15, 47, 7, 39, 13, 45, 5, 37],
    [63, 31, 55, 23, 61, 29, 53, 21],
];

/// 0 at 0, 1 at 1, level at both ends
pub fn smooth(t: f64) -> f64 {
    let t = t.clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

/// How much of a faded colour is left at (fx, fy), both 0 to 1 across the
/// shape: whole for `hold` of the way, gone at the side `to` names.
pub fn left(to: &str, hold: f64, fx: f64, fy: f64) -> f64 {
    let t = match to {
        "left" => 1.0 - fx,
        "up" => 1.0 - fy,
        "down" => fy,
        _ => fx,
    };
    let hold = hold.clamp(0.0, 0.95);
    1.0 - smooth((t - hold) / (1.0 - hold))
}

/// How much of a picture is left at (fx, fy) when each edge goes out over
/// its part: `edges` are left, right, up and down, 0 to 1.
pub fn edge(edges: &[f64; 4], fx: f64, fy: f64) -> f64 {
    let one = |part: f64, at: f64| if part > 0.0 { smooth(at / part) } else { 1.0 };
    one(edges[0], fx) * one(edges[1], 1.0 - fx) * one(edges[2], fy) * one(edges[3], 1.0 - fy)
}

pub(crate) fn dithered(v: f64, x: usize, y: usize) -> u8 {
    (v * 255.0 + BAYER[y % 8][x % 8] as f64 / 64.0).floor().clamp(0.0, 255.0) as u8
}

/// A PAM of w x h: one colour (r, g, b, a), its alpha times `keep(fx, fy)`.
pub fn pam(w: usize, h: usize, color: [i64; 4], keep: &dyn Fn(f64, f64) -> f64) -> Vec<u8> {
    let mut out = format!("P7\nWIDTH {w}\nHEIGHT {h}\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n").into_bytes();
    out.reserve(w * h * 4);
    let a = color[3] as f64 / 255.0;
    for y in 0..h {
        for x in 0..w {
            let k = keep((x as f64 + 0.5) / w as f64, (y as f64 + 0.5) / h as f64);
            out.extend([color[0] as u8, color[1] as u8, color[2] as u8, dithered(a * k, x, y)]);
        }
    }
    out
}

/// A PGM of w x h: how much of the picture under it is kept.
pub fn pgm(w: usize, h: usize, keep: &dyn Fn(f64, f64) -> f64) -> Vec<u8> {
    let mut out = format!("P5\n{w} {h}\n255\n").into_bytes();
    for y in 0..h {
        for x in 0..w {
            out.push(dithered(keep((x as f64 + 0.5) / w as f64, (y as f64 + 0.5) / h as f64), x, y));
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_fade_is_whole_then_gone() {
        for (to, whole, gone) in [("right", (0.0, 0.5), (1.0, 0.5)), ("left", (1.0, 0.5), (0.0, 0.5)), ("up", (0.5, 1.0), (0.5, 0.0)), ("down", (0.5, 0.0), (0.5, 1.0))] {
            assert_eq!(left(to, 0.3, whole.0, whole.1), 1.0, "{to}");
            assert_eq!(left(to, 0.3, gone.0, gone.1), 0.0, "{to}");
        }
        assert_eq!(left("right", 0.3, 0.29, 0.5), 1.0);
        assert!((left("right", 0.0, 0.5, 0.0) - 0.5).abs() < 1e-9);
    }

    #[test]
    fn a_pam_has_its_colour_and_its_alpha() {
        let d = pam(100, 4, [10, 20, 30, 200], &|x, _| left("right", 0.5, x, 0.0));
        let px = &d[d.len() - 100 * 4 * 4..];
        assert_eq!(&px[..3], &[10, 20, 30]);
        assert!((px[3] as i64 - 200).abs() <= 1);
        assert!(px[99 * 4 + 3] <= 1);
    }

    #[test]
    fn edges_go_out_only_where_asked() {
        let e = [0.25, 0.0, 0.0, 0.0];
        assert_eq!(edge(&e, 0.0, 0.5), 0.0);
        assert_eq!(edge(&e, 0.25, 0.5), 1.0);
        assert_eq!(edge(&e, 1.0, 0.0), 1.0);
    }
}
