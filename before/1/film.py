"""oncemore 2.0 teaser (30.0 s, 60 fps). Built with the Cinetic Studio scripts (MIT).

Usage (from anywhere):
    pv/venv/bin/python pv/src/film.py wide   OUT.mp4     # 1920x1080 picture only
    pv/venv/bin/python pv/src/film.py square OUT.mp4     # 1080x1080 picture only
    pv/venv/bin/python pv/src/film.py wide --still 13.5 OUT.png

The comparison numbers come from pv/src/compare.json at render time. A step whose
"rust_s" is null is drawn as "measuring…": no bar and no ratio are invented.
"""
import json
import math
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia as sk

SRC = Path(__file__).resolve().parent
SKILL = Path("/home/user/leonxlnx/cinetic/skills/cinetic-studio/scripts")
sys.path.insert(0, str(SKILL))
import fx  # noqa: E402
import kinetic as kt  # noqa: E402
import lettering as lt  # noqa: E402
import stage as st  # noqa: E402

FPS = 60
SECONDS = 30.0
REG = "/usr/share/fonts/opentype/inter/Inter-Regular.otf"
MED = "/usr/share/fonts/opentype/inter/Inter-Medium.otf"

# Music: downbeats from the track analysis (120.1 bpm, 4/4). The drop is at 9.12 s.
D = [0.19, 2.19, 4.19, 6.18, 8.18, 10.18, 12.18, 14.18, 16.18, 18.18, 20.17, 22.17,
     24.17, 26.18, 28.18]
DROP = 9.12
OUTRO = 26.52

BG = (12, 14, 19)
INK = 0xFFF2F3F5
DIM = 0xFF9AA1AE
FAINT = 0xFF6B7280
YEL = 0xFFFFD400
PY = 0xFF7D8596

import os  # noqa: E402
DATA = json.loads(Path(os.environ.get("COMPARE_JSON", SRC / "compare.json")).read_text(encoding="utf8"))
STEPS = DATA["steps"]
TOTAL = DATA["total"]


def argb(c, a=1.0):
    return (int(round(255 * max(0, min(1, a)))) << 24) | (c & 0xFFFFFF)


def fmt_s(v):
    return f"{v:.1f} s" if v < 100 else f"{v:.0f} s"


def ratio(py, rs):
    r = py / rs
    return f"{r:.0f}× faster" if r >= 10 else f"{r:.1f}× faster"


class Layout:
    def __init__(self, name):
        self.name = name
        self.W, self.H = (1920, 1080) if name == "wide" else (1080, 1080)
        W, H = self.W, self.H
        sq = name == "square"
        # app card
        cw = 1400 if not sq else 960
        ch = cw * 9 / 16 if not sq else 760
        top = 262 if not sq else 262
        self.card = (W / 2 - cw / 2, top, W / 2 + cw / 2, top + ch)
        self.line_y = 128 if not sq else 150
        self.line_size = 58 if not sq else 50
        # board
        self.bx = 160 if not sq else 72
        self.label_size = 38 if not sq else 34
        self.value_px = 30 if not sq else 28
        self.bar_max = 1360 if not sq else 760      # px for the largest Python step
        self.row0 = 268 if not sq else 300
        self.pitch = 172 if not sq else 168
        self.bar_h = 32 if not sq else 28
        self.head_y = 120 if not sq else 104
        self.note_y = H - 62
        self.note_size = 26 if not sq else 24


L = Layout("wide")


# ---------- drawing helpers ----------

@lru_cache(maxsize=256)
def title(text, size, cy, font=REG, cx=None):
    cx = L.W / 2 if cx is None else cx
    return kt.title(font, text, size=size, frame=(L.W, L.H), center=(cx / L.W, cy / L.H),
                    margin=0.04)


@lru_cache(maxsize=1024)
def left_text(text, px, x, baseline, font=REG, align=0.0):
    return lt.shape(font, text).place(px, x, baseline, align=align)


def draw_path(c, path, color, alpha=1.0, dx=0.0, dy=0.0, blur=0.0):
    if alpha <= 0.003:
        return
    p = sk.Paint(AntiAlias=True, Color=argb(color, alpha))
    if blur > 0.2:
        p.setMaskFilter(sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, blur))
    c.save()
    c.translate(dx, dy)
    c.drawPath(path, p)
    c.restore()


def enter(t, t0, rise=18.0, half=0.05):
    """Arrival close to the final slot: alpha in 6 frames, offset halves every `half` s."""
    if t < t0:
        return 0.0, rise
    a = min(1.0, (t - t0) / 0.1)
    u = 0.5 ** ((t - t0) / half)
    return a, rise * (u if u > 0.01 else 0.0)


def leave(t, t1, dur=0.18):
    return 1.0 - st.phase(t, t1, t1 + dur) if t >= t1 else 1.0


def rrect(c, l, t, r, b, rad, color, alpha=1.0):
    if r - l <= 0.5 or alpha <= 0:
        return
    c.drawRRect(sk.RRect.MakeRectXY(sk.Rect.MakeLTRB(l, t, r, b), rad, rad),
                sk.Paint(AntiAlias=True, Color=argb(color, alpha)))


@lru_cache(maxsize=8)
def image(name):
    return sk.Image.open(str(SRC / "assets" / name))


@lru_cache(maxsize=2)
def lockup_picture():
    dom = sk.SVGDOM.MakeFromStream(sk.Stream.MakeFromFile(str(SRC / "assets/lockup-clear.svg")))
    rec = sk.PictureRecorder()
    cv = rec.beginRecording(sk.Rect.MakeWH(408, 100))
    dom.render(cv)
    return rec.finishRecordingAsPicture()


def draw_lockup(c, cx, cy, height, alpha=1.0, version=True):
    """Official lockup (mark + wordmark, viewBox 408x100) plus a separate '2.0'."""
    s = height / 100
    tag = left_text("2.0", 0.52 * height, 0, 0, MED) if version else None
    gap = 0.20 * height
    tw = (tag.ink[2] - tag.ink[0]) if tag else 0
    total = 408 * s + (gap + tw if tag else 0)
    x0 = cx - total / 2
    c.save()
    c.translate(x0, cy - height / 2)
    c.scale(s, s)
    if alpha < 1:
        c.saveLayerAlpha(None, int(255 * alpha))
        c.drawPicture(lockup_picture())
        c.restore()
    else:
        c.drawPicture(lockup_picture())
    c.restore()
    if tag:
        # baseline of the wordmark letters sits at y=66 of the 100-unit box
        base = cy - height / 2 + 66 * s
        draw_path(c, tag.path, YEL, alpha, dx=x0 + 408 * s + gap - tag.ink[0], dy=base)
    return (x0, cy - height / 2, x0 + total, cy + height / 2)


def card(c, name, t_rect, view, alpha=1.0):
    """Draw a real app capture in a rounded card. view = source rect (l,t,r,b) in capture px."""
    img = image(name)
    l, t, r, b = t_rect
    view = fit_view(view, (r - l) / (b - t), img.width(), img.height())
    if alpha <= 0:
        return
    sh = sk.Paint(AntiAlias=True, Color=argb(0x000000, 0.55 * alpha))
    sh.setMaskFilter(sk.MaskFilter.MakeBlur(sk.kNormal_BlurStyle, 28))
    c.drawRRect(sk.RRect.MakeRectXY(sk.Rect.MakeLTRB(l, t + 18, r, b + 18), 18, 18), sh)
    c.save()
    c.clipRRect(sk.RRect.MakeRectXY(sk.Rect.MakeLTRB(l, t, r, b), 16, 16), True)
    p = sk.Paint(AntiAlias=True)
    p.setAlphaf(alpha)
    c.drawImageRect(img, sk.Rect.MakeLTRB(*view), sk.Rect.MakeLTRB(l, t, r, b),
                    sk.SamplingOptions(sk.CubicResampler.Mitchell()), p)
    c.restore()
    edge = sk.Paint(AntiAlias=True, Color=argb(0xFFFFFF, 0.10 * alpha), Style=sk.Paint.kStroke_Style,
                    StrokeWidth=1.5)
    c.drawRRect(sk.RRect.MakeRectXY(sk.Rect.MakeLTRB(l, t, r, b), 16, 16), edge)


def fit_view(view, aspect, iw, ih):
    """Match a source view to the card's aspect around its center, inside the capture."""
    l, t, r, b = view
    cx, cy = (l + r) / 2, (t + b) / 2
    w, h = r - l, b - t
    if abs(w / h - aspect) < 1e-3:
        return view
    h2 = w / aspect
    w2 = w
    if h2 > ih:
        h2 = ih
        w2 = h2 * aspect
    cx = min(max(cx, w2 / 2), iw - w2 / 2)
    cy = min(max(cy, h2 / 2), ih - h2 / 2)
    return (cx - w2 / 2, cy - h2 / 2, cx + w2 / 2, cy + h2 / 2)


def lerp_rect(a, b, p):
    return tuple(x + (y - x) * p for x, y in zip(a, b))


def zoom_rect(a, b, p):
    """Interpolate a view rect with a log-scale zoom so the move feels even."""
    aw, bw = a[2] - a[0], b[2] - b[0]
    w = st.zoom(aw, bw, p)
    k = (w - aw) / (bw - aw) if abs(bw - aw) > 1e-6 else p
    acx, acy = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2
    bcx, bcy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    cx, cy = acx + (bcx - acx) * k, acy + (bcy - acy) * k
    h = w * (a[3] - a[1]) / aw
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


FULL = (0, 0, 3200, 1800)
MENU_TIGHT = (1150, 170, 2590, 980)       # the disc menu on the editor canvas
MENU_WIDE = (0, 60, 2650, 1550.6)          # project panel + menu editor, readable on a phone
BUILD_VIEW = (0, 100, 2640, 1585)          # Build panel, monitor and the title's timeline


def new_canvas():
    surf = sk.Surface.MakeRaster(sk.ImageInfo.Make(L.W, L.H, sk.kRGBA_8888_ColorType,
                                                   sk.kPremul_AlphaType))
    c = surf.getCanvas()
    c.clear(argb((BG[0] << 16) | (BG[1] << 8) | BG[2]))
    # soft top light
    g = sk.GradientShader.MakeRadial((L.W / 2, -L.H * 0.1), L.H * 1.1,
                                     [argb(0x2A3142, 0.55), argb(0x2A3142, 0.0)])
    c.drawPaint(sk.Paint(Shader=g))
    return surf, c


def to_rgb(surf):
    return np.ascontiguousarray(surf.makeImageSnapshot().toarray()[..., :3])


# ---------- shots ----------

def shot_open(c, t):
    """0.00-4.19: start on the real disc menu in the editor, pull back to the whole app."""
    p = st.travel(t, 0.0, 3.95, power=2.2)
    view = zoom_rect(MENU_TIGHT, MENU_WIDE, p)
    card(c, "menu_sel.png", L.card, view)
    a, dy = enter(t, D[0] + 0.25)
    run = title("oncemore · DVD & Blu-ray authoring for the Mac", L.line_size, L.line_y,
                MED) if L.name == "wide" else title("DVD & Blu-ray authoring for the Mac",
                                                     L.line_size, L.line_y, MED)
    draw_path(c, run.path, INK, a, dy=dy)


def shot_today(c, t):
    """4.19-6.18: the Build panel. Today, the disc is written in Python."""
    p = st.travel(t, D[2], D[3] + 0.4, power=1.6)
    view = zoom_rect(BUILD_VIEW, (0, 120, 2400, 1470), p * 0.7)
    out = st.travel(t, D[3] - 0.08, D[3] + 0.32)
    l, tp, r, b = L.card
    drop = out * (L.H - tp + 40)
    card(c, "build.png", (l, tp + drop, r, b + drop), view, alpha=1 - 0.6 * out)
    run = title("Today, version 1.x writes the disc in Python", L.line_size, L.line_y, MED) \
        if L.name == "wide" else title("Today, 1.x writes discs in Python", L.line_size,
                                         L.line_y, MED)
    a, dy = enter(t, D[2] + 0.04)
    draw_path(c, run.path, INK, a * leave(t, D[3] - 0.1), dy=dy)
    # the grey time bar starts in the Build panel
    if t > D[2] + 0.6:
        bar_y = b + 2 + drop * 0.0
        w = (r - l) * st.travel(t, D[2] + 0.6, D[3] + 0.6, power=1.3) * 0.35
        rrect(c, l, bar_y - 3, l + w, bar_y + 3, 3, PY, 0.9 * (1 - out))


def buildup_bar(t):
    """The Python bar crawls across the frame during the build-up."""
    x0 = L.bx
    full = L.W - 2 * L.bx
    return x0, full * buildup_fill(t)


def buildup_fill(t):
    # accelerating fill, from the Build panel's thin bar to the full width at the drop
    return 0.06 + 0.94 * st.phase(t, D[3] + 0.05, DROP - 0.06) ** 1.9


def segmented_bar(c, x0, y, full, fill, thick, color, alpha=1.0):
    """The 1.x disc-writing time as measured segments (the four steps, then the rest)."""
    parts = [s["python_s"] for s in STEPS]
    parts.append(max(0.0, TOTAL["python_s"] - sum(parts)))
    tot = sum(parts)
    x, end = x0, x0 + full * fill
    for v in parts:
        w = full * v / tot
        r = min(x + w - 4, end)
        if r > x:
            rrect(c, x, y - thick / 2, r, y + thick / 2, min(thick / 2, (r - x) / 2), color, alpha)
        x += w
        if x >= end:
            break


def shot_buildup(c, t, frame):
    """6.18-9.12: the line names the change; the grey bar keeps crawling."""
    push = 1 + 0.05 * st.travel(t, D[4], DROP, power=2.0)
    c.save()
    c.translate(L.W / 2, L.H * 0.47)
    c.scale(push, push)
    c.translate(-L.W / 2, -L.H * 0.47)
    _buildup(c, t)
    c.restore()


def _buildup(c, t):
    run = title("Next, those steps are rewritten in Rust", L.line_size + 6, L.H * 0.44, MED) \
        if L.name == "wide" else title("Next: rewritten in Rust", L.line_size + 6, L.H * 0.44,
                                        MED)
    groups = (["Next, those steps", "are rewritten", "in Rust"] if L.name == "wide"
              else ["Next:", "rewritten", "in Rust"])
    ph = kt.Phrase(run, groups)
    gone = leave(t, DROP - 0.12, 0.1)
    for g in ph.read(t, [D[3] + 0.02, D[3] + 0.52, D[4]], half=0.045, offset=(0, 20)):
        col = INK
        draw_path(c, g.ink.path, col, gone, dx=g.dx, dy=g.dy)
    if t >= D[4] + 0.25:
        rust = run.select("Rust")
        k = st.phase(t, D[4] + 0.25, D[4] + 0.45)
        draw_path(c, rust.path, YEL, k * gone)
    y = L.H * 0.44 + 90
    beat = (t - D[3]) % 0.4995 if t >= D[3] else 1
    thick = 8 + 8 * math.exp(-beat / 0.08)
    segmented_bar(c, L.bx, y, L.W - 2 * L.bx, buildup_fill(t), thick, PY, 0.95)
    cap = left_text("1.x: the Python part of the build, 66 s", 30, L.bx, y + 56, REG)
    draw_path(c, cap.path, DIM, st.phase(t, D[3] + 0.3, D[3] + 0.5) * gone)


def reveal_geom():
    h = 150 if L.name == "wide" else 104
    cy = L.H * 0.43
    return h, cy


def shot_reveal(c, t):
    """9.12-12.18: the drop. The bar turns yellow and lands under the 2.0 lockup."""
    h, cy = reveal_geom()
    up = st.travel(t, D[6] - 0.5, D[6] - 0.05)
    a_out = 1 - up
    s = 1 + 0.06 * (1 - st.arrive(t, DROP, DROP + 0.35))
    c.save()
    c.translate(L.W / 2, cy)
    c.scale(s, s)
    c.translate(-L.W / 2, -cy)
    box = draw_lockup(c, L.W / 2, cy - 40 * up, h, alpha=st.phase(t, DROP, DROP + 0.05) * a_out)
    c.restore()
    # bar: from the build-up position, snap to the lockup width
    x0, w = buildup_bar(DROP)
    k = st.arrive(t, DROP, DROP + 0.28)
    by = cy + h * 0.5 + 46 - 40 * up
    l = x0 + (box[0] - x0) * k
    r = (x0 + w) + (box[2] - (x0 + w)) * k
    rrect(c, l, by - 5, r, by + 5, 5, YEL, a_out)
    run = title("Measured, step by step", 42 if L.name == "wide" else 40, by + 92, REG)
    a, dy = enter(t, D[5] + 0.02)
    draw_path(c, run.path, DIM, a * a_out, dy=dy - 40 * up)
    return (l, by - 5, r, by + 5)


# ---------- comparison board ----------

R = max(s["python_s"] for s in STEPS) / 1.6   # race speed: simulated seconds per real second


def heading(c, t, t0, a_out=1.0):
    a, dy = enter(t, t0)
    a *= a_out
    if L.name == "wide":
        run = title("The disc-writing steps: Python 1.x vs Rust 2.0", 50, L.head_y, MED)
        draw_path(c, run.path, INK, a, dy=dy)
        sel = run.select("Rust 2.0")
        draw_path(c, sel.path, YEL, a, dy=dy)
        sel = run.select("Python 1.x")
        draw_path(c, sel.path, 0xFFB7BDC8, a, dy=dy)
    else:
        run = title("The disc-writing steps", 50, L.head_y, MED)
        draw_path(c, run.path, INK, a, dy=dy)
        run2 = title("Python 1.x vs Rust 2.0", 40, L.head_y + 62, REG)
        draw_path(c, run2.path, 0xFFB7BDC8, a, dy=dy)
        draw_path(c, run2.select("Rust 2.0").path, YEL, a, dy=dy)
    lines = DATA["note_lines"]["wide" if L.name == "wide" else "square"]
    for k, line in enumerate(lines):
        n = title(line, L.note_size, L.note_y - 32 * (len(lines) - 1 - k), REG)
        draw_path(c, n.path, FAINT, a)


def measuring(c, x, baseline, t, alpha, px=28, track_end=None, note="in progress"):
    """No value yet: say so, and run an indeterminate light along an empty track."""
    run = left_text(f"Rust 2.0: {note}…", px, x, baseline, REG)
    draw_path(c, run.path, YEL, alpha * 0.9)
    if track_end:
        a, b = run.ink[2] + 24, track_end
        y = baseline - px * 0.36
        if b - a > 60:
            rrect(c, a, y - 1, b, y + 1, 1, YEL, 0.22 * alpha)
            u = ((t * 0.8) % 1.0)
            seg = 140
            cx = a - seg + (b - a + seg) * u
            l, r = max(a, cx), min(b, cx + seg)
            if r > l:
                g = sk.GradientShader.MakeLinear([(cx, y), (cx + seg, y)],
                                                 [argb(YEL, 0), argb(YEL, 0.9 * alpha),
                                                  argb(YEL, 0)])
                c.drawRRect(sk.RRect.MakeRectXY(sk.Rect.MakeLTRB(l, y - 2, r, y + 2), 2, 2),
                            sk.Paint(AntiAlias=True, Shader=g))
    return run


def race_row(c, t, t0, label, py, rs, y, scale, bar_h, a_all=1.0, label_px=None, note="in progress"):
    """One step: label, Python bar and counter, Rust bar or 'measuring…'."""
    label_px = label_px or L.label_size
    a, dy = enter(t, t0, rise=14)
    a *= a_all
    if a <= 0:
        return
    lab = left_text(label, label_px, L.bx, y, MED)
    draw_path(c, lab.path, INK, a, dy=dy)
    el = max(0.0, t - (t0 + 0.12)) * R
    # python
    vp = L.value_px
    yb = y + 18
    v = min(py, el)
    w = v * scale
    rrect(c, L.bx, yb, L.bx + max(w, bar_h * 0.1), yb + bar_h, bar_h / 2, PY, a)
    txt = left_text(fmt_s(v), vp, L.bx + w + 16, yb + bar_h * 0.5 + vp * 0.36, REG)
    draw_path(c, txt.path, 0xFFB7BDC8, a)
    # rust
    yr = yb + bar_h + 10
    if rs is None:
        if el > 0:
            measuring(c, L.bx, yr + bar_h * 0.5 + vp * 0.36, t, a, px=vp,
                      track_end=L.bx + L.bar_max, note=note)
    else:
        v2 = min(rs, el)
        w2 = v2 * scale
        rrect(c, L.bx, yr, L.bx + max(w2, 3), yr + bar_h, bar_h / 2, YEL, a)
        txt = left_text(fmt_s(v2), vp, L.bx + w2 + 16, yr + bar_h * 0.5 + vp * 0.36, REG)
        draw_path(c, txt.path, YEL, a)
        if el >= rs + 0.05 * R:
            badge = left_text(ratio(py, rs), vp, txt.ink[2] + 20, yr + bar_h * 0.5 + vp * 0.36, MED)
            draw_path(c, badge.path, INK, a * st.phase(el, rs + 0.05 * R, rs + 0.2 * R))


ROW_T = [D[6], D[7], D[8], D[9]]


def board(c, t, a_out=1.0):
    heading(c, t, D[6] - 0.5, a_out)
    scale = L.bar_max / max(s["python_s"] for s in STEPS)
    for i, s in enumerate(STEPS):
        y = L.row0 + i * L.pitch
        focus = 1.0
        if i + 1 < len(ROW_T):
            # earlier rows step back while the next one races, then the whole board returns
            focus = 1 - 0.5 * st.phase(t, ROW_T[i + 1], ROW_T[i + 1] + 0.2) \
                * (1 - st.phase(t, D[9] + 1.55, D[9] + 1.8))
        race_row(c, t, ROW_T[i], s["label"], s["python_s"], s["rust_s"], y, scale, L.bar_h,
                 a_out * focus, note=s.get("rust_note", "in progress"))


def total(c, t, t0):
    """20.17-24.17: all disc-writing steps together, then the context of the whole build."""
    heading(c, t, -1, 1.0)
    py, rs = TOTAL["python_s"], TOTAL["rust_s"]
    y = L.row0 + (40 if L.name == "wide" else 20)
    a, dy = enter(t, t0, rise=14)
    lab = left_text(TOTAL["label"], 40 if L.name == "wide" else 36, L.bx, y, MED)
    draw_path(c, lab.path, INK, a, dy=dy)
    bar_h = 52
    width = L.W - 2 * L.bx - (170 if L.name == "wide" else 190)
    scale = width / py
    el = max(0.0, t - (t0 + 0.12)) * (py / 1.5)
    yb = y + 30
    v = min(py, el)
    rrect(c, L.bx, yb, L.bx + max(v * scale, 4), yb + bar_h, bar_h / 2, PY, a)
    txt = left_text(fmt_s(v), 40, L.bx + v * scale + 18, yb + bar_h * 0.5 + 14, MED)
    draw_path(c, txt.path, 0xFFB7BDC8, a)
    cap = left_text("Python 1.6.19", 24, L.bx + 22, yb + bar_h * 0.5 + 9, MED)
    if v * scale > cap.ink[2] - L.bx + 30:
        draw_path(c, cap.path, 0xFF151821, a)
    yr = yb + bar_h + 16
    if rs is None:
        if el > 0:
            measuring(c, L.bx, yr + 40, t, a, px=40, track_end=L.W - L.bx - 150)
    else:
        v2 = min(rs, el)
        rrect(c, L.bx, yr, L.bx + max(v2 * scale, 4), yr + bar_h, bar_h / 2, YEL, a)
        t2 = left_text(fmt_s(v2), 40, L.bx + v2 * scale + 18, yr + bar_h * 0.5 + 14, MED)
        draw_path(c, t2.path, YEL, a)
        if el >= rs:
            big = title(ratio(py, rs) + " disc writing", 64, yr + bar_h + 120, MED)
            draw_path(c, big.path, YEL, st.phase(t, D[11], D[11] + 0.15))
    # measured context, one beat later
    ctx_y = yr + bar_h + (230 if rs is not None else 150)
    if L.name == "wide":
        ctx = title("The whole 1.x build took 563 s: 86% of it is ffmpeg encoding", 40, ctx_y, REG)
        a2, dy2 = enter(t, D[10] + 1.0)
        draw_path(c, ctx.path, DIM, a2, dy=dy2)
    else:
        c1 = title("The whole 1.x build took 563 s:", 32, ctx_y, REG)
        c2 = title("86% of it is ffmpeg encoding", 32, ctx_y + 46, REG)
        a2, dy2 = enter(t, D[10] + 1.0)
        draw_path(c, c1.path, DIM, a2, dy=dy2)
        draw_path(c, c2.path, DIM, a2, dy=dy2)


def shot_features(c, t):
    """24.17-26.52: back to the real app: chapter menu, then the flowchart."""
    rise = 1 - st.arrive(t, D[12], D[12] + 0.4)
    l, tp, r, b = L.card
    off = rise * (L.H - tp)
    if t < D[12] + 1.0:
        view = zoom_rect((1100, 160, 2600, 1004), (700, 100, 3000, 1394), st.travel(t, D[12], D[12] + 1.0))
        card(c, "chapters.png", (l, tp + off, r, b + off), view)
    else:
        view = zoom_rect((1100, 230, 2700, 1130), (1080, 180, 2800, 1147.5), st.travel(t, D[12] + 1.0, OUTRO))
        card(c, "flow.png", (l, tp, r, b), view)
    if L.name == "wide":
        run = title("Menus, chapter menus, subtitles, Blu-ray, ISO", L.line_size, L.line_y, MED)
        draw_path(c, run.path, INK, enter(t, D[12] + 0.08)[0], dy=enter(t, D[12] + 0.08)[1])
    else:
        r1 = title("Menus, chapter menus,", L.line_size, L.line_y - 34, MED)
        r2 = title("subtitles, Blu-ray, ISO", L.line_size, L.line_y + 34, MED)
        a, dy = enter(t, D[12] + 0.08)
        draw_path(c, r1.path, INK, a, dy=dy)
        draw_path(c, r2.path, INK, a, dy=dy)


def shot_end(c, t):
    """26.52-30.0: end card, still from about 27.4 s."""
    h = 120 if L.name == "wide" else 92
    cy = L.H * 0.40
    s = 1 + 0.04 * (1 - st.arrive(t, OUTRO, OUTRO + 0.5))
    c.save()
    c.translate(L.W / 2, cy)
    c.scale(s, s)
    c.translate(-L.W / 2, -cy)
    box = draw_lockup(c, L.W / 2, cy, h, alpha=st.phase(t, OUTRO, OUTRO + 0.08))
    c.restore()
    k = st.arrive(t, OUTRO + 0.05, OUTRO + 0.45)
    by = cy + h / 2 + 40
    mid = L.W / 2
    half = (box[2] - box[0]) / 2 * k
    rrect(c, mid - half, by - 4, mid + half, by + 4, 4, YEL, 1.0)
    a0, dy0 = enter(t, D[13] + 0.35)
    plan = title("2.0: a native Mac app, no Python inside", 46 if L.name == "wide" else 40, by + 92, MED)
    draw_path(c, plan.path, YEL, a0, dy=dy0)
    a, dy = enter(t, D[13] + 0.55)
    run = title("Coming soon · free & open source", 40 if L.name == "wide" else 34, by + 160, REG)
    draw_path(c, run.path, INK, a, dy=dy)
    a2, dy2 = enter(t, D[13] + 0.75)
    url = title("github.com/kajisho5/oncemore", 40 if L.name == "wide" else 36, by + 236, MED)
    draw_path(c, url.path, YEL, a2, dy=dy2)


# ---------- the cut ----------

def plate(t, frame, which):
    surf, c = new_canvas()
    which(c, t, frame)
    return to_rgb(surf)


def scene(t, frame):
    T = frame / FPS
    # 0.00-4.19 opening, coarse cut into the Build panel around D[2]
    cut_a = round(D[2] * FPS)
    if frame < cut_a - 7:
        return plate(t, frame, lambda c, t, f: shot_open(c, t))
    if frame < cut_a + 10:
        i = frame - (cut_a - 7)
        a = plate(t, frame, lambda c, t, f: shot_open(c, t))
        b = plate(t, frame, lambda c, t, f: shot_today(c, t))
        l, tp, r, bt = L.card
        out = fx.coarse_cut(a, b, i / 17, origin=(int((l + r) / 2), int((tp + bt) / 2)),
                            cell=48, peak=7 / 17)
        return out
    if T < D[3]:
        return plate(t, frame, lambda c, t, f: shot_today(c, t))
    if T < D[3] + 0.45:
        surf, c = new_canvas()
        shot_today(c, t)
        shot_buildup(c, t, frame)
        return to_rgb(surf)
    if frame < round(DROP * FPS):
        return plate(t, frame, shot_buildup)
    if T < D[6] - 0.05:
        surf, c = new_canvas()
        bar = shot_reveal(c, t)
        rgb = to_rgb(surf)
        k = 1 - st.phase(t, DROP, DROP + 0.7)
        if k > 0:
            em = np.zeros(rgb.shape[:2], np.float32)
            l, tp, r, b = (int(v) for v in bar)
            em[max(0, tp):b, max(0, l):r] = 1.0
            rgb = fx.spill(rgb, em, (255, 212, 0), radius=60, gain=1.6 * k * k)
        if T < D[6] - 0.5:
            return rgb
        surf2, c2 = new_canvas()
        board(c2, t)
        return np.maximum(rgb, to_rgb(surf2))
    band_t = D[10]
    if T < band_t - 0.15:
        return plate(t, frame, lambda c, t, f: board(c, t))
    if T < band_t + 0.35:
        a = plate(t, frame, lambda c, t, f: board(c, t))
        b = plate(t, frame, lambda c, t, f: total(c, t, band_t + 0.1))
        p = st.phase(t, band_t - 0.15, band_t + 0.35)
        cuts = [int(L.row0 + i * L.pitch - 50) for i in range(1, len(STEPS))]
        return fx.bands(a, b, p, cuts=cuts, order=[0, .3, .6, .9][:len(cuts) + 1], lag=.43,
                        blur=24, direction=-1)
    if T < D[12]:
        return plate(t, frame, lambda c, t, f: total(c, t, band_t + 0.1))
    if T < OUTRO:
        surf, c = new_canvas()
        if T < D[12] + 0.3:
            k = 1 - st.phase(t, D[12], D[12] + 0.3)
            c.saveLayerAlpha(None, int(255 * k))
            total(c, t, band_t + 0.1)
            c.restore()
        shot_features(c, t)
        return to_rgb(surf)
    surf, c = new_canvas()
    shot_end(c, t)
    rgb = to_rgb(surf)
    fade = 1 - st.phase(t, SECONDS - 0.5, SECONDS - 1 / FPS)
    if fade < 1:
        rgb = (rgb.astype(np.float32) * fade).astype(np.uint8)
    return rgb


CUTS = [round(x * FPS) for x in (D[2], D[3], DROP, D[10], D[12], OUTRO)]


def samples(t):
    fast = (D[3] - 0.1 < t < D[3] + 0.4 or DROP < t < DROP + 0.35 or D[12] < t < D[12] + 0.4
            or 0.3 < t < 2.4)
    return 3 if fast else 1


def main():
    global L
    args = sys.argv[1:]
    L = Layout(args[0])
    if args[1] == "--stills":
        # quick design review: --stills 1.0,5.0,13.5 OUTDIR
        import cv2
        outdir = Path(args[3])
        outdir.mkdir(parents=True, exist_ok=True)
        for x in args[2].split(","):
            img = st.expose(scene, round(float(x) * FPS), FPS, 1)
            cv2.imwrite(str(outdir / f"{L.name}-{float(x):05.2f}.png"), img[..., ::-1])
        return
    out = Path(args[1])
    if out.exists():
        out.unlink()
    st.render(scene, str(out), SECONDS, width=L.W, height=L.H, fps=FPS, samples=samples,
              cuts=CUTS, threads=4, crf=16)


if __name__ == "__main__":
    main()
