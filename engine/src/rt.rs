use crate::{bvh::*, font::Tris, math::*};
use std::f32::consts::PI;
use std::sync::atomic::{AtomicUsize, Ordering};

#[derive(Clone, Copy, PartialEq, Debug)] pub enum Shape { Box, Mesh(u16), Disc(f32) }
/// kind: 0 as it says, 1 a disc's data side, 2 only light
#[derive(Clone, Copy)] pub struct Mat { pub base: V3, pub metal: f32, pub rough: f32, pub coat: f32, pub crough: f32, pub emit: V3, pub kind: u8, pub bev: f32, pub shade: bool }
pub const fn mat(base: V3, metal: f32, rough: f32) -> Mat { Mat { base, metal, rough, coat: 0., crough: 0.1, emit: V3::O, kind: 0, bev: 0., shade: true } }
impl Mat {
    pub const fn coat(mut self, c: f32, r: f32) -> Mat { self.coat = c; self.crough = r; self }
    pub const fn emit(mut self, e: V3) -> Mat { self.emit = e; self }
    pub const fn bev(mut self, b: f32) -> Mat { self.bev = b; self }
    pub const fn kind(mut self, k: u8) -> Mat { self.kind = k; self }
    pub const fn noshade(mut self) -> Mat { self.shade = false; self }
}
#[derive(Clone, Copy, PartialEq)] pub struct Xf { pub m: M3, pub p: V3 }
/// placed at p, turned by m, half as large as s on each side
pub fn xf(p: V3, m: M3, s: V3) -> Xf { Xf { m: M3 { a: m.a * s.x, b: m.b * s.y, c: m.c * s.z }, p } }
#[derive(Clone, Copy)] pub struct Obj { pub shape: Shape, pub x: Xf, pub mat: Mat }
#[derive(Clone, Copy)] pub struct Light { pub p: V3, pub u: V3, pub v: V3, pub e: V3, pub two: bool, pub see: bool, pub vol: f32 }
#[derive(Clone, Copy)] pub struct Cam { pub p: V3, pub at: V3, pub roll: f32, pub fov: f32, pub lens: f32, pub focus: f32 }
#[derive(Clone, Copy)] pub struct Env { pub top: V3, pub mid: V3, pub bot: V3, pub band: f32 }
#[derive(Clone, Copy)] pub struct Floor { pub y: f32, pub mat: Mat, pub tile: f32, pub smudge: f32 }
#[derive(Clone)] pub struct Scene { pub objs: Vec<Obj>, pub lights: Vec<Light>, pub cam: Cam, pub env: Env, pub floor: Option<Floor>, pub fog: (V3, f32), pub vol: f32, pub depth: u32, pub look: crate::post::Look, pub labels: Vec<crate::post::Label> }

pub struct Mesh { pub t: Vec<[V3; 3]>, pub n: Vec<[V3; 3]>, pub bvh: Bvh, pub b: Bx }
impl Mesh {
    pub fn new(x: &Tris) -> Mesh {
        let mut t = vec![]; let mut n = vec![]; let mut bx = vec![]; let mut all = Bx::E;
        for i in &x.i { let p = i.map(|k| x.v[k as usize]); if (p[1] - p[0]).cross(p[2] - p[0]).len() < 1e-12 { continue }
            let mut b = Bx::E; for q in p { b.add(q); all.add(q) } let e = v(1e-5, 1e-5, 1e-5); b.lo = b.lo - e; b.hi = b.hi + e;
            bx.push(b); t.push([p[0], p[1] - p[0], p[2] - p[0]]); n.push(i.map(|k| x.n[k as usize])); }
        let mut bvh = build(&bx, 4);
        // (in the order of the leaves: neighbours in memory)
        let o = std::mem::take(&mut bvh.prims); let t = o.iter().map(|&i| t[i as usize]).collect(); let n = o.iter().map(|&i| n[i as usize]).collect();
        bvh.prims = (0..o.len() as u32).collect();
        Mesh { t, n, bvh, b: all }
    }
}
struct Inst { shape: Shape, mat: Mat, inv: M3, p: V3, x0: Xf, x1: Xf, mov: bool }
#[inline(always)] fn invert(m: &M3) -> M3 { let (r0, r1, r2) = (m.b.cross(m.c), m.c.cross(m.a), m.a.cross(m.b)); let k = 1. / m.a.dot(r0); M3 { a: r0 * k, b: r1 * k, c: r2 * k } }
impl Inst { #[inline(always)] fn at(&self, time: f32) -> (M3, V3) { if !self.mov { (self.inv, self.p) } else { (invert(&self.x0.m.lerp(&self.x1.m, time)), mix3(self.x0.p, self.x1.p, time)) } } }
#[derive(Clone, Copy)] struct Hit { id: u32, tri: u32, a: f32, b: f32, n: V3 }
const FLOOR: u32 = u32::MAX;
struct CamX { p: V3, r: V3, u: V3, f: V3, k: f32, lens: f32, focus: f32 }
fn camx(c: &Cam) -> CamX { let f = (c.at - c.p).norm(); let r0 = f.cross(if f.y.abs() > 0.999 { V3::Z } else { V3::Y }).norm(); let u0 = r0.cross(f); let (s, k) = c.roll.sin_cos();
    CamX { p: c.p, r: r0 * k + u0 * s, u: u0 * k - r0 * s, f, k: (c.fov.to_radians() * 0.5).tan(), lens: c.lens, focus: if c.focus > 0. { c.focus } else { (c.at - c.p).len() } } }
pub struct World<'a> { inst: Vec<Inst>, tlas: Bvh, mesh: &'a [Mesh], s: &'a Scene, c0: CamX, c1: CamX }
#[inline(always)] fn tri(o: V3, d: V3, t: &[V3; 3], tm: f32) -> Option<(f32, f32, f32)> {
    let p = d.cross(t[2]); let det = t[1].dot(p); if det.abs() < 1e-14 { return None } let k = 1. / det;
    let s = o - t[0]; let a = s.dot(p) * k; if !(0. ..=1.).contains(&a) { return None }
    let q = s.cross(t[1]); let b = d.dot(q) * k; if b < 0. || a + b > 1. { return None }
    let r = t[2].dot(q) * k; if r > 1e-6 && r < tm { Some((r, a, b)) } else { None }
}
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
struct Bsdf { diff: V3, f0: V3, ab: f32, ac: f32, coat: f32, pc: f32, pb: f32, pd: f32 }
impl Bsdf {
    fn new(m: &Mat, nv: f32) -> Bsdf {
        let f0 = mix3(v(0.04, 0.04, 0.04), m.base, m.metal); let diff = m.base * (1. - m.metal);
        let fc = m.coat * (0.04 + 0.96 * p5(1. - nv)); let fb = f0 + (V3::ONE - f0) * p5(1. - nv);
        let (a, b, c) = (fc * 1.2, (1. - fc) * fb.maxc(), (1. - fc) * diff.maxc()); let k = 1. / (a + b + c).max(1e-6);
        Bsdf { diff, f0, ab: (m.rough * m.rough).max(0.0015), ac: (m.crough * m.crough).max(0.0015), coat: m.coat, pc: a * k, pb: b * k, pd: c * k }
    }
    #[inline(always)] fn eval(&self, o: V3, i: V3) -> (V3, f32) {
        let (nl, nv) = (i.z, o.z); if nl <= 0. || nv <= 0. { return (V3::O, 0.) }
        let h = (o + i).norm(); let vh = o.dot(h).max(0.); let f = p5(1. - vh); let (b2, c2) = (self.ab * self.ab, self.ac * self.ac);
        let db = dggx(b2, h.z); let fb = self.f0 + (V3::ONE - self.f0) * f;
        let mut r = fb * (db * vis(b2, nl, nv)) + self.diff * ((1. - fb.maxc()) / PI); let mut p = self.pb * g1(b2, nv) * db / (4. * nv) + self.pd * nl / PI;
        if self.coat > 0. { let dc = dggx(c2, h.z); let kc = 1. - self.coat * (0.04 + 0.96 * p5(1. - nv)); r = r * kc; let s = self.coat * (0.04 + 0.96 * f) * dc * vis(c2, nl, nv); r = r + v(s, s, s); p += self.pc * g1(c2, nv) * dc / (4. * nv); }
        (r * nl, p)
    }
    fn sample(&self, o: V3, s: &mut Smp) -> V3 {
        let u = s.r2(); let k = s.r();
        if k < self.pd { let r = u.0.sqrt(); let ph = 2. * PI * u.1; v(r * ph.cos(), r * ph.sin(), (1. - u.0).max(0.).sqrt()) }
        else { let h = vndf(o, if k < self.pd + self.pb { self.ab } else { self.ac }, u); h * (2. * o.dot(h)) - o }
    }
}
/// the colour of light of a wavelength (nm), as the eye and the screen take it
fn wave(l: f32) -> V3 { let g = |c: f32, w: f32| (-((l - c) / w).powi(2)).exp(); v(g(612., 42.) + 0.28 * g(438., 22.), 0.95 * g(543., 40.), 1.1 * g(456., 28.)) }
#[inline(always)] fn cl(c: V3, m: f32) -> V3 { let x = c.maxc(); if !c.ok() { V3::O } else if x > m { c * (m / x) } else { c } }
impl Env { #[inline(always)] pub fn at(&self, d: V3) -> V3 { let y = d.y; if y >= 0. { mix3(self.mid, self.top, 1. - (-y * self.band).exp()) } else { mix3(self.mid, self.bot, 1. - (y * self.band).exp()) } } }
impl Light {
    #[inline(always)] fn n(&self) -> V3 { self.u.cross(self.v).norm() }
    #[inline(always)] fn area(&self) -> f32 { 4. * self.u.cross(self.v).len() }
    #[inline(always)] fn hit(&self, o: V3, d: V3) -> Option<(f32, f32)> { let n = self.n(); let c = -d.dot(n); if c.abs() < 1e-5 || (c < 0. && !self.two) { return None } let t = (self.p - o).dot(n) / d.dot(n); if t < 1e-4 { return None }
        let q = o + d * t - self.p; if q.dot(self.u).abs() <= self.u.dot(self.u) && q.dot(self.v).abs() <= self.v.dot(self.v) { Some((t, c.abs())) } else { None } }
}
pub struct Out { pub w: usize, pub h: usize, pub c: Vec<f32>, pub a: Vec<f32>, pub n: Vec<f32> }
#[derive(Clone, Copy)] struct Ptr(*mut f32); unsafe impl Send for Ptr {} unsafe impl Sync for Ptr {}
impl<'a> World<'a> {
    pub fn new(s0: &'a Scene, s1: &Scene, mesh: &'a [Mesh]) -> World<'a> {
        let mut inst = Vec::with_capacity(s0.objs.len()); let mut bx = Vec::with_capacity(s0.objs.len());
        for (a, b) in s0.objs.iter().zip(&s1.objs) {
            let l = match a.shape { Shape::Mesh(m) => mesh[m as usize].b, _ => Bx { lo: v(-1., -1., -1.), hi: v(1., 1., 1.) } };
            let mut w = Bx::E; for x in [&a.x, &b.x] { for k in 0..8 { let c = v(if k & 1 > 0 { l.hi.x } else { l.lo.x }, if k & 2 > 0 { l.hi.y } else { l.lo.y }, if k & 4 > 0 { l.hi.z } else { l.lo.z }); w.add(x.m.mul(c) + x.p) } }
            let e = (w.hi - w.lo).maxc() * 1e-5 + 1e-6; w.lo = w.lo - v(e, e, e); w.hi = w.hi + v(e, e, e);
            bx.push(w); inst.push(Inst { shape: a.shape, mat: a.mat, inv: invert(&a.x.m), p: a.x.p, x0: a.x, x1: b.x, mov: a.x != b.x });
        }
        let tlas = build(&bx, 2); World { inst, tlas, mesh, s: s0, c0: camx(&s0.cam), c1: camx(&s1.cam) }
    }
    fn near(&self, o: V3, d: V3, time: f32, t: &mut f32) -> Option<Hit> {
        let mut h = None;
        self.tlas.walk(o, d, t, |id, t| { let i = &self.inst[id as usize]; let (m, p) = i.at(time); let (lo, ld) = (m.tmul(o - p), m.tmul(d));
            match i.shape {
                Shape::Box => if let Some((r, n)) = cube(lo, ld, *t) { *t = r; h = Some(Hit { id, tri: 0, a: 0., b: 0., n }) },
                Shape::Disc(ri) => if let Some((r, n)) = plate(lo, ld, ri, *t) { *t = r; h = Some(Hit { id, tri: 0, a: 0., b: 0., n }) },
                Shape::Mesh(k) => { let e = &self.mesh[k as usize]; e.bvh.walk(lo, ld, t, |q, t| { if let Some((r, a, b)) = tri(lo, ld, &e.t[q as usize], *t) { *t = r; h = Some(Hit { id, tri: q, a, b, n: V3::O }) } false }); }
            } false });
        if let Some(f) = &self.s.floor { if d.y < -1e-6 { let r = (f.y - o.y) / d.y; if r > 1e-4 && r < *t { *t = r; h = Some(Hit { id: FLOOR, tri: 0, a: 0., b: 0., n: V3::Y }) } } }
        h
    }
    fn dark(&self, o: V3, d: V3, time: f32, tm: f32) -> bool {
        let mut t = tm;
        if let Some(f) = &self.s.floor { if d.y < -1e-6 { let r = (f.y - o.y) / d.y; if r > 1e-4 && r < tm { return true } } }
        self.tlas.walk(o, d, &mut t, |id, _| { let i = &self.inst[id as usize]; if !i.mat.shade { return false } let (m, p) = i.at(time); let (lo, ld) = (m.tmul(o - p), m.tmul(d));
            match i.shape { Shape::Box => cube(lo, ld, tm).is_some(), Shape::Disc(ri) => plate(lo, ld, ri, tm).is_some(),
                Shape::Mesh(k) => { let e = &self.mesh[k as usize]; let mut tt = tm; e.bvh.walk(lo, ld, &mut tt, |q, _| tri(lo, ld, &e.t[q as usize], tm).is_some()) } } })
    }
    /// light the air scatters on the way of a camera ray, with the shadows in it
    fn air(&self, o: V3, d: V3, tm: f32, time: f32, s: &mut Smp) -> V3 {
        let ls: Vec<&Light> = self.s.lights.iter().filter(|l| l.vol > 0.).collect(); if ls.is_empty() { return V3::O }
        let q = ls[((s.r() * ls.len() as f32) as usize).min(ls.len() - 1)]; let (a, b) = (s.r() * 2. - 1., s.r() * 2. - 1.); let lp = q.p + q.u * a + q.v * b;
        let tm = tm.min(200.); let dl = (lp - o).dot(d); let h = (o + d * dl - lp).len().max(1e-3); let (ta, tb) = ((-dl / h).atan(), ((tm - dl) / h).atan());
        let x = h * mix(ta, tb, s.r()).tan(); let t = dl + x; let pdf = h / ((tb - ta) * (h * h + x * x)); let p = o + d * t; let w = lp - p; let r2 = w.dot(w); let r = r2.sqrt(); let wd = w * (1. / r);
        let c = -wd.dot(q.n()); let c = if q.two { c.abs() } else { c }; if c <= 0. || self.dark(p, wd, time, r * 0.999) { return V3::O }
        cl(q.e * (q.vol * self.s.vol * c * q.area() * ls.len() as f32 / (r2 * pdf * 4. * PI)), 6.)
    }
    fn path(&self, mut o: V3, mut d: V3, time: f32, s: &mut Smp, alb: &mut V3, nor: &mut V3) -> V3 {
        let sc = self.s; let mut l = V3::O; let mut tp = V3::ONE; let mut pdf = -1f32; let nl = sc.lights.len() as f32;
        for b in 0..sc.depth {
            let lim = if b == 0 { 60. } else { 9. };
            let mut t = 1e6; let h = self.near(o, d, time, &mut t);
            for q in &sc.lights { if b == 0 && !q.see { continue } if let Some((r, c)) = q.hit(o, d) { if r < t {
                let w = if pdf < 0. { 1. } else { let pl = r * r / (c * q.area()) * if b == 1 { 1. } else { 1. / nl }; pdf * pdf / (pdf * pdf + pl * pl) };
                l += cl(tp * q.e * w, lim); if b == 0 { *alb = V3::ONE } } } }
            if b == 0 && sc.vol > 0. { l += self.air(o, d, t, time, s) }
            if b == 0 && sc.fog.1 > 0. { let k = (-(t.min(400.)) * sc.fog.1).exp(); l += sc.fog.0 * (1. - k); tp = tp * k; }
            let Some(h) = h else { l += cl(tp * sc.env.at(d), lim); break };
            let mut p = o + d * t;
            let (mut m, ng, mut ns, extra);
            if h.id == FLOOR { let f = sc.floor.as_ref().unwrap(); m = f.mat; ng = V3::Y; ns = ng; p.y = f.y; extra = None;
                if f.smudge > 0. { let k = fbm(v(p.x * 0.9, 0., p.z * 0.9), 4); let k2 = noise(v(p.x * 7., 3., p.z * 7.)); m.rough = (m.rough * (1. + f.smudge * (k * 2.4 - 1.) + f.smudge * 0.25 * (k2 - 0.5))).clamp(0.02, 1.); m.base = m.base * (0.75 + 0.5 * k); }
                if f.tile > 0. { let g = |x: f32| { let q = x / f.tile; ((q - q.round()).abs()) * f.tile }; let e = g(p.x).min(g(p.z)); if e < 0.012 { m.base = m.base * 0.25; m.rough = 0.9; m.coat = 0. } }
            } else { let i = &self.inst[h.id as usize]; m = i.mat; let (inv, ip) = i.at(time); let mut ln = h.n; extra = match i.shape {
                    Shape::Mesh(k) => { let e = &self.mesh[k as usize]; let q = h.tri as usize; ln = e.t[q][1].cross(e.t[q][2]); let n = &e.n[q]; ns = inv.mul(n[0] * (1. - h.a - h.b) + n[1] * h.a + n[2] * h.b).norm(); None }
                    Shape::Box => { ns = inv.mul(ln).norm(); if m.bev > 0. { // the edges are round to the light only
                            let q = inv.tmul(p - ip); let sz = v(1. / inv.a.len(), 1. / inv.b.len(), 1. / inv.c.len()); let mut k = ln;
                            let mut f = |x: f32, s: f32| -> f32 { let e = (1. - x.abs()) * s; if e < m.bev { let y = 1. - e / m.bev; x.signum() * y * y } else { 0. } };
                            if ln.x == 0. { k.x = f(q.x, sz.x) } if ln.y == 0. { k.y = f(q.y, sz.y) } if ln.z == 0. { k.z = f(q.z, sz.z) }
                            ns = (inv.a.norm() * k.x + inv.b.norm() * k.y + inv.c.norm() * k.z).norm(); } None }
                    Shape::Disc(_) => { ns = inv.mul(ln).norm(); let q = inv.tmul(p - ip); let r = q.x.hypot(q.z); Some((r, inv.mul(v(q.x / r, 0., q.z / r)).norm(), ln.y)) } };
                ng = inv.mul(ln).norm(); }
            let ng = if ng.dot(d) > 0. { -ng } else { ng }; if ns.dot(ng) < 0. { ns = -ns }
            if ns.dot(d) > -0.01 { ns = (ns - d * (ns.dot(d) + 0.02)).norm(); }
            let mut grate = None;
            if m.kind == 1 { let (r, rd, side) = extra.unwrap(); if side != 0. {
                if r < 0.19 || r > 0.975 { m = mat(v(0.03, 0.032, 0.036), 0., 0.12).coat(1., 0.05) }
                else if r < 0.36 { let ring = (r - 0.275).abs() < 0.012; m = mat(v(0.42, 0.42, 0.45), 1., if ring { 0.5 } else { 0.22 }).coat(1., 0.05) }
                else { let burnt = r < 0.80; m.base = m.base * if burnt { 0.80 } else { 1. }; let t = rd.cross(ns).norm(); grate = Some((rd, t)); m.coat = 1.; m.crough = 0.04; if (r - 0.80).abs() < 0.0015 || (r - 0.372).abs() < 0.002 { m.base = m.base * 0.5 } } } }
            if b == 0 { *alb = if m.emit.maxc() > 0. { cl(m.emit, 1.) } else { mix3(m.base, V3::ONE, 0.04 * m.coat) }; *nor = ns; }
            if m.emit.maxc() > 0. { l += cl(tp * m.emit, lim); if m.kind == 2 { break } }
            let (fx, fy) = frame(ns); let wo = v(-d.dot(fx), -d.dot(fy), (-d.dot(ns)).max(0.001)); let bs = Bsdf::new(&m, wo.z);
            let eps = 1e-4 * (1. + p.abs().maxc() * 0.2); let q0 = p + ng * eps;
            let n_l = sc.lights.len(); let (from, to, pk) = if b == 0 { (0, n_l, 1.) } else if n_l > 0 { let k = ((s.r() * nl) as usize).min(n_l - 1); (k, k + 1, 1. / nl) } else { (0, 0, 1.) };
            for q in &sc.lights[from..to] { let u = s.r2(); let lp = q.p + q.u * (u.0 * 2. - 1.) + q.v * (u.1 * 2. - 1.); let w = lp - q0; let r2 = w.dot(w); let r = r2.sqrt(); let w = w * (1. / r);
                let c = -w.dot(q.n()); let c = if q.two { c.abs() } else { c }; if c <= 1e-4 || w.dot(ng) <= 0. { continue }
                let wi = v(w.dot(fx), w.dot(fy), w.dot(ns)); let (mut f, pb) = bs.eval(wo, wi); let pl = r2 / (c * q.area()) * pk;
                f = f * (pl * pl / (pl * pl + pb * pb));
                if let Some((rd, tt)) = grate { let hh = w - d; let (hr, ht) = (hh.dot(rd).abs(), hh.dot(tt)); let g = (-(ht / 0.075).powi(2)).exp(); if g > 1e-3 { let mut c = V3::O; for k in 1..4 { let k = k as f32; c += wave(1050. * hr / k) * (1. / k) } f += c * (g * 1.5 * wi.z.max(0.)) } }
                if f.maxc() <= 1e-7 { continue } if self.dark(q0, w, time, r * 0.999) { continue }
                l += cl(tp * f * q.e * (1. / pl), lim); }
            let wi = bs.sample(wo, s); if wi.z <= 0. { break } let (f, pp) = bs.eval(wo, wi); if pp <= 1e-8 { break }
            d = (fx * wi.x + fy * wi.y + ns * wi.z).norm(); if d.dot(ng) <= 0. { break }
            tp = tp * f * (1. / pp); pdf = pp; o = q0;
            if b >= 1 { let k = tp.maxc().min(0.95); if s.r() > k { break } tp = tp * (1. / k); }
        }
        l
    }
    pub fn render(&self, w: usize, h: usize, spp: u32, seed: u32, threads: usize) -> Out {
        let mut o = Out { w, h, c: vec![0.; w * h * 3], a: vec![0.; w * h * 3], n: vec![0.; w * h * 3] };
        let (pc, pa, pn) = (Ptr(o.c.as_mut_ptr()), Ptr(o.a.as_mut_ptr()), Ptr(o.n.as_mut_ptr())); let next = AtomicUsize::new(0); let asp = w as f32 / h as f32;
        std::thread::scope(|sc| { for _ in 0..threads { let (pc, pa, pn, next) = (pc, pa, pn, &next); sc.spawn(move || { let (pc, pa, pn) = (pc, pa, pn); loop { let y0 = next.fetch_add(4, Ordering::Relaxed); if y0 >= h { break }
            for y in y0..(y0 + 4).min(h) { for x in 0..w { let px = (y * w + x) as u32; let (mut c, mut a, mut n) = (V3::O, V3::O, V3::O);
                for i in 0..spp { let mut s = Smp::new(px, i, seed); let j = s.r2(); let u = s.r2(); let time = (i as f32 + s.r()) / spp as f32;
                    let (c0, c1) = (&self.c0, &self.c1); let m = |a: V3, b: V3| mix3(a, b, time); let k = mix(c0.k, c1.k, time);
                    let (sx, sy) = (((x as f32 + j.0) / w as f32 * 2. - 1.) * asp * k, (1. - (y as f32 + j.1) / h as f32 * 2.) * k);
                    let (r, up, f) = (m(c0.r, c1.r), m(c0.u, c1.u), m(c0.f, c1.f)); let mut o = m(c0.p, c1.p); let mut d = r * sx + up * sy + f;
                    if c0.lens > 0. { let rr = u.0.sqrt() * mix(c0.lens, c1.lens, time); let ph = 2. * PI * u.1; let fd = mix(c0.focus, c1.focus, time); let q = r * (rr * ph.cos()) + up * (rr * ph.sin()); d = d * fd - q; o = o + q; }
                    let (mut al, mut no) = (V3::O, V3::O); let l = self.path(o, d.norm(), time, &mut s, &mut al, &mut no); c += l; a += al; n += no; }
                let k = 1. / spp as f32; let e = (px * 3) as usize; for (p, q) in [(pc, c), (pa, a), (pn, n)] { unsafe { *p.0.add(e) = q.x * k; *p.0.add(e + 1) = q.y * k; *p.0.add(e + 2) = q.z * k; } } } } } }); } });
        o
    }
}
