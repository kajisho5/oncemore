// every frame helped by the two before it and the two after it: each point is followed to where it was and will be, and the light found there is counted in when it is the same thing and, as far as the noise lets one say, the same light.
// What looks to both sides in time does not lag behind; what has changed is left alone.
use crate::{math::*, post::*, rt::*, shots::Shot};
pub struct Frame { pub i: i32, pub sh: Shot, pub o: Out, pub g: First, pub m: Vec<V3>, pub s: Vec<f32>, pub look: Look, pub labels: Vec<Label>, pub seed: u32 }
const R: i32 = 3;
fn each<T: Send, F: Fn(usize, &mut T) + Sync>(d: &mut [T], w: usize, th: usize, f: F) { let n = (d.len() / w).div_ceil(th * 4).max(1) * w; let mut j: Vec<_> = d.chunks_mut(n).enumerate().collect(); j.reverse(); let q = std::sync::Mutex::new(j); let (q, f) = (&q, &f); std::thread::scope(|s| for _ in 0..th { s.spawn(move || loop { let Some((k, c)) = q.lock().unwrap().pop() else { break }; for (i, x) in c.iter_mut().enumerate() { f(k * n + i, x) } }); }) }
impl Frame {
    pub fn new(i: i32, sh: Shot, o: Out, g: First, look: Look, labels: Vec<Label>, seed: u32, th: usize) -> Frame {
        // how bright it is round each point, on a scale the eye would use, and how much that varies
        let (w, h) = (o.w, o.h); let e = look.exp * 8.; let y: Vec<V3> = (0..w * h).map(|i| { let q = |k: usize| (o.c[i * 3 + k].max(0.) * e + 1.).ln(); v(q(0), q(1), q(2)) }).collect();
        let sum = |src: &dyn Fn(usize) -> [f32; 4]| -> Vec<[f32; 4]> { let mut a = vec![[0f32; 4]; w * h]; for y in 0..h { let mut c = [0f32; 4]; for x in -R..w as i32 { if x + R < w as i32 { let v = src(y * w + (x + R) as usize); for k in 0..4 { c[k] += v[k] } } if x - R - 1 >= 0 { let v = src(y * w + (x - R - 1) as usize); for k in 0..4 { c[k] -= v[k] } } if x >= 0 { a[y * w + x as usize] = c } } } a };
        let a = sum(&|i| { let c = y[i]; [c.x, c.y, c.z, c.dot(c)] }); let mut b = vec![[0f32; 4]; w * h]; { let mut c = vec![[0f32; 4]; w]; for y in -R..h as i32 { if y + R < h as i32 { let r = &a[(y + R) as usize * w..][..w]; for x in 0..w { for k in 0..4 { c[x][k] += r[x][k] } } } if y - R - 1 >= 0 { let r = &a[(y - R - 1) as usize * w..][..w]; for x in 0..w { for k in 0..4 { c[x][k] -= r[x][k] } } } if y >= 0 { b[y as usize * w..][..w].copy_from_slice(&c) } } }
        let mut m = vec![V3::O; w * h]; let mut s = vec![0f32; w * h]; for y in 0..h as i32 { for x in 0..w as i32 { let n = (((x + R).min(w as i32 - 1) - (x - R).max(0) + 1) * ((y + R).min(h as i32 - 1) - (y - R).max(0) + 1)) as f32; let i = y as usize * w + x as usize; let q = b[i]; let c = v(q[0], q[1], q[2]) * (1. / n); m[i] = c; s[i] = (q[3] / n - c.dot(c)).max(0.) / n } }
        let _ = th; Frame { i, sh, o, g, m, s, look, labels, seed }
    }
}
/// frame i of these, helped by the others
pub fn settle(fr: &[&Frame], i: usize, th: usize) -> (Out, f32) {
    let f = fr[i]; let (w, h) = (f.o.w, f.o.h); let mut r = vec![[0f32; 10]; w * h]; let ot: Vec<&&Frame> = fr.iter().enumerate().filter(|(j, k)| *j != i && k.sh == f.sh && k.g.cam.near(&f.g.cam)).map(|(_, k)| k).collect();
    let edge = |g: &First, i: usize| { let (x, y) = (i % w, i / w); let a = g.id[i]; (x > 0 && g.id[i - 1] != a) || (x + 1 < w && g.id[i + 1] != a) || (y > 0 && g.id[i - w] != a) || (y + 1 < h && g.id[i + w] != a) };
    each(&mut r, w, th, |i, r| { let g = |o: &Out, i: usize, k: f32, r: &mut [f32; 10]| { for e in 0..3 { r[e] += o.c[i * 3 + e] * k; r[3 + e] += o.a[i * 3 + e] * k; r[6 + e] += o.n[i * 3 + e] * k } r[9] += k }; g(&f.o, i, f.o.s[i], r); let id = f.g.id[i]; let e0 = edge(&f.g, i); let a0 = v(f.o.a[i * 3], f.o.a[i * 3 + 1], f.o.a[i * 3 + 2]);
        for k in &ot { let p = match id { SKY | FLOOR => f.g.q[i], _ => { if k.g.xf.len() != f.g.xf.len() { continue } let (m, p) = &k.g.xf[id as usize]; m.mul(f.g.q[i]) + *p } }; let (ox, oy, fw, fh) = k.g.win; let Some((x, y, z)) = k.g.cam.see(p, id == SKY, fw as usize, fh as usize) else { continue }; let (x, y) = (x - ox, y - oy); let (px, py) = (x.floor(), y.floor()); if px < 0. || py < 0. || px >= w as f32 || py >= h as f32 { continue }
            let j = py as usize * w + px as usize; if k.g.id[j] != id || (k.g.z[j] - z).abs() > 0.03 * z { continue } let (dx, dy) = (x - px - 0.5, y - py - 0.5); let q = if e0 || edge(&k.g, j) { 16. } else { 2.2 }; let mut q = (-(dx * dx + dy * dy) * q).exp();
            let a = v(k.o.a[j * 3], k.o.a[j * 3 + 1], k.o.a[j * 3 + 2]) - a0; q *= (-a.dot(a) * 60.).exp(); let d = f.m[i] - k.m[j]; let zz = d.dot(d) / (f.s[i] + k.s[j] + 0.0012); q *= (-zz * 0.16).exp(); if q > 0.02 { g(&k.o, j, q * k.o.s[j], r) } } });
    let mut o = Out { w, h, c: vec![0.; w * h * 3], a: vec![0.; w * h * 3], n: vec![0.; w * h * 3], s: vec![0.; w * h] }; let mut all = 0f64; for (i, r) in r.iter().enumerate() { let k = 1. / r[9]; for e in 0..3 { o.c[i * 3 + e] = r[e] * k; o.a[i * 3 + e] = r[3 + e] * k; o.n[i * 3 + e] = r[6 + e] * k } o.s[i] = r[9]; all += r[9] as f64 } (o, (all / (w * h) as f64) as f32)
}
