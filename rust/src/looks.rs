//! What a menu design takes from its pictures: their colours, where they are calm, which part of them to show, and
//! whether words over them can be read (DECISIONS §494). Arithmetic only: no program is started here, and everything is
//! gone through in a fixed order, so the same pictures give the same menu on every computer.

/// A small picture: 8-bit RGB, square pixels.
#[derive(Clone, Debug, Default)]
pub struct Img {
    pub w: usize,
    pub h: usize,
    pub rgb: Vec<u8>,
}

impl Img {
    pub fn px(&self, x: usize, y: usize) -> [u8; 3] {
        let k = (y.min(self.h - 1) * self.w + x.min(self.w - 1)) * 3;
        [self.rgb[k], self.rgb[k + 1], self.rgb[k + 2]]
    }
    /// The pixels of a part of it given in fractions: (x0, y0, x1, y1), never empty
    pub fn part(&self, r: [f64; 4]) -> (usize, usize, usize, usize) {
        let at = |v: f64, n: usize| (v * n as f64).round().clamp(0.0, n as f64) as usize;
        let (x0, y0) = (at(r[0], self.w).min(self.w - 1), at(r[1], self.h).min(self.h - 1));
        (x0, y0, at(r[0] + r[2], self.w).max(x0 + 1), at(r[1] + r[3], self.h).max(y0 + 1))
    }
}

pub fn luma(p: [u8; 3]) -> f64 {
    0.2126 * p[0] as f64 + 0.7152 * p[1] as f64 + 0.0722 * p[2] as f64
}

fn linear(v: f64) -> f64 {
    let v = v / 255.0;
    if v <= 0.04045 {
        v / 12.92
    } else {
        ((v + 0.055) / 1.055).powf(2.4)
    }
}

/// The light a colour gives, as contrast is counted (WCAG)
pub fn light(p: [f64; 3]) -> f64 {
    0.2126 * linear(p[0]) + 0.7152 * linear(p[1]) + 0.0722 * linear(p[2])
}

pub fn contrast(a: f64, b: f64) -> f64 {
    (a.max(b) + 0.05) / (a.min(b) + 0.05)
}

/// OKLab: lightness 0..1, and two axes of colour
pub fn oklab(p: [f64; 3]) -> [f64; 3] {
    let (r, g, b) = (linear(p[0]), linear(p[1]), linear(p[2]));
    let l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b).cbrt();
    let m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b).cbrt();
    let s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b).cbrt();
    [
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    ]
}

fn wide(p: [u8; 3]) -> [f64; 3] {
    [p[0] as f64, p[1] as f64, p[2] as f64]
}

fn of_oklab(c: [f64; 3]) -> [f64; 3] {
    let l = (c[0] + 0.3963377774 * c[1] + 0.2158037573 * c[2]).powi(3);
    let m = (c[0] - 0.1055613458 * c[1] - 0.0638541728 * c[2]).powi(3);
    let s = (c[0] - 0.0894841775 * c[1] - 1.2914855480 * c[2]).powi(3);
    let back = |v: f64| 255.0 * if v <= 0.0031308 { v * 12.92 } else { 1.055 * v.max(0.0).powf(1.0 / 2.4) - 0.055 };
    [
        back(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
        back(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
        back(-0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s),
    ]
}

/// A colour of this lightness, strength and hue (degrees); as strong as the screen can show, never another hue
pub fn oklch(l: f64, c: f64, hue: f64) -> [u8; 3] {
    let (sin, cos) = hue.to_radians().sin_cos();
    let mut c = c;
    loop {
        let p = of_oklab([l, c * cos, c * sin]);
        if c <= 0.001 || p.iter().all(|v| (-0.5..=255.5).contains(v)) {
            return p.map(|v| v.round().clamp(0.0, 255.0) as u8);
        }
        c -= 0.002;
    }
}

pub fn hex(p: [u8; 3]) -> String {
    format!("#{:02X}{:02X}{:02X}", p[0], p[1], p[2])
}

/// "#RRGGBB" or "#RRGGBBAA": the colour and how opaque it is
pub fn colour(text: &str) -> ([f64; 3], f64) {
    let v = |k: usize| text.get(k..k + 2).and_then(|x| i64::from_str_radix(x, 16).ok()).unwrap_or(0) as f64;
    ([v(1), v(3), v(5)], if text.len() >= 9 { v(7) / 255.0 } else { 1.0 })
}

/// A share of one colour and the rest of another. The hue is turned the short way and the strength is kept: straight
/// through the middle, brown and violet would make grey. Hues more than 90 degrees apart have no way between them that
/// is either: the one with the greater share stays.
pub fn mix(own: &str, other: &str, share: f64) -> String {
    let (a, b) = (oklab(colour(own).0), oklab(colour(other).0));
    let of = |c: [f64; 3]| ((c[1] * c[1] + c[2] * c[2]).sqrt(), c[2].atan2(c[1]).to_degrees());
    let ((ca, ha), (cb, hb)) = (of(a), of(b));
    let turn = (hb - ha + 180.0).rem_euclid(360.0) - 180.0;
    let hue = match (ca < 0.01, cb < 0.01) {
        (true, false) => hb,
        (_, true) => ha,
        _ if turn.abs() > 90.0 => if share > 0.5 { hb } else { ha },
        _ => ha + turn * share,
    };
    hex(oklch(a[0] * (1.0 - share) + b[0] * share, ca * (1.0 - share) + cb * share, hue))
}

/// The darkest and the lightest of a part, as light; a few odd points count for nothing
pub fn light_range(img: &Img, part: [f64; 4]) -> (f64, f64) {
    let (x0, y0, x1, y1) = img.part(part);
    let mut all: Vec<f64> = (y0..y1).step_by(2).flat_map(|y| (x0..x1).step_by(2).map(move |x| (x, y))).map(|(x, y)| light(wide(img.px(x, y)))).collect();
    all.sort_by(f64::total_cmp);
    let at = |share: f64| all[((all.len() - 1) as f64 * share).round() as usize];
    (at(0.02), at(0.98))
}

/// How different two colours look
pub fn distance(a: &str, b: &str) -> f64 {
    let (a, b) = (oklab(colour(a).0), oklab(colour(b).0));
    (0..3).map(|i| (a[i] - b[i]).powi(2)).sum::<f64>().sqrt()
}

/// The share of skin in it is counted with this (wood and sand count too)
pub fn is_skin(lab: [f64; 3]) -> bool {
    let c = (lab[1] * lab[1] + lab[2] * lab[2]).sqrt();
    let hue = lab[2].atan2(lab[1]).to_degrees();
    (0.03..=0.16).contains(&c) && (30.0..=75.0).contains(&hue) && (0.35..=0.9).contains(&lab[0])
}

/// The two hues of the pictures: the one there is most of, and another at least 60 degrees away with a share of
/// its own. None: they have no colour. `below`: only what is darker than this counts.
pub fn hues(pictures: &[(&Img, [f64; 4])], below: f64) -> (Option<f64>, Option<f64>) {
    let mut bins = [0f64; 24];
    let mut seen = 0usize;
    for (img, part) in pictures {
        let (x0, y0, x1, y1) = img.part(*part);
        for y in (y0..y1).step_by(2) {
            for x in (x0..x1).step_by(2) {
                let lab = oklab(wide(img.px(x, y)));
                let c = (lab[1] * lab[1] + lab[2] * lab[2]).sqrt();
                seen += 1;
                if c > 0.02 && lab[0] < below {
                    let hue = lab[2].atan2(lab[1]).to_degrees().rem_euclid(360.0);
                    bins[(hue / 15.0) as usize % 24] += c.powf(1.5);
                }
            }
        }
    }
    let smooth: Vec<f64> = (0..24).map(|i| bins[i] + 0.5 * (bins[(i + 23) % 24] + bins[(i + 1) % 24])).collect();
    let most = |ok: &dyn Fn(usize) -> bool| (0..24).filter(|i| ok(*i)).fold(None, |b: Option<usize>, i| if b.is_none_or(|b| smooth[i] > smooth[b]) { Some(i) } else { b });
    let Some(first) = most(&|_| true).filter(|i| smooth[*i] > seen.max(1) as f64 * 0.0012) else { return (None, None) };
    let away = |i: usize| {
        let d = (i as i64 - first as i64).rem_euclid(24);
        d.min(24 - d) >= 4
    };
    let second = most(&away).filter(|i| smooth[*i] >= 0.15 * smooth[first]);
    let middle = |i: usize| i as f64 * 15.0 + 7.5;
    (Some(middle(first)), second.map(middle))
}

/// The colours a design may ask for by name, from the pictures' two hues ("" where they have none)
#[derive(Clone, Debug, Default)]
pub struct Palette {
    pub first: Option<f64>,
    pub second: Option<f64>,
    /// the hue of the shadows: what is laid over a picture to darken it blends with them
    pub dark: Option<f64>,
}

impl Palette {
    pub fn of(pictures: &[(&Img, [f64; 4])]) -> Palette {
        let (first, second) = hues(pictures, 2.0);
        Palette { first, second, dark: hues(pictures, 0.4).0.or(first) }
    }
    /// The hue of the shadows in that part of a picture, where they have one
    pub fn shadows(&mut self, img: &Img, part: [f64; 4]) {
        self.dark = hues(&[(img, part)], 0.4).0.or(self.dark);
    }
    pub fn named(&self, name: &str) -> Option<String> {
        let (one, two) = (self.first?, self.second.or(self.first)?);
        Some(hex(match name {
            "deep" => oklch(0.17, 0.05, self.dark.unwrap_or(one)),
            "paper" => oklch(0.95, 0.012, one),
            "ink" => oklch(0.97, 0.015, one),
            "dark" => oklch(0.27, 0.02, one),
            // (no stage has a brown or an olive curtain: wine red and bottle green are the nearest that are)
            "cloth" => oklch(0.29, 0.095, if (35.0..75.0).contains(&one) { 25.0 } else if (75.0..120.0).contains(&one) { 155.0 } else { one }),
            "accent" => oklch(0.82, 0.15, two),
            "accent_on_paper" => oklch(0.50, 0.15, two),
            _ => return None,
        }))
    }
}

/// How much goes on in a part of the picture: 1 is a clear sky, 5 a crowd
pub fn busy(img: &Img, part: [f64; 4]) -> f64 {
    let (x0, y0, x1, y1) = img.part(part);
    let (mut n, mut sum, mut square, mut slope, mut skin) = (0f64, 0f64, 0f64, 0f64, 0f64);
    for y in (y0..y1).step_by(2) {
        for x in (x0..x1).step_by(2) {
            let lab = oklab(wide(img.px(x, y)));
            let (right, down) = (oklab(wide(img.px(x + 2, y)))[0], oklab(wide(img.px(x, y + 2)))[0]);
            n += 1.0;
            sum += lab[0];
            square += lab[0] * lab[0];
            slope += ((right - lab[0]).powi(2) + (down - lab[0]).powi(2)).sqrt();
            skin += is_skin(lab) as u8 as f64;
        }
    }
    let mean = sum / n;
    100.0 * slope / n / 2.0 + 10.0 * (square / n - mean * mean).max(0.0).sqrt() + 6.0 * skin / n
}

/// The largest part of `inside` that has the shape `ratio` (width by height as it is seen), where most is to be
/// seen: 9 places are tried. Fractions of the picture: x, y, width, height.
pub fn crop(img: &Img, inside: [f64; 4], ratio: f64) -> [f64; 4] {
    let (bw, bh) = (inside[2] * img.w as f64, inside[3] * img.h as f64);
    let (w, h) = if bw / bh > ratio { (bh * ratio, bh) } else { (bw, bw / ratio) };
    let (fw, fh) = (w / img.w as f64, h / img.h as f64);
    let (roomx, roomy) = (inside[2] - fw, inside[3] - fh);
    if roomx < 0.004 && roomy < 0.004 {
        return inside.map(|v| round4(v));
    }
    let mut best = (f64::MIN, inside[0] + roomx / 2.0, inside[1] + roomy / 2.0);
    // (from the middle outwards: of two alike the one nearer to the middle)
    for k in [4, 3, 5, 2, 6, 1, 7, 0, 8] {
        let (x, y) = (inside[0] + roomx * k as f64 / 8.0, inside[1] + roomy * k as f64 / 8.0);
        let v = interest(img, [x, y, fw, fh]) * (1.0 - 0.03 * (k as f64 - 4.0).abs());
        if v > best.0 {
            best = (v, x, y);
        }
    }
    [best.1, best.2, fw, fh].map(round4)
}

fn round4(v: f64) -> f64 {
    (v * 10000.0).round() / 10000.0
}

/// How much there is to see in a part: its edges, more in its middle, and skin
fn interest(img: &Img, part: [f64; 4]) -> f64 {
    let (x0, y0, x1, y1) = img.part(part);
    let (cx, cy) = ((x0 + x1) as f64 / 2.0, (y0 + y1) as f64 / 2.0);
    let (rx, ry) = ((x1 - x0) as f64 / 2.0, (y1 - y0) as f64 / 2.0);
    let (mut n, mut v) = (0f64, 0f64);
    for y in (y0..y1).step_by(3) {
        for x in (x0..x1).step_by(3) {
            let p = img.px(x, y);
            let edge = ((luma(img.px(x + 3, y)) - luma(p)).powi(2) + (luma(img.px(x, y + 3)) - luma(p)).powi(2)).sqrt() / 255.0;
            let near = 1.0 - 0.5 * (((x as f64 - cx) / rx).powi(2) + ((y as f64 - cy) / ry).powi(2)).min(1.0);
            n += 1.0;
            v += near * (edge + 0.2 * is_skin(oklab(wide(p))) as u8 as f64);
        }
    }
    v / n.max(1.0)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plain(p: [u8; 3]) -> Img {
        Img { w: 48, h: 27, rgb: p.repeat(48 * 27) }
    }

    fn halves(a: [u8; 3], b: [u8; 3]) -> Img {
        let row = [a.repeat(36), b.repeat(12)].concat();
        Img { w: 48, h: 27, rgb: row.repeat(27) }
    }

    const WHOLE: [f64; 4] = [0.0, 0.0, 1.0, 1.0];

    /// A veil over the night sky of a picture full of warm lamps is blue
    #[test]
    fn a_veil_has_the_hue_of_the_shadows_under_it() {
        let img = halves([230, 150, 60], [14, 24, 62]);
        let mut p = Palette::of(&[(&plain([230, 150, 60]), WHOLE)]);
        assert!((60.0..90.0).contains(&p.first.unwrap()), "{p:?}");
        p.shadows(&img, [0.8, 0.0, 0.2, 1.0]);
        assert!((255.0..285.0).contains(&p.dark.unwrap()), "{p:?}");
        let was = p.dark;
        p.shadows(&img, [0.0, 0.0, 0.5, 1.0]);
        assert_eq!(p.dark, was, "there is no shadow there");
    }

    #[test]
    fn the_same_colours_on_every_computer() {
        // (written down, so that another computer or another compiler cannot move them)
        let (red, blue, grey) = (halves([150, 20, 24], [40, 70, 160]), halves([30, 60, 150], [220, 120, 40]), plain([90, 90, 90]));
        let p = Palette::of(&[(&red, WHOLE)]);
        assert_eq!((p.first, p.second), (Some(22.5), Some(262.5)));
        assert_eq!(p.named("cloth").unwrap(), "#511014");
        assert_eq!(Palette::of(&[(&blue, WHOLE)]).second, Some(52.5));
        assert_eq!(Palette::of(&[(&grey, WHOLE)]).first, None);
        assert_eq!(Palette::of(&[(&grey, WHOLE)]).named("deep"), None);
    }

    #[test]
    fn colours_there_and_back() {
        for c in ["#F0CF94", "#070B22", "#FFFFFF", "#000000", "#0057D9"] {
            assert_eq!(mix(c, "#FF0000", 0.0), c);
        }
        // (brown and violet: a warm red as strong as both, not grey; brown and blue: brown)
        let strong = |c: &str| { let v = oklab(colour(c).0); (v[1] * v[1] + v[2] * v[2]).sqrt() };
        let violet = hex(oklch(0.5, 0.15, 330.0));
        assert!(strong(&mix("#9A6430", &violet, 0.4)) > 0.1);
        let hue = |c: &str| { let v = oklab(colour(c).0); v[2].atan2(v[1]).to_degrees() };
        assert!((hue(&mix("#9A6430", &hex(oklch(0.5, 0.15, 260.0)), 0.4)) - hue("#9A6430")).abs() < 3.0);
        assert!(contrast(light([255.0; 3]), light([0.0; 3])) > 20.9);
        assert!(distance("#FFFFFF", "#FFFFFE") < 0.01);
    }

    #[test]
    fn a_crop_has_its_shape_and_what_is_to_be_seen() {
        let mut img = plain([20, 20, 20]);
        for y in 5..20 {
            for x in 36..46 {
                let v = if (x / 2 + y / 2) % 2 == 0 { 230 } else { 30 };
                let k = (y * 48 + x) * 3;
                img.rgb[k..k + 3].copy_from_slice(&[v; 3]);
            }
        }
        let c = crop(&img, WHOLE, 0.8);
        assert!((c[2] * 48.0 / (c[3] * 27.0) - 0.8).abs() < 0.01, "{c:?}");
        assert!(c[0] > 0.4, "{c:?}");
        assert_eq!(crop(&img, WHOLE, 48.0 / 27.0), WHOLE);
        assert!(busy(&img, [0.75, 0.2, 0.2, 0.5]) > 5.0 * busy(&img, [0.0, 0.0, 0.5, 1.0]) + 1.0);
    }
}
