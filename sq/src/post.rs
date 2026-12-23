use crate::{font::Font, math::*, rt::Out};
use std::ffi::{c_char, c_int, c_void, CString};
#[derive(Clone, Copy)] pub struct Look { pub exp: f32, pub bloom: f32, pub streak: f32, pub shaft: Option<(f32, f32, f32, f32)>, pub ca: f32, pub vig: f32, pub grain: f32, pub sat: f32, pub tint: V3, pub fade: f32, pub flash: f32, pub halo: f32, pub low: f32, pub lowr: f32, pub lows: (f32, f32), pub high: f32, pub highs: (f32, f32), pub split: f32 }
pub const LOOK: Look = Look { exp: 1., bloom: 0.10, streak: 0.05, shaft: None, ca: 0.0012, vig: 0.42, grain: 0.022, sat: 1.06, tint: V3::ONE, fade: 1., flash: 0., halo: 0.05, low: 0., lowr: 0.75, lows: (0.72, 0.96), high: 0., highs: (0.30, 0.02), split: 0.65 };
/// words over the picture; x, y (the baseline) and size (of the capitals) on a 1920 x 1080 frame; al: -1 from x, 0 round x, 1 up to x
#[derive(Clone)] pub struct Label { pub f: usize, pub s: String, pub x: f32, pub y: f32, pub size: f32, pub track: f32, pub col: V3, pub a: f32, pub al: i8 }

#[link(name = "dl")] extern "C" { fn dlopen(f: *const c_char, flag: c_int) -> *mut c_void; fn dlsym(h: *mut c_void, n: *const c_char) -> *mut c_void; }
pub struct Oidn { h: *mut c_void, dev: *mut c_void }
impl Oidn {
    fn f(&self, n: &str) -> *mut c_void { let c = CString::new(n).unwrap(); let p = unsafe { dlsym(self.h, c.as_ptr()) }; assert!(!p.is_null(), "{n}"); p }
    pub fn new(dir: &str, threads: i32) -> Oidn { unsafe {
        let o = |n: &str| { let c = CString::new(format!("{dir}/{n}")).unwrap(); let h = dlopen(c.as_ptr(), 0x102); assert!(!h.is_null(), "{n}"); h };
        o("libtbb.so.12.5"); let h = o("libOpenImageDenoise.so.1.4.3"); let mut s = Oidn { h, dev: std::ptr::null_mut() };
        let new: extern "C" fn(c_int) -> *mut c_void = std::mem::transmute(s.f("oidnNewDevice")); s.dev = new(0);
        let set: extern "C" fn(*mut c_void, *const c_char, c_int) = std::mem::transmute(s.f("oidnSetDevice1i")); let n = CString::new("numThreads").unwrap(); set(s.dev, n.as_ptr(), threads);
        let com: extern "C" fn(*mut c_void) = std::mem::transmute(s.f("oidnCommitDevice")); com(s.dev); s } }
    pub fn run(&self, o: &mut Out) { unsafe {
        let mut r = vec![0f32; o.c.len()];
        let nf: extern "C" fn(*mut c_void, *const c_char) -> *mut c_void = std::mem::transmute(self.f("oidnNewFilter")); let t = CString::new("RT").unwrap(); let f = nf(self.dev, t.as_ptr());
        let img: extern "C" fn(*mut c_void, *const c_char, *mut c_void, c_int, usize, usize, usize, usize, usize) = std::mem::transmute(self.f("oidnSetSharedFilterImage"));
        for (n, p) in [("color", o.c.as_mut_ptr()), ("albedo", o.a.as_mut_ptr()), ("normal", o.n.as_mut_ptr()), ("output", r.as_mut_ptr())] { let c = CString::new(n).unwrap(); img(f, c.as_ptr(), p as *mut c_void, 3, o.w, o.h, 0, 0, 0); }
        let b: extern "C" fn(*mut c_void, *const c_char, bool) = std::mem::transmute(self.f("oidnSetFilter1b")); let c = CString::new("hdr").unwrap(); b(f, c.as_ptr(), true);
        let go: extern "C" fn(*mut c_void) = std::mem::transmute(self.f("oidnCommitFilter")); go(f); let go: extern "C" fn(*mut c_void) = std::mem::transmute(self.f("oidnExecuteFilter")); go(f);
        let er: extern "C" fn(*mut c_void, *mut *const c_char) -> c_int = std::mem::transmute(self.f("oidnGetDeviceError")); let mut m: *const c_char = std::ptr::null(); let e = er(self.dev, &mut m);
        if e != 0 { eprintln!("oidn {e}: {:?}", std::ffi::CStr::from_ptr(m)) }
        let rel: extern "C" fn(*mut c_void) = std::mem::transmute(self.f("oidnReleaseFilter")); rel(f); o.c = r; } }
}
#[derive(Clone)] pub struct Img { pub w: usize, pub h: usize, pub d: Vec<V3> }
fn rows<F: Fn(usize, &mut [V3]) + Sync>(i: &mut Img, th: usize, f: F) {
    let w = i.w; let n = i.h.div_ceil(th * 4).max(1);
    let mut it: Vec<(usize, &mut [V3])> = i.d.chunks_mut(w * n).enumerate().collect(); it.reverse(); let q = std::sync::Mutex::new(it); let (q, f) = (&q, &f);
    std::thread::scope(|s| {
        for _ in 0..th { s.spawn(move || loop { let Some((k, c)) = q.lock().unwrap().pop() else { break }; for (j, r) in c.chunks_mut(w).enumerate() { f(k * n + j, r) } }); } });
}
impl Img {
    fn new(w: usize, h: usize) -> Img { Img { w, h, d: vec![V3::O; w * h] } }
    #[inline(always)] fn px(&self, x: i32, y: i32) -> V3 { self.d[y.clamp(0, self.h as i32 - 1) as usize * self.w + x.clamp(0, self.w as i32 - 1) as usize] }
    /// at a point, in pixels, between the four round it
    #[inline(always)] fn at(&self, x: f32, y: f32) -> V3 { let (x, y) = (x - 0.5, y - 0.5); let (fx, fy) = (x.floor(), y.floor()); let (a, b) = (x - fx, y - fy); let (i, j) = (fx as i32, fy as i32);
        mix3(mix3(self.px(i, j), self.px(i + 1, j), a), mix3(self.px(i, j + 1), self.px(i + 1, j + 1), a), b) }
    fn half(&self, th: usize) -> Img { let mut o = Img::new(self.w.div_ceil(2), self.h.div_ceil(2)); rows(&mut o, th, |y, r| for (x, p) in r.iter_mut().enumerate() { let (cx, cy) = (x as f32 * 2. + 1., y as f32 * 2. + 1.); *p = (self.at(cx - 1., cy - 1.) + self.at(cx + 1., cy - 1.) + self.at(cx - 1., cy + 1.) + self.at(cx + 1., cy + 1.)) * 0.25 }); o }
}
fn film(x: f32) -> f32 { let x = x.max(0.); ((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)).min(1.) }
pub fn srgb(x: f32) -> f32 { let x = sat(x); if x <= 0.0031308 { x * 12.92 } else { 1.055 * x.powf(1. / 2.4) - 0.055 } }
pub fn finish(o: &Out, lk: &Look, labels: &[Label], fonts: &[Font], w: usize, h: usize, frame: u32, th: usize) -> Vec<u8> {
    let mut a = Img { w: o.w, h: o.h, d: (0..o.w * o.h).map(|i| { let c = v(o.c[i * 3], o.c[i * 3 + 1], o.c[i * 3 + 2]); if c.ok() { c.max(V3::O) * lk.exp } else { V3::O } }).collect() };
    // light spilling round what is bright: halves of halves, added up again
    let mut ps = vec![a.half(th)]; while ps.len() < 7 && ps.last().unwrap().w > 12 { let n = ps.last().unwrap().half(th); ps.push(n) }
    let quarter = ps[1].clone();
    for i in (0..ps.len() - 1).rev() { let (l, r) = ps.split_at_mut(i + 1); let (d, s) = (&mut l[i], &r[0]); let (kx, ky) = (s.w as f32 / d.w as f32, s.h as f32 / d.h as f32);
        rows(d, th, |y, row| for (x, p) in row.iter_mut().enumerate() { let (cx, cy) = ((x as f32 + 0.5) * kx, (y as f32 + 0.5) * ky); let b = (s.at(cx - 0.7, cy - 0.7) + s.at(cx + 0.7, cy - 0.7) + s.at(cx - 0.7, cy + 0.7) + s.at(cx + 0.7, cy + 0.7)) * 0.25; *p = *p * 0.42 + b * 0.62; }); }
    let bright = |c: V3, k: f32| { let m = c.maxc(); if m > k { c * ((m - k) / m) } else { V3::O } };
    // a lens's streak across what is brightest
    let mut st = quarter.clone(); if lk.streak > 0. { let ww = st.w; rows(&mut st, th, |_, r| { for p in r.iter_mut() { let b = bright(*p, 1.6); *p = b * (1. / (1. + 0.10 * b.maxc())) } let g = 0.974f32; let mut acc = V3::O; let mut t = vec![V3::O; ww]; for x in 0..ww { acc = acc * g + r[x] * (1. - g); t[x] = acc } acc = V3::O; for x in (0..ww).rev() { acc = acc * g + r[x] * (1. - g); t[x] += acc } r.copy_from_slice(&t) }); }
    // light that came back from the film's base: a small red glow round what is bright
    let mut ha = ps[0].clone(); { let q = &quarter; let (kx, ky) = (q.w as f32 / ha.w as f32, q.h as f32 / ha.h as f32); rows(&mut ha, th, |y, r| for (x, p) in r.iter_mut().enumerate() { *p = bright(q.at((x as f32 + 0.5) * kx, (y as f32 + 0.5) * ky), 1.1) }); }
    // light in the air, drawn from a point of the picture
    let mut sh = Img::new(1, 1); if let Some((cx, cy, k, len)) = lk.shaft { let q = &quarter; sh = Img::new(q.w, q.h); let (cx, cy) = (cx * q.w as f32, cy * q.h as f32);
        rows(&mut sh, th, |y, r| for (x, p) in r.iter_mut().enumerate() { let (px, py) = (x as f32 + 0.5, y as f32 + 0.5); let j = hf2(x as u32 + frame, y as u32); let mut c = V3::O; let mut g = 1.; let mut s = 0.; for i in 0..36 { let t = (i as f32 + j) / 36. * len; c += bright(q.at(px + (cx - px) * t, py + (cy - py) * t), 0.7) * g; s += g; g *= 0.955 } *p = c * (k / s) }); }
    let (bl, asp) = (&ps[0], a.w as f32 / a.h as f32); let (aw, ah) = (a.w as f32, a.h as f32); let src = a.clone();
    rows(&mut a, th, |y, r| for (x, p) in r.iter_mut().enumerate() {
        let (u, w0) = ((x as f32 + 0.5) / aw, (y as f32 + 0.5) / ah); let (dx, dy) = ((u - 0.5) * asp, w0 - 0.5); let rr = dx * dx + dy * dy; let k = lk.ca * rr * 4.;
        let mut c = if k > 0. { let g = |m: f32| src.at((0.5 + (u - 0.5) * m) * aw, (0.5 + (w0 - 0.5) * m) * ah); v(g(1. + k).x, p.y, g(1. - k).z) } else { *p };
        if lk.halo > 0. { let g = ha.at(u * ha.w as f32, w0 * ha.h as f32); c += v(1., 0.28, 0.05) * (g.lum().min(6.) * lk.halo) }
        c = c * (1. - lk.bloom) + bl.at(u * bl.w as f32, w0 * bl.h as f32) * lk.bloom;
        if lk.streak > 0. { let s = st.at(u * st.w as f32, w0 * st.h as f32); c += s * v(1., 0.86, 0.55) * lk.streak; } if sh.w > 1 { c += sh.at(u * sh.w as f32, w0 * sh.h as f32) }
        c = c * ((1. - lk.vig * smooth(0.12, 0.95, rr)) * (1. - lk.low * smooth(lk.lows.0, lk.lows.1, w0) * (1. - lk.lowr * smooth(0.30, 0.62, u))) * (1. - lk.high * smooth(lk.highs.0, lk.highs.1, w0))) * lk.tint; if lk.flash > 0. { let q = lk.flash; c = c * (1. + q * 5.) + v(1., 0.90, 0.72) * (0.95 * q * q * smooth(0.22, 0.85, q)) }
        // a print's colours: what is dark a little cold, what is light a little warm
        let l = (c.lum() + 1e-5).log2(); let m = c.maxc().max(1e-6); let ye = smooth(0.35, 0.85, 1. - c.z / m) * smooth(0.22, 0.42, c.y / c.x.max(1e-6)); // (yellow goes to amber in the dark, not to olive)
        c.y *= 1. - 0.20 * ye * (1. - smooth(-3.6, -0.2, l)); let c1 = mix3(v(0.89, 0.985, 1.14), v(1.02, 1.0, 0.965), smooth(-6.0, 0.3, l)); c = c * mix3(V3::ONE, c1, lk.split * (1. - 0.85 * ye)); let l = c.lum(); c = (V3::ONE * l + (c - V3::ONE * l) * lk.sat).max(V3::O); let m = c.maxc(); if m > 0. { let h = c * (film(m) / m); let p1 = v(film(c.x), film(c.y), film(c.z)); let w = smooth(1.6, 14., m); c = mix3(mix3(h, p1, 0.22), V3::ONE * film(m), w * 0.80); } c = c * lk.fade; *p = v(srgb(c.x), srgb(c.y), srgb(c.z)); });
    let mut out = if (w, h) == (a.w, a.h) { a } else { let mut b = Img::new(w, h); let (kx, ky) = (aw / w as f32, ah / h as f32);
        rows(&mut b, th, |y, r| { let cr = |t: f32| [((-0.5 * t + 1.) * t - 0.5) * t, (1.5 * t - 2.5) * t * t + 1., ((-1.5 * t + 2.) * t + 0.5) * t, (0.5 * t - 0.5) * t * t]; let sy = (y as f32 + 0.5) * ky - 0.5; let fy = sy.floor(); let wy = cr(sy - fy);
            for (x, p) in r.iter_mut().enumerate() { let sx = (x as f32 + 0.5) * kx - 0.5; let fx = sx.floor(); let wx = cr(sx - fx); let mut c = V3::O; for j in 0..4 { let mut q = V3::O; for i in 0..4 { q += a.px(fx as i32 - 1 + i as i32, fy as i32 - 1 + j as i32) * wx[i] } c += q * wy[j] } *p = c } }); b };
    if lk.grain > 0. { rows(&mut out, th, |y, r| for (x, p) in r.iter_mut().enumerate() { let s = (y * w + x) as u32 ^ hash(frame); let g = hf2(s, 1) + hf2(s, 2) - 1.; let l = p.lum(); *p = *p + V3::ONE * (g * lk.grain * (0.35 + 1.2 * (l * (1. - l)).max(0.))) }); }
    let k = h as f32 / 1080.; for l in labels { if l.a > 0.003 { if l.f == RECT { rect(&mut out, l, k) } else { label(&mut out, l, &fonts[l.f], k) } } }
    out.d.iter().flat_map(|c| { let q = |x: f32| (sat(x) * 255. + 0.5) as u8; [q(c.x), q(c.y), q(c.z)] }).collect()
}
/// a label that is a plate: x, y its corner, size wide and track high
pub const RECT: usize = 999;
fn rect(o: &mut Img, l: &Label, k: f32) { let (x0, y0, x1, y1) = (l.x * k, l.y * k, (l.x + l.size) * k, (l.y + l.track) * k); let cv = |a: f32, b: f32, i: i32| ((i as f32 + 1.).min(b) - (i as f32).max(a)).clamp(0., 1.);
    for y in y0.floor().max(0.) as i32..(y1.ceil() as i32).min(o.h as i32) { for x in x0.floor().max(0.) as i32..(x1.ceil() as i32).min(o.w as i32) { let c = cv(x0, x1, x) * cv(y0, y1, y) * l.a; let q = &mut o.d[y as usize * o.w + x as usize]; *q = mix3(*q, l.col, c) } } }
/// a print of a part of the program, on a plate twice as wide as it is high: how many times, and its name in one line or two
pub fn print(fonts: (&Font, &Font), n: usize, times: &str, name: (&str, &str)) -> crate::rt::Print {
    let mut o = Img::new(n * 2, n); let k = n as f32; let mut put = |s: &str, f: &Font, size: f32, y: f32, z: f32, col: V3| label(&mut o, &Label { f: 0, s: s.into(), x: k, y: y * k, size: size * z * k, track: 0., col, a: 1., al: 0 }, f, 1.);
    let two = !name.1.is_empty(); let z = (1.80 / width(fonts.0, times, 0.42, 0.)).min(1.); put(times, fonts.0, if two { 0.37 } else { 0.42 }, if two { 0.445 } else { 0.545 }, z, V3::X); let q = if two { 0.200 } else { 0.235 }; let z = (1.84 / width(fonts.1, name.0, q, 0.).max(width(fonts.1, name.1, q, 0.))).min(1.);
    if two { put(name.0, fonts.1, q, 0.700, z, V3::Y); put(name.1, fonts.1, q, 0.945, z, V3::Y) } else { put(name.0, fonts.1, q, 0.865, z, V3::Y) }
    crate::rt::Print::new(n, (0..n * n).map(|i| { let (x, y) = (i % n * 2, i / n); let (a, b) = (o.d[y * n * 2 + x], o.d[y * n * 2 + x + 1]); [(sat((a.x + b.x) * 0.5) * 255. + 0.5) as u8, (sat((a.y + b.y) * 0.5) * 255. + 0.5) as u8] }).collect())
}
/// the cap of a key: a word or two in the middle
pub fn keycap(f: &Font, n: usize, a: &str, b: &str) -> crate::rt::Print {
    let mut o = Img::new(n, n); let k = n as f32; let z = (0.76 / width(f, a, 0.15, 0.0).max(width(f, b, 0.15, 0.0))).min(1.) * 0.15; let mut put = |s: &str, y: f32| label(&mut o, &Label { f: 0, s: s.into(), x: k * 0.5, y: y * k, size: z * k, track: 0., col: V3::Y, a: 1., al: 0 }, f, 1.);
    if b.is_empty() { put(a, 0.5 + z * 0.5) } else { put(a, 0.5 - z * 0.28); put(b, 0.5 + z * 1.28) }
    crate::rt::Print::new(n, o.d.iter().map(|c| [(sat(c.x) * 255. + 0.5) as u8, (sat(c.y) * 255. + 0.5) as u8]).collect())
}
pub fn width(f: &Font, s: &str, size: f32, track: f32) -> f32 { f.layout(s, track * f.em).1 * size / f.cap }
fn label(o: &mut Img, l: &Label, f: &Font, k: f32) {
    let sc = l.size * k / f.cap; let (ls, wd) = f.layout(&l.s, l.track * f.em); let x0 = l.x * k - match l.al { -1 => 0., 0 => wd * sc * 0.5, _ => wd * sc }; let y0 = l.y * k;
    for (c, x) in ls { let con = f.lines(c, 2.); if con.is_empty() { continue }
        let p: Vec<Vec<[f32; 2]>> = con.iter().map(|c| c.iter().map(|q| [x0 + (x + q[0]) * sc, y0 - q[1] * sc]).collect()).collect();
        let (mut lx, mut ly, mut hx, mut hy) = (f32::MAX, f32::MAX, f32::MIN, f32::MIN); for q in p.iter().flatten() { lx = lx.min(q[0]); ly = ly.min(q[1]); hx = hx.max(q[0]); hy = hy.max(q[1]) }
        let (bx, by) = (lx.floor() - 1., ly.floor() - 1.); let (bw, bh) = ((hx - bx).ceil() as usize + 3, (hy - by).ceil() as usize + 2); let mut a = vec![0f32; bw * bh + 4];
        for c in &p { for i in 0..c.len() { let (s, e) = (c[i], c[(i + 1) % c.len()]); line(&mut a, bw, bh, [s[0] - bx, s[1] - by], [e[0] - bx, e[1] - by]) } }
        for y in 0..bh { let mut acc = 0.; for x in 0..bw { acc += a[y * bw + x]; let cov = acc.abs().min(1.) * l.a; if cov <= 0. { continue } let (px, py) = (x as i32 + bx as i32, y as i32 + by as i32); if px < 0 || py < 0 || px >= o.w as i32 || py >= o.h as i32 { continue } let q = &mut o.d[py as usize * o.w + px as usize]; *q = mix3(*q, l.col, cov) } }
    }
}
/// how much of each pixel lies right of a line, as differences along the row
fn line(a: &mut [f32], w: usize, h: usize, p0: [f32; 2], p1: [f32; 2]) {
    if p0[1] == p1[1] { return } let (dir, p0, p1) = if p0[1] < p1[1] { (1., p0, p1) } else { (-1., p1, p0) }; let dxdy = (p1[0] - p0[0]) / (p1[1] - p0[1]); let mut x = p0[0];
    for y in p0[1] as usize..h.min(p1[1].ceil() as usize) { let ls = y * w; let dy = ((y + 1) as f32).min(p1[1]) - (y as f32).max(p0[1]); let xn = x + dxdy * dy; let d = dy * dir; let (x0, x1) = if x < xn { (x, xn) } else { (xn, x) };
        let xf = x0.floor(); let xi = xf as usize; let xc = x1.ceil(); let x1i = xc as usize;
        if x1i <= xi + 1 { let m = 0.5 * (x + xn) - xf; a[ls + xi] += d - d * m; a[ls + xi + 1] += d * m }
        else { let s = 1. / (x1 - x0); let f0 = x0 - xf; let a0 = 0.5 * s * (1. - f0) * (1. - f0); let f1 = x1 - xc + 1.; let am = 0.5 * s * f1 * f1; a[ls + xi] += d * a0;
            if x1i == xi + 2 { a[ls + xi + 1] += d * (1. - a0 - am) } else { let a1 = s * (1.5 - f0); a[ls + xi + 1] += d * (a1 - a0); for k in xi + 2..x1i - 1 { a[ls + k] += d * s } let a2 = a1 + (x1i - xi - 3) as f32 * s; a[ls + x1i - 1] += d * (1. - a2 - am) }
            a[ls + x1i] += d * am }
        x = xn; }
}
