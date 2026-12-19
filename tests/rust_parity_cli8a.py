"""The parity driver's functions of step 8a (DECISIONS §419): the menu
renderer (oncemore/menu.py), as the Rust driver (rust/src/parity8a.rs)
runs it.

A case builds a project and runs a MenuBuilder on it in a world (step 7a's:
the folder, the environment, the programs there). The programs' answers are
given by rules: the first rule whose words are all in the command line
answers it, so a case says what ffmpeg draws for a button's label without
counting the runs before it. A frame ffmpeg would draw in gray (a label, an
image's opaque pixels, a turned highlight) is given as rectangles of light
on black, the frame's size read off the command line as ffmpeg would make
it; a file ffmpeg would write is given as its bytes. The fonts are real font
files (made by the case generator), read by both sides; the system's font
search (_font_candidates) and fc-list are the case's.
"""

import hashlib
import os
import re
import subprocess
from types import SimpleNamespace

from oncemore import errors, fontfaces, menu, png4

try:
    import rust_parity_cli7a as w7  # noqa: E402
except ImportError:  # imported as tests.rust_parity_cli8a
    from tests import rust_parity_cli7a as w7  # noqa: E402


def _caught(f):
    try:
        return {"ok": f()}
    except errors.OncemoreError as e:
        out = {"error": w7._oerr(e)}
        if getattr(e, "chars", None) is not None:
            out["chars"] = list(e.chars)
        return out
    except Exception as e:
        return {"raise": type(e).__name__, "message": str(e)}


def _listing(root):
    """Every file (its size and SHA-256, its text when it is short UTF-8),
    link (where it points) and folder under root, sorted."""
    out = []
    for dirpath, dirs, names in os.walk(root):
        for d in dirs:
            out.append([os.path.relpath(os.path.join(dirpath, d), root), None, None, None])
        for n in names:
            p = os.path.join(dirpath, n)
            if os.path.islink(p):
                out.append([os.path.relpath(p, root), None, "link", os.readlink(p)])
                continue
            with open(p, "rb") as f:
                data = f.read()
            text = None
            if len(data) <= 4096:
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    text = None
            out.append([os.path.relpath(p, root), len(data), hashlib.sha256(data).hexdigest(), text])
    return sorted(out, key=lambda x: x[0])


# -- the programs' answers -----------------------------------------------------------

def _rule(rules, cmd):
    line = " ".join(cmd)
    for words, answer in rules:
        if all(wd in line for wd in words):
            return answer
    return {}


def _gray_size(cmd):
    """The size of the gray frame a command draws: the black canvas's
    (color=c=black:s=WxH), or what its squeeze scales it to."""
    w = h = 0
    for c in cmd:
        m = re.match(r"color=c=black:s=(\d+)x(\d+)", c)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
    for c in cmd:
        m = re.search(r"scale=(\d+):(\d+):flags=lanczos,setsar=1", c)
        if m:
            return int(m.group(1)), int(m.group(2))
    return w, h


def _gray(spec, cmd):
    w, h = _gray_size(cmd)
    frame = bytearray(w * h)
    for x0, y0, x1, y1, v in spec.get("rects", []):
        x0, x1 = max(0, x0), min(w, x1)
        for y in range(max(0, y0), min(h, y1)):
            if x1 > x0:
                frame[y * w + x0:y * w + x1] = bytes([v]) * (x1 - x0)
    if "cut" in spec:
        frame = frame[:spec["cut"]]
    return bytes(frame)


def _proc8_class(w):
    base = w7._proc_class(w)

    class Proc(base):
        def __init__(self, args, *a, **kw):
            for c in args:
                if c is None:       # (as a real Popen finds it, before it starts anything)
                    raise TypeError("expected str, bytes or os.PathLike object, not NoneType")
            super().__init__(args, *a, **kw)
            ans = w.last
            cmd = self.rec["cmd"]
            if "write_hex" in ans and (os.path.isabs(cmd[-1]) or self.rec["cwd"]):
                p = cmd[-1] if os.path.isabs(cmd[-1]) else os.path.join(self.rec["cwd"], cmd[-1])
                try:
                    with open(p, "wb") as f:
                        f.write(bytes.fromhex(ans["write_hex"]))
                except OSError:
                    pass
            if "gray" in ans and self.out is not None:
                import io
                self.out = _gray(ans["gray"], cmd)
                self.stdout = io.BytesIO(self.out)
    return Proc


class _Fc:
    """fc-list as the case gives it: not there (None), its output, or a
    run that fails."""

    def __init__(self, spec):
        self.spec = spec

    def which(self, name):
        return None if self.spec is None else "/usr/bin/fc-list"

    def run(self, cmd, **kw):
        if "error" in self.spec:
            raise OSError("fc-list failed")
        return SimpleNamespace(stdout=self.spec["out"])


# -- the builder's calls ----------------------------------------------------------------

def _el(m, kind, j):
    return m.texts[j] if kind == "text" else m.buttons[j]


def _mask(m):
    return {"mask": [m.width, m.height], "runs": [list(r) for r in m.runs]}


def _shape(s):
    return _mask(s) if isinstance(s, png4.Mask) else [s[0], list(s[1])]


def _geom(g):
    return {"id": g.id, "rect": list(g.rect), "shape": [_shape(s) for s in g.shape], "action": g.action,
            "nav": g.nav, "auto": g.auto, "stroke": g.stroke}


def _assets(a):
    return {"menu_id": a.menu_id, "base_png": a.base_png, "highlight_png": a.highlight_png,
            "select_png": a.select_png, "buttons": [_geom(g) for g in a.buttons],
            "buttons_json": a.buttons_json, "mpg": a.mpg, "normal_png": a.normal_png,
            "intro_mpg": a.intro_mpg}


def _canvas(c):
    return [c.width, c.height, hashlib.sha256(bytes(c.pixels)).hexdigest(),
            sorted([v, bytes(c.pixels).count(v)] for v in set(c.pixels))]


def _keys(v):
    return tuple(tuple(k) for k in v)


def _model(m):
    """What the module's small functions make of a menu's objects."""
    out = {"animated": menu.animated(m), "held": menu.held_picture(m)}
    rows = []
    for x in list(m.texts) + list(m.images):
        a = x.animate
        if a is None:
            rows.append(None)
            continue
        r = {"progress": menu._progress(a), "progress_T": menu._progress(a, "T")}
        if a.scale != 1:
            r["growing"] = menu._growing(a)
        if a.keys:
            r["keyed"] = [menu._keyed(a.keys, i, k) for i in (1, 2) for k in (1.0, 1.185)]
            r["opacity"] = [menu.key_opacity(a.keys, t) for t in (-1.0, a.keys[0][0], a.start + a.duration / 3,
                                                                    a.start + a.duration, 99.0)]
        rows.append(r)
    out["animate"] = rows
    out["adjust"] = [menu.adjust_filter(p.adjust, ",") for p in m.images] + [menu.adjust_filter(m.background_adjust)]
    out["areas"] = [_shape(menu.MenuBuilder.area_shape(b.area, s)) for b in m.buttons if b.area for s in (1, 3, 6)]
    out["masks"] = [menu.mask_filter(b.thumb.mask, b.thumb.w, b.thumb.h) for b in m.buttons if b.thumb]
    out["hex"] = [_caught(lambda c=c: menu._hex(c)) for c in
                  [m.highlight_color, m.select_color, m.normal_color] + [x.color for x in m.texts]]
    return out


def _op(b, p, op, w, progress):
    k = op[0]
    menus = p.menus
    if k == "menu_text":
        return menu.menu_text(p)
    if k == "places":
        return menu._places(p, op[1], op[2])
    if k == "find_font":
        return menu.find_font(op[1], op[2])
    if k == "disc_font":
        return menu.disc_font(p, op[1], op[2])
    if k == "check_element_fonts":
        return menu.check_element_fonts(p, op[1])
    if k == "face_of":
        return menu.face_of(op[1], SimpleNamespace(bold=op[2], italic=op[3]))
    if k == "model":
        return _model(menus[op[1]])
    if k == "fade_out":
        return list(menu.fade_out_filters(menus[op[1]], op[2]))
    if k == "menu_duration":
        return b.menu_duration(menus[op[1]])
    if k == "font":
        return b.font()
    if k in ("face_path", "font_for"):
        return getattr(b, k)(_el(menus[op[1]], op[2], op[3]))
    if k == "layout":
        got = [] if op[2] else None
        geoms = b.layout(menus[op[1]], got)
        return {"geoms": [_geom(g) for g in geoms], "overlaps": None if got is None else [list(x) for x in got]}
    if k == "measure":
        m = menus[op[1]]
        return _mask(b.measure(m.id, m.buttons[op[2]]))
    if k == "glyphs":
        m = menus[op[1]]
        return _mask(b.glyphs(op[4], op[5], _el(m, op[2], op[3])))
    if k == "image_box":
        m = menus[op[1]]
        return list(b.image_box(m.id, m.buttons[op[2]], op[3]))
    if k == "image_mask":
        m = menus[op[1]]
        return _mask(b.image_mask(m.id, m.buttons[op[2]], op[3]))
    if k == "compose":
        inputs, graph = b.compose(menus[op[1]], op[2], op[3])
        return [inputs, graph]
    if k == "render_base":
        return b.render_base(menus[op[1]])
    if k == "prepare":
        a = b.prepare(menus[op[1]])
        w.assets[op[1]] = a
        return _assets(a)
    if k == "buttons_json":
        return b.buttons_json(w.assets[op[1]])
    if k == "encode":
        a = w.assets.get(op[1]) or menu.MenuAssets(menus[op[1]].id, os.path.join(b.work, "x.base.png"),
                                                   "", "", [])
        r = b.encode(menus[op[1]], a, progress.append)
        return {"out": r, "assets": _assets(a)}
    if k == "encode_transition":
        return b.encode_transition(op[1], os.path.join(w.root, op[2]), progress.append)
    if k == "preview":
        return b.preview(menus[op[1]], os.path.join(w.root, op[2]), op[3], op[4], op[5], op[6])
    if k == "key_fade":
        return b.key_fade(op[1], _keys(op[2]))
    if k == "state_canvas":
        m = menus[op[1]]
        geoms = b.layout(m)
        return _canvas(b.state_canvas(m, geoms, op[2], op[3], op[4], op[5]))
    if k == "highlight_canvas":
        m = menus[op[1]]
        return _canvas(b.highlight_canvas(b.layout(m), op[2], op[3]))
    raise ValueError(f"no op {k}")


def _pure(name, *args):
    if name == "quote_chars":
        return menu._quote_chars(list(args[0]), *args[1:])
    if name == "short":
        return menu._short(*args)
    if name == "emoji":
        return [menu._emoji(c) for c in args[0]]
    if name == "hex":
        return menu._hex(args[0])
    if name == "ink_rows":
        return menu._ink_rows(bytes.fromhex(args[0]), args[1])
    if name == "keyed":
        return menu._keyed(_keys(args[0]), args[1], args[2])
    if name == "key_opacity":
        return menu.key_opacity(_keys(args[0]), args[1])
    if name == "mask_filter":
        return menu.mask_filter(*args)
    raise ValueError(f"no function {name}")


def _build(project_of, spec, files, data, facts, opts, ops):
    """The case: the project built, a MenuBuilder made in the world, and
    the ops run in turn on it; the results, the programs run, the folder
    afterwards, the warnings and the progress reported."""
    w7._write_files(spec["root"], files)
    fonts = opts.get("fonts", "")
    p = project_of(data, facts)
    if isinstance(p, dict):
        return p
    fc = _Fc(opts.get("fc"))
    saved = (menu._font_candidates, fontfaces.shutil, fontfaces.subprocess)
    warned, progress, results = [], [], []
    try:
        menu._font_candidates = lambda: iter(opts.get("candidates", []))
        fontfaces.shutil = SimpleNamespace(which=fc.which)
        fontfaces.subprocess = SimpleNamespace(run=fc.run, SubprocessError=subprocess.SubprocessError)
        fontfaces.font.cache_clear()
        fontfaces.faces.cache_clear()
        with w7._world(spec) as w:
            rules = spec.get("rules") or []

            def answer():
                w.last = _rule(rules, w.runs[-1]["cmd"])
                return w.last
            w.answer = answer
            w.assets = {}
            subprocess.Popen = _proc8_class(w)
            if "nav_scale" in opts:
                p.disc.nav_scale = tuple(opts["nav_scale"])
            reporter = SimpleNamespace(warn=warned.append) if opts.get("reporter") else None
            made = _caught(lambda: menu.MenuBuilder(p, os.path.join(w.root, "work"), reporter, opts.get("font")))
            if "ok" in made:
                b = made["ok"]
                if "longest" in opts:
                    b.longest = opts["longest"]
                for op in ops:
                    results.append(_caught(lambda op=op: _op(b, p, op, w, progress)))
            else:
                results.append(made)
            runs = w.runs
    finally:
        menu._font_candidates, fontfaces.shutil, fontfaces.subprocess = saved
        fontfaces.font.cache_clear()
        fontfaces.faces.cache_clear()
    out = {"result": results, "runs": runs, "files": _listing(spec["root"]), "warnings": warned,
           "progress": progress}
    out = w7._free(out, spec["root"])
    if fonts:
        out = w7._free(out, fonts)
    return out


def functions(project_of):
    return {"menu.pure": lambda name, *args: _pure(name, *args),
            "menu.build": lambda *a: _build(project_of, *a)}
