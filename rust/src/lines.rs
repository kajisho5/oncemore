//! The line round a rectangle or a thumbnail (DECISIONS §579): the project's
//! `border`. The engine draws it itself, pixel by pixel: a line is as thick on
//! every side as it says, on a picture whose pixels are square.

use crate::errors::Result;
use crate::json::Json;

/// A line along an edge, always there (no highlight). Round a thumbnail,
/// `gap_x` and `gap_y` are how far it stands off the picture, or, below 0,
/// over it.
#[derive(Clone, Debug, PartialEq)]
pub struct Border {
    pub width: f64,
    pub color: Json,
    pub gap_x: f64,
    pub gap_y: f64,
}

impl Border {
    pub fn of(spec: &Json) -> Option<Border> {
        let b = spec.get("border").filter(|b| b.truthy())?;
        let n = |k: &str, d: f64| b.get(k).map_or(d, Json::f);
        Some(Border { width: n("width", 2.0), color: b.get("color").cloned().unwrap_or(Json::Null), gap_x: n("gap_x", 0.0), gap_y: n("gap_y", 0.0) })
    }

    pub fn to_json(&self) -> Json {
        Json::Arr(vec![Json::Float(self.width), self.color.clone(), Json::Float(self.gap_x), Json::Float(self.gap_y)])
    }

    /// The same on a picture `kx` times as wide and `ky` times as high.
    pub fn scale(&mut self, kx: f64, ky: f64) {
        self.width *= ky;
        self.gap_x *= kx;
        self.gap_y *= ky;
    }

    /// In whole pixels, one at least.
    pub fn thick(&self) -> i64 {
        crate::py::round_i(self.width).max(1)
    }
}

/// What the line goes along.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Edge {
    Square,
    /// the radius of its outer corners
    Rounded(f64),
    Ellipse,
}

/// How much of the pixel (x, y) is in the figure of w x h, `inset` in from its edge: 0 to 1
fn inside(edge: Edge, (w, h): (f64, f64), inset: f64, x: usize, y: usize) -> f64 {
    let within = |px: f64, py: f64| {
        let (hw, hh) = (w / 2.0 - inset, h / 2.0 - inset);
        let (dx, dy) = ((px - w / 2.0).abs(), (py - h / 2.0).abs());
        if hw <= 0.0 || hh <= 0.0 || dx > hw || dy > hh {
            return false;
        }
        match edge {
            Edge::Square => true,
            Edge::Ellipse => (dx / hw).powi(2) + (dy / hh).powi(2) <= 1.0,
            Edge::Rounded(r) => {
                let r = (r - inset).max(0.0).min(hw).min(hh);
                (dx - (hw - r)).max(0.0).hypot((dy - (hh - r)).max(0.0)) <= r
            }
        }
    };
    const N: usize = 4;
    let mut n = 0;
    for j in 0..N {
        for i in 0..N {
            n += within(x as f64 + (i as f64 + 0.5) / N as f64, y as f64 + (j as f64 + 0.5) / N as f64) as usize;
        }
    }
    n as f64 / (N * N) as f64
}

/// A PAM of w x h: `line` along its edge, `inner` in from it, over `fill`; each pixel's alpha times
/// `keep(fx, fy)`.
pub fn pam((w, h): (usize, usize), edge: Edge, inner: f64, line: Option<[i64; 4]>, fill: Option<[i64; 4]>, keep: &dyn Fn(f64, f64) -> f64) -> Vec<u8> {
    let mut out = format!("P7\nWIDTH {w}\nHEIGHT {h}\nDEPTH 4\nMAXVAL 255\nTUPLTYPE RGB_ALPHA\nENDHDR\n").into_bytes();
    out.reserve(w * h * 4);
    let size = (w as f64, h as f64);
    for y in 0..h {
        for x in 0..w {
            let all = inside(edge, size, 0.0, x, y);
            let on = if line.is_some() { (all - inside(edge, size, inner, x, y)).max(0.0) } else { 0.0 };
            // the line over the fill
            let (lc, fc) = (line.unwrap_or([0; 4]), fill.unwrap_or([0; 4]));
            let (la, fa) = (lc[3] as f64 / 255.0 * on, fc[3] as f64 / 255.0 * all);
            let a = la + fa * (1.0 - la);
            for i in 0..3 {
                let v = if a > 0.0 { (lc[i] as f64 * la + fc[i] as f64 * fa * (1.0 - la)) / a } else { 0.0 };
                out.push(v.round() as u8);
            }
            out.push(crate::fades::dithered(a * keep((x as f64 + 0.5) / size.0, (y as f64 + 0.5) / size.1), x, y));
        }
    }
    out
}

pub fn colour(b: &Border) -> Result<[i64; 4]> {
    crate::png4::parse_color(b.color.as_str().unwrap_or("#FFFFFF"))
}

/// The line in a menu's JSON (what a menu made before is known by), only where there is one.
pub fn put(o: &mut Json, border: &Option<Border>) {
    if let (Json::Obj(o), Some(b)) = (o, border) {
        o.push(("border".into(), b.to_json()));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(d: &[u8], w: usize, x: usize, y: usize) -> [u8; 4] {
        let head = d.len() - d[d.windows(7).position(|s| s == b"ENDHDR\n").unwrap() + 7..].len();
        d[head + (y * w + x) * 4..][..4].try_into().unwrap()
    }

    #[test]
    fn a_line_is_as_thick_on_each_side() {
        let d = pam((20, 12), Edge::Square, 3.0, Some([255, 255, 255, 255]), None, &|_, _| 1.0);
        for (x, y) in [(0, 0), (2, 6), (17, 6), (19, 11), (10, 2), (10, 9)] {
            assert_eq!(at(&d, 20, x, y), [255, 255, 255, 255], "{x} {y}");
        }
        for (x, y) in [(3, 3), (16, 6), (10, 8)] {
            assert_eq!(at(&d, 20, x, y)[3], 0, "{x} {y}");
        }
    }

    #[test]
    fn a_line_over_a_fill() {
        let d = pam((20, 12), Edge::Square, 3.0, Some([255, 0, 0, 255]), Some([0, 0, 255, 128]), &|_, _| 1.0);
        assert_eq!((at(&d, 20, 1, 6), at(&d, 20, 10, 6)), ([255, 0, 0, 255], [0, 0, 255, 128]));
        let d = pam((20, 12), Edge::Square, 0.0, None, Some([0, 0, 255, 128]), &|_, _| 1.0);
        assert_eq!(at(&d, 20, 0, 0), [0, 0, 255, 128]);
    }

    #[test]
    fn a_line_round_an_ellipse_and_round_corners() {
        for edge in [Edge::Ellipse, Edge::Rounded(10.0)] {
            let d = pam((60, 40), edge, 4.0, Some([255, 255, 255, 255]), None, &|_, _| 1.0);
            assert_eq!((at(&d, 60, 0, 0)[3], at(&d, 60, 30, 1)[3], at(&d, 60, 1, 20)[3], at(&d, 60, 30, 20)[3]), (0, 255, 255, 0), "{edge:?}");
        }
    }
}
