"""A case insert (jacket) and a disc label to print (DECISIONS §239).

Made from what the project already has: the disc's label (its name), the
first menu's background picture (or a frame of its video, or its colour),
and the titles with their chapters as the programme. Written as PDF files
at their real sizes, for the person to print with the system ("actual
size", not "fit to page"); nothing is sent anywhere.

The text is drawn by ffmpeg's drawtext with the font the menus use
(menu.find_font: it covers every character, Japanese among them), so each
part is a picture at 300 dpi; the PDF places the pictures and draws the
cut lines. A PDF is written here by hand (PDF 1.4: pictures as DCTDecode
JPEG, lines as path operators), standard library only.

Sizes (millimetres), the common case inserts:
* DVD case: 273 x 183, a front and a back of 129.5 and a spine of 14.
* Blu-ray case: 269 x 148, a front and a back of 128.5 and a spine of 12.
* The disc: 120 across, with its 15 mm hole; the picture is printed to the
  edge and from 22 mm across (a printable disc's hub area), with both
  circles drawn as cut lines for a label sheet.
"""

import os
import shutil
import tempfile

from . import fontfaces, tools, writes
from .errors import OncemoreError
from .menu import find_font, link_font
from .project import is_image

DPI = 300
MM = 72 / 25.4                       # PDF points in a millimetre
CASES = {
    "dvd": {"height": 183.0, "panel": 129.5, "spine": 14.0},
    "bluray": {"height": 148.0, "panel": 128.5, "spine": 12.0},
}
PAPERS = {"a4": (210.0, 297.0), "letter": (215.9, 279.4)}
DISC = 120.0
HOLE = 15.0
HUB = 22.0
TEXT = "#111111"


def px(mm):
    """Millimetres as pixels at DPI, even (ffmpeg makes an odd size even)."""
    return 2 * int(round(mm / 25.4 * DPI / 2))


def pt_px(points):
    return points / 72 * DPI


def clock(seconds):
    s = int(round(seconds))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def disc_title(project):
    """The disc's name as people read it: its label in any letters
    (disc.name), else the volume label."""
    return project.disc.name or project.disc.label


def programme(project):
    """The titles and their named chapters as lines: (text, level) with
    level 0 a title, 1 a chapter (its time and name)."""
    out = []
    for n, t in enumerate(project.titles, 1):
        out.append((f"{n}. {t.name or t.id}", 0))
        names = t.chapter_names or []
        if any(names):
            for k, at in enumerate(t.chapters):
                name = names[k] if k < len(names) else None
                if name:
                    out.append((f"{clock(at)}  {name}", 1))
    return out


def background_of(project):
    """The first menu's picture (a path), its video (a path, a frame is
    taken), or None; and its colour."""
    m = project.root_menu
    if m is None:
        return None, None, "#202020"
    if m.background and is_image(m.background) and os.path.isfile(m.background):
        return m.background, None, m.background_color or "#202020"
    if m.background_video and os.path.isfile(m.background_video):
        return None, m.background_video, m.background_color or "#202020"
    return None, None, m.background_color or "#202020"


# -- the pictures (ffmpeg) -------------------------------------------------------

class _Painter:
    def __init__(self, project, work):
        self.project, self.work = project, work
        self.ffmpeg = tools.find("ffmpeg")
        tools.require(["ffmpeg"], need_drawtext=True)
        lines = [disc_title(project)] + [s for s, _ in programme(project)]
        self.font_path = find_font(project.disc.font, text="".join(lines))
        self.font = link_font(self.font_path, work)
        try:
            self._face = fontfaces.font(self.font_path)
        except Exception:                       # (measured roughly instead)
            self._face = None
        self.n = 0
        self.picture, self.video, self.colour = background_of(project)
        self.frame = None

    def width(self, s, size):
        if self._face is not None:
            try:
                return self._face.offsets(s, size)[1]
            except Exception:
                pass
        return len(s) * size

    def fit(self, s, size, width):
        """The size at most `size` the line fits `width` at."""
        w = self.width(s, size)
        return size if w <= width else max(6.0, size * width / w)

    def clip(self, s, size, width):
        """The line cut with … to fit `width` at `size`."""
        if self.width(s, size) <= width:
            return s
        while s and self.width(s + "…", size) > width:
            s = s[:-1]
        return s + "…"

    def text(self, s, x, y, size, colour, centre=False, border=False):
        self.n += 1
        name = f"t{self.n}.txt"
        with open(os.path.join(self.work, name), "w", encoding="utf-8") as f:
            f.write(s)
        xs = f"(w-text_w)/2+{x:.0f}" if centre else f"{x:.0f}"
        extra = ":borderw=4:bordercolor=black@0.7" if border else ""
        return (f"drawtext=fontfile={self.font}:textfile={name}:expansion=none:"
                f"fontsize={size:.1f}:fontcolor={colour}:x={xs}:y={y:.0f}{extra}")

    def _background(self, w, h):
        if self.video and not self.frame:
            self.frame = os.path.join(self.work, "frame.png")
            tools.run([self.ffmpeg, "-hide_banner", "-nostdin", "-y", "-v", "error", "-ss", "1",
                       "-i", self.video, "-frames:v", "1", "-update", "1", self.frame],
                      what="ffmpeg (a frame of the menu)")
        pic = self.picture or self.frame
        if pic:
            return (["-loop", "1", "-i", pic],
                    f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1")
        return (["-f", "lavfi", "-i", f"color=c={self.colour[:7]}:s={w}x{h}:d=1"], "setsar=1")

    def paint(self, name, w, h, filters, picture=True):
        """A w x h JPEG: the menu's background (or white) with `filters`."""
        if picture:
            inp, first = self._background(w, h)
        else:
            inp, first = (["-f", "lavfi", "-i", f"color=c=white:s={w}x{h}:d=1"], "setsar=1")
        out = os.path.join(self.work, name)
        graph = ",".join([first] + filters + ["format=yuvj444p"])
        tools.run([self.ffmpeg, "-hide_banner", "-nostdin", "-y", "-v", "error"] + inp
                  + ["-vf", graph, "-frames:v", "1", "-q:v", "2", "-update", "1", out],
                  cwd=self.work, what="ffmpeg (a picture to print)")
        return out, w, h


def _jacket_pictures(p, case):
    label = disc_title(p.project)
    hgt, panel, spine = case["height"], case["panel"], case["spine"]
    W, H, margin = px(panel), px(hgt), px(10)
    # the front: the picture, the label across its top
    size = p.fit(label, pt_px(30), W - 2 * margin)
    front = p.paint("front.jpg", W, H, [p.text(label, 0, px(18), size, "white", centre=True,
                                               border=True)])
    # the back: the label, then the programme (two columns when long)
    lines = programme(p.project)
    top = px(14) + pt_px(18) * 1.6
    room = H - top - px(10)
    size = pt_px(11)
    cols = 1
    while len(lines) * size * 1.45 > room * cols and size > pt_px(7):
        size *= 0.92
    if len(lines) * size * 1.45 > room:
        cols = 2
        size = pt_px(9)
        while len(lines) * size * 1.45 > room * 2 and size > pt_px(6):
            size *= 0.92
    per = max(1, int(room // (size * 1.45)))
    shown = lines[:per * cols]
    if len(shown) < len(lines):
        shown[-1] = (f"… (+{len(lines) - len(shown) + 1})", 1)
    colw = (W - 2 * margin) / cols
    filters = [p.text(p.clip(label, pt_px(18), W - 2 * margin), margin, px(14), pt_px(18), TEXT)]
    for i, (s, level) in enumerate(shown):
        c, r = divmod(i, per)
        indent = size * 1.5 * level
        x = margin + c * colw + indent
        filters.append(p.text(p.clip(s, size, colw - indent - size), x,
                              top + r * size * 1.45, size, TEXT))
    back = p.paint("back.jpg", W, H, filters, picture=False)
    # the spine: the label along it, drawn across and turned in the PDF
    sw, sh = H, px(spine)
    size = min(pt_px(14), sh * 0.6)
    size = p.fit(label, size, sw - 2 * px(8))
    side = p.paint("spine.jpg", sw, sh, [p.text(label, 0, (sh - size) / 2 - size * 0.1, size,
                                                TEXT, centre=True)], picture=False)
    return front, back, side


def _label_picture(p):
    label = disc_title(p.project)
    D = px(DISC)
    size = p.fit(label, pt_px(20), px(80))
    filters = [p.text(label, 0, px(24), size, "white", centre=True, border=True)]
    names = [t.name or t.id for t in p.project.titles]
    if len(names) > 6:
        names = names[:5] + [f"… (+{len(names) - 5})"]
    small = pt_px(9)
    for i, s in enumerate(names):
        y = px(82) + i * small * 1.4
        filters.append(p.text(p.clip(s, small, px(70)), 0, y, small, "white", centre=True,
                              border=True))
    return p.paint("label.jpg", D, D, filters)


# -- the PDF ---------------------------------------------------------------------

def _circle(cx, cy, r):
    k = 0.5523 * r
    return (f"{cx + r:.2f} {cy:.2f} m "
            f"{cx + r:.2f} {cy + k:.2f} {cx + k:.2f} {cy + r:.2f} {cx:.2f} {cy + r:.2f} c "
            f"{cx - k:.2f} {cy + r:.2f} {cx - r:.2f} {cy + k:.2f} {cx - r:.2f} {cy:.2f} c "
            f"{cx - r:.2f} {cy - k:.2f} {cx - k:.2f} {cy - r:.2f} {cx:.2f} {cy - r:.2f} c "
            f"{cx + k:.2f} {cy - r:.2f} {cx + r:.2f} {cy - k:.2f} {cx + r:.2f} {cy:.2f} c h ")


def write_pdf(path, size, images, drawing):
    """One page of `size` (points): `images` [(jpeg path, w, h)] as /Im0,
    /Im1, ..., `drawing` the page's content (PDF operators)."""
    objs = []

    def add(body):
        objs.append(body)
        return len(objs)

    catalog = add(None)
    pages = add(None)
    xobj = []
    for i, (jpg, w, h) in enumerate(images):
        with open(jpg, "rb") as f:
            data = f.read()
        xobj.append((f"/Im{i}", add(
            f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceRGB "
            f"/BitsPerComponent 8 /Filter /DCTDecode /Length {len(data)} >>\nstream\n".encode()
            + data + b"\nendstream")))
    content = drawing.encode("ascii")
    cont = add(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream")
    res = " ".join(f"{n} {k} 0 R" for n, k in xobj)
    page = add(f"<< /Type /Page /Parent {pages} 0 R /MediaBox [0 0 {size[0]:.2f} {size[1]:.2f}] "
               f"/Resources << /XObject << {res} >> >> /Contents {cont} 0 R >>".encode())
    objs[catalog - 1] = f"<< /Type /Catalog /Pages {pages} 0 R >>".encode()
    objs[pages - 1] = f"<< /Type /Pages /Kids [{page} 0 R] /Count 1 >>".encode()
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for k, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{k} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offsets:
        out += f"{o:010d} 00000 n \n".encode()
    out += (f"trailer\n<< /Size {len(objs) + 1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n"
            "%%EOF\n").encode()
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(out)
    os.replace(tmp, path)


def _jacket_pdf(path, pictures, case, paper):
    pw, ph = PAPERS[paper]
    W, H = ph * MM, pw * MM                       # (landscape)
    hgt, panel, spine = (case[k] * MM for k in ("height", "panel", "spine"))
    width = 2 * panel + spine
    x0, y0 = (W - width) / 2, (H - hgt) / 2
    sx = x0 + panel
    draw = (f"q {panel:.2f} 0 0 {hgt:.2f} {x0:.2f} {y0:.2f} cm /Im1 Do Q\n"          # back
            f"q {panel:.2f} 0 0 {hgt:.2f} {sx + spine:.2f} {y0:.2f} cm /Im0 Do Q\n"   # front
            # the spine's picture turned a quarter clockwise: read top to bottom
            f"q 0 {-hgt:.2f} {spine:.2f} 0 {sx:.2f} {y0 + hgt:.2f} cm /Im2 Do Q\n"
            f"0.5 G 0.4 w {x0:.2f} {y0:.2f} {width:.2f} {hgt:.2f} re S\n"
            f"[2 2] 0 d {sx:.2f} {y0:.2f} m {sx:.2f} {y0 + hgt:.2f} l S "
            f"{sx + spine:.2f} {y0:.2f} m {sx + spine:.2f} {y0 + hgt:.2f} l S\n")
    write_pdf(path, (W, H), list(pictures), draw)


def _label_pdf(path, picture, paper):
    pw, ph = PAPERS[paper]
    W, H = pw * MM, ph * MM
    d = DISC * MM
    cx, cy = W / 2, H - 25 * MM - d / 2
    draw = (f"q {_circle(cx, cy, d / 2)}{_circle(cx, cy, HUB * MM / 2)}W* n "
            f"{d:.2f} 0 0 {d:.2f} {cx - d / 2:.2f} {cy - d / 2:.2f} cm /Im0 Do Q\n"
            f"0.5 G 0.4 w {_circle(cx, cy, d / 2)}S {_circle(cx, cy, HOLE * MM / 2)}S\n")
    write_pdf(path, (W, H), [picture], draw)


def make(project, out_dir, parts=("jacket", "label"), case=None, paper="a4"):
    """Write the jacket and/or the label of `project` into `out_dir`
    (exports/); returns {part: path}."""
    case = case or ("bluray" if project.disc.format == "bluray" else "dvd")
    if case not in CASES:
        raise OncemoreError(f"case is dvd or bluray, not {case!r}")
    if paper not in PAPERS:
        raise OncemoreError(f"paper is a4 or letter, not {paper!r}")
    writes.output(out_dir, "folder")
    os.makedirs(out_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="oncemore-print-")
    stem = "".join(c if c.isalnum() or c in "-_" else "_" for c in disc_title(project)).strip("_") \
        or "disc"
    out = {}
    try:
        p = _Painter(project, work)
        if "jacket" in parts:
            out["jacket"] = _unique(os.path.join(out_dir, f"{stem}-jacket-{case}.pdf"))
            _jacket_pdf(out["jacket"], _jacket_pictures(p, CASES[case]), CASES[case], paper)
        if "label" in parts:
            out["label"] = _unique(os.path.join(out_dir, f"{stem}-label.pdf"))
            _label_pdf(out["label"], _label_picture(p), paper)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


def _unique(path):
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path, n = f"{stem}-{n}{ext}", n + 1
    return path
