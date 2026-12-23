use crate::{bvh::*, font::Tris, maps::*, math::*};
use std::f32::consts::PI;
use std::sync::atomic::{AtomicUsize, Ordering};

#[derive(Clone, Copy, PartialEq, Debug)] pub enum Shape { Box, Mesh(u16), Disc(f32) }
/// kind: 0 as it says, 1 a disc's data side, 2 only light
#[derive(Clone, Copy)] pub struct Mat { pub base: V3, pub metal: f32, pub rough: f32, pub coat: f32, pub crough: f32, pub emit: V3, pub kind: u8, pub bev: f32, pub shade: bool, pub par: V3, pub print: u16, pub f0: f32, pub wave: f32 }
pub const fn mat(base: V3, metal: f32, rough: f32) -> Mat { Mat { base, metal, rough, coat: 0., crough: 0.1, emit: V3::O, kind: 0, bev: 0., shade: true, par: V3::O, print: 0, f0: 0.04, wave: 0. } }
impl Mat {
    pub const fn coat(mut self, c: f32, r: f32) -> Mat { self.coat = c; self.crough = r; self }
    pub const fn emit(mut self, e: V3) -> Mat { self.emit = e; self }
    pub const fn bev(mut self, b: f32) -> Mat { self.bev = b; self }
    pub const fn kind(mut self, k: u8) -> Mat { self.kind = k; self }
    /// a clear coat that mirrors more, on a face that is not quite even
    pub const fn gem(mut self, f0: f32, wave: f32) -> Mat { self.f0 = f0; self.wave = wave; self }
    pub const fn noshade(mut self) -> Mat { self.shade = false; self }
    pub const fn par(mut self, p: V3) -> Mat { self.par = p; self }
    pub const fn print(mut self, n: usize) -> Mat { self.print = n as u16 + 1; self }
}
/// words printed on a box in two inks, at its full size, half of it, a quarter ...
pub struct Print { lv: Vec<(usize, Vec<[u8; 2]>)> }
impl Print {
    pub fn new(n: usize, d: Vec<[u8; 2]>) -> Print { let mut lv = vec![(n, d)]; while lv.last().unwrap().0 > 8 { let (n, d) = lv.last().unwrap(); let m = n / 2; let o = (0..m * m).map(|i| { let (x, y) = (i % m * 2, i / m * 2); let g = |c: usize| ((d[y * n + x][c] as u32 + d[y * n + x + 1][c] as u32 + d[(y + 1) * n + x][c] as u32 + d[(y + 1) * n + x + 1][c] as u32 + 2) / 4) as u8; [g(0), g(1)] }).collect(); lv.push((m, o)) } Print { lv } }
    /// how much of each ink lies at a point, seen through a pixel `foot` wide (all in parts of the print's side)
    #[inline(always)] fn at(&self, u: f32, w: f32, foot: f32, r: f32) -> (f32, f32) { let l = ((foot * self.lv[0].0 as f32).max(1.).log2() + r - 0.5).round().clamp(0., self.lv.len() as f32 - 1.) as usize; let (n, d) = (self.lv[l].0 as i32, &self.lv[l].1); let (x, y) = (u * n as f32 - 0.5, w * n as f32 - 0.5); let (fx, fy) = (x.floor(), y.floor()); let (a, b) = (x - fx, y - fy);
        let g = |i: i32, j: i32| { let q = d[(j.clamp(0, n - 1) * n + i.clamp(0, n - 1)) as usize]; (q[0] as f32, q[1] as f32) }; let m = |p: (f32, f32), q: (f32, f32), t: f32| (p.0 + (q.0 - p.0) * t, p.1 + (q.1 - p.1) * t); let (i, j) = (fx as i32, fy as i32); let c = m(m(g(i, j), g(i + 1, j), a), m(g(i, j + 1), g(i + 1, j + 1), a), b); (c.0 / 255., c.1 / 255.) }
}
/// a colour picture, at its full size, half of it, a quarter ...
pub struct Pic { lv: Vec<(usize, usize, Vec<[u8; 3]>)>, lin: Vec<f32> }
impl Pic {
    pub fn new(w: usize, h: usize, d: &[u8]) -> Pic { let lin: Vec<f32> = (0..256).map(|i| { let x = i as f32 / 255.; if x <= 0.04045 { x / 12.92 } else { ((x + 0.055) / 1.055).powf(2.4) } }).collect(); let back = |x: f32| { let x = x.clamp(0., 1.); ((if x <= 0.0031308 { x * 12.92 } else { 1.055 * x.powf(1. / 2.4) - 0.055 }) * 255. + 0.5) as u8 };
        let mut lv = vec![(w, h, d.chunks(3).map(|c| [c[0], c[1], c[2]]).collect::<Vec<_>>())]; while lv.last().unwrap().1 > 4 { let (w, h, d) = lv.last().unwrap(); let (a, b) = (w / 2, h / 2); let o = (0..a * b).map(|i| { let (x, y) = (i % a * 2, i / a * 2); let g = |c: usize| back((lin[d[y * w + x][c] as usize] + lin[d[y * w + x + 1][c] as usize] + lin[d[(y + 1) * w + x][c] as usize] + lin[d[(y + 1) * w + x + 1][c] as usize]) * 0.25); [g(0), g(1), g(2)] }).collect(); lv.push((a, b, o)) } Pic { lv, lin } }
    /// the colour at a point (0..1 each way, from the top left), seen through a pixel `foot` wide in parts of its width
    #[inline(always)] pub fn at(&self, u: f32, w: f32, foot: f32, r: f32) -> V3 { let l = ((foot * self.lv[0].0 as f32).max(1.).log2() + r - 0.5).round().clamp(0., self.lv.len() as f32 - 1.) as usize; let (nx, ny, d) = &self.lv[l]; let (x, y) = (u * *nx as f32 - 0.5, w * *ny as f32 - 0.5); let (fx, fy) = (x.floor(), y.floor()); let (a, b) = (x - fx, y - fy);
        let g = |i: i32, j: i32| { let q = d[j.clamp(0, *ny as i32 - 1) as usize * nx + i.clamp(0, *nx as i32 - 1) as usize]; v(self.lin[q[0] as usize], self.lin[q[1] as usize], self.lin[q[2] as usize]) }; let (i, j) = (fx as i32, fy as i32); mix3(mix3(g(i, j), g(i + 1, j), a), mix3(g(i, j + 1), g(i + 1, j + 1), a), b) }
}
#[derive(Clone, Copy, PartialEq)] pub struct Xf { pub m: M3, pub p: V3 }
/// placed at p, turned by m, half as large as s on each side
pub fn xf(p: V3, m: M3, s: V3) -> Xf { Xf { m: M3 { a: m.a * s.x, b: m.b * s.y, c: m.c * s.z }, p } }
#[derive(Clone, Copy)] pub struct Obj { pub shape: Shape, pub x: Xf, pub mat: Mat }
#[derive(Clone, Copy)] pub struct Light { pub p: V3, pub u: V3, pub v: V3, pub e: V3, pub two: bool, pub see: bool, pub vol: f32, pub soft: f32 }
#[derive(Clone, Copy)] pub struct Cam { pub p: V3, pub at: V3, pub roll: f32, pub fov: f32, pub lens: f32, pub focus: f32, pub up: V3 }
/// what is round everything: a dark that turns a little lighter at the horizon (all the camera sees of it), and the light of a photographed studio: which, how strong (its mean), turned by how much, and how much of it the floor gets
#[derive(Clone, Copy)] pub struct Env { pub top: V3, pub mid: V3, pub bot: V3, pub band: f32, pub map: i8, pub k: V3, pub rot: f32, pub floor: f32 }
pub const ENV: Env = Env { top: V3::O, mid: V3::O, bot: V3::O, band: 6., map: ROUND, k: V3::O, rot: 0., floor: 0.25 };
#[derive(Clone, Copy)] pub struct Floor { pub y: f32, pub mat: Mat, pub tile: f32, pub smudge: f32 }
#[derive(Clone)] pub struct Scene { pub objs: Vec<Obj>, pub lights: Vec<Light>, pub cam: Cam, pub env: Env, pub floor: Option<Floor>, pub fog: (V3, f32), pub vol: f32, pub wind: V3, pub depth: u32, pub look: crate::post::Look, pub labels: Vec<crate::post::Label> }

/// four triangles, side by side
#[repr(C, align(16))] #[derive(Clone, Copy)] pub struct T4 { v: [[f32; 4]; 9] }
pub struct Mesh { pub q: Vec<T4>, pub t: Vec<[V3; 3]>, pub n: Vec<[V3; 3]>, pub bvh: Bvh, pub b: Bx }
impl Mesh {
    pub fn new(x: &Tris) -> Mesh {
        let mut t = vec![]; let mut n = vec![]; let mut bx = vec![]; let mut all = Bx::E;
        for i in &x.i { let p = i.map(|k| x.v[k as usize]); if (p[1] - p[0]).cross(p[2] - p[0]).len() < 1e-12 { continue }
            let mut b = Bx::E; for q in p { b.add(q); all.add(q) } let e = v(1e-5, 1e-5, 1e-5); b.lo = b.lo - e; b.hi = b.hi + e;
            bx.push(b); t.push([p[0], p[1] - p[0], p[2] - p[0]]); n.push(i.map(|k| x.n[k as usize])); }
        let mut bvh = build(&bx, 4);
        // (in the order of the leaves: neighbours in memory)
        let o = bvh.blocks(); let (mut q, mut tt, mut nn) = (vec![], vec![], vec![]);
        for l in &o { let mut b = T4 { v: [[0.; 4]; 9] }; for k in 0..4 { let (a, c) = if k < l.len() { (t[l[k] as usize], n[l[k] as usize]) } else { ([V3::O; 3], [V3::Y; 3]) }; for e in 0..3 { for x in 0..3 { b.v[e * 3 + x][k] = a[e].get(x) } } tt.push(a); nn.push(c) } q.push(b) }
        Mesh { q, t: tt, n: nn, bvh, b: all }
    }
}
#[repr(C, align(64))] struct Inst { shape: Shape, mov: bool, shade: bool, inv: M3, p: V3, inv1: M3, p1: V3 }
#[inline(always)] fn invert(m: &M3) -> M3 { let (r0, r1, r2) = (m.b.cross(m.c), m.c.cross(m.a), m.a.cross(m.b)); let k = 1. / m.a.dot(r0); M3 { a: r0 * k, b: r1 * k, c: r2 * k } }
impl Inst { #[inline(always)] fn at(&self, time: f32) -> (M3, V3) { if !self.mov { (self.inv, self.p) } else { (self.inv.lerp(&self.inv1, time), mix3(self.p, self.p1, time)) } } }
#[derive(Clone, Copy)] struct Hit { id: u32, tri: u32, a: f32, b: f32, n: V3 }
pub const FLOOR: u32 = u32::MAX; pub const SKY: u32 = u32::MAX - 1;
pub struct First { pub id: Vec<u32>, pub q: Vec<V3>, pub z: Vec<f32>, pub xf: Vec<(M3, V3)>, pub cam: CamX, pub win: (f32, f32, f32, f32) }
#[derive(Clone)] pub struct CamX { p: V3, r: V3, u: V3, f: V3, k: f32, lens: f32, focus: f32 }
impl CamX {
    fn mid(&self, o: &CamX) -> CamX { let m = |a: V3, b: V3| (a + b) * 0.5; CamX { p: m(self.p, o.p), r: m(self.r, o.r), u: m(self.u, o.u), f: m(self.f, o.f), k: (self.k + o.k) * 0.5, lens: 0., focus: self.focus } }
    fn ray(&self, x: f32, y: f32, w: usize, h: usize) -> V3 { let a = w as f32 / h as f32; (self.r * ((x / w as f32 * 2. - 1.) * a * self.k) + self.u * ((1. - y / h as f32 * 2.) * self.k) + self.f).norm() }
    /// where on a w x h picture a point is seen, and how far away
    pub fn see(&self, p: V3, far: bool, w: usize, h: usize) -> Option<(f32, f32, f32)> { let d = if far { p } else { p - self.p }; let z = d.dot(self.f); if z < 1e-3 { return None } let a = w as f32 / h as f32; let k = 1. / (z * self.k); Some(((d.dot(self.r) * k / a + 1.) * 0.5 * w as f32, (1. - d.dot(self.u) * k) * 0.5 * h as f32, if far { 1e6 } else { d.len() })) }
    pub fn near(&self, o: &CamX) -> bool { (self.p - o.p).len() < 2.5 && self.f.dot(o.f) > 0.93 }
}
fn camx(c: &Cam) -> CamX { let f = (c.at - c.p).norm(); let r0 = f.cross(c.up).norm(); let u0 = r0.cross(f); let (s, k) = c.roll.sin_cos();
    CamX { p: c.p, r: r0 * k + u0 * s, u: u0 * k - r0 * s, f, k: (c.fov.to_radians() * 0.5).tan(), lens: c.lens, focus: if c.focus > 0. { c.focus } else { (c.at - c.p).len() } } }
pub struct World<'a> { inst: Vec<Inst>, mat: Vec<Mat>, tlas: Bvh, mesh: &'a [Mesh], print: &'a [Print], pic: &'a [Pic], mp: &'a Maps, sky: Option<&'a Sky>, pix: f32, pub win: (f32, f32, f32, f32), s: &'a Scene, c0: CamX, c1: CamX }
#[inline(always)] fn tri4(o: V3, d: V3, b: &T4, tm: f32) -> Option<(f32, f32, f32, u32)> { use std::arch::x86_64::*; unsafe {
    let g = |k: usize| _mm_load_ps(b.v[k].as_ptr()); let s1 = |x: f32| _mm_set1_ps(x); let (dx, dy, dz) = (s1(d.x), s1(d.y), s1(d.z)); let (ax, ay, az, bx, by, bz) = (g(3), g(4), g(5), g(6), g(7), g(8));
    let (px, py, pz) = (_mm_fmsub_ps(dy, bz, _mm_mul_ps(dz, by)), _mm_fmsub_ps(dz, bx, _mm_mul_ps(dx, bz)), _mm_fmsub_ps(dx, by, _mm_mul_ps(dy, bx)));
    let k = _mm_div_ps(s1(1.), _mm_fmadd_ps(ax, px, _mm_fmadd_ps(ay, py, _mm_mul_ps(az, pz)))); let (sx, sy, sz) = (_mm_sub_ps(s1(o.x), g(0)), _mm_sub_ps(s1(o.y), g(1)), _mm_sub_ps(s1(o.z), g(2)));
    let u = _mm_mul_ps(_mm_fmadd_ps(sx, px, _mm_fmadd_ps(sy, py, _mm_mul_ps(sz, pz))), k); let (qx, qy, qz) = (_mm_fmsub_ps(sy, az, _mm_mul_ps(sz, ay)), _mm_fmsub_ps(sz, ax, _mm_mul_ps(sx, az)), _mm_fmsub_ps(sx, ay, _mm_mul_ps(sy, ax)));
    let w = _mm_mul_ps(_mm_fmadd_ps(dx, qx, _mm_fmadd_ps(dy, qy, _mm_mul_ps(dz, qz))), k); let r = _mm_mul_ps(_mm_fmadd_ps(bx, qx, _mm_fmadd_ps(by, qy, _mm_mul_ps(bz, qz))), k); let z = _mm_setzero_ps();
    let m = _mm_and_ps(_mm_and_ps(_mm_cmpge_ps(u, z), _mm_cmpge_ps(w, z)), _mm_and_ps(_mm_cmple_ps(_mm_add_ps(u, w), s1(1.)), _mm_and_ps(_mm_cmpgt_ps(r, s1(1e-6)), _mm_cmplt_ps(r, s1(tm))))); let mut m = _mm_movemask_ps(m) as u32; if m == 0 { return None }
    let (mut rs, mut us, mut ws) = ([0f32; 4], [0f32; 4], [0f32; 4]); _mm_storeu_ps(rs.as_mut_ptr(), r); _mm_storeu_ps(us.as_mut_ptr(), u); _mm_storeu_ps(ws.as_mut_ptr(), w); let mut best = m.trailing_zeros() as usize; m &= m - 1; while m != 0 { let j = m.trailing_zeros() as usize; m &= m - 1; if rs[j] < rs[best] { best = j } } Some((rs[best], us[best], ws[best], best as u32)) } }
#[inline(always)] fn cube(o: V3, d: V3, tm: f32) -> Option<(f32, V3)> {
    let m = v(1. / d.x, 1. / d.y, 1. / d.z); let n = m * o; let k = m.abs(); let (a, b) = (-n - k, -n + k);
    let tn = a.x.max(a.y).max(a.z); let tf = b.x.min(b.y).min(b.z);
    if tn > tf || tn < 1e-6 || tn >= tm { return None }
    let g = |x: f32| if x > 0. { -1. } else { 1. };
    Some((tn, if tn == a.x { v(g(d.x), 0., 0.) } else if tn == a.y { v(0., g(d.y), 0.) } else { v(0., 0., g(d.z)) }))
}
#[inline(always)] fn plate(o: V3, d: V3, ri: f32, tm: f32) -> Option<(f32, V3)> {
    let mut best = tm; let mut n = V3::O;
    if d.y.abs() > 1e-9 { for y in [1f32, -1.] { let t = (y - o.y) / d.y; if t > 1e-6 && t < best { let (x, z) = (o.x + d.x * t, o.z + d.z * t); let r = x * x + z * z; if r <= 1. && r >= ri * ri { best = t; n = v(0., y, 0.) } } } }
    let a = d.x * d.x + d.z * d.z; if a > 1e-12 { let b = o.x * d.x + o.z * d.z;
        for (r, s) in [(1f32, 1f32), (ri, -1.)] { let q = b * b - a * (o.x * o.x + o.z * o.z - r * r); if q > 0. { let q = q.sqrt(); for t in [(-b - q) / a, (-b + q) / a] { if t > 1e-6 && t < best && (o.y + d.y * t).abs() <= 1. { best = t; n = v((o.x + d.x * t) * s / r, 0., (o.z + d.z * t) * s / r) } } } } }
    if best < tm { Some((best, n)) } else { None }
}
#[inline(always)] fn p5(x: f32) -> f32 { let y = x * x; y * y * x }
#[inline(always)] fn dggx(a2: f32, nh: f32) -> f32 { let d = nh * nh * (a2 - 1.) + 1.; a2 / (PI * d * d) }
#[inline(always)] fn g1(a2: f32, nv: f32) -> f32 { 2. * nv / (nv + (a2 + (1. - a2) * nv * nv).sqrt()) }
#[inline(always)] fn vis(a2: f32, nl: f32, nv: f32) -> f32 { 0.5 / (nl * (a2 + (1. - a2) * nv * nv).sqrt() + nv * (a2 + (1. - a2) * nl * nl).sqrt()) }
fn vndf(w: V3, a: f32, u: (f32, f32)) -> V3 { let s = v(a * w.x, a * w.y, w.z).norm(); let ph = 2. * PI * u.0; let z = (1. - u.1) * (1. + s.z) - s.z; let k = sat(1. - z * z).sqrt(); let h = v(k * ph.cos(), k * ph.sin(), z) + s; v(a * h.x, a * h.y, h.z.max(1e-6)).norm() }
struct Bsdf { cf: f32, diff: V3, f0: V3, ab: f32, ac: f32, coat: f32, pc: f32, pb: f32, pd: f32 }
impl Bsdf {
    fn new(m: &Mat, nv: f32) -> Bsdf {
        let f0 = mix3(v(0.04, 0.04, 0.04), m.base, m.metal); let diff = m.base * (1. - m.metal);
        let fc = m.coat * (m.f0 + (1. - m.f0) * p5(1. - nv)); let fb = f0 + (V3::ONE - f0) * p5(1. - nv);
        let (a, b, c) = (fc * 1.2, (1. - fc) * fb.maxc(), (1. - fc) * diff.maxc()); let k = 1. / (a + b + c).max(1e-6);
        Bsdf { cf: m.f0, diff, f0, ab: (m.rough * m.rough).max(0.0015), ac: (m.crough * m.crough).max(0.0015), coat: m.coat, pc: a * k, pb: b * k, pd: c * k }
    }
    #[inline(always)] fn eval(&self, o: V3, i: V3) -> (V3, f32) {
        let (nl, nv) = (i.z, o.z); if nl <= 0. || nv <= 0. { return (V3::O, 0.) }
        let h = (o + i).norm(); let vh = o.dot(h).max(0.); let f = p5(1. - vh); let (b2, c2) = (self.ab * self.ab, self.ac * self.ac);
        let db = dggx(b2, h.z); let fb = self.f0 + (V3::ONE - self.f0) * f;
        let mut r = fb * (db * vis(b2, nl, nv)) + self.diff * ((1. - fb.maxc()) / PI); let mut p = self.pb * g1(b2, nv) * db / (4. * nv) + self.pd * nl / PI;
        if self.coat > 0. { let dc = dggx(c2, h.z); let kc = 1. - self.coat * (self.cf + (1. - self.cf) * p5(1. - nv)); r = r * kc; let s = self.coat * (self.cf + (1. - self.cf) * f) * dc * vis(c2, nl, nv); r = r + v(s, s, s); p += self.pc * g1(c2, nv) * dc / (4. * nv); }
        (r * nl, p)
    }
    fn sample(&self, o: V3, s: &mut Smp) -> V3 {
        let u = s.r2(); let k = s.r();
        if k < self.pd { let r = u.0.sqrt(); let ph = 2. * PI * u.1; v(r * ph.cos(), r * ph.sin(), (1. - u.0).max(0.).sqrt()) }
        else { let h = vndf(o, if k < self.pd + self.pb { self.ab } else { self.ac }, u); h * (2. * o.dot(h)) - o }
    }
}
/// a real surface laid over a thing from the side it faces: what it is like at q, and which way it slopes there (as the gradient of its height)
#[inline(always)] fn lay(t: &Tex, q: V3, n: V3, size: f32, foot: f32, r: (f32, f32)) -> (Skin, V3) { let k = n.abs(); let j = 0.10 * (r.1 - 0.5); let z = 1. / size;
    let (x, y, a, b) = if k.z + j >= k.x && k.z >= k.y + j { (V3::X, V3::Y, q.x, q.y) } else if k.y >= k.x + j { (V3::X, V3::Z, q.x, q.z) } else { (V3::Z, V3::Y, q.z, q.y) }; let s = t.at(a * z, -b * z, foot * z, r.0); (s, -(x * s.sx + y * s.sy)) }
/// a roughness when the slopes inside a pixel vary by var
#[inline(always)] fn wider(rough: f32, var: f32) -> f32 { let a = rough * rough; (a * a + 2. * var).sqrt().sqrt().min(1.) }
#[inline(always)] fn both(a: f32, b: f32, c: f32) -> f32 { (a * a + b * b + c * c).sqrt() }
/// what a mould, a brush, a hand or the weather leaves on a thing: changes its material at q (in units of the scene, from its middle; it faces n there) and gives the slope of its surface
fn skin(mp: &Maps, m: &mut Mat, q: V3, n: V3, foot: f32, near: bool, r: (f32, f32)) -> V3 {
    if m.kind == 2 { return V3::O } if !near { match m.kind { 3 => { m.base = m.base * 0.92; return V3::O } 5 => {} _ => { m.crough = m.crough * 1.25 + 0.03; return V3::O } } }
    let q = if m.kind == 5 { q } else { q + if m.print > 0 { V3::O } else { m.par } }; let tx = &mp.tex;
    match m.kind {
        3 => { let (c, gc) = lay(&tx[STONE], q, n, 1.9, foot, r); let (c2, g2) = lay(&tx[STONE], v(q.y, q.z, q.x) + v(0.3, 0.7, 0.1), v(n.y, n.z, n.x), 0.62, foot, r); let a = fbm(q * 1.9 + v(3., 1., 7.), 3);
            m.base = m.base * (c.c * (0.62 / 0.118) + c2.c * (0.30 / 0.118)) * (0.62 + 0.72 * a); m.rough = wider((m.rough * (0.35 + 0.85 * c.r) + 0.10 * (0.5 - a)).clamp(0.2, 1.), c.var * 2. + c2.var); gc * 1.5 + v(g2.z, g2.x, g2.y) * 0.8 }
        5 => { let w = q + v(m.par.z, 0., 0.); let edge = w.x + 0.30 * (fbm(w * 4.5, 4) - 0.5) - m.par.x; let e = m.emit; m.emit = V3::O;
            if edge < 0. { let p = m.par; m.kind = 4; m.par = v(p.z, 0., 0.); let g = skin(mp, m, q, n, foot, near, r); m.kind = 5; m.par = p; if edge > -0.035 { m.emit = e * (1. + edge / 0.035) } return g }
            let k = smooth(0.36, 0.58, fbm(w * 3.1, 5) + 0.10 * (noise(w * 48.) - 0.5)); let (c, gc) = lay(&tx[RUST], w, n, 1.15, foot, r); let (c2, g2) = lay(&tx[RUST], v(w.y, w.z, w.x) + v(0.4, 0.2, 0.8), v(n.y, n.z, n.x), 0.47, foot, r);
            m.base = mix3(v(0.060, 0.054, 0.050), (c.c * 1.25 + c2.c * 0.75) * v(1.15, 1.12, 1.0), k); m.metal = 0.85 * (1. - k); m.rough = wider(mix(0.34, 0.20 + 0.80 * c.r, k), c.var * 2.); m.coat = 0.;
            let hot = m.par.y; if hot > 0. { let k = hot * (0.35 + 0.9 * fbm(w * 6. + v(0., hot * 2., 0.), 3)); m.emit = v(9., 2.3 + 1.4 * hot, 0.12) * (k * k) } if edge < 0.03 { m.emit += e * (1. - edge / 0.03) } if !near { return V3::O }
            gc * (1.9 * k) + v(g2.z, g2.x, g2.y) * (0.9 * k) }
        7 => { let (b, gb) = lay(&tx[BRUSH], q, n, 0.95, foot, r); let (f, _) = lay(&tx[FINGER], q + v(0.4, 0.1, 0.6), n, 1.7, foot, r); let (s, gs) = lay(&tx[SCRATCH], v(q.z, q.x, q.y), v(n.z, n.x, n.y), 1.15, foot, r); let hand = smooth(0.14, 0.52, f.m); let hair = smooth(0.06, 0.35, s.m);
            m.base = m.base * (0.55 + b.c.lum() * (0.45 / 0.296)) * (1. - 0.10 * hand); m.rough = wider(m.rough * (0.40 + b.r * (0.62 / 0.47)) * (1. + 0.55 * hand) + 0.10 * hair, b.var * 6.); gb * 2.4 + v(gs.y, gs.z, gs.x) * 0.45 }
        _ => { let big = m.kind == 4 || m.kind == 6; let (f, _) = lay(&tx[FINGER], q + v(0.37, 0.11, 0.7), n, if big { 1.9 } else { 1.5 }, foot, r); let (s, gs) = lay(&tx[SCRATCH], v(q.y, q.z, q.x) + v(0.2, 0.6, 0.9), v(n.y, n.z, n.x), 1.3, foot, r); let (o, go) = lay(&tx[STONE], q, n, 0.36, foot, r);
            let hand = smooth(0.13, 0.52, f.m); let hair = smooth(0.06, 0.35, s.m); let k = if m.wave > 0.015 { 0.30 } else if big { 1. } else { 0.75 };
            if m.coat > 0. { m.crough = wider(both(m.crough, 0.21 * hand * k, 0.30 * hair * k), (s.var * 0.16 + o.var * 0.0012) * k) } m.rough = (m.rough * (0.94 + 0.22 * hand) + if m.coat > 0. { 0. } else { 0.16 * hair }).min(1.); m.base = m.base * (0.96 + 0.08 * noise(q * 5.)) * (1. - 0.05 * hand);
            let g = v(gs.z, gs.x, gs.y) * (0.42 * k) + go * (0.032 + 0.10 * (1. - m.coat) * m.rough); if m.wave > 0. { let f = |q: V3| noise(q * 3.1) + 0.45 * noise(q * 7.3 + v(5., 2., 8.)); let e = 0.02; let c = f(q); g + v(f(q + V3::X * e) - c, f(q + V3::Y * e) - c, f(q + V3::Z * e) - c) * (m.wave / e) } else { g } }
    }
}
/// the colour of light of a wavelength (nm), as the eye and the screen take it
fn wave(l: f32) -> V3 { let g = |c: f32, w: f32| (-((l - c) / w).powi(2)).exp(); v(g(612., 42.) + 0.28 * g(438., 22.), 0.95 * g(543., 40.), 1.1 * g(456., 28.)) }
#[inline(always)] fn cl(c: V3, m: f32) -> V3 { let x = c.maxc(); if !c.ok() { V3::O } else if x > m { c * (m / x) } else { c } }
impl Env { #[inline(always)] fn turn(&self, d: V3, k: f32) -> V3 { let (s, c) = (self.rot * k).sin_cos(); v(d.x * c + d.z * s, d.y, d.z * c - d.x * s) }
    #[inline(always)] pub fn at(&self, d: V3) -> V3 { let y = d.y; if y >= 0. { mix3(self.mid, self.top, 1. - (-y * self.band).exp()) } else { mix3(self.mid, self.bot, 1. - (y * self.band).exp()) } } }
impl Light {
    #[inline(always)] fn n(&self) -> V3 { self.u.cross(self.v).norm() }
    #[inline(always)] fn area(&self) -> f32 { 4. * self.u.cross(self.v).len() }
    /// a cloth in front of the lamp: brighter in the middle
    #[inline(always)] fn g(&self, a: f32, b: f32) -> f32 { let (a, b) = (1. - a * a, 1. - b * b); 1. - self.soft * (1. - a * b) }
    #[inline(always)] fn hit(&self, o: V3, d: V3) -> Option<(f32, f32, f32)> { let n = self.n(); let c = -d.dot(n); if c.abs() < 1e-5 || (c < 0. && !self.two) { return None } let t = (self.p - o).dot(n) / d.dot(n); if t < 1e-4 { return None }
        let q = o + d * t - self.p; let (a, b) = (q.dot(self.u) / self.u.dot(self.u), q.dot(self.v) / self.v.dot(self.v)); if a.abs() <= 1. && b.abs() <= 1. { Some((t, c.abs(), self.g(a, b))) } else { None } }
}
/// a picture as drawn: light, colour of the things, which way they face, and how many samples each point has
pub struct Out { pub w: usize, pub h: usize, pub c: Vec<f32>, pub a: Vec<f32>, pub n: Vec<f32>, pub s: Vec<f32> }
#[derive(Clone, Copy)] struct Ptr(*mut f32); unsafe impl Send for Ptr {} unsafe impl Sync for Ptr {}
impl<'a> World<'a> {
    pub fn new(s0: &'a Scene, s1: &Scene, mesh: &'a [Mesh], print: &'a [Print], pic: &'a [Pic], mp: &'a Maps, win: (f32, f32, f32, f32)) -> World<'a> {
        let mut inst = Vec::with_capacity(s0.objs.len()); let mut mat = Vec::with_capacity(s0.objs.len()); let mut bx = Vec::with_capacity(s0.objs.len());
        for (a, b) in s0.objs.iter().zip(&s1.objs) {
            // (a part put elsewhere while the shutter is open did not fly there: no blur, and it is where it is seen)
            let up = if b.x.p.y > a.x.p.y { b } else { a }; let (a, b) = if (a.x.p - b.x.p).len() > 6. { (up, up) } else { (a, b) };
            let l = match a.shape { Shape::Mesh(m) => mesh[m as usize].b, _ => Bx { lo: v(-1., -1., -1.), hi: v(1., 1., 1.) } };
            let mut w = Bx::E; for x in [&a.x, &b.x] { for k in 0..8 { let c = v(if k & 1 > 0 { l.hi.x } else { l.lo.x }, if k & 2 > 0 { l.hi.y } else { l.lo.y }, if k & 4 > 0 { l.hi.z } else { l.lo.z }); w.add(x.m.mul(c) + x.p) } }
            let e = (w.hi - w.lo).maxc() * 1e-5 + 1e-6; w.lo = w.lo - v(e, e, e); w.hi = w.hi + v(e, e, e);
            bx.push(w); mat.push(a.mat); inst.push(Inst { shape: a.shape, mov: a.x != b.x, shade: a.mat.shade, inv: invert(&a.x.m), p: a.x.p, inv1: invert(&b.x.m), p1: b.x.p });
        }
        let tlas = build(&bx, 1); let c0 = camx(&s0.cam); World { inst, mat, tlas, mesh, print, pic, mp, sky: if s0.env.map >= 0 && s0.env.k.maxc() > 0. { Some(&mp.sky[s0.env.map as usize]) } else { None }, pix: c0.k * 2. / win.3, win, s: s0, c0, c1: if (s0.cam.p - s1.cam.p).len() > 3. || (s0.cam.at - s0.cam.p).norm().dot((s1.cam.at - s1.cam.p).norm()) < 0.9 { camx(&s0.cam) } else { camx(&s1.cam) } }
    }
    fn near(&self, o: V3, d: V3, time: f32, t: &mut f32) -> Option<Hit> {
        let mut h = None;
        self.tlas.walk(o, d, t, |id, t| { let i = &self.inst[id as usize]; let (m, p) = i.at(time); let (lo, ld) = (m.tmul(o - p), m.tmul(d));
            match i.shape {
                Shape::Box => if let Some((r, n)) = cube(lo, ld, *t) { *t = r; h = Some(Hit { id, tri: 0, a: 0., b: 0., n }) },
                Shape::Disc(ri) => if let Some((r, n)) = plate(lo, ld, ri, *t) { *t = r; h = Some(Hit { id, tri: 0, a: 0., b: 0., n }) },
                Shape::Mesh(k) => { let e = &self.mesh[k as usize]; e.bvh.walk(lo, ld, t, |q, t| { if let Some((r, a, b, k)) = tri4(lo, ld, &e.q[q as usize], *t) { *t = r; h = Some(Hit { id, tri: q * 4 + k, a, b, n: V3::O }) } false }); }
            } false });
        if let Some(f) = &self.s.floor { if d.y < -1e-6 { let r = (f.y - o.y) / d.y; if r > 1e-4 && r < *t { *t = r; h = Some(Hit { id: FLOOR, tri: 0, a: 0., b: 0., n: V3::Y }) } } }
        h
    }
    fn dark(&self, o: V3, d: V3, time: f32, tm: f32) -> bool {
        let mut t = tm;
        if let Some(f) = &self.s.floor { if d.y < -1e-6 { let r = (f.y - o.y) / d.y; if r > 1e-4 && r < tm { return true } } }
        self.tlas.walk(o, d, &mut t, |id, _| { let i = &self.inst[id as usize]; if !i.shade { return false } let (m, p) = i.at(time); let (lo, ld) = (m.tmul(o - p), m.tmul(d));
            match i.shape { Shape::Box => cube(lo, ld, tm).is_some(), Shape::Disc(ri) => plate(lo, ld, ri, tm).is_some(),
                Shape::Mesh(k) => { let e = &self.mesh[k as usize]; let mut tt = tm; e.bvh.walk(lo, ld, &mut tt, |q, _| tri4(lo, ld, &e.q[q as usize], tm).is_some()) } } })
    }
    /// light the air scatters on the way of a camera ray, with the shadows in it
    fn air(&self, o: V3, d: V3, tm: f32, time: f32, s: &mut Smp) -> V3 {
        let ls: Vec<&Light> = self.s.lights.iter().filter(|l| l.vol > 0.).collect(); if ls.is_empty() { return V3::O }
        let q = ls[((s.r() * ls.len() as f32) as usize).min(ls.len() - 1)]; let (a, b) = (s.r() * 2. - 1., s.r() * 2. - 1.); let lp = q.p + q.u * a + q.v * b;
        let tm = tm.min(200.); let dl = (lp - o).dot(d); let h = (o + d * dl - lp).len().max(1e-3); let (ta, tb) = ((-dl / h).atan(), ((tm - dl) / h).atan());
        let x = h * mix(ta, tb, s.r()).tan(); let t = dl + x; let pdf = h / ((tb - ta) * (h * h + x * x)); let p = o + d * t; let w = lp - p; let r2 = w.dot(w); let r = r2.sqrt(); let wd = w * (1. / r);
        let c = -wd.dot(q.n()); let c = if q.two { c.abs() } else { c }; if c <= 0. || self.dark(p, wd, time, r * 0.999) { return V3::O }
        let thick = 0.25 + 1.5 * fbm(p * 0.8 + self.s.wind, 3); cl(q.e * (q.g(a, b) * thick * q.vol * self.s.vol * c * q.area() * ls.len() as f32 / (r2 * pdf * 4. * PI)), 6.)
    }
    /// how much of the studio's light from there the floor may show: none of the lamps that stand in front of the camera (their pictures would stand in the floor like posts)
    #[inline(always)] fn flag(&self, d: V3) -> f32 { let c = &self.s.cam; let f = v(c.at.x - c.p.x, 0., c.at.z - c.p.z); let (a, b) = (f.len(), d.x.hypot(d.z)); if a < 0.3 || b < 1e-3 { return 1. } let k = (f.x * d.x + f.z * d.z) / (a * b); 1. - smooth(0.42, 0.78, k) * (1. - smooth(0.50, 0.80, d.y)) }
    fn path(&self, mut o: V3, mut d: V3, time: f32, s: &mut Smp, alb: &mut V3, nor: &mut V3) -> V3 {
        let sc = self.s; let mut l = V3::O; let mut tp = V3::ONE; let mut pdf = -1f32; let mut far = 0f32; let mut fl = 1f32; let mut ff = false;
        for b in 0..sc.depth {
            let lim = if b == 0 { 60. } else { 9. };
            let mut t = 1e6; let h = self.near(o, d, time, &mut t);
            for q in &sc.lights { if b == 0 && !q.see { continue } if let Some((r, c, g)) = q.hit(o, d) { if r < t {
                let w = if pdf < 0. { 1. } else { let pl = r * r / (c * q.area()); pdf * pdf / (pdf * pdf + pl * pl) };
                l += cl(tp * q.e * (w * g), lim); if b == 0 { *alb = V3::ONE } } } }
            if b == 0 && sc.vol > 0. { l += self.air(o, d, t, time, s) }
            if b == 0 && sc.fog.1 > 0. { let k = (-(t.min(400.)) * sc.fog.1).exp(); l += sc.fog.0 * (1. - k); tp = tp * k; }
            let Some(h) = h else { let mut e = sc.env.at(d); if b > 0 { if let Some(k) = self.sky { let q = sc.env.turn(d, 1.); let pe = k.pdf(q); e += k.at(q) * sc.env.k * (fl * if ff { self.flag(d) } else { 1. } * pdf * pdf / (pdf * pdf + pe * pe)) } } l += cl(tp * e, lim); break };
            let mut p = o + d * t; far += t;
            let (mut m, ng, mut ns, extra);
            if h.id == FLOOR { let f = sc.floor.as_ref().unwrap(); m = f.mat; ng = V3::Y; ns = ng; p.y = f.y; extra = None;
                if f.smudge > 0. { let k = fbm(v(p.x * 0.9, 0., p.z * 0.9), 4); let k2 = noise(v(p.x * 7., 3., p.z * 7.)); m.rough = (m.rough * (1. + f.smudge * (k * 2.4 - 1.) + f.smudge * 0.25 * (k2 - 0.5))).clamp(0.02, 1.); m.base = m.base * (0.75 + 0.5 * k); let hair = smooth(0.90, 0.97, noise(v((p.x * 0.8 + p.z * 0.6) * 90., 1., (p.z * 0.8 - p.x * 0.6) * 1.7))) * smooth(0.45, 0.7, noise(v(p.x * 1.1, 4., p.z * 1.1))); m.crough = m.crough * (0.7 + 0.9 * k) + 0.10 * hair; }
                if b == 0 || pdf > 30. { let r = (s.r(), s.r()); let foot = far * self.pix / (-d.y).max(0.04).sqrt(); let (k, gk) = lay(&self.mp.tex[SCRATCH], v(p.x * 0.8 + p.z * 0.6, 0., p.z * 0.8 - p.x * 0.6), V3::Y, 2.3, foot, r); let (u, gu) = lay(&self.mp.tex[FLAKE], v(p.z, 0., p.x), V3::Y, 3.7, foot, r); let (_, gw) = lay(&self.mp.tex[STONE], p, V3::Y, 2.9, foot, r); let hair = smooth(0.06, 0.40, k.m); let dust = smooth(0.16, 0.75, u.m) * f.smudge;
                    m.crough = wider(both(m.crough, 0.16 * hair, 0.22 * dust), k.var * 0.05); m.base = m.base + V3::ONE * (0.045 * dust); m.coat *= 1. - 0.5 * dust; let g = gk * 0.22 + gu * (0.10 * f.smudge) + gw * 0.018; ns = (ns - v(g.x, 0., g.z)).norm() }
                if f.tile > 0. { let g = |x: f32| { let q = x / f.tile; ((q - q.round()).abs()) * f.tile }; let e = g(p.x).min(g(p.z)); if e < 0.012 { m.base = m.base * 0.25; m.rough = 0.9; m.coat = 0. } }
            } else { let i = &self.inst[h.id as usize]; m = self.mat[h.id as usize]; let (inv, ip) = i.at(time); let mut ln = h.n; extra = match i.shape {
                    Shape::Mesh(k) => { let e = &self.mesh[k as usize]; let q = h.tri as usize; ln = e.t[q][1].cross(e.t[q][2]); let n = &e.n[q]; ns = inv.mul(n[0] * (1. - h.a - h.b) + n[1] * h.a + n[2] * h.b).norm(); None }
                    Shape::Box => { ns = inv.mul(ln).norm(); if m.bev > 0. { // the edges are round to the light only
                            let q = inv.tmul(p - ip); let sz = v(1. / inv.a.len(), 1. / inv.b.len(), 1. / inv.c.len()); let mut k = ln;
                            let mut f = |x: f32, s: f32| -> f32 { let e = (1. - x.abs()) * s; if e < m.bev { let y = 1. - e / m.bev; x.signum() * y * y } else { 0. } };
                            if ln.x == 0. { k.x = f(q.x, sz.x) } if ln.y == 0. { k.y = f(q.y, sz.y) } if ln.z == 0. { k.z = f(q.z, sz.z) }
                            ns = (inv.a.norm() * k.x + inv.b.norm() * k.y + inv.c.norm() * k.z).norm(); }
                        if m.print > 0 && m.kind == 8 { // a screen: the picture on its front, a dark rim round it
                            let q = inv.tmul(p - ip); let (hx, hy) = (1. / inv.a.len(), 1. / inv.b.len()); let e = m.emit; m.emit = V3::O; if ln.z > 0.5 && ((1. - q.x.abs()) * hx).min((1. - q.y.abs()) * hy) > m.par.x { let c = self.pic[m.print as usize - 1].at(q.x * 0.5 + 0.5, 0.5 - q.y * 0.5, far * self.pix / (2. * hx), s.r()); m.emit = c * e; m.base = c * 0.12 } }
                        else if m.print > 0 { // (a lit edge round the roof, the words on it, and on the front wall when it is high enough)
                            let q = inv.tmul(p - ip); let (hx, hy) = (1. / inv.a.len(), 1. / inv.b.len()); let e = m.emit; m.emit = V3::O; let low = (1. - q.y) * hy; let (edge, on, w) = if ln.y > 0.5 { (((1. - q.x.abs()) * hx).min((1. - q.z.abs()) / inv.c.len()), true, q.z * 0.5 + 0.5) } else if ln.y == 0. { (low * 1.3, ln.z > 0.5 && hy > 0.6 && low < 1.10, (low + 0.04) / 1.14) } else { (1., false, 0.) };
                            if edge < 0.011 + 0.007 * m.par.y { m.emit = e } else if m.par.y > 0. && ln.y == 0. && !on {
                                // (windows, hung from the roof: some of them lit, each in its own tone; far away only what they give together)
                                let hz = 1. / inv.c.len(); let (a, b) = (if ln.z != 0. { q.x * hx } else { q.z * hz } / 0.112 + 40., low / 0.158); let (ia, ib) = (a.floor(), b.floor()); let id = hash(ia as u32 ^ ((ib as u32) << 9) ^ ((m.print as u32) << 18) ^ if ln.z != 0. { 0 } else { 1 << 28 }); let foot = far * self.pix / inv.mul(ln).norm().dot(d).abs().max(0.08);
                                let k = smooth(0.04, 0.16, foot); let glass = (a - ia - 0.5).abs() < 0.32 && (b - ib - 0.5).abs() < 0.29; let lit = hf2(id, 1) < 0.30 && hf2(hash(ib as u32 * 7 + m.print as u32 * 131), 5) < 0.86; m.base = v(0.006, 0.006, 0.007); m.rough = 0.25; let each = if glass && lit { mix3(v(2.3, 1.05, 0.16), v(1.9, 1.62, 1.15), hf2(id, 2)) * (0.12 + 1.25 * hf2(id, 3).powi(2)) } else { V3::O }; m.emit = mix3(each, v(0.13, 0.082, 0.038), k) * m.par.y } else if on { let (a, b) = self.print[m.print as usize - 1].at(q.x * 0.5 + 0.5, w, far * self.pix / (hx * 2.).min(1.6), s.r());
                                if m.base.x > 0.5 { m.emit = m.base * (m.par.z * (1. - a.max(b))); m.base = mix3(m.base, v(0.012, 0.011, 0.010), a.max(b)) } else { m.emit = v(2.3, 1.36, 0.05) * a + v(1.05, 1.03, 0.98) * b; m.base = mix3(m.base, v(0.4, 0.25, 0.01), a) } } }
                        None }
                    Shape::Disc(_) => { ns = inv.mul(ln).norm(); let q = inv.tmul(p - ip); let r = q.x.hypot(q.z); Some((r, inv.mul(v(q.x / r, 0., q.z / r)).norm(), ln.y)) } };
                ng = inv.mul(ln).norm(); }
            let ng = if ng.dot(d) > 0. { -ng } else { ng }; if ns.dot(ng) < 0. { ns = -ns }
            if h.id != FLOOR && m.kind != 1 && m.kind != 2 { let i = &self.inst[h.id as usize]; let (inv, ip) = i.at(time); let sz = v(1. / inv.a.len(), 1. / inv.b.len(), 1. / inv.c.len()); let q = inv.tmul(p - ip) * sz;
                let near = b == 0 || pdf > 30.; let ln = v(ng.dot(inv.a.norm()), ng.dot(inv.b.norm()), ng.dot(inv.c.norm())); let g = skin(self.mp, &mut m, q, ln, far * self.pix / (-ng.dot(d)).max(0.06).sqrt(), near, if near { (s.r(), s.r()) } else { (0., 0.) }); let g = inv.a.norm() * g.x + inv.b.norm() * g.y + inv.c.norm() * g.z; ns = (ns - (g - ns * g.dot(ns))).norm(); if ns.dot(ng) < 0.02 { ns = (ns + ng * (0.05 - ns.dot(ng))).norm() } }
            if ns.dot(d) > -0.01 { ns = (ns - d * (ns.dot(d) + 0.02)).norm(); }
            let mut grate = None;
            if m.kind == 1 { let (r, rd, side) = extra.unwrap(); if side != 0. {
                if r < 0.19 || r > 0.975 { m = mat(v(0.03, 0.032, 0.036), 0., 0.12).coat(1., 0.05) }
                else if r < 0.36 { let ring = (r - 0.275).abs() < 0.007; m = mat(if ring { v(0.30, 0.30, 0.32) } else { v(0.15, 0.15, 0.165) }, 1., if ring { 0.42 } else { 0.24 }).coat(1., 0.05) }
                else { let burnt = r < 0.80; m.base = m.base * if burnt { 0.80 } else { 1. } * (1.06 - 0.16 * noise(v(r * 900., 2., 0.)) - 0.10 * noise(v(r * 160., 5., 0.))); let t = rd.cross(ns).norm(); grate = Some((rd, t)); m.coat = 1.; m.crough = 0.035; if b == 0 || pdf > 30. { let i = &self.inst[h.id as usize]; let (inv, ip) = i.at(time); let q = inv.tmul(p - ip) * (1. / inv.a.len()); let rr = (s.r(), s.r()); let foot = far * self.pix / (-ng.dot(d)).max(0.06).sqrt(); let (k, gk) = lay(&self.mp.tex[SCRATCH], q, V3::Y, 1.6, foot, rr); let (f, _) = lay(&self.mp.tex[FINGER], q, V3::Y, 2.2, foot, rr); m.crough = wider(both(m.crough, 0.13 * smooth(0.16, 0.55, f.m), 0.20 * smooth(0.06, 0.35, k.m)), k.var * 0.05); let g = inv.a.norm() * gk.x + inv.c.norm() * gk.z; ns = (ns - g * 0.18).norm() } if (r - 0.80).abs() < 0.0015 || (r - 0.372).abs() < 0.002 { m.base = m.base * 0.5 } } } }
            if b == 0 { *alb = cl(m.emit + mix3(m.base, V3::ONE, 0.04 * m.coat), 1.); *nor = ns; }
            if m.emit.maxc() > 0. { l += cl(tp * m.emit, lim); if m.kind == 2 { break } }
            let (fx, fy) = frame(ns); let wo = v(-d.dot(fx), -d.dot(fy), (-d.dot(ns)).max(0.001)); let bs = Bsdf::new(&m, wo.z);
            let eps = 1e-4 * (1. + p.abs().maxc() * 0.2); let q0 = p + ng * eps;
            // (every lamp is weighed; only the ones that count are asked whether something stands in between)
            let mut cand = [(0f32, V3::O, V3::O, 0f32); 25]; let mut nc = 0; let mut sum = 0f32;
            for q in sc.lights.iter().take(24) { let u = s.r2(); let (la, lb) = (u.0 * 2. - 1., u.1 * 2. - 1.); let lp = q.p + q.u * la + q.v * lb; let w = lp - q0; let r2 = w.dot(w); let r = r2.sqrt(); let w = w * (1. / r);
                let c = -w.dot(q.n()); let c = if q.two { c.abs() } else { c }; if c <= 1e-4 || w.dot(ng) <= 0. { continue }
                let wi = v(w.dot(fx), w.dot(fy), w.dot(ns)); let (mut f, pb) = bs.eval(wo, wi); let pl = r2 / (c * q.area());
                f = f * (pl * pl / (pl * pl + pb * pb));
                if let Some((rd, tt)) = grate { let hh = w - d; let (hr, ht) = (hh.dot(rd).abs(), hh.dot(tt)); let g = (-(ht / 0.075).powi(2)).exp(); if g > 1e-3 { let mut c = V3::O; for k in 1..4 { let k = k as f32; c += wave(1050. * hr / k) * (1. / k) } f += c * (g * 1.5 * wi.z.max(0.)) } }
                let c = tp * f * q.e * (q.g(la, lb) / pl); let y = c.maxc(); if !(y > 1e-6) { continue } cand[nc] = (y, w, c, r); nc += 1; sum += y; }
            let lk = if h.id == FLOOR || m.kind == 6 { sc.env.floor } else { 1. };
            if let Some(k) = self.sky { let q = k.pick(s.r2(), s.r2()); let w = sc.env.turn(q, -1.); if w.dot(ng) > 0. { let wi = v(w.dot(fx), w.dot(fy), w.dot(ns)); let (f, pb) = bs.eval(wo, wi); let pe = k.pdf(q); let c = tp * f * k.at(q) * sc.env.k * (lk * if h.id == FLOOR { self.flag(w) } else { 1. } * pe / (pe * pe + pb * pb)); let y = c.maxc(); if y > 1e-6 { cand[nc] = (y, w, c, 1e5); nc += 1; sum += y } } }
            let asks = if b == 0 { 2 } else { 1 };
            if nc <= asks { for c in &cand[..nc] { if !self.dark(q0, c.1, time, c.3 * 0.999) { l += cl(c.2, lim) } } }
            else { for _ in 0..asks { let mut x = s.r() * sum; let mut k = 0; while k + 1 < nc && x >= cand[k].0 { x -= cand[k].0; k += 1 } let c = &cand[k]; if !self.dark(q0, c.1, time, c.3 * 0.999) { l += cl(c.2 * (sum / (c.0 * asks as f32)), lim) } } }
            let wi = bs.sample(wo, s); if wi.z <= 0. { break } let (f, pp) = bs.eval(wo, wi); if pp <= 1e-8 { break }
            d = (fx * wi.x + fy * wi.y + ns * wi.z).norm(); if d.dot(ng) <= 0. { break }
            tp = tp * f * (1. / pp); pdf = pp; o = q0; fl = lk; ff = h.id == FLOOR;
            if b >= 1 { let k = tp.maxc().min(0.95); if s.r() > k { break } tp = tp * (1. / k); }
        }
        l
    }
    /// what the camera sees first at each point, sharp, in the middle of the time the shutter is open: the thing, where on it (in its own space; on the floor and far away in the scene's), and how far
    pub fn first(&self, w: usize, h: usize, th: usize) -> First { let mut o = First { id: vec![SKY; w * h], q: vec![V3::O; w * h], z: vec![1e6; w * h], xf: self.inst.iter().map(|i| { let (m, p) = i.at(0.5); (invert(&m), p) }).collect(), cam: self.c0.mid(&self.c1), win: self.win };
        { let n = h.div_ceil(th * 4).max(1); let mut jobs: Vec<_> = o.id.chunks_mut(w * n).zip(o.q.chunks_mut(w * n)).zip(o.z.chunks_mut(w * n)).enumerate().collect(); jobs.reverse(); let q = std::sync::Mutex::new(jobs); let c = &o.cam; let q = &q; let (ox, oy, fw, fh) = self.win;
        std::thread::scope(|s| for _ in 0..th { s.spawn(move || loop { let Some((k, ((id, qq), z))) = q.lock().unwrap().pop() else { break }; for i in 0..id.len() { let (x, y) = (i % w, k * n + i / w); let d = c.ray(x as f32 + ox + 0.5, y as f32 + oy + 0.5, fw as usize, fh as usize); let mut t = 1e6; match self.near(c.p, d, 0.5, &mut t) { Some(e) => { let p = c.p + d * t; id[i] = e.id; z[i] = t; qq[i] = if e.id == FLOOR { p } else { let (m, ip) = self.inst[e.id as usize].at(0.5); m.tmul(p - ip) } } None => { qq[i] = d } } } }); }); } o }
    /// where one thing ends and another begins (and the points beside it): there each point is asked more often
    pub fn edges(q: &First, w: usize, h: usize) -> Vec<bool> { let mut e = vec![false; w * h]; for y in 0..h { for x in 0..w { let i = y * w + x; let a = q.id[i]; if x + 1 < w && q.id[i + 1] != a { e[i] = true; e[i + 1] = true } if y + 1 < h && q.id[i + w] != a { e[i] = true; e[i + w] = true } } } e }
    /// half the samples everywhere, the rest where the picture is still rough
    pub fn render(&self, w: usize, h: usize, spp: u32, rough: f32, seed: u32, threads: usize, edge: &[bool], more: u32) -> (Out, f32) {
        let mut o = Out { w, h, c: vec![0.; w * h * 3], a: vec![0.; w * h * 3], n: vec![0.; w * h * 3], s: vec![0.; w * h] }; let ex = self.s.look.exp;
        let (pc, pa, pn, ps) = (Ptr(o.c.as_mut_ptr()), Ptr(o.a.as_mut_ptr()), Ptr(o.n.as_mut_ptr()), Ptr(o.s.as_mut_ptr())); let next = AtomicUsize::new(0); let (ox, oy, fw, fh) = self.win; let asp = fw / fh; const T: usize = 8; let (tw, thh) = (w.div_ceil(T), h.div_ceil(T)); let all = std::sync::atomic::AtomicU64::new(0);
        let one = |x: usize, y: usize, i: u32| { let px = (y * w + x) as u32; let mut s = Smp::new(px, i, seed); let j = s.r2(); let u = s.r2(); let time = (hf2(s.h, 90) + (i as f32 + 0.5) * 0.618_034).fract();
            let (c0, c1) = (&self.c0, &self.c1); let m = |a: V3, b: V3| mix3(a, b, time); let k = mix(c0.k, c1.k, time);
            let (sx, sy) = (((x as f32 + ox + j.0) / fw * 2. - 1.) * asp * k, (1. - (y as f32 + oy + j.1) / fh * 2.) * k);
            let (r, up, f) = (m(c0.r, c1.r), m(c0.u, c1.u), m(c0.f, c1.f)); let mut o = m(c0.p, c1.p); let mut d = r * sx + up * sy + f;
            if c0.lens > 0. { let ph = 2. * PI * u.1; let seg = 2. * PI / 7.; let blade = (seg * 0.5).cos() / ((ph % seg) - seg * 0.5).cos(); let rr = u.0.sqrt() * mix(c0.lens, c1.lens, time) * mix(1., blade, 0.75); let fd = mix(c0.focus, c1.focus, time); let q = r * (rr * ph.cos() * 0.72) + up * (rr * ph.sin() * 1.1); d = d * fd - q; o = o + q; }
            let (mut al, mut no) = (V3::O, V3::O); let l = self.path(o, d.norm(), time, &mut s, &mut al, &mut no); (l, al, no) };
        std::thread::scope(|sc| { for _ in 0..threads { let (pc, pa, pn, ps, next, one, all) = (pc, pa, pn, ps, &next, &one, &all); sc.spawn(move || { let (pc, pa, pn, ps) = (pc, pa, pn, ps); let mut cnt = 0u64; loop { let q = next.fetch_add(1, Ordering::Relaxed); if q >= tw * thh { break } let (x0, y0) = (q % tw * T, q / tw * T); let (x1, y1) = ((x0 + T).min(w), (y0 + T).min(h));
            let mut acc = [(V3::O, V3::O, V3::O, 0f32); T * T]; let n0 = (spp / 2).max(3); let mut go = |from: u32, to: u32| for y in y0..y1 { for x in x0..x1 { let e = &mut acc[(y - y0) * T + x - x0]; for i in from..to { let (l, a, n) = one(x, y, i); e.0 += l; e.1 += a; e.2 += n; let k = l.lum() * ex; e.3 += k * k } } };
            go(0, n0); drop(go); let k = 1. / n0 as f32; let np = ((x1 - x0) * (y1 - y0)) as f32; let mut er = 0f32; for y in y0..y1 { for x in x0..x1 { let e = &acc[(y - y0) * T + x - x0]; let mu = e.0.lum() * ex * k; let var = (e.3 * k - mu * mu).max(0.) * k; let g = 0.5 / ((mu + 0.004).sqrt() * (1. + mu).powf(1.5)); er += var * g * g } } let er = (er / np).sqrt();
            let n1 = ((er / rough).powi(2) * n0 as f32).clamp(n0 as f32, spp as f32 * 2.) as u32; let mut go = |from: u32, to: u32| for y in y0..y1 { for x in x0..x1 { let e = &mut acc[(y - y0) * T + x - x0]; for i in from..to { let (l, a, n) = one(x, y, i); e.0 += l; e.1 += a; e.2 += n } } }; if n1 > n0 { go(n0, n1) } cnt += n1 as u64 * np as u64; let mut nn = [n1; T * T]; if more > 0 { for y in y0..y1 { for x in x0..x1 { if edge[y * w + x] { let k = (y - y0) * T + x - x0; let e = &mut acc[k]; for i in n1..n1 + more { let (l, a, n) = one(x, y, i); e.0 += l; e.1 += a; e.2 += n } nn[k] = n1 + more; cnt += more as u64 } } } }
            for y in y0..y1 { for x in x0..x1 { let a = &acc[(y - y0) * T + x - x0]; let n1 = nn[(y - y0) * T + x - x0]; let k = 1. / n1 as f32; unsafe { *ps.0.add(y * w + x) = n1 as f32 } let e = (y * w + x) * 3; for (p, q) in [(pc, a.0), (pa, a.1), (pn, a.2)] { unsafe { *p.0.add(e) = q.x * k; *p.0.add(e + 1) = q.y * k; *p.0.add(e + 2) = q.z * k; } } } } } all.fetch_add(cnt, Ordering::Relaxed); }); } });
        (o, all.load(Ordering::Relaxed) as f32 / (w * h) as f32)
    }
}
