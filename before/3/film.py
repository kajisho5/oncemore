#!/usr/bin/env python
"""oncemore teaser, attack-VTR cut. Pure motion graphics (no app captures).

  python film.py wide|square OUT.mp4            render the silent picture
  python film.py wide|square --still T OUT.png  one frame at T seconds

Renderer: Skia + NumPy/OpenCV. Type is shaped with the Cinetic Studio
lettering/kinetic tools; transitions and light use its fx compositor.
Timing: 30 fps, 149.9 BPM, beat k lands on frame 12 k; 1556 frames (51.87 s).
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
TOTAL = 1556
W = H = 0
U = 1.0
SQ = False

BG = 0xFF09090B
YEL = 0xFFFFD400
WHT = 0xFFF5F4EE
BLK = 0xFF050506


def B(k):
    """Time of beat k in seconds (frame 12 k)."""
    return 12 * k / FPS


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
# Beat k = frame 12 k (149.9 BPM). Measured attacks: bass in 6.43 s (beat 16),
# first drop 12.82 s (32), big hit 16.01 s (40), lift 19.21 s (48), main drop
# 25.61 s (64), second lift 38.4 s (96), music cut 45.21 s (113), final hit 47.63 s.

BEAT = .4
ORG = 0xFFFF5A12            # heat on the old word
HIT_F = 1429                # final impact, frame
T_HIT = HIT_F / FPS


def _beat_pulse(t, k0, k1):
    """Decaying pulse restarted on each beat between k0 and k1."""
    k = math.floor(t / BEAT + 1e-6)
    k = max(k0, min(k1, k))
    age = t - B(k)
    return (math.exp(-max(0, age) / .08) if age >= 0 else 0.0), k


def s_intro(t):
    a = new()
    ang = 1.6 * t ** 1.8
    with Cv(a) as c:
        backdrop(c, t, .04)
        if SQ:
            disc(c, W * .5, H * 1.02, H * .72, ang, spec=1.2)
        else:
            disc(c, W * .5, H * 1.5, H * 1.22, ang, spec=1.2)
        streaks(c, t, W / 2, H * (1.02 if SQ else 1.5), a=.25 * clamp(t / 2), speed=1.2)
        if t < B(4):
            text_in(c, T("YOUR VIDEO.", "bk", .8, .13, .5, .36), WHT, t, "slam")
        else:
            text_in(c, T("ON A DISC.", "bk", .8, .13, .5, .36), YEL, t - B(4), "stretch")
        shock(c, W / 2, H * .36, t - B(4), YEL, .4, 1.0)
        hud(c, t, "00 / INSERT DISC")
    return a


def _feature_base(c, t, word, tag):
    backdrop(c, t)
    wall(c, word, t, rows=4 if not SQ else 5, alpha=.1, speed=.14)
    hud(c, t, tag)


def s_menus(t, k0=8):
    a = new()
    pulse, k = _beat_pulse(t, k0, k0 + 1)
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
        sel = int(max(0, t - B(k0)) / (BEAT / 2)) % 4
        for i, it in enumerate(items):
            yy = y + h * (.36 + .135 * i)
            row = sk.Rect.MakeXYWH(x + w * .08, yy, w * .46, h * .105)
            if i == sel:
                c.drawRect(row, fill(YEL))
                c.drawPath(label("▶", h * .05, row.right() + w * .03, yy + h * .072, face="bd").path, fill(YEL))
            c.drawPath(label(it, h * .066, x + w * .1, yy + h * .077, face="bd").path,
                       fill(BLK if i == sel else WHT, 1 if i == sel else .8))
        screen_frame(c, r, pulse)
        c.restore()
        text_in(c, T("MENUS.", "bi", .9, .17, .5, .835), WHT, t - B(k0), "slam")
        shock(c, W / 2, r.centerY(), t - B(k0))
    return a


def s_chapters(t, k0=10):
    a = new()
    pulse, k = _beat_pulse(t, k0, k0 + 1)
    r = screen_rect()
    cells = grid_cells(r)
    with Cv(a) as c:
        _feature_base(c, t, "CHAPTERS", "02 / CHAPTERS")
    base = rgb(a)
    rng = np.random.default_rng(21)
    for i, cell in enumerate(cells):
        t0 = B(k0) + .075 * i - .03
        tw, th = int(cell.width()), int(cell.height())
        ang0 = rng.uniform(0, 2 * math.pi)
        if t < t0:
            continue

        def pos(tt, cell=cell, ang0=ang0, t0=t0):
            d = clamp(1 - (tt - t0) / .18) ** 3
            return np.array([cell.centerX() + math.cos(ang0) * d * W * .9,
                             cell.centerY() + math.sin(ang0) * d * H * .9]), d
        (px, py), d = pos(t)
        v = pos(t + .5 / FPS)[0] - pos(t - .5 / FPS)[0]
        base = fx.stamp(base, tile(i, tw, th), (px, py), scale=1 + .5 * d, angle=18 * d * (1 if i % 2 else -1),
                        travel=(float(v[0]), float(v[1])), shutter=.5)
    a[..., :3] = base
    with Cv(a) as c:
        if t >= B(k0) + .1:
            sel = cells[min(5, int((t - B(k0) - .1) / .115))]
            g = 8 * U + 10 * U * pulse
            c.drawRect(sk.Rect.MakeLTRB(sel.left() - g, sel.top() - g, sel.right() + g, sel.bottom() + g),
                       stroke(YEL, 7 * U))
        text_in(c, T("CHAPTERS.", "bi", .9, .17, .5, .835), WHT, t - B(k0), "stretch")
    return a


CAPTIONS = ("Once more,", "from the top.")


def s_subs(t, k0=12):
    a = new()
    pulse, k = _beat_pulse(t, k0, k0 + 1)
    r = screen_rect()
    with Cv(a) as c:
        _feature_base(c, t, "SUBTITLES", "03 / SUBTITLES")
        c.save()
        s = 1 + .03 * pulse
        c.translate(W / 2, r.centerY()); c.scale(s, s); c.translate(-W / 2, -r.centerY())
        picture(c, r, 0)
        x, y, w, h = r.left(), r.top(), r.width(), r.height()
        cap = label(CAPTIONS[(k - k0) % 2], h * .095, W / 2, y + h * .9, face="bd", align=.5)
        l, tp, rr, b = cap.ink
        px = h * .04
        c.drawRect(sk.Rect.MakeLTRB(l - px, y + h * .805, rr + px, y + h * .945), fill(BLK, .88))
        c.drawPath(cap.path, fill(WHT))
        cc = sk.Rect.MakeXYWH(x + w * .86, y + h * .06, w * .1, h * .11)
        c.drawRoundRect(cc, 6 * U, 6 * U, fill(YEL))
        c.drawPath(label("CC", h * .075, cc.centerX(), cc.bottom() - h * .028, face="bk", align=.5).path, fill(BLK))
        screen_frame(c, r, pulse)
        c.restore()
        text_in(c, T("SUBTITLES.", "bi", .9, .17, .5, .835), WHT, t - B(k0), "skid")
    return a


def s_stutter(t):
    """Two beats of quick replays over the snare roll, then the screen collapses."""
    f = int(round(t * FPS)) - 12 * 14
    cuts = [0, 4, 8, 11, 14, 16, 18, 20, 22]
    i = max(0, sum(1 for x in cuts if f >= x) - 1)
    src = ((s_menus, B(9) + .1), (s_chapters, B(11) + .2), (s_subs, B(13) + .1))[i % 3]
    return src[0](src[1] + (f - cuts[i]) / FPS)


def _format(t, k0, word, tag, light):
    a = new(YEL if light else BG)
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
        text_in(c, run, WHT, age, "slam", outline=(BLK, 26 * U))
        c.restore()
        l, tp, r, b = run.ink
        bar = ease(age / .18) if age >= 0 else 0
        c.drawRect(sk.Rect.MakeXYWH(l, b + 34 * U, (r - l) * bar, 16 * U), fill(BLK if light else YEL))
        hud(c, t, tag, light)
    return a


def s_dvd(t):
    return _format(t, 16, "DVD", "04 / DVD", False)


def s_bluray(t):
    return _format(t, 18, "BLU-RAY", "05 / BLU-RAY", True)


def progress(t):
    """Burn progress: steps on each half beat from beat 20, complete on beat 27."""
    x = (t - B(20)) / (B(27) - B(20))
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    n = 14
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
    words = ((20, "BUILD.", "slam"), (22, "ISO.", "tall"), (23, "DISC FOLDER.", "stretch"))
    cur = [w for w in words if t >= B(w[0])]
    with Cv(a) as c:
        backdrop(c, t)
        streaks(c, t, W / 2, cy, a=.35, speed=1.4)
        disc(c, W / 2, cy, R, 14 * t, spec=1.2)
        ring(c, W / 2, cy, R * 1.13, p, 16 * U)
        if cur:
            k, word, kind = cur[-1]
            text_in(c, T(word, "bi", .92, .26, .5, .47), WHT, t - B(k), kind, outline=(BLK, 24 * U))
        c.drawPath(label("%3d%%" % round(p * 100), 64 * U, W / 2, H * .93, align=.5).path, fill(YEL))
        hud(c, t, "06 / BUILD")
    return a


def s_burn(t):
    a = new()
    p = progress(t)
    done = t >= B(27)
    cx, cy, R = W * .5, -H * .42, H * 1.12
    hit = (W * .5, cy + R * .93)
    ang = 16 * t
    with Cv(a) as c:
        backdrop(c, t)
        disc(c, cx, cy, R, ang, spec=1.5)
        tr = sk.Path()
        rr = R * .93
        tr.addArc(sk.Rect.MakeLTRB(cx - rr, cy - rr, cx + rr, cy + rr), 90 - 60 * p - (60 if done else 0),
                  120 * p + (120 if done else 0))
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
        k = 27 if done else 24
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
    age = (t - B(28)) * 3.2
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


# ---- the centrepiece: Python breaks, Rust lands -------------------------

def tape(c, t, text, y, angle, speed, a=1.0, h=.085):
    """A band of warning tape running across the frame."""
    if a <= 0:
        return
    th = H * h
    run = label(text, th * .5, 0, 0, face="bk")
    wd = run.advance
    c.save()
    c.rotate(angle, W / 2, y)
    c.drawRect(sk.Rect.MakeXYWH(-W, y - th / 2, 3 * W, th), fill(YEL, a))
    off = (t * speed * W) % wd
    x = -W - wd + off
    while x < 2 * W:
        c.save(); c.translate(x, y + th * .18); c.drawPath(run.path, fill(BLK, a)); c.restore()
        x += wd
    c.restore()


@functools.lru_cache(maxsize=None)
def _cracks(l, tp, r, b):
    """Jagged cracks across the word box, in the order they open."""
    rng = np.random.default_rng(11)
    out = []
    for x0 in (.52, .24, .78, .38, .66, .1, .9):
        pts = []
        x = l + (r - l) * x0
        n = 7
        for i in range(n + 1):
            y = tp - (b - tp) * .25 + (b - tp) * 1.5 * i / n
            pts.append((x + rng.uniform(-1, 1) * (r - l) * .035, y))
            x += rng.uniform(-1, 1) * (r - l) * .03
        out.append(pts)
    return out


def _poly(pts):
    p = sk.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    return p


def s_python(t):
    """1.x: the old word stands, then is cracked, heated and torn apart beat by beat."""
    a = new()
    py = T("PYTHON", "bi", .86, .32, .5, .44)
    l, tp, r, b = py.ink
    dk = (t - B(32)) / BEAT                     # beats since the drop
    dmg = clamp(dk / 7.5) if dk >= 0 else 0.0
    step = math.floor(dk) if dk >= 0 else -1
    pulse = math.exp(-((dk - step) * BEAT) / .09) if dk >= 0 else 0.0
    with Cv(a) as c:
        backdrop(c, t, .05)
        wall(c, "PYTHON", t, rows=5, alpha=.08 + .1 * dmg, speed=.2 + .8 * dmg, color=WHT if dmg < .3 else ORG)
        c.drawRect(sk.Rect.MakeXYWH(0, H * .2, W, H * .5), fill(BG, .78))
        heat = [0xF5F4EE, 0xFFE9B0, 0xFFC060, 0xFF9A30, 0xFF7A1E, 0xFF5A12, 0xFF4A0C, 0xFF3A08][max(0, min(7, step))]
        if dk < 0:
            # arrival in the pre-drop lull: quiet, whole
            age = t - B(30)
            patch, xy = text_patch(py, WHT, 60)
            pass_alpha = clamp(age / .3)
            c.saveLayerAlpha(None, int(255 * pass_alpha))
            c.drawPath(py.path, fill(WHT))
            c.restore()
        else:
            hb = math.floor(dk * 2)
            rng = np.random.default_rng(300 + hb)
            n = 13
            amp = (dmg ** 1.4) * W * .16 + pulse * W * .03
            for i in range(n):
                y0 = tp - 6 + (b - tp + 12) * i / n
                dx = rng.uniform(-1, 1) * amp + math.sin(t * 60 + i * 1.7) * 6 * U * (1 + 4 * dmg)
                dy = rng.uniform(-1, 1) * amp * .08
                c.save()
                c.clipRect(sk.Rect.MakeLTRB(-W, y0, 2 * W, y0 + (b - tp + 12) / n + 1))
                c.translate(dx, dy)
                c.drawPath(py.path, fill(heat) if (i + hb) % 4 or dmg < .5 else stroke(heat, 3 * U))
                c.restore()
            for j, pts in enumerate(_cracks(l, tp, r, b)):
                if j <= step:
                    grow = clamp((dk - j) / .35)
                    m = sk.PathMeasure(_poly(pts), False)
                    seg = sk.Path()
                    m.getSegment(0, m.getLength() * grow, seg, True)
                    c.drawPath(seg, stroke(BG, (12 + 5 * (step - j)) * U))
                    c.save(); c.translate(5 * U, 0)
                    c.drawPath(seg, stroke(ORG if dmg > .25 else YEL, 2.5 * U))
                    c.restore()
        if t >= B(30) + .1:
            c.drawPath(label("ONCEMORE 1.x", 46 * U, W / 2, H * .74, face="bd", align=.5, tr=.06).path,
                       fill(WHT, 1 - .5 * dmg))
        if dk >= 0:
            tape(c, t, "1.x  PYTHON  ///  BEING REPLACED  ///  ", H * .13, -4, .25, clamp(dk / .3))
        if dk >= 4:
            tape(c, t, "REWRITE IN PROGRESS  ///  1.x → 2.0  ///  ", H * .9, 3, -.3, clamp((dk - 4) / .3))
        hud(c, t, "09 / 1.x PYTHON", bottom=dk < 4)
    return a


def s_rust(t):
    """2.0: RUST lands in the same place, then three short statements."""
    a = new()
    py = T("PYTHON", "bi", .86, .32, .5, .44)
    ru = T("RUST", "bi", .86, .34, .5, .44)
    with Cv(a) as c:
        backdrop(c, t)
        if t < B(44):
            age = t - B(40)
            wall(c, "RUST", t, rows=5, alpha=.16, speed=.4, color=YEL)
            c.drawRect(sk.Rect.MakeXYWH(0, H * .18, W, H * .56), fill(BG, .8))
            if 0 <= age < .4:
                p = age / .4
                for j, cl in enumerate(py.clusters):
                    gx, gy = cl.anchor(.5, .5)
                    vx, vy = gx - W / 2, gy - H * .44 + (j % 2 - .5) * H * .6
                    c.save()
                    c.translate(vx * p * 2.4, vy * p * 2.4)
                    c.rotate((j - 2.5) * 50 * p, gx, gy)
                    c.drawPath(cl.path, stroke(ORG, 4 * U, (1 - p) ** 1.2))
                    c.restore()
            pl, k = _beat_pulse(t, 41, 43)
            c.save()
            s2 = 1 + .06 * pl
            c.translate(W / 2, H * .44); c.scale(s2, s2); c.translate(-W / 2, -H * .44)
            text_in(c, ru, YEL, age, "slam")
            c.restore()
            shock(c, W / 2, H * .44, age, YEL, .5, 1.3)
            shock(c, W / 2, H * .44, age - .08, WHT, .5, .9)
            if age >= .08:
                c.drawPath(label("ONCEMORE 2.0", 50 * U, W / 2, H * .76, face="bd", align=.5, tr=.06).path, fill(WHT))
            tape(c, t, "2.0  RUST  ///  ", H * .9, 3, -.35, clamp((age - .4) / .2), .07)
            hud(c, t, "10 / 2.0 RUST", bottom=False)
        elif t < B(48):
            wall(c, "RUST", t, rows=5, alpha=.12, speed=.3)
            c.drawRect(sk.Rect.MakeXYWH(0, H * .12, W, H * .76), fill(BG, .8))
            text_in(c, T("REWRITTEN", "bi", .88, .22, .5, .34), WHT, t - B(44), "stretch")
            text_in(c, T("IN RUST.", "bi", .88, .24, .5, .64), YEL, t - B(45), "slam")
            shock(c, W / 2, H * .64, t - B(45), YEL, .4, 1.0)
            hud(c, t, "10 / 2.0 RUST")
        elif t < B(52):
            wall(c, "NATIVE", t, rows=5, alpha=.14, speed=.35)
            c.drawRect(sk.Rect.MakeXYWH(0, H * .22, W, H * .56), fill(BG, .82))
            text_in(c, T("NATIVE.", "bi", .88, .32, .5, .46), WHT, t - B(48), "tall")
            shock(c, W / 2, H * .46, t - B(48), YEL, .4, 1.0)
            if t >= B(49):
                c.drawPath(label("A NATIVE MAC APP", 46 * U, W / 2, H * .76, face="bd", align=.5, tr=.06).path,
                           fill(YEL))
            hud(c, t, "11 / NATIVE")
        else:
            wall(c, "NO PYTHON", t, rows=5, alpha=.12, speed=.35)
            c.drawRect(sk.Rect.MakeXYWH(0, H * .1, W, H * .8), fill(BG, .82))
            text_in(c, T("NO", "bi", .5, .2, .5, .2), WHT, t - B(52), "slam")
            pw = T("PYTHON", "bi", .84, .22, .5, .48)
            text_in(c, pw, WHT, t - B(53), "slam")
            text_in(c, T("INSIDE.", "bi", .84, .2, .5, .77), YEL, t - B(54), "slam")
            sa = t - B(55)
            if sa >= 0:
                l, tp, r, b = pw.ink
                p = ease(sa / .12)
                yy = (tp + b) / 2
                c.drawRect(sk.Rect.MakeLTRB(l - 40 * U, yy - 16 * U, l - 40 * U + (r - l + 80 * U) * p, yy + 16 * U),
                           fill(YEL))
            hud(c, t, "12 / NO PYTHON")
    return a


def s_swap(t):
    """1.x PYTHON → 2.0 RUST as one wipe across the whole frame."""
    age = t - B(56)
    p = ease(age / .32) if age >= 0 else 0.0

    def plate(light):
        a = new(YEL if light else BG)
        ink = BLK if light else WHT
        with Cv(a) as c:
            word, ver = ("RUST", "2.0") if light else ("PYTHON", "1.x")
            wall(c, word, t, rows=5, alpha=.22 if light else .12, speed=.4, color=ink, sw=2.5)
            c.drawRect(sk.Rect.MakeXYWH(0, H * .2, W, H * .6), fill(YEL if light else BG, .86))
            c.drawPath(T(word, "bi", .86, .32, .5, .46).path, fill(ink))
            c.drawPath(label("ONCEMORE " + ver, 54 * U, W / 2, H * .76, face="bd", align=.5, tr=.06).path, fill(ink))
            hud(c, t, "13 / 1.x → 2.0", light)
        return a
    A = plate(False)
    if p <= 0:
        return A
    Bp = plate(True)
    if p >= 1:
        return Bp
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    edge = (xx + (H - yy) * .35) / (W + H * .35)
    m = np.clip((p * 1.08 - edge) * 60, 0, 1)[..., None]
    out = A.copy()
    out[..., :3] = (A[..., :3] * (1 - m) + Bp[..., :3] * m).astype(np.uint8)
    return out


# ---- speed: one measured step per card -----------------------------------
# Per step, CPU seconds, same input, outputs byte-identical. No totals.
SPEED = ((64, 8, "13.7×", "BLU-RAY SUBTITLES", 10.94, 0.80, 2),
         (72, 4, "16.8×", "DISC SPACE CHECK", 0.207, 0.012, 3),
         (76, 4, "9.8×", "BLU-RAY MENU", 1.24, 0.13, 2),
         (80, 4, "5.9×", "DVD MENU SIMULATOR", 25.06, 4.25, 2),
         (84, 4, "5.1×", "PROJECT LOADING", 9.25, 1.82, 2))
# The whole list, slammed in row by row, then the total (beats 88-96).
BOARD = (("DISC SPACE CHECK", "16.8×"), ("JSON READING", "16.1×"), ("BLU-RAY SUBTITLES", "13.7×"),
         ("BLU-RAY MENU", "9.8×"), ("CHAPTER FILES", "9.8×"), ("DVD MENU SIMULATOR", "5.9×"),
         ("MENU GRAPH", "5.3×"), ("PROJECT LOADING", "5.1×"), ("DVD SUBTITLES", "4.9×"),
         ("DVD VIDEO_TS", "4.8×"), ("DVD COMMANDS", "4.4×"), ("DVD TITLE SET + MENU", "4.3×"),
         ("TEMPLATES", "4.1×"), ("ENCODE PRESETS", "3.7×"), ("DVD SCAN", "3.3×"), ("NAME LISTS", "2.7×"))
BOARD_TOTAL = ("ONCEMORE'S OWN CODE", 65.7, 16.0, "4.1×")
FOOT = ("Per step, same input.", "Video encoding (ffmpeg) not included.", "oncemore 2.0 in development.")


def foot_top():
    return H * (.8 if not SQ else .775)


def footnote(c):
    lines = (FOOT[0] + " " + FOOT[1], FOOT[2]) if not SQ else FOOT
    size = (56 if not SQ else 46) * U
    lh = size * 1.32
    top = foot_top()
    c.drawRect(sk.Rect.MakeLTRB(0, top, W, H), fill(0x050506, .94))
    c.drawRect(sk.Rect.MakeLTRB(0, top, W, top + 3 * U), fill(YEL))
    y0 = top + (H - top - lh * len(lines)) / 2 + size * .95
    for i, ln in enumerate(lines):
        c.drawPath(label(ln, size, W / 2, y0 + i * lh, face="md", align=.5).path, fill(0xF4F4EE))


def s_same(t):
    """The break before the numbers: how they were measured."""
    a = new(0xFF060607)
    with Cv(a) as c:
        backdrop(c, t, .04)
        text_in(c, T("SAME INPUT.", "bk", .86, .15, .5, .3), WHT, t - B(60), "wipe")
        text_in(c, T("SAME BYTES OUT.", "bk", .86, .15, .5, .52), YEL, t - B(62), "wipe")
        if t >= B(60) + .1:
            c.drawPath(label("PYTHON 1.x → RUST 2.0 · TIMED PER STEP", 30 * U, W / 2, H * .13, align=.5).path,
                       fill(YEL))
        footnote(c)
        hud(c, t, "14 / HOW FAST", bottom=False)
    return a


def s_speed(t):
    a = new()
    card = [s for s in SPEED if t >= B(s[0])][-1]
    k0, nb, mult, name, py, rs, dec = card
    age = t - B(k0)
    pulse, k = _beat_pulse(t, k0, k0 + nb - 1)
    first = k0 == 64
    fmt = "%%.%df s" % dec
    x0 = W * (.13 if not SQ else .06)
    x1 = W * (.87 if not SQ else .94)
    tagw = (310 if not SQ else 270) * U
    valw = (250 if not SQ else 220) * U
    lmax = x1 - x0 - tagw - valw
    bh = 60 * U
    with Cv(a) as c:
        backdrop(c, t)
        wall(c, mult, t, rows=5, alpha=.09, speed=.3)
        c.drawRect(sk.Rect.MakeXYWH(0, H * .05, W, H * .74), fill(BG, .86))
        streaks(c, t, W / 2, H * .27, a=.22, speed=1.6)
        c.drawPath(label("PYTHON 1.x → RUST 2.0 · PER STEP", 38 * U, W / 2, H * .09, align=.5).path, fill(YEL))
        run = T(mult, "bi", .8, .22, .5, .26)
        c.save()
        s2 = 1 + .04 * pulse * (age > .3)
        c.translate(W / 2, H * .265); c.scale(s2, s2); c.translate(-W / 2, -H * .265)
        text_in(c, run, YEL if first else WHT, age, ("slam", "stretch", "tall", "skid")[(k0 // 4) % 4])
        c.restore()
        shock(c, W / 2, H * .265, age, YEL, .4, 1.0)
        l, tp, r, b = run.ink
        if age >= .1:
            c.drawPath(label("FASTER", 34 * U, r + 14 * U if not SQ else W / 2, tp + 30 * U if not SQ else H * .425,
                             face="bd", align=0 if not SQ else .5, tr=.08).path, fill(YEL))
            c.drawPath(label(name, (56 if not SQ else 50) * U, W / 2, H * (.485 if not SQ else .51), face="bd",
                             align=.5, tr=.02).path, fill(WHT))
        # two bars: the Python time, then the Rust time racing down from it
        y1 = H * (.565 if not SQ else .575)
        y2 = y1 + bh * 1.4
        if age >= .15:
            g = ease((age - .15) / .25)
            c.drawPath(label("PYTHON 1.x", 40 * U, x0, y1 + bh * .72).path, fill(0xC8C8CE))
            c.drawRect(sk.Rect.MakeXYWH(x0 + tagw, y1, lmax * g, bh), fill(0x6A6A74))
            c.drawPath(label(fmt % py, 52 * U, x0 + tagw + lmax * g + 18 * U, y1 + bh * .8).path, fill(WHT))
        ra = age - BEAT
        if ra >= 0:
            g = ease(ra / (.55 if not first else .9))
            cur = py + (rs - py) * g
            ln = max(8 * U, lmax * cur / py)
            c.drawPath(label("RUST 2.0", 40 * U, x0, y2 + bh * .72).path, fill(YEL))
            c.drawRect(sk.Rect.MakeXYWH(x0 + tagw, y2, ln, bh), fill(YEL))
            c.drawRect(sk.Rect.MakeXYWH(x0 + tagw + ln, y2 - 4 * U, 5 * U, bh + 8 * U), fill(WHT, 1 - g))
            c.drawPath(label(fmt % cur, 52 * U, x0 + tagw + ln + 18 * U, y2 + bh * .8).path, fill(YEL))
        footnote(c)
        hud(c, t, "15 / SPEED · %d OF %d" % (SPEED.index(card) + 1, len(SPEED)), bottom=False)
    return a


def s_board(t):
    """Every measured step at once, then the total."""
    a = new()
    k0 = 88
    step = BEAT * .28
    rows = (len(BOARD) + 1) // 2
    with Cv(a) as c:
        backdrop(c, t)
        wall(c, "RUST", t, rows=5, alpha=.07, speed=.4)
        c.drawRect(sk.Rect.MakeXYWH(0, H * .04, W, H * .76), fill(BG, .9))
        c.drawPath(label("PYTHON 1.x → RUST 2.0 · EVERY STEP MEASURED", (34 if not SQ else 28) * U, W / 2,
                         H * (.085 if not SQ else .12), align=.5).path, fill(YEL))
        top, bot = H * (.13 if not SQ else .15), H * (.58 if not SQ else .6)
        lh = (bot - top) / rows
        size = min(lh * .62, (44 if not SQ else 30) * U)
        cols = ((W * .06, W * .47), (W * .53, W * .94)) if not SQ else ((W * .04, W * .485), (W * .515, W * .96))
        for i, (name, mult) in enumerate(BOARD):
            age = t - B(k0) - i * step
            if age < 0:
                break
            col, row = divmod(i, rows)
            x0, x1 = cols[col]
            y = top + lh * (row + .72)
            d = clamp(1 - age / .12) ** 2
            dx = 60 * U * d
            c.drawPath(label(name, size, x0 - dx, y, face="bd", tr=.02).path, fill(WHT, 1 - d))
            c.save()
            sc = 1 + 1.2 * d
            c.translate(x1, y - size * .35); c.scale(sc, sc); c.translate(-x1, -(y - size * .35))
            c.drawPath(label(mult, size * 1.15, x1, y, face="bi", align=1).path, fill(YEL))
            c.restore()
            if age < .2:
                c.drawRect(sk.Rect.MakeLTRB(x0, y + size * .2, x1, y + size * .2 + 3 * U), fill(YEL, 1 - age / .2))
        tt = t - B(k0 + 5)
        if tt >= 0:
            name, py, rs, mult = BOARD_TOTAL
            y0 = H * (.615 if not SQ else .63)
            c.drawRect(sk.Rect.MakeLTRB(0, y0, W, foot_top()), fill(YEL))
            run = T(mult, "bi", .3 if not SQ else .34, .15, .80 if not SQ else .78, (y0 + (foot_top() - y0) / 2) / H)
            text_in(c, run, BLK, tt, "slam")
            shock(c, run.anchor(.5, .5)[0], run.anchor(.5, .5)[1], tt, BLK, .4, 1.0)
            c.drawPath(label("TOTAL · " + name, (40 if not SQ else 30) * U, W * (.06 if not SQ else .04),
                             y0 + (foot_top() - y0) * .42, face="bd").path, fill(BLK))
            c.drawPath(label("%.1f s → %.1f s" % (py, rs), (40 if not SQ else 30) * U, W * (.06 if not SQ else .04),
                             y0 + (foot_top() - y0) * .78, face="md").path, fill(BLK))
        footnote(c)
        hud(c, t, "15 / SPEED · ALL", bottom=False)
    return a


RECAP = ("MENUS", "CHAPTERS", "SUBTITLES", "CAPTIONS", "DVD", "BLU-RAY", "ISO", "BURN")
RECAP_F = [12 * 96 + 6 * i for i in range(9)]


def s_recap(t):
    f = int(round(t * FPS))
    i = max(0, min(7, sum(1 for x in RECAP_F[1:] if f >= x)))
    light = i in (2, 6)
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
        text_in(c, run, ink, age * 3, ("slam", "stretch", "tall", "skid")[i % 4])
        c.restore()
        hud(c, t, "%02d / %s" % (16 + i, word), light)
    return a


def s_marquee(t):
    a = new()
    age = t - B(100)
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
        hud(c, t, "24 / AUTHORING")
    k = int(sp * 34 * U)
    if k > 2:
        a[..., :3] = cv.blur(rgb(a), (k | 1, 1))
    return a


def s_verbs(t):
    a = new()
    seq = ((104, "AUTHOR.", .24), (105, "BUILD.", .5), (106, "BURN.", .76))
    with Cv(a) as c:
        backdrop(c, t)
        streaks(c, t, W / 2, H / 2, a=.3, speed=1.8)
        live = [s for s in seq if t >= B(s[0])]
        for k, word, y in live:
            last = (k, word, y) == live[-1]
            text_in(c, T(word, "bi", .84, .2, .5, y), YEL if last else WHT, t - B(k), "slam")
        if live:
            shock(c, W / 2, H * live[-1][2], t - B(live[-1][0]), YEL, .35, .9)
        hud(c, t, "25 / GO")
    return a


def s_two(t):
    a = new()
    with Cv(a) as c:
        backdrop(c, t)
        wall(c, "RUST", t, rows=5, alpha=.14, speed=.5, color=YEL)
        disc(c, W / 2, H / 2, H * .66, 20 * t, a=.4, spec=1.4)
        c.drawRect(sk.Rect.MakeXYWH(0, H * .12, W, H * .76), fill(BG, .78))
        text_in(c, T("2.0", "bi", .88, .36, .5, .4), YEL, t - B(108), "slam")
        shock(c, W / 2, H * .4, t - B(108), YEL, .4, 1.1)
        text_in(c, T("REWRITTEN IN RUST.", "bi", .88, .13, .5, .74), WHT, t - B(110), "wipe")
        pl, k = _beat_pulse(t, 111, 112)
        if pl > .01 and t >= B(111):
            shock(c, W / 2, H * .4, t - B(k), WHT, .3, .8)
        hud(c, t, "26 / 2.0")
    return a


def s_once(t):
    """The music drops out: two quiet words before the last hit."""
    a = new(0xFF040405)
    whole = T("ONCE MORE", "bk", .9, .3, .5, .5, -.03)
    with Cv(a) as c:
        backdrop(c, t, .03)
        disc(c, W / 2, H / 2, H * .66, 2 * t, a=.18, spec=.6, marks=False)
    for word, t0, color in (("ONCE", B(113) + .1, WHT), ("MORE", B(116), YEL)):
        if t >= t0:
            patch, xy = text_patch(whole.select(word), color, 70)
            over(a, fx.rack(patch, (t - t0) / .45, shift=(0, 30), sigma=10), xy)
    return a


@functools.lru_cache(maxsize=None)
def end_lines():
    one = kt.title(FACES["md"], "DVD & Blu-ray authoring for the Mac", size=52 if SQ else 66,
                   frame=(W, H), center=(.5, .65))
    two = kt.title(FACES["md"], "2.0 — rewritten in Rust", size=48 if SQ else 58,
                   frame=(W, H), center=(.5, .755))
    return (kt.Phrase(one, ["DVD & Blu-ray", "authoring", "for the Mac"]), two)


T_TAG, T_TWO, T_REST = T_HIT + .8, T_HIT + 1.6, T_HIT + 2.8


def s_logo(t):
    a = new()
    age = t - T_HIT
    settle = clamp(age / 2.8)
    lw = W * (.84 if SQ else .6)
    cy = H * .42
    word, wb = brand()
    s = lw / (wb.right() - 10.5)
    mx = W / 2 - (10.5 + wb.right()) / 2 * s + 50 * s
    with Cv(a) as c:
        backdrop(c, t, .04)
        disc(c, mx, cy, H * (1.0 - .1 * ease(age / 2)),
             5 * math.log1p(max(0, age) * 2.2) if age < 2.5 else 5 * math.log1p(5.5),
             a=.22 * (1 - .45 * settle), marks=False)
        shock(c, mx, cy, age, YEL, .5, 1.3)
        shock(c, mx, cy, age - .08, WHT, .5, .9)
        d = clamp(1 - age / .13) ** 2
        sheen = pulse = 0.0
        for j in (1, 2, 3, 4):
            ak = age - BEAT * j
            if 0 <= ak < .4:
                pulse = math.exp(-ak / .08)
                if j in (1, 3):
                    sheen = smooth(ak / .36)
        lockup(c, W / 2, cy, lw, word_reveal=ease((age - .05) / .28), mark_scale=1 + 2.2 * d + .07 * pulse,
               mark_spin=-200 * d, sheen=sheen)
        phrase, two = end_lines()
        for g in phrase.read((t - T_TAG) * 60, [0, 9, 18], half=2.4, offset=(0, 16)):
            g.draw(c, WHT, start_color=col(0x8A8A92))
        if t >= T_TWO:
            a2 = clamp((t - T_TWO) / .2)
            c.drawPath(two.path, fill(0xB9B9C0, a2))
            c.drawPath(two.select("2.0").path, fill(YEL, a2))
            c.drawPath(two.select("Rust").path, fill(WHT, a2))
    glow = math.exp(-max(0, age) / .5) if age >= 0 else 0
    if glow > .02:
        em = np.zeros((H, W), np.float32)
        cv.circle(em, (int(mx), int(cy)), int(33 * s), 1.0, int(13 * s), cv.LINE_AA)
        a[..., :3] = fx.spill(rgb(a), em, (255, 212, 0), radius=int(90 * U), gain=1.1 * glow)
    return a


SHOTS = [  # start frame, shot
    (0, s_intro), (12 * 8, s_menus), (12 * 10, s_chapters), (12 * 12, s_subs), (12 * 14, s_stutter),
    (12 * 16, s_dvd), (12 * 18, s_bluray), (12 * 20, s_build), (12 * 24, s_burn), (12 * 28, s_mac),
    (12 * 30, s_python), (12 * 40, s_rust), (12 * 56, s_swap), (12 * 60, s_same), (12 * 64, s_speed), (12 * 88, s_board),
    (12 * 96, s_recap), (12 * 100, s_marquee), (12 * 104, s_verbs), (12 * 108, s_two), (12 * 113, s_once),
    (HIT_F, s_logo),
]
STARTS = [f for f, _ in SHOTS]

# cut beat -> (kind, frames before, frames after)
TRANS = {8: ("bands_x", 4, 2), 10: ("coarse", 2, 2), 12: ("bands_y", 3, 2), 20: ("split", 3, 3),
         24: ("coarse", 2, 3), 100: ("bands_x", 3, 2)}

# beat -> (punch, flash)
HITS = {0: (1.2, .8), 4: (.8, .25), 8: (.8, .3), 9: (.3, 0), 10: (.8, .2), 11: (.3, 0), 12: (.8, .2), 13: (.3, 0),
        16: (1.4, .85), 17: (.4, 0), 18: (1.2, .5), 19: (.4, 0), 20: (1.0, .3), 21: (.3, 0), 22: (.8, .15),
        23: (.8, .15), 24: (1.0, .3), 25: (.3, 0), 26: (.3, 0), 27: (1.1, .6), 28: (.5, .1),
        32: (1.5, .7), 33: (.7, 0), 34: (.9, .1), 35: (.7, 0), 36: (1.2, .3), 37: (.8, 0), 38: (1.0, .15),
        39: (.9, 0),
        40: (1.7, 1.0), 41: (.4, 0), 42: (.4, 0), 43: (.4, 0), 44: (.9, .2), 45: (1.1, .3), 46: (.3, 0), 47: (.3, 0),
        48: (1.3, .6), 49: (.4, 0), 50: (.3, 0), 51: (.3, 0), 52: (1.0, .25), 53: (1.0, .2), 54: (1.0, .2),
        55: (.9, .15), 56: (1.2, .3), 57: (.4, 0), 58: (.6, 0), 59: (.4, 0),
        60: (.4, 0), 62: (.4, 0),
        64: (1.4, .8), 68: (.5, 0), 72: (.9, .2), 76: (.9, .2), 80: (.9, .2), 84: (.9, .2), 88: (.9, .2), 92: (.9, .2),
        96: (1.4, .8), 96.5: (.5, 0), 97: (.6, 0), 97.5: (.5, 0), 98: (.6, 0), 98.5: (.5, 0), 99: (.6, 0),
        99.5: (.5, 0), 100: (1.0, .3), 101: (.3, 0), 102: (.3, 0), 103: (.3, 0), 104: (1.0, .25), 105: (1.0, .25),
        106: (1.0, .25), 107: (.4, 0), 108: (1.3, .5), 109: (.4, 0), 110: (.8, .15), 111: (.5, 0), 112: (.5, 0)}
for _k in range(65, 96):           # light pulse on the other beats of the speed cards
    HITS.setdefault(_k, (.18, 0))
HITS_T = {B(k): v for k, v in HITS.items()}
HITS_T[T_HIT] = (1.7, 1.0)
HITS_T[T_HIT + BEAT] = (.12, 0)
HITS_T[T_HIT + 2 * BEAT] = (.2, 0)
HITS_T[T_HIT + 3 * BEAT] = (.08, 0)
HITS_T[T_HIT + 4 * BEAT] = (.12, 0)
GLITCH = [B(10) - .07, B(12) - .07, B(14), B(14) + .27, B(15), B(15) + .2, B(20) - .07, B(24) - .07, B(27),
          B(32), B(33), B(34), B(34.5), B(35), B(36), B(36.5), B(37), B(37.5), B(38), B(38.5), B(39), B(39.3),
          B(40), B(48), B(52), B(56), B(64), B(96), B(98), B(100) - .07, B(104), B(108),
          T_HIT - .17, T_HIT - .1, T_HIT]
COLLAPSE = [(B(16) - 3 / FPS, B(16)), (B(40) - 6 / FPS, B(40)), (B(64) - 3 / FPS, B(64)),
            (B(96) - 5 / FPS, B(96)), (B(113) - 2 / FPS, B(113))]


def shot_at(f):
    return max(j for j, s in enumerate(STARTS) if f >= s)


def picture_at(t):
    f = int(round(t * FPS))
    for k, (kind, fb, fa) in TRANS.items():
        f0 = 12 * k
        if f0 - fb <= f < f0 + fa:
            j = STARTS.index(f0)
            A = rgb(SHOTS[j - 1][1](t))
            Bn = rgb(SHOTS[j][1](t))
            p = (f - (f0 - fb) + .5) / (fb + fa)
            if kind == "bands_x":
                cuts = [int(H * v) for v in (.18, .36, .5, .68, .84)]
                return fx.bands(A, Bn, p, cuts=cuts, order=[.5, 0, .8, .2, 1, .4], lag=.4, blur=int(90 * U),
                                direction=[1, -1, 1, -1, 1, -1])
            if kind == "bands_y":
                cuts = [int(W * v) for v in (.14, .3, .46, .6, .76, .9)]
                return fx.bands(A, Bn, p, cuts=cuts, order=[0, .6, .2, 1, .4, .8, .1], lag=.4, blur=int(70 * U),
                                axis="y", direction=[1, -1, 1, -1, 1, -1, 1])
            if kind == "coarse":
                return fx.coarse_cut(A, Bn, p, cell=64, origin=(W // 2, H // 2), peak=fb / (fb + fa))
            return fx.split(A, Bn, p, pivot=.5, axis="x", bend=.3, roll=.3)
    return rgb(SHOTS[shot_at(f)][1](t))


# ---------------------------------------------------------------- finishing

def env(t, tau, which):
    v = 0.0
    for th, hv in HITS_T.items():
        age = t - th
        if -1e-6 <= age < tau * 7:
            v += hv[which] * math.exp(-max(0, age) / tau)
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
    hold = t >= T_REST          # the end card rests
    tl = min(t, T_REST)
    quiet = B(113) <= t < T_HIT - .2
    punch = 0 if hold or quiet else env(t, .07, 0)
    flash = 0 if hold or quiet else env(t, .065, 1)
    for t0, t1 in COLLAPSE:     # the picture switching off before a hit
        if t0 - 1e-6 <= t < t1 - 1e-6:
            p = (t - t0) / (t1 - t0)
            sy = max(.006, (1 - p) ** 2.2)
            sx = 1.0 if p < .6 else max(.05, 1 - (p - .6) / .4)
            small = cv.resize(img, (max(2, int(W * sx)), max(2, int(H * sy))), interpolation=cv.INTER_AREA)
            small = np.clip(small.astype(np.float32) * (1 + 2.5 * p) + 60 * p, 0, 255).astype(np.uint8)
            img = np.zeros_like(img)
            y0 = (H - small.shape[0]) // 2; x0 = (W - small.shape[1]) // 2
            img[y0:y0 + small.shape[0], x0:x0 + small.shape[1]] = small
    if punch > .02:
        s = 1 + .05 * min(punch, 1.7)
        dx, dy = rng.normal(0, 9 * U * punch, 2)
        M = np.array([[s, 0, W / 2 * (1 - s) + dx], [0, s, H / 2 * (1 - s) + dy]], np.float32)
        img = cv.warpAffine(img, M, (W, H), flags=cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT)
    g = [gt for gt in GLITCH if -1e-6 <= t - gt < 3.2 / FPS]
    if g:
        grng = np.random.default_rng(int(g[0] * 1000) + f)
        img = img.copy()
        for _ in range(7):
            y0 = int(grng.integers(0, H - 20)); hh = int(grng.integers(int(8 * U), int(90 * U)))
            sh = int(grng.integers(-int(160 * U), int(160 * U)))
            img[y0:y0 + hh] = np.roll(img[y0:y0 + hh], sh, axis=1)
        y0 = int(grng.integers(0, H - 60))
        img[y0:y0 + int(14 * U)] = (255, 212, 0)
    k = int(round((14 * punch + (6 if g else 0)) * U))
    if k >= 1:
        out = img.copy()
        out[:, k:, 0] = img[:, :-k, 0]
        out[:, :-k, 2] = img[:, k:, 2]
        img = out
    x = img.astype(np.float32)
    q = cv.resize(x, (W // 4, H // 4), interpolation=cv.INTER_AREA)
    q = np.clip(q - 150, 0, None)
    q = cv.GaussianBlur(q, (0, 0), 10 * U)
    x += cv.resize(q, (W, H), interpolation=cv.INTER_LINEAR) * .9
    if t < B(16):
        lv = .3
    elif t < B(28):
        lv = .5
    elif t < B(32):
        lv = .1
    elif t < B(60):
        lv = .5
    elif t < B(64):
        lv = .1
    elif t < B(96):
        lv = .3
    elif t < B(113):
        lv = .55
    elif t < T_HIT:
        lv = .04
    else:
        lv = .5 - .3 * clamp((t - T_HIT) / 2.5)
    lk = leak(tl, lv * (1 + .6 * min(punch, 1)))
    if lk is not None:
        x += lk
    if flash > .01:
        x += (255 - x) * min(.92, flash)
    x *= vignette()
    n = rng.normal(0, 3.6, (H // 2, W // 2, 1)).astype(np.float32)
    x += cv.resize(n, (W, H), interpolation=cv.INTER_NEAREST)[..., None]
    x[1::3] *= .96
    end = TOTAL / FPS
    if t > end - .35:
        x *= clamp((end - t) / .35)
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
         "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "14", "-pix_fmt", "yuv420p",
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
