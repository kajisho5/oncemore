use crate::{font::*, math::*, post::*, rt::*};
use std::collections::HashMap;
pub struct Kit { pub font: Vec<Font>, pub mesh: Vec<Mesh>, id: HashMap<&'static str, (u16, f32)>, vox: Vec<(V3, u32)>, vc: f32, parts: Vec<(f32, String)> }
pub const YEL: V3 = v(1.0, 0.56, 0.003);
const WHITE: V3 = v(0.96, 0.96, 0.94); const GREY: V3 = v(0.55, 0.55, 0.56);
const FONTS: [&str; 7] = ["any150", "any100", "arcx", "arcxm", "arcc", "mono", "monob"];
const A150: usize = 0; const ARX: usize = 2; const ARM: usize = 3; const ARC: usize = 4; const MONO: usize = 5; const MONOB: usize = 6;
fn cam(p: V3, at: V3, roll: f32, fov: f32, lens: f32, focus: f32) -> Cam { Cam { p, at, roll, fov, lens, focus } }
fn lit(p: V3, u: V3, w: V3, e: V3, vol: f32) -> Light { Light { p, u, v: w, e, two: true, see: false, vol } }
fn put(s: &mut Scene, shape: Shape, p: V3, m: M3, h: V3, mat: Mat) { s.objs.push(Obj { shape, x: xf(p, m, h), mat }) }
fn lab(f: usize, s: &str, x: f32, y: f32, size: f32, track: f32, col: V3, a: f32, al: i8) -> Label { Label { f, s: s.into(), x, y, size, track, col, a, al } }
/// where a point lands on the 1920 x 1080 frame, and how many pixels one unit has there
fn proj(c: &Cam, p: V3) -> Option<(f32, f32, f32)> { let f = (c.at - c.p).norm(); let r0 = f.cross(V3::Y).norm(); let u0 = r0.cross(f); let (s, k) = c.roll.sin_cos(); let (r, u) = (r0 * k + u0 * s, u0 * k - r0 * s); let d = p - c.p; let z = d.dot(f); if z < 0.05 { return None } let t = 540. / ((c.fov.to_radians() * 0.5).tan() * z); Some((960. + d.dot(r) * t, 540. - d.dot(u) * t, t)) }
/// moves a camera along its own direction and sideways until the points lie between two columns of the frame
fn fit(mut c: Cam, pts: &[V3], x0: f32, x1: f32) -> Cam { for _ in 0..14 { let (mut a, mut b, mut u, mut n) = (f32::MAX, f32::MIN, 0., 0.); for p in pts { if let Some((x, _, t)) = proj(&c, *p) { a = a.min(x); b = b.max(x); u += t; n += 1. } } let k = ((b - a) / (x1 - x0)).clamp(0.7, 1.4); let d = c.p - c.at; let f = (c.at - c.p).norm(); let r = f.cross(V3::Y).norm(); let mv = r * (((a + b) - (x0 + x1)) * 0.5 / (u / n)); c.p = c.at + d * k + mv; c.at = c.at + mv; c.p.y = c.p.y.max(0.14); } c }
fn base(c: Cam) -> Scene { Scene { objs: vec![], lights: vec![], cam: c, env: Env { top: v(0.003, 0.0035, 0.005), mid: v(0.010, 0.009, 0.009), bot: V3::O, band: 6. },
    floor: Some(Floor { y: 0., mat: mat(v(0.011, 0.011, 0.012), 0., 0.30).coat(1., 0.13), tile: 0., smudge: 0.7 }), fog: (v(0.006, 0.0055, 0.005), 0.02), vol: 0., depth: 5, look: LOOK, labels: vec![] } }
const DISC: Mat = mat(v(0.86, 0.87, 0.90), 1., 0.13).kind(1);
fn gloss() -> Mat { mat(YEL, 0., 0.38).coat(1., 0.05) }
impl Kit {
    pub fn new(root: &str) -> Kit {
        let font: Vec<Font> = FONTS.iter().map(|f| Font::load(&format!("{root}/fonts/{f}.txt"))).collect();
        let (mut mesh, mut id) = (vec![], HashMap::new());
        for (n, s, f, depth, bev, tr) in [("RUST", "RUST", A150, 0.62, 0.05, 0.012), ("13", "13.0×", A150, 0.34, 0.035, 0.0), ("0", "0", A150, 0.5, 0.05, 0.), ("2.0", "2.0", A150, 0.4, 0.04, 0.01)] {
            let mut t = Tris::default(); let w = font[f].words(s, 1., depth, bev, tr, &mut t); id.insert(n, (mesh.len() as u16, w)); mesh.push(Mesh::new(&t)); }
        // PYTHON in cubes
        let vc = 1. / 17.; let mut vox = vec![]; { let f = &font[1]; let (l, w) = f.layout("PYTHON", 0.03 * f.em); let k = 1. / f.cap;
            for (li, (c, x)) in l.iter().enumerate() { let con = f.lines(*c, 2.); let adv = f.g[c].adv * k; let x0 = (x - w * 0.5) * k; for iy in 0..17 { for ix in 0..(adv / vc) as i32 + 1 { let q = [(ix as f32 + 0.5) * vc / k, (iy as f32 + 0.5) * vc / k];
                if con.iter().filter(|c| inside(c, q)).count() % 2 == 1 { for iz in 0..7 { vox.push((v(x0 + (ix as f32 + 0.5) * vc, (iy as f32 + 0.5) * vc, (iz as f32 - 3.) * vc), li as u32)) } } } } } }
        let parts = std::fs::read_to_string(format!("{root}/data/parts.txt")).unwrap().lines().filter_map(|l| { let (a, b) = l.split_once(' ')?; Some((a.parse().ok()?, b.to_string())) }).collect();
        Kit { font, mesh, id, vox, vc, parts }
    }
    fn word(&self, s: &mut Scene, n: &str, p: V3, m: M3, k: f32, mt: Mat) -> f32 { let (i, w) = self.id[n]; put(s, Shape::Mesh(i), p, m, v(k, k, k), mt); w * k }
    /// f: frames of the film (30 a second, 48 a bar)
    pub fn scene(&self, f: f32) -> Scene { let bar = (f / 48.) as i32 + 1; let t = f / 30.;
        match bar { ..=2 => self.planet(t), 3..=4 => self.python(t - 3.2, 0.), 5..=6 => self.python(t - 6.4, 1.), 7..=8 => self.burst(t - 9.6), 9..=10 => self.rust(t - 12.8), 11..=22 => self.row(t - 16.), 23..=26 => self.cases(t - 35.2), 27..=28 => self.zero(t - 41.6), 29..=32 => self.city(t - 44.8), 33..=34 => self.wall(t - 51.2), _ => self.logo(t - 54.4) } }

    fn planet(&self, t: f32) -> Scene {
        let k = smooth(0., 3.2, t); let mut s = base(cam(v(-0.16 + 0.06 * k, 0.50 - 0.06 * k, 0.34), v(0.02, -0.02, -0.78), -0.07, 54., 0.004, 0.9)); s.floor = None; s.fog.1 = 0.; s.depth = 4;
        put(&mut s, Shape::Disc(0.125), V3::O, M3::ry(0.4), v(1., 0.006, 1.), DISC);
        s.lights.push(Light { p: v(0.16, -0.012 + 0.030 * k, -1.35), u: v(0.055, 0., 0.), v: v(0., 0.018, 0.), e: v(1300., 780., 160.), two: true, see: true, vol: 0. });
        s.lights.push(lit(v(0.05, 1.55, -1.12), v(1.25, 0., 0.), v(0., 0., 0.016), v(105., 102., 98.), 0.)); s.lights.push(lit(v(-0.5, 1.35, 0.75), v(0.9, 0., 0.), v(0., 0., 0.014), v(60., 58., 55.), 0.));
        s.env = Env { top: v(0.0010, 0.0010, 0.0014), mid: v(0.022, 0.012, 0.002), bot: v(0.002, 0.001, 0.), band: 9. }; s.look.bloom = 0.15; s.look.streak = 0.16; s.look.exp = 1.2; s.look.vig = 0.55;
        s.labels.push(lab(ARX, "SAME DISC.", 110., 960., 46., 0.02, WHITE, 1., -1)); s
    }
    fn python(&self, t: f32, hot: f32) -> Scene {
        let (x0, x1) = (self.vox.iter().fold(9., |a: f32, p| a.min(p.0.x)) - 0.05, self.vox.iter().fold(-9., |a: f32, p| a.max(p.0.x)) + 0.05); let zf = 4. * self.vc;
        let mut c = fit(cam(v(-2.2, 0.17, 4.6), v(0.0, 0.62, 0.), 0.03, 40., 0.012, 0.), &[v(x0, 0.5, zf), v(x1, 0.5, zf), v(x0, 0.5, -zf), v(x1, 0.5, -zf)], 150., 1770.); c.p = c.p + v(0.22 * t, 0., -0.10 * t); let mut s = base(c); let h = self.vc * 0.5; let open = hot * smooth(0., 3.2, t + 0.8);
        for (i, (p, l)) in self.vox.iter().enumerate() { let r = hv(i as u32 * 3 + 1); let g = hf2(i as u32, 5); let layer = p.z.abs() / self.vc;
            if hot > 0. && layer < 1.5 { if layer < 0.5 { put(&mut s, Shape::Box, *p, M3::I, v(h * 0.99, h * 0.99, h), mat(YEL, 0., 0.5).emit(v(11., 5.2, 0.35) * (open * open)).kind(2)) } continue }
            let crack = noise(*p * v(3.1, 4.3, 0.) + v(*l as f32 * 9., 0., 3.)); let big = smooth(0.52, 0.80, crack); let push = open * (0.012 + 0.30 * big * (0.3 + g)); let d = v(r.x * 0.30 * push, r.y * 0.30 * push, p.z.signum() * push);
            let c = 0.13 + 0.13 * hf2(i as u32, 9); let sh = 0.985 - 0.06 * open * hf2(i as u32, 15);
            put(&mut s, Shape::Box, *p + d + v(0., 0.001, r.z * 0.006), M3::rot(r, 1.5 * push), v(h * sh, h * sh, h * 0.985), mat(v(c, c, c * 1.03), 0., 0.62).bev(0.006)); }
        s.lights.push(lit(v(1.2, 3.1, -3.4), v(3.4, 0., 0.), v(0., 0.5, 0.5), v(4.4, 4.7, 5.4) * (1. - 0.6 * hot), 0.7)); s.lights.push(lit(v(-4.8, 2.8, 3.0), v(0., 0.9, 0.), v(0.7, 0., 0.7), v(9.5, 10., 11.) * (1. - 0.75 * hot), 0.));
        s.vol = 0.05; s.look.vig = 0.6; s.look.bloom = 0.10 + 0.05 * hot; s.look.streak = 0.04 + 0.04 * hot; if hot > 0. { s.look.shaft = Some((0.55, 0.50, 0.40 * open, 0.40)) }
        if hot == 0. { s.labels.push(lab(MONO, "oncemore 1.x", 110., 140., 20., 0.02, GREY, 1., -1)) } s
    }
    fn burst(&self, t: f32) -> Scene {
        let c = v(-0.1, 0.62, 0.); let tt = if t < 0.8 { t } else { 0.8 + (t - 0.8) * 0.06 }; let mut s = base(cam(v(-1.9 + 0.12 * t, 0.42, 4.3), v(0.05, 0.72, 0.), -0.05, 46., 0.022, 3.6)); let h = self.vc * 0.5;
        for (i, (p, _)) in self.vox.iter().enumerate() { let r = hv(i as u32 * 7 + 3); let g = hf2(i as u32, 21); let o = *p - c; let d = v(o.x * 0.55, o.y * 0.9, o.z * 3.2 + r.z * 0.25) + r * 0.35; let sp = 1.0 + 3.0 * g * g; let k = out_expo(tt * 1.1) * sp * 0.85;
            let q = *p + d * k + v(0., 0.25 * k - 0.35 * tt * tt * g, 0.); let q = v(q.x, q.y.max(h), q.z); let cc = 0.05 + 0.06 * hf2(i as u32, 9); let z = h * (0.45 + 0.75 * hf2(i as u32, 33));
            put(&mut s, Shape::Box, q, M3::rot(r, k * 2.6 * (0.3 + g)), v(z, z, z), mat(v(cc, cc, cc * 1.05), 0.1, 0.42).coat(0.6, 0.18).bev(0.005)); }
        s.lights.push(Light { p: v(c.x + 0.05, c.y + 0.05, -1.3), u: v(0.34, 0., 0.), v: v(0., 0.34, 0.), e: v(6.5, 3.2, 0.25), two: true, see: true, vol: 3.2 }); s.lights.push(lit(v(-4., 3., 3.), v(0., 0.9, 0.), v(0.7, 0., 0.7), v(12., 13., 15.), 0.));
        s.vol = 0.05; s.look.shaft = Some((0.50, 0.50, 0.40, 0.6)); s.look.bloom = 0.12; s.look.streak = 0.05; s.labels.push(lab(ARX, "REWRITTEN.", 960., 583., 86., 0.06, WHITE, smooth(0.5, 0.8, t), 0)); s
    }
    fn rust(&self, t: f32) -> Scene {
        let w = self.id["RUST"].1 * 0.59; let mut c = fit(cam(v(-2.0, 0.16, 3.6), v(0.0, 0.62, 0.), 0.035, 43., 0.016, 0.), &[v(-w, 0.6, 0.36), v(w, 0.6, 0.36), v(w, 0.6, -0.36)], 95., 1825.); c.p = c.p + v(0.16 * t, 0., -0.08 * t); let mut s = base(c); self.word(&mut s, "RUST", v(0., 0.0, 0.), M3::ry(0.), 1.18, gloss());
        for i in 0..260u32 { let r = hv(i * 5 + 2); let g = hf2(i, 3); let a = hf2(i, 4) * 6.283; let d = 1.2 + 3.6 * g; let z = 0.012 + 0.04 * hf2(i, 6).powi(3); let p = v(a.cos() * d * 1.3, z, a.sin() * d * 0.8 + 0.4); if p.z.abs() < 0.5 && p.x.abs() < 2.9 { continue } let cc = 0.04 + 0.05 * g; put(&mut s, Shape::Box, p, M3::ry(r.x * 3.), v(z, z, z), mat(v(cc, cc, cc), 0.1, 0.4).coat(0.6, 0.2).bev(0.004)); }
        s.lights.push(lit(v(-1.6, 3.4, 2.6), v(1.9, 0., 0.), v(0., 0.35, 0.5), v(22., 20.6, 18.6), 0.)); s.lights.push(lit(v(7.4, 2.0, 2.6), v(0., 1.2, 0.), v(0.2, 0., -0.5), v(9., 7., 4.4), 0.)); s.lights.push(lit(v(0., 2.7, -3.4), v(4.2, 0., 0.), v(0., 0.14, 0.1), v(9., 4.9, 0.9), 0.55)); s.lights.push(lit(v(-5.4, 0.9, 1.2), v(0., 0.8, 0.), v(0.1, 0., 0.25), v(12., 13., 15.), 0.));
        s.vol = 0.05; s.look.vig = 0.5; s.look.bloom = 0.10; s.look.streak = 0.07; s
    }
    fn row(&self, t: f32) -> Scene {
        let mut s = base(cam(v(-2.75 + 0.12 * t, 0.60, 3.3), v(0.40, 0.50, -0.35), 0.0, 38., 0.016, 3.5)); let m = M3::rz(std::f32::consts::FRAC_PI_2); let turn = |a: f32| M3::ry(a).mm(&m);
        for i in 0..13 { let x = -0.95 + i as f32 * 0.345; put(&mut s, Shape::Disc(0.125), v(x, 0.62, -0.9 - i as f32 * 0.02), turn(0.62).mm(&M3::ry(i as f32 * 0.7)), v(0.62, 0.0045, 0.62), DISC); }
        put(&mut s, Shape::Disc(0.125), v(-1.55, 0.40, 0.85), turn(0.62), v(0.40, 0.0045, 0.40), mat(v(0.16, 0.16, 0.165), 0.2, 0.55).coat(0.3, 0.3));
        self.word(&mut s, "13", v(0.86, 0., 0.62), M3::ry(-0.40), 0.52, gloss());
        s.lights.push(lit(v(-2.6, 3.0, 0.4), v(0.5, 0., 0.3), v(0.1, 0.3, -0.3), v(26., 25., 23.), 0.)); s.lights.push(lit(v(1.4, 2.9, -2.7), v(2.8, 0., 0.), v(0., 0.15, 0.1), v(17., 10., 2.4), 0.)); s.lights.push(lit(v(3.9, 1.6, 2.6), v(0.4, 0., -0.4), v(0., 0.9, 0.), v(9., 8.6, 8.), 0.));
        s.look.vig = 0.5; s.look.streak = 0.06; let x = 110.; s.labels.push(lab(ARX, "MENU RENDERING", x, 168., 44., 0.01, WHITE, 1., -1)); s.labels.push(lab(ARM, "In the time Python makes one, Rust makes thirteen.", x, 222., 19., 0.01, GREY, 1., -1));
        s.labels.push(lab(MONOB, "PYTHON", x, 930., 20., 0.04, GREY, 1., -1)); s.labels.push(lab(ARX, "13.8 s", x, 985., 36., 0., GREY, 1., -1)); s.labels.push(lab(MONOB, "RUST", x + 300., 930., 20., 0.04, YEL_S, 1., -1)); s.labels.push(lab(ARX, "1.06 s", x + 300., 985., 36., 0., YEL_S, 1., -1)); s
    }
    fn grains(&self, s: &mut Scene, done: f32, amp: f32, t: f32) { const N: usize = 57063; let (r0, r1) = (0.30f32, 2.0f32); let g = ((r1 * r1 - r0 * r0) * std::f32::consts::PI / N as f32).sqrt(); let (mut n, mut k) = (0usize, 0); let h = g * 0.40;
        while n < N { let r = r0 + (k as f32 + 0.5) * g; let c = ((6.28318 * r / g).round() as usize).min(N - n).max(1); for j in 0..c { let a = (j as f32 + 0.5 * (k % 2) as f32) / c as f32 * 6.28318; let i = (n + j) as u32; let (sa, ca) = a.sin_cos();
                let wv = amp * (0.5 + 0.5 * (r * 7.5 - t * 3.2 + 0.9 * (a * 3.).sin()).sin()) * smooth(0.3, 0.7, r); let on = i as f32 / N as f32; let late = lin(0., 0.10, done - on * 0.9); let up = (1. - late).powi(2) * (0.25 + 0.9 * hf2(i, 7));
                let q = 0.35 + 0.65 * hf2(i, 8); let m = if late > 0. { mat(YEL * (0.55 + 0.45 * q), 0., 0.35).coat(1., 0.10) } else { mat(v(0.03, 0.03, 0.032), 0., 0.4).coat(0.8, 0.2) }; let hh = h * (1. + wv * 18.);
                put(s, Shape::Box, v(ca * r, hh + if late > 0. { up } else { 0. }, sa * r), M3::ry(-a), v(h, hh, h), m); } n += c; k += 1; } }
    fn cases(&self, t: f32) -> Scene {
        let k = lin(0., 6.0, t); let mut s = base(cam(v(-1.05 + 0.1 * t, 0.62, 1.95), v(0.05, 0.0, -0.05), 0.06, 40., 0.02, 1.75)); self.grains(&mut s, k, 0.055, t);
        s.lights.push(lit(v(2.0, 2.0, -2.4), v(1.4, 0., 0.5), v(0., 0.3, 0.2), v(11., 9.6, 7.4), 0.)); s.lights.push(lit(v(2.8, 1.2, 0.2), v(0., 0.6, 0.), v(0.1, 0., 0.5), v(16., 11., 5.), 0.)); s.lights.push(lit(v(-2.9, 1.3, 1.0), v(0., 0.5, 0.), v(0.3, 0., 0.4), v(8., 9., 11.), 0.));
        s.look.vig = 0.55; let n = (57063. * k) as i32; s.labels.push(lab(ARX, &format!("{},{:03}", n / 1000, n % 1000), 110., 930., 96., 0., WHITE, 1., -1)); s.labels.push(lab(ARM, "cases run through both engines", 114., 984., 21., 0.01, WHITE, 1., -1)); s
    }
    fn zero(&self, t: f32) -> Scene {
        let mut s = base(cam(v(-0.5 + 0.1 * t, 0.78, 3.1), v(0., 0.50, 0.), 0., 40., 0.018, 0.)); self.grains(&mut s, 2., 0.02, t); let (_, w) = self.id["0"]; let _ = w; self.word(&mut s, "0", v(0., 0.06, 0.), M3::ry(-0.12), 0.98, mat(v(0.93, 0.93, 0.92), 0., 0.3).coat(1., 0.05));
        s.lights.push(lit(v(-1.4, 2.8, 1.6), v(1.2, 0., 0.), v(0., 0.3, 0.4), v(15., 14.6, 14.), 0.)); s.lights.push(lit(v(2.7, 1.2, -1.0), v(0., 1.0, 0.), v(0.3, 0., 0.3), v(26., 15., 3.), 0.)); s.lights.push(lit(v(0., 2.2, -3.0), v(3.2, 0., 0.), v(0., 0.2, 0.1), v(12., 8., 2.), 0.));
        s.labels.push(lab(ARX, "DIFFERENCES", 960., 985., 52., 0.22, WHITE, 1., 0)); s
    }
    fn city(&self, t: f32) -> Scene {
        let n = self.parts.len() as f32; let sp = 0.60; let u = t / 6.4; let i0 = 3.0 + u * (n - 7.0); let x = i0 * sp; let rise = smooth(0.62, 1.0, u); let mut s = base(cam(v(x - 1.55, 0.34 + 0.25 * rise, 2.35 + 1.5 * rise), v(x + 0.55, 0.62 + 1.0 * rise, 0.), 0.02, 50., 0.010, 2.9)); s.fog = (v(0.0085, 0.0075, 0.006), 0.05); const K: f32 = 0.16;
        for (i, (r, name)) in self.parts.iter().rev().enumerate() { let cx = i as f32 * sp; if (cx - x).abs() > 9. { continue } let h = r * K * 0.5; put(&mut s, Shape::Box, v(cx, h, 0.), M3::I, v(0.20, h, 0.20), gloss().bev(0.012));
            put(&mut s, Shape::Box, v(cx - 0.02, K * 0.5, 0.52), M3::I, v(0.13, K * 0.5, 0.09), mat(v(0.12, 0.12, 0.125), 0., 0.5).coat(0.5, 0.25).bev(0.008));
            if let Some((px, py, q)) = proj(&s.cam, v(cx, 2. * h + 0.085, 0.)) { let d = (v(cx, 0.5, 0.) - s.cam.p).len(); let a = smooth(1.2, 1.8, d) * (1. - smooth(4.0, 5.0, d)); if a > 0. { s.labels.push(lab(ARC, &format!("{r:.1}×"), px, py - 0.058 * q, 0.125 * q, 0., YEL_S, a, 0)); s.labels.push(lab(ARM, name, px, py, 0.034 * q, 0., WHITE, a, 0)); } } }
        s.lights.push(lit(v(x - 1.5, 3.2, 2.8), v(2.6, 0., 0.), v(0., 0.4, 0.5), v(17., 16., 14.6), 0.)); s.lights.push(lit(v(x + 1.5, 2.4, -2.6), v(4.5, 0., 0.), v(0., 0.25, 0.1), v(12., 7.4, 2.2), 0.)); s.lights.push(lit(v(x + 7.5, 2.2, 3.4), v(0., 1.2, 0.), v(0.3, 0., -0.6), v(6., 5., 3.6), 0.)); s.look.vig = 0.5; s.look.bloom = 0.08; s
    }
    fn wall(&self, t: f32) -> Scene {
        let mut s = base(cam(v(0., 0., 10.4), v(0., 0., 0.), 0., 40., 0., 0.)); s.floor = None; s.fog.1 = 0.; let (cw, ch) = (1.30f32, 1.30f32); let hit = |i: usize| out_back(lin(0., 0.35, t - 0.012 * i as f32 + 0.35), 1.2);
        for i in 0..50 { let (c, r) = (i % 10, i / 10); let (x, y) = ((c as f32 - 4.5) * cw, (2. - r as f32) * ch); let k = hit(i); let big = i < 4; put(&mut s, Shape::Box, v(x, y, -0.2 - (1. - k) * 2.), M3::rx((1. - k) * 1.6), v(cw * 0.47, ch * 0.47, 0.10), if big { gloss() } else { mat(v(0.016, 0.016, 0.018), 0., 0.3).coat(1., 0.09) }.bev(0.02));
            let (num, name) = if i < self.parts.len() { (format!("{:.1}×", self.parts[i].0), self.parts[i].1.clone()) } else { ("5.0×".into(), "All cases".into()) }; let (px, py, u) = proj(&s.cam, v(x, y, -0.1)).unwrap(); let a = smooth(0.85, 1., k); let (c1, c2) = if big { (v(0.02, 0.02, 0.02), v(0.05, 0.04, 0.02)) } else { (YEL_S, v(0.80, 0.80, 0.80)) };
            s.labels.push(lab(ARC, &num, px, py + 0.10 * u, 0.36 * u, 0., c1, a, 0)); let sz = 0.090 * u; let w = width(&self.font[ARM], &name, sz, 0.); let sz = sz.min(sz * cw * 0.84 * u / w); s.labels.push(lab(ARM, &name, px, py + 0.40 * u, sz, 0., c2, a, 0)); }
        s.lights.push(lit(v(-3. + 2. * t, 5.5, 5.5), v(4.2, 0., 0.), v(0., 0.5, 0.5), v(15., 14.4, 13.4), 0.)); s.lights.push(lit(v(8.5, -1., 4.), v(0., 3., 0.), v(0.5, 0., 0.7), v(4., 2.5, 0.7), 0.)); s.lights.push(lit(v(-8.5, 0., 4.), v(0., 3., 0.), v(0.5, 0., -0.7), v(2.4, 2.6, 3.), 0.)); s.look.vig = 0.35; s.look.bloom = 0.06; s
    }
    fn logo(&self, t: f32) -> Scene {
        let mut s = base(cam(v(0.9 - 0.05 * t, 0.62, 4.6), v(0.25, 0.60, 0.), 0., 32., 0.012, 0.)); let m = M3::rz(std::f32::consts::FRAC_PI_2); put(&mut s, Shape::Disc(0.125), v(-1.30, 0.72, -0.12), M3::ry(1.05).mm(&m).mm(&M3::ry(t * 0.4)), v(0.72, 0.005, 0.72), DISC);
        self.word(&mut s, "2.0", v(0.92, 0.0, 0.), M3::ry(-0.10), 0.78, gloss());
        s.lights.push(lit(v(-3.4, 2.4, 2.4), v(0.5, 0., 0.5), v(0., 0.7, 0.), v(24., 23., 22.), 0.)); s.lights.push(lit(v(0.6, 3.0, 2.0), v(1.5, 0., 0.), v(0., 0.25, 0.4), v(9., 8.8, 8.4), 0.)); s.lights.push(lit(v(0.8, 2.0, -2.8), v(3., 0., 0.), v(0., 0.15, 0.1), v(18., 10.5, 2.), 0.)); s.lights.push(lit(v(4.2, 1.0, 0.5), v(0., 1., 0.), v(0.2, 0., 0.4), v(12., 10., 7.), 0.));
        s.labels.push(lab(ARX, "oncemore", 960., 206., 74., -0.01, WHITE, 1., 0)); s.labels.push(lab(ARM, "DVD & Blu-ray authoring. The engine, rewritten in Rust.", 960., 262., 20., 0.01, GREY, 1., 0)); s.labels.push(lab(MONO, "in development   github.com/kajisho5/oncemore", 960., 1012., 17., 0.01, v(0.85, 0.85, 0.85), 1., 0)); s
    }
}
const YEL_S: V3 = v(1.0, 0.815, 0.07);
