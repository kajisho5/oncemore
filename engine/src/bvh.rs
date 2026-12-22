use crate::math::*;
use std::arch::x86_64::*;
#[repr(C, align(32))]
#[derive(Clone, Copy)]
pub struct Nw { p: [[f32; W]; 6], c: [u32; W] }
/// how many children a node has
const W: usize = 8;
const LEAF: u32 = 1 << 31;
const NONE: u32 = u32::MAX;
#[derive(Clone, Copy)]
pub struct Bx { pub lo: V3, pub hi: V3 }
impl Bx {
    pub const E: Bx = Bx { lo: v(f32::MAX, f32::MAX, f32::MAX), hi: v(f32::MIN, f32::MIN, f32::MIN) };
    #[inline(always)] pub fn add(&mut self, p: V3) { self.lo = self.lo.min(p); self.hi = self.hi.max(p) }
    #[inline(always)] pub fn join(&mut self, b: &Bx) { self.lo = self.lo.min(b.lo); self.hi = self.hi.max(b.hi) }
    #[inline(always)] fn area(&self) -> f32 { let d = self.hi - self.lo; if d.x < 0. { 0. } else { d.x * d.y + d.y * d.z + d.z * d.x } }
}
struct N2 { b: Bx, l: u32, r: u32, s: u32, n: u32 }
pub struct Bvh { pub nodes: Vec<Nw>, pub prims: Vec<u32> }
pub fn build(bx: &[Bx], leaf: u32) -> Bvh {
    let mut prims: Vec<u32> = (0..bx.len() as u32).collect();
    if bx.is_empty() { return Bvh { nodes: vec![], prims } }
    let cen: Vec<V3> = bx.iter().map(|b| (b.lo + b.hi) * 0.5).collect();
    let mut ns: Vec<N2> = Vec::with_capacity(bx.len() * 2);
    fn rec(ns: &mut Vec<N2>, prims: &mut [u32], s: u32, bx: &[Bx], cen: &[V3], leaf: u32) -> u32 {
        let (mut b, mut cb) = (Bx::E, Bx::E);
        for &p in prims.iter() { b.join(&bx[p as usize]); cb.add(cen[p as usize]); }
        let me = ns.len() as u32; let n = prims.len();
        ns.push(N2 { b, l: 0, r: 0, s, n: n as u32 });
        if n <= 1 { return me }
        const B: usize = 16;
        let e = cb.hi - cb.lo; let mut best = (f32::MAX, 0usize, 0usize);
        for ax in 0..3 {
            let w = e.get(ax); if w < 1e-9 { continue }
            let (lo, k) = (cb.lo.get(ax), B as f32 * 0.9999 / w);
            let mut bb = [Bx::E; B]; let mut cn = [0u32; B];
            for &p in prims.iter() { let i = ((cen[p as usize].get(ax) - lo) * k) as usize; bb[i].join(&bx[p as usize]); cn[i] += 1; }
            let mut ra = [0f32; B]; let (mut r, mut c) = (Bx::E, 0);
            for i in (1..B).rev() { r.join(&bb[i]); c += cn[i]; ra[i] = r.area() * c as f32; }
            let (mut l, mut c) = (Bx::E, 0);
            for i in 0..B - 1 { l.join(&bb[i]); c += cn[i]; let q = l.area() * c as f32 + ra[i + 1]; if c > 0 && (c as usize) < n && q < best.0 { best = (q, ax, i) } }
        }
        let mid = if best.0 == f32::MAX { if n <= leaf as usize { return me } n / 2 } else {
            if n <= leaf as usize && best.0 + 0.7 * b.area() >= b.area() * n as f32 { return me }
            let (lo, k) = (cb.lo.get(best.1), B as f32 * 0.9999 / e.get(best.1));
            let mut i = 0; for j in 0..n { if ((cen[prims[j] as usize].get(best.1) - lo) * k) as usize <= best.2 { prims.swap(i, j); i += 1 } } i };
        let (a, c) = prims.split_at_mut(mid);
        let l = rec(ns, a, s, bx, cen, leaf); let r = rec(ns, c, s + mid as u32, bx, cen, leaf);
        ns[me as usize].l = l; ns[me as usize].r = r; ns[me as usize].n = 0; me
    }
    rec(&mut ns, &mut prims, 0, bx, &cen, leaf);
    let mut out = Vec::with_capacity(ns.len() / 2);
    fn wide(ns: &[N2], i: u32, out: &mut Vec<Nw>) -> u32 {
        let me = out.len(); out.push(Nw { p: [[f32::MAX; W], [f32::MIN; W], [f32::MAX; W], [f32::MIN; W], [f32::MAX; W], [f32::MIN; W]], c: [NONE; W] });
        let mut k: Vec<u32> = if ns[i as usize].n > 0 { vec![i] } else { vec![ns[i as usize].l, ns[i as usize].r] };
        while k.len() < W {
            let mut b = (0., usize::MAX);
            for (j, &x) in k.iter().enumerate() { let a = ns[x as usize].b.area(); if ns[x as usize].n == 0 && a >= b.0 { b = (a, j) } }
            if b.1 == usize::MAX { break }
            let x = k.swap_remove(b.1); k.push(ns[x as usize].l); k.push(ns[x as usize].r);
        }
        for (j, &x) in k.iter().enumerate() {
            let n = &ns[x as usize];
            let c = if n.n > 0 { LEAF | (n.n - 1) << 27 | n.s } else { wide(ns, x, out) };
            let o = &mut out[me];
            for (q, x) in [n.b.lo.x, n.b.hi.x, n.b.lo.y, n.b.hi.y, n.b.lo.z, n.b.hi.z].iter().enumerate() { o.p[q][j] = *x } o.c[j] = c;
        }
        me as u32
    }
    wide(&ns, 0, &mut out);
    Bvh { nodes: out, prims }
}
impl Bvh {
    /// numbers the leaves: from now on each stands for one thing; gives what was in them
    pub fn blocks(&mut self) -> Vec<Vec<u32>> { let mut o: Vec<Vec<u32>> = vec![]; for n in &mut self.nodes { for c in &mut n.c { if *c != NONE && *c & LEAF != 0 { let (s, k) = ((*c & 0x7ff_ffff) as usize, ((*c >> 27) & 15) as usize + 1); o.push(self.prims[s..s + k].to_vec()); *c = LEAF | (o.len() - 1) as u32 } } } self.prims = (0..o.len() as u32).collect(); o }
    /// calls f with each thing the ray may meet before `t`, near ones first; f shortens t, or returns true to stop
    #[inline(always)]
    pub fn walk<F: FnMut(u32, &mut f32) -> bool>(&self, o: V3, d: V3, t: &mut f32, mut f: F) -> bool {
        if self.nodes.is_empty() { return false }
        let fix = |x: f32| if x.abs() < 1e-9 { if x < 0. { -1e9 } else { 1e9 } } else { 1. / x };
        unsafe {
            let (ox, oy, oz) = (_mm256_set1_ps(o.x), _mm256_set1_ps(o.y), _mm256_set1_ps(o.z));
            let (ix, iy, iz) = (_mm256_set1_ps(fix(d.x)), _mm256_set1_ps(fix(d.y)), _mm256_set1_ps(fix(d.z)));
            // (which side of a box the ray meets first)
            let (sx, sy, sz) = ((fix(d.x) < 0.) as usize, (fix(d.y) < 0.) as usize, (fix(d.z) < 0.) as usize);
            let mut st: [(u32, f32); 160] = std::mem::MaybeUninit::uninit().assume_init(); let mut sp = 0usize; let mut cur = 0u32;
            loop {
                if cur & LEAF != 0 {
                    let (s, n) = ((cur & 0x7ff_ffff) as usize, ((cur >> 27) & 15) as usize + 1);
                    for k in s..s + n { if f(*self.prims.get_unchecked(k), t) { return true } }
                } else {
                    let n = self.nodes.get_unchecked(cur as usize);
                    let l = |a: usize, o, i| _mm256_mul_ps(_mm256_sub_ps(_mm256_load_ps(n.p.get_unchecked(a).as_ptr()), o), i);
                    let tn = _mm256_max_ps(_mm256_max_ps(l(sx, ox, ix), l(2 + sy, oy, iy)), _mm256_max_ps(l(4 + sz, oz, iz), _mm256_setzero_ps()));
                    let tf = _mm256_min_ps(_mm256_min_ps(l(1 - sx, ox, ix), l(3 - sy, oy, iy)), l(5 - sz, oz, iz)); let tf = _mm256_min_ps(_mm256_mul_ps(tf, _mm256_set1_ps(1.000001)), _mm256_set1_ps(*t));
                    let mut m = _mm256_movemask_ps(_mm256_cmp_ps::<_CMP_LE_OQ>(tn, tf)) as u32;
                    if m != 0 {
                        let mut ts = [0f32; W]; _mm256_storeu_ps(ts.as_mut_ptr(), tn);
                        let base = sp;
                        while m != 0 {
                            let j = m.trailing_zeros() as usize; m &= m - 1;
                            let c = n.c[j]; if c == NONE { continue }
                            // (kept sorted, the nearest on top)
                            let mut k = sp; while k > base && st[k - 1].1 < ts[j] { st[k] = st[k - 1]; k -= 1; }
                            st[k] = (c, ts[j]); sp += 1;
                        }
                    }
                }
                loop { if sp == 0 { return false } sp -= 1; if st[sp].1 <= *t { cur = st[sp].0; break } }
            }
        }
    }
}
