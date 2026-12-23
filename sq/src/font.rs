//! Letters as outlines, and outlines as solids with soft edges.
use crate::math::*;
use std::collections::HashMap;
pub type P2 = [f32; 2];
#[derive(Clone, Copy)]
pub enum Seg {
    L(P2),
    Q(P2, P2),
}
#[derive(Clone, Default)]
pub struct Glyph {
    pub adv: f32,
    pub con: Vec<(P2, Vec<Seg>)>,
}
pub struct Font {
    pub em: f32,
    pub cap: f32,
    pub xh: f32,
    pub g: HashMap<u32, Glyph>,
    pub k: HashMap<(u32, u32), f32>,
}
#[derive(Clone, Copy)]
pub struct V {
    pub p: V3,
    pub n: V3,
}
#[derive(Default)]
pub struct Tris {
    pub v: Vec<V3>,
    pub n: Vec<V3>,
    pub i: Vec<[u32; 3]>,
}

fn area(c: &[P2]) -> f32 {
    let n = c.len();
    (0..n)
        .map(|i| {
            let (a, b) = (c[i], c[(i + 1) % n]);
            a[0] * b[1] - b[0] * a[1]
        })
        .sum::<f32>()
        * 0.5
}
pub fn inside(c: &[P2], p: P2) -> bool {
    let n = c.len();
    let mut r = false;
    for i in 0..n {
        let (a, b) = (c[i], c[(i + 1) % n]);
        if (a[1] > p[1]) != (b[1] > p[1]) && p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0] {
            r = !r
        }
    }
    r
}
impl Font {
    pub fn load(path: &str) -> Font {
        let s = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{path}: {e}"));
        let mut f = Font { em: 1000., cap: 700., xh: 500., g: HashMap::new(), k: HashMap::new() };
        let mut it = s.lines();
        while let Some(l) = it.next() {
            let w: Vec<&str> = l.split_whitespace().collect();
            match w.first() {
                Some(&"em") => {
                    f.em = w[1].parse().unwrap();
                    f.cap = w[2].parse().unwrap();
                    f.xh = w[3].parse().unwrap();
                }
                Some(&"k") => {
                    f.k.insert((w[1].parse().unwrap(), w[2].parse().unwrap()), w[3].parse().unwrap());
                }
                Some(&"g") => {
                    let mut g = Glyph { adv: w[2].parse().unwrap(), con: vec![] };
                    for _ in 0..w[3].parse::<usize>().unwrap() {
                        let c: Vec<&str> = it.next().unwrap().split_whitespace().collect();
                        let n = |i: usize| c[i].parse::<f32>().unwrap();
                        let (mut i, mut st, mut seg) = (0, [0., 0.], vec![]);
                        while i < c.len() {
                            match c[i] {
                                "M" => {
                                    st = [n(i + 1), n(i + 2)];
                                    i += 3
                                }
                                "L" => {
                                    seg.push(Seg::L([n(i + 1), n(i + 2)]));
                                    i += 3
                                }
                                "Q" => {
                                    seg.push(Seg::Q([n(i + 1), n(i + 2)], [n(i + 3), n(i + 4)]));
                                    i += 5
                                }
                                _ => i += 1,
                            }
                        }
                        g.con.push((st, seg));
                    }
                    f.g.insert(w[1].parse().unwrap(), g);
                }
                _ => {}
            }
        }
        f
    }
    /// each letter's left edge (in font units) and the whole width; `track`: added between letters
    pub fn layout(&self, s: &str, track: f32) -> (Vec<(u32, f32)>, f32) {
        let (mut x, mut out, mut last) = (0., vec![], 0);
        for ch in s.chars() {
            let c = ch as u32;
            if last != 0 {
                x += self.k.get(&(last, c)).copied().unwrap_or(0.) + track
            }
            out.push((c, x));
            x += self.g.get(&c).map(|g| g.adv).unwrap_or(self.em * 0.3);
            last = c;
        }
        (out, x)
    }
    /// the outline of a letter as closed lines: outer ones counter-clockwise, holes clockwise
    pub fn lines(&self, c: u32, fine: f32) -> Vec<Vec<P2>> {
        let Some(g) = self.g.get(&c) else { return vec![] };
        let mut out: Vec<Vec<P2>> = g
            .con
            .iter()
            .map(|(st, segs)| {
                let mut p = vec![*st];
                let mut a = *st;
                for s in segs {
                    match *s {
                        Seg::L(b) => {
                            p.push(b);
                            a = b
                        }
                        Seg::Q(q, b) => {
                            let dd = ((a[0] - 2. * q[0] + b[0]).powi(2) + (a[1] - 2. * q[1] + b[1]).powi(2)).sqrt();
                            let n = ((dd / self.em * 60. * fine).sqrt().ceil() as usize).clamp(1, 16);
                            for k in 1..=n {
                                let t = k as f32 / n as f32;
                                let u = 1. - t;
                                p.push([u * u * a[0] + 2. * u * t * q[0] + t * t * b[0], u * u * a[1] + 2. * u * t * q[1] + t * t * b[1]])
                            }
                            a = b
                        }
                    }
                }
                let mut o: Vec<P2> = vec![];
                for x in p {
                    if o.last().is_none_or(|l| (l[0] - x[0]).hypot(l[1] - x[1]) > self.em * 3e-3) {
                        o.push(x)
                    }
                }
                while o.len() > 1 && (o[0][0] - o[o.len() - 1][0]).hypot(o[0][1] - o[o.len() - 1][1]) <= self.em * 3e-3 {
                    o.pop();
                }
                o
            })
            .filter(|c| c.len() > 2)
            .collect();
        let deep: Vec<usize> = (0..out.len()).map(|i| (0..out.len()).filter(|&j| j != i && inside(&out[j], out[i][0])).count()).collect();
        for i in 0..out.len() {
            if (area(&out[i]) > 0.) != deep[i].is_multiple_of(2) {
                out[i].reverse()
            }
        }
        out
    }
    /// one letter as a solid: capitals `size` high, `depth` thick, edges rounded by `bev`; its origin at the baseline
    pub fn solid(&self, c: u32, size: f32, depth: f32, bev: f32, out: &mut Tris, dx: f32) {
        let k = size / self.cap;
        let con: Vec<Vec<P2>> = self.lines(c, 5.).iter().map(|c| c.iter().map(|p| [p[0] * k, p[1] * k]).collect()).collect();
        if !con.is_empty() {
            extrude(&con, depth, bev, out, dx)
        }
    }
    /// words as one solid with soft edges
    pub fn soft(&self, s: &str, size: f32, depth: f32, bev: f32, bz: f32, track: f32, out: &mut Tris) -> f32 {
        let k = size / self.cap;
        let (l, w) = self.layout(s, track * self.em);
        for (c, x) in l {
            let con: Vec<Vec<P2>> = self.lines(c, 3.).iter().map(|c| c.iter().map(|p| [p[0] * k, p[1] * k]).collect()).collect();
            if !con.is_empty() {
                extrude2(&con, depth, bev, bz, 6, out, (x - w * 0.5) * k)
            }
        }
        w * k
    }
    /// words as one solid, their middle at x = 0; returns the width
    pub fn words(&self, s: &str, size: f32, depth: f32, bev: f32, track: f32, out: &mut Tris) -> f32 {
        let k = size / self.cap;
        let (l, w) = self.layout(s, track * self.em);
        for (c, x) in l {
            self.solid(c, size, depth, bev, out, (x - w * 0.5) * k)
        }
        w * k
    }
}
/// outlines (outer ones counter-clockwise, holes clockwise) made `depth` thick along z, the edges round
pub fn extrude(con: &[Vec<P2>], depth: f32, bev: f32, out: &mut Tris, dx: f32) {
    extrude2(con, depth, bev, bev, 3, out, dx)
}
/// How far a point of an outline can go into the face, along `m` and at most `most`, before another part of the outlines is nearer to it
/// than its own two lines (`own`): where a stroke is thin or bends sharply its round edge gets narrower, instead of folding over.
fn room(lines: &[(P2, P2)], own: [usize; 2], p: P2, m: P2, most: f32) -> f32 {
    const SPARE: f32 = 0.95;
    let far = |q: P2, (a, b): (P2, P2)| {
        let (d, e) = ([b[0] - a[0], b[1] - a[1]], [q[0] - a[0], q[1] - a[1]]);
        let t = sat((d[0] * e[0] + d[1] * e[1]) / (d[0] * d[0] + d[1] * d[1]).max(1e-12));
        (e[0] - d[0] * t).hypot(e[1] - d[1] * t)
    };
    let fits = |s: f32| {
        let q = [p[0] - m[0] * s, p[1] - m[1] * s];
        let near = far(q, lines[own[0]]).min(far(q, lines[own[1]])) * 0.985;
        lines.iter().enumerate().all(|(i, l)| own.contains(&i) || far(q, *l) >= near)
    };
    if fits(most / SPARE) {
        return most;
    }
    let (mut yes, mut no) = (0., most / SPARE);
    for _ in 0..12 {
        let s = (yes + no) * 0.5;
        if fits(s) {
            yes = s
        } else {
            no = s
        }
    }
    yes * SPARE
}
/// How much of the front of a solid lies on top of itself, in parts of the whole: triangles that are turned over reach out of the face.
fn folded(t: &Tris) -> f32 {
    let (mut all, mut sum) = (0f32, 0f32);
    for i in &t.i {
        let [a, b, c] = i.map(|k| k as usize);
        if [a, b, c].iter().all(|k| t.n[*k] == V3::Z) {
            let n = (t.v[b] - t.v[a]).cross(t.v[c] - t.v[a]).z * 0.5;
            all += n.abs();
            sum += n
        }
    }
    (all - sum) / all.max(1e-9)
}
/// the same with an edge that goes `bev` into the face and `bz` down the side, in k steps
pub fn extrude2(con: &[Vec<P2>], depth: f32, bev: f32, bz: f32, k: usize, out: &mut Tris, dx: f32) {
    // (an outline that folds over all the same gets a narrower edge)
    let mut bev = bev;
    let t = loop {
        let mut t = Tris::default();
        solid(con, depth, bev, bz, k, &mut t, dx);
        if folded(&t) < 1e-3 || bev < 1e-3 {
            break t;
        }
        bev *= 0.8
    };
    let b = out.v.len() as u32;
    out.v.extend(t.v);
    out.n.extend(t.n);
    out.i.extend(t.i.iter().map(|i| i.map(|k| k + b)));
}
fn solid(con: &[Vec<P2>], depth: f32, bev: f32, bz: f32, kk: usize, out: &mut Tris, dx: f32) {
    // normals: of each edge, and where two edges meet round
    let kq = bz / bev.max(1e-6);
    let half = depth * 0.5;
    let edges: Vec<(P2, P2)> = con.iter().flat_map(|c| (0..c.len()).map(|i| (c[i], c[(i + 1) % c.len()]))).collect();
    let (mut inset, mut first): (Vec<Vec<P2>>, usize) = (vec![], 0);
    for c in con {
        let n = c.len();
        let en: Vec<P2> = (0..n)
            .map(|i| {
                let (a, b) = (c[i], c[(i + 1) % n]);
                let (x, y) = (b[1] - a[1], a[0] - b[0]);
                let l = x.hypot(y).max(1e-9);
                [x / l, y / l]
            })
            .collect();
        let mit: Vec<P2> = (0..n)
            .map(|i| {
                let (a, b) = (en[(i + n - 1) % n], en[i]);
                let d = (1. + a[0] * b[0] + a[1] * b[1]).max(0.35);
                [(a[0] + b[0]) / d, (a[1] + b[1]) / d]
            })
            .collect();
        // (in parts of `bev`; next to a narrow place the edge gets narrower little by little)
        let mut wide: Vec<f32> = (0..n).map(|i| room(&edges, [first + (i + n - 1) % n, first + i], c[i], mit[i], bev) / bev.max(1e-6)).collect();
        first += n;
        for i in (0..2 * n).chain((0..2 * n).rev()) {
            let (i, k) = (i % n, (i + 1) % n);
            let far = (c[i][0] - c[k][0]).hypot(c[i][1] - c[k][1]) * 0.6 / bev.max(1e-6);
            wide[k] = wide[k].min(wide[i] + far);
            wide[i] = wide[i].min(wide[k] + far)
        }
        let vn = |i: usize, e: usize| -> P2 {
            let (a, b) = (en[(i + n - 1) % n], en[i]);
            if a[0] * b[0] + a[1] * b[1] > 0.80 {
                let (x, y) = (a[0] + b[0], a[1] + b[1]);
                let l = x.hypot(y);
                [x / l, y / l]
            } else {
                en[e]
            }
        };
        // rings from the back cap over the wall to the front cap
        let mut ring: Vec<(f32, f32, f32, f32)> = vec![]; // (inset, z, normal out, normal z)
        for j in 0..=kk {
            let a = (kk - j) as f32 / kk as f32 * std::f32::consts::FRAC_PI_2;
            ring.push((bev * (1. - a.cos()), -half + bz - bz * a.sin(), a.cos() * kq, -a.sin()))
        }
        for j in 0..=kk {
            let a = j as f32 / kk as f32 * std::f32::consts::FRAC_PI_2;
            ring.push((bev * (1. - a.cos()), half - bz + bz * a.sin(), a.cos() * kq, a.sin()))
        }
        for i in 0..n {
            let i2 = (i + 1) % n;
            let (n0, n1) = (vn(i, i), vn(i2, i));
            let b0 = out.v.len() as u32;
            for r in &ring {
                for (q, nn) in [(i, n0), (i2, n1)] {
                    let g = r.0 * wide[q];
                    out.v.push(v(c[q][0] - mit[q][0] * g + dx, c[q][1] - mit[q][1] * g, r.1));
                    out.n.push(v(nn[0] * r.2, nn[1] * r.2, r.3).norm());
                }
            }
            for j in 0..ring.len() as u32 - 1 {
                let b = b0 + j * 2;
                out.i.push([b, b + 1, b + 3]);
                out.i.push([b, b + 3, b + 2]);
            }
        }
        inset.push(
            (0..n)
                .map(|i| {
                    let g = bev * wide[i];
                    [c[i][0] - mit[i][0] * g, c[i][1] - mit[i][1] * g]
                })
                .collect(),
        );
    }
    // the caps: each outer line with the holes that lie in it
    let hole: Vec<bool> = con.iter().map(|c| area(c) < 0.).collect();
    for i in 0..con.len() {
        if hole[i] {
            continue;
        }
        let hs: Vec<usize> = (0..con.len()).filter(|&j| hole[j] && inside(&con[i], con[j][0])).collect();
        // (a hole of an island in a hole belongs to the island)
        let hs: Vec<usize> = hs.into_iter().filter(|&j| !(0..con.len()).any(|m| m != i && !hole[m] && inside(&con[i], con[m][0]) && inside(&con[m], con[j][0]))).collect();
        // (cut where the face really is, inside its round edge: cut along the outline, corners would reach over holes)
        let mut pos: Vec<P2> = inset[i].clone();
        let mut poly: Vec<usize> = (0..pos.len()).collect();
        let mut hs: Vec<(f32, usize)> = hs.into_iter().map(|j| (con[j].iter().fold(f32::MIN, |a, p| a.max(p[0])), j)).collect();
        hs.sort_by(|a, b| b.0.total_cmp(&a.0));
        for (_, j) in hs {
            let base = pos.len();
            pos.extend(&inset[j]);
            bridge(&pos, &mut poly, base, con[j].len())
        }
        let tr = ears(&pos, poly);
        for (z, nz) in [(half, 1f32), (-half, -1.)] {
            let b = out.v.len() as u32;
            for p in &pos {
                out.v.push(v(p[0] + dx, p[1], z));
                out.n.push(v(0., 0., nz))
            }
            for t in &tr {
                out.i.push(if nz > 0. { [b + t[0] as u32, b + t[1] as u32, b + t[2] as u32] } else { [b + t[0] as u32, b + t[2] as u32, b + t[1] as u32] })
            }
        }
    }
}
/// round shapes: points of an arc
pub fn arc(o: &mut Vec<P2>, x: f32, y: f32, r: f32, a0: f32, a1: f32, n: usize) {
    for i in 0..=n {
        let a = a0 + (a1 - a0) * i as f32 / n as f32;
        o.push([x + r * a.cos(), y + r * a.sin()])
    }
}
pub fn circle(r: f32, n: usize) -> Vec<P2> {
    (0..n)
        .map(|i| {
            let a = i as f32 / n as f32 * std::f32::consts::TAU;
            [r * a.cos(), r * a.sin()]
        })
        .collect()
}
pub fn hole(mut c: Vec<P2>) -> Vec<P2> {
    c.reverse();
    c
}
/// a plate w x h, its corners round by r
pub fn plate(w: f32, h: f32, r: f32) -> Vec<P2> {
    use std::f32::consts::{FRAC_PI_2 as Q, PI};
    let (x, y) = (w * 0.5 - r, h * 0.5 - r);
    let mut o = vec![];
    arc(&mut o, x, y, r, 0., Q, 8);
    arc(&mut o, -x, y, r, Q, PI, 8);
    arc(&mut o, -x, -y, r, PI, PI + Q, 8);
    arc(&mut o, x, -y, r, PI + Q, 2. * PI, 8);
    let mut d: Vec<P2> = vec![];
    for p in o {
        if d.last().is_none_or(|l| (l[0] - p[0]).hypot(l[1] - p[1]) > 1e-4) {
            d.push(p)
        }
    }
    while d.len() > 2 && (d[0][0] - d[d.len() - 1][0]).hypot(d[0][1] - d[d.len() - 1][1]) <= 1e-4 {
        d.pop();
    }
    d
}
fn cross(o: P2, a: P2, b: P2) -> f32 {
    (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
}
fn intri(a: P2, b: P2, c: P2, p: P2) -> bool {
    cross(a, b, p) >= 0. && cross(b, c, p) >= 0. && cross(c, a, p) >= 0.
}
/// cut a hole into the line round it
fn bridge(pts: &[P2], poly: &mut Vec<usize>, base: usize, n: usize) {
    let m = (0..n).max_by(|&a, &b| pts[base + a][0].total_cmp(&pts[base + b][0])).unwrap();
    let mp = pts[base + m];
    let (mut best, mut at) = (f32::MAX, usize::MAX);
    let mut ip = mp;
    let l = poly.len();
    for i in 0..l {
        let (a, b) = (pts[poly[i]], pts[poly[(i + 1) % l]]);
        if (a[1] <= mp[1] && b[1] >= mp[1]) || (a[1] >= mp[1] && b[1] <= mp[1]) {
            let x = if (b[1] - a[1]).abs() < 1e-12 { a[0].min(b[0]) } else { a[0] + (mp[1] - a[1]) / (b[1] - a[1]) * (b[0] - a[0]) };
            if x >= mp[0] - 1e-6 && x < best && b[1] > a[1] - 1e-12 {
                best = x;
                ip = [x, mp[1]];
                at = if a[0] > b[0] { i } else { (i + 1) % l }
            }
        }
    }
    if at == usize::MAX {
        at = (0..l)
            .min_by(|&a, &b| {
                let d = |i: usize| (pts[poly[i]][0] - mp[0]).hypot(pts[poly[i]][1] - mp[1]);
                d(a).total_cmp(&d(b))
            })
            .unwrap();
    } else {
        let p = pts[poly[at]];
        let (mut ba, mut bi) = (f32::MAX, at);
        for i in 0..l {
            let q = pts[poly[i]];
            if q == p || q[0] < mp[0] {
                continue;
            }
            let t = if p[1] < mp[1] { intri(mp, p, ip, q) } else { intri(mp, ip, p, q) };
            if t {
                let a = ((q[1] - mp[1]).abs()) / (q[0] - mp[0]).max(1e-9);
                if a < ba {
                    ba = a;
                    bi = i
                }
            }
        }
        at = bi;
    }
    let mut ins: Vec<usize> = (0..=n).map(|k| base + (m + k) % n).collect();
    ins.push(poly[at]);
    let tail = poly.split_off(at + 1);
    poly.extend(ins);
    poly.extend(tail);
}
fn ears(pts: &[P2], mut p: Vec<usize>) -> Vec<[usize; 3]> {
    let mut out = vec![];
    let mut guard = 0;
    while p.len() > 3 {
        let n = p.len();
        let mut cut = usize::MAX;
        let mut bestq = -1f32;
        for i in 0..n {
            let (a, b, c) = (pts[p[(i + n - 1) % n]], pts[p[i]], pts[p[(i + 1) % n]]);
            let ar = cross(a, b, c);
            if ar <= 1e-12 {
                continue;
            }
            if (0..n).any(|j| {
                let q = pts[p[j]];
                q != a && q != b && q != c && intri(a, b, c, q)
            }) {
                continue;
            }
            let q = ar / ((a[0] - c[0]).powi(2) + (a[1] - c[1]).powi(2) + 1e-9);
            if q > bestq {
                bestq = q;
                cut = i;
                if n > 160 {
                    break;
                }
            }
        }
        if cut == usize::MAX {
            // nothing is an ear any more: the flattest corner goes
            cut = (0..n)
                .min_by(|&i, &j| {
                    let f = |i: usize| cross(pts[p[(i + n - 1) % n]], pts[p[i]], pts[p[(i + 1) % n]]).abs();
                    f(i).total_cmp(&f(j))
                })
                .unwrap();
            guard += 1;
            if guard > 400 {
                break;
            }
        } else {
            out.push([p[(cut + n - 1) % n], p[cut], p[(cut + 1) % n]])
        }
        p.remove(cut);
    }
    if p.len() == 3 {
        out.push([p[0], p[1], p[2]])
    }
    out
}
/// A line of points [how far from the axis, how high], from the bottom to the top, turned round the y axis in `n` steps.
/// Where it bends by less than 40 degrees the surface is round, elsewhere it has an edge.
pub fn lathe(line: &[P2], n: usize, out: &mut Tris) {
    let unit = |x: f32, y: f32| {
        let l = x.hypot(y).max(1e-9);
        [x / l, y / l]
    };
    // (first the line itself: a smooth way through its points, but for the edges)
    let bends = |i: usize| {
        i > 0 && i + 1 < line.len() && {
            let (a, b) = (unit(line[i][0] - line[i - 1][0], line[i][1] - line[i - 1][1]), unit(line[i + 1][0] - line[i][0], line[i + 1][1] - line[i][1]));
            a[0] * b[0] + a[1] * b[1] > 0.77
        }
    };
    let mut way = vec![line[0]];
    for (i, w) in line.windows(2).enumerate() {
        let long = (w[1][0] - w[0][0]).hypot(w[1][1] - w[0][1]);
        let along = |j: usize| if bends(j) { unit(line[j + 1][0] - line[j - 1][0], line[j + 1][1] - line[j - 1][1]) } else { unit(w[1][0] - w[0][0], w[1][1] - w[0][1]) };
        let (a, b) = (along(i), along(i + 1));
        for k in 1..=8 {
            let t = k as f32 / 8.;
            let (t2, t3) = (t * t, t * t * t);
            let at = |c: usize| w[0][c] * (2. * t3 - 3. * t2 + 1.) + a[c] * long * (t3 - 2. * t2 + t) + w[1][c] * (3. * t2 - 2. * t3) + b[c] * long * (t3 - t2);
            way.push([at(0).max(0.), at(1)]);
        }
    }
    let line = way;
    let faces: Vec<P2> = line.windows(2).map(|w| unit(w[1][1] - w[0][1], w[0][0] - w[1][0])).collect();
    // (which way the surface looks at point i, as part of piece j)
    let looks = |i: usize, j: usize| {
        let (a, b) = (faces[i.saturating_sub(1)], faces[i.min(faces.len() - 1)]);
        if a[0] * b[0] + a[1] * b[1] > 0.77 {
            unit(a[0] + b[0], a[1] + b[1])
        } else {
            faces[j]
        }
    };
    for j in 0..faces.len() {
        let base = out.v.len() as u32;
        for s in 0..=n {
            let (sin, cos) = (s as f32 / n as f32 * std::f32::consts::TAU).sin_cos();
            for i in [j, j + 1] {
                let m = looks(i, j);
                out.v.push(v(line[i][0] * cos, line[i][1], line[i][0] * sin));
                out.n.push(v(m[0] * cos, m[1], m[0] * sin));
            }
        }
        for s in 0..n as u32 {
            let b = base + s * 2;
            out.i.push([b, b + 1, b + 3]);
            out.i.push([b, b + 3, b + 2]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn a_ring_keeps_its_hole() {
        let mut t = Tris::default();
        extrude(&[circle(0.5, 72), hole(circle(0.32, 60))], 0.24, 0.05, &mut t, 0.);
        assert!(!t.i.is_empty() && folded(&t) < 1e-4, "{}", folded(&t));
    }
    #[test]
    fn every_letter_has_a_clean_front() {
        let mut bad = vec![];
        for name in ["narrow", "heavy", "wide", "bold", "medium", "tall", "mono", "mono-bold"] {
            let f = Font::load(&format!("{}/../assets/fonts/{name}.txt", env!("CARGO_MANIFEST_DIR")));
            for c in f.g.iter().filter(|g| !g.1.con.is_empty()).map(|g| *g.0) {
                let mut t = Tris::default();
                f.solid(c, 1., 0.3, 0.045, &mut t, 0.);
                if folded(&t) > 2e-3 {
                    bad.push(format!("{name} {:?} {:.4}", char::from_u32(c).unwrap(), folded(&t)))
                }
                if name == "heavy" {
                    let mut t = Tris::default();
                    f.soft(&char::from_u32(c).unwrap().to_string(), 1., 0.4, 0.097, 0.055, 0., &mut t);
                    if folded(&t) > 2e-3 {
                        bad.push(format!("soft {:?} {:.4}", char::from_u32(c).unwrap(), folded(&t)))
                    }
                }
            }
        }
        assert!(bad.is_empty(), "{} letters: {}", bad.len(), bad.join(", "));
    }
}
