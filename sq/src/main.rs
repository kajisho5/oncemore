mod bvh; mod font; mod math; mod paint; mod post; mod rt; mod shots;
use std::io::Write;
fn main() {
    let a: Vec<String> = std::env::args().collect(); let g = |k: &str, d: &str| a.iter().position(|x| x == k).and_then(|i| a.get(i + 1)).cloned().unwrap_or(d.into());
    let root = g("--root", ".."); let (w, h): (usize, usize) = (g("-w", "1280").parse().unwrap(), g("-h", "720").parse().unwrap()); let (ow, oh): (usize, usize) = (g("--ow", "1920").parse().unwrap(), g("--oh", "1080").parse().unwrap());
    if a.iter().any(|x| x == "paint") { std::fs::create_dir_all(format!("{root}/data/pics")).unwrap(); for (i, n) in paint::NAMES.iter().enumerate() { let d = paint::paint(i, w, h); let mut f = std::fs::File::create(format!("{root}/data/pics/{n}.ppm")).unwrap(); write!(f, "P6\n{w} {h}\n255\n").unwrap(); f.write_all(&d).unwrap() } return }
    let spp: u32 = g("--spp", "24").parse().unwrap(); let th: usize = g("-t", "4").parse().unwrap(); let nd = g("--nodn", "0") == "1"; let rough: f32 = g("--rough", "0.03").parse().unwrap();
    let t0 = std::time::Instant::now(); let k = shots::Kit::new(&root); eprintln!("kit {:.2}s", t0.elapsed().as_secs_f32());
    let dn = if nd { None } else { Some(post::Oidn::new(&format!("{root}/oidn/x/oidn/lib.linux.x64"), th as i32)) };
    let fps: f32 = g("--fps", "60").parse().unwrap(); let shut: f32 = g("--shutter", "0.55").parse().unwrap();
    let one = |f: f32| { let t1 = std::time::Instant::now(); let (sh, t0) = shots::shot(f / fps); let s0 = k.draw(sh, f / fps - t0); let s1 = k.draw(sh, (f + shut) / fps - t0); assert_eq!(s0.objs.len(), s1.objs.len(), "{sh:?}"); let wd = rt::World::new(&s0, &s1, &k.mesh, &k.prints, &k.pics, h); let b = t1.elapsed().as_secs_f32(); let fr = (f * 7.) as u32 + 11;
        let (mut o, used) = wd.render(w, h, spp, rough, fr, th); let r = t1.elapsed().as_secs_f32(); if let Some(d) = &dn { d.run(&mut o) } let n = t1.elapsed().as_secs_f32();
        let p = post::finish(&o, &s0.look, &s0.labels, &k.font, ow, oh, fr, th); eprintln!("f {f} {sh:?}: {} objs, scene {b:.2}s render {:.2}s ({used:.1} spp) denoise {:.2}s post {:.2}s", s0.objs.len(), r - b, n - r, t1.elapsed().as_secs_f32() - n); p };
    if let Some(i) = a.iter().position(|x| x == "still") { let out = g("-o", "/tmp"); for f in a[i + 1].split(',') { let p = one(f.parse().unwrap()); let path = format!("{out}/f{:05}.ppm", f.parse::<f32>().unwrap() as i32); let mut fl = std::fs::File::create(&path).unwrap(); write!(fl, "P6\n{ow} {oh}\n255\n").unwrap(); fl.write_all(&p).unwrap(); } }
    if a.iter().any(|x| x == "len") { println!("{}", (shots::LEN * fps).round() as i32) }
    if let Some(i) = a.iter().position(|x| x == "range") { let (s, e): (i32, i32) = (a[i + 1].parse().unwrap(), a[i + 2].parse().unwrap()); let out = std::io::stdout(); let mut out = out.lock(); for f in s..e { out.write_all(&one(f as f32)).unwrap() } }
}
