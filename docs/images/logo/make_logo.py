"""Regenerate the oncemore logo files (see docs/DESIGN.md, Brand).

The mark is drawn from geometry; the wordmark is "oncemore" set in Outfit
SemiBold (SIL Open Font License, Google Fonts) and converted to outlines, so
no font is needed to show it. Only this script needs fontTools and the font
file; oncemore itself does not:

    pip install fonttools
    python docs/images/logo/make_logo.py path/to/Outfit-SemiBold.ttf

Without a font (`python docs/images/logo/make_logo.py`) the word keeps the
outlines it has in the files here, and the mark and the colours are made anew.

Writes the files next to this script, the two the app serves
(oncemore/gui/static/favicon.svg, brand-lockup.svg) and the Mac app's
layered icon, macos/AppIcon.icon (`--icon` writes that alone). macos/
AppIcon.png, the icon of macOS 15 and earlier, is appicon.svg rendered at
1024 x 1024 with a transparent outside.
"""

import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "..", "..", "..", "oncemore", "gui", "static")
# the brand colours (tokens.css: --brand-highlight, --brand-ink, --brand-paper)
HIGHLIGHT, INK, PAPER = "#ffd400", "#0b0b0d", "#f2f2f2"
CX = CY = 50
R, SW, DOT = 36, 11, 8                     # the rim, its thickness, the hole
TIP, HALF, ROUND = 17, 14.5, 2.5           # the arrowhead: its length, half its base, its corners' radius
A0, A1 = math.radians(340), math.radians(630)   # clockwise, from 340 to 270 degrees


def svg(w, h, body, title, view=None):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view or f"0 0 {w:g} {h:g}"}" '
            f'width="{w:g}" height="{h:g}" role="img" aria-label="{title}"><title>{title}</title>'
            f'{body}</svg>\n')


def pt(radius, a, cx=CX, cy=CY):
    return cx + radius * math.cos(a), cy + radius * math.sin(a)


def head():
    """The arrowhead's three corners, before they are rounded (clockwise on the screen)."""
    x, y = pt(R, A1)
    tx, ty = -math.sin(A1), math.cos(A1)
    nx, ny = -ty, tx
    return [(x + tx * TIP, y + ty * TIP), (x + nx * HALF - tx, y + ny * HALF - ty),
            (x - nx * HALF - tx, y - ny * HALF - ty)]


def mark(dot=DOT):
    """A disc whose rim is a loop arrow (play it once more), on a 100 x 100 grid, ends and corners round."""
    (x0, y0), (x1, y1) = pt(R, A0), pt(R, A1)
    h = " L".join(f"{x:.2f} {y:.2f}" for x, y in head())
    return (f'<path d="M{x0:.2f} {y0:.2f} A{R} {R} 0 1 1 {x1:.2f} {y1:.2f}" fill="none" stroke="{HIGHLIGHT}" '
            f'stroke-width="{SW}" stroke-linecap="round"/>'
            f'<path d="M{h} Z" fill="{HIGHLIGHT}" stroke="{HIGHLIGHT}" stroke-width="{2 * ROUND}" stroke-linejoin="round"/>'
            f'<circle cx="{CX}" cy="{CY}" r="{dot}" fill="{HIGHLIGHT}"/>')


def wordmark(font_path, size, x0, baseline, track=-0.01):
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont
    font = TTFont(font_path)
    gs, cmap, hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    s = size / font["head"].unitsPerEm
    x, parts = x0, []
    for ch in "oncemore":
        g = cmap[ord(ch)]
        pen = SVGPathPen(gs)
        gs[g].draw(TransformPen(pen, (s, 0, 0, -s, x, baseline)))
        parts.append(pen.getCommands())
        x += hmtx[g][0] * s + track * size
    return " ".join(parts), x - track * size - x0


def arc(radius, start, end, cx=CX, cy=CY):
    """Cubic pieces of at most 90 degrees from `start` to `end` on a circle."""
    parts = max(1, math.ceil(abs(end - start) / (math.pi / 2) - 1e-9))
    step, out = (end - start) / parts, []
    k = 4 / 3 * math.tan(step / 4)
    for i in range(parts):
        s, e = start + i * step, start + (i + 1) * step
        p, q = pt(radius, s, cx, cy), pt(radius, e, cx, cy)
        out.append(f"C{p[0] - k * radius * math.sin(s):.3f} {p[1] + k * radius * math.cos(s):.3f} "
                   f"{q[0] + k * radius * math.sin(e):.3f} {q[1] - k * radius * math.cos(e):.3f} {q[0]:.3f} {q[1]:.3f}")
    return " ".join(out)


def mark_outlined():
    """The same shapes as filled cubic curves alone (no arcs, no strokes), as Icon Composer reads them. Three
    paths and not one: where two overlap in one path, their directions could cut a hole."""
    outer, inner, cap = R + SW / 2, R - SW / 2, SW / 2
    p = pt(outer, A0)
    ring = (f"M{p[0]:.3f} {p[1]:.3f} {arc(outer, A0, A1)} {arc(cap, A1, A1 + math.pi, *pt(R, A1))} "
            f"{arc(inner, A1, A0)} {arc(cap, A0 + math.pi, A0 + 2 * math.pi, *pt(R, A0))} Z")
    c = pt(DOT, 0)
    dot = f"M{c[0]:.3f} {c[1]:.3f} {arc(DOT, 0, 2 * math.pi)} Z"
    # the arrowhead: each side moved out by ROUND, an arc about each corner between them
    h, parts = head(), []
    turn = (h[1][0] - h[0][0]) * (h[2][1] - h[0][1]) - (h[1][1] - h[0][1]) * (h[2][0] - h[0][0])
    if turn < 0:
        h.reverse()
    side = [math.atan2(h[(i + 1) % 3][1] - h[i][1], h[(i + 1) % 3][0] - h[i][0]) for i in range(3)]
    for i, (x, y) in enumerate(h):
        s, e = side[i - 1] - math.pi / 2, side[i] - math.pi / 2
        while e < s:
            e += 2 * math.pi
        a = pt(ROUND, s, x, y)
        parts.append(f"{'L' if i else 'M'}{a[0]:.3f} {a[1]:.3f} {arc(ROUND, s, e, x, y)}")
    return "".join(f'<path d="{d}" fill="{HIGHLIGHT}"/>' for d in (ring, dot, " ".join(parts) + " Z"))


def p3(hex_colour):
    """An sRGB colour as Icon Composer writes colours: "display-p3:r,g,b,a"."""
    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    def enc(c):
        c = min(1.0, max(0.0, c))
        return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    r, g, b = (lin(int(hex_colour[i:i + 2], 16) / 255) for i in (1, 3, 5))
    # linear sRGB to linear Display P3 (both D65)
    rgb = (0.822462 * r + 0.177538 * g, 0.033194 * r + 0.966806 * g,
           0.017083 * r + 0.072397 * g + 0.910520 * b)
    return "display-p3:" + ",".join(f"{enc(c):.5f}" for c in rgb) + ",1.00000"


def icon_bundle(folder):
    """macos/AppIcon.icon, the layered icon of macOS 26 and later (Apple's
    Human Interface Guidelines, App icons): a square, unmasked design the
    system masks and lights itself. The background is a solid ink fill; the
    mark, the one foreground layer, is centred at the size it has on the
    legacy icon's tile, drawn in filled curves (mark_outlined). Older macOS
    take AppIcon.png (macos/build_app.sh)."""
    assets = os.path.join(folder, "Assets")
    os.makedirs(assets, exist_ok=True)
    k = 540 / 824 * 1024 / 100                     # the mark's share of the tile, as on appicon.svg
    off = (1024 - 100 * k) / 2
    layer = svg(1024, 1024,
                f'<g transform="translate({off:g} {off + 4 * k / 5.4:g}) scale({k:g})">{mark_outlined()}</g>',
                "oncemore")
    with open(os.path.join(assets, "mark.svg"), "w") as f:
        f.write(layer)
    doc = {
        "fill": {"solid": p3(INK)},
        "groups": [{
            "layers": [{"image-name": "mark.svg", "name": "mark",
                        "position": {"scale": 1, "translation-in-points": [0, 0]}}],
            "shadow": {"kind": "neutral", "opacity": 0.5},
            "specular": True,
            # (opaque: the mark keeps the brand yellow; the light is the system's)
            "translucency": {"enabled": False, "value": 0.5},
        }],
        "supported-platforms": {"squares": "shared"},
    }
    import json
    with open(os.path.join(folder, "icon.json"), "w") as f:
        json.dump(doc, f, indent=2, sort_keys=True)
        f.write("\n")


def drawn(name):
    """The word's outlines and the width of a file made earlier."""
    with open(os.path.join(HERE, name)) as f:
        text = f.read()
    return re.findall(r'<path d="([^"]+)" fill="#[0-9a-f]+"/>', text)[-1], int(re.search(r' width="(\d+)"', text)[1])


def main(font_path=None):
    def save(path, text):
        with open(path, "w") as f:
            f.write(text)
    m = mark()
    # (alone and beside the word: a little smaller, for the arrowhead stands out over the rim and would be cut)
    small = f'<g transform="translate(4 7) scale(.9)">{m}</g>'
    save(os.path.join(HERE, "mark.svg"), svg(100, 100, small, "oncemore"))
    tile = f'<rect x="100" y="100" width="824" height="824" rx="185" fill="{INK}"/>'
    on_tile = lambda m: tile + f'<g transform="translate(242 246) scale(5.4)">{m}</g>'      # (lower by 4: the arrowhead stands out at the top)
    save(os.path.join(HERE, "appicon.svg"), svg(1024, 1024, on_tile(m), "oncemore"))
    icon_bundle(os.path.join(HERE, "..", "..", "..", "macos", "AppIcon.icon"))
    # the favicon: the tile without the margin macOS icons keep, the hole larger (a pixel and a half at 16 px)
    save(os.path.join(STATIC, "favicon.svg"), svg(64, 64, on_tile(mark(dot=10)), "oncemore", view="100 100 824 824"))
    if font_path:
        wm, width = wordmark(font_path, 64, 112, 66)
        w = round(112 + width + 8)
    else:
        wm, w = drawn("lockup-dark.svg")
    lockup = svg(w, 100, f'<rect width="{w}" height="100" fill="{INK}"/>' + small +
                 f'<path d="{wm}" fill="{PAPER}"/>', "oncemore")
    save(os.path.join(HERE, "lockup-dark.svg"), lockup)
    save(os.path.join(STATIC, "brand-lockup.svg"), lockup)
    # (for a black page or a picture: without the ink ground, which would stand there as a box)
    save(os.path.join(HERE, "lockup-clear.svg"), svg(w, 100, small + f'<path d="{wm}" fill="{PAPER}"/>', "oncemore"))
    for tone, fill in (("light", PAPER), ("ink", INK)):
        wm, width = wordmark(font_path, 96, 0, 96 * 0.78) if font_path else drawn(f"wordmark-{tone}.svg")
        save(os.path.join(HERE, f"wordmark-{tone}.svg"),
             svg(round(width), 96, f'<path d="{wm}" fill="{fill}"/>', "oncemore"))


if __name__ == "__main__":
    if sys.argv[1:] == ["--icon"]:          # the layered macOS icon alone (no font needed)
        icon_bundle(os.path.join(HERE, "..", "..", "..", "macos", "AppIcon.icon"))
    else:
        main(*sys.argv[1:2])
