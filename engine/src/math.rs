use std::ops::*;
#[derive(Clone, Copy, Debug, Default, PartialEq)]
#[repr(C)]
pub struct V3 { pub x: f32, pub y: f32, pub z: f32 }
#[inline(always)]
pub const fn v(x: f32, y: f32, z: f32) -> V3 { V3 { x, y, z } }
macro_rules! op { ($t:ident,$f:ident,$o:tt) => {
    impl $t for V3 { type Output = V3; #[inline(always)] fn $f(self, b: V3) -> V3 { v(self.x $o b.x, self.y $o b.y, self.z $o b.z) } }
    impl $t<f32> for V3 { type Output = V3; #[inline(always)] fn $f(self, b: f32) -> V3 { v(self.x $o b, self.y $o b, self.z $o b) } } } }
op!(Add, add, +); op!(Sub, sub, -); op!(Mul, mul, *); op!(Div, div, /);
impl Neg for V3 { type Output = V3; #[inline(always)] fn neg(self) -> V3 { v(-self.x, -self.y, -self.z) } }
impl AddAssign for V3 { #[inline(always)] fn add_assign(&mut self, b: V3) { *self = *self + b } }
impl MulAssign for V3 { #[inline(always)] fn mul_assign(&mut self, b: V3) { *self = *self * b } }
impl MulAssign<f32> for V3 { #[inline(always)] fn mul_assign(&mut self, b: f32) { *self = *self * b } }
impl V3 {
    pub const O: V3 = v(0., 0., 0.);
    pub const ONE: V3 = v(1., 1., 1.);
    pub const X: V3 = v(1., 0., 0.);
    pub const Y: V3 = v(0., 1., 0.);
    pub const Z: V3 = v(0., 0., 1.);
    #[inline(always)] pub fn dot(self, b: V3) -> f32 { self.x * b.x + self.y * b.y + self.z * b.z }
    #[inline(always)] pub fn cross(self, b: V3) -> V3 { v(self.y * b.z - self.z * b.y, self.z * b.x - self.x * b.z, self.x * b.y - self.y * b.x) }
    #[inline(always)] pub fn len(self) -> f32 { self.dot(self).sqrt() }
    #[inline(always)] pub fn norm(self) -> V3 { let l = self.len(); if l > 1e-20 { self * (1. / l) } else { V3::Y } }
    #[inline(always)] pub fn min(self, b: V3) -> V3 { v(self.x.min(b.x), self.y.min(b.y), self.z.min(b.z)) }
    #[inline(always)] pub fn max(self, b: V3) -> V3 { v(self.x.max(b.x), self.y.max(b.y), self.z.max(b.z)) }
    #[inline(always)] pub fn abs(self) -> V3 { v(self.x.abs(), self.y.abs(), self.z.abs()) }
    #[inline(always)] pub fn maxc(self) -> f32 { self.x.max(self.y).max(self.z) }
    #[inline(always)] pub fn lum(self) -> f32 { 0.2126 * self.x + 0.7152 * self.y + 0.0722 * self.z }
    #[inline(always)] pub fn get(self, i: usize) -> f32 { match i { 0 => self.x, 1 => self.y, _ => self.z } }
    #[inline(always)] pub fn ok(self) -> bool { self.x.is_finite() && self.y.is_finite() && self.z.is_finite() }
}
#[inline(always)] pub fn mix(a: f32, b: f32, t: f32) -> f32 { a + (b - a) * t }
#[inline(always)] pub fn mix3(a: V3, b: V3, t: f32) -> V3 { a + (b - a) * t }
#[inline(always)] pub fn sat(x: f32) -> f32 { x.clamp(0., 1.) }
#[inline(always)] pub fn smooth(a: f32, b: f32, x: f32) -> f32 { let t = sat((x - a) / (b - a)); t * t * (3. - 2. * t) }
/// 0..1 of the way from a to b
#[inline(always)] pub fn lin(a: f32, b: f32, x: f32) -> f32 { sat((x - a) / (b - a)) }
pub fn out_expo(t: f32) -> f32 { let t = sat(t); if t >= 1. { 1. } else { 1. - (2f32).powf(-10. * t) } }
pub fn out_cubic(t: f32) -> f32 { let t = 1. - sat(t); 1. - t * t * t }
pub fn in_cubic(t: f32) -> f32 { let t = sat(t); t * t * t }
pub fn in_out(t: f32) -> f32 { let t = sat(t); if t < 0.5 { 4. * t * t * t } else { 1. - (-2. * t + 2.).powi(3) / 2. } }
pub fn out_back(t: f32, k: f32) -> f32 { let t = sat(t) - 1.; 1. + (k + 1.) * t * t * t + k * t * t }

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct M3 { pub a: V3, pub b: V3, pub c: V3 }
impl M3 {
    pub const I: M3 = M3 { a: V3::X, b: V3::Y, c: V3::Z };
    #[inline(always)] pub fn mul(&self, p: V3) -> V3 { self.a * p.x + self.b * p.y + self.c * p.z }
    #[inline(always)] pub fn tmul(&self, p: V3) -> V3 { v(self.a.dot(p), self.b.dot(p), self.c.dot(p)) }
    pub fn mm(&self, o: &M3) -> M3 { M3 { a: self.mul(o.a), b: self.mul(o.b), c: self.mul(o.c) } }
    #[inline(always)] pub fn lerp(&self, o: &M3, t: f32) -> M3 { M3 { a: mix3(self.a, o.a, t), b: mix3(self.b, o.b, t), c: mix3(self.c, o.c, t) } }
    pub fn rot(axis: V3, ang: f32) -> M3 {
        let k = axis.norm(); let (s, c) = ang.sin_cos();
        let f = |p: V3| p * c + k.cross(p) * s + k * (k.dot(p) * (1. - c));
        M3 { a: f(V3::X), b: f(V3::Y), c: f(V3::Z) }
    }
    pub fn rx(a: f32) -> M3 { M3::rot(V3::X, a) }
    pub fn ry(a: f32) -> M3 { M3::rot(V3::Y, a) }
    pub fn rz(a: f32) -> M3 { M3::rot(V3::Z, a) }
}
/// a frame around n
#[inline(always)]
pub fn frame(n: V3) -> (V3, V3) {
    let s = if n.z >= 0. { 1. } else { -1. };
    let a = -1. / (s + n.z); let b = n.x * n.y * a;
    (v(1. + s * n.x * n.x * a, s * b, -s * n.x), v(b, s + n.y * n.y * a, -n.y))
}
#[inline(always)] pub fn hash(mut x: u32) -> u32 { x ^= x >> 16; x = x.wrapping_mul(0x7feb352d); x ^= x >> 15; x = x.wrapping_mul(0x846ca68b); x ^ (x >> 16) }
#[inline(always)] pub fn hf(x: u32) -> f32 { (hash(x) >> 8) as f32 * (1. / 16777216.) }
#[inline(always)] pub fn hf2(a: u32, b: u32) -> f32 { hf(a.wrapping_mul(0x9E3779B1) ^ hash(b.wrapping_add(0x5bd1e995))) }
pub fn hv(i: u32) -> V3 { v(hf2(i, 11) * 2. - 1., hf2(i, 12) * 2. - 1., hf2(i, 13) * 2. - 1.) }
/// value noise, 0..1
pub fn noise(p: V3) -> f32 {
    let (fx, fy, fz) = (p.x.floor(), p.y.floor(), p.z.floor());
    let (x, y, z) = (p.x - fx, p.y - fy, p.z - fz);
    let (i, j, k) = (fx as i32, fy as i32, fz as i32);
    let h = |a: i32, b: i32, c: i32| hf((i + a) as u32 ^ hash((j + b) as u32 ^ hash((k + c) as u32)));
    let s = |t: f32| t * t * (3. - 2. * t);
    let (x, y, z) = (s(x), s(y), s(z));
    let l = |c: i32| mix(mix(h(0, 0, c), h(1, 0, c), x), mix(h(0, 1, c), h(1, 1, c), x), y);
    mix(l(0), l(1), z)
}
pub fn fbm(p: V3, n: u32) -> f32 {
    let (mut a, mut s, mut q, mut w) = (0., 0., p, 0.5);
    for _ in 0..n { a += w * noise(q); s += w; w *= 0.5; q = v(q.y * 2.03 + 7.1, q.z * 2.03 - 3.7, q.x * 2.03 + 1.3); }
    a / s
}
/// smooth noise of time, -1..1 (camera shake)
pub fn wob(t: f32, seed: u32) -> f32 { noise(v(t, seed as f32 * 17.3, 0.5)) * 2. - 1. }

pub struct Smp { pub i: u32, pub h: u32, pub d: u32, pub s: u64 }
impl Smp {
    pub fn new(px: u32, i: u32, frame: u32) -> Smp {
        let h = hash(px ^ hash(frame.wrapping_mul(0x9E3779B9)));
        Smp { i, h, d: 0, s: ((h as u64) << 32 | hash(i ^ h) as u64) | 1 }
    }
    #[inline(always)]
    pub fn r(&mut self) -> f32 {
        self.s = self.s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let x = (((self.s >> 18) ^ self.s) >> 27) as u32; let r = (self.s >> 59) as u32;
        (x.rotate_right(r) >> 8) as f32 * (1. / 16777216.)
    }
    /// two numbers; the first pairs are spread evenly over the samples of a pixel
    #[inline(always)]
    pub fn r2(&mut self) -> (f32, f32) {
        if self.d < 7 {
            let d = self.d; self.d += 1;
            let (a, b) = (hf2(self.h, d * 2), hf2(self.h, d * 2 + 1));
            let i = self.i as f32 + 0.5;
            ((a + i * 0.754_877_7).fract(), (b + i * 0.569_840_3).fract())
        } else { (self.r(), self.r()) }
    }
}
