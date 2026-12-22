// what comes from the real world: the light of photographed studios (HDRI) and what real surfaces are like (slope, roughness, colour).  All of it is CC0: polyhaven.com, ambientcg.com
use crate::math::*;
use std::f32::consts::PI;
fn bytes(p: &str) -> Vec<u8> { std::fs::read(p).unwrap_or_else(|e| panic!("{p}: {e}")) }
/// light from all round, its mean over the sphere 1; straight ahead (-z) is the middle of the picture
pub struct Sky { w: usize, h: usize, d: Vec<V3>, cw: usize, ch: usize, al: Vec<(f32, u32)>, pd: Vec<f32> }
impl Sky {
    pub fn load(p: &str) -> Sky {
        let b = bytes(p); let u = |i: usize| u32::from_le_bytes(b[i * 4..i * 4 + 4].try_into().unwrap()); let (w, h) = (u(0) as usize, u(1) as usize); let f = |i: usize| f32::from_bits(u(i + 2));
        let d: Vec<V3> = (0..w * h).map(|i| v(f(i * 3), f(i * 3 + 1), f(i * 3 + 2))).collect();
        // which way to look for it: cells of two by two points, each as often as it gives light
        let (cw, ch) = (w / 2, h / 2); let mut q: Vec<f32> = (0..cw * ch).map(|i| { let (x, y) = (i % cw * 2, i / cw * 2); let l = [(0, 0), (1, 0), (0, 1), (1, 1)].iter().map(|o| d[(y + o.1) * w + x + o.0].lum()).fold(0f32, f32::max); (l + 0.02) * ((i / cw) as f32 + 0.5).mul_add(PI / ch as f32, 0.).sin() }).collect();
        let sum: f64 = q.iter().map(|x| *x as f64).sum(); let n = q.len(); for x in q.iter_mut() { *x = (*x as f64 / sum * n as f64) as f32 }
        let pd = (0..n).map(|i| { let s = ((i / cw) as f32 + 0.5).mul_add(PI / ch as f32, 0.).sin(); q[i] / (2. * PI * PI * s) }).collect();
        let mut al = vec![(1f32, 0u32); n]; let (mut lo, mut hi): (Vec<usize>, Vec<usize>) = (0..n).partition(|&i| q[i] < 1.);
        while let (Some(&a), Some(&b)) = (lo.last(), hi.last()) { lo.pop(); al[a] = (q[a], b as u32); q[b] -= 1. - q[a]; if q[b] < 1. { hi.pop(); lo.push(b) } } for i in lo.into_iter().chain(hi) { al[i] = (1., i as u32) }
        Sky { w, h, d, cw, ch, al, pd }
    }
    #[inline(always)] fn uv(d: V3) -> (f32, f32) { (d.x.atan2(-d.z) * (0.5 / PI) + 0.5, d.y.clamp(-1., 1.).acos() * (1. / PI)) }
    #[inline(always)] pub fn at(&self, d: V3) -> V3 { let (u, w) = Sky::uv(d); let (x, y) = (u * self.w as f32 - 0.5, w * self.h as f32 - 0.5); let (fx, fy) = (x.floor(), y.floor()); let (a, b) = (x - fx, y - fy); let g = |i: i32, j: i32| self.d[j.clamp(0, self.h as i32 - 1) as usize * self.w + i.rem_euclid(self.w as i32) as usize]; let (i, j) = (fx as i32, fy as i32); mix3(mix3(g(i, j), g(i + 1, j), a), mix3(g(i, j + 1), g(i + 1, j + 1), a), b) }
    /// how likely `pick` is to look that way, for each unit of solid angle
    #[inline(always)] pub fn pdf(&self, d: V3) -> f32 { let (u, w) = Sky::uv(d); let i = ((u * self.cw as f32) as usize).min(self.cw - 1); let j = ((w * self.ch as f32) as usize).min(self.ch - 1); self.pd[j * self.cw + i] }
    #[inline(always)] pub fn pick(&self, a: (f32, f32), b: (f32, f32)) -> V3 { let n = self.al.len(); let x = a.0 * n as f32; let i = (x as usize).min(n - 1); let i = if a.1 < self.al[i].0 { i } else { self.al[i].1 as usize };
        let u = ((i % self.cw) as f32 + b.0) / self.cw as f32; let w = ((i / self.cw) as f32 + b.1) / self.ch as f32; let (st, ct) = (w * PI).sin_cos(); let (sp, cp) = ((u - 0.5) * 2. * PI).sin_cos(); v(st * sp, ct, -st * cp) }
}
/// what a surface is like at a point: its slope along the picture and up it, how rough, a mask or its height, its colour; and how much its slope varies inside the pixel, which makes it rougher
#[derive(Clone, Copy)] pub struct Skin { pub sx: f32, pub sy: f32, pub r: f32, pub m: f32, pub c: V3, pub var: f32 }
pub struct Tex { lv: Vec<(usize, Vec<[u8; 8]>)>, lin: Vec<f32> }
impl Tex {
    pub fn load(p: &str) -> Tex {
        let b = bytes(p); let n = ((b.len() / 8) as f64).sqrt() as usize; let lin: Vec<f32> = (0..256).map(|i| { let x = i as f32 / 255.; if x <= 0.04045 { x / 12.92 } else { ((x + 0.055) / 1.055).powf(2.4) } }).collect(); let back = |x: f32| if x <= 0.0031308 { x * 12.92 } else { 1.055 * x.powf(1. / 2.4) - 0.055 };
        let mut f: Vec<[f32; 8]> = b.chunks(8).map(|c| [(c[0] as f32 - 128.) / 127., (c[1] as f32 - 128.) / 127., c[2] as f32 / 255., c[3] as f32 / 255., lin[c[4] as usize], lin[c[5] as usize], lin[c[6] as usize], 0.]).collect(); let mut m = n; let mut lv = vec![];
        loop { lv.push((m, f.iter().map(|c| { let q = |x: f32| (x.clamp(0., 1.) * 255. + 0.5) as u8; let s = |x: f32| (x * 127. + 128.5).clamp(0., 255.) as u8; [s(c[0]), s(c[1]), q(c[2]), q(c[3]), q(back(c[4])), q(back(c[5])), q(back(c[6])), q((c[7]).sqrt() * 2.)] }).collect())); if m <= 4 { break }
            let h = m / 2; f = (0..h * h).map(|i| { let (x, y) = (i % h * 2, i / h * 2); let k = [f[y * m + x], f[y * m + x + 1], f[(y + 1) * m + x], f[(y + 1) * m + x + 1]]; let mut o = [0f32; 8]; for (j, o) in o.iter_mut().enumerate() { *o = k.iter().map(|c| c[j]).sum::<f32>() * 0.25 } let sq = k.iter().map(|c| c[0] * c[0] + c[1] * c[1]).sum::<f32>() * 0.25; o[7] += (sq - o[0] * o[0] - o[1] * o[1]).max(0.) * 0.5; o }).collect(); m = h }
        Tex { lv, lin }
    }
    /// at (u, w), in sides of the picture (it repeats), seen through a pixel `foot` wide
    #[inline(always)] pub fn at(&self, u: f32, w: f32, foot: f32, r: f32) -> Skin {
        let l = ((foot * self.lv[0].0 as f32).max(1.).log2() + r - 0.5).round().clamp(0., self.lv.len() as f32 - 1.) as usize; let (n, d) = (self.lv[l].0, &self.lv[l].1); let (x, y) = (u * n as f32 - 0.5, w * n as f32 - 0.5); let (fx, fy) = (x.floor(), y.floor()); let (a, b) = (x - fx, y - fy); let k = n as i32 - 1; let (i, j) = (fx as i32, fy as i32);
        let g = |i: i32, j: i32| &d[((j & k) * n as i32 + (i & k)) as usize]; let q = [g(i, j), g(i + 1, j), g(i, j + 1), g(i + 1, j + 1)]; let ww = [(1. - a) * (1. - b), a * (1. - b), (1. - a) * b, a * b]; let f = |c: usize| q[0][c] as f32 * ww[0] + q[1][c] as f32 * ww[1] + q[2][c] as f32 * ww[2] + q[3][c] as f32 * ww[3]; let z = |c: usize| self.lin[q[0][c] as usize] * ww[0] + self.lin[q[1][c] as usize] * ww[1] + self.lin[q[2][c] as usize] * ww[2] + self.lin[q[3][c] as usize] * ww[3];
        let vr = f(7) * (0.5 / 255.); Skin { sx: (f(0) - 128.) * (1. / 127.), sy: (f(1) - 128.) * (1. / 127.), r: f(2) * (1. / 255.), m: f(3) * (1. / 255.), c: v(z(4), z(5), z(6)), var: vr * vr }
    }
}
pub const SKIES: [&str; 4] = ["wooden_studio_05", "wooden_studio_17", "ferndale_studio_07", "wooden_studio_19"];
/// a room with one big round lamp and a tall one, dark all round; a cloth of light over everything; a warm roof, two tubes and a round lamp; soft light from every side
pub const ROUND: i8 = 0; pub const ROOF: i8 = 1; pub const WARM: i8 = 2; pub const SOFT: i8 = 3;
pub const TEXS: [&str; 7] = ["Fingerprints009", "Scratches003", "Metal009", "Concrete030", "Rust005", "SurfaceImperfections003", "SurfaceImperfections013"];
pub const FINGER: usize = 0; pub const SCRATCH: usize = 1; pub const BRUSH: usize = 2; pub const STONE: usize = 3; pub const RUST: usize = 4; pub const STREAK: usize = 5; pub const FLAKE: usize = 6;
pub struct Maps { pub sky: Vec<Sky>, pub tex: Vec<Tex> }
impl Maps { pub fn load(root: &str) -> Maps { std::thread::scope(|s| { let a: Vec<_> = SKIES.iter().map(|n| s.spawn(move || Sky::load(&format!("{root}/hdri/{n}.bin")))).collect(); let b: Vec<_> = TEXS.iter().map(|n| s.spawn(move || Tex::load(&format!("{root}/tex/{n}.bin")))).collect(); Maps { sky: a.into_iter().map(|x| x.join().unwrap()).collect(), tex: b.into_iter().map(|x| x.join().unwrap()).collect() } }) } }
