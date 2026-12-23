//! oncemore.printables (DECISIONS §409): the case insert (jacket) and the
//! disc label as PDF files. The pictures are made by ffmpeg's drawtext and
//! the font by menu.find_font; both are the caller's (PrintHost), so here
//! are the layout, the drawtext filters, the PDF writer and make().

use crate::errors::{oncemore, raise, Result};
use crate::fontfaces::Font;
use crate::json::Json;
use crate::model::Project;
use crate::pypath::{basename, join, splitext};
use crate::{build, py, pyos, unicode};

pub const DPI: f64 = 300.0;
pub const MM: f64 = 72.0 / 25.4;
pub const DISC: f64 = 120.0;
pub const HOLE: f64 = 15.0;
pub const HUB: f64 = 22.0;
pub const TEXT: &str = "#111111";

#[derive(Clone, Copy)]
pub struct Case {
    pub height: f64,
    pub panel: f64,
    pub spine: f64,
}

pub fn case_of(name: &str) -> Option<Case> {
    match name {
        "dvd" => Some(Case { height: 183.0, panel: 129.5, spine: 14.0 }),
        "bluray" => Some(Case { height: 148.0, panel: 128.5, spine: 12.0 }),
        _ => None,
    }
}

pub fn paper_of(name: &str) -> Option<(f64, f64)> {
    match name {
        "a4" => Some((210.0, 297.0)),
        "letter" => Some((215.9, 279.4)),
        _ => None,
    }
}

/// px(mm): millimetres as pixels at DPI, even
pub fn px(mm: f64) -> Result<i64> {
    match py::round(mm / 25.4 * DPI / 2.0)? {
        Json::Int(i) => Ok(2 * i),
        _ => raise("OverflowError", "the number is too large"),
    }
}

pub fn pt_px(points: f64) -> f64 {
    points / 72.0 * DPI
}

/// clock(seconds): "m:ss" or "h:mm:ss"
pub fn clock(seconds: &Json) -> Result<String> {
    let s = match seconds {
        Json::Int(i) => *i,
        other => match py::round(other.f())? {
            Json::Int(i) => i,
            _ => return raise("OverflowError", "the number is too large"),
        },
    };
    let (d, m) = (py::floordiv(s, 60)?, py::modulo(s, 60)?);
    Ok(if s >= 3600 {
        format!("{}:{:02}:{:02}", py::floordiv(s, 3600)?, py::modulo(d, 60)?, m)
    } else {
        format!("{d}:{m:02}")
    })
}

/// disc_title(project)
pub fn disc_title(p: &Project) -> String {
    match &p.disc.name {
        Some(n) if !n.is_empty() => n.clone(),
        _ => p.disc.label.clone(),
    }
}

fn name_or_id(name: &Json, id: &str) -> String {
    if name.truthy() {
        name.to_str()
    } else {
        id.to_string()
    }
}

/// programme(project): (text, level) lines
pub fn programme(p: &Project) -> Result<Vec<(String, i64)>> {
    let mut out = vec![];
    for (n, t) in p.titles.iter().enumerate() {
        out.push((format!("{}. {}", n + 1, name_or_id(&t.name, &t.id)), 0));
        let names = &t.chapter_names;
        if names.iter().any(Json::truthy) {
            for (k, at) in t.chapters.iter().enumerate() {
                let name = names.get(k).cloned().unwrap_or(Json::Null);
                if name.truthy() {
                    out.push((format!("{}  {}", clock(&Json::Float(*at))?, name.to_str()), 1));
                }
            }
        }
    }
    Ok(out)
}

/// background_of(project): (picture, video, colour)
pub fn background_of(p: &Project, isfile: &dyn Fn(&str) -> bool) -> (Option<String>, Option<String>, Json) {
    let Some(m) = p.menus.first() else {
        return (None, None, Json::str("#202020"));
    };
    let colour = if m.background_color.truthy() { m.background_color.clone() } else { Json::str("#202020") };
    if let Some(b) = &m.background {
        if !b.is_empty() && build::is_image(b) && isfile(b) {
            return (Some(b.clone()), None, colour);
        }
    }
    if let Some(v) = &m.background_video {
        if !v.is_empty() && isfile(v) {
            return (None, Some(v.clone()), colour);
        }
    }
    (None, None, colour)
}

/// What make asks of the computer.
pub trait PrintHost {
    /// tools.find(name)
    fn find(&mut self, name: &str) -> String;
    /// tools.require(["ffmpeg"], need_drawtext=True)
    fn require(&mut self) -> Result<()>;
    /// menu.find_font(disc.font, text=...)
    fn find_font(&mut self, explicit: Option<&str>, text: &str) -> Result<String>;
    /// `encode::untagged` of a video
    fn untagged(&mut self, _path: &str) -> &'static str {
        ""
    }
    /// os.path.isfile
    fn isfile(&self, path: &str) -> bool;
    /// tempfile.mkdtemp(prefix=...)
    fn mkdtemp(&mut self, prefix: &str) -> Result<String>;
    /// tools.run(cmd, cwd=..., what=...)
    fn run(&mut self, cmd: &[String], cwd: Option<&str>, what: &str) -> Result<()>;
}

/// menu.link_font(src, directory)
pub fn link_font(src: &str, directory: &str) -> Result<String> {
    let mut ext = splitext(src).1.to_lowercase();
    if ext.is_empty() {
        ext = ".ttf".into();
    }
    let link = join(directory, &format!("font{ext}"));
    if std::fs::symlink_metadata(&link).is_ok() {
        std::fs::remove_file(&link).map_err(|e| crate::pypath::os_error(&e, &link))?;
    }
    if std::os::unix::fs::symlink(src, &link).is_err() {
        std::fs::copy(src, &link).map_err(|e| crate::pypath::os_error(&e, src))?;
    }
    Ok(basename(&link))
}

/// Python's // of two floats
pub fn float_floordiv(vx: f64, wx: f64) -> Result<f64> {
    if wx == 0.0 {
        return raise("ZeroDivisionError", "float floor division by zero");
    }
    let mut m = vx % wx;
    let mut div = (vx - m) / wx;
    if m != 0.0 {
        if (wx < 0.0) != (m < 0.0) {
            m += wx;
            div -= 1.0;
        }
    }
    let _ = m;
    Ok(if div != 0.0 {
        let mut f = div.floor();
        if div - f > 0.5 {
            f += 1.0;
        }
        f
    } else {
        0.0f64.copysign(vx / wx)
    })
}

struct Painter<'a> {
    project: &'a Project,
    work: String,
    ffmpeg: String,
    font: String,
    face: Option<Font>,
    n: usize,
    picture: Option<String>,
    video: Option<String>,
    colour: Json,
    frame: Option<String>,
}

impl<'a> Painter<'a> {
    fn new(project: &'a Project, work: &str, host: &mut dyn PrintHost) -> Result<Painter<'a>> {
        let ffmpeg = host.find("ffmpeg");
        host.require()?;
        let mut text = disc_title(project);
        for (s, _) in programme(project)? {
            text.push_str(&s);
        }
        let font_path = host.find_font(project.disc.font.as_deref(), &text)?;
        let font = link_font(&font_path, work)?;
        let face = Font::open(&font_path).ok();
        let (picture, video, colour) = background_of(project, &|p| host.isfile(p));
        Ok(Painter { project, work: work.into(), ffmpeg, font, face, n: 0, picture, video, colour, frame: None })
    }

    fn width(&self, s: &str, size: f64) -> f64 {
        if let Some(f) = &self.face {
            if let Ok((_, w)) = f.offsets(s, size, 0.0, true) {
                return w;
            }
        }
        s.chars().count() as f64 * size
    }

    fn fit(&self, s: &str, size: f64, width: f64) -> f64 {
        let w = self.width(s, size);
        if w <= width {
            size
        } else {
            py::max2(6.0, size * width / w)
        }
    }

    fn clip(&self, s: &str, size: f64, width: f64) -> String {
        if self.width(s, size) <= width {
            return s.to_string();
        }
        let mut c: Vec<char> = s.chars().collect();
        loop {
            if c.is_empty() {
                break;
            }
            let t: String = c.iter().collect::<String>() + "…";
            if self.width(&t, size) <= width {
                break;
            }
            c.pop();
        }
        c.iter().collect::<String>() + "…"
    }

    fn text(&mut self, s: &str, x: f64, y: f64, size: f64, colour: &str, centre: bool, border: bool) -> Result<String> {
        self.n += 1;
        let name = format!("t{}.txt", self.n);
        pyos::write(&join(&self.work, &name), s.as_bytes())?;
        let xs = if centre { format!("(w-text_w)/2+{}", py::fixed(x, 0)) } else { py::fixed(x, 0) };
        let extra = if border { ":borderw=4:bordercolor=black@0.7" } else { "" };
        Ok(format!(
            "drawtext=fontfile={}:textfile={name}:expansion=none:fontsize={}:fontcolor={colour}:x={xs}:y={}{extra}",
            self.font,
            py::fixed(size, 1),
            py::fixed(y, 0)
        ))
    }

    fn background(&mut self, w: i64, h: i64, host: &mut dyn PrintHost) -> Result<(Vec<String>, String)> {
        if let Some(video) = self.video.clone() {
            if self.frame.is_none() {
                let frame = join(&self.work, "frame.png");
                self.frame = Some(frame.clone());
                let colours = host.untagged(&video).trim_end_matches(',');
                let vf = if colours.is_empty() { vec![] } else { vec!["-vf".to_string(), colours.into()] };
                let cmd: Vec<String> = [&self.ffmpeg as &str, "-hide_banner", "-nostdin", "-y", "-v", "error", "-ss", "1", "-i"]
                    .iter()
                    .map(|s| s.to_string())
                    .chain([video])
                    .chain(vf)
                    .chain(["-frames:v".into(), "1".into(), "-update".into(), "1".into(), frame])
                    .collect();
                host.run(&cmd, None, "ffmpeg (a frame of the menu)")?;
            }
        }
        if let Some(pic) = self.picture.clone().or(self.frame.clone()) {
            return Ok((
                vec!["-loop".into(), "1".into(), "-i".into(), pic],
                format!("scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"),
            ));
        }
        let c: String = match &self.colour {
            Json::Str(s) => s.chars().take(7).collect(),
            other => return raise("TypeError", format!("'{}' object is not subscriptable", other.class())),
        };
        Ok((vec!["-f".into(), "lavfi".into(), "-i".into(), format!("color=c={c}:s={w}x{h}:d=1")], "setsar=1".into()))
    }

    fn paint(&mut self, name: &str, w: i64, h: i64, filters: Vec<String>, picture: bool, host: &mut dyn PrintHost) -> Result<(String, i64, i64)> {
        let (inp, first) = if picture {
            self.background(w, h, host)?
        } else {
            (vec!["-f".into(), "lavfi".into(), "-i".into(), format!("color=c=white:s={w}x{h}:d=1")], "setsar=1".to_string())
        };
        let out = join(&self.work, name);
        let mut parts = vec![first];
        parts.extend(filters);
        parts.push("format=yuvj444p".into());
        let mut cmd: Vec<String> = [&self.ffmpeg as &str, "-hide_banner", "-nostdin", "-y", "-v", "error"].iter().map(|s| s.to_string()).collect();
        cmd.extend(inp);
        cmd.extend(["-vf".into(), parts.join(","), "-frames:v".into(), "1".into(), "-q:v".into(), "2".into(), "-update".into(), "1".into(), out.clone()]);
        let work = self.work.clone();
        host.run(&cmd, Some(&work), "ffmpeg (a picture to print)")?;
        Ok((out, w, h))
    }
}

type Picture = (String, i64, i64);

fn jacket_pictures(p: &mut Painter, case: Case, host: &mut dyn PrintHost) -> Result<[Picture; 3]> {
    let label = disc_title(p.project);
    let (ww, hh, margin) = (px(case.panel)?, px(case.height)?, px(10.0)?);
    let (wf, hf, mf) = (ww as f64, hh as f64, margin as f64);
    let size = p.fit(&label, pt_px(30.0), (ww - 2 * margin) as f64);
    let t = p.text(&label, 0.0, px(18.0)? as f64, size, "white", true, true)?;
    let front = p.paint("front.jpg", ww, hh, vec![t], true, host)?;
    let lines = programme(p.project)?;
    let top = px(14.0)? as f64 + pt_px(18.0) * 1.6;
    let room = hf - top - px(10.0)? as f64;
    let mut size = pt_px(11.0);
    let mut cols = 1i64;
    let n = lines.len() as f64;
    while n * size * 1.45 > room * cols as f64 && size > pt_px(7.0) {
        size *= 0.92;
    }
    if n * size * 1.45 > room {
        cols = 2;
        size = pt_px(9.0);
        while n * size * 1.45 > room * 2.0 && size > pt_px(6.0) {
            size *= 0.92;
        }
    }
    let per = 1i64.max(float_floordiv(room, size * 1.45)? as i64);
    let mut shown: Vec<(String, i64)> = lines.iter().take((per * cols) as usize).cloned().collect();
    if shown.len() < lines.len() {
        let k = shown.len();
        shown[k - 1] = (format!("… (+{})", lines.len() - k + 1), 1);
    }
    let colw = (wf - 2.0 * mf) / cols as f64;
    let mut filters = vec![];
    let clipped = p.clip(&label, pt_px(18.0), (ww - 2 * margin) as f64);
    filters.push(p.text(&clipped, mf, px(14.0)? as f64, pt_px(18.0), TEXT, false, false)?);
    for (i, (s, level)) in shown.iter().enumerate() {
        let (c, r) = (i as i64 / per, i as i64 % per);
        let indent = size * 1.5 * *level as f64;
        let x = mf + c as f64 * colw + indent;
        let clipped = p.clip(s, size, colw - indent - size);
        filters.push(p.text(&clipped, x, top + r as f64 * size * 1.45, size, TEXT, false, false)?);
    }
    let back = p.paint("back.jpg", ww, hh, filters, false, host)?;
    let (sw, sh) = (hh, px(case.spine)?);
    let size = py::min2(pt_px(14.0), sh as f64 * 0.6);
    let size = p.fit(&label, size, (sw - 2 * px(8.0)?) as f64);
    let t = p.text(&label, 0.0, (sh as f64 - size) / 2.0 - size * 0.1, size, TEXT, true, false)?;
    let side = p.paint("spine.jpg", sw, sh, vec![t], false, host)?;
    Ok([front, back, side])
}

fn label_picture(p: &mut Painter, host: &mut dyn PrintHost) -> Result<Picture> {
    let label = disc_title(p.project);
    let d = px(DISC)?;
    let size = p.fit(&label, pt_px(20.0), px(80.0)? as f64);
    let mut filters = vec![p.text(&label, 0.0, px(24.0)? as f64, size, "white", true, true)?];
    let mut names: Vec<String> = p.project.titles.iter().map(|t| name_or_id(&t.name, &t.id)).collect();
    if names.len() > 6 {
        let more = format!("… (+{})", names.len() - 5);
        names.truncate(5);
        names.push(more);
    }
    let small = pt_px(9.0);
    for (i, s) in names.iter().enumerate() {
        let y = px(82.0)? as f64 + i as f64 * small * 1.4;
        let clipped = p.clip(s, small, px(70.0)? as f64);
        filters.push(p.text(&clipped, 0.0, y, small, "white", true, true)?);
    }
    p.paint("label.jpg", d, d, filters, true, host)
}

/// _circle(cx, cy, r)
pub fn circle(cx: f64, cy: f64, r: f64) -> String {
    let k = 0.5523 * r;
    let f = |x: f64| py::fixed(x, 2);
    format!(
        "{} {} m {} {} {} {} {} {} c {} {} {} {} {} {} c {} {} {} {} {} {} c {} {} {} {} {} {} c h ",
        f(cx + r), f(cy),
        f(cx + r), f(cy + k), f(cx + k), f(cy + r), f(cx), f(cy + r),
        f(cx - k), f(cy + r), f(cx - r), f(cy + k), f(cx - r), f(cy),
        f(cx - r), f(cy - k), f(cx - k), f(cy - r), f(cx), f(cy - r),
        f(cx + k), f(cy - r), f(cx + r), f(cy - k), f(cx + r), f(cy)
    )
}

/// write_pdf(path, size, images, drawing): one page
pub fn write_pdf(path: &str, size: (f64, f64), images: &[Picture], drawing: &str) -> Result<()> {
    let mut objs: Vec<Vec<u8>> = vec![vec![], vec![]];
    let (catalog, pages) = (1, 2);
    let mut xobj = vec![];
    for (i, (jpg, w, h)) in images.iter().enumerate() {
        let data = std::fs::read(jpg).map_err(|e| crate::pypath::os_error(&e, jpg))?;
        let mut body = format!(
            "<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {} >>\nstream\n",
            data.len()
        )
        .into_bytes();
        body.extend(&data);
        body.extend(b"\nendstream");
        objs.push(body);
        xobj.push((format!("/Im{i}"), objs.len()));
    }
    let chars: Vec<char> = drawing.chars().collect();
    if let Some(at) = chars.iter().position(|c| !c.is_ascii()) {
        let end = chars[at..].iter().position(|c| c.is_ascii()).map_or(chars.len(), |n| at + n);
        let message = if end - at == 1 {
            let c = chars[at] as u32;
            let esc = if c < 0x100 {
                format!("\\x{c:02x}")
            } else if c < 0x10000 {
                format!("\\u{c:04x}")
            } else {
                format!("\\U{c:08x}")
            };
            format!("'ascii' codec can't encode character '{esc}' in position {at}: ordinal not in range(128)")
        } else {
            format!("'ascii' codec can't encode characters in position {at}-{}: ordinal not in range(128)", end - 1)
        };
        return raise("UnicodeEncodeError", message);
    }
    let mut body = format!("<< /Length {} >>\nstream\n", drawing.len()).into_bytes();
    body.extend(drawing.as_bytes());
    body.extend(b"\nendstream");
    objs.push(body);
    let cont = objs.len();
    let res: Vec<String> = xobj.iter().map(|(n, k)| format!("{n} {k} 0 R")).collect();
    objs.push(
        format!(
            "<< /Type /Page /Parent {pages} 0 R /MediaBox [0 0 {} {}] /Resources << /XObject << {} >> >> /Contents {cont} 0 R >>",
            py::fixed(size.0, 2),
            py::fixed(size.1, 2),
            res.join(" ")
        )
        .into_bytes(),
    );
    let page = objs.len();
    objs[catalog - 1] = format!("<< /Type /Catalog /Pages {pages} 0 R >>").into_bytes();
    objs[pages - 1] = format!("<< /Type /Pages /Kids [{page} 0 R] /Count 1 >>").into_bytes();
    let mut out: Vec<u8> = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n".to_vec();
    let mut offsets = vec![];
    for (k, body) in objs.iter().enumerate() {
        offsets.push(out.len());
        out.extend(format!("{} 0 obj\n", k + 1).as_bytes());
        out.extend(body);
        out.extend(b"\nendobj\n");
    }
    let xref = out.len();
    out.extend(format!("xref\n0 {}\n0000000000 65535 f \n", objs.len() + 1).as_bytes());
    for o in offsets {
        out.extend(format!("{o:010} 00000 n \n").as_bytes());
    }
    out.extend(format!("trailer\n<< /Size {} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n", objs.len() + 1).as_bytes());
    let tmp = format!("{path}.part");
    pyos::write(&tmp, &out)?;
    pyos::replace(&tmp, path)
}

fn jacket_pdf(path: &str, pictures: &[Picture; 3], case: Case, paper: (f64, f64)) -> Result<()> {
    let (pw, ph) = paper;
    let (ww, hh) = (ph * MM, pw * MM);
    let (hgt, panel, spine) = (case.height * MM, case.panel * MM, case.spine * MM);
    let width = 2.0 * panel + spine;
    let (x0, y0) = ((ww - width) / 2.0, (hh - hgt) / 2.0);
    let sx = x0 + panel;
    let f = |x: f64| py::fixed(x, 2);
    let draw = format!(
        "q {} 0 0 {} {} {} cm /Im1 Do Q\nq {} 0 0 {} {} {} cm /Im0 Do Q\nq 0 {} {} 0 {} {} cm /Im2 Do Q\n0.5 G 0.4 w {} {} {} {} re S\n[2 2] 0 d {} {} m {} {} l S {} {} m {} {} l S\n",
        f(panel), f(hgt), f(x0), f(y0),
        f(panel), f(hgt), f(sx + spine), f(y0),
        f(-hgt), f(spine), f(sx), f(y0 + hgt),
        f(x0), f(y0), f(width), f(hgt),
        f(sx), f(y0), f(sx), f(y0 + hgt), f(sx + spine), f(y0), f(sx + spine), f(y0 + hgt)
    );
    write_pdf(path, (ww, hh), pictures, &draw)
}

fn label_pdf(path: &str, picture: Picture, paper: (f64, f64)) -> Result<()> {
    let (pw, ph) = paper;
    let (ww, hh) = (pw * MM, ph * MM);
    let d = DISC * MM;
    let (cx, cy) = (ww / 2.0, hh - 25.0 * MM - d / 2.0);
    let f = |x: f64| py::fixed(x, 2);
    let draw = format!(
        "q {}{}W* n {} 0 0 {} {} {} cm /Im0 Do Q\n0.5 G 0.4 w {}S {}S\n",
        circle(cx, cy, d / 2.0),
        circle(cx, cy, HUB * MM / 2.0),
        f(d),
        f(d),
        f(cx - d / 2.0),
        f(cy - d / 2.0),
        circle(cx, cy, d / 2.0),
        circle(cx, cy, HOLE * MM / 2.0)
    );
    write_pdf(path, (ww, hh), &[picture], &draw)
}

fn unique(path: &str) -> String {
    let (stem, ext) = splitext(path);
    let mut path = path.to_string();
    let mut n = 2;
    while std::fs::metadata(&path).is_ok() {
        path = format!("{stem}-{n}{ext}");
        n += 1;
    }
    path
}

/// make(project, out_dir, parts, case, paper): {part: path}, in order
pub fn make(
    project: &Project,
    out_dir: &str,
    parts: &[String],
    case: Option<&str>,
    paper: &str,
    host: &mut dyn PrintHost,
) -> Result<Vec<(String, String)>> {
    let case_name = match case {
        Some(c) if !c.is_empty() => c.to_string(),
        _ => {
            if project.disc.format == Json::str("bluray") || project.disc.format == Json::str("uhd") {
                "bluray".into()
            } else {
                "dvd".into()
            }
        }
    };
    let Some(cs) = case_of(&case_name) else {
        return oncemore("OncemoreError", format!("case is dvd or bluray, not {}", py::repr_str(&case_name)), vec![]);
    };
    let Some(pp) = paper_of(paper) else {
        return oncemore("OncemoreError", format!("paper is a4 or letter, not {}", py::repr_str(paper)), vec![]);
    };
    crate::writes::output(out_dir, "folder", None, &[], "")?;
    pyos::makedirs(out_dir, true)?;
    let work = host.mkdtemp("oncemore-print-")?;
    let stem: String = disc_title(project)
        .chars()
        .map(|c| if unicode::word(c) || c == '-' { c } else { '_' })
        .collect();
    let stem = stem.trim_matches('_');
    let stem = if stem.is_empty() { "disc" } else { stem };
    let mut out = vec![];
    let r = (|| -> Result<()> {
        let mut p = Painter::new(project, &work, host)?;
        if parts.iter().any(|x| x == "jacket") {
            let path = unique(&join(out_dir, &format!("{stem}-jacket-{case_name}.pdf")));
            out.push(("jacket".to_string(), path.clone()));
            let pics = jacket_pictures(&mut p, cs, host)?;
            jacket_pdf(&path, &pics, cs, pp)?;
        }
        if parts.iter().any(|x| x == "label") {
            let path = unique(&join(out_dir, &format!("{stem}-label.pdf")));
            out.push(("label".to_string(), path.clone()));
            let pic = label_picture(&mut p, host)?;
            label_pdf(&path, pic, pp)?;
        }
        Ok(())
    })();
    let _ = std::fs::remove_dir_all(&work);
    r?;
    Ok(out)
}
