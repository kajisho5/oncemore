#!/usr/bin/env python
"""oncemore teaser, attack-VTR cut. Pure motion graphics (no app captures).

  python film.py wide|square OUT.mp4            render the silent picture
  python film.py wide|square --still T OUT.png  one frame at T seconds

Renderer: Skia + NumPy/OpenCV. Type is shaped with the Cinetic Studio
lettering/kinetic tools; transitions and light use its fx compositor.
Timing: 30 fps, 120 BPM, beat k lands on frame 5 + 15 k (kick attack 0.167 s).
"""
import functools
import math
import re
import subprocess
import sys
from pathlib import Path

import cv2 as cv
import numpy as np
import skia as sk

SKILL = "/home/user/leonxlnx/cinetic/skills/cinetic-studio/scripts"
sys.path.insert(0, SKILL)
import fx  # noqa: E402
import kinetic as kt  # noqa: E402
import lettering as lt  # noqa: E402

HERE = Path(__file__).resolve().parent
FD = "/usr/share/fonts/opentype/inter/"
FACES = {
    "bk": FD + "InterDisplay-Black.otf",
    "bi": FD + "InterDisplay-BlackItalic.otf",
    "bd": FD + "Inter-Bold.otf",
    "md": FD + "InterDisplay-Medium.otf",
    "mono": "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf",
}
FPS = 30
TOTAL = 900
W = H = 0
U = 1.0
SQ = False

BG = 0xFF09090B
YEL = 0xFFFFD400
WHT = 0xFFF5F4EE
BLK = 0xFF050506


def B(k):
    """Time of beat k in seconds."""
    return (5 + 15 * k) / FPS


def col(c, a=1.0):
    return (int(max(0, min(1, a)) * 255) << 24) | (c & 0xFFFFFF)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def fill(c, a=1.0):
    return sk.Paint(AntiAlias=True, Color=col(c, a))


def stroke(c, w, a=1.0, cap=sk.Paint.kButt_Cap):
    return sk.Paint(AntiAlias=True, Color=col(c, a), Style=sk.Paint.kStroke_Style,
                    StrokeWidth=w, StrokeCap=cap)


class Cv:
    """Skia canvas drawing straight into an RGBA uint8 array."""

    def __init__(self, arr):
        self.arr = arr

    def __enter__(self):
        self.surf = sk.Surface(self.arr)
        return self.surf.getCanvas()

    def __exit__(self, *a):
        self.surf.flushAndSubmit()
        del self.surf


def new(color=BG):
    a = np.empty((H, W, 4), np.uint8)
    a[..., 0] = (color >> 16) & 255
    a[..., 1] = (color >> 8) & 255
    a[..., 2] = color & 255
    a[..., 3] = 255
    return a


def rgb(a):
    return np.ascontiguousarray(a[..., :3])


# ---------------------------------------------------------------- type

@functools.lru_cache(maxsize=None)
def T(text, face="bi", maxw=.88, maxh=.3, x=.5, y=.5, tr=-.02):
    """A display word, fitted to a box given in frame fractions, centred on its ink."""
    line = lt.shape(FACES[face], text, tracking=tr)
    l, t, r, b = line.place(100, 0, 0).ink
    s = 100 * min(maxw * W / (r - l), maxh * H / (b - t))
    return line.place(s, x * W, y * H, align=.5, center_ink=True)


@functools.lru_cache(maxsize=None)
def label(text, size, x, y, face="mono", align=0.0, tr=0.0):
    return lt.shape(FACES[face], text, tracking=tr).place(size, x, y, align=align)


def text_in(c, run, color, age, kind="slam", outline=None):
    """Arrival of a word. age = seconds since its beat; nothing before it."""
    if age < 0:
        return
    cx, cy = run.anchor(.5, .5)
    l, t, r, b = run.ink
    c.save()
    if kind == "slam":
        d = clamp(1 - age / .1) ** 2
        s = (1 + 1.5 * d) * (1 - .035 * math.exp(-max(0, age - .1) / .07))
        c.translate(cx, cy); c.scale(s, s); c.translate(-cx, -cy)
    elif kind == "stretch":
        d = clamp(1 - age / .14) ** 2
        c.translate(cx, cy); c.scale(1 + 1.3 * d, 1 - .3 * d); c.translate(-cx, -cy)
    elif kind == "tall":
        d = clamp(1 - age / .14) ** 2
        c.translate(cx, cy); c.scale(1 - .25 * d, 1 + 1.6 * d); c.translate(-cx, -cy)
    elif kind == "skid":
        d = clamp(1 - age / .16) ** 3
        c.translate(d * W * .35, 0)
        c.translate(cx, cy); c.skew(-.6 * d, 0); c.translate(-cx, -cy)
    elif kind == "wipe":
        p = ease(age / .2)
        pad = 30 * U
        edge = l - pad + (r - l + 2 * pad) * p
        if p < 1:
            c.drawRect(sk.Rect.MakeLTRB(edge, t - pad * .4, edge + 26 * U, b + pad * .4), fill(YEL))
        c.clipRect(sk.Rect.MakeLTRB(l - pad, t - pad, edge, b + pad))
    elif kind == "drop":
        d = clamp(1 - age / .12) ** 2
        c.translate(0, -H * .22 * d)
    if outline:
        c.drawPath(run.path, stroke(outline[0], outline[1], 1, sk.Paint.kRound_Cap))
    c.drawPath(run.path, fill(color))
    c.restore()


@functools.lru_cache(maxsize=None)
def _wall_line(text, face, rows):
    rh = H * 1.3 / rows
    line = lt.shape(FACES[face], text, tracking=-.02)
    l, t, r, b = line.place(100, 0, 0).ink
    s = 100 * rh * .7 / (b - t)
    return line.place(s, 0, 0, center_ink=True), line.width(s) + rh * .35, rh


def wall(c, text, t, rows=5, alpha=.12, speed=.12, angle=-7, face="bk", solid=None,
         color=WHT, solid_color=YEL, sw=2.0):
    """Rows of one word running in opposite directions; an attack-VTR backdrop."""
    run, wd, rh = _wall_line(text, face, rows)
    c.save()
    c.rotate(angle, W / 2, H / 2)
    for r in range(rows):
        y = H / 2 + (r - (rows - 1) / 2) * rh
        d = 1 if r % 2 else -1
        off = (t * speed * W * d + r * 173.0) % wd
        x = -W * .35 - wd + off
        paint = fill(solid_color) if r == solid else stroke(color, sw * U, alpha)
        while x < W * 1.35:
            c.save(); c.translate(x, y); c.drawPath(run.path, paint); c.restore()
            x += wd
    c.restore()


# ---------------------------------------------------------------- brand

def _svg_path(d):
    p = sk.Path()
    x = y = 0.0
    for cmd, args in re.findall(r"([MLQCZHV])([^MLQCZHV]*)", d):
        n = [float(v) for v in re.findall(r"-?\d*\.?\d+(?:e-?\d+)?", args)]
        if cmd == "M":
            p.moveTo(n[0], n[1])
            for i in range(2, len(n), 2):
                p.lineTo(n[i], n[i + 1])
        elif cmd == "L":
            for i in range(0, len(n), 2):
                p.lineTo(n[i], n[i + 1])
        elif cmd == "Q":
            for i in range(0, len(n), 4):
                p.quadTo(*n[i:i + 4])
        elif cmd == "C":
            for i in range(0, len(n), 6):
                p.cubicTo(*n[i:i + 6])
        elif cmd == "H":
            for v in n:
                p.lineTo(v, y)
            n = [n[-1], y]
        elif cmd == "V":
            for v in n:
                p.lineTo(x, v)
            n = [x, n[-1]]
        elif cmd == "Z":
            p.close()
        if n:
            x, y = n[-2], n[-1]
    return p


@functools.lru_cache(maxsize=None)
def brand():
    """The owner's lockup (mark + wordmark outlines), in its 408 x 100 space."""
    svg = (HERE / "assets" / "lockup-dark.svg").read_text()
    word = _svg_path(re.findall(r'<path d="([^"]+)" fill="#f2f2f2"', svg)[0])
    return word, word.computeTightBounds()


def mark(c, cx, cy, size, color=YEL, spin=0.0, a=1.0):
    """The disc-and-arrow mark, size = its 100-unit box in pixels."""
    c.save()
    c.translate(cx, cy); c.rotate(spin); c.scale(size / 100, size / 100); c.translate(-50, -50)
    arc = sk.Path()
    arc.addArc(sk.Rect.MakeLTRB(17, 17, 83, 83), -20, 290)
    c.drawPath(arc, stroke(color, 13, a))
    tri = sk.Path()
    tri.moveTo(67, 17); tri.lineTo(49, 32); tri.lineTo(49, 2); tri.close()
    c.drawPath(tri, fill(color, a))
    c.drawCircle(50, 50, 9, fill(color, a))
    c.restore()


def lockup(c, cx, cy, width, a=1.0, word_reveal=1.0, mark_scale=1.0, mark_spin=0.0, sheen=None):
    """Centre the complete lockup by its visible bounds (10.5 .. word right, in 408 space)."""
    word, wb = brand()
    left, right = 10.5, wb.right()
    s = width / (right - left)
    ox = cx - (left + right) / 2 * s
    oy = cy - 50 * s
    mark(c, ox + 50 * s, oy + 50 * s, 100 * s * mark_scale, YEL, mark_spin, a)
    if word_reveal > 0:
        c.save()
        c.translate(ox, oy); c.scale(s, s)
        c.clipRect(sk.Rect.MakeLTRB(wb.left() - 4, 0, wb.left() - 4 + (wb.width() + 8) * word_reveal, 100))
        c.drawPath(word, fill(WHT, a))
        if sheen is not None and 0 < sheen < 1:
            c.clipPath(word, True)
            x = wb.left() - 60 + (wb.width() + 120) * sheen
            band = sk.Path()
            band.moveTo(x, 0); band.lineTo(x + 46, 0); band.lineTo(x + 16, 100); band.lineTo(x - 30, 100); band.close()
            c.drawPath(band, fill(YEL))
        c.restore()


# ---------------------------------------------------------------- graphics

def disc(c, cx, cy, R, ang, a=1.0, body=(0xFF17171B, 0xFF2B2B33, 0xFF1B1B20, 0xFF383842), spec=1.0,
         marks=True):
    c.save()
    if a < 1:
        c.saveLayerAlpha(None, int(255 * clamp(a)))
    ring = sk.Path()
    ring.addCircle(cx, cy, R); ring.addCircle(cx, cy, R * .13)
    ring.setFillType(sk.PathFillType.kEvenOdd)
    c.drawPath(ring, sk.Paint(AntiAlias=True, Shader=sk.GradientShader.MakeRadial(
        (cx, cy), R, list(body), [0, .45, .8, 1])))
    band = sk.Path()
    band.addCircle(cx, cy, R * .975); band.addCircle(cx, cy, R * .31)
    band.setFillType(sk.PathFillType.kEvenOdd)
    m = sk.Matrix()
    m.setRotate(math.degrees(ang) * .35, cx, cy)
    cols = [0x00FFFFFF, col(0xFFFFFF, .5 * spec), 0x00FFFFFF, 0x00FFD400, col(0xFFD400, .42 * spec),
            0x00FFD400, 0x00FFFFFF, col(0xFFFFFF, .22 * spec), 0x00FFFFFF]
    pos = [0, .07, .15, .42, .5, .58, .74, .8, 1]
    c.drawPath(band, sk.Paint(AntiAlias=True, BlendMode=sk.BlendMode.kPlus,
                              Shader=sk.GradientShader.MakeSweep(cx, cy, cols, pos, localMatrix=m)))
    for i in range(18):
        r = R * (.33 + .63 * i / 17)
        c.drawCircle(cx, cy, r, stroke(0xFFFFFF, max(1, U), .05 + .03 * (i % 3 == 0)))
    c.drawCircle(cx, cy, R * .31, stroke(0xFFFFFF, 2 * U, .3))
    c.drawCircle(cx, cy, R * .13, stroke(0xFFFFFF, 2 * U, .45))
    c.drawCircle(cx, cy, R, stroke(0xFFFFFF, 2.5 * U, .55))
    if marks:
        for i, (rr, off, sw) in enumerate(((.46, 0, 34), (.63, 2.2, 22), (.8, 4.1, 48), (.9, 1.1, 14))):
            arc = sk.Path()
            arc.addArc(sk.Rect.MakeLTRB(cx - R * rr, cy - R * rr, cx + R * rr, cy + R * rr),
                       math.degrees(ang + off), sw)
            c.drawPath(arc, stroke(YEL if i != 1 else WHT, max(2, R * .012), .9))
    if a < 1:
        c.restore()
    c.restore()


def streaks(c, t, cx, cy, n=46, a=.5, speed=2.2, color=WHT, seed=3, inner=.12):
    """Radial speed lines running outward from a point."""
    rng = np.random.default_rng(seed)
    ang = rng.uniform(0, 2 * math.pi, n)
    ph = rng.uniform(0, 1, n)
    ln = rng.uniform(.08, .32, n)
    wd = rng.uniform(1, 4, n)
    D = math.hypot(W, H) * .62
    for i in range(n):
        p = (ph[i] + t * speed * (.6 + .8 * ph[i])) % 1
        r0 = D * (inner + p ** 1.6)
        r1 = r0 + D * ln[i] * (.3 + p)
        ca, sa = math.cos(ang[i]), math.sin(ang[i])
        c.drawLine(cx + ca * r0, cy + sa * r0, cx + ca * r1, cy + sa * r1,
                   stroke(YEL if i % 5 == 0 else color, wd[i] * U, a * min(1, p * 3)))


def shock(c, cx, cy, age, color=YEL, dur=.4, r1=.9):
    if 0 <= age < dur:
        p = age / dur
        c.drawCircle(cx, cy, H * (.08 + r1 * ease(p)), stroke(color, (1 - p) * 26 * U + 1, (1 - p) ** 1.5))


def backdrop(c, t, grid=.05):
    """Fine grid so the dark field is never empty."""
    step = 96 * U
    p = stroke(0xFFFFFF, 1, grid)
    x = (W / 2) % step
    while x < W:
        c.drawLine(x, 0, x, H, p); x += step
    y = (H / 2) % step
    while y < H:
        c.drawLine(0, y, W, y, p); y += step


def hud(c, t, tag, light=False, bottom=True):
    """Corner furniture: brand, shot tag, running timecode."""
    ink = BLK if light else WHT
    m = 44 * U
    s = 30 * U
    mark(c, m + s / 2, m + s / 2, s, BLK if light else YEL)
    word, wb = brand()
    c.save()
    c.translate(m + s * .1, m); c.scale(s / 100, s / 100)
    c.drawPath(word, fill(ink, .9))
    c.restore()
    f = int(round(t * FPS))
    tc = "TC 00:00:%02d:%02d" % (f // FPS, f % FPS)
    if bottom:
        c.drawPath(label(tc, 20 * U, m, H - m).path, fill(ink, .6))
    c.drawPath(label(tag, 20 * U, W - m, m + 22 * U, align=1.0).path, fill(ink, .6))
    if bottom:
        c.drawPath(label("2.0", 20 * U, W - m, H - m, align=1.0).path, fill(BLK if light else YEL, .9))
    L = 26 * U
    p = stroke(ink, 2 * U, .5)
    for (x, y, dx, dy) in ((m * .5, m * .5, 1, 1), (W - m * .5, m * .5, -1, 1),
                           (m * .5, H - m * .5, 1, -1), (W - m * .5, H - m * .5, -1, -1)):
        c.drawLine(x, y, x + dx * L, y, p); c.drawLine(x, y, x, y + dy * L, p)


def screen_rect():
    sw = min(.86 * W, .54 * H * 16 / 9)
    sh = sw * 9 / 16
    return sk.Rect.MakeXYWH(W / 2 - sw / 2, .385 * H - sh / 2, sw, sh)


def screen_frame(c, r, pulse=0.0):
    c.drawRoundRect(r, 14 * U, 14 * U, stroke(0xFFFFFF, 3 * U + 5 * U * pulse, .9))
    o = sk.Rect.MakeLTRB(r.left() - 10 * U, r.top() - 10 * U, r.right() + 10 * U, r.bottom() + 10 * U)
    c.drawRoundRect(o, 22 * U, 22 * U, stroke(0xFFFFFF, 1.5 * U, .25))


def picture(c, r, kind, t=0.0, dim=1.0):
    """Abstract stills for the screen and the chapter thumbnails: two greys and the accent."""
    c.save()
    c.clipRect(r, True)
    x, y, w, h = r.left(), r.top(), r.width(), r.height()
    tones = [(0xFF24242B, 0xFF0E0E12), (0xFF32323A, 0xFF121216), (0xFF1C1C22, 0xFF2E2E36)]
    a, b = tones[kind % 3]
    c.drawRect(r, sk.Paint(Shader=sk.GradientShader.MakeLinear([(x, y), (x, y + h)], [a, b])))
    k = kind % 6
    if k == 0:    # sun and horizon
        c.drawCircle(x + w * .5, y + h * .62, h * .3, fill(YEL, .95 * dim))
        for i in range(6):
            yy = y + h * (.62 + .07 * i)
            c.drawRect(sk.Rect.MakeXYWH(x, yy, w, h * (.012 + .006 * i)), fill(a))
        c.drawRect(sk.Rect.MakeXYWH(x, y + h * .9, w, h * .1), fill(b))
    elif k == 1:  # stage lights
        for i in range(5):
            px = x + w * (.12 + .19 * i)
            beam = sk.Path()
            beam.moveTo(px, y); beam.lineTo(px + w * .12, y + h); beam.lineTo(px - w * .12, y + h); beam.close()
            c.drawPath(beam, fill(YEL if i == 2 else WHT, (.5 if i == 2 else .13) * dim))
    elif k == 2:  # waveform
        rng = np.random.default_rng(5)
        n = 26
        for i in range(n):
            hh = h * (.12 + .6 * rng.random() * math.sin(math.pi * (i + .5) / n))
            c.drawRect(sk.Rect.MakeXYWH(x + w * (.06 + .88 * i / n), y + h / 2 - hh / 2, w * .02, hh),
                       fill(YEL if 9 <= i <= 13 else WHT, (.95 if 9 <= i <= 13 else .5) * dim))
    elif k == 3:  # skyline
        rng = np.random.default_rng(8)
        px = x
        while px < x + w:
            bw = w * rng.uniform(.05, .12); bh = h * rng.uniform(.25, .7)
            c.drawRect(sk.Rect.MakeXYWH(px, y + h - bh, bw - 3 * U, bh), fill(0x46464F, dim))
            px += bw
        c.drawCircle(x + w * .78, y + h * .26, h * .12, fill(YEL, dim))
    elif k == 4:  # rings
        for i in range(5):
            c.drawCircle(x + w * .5, y + h * .5, h * (.1 + .09 * i),
                         stroke(YEL if i == 1 else WHT, h * .025, (.95 if i == 1 else .35) * dim))
    else:         # diagonal bars
        for i in range(9):
            bar = sk.Path()
            px = x + w * (-.2 + .16 * i)
            bar.moveTo(px, y + h); bar.lineTo(px + w * .2, y); bar.lineTo(px + w * .27, y); bar.lineTo(px + w * .07, y + h)
            bar.close()
            c.drawPath(bar, fill(YEL if i == 4 else WHT, (.9 if i == 4 else .16) * dim))
    c.restore()


def grid_cells(r, cols=3, rows=2, gap=.035):
    g = r.width() * gap
    cw = (r.width() - g * (cols - 1)) / cols
    ch = cw * 9 / 16
    top = r.top() + (r.height() - (ch * rows + g * (rows - 1))) / 2
    return [sk.Rect.MakeXYWH(r.left() + (cw + g) * (i % cols), top + (ch + g) * (i // cols), cw, ch)
            for i in range(cols * rows)]


@functools.lru_cache(maxsize=None)
def tile(i, w, h):
    """A chapter thumbnail as a premultiplied RGBA tile for fx.stamp."""
    surf = sk.Surface(w, h)
    c = surf.getCanvas()
    c.clear(0x00000000)
    r = sk.Rect.MakeWH(w, h)
    picture(c, r, i)
    c.drawRect(sk.Rect.MakeXYWH(0, h * .74, w * .3, h * .26), fill(BLK, .85))
    c.drawPath(label("%02d" % (i + 1), h * .17, w * .045, h * .94, face="bk").path, fill(WHT))
    c.drawRect(sk.Rect.MakeLTRB(1, 1, w - 1, h - 1), stroke(0xFFFFFF, 2, .7))
    return surf.toarray(colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kPremul_AlphaType).copy()


def text_patch(run, color, pad):
    """A word as a padded premultiplied RGBA patch plus its top-left corner."""
    l, t, r, b = run.ink
    x0, y0 = int(l - pad), int(t - pad)
    w, h = int(r - l + 2 * pad) + 2, int(b - t + 2 * pad) + 2
    surf = sk.Surface(w, h)
    c = surf.getCanvas()
    c.clear(0)
    c.translate(-x0, -y0)
    c.drawPath(run.path, fill(color))
    return surf.toarray(colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kPremul_AlphaType).copy(), (x0, y0)


def over(a, patch, xy):
    a[..., :3] = fx.over(rgb(a), patch, xy)


# ---------------------------------------------------------------- shots
# Every shot takes the global time t and returns an RGBA frame. Ages are
# measured from beats, so a shot can be asked for frames before its cut.

def s_intro(t):
    a = new()
    wake = smooth(t / .9)
    ang = 1.1 * t ** 2.3
    with Cv(a) as c:
        backdrop(c, t, .03 * wake)
        if SQ:
            disc(c, W * .5, H * 1.02, H * .72, ang, a=wake, spec=.4 + wake)
        else:
            disc(c, W * .5, H * 1.5, H * 1.22, ang, a=wake, spec=.4 + wake)
        hud(c, t, "00 / INSERT DISC")
    words = (("YOUR VIDEO.", .45, B(2)), ("ON A DISC.", B(2), B(4) + 1))
    for text, t0, t1 in words:
        if t0 <= t < t1:
            run = T(text, "bk", .8, .12, .5, .36)
            patch, xy = text_patch(run, WHT, 60)
            over(a, fx.rack(patch, (t - t0) / .4, shift=(0, 26), sigma=9), xy)
    return a


def _feature_base(c, t, word, tag):
    backdrop(c, t)
    wall(c, word, t, rows=4 if not SQ else 5, alpha=.1, speed=.1)
    hud(c, t, tag)


def _beat_pulse(t, k0, k1):
    """Decaying pulse restarted on each beat between k0 and k1."""
    k = math.floor((t - B(0)) / .5)
    k = max(k0, min(k1, k))
    age = t - B(k)
    return math.exp(-max(0, age) / .09) if age >= 0 else 0.0, k


def s_menus(t, k0=4):
    a = new()
    pulse, k = _beat_pulse(t, k0, k0 + 3)
    r = screen_rect()
    with Cv(a) as c:
        _feature_base(c, t, "MENUS", "01 / MENUS")
        c.save()
        s = 1 + .03 * pulse
        c.translate(W / 2, r.centerY()); c.scale(s, s); c.translate(-W / 2, -r.centerY())
        picture(c, r, 5, dim=.5)
        c.drawRect(r, fill(BLK, .45))
        x, y, w, h = r.left(), r.top(), r.width(), r.height()
        c.drawPath(label("MAIN MENU", h * .1, x + w * .08, y + h * .2, face="bk", tr=-.01).path, fill(WHT))
        c.drawRect(sk.Rect.MakeXYWH(x + w * .08, y + h * .25, w * .2, h * .012), fill(YEL))
        items = ("PLAY ALL", "CHAPTERS", "SUBTITLES", "EXTRAS")
        sel = (k - k0) % 4
        for i, it in enumerate(items):
            yy = y + h * (.36 + .135 * i)
            row = sk.Rect.MakeXYWH(x + w * .08, yy, w * .46, h * .105)
            if i == sel:
                grow = 1 - .5 * pulse
                c.drawRect(sk.Rect.MakeXYWH(row.left(), row.top(), row.width() * grow, row.height()), fill(YEL))
                c.drawPath(label("▶", h * .05, row.right() + w * .03, yy + h * .072, face="bd").path, fill(YEL))
            c.drawPath(label(it, h * .066, x + w * .1, yy + h * .077, face="bd").path,
                       fill(BLK if i == sel else WHT, 1 if i == sel else .8))
        screen_frame(c, r, pulse)
        c.restore()
        text_in(c, T("MENUS.", "bi", .9, .17, .5, .835), WHT, t - B(k0), "slam")
        shock(c, W / 2, r.centerY(), t - B(k0))
    return a


def s_chapters(t, k0=8):
    a = new()
    pulse, k = _beat_pulse(t, k0, k0 + 3)
    r = screen_rect()
    cells = grid_cells(r)
    with Cv(a) as c:
        _feature_base(c, t, "CHAPTERS", "02 / CHAPTERS")
    base = rgb(a)
    rng = np.random.default_rng(21)
    for i, cell in enumerate(cells):
        t0 = B(k0) + .25 * i * (.5 if i < 2 else .58) - .03
        tw, th = int(cell.width()), int(cell.height())
        if t < t0:
            continue
        ang0 = rng.uniform(0, 2 * math.pi)

        def pos(tt, cell=cell, ang0=ang0, t0=t0):
            d = clamp(1 - (tt - t0) / .2) ** 3
            return np.array([cell.centerX() + math.cos(ang0) * d * W * .9,
                             cell.centerY() + math.sin(ang0) * d * H * .9]), d
        (px, py), d = pos(t)
        v = pos(t + .5 / FPS)[0] - pos(t - .5 / FPS)[0]
        base = fx.stamp(base, tile(i, tw, th), (px, py), scale=1 + .5 * d, angle=18 * d * (1 if i % 2 else -1),
                        travel=(float(v[0]), float(v[1])), shutter=.5)
    a[..., :3] = base
    with Cv(a) as c:
        sel = cells[min(5, int((t - B(k0)) / .25)) if t >= B(k0) + .8 else 0]
        if t >= B(k0) + .1:
            g = 8 * U + 10 * U * pulse
            c.drawRect(sk.Rect.MakeLTRB(sel.left() - g, sel.top() - g, sel.right() + g, sel.bottom() + g),
                       stroke(YEL, 7 * U))
        text_in(c, T("CHAPTERS.", "bi", .9, .17, .5, .835), WHT, t - B(k0), "stretch")
    return a


CAPTIONS = ("Once more,", "from the top.", "[ applause ]", "Once more!")


def s_subs(t, k0=12):
    a = new()
    pulse, k = _beat_pulse(t, k0, k0 + 3)
    r = screen_rect()
    with Cv(a) as c:
        _feature_base(c, t, "SUBTITLES", "03 / SUBTITLES")
        c.save()
        s = 1 + .03 * pulse
        c.translate(W / 2, r.centerY()); c.scale(s, s); c.translate(-W / 2, -r.centerY())
        picture(c, r, 0)
        x, y, w, h = r.left(), r.top(), r.width(), r.height()
        cap = label(CAPTIONS[(k - k0) % 4], h * .095, W / 2, y + h * .9, face="bd", align=.5)
        l, tp, rr, b = cap.ink
        px = h * .04
        c.drawRect(sk.Rect.MakeLTRB(l - px, y + h * .805, rr + px, y + h * .945), fill(BLK, .88))
        c.drawPath(cap.path, fill(WHT if (k - k0) % 4 != 2 else YEL))
        cc = sk.Rect.MakeXYWH(x + w * .86, y + h * .06, w * .1, h * .11)
        c.drawRoundRect(cc, 6 * U, 6 * U, fill(YEL))
        c.drawPath(label("CC", h * .075, cc.centerX(), cc.bottom() - h * .028, face="bk", align=.5).path, fill(BLK))
        screen_frame(c, r, pulse)
        c.restore()
        text_in(c, T("SUBTITLES.", "bi", .9, .17, .5, .835), WHT, t - B(k0), "skid")
    return a


def _format(t, k0, word, tag, light):
    a = new(YEL if light else BG)
    ink = BLK if light else WHT
    age = t - B(k0)
    ang = 9 * t
    with Cv(a) as c:
        if light:
            wall(c, word, t, rows=5, alpha=.16, speed=.5, color=BLK, sw=2.5)
            disc(c, W * .5, H * .5, H * .62, ang, a=.9, body=(0xFF101012, 0xFF1A1A1E, 0xFF0C0C0E, 0xFF202026), spec=.5)
        else:
            backdrop(c, t)
            disc(c, W * .5, H * .5, H * .62, ang, spec=1.3)
            streaks(c, t, W / 2, H / 2, a=.6)
        shock(c, W / 2, H / 2, age, BLK if light else YEL, .45, 1.2)
        run = T(word, "bi", .9, .34, .5, .5)
        a2 = t - B(k0 + 1)
        shock(c, W / 2, H / 2, a2, BLK if light else YEL, .4, 1.0)
        c.save()
        if a2 >= 0:
            s2 = 1 + .09 * math.exp(-a2 / .07)
            c.translate(W / 2, H / 2); c.scale(s2, s2); c.translate(-W / 2, -H / 2)
        text_in(c, run, WHT if light else WHT, age, "slam", outline=(BLK, 26 * U))
        c.restore()
        l, tp, r, b = run.ink
        bar = ease(age / .18) if age >= 0 else 0
        c.drawRect(sk.Rect.MakeXYWH(l, b + 34 * U, (r - l) * bar, 16 * U), fill(BLK if light else YEL))
        hud(c, t, tag, light)
    return a


def s_dvd(t):
    return _format(t, 18, "DVD", "04 / DVD", False)


def s_bluray(t):
    return _format(t, 20, "BLU-RAY", "05 / BLU-RAY", True)


def progress(t):
    """Burn progress: steps on each half beat from beat 22, complete on beat 28."""
    x = (t - B(22)) / (B(28) - B(22))
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    n = 12
    i = math.floor(x * n)
    return (i + ease((x * n - i) / .45)) / n


def ring(c, cx, cy, R, p, w):
    c.drawCircle(cx, cy, R, stroke(0xFFFFFF, w * .35, .18))
    for i in range(60):
        an = math.radians(-90 + i * 6)
        r0 = R + w * 1.1; r1 = r0 + (w * 1.2 if i % 5 == 0 else w * .6)
        c.drawLine(cx + math.cos(an) * r0, cy + math.sin(an) * r0, cx + math.cos(an) * r1, cy + math.sin(an) * r1,
                   stroke(YEL if i / 60 <= p else WHT, 2 * U, .9 if i / 60 <= p else .25))
    arc = sk.Path()
    arc.addArc(sk.Rect.MakeLTRB(cx - R, cy - R, cx + R, cy + R), -90, max(.01, 359.99 * p))
    c.drawPath(arc, stroke(YEL, w))


def s_build(t):
    a = new()
    p = progress(t)
    cy = H * .47
    R = H * .3
    words = ((22, "BUILD.", "slam"), (24, "ISO.", "tall"), (25, "DISC FOLDER.", "stretch"))
    cur = [w for w in words if t >= B(w[0])]
    with Cv(a) as c:
        backdrop(c, t)
        streaks(c, t, W / 2, cy, a=.35, speed=1.4)
        disc(c, W / 2, cy, R, 14 * t, spec=1.2)
        ring(c, W / 2, cy, R * 1.13, p, 16 * U)
        if cur:
            k, word, kind = cur[-1]
            text_in(c, T(word, "bi", .92, .26, .5, .47), WHT, t - B(k), kind, outline=(BLK, 24 * U))
        pct = label("%3d%%" % round(p * 100), 64 * U, W / 2, H * .93, align=.5)
        c.drawPath(pct.path, fill(YEL))
        hud(c, t, "06 / BUILD")
    return a


def s_burn(t):
    a = new()
    p = progress(t)
    done = t >= B(28)
    cx, cy, R = W * .5, -H * .42, H * 1.12
    hit = (W * .5, cy + R * .93)
    ang = 16 * t
    with Cv(a) as c:
        backdrop(c, t)
        disc(c, cx, cy, R, ang, spec=1.5)
        tr = sk.Path()
        rr = R * .93
        tr.addArc(sk.Rect.MakeLTRB(cx - rr, cy - rr, cx + rr, cy + rr), 90 - 60 * p - (0 if not done else 60), 120 * p + (0 if not done else 120))
        c.drawPath(tr, stroke(YEL, 9 * U))
        if not done:
            c.drawLine(hit[0], H, hit[0], hit[1], stroke(YEL, 5 * U, .9))
            c.drawLine(hit[0], H, hit[0], hit[1], stroke(WHT, 1.5 * U, 1))
            rng = np.random.default_rng(4)
            for i in range(70):
                ph, an, sp = rng.random(), rng.uniform(math.pi * .08, math.pi * .92), rng.uniform(.5, 1.5)
                life = ((t * 2.6 + ph) % 1)
                d = H * .55 * sp * life
                sx = hit[0] + math.cos(an) * d * (1 if i % 2 else -1) * .9
                sy = hit[1] + math.sin(an) * d * .55 + H * .35 * life * life
                ex = sx - math.cos(an) * 26 * U * (1 if i % 2 else -1) * (1 - life)
                ey = sy - (math.sin(an) * .55 - 1.2 * life) * 26 * U * (1 - life)
                c.drawLine(sx, sy, ex, ey, stroke(YEL if i % 3 else WHT, 3 * U, (1 - life) ** 1.2,
                                                  sk.Paint.kRound_Cap))
        k = 28 if done else 26
        text_in(c, T("DONE." if done else "BURN.", "bi", .9, .3, .5, .33), YEL if done else WHT, t - B(k),
                "slam", outline=(BLK, 26 * U))
        shock(c, hit[0], hit[1], t - B(k), YEL, .45, 1.1)
        c.drawPath(label("%d%%" % round(p * 100), 64 * U, W / 2 + 36 * U, H * .93).path, fill(YEL))
        hud(c, t, "07 / BURN")
    if not done:
        em = np.zeros((H, W), np.float32)
        cv.circle(em, (int(hit[0]), int(hit[1])), int(16 * U), 1.0, -1, cv.LINE_AA)
        flick = .75 + .25 * math.sin(t * 90)
        a[..., :3] = fx.spill(rgb(a), em, (255, 200, 40), radius=int(70 * U), gain=1.3 * flick)
    return a


def s_mac(t):
    a = new(0xFF060607)
    age = (t - B(29)) * 3.2
    with Cv(a) as c:
        backdrop(c, t, .035)
        wall(c, "MAC", t, rows=4, alpha=.07, speed=.06)
        ww = min(.8 * W, .56 * H * 16 / 10)
        wh = ww * 10 / 16
        r = sk.Rect.MakeXYWH(W / 2 - ww / 2, .41 * H - wh / 2, ww, wh)
        win = sk.Path()
        win.addRoundRect(r, 22 * U, 22 * U)
        pm = sk.PathMeasure(win, False)
        seg = sk.Path()
        pm.getSegment(0, pm.getLength() * ease(age / .7), seg, True)
        c.drawPath(seg, stroke(WHT, 4 * U, 1, sk.Paint.kRound_Cap))
        bar = r.top() + wh * .11
        c.drawLine(r.left(), bar, r.left() + ww * ease((age - .15) / .5), bar, stroke(WHT, 2 * U, .5))
        for i in range(3):
            if age > .2 + .08 * i:
                c.drawCircle(r.left() + wh * (.07 + .065 * i), r.top() + wh * .055, wh * .02,
                             fill(YEL if i == 0 else WHT, 1 if i == 0 else .6))
        s = ease((age - .25) / .35)
        if s > 0:
            mark(c, W / 2, r.top() + wh * .56, wh * .56 * (.6 + .4 * s), YEL, spin=-120 * (1 - s), a=s)
        tr = round(.5 * (1 - ease(age / .9)) / .01) * .01
        if age >= 0:
            run = T("ON YOUR MAC.", "bk", .9, .125, .5, .85, tr=tr - .01)
            c.drawPath(run.path, fill(WHT, clamp(age / .1)))
        hud(c, t, "08 / MAC")
    return a


def s_native(t):
    a = new()
    seq = ((32, "2.0", "slam", YEL, .5), (33, "NATIVE.", "stretch", WHT, .3), (34, "NO PYTHON INSIDE.", "wipe", WHT, .2))
    cur = [w for w in seq if t >= B(w[0])]
    with Cv(a) as c:
        backdrop(c, t)
        if cur:
            k, word, kind, color, mh = cur[-1]
            wall(c, word.rstrip("."), t, rows=5, alpha=.14, speed=.35)
            c.drawRect(sk.Rect.MakeXYWH(0, H * (.5 - mh * .5 - .08), W, H * (mh + .16)), fill(BG, .82))
            text_in(c, T(word, "bi", .88, mh, .5, .5), color, t - B(k), kind)
            shock(c, W / 2, H / 2, t - B(k), YEL, .4, 1.0)
        hud(c, t, "09 / 2.0")
    return a


# Measured per-step times, Python 1.x -> Rust 2.0, same input, byte-identical output
# (Linux x86_64, 4-core Xeon 2.1 GHz). Never a total or a whole-build figure.
SPEED = ((32, "13.7×", "BLU-RAY SUBTITLES", "10.94 s → 0.80 s", "slam"),
         (33, "9.8×", "BLU-RAY MENUS", "1.24 s → 0.13 s", "stretch"),
         (34, "3.6×", "DVD TITLE SET", "0.82 s → 0.23 s", "tall"),
         (35, "1.5×", "DVD CLOSED CAPTIONS", "8.2 s → 5.3 s", "slam"))
FOOT = ("Rust 2.0 vs Python 1.x, per disc-writing step, same files.",
        "Video encoding (ffmpeg) not included.", "2.0 in development.")


def footnote(c):
    lines = (FOOT[0], FOOT[1] + " " + FOOT[2]) if not SQ else FOOT
    size = (40 if not SQ else 34) * U
    lh = size * 1.4
    y0 = H * .915 - lh * (len(lines) - 1)
    c.drawRect(sk.Rect.MakeLTRB(0, y0 - lh * 1.15, W, H), fill(0x050506, .92))
    c.drawRect(sk.Rect.MakeLTRB(0, y0 - lh * 1.15, W, y0 - lh * 1.15 + 3 * U), fill(YEL))
    for i, ln in enumerate(lines):
        c.drawPath(label(ln, size, W / 2, y0 + i * lh, face="md", align=.5).path, fill(0xF0F0EA))


def s_speed(t):
    """2.0, then four measured per-step speed-ups, one per beat, over one footnote."""
    a = new()
    cur = [w for w in SPEED if t >= B(w[0])]
    with Cv(a) as c:
        backdrop(c, t)
        if not cur:
            py = T("PYTHON", "bi", .84, .3, .5, .4)
            ru = T("RUST", "bi", .84, .3, .5, .4)
            l, tp, r, bt = py.ink
            if t < B(31):
                # 1.x: the old word lands, then tears into slices before the beat
                age = t - B(30)
                g = clamp((t - B(30.5)) / .5)
                wall(c, "PYTHON", t, rows=5, alpha=.1, speed=.3)
                c.drawRect(sk.Rect.MakeXYWH(0, H * .16, W, H * .6), fill(BG, .8))
                if g <= 0:
                    text_in(c, py, WHT, age, "slam")
                else:
                    rng = np.random.default_rng(77)
                    n = 11
                    for i in range(n):
                        y0 = tp - 4 + (bt - tp + 8) * i / n
                        dx = rng.uniform(-1, 1) * (g ** 1.6) * W * .34 + rng.uniform(-1, 1) * 14 * U * math.sin(t * 70 + i)
                        c.save()
                        c.clipRect(sk.Rect.MakeLTRB(-W, y0, 2 * W, y0 + (bt - tp + 8) / n + 1))
                        c.translate(dx, 0)
                        c.drawPath(py.path, fill(WHT, 1 - .55 * g) if i % 3 else stroke(WHT, 3 * U, 1 - .3 * g))
                        c.restore()
                if age >= .08:
                    c.drawPath(label("ONCEMORE 1.x", 46 * U, W / 2, H * .7, face="bd", align=.5, tr=.06).path,
                               fill(WHT, 1 - .6 * g))
            else:
                # 2.0: the new word slams into the same place; the old letters fly off
                age = t - B(31)
                wall(c, "RUST", t, rows=5, alpha=.13, speed=.3)
                c.drawRect(sk.Rect.MakeXYWH(0, H * .16, W, H * .6), fill(BG, .8))
                if age < .3:
                    p = age / .3
                    for j, cl in enumerate(py.clusters):
                        gx, gy = cl.anchor(.5, .5)
                        vx, vy = gx - W / 2, gy - H * .4 + (j % 2 - .5) * H * .5
                        c.save()
                        c.translate(vx * p * 2.2, vy * p * 2.2)
                        c.rotate((j - 2.5) * 40 * p, gx, gy)
                        c.drawPath(cl.path, stroke(WHT, 3 * U, (1 - p) ** 1.3))
                        c.restore()
                text_in(c, ru, YEL, age, "slam")
                shock(c, W / 2, H * .4, age, YEL, .4, 1.0)
                if age >= .08:
                    c.drawPath(label("ONCEMORE 2.0", 46 * U, W / 2, H * .7, face="bd", align=.5, tr=.06).path,
                               fill(WHT))
        else:
            k, num, name, times, kind = cur[-1]
            age = t - B(k)
            wall(c, num, t, rows=5, alpha=.1, speed=.3)
            c.drawRect(sk.Rect.MakeXYWH(0, H * .1, W, H * .68), fill(BG, .84))
            c.drawPath(label("PYTHON 1.x → RUST 2.0 · PER STEP", 30 * U, W / 2, H * .155, align=.5).path,
                       fill(YEL))
            text_in(c, T(num, "bi", .84, .3, .5, .4), YEL if k == 32 else WHT, age, kind)
            shock(c, W / 2, H * .4, age, YEL, .35, .9)
            if k == 32 and age >= .06:
                c.drawPath(label("UP TO", 40 * U, W / 2, H * .225, face="bd", align=.5, tr=.08).path, fill(WHT))
            c.drawPath(label("FASTER: " + name if k == 32 else name, 48 * U, W / 2, H * .665, face="bd", align=.5,
                             tr=.02).path, fill(WHT))
            c.drawPath(label(times, 36 * U, W / 2, H * .735, align=.5).path, fill(YEL))
        if t >= B(31):
            footnote(c)
        hud(c, t, "09 / PYTHON → RUST", bottom=t < B(31))
    return a


RECAP = ("MENUS", "CHAPTERS", "SUBTITLES", "CAPTIONS", "DVD", "BLU-RAY", "ISO", "BURN")
RECAP_F = [5 + 15 * 36 + round(7.5 * i) for i in range(9)]


def s_recap(t):
    f = int(round(t * FPS))
    i = max(0, min(7, sum(1 for x in RECAP_F[1:] if f >= x)))
    light = i in (2, 5)
    age = t - RECAP_F[i] / FPS
    word = RECAP[i]
    a = new(YEL if light else BG)
    ink = BLK if light else WHT
    with Cv(a) as c:
        rows = 5 if not SQ else 7
        wall(c, word, t, rows=rows, alpha=.5 if light else .32, speed=.9, angle=(-9, 6, -4, 8)[i % 4],
             color=ink, sw=3)
        run = T(word, "bi", .92, .36, .5, .5)
        l, tp, r, b = run.ink
        pad = 40 * U
        c.save()
        c.rotate((-3, 2.5, -2, 3)[i % 4], W / 2, H / 2)
        c.drawRect(sk.Rect.MakeLTRB(-W, tp - pad, 2 * W, b + pad), fill(YEL if light else BG))
        c.drawRect(sk.Rect.MakeLTRB(-W, tp - pad - 10 * U, 2 * W, tp - pad), fill(ink if light else YEL))
        c.drawRect(sk.Rect.MakeLTRB(-W, b + pad, 2 * W, b + pad + 10 * U), fill(ink if light else YEL))
        text_in(c, run, ink, age * 2.4, ("slam", "stretch", "tall", "skid")[i % 4])
        c.restore()
        hud(c, t, "%02d / %s" % (10 + i, word), light)
    return a


def s_marquee(t):
    a = new()
    age = t - B(40)
    sp = 1.5 * math.exp(-max(0, age) / .9) + .25
    rows = 3 if not SQ else 5
    with Cv(a) as c:
        disc(c, W / 2, H / 2, H * .7, 6 * t, a=.55)
        run, wd, rh = _wall_line("DVD & BLU-RAY AUTHORING  —", "bi", rows)
        c.save()
        c.rotate(-7, W / 2, H / 2)
        travel = .9 * (1 - math.exp(-max(0, age) / .9)) * 1.5 + .25 * max(0, age)
        for r in range(rows):
            y = H / 2 + (r - (rows - 1) / 2) * rh
            d = 1 if r % 2 else -1
            off = (travel * W * d + r * 311.0) % wd
            x = -W * .4 - wd + off
            mid = r == rows // 2
            while x < W * 1.4:
                c.save(); c.translate(x, y)
                c.drawPath(run.path, fill(YEL) if mid else stroke(WHT, 3 * U, .7))
                c.restore()
                x += wd
        c.restore()
        hud(c, t, "18 / AUTHORING")
    k = int(sp * 34 * U)
    if k > 2:
        a[..., :3] = cv.blur(rgb(a), (k | 1, 1))
    return a


def s_verbs(t):
    a = new()
    seq = ((43, "AUTHOR.", .24), (44, "BUILD.", .5), (45, "BURN.", .76))
    with Cv(a) as c:
        backdrop(c, t)
        streaks(c, t, W / 2, H / 2, a=.3, speed=1.8)
        live = [s for s in seq if t >= B(s[0])]
        for k, word, y in live:
            last = (k, word, y) == live[-1]
            text_in(c, T(word, "bi", .84, .2, .5, y), YEL if last else WHT, t - B(k), "slam")
        if live:
            shock(c, W / 2, H * live[-1][2], t - B(live[-1][0]), YEL, .35, .9)
        hud(c, t, "19 / GO")
    return a


def s_once(t):
    a = new()
    whole = T("ONCE MORE", "bk", .9, .3, .5, .5, -.03)
    with Cv(a) as c:
        backdrop(c, t)
        disc(c, W / 2, H / 2, H * .66, 20 * t, a=.5, spec=1.4)
        streaks(c, t, W / 2, H / 2, a=.5, speed=3)
        c.drawRect(sk.Rect.MakeXYWH(0, H * .3, W, H * .4), fill(BG, .7))
        text_in(c, whole.select("ONCE"), WHT, t - B(46), "slam")
        text_in(c, whole.select("MORE"), YEL, t - B(47), "slam")
        shock(c, W / 2, H / 2, t - B(47), YEL, .4, 1.1)
        hud(c, t, "20 / ONCE MORE")
    return a


@functools.lru_cache(maxsize=None)
def end_lines():
    one = kt.title(FACES["md"], "DVD & Blu-ray authoring for the Mac", size=52 if SQ else 66,
                   frame=(W, H), center=(.5, .65))
    two = kt.title(FACES["md"], "2.0 — rewritten in Rust", size=36 if SQ else 42,
                   frame=(W, H), center=(.5, .75))
    return (kt.Phrase(one, ["DVD & Blu-ray", "authoring", "for the Mac"]), two)


def s_logo(t):
    a = new()
    age = t - B(48)
    settle = clamp((t - B(48)) / (B(53) - B(48)))
    lw = W * (.84 if SQ else .6)
    cy = H * .42
    word, wb = brand()
    s = lw / (wb.right() - 10.5)
    mx = W / 2 - (10.5 + wb.right()) / 2 * s + 50 * s
    with Cv(a) as c:
        backdrop(c, t, .04)
        disc(c, mx, cy, H * (1.0 - .1 * ease(age / 2)), 5 * math.log1p(max(0, age) * 2.2) if age < 2.5 else 5 * math.log1p(5.5),
             a=.22 * (1 - .45 * settle), marks=False)
        shock(c, mx, cy, age, YEL, .5, 1.3)
        shock(c, mx, cy, age - .08, WHT, .5, .9)
        d = clamp(1 - age / .13) ** 2
        sheen = pulse = 0.0
        for k in (49, 50, 51, 52):
            ak = t - B(k)
            if 0 <= ak < .4:
                pulse = math.exp(-ak / .08)
                if k in (49, 51):
                    sheen = smooth(ak / .36)
        lockup(c, W / 2, cy, lw, word_reveal=ease((age - .05) / .28), mark_scale=1 + 2.2 * d + .07 * pulse,
               mark_spin=-200 * d, sheen=sheen)
        phrase, two = end_lines()
        for g in phrase.read((t - B(50)) * 60, [0, 9, 18], half=2.4, offset=(0, 16)):
            g.draw(c, WHT, start_color=col(0x8A8A92))
        if t >= B(52):
            a2 = clamp((t - B(52)) / .2)
            c.drawPath(two.path, fill(0xB9B9C0, a2))
            c.drawPath(two.select("2.0").path, fill(YEL, a2))
    glow = max(0, math.exp(-max(0, age) / .5)) if age >= 0 else 0
    if glow > .02:
        em = np.zeros((H, W), np.float32)
        cv.circle(em, (int(mx), int(cy)), int(33 * s), 1.0, int(13 * s), cv.LINE_AA)
        a[..., :3] = fx.spill(rgb(a), em, (255, 212, 0), radius=int(90 * U), gain=1.1 * glow)
    return a


def s_stutter(t):
    """One beat of quick replays of the three features, then the screen collapses."""
    f = int(round(t * FPS)) - (5 + 15 * 16)
    cuts = [0, 4, 8, 11, 14, 17, 19, 21, 23, 25, 27]
    i = sum(1 for x in cuts if f >= x) - 1
    src = ((s_menus, B(5) + .2), (s_chapters, B(11) + .2), (s_subs, B(13) + .2))[i % 3]
    return src[0](src[1] + (f - cuts[i]) / FPS)


SHOTS = [  # start beat (None = 0 s), shot
    (None, s_intro), (4, s_menus), (8, s_chapters), (12, s_subs), (16, s_stutter), (18, s_dvd),
    (20, s_bluray), (22, s_build), (26, s_burn), (29, s_mac), (30, s_speed), (36, s_recap),
    (40, s_marquee), (43, s_verbs), (46, s_once), (48, s_logo),
]
STARTS = [0.0 if k is None else B(k) for k, _ in SHOTS]

# cut beat -> (kind, frames before, frames after)
TRANS = {
    4: ("bands_x", 4, 2), 8: ("coarse", 3, 3), 12: ("bands_y", 4, 2), 22: ("split", 3, 4),
    26: ("coarse", 3, 3), 40: ("bands_x", 3, 2),
}

# beat -> (punch, flash)
HITS = {4: (.8, .45), 5: (.25, 0), 6: (.25, 0), 7: (.25, 0), 8: (.8, .3), 9: (.25, 0), 10: (.25, 0),
        11: (.25, 0), 12: (.8, .3), 13: (.3, 0), 14: (.3, 0), 15: (.3, 0),
        18: (1.4, .9), 19: (.35, 0), 20: (1.2, .55), 21: (.35, 0), 22: (1.0, .35), 23: (.3, 0),
        24: (.8, .2), 25: (.8, .2), 26: (1.1, .4), 27: (.4, 0), 28: (1.2, .8),
        29: (.7, .15), 30: (.9, .2), 31: (1.3, .55), 32: (.8, .2), 33: (.6, 0), 34: (.6, 0), 35: (.6, 0),
        36: (1.4, .85), 36.5: (.6, 0), 37: (.7, .1), 37.5: (.6, 0), 38: (.7, .1), 38.5: (.6, 0), 39: (.7, .1),
        39.5: (.6, 0), 40: (1.0, .3), 41: (.3, 0), 42: (.3, 0), 43: (1.0, .25), 44: (1.0, .25), 45: (1.0, .25),
        46: (1.2, .35), 47: (1.2, .35), 48: (1.6, 1.0), 49: (.12, 0), 50: (.2, 0), 51: (.08, 0), 52: (.12, 0)}
GLITCH = [B(8) - .1, B(12) - .1, B(16), B(16) + .27, B(16) + .57, B(17) + .1, B(17) + .4, B(22) - .07,
          B(26) - .1, B(28), B(30.5), B(30.5) + .2, B(30.5) + .37, B(31), B(36), B(38), B(40) - .07, B(43), B(46), B(48)]
COLLAPSE = [(B(18) - 3 / FPS, B(18)), (B(29) - 3 / FPS, B(29)), (B(36) - 3 / FPS, B(36))]


def shot_at(t):
    i = max(j for j, s in enumerate(STARTS) if t >= s - 1e-6)
    return i


def picture_at(t):
    f = int(round(t * FPS))
    for k, (kind, fb, fa) in TRANS.items():
        f0 = 5 + 15 * k
        if f0 - fb <= f < f0 + fa:
            j = STARTS.index(B(k))
            A = rgb(SHOTS[j - 1][1](t))
            Bn = rgb(SHOTS[j][1](t))
            p = (f - (f0 - fb) + .5) / (fb + fa)
            if kind == "bands_x":
                cuts = [int(H * v) for v in (.18, .36, .5, .68, .84)]
                out = fx.bands(A, Bn, p, cuts=cuts, order=[.5, 0, .8, .2, 1, .4], lag=.4, blur=int(90 * U),
                               direction=[1, -1, 1, -1, 1, -1])
            elif kind == "bands_y":
                cuts = [int(W * v) for v in (.14, .3, .46, .6, .76, .9)]
                out = fx.bands(A, Bn, p, cuts=cuts, order=[0, .6, .2, 1, .4, .8, .1], lag=.4, blur=int(70 * U),
                               axis="y", direction=[1, -1, 1, -1, 1, -1, 1])
            elif kind == "coarse":
                out = fx.coarse_cut(A, Bn, p, cell=64, origin=(W // 2, H // 2), peak=fb / (fb + fa))
            else:
                out = fx.split(A, Bn, p, pivot=.5, axis="x", bend=.3, roll=.3)
            return out
    return rgb(SHOTS[shot_at(t)][1](t))


# ---------------------------------------------------------------- finishing

def env(t, tau, which):
    v = 0.0
    for k, hv in HITS.items():
        age = t - B(k)
        if 0 <= age < tau * 7:
            v += hv[which] * math.exp(-age / tau)
    return v


_LG = {}


def leak(t, level):
    if level <= .003:
        return None
    w, h = W // 12, H // 12
    if (w, h) not in _LG:
        _LG[(w, h)] = np.mgrid[0:h, 0:w].astype(np.float32)
    yy, xx = _LG[(w, h)]
    out = np.zeros((h, w, 3), np.float32)
    for (px, py, rad, colr, ph) in ((.0, .05, .4, (255, 200, 30), 0), (1.0, 1.0, .42, (255, 170, 20), 2.1),
                                    (.95, .0, .26, (255, 225, 110), 4.0)):
        x0 = (px + .07 * math.sin(t * .9 + ph)) * w
        y0 = (py + .07 * math.cos(t * .7 + ph)) * h
        g = np.exp(-((xx - x0) ** 2 + (yy - y0) ** 2) / (2 * (rad * w * .5) ** 2))
        out += g[..., None] * np.array(colr, np.float32)
    return cv.resize(out * level * .7, (W, H), interpolation=cv.INTER_LINEAR)


_VIG = {}


def vignette():
    if (W, H) not in _VIG:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = ((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2
        _VIG[(W, H)] = (1 - .34 * np.clip(d - .25, 0, 2) ** 1.2).clip(.45, 1)[..., None].astype(np.float32)
    return _VIG[(W, H)]


def finish(img, t, f):
    rng = np.random.default_rng(1000 + f)
    hold = t >= B(53) + .2          # the end card rests
    tl = min(t, B(53) + .2)
    punch = 0 if hold else env(t, .075, 0)
    flash = 0 if hold else env(t, .07, 1)
    # collapse of the picture before a drop (the old tube switching off)
    for t0, t1 in COLLAPSE:
        if t0 <= t < t1:
            p = (t - t0) / (t1 - t0)
            sy = max(.006, (1 - p) ** 2.2)
            sx = 1.0 if p < .6 else max(.05, 1 - (p - .6) / .4)
            small = cv.resize(img, (max(2, int(W * sx)), max(2, int(H * sy))), interpolation=cv.INTER_AREA)
            small = np.clip(small.astype(np.float32) * (1 + 2.5 * p) + 60 * p, 0, 255).astype(np.uint8)
            img = np.zeros_like(img)
            y0 = (H - small.shape[0]) // 2; x0 = (W - small.shape[1]) // 2
            img[y0:y0 + small.shape[0], x0:x0 + small.shape[1]] = small
    # zoom punch and shake
    if punch > .02:
        s = 1 + .05 * min(punch, 1.6)
        dx, dy = rng.normal(0, 9 * U * punch, 2)
        M = np.array([[s, 0, W / 2 * (1 - s) + dx], [0, s, H / 2 * (1 - s) + dy]], np.float32)
        img = cv.warpAffine(img, M, (W, H), flags=cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT)
    # glitch: displaced slices for three frames
    g = [gt for gt in GLITCH if 0 <= t - gt < 3.2 / FPS]
    if g:
        grng = np.random.default_rng(int(g[0] * 1000) + f)
        img = img.copy()
        for _ in range(7):
            y0 = int(grng.integers(0, H - 20)); hh = int(grng.integers(int(8 * U), int(90 * U)))
            sh = int(grng.integers(-int(160 * U), int(160 * U)))
            img[y0:y0 + hh] = np.roll(img[y0:y0 + hh], sh, axis=1)
        y0 = int(grng.integers(0, H - 60))
        img[y0:y0 + int(14 * U)] = (255, 212, 0)
    # colour split, strongest on a hit
    k = int(round((14 * punch + (6 if g else 0)) * U))
    if k >= 1:
        out = img.copy()
        out[:, k:, 0] = img[:, :-k, 0]
        out[:, :-k, 2] = img[:, k:, 2]
        img = out
    x = img.astype(np.float32)
    # bloom
    q = cv.resize(x, (W // 4, H // 4), interpolation=cv.INTER_AREA)
    q = np.clip(q - 150, 0, None)
    q = cv.GaussianBlur(q, (0, 0), 10 * U)
    x += cv.resize(q, (W, H), interpolation=cv.INTER_LINEAR) * .9
    # light leaks, by section
    if t < B(4):
        lv = .25 * smooth(t / 1.5)
    elif t < B(18):
        lv = .3
    elif t < B(29):
        lv = .5
    elif t < B(32):
        lv = .08
    elif t < B(36):
        lv = .25
    elif t < B(48):
        lv = .55
    else:
        lv = .5 - .3 * clamp((t - B(48)) / 2.5)
    lk = leak(tl, lv * (1 + .6 * min(punch, 1)))
    if lk is not None:
        x += lk
    if flash > .01:
        x += (255 - x) * min(.92, flash)
    x *= vignette()
    # grain and faint scan lines
    n = rng.normal(0, 3.6, (H // 2, W // 2, 1)).astype(np.float32)
    x += cv.resize(n, (W, H), interpolation=cv.INTER_NEAREST)[..., None]
    x[1::3] *= .96
    if t > 29.7:
        x *= clamp((30 - t) / .3)
    return np.clip(x, 0, 255).astype(np.uint8)


def frame(f):
    t = f / FPS
    return finish(picture_at(t), t, f)


def setup(layout):
    global W, H, U, SQ
    SQ = layout == "square"
    W, H = (1080, 1080) if SQ else (1920, 1080)
    U = min(W, H) / 1080


def _work(args):
    layout, f = args
    if W == 0:
        setup(layout)
        cv.setNumThreads(1)
    return frame(f).tobytes()


def main():
    layout = sys.argv[1]
    setup(layout)
    if sys.argv[2] == "--still":
        for ts, out in zip(sys.argv[3::2], sys.argv[4::2]):
            f = int(round(float(ts) * FPS))
            cv.imwrite(out, cv.cvtColor(frame(f), cv.COLOR_RGB2BGR))
        return
    out = sys.argv[2]
    import multiprocessing as mp
    enc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "15", "-pix_fmt", "yuv420p",
         "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709",
         "-color_trc", "bt709", "-color_range", "tv", "-r", str(FPS), out], stdin=subprocess.PIPE)
    with mp.Pool(4) as pool:
        for i, buf in enumerate(pool.imap(_work, [(layout, f) for f in range(TOTAL)], chunksize=3)):
            enc.stdin.write(buf)
            if i % 150 == 0:
                print("frame", i, flush=True)
    enc.stdin.close()
    enc.wait()


if __name__ == "__main__":
    main()
